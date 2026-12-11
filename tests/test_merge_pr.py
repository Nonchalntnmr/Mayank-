"""scripts/merge_pr.py: a pull request is merged by two plain pushes of a merge commit made under the account's
noreply identity, never by GitHub's merge button (which publishes the account's own address). Offline: a bare
repository stands in for GitHub's git side, and a fake for its API; it shows a pull request as merged once main
contains its head, and runs "CI" (with its test merge, refs/pull/N/merge) when asked about a commit."""

import importlib.machinery
import importlib.util
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import merge_pr  # noqa: E402

HOOK = ROOT / "scripts" / "hooks" / "pre-push"
NOREPLY = "7+octo@users.noreply.github.com"
GOOD = {"GIT_AUTHOR_NAME": "octo", "GIT_AUTHOR_EMAIL": NOREPLY, "GIT_COMMITTER_NAME": "octo",
        "GIT_COMMITTER_EMAIL": NOREPLY}
DUMMY = "someone@example.com"            # stands for a personal address: it must never be published or printed
ADDRESS = re.compile(r"[A-Za-z0-9._%+\[\]-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

_v = re.search(r"(\d+)\.(\d+)", subprocess.run(["git", "--version"], capture_output=True, text=True).stdout)
pytestmark = pytest.mark.skipif(not _v or (int(_v[1]), int(_v[2])) < (2, 38), reason="git merge-tree --write-tree needs git 2.38")


def git(cwd, *args, env=None, check=True):
    r = subprocess.run(["git", *args], cwd=cwd, env={**os.environ, **GOOD, **(env or {})}, capture_output=True, text=True)
    if check and r.returncode:
        raise AssertionError(f"git {args}: {r.stderr}")
    return r.stdout.strip()


def commit(work, name, text, env=None, message=None):
    (work / name).write_text(text)
    git(work, "add", name)
    git(work, "commit", "--quiet", "-m", message or f"add {name}", env=env)
    return git(work, "rev-parse", "HEAD")


class FakeGitHub:
    """GitHub's API over the bare repository: the pull request's head is its branch, MERGED once main holds it."""

    def __init__(self, origin, branch="feature", checks=("test",), conclusion="success", protection=None):
        self.origin, self.branch, self.checks, self.conclusion = origin, branch, checks, conclusion
        self.prot = protection or merge_pr.Protection([(c, merge_pr.GITHUB_ACTIONS_APP) for c in checks], True)
        self.asked: dict[str, int] = {}
        self.on_ci = None                 # called once per commit when its CI starts

    def account(self):
        return "octo", 7

    def protection(self, base):
        return self.prot

    def pull(self, number):
        head = git(self.origin, "rev-parse", f"refs/heads/{self.branch}")
        merged = subprocess.run(["git", "merge-base", "--is-ancestor", head, "main"], cwd=self.origin).returncode == 0
        return merge_pr.PullRequest(number, "MERGED" if merged else "OPEN", head, self.branch, "octo", "main", False)

    def check_runs(self, sha):
        n = self.asked[sha] = self.asked.get(sha, 0) + 1
        if n == 1:                       # CI starts: GitHub's test merge of the head into main
            tree = git(self.origin, "merge-tree", "--write-tree", "main", sha).split()[0]
            merge = git(self.origin, "commit-tree", tree, "-p", "main", "-p", sha, "-m", "test merge")
            git(self.origin, "update-ref", "refs/pull/7/merge", merge)
            if self.on_ci:
                self.on_ci(sha)
            return [merge_pr.CheckRun(1, c, "in_progress", None, merge_pr.GITHUB_ACTIONS_APP) for c in self.checks]
        return [merge_pr.CheckRun(2, c, "completed", self.conclusion, merge_pr.GITHUB_ACTIONS_APP) for c in self.checks]

    def statuses(self, sha):
        return []


class RecordingGit(merge_pr.Git):
    def __init__(self, *a, before_push=None, **kw):
        super().__init__(*a, **kw)
        self.pushes, self.before_push = [], before_push

    def run(self, *args, **kw):
        if args and args[0] == "push":
            self.pushes.append(args)
            if self.before_push:
                self.before_push(args)
        return super().run(*args, **kw)

    def pushed(self):
        return [(a[-1].split(":")[0], a[-1].split(":")[1].removeprefix("refs/heads/")) for a in self.pushes]


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)   # no hooks or settings of this machine's
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    origin, work = tmp_path / "origin.git", tmp_path / "work"
    git(tmp_path, "init", "--quiet", "--bare", "--initial-branch=main", str(origin))
    git(tmp_path, "init", "--quiet", "-b", "main", str(work))
    git(work, "remote", "add", "origin", str(origin))
    main0 = commit(work, "a.txt", "a\n")
    git(work, "push", "--quiet", "origin", "main")
    git(work, "checkout", "--quiet", "-b", "feature")

    class W:
        pass
    w = W()
    w.tmp, w.origin, w.work, w.main0 = tmp_path, origin, work, main0
    w.lines = []
    w.say = w.lines.append
    w.gh = FakeGitHub(origin)
    w.git = RecordingGit(work)
    w.tip = lambda ref: git(origin, "rev-parse", ref)
    return w


def publish(w, env=None, message=None):
    head = commit(w.work, "b.txt", "b\n", env=env, message=message)
    git(w.work, "push", "--quiet", "origin", "feature")
    return head


def run(w, head, **kw):
    kw.setdefault("sleep", lambda s: None)
    return merge_pr.merge_pr(7, head, git=w.git, gh=w.gh, say=w.say, poll=0, **kw)


def no_address_printed(w, *extra):
    text = "\n".join(w.lines + [str(e) for e in extra])
    assert not ADDRESS.search(text), "an address was printed"


def ident(repo, sha):
    return git(repo, "show", "-s", "--format=%ae|%ce|%an|%cn", sha).split("|")


def test_a_pull_request_merges_through_two_plain_pushes_under_the_noreply_identity(world):
    w = world
    head = publish(w)
    m = run(w, head)
    assert w.tip("main") == m and w.tip("feature") == m
    assert git(w.origin, "rev-list", "--parents", "-n1", m).split()[1:] == [w.main0, head]
    assert ident(w.origin, m) == [NOREPLY, NOREPLY, "octo", "octo"]
    assert git(w.origin, "show", "-s", "--format=%B", m) == \
        f"Merge pull request #7 from octo/feature\n\n{merge_pr.TRAILER}"
    assert w.git.pushed() == [(m, "feature"), (m, "main")]
    assert w.gh.pull(7).state == "MERGED"
    assert any(line.startswith("verified: #7 MERGED") for line in w.lines)
    no_address_printed(w)


@pytest.mark.parametrize("env, message, label", [
    ({"GIT_AUTHOR_EMAIL": DUMMY}, None, "author is not a noreply address"),
    ({"GIT_COMMITTER_EMAIL": DUMMY}, None, "committer is not a noreply address"),
    (None, f"add b\n\nSigned-off-by: Someone <{DUMMY}>", "the message names an address"),
])
def test_a_personal_address_anywhere_is_refused_before_anything_is_pushed(world, env, message, label):
    w = world
    head = publish(w, env=env, message=message)
    with pytest.raises(merge_pr.Refused) as e:
        run(w, head)
    assert w.git.pushes == []
    assert w.tip("main") == w.main0 and w.tip("feature") == head
    assert any(label in line and head[:7] in line for line in w.lines)
    no_address_printed(w, e.value)


@pytest.mark.parametrize("address, identity, mention", [
    (NOREPLY, True, True),
    ("octo@users.noreply.github.com", True, True),
    ("49699333+dependabot[bot]@users.noreply.github.com", True, True),
    ("7+Octo@USERS.NOREPLY.GITHUB.COM", True, True),
    ("noreply@github.com", True, True),
    ("support@github.com", False, True),
    ("noreply@anthropic.com", False, True),
    (DUMMY, False, False),
    ("me@mail.example@users.noreply.github.com", False, False),
    ("7+octo@users.noreply.github.com.example.org", False, False),
    ("users.noreply.github.com", False, False),
    ("", False, False),
])
def test_the_address_rule_and_the_hook_agree(address, identity, mention):
    loader = importlib.machinery.SourceFileLoader("pre_push_hook", str(HOOK))
    spec = importlib.util.spec_from_loader("pre_push_hook", loader)
    hook = importlib.util.module_from_spec(spec)
    loader.exec_module(hook)
    assert merge_pr.allowed_identity(address) is identity is hook.allowed_identity(address)
    assert merge_pr.allowed_mention(address) is mention is hook.allowed_mention(address)
    assert (merge_pr.BOT_IDENTITIES, merge_pr.BOT_MENTIONS, merge_pr.EMAIL.pattern) == \
        (hook.BOT_IDENTITIES, hook.BOT_MENTIONS, hook.EMAIL.pattern)


def test_a_head_that_is_not_the_tested_head_is_refused(world):
    w = world
    tested = publish(w)
    commit(w.work, "c.txt", "c\n")
    git(w.work, "push", "--quiet", "origin", "feature")        # a push after the tests ran
    with pytest.raises(merge_pr.Refused, match="not " + tested[:7]):
        run(w, tested)
    assert w.git.pushes == [] and w.tip("main") == w.main0


def test_a_failed_required_check_stops_before_main(world):
    w = world
    w.gh.conclusion = "failure"
    head = publish(w)
    with pytest.raises(merge_pr.Refused, match=r"test: failed \(failure\)"):
        run(w, head)
    m = w.tip("feature")
    assert w.git.pushed() == [(m, "feature")]                    # M went to the branch only
    assert w.tip("main") == w.main0 and w.gh.pull(7).state == "OPEN"


def move_main(w):
    """Someone else's merge lands on main: another clone pushes to it."""
    other = w.tmp / "other"
    if not other.exists():
        git(w.tmp, "clone", "--quiet", str(w.origin), str(other))
    git(other, "pull", "--quiet", "--ff-only", "origin", "main")
    sha = commit(other, "z.txt", f"z{len(w.lines)}\n")
    git(other, "push", "--quiet", "origin", "HEAD:main")
    return sha


def test_main_moving_after_M_is_made_is_detected_and_merged_again(world):
    w = world
    head = publish(w)
    moved = []
    w.gh.on_ci = lambda sha: moved or moved.append((sha, move_main(w)))
    m2 = run(w, head)
    m1, other = moved[0]
    assert git(w.origin, "rev-list", "--parents", "-n1", m2).split()[1:] == [other, m1]   # main first, then the old M
    assert w.git.pushed() == [(m1, "feature"), (m2, "feature"), (m2, "main")]
    assert w.tip("main") == m2 and w.gh.pull(7).state == "MERGED"
    assert any("moved" in line and "merging again" in line for line in w.lines)
    for sha in git(w.origin, "rev-list", f"{w.main0}..{m2}").split():
        assert ident(w.origin, sha)[:2] == [NOREPLY, NOREPLY]


def test_a_push_that_loses_the_race_for_main_is_never_forced(world):
    w = world
    head = publish(w)
    raced = []

    def before_push(args):
        if args[-1].endswith(":refs/heads/main") and not raced:
            raced.append(move_main(w))                            # main moves between the check and the push

    w.git.before_push = before_push
    m2 = run(w, head)
    assert raced and subprocess.run(["git", "merge-base", "--is-ancestor", raced[0], m2], cwd=w.origin).returncode == 0
    assert w.tip("main") == m2
    for args in w.git.pushes:
        assert not {"-f", "--force", "--force-with-lease", "--force-if-includes", "--mirror"} & set(args)
        assert not args[-1].startswith("+") and args[:2] == ("push", "--porcelain")
    assert [b for _, b in w.git.pushed()] == ["feature", "main", "feature", "main"]   # the first main push was refused
    assert any("moved while M was pushed" in line for line in w.lines)


def test_a_dry_run_makes_and_checks_M_and_pushes_nothing(world):
    w = world
    head = publish(w)
    m = run(w, head, dry_run=True)
    assert w.git.pushes == [] and w.tip("main") == w.main0 and w.tip("feature") == head
    assert ident(w.work, m)[:2] == [NOREPLY, NOREPLY]
    assert w.lines[-1] == "dry run: steps 1 to 3 passed; nothing was pushed"


@pytest.mark.parametrize("protection, why", [
    (None, "not protected"),
    (merge_pr.Protection([], True), "requires no status check"),
    (merge_pr.Protection([("test", 15368)], False), "enforce_admins is off"),
    (merge_pr.Protection([("test", 15368)], True, reviews_required=True), "review"),
    (merge_pr.Protection([("test", 15368)], True, linear_history=True), "linear history"),
])
def test_protection_that_would_let_a_pushed_merge_skip_its_checks_is_refused(world, protection, why):
    w = world
    w.gh.protection = lambda base: protection
    head = publish(w)
    with pytest.raises(merge_pr.Refused, match=why):
        run(w, head)
    assert w.git.pushes == []


def test_a_conflict_is_refused(world):
    w = world
    head = commit(w.work, "a.txt", "branch\n")
    git(w.work, "push", "--quiet", "origin", "feature")
    git(w.work, "checkout", "--quiet", "main")
    commit(w.work, "a.txt", "main\n")
    git(w.work, "push", "--quiet", "origin", "main")
    with pytest.raises(merge_pr.Refused, match="does not merge cleanly"):
        run(w, head)
    assert w.git.pushes == []


@pytest.mark.parametrize("code", [0, 1])
def test_scan_identity_is_run_on_the_merge_and_a_finding_stops_it(world, code):
    w = world
    (w.work / "scripts").mkdir()
    (w.work / "scripts" / "scan_identity.py").write_text(
        "import sys\nassert sys.argv[1] == '--history' and sys.argv[3] == '--head'\n"
        "print('history of x..y: 2 commits')\n"
        f"print('  git user.email   content: 0 commits   author/committer: {code}')\nsys.exit({code})\n")
    scan = merge_pr.identity_scan(w.work, sys.executable, w.say)
    head = publish(w)
    if code:
        with pytest.raises(merge_pr.Refused, match="scan_identity"):
            run(w, head, dry_run=True, scan=scan)
        assert any(line.startswith("  scan:   git user.email") for line in w.lines)
    else:
        run(w, head, dry_run=True, scan=scan)
        assert "scan_identity --history: 1 labels, none found" in w.lines
    assert w.git.pushes == []


def test_check_commits_is_the_rule_alone_and_prints_no_address(world, capsys, monkeypatch):
    w = world
    good = publish(w)
    git(w.work, "checkout", "--quiet", "-b", "bad")
    bad = commit(w.work, "c.txt", "c\n", env={"GIT_AUTHOR_EMAIL": DUMMY})
    monkeypatch.chdir(w.work)
    assert merge_pr.main(["--check-commits", w.main0, good]) == 0
    assert merge_pr.main(["--check-commits", good, bad]) == 1
    assert merge_pr.main(["--check-commits", "0" * 40, bad]) == 0
    assert merge_pr.main(["--check-commits", "--upload-pack=x", bad]) == 2
    out = capsys.readouterr().out
    assert f"{bad[:7]}: author is not a noreply address" in out and not ADDRESS.search(out)


def test_the_ci_job_needs_no_secret_and_applies_the_rule():
    wf = (ROOT / ".github" / "workflows" / "commit-identity.yml").read_text(encoding="utf-8")
    assert "permissions:\n  contents: read" in wf and "secrets." not in wf and "token" not in wf.lower()
    assert re.search(r"^  pull_request:", wf, re.M) and "fetch-depth: 0" in wf
    run_line = re.search(r"^\s+run: (.+)$", wf, re.M).group(1)
    assert run_line == 'python3 scripts/merge_pr.py --check-commits "$BASE" "$HEAD"'   # ids as arguments
    assert not ADDRESS.search(wf.replace("noreply", ""))


def test_the_pre_push_hook_refuses_a_personal_address_and_lets_noreply_through(world):
    w = world
    assert os.access(HOOK, os.X_OK), "git ignores a hook that is not executable"
    hooks = w.tmp / "hooks"
    hooks.mkdir()
    (hooks / "pre-push").write_bytes(HOOK.read_bytes())
    (hooks / "pre-push").chmod(0o755)
    git(w.work, "config", "core.hooksPath", str(hooks))
    git(w.work, "checkout", "--quiet", "main")
    good = commit(w.work, "g.txt", "g\n")
    git(w.work, "push", "--quiet", "origin", "main")
    assert w.tip("main") == good
    bad = commit(w.work, "h.txt", "h\n", env={"GIT_AUTHOR_EMAIL": DUMMY})
    r = subprocess.run(["git", "push", "origin", "main"], cwd=w.work, capture_output=True, text=True)
    assert r.returncode != 0 and w.tip("main") == good
    assert f"{bad[:7]} on refs/heads/main: author is not a noreply address" in r.stderr
    assert not ADDRESS.search(r.stderr)
    # what the remote already has is not checked again: a new branch on top of a pushed bad commit
    git(w.work, "push", "--quiet", "--no-verify", "origin", "main")
    git(w.work, "fetch", "--quiet", "origin")
    git(w.work, "checkout", "--quiet", "-b", "next")
    commit(w.work, "i.txt", "i\n")
    git(w.work, "push", "--quiet", "origin", "next")


def test_an_interrupted_run_is_resumed_from_its_own_M_not_merged_again(world):
    """A run made M, pushed it to the branch, then stopped (here a failed check; in life a dropped connection). Run
    again with the branch's head, which is now M: it is picked up as is, and only main moves."""
    w = world
    w.gh.conclusion = "failure"
    head = publish(w)
    with pytest.raises(merge_pr.Refused):
        run(w, head)
    m = w.tip("feature")
    w.gh.conclusion = "success"
    landed = run(w, m)
    assert landed == m and w.tip("main") == m and w.gh.pull(7).state == "MERGED"
    assert w.git.pushed()[-1] == (m, "main") and (m, "feature") not in w.git.pushed()[1:]   # no second merge, no re-push
    assert any("resuming M" in line for line in w.lines)
