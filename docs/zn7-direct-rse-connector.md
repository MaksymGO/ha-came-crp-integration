# CAME CRP through the RSE socket without the 002RSE card

## What the forum report confirms

A Home Assistant Community user reports that the CAME CRP integration works
with a **ZN7** after connecting an ESP32 to the controller's RSE board
connector, without installing the separate 485 expansion card. The user also
reports that ZN7 works with the same CRP addresses as ZBX7N. This is the
reported physical test; the connector pinout below is the common CAME RSE
socket pinout, not a ZN7-only pinout.

This distinguishes the controller's **RSE socket** from the optional **002RSE
plug-in interface card**. “Without the RSE card” here means the plug-in card is
absent; the controller's RSE socket is still used. The report is useful
physical-user evidence for ZN7 compatibility, but does not by itself document
the ESP32 firmware, electrical adapter, voltage levels, UART settings, or a
captured packet exchange. It is not a wiring specification for every board
that has an RSE socket.

## RSE connector pinout image

Per the supplied clarification, this pinout applies to CAME controllers using
this RSE connector; it is not limited to ZN7. The annotated photo was shared
in the forum discussion. The table transcribes its labels by column and row,
viewed in the same orientation as the photo. It does not assign standardized
pin numbers: confirm that the board has this matching connector and identify
its orientation before wiring.

![Annotated CAME controller RSE connector pinout](rse-connector-pinout.jpeg)

| Position in the photo | Left column | Right column |
|---|---|---|
| Top row | `NC` | `TX` |
| Second row | `DE?` | `RX` |
| Third row | `VCC 5V` | `GND` |
| Bottom row | `B` | `A` |

The `DE?` annotation itself includes a question mark, so its signal name and
function are unconfirmed. The forum post's short confirmation does not state
which adapter or level conversion was used in the pictured wiring.

## Known compatibility and addressing

The report says ZN7 works using the same CRP addresses as ZBX7N. This is
consistent with the profiles listed separately in CAME CRPServices 2.8.3:
ZN7 is automation class 1 / board ID 2, while ZBX7N is class 1 / board ID 4.
The shared addressing behavior should not be confused with identical
`INFORMATION` identity bytes or proof that every command/register mapping is
the same.

For integration setup, select/detect the actual controller model. The reported
address compatibility can guide ZN7 transport/protocol testing, while model
identity and capabilities must still be determined from the controller
`INFORMATION` response and the model table. See [CRP protocol notes](crp-protocol.md).

## Electrical and evidence limits

- The report confirms a successful user's setup, not the connector's signal
  voltage or the required interface circuit.
- `VCC 5V` is labeled as 5 V in the photo. Do not connect it to an ESP32 GPIO;
  check the ESP32 board's power requirements and the controller pin's capacity
  before considering it as a power source.
- The photo labels `TX` and `RX`, but does not establish their logic voltage or
  signal direction from the controller's perspective. Verify both before
  connecting ESP32 UART pins; ESP32 GPIO is not 5 V tolerant.
- `A` and `B` are the differential RS-485 pair. Do not wire them to UART TX/RX
  pins without an RS-485 transceiver.
- The photo provides no standard pin-1 numbering. Confirm connector orientation
  against the actual controller and this image before making a cable.
- Disconnect mains power and any backup battery before inserting or removing
  modules or attaching wiring. Follow the controller's installation manual.
- The pinout is presented as common to CAME boards with this RSE connector;
  do not apply it to a different connector or board revision based only on the
  model name.
- Treat the no-002RSE/ESP32 setup as user-reported. The forum post does not
  provide a captured TX/RX exchange or enough electrical details to reproduce
  the connection safely without verifying the exact board and interface.

## Sources

- [Home Assistant Community thread, post #48](https://community.home-assistant.io/t/came-za3-gate-controller-with-esphome/196749/48) — user report of ZN7 operation from the RSE socket without the plug-in 485 card and with ZBX7N-compatible addresses.
- [Original community image](https://community-assets.home-assistant.io/optimized/4X/6/c/a/6ca701c289731d4d4646faec3733036b7a394609_2_505x500.jpeg) — source of the pin labels transcribed above.
- [CAME 002RSE product description](https://www.came.com/uk/products/accessories-for-control-panels-002rse/) — identifies 002RSE as an interface card for enabling CRP or controlling two operators.
- [CAME ZBX7N board documentation](https://www.mandos-esma.es/media/wysiwyg/ESP/PDF/CAME-ZBX7N.pdf#page=1) — lists the `A`, `B`, `GND` RS-485 connection via the RSE card and distinguishes it from other A/B terminals.
- [CRPServices 2.8.3 data](CRPServices_data_2.8.3.xml) — source for the ZN7 and ZBX7N automation class / board-ID pairs.
