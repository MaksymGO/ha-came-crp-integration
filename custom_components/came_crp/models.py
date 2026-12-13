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
    # CRPServices safety-input masks are ordered WIRED, RIO, BUS.
    safety_input_masks: tuple[int, int, int] | None = None
    # Input function configuration registers keyed by canonical input name.
    safety_input_registers: dict[str, int] | None = None


# Derived from CAME CRPServices 2.8.3 EnableMask and SetupPro's little-endian
# mask decoder. Register IDs configure a supported input; they do not describe
# its live state. Missing IDs are intentionally left unmapped.
SAFETY_INPUT_MAPS: dict[str, tuple[tuple[int, int, int], dict[str, int]]] = {
    "zbke": ((0x0F, 0x0F, 0x00), {"stop": 1, "cx": 2, "cy": 3, "cz": 4}),
    "zn7": (
        (0x07, 0x0F, 0x00),
        {
            "stop": 1,
            "cx": 2,
            "cy": 3,
            "ed1": 65,
            "ed2": 66,
            "ph3": 67,
            "ph4": 68,
        },
    ),
    "zn7v": (
        (0x07, 0x0F, 0x00),
        {
            "stop": 1,
            "cx": 2,
            "cy": 3,
            "ed1": 65,
            "ed2": 66,
            "ph3": 67,
            "ph4": 68,
        },
    ),
    "zbx7n": (
        (0x07, 0x0F, 0x00),
        {
            "stop": 1,
            "cx": 2,
            "cy": 3,
            "ed1": 65,
            "ed2": 66,
            "ph3": 67,
            "ph4": 68,
        },
    ),
    "zbkn": (
        (0x07, 0x0F, 0x00),
        {
            "stop": 1,
            "cx": 2,
            "cy": 3,
            "ed1": 65,
            "ed2": 66,
            "ph3": 67,
            "ph4": 68,
        },
    ),
    "zn8": (
        (0x1F, 0x0F, 0x00),
        {
            "stop": 1,
            "cx": 2,
            "cy": 3,
            "cz": 4,
            "ck": 92,
            "ed1": 65,
            "ed2": 66,
            "ph3": 67,
            "ph4": 68,
        },
    ),
    "zlb30b": ((0x0F, 0x00, 0x00), {"stop": 1, "cx": 2, "cy": 3, "cz": 4}),
    "zm3": ((0x0F, 0x00, 0x00), {"stop": 1, "cx": 2, "cy": 3, "cz": 4}),
    "zl65": (
        (0x07, 0x0F, 0x00),
        {
            "stop": 1,
            "cx": 2,
            "cy": 3,
            "ed1": 65,
            "ed2": 66,
            "ph3": 67,
            "ph4": 68,
        },
    ),
    "zlj24": ((0x0F, 0x00, 0x00), {"stop": 1, "cx": 2, "cy": 3, "cz": 4}),
    "zl57": (
        (0x07, 0x0F, 0x00),
        {
            "stop": 1,
            "cx": 2,
            "cy": 3,
            "ed1": 65,
            "ed2": 66,
            "ph3": 67,
            "ph4": 68,
        },
    ),
    "zvl2": ((0x02, 0x00, 0x00), {"cx": 2}),
}

SAFETY_INPUT_BITS: dict[str, tuple[int, int, str]] = {
    "stop": (0, 0, "wired"),
    "cx": (0, 1, "wired"),
    "cy": (0, 2, "wired"),
    "cz": (0, 3, "wired"),
    "ck": (0, 4, "wired"),
    "ed1": (1, 0, "rio"),
    "ed2": (1, 1, "rio"),
    "ph3": (1, 2, "rio"),
    "ph4": (1, 3, "rio"),
    **{f"b{index}": (2, index - 1, "bus") for index in range(1, 9)},
}


PROFILES: dict[str, ModelProfile] = {
    "generic": ModelProfile("generic", "Generic / auto-detect", detection_tokens=()),
    "zn7": ModelProfile(
        "zn7",
        "ZN7",
        automation_class=1,
        board_id=2,
        registers={
            1: "enablestop",
            2: "fotocx",
            3: "fotocy",
            5: "servicestest",
            6: "manpresent",
            7: "commandmode27",
            8: "commandmode23p",
            9: "french",
            10: "openlight",
            11: "encoder",
            12: "startral",
            14: "typedevice",
            18: "lamp",
            19: "tca",
            20: "tca_ped",
            21: "preflash",
            28: "speed",
            30: "ralvelocity",
            34: "sensibility",
            35: "sensibilityral",
            36: "partial_opening_percentage",
            37: "openral",
            38: "closeral",
            54: "direction",
            65: "rioout1",
            66: "rioout2",
            67: "rioout3",
            68: "rioout4",
            71: "partialopen_time",
            76: "decodetype",
            77: "motortype",
            82: "motortorque",
        },
        motion_commands={
            "open": b"\x10\x03",
            "partial_open": b"\x10\x04",
            "close": b"\x10\x05",
            "stop": b"\x10\x81",
        },
        safety_input_masks=SAFETY_INPUT_MAPS["zn7"][0],
        safety_input_registers=SAFETY_INPUT_MAPS["zn7"][1],
    ),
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
        safety_input_masks=SAFETY_INPUT_MAPS["zbx7n"][0],
        safety_input_registers=SAFETY_INPUT_MAPS["zbx7n"][1],
    ),
}

# CAME CRPServices 2.8.3 AllowedCommands table includes command ID 4
# (openpartial) for these automation class/board pairs. Other commands remain
# disabled until their behavior has been validated separately.
PARTIAL_OPEN_PROFILES = {
    "zbke": ("ZBKE", 1, 1),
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
        safety_input_masks=SAFETY_INPUT_MAPS[key][0],
        safety_input_registers=SAFETY_INPUT_MAPS[key][1],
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
