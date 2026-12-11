# -*- coding: utf-8 -*-
"""
The Ha Magic Home integration light File.
"""
import logging
import math
from typing import Any
from homeassistant.core import HomeAssistant
from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from .iot.device_class import (Endpoint, Capability)

from .iot.common import control_req, report_state

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_COLOR_TEMP_KELVIN,
    ATTR_RGB_COLOR,
    ColorMode,
    LightEntity,
    LightEntityFeature,
)

from .iot.const import (DOMAIN)

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up a config entry."""
    _LOGGER.debug('lightInit')
    device_list = hass.data[DOMAIN]['devices'][config_entry.entry_id]["LIGHT"]
    new_entities = []

    for device in device_list:
        new_entities.append(Light(device, config_entry.entry_id))
    if new_entities:
        async_add_entities(new_entities)


class Light(LightEntity):

    def __init__(self, device: Endpoint, entry_id: str):
        self._cookie = device.cookie
        self._capability_map: dict[str, Capability] = {}
        self._appliance_id = device.endpointId
        self._entry_id = entry_id

        self.device_id = device.endpointId
        # Unknown until the cloud reports the real state.
        self._is_on = None
        self._attr_is_on = None

        self._attr_unique_id = device.endpointId
        self._attr_name = device.friendlyName  #必须使用私有属性 赋值只读
        self._attr_supported_color_modes = set()

        self._attr_supported_features = LightEntityFeature(0)
        # self._attr_supported_features |= LightEntityFeature.EFFECT
        # self._attr_effect_list = ["Rainbow", "Blink", "Pulse"]

        for capability in device.capabilities:
            for support in capability.actions.supported:
                self._capability_map[support.name] = capability
            if capability.properties.supported == None:
                continue
            for support in capability.properties.supported:
                if support.name == 'colortemp':
                    self._attr_supported_color_modes.add(ColorMode.COLOR_TEMP)
                    self._attr_min_color_temp_kelvin = 2700
                    self._attr_max_color_temp_kelvin = 6500
                elif support.name == 'color':
                    self._attr_supported_color_modes.add(ColorMode.RGB)
                elif support.name == 'brightness':
                    self._attr_supported_color_modes.add(ColorMode.BRIGHTNESS)

        if len(self._attr_supported_color_modes) > 1:
            self._attr_supported_color_modes.discard(ColorMode.BRIGHTNESS)
        if not self._attr_supported_color_modes:
            self._attr_supported_color_modes.add(ColorMode.ONOFF)

        if ColorMode.RGB in self._attr_supported_color_modes:
            self._attr_color_mode = ColorMode.RGB
        elif ColorMode.COLOR_TEMP in self._attr_supported_color_modes:
            self._attr_color_mode = ColorMode.COLOR_TEMP
        elif ColorMode.BRIGHTNESS in self._attr_supported_color_modes:
            self._attr_color_mode = ColorMode.BRIGHTNESS
        else:
            self._attr_color_mode = ColorMode.ONOFF

    async def async_added_to_hass(self) -> None:
        """Query the current state from the cloud once the entity is added."""
        self.hass.async_create_background_task(
            self._async_load_state(), f"{DOMAIN} light state {self.device_id}"
        )

    async def _async_load_state(self) -> None:
        try:
            res, res_state = await report_state(self)
        except Exception:
            _LOGGER.debug("State query failed for %s", self.device_id, exc_info=True)
            return
        if res_state != 0 or res.event.payload.status != 0:
            return

        defaulted = set(res.event.payload.filleddefaults or [])
        values = {
            prop.name: prop.value.value
            for prop in res.context.properties
            if prop.name not in defaulted
        }
        _LOGGER.debug("Cloud state for %s: %s", self.device_id, values)
        if not self._apply_state(values):
            return
        self.async_write_ha_state()

    def _apply_state(self, values: dict[str, Any]) -> bool:
        """Apply reported properties; return False if the power state is unknown."""
        power = values.get("powerState")
        if power not in ("ON", "OFF"):
            return False
        self._is_on = self._attr_is_on = power == "ON"

        modes = self._attr_supported_color_modes
        brightness = _int_value(values.get("brightness"))
        if brightness is not None and modes != {ColorMode.ONOFF}:
            self._attr_brightness = (
                max(1, round(brightness * 255 / 100)) if brightness > 0 else None
            )

        colortemp = _int_value(values.get("colortemp"))
        if colortemp is not None and ColorMode.COLOR_TEMP in modes:
            colortemp = min(max(colortemp, 0), 100)
            self._attr_color_temp_kelvin = round(2700 + colortemp * (6500 - 2700) / 100)

        rgb = tuple(_int_value(values.get(name)) for name in ("red", "green", "blue"))
        if ColorMode.RGB in modes and None not in rgb:
            self._attr_rgb_color = rgb

        if ColorMode.RGB in modes and ColorMode.COLOR_TEMP in modes:
            if self._attr_rgb_color in (None, (0, 0, 0)):
                self._attr_color_mode = ColorMode.COLOR_TEMP
            else:
                self._attr_color_mode = ColorMode.RGB
        return True

    async def async_turn_on(self, **kwargs):
        """开启设备"""
        _LOGGER.debug('controlProp:')
        _LOGGER.debug(kwargs)

        res_state = await control_req(self, 'on', "ON")
        if res_state == 0:
            self._is_on = True
            self._attr_is_on = True

        for key, value in kwargs.items():
            _LOGGER.debug(key)
            _LOGGER.debug(value)
            if key == ColorMode.COLOR_TEMP:
                # HA versions before 2026 may include the legacy mired value
                # together with color_temp_kelvin. Only process Kelvin.
                continue
            requested_value = value
            if key == ATTR_BRIGHTNESS:
                value = math.ceil((value / 255) * 100)
            if key == ATTR_COLOR_TEMP_KELVIN:
                value = math.ceil((value - 2700) / (6500 - 2700) * 100)

            prop_state = await control_req(self, key, value)
            if prop_state != 0:
                continue

            if key == ATTR_BRIGHTNESS:
                self._attr_brightness = requested_value
            elif key == ATTR_COLOR_TEMP_KELVIN:
                self._attr_color_temp_kelvin = requested_value
                self._attr_color_mode = ColorMode.COLOR_TEMP
            elif key == ATTR_RGB_COLOR:
                self._attr_rgb_color = requested_value
                self._attr_color_mode = ColorMode.RGB

    async def async_turn_off(self, **kwargs):
        """关闭设备"""
        _LOGGER.debug('controlProp,%s', kwargs)
        self._is_on = False
        self._attr_is_on = False

        res_state = await control_req(self, 'off', "OFF")
        if res_state == 0:
            self._is_on = False
            self._attr_is_on = False

    async def async_remove(self):
        """Clean up the entity when it is removed from Home Assistant."""
        print(f"Removing entity {self.entity_id}")
        await super().async_remove()

    @property
    def is_on(self):
        """Return if the light is on."""
        return self._attr_is_on


def _int_value(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
