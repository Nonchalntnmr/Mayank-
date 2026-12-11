#!/usr/bin/env python3
"""Merge a pull request into a protected main without publishing a personal email address.

GitHub's merge button and its API (`gh pr merge`) author the merge commit with the account's primary
email, even with "Keep my email addresses private" on; `--author-email` with the noreply address is
refused ("Invalid email address"), and `--rebase` stamps the personal address as the committer of every
commit. This merges with git instead, under the account's own noreply identity, and lands the merge
with two plain pushes, never forced, so branch protection still decides:

1. refuse unless the pull request is open, from this repository, into --base, and its head is --head
   (the head that was tested);
2. fetch, and make M: a merge commit whose first parent is the remote's main and second the head, made
   with git plumbing (no checkout, so no file in any working tree changes), authored and committed by
   `<login> <id+login@users.noreply.github.com>`, read from the GitHub account;
3. fail closed: every commit in origin/main..M may carry only noreply or bot addresses, as author,
   committer, any other identity header, or anywhere in its message. Where `scripts/scan_identity.py`
   exists (ALTER), its history scan of origin/main..M must find nothing too. A finding is printed as a
   label, never the value, and nothing is pushed;
4. push M to the pull request's branch: a fast-forward, since M contains the head. Its CI runs on M;
5. wait until every check main's branch protection requires has succeeded on M;
6. if main has not moved since M was made (and CI's test merge of M has M's tree), push M to main: a
   fast-forward, which protection accepts only because the required checks passed on M. If main moved,
   or the push loses a race, go back to 2 with the pull request's new head, M;
7. verify: the pull request is MERGED, main is M, M's author and committer are noreply addresses, and
   main's tree is the tree CI tested.

    python scripts/merge_pr.py --pr N --head SHA [--dry-run] [--remote origin] [--base main]
    python scripts/merge_pr.py --check-commits BASE HEAD    # the address rule alone, offline (CI uses it)

--dry-run does steps 1 to 3 and pushes nothing. Exit 0: merged and verified (or the dry run or the
check passed); 1: refused, and main is unchanged; 2: bad input; 3: main is M but a verification failed.
The output never holds an email address: anything shaped like one is replaced before it is printed.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

NOREPLY_DOMAIN = "users.noreply.github.com"
# Addresses that belong to a service, not a person. As author or committer: GitHub's own web-flow
# committer. Named in a message as well: Dependabot's sign-off and the co-author trailer written below.
BOT_IDENTITIES = frozenset({"noreply@github.com"})
BOT_MENTIONS = BOT_IDENTITIES | {"support@github.com", "noreply@anthropic.com"}
TRAILER = "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
# An address as it appears in text: one character class per part, no nested repetition.
EMAIL = re.compile(r"[A-Za-z0-9._%+\[\]-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
NOREPLY_LOCAL = re.compile(r"[A-Za-z0-9._+\[\]-]+")
SHA = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
GITHUB_ACTIONS_APP = 15368


class Refused(Exception):
    """Stop: main has not changed. The text never holds an address."""


class Unverified(Exception):
    """Main is M, but a check after the push failed."""


def redact(text: str) -> str:
    return EMAIL.sub("<address>", text)


# --- the address rule (scripts/hooks/pre-push applies the same one) -----------------------------------

def allowed_identity(address: str) -> bool:
    """An author, committer or tagger address that is no person's own: a GitHub noreply or GitHub itself."""
    a = address.strip().lower()
    local, at, domain = a.rpartition("@")
    if not at or not local:
        return False
    if domain == NOREPLY_DOMAIN:
        return NOREPLY_LOCAL.fullmatch(local) is not None   # not "me@mail.example@users.noreply..."
    return a in BOT_IDENTITIES


def allowed_mention(address: str) -> bool:
    """An address named in a message or another header."""
    return allowed_identity(address) or address.strip().lower() in BOT_MENTIONS


def object_findings(raw: bytes) -> list[str]:
    """Labels for every address in one raw commit or tag object that is not allowed. Never the values."""
    text = raw.decode("utf-8", errors="replace")
    head, _, message = text.partition("\n\n")
    labels: list[str] = []
    seen: set[str] = set()
    for line in head.split("\n"):
        nested = line.startswith(" ")            # a continuation line: gpgsig, or a mergetag's embedded tag
        body = line[1:] if nested else line
        key = body.split(" ", 1)[0]
        if key in ("author", "committer", "tagger"):
            name = f"mergetag {key}" if nested else key
            if not nested:
                seen.add(key)
            m = re.fullmatch(r"\w+ [^<>]*<([^<>]*)>[^<>]*", body)
            if m is None:
                labels.append(f"{name} line is unreadable")
            elif not allowed_identity(m.group(1)):
                labels.append(f"{name} is not a noreply address")
            continue
        if any(not allowed_mention(e) for e in EMAIL.findall(body)):
            labels.append("a header carries an address that is not a noreply address")
    is_commit = head.startswith("tree ")
    for key in ("author", "committer") if is_commit else ():
        if key not in seen:
            labels.append(f"{key} is missing")
    if any(not allowed_mention(e) for e in EMAIL.findall(message)):
        labels.append("the message names an address that is not a noreply address")
    return list(dict.fromkeys(labels))


# --- git ----------------------------------------------------------------------------------------------

@dataclass
class Push:
    kind: str      # "ok", "moved" (not a fast-forward: the branch moved), "declined" (the server said no), "failed"
    detail: str


def resumable(git, head: str, main: str, message: str) -> bool:
    """True when HEAD is a merge this script made for this pull request on top of the current MAIN: two parents, the
    first being MAIN, and this pull request's merge message. Such a head is resumed, never merged again."""
    parents = git.parents(head)
    if len(parents) != 2 or parents[0] != main:
        return False
    first = git.out("log", "-1", "--format=%B", head, check=False).splitlines()
    return bool(first) and first[0] == message.splitlines()[0]


class Git:
    """The git commands the flow needs. Pushes are built in one place, and never forced."""

    def __init__(self, cwd: str | os.PathLike | None = None, remote: str = "origin"):
        self.cwd = cwd
        self.remote = remote

    def run(self, *args: str, input: bytes | None = None, env: dict | None = None,
            check: bool = True) -> subprocess.CompletedProcess:
        e = {**os.environ, "GIT_TERMINAL_PROMPT": "0", **(env or {})}
        r = subprocess.run(["git", *args], cwd=self.cwd, input=input, env=e, capture_output=True)
        if check and r.returncode:
            err = r.stderr.decode("utf-8", "replace").strip().splitlines()
            raise Refused(f"git {args[0]} failed: {redact(err[-1] if err else '')}")
        return r

    def out(self, *args: str, **kw) -> str:
        return self.run(*args, **kw).stdout.decode("utf-8", "replace").strip()

    def top(self) -> Path:
        return Path(self.out("rev-parse", "--show-toplevel"))

    def resolve(self, rev: str) -> str | None:
        if rev.startswith("-"):
            return None
        r = self.run("rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}", check=False)
        return (r.stdout.decode().strip() or None) if r.returncode == 0 else None

    def tracking(self, branch: str) -> str:
        return f"refs/remotes/{self.remote}/{branch}"

    def fetch(self, *branches: str) -> None:
        self.run("fetch", "--quiet", "--no-tags", self.remote,
                 *(f"+refs/heads/{b}:{self.tracking(b)}" for b in branches))

    def remote_tip(self, branch: str) -> str | None:
        ref = f"refs/heads/{branch}"
        for line in self.out("ls-remote", self.remote, ref).splitlines():
            sha, _, name = line.partition("\t")
            if name == ref:
                return sha
        return None

    def is_ancestor(self, a: str, b: str) -> bool:
        return self.run("merge-base", "--is-ancestor", a, b, check=False).returncode == 0

    def merge_tree(self, base: str, head: str) -> str | None:
        """The merged tree, or None when the two conflict. Touches no index and no working tree."""
        r = self.run("merge-tree", "--write-tree", "--no-messages", base, head, check=False)
        if r.returncode == 1:
            return None
        if r.returncode:
            raise Refused("git merge-tree failed (git 2.38 or later is needed)")
        return r.stdout.decode().split()[0]

    def commit_tree(self, tree: str, parents: list[str], message: str, name: str, email: str) -> str:
        ident = {"GIT_AUTHOR_NAME": name, "GIT_AUTHOR_EMAIL": email,
                 "GIT_COMMITTER_NAME": name, "GIT_COMMITTER_EMAIL": email}
        args = ["commit-tree", "--no-gpg-sign"]   # a signature would name a key, and the key an identity
        for p in parents:
            args += ["-p", p]
        return self.out(*args, "-F", "-", tree, input=message.encode(), env=ident)

    def rev_list(self, base: str, head: str) -> list[str]:
        return self.out("rev-list", head, f"^{base}").split()

    def raw_objects(self, shas: list[str]) -> dict[str, bytes]:
        out = self.run("cat-file", "--batch", input="".join(f"{s}\n" for s in shas).encode()).stdout
        objs, i = {}, 0
        for sha in shas:
            nl = out.index(b"\n", i)
            header = out[i:nl].split()
            if len(header) < 3:
                raise Refused(f"cannot read object {sha[:7]}")
            size = int(header[2])
            objs[sha] = out[nl + 1:nl + 1 + size]
            i = nl + 1 + size + 1
        return objs

    def tree(self, rev: str) -> str:
        return self.out("rev-parse", f"{rev}^{{tree}}")

    def parents(self, rev: str) -> list[str]:
        return self.out("rev-list", "--parents", "-n", "1", rev).split()[1:]

    def fetch_merge_ref(self, number: int) -> str | None:
        """CI's test merge of the pull request (refs/pull/N/merge), or None while GitHub has none."""
        local = f"refs/merge-pr/{number}/tested"
        r = self.run("fetch", "--quiet", "--no-tags", self.remote, f"+refs/pull/{number}/merge:{local}", check=False)
        return self.resolve(local) if r.returncode == 0 else None

    def push(self, sha: str, branch: str) -> Push:
        """Push SHA to BRANCH as a fast-forward. No --force and no '+': the server refuses anything else."""
        target = f"refs/heads/{branch}"
        r = self.run("push", "--porcelain", self.remote, f"{sha}:{target}", check=False)
        out = r.stdout.decode("utf-8", "replace")
        err = r.stderr.decode("utf-8", "replace")
        remote_lines = "; ".join(redact(ln[7:].strip()) for ln in err.splitlines()
                                 if ln.startswith("remote:") and ln[7:].strip())
        for line in out.splitlines():
            parts = line.split("\t")
            if len(parts) >= 3 and parts[1].endswith(f":{target}"):
                flag, summary = parts[0], redact(parts[2])
                if flag in (" ", "="):
                    return Push("ok", summary)
                if flag == "!" and summary.startswith("[rejected]"):
                    return Push("moved", summary)
                if flag == "!":
                    return Push("declined", summary + (f" | {remote_lines}" if remote_lines else ""))
                return Push("failed", f"unexpected push status {flag!r}: {summary}")
        last = [redact(ln) for ln in err.strip().splitlines()][-3:]
        return Push("failed", " | ".join(last) or f"git push exited {r.returncode}")


# --- GitHub (read-only: every write is a git push) ----------------------------------------------------

@dataclass
class Protection:
    checks: list[tuple[str, int | None]]
    enforce_admins: bool
    reviews_required: bool = False
    linear_history: bool = False
    signatures: bool = False
    locked: bool = False


@dataclass
class PullRequest:
    number: int
    state: str          # OPEN, CLOSED, MERGED
    head_sha: str
    head_ref: str
    head_owner: str
    base_ref: str
    cross_repo: bool


@dataclass
class CheckRun:
    id: int
    name: str
    status: str
    conclusion: str | None
    app_id: int | None


def repo_of(url: str) -> str | None:
    """OWNER/NAME from a github.com remote URL."""
    m = re.fullmatch(r"(?:https://(?:[^@/]*@)?github\.com/|(?:ssh://)?git@github\.com[:/])([\w.-]+)/([\w.-]+?)(?:\.git)?/?",
                     url.strip())
    return f"{m.group(1)}/{m.group(2)}" if m else None


class GitHub:
    """Reads through the gh CLI, asking only for the fields it uses (an API answer can hold addresses)."""

    def __init__(self, repo: str):
        self.repo = repo

    @staticmethod
    def _gh(*args: str) -> str:
        r = subprocess.run(["gh", *args], capture_output=True, text=True)
        if r.returncode:
            raise Refused(f"gh {args[0]} failed: {redact(r.stderr.strip().splitlines()[-1] if r.stderr.strip() else '')}")
        return r.stdout

    @classmethod
    def canonical(cls, owner_name: str) -> str:
        """OWNER/NAME as GitHub names it now (a renamed repository's old name redirects)."""
        return cls._gh("repo", "view", owner_name, "--json", "nameWithOwner", "--jq", ".nameWithOwner").strip()

    def account(self) -> tuple[str, int]:
        login, uid = json.loads(self._gh("api", "user", "--jq", "[.login, .id]"))
        return login, int(uid)

    def protection(self, base: str) -> Protection | None:
        r = subprocess.run(["gh", "api", f"repos/{self.repo}/branches/{base}/protection", "--jq",
                            "{checks: [.required_status_checks.checks[]? | [.context, .app_id]],"
                            " contexts: (.required_status_checks.contexts // []),"
                            " admins: .enforce_admins.enabled, reviews: (.required_pull_request_reviews != null),"
                            " linear: .required_linear_history.enabled, signatures: .required_signatures.enabled,"
                            " lock: (.lock_branch.enabled // false)}"], capture_output=True, text=True)
        if r.returncode:
            if "404" in r.stderr:
                return None
            raise Refused(f"cannot read {base}'s protection: {redact(r.stderr.strip())}")
        d = json.loads(r.stdout)
        checks = [(c, a) for c, a in d["checks"]] or [(c, None) for c in d["contexts"]]
        return Protection(checks, bool(d["admins"]), bool(d["reviews"]), bool(d["linear"]),
                          bool(d["signatures"]), bool(d["lock"]))

    def pull(self, number: int) -> PullRequest:
        d = json.loads(self._gh("pr", "view", str(number), "-R", self.repo, "--json",
                                "number,state,headRefOid,headRefName,baseRefName,isCrossRepository,headRepositoryOwner",
                                "--jq", "{number, state, headRefOid, headRefName, baseRefName, isCrossRepository,"
                                        " owner: .headRepositoryOwner.login}"))
        return PullRequest(d["number"], d["state"], d["headRefOid"], d["headRefName"], d["owner"] or "",
                           d["baseRefName"], bool(d["isCrossRepository"]))

    def check_runs(self, sha: str) -> list[CheckRun]:
        out = self._gh("api", "--paginate", f"repos/{self.repo}/commits/{sha}/check-runs?per_page=100", "--jq",
                       ".check_runs[] | [.id, .name, .status, .conclusion, .app.id]")
        return [CheckRun(*json.loads(line)) for line in out.splitlines() if line.strip()]

    def statuses(self, sha: str) -> list[tuple[str, str]]:
        out = self._gh("api", f"repos/{self.repo}/commits/{sha}/status", "--jq", ".statuses[] | [.context, .state]")
        return [tuple(json.loads(line)) for line in out.splitlines() if line.strip()]


# --- the flow -----------------------------------------------------------------------------------------

def gate(git: Git, base: str, m: str, say: Callable[[str], None]) -> int:
    """Step 3's address rule over every commit in BASE..M. Raises Refused on any finding."""
    commits = git.rev_list(base, m)
    findings = [(sha, label) for sha, raw in git.raw_objects(commits).items() for label in object_findings(raw)]
    for sha, label in findings:
        say(f"  {sha[:7]}: {label}")
    if findings:
        raise Refused(f"{len(findings)} identity finding(s) in the {len(commits)} commit(s) the merge would "
                      "publish; nothing was pushed")
    return len(commits)


def identity_scan(top: Path, python: str, say: Callable[[str], None]) -> Callable[[str, str], None] | None:
    """ALTER's scripts/scan_identity.py --history BASE --head M, where the repository has it."""
    script = top / "scripts" / "scan_identity.py"
    if not script.is_file():
        say("no scripts/scan_identity.py in this repository: the address rule alone applies")
        return None

    def run(base: str, m: str) -> None:
        env = {**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, [str(top / "src"), os.environ.get("PYTHONPATH")]))}
        r = subprocess.run([python, str(script), "--history", base, "--head", m], cwd=top, env=env,
                           capture_output=True, text=True)
        lines = (r.stdout + r.stderr).splitlines()
        if r.returncode != 0:
            for line in lines:
                say(f"  scan: {redact(line)}")
            raise Refused(f"scripts/scan_identity.py --history found identifiers (or could not run), exit "
                          f"{r.returncode}; nothing was pushed")
        rows = [ln for ln in lines if "author/committer:" in ln]
        say(f"scan_identity --history: {len(rows)} labels, none found")
    return run


def check_states(runs: list[CheckRun], statuses: list[tuple[str, str]],
                 required: list[tuple[str, int | None]]) -> dict[str, str]:
    """Each required check's state on one commit: success, pending, missing, or 'failed (<conclusion>)'."""
    out = {}
    for context, app in required:
        mine = [r for r in runs if r.name == context and (app in (None, -1) or r.app_id == app)]
        if mine:
            latest = max(mine, key=lambda r: r.id)
            if latest.status != "completed":
                out[context] = "pending"
            else:
                out[context] = "success" if latest.conclusion == "success" else f"failed ({latest.conclusion})"
            continue
        st = [s for c, s in statuses if c == context] if app in (None, -1) else []
        if not st:
            out[context] = "missing"
        elif st[0] == "success":
            out[context] = "success"
        elif st[0] == "pending":
            out[context] = "pending"
        else:
            out[context] = f"failed ({st[0]})"
    return out


def preconditions(p: Protection | None, base: str) -> None:
    """The protection this flow relies on: a pushed merge must meet the same checks a merge button would."""
    if p is None:
        raise Refused(f"{base} is not protected: a pushed merge would meet no required check")
    if not p.checks:
        raise Refused(f"{base}'s protection requires no status check: a pushed merge would land untested")
    if not p.enforce_admins:
        raise Refused(f"{base}'s protection does not bind admins (enforce_admins is off): an admin's push "
                      "would bypass the required checks")
    if p.reviews_required:
        raise Refused(f"{base} requires a pull request review, which a pushed merge cannot meet")
    if p.linear_history:
        raise Refused(f"{base} requires linear history, which refuses a merge commit")
    if p.signatures:
        raise Refused(f"{base} requires signed commits; this tool does not sign (a signature names a key)")
    if p.locked:
        raise Refused(f"{base} is locked")


def merge_pr(number: int, expected_head: str, *, git: Git, gh, base: str = "main", dry_run: bool = False,
             scan: Callable[[str, str], None] | None = None, say: Callable[[str], None] = print,
             sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.monotonic,
             check_timeout: float = 3600, poll: float = 15, settle_timeout: float = 180,
             max_rounds: int = 3) -> str:
    """Steps 1 to 7 (1 to 3 with dry_run). Returns M. Raises Refused before main changes, Unverified after."""
    login, uid = gh.account()
    name, email = login, f"{uid}+{login}@{NOREPLY_DOMAIN}"
    if not allowed_identity(email):
        raise Refused("the account's noreply identity could not be formed")
    say(f"identity: {login}, the account's noreply address (account id {uid})")
    protection = gh.protection(base)
    preconditions(protection, base)
    required = protection.checks
    say(f"protection on {base}: {len(required)} required check(s), enforce_admins on")

    head = expected_head
    for round_no in range(1, max_rounds + 1):
        # 1. open, from this repository, into base, at the head that was tested
        pr = gh.pull(number)
        waited = 0.0
        while round_no > 1 and pr.state == "OPEN" and pr.head_sha != head and waited < settle_timeout:
            sleep(poll)        # GitHub can take a moment to show the head pushed in the last round
            waited += poll
            pr = gh.pull(number)
        if pr.state != "OPEN":
            raise Refused(f"#{number} is {pr.state}, not open")
        if pr.cross_repo:
            raise Refused(f"#{number} comes from a fork: its branch is not this repository's to push to")
        if pr.base_ref != base:
            raise Refused(f"#{number} targets {pr.base_ref}, not {base}")
        if pr.head_sha != head:
            what = "the head that was tested" if round_no == 1 else "the merge pushed in the last round"
            raise Refused(f"#{number}'s head is {pr.head_sha[:7]}, not {head[:7]} ({what})")
        if git.run("check-ref-format", "--branch", pr.head_ref, check=False).returncode or pr.head_ref.startswith("-"):
            raise Refused(f"#{number}'s branch name is not usable here")

        # 2. fetch, and make M with plumbing under the noreply identity
        git.fetch(base, pr.head_ref)
        if git.resolve(git.tracking(pr.head_ref)) != head:
            raise Refused(f"{pr.head_ref} on the remote is not at {head[:7]}")
        main = git.resolve(git.tracking(base))
        if main is None:
            raise Refused(f"cannot read {base} from the remote")
        if git.is_ancestor(head, main):
            raise Refused(f"{base} already contains {head[:7]}: nothing to merge")
        message = f"Merge pull request #{number} from {pr.head_owner}/{pr.head_ref}\n\n{TRAILER}\n"
        resumed = resumable(git, head, main, message)
        if resumed:
            # An earlier run made this M and pushed it to the branch, then stopped (a dropped connection): the head
            # IS M, sitting on the current main. Pick it up instead of stacking a second merge on top of it.
            m = head
            say(f"round {round_no}: resuming M {m[:7]}, made by an earlier run on {base} {main[:7]}")
        else:
            tree = git.merge_tree(main, head)
            if tree is None:
                raise Refused(f"{head[:7]} does not merge cleanly into {base}: resolve the conflict on the branch first")
            m = git.commit_tree(tree, [main, head], message, name, email)
            say(f"round {round_no}: M {m[:7]} = merge of {base} {main[:7]} (first parent) and {head[:7]}")

        # 3. fail closed on every address the merge would publish
        n = gate(git, main, m, say)
        say(f"identity gate: {n} commit(s) in {base}..M, every address a noreply or bot address")
        if scan is not None:
            scan(main, m)
        if dry_run:
            say("dry run: steps 1 to 3 passed; nothing was pushed")
            return m

        # 4. M onto the pull request's branch: a fast-forward (already there when resuming)
        res = git.push(m, pr.head_ref) if not resumed else None
        if res is not None and res.kind != "ok":
            raise Refused(f"pushing M to {pr.head_ref} did not go through ({res.kind}: {res.detail}); {base} is unchanged")
        if res is not None:
            say(f"pushed M to {pr.head_ref}: a fast-forward from {head[:7]}")

        # 5. every required check must succeed on M
        deadline, last = clock() + check_timeout, None
        while True:
            states = check_states(gh.check_runs(m), gh.statuses(m), required)
            failed = {c: s for c, s in states.items() if s.startswith("failed")}
            if failed:
                raise Refused("required check(s) did not succeed on M: "
                              + ", ".join(f"{c}: {s}" for c, s in failed.items()) + f"; {base} is unchanged")
            if all(s == "success" for s in states.values()):
                say(f"every required check passed on M: {', '.join(states)}")
                break
            if states != last:
                say("waiting for the required checks on M: " + ", ".join(f"{c}={s}" for c, s in states.items()))
                last = states
            if clock() > deadline:
                raise Refused(f"timed out waiting for the required checks on M; {base} is unchanged")
            sleep(poll)

        # 6. land M on main only if main has not moved, and only as a fast-forward
        git.fetch(base)
        now = git.resolve(git.tracking(base))
        if now != main:
            say(f"{base} moved from {main[:7]} to {now[:7] if now else '?'} after M was made: merging again")
            head = m
            continue
        tested = tested_tree(git, number, main, m, sleep=sleep, poll=poll, patience=settle_timeout)
        res = git.push(m, base)
        if res.kind == "moved":
            say(f"{base} moved while M was pushed ({res.detail}): merging again, never forcing")
            head = m
            continue
        if res.kind != "ok":
            raise Refused(f"{base} refused M ({res.kind}: {res.detail})")
        say(f"pushed M to {base}: a fast-forward from {main[:7]}")

        # 7. verify
        verify(git, gh, number, m, base, tested, sleep=sleep, poll=poll, patience=settle_timeout, say=say)
        return m
    raise Refused(f"{base} kept moving: gave up after {max_rounds} rounds; #{number}'s head is now {head[:7]}")


def tested_tree(git: Git, number: int, main: str, m: str, *, sleep, poll: float, patience: float) -> str:
    """The tree of CI's test merge of M into main (refs/pull/N/merge); it must be M's own tree."""
    waited = 0.0
    while True:
        ref = git.fetch_merge_ref(number)
        if ref == m:
            return git.tree(m)
        if ref and git.parents(ref) == [main, m]:
            t = git.tree(ref)
            if t != git.tree(m):
                raise Refused("CI's test merge of M has a different tree from M; main is unchanged")
            return t
        if waited >= patience:
            raise Refused(f"refs/pull/{number}/merge is not a merge of main and M yet; main is unchanged")
        sleep(poll)
        waited += poll


def verify(git: Git, gh, number: int, m: str, base: str, tested: str, *, sleep, poll: float, patience: float,
           say: Callable[[str], None]) -> None:
    problems = []
    waited, state = 0.0, gh.pull(number).state
    while state != "MERGED" and waited < patience:
        sleep(poll)
        waited += poll
        state = gh.pull(number).state
    if state != "MERGED":
        problems.append(f"#{number} shows {state}, not MERGED")
    if git.remote_tip(base) != m:
        problems.append(f"{base} on the remote is not M")
    git.fetch(base)
    labels = object_findings(git.raw_objects([m])[m])
    if labels:
        problems.append("M: " + ", ".join(labels))
    if git.tree(git.tracking(base)) != tested:
        problems.append(f"{base}'s tree is not the tree CI tested")
    if problems:
        raise Unverified("; ".join(problems))
    say(f"verified: #{number} MERGED; {base} is M ({m[:7]}); M's author and committer are noreply addresses; "
        f"{base}'s tree is the tree CI tested ({tested[:7]})")


def check_commits(base: str, head: str, git: Git | None = None, say: Callable[[str], None] = print) -> int:
    """The address rule over every commit in BASE..HEAD, offline. 0 clean, 1 findings, 2 bad input."""
    git = git or Git()
    if re.fullmatch(r"0+", base):
        say("no earlier commit to compare with (a new branch): nothing to check")
        return 0
    b, h = git.resolve(base), git.resolve(head)
    if b is None or h is None:
        say(f"merge_pr: {'BASE' if b is None else 'HEAD'} is not a commit")
        return 2
    try:
        n = gate(git, b, h, say)
    except Refused as e:
        say(f"merge_pr: {e}. Re-make those commits with the noreply identity (see docs/release/MERGING.md).")
        return 1
    say(f"merge_pr: {n} commit(s) checked; every address is a noreply or bot address")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--pr", type=int, help="the pull request's number")
    ap.add_argument("--head", help="the full commit id of the head that was tested")
    ap.add_argument("--dry-run", action="store_true", help="steps 1 to 3 only: make and check M, push nothing")
    ap.add_argument("--remote", default="origin")
    ap.add_argument("--base", default="main")
    ap.add_argument("--repo", help="OWNER/NAME; must match the repository the remote points to")
    ap.add_argument("--timeout", type=float, default=3600, help="seconds to wait for the required checks")
    ap.add_argument("--check-commits", nargs=2, metavar=("BASE", "HEAD"),
                    help="only apply the address rule to BASE..HEAD (offline; CI's commit-identity job)")
    a = ap.parse_args(argv)

    def say(text: str) -> None:
        print(redact(text), flush=True)

    if a.check_commits:
        return check_commits(*a.check_commits, say=say)
    if a.pr is None or a.head is None or not SHA.fullmatch(a.head or ""):
        print("merge_pr: give --pr N and --head with the full commit id of the tested head", file=sys.stderr)
        return 2
    try:
        git = Git(remote=a.remote)
        top = git.top()
        named = repo_of(git.out("remote", "get-url", a.remote))
        if named is None:
            raise Refused(f"the remote {a.remote} is not a github.com repository")
        repo = GitHub.canonical(named)
        if a.repo and GitHub.canonical(a.repo).lower() != repo.lower():
            raise Refused(f"--repo {a.repo} is not the repository {a.remote} points to ({repo})")
        say(f"merge_pr: {repo} #{a.pr} at {a.head[:7]}{' (dry run)' if a.dry_run else ''}")
        scan = identity_scan(top, sys.executable, say)
        merge_pr(a.pr, a.head, git=git, gh=GitHub(repo), base=a.base, dry_run=a.dry_run, scan=scan, say=say,
                 check_timeout=a.timeout)
        return 0
    except Refused as e:
        print(f"merge_pr: refused: {redact(str(e))}", file=sys.stderr)
        return 1
    except Unverified as e:
        print(f"merge_pr: {a.base} was updated, but verification failed: {redact(str(e))}", file=sys.stderr)
        return 3
    except KeyboardInterrupt:
        print(f"merge_pr: interrupted; anything pushed went to the pull request's branch only, unless "
              f"'pushed M to {a.base}' was printed", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
