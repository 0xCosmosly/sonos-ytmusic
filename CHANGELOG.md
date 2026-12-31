# Changelog

## 1.0.0 — 2026-12-30

### Added
- Multi-room Sonos discovery over SSDP and UPnP `ZoneGroupTopology` (with `device_description.xml` fallback).
- Room targeting with `on <room>` across playback and control commands, plus `speakers` / `discover` / `list` to inspect discovered zone names.
- Playback controls: `pause`, `stop`, `resume` / `unpause`, `next` / `skip`, `previous` / `prev`, `status` / `info`, and `volume <0-100>`.
- Detached background HTTP server daemon (`--serve-daemon` with PID tracking) so play commands return immediately without leaving a hanging process.
- Agent-agnostic `SKILL.md` metadata, prerequisites, and usage guide at version `1.0.0`.

### Changed
- Unified `AVTransport:1` and `RenderingControl:1` SOAP calls through a shared `soap_request` helper.
- Updated `README.md` with multi-room usage examples, new commands, FAQ for unmatched speaker names, and environment variable documentation.
- Prioritized explicit `on <room>` over `SONOS_IP`, and `SONOS_IP` over `SONOS_SPEAKER`.

### Fixed
- Sending an unmatched room name now exits with an error listing all discovered speakers instead of silently falling back to another room or `SONOS_IP`.
- Volume commands now target the named room's own IP while transport commands route to its group coordinator.
- Falls back to querying `ZoneGroupTopology` via `SONOS_IP` when SSDP discovery returns no speakers.
