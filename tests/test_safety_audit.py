"""Regression tests for docs/release/SAFETY_AUDIT_0.3.0a1.md, one per fixed finding (S-numbers, or the
finding's own id). Offline: the mock agent plays the model, and every store is a throwaway PCIM_HOME."""

import time

import pytest

from pcim import alter, cli, routing
from pcim import terminal as T
from pcim.engine import PersonalCI
from pcim.sovereignty.credentials import find_credentials, redact
from pcim.sovereignty.crypto import MasterKeyMissing


# S1 -----------------------------------------------------------------------------------------------
def test_s1_a_lost_master_key_is_never_replaced_by_a_new_one(tmp_path, monkeypatch, capsys):
    """master.key gone, pcim.db still there (a partial restore, a deleted file): the old code made a new
    key, and the next write was sealed under it, unreadable once the original came back."""
    monkeypatch.delenv("PCIM_MASTER_KEY", raising=False)
    home = tmp_path / "home"
    monkeypatch.setenv("PCIM_HOME", str(home))
    assert cli.main(["init", "--user", "u", "--providers", "mock"]) == 0
    assert cli.main(["remember", "written under the original key"]) == 0
    key = (home / "master.key").read_bytes()
    (home / "master.key").rename(tmp_path / "master.key.backup")

    with pytest.raises(MasterKeyMissing, match="Restore master.key"):
        PersonalCI(home)
    with pytest.raises(SystemExit) as e:  # what `pcim remember` does now: refuse, and write nothing
        cli.main(["remember", "written while the key is missing"])
    assert "Restore master.key" in str(e.value.code)
    with pytest.raises(SystemExit) as e:  # `ci` and `alter` open the store through T._open
        T._open()
    assert e.value.code == 2 and "Restore master.key" in capsys.readouterr().err
    assert alter.main(["setup"]) == 2 and "Restore master.key" in capsys.readouterr().err
    assert not (home / "master.key").exists()  # no second key was made

    capsys.readouterr()
    T.cmd_doctor(["--json"])
    assert '"master_key"' in capsys.readouterr().out

    (tmp_path / "master.key.backup").rename(home / "master.key")  # the restore
    assert (home / "master.key").read_bytes() == key
    ci, uid = T._open()
    assert [i.content for i in ci.memory.current(uid)] == ["written under the original key"]


def test_s1_a_new_or_empty_store_still_gets_a_key(tmp_path, monkeypatch):
    monkeypatch.delenv("PCIM_MASTER_KEY", raising=False)
    PersonalCI(tmp_path / "fresh").store.close()
    assert (tmp_path / "fresh" / "master.key").is_file()
    (tmp_path / "empty").mkdir()
    (tmp_path / "empty" / "pcim.db").touch()  # a first run that stopped before writing anything
    PersonalCI(tmp_path / "empty").store.close()
    assert (tmp_path / "empty" / "master.key").is_file()


# S2 -----------------------------------------------------------------------------------------------
def _damage(ci, gid):
    ct = bytearray(ci.store.query("SELECT payload_ct FROM goals WHERE id=?", (gid,))[0][0])
    ct[-5] ^= 0xFF  # one flipped byte: the AES-GCM tag no longer matches
    ci.store.execute("UPDATE goals SET payload_ct=? WHERE id=?", (bytes(ct), gid))


def test_s2_one_damaged_goal_record_does_not_take_alter_down(tmp_path, monkeypatch, capsys):
    """The old code raised InvalidTag from every command that lists goals (status, goals, doctor,
    weekly), refused every new goal in the project, and could not forget the damaged one."""
    from pcim import alter
    from pcim import goals as G
    monkeypatch.setenv("PCIM_HOME", str(tmp_path / "home"))
    repo = tmp_path / "proj"
    repo.mkdir()
    monkeypatch.chdir(repo)
    assert cli.main(["init", "--user", "u", "--providers", "mock"]) == 0
    assert alter.main(["init", "--provider", "mock", "--tests", "true"]) == 0
    ci, uid = T._open()
    here = T._here(ci, uid)
    gs = G.GoalStore(ci)
    ok = gs.create(uid, here.project_id, "a goal whose record is intact")
    bad = gs.create(uid, here.project_id, "a goal whose record gets damaged")
    for g in (ok, bad):
        g.status = "done"
        gs.save(g)
    _damage(ci, bad.id)
    capsys.readouterr()

    assert alter.main(["goals", "list"]) == 0
    out = capsys.readouterr().out
    assert ok.id in out and f"{bad.id}  unreadable" in out
    assert alter.main(["status"]) == 0 and "1 unreadable" in capsys.readouterr().out
    assert alter.main(["goals", "show", ok.id]) == 0 and "record is intact" in capsys.readouterr().out
    assert alter.main(["goals", "show", bad.id]) == 2 and "cannot be read" in capsys.readouterr().err
    alter.main(["doctor", "--json"])
    assert "goal_records" in capsys.readouterr().out
    # a new goal in the same project is not blocked by it
    assert G.GoalRunner(ci, uid, here, out=lambda s: None).start("a new goal", provider="mock").status == "queued"
    # and it can be forgotten by its id, which is all that is left of it
    assert alter.main(["goals", "forget", bad.id]) == 0
    assert bad.id not in [r["id"] for r in ci.store.query("SELECT id FROM goals")]
    assert gs.list(uid) and not gs.unreadable


# S3 -----------------------------------------------------------------------------------------------
def _queue(tmp_path):
    from pcim.governor import Governor
    from pcim.tasks import TaskQueue
    from pcim.workspace import Workspace
    ci = PersonalCI(tmp_path / "data", seed=0)
    ci.onboard("u", "U", providers=("mock",))
    repo = tmp_path / "repo"
    repo.mkdir()
    ws = Workspace(ci)
    p = ws.create_project("u", "P")
    ws.authorize_workspace("u", p.id, str(repo), run_argv=["true"], allow_write=True)
    q = TaskQueue(ws, Governor(ws))

    def write(path, content):
        return q.approve("u", q.propose("u", p.id, "write_file", {"path": path, "content": content, "reason": "r"}).id)
    return q, repo, write


def test_s3_undo_never_overwrites_a_change_made_after_the_write(tmp_path):
    """The old undo restored the backup whatever the file held by then: the person's own edits since the
    write were overwritten without a trace (and a created file was deleted with them)."""
    from pcim.tasks import TaskStateError
    q, repo, write = _queue(tmp_path)
    (repo / "notes.txt").write_text("original\n")
    w = write("notes.txt", "by the agent\n")
    (repo / "notes.txt").write_text("by the agent\nand then by the person\n")
    with pytest.raises(TaskStateError, match="has changed since this write"):
        q.undo("u", w.id)
    assert (repo / "notes.txt").read_text() == "by the agent\nand then by the person\n"

    created = write("new.txt", "made by the agent\n")
    (repo / "new.txt").write_text("made by the agent\nkept by the person\n")
    with pytest.raises(TaskStateError):
        q.undo("u", created.id)
    assert (repo / "new.txt").exists()

    # unchanged since the write: undo works, latest first
    a, b = write("two.txt", "v1\n"), write("two.txt", "v2\n")
    with pytest.raises(TaskStateError, match="undo any later write"):
        q.undo("u", a.id)
    q.undo("u", b.id)
    q.undo("u", a.id)
    assert not (repo / "two.txt").exists()


# S4 -----------------------------------------------------------------------------------------------
def test_s4_a_file_undo_could_not_restore_is_not_overwritten(tmp_path):
    """The old write kept a non-UTF-8 file's previous version decoded with errors="replace", so undo
    wrote back U+FFFD in place of the original bytes: the "kept for undo" version was already lost."""
    q, repo, write = _queue(tmp_path)
    raw = "café, en latin-1\n".encode("latin-1")
    (repo / "latin.txt").write_bytes(raw)
    t = write("latin.txt", "replaced\n")
    assert t.status == "failed" and "not UTF-8 text" in (t.reason or "")
    assert (repo / "latin.txt").read_bytes() == raw

    # UTF-8 text, with a BOM and CRLF line ends: undo restores the exact bytes
    utf = "﻿café — ok\r\nsecond line\r\n".encode("utf-8")
    (repo / "utf.txt").write_bytes(utf)
    w = write("utf.txt", "replaced\n")
    assert w.status == "succeeded" and (repo / "utf.txt").read_text() == "replaced\n"
    q.undo("u", w.id)
    assert (repo / "utf.txt").read_bytes() == utf


# S5 -----------------------------------------------------------------------------------------------
def test_s5_the_alter_brief_never_carries_a_credential_to_the_model(tmp_path):
    """`ci ask` withholds cloud vendors from a request that holds a credential; ALTER's brief bypassed
    that check, so a key in a vault note, a README or a commit subject reached the goal's provider."""
    from test_alter_goals import _texts, env, runner, start  # noqa: F401
    from pcim import thirdeye
    from pcim.sovereignty.credentials import find_credentials
    from pcim.terminal import Here
    from pcim.workspace import Workspace
    aws = "AKIA" + "ABCDEFGHIJKLMNOP"  # fake, and built here so the file itself holds no key-shaped string
    gh = "ghp_" + "0123456789abcdefghij0123456789abcdef"
    ci = PersonalCI(tmp_path / "data", seed=0)
    ci.onboard("u", "U", providers=("mock",))
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "README.md").write_text(f"# Calc\nexport GITHUB_TOKEN={gh}\n")
    from test_alter_cli import git
    git(repo, "init", "-q")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", f"deploy: rotate {aws}")
    vault = tmp_path / "vault"
    (vault / ".obsidian").mkdir(parents=True)
    (vault / "Calc deploy.md").write_text(f"# Calc deploy\nThe calc deploy user signs in with {aws} for the bucket.\n")
    ws = Workspace(ci)
    p = ws.create_project("u", "Calc")
    ws.authorize_workspace("u", p.id, str(repo), run_argv=["true"], allow_write=True)
    thirdeye.set_source(ws, "u", "vault", True, str(vault), vendors=["mock"])  # the goal's recipient (E2)
    here = Here(p.id, "Calc", {"mock"}, str(repo))

    brief = thirdeye.gather(ci, "u", here, "calc deploy bucket")
    assert any(e.source == "vault" for e in brief.evidence)
    assert find_credentials(brief.for_model()) == [] and aws not in brief.for_terminal()
    assert "[REDACTED:AWS access key id]" in brief.for_model()
    assert {e.cite for e in brief.evidence if e.source == "git"} >= {"file:README.md"}
    assert sum("credential-shaped text redacted" in w for w in brief.withheld) == 3  # README, commit, vault

    r, mock = runner(ci, here, [{"text": "Nothing to change."}])
    g = start(r, "check the calc deploy bucket")
    r.run(g.id)
    sent = _texts(mock)[0]
    assert "Calc deploy" in sent and aws not in sent and gh not in sent and find_credentials(sent) == []


# E4 -----------------------------------------------------------------------------------------------
_FAKE = "q7Rk2mZp" + "9Lx4Wt8Vb3Nc"  # fake, and built here so the file itself holds no key-shaped string
_WORDS = "correct" + "horse"  # a fake password of letters alone
_E4_SECRETS = {
    "export in a sentence": f"run it as: export DEPLOY_TOKEN={_FAKE}",
    "after ; double-quoted": f'x=1; API_KEY="{_FAKE}"',
    "after ; single-quoted": f"x=1; STRIPE_API_KEY='{_FAKE}'",
    "after &&": f"cd app && DEPLOY_TOKEN={_FAKE} ./deploy.sh",
    "in backticks": f"Deploy with `DEPLOY_TOKEN={_FAKE} make release`.",
    "a vault note's list item": f"- prod: DEPLOY_TOKEN={_FAKE} (rotated Friday)",
    "env prefix": f"env DB_PASSWORD={_FAKE} psql",
    "JSON": f'settings: {{"deploy_token": "{_FAKE}"}}',
    "YAML flow": f"deploy: {{deploy_token: {_FAKE}}}",
    "URL query": f"https://ci.example.com/hook?token={_FAKE}&run=1",
    "letters alone, .env shape": f"x=1; DB_PASSWORD={_WORDS}",
    "compose list item": f"  - POSTGRES_PASSWORD={_WORDS}",
    "line start, as before": f"DB_PASSWORD={_WORDS}",
    "compose mapping, as before": f"    POSTGRES_PASSWORD: {_WORDS}",
    "a password name in code": f'db_password = "{_WORDS}"',
    "a pwd name in JSON": f'{{"admin_pwd": "{_WORDS}"}}',
    "a passphrase name, .env shape": f"SMTP_PASSPHRASE={_WORDS}",
}
_E4_NOT_SECRETS = [
    "MAX_TOKENS=4096", "TOKEN_LIMIT=10", "api_key: ${API_KEY}", "export PATH=/usr/local/bin:$PATH",
    "export ANTHROPIC_API_KEY=<your-key>", "export OPENAI_API_KEY=sk-...", 'export GITHUB_TOKEN="${GITHUB_TOKEN}"',
    "run `GITHUB_TOKEN=$(gh auth token) make release`", "DEPLOY_TOKEN: ${{ secrets.DEPLOY_TOKEN }}",
    "env: {ANTHROPIC_API_KEY: '%ANTHROPIC_API_KEY%'}", "x=1; API_KEY=changeme", "x=1; API_KEY=xxxxxxxxxxxxxxxx",
    "x=1; API_KEY=XXXX-XXXX-XXXX-XXXX", "x=1; API_KEY=your_api_key_here", 'x=1; API_KEY=""', "x=1; API_KEY=None",
    "x=1; SESSION_TOKEN=true", "x=1; TOKEN=12345678901234567890", "x=1; DB_PASSWORD=*********",
    'api_key: "[REDACTED]"', "export GITHUB_TOKEN=[REDACTED:GitHub token]", "PCIM_TOKEN_FILE=~/.pcim/token",
    "TOKEN_URL=https://example.com/oauth2/token", 'api_key = os.environ["ANTHROPIC_API_KEY"]',
    "token = secrets.token_hex(16)", "token = self._token", "    if token == expected_token: return True",
    "password_hash = hashlib.sha256(password.encode()).hexdigest()", "cost_per_token = cost_per_token_usd / 1e6",
    "def login(password: str, api_key: str | None = None) -> None:", "db_password = db_password_from_env",
    "self.client_secret = client_secret", 'ACCESS_TOKEN = "access_token"', "see GITHUB_TOKEN: required for releases",
    'password_label = "Password"', 'db_password = "changeme"', "pwd = os.getcwd()", "PWD=/home/someone/project",
]


@pytest.mark.parametrize("line", list(_E4_SECRETS.values()), ids=list(_E4_SECRETS))
def test_e4_a_secret_assigned_anywhere_in_a_line_is_caught_and_redacted(line):
    """The .env pattern was anchored to the start of a line, so `DEPLOY_TOKEN=…` after `export` in a
    sentence, after `;` or `&&`, or inside backticks, passed the tripwire (verified with a vault note).
    In the .env shape a value of letters alone still counts, at a line's start as before."""
    assert "secret in an assignment" in find_credentials(line)
    clean, kinds = redact(line)
    assert _FAKE not in clean and _WORDS not in clean and kinds and find_credentials(clean) == []


@pytest.mark.parametrize("line", _E4_NOT_SECRETS)
def test_e4_stand_ins_numbers_and_code_are_not_secrets(line):
    """A match withholds every cloud vendor from `ci ask`, so a config that only names its secrets, a
    redaction, or code that handles one must not match."""
    assert find_credentials(line) == []


def test_e4_routing_withholds_cloud_vendors_for_a_mid_line_secret_only(monkeypatch):
    for k in ("PCIM_LOCAL_MODEL", "PCIM_LOCAL_BASE_URL", "PCIM_CAPABILITIES"):
        monkeypatch.delenv(k, raising=False)
    p = routing.plan(f"deploys fail since `cd app && DEPLOY_TOKEN={_FAKE} ./deploy.sh`, why?",
                     allowed_vendors={"anthropic"}, overrides={})
    assert p.requirement.credentials == ["secret in an assignment"] and p.candidates == []
    assert p.refused == "the request looks like it contains a credential, and no local model is configured"
    cloud = [c for c in p.considered if not c["model"].startswith(("local", "mock"))]
    assert cloud and all(c["outcome"].startswith("withheld") for c in cloud)
    q = routing.plan("deploys fail since `cd app && DEPLOY_TOKEN=$DEPLOY_TOKEN ./deploy.sh`, why?",
                     allowed_vendors={"anthropic"}, overrides={})
    assert q.requirement.credentials == [] and not any(c["outcome"].startswith("withheld") for c in q.considered)
    # what the ALTER brief keeps of such a line: everything but the assignment
    assert redact(f"cd app && DEPLOY_TOKEN={_FAKE} ./deploy.sh") == (
        "cd app && [REDACTED:secret in an assignment] ./deploy.sh", ["secret in an assignment"])


def test_e4_a_long_value_is_redacted_whole_and_long_runs_stay_linear():
    """Each name in a run like `TOKEN=TOKEN=…` is a new place to try a match, so a check that looked to
    the end of the run made the scan quadratic. The checks look at most 256 characters ahead."""
    long = "MIIEv" + "Qx7" * 100  # 305 characters, past the 256 a value is checked over
    assert redact(f"x=1; PRIVATE_KEY_B64={long} # rotate") == (
        "x=1; [REDACTED:secret in an assignment] # rotate", ["secret in an assignment"])
    start = time.monotonic()
    for text in ("TOKEN=" * 20000, "token_" * 20000, "api_key=" * 20000, "-TOKEN=a1" * 20000):
        find_credentials(text)
        redact(text)
    assert time.monotonic() - start < 10  # under a second here; the quadratic scan took a minute per input
