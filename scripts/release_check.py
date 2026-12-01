"""Can this tag become a release? Run by .github/workflows/release.yml before anything is built.

    python scripts/release_check.py v0.3.0a2 <commit>

Exits 1, saying why, unless all of these hold:
- the tag is "v" + the version in pyproject.toml;
- the commit is on origin/main, so it passed the required checks in a pull request;
- docs/release/RELEASE_NOTES_<version>.md exists, so the release has notes.

On success it prints VERSION=, NOTES= and PRERELEASE= lines for $GITHUB_ENV. An alpha, beta or
release candidate (0.3.0a2, 1.0b1, 1.0rc1) is marked as a prerelease.
"""
from __future__ import annotations

import re
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def version() -> str:
    return tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]


def problems(tag: str, commit: str, on_main=None) -> list[str]:
    """Why `tag` at `commit` cannot be released; empty if it can."""
    v = version()
    found = []
    if tag != f"v{v}":
        found.append(f"the tag is {tag}, but pyproject.toml's version is {v}: tag v{v}")
    if on_main is None:
        on_main = subprocess.run(
            ["git", "merge-base", "--is-ancestor", commit, "origin/main"], cwd=ROOT
        ).returncode == 0
    if not on_main:
        found.append(f"{commit} is not on main: merge it through a pull request first")
    if not (ROOT / notes_path(v)).is_file():
        found.append(f"there are no release notes: write {notes_path(v)}")
    return found


def notes_path(v: str) -> str:
    return f"docs/release/RELEASE_NOTES_{v}.md"


def is_prerelease(v: str) -> bool:
    return re.search(r"(a|b|rc)\d+$", v) is not None


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__.strip().splitlines()[2].strip(), file=sys.stderr)
        return 2
    tag, commit = argv
    found = problems(tag, commit)
    for p in found:
        print(f"::error::{p}", file=sys.stderr)
    if found:
        return 1
    v = version()
    print(f"VERSION={v}")
    print(f"NOTES={notes_path(v)}")
    print(f"PRERELEASE={'--prerelease' if is_prerelease(v) else ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
