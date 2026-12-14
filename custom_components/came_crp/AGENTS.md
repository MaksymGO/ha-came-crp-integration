# Integration implementation guide

Read the repository-level `AGENTS.md` first. These notes apply to
`custom_components/came_crp/`.

## Architecture

- `protocol.py` owns CRP framing, escaping, checksums, and frame parsing. Do not
  add controller-specific state/register assumptions there.
- `transport.py` owns serial/TCP/ESPHome stream handling. TCP read boundaries
  are not CRP packet boundaries.
- `models.py` owns controller identity, per-board register maps, and per-board
  command capabilities. Match auto-detection using the `INFORMATION` class and
  board IDs.
- `coordinator.py` serializes polling and controller operations. Commands and
  writes must be sent once, with no automatic retry after an ambiguous timeout.
- Platform files (`cover.py`, `button.py`, `number.py`, `select.py`, sensors)
  expose only capabilities explicitly enabled by the selected/detected model.

## Controller profiles

- Keep manually selected `generic` diagnostics-only. In Auto-detect mode, use
  the generated CRPServices catalogue as the base profile when the INFORMATION
  class/board identity exists in the XML catalogue; use `generic` only when no
  XML identity matches.
- Build safe motion commands from that model's active `AllowedCommands` entries
  (`opentotal`/`open`, `openpartial`, `close`, `stop`). Never expose reset,
  factory, counter-reset, or other commands through gate controls. A cover needs
  mapped Open and Close; expose Stop only when mapped. Keep explicit profile
  overrides for physically confirmed deviations, including ZN7 and ZBX7N.
- Add settings only through the model-specific `configuration_settings` map,
  based on that board's CRPServices register map. A register number alone does
  not establish its meaning: for example, ZLJ24 register 36 is an opening delay,
  not partial-opening percentage. Prefer controller-reported ranges and keep
  physical verification status separate from static XML support.
- The partial-open action is `10 04`. It uses the controller's own partial
  travel configuration; do not make F36 a prerequisite for other boards unless
  their protocol evidence requires it.
- `OPEN_PEDESTRIAN` is a separate action (`10 40`). Do not map it to the
  `Partial open` button.
- Preserve the stationary-state guard when state is decodable. Unknown state
  must not be represented as an endpoint or as confirmed movement.

## Home Assistant behavior

- Keep entity unique IDs stable across releases.
- Gate state, cover position, and stopped-state semantics are separate. Do not
  infer a position from travel time or from an acknowledgement.
- A command acknowledgement is not proof of a completed movement. Refresh state
  after a command and surface unknown/unavailable data honestly.
- Add entity translations to both `strings.json` and `translations/en.json`.
- Follow existing coordinator locking for commands and settings. For setting
  writes, retain read-back verification and never retry an ambiguous write.

## Validation

Add or update focused tests for profile detection, capability exposure, command
encoding, guard behavior, and entity availability when those areas change.
Run the repository's Ruff checks and unit suite when asked to validate changes.
