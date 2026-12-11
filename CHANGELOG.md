```markdown
# CHANGELOG

## v1.2.2
### Fixed
- Lights no longer show as on after Home Assistant or the integration reloads. On setup each light now asks the cloud for its current state and shows it, and stays unknown until a real state is reported, instead of using the online status as the power state.
- The cloud access token is no longer written to the debug log.

## v1.2.1
### Fixed
- Fixed the integration failing to set up on newer Home Assistant releases because `UnitOfTemperature` could no longer be imported from the climate component.
- Removed the duplicate `version` key from `manifest.json`.

## v1.2.0
### Added
- HACS compatibility fixes
- Proper GitHub repository configuration
### Changed
- Improved manifest.json configuration
- Updated all repository references
- Improved docstrings and code quality
### Fixed
- Removed duplicate imports
- Fixed error handling in async functions
- Translated all Chinese comments to English

## v1.1.0
### Changed
- Updated light color modes for Home Assistant 2026.3 and newer.

### Fixed
- Fixed HACS installation by adding the required repository metadata.
- Fixed light entity validation for supported and active color modes.
- Refresh cloud credentials before discovering devices during startup.

## v1.0.0
### Added
- Initial release.
