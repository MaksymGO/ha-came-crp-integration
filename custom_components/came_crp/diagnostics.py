"""Decode read-only diagnostics observed on a physical ZBX7N controller."""

from __future__ import annotations


def decode_information(command: bytes) -> dict[str, str | None]:
    """Read version fields using SetUp Pro's INFORMATION byte layout.

    Firmware fields are minor, major, build on the wire, not major/minor/build.
    The hardware version follows three optional motor-board version bytes.
    """
    if len(command) < 10 or command[:3] != b"\x03\x00\x10":
        return {"firmware_version": None, "hardware_version": None}
    data = command[3:]
    return {
        "firmware_version": f"{data[5]}.{data[4]}.{data[6]}",
        "hardware_version": str(data[10]) if len(data) > 10 else None,
    }


def decode_error_code(command: bytes | None) -> int | None:
    """Return the current error, preserving unsupported/missing data as unknown."""
    if command is None or len(command) != 4 or command[:3] != b"\x03\x00\x03":
        return None
    return command[3]


def decode_opening_count(command: bytes | None) -> int | None:
    """Return the first big-endian uint32 in MANEUVERS (opening maneuvers)."""
    if command is None or len(command) < 7 or command[:3] != b"\x03\x00\x12":
        return None
    return int.from_bytes(command[3:7], "big")


def decode_error_history(command: bytes | None) -> list[int] | None:
    """Preserve stored error order and duplicates; zero slots contain no error."""
    if command is None or len(command) < 3 or command[:3] != b"\x03\x00\x13":
        return None
    return [code for code in command[3:] if code != 0]


def format_error_history(codes: list[int]) -> str:
    """Summarize repeats while retaining the full list in entity attributes."""
    counts: dict[int, int] = {}
    for code in codes:
        counts[code] = counts.get(code, 0) + 1
    text = "; ".join(f"E{code} ×{count}" for code, count in counts.items())
    if len(text) > 255:
        return f"{len(codes)} errors"
    return text or "No errors"
