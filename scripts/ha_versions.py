"""Get the Home Assistant versions to test against."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent.parent
HACS_FILE = ROOT / "hacs.json"
PYPROJECT_FILE = ROOT / "pyproject.toml"
PYPI_URL = "https://pypi.org/pypi/homeassistant/json"

PIN_PATTERN = re.compile(r'(?<="homeassistant==)[^"]+(?=")')
VERSION_PATTERN = re.compile(r"(\d{4})\.(\d{1,2})\.(\d+)(?:b(\d+))?")


def order(version: str) -> tuple[int, ...]:
    """Get the sort key of a version, a beta comes before its release."""

    match = VERSION_PATTERN.fullmatch(version)
    if match is None:
        raise ValueError(f"Not a Home Assistant version: {version}")
    year, month, patch, beta = match.groups()
    return (
        int(year),
        int(month),
        int(patch),
        beta is None,
        int(beta or 0),
    )


def read_minimum() -> str:
    """Read the oldest supported version from `hacs.json`."""

    data = json.loads(HACS_FILE.read_text(encoding="utf-8"))
    return str(data["homeassistant"])


def read_pinned() -> str:
    """Read the version pinned in `pyproject.toml`."""

    match = PIN_PATTERN.search(PYPROJECT_FILE.read_text(encoding="utf-8"))
    if match is None:
        raise ValueError("No Home Assistant pin in pyproject.toml")
    return match.group()


def read_published() -> list[str]:
    """Read the versions on PyPI without the yanked ones, oldest first."""

    with urlopen(PYPI_URL, timeout=30) as response:
        releases = json.load(response)["releases"]
    return sorted(
        (
            version
            for version, files in releases.items()
            if VERSION_PATTERN.fullmatch(version)
            and any(not file["yanked"] for file in files)
        ),
        key=order,
    )


def write_pinned(version: str) -> None:
    """Write the pinned version into `pyproject.toml`."""

    text = PYPROJECT_FILE.read_text(encoding="utf-8")
    PYPROJECT_FILE.write_text(
        PIN_PATTERN.sub(version, text, count=1),
        encoding="utf-8",
        newline="\n",
    )


def main() -> None:
    """Run the script."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("which", choices=("minimum", "stable", "bump"))
    which = parser.parse_args().which

    if which == "minimum":
        print(read_minimum())
        return

    published = read_published()
    if which == "stable":
        print([version for version in published if "b" not in version][-1])
        return

    newest = published[-1]
    if order(newest) > order(read_pinned()):
        write_pinned(newest)
    print(read_pinned())


if __name__ == "__main__":
    main()
