# Controller settings

Configuration entities are hidden by default. Enable **Show configuration
entities** in the integration setup or reconfiguration flow to expose settings
mapped for the selected or auto-detected controller profile. Writable settings
are only offered when the controller returns the value and its bounds.

| Controller | F11 encoder | F19 auto-close | F20 partial auto-close | F21 pre-flash | F36 partial opening | F54 direction |
| --- | --- | --- | --- | --- | --- | --- |
| ZBKE | — | Yes | Yes | Yes | Yes | — |
| ZN7 | Yes | Yes | Yes | Yes | Yes | Yes |
| ZN7V | Yes | Yes | Yes | Yes | Yes | Yes |
| ZBKN | — | Yes | Yes | Yes | — | Yes |
| ZN8 | Yes | Yes | Yes | Yes | Yes | Yes |
| ZM3 | — | — | — | Yes | — | — |
| ZL65 | Yes | Yes | Yes | Yes | Yes | — |
| ZLJ24 | — | — | — | Yes | — | — |
| ZL57 | — | Yes | Yes | Yes | Yes | — |
| ZLB30B | — | Yes | — | Yes | — | Yes |
| ZVL2 | — | — | — | — | Yes | — |
| ZBX7N | Yes | Yes | Yes | Yes | Yes | Yes |

The **Calibrate gate** configuration button is exposed for every profile whose
CRPServices `AllowedCommands` includes command ID 1 (`calibrate`); ZBKN does not
list it. The button is available only with a fresh `closed` state and sends
action `10 01` once. Calibration may move the gate and has not been physically
verified through this integration.

F11 is a select with model-specific raw values; F19, F20, and F21 are numeric
controls whose minimum and maximum come from the controller. Their units are
not labeled because CRPServices uses model-specific control definitions. F36
also uses controller-reported bounds; the XML ranges are documented here only
as a reference. F54 uses ControlItem 302 and values 0 and 1 on mapped models.

The map is based on model-specific register declarations in
[`CRPServices_data_2.8.3.xml`](CRPServices_data_2.8.3.xml). It is not a claim that
every firmware revision or write has been physically tested. A setting is
written once while the gate is stationary and success is decided by reading the
value back. An ambiguous write is never retried automatically. Multi-byte
registers are excluded until the integration supports their encoding; in
particular, ZM3 and ZLJ24 F19 are two-byte settings, and ZLJ24 F20 is an engine
count rather than partial auto-close time.

F36 XML ranges include 20–80 for ZBKE (ControlItem 123), 10–80 for several
profiles (ControlItem 122), 10–100 for ZN8 (ControlItem 42), and 10–50 for ZVL2
(ControlItem 248). A ZN7 tester reported 10–100 on firmware 2.6.4, which is why
the runtime controller range takes precedence. ZLJ24 register 36 is an opening
delay, not partial-opening percentage.
