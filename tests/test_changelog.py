"""CHANGELOG.md follows its stated format and matches the package version. Offline."""

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEXT = (ROOT / "CHANGELOG.md").read_text()
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
HEADINGS = re.findall(r"^## \[([^\]]+)\](.*)$", TEXT, re.M)
RELEASED = [(v, rest) for v, rest in HEADINGS if v != "Unreleased"]


def test_starts_with_title_and_unreleased_comes_first():
    assert TEXT.startswith("# Changelog")
    assert HEADINGS and HEADINGS[0][0] == "Unreleased"


def test_version_headings_have_iso_dates():
    assert RELEASED
    for version, rest in RELEASED:
        m = re.fullmatch(r" - (\d{4})-(\d{2})-(\d{2})", rest)
        assert m, f"[{version}] needs ' - YYYY-MM-DD', got {rest!r}"
        year, month, day = map(int, m.groups())
        assert 1 <= month <= 12 and 1 <= day <= 31, f"[{version}] has an impossible date"


def test_newest_release_is_the_package_version():
    # Unreleased is the only section above the newest released version
    assert RELEASED[0][0] == VERSION


def test_every_pull_request_link_has_the_expected_form():
    bad = [
        u
        for u in re.findall(r"https://github\.com/[^\s)\]]*/pull/[^\s)\]]*", TEXT)
        if not re.fullmatch(r"https://github\.com/Nonchalntnmr/Mayank-/pull/\d+", u)
    ]
    assert not bad, bad
    assert re.search(r"/pull/\d+\)", TEXT)


def test_no_backslash_escaped_quotes():
    # inside a code span a backslash is shown literally, so `alter say \"x\"` would print the backslashes
    assert '\\"' not in TEXT
