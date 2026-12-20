"""Set the integration version and pin the library for a release."""

from __future__ import annotations

import argparse
from http import HTTPStatus
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from urllib.error import HTTPError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent.parent
MANIFEST_FILE = ROOT / "custom_components" / "asusrouter" / "manifest.json"
PYPROJECT_FILE = ROOT / "pyproject.toml"

LIB = "asusrouter"
TIMEOUT = 30

VERSION_PATTERN = re.compile(r"^\d+\.\d+\.\d+((a|b|rc)\d+)?$")
DEV_VERSION_PATTERN = re.compile(r"^\d+\.\d+\.\d+\.dev\d+$")
PYPROJECT_VERSION = re.compile(r'^(version\s*=\s*)"[^"]+"', re.MULTILINE)
PYPROJECT_LIB_DEP = re.compile(r'^(\s*)"asusrouter[^"]*",', re.MULTILINE)
# The git source for lib `dev`: releases must install from PyPI
PYPROJECT_LIB_SOURCE = re.compile(
    r"^asusrouter\s*=\s*\{[^}]*\}\n", re.MULTILINE
)
EMPTY_SOURCES = re.compile(r"^\[tool\.uv\.sources\]\n+(?=\[|\Z)", re.MULTILINE)


def major(version: str) -> str:
    """Return the major version of a version string."""

    return version.split(".", 1)[0]


def pinned_lib_major() -> str:
    """Return the library major version the manifest currently requires."""

    data = json.loads(MANIFEST_FILE.read_text(encoding="utf-8"))
    for req in data["requirements"]:
        if req.startswith(f"{LIB}=="):
            return major(req.removeprefix(f"{LIB}=="))
    print(f"{LIB} requirement not found in manifest.json", file=sys.stderr)
    sys.exit(1)


def latest_lib_version(lib_major: str) -> str:
    """Return the most recently uploaded library version of a major."""

    with urlopen(
        "https://pypi.org/pypi/asusrouter/json", timeout=TIMEOUT
    ) as response:
        releases = json.load(response)["releases"]

    # Another major line, e.g. a patch of the old one, is never picked
    uploaded = {
        version: max(file["upload_time_iso_8601"] for file in files)
        for version, files in releases.items()
        if major(version) == lib_major
        and files
        and not all(file["yanked"] for file in files)
    }
    if not uploaded:
        print(f"no {LIB} {lib_major}.x on PyPI", file=sys.stderr)
        sys.exit(1)
    return str(max(uploaded, key=uploaded.__getitem__))


def lib_on_pypi(version: str) -> bool:
    """Check that a library version is published on PyPI."""

    try:
        with urlopen(
            f"https://pypi.org/pypi/asusrouter/{version}/json", timeout=TIMEOUT
        ):
            return True
    except HTTPError as err:
        if err.code == HTTPStatus.NOT_FOUND:
            return False
        raise


def set_dev_version(version: str) -> None:
    """Set the dev version, keeping the library from its git source."""

    data = json.loads(MANIFEST_FILE.read_text(encoding="utf-8"))
    data["version"] = version
    MANIFEST_FILE.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    text = PYPROJECT_FILE.read_text(encoding="utf-8")
    text, versions = PYPROJECT_VERSION.subn(rf'\1"{version}"', text, count=1)
    if versions != 1:
        print("version not found", file=sys.stderr)
        sys.exit(1)
    PYPROJECT_FILE.write_text(text, encoding="utf-8")


def update_manifest(version: str, lib_version: str) -> None:
    """Set the version and the library requirement in `manifest.json`."""

    data = json.loads(MANIFEST_FILE.read_text(encoding="utf-8"))
    data["version"] = version
    data["requirements"] = [
        f"{LIB}=={lib_version}" if req.startswith(LIB) else req
        for req in data["requirements"]
    ]
    MANIFEST_FILE.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def update_pyproject(version: str, lib_version: str) -> None:
    """Set the version and pin the library from PyPI in `pyproject.toml`."""

    text = PYPROJECT_FILE.read_text(encoding="utf-8")
    text, versions = PYPROJECT_VERSION.subn(rf'\1"{version}"', text, count=1)
    text, deps = PYPROJECT_LIB_DEP.subn(rf'\1"{LIB}=={lib_version}",', text)
    if versions != 1 or deps != 1:
        print("version or asusrouter dependency not found", file=sys.stderr)
        sys.exit(1)
    text = PYPROJECT_LIB_SOURCE.sub("", text)
    text = EMPTY_SOURCES.sub("", text)
    PYPROJECT_FILE.write_text(text, encoding="utf-8")


def sync_uv_lock() -> None:
    """Regenerate `uv.lock` for the new pins."""

    uv_path = shutil.which("uv")
    if uv_path is None:
        print("uv executable not found in PATH", file=sys.stderr)
        sys.exit(1)
    subprocess.run([uv_path, "lock"], cwd=ROOT, check=True)


def main() -> int:
    """Run the script."""

    parser = argparse.ArgumentParser(
        description=(
            "Set the integration version in manifest.json and pyproject.toml "
            "and pin the library to a version published on PyPI."
        )
    )
    parser.add_argument("version", help="integration version, e.g. 1.0.0b0")
    parser.add_argument(
        "--lib",
        help=(
            "library version to pin (default: latest upload on PyPI of the "
            "major version manifest.json requires now)"
        ),
    )
    parser.add_argument(
        "--dev",
        action="store_true",
        help="set a dev version (e.g. 1.1.0.dev0) without pinning the library",
    )
    args = parser.parse_args()

    version = args.version.strip()
    if args.dev:
        if not DEV_VERSION_PATTERN.match(version):
            print(f"'{version}' is not a dev version", file=sys.stderr)
            return 1
        set_dev_version(version)
        sync_uv_lock()
        print(f"Dev version {version}")
        return 0

    if not VERSION_PATTERN.match(version):
        print(f"'{version}' is not a release version", file=sys.stderr)
        return 1

    lib_major = pinned_lib_major()
    lib_version = (args.lib or "").strip() or latest_lib_version(lib_major)
    if major(lib_version) != lib_major:
        print(
            f"{LIB} {lib_version} is not {lib_major}.x as manifest.json "
            "requires",
            file=sys.stderr,
        )
        return 1
    if not lib_on_pypi(lib_version):
        print(f"{LIB} {lib_version} is not on PyPI", file=sys.stderr)
        return 1

    update_manifest(version, lib_version)
    update_pyproject(version, lib_version)
    sync_uv_lock()
    print(f"Version {version}, {LIB}=={lib_version}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
