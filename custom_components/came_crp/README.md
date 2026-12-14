# CAME CRP for Home Assistant — prototype

The CAME logo and icon assets are in `brand/`. Home Assistant 2026.3 and newer
loads custom integration artwork from this folder.

This is the first integration scaffold, intended to live in the GitHub project
`MaksymGO/ha-came-crp-integration`. The linked GitHub repository was not
available to this workspace, so the files currently live under this research
workspace's `custom_components/came_crp/` directory.

## Current scope

- Shared CRP frame encoder/decoder for the researched `E0` / CRC-16/A001 frame
  variant, including C2/C3 escaping and streaming frame extraction.
- `serialx` stream transport: local serial device, raw TCP bridge (including
  EW11 or ESPHome `uart_tcp`), and ESPHome `serial_proxy` selected through
  Home Assistant.
- A two-step configuration form with controller model/address before connection
  type-specific fields. The Home Assistant serial-port selector lists local
  serial ports and ESPHome serial proxies; both use the selected baud rate. Raw
  TCP accepts a serial URL. The selected endpoint is stored in Home Assistant's
  standard `port` field so the Serial panel can attribute the port to this entry.
- The setup and reconfigure forms include an optional `Debug sensors` checkbox.
  It is off by default; when enabled, it adds raw state, last valid frame, last
  transmitted/received frames, decoded commands, and invalid-frame sensors.
- The setup and reconfigure forms include `Allow commands without controller
  state`, off by default. When enabled, gate controls remain available while
  the serial stream is open with no valid state reply. Partial open can then be
  sent without confirming a closed or stopped state; the gate position is
  unknown, so enable this only when that behavior is acceptable.
- With `Debug sensors` enabled, the **Raw CRP command** text entity accepts a
  command payload in hexadecimal (for example, `10 04`). Setting the text value
  sends that command item once, wrapped in a CRP frame. Enter command bytes only,
  not a complete CRP frame. Its `last_result` attribute reports whether a reply
  arrived. A missing reply does not prove the controller ignored the command;
  the integration will not retry it, so check the gate before sending it again.
- The setup and reconfigure forms include `Allow commands without controller
  state`, off by default. When enabled, gate controls remain available while
  the serial stream is open with no valid state reply. Partial open can then be
  sent without confirming a closed or stopped state; the gate position is
  unknown, so enable this only when that behavior is acceptable.
- Startup INFORMATION query (`03 10`) for all configurations, followed by
  automation, diagnostic, and F54 polling.
- Diagnostic sensors expose raw replies and invalid frame counts.
- ZBX7N is the first full gate-control profile. The CRPServices command table
  identifies additional models that support partial opening; those profiles
  expose only that action until their other controls are validated.

Model detection uses the INFORMATION reply. An offline ZBX7N emulator returned
`03 00 10 01 04 ...`, so that class/board signature is recognized as a
**provisional ZBX7N candidate**. It has not yet been confirmed on multiple
physical controller models. Unknown signatures stay Generic CRP and are exposed
as raw bytes so model profiles can be added without changing the shared
transport or framing layer.

## Gate control and direction

ZN7 and ZBX7N expose covers with model-specific motion commands. On ZN7,
Open is `10 03`, Close is `10 05`, Stop is `01`, and Partial open is `10 04`.
On ZBX7N, Open is `10 02`, Close is `10 05`, Stop is `01`, and Partial open
is `10 04`. ZN7 `10 81` is acknowledged by the tested firmware but does not
stop motion. Gate state comes from AUTOMATION replies, not command
acknowledgments. A separate enum sensor includes stopped/partial states.
The `Position` sensor exposes the percentage byte in the AUTOMATION reply for
both profiles when the controller encoder function (F11) is enabled.

With **Auto-detect**, the integration matches the INFORMATION class/board pair
against a generated catalogue of CRPServices 2.8.3. Recognized controllers get
the safe motion commands declared for that model and supported register/input
metadata; models absent from the catalogue remain diagnostics-only. ZN7 and
ZBX7N apply explicit overrides for their tested command and position behavior.
The controller encoder function (F11) must be enabled for percentage values to be
reported; with F11 disabled, position may be unavailable. Open endpoint value 99 is
normalized to 100%, and closed is 0%. During movement, valid 0?100 values are
reported. The cover reports position only at confirmed endpoints. A stopped gate has
unknown cover state, with `gate_state: stopped`. The polling interval is configurable (1, 2, 5, or 10 seconds; default 5). Serial connections default to 38400 baud.

Configuration entities are hidden by default. Enable **Show configuration
entities** in setup or reconfigure to show settings mapped for the selected or
auto-detected controller; see the [controller settings map](../../docs/controller-settings.md).
Mapped profiles may also expose F11 encoder selection and F19/F20/F21 settings.
The integration uses the controller-reported ranges, only writes while the gate
is stationary, verifies each value by reading it back, and never retries a write.
Profiles that list the CRPServices calibration command also expose a **Calibrate
gate** button here. It requires a confirmed closed state, may move the gate, and
has not been physically verified through this integration.

Polling tolerates a missing or malformed reply to an individual read and continues
the cycle. The integration keeps the last valid value for up to 15 seconds, or
twice the configured polling interval if that is longer, and exposes a freshness
flag and age where applicable. After that period, state values become unknown.
Gate commands and configuration writes require a newly read gate state before
they are sent; cached state is never used to authorize an action. The optional
**Allow commands without state** setting bypasses that check explicitly. Safety
input entities become unavailable as soon as their live read is missed, so an
old clear/blocked value cannot be mistaken for a current reading.

The opening direction select reads and writes F54 (register 54): 0 left, 1 right,
viewed from inside the property looking out. It changes the actual controller
setting, checks a fresh stationary state, and verifies the write by readback.
Commands and register writes are never automatically retried. Loading/reloading
this integration does not move the gate or write any setting.

For controller profiles that list register 36, the **Partial opening (F36)** number
entity reads and sets the value in percent. The verified ZBX7N uses a range of 10–80%.
Changes require a stationary gate, are sent once, and are verified by reading F36
back. Profiles without F36 do not expose the entity.

The **Partial open** button sends `10 04` (`OPEN_PARTIAL`) for every controller
whose CRPServices profile lists command ID 4. It invokes the controller's saved
partial travel setting and does not require F36 to be mapped by the integration.
Only ZBX7N has been physically tested so far; see [the CRP protocol and model
table](../../docs/crp-protocol.md).

Open/Close and states were physically verified on ZBX7N 1.3.4 with F54=1.
Stop and direction write encoding were checked with the original SetUp Pro codec
offline; physical testing of those two operations is pending. Unknown controllers
remain diagnostics-only. Other CRP framing variants are not assumed compatible.

## Transport URL examples

```text
socket://192.168.1.10:4001                       raw TCP serial bridge
```

Choose a local UART or ESPHome serial proxy from Home Assistant's serial-port
selector. Home Assistant supplies the ESPHome API connection and its existing
encryption credentials. Raw TCP transports do not change UART settings remotely;
configure baud/framing on the bridge to match the controller.

Existing entries using a direct `esphome://` URL remain supported by `serialx`,
but must include `noise_psk` in the URL when ESPHome API encryption is enabled.

`uart_tcp` and `tcp_uart` are different ESPHome components. The former exposes
a physical UART over TCP; the latter maps a TCP connection to a virtual UART.
Both can be used as raw TCP endpoints if their server/client roles are set up
accordingly.

## Installation for development

Copy `custom_components/came_crp` into the Home Assistant configuration's
`custom_components` directory, restart Home Assistant, then add **CAME CRP
Gate** from Settings → Devices & services.
