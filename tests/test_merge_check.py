"""scripts/merge_check.py: a merge that leaves out commits pushed just before it names them, instead of
losing them (#81 merged 1ce62e0 while its branch was at 05f38a1). Offline: a bare repository stands in
for GitHub."""

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import merge_check  # noqa: E402

IDENT = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@invalid", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@invalid"}


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, env={**os.environ, **IDENT}, capture_output=True, text=True, check=True).stdout.strip()


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """GitHub's view of a pull request (`seen`) and its branch, one commit further (`late`)."""
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)   # no hooks or settings of this machine's
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    origin, work = tmp_path / "origin.git", tmp_path / "work"
    git(tmp_path, "init", "--quiet", "--bare", str(origin))
    git(tmp_path, "init", "--quiet", "-b", "main", str(work))
    git(work, "remote", "add", "origin", str(origin))

    def commit(message):
        (work / "f.txt").write_text(message)
        git(work, "add", "f.txt")
        git(work, "commit", "--quiet", "-m", message)
        return git(work, "rev-parse", "HEAD")

    commit("base")
    git(work, "push", "--quiet", "origin", "main")
    git(work, "checkout", "--quiet", "-b", "site/demo")
    seen = commit("the first pass")
    git(work, "push", "--quiet", "origin", "site/demo")
    late = commit("the narration")               # pushed after GitHub last read the pull request
    git(work, "push", "--quiet", "origin", "site/demo")
    git(work, "checkout", "--quiet", "main")
    monkeypatch.chdir(work)
    return {"work": work, "seen": seen, "late": late}


def test_a_merge_of_a_stale_head_names_the_commit_it_left_out(repo, tmp_path, monkeypatch, capsys):
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    assert merge_check.main(["--merged-head", repo["seen"], "--branch", "site/demo"]) == 1
    err = capsys.readouterr().err
    assert f"1 commit(s) on site/demo are not in the merge, which took {repo['seen'][:7]}" in err
    assert f"{repo['late'][:7]} the narration" in err and "follow-up pull request" in err
    assert "the narration" in summary.read_text()


def test_a_merge_of_the_branch_tip_passes(repo, capsys):
    assert merge_check.main(["--merged-head", repo["late"], "--branch", "site/demo"]) == 0
    assert "took every commit of site/demo" in capsys.readouterr().out


def test_a_branch_deleted_after_its_merge_is_not_an_error(repo, capsys):
    git(repo["work"], "push", "--quiet", "origin", "--delete", "site/demo")
    assert merge_check.main(["--merged-head", repo["seen"], "--branch", "site/demo"]) == 0
    assert "can no longer be fetched" in capsys.readouterr().out


@pytest.mark.parametrize("head, branch", [("1ce62e0", "site/demo"), ("x" * 40, "site/demo"),
                                          ("a" * 40, "-u"), ("a" * 40, "x..y"), ("a" * 40, "a b")])
def test_inputs_that_are_not_a_commit_and_a_branch_are_refused(repo, head, branch):
    assert merge_check.main([f"--merged-head={head}", f"--branch={branch}"]) == 2   # as the workflow passes them


def test_the_workflow_checks_every_merge_and_keeps_the_branch_name_out_of_the_shell():
    wf = (ROOT / ".github" / "workflows" / "merge-check.yml").read_text(encoding="utf-8")
    assert re.search(r"pull_request:\n\s+types: \[closed\]", wf)
    assert "if: github.event.pull_request.merged == true" in wf and "fetch-depth: 0" in wf
    run = re.search(r"^\s+run: (.+)$", wf, re.M).group(1)
    assert "${{" not in run and '"$HEAD_REF"' in run and '"$MERGED_HEAD"' in run   # the author's text, as an argument
    assert "HEAD_REF: ${{ github.event.pull_request.head.ref }}" in wf
    assert "MERGED_HEAD: ${{ github.event.pull_request.head.sha }}" in wf
