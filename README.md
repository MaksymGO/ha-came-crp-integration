[![Stand With Ukraine](https://raw.githubusercontent.com/vshymanskyy/StandWithUkraine/main/banner-direct-team.svg)](https://stand-with-ukraine.pp.ua)

# CAME CRP Home Assistant integration

Custom Home Assistant integration for CAME gate controllers that communicate
over the CAME Remote Protocol (CRP).

![CAME+ CRP integration logo](custom_components/came_crp/brand/logo.png)

## Development status

The current `develop` branch supports gate control, controller settings, and diagnostics. It supports local serial URLs, raw TCP serial bridges, and ESPHome
`serial_proxy` URLs through `serialx`. Auto-detect builds base profiles for
recognized CRPServices class/board pairs and exposes only the safe commands
declared for each model. ZN7 and ZBX7N have narrow overrides for physically
verified behavior; identities absent from the catalogue remain
diagnostics-only.

Regenerate the bundled catalogue after updating the raw XML with
`python scripts/generate_crpservices_catalog.py`.

Device information displays manufacturer CAME, discovered model, firmware
version, and hardware revision. Model and firmware are not separate sensor
entities; their earlier entity registry entries are retired on reload. No serial
number is requested or exposed.

Diagnostics include a current controller error binary sensor (with the numeric
error code as an attribute), the opening maneuver counter, and error history.
History summarizes repeated codes, for example `E8 ×4; E14 ×4`; its `error_codes`
and `errors` attributes preserve the stored list and repetitions. There are no
timestamps in the known history response, so chronology is not inferred.
An empty successful history is `No errors`; unsupported/missing data is
unavailable. The binary sensor reflects only the current error, not history.

INFORMATION is read at connection time even for a manually selected model. Each
poll reads AUTOMATION, ERROR_CODE, MANEUVERS, and ERRORS_LIST. Missing or unsupported
diagnostic values are unavailable, never assumed to be zero.

These fields were verified against read-only responses from a physical ZBX7N:
firmware 1.3.4, hardware revision 1, current error 0, and 1374 opening maneuvers.
Firmware byte order and the opening counter layout follow the SetUp Pro decoder;
no motion commands or register writes are issued by diagnostics.

For ZBX7N, a gate cover provides Open, Close and Stop. AUTOMATION replies drive
its state: `10` open, `11` closed, `12` partially open, `13` stopped,
`20` opening, `21` closing, and `22` partially opening. A separate gate state
sensor preserves all these distinctions, including stopped and unknown states.
The `Position` sensor reads the percentage byte from the ZBX7N AUTOMATION reply.
The controller encoder function (F11) must be enabled for percentage values to be
reported; with F11 disabled, position may be unavailable. The controller reports 99
at the fully open endpoint, so that state is normalized to 100%; closed is 0%. During
motion, valid 0?100 values are exposed. The cover itself reports position only at
confirmed endpoints. A stopped gate has unknown cover state; `gate_state` remains
`stopped`.

Configuration entities are hidden by default. Enable **Show configuration
entities** in setup or reconfigure to show the settings mapped for the selected
or auto-detected controller. See the [per-controller settings map](docs/controller-settings.md).
The current map includes F11 encoder selection, F19/F20 auto-close times, and
F21 pre-flash on profiles whose model data defines these one-byte registers.
Their limits are read from the controller. Changes require a stationary gate,
are sent once, and are verified by reading the value back.
The configuration button **Calibrate gate** is available only for profiles whose
CRPServices model data lists calibration. It requires a confirmed closed state
and may move the gate.

The configuration select **Opening direction (F54)** reads register 54 and writes
it only when selected: left = 0, right = 1, viewed **from inside the property
looking out**. This changes the controller setting; it is not software inversion.
Direction changes require a fresh stationary state and are verified by readback.
The controller's correctly configured F54 governs direction; commands and states
are not swapped according to its value.

For profiles that list register 36, **Partial opening (F36)** reads the current
percentage and the allowed range from the controller. The verified ZBX7N reports
a range of 10% to 80%. Changes are available only while the gate is stationary,
are checked against the freshly read range, sent once, and verified by reading
F36 back from the controller.

The **Partial open** button uses CRP command `10 04` (`OPEN_PARTIAL`) and is
offered for every controller whose CRPServices profile lists command ID 4. The
button requires the gate to be closed or stopped when its state is decoded; the
command is sent once and is not retried. ZBX7N is physically verified. The
support table and CRP protocol findings are documented in
[`docs/crp-protocol.md`](docs/crp-protocol.md); the other listed models are
based on CAME's model table and have not been physically tested yet. The button
uses the controller's saved partial-open configuration; only ZBX7N currently
exposes F36 as a configurable percentage.

The setup and reconfigure forms offer **Allow commands without controller state**,
off by default. When enabled, control entities stay available while the serial
stream is open even if valid state replies are missing. Partial open may then be
sent without confirming that the gate is closed or stopped, so use this only if
you accept that the gate position is unknown.

State polling defaults to every 5 seconds and can be set to 1, 2, 5, or 10 seconds, with an immediate refresh after a command. Serial connections default to 38400 baud.
Each command/write is sent once, without automatic retries. Acknowledgment means
the controller accepted a command, while subsequent state confirms movement.
Open/Close and endpoint/movement states were tested on a physical ZBX7N 1.3.4
with F54=1. Stop and the F54 write serializer were verified offline against the
original SetUp Pro codec; F54 writes have not been tested on physical hardware.
Unknown controller profiles expose diagnostics without gate controls.

See [`custom_components/came_crp/README.md`](custom_components/came_crp/README.md)
for transport examples.

## Local installation

Copy `custom_components/came_crp` into the Home Assistant configuration's
`custom_components` directory, restart Home Assistant, then add **CAME CRP
Gate** from Settings → Devices & services.

## Release policy

Development happens on `develop`. Changes are merged into `main` through pull
requests. Pull request titles targeting `main` are checked and must use one of
these Conventional Commit types, with an optional scope:

- `fix: ...` creates a patch release.
- `feat: ...` creates a minor release.
- `docs: ...`, `style: ...`, `refactor: ...`, `perf: ...`, `test: ...`,
  `build: ...`, `ci: ...`, `chore: ...`, and `revert: ...` are also accepted.
- `feat!: ...` or a `BREAKING CHANGE:` footer marks a breaking change.

Require the `CI / pr-title` status check in the `main` branch ruleset or branch
protection settings. A failing check only blocks merging when GitHub requires
that status check.

Release Please opens a release pull request against `main`, updating
`CHANGELOG.md`, `version.txt`, `.release-please-manifest.json`, and the version
in the integration manifest. Merging that release PR is the release approval
step; it creates a `vX.Y.Z` tag and GitHub Release with a ZIP containing the
installable integration. The starting version is `0.1.0`. Changes pushed to
`develop` do not release automatically.

The release workflow uses the `RELEASE_PLEASE_TOKEN` repository secret so CI
can run automatically on release pull requests created by Release Please. Set
it to a fine-grained GitHub token with repository access and **Contents: Read
and write** plus **Pull requests: Read and write** permissions.

### Prerelease builds

To publish a beta without changing the stable release stream, first merge the
candidate code into `develop`. Create a temporary branch named
`prerelease/<version>` from that commit, for example
`prerelease/0.8.0-beta.1`. On that branch, set the version in
`custom_components/came_crp/manifest.json`, `version.txt`, and
`.release-please-manifest.json` to the same value, such as `0.8.0-beta.1`.
Push the branch, then run **Prerelease** from Actions with that branch selected
and the matching version entered. Accepted formats are `X.Y.Z-alpha.N`,
`X.Y.Z-beta.N`, and `X.Y.Z-rc.N`.

The workflow runs CI, verifies the branch and version metadata, rejects an
existing tag, packages the integration, then creates a GitHub Release marked as
a prerelease with the ZIP asset. Keep this temporary branch separate from
`main`; do not merge its prerelease version metadata into the stable release
stream. Start the next candidate from the updated `develop` branch with the next
prerelease number. The regular Release Please workflow on `main` continues to
create stable `vX.Y.Z` releases.

To have HACS offer later prereleases as updates, enable the repository's
pre-release switch in HACS; HACS disables this switch by default. See the
[HACS switch documentation](https://www.hacs.dev/docs/use/entities/switch/).

Use the `develop` branch for manual installation during development. Use a
GitHub Release or HACS after the first release from `main`.

The integration artwork lives in `custom_components/came_crp/brand/` and is
served locally by Home Assistant 2026.3 and newer.
