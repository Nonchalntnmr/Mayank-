"""scripts/scan_identity.py on a throwaway repository with fake identifiers (safety audit H10).

`--history` counts what BASE already holds as inherited, so it never reports `main`'s own exposure;
`--tree` reads every file of one tree whole, and does. The hostname's first label is a marker of its
own: a shell prompt or an ssh line spells `name`, not `name.local`. Nothing about this machine is
involved: the identifiers come from SCAN_IDENTITY_MARKERS.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MARKS = {"home path": "/home/fakeperson", "username ($USER)": "fakeperson", "hostname": "fakebox-studio.local"}


def _env(tmp: Path, marks: dict[str, str]) -> dict[str, str]:
    path = tmp / "marks.json"
    path.write_text(json.dumps(marks))
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(PYTHONPATH=str(ROOT / "src"), SCAN_IDENTITY_MARKERS=str(path),
               GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
               GIT_AUTHOR_NAME="T", GIT_AUTHOR_EMAIL="t@example.com",
               GIT_COMMITTER_NAME="T", GIT_COMMITTER_EMAIL="t@example.com")
    return env


def _git(repo: Path, env: dict, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, env=env, capture_output=True, text=True, check=True).stdout


def _commit(repo: Path, env: dict, files: dict[str, str], message: str) -> str:
    for name, text in files.items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text(text)
    _git(repo, env, "add", "-A")
    _git(repo, env, "commit", "-qm", message)
    return _git(repo, env, "rev-parse", "HEAD").strip()


def _scan(cwd: Path, env: dict, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "scan_identity.py"), *args],
                          cwd=cwd, env=env, capture_output=True, text=True)


def _count(out: str, label: str) -> int | None:
    """The count on a label's row (diff and tree modes), or None when the scan has no such label."""
    m = re.search(rf"^  {re.escape(label)} +(\d+)", out, re.MULTILINE)
    return int(m.group(1)) if m else None


def test_h10_the_hostname_label_is_a_marker_of_its_own(tmp_path):
    env = _env(tmp_path, MARKS)
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, env, "init", "-q", "-b", "main")
    _commit(repo, env, {"a.txt": "x\n"}, "base")
    _commit(repo, env, {"notes.md": "ssh FakeBox-Studio, then run the suite there\n"}, "notes")

    r = _scan(repo, env, "HEAD~1")  # the diff mode: the full name never appears, its first label does
    assert r.returncode == 1, r.stdout + r.stderr
    assert (_count(r.stdout, "hostname"), _count(r.stdout, "hostname label")) == (0, 1)
    assert re.search(r"^  hostname label +1 +in: notes\.md$", r.stdout, re.MULTILINE)
    assert "fakebox" not in r.stdout.lower()  # never a value

    r = _scan(repo, _env(tmp_path, {**MARKS, "hostname": "fbx.local"}), "--tree")  # a label under 6 characters
    assert (_count(r.stdout, "hostname"), _count(r.stdout, "hostname label")) == (0, None), r.stdout
    r = _scan(repo, _env(tmp_path, {**MARKS, "hostname": "fakebox-studio"}), "--tree")  # no domain: no second row
    assert (_count(r.stdout, "hostname"), _count(r.stdout, "hostname label")) == (1, None), r.stdout


def test_h10_tree_reports_what_main_exposes_and_history_counts_as_inherited(tmp_path):
    env = _env(tmp_path, MARKS)
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, env, "init", "-q", "-b", "main")
    clean = _commit(repo, env, {"README.md": "# Calc\n", "docs/guide.md": "Run it.\n"}, "clean")
    run = '{"cwd": "/home/fakeperson/sandbox", "log": "/home/fakeperson/sandbox/log.txt"}\n'
    _commit(repo, env, {"experiments/run.json": run}, "a run log, pushed with main")
    _git(repo, env, "checkout", "-qb", "feat")
    _commit(repo, env, {"experiments/run.json": run + '{"note": "rerun"}\n', "README.md": "# Calc 2\n"}, "feat")

    hist = _scan(repo, env, "--history", "main")  # the gate: the run log's identifiers are main's, inherited
    assert hist.returncode == 0, hist.stdout + hist.stderr
    assert re.search(r"^  home path +content: 0 commits .* blobs: 0 \(\+1 as on main\)", hist.stdout, re.MULTILINE)

    for cwd in (repo, repo / "docs"):  # from a subfolder too: the whole tree, paths from its top
        tree = _scan(cwd, env, "--tree")
        assert tree.returncode == 1, tree.stdout + tree.stderr
        assert tree.stdout.startswith("tree of HEAD: 3 files read whole")
        assert (_count(tree.stdout, "home path"), _count(tree.stdout, "username ($USER)")) == (2, 2)
        assert re.search(r"^  home path +2 in 1 file\(s\)\n      experiments/run\.json: 2$", tree.stdout, re.MULTILINE)
        assert _count(tree.stdout, "hostname") == 0 and "fakeperson" not in tree.stdout.lower()  # never a value

    assert _scan(repo, env, "--tree", "main").returncode == 1
    before = _scan(repo, env, "--tree", clean)  # an older REF: the tree as it was then
    assert before.returncode == 0, before.stdout + before.stderr
    assert before.stdout.startswith(f"tree of {clean}: 2 files read whole") and _count(before.stdout, "home path") == 0

    for bad in (["--tree", "--history"], ["--tree", "main", "feat"], ["--tree", "--head", "feat"],
                ["--tree", "--untracked"], ["--tree", "no-such-ref"]):
        assert _scan(repo, env, *bad).returncode == 2, bad


def test_a_commit_whose_committer_is_this_machines_identity_fails_the_history_gate(tmp_path):
    """Pushing publishes a commit's author and committer. A rebase restamps the committer from the local identity, so a
    branch clean in content and messages can still publish the person's name: the gate fails on it."""
    env = _env(tmp_path, {**MARKS, "git user.name": "Fake Person Name"})
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, env, "init", "-q", "-b", "main")
    _commit(repo, env, {"README.md": "# Calc\n"}, "clean")
    _git(repo, env, "checkout", "-qb", "feat")
    _commit(repo, env, {"calc.py": "x = 1\n"}, "clean content, clean message")
    assert _scan(repo, env, "--history", "main").returncode == 0                 # committer "T": nothing to publish
    restamped = {**env, "GIT_COMMITTER_NAME": "Fake Person Name"}
    _git(repo, restamped, "commit", "-q", "--amend", "--no-edit")                 # as a rebase without the project identity does
    hist = _scan(repo, env, "--history", "main")
    assert hist.returncode == 1, hist.stdout + hist.stderr
    assert re.search(r"^  git user\.name +content: 0 commits .* author/committer: 1$", hist.stdout, re.MULTILINE)
    assert "fake person name" not in hist.stdout.lower()                          # counts, never the value
