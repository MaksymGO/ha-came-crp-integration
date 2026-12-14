"""Generate the runtime model catalogue from CAME CRPServices XML."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs" / "CRPServices_data_2.8.3.xml"
DESTINATION = ROOT / "custom_components" / "came_crp" / "crpservices_models.json"


def main() -> None:
    """Extract model identity and protocol declarations into a small JSON file."""
    root = ET.parse(SOURCE).getroot()
    command_names = {
        int(item.attrib["Id"]): item.attrib["Name"]
        for item in root.findall("./GateCommands/GateCommand")
    }
    models = []
    for model in root.findall("./CRPClasses/CRPClass"):
        commands = sorted(
            int(item.attrib["Id"]) for item in model.findall("./AllowedCommands/AllowedCommand")
        )
        registers = [
            {
                "id": int(register.attrib["Id"]),
                "name": register.attrib["Name"],
                "size": int(register.attrib.get("Size", "1")),
                "control_item": int(register.attrib["ControlItem"])
                if register.attrib.get("ControlItem")
                else None,
            }
            for register in model.findall(".//Register")
        ]
        safety_inputs = model.find("SafetyInputs")
        models.append(
            {
                "name": model.attrib["Name"].lower(),
                "class_id": int(model.attrib["Id"]),
                "board_id": int(model.attrib["BoardId"]),
                "commands": commands,
                "command_names": {
                    str(command): command_names[command]
                    for command in commands
                    if command in command_names
                },
                "safety_enable_mask": (
                    int(safety_inputs.attrib["EnableMask"], 0)
                    if safety_inputs is not None
                    else None
                ),
                "registers": registers,
            }
        )

    DESTINATION.write_text(
        json.dumps(
            {"source_version": root.attrib["Version"], "models": models},
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"Wrote {len(models)} CRPServices models to {DESTINATION.relative_to(ROOT)}")


if __name__ == "__main__":
    try:
        main()
    except (KeyError, ValueError, ET.ParseError) as err:
        print(f"Could not generate CRPServices catalogue: {err}", file=sys.stderr)
        raise SystemExit(1) from err
