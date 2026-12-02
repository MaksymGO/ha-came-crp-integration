# Test contribution guide

Read the repository-level `AGENTS.md` before changing tests.

- Put protocol, model-detection, decoding, and entity behavior tests under
  `tests/unit/` unless a separate integration-test layer is introduced.
- Add tests for every controller profile: recognized class/board pairs should
  select the intended profile; unknown signatures should stay generic.
- Verify capabilities independently. A profile with only `partial_open` must
  expose the button but not the full gate cover or unsupported settings.
- Test command guards and ensure a timeout never causes a second motion command
  or register write.
- Use the official `pytest-homeassistant` fixtures and real Home Assistant
  classes. Mock the integration's I/O boundary instead of fabricating
  Home Assistant modules or entity classes.
- Keep tests deterministic and offline; hardware interaction belongs in a
  separate, explicitly authorized manual procedure.
- When changing fixtures, preserve cases for missing responses, unknown values,
  unsupported registers, and malformed frames.
