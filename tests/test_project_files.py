"""The license, citation, security policy and release gate agree with the package, and with each other.

When the version changes, CITATION.cff and SECURITY.md's supported-versions table must change
with it, or this fails. The release workflow refuses a tag that does not match the version.
"""
import hashlib
import importlib.util
import re
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PYPROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
PROJECT = PYPROJECT["project"]

# sha256 of https://www.apache.org/licenses/LICENSE-2.0.txt, unmodified
APACHE_2_SHA256 = "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30"


def _cff() -> dict[str, str]:
    """CITATION.cff's top-level scalar fields (enough to check them without a YAML parser)."""
    fields = {}
    for line in (ROOT / "CITATION.cff").read_text(encoding="utf-8").splitlines():
        m = re.match(r'^([a-z-]+):\s+"?([^">][^"]*?)"?\s*$', line)
        if m:
            fields[m.group(1)] = m.group(2)
    return fields


def test_the_license_is_the_unmodified_apache_2_text():
    assert hashlib.sha256((ROOT / "LICENSE").read_bytes()).hexdigest() == APACHE_2_SHA256


def test_the_package_declares_the_license_and_ships_its_files():
    assert PROJECT["license"] == "Apache-2.0"
    assert set(PROJECT["license-files"]) == {"LICENSE", "NOTICE"}
    for name in PROJECT["license-files"]:
        assert (ROOT / name).is_file(), name
    # an SPDX `license` string needs setuptools 77 (PEP 639); older ones reject it
    (req,) = [r for r in PYPROJECT["build-system"]["requires"] if r.startswith("setuptools")]
    assert int(req.split(">=")[1].split(".")[0]) >= 77, req


def test_the_citation_matches_the_package():
    cff = _cff()
    assert cff["cff-version"] == "1.2.0"
    assert cff["version"] == PROJECT["version"], "bump CITATION.cff's version with pyproject.toml's"
    assert cff["license"] == PROJECT["license"]
    assert cff["repository-code"].startswith("https://github.com/")


def test_the_security_policy_supports_the_current_version_and_its_links_exist():
    text = (ROOT / "SECURITY.md").read_text(encoding="utf-8")
    rows = [ln for ln in text.splitlines() if ln.startswith("| `main`")]
    assert len(rows) == 1 and f"({PROJECT['version']}," in rows[0], (
        "SECURITY.md's supported-versions row for main must name pyproject.toml's version"
    )
    for path in re.findall(r"`((?:docs|scripts)/[^`]+)`", text):
        assert (ROOT / path).is_file(), f"SECURITY.md points at {path}, which does not exist"


def test_the_readme_points_at_all_three():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    for name in ("`LICENSE`", "`CITATION.cff`", "`SECURITY.md`"):
        assert name in text, name


@pytest.fixture(scope="module")
def release_check():
    spec = importlib.util.spec_from_file_location("release_check", ROOT / "scripts" / "release_check.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_a_release_needs_the_matching_tag_a_commit_on_main_and_notes(release_check, monkeypatch):
    v = PROJECT["version"]
    # the current version has notes, so a matching tag on main passes
    assert release_check.problems(f"v{v}", "abc123", on_main=True) == []

    wrong_tag = release_check.problems("v9.9.9", "abc123", on_main=True)
    assert len(wrong_tag) == 1 and f"tag v{v}" in wrong_tag[0]

    off_main = release_check.problems(f"v{v}", "abc123", on_main=False)
    assert len(off_main) == 1 and "not on main" in off_main[0]

    monkeypatch.setattr(release_check, "version", lambda: "0.0.1")
    no_notes = release_check.problems("v0.0.1", "abc123", on_main=True)
    assert len(no_notes) == 1 and "RELEASE_NOTES_0.0.1.md" in no_notes[0]


@pytest.mark.parametrize(
    "version,pre", [("0.3.0a1", True), ("1.0b2", True), ("1.0rc1", True), ("1.0.0", False), ("2.1", False)]
)
def test_alphas_betas_and_candidates_are_prereleases(release_check, version, pre):
    assert release_check.is_prerelease(version) is pre


def test_the_release_workflow_runs_the_check_and_only_drafts():
    wf = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    assert "scripts/release_check.py" in wf
    (create,) = [ln for ln in wf.splitlines() if "gh release create" in ln]
    assert "--draft" in create, "the workflow must only draft; publishing is the owner's step"
