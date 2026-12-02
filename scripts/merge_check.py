#!/usr/bin/env python3
"""After a pull request is merged: did the merge take every commit its branch had?

GitHub merges the head it last saw. A commit pushed moments before a merge can be missing from that
view, and nothing refuses such a merge: #81 was merged at 1ce62e0 while its branch was already at
05f38a1, and the narrated demo had to follow in #82. This compares the head that was merged with the
branch as it is now, and fails, naming every commit left out, so they go into a follow-up pull
request instead of being lost.

    python scripts/merge_check.py --merged-head SHA --branch NAME [--remote origin]

Exit 0: the merge holds every commit (or the branch is gone, or lives in a fork). Exit 1: commits
were left out. Exit 2: an input is not a commit id or a branch name.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys


def _git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], capture_output=True, text=True)


def left_out(merged_head: str, branch: str, remote: str = "origin") -> list[str] | None:
    """The commits on the branch that the merged head does not contain, oldest first ("<sha> <subject>");
    None when the branch cannot be fetched (deleted after the merge, or a fork's)."""
    ref = f"refs/merge-check/{branch}"
    if _git("fetch", "--quiet", "--no-tags", remote, f"+refs/heads/{branch}:{ref}").returncode != 0:
        return None
    log = _git("log", "--reverse", "--format=%h %s", f"{merged_head}..{ref}")
    if log.returncode != 0:
        raise SystemExit(f"merge_check: git log failed: {log.stderr.strip()}")
    return [line for line in log.stdout.splitlines() if line.strip()]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--merged-head", required=True, help="the head commit the merge took (the event's head.sha)")
    ap.add_argument("--branch", required=True, help="the pull request's head branch")
    ap.add_argument("--remote", default="origin")
    a = ap.parse_args(argv)
    if not re.fullmatch(r"[0-9a-f]{40}", a.merged_head):
        print(f"merge_check: {a.merged_head!r} is not a full commit id", file=sys.stderr)
        return 2
    if _git("check-ref-format", "--branch", a.branch).returncode != 0 or a.branch.startswith("-"):
        print(f"merge_check: {a.branch!r} is not a branch name", file=sys.stderr)
        return 2
    missing = left_out(a.merged_head, a.branch, a.remote)
    if missing is None:
        print(f"merge_check: {a.branch} can no longer be fetched from {a.remote} (deleted, or a fork's): nothing to compare")
        return 0
    if not missing:
        print(f"merge_check: the merge took every commit of {a.branch} (its head, {a.merged_head[:7]})")
        return 0
    lines = [f"merge_check: {len(missing)} commit(s) on {a.branch} are not in the merge, which took {a.merged_head[:7]}:"]
    lines += [f"  {m}" for m in missing]
    lines += ["They were pushed after GitHub last read the pull request. Carry them onto the base branch in a",
              "follow-up pull request (git cherry-pick), or they are lost when the branch is deleted."]
    print("\n".join(lines), file=sys.stderr)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write("### Commits the merge left out\n\n" + "\n".join(f"- `{m.split(' ', 1)[0]}` {m.split(' ', 1)[-1]}" for m in missing)
                    + "\n\nCarry them onto the base branch in a follow-up pull request.\n")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
