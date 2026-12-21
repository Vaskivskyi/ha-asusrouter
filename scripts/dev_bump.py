"""Check that a dependency bump changes development dependencies only."""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tomllib

# Files a dependency bump may change
ALLOWED = {"pyproject.toml", "uv.lock"}
_NAME = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)")
_GIT = shutil.which("git") or "git"
_UV = shutil.which("uv") or "uv"


def _git(*args: str) -> str:
    return subprocess.run(
        [_GIT, *args], check=True, capture_output=True, text=True
    ).stdout


def _normalise(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _versions(ref: str) -> dict[str, set[str]]:
    lock = tomllib.loads(_git("show", f"{ref}:uv.lock"))
    versions: dict[str, set[str]] = {}
    for package in lock.get("package", []):
        versions.setdefault(_normalise(package["name"]), set()).add(
            str(package.get("version", package.get("source")))
        )
    return versions


def _runtime() -> set[str]:
    # Project dependencies and everything they pull in, no groups
    export = subprocess.run(
        [
            _UV,
            "export",
            "--frozen",
            "--no-default-groups",
            "--no-hashes",
            "--no-emit-project",
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return {
        _normalise(match.group(1))
        for line in export.splitlines()
        if (match := _NAME.match(line.strip()))
    }


def check(base: str, head: str) -> list[str]:
    """Get why a bump is not for development only, empty when it is."""

    reasons: list[str] = []
    changed = set(_git("diff", "--name-only", f"{base}...{head}").split())
    if extra := changed - ALLOWED:
        reasons.append(f"other files changed: {sorted(extra)}")

    old = tomllib.loads(_git("show", f"{base}:pyproject.toml"))
    new = tomllib.loads(_git("show", f"{head}:pyproject.toml"))
    old.pop("dependency-groups", None)
    new.pop("dependency-groups", None)
    if old != new:
        reasons.append("pyproject.toml changed outside the dependency groups")

    before, after = _versions(base), _versions(head)
    bumped = {
        name
        for name in before.keys() | after.keys()
        if before.get(name) != after.get(name)
    }
    print(f"Changed packages: {sorted(bumped)}")
    if runtime := bumped & _runtime():
        reasons.append(f"runtime packages changed: {sorted(runtime)}")
    return reasons


if __name__ == "__main__":
    found = check(sys.argv[1], sys.argv[2])
    for reason in found:
        print(f"Not a development bump: {reason}")
    print(f"dev_only={'false' if found else 'true'}")
