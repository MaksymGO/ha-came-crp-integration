# Repository contribution guide

## Project scope

This repository contains a Home Assistant custom integration for CAME CRP
controllers. Keep changes focused on the integration, its protocol evidence,
documentation, and tests. Read the relevant `AGENTS.md` in a subdirectory before
changing files there.

## Adding support for another controller

1. Identify the controller by its CRP `INFORMATION` response and the
   automation-class/board-ID pair. Do not identify hardware from a display name
   alone.
2. Check `docs/CRPServices_data_2.8.3.xml` and
   [`docs/crp-protocol.md`](docs/crp-protocol.md). Confirm the controller's
   active `AllowedCommands` entries and state which evidence comes from CAME's
   model data, firmware analysis, a simulator, or physical hardware.
3. Add only the capabilities supported by evidence for that model. A command
   listed for one board does not authorize the same command on every board.
4. In Auto-detect mode, use the generated CRPServices catalogue as the base
   profile for a matching class/board pair; apply explicit model overrides only
   for known deviations or unverified protocol details. Manually selected
   Generic remains diagnostics-only. Do not guess registers, state meanings,
   direction, position, or F36 behavior beyond the XML and integration support.
5. Update model detection, config-flow choices, translations, protocol docs,
   and focused tests together when adding a profile.

The command item `10 04` is `OPEN_PARTIAL` (command ID 4). It is distinct from
`OPEN_PEDESTRIAN` (ID 64, command item `10 40`). Do not treat these names or IDs
as interchangeable. The current partial-open support list is derived from the
CRPServices table; ZBX7N is the only listed model with a physical test recorded
so far.

## Safety and evidence

- Never send an unverified motion, reset, factory, or register-write command to
  a live controller without explicit user authorization.
- Before an authorized motion test, read the controller identity and current
  state. Send the action once, do not retry it after a timeout, and preserve the
  request, response, acknowledgement, and observed physical result separately.
- A protocol acknowledgement proves acceptance, not that the gate reached the
  expected physical position. Record inconsistent telemetry as such.
- Mark behavior as physically verified only when it was tested against the
  named board/firmware. Do not promote emulator or static-analysis evidence to
  physical validation.

## Repository conventions

- Preserve stable entity unique IDs and existing configuration-entry behavior.
- Keep user-facing strings in `strings.json` and `translations/en.json` in sync.
- Do not commit secrets, local captures, firmware images, or generated files
  unless they are explicitly part of the requested documentation/evidence.
- Use the existing Ruff configuration and unit-test harness. CI runs formatting,
  lint, and unit tests; add focused tests for new profile detection and behavior.
- Use Conventional Commit titles when preparing a commit, for example
  `feat: add ZN8 partial-open support`.
