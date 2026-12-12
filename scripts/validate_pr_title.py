"""Ensure PR titles use Conventional Commit syntax for release-please."""

import os
import re
import sys

PR_TITLE_PATTERN = re.compile(
    r"^(feat|fix|docs|style|refactor|perf|test|build|ci|chore|revert)"
    r"(?:\([A-Za-z0-9._/-]+\))?!?: \S(?:.*\S)?$"
)


def main() -> None:
    """Validate the title supplied by the pull_request event."""
    title = os.environ.get("PR_TITLE", "")
    if not PR_TITLE_PATTERN.fullmatch(title):
        print(
            "Invalid PR title. Use Conventional Commit syntax, for example "
            "'feat: add photocell sensors', 'fix(protocol): decode status', "
            "or 'chore(main): release 0.7.0'.",
            file=sys.stderr,
        )
        raise SystemExit(1)
    print(f"Valid Conventional Commit PR title: {title}")


if __name__ == "__main__":
    main()
