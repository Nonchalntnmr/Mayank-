"""The public demonstration's release gate (scripts/mayank_site/release.py), with Vercel, git, GitHub and the browser
replaced by fakes. Checked:
- the artifact gate finds this machine's identifiers, secret-looking strings and absolute paths in any file,
  media included, and lets the credit through only as written;
- a preview's injected toolbar is not counted as a difference;
- nothing public changes without --promote;
- nothing is promoted unless the preview served the tested bytes;
- the production copy a promotion makes is checked, then promoted if the domain did not move to it;
- a failure on the public URL rolls production back;
- a rollback Vercel refuses because the deployment is still the current one counts as nothing having moved;
- the host's own configuration (vercel.json) is scanned with the build but never expected to be served."""
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts" / "mayank_site"))
import release as R  # noqa: E402

MARKS = {"username ($USER)": "alicezeta", "name token 1": "alice", "home path": "/users/alicezeta"}


def test_the_artifact_gate_finds_identifiers_secrets_and_paths_in_any_file(tmp_path):
    s = tmp_path / "site"
    s.mkdir()
    (s / "index.html").write_text("<p>created by Alice Example</p>")
    (s / "data.json").write_text('{"note": "alice wrote this"}')
    (s / "clip.mp4").write_bytes(b"\x00\x01alicezeta\x00")
    (s / "app.js").write_text('const k = "sk-ant-abc"; const p = "/Users/bob/x";')
    by = {(f["file"], f["what"]) for f in R.artifact_findings(s, MARKS, "Alice Example")}
    assert ("data.json", "name token 1") in by                       # the name outside the credit
    assert ("clip.mp4", "username ($USER)") in by                    # media too
    assert ("app.js", "secret-like 'sk-ant-'") in by and ("app.js", "absolute path '/users/'") in by
    assert not any(f == "index.html" for f, _ in by)                 # the credit, written out, is allowed
    assert R.credit_shown(s, "Alice Example") and not R.credit_shown(s, "Someone Else")


def test_short_patterns_are_looked_for_in_text_not_in_media(tmp_path):
    s = tmp_path / "site"
    s.mkdir()
    (s / "index.html").write_text("<p>ok</p>")
    (s / "voice.m4a").write_bytes(b"\x00AKIA" + b"Q" * 16 + b"/users/")   # random bytes may spell these
    assert R.artifact_findings(s, {}, None) == []
    (s / "app.js").write_text("AKIA" + "Q" * 16)
    assert [f["what"] for f in R.artifact_findings(s, {}, None)] == ["secret-like 'akia[0-9a-z]'"]


def test_a_preview_toolbar_is_not_a_difference():
    page = b"<html><body>x</body></html>"
    served = page.replace(b"</body>", b'<script src="https://vercel.live/_next-live/feedback/feedback.js" data-x="1"></script></body>')
    assert R.same_bytes(page, served, "index.html") and not R.same_bytes(page, served, "data.json")
    assert not R.same_bytes(page, page + b"!", "index.html")


class Fake:
    """git, gh and Vercel as the release sees them: a preview, its production copy, and where the domain points."""
    PREVIEW, PROD, OLD = "https://mayank-site-prev.vercel.app", "https://mayank-site-prod.vercel.app", "https://mayank-site-old.vercel.app"

    def __init__(self, *, preview_ok=True, prod_ok=True, moves_with_preview=False, prod_settles_after=0):
        self.preview_ok, self.prod_ok, self.moves_with_preview = preview_ok, prod_ok, moves_with_preview
        self.prod_settles_after = prod_settles_after      # wrong answers a fresh production copy gives before settling
        self.alias, self.calls, self.site = self.OLD, [], None

    def __call__(self, argv, cwd, timeout, merge=False):
        self.calls.append(argv)
        if argv[0] == "git":
            if argv[1:3] == ["worktree", "add"]:
                Path(argv[-2]).mkdir(parents=True)
            return b"abc123\n" if argv[1] == "rev-parse" else b""
        if argv[0] == "gh":
            if "protection" in argv[2]:
                return json.dumps({"contexts": ["ruff", "pytest"]}).encode()
            return json.dumps({"check_runs": [{"name": "ruff", "conclusion": "success"}, {"name": "pytest", "conclusion": "success"}]}).encode()
        if argv[0] == "env":                                   # the build
            self.site = Path(argv[argv.index("--out") + 1])
            self.site.mkdir(parents=True)
            (self.site / "index.html").write_text("<p>new, created by Alice Example</p>")
            (self.site / "data").mkdir()
            (self.site / "data" / "replay.json").write_text('{"built": "now"}')
            (self.site / "vercel.json").write_text('{"headers": []}')      # read by the host, never served
            return b""
        verb, rest = argv[3], argv[4:]
        if verb == "deploy":
            return (self.PREVIEW + "\n").encode()
        if verb == "curl":
            if rest[0] == "/vercel.json":
                return b"The page could not be found. NOT_FOUND"
            body = (self.site / rest[0].lstrip("/")).read_bytes()
            good = self.preview_ok if rest[-1] == self.PREVIEW else self.prod_ok
            if rest[-1] == self.PROD and self.prod_settles_after > 0:
                self.prod_settles_after -= 1
                good = False
            return body if good else body + b"tampered"
        if verb == "inspect":
            return f"    url\t\t{self.alias}\n".encode()
        if verb == "ls":
            return f"  1m  t/mayank-site  {self.PROD}  ● Ready  Production  2s\n  9m  t/mayank-site  {self.OLD}  ● Ready  Production  2s\n".encode()
        if verb == "promote":
            if rest[0] == self.PREVIEW and not self.moves_with_preview:
                return b""
            self.alias = self.PROD
            return b""
        if verb == "rollback":
            if self.alias == rest[0]:
                raise R.GateFailed("exit 1: Cannot rollback to this deployment, as it the current production deployment. (422)")
            self.alias = rest[0]
            return b""
        raise AssertionError(argv)

    def verbs(self):
        return [c[3] for c in self.calls if c[0] == "npx"]


@pytest.fixture
def world(tmp_path, monkeypatch):
    def make(public_ok=True, **kw):
        fake = Fake(**kw)
        link = tmp_path / "link"
        (link / ".vercel").mkdir(parents=True, exist_ok=True)
        (link / ".vercel" / "project.json").write_text('{"projectName": "mayank-site"}')
        monkeypatch.setattr(R, "serve", lambda site: {"url": "http://local/", "proc": type("P", (), {"terminate": lambda self: None})()})
        def get(url):                                  # what the public domain serves: the deployment it points at
            rel = url.split(".vercel.app/", 1)[1] or "index.html"
            return (fake.site / rel).read_bytes() if fake.alias == Fake.PROD else b"old " + rel.encode()
        monkeypatch.setattr(R, "_get", get)
        monkeypatch.setattr(R, "wait_for", lambda cond, seconds: any(cond() for _ in range(3)))
        monkeypatch.setattr(R.tempfile, "mkdtemp", lambda prefix="": str(tmp_path / "work"))
        smoke = lambda url, site: {"pass": public_ok or url == "http://local/", "checks": []}   # noqa: E731
        rel = R.Release(link=link, credit="Alice Example", sh=fake, smoke=smoke, marks=lambda: MARKS, settle_pause=0, settle_s=0.2)
        return rel, fake
    return make


def test_without_promote_nothing_public_changes(world):
    rel, fake = world()
    rec = rel.run()
    assert rec["promoted"] is False and "promote" not in fake.verbs() and fake.alias == Fake.OLD
    assert [g["gate"] for g in rel.log][-1] == "preview serves the tested bytes"


def test_nothing_is_promoted_unless_the_preview_served_the_tested_bytes(world):
    rel, fake = world(preview_ok=False)
    rel.promote = True
    with pytest.raises(R.GateFailed, match="preview serves the tested bytes"):
        rel.run()
    assert "promote" not in fake.verbs() and fake.alias == Fake.OLD


def test_the_production_copy_is_checked_then_promoted_when_the_domain_stayed(world):
    rel, fake = world()
    rel.promote = True
    rec = rel.run()
    assert rec["promoted"] is True and rec["production"] == Fake.PROD and fake.alias == Fake.PROD
    assert [c[4] for c in fake.calls if c[0] == "npx" and c[3] == "promote"] == [Fake.PREVIEW, Fake.PROD]
    gates = [g["gate"] for g in rel.log]
    assert gates.index("production copy serves the tested bytes") < gates.index("public URL serves the release")


def test_when_the_domain_moved_with_the_preview_it_is_not_promoted_twice(world):
    rel, fake = world(moves_with_preview=True)
    rel.promote = True
    rel.run()
    assert [c[4] for c in fake.calls if c[0] == "npx" and c[3] == "promote"] == [Fake.PREVIEW]


def test_a_failure_on_the_public_url_rolls_production_back(world):
    rel, fake = world(public_ok=False)
    rel.promote = True
    with pytest.raises(R.GateFailed, match="journeys on the public URL"):
        rel.run()
    assert fake.alias == Fake.OLD and rel.record["rolled_back"] is True and "rollback" in fake.verbs()


def test_a_refused_rollback_of_the_current_deployment_means_nothing_moved(world):
    rel, fake = world(prod_ok=False)                  # the copy is wrong: caught before the domain moves
    rel.promote = True
    with pytest.raises(R.GateFailed, match="production copy serves the tested bytes"):
        rel.run()
    assert fake.alias == Fake.OLD and rel.record["rolled_back"] is True
    assert [c[4] for c in fake.calls if c[0] == "npx" and c[3] == "promote"] == [Fake.PREVIEW]


def test_a_drill_fails_on_purpose_once_public_and_the_real_rollback_runs(world):
    rel, fake = world()
    rel.promote, rel.drill = True, True
    with pytest.raises(R.GateFailed, match="drill"):
        rel.run()
    assert fake.alias == Fake.OLD and rel.record["rolled_back"] is True and "rollback" in fake.verbs()
    gates = [g["gate"] for g in rel.log]
    assert gates.index("public URL serves the release") < gates.index("drill: a failure on the public URL, raised on purpose")


def test_the_public_release_is_proved_by_its_deployment_and_its_own_data_not_the_page_alone(world, monkeypatch):
    rel, fake = world()
    rel.promote = True
    real_get = R._get
    # the page is the same for two builds of one commit; only the data tells them apart
    monkeypatch.setattr(R, "_get", lambda url: (fake.site / "index.html").read_bytes() if url.endswith(".app/") else real_get(url))
    rel.run()
    gate = next(g for g in rel.log if g["gate"] == "public URL serves the release")
    assert gate["ok"] and gate["witnesses"] == ["index.html", "data/replay.json"]


def test_a_production_copy_that_settles_after_promotion_is_not_a_failure(world):
    rel, fake = world(prod_settles_after=1)            # one wrong answer right after promotion, then right
    rel.promote = True
    assert rel.run()["promoted"] is True


def test_a_production_copy_that_stays_wrong_still_stops_the_release(world):
    rel, fake = world(prod_ok=False)                   # wrong for as long as we look
    rel.promote = True
    with pytest.raises(R.GateFailed, match="production copy serves the tested bytes"):
        rel.run()


def test_the_hosts_configuration_is_scanned_but_not_expected_to_be_served(world):
    rel, fake = world()
    record = rel.run()
    assert all(g["ok"] for g in rel.log), rel.log                    # the preview check passes without it
    assert "vercel.json" in record["manifest"]                       # in the artifact gate's files
    assert not any(c[3] == "curl" and c[4] == "/vercel.json" for c in fake.calls if c[0] == "npx")
