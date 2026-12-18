"""Risk-calibrated authorization: how much a proposed write or test run could cost the person if it went wrong.

The governor asks this module before it decides. Friction should follow the stakes: an action whose worst case is
small and fully reversible need not stop the person, and one that could run code, change what gets installed or
destroy work always does. So each write and test run gets a level, and the reasons for it, from facts about the
action itself (plain code, no model):

    low      reversible and contained: a new file, a small edit, a test or a document; tests re-run on code the
             person already had, or confined
    medium   reversible but large or consequential: a rewrite of most of an existing file, a very large new file, a
             hidden file, tests that will run code MAYANK just wrote on this computer, unconfined
    high     runs code or changes what runs, or destroys work: build, CI and dependency files, scripts, a write that
             removes most of a file, anything that configures how the tests run

Every write keeps the bytes it replaced (tools.py), so `ci undo` can restore it as long as the file has not changed
since; that reversibility is what lets a low-risk write go ahead unattended. A test run has no undo: what it ran,
it ran.

How the governor uses the level (governor.py):
    an autonomy grant with a risk ceiling ("low" or "medium") runs an action unattended only at or below that ceiling;
    a high-risk action always asks, under every grant;
    at execution time the level is assessed again, and an action whose risk rose since it was allowed is refused.
"""
from __future__ import annotations

import difflib
import fnmatch
from pathlib import Path

LEVELS = {"low": 0, "medium": 1, "high": 2}

# Files that run code or decide what gets installed or run, at build, CI or install time
HIGH_NAMES = ("makefile", "gnumakefile", "dockerfile", "containerfile", "docker-compose*.yml", "docker-compose*.yaml",
              "compose.yml", "compose.yaml", "justfile", "taskfile.yml", "procfile", "vagrantfile", "rakefile",
              "requirements*.txt", "requirements*.in", "constraints*.txt", "pipfile", "pipfile.lock", "poetry.lock",
              "uv.lock", "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "npm-shrinkwrap.json", ".npmrc",
              "cargo.toml", "cargo.lock", "go.mod", "go.sum", "gemfile", "gemfile.lock", "build.gradle*",
              "settings.gradle*", "pom.xml", "cmakelists.txt", "meson.build", ".pre-commit-config.yaml",
              ".gitlab-ci.yml", ".travis.yml", "jenkinsfile", "azure-pipelines.yml", "bitbucket-pipelines.yml",
              ".envrc", "*.sh", "*.bash", "*.zsh", "*.ps1", "*.bat", "*.cmd", ".bashrc", ".zshrc", ".profile",
              # what a test runner or toolchain loads and runs before the first test (S2)
              "*.config.js", "*.config.ts", "*.config.mjs", "*.config.cjs", "*.config.mts", "*.config.cts",
              "*.conf.js", "karma.conf*", ".babelrc*", ".mocharc*", "sitecustomize.py", "usercustomize.py", "*.pth",
              ".coveragerc", "build.rs", "phpunit.xml*", "mypy.ini", ".eslintrc*", "*.gradle", "*.gradle.kts",
              "*.mk", "*.csproj", "*.sln", "directory.build.props", "directory.build.targets")
HIGH_DIRS = {".github", ".circleci", ".husky", ".devcontainer", ".gitlab", ".buildkite", "bin", "scripts", "hooks",
             ".cargo", ".mvn", ".yarn", ".vscode"}
DOC_SUFFIX = {".md", ".rst", ".txt", ".adoc"}
BIG_NEW_LINES = 400
REWRITE = 0.5        # more than half of an existing file's lines replaced or removed
REMOVES = 0.3        # what is left is under 30% of an existing file of some size
REMOVES_MIN_LINES = 20


def _is_test(rel: Path) -> bool:
    n = rel.name.lower()
    return (any(p.lower() in ("tests", "test", "__tests__", "spec") for p in rel.parts[:-1])
            or n.startswith("test_") or n.endswith(("_test.py", "_test.go", ".test.ts", ".test.js", ".spec.ts",
                                                     ".spec.js", "_spec.rb")))


def _high_path(rel: Path) -> str | None:
    n = rel.name.lower()
    if any(fnmatch.fnmatch(n, pat) for pat in HIGH_NAMES):
        return f"{rel.name} runs code or decides what gets installed or run"
    if n == "__init__.py" and _is_test(rel):
        return "a test package's __init__.py runs when the tests are collected"
    if rel.parts and rel.parts[0].lower() in HIGH_DIRS:
        return f"{rel.parts[0]}/ holds files that run code (build, CI, hooks or scripts)"
    return None


def assess_write(rel_path: str, new_text: str, old_text: str | None) -> dict:
    """The risk of writing `new_text` at `rel_path` (relative to the project root) over `old_text` (None: new)."""
    from .governor import TEST_CONFIG
    rel = Path(rel_path)
    reasons: list[str] = []
    level = "low"

    def up(to: str, why: str) -> None:
        nonlocal level
        reasons.append(why)
        if LEVELS[to] > LEVELS[level]:
            level = to

    if rel.name.lower() in TEST_CONFIG:
        up("high", f"{rel.name} configures how the tests run, and runs code when they do")
    hp = _high_path(rel)
    if hp:
        up("high", hp)
    if new_text.startswith("#!"):
        up("high", "it is a script (it starts with #!)")
    new_lines = new_text.count("\n") + (1 if new_text and not new_text.endswith("\n") else 0)
    if old_text is None:
        if any(p.startswith(".") for p in rel.parts):
            up("medium", "a hidden file or folder")
        if new_lines > BIG_NEW_LINES:
            up("medium", f"a large new file ({new_lines} lines)")
        if level == "low":
            what = "a test" if _is_test(rel) else "a document" if rel.suffix.lower() in DOC_SUFFIX else "a file"
            reasons.append(f"creates {what} that did not exist; undo removes it")
    else:
        old = old_text.splitlines()
        new = new_text.splitlines()
        n_old = max(1, len(old))
        if len(old) >= REMOVES_MIN_LINES and len(new) < REMOVES * len(old):
            up("high", f"it removes most of an existing file ({len(old)} lines down to {len(new)})")
        if len(old) + len(new) <= 4000:
            diff = [d[:1] for d in difflib.ndiff(old, new) if d[:1] in "+-"]
            removed, added = diff.count("-"), diff.count("+")
        else:   # too large to compare line by line: treat it as replacing everything
            removed, added = len(old), len(new)
        share = min(1.0, removed / n_old)   # how much of what was there is replaced or removed (additions alone are not)
        if share > REWRITE:
            up("medium", f"it replaces about {round(share * 100)}% of an existing file's lines")
        if added > BIG_NEW_LINES:
            up("medium", f"it adds {added} lines")
        if level == "low":
            what = "a test" if _is_test(rel) else "a document" if rel.suffix.lower() in DOC_SUFFIX else "an existing file"
            reasons.append(f"a small edit to {what} ({added} lines added, {removed} replaced); undo restores it")
    return {"level": level, "reasons": reasons, "reversible": True}


def assess_run(*, wrote_since_last_run: int, confined: bool) -> dict:
    """The risk of running the project's configured test command now."""
    if confined:
        return {"level": "low", "reasons": ["the tests run confined (no network, only the project folder)"],
                "reversible": False}
    if wrote_since_last_run:
        # Medium, not high: the run cannot read MAYANK's home or the person's credential folders (S1,
        # kernel.confine.deny_private) and cannot approve or grant anything (api.py approver secret).
        return {"level": "medium", "reasons": [f"it runs code MAYANK just wrote ({wrote_since_last_run} change"
                                               f"{'s' if wrote_since_last_run != 1 else ''} since the last run) on this "
                                               "computer, unconfined; a test run cannot be undone"],
                "reversible": False}
    return {"level": "low", "reasons": ["it re-runs the configured tests on code already there, with no change since "
                                        "the last run"], "reversible": False}


def words(r: dict | None) -> str:
    """One line a person reads: the level and its reasons."""
    if not r:
        return ""
    return f"{r['level']} risk: " + "; ".join(r.get("reasons") or [])


def at_most(level: str, ceiling: str | None) -> bool:
    return ceiling in LEVELS and LEVELS.get(level, 2) <= LEVELS[ceiling]
