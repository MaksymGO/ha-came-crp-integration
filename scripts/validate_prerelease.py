"""Validate an opt-in prerelease version against the checked-out integration."""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "custom_components" / "came_crp" / "manifest.json"
VERSION_FILE = ROOT / "version.txt"
RELEASE_MANIFEST = ROOT / ".release-please-manifest.json"
PRERELEASE_PATTERN = re.compile(
    r"(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)-(?:alpha|beta|rc)\.(?:0|[1-9]\d*)"
)


def main() -> None:
    """Require an alpha, beta, or release-candidate version everywhere."""
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python scripts/validate_prerelease.py VERSION")

    requested = sys.argv[1]
    if PRERELEASE_PATTERN.fullmatch(requested) is None:
        raise SystemExit("Version must use X.Y.Z-alpha.N, X.Y.Z-beta.N, or X.Y.Z-rc.N")

    manifest_version = json.loads(MANIFEST.read_text(encoding="utf-8"))["version"]
    file_version = VERSION_FILE.read_text(encoding="utf-8").strip()
    release_please_version = json.loads(RELEASE_MANIFEST.read_text(encoding="utf-8"))["."]
    if {manifest_version, file_version, release_please_version} != {requested}:
        raise SystemExit(
            "Prerelease input must match manifest.json, version.txt, "
            "and .release-please-manifest.json"
        )

    print(f"Prerelease metadata valid ({requested})")


if __name__ == "__main__":
    main()
