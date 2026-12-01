"""Validated ZBX7N gate state and F54 decoders."""

GATE_STATES = {
    0x10: "open",
    0x11: "closed",
    0x12: "partially_open",
    0x13: "stopped",
    0x20: "opening",
    0x21: "closing",
    0x22: "partially_opening",
}


def decode_gate_state(command: bytes | None) -> str | None:
    """Unknown or failed responses must not claim an endpoint."""
    if command is None or len(command) < 5 or command[:3] != b"\x03\x00\x01":
        return None
    return GATE_STATES.get(command[3])


def decode_gate_position(command: bytes | None) -> int | None:
    """Decode the validated ZBX7N position byte from the AUTOMATION reply."""
    if command is None or len(command) < 5 or command[:3] != b"\x03\x00\x01":
        return None
    state, position = command[3], command[4]
    if state == 0x10:  # Open endpoint reports 99 on this controller.
        return 100
    if state == 0x11:
        return 0
    return position if position <= 100 else None


def decode_direction(command: bytes) -> str | None:
    """Decode the single-byte F54 register with range 0..1."""
    if len(command) != 9 or command[:8] != bytes.fromhex("20 00 00 36 1b 01 00 01"):
        return None
    return {0: "left", 1: "right"}.get(command[8])
