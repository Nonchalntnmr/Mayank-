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


def test_the_release_can_be_rehearsed_without_releasing():
    """A manual run does every step of a release (checks, build, SBOM, signed provenance) except the
    draft, so the pipeline is proven before the first real tag."""
    lines = (WORKFLOWS / "release.yml").read_text(encoding="utf-8").splitlines()
    assert "  workflow_dispatch:" in lines
    steps, current = {}, None
    for ln in lines:
        m = re.match(r"      - (?:name: (.+)|uses: (\S+))", ln)
        if m:
            current = m.group(1) or m.group(2)
            steps[current] = []
        elif current:
            steps[current].append(ln.strip())
    (draft,) = [k for k in steps if k == "Draft the release"]
    assert "if: github.event_name == 'push'" in steps[draft], "a rehearsal must never draft a release"
    (keep,) = [k for k in steps if k == "Keep the rehearsal's files"]
    assert "if: github.event_name == 'workflow_dispatch'" in steps[keep]
    attest = [k for k in steps if k.startswith("actions/attest-build-provenance@")]
    assert attest and not any(x.startswith("if:") for x in steps[attest[0]]), "a rehearsal signs its files too"


def test_the_release_workflow_runs_the_check_and_only_drafts():
    wf = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    assert "scripts/release_check.py" in wf
    (create,) = [ln for ln in wf.splitlines() if "gh release create" in ln]
    assert "--draft" in create, "the workflow must only draft; publishing is the owner's step"


WORKFLOWS = ROOT / ".github" / "workflows"


def test_every_action_is_pinned_to_a_full_commit_sha():
    """A tag can be moved to other code; a commit SHA cannot. Dependabot proposes the updates."""
    unpinned = []
    for wf in sorted(WORKFLOWS.glob("*.yml")):
        for n, line in enumerate(wf.read_text(encoding="utf-8").splitlines(), 1):
            m = re.match(r"\s*(?:-\s+)?uses:\s*([^\s#]+)", line)
            if m and not m.group(1).startswith("./") and not re.search(r"@[0-9a-f]{40}$", m.group(1)):
                unpinned.append(f"{wf.name}:{n}: {m.group(1)}")
    assert not unpinned, "pin these to a full commit SHA, the release in a comment:\n  " + "\n  ".join(unpinned)


def test_no_push_to_main_can_cancel_another():
    """GitHub cancels a pending run when a newer one joins its concurrency group, even with
    cancel-in-progress off. Keyed on the pull request, or else the commit, a push to main has a group of
    its own; keyed on the ref, close merges dropped the runs of six main commits on 2026-12-01."""
    for wf in sorted(WORKFLOWS.glob("*.yml")):
        for group in re.findall(r"^[ \t]+group:[ \t]*(.+)$", wf.read_text(encoding="utf-8"), re.M):
            assert "github.event.pull_request.number || github.sha" in group, f"{wf.name}: {group}"


def test_every_checkout_drops_its_credentials():
    for wf in sorted(WORKFLOWS.glob("*.yml")):
        lines = wf.read_text(encoding="utf-8").splitlines()
        for i, line in enumerate(lines):
            if re.match(r"\s*(?:-\s+)?uses:\s*actions/checkout@", line):
                block = "\n".join(lines[i + 1 : i + 5])
                assert "persist-credentials: false" in block, f"{wf.name}:{i + 1}: checkout leaves the token in .git/config"


def test_the_lock_pins_every_package_exactly_once():
    names = []
    for n, line in enumerate((ROOT / "requirements-lock.txt").read_text(encoding="utf-8").splitlines(), 1):
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        m = re.fullmatch(r"([A-Za-z0-9][A-Za-z0-9._-]*)==([^\s=;]+)", line)
        assert m, f"requirements-lock.txt:{n}: {line!r} is not name==version"
        names.append(re.sub(r"[-_.]+", "-", m.group(1)).lower())
    dupes = sorted({x for x in names if names.count(x) > 1})
    assert not dupes, f"pinned more than once: {dupes}"


def test_the_installer_builds_its_wheel_with_the_license_files():
    """install_alter.sh builds from a copy of the checkout; every license file pyproject names must be in
    that copy, or the wheel ships without its license (and setuptools will refuse the build from 2027)."""
    script = (ROOT / "scripts" / "install_alter.sh").read_text(encoding="utf-8")
    (copy,) = [ln for ln in script.splitlines() if ln.strip().startswith('cp "$repo/pyproject.toml"')]
    for name in PROJECT["license-files"]:
        assert f'"$repo/{name}"' in copy, f"build_wheel does not copy {name}"


def test_the_installer_brings_pip_to_the_audited_pin():
    """The supply-chain audit reads the lock, so the installer's own tool must be in it, and be applied."""
    lock = (ROOT / "requirements-lock.txt").read_text(encoding="utf-8")
    assert re.search(r"^pip==\d", lock, re.M), "pin pip in requirements-lock.txt"
    script = (ROOT / "scripts" / "install_alter.sh").read_text(encoding="utf-8")
    assert "\nensure_venv\npin_pip\n" in script, "install_alter.sh must run pin_pip right after ensure_venv"


def test_the_lock_is_audited_on_every_change_weekly_and_at_release():
    wf = (WORKFLOWS / "supply-chain.yml").read_text(encoding="utf-8")
    assert "pip-audit -r requirements-lock.txt --no-deps --disable-pip" in wf
    assert re.search(r"pip-audit==\d", wf), "pin pip-audit's version"
    assert "pull_request:" in wf and "schedule:" in wf, "advisories appear without commits: audit on a schedule too"
    release = (WORKFLOWS / "release.yml").read_text(encoding="utf-8")
    assert "pip-audit -r requirements-lock.txt" in release and "-f cyclonedx-json" in release, (
        "every release carries an SBOM, and none ships a known vulnerability"
    )


def test_dependabot_and_codeql_cover_python_and_the_workflows():
    dep = (ROOT / ".github" / "dependabot.yml").read_text(encoding="utf-8")
    assert set(re.findall(r"package-ecosystem:\s*(\S+)", dep)) == {"pip", "github-actions"}
    codeql = (WORKFLOWS / "codeql.yml").read_text(encoding="utf-8")
    (langs,) = re.findall(r"language:\s*\[([^\]]+)\]", codeql)
    assert {x.strip() for x in langs.split(",")} == {"python", "actions"}


def test_contributing_and_the_templates_point_at_things_that_exist():
    text = (ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
    cited = re.findall(r"`((?:docs|scripts|tests|experiments)/[^`\s]+)`", text)
    assert cited
    for path in cited:
        assert (ROOT / path).is_file(), f"CONTRIBUTING.md points at {path}, which does not exist"
    for needed in ("`SECURITY.md`", "`LICENSE`", "scripts/check.sh", "scripts/scan_identity.py"):
        assert needed in text, needed
    cfg = (ROOT / ".github" / "ISSUE_TEMPLATE" / "config.yml").read_text(encoding="utf-8")
    assert f"{_cff()['repository-code']}/security/advisories/new" in cfg, "the security link must be this repository's"
    assert "`CONTRIBUTING.md`" in (ROOT / "README.md").read_text(encoding="utf-8")


def _norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _flow_list(lines: list[str], group: str, key: str) -> set[str]:
    """The one-line YAML flow list `key: [a, b]` that follows `group:` in dependabot.yml. Read line by
    line: one regex over the whole file can backtrack exponentially (CodeQL py/redos)."""
    start = next((i for i, ln in enumerate(lines) if ln.strip() == group), None)
    assert start is not None, f"dependabot.yml has no {group}"
    for ln in lines[start + 1:]:
        m = re.fullmatch(r"[ \t]*" + re.escape(key) + r":[ \t]*\[([^\]]*)\][ \t]*", ln)
        if m:
            return {x.strip() for x in m.group(1).split(",")}
    raise AssertionError(f"dependabot.yml: no one-line {key}: [...] after {group}")


def test_dependabot_groups_follow_what_ci_installs():
    """CI's tests exercise one group; the semantic stack CI never installs is grouped apart, and the
    voice engine (kokoro-onnx) comes alone. A stale or misspelled name would silently regroup a package."""
    lines = (ROOT / ".github" / "dependabot.yml").read_text(encoding="utf-8").splitlines()
    excluded = _flow_list(lines, "python-patch-and-minor:", "exclude-patterns")
    stack = _flow_list(lines, "semantic-stack:", "patterns")
    locked = {_norm(ln.split("==")[0]) for ln in (ROOT / "requirements-lock.txt").read_text().splitlines() if "==" in ln}
    assert stack <= locked, f"not in requirements-lock.txt (stale or misspelled): {sorted(stack - locked)}"
    assert excluded == stack | {"kokoro-onnx"}, "the main group must exclude exactly the stack and the voice engine"


def test_ci_resolves_every_optional_extra():
    """A pin that cannot install on a supported Python must fail CI even when CI does not install it."""
    tests_yml = (WORKFLOWS / "tests.yml").read_text(encoding="utf-8")
    m = re.search(r"--dry-run[^\n]*\n[ \t]*\"\.\[([^\]]+)\]\"", tests_yml)
    assert m, "tests.yml must dry-run resolve the extras"
    extras = set(PROJECT["optional-dependencies"]) - {"all"}  # "all" is only a union of the others
    assert {x.strip() for x in m.group(1).split(",")} == extras
