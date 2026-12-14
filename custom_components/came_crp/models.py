"""Model profiles kept separate from the shared CRP transport and framing."""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from pathlib import Path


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
    # Editable settings controls, keyed by the entity setting name.
    configuration_settings: dict[str, int] | None = None
    # Explicitly mapped setup/calibration actions shown as configuration buttons.
    configuration_commands: dict[str, bytes] | None = None
    # The XML lists gate states but does not establish the optional position byte.
    position_supported: bool = False


# CRPServices_data_2.8.3.xml has model-specific register maps. These entries
# identify only the settings for which this integration currently has an HA
# control. Do not infer support from a register number alone: e.g. ZLJ24
# register 36 is an opening delay, not partial-opening percentage.
CONFIGURATION_SETTINGS_BY_MODEL: dict[str, dict[str, int]] = {
    "zbke": {
        "partial_opening_percentage": 36,
        "auto_close_time": 19,
        "partial_auto_close_time": 20,
        "preflash": 21,
    },
    "zn7": {
        "encoder": 11,
        "partial_opening_percentage": 36,
        "opening_direction": 54,
        "auto_close_time": 19,
        "partial_auto_close_time": 20,
        "preflash": 21,
    },
    "zn7v": {
        "encoder": 11,
        "partial_opening_percentage": 36,
        "opening_direction": 54,
        "auto_close_time": 19,
        "partial_auto_close_time": 20,
        "preflash": 21,
    },
    "zbkn": {
        "opening_direction": 54,
        "auto_close_time": 19,
        "partial_auto_close_time": 20,
        "preflash": 21,
    },
    "zn8": {
        "encoder": 11,
        "partial_opening_percentage": 36,
        "opening_direction": 54,
        "auto_close_time": 19,
        "partial_auto_close_time": 20,
        "preflash": 21,
    },
    # ZM3 F19 is a two-byte register; the current writer only handles one byte.
    "zm3": {"preflash": 21},
    "zl65": {
        "encoder": 11,
        "partial_opening_percentage": 36,
        "auto_close_time": 19,
        "partial_auto_close_time": 20,
        "preflash": 21,
    },
    # ZLJ24 F19 is two-byte and F20 is the engine count, not partial auto-close.
    "zlj24": {"preflash": 21},
    "zl57": {
        "partial_opening_percentage": 36,
        "auto_close_time": 19,
        "partial_auto_close_time": 20,
        "preflash": 21,
    },
    "zlb30b": {
        "opening_direction": 54,
        "auto_close_time": 19,
        "preflash": 21,
    },
    "zvl2": {"partial_opening_percentage": 36},
    "zbx7n": {
        "encoder": 11,
        "partial_opening_percentage": 36,
        "opening_direction": 54,
        "auto_close_time": 19,
        "partial_auto_close_time": 20,
        "preflash": 21,
    },
}

# Encoder enable values differ by ControlItem on some boards. Values are
# checked against the CRPServices combo declarations (CI 5 and CI 114).
ENCODER_VALUES_BY_MODEL: dict[str, dict[str, int]] = {
    "zn7": {"disabled": 0, "enabled": 1},
    "zn7v": {"disabled": 0, "enabled": 1},
    "zn8": {"disabled": 0, "enabled": 1},
    "zl65": {"enabled": 0, "disabled": 1},
    "zbx7n": {"disabled": 0, "enabled": 1},
}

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


_CRPSERVICES_DATA = json.loads(
    Path(__file__).with_name("crpservices_models.json").read_text(encoding="utf-8")
)

_ENCODER_VALUES_BY_CONTROL_ITEM = {
    # CRPServices documents these two control items as opposite binary choices.
    5: {"disabled": 0, "enabled": 1},
    114: {"enabled": 0, "disabled": 1},
}
for _model in _CRPSERVICES_DATA["models"]:
    for _register in _model["registers"]:
        if (
            _register["size"] == 1
            and _register["name"].lower().endswith("_encoder")
            and _register["control_item"] in _ENCODER_VALUES_BY_CONTROL_ITEM
        ):
            ENCODER_VALUES_BY_MODEL.setdefault(
                _model["name"],
                _ENCODER_VALUES_BY_CONTROL_ITEM[_register["control_item"]],
            )

_SAFETY_REGISTER_INPUTS = {
    1: "stop",
    2: "cx",
    3: "cy",
    4: "cz",
    65: "ed1",
    66: "ed2",
    67: "ph3",
    68: "ph4",
    92: "ck",
}

# These profiles keep the XML-derived model identity and maps, then replace
# only behavior known to differ on the physical controller.
PROFILE_OVERRIDES = {
    "zn7": {
        "motion_commands": {
            "open": b"\x10\x03",
            "partial_open": b"\x10\x04",
            "close": b"\x10\x05",
            "stop": b"\x01",
        },
        "position_supported": True,
    },
    "zbx7n": {
        "motion_commands": {
            "open": b"\x10\x02",
            "partial_open": b"\x10\x04",
            "close": b"\x10\x05",
            "stop": b"\x01",
        },
        "detection_tokens": (b"ZBX7N", b"ZBX7"),
        "position_supported": True,
    },
}


def _model_settings(model: dict) -> dict[str, int]:
    """Map only XML registers whose meaning the integration understands."""
    settings = {}
    key = model["name"]
    for register in model["registers"]:
        if register["size"] != 1:
            continue
        name = register["name"].removeprefix(f"{key}_").lower()
        if name == "encoder" and key in ENCODER_VALUES_BY_MODEL:
            setting = "encoder"
        elif name in {"pedestriancourse", "partialopen"}:
            setting = "partial_opening_percentage"
        elif name in {"tca", "autoclosetime"}:
            setting = "auto_close_time"
        elif name in {"tca_ped", "partialclosetime"}:
            setting = "partial_auto_close_time"
        elif name in {"preflash", "preflashingtime"}:
            setting = "preflash"
        elif name in {"direction", "opendirection"} and register["control_item"] == 302:
            setting = "opening_direction"
        else:
            continue
        settings[setting] = register["id"]
    # These curated entries are reviewed model-specific semantics and known
    # exclusions layered over the XML-derived candidates.
    settings.update(CONFIGURATION_SETTINGS_BY_MODEL.get(key, {}))
    return settings


def _model_profile(model: dict) -> ModelProfile:
    """Build a conservative base profile from a CRPServices model record."""
    key = model["name"]
    command_names = set(model["command_names"].values())
    command_ids = {name: int(command_id) for command_id, name in model["command_names"].items()}
    motion_commands = {}
    if "opentotal" in command_names:
        motion_commands["open"] = b"\x10" + bytes((command_ids["opentotal"],))
    elif "open" in command_names:
        motion_commands["open"] = b"\x10" + bytes((command_ids["open"],))
    for action, xml_name in (
        ("partial_open", "openpartial"),
        ("close", "close"),
        ("stop", "stop"),
    ):
        if xml_name in command_names:
            motion_commands[action] = b"\x10" + bytes((command_ids[xml_name],))

    mask = model["safety_enable_mask"]
    safety_masks = (
        tuple((mask >> (8 * index)) & 0xFF for index in range(3)) if mask is not None else None
    )
    safety_registers = {}
    for register in model["registers"]:
        input_name = _SAFETY_REGISTER_INPUTS.get(register["id"])
        if input_name is None or safety_masks is None:
            continue
        category, bit, _ = SAFETY_INPUT_BITS[input_name]
        if safety_masks[category] & (1 << bit):
            safety_registers[input_name] = register["id"]
    if key in SAFETY_INPUT_MAPS:
        safety_masks, safety_registers = SAFETY_INPUT_MAPS[key]

    profile = ModelProfile(
        key=key,
        name=key.upper(),
        automation_class=model["class_id"],
        board_id=model["board_id"],
        registers={item["id"]: item["name"] for item in model["registers"]},
        motion_commands=motion_commands,
        safety_input_masks=safety_masks,
        safety_input_registers=safety_registers,
        configuration_settings=_model_settings(model),
        configuration_commands=({"calibrate": b"\x10\x01"} if "calibrate" in command_names else {}),
    )

    if key in PROFILE_OVERRIDES:
        profile = replace(profile, **PROFILE_OVERRIDES[key])
    return profile


PROFILES: dict[str, ModelProfile] = {
    "generic": ModelProfile("generic", "Generic CRP / no XML match")
}
PROFILES.update({model["name"]: _model_profile(model) for model in _CRPSERVICES_DATA["models"]})


def detect_profile(data: bytes) -> ModelProfile:
    """Use explicit model overrides on top of the CRPServices base catalogue.

    INFORMATION replies contain `03 00 10 <class> <board>`. A recognized XML
    identity receives its generated base profile; ZN7/ZBX7N apply narrowly
    scoped overrides for physically confirmed differences.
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
