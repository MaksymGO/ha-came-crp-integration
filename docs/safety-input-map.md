# CRP safety-input map

This map covers every controller profile currently recognized by the
integration. It combines CAME `CRPServices_data_2.8.3.xml` with static analysis
of the bundled SetUp Pro transport code. It is protocol/model-data evidence;
physical status polarity has only been checked for ZBX7N CX.

## Live status format

SetUp Pro requests state category `0x06` (`SAFETY_INPUTS`). Its response
contains three bytes in this order:

| Response byte | Category | Positions |
|---:|---|---|
| 0 | WIRED | STOP, CX, CY, CZ, CK |
| 1 | RIO | ED1, ED2, PH3, PH4 |
| 2 | BUS | B1–B8 |

Each position is a bit in that category byte. SetUp Pro maps a set bit to
`State = 1` and a clear bit to `State = 0`. For the tested ZBX7N, CX is bit 1:
the bit changed from 0 to 1 when the photocell beam was blocked. That polarity
must not be assumed for other inputs or controller profiles without a physical
check.

## Model capability masks

`SafetyInputs.EnableMask` is a 24-bit capability mask, decoded little-endian by
SetUp Pro into WIRED, RIO, and BUS bytes. It identifies positions to query; it
does not say which functions are currently assigned. Function assignment is
read separately from the per-input configuration registers in the next table.

| Profile | CRP class/board | EnableMask | WIRED positions | RIO positions | BUS positions |
|---|---:|---:|---|---|---|
| ZBKE | 1/1 | `0x000F0F` | STOP, CX, CY, CZ | ED1, ED2, PH3, PH4 | — |
| ZN7 | 1/2 | `0x000F07` | STOP, CX, CY | ED1, ED2, PH3, PH4 | — |
| ZN7V | 1/3 | `0x000F07` | STOP, CX, CY | ED1, ED2, PH3, PH4 | — |
| ZBX7N | 1/4 | `0x000F07` | STOP, CX, CY | ED1, ED2, PH3, PH4 | — |
| ZBKN | 1/5 | `0x000F07` | STOP, CX, CY | ED1, ED2, PH3, PH4 | — |
| ZN8 | 1/6 | `0x000F1F` | STOP, CX, CY, CZ, CK | ED1, ED2, PH3, PH4 | — |
| ZLB30B | 4/5 | `0x00000F` | STOP, CX, CY, CZ | — | — |
| ZM3 | 2/2 | `0x00000F` | STOP, CX, CY, CZ | — | — |
| ZL65 | 2/3 | `0x000F07` | STOP, CX, CY | ED1, ED2, PH3, PH4 | — |
| ZLJ24 | 2/1 | `0x00000F` | STOP, CX, CY, CZ | — | — |
| ZL57 | 3/1 | `0x000F07` | STOP, CX, CY | ED1, ED2, PH3, PH4 | — |
| ZVL2 | 51/1 | `0x000002` | CX | — | — |

The category bytes correspond to the low-to-high bytes of the integer mask. For
example, `0x000F07` means WIRED `0x07`, RIO `0x0F`, BUS `0x00`.

## Configuration-register map

These CRP register IDs identify the function configured for each named input.
SetUp Pro considers an input configured when the corresponding register value
is greater than zero. The value itself is model-specific and must be decoded
using that profile's `ControlItem`; it is not the live input state.

| Input | Status category/bit | Configuration register ID |
|---|---|---:|
| STOP | WIRED bit 0 | 1 |
| CX | WIRED bit 1 | 2 |
| CY | WIRED bit 2 | 3 |
| CZ | WIRED bit 3 | 4 |
| CK | WIRED bit 4 | 92 (ZN8 only in these profiles) |
| ED1 (RIO) | RIO bit 0 | 65 |
| ED2 (RIO) | RIO bit 1 | 66 |
| PH3 (RIO) | RIO bit 2 | 67 |
| PH4 (RIO) | RIO bit 3 | 68 |
| B1–B8 | BUS bits 0–7 | No supported profile advertises BUS positions in CRPServices 2.8.3 |

All mapped profiles except ZBKE have matching configuration registers for
their advertised positions in the XML. ZBKE advertises all four RIO positions
in `EnableMask`, but its CRPClass has no `_rioout1`–`_rioout4` register
definitions. Therefore the integration can read ZBKE's RIO status bits, but
cannot establish their configured/disabled state from this XML alone. Keep
those inputs unmapped for configuration-based entity creation until another
source resolves the discrepancy.

## Entity-creation guidance

1. Identify the profile by the CRP INFORMATION automation-class/board pair.
2. Read `SAFETY_INPUTS` and retain each response mask as a separate raw value.
3. For each set `EnableMask` position, read its profile's configuration
   register. Create a configured-input entity only when the register is
   available and its value is nonzero, matching SetUp Pro's logic.
4. Name an entity after the input (`CX`, `PH3`, and so on) until the profile's
   register value proves a specific function. Use a photocell label only when
   the configured function is identified; use `on = blocked/unsafe` only after
   that input's polarity is physically verified.
5. Treat missing or malformed status/configuration replies as unknown or
   unavailable, never as a clear beam.

The integration polls live status with its normal scan interval and refreshes
input-function registers every five minutes. Newly configured inputs are added
as entities after the next configuration refresh. An input that becomes
disabled is marked unavailable; its entity-registry entry remains so its stable
ID and history can be reused if the input is enabled again. The ZBX7N CX input
uses Home Assistant's Safety device class only while F2 is `4`, the function
and blocked-beam polarity verified on that controller. Other inputs remain
plain binary sensors until their function and polarity are validated.

The status mask and configuration register answer different questions:
the register says what function is assigned to an input; the bit says its
current electrical/logical state. Home Assistant polling is informational and
does not replace the controller's own safety circuitry.

## Evidence and limits

- Vendor capability masks, register IDs, and ControlItem references:
  `CRPServices_data_2.8.3.xml` (version 2.8.3, dated 2019-05-29).
- Category/position names, little-endian mask conversion, configuration reads,
  and `Enabled = register value > 0`: static SetUp Pro analysis in
  `../firmware_analysis/setuppro_transport.decompiled.js` and
  `../firmware_analysis/setuppro_constants.hasm`.
- Live query and physical CX polarity: ZBX7N only. Other models and input
  polarities require controller-specific validation.
