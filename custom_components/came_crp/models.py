"""Model profiles kept separate from the shared CRP transport and framing."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ModelProfile:
    key: str
    name: str
    board_id: int | None = None
    automation_class: int | None = None
    # Register meanings are model-specific. Empty means we have no validated map.
    registers: dict[int, str] | None = None
    # Only actions explicitly mapped for this model are enabled.
    motion_commands: dict[str, bytes] | None = None
    detection_tokens: tuple[bytes, ...] = ()


PROFILES: dict[str, ModelProfile] = {
    "generic": ModelProfile("generic", "Generic / auto-detect", detection_tokens=()),
    "zbx7n": ModelProfile(
        "zbx7n",
        "ZBX7N",
        automation_class=1,
        board_id=4,
        registers={
            1: "enablestop",
            2: "fotocx",
            3: "fotocy",
            5: "servicestest",
            6: "manpresent",
            7: "commandmode27",
            8: "commandmode23p",
            9: "french",
            11: "encoder",
            14: "typedevice",
            18: "lamp",
            19: "tca",
            20: "tca_ped",
            21: "preflash",
            30: "ralvelocity",
            34: "sensibility",
            35: "sensibilityral",
            36: "partial_opening_percentage",
            37: "openral",
            38: "closeral",
            48: "cue",
            54: "direction",
            65: "rioout1",
            66: "rioout2",
            67: "rioout3",
            68: "rioout4",
            71: "partialopen_time",
            76: "decodetype",
            77: "motortype",
        },
        motion_commands={
            "open": b"\x10\x02",
            "partial_open": b"\x10\x04",
            "close": b"\x10\x05",
            "stop": b"\x01",
        },
        detection_tokens=(b"ZBX7N", b"ZBX7"),
    ),
}

# CAME CRPServices 2.8.3 AllowedCommands table includes command ID 4
# (openpartial) for these automation class/board pairs. Other commands remain
# disabled until their behavior has been validated separately.
PARTIAL_OPEN_PROFILES = {
    "zbke": ("ZBKE", 1, 1),
    "zn7": ("ZN7", 1, 2),
    "zn7v": ("ZN7V", 1, 3),
    "zbkn": ("ZBKN", 1, 5),
    "zn8": ("ZN8", 1, 6),
    "zm3": ("ZM3", 2, 2),
    "zl65": ("ZL65", 2, 3),
    "zlj24": ("ZLJ24", 2, 1),
    "zl57": ("ZL57", 3, 1),
    "zlb30b": ("ZLB30B", 4, 5),
    "zvl2": ("ZVL2", 51, 1),
}

for key, (name, automation_class, board_id) in PARTIAL_OPEN_PROFILES.items():
    PROFILES[key] = ModelProfile(
        key,
        name,
        automation_class=automation_class,
        board_id=board_id,
        motion_commands={"partial_open": b"\x10\x04"},
    )


def detect_profile(data: bytes) -> ModelProfile:
    """Match known INFORMATION replies; otherwise preserve the generic profile.

    INFORMATION replies contain `03 00 10 <class> <board>`. The class/board
    pairs are matched against the CAME CRPServices model table; matching a
    profile does not imply that every listed action has been physically tested.
    """
    upper = data.upper()
    for profile in PROFILES.values():
        if any(token in upper for token in profile.detection_tokens):
            return profile
    if len(data) >= 5 and data[:3] == b"\x03\x00\x10":
        for profile in PROFILES.values():
            if (profile.automation_class, profile.board_id) == (data[3], data[4]):
                return profile
    return PROFILES["generic"]


def information_signature(data: bytes) -> str | None:
    """Return the decoded class/board signature from an INFORMATION reply."""
    if len(data) >= 5 and data[:3] == b"\x03\x00\x10":
        return f"class_{data[3]:02X}_board_{data[4]:02X}"
    return None
