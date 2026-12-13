# CAME CRP protocol notes

This document records the CRP framing and command mapping recovered from the
ZBX7N firmware, CAME CRPServices model data, SetUp Pro code, and the physical
ZBX7N capture. CRP has more than one observed packet profile; do not assume that
all byte-level details apply to every CAME controller or transport.

## Frame envelope

The observed packet envelope starts with `C2` and ends with `C3`. Reserved bytes
inside the frame are escaped:

| Data byte | Encoded bytes |
|---|---|
| `C2` | `DB D2` |
| `C3` | `DB D3` |
| `DB` | `DB DD` |

After unescaping, the ZBX7N/RBE4Manager frame layout is:

```text
FLAGS X SRC_TYPE SRC_ADDR DST_TYPE DST_ADDR SEQ HEADER_CHECKSUM
PAYLOAD_LENGTH [ITEM_LENGTH COMMAND ARGUMENTS...]... CHECKSUM_H CHECKSUM_L
```

The header checksum is the two's-complement of the sum of the first seven
unescaped bytes, so the sum through `HEADER_CHECKSUM` is zero modulo 256. The
payload length counts all length-prefixed command items. Each item has its own
length byte. The trailing checksum for the ZBX7N/RBE4Manager profile is
CRC-16/A001, initialized to zero, with no final XOR and a big-endian trailer.
Calculate checksums before escaping.

The `X` byte's meaning is not established. Sender/recipient identifiers and
flags depend on the packet profile. Two request headers have been observed for
ZBX7N:

| Profile | Request header example | Evidence |
|---|---|---|
| Addressed client | `E0 00 13 05 01 <address> <seq>` | Used by the integration transport and verified ZBX7N firmware analysis |
| SetUp Pro direct request | `A0 00 CA FE 01 <address> <seq>` | Produced matching responses from the physical ZBX7N over the TCP-UART bridge |

In a response, source and recipient fields are reversed and the reply flag is
set (for example, `20` in the observed ZBX7N reply). A TCP bridge carries the
serial bytes as a stream; TCP read boundaries do not mark CRP frames.

The Android SetUp serializer has also been found to use an additive 16-bit
trailer in its CRP packet implementation. That is a separate observed variant;
it must not be substituted for CRC-16/A001 without confirming the target
controller's dialect. CRP traffic seen as `02 55 AA ... 03` in a parallel-mode
capture is another unresolved format and is not decoded here.

## Command items

The ZBX7N/SetUp Pro command items recovered from firmware and serializer code
include:

| Operation | Command item | Meaning |
|---|---|---|
| NOP | `01 00` | No operation |
| Stop | `01 01` | Stop motion |
| Read state | `02 03 <type>` | Read a state category |
| Action | `02 10 <id>` | Run an action ID |
| Read register | `03 20 <register-hi> <register-lo>` | Read a 16-bit register address |
| Write register | `04 21 <register-hi> <register-lo> <value>` | Write a one-byte register value |

For partial opening, action ID `4` maps to the two-byte command body `10 04`;
its length-prefixed item is `02 10 04`. A physical ZBX7N transaction sent this
command once and received acknowledgement `10 00`; the controller then reported
partial opening. The physical gate also partially opened. The later state reply
was inconsistent with that observed physical position, so the acknowledgement
and movement are stronger evidence of command operation than that later state
sample.

Example from the physical transaction (sequence and checksums are specific to
that request):

```text
TX C2 A0 00 CA FE 01 01 F3 A3 03 02 10 04 E8 42 C3
RX C2 20 00 01 01 CA FE F3 23 03 02 10 00 4A 33 C3
```

## Models whose CRPServices table permits partial opening

The table below is derived from the `AllowedCommands` entries in CAME
CRPServices model data version 2.8.3. Every listed model has command ID `4`
(`openpartial`). Class and board IDs are taken from the same model definitions
and are the values returned in the `INFORMATION` response after `03 00 10`.

| Controller | Automation class | Board ID | Partial command listed |
|---|---:|---:|---|
| ZBKE | 1 | 1 | Yes |
| ZN7 | 1 | 2 | Yes |
| ZN7V | 1 | 3 | Yes |
| ZBX7N | 1 | 4 | Yes |
| ZBKN | 1 | 5 | Yes |
| ZN8 | 1 | 6 | Yes |
| ZLJ24 | 2 | 1 | Yes |
| ZM3 | 2 | 2 | Yes |
| ZL65 | 2 | 3 | Yes |
| ZL57 | 3 | 1 | Yes |
| ZLB30B | 4 | 5 | Yes |
| ZVL2 | 51 | 1 | Yes |

The integration offers the **Partial open** button for these detected or
manually selected profiles. For ZN7, the full motion map below is also declared
in CRPServices; the remaining profiles in this list expose only partial opening
until their other controls are mapped. The table documents declared support,
not physical testing of every model.

### ZN7 motion commands

The ZN7 entry is automation class `1`, board ID `2`. Its `AllowedCommands`
contains IDs `3`, `4`, `5`, and `129`: `opentotal`, `openpartial`, `close`,
and `stop`. The CRPServices command enum and action encoding map these to:

| Integration action | CRPServices ID | Command item |
|---|---:|---|
| Open | 3 | `10 03` |
| Partial open | 4 | `10 04` |
| Close | 5 | `10 05` |
| Stop | 129 | `10 81` |

ID `2` (`open`, `10 02`) is not in ZN7's `AllowedCommands`, so the profile
does not use it. This is a static mapping from CRPServices 2.8.3; it is not a
physical validation of every command on every ZN7 firmware version. ZBX7N
retains its separately validated command map. A community user has physically
reported that `10 04` causes a ZN7 to partially open; the response path and the
other ZN7 actions still need independent validation. See [forum post 56](https://community.home-assistant.io/t/came-za3-gate-controller-with-esphome/196749/56).

The ZBX7N register F36 controls its configured partial travel and is exposed as
a separate 10–80% setting. The ZN7 CRPServices map also declares register 36
(`zn7_pedestriancourse`, firmware 2.0.0 and later); its reported value bounds
are read from the controller. The button sends the controller's configured
partial-open action; it does not write F36 and does not require an F36 register
mapping on other models.

`OPEN_PEDESTRIAN` (application command ID `64`, or `10 40` as an action item) is
a distinct command from `OPEN_PARTIAL` (ID `4`, `10 04`). The model table lists
ID 64 for ZL65; this integration does not currently expose that separate action.

## State and register notes

The global SetUp Pro state enum includes opened (`16`), closed (`17`),
part-opened (`18`), stopped (`19`), opening (`32`), closing (`33`), and
part-opening (`34`). ZBX7N AUTOMATION replies use these values as `0x10`, `0x11`,
`0x12`, `0x13`, `0x20`, `0x21`, and `0x22` respectively. This decoding and the position
byte have been validated against ZBX7N; other profile state behavior still
needs physical confirmation.

ZBX7N register reads return a length-prefixed response containing status,
register ID, metadata, minimum, maximum, and current value. For the one-byte
register response used here, minimum and maximum are bytes 7 and 8 of the command
body, and the current value is byte 9 (one-based positions). A live F36 read
reported minimum `0x0A` (10%), maximum `0x50` (80%), and current value `0x14`
(20%). The integration reads these bounds from the controller for each poll and
again before a write; the number entity uses the reported bounds and rejects
values outside them. Register names and meanings are model-specific. F36 and F54
interpretations must not be applied to other boards without their own mapping.

## ZN7 through the RSE socket

A Home Assistant Community user reports a working ZN7 connection by wiring an
ESP32 to the controller's RSE socket with the separate 002RSE 485 interface
card absent, and reports using the same CRP addresses as ZBX7N. This supports
ZN7 transport compatibility as a user-reported result. It does not establish
that the ZN7 and ZBX7N have identical `INFORMATION` identity, packet dialect,
state decoding, registers, or all command support. The integration must still
use the controller identity and CRPServices model profile.

The forum report and its RSE connector image are documented in
[`zn7-direct-rse-connector.md`](zn7-direct-rse-connector.md). The image is a
pinout reference, not proof of safe direct 3.3 V GPIO compatibility. Confirm
signal type and voltage for the exact board before wiring.

## Evidence and limits

- The CRPServices 2.8.3 `AllowedCommands` model table establishes which models
  declare command ID 4.
- The SetUp Pro command enum names ID 4 `OPEN_PARTIAL`; the action builder uses
  operation `10` followed by the action ID.
- ZBX7N firmware analysis confirms the action command format and CRC-16/A001
  frame profile.
- A live ZBX7N transaction confirms `10 04` is acknowledged and physically
  partially opens that gate.
- Equivalent physical tests have not been performed for the other listed models.
- Packet flags, addressing, checksums and state/register formats must be
  validated for each CRP interface and controller family before adding further
  behavior.
