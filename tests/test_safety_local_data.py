"""Safety-audit findings about local data: E5 (the vault cannot keep notes out), R9 (the data folder's
mode, and session lock files that pile up), E8 (a goal worker's log receives its stderr) and E2 (vault
sections go to whichever vendor routing picks; the opt-in names none).

Every vault here is a throwaway folder of made-up notes, every PCIM_HOME and HOME a temporary folder,
and the only model is the mock agent."""

import fcntl
import json
import os
import stat
import subprocess
from pathlib import Path

import pytest

from pcim import alter, cli, mayank, terminal, thirdeye
from pcim import goals as G
from pcim import vault as V
from pcim.adapters import cli_probe
from pcim.adapters.claude_cli import ClaudeCLIAdapter
from pcim.agent import Agent
from pcim.engine import PersonalCI
from pcim.exchange import ClaimLedger
from pcim.governor import Governor
from pcim.sovereignty.crypto import KeyRing
from pcim.tasks import TaskQueue
from pcim.terminal import Here
from pcim.types import Sensitivity
from pcim.workspace import Workspace

SRC = str(Path(cli.__file__).resolve().parents[1])
MARKS = ("PRIVATE-NOTE-MARK", "EXCLUDED-FOLDER-MARK", "OUTSIDE-VAULT-MARK")


@pytest.fixture
def env(tmp_path, monkeypatch):
    """A temporary HOME and PCIM_HOME. No vault is ever looked for under the real ~/Documents."""
    monkeypatch.setenv("HOME", str(tmp_path / "userhome"))
    (tmp_path / "userhome").mkdir()
    monkeypatch.setenv("PCIM_HOME", str(tmp_path / "pcim"))
    monkeypatch.setenv("PCIM_EMBEDDER", "hashing-512")
    monkeypatch.setenv("PCIM_CLAUDE_BIN", str(tmp_path / "no-claude-here"))  # no CLI is ever run
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.delenv("PCIM_CLI_REQUIRE_ISOLATION", raising=False)
    monkeypatch.delenv("PCIM_MASTER_KEY", raising=False)
    monkeypatch.setattr(thirdeye, "default_vault", lambda: None)
    monkeypatch.chdir(tmp_path)
    return tmp_path


def _mode(p) -> int:
    return stat.S_IMODE(os.stat(p).st_mode)


# --------------------------------------------------------------------------- E5: what the vault keeps out
def _vault(tmp_path) -> Path:
    v, out = tmp_path / "vault", tmp_path / "elsewhere"
    for d in (v / "Notes", v / "Journal" / "2026", out):
        d.mkdir(parents=True)
    (v / "Notes" / "Open.md").write_text("---\ntags: [zebra]\n---\n# Open\nThe zebra project plan is fine to share "
                                         "with the model.\n")
    (v / "Notes" / "Diary.md").write_text("---\nprivate: true\n---\n# Diary\nThe zebra plan, PRIVATE-NOTE-MARK, stays "
                                          "on this computer.\n")
    (v / "Journal" / "2026" / "Day.md").write_text("# Day\nThe zebra plan, EXCLUDED-FOLDER-MARK, from the journal.\n")
    (out / "Leak.md").write_text("# Leak\nThe zebra plan, OUTSIDE-VAULT-MARK, lives outside the vault.\n")
    os.symlink(out / "Leak.md", v / "Notes" / "Leak.md")  # a note that leads out of the vault
    os.symlink(v / "Journal" / "2026" / "Day.md", v / "Notes" / "Into.md")  # into an excluded folder
    return v


def test_e5_the_vault_never_reads_a_private_note_an_excluded_folder_or_a_link_out_of_it(tmp_path):
    v = V.Vault(str(_vault(tmp_path)), fetch_timeout=None, exclude="journal")  # folders compare ignoring case
    assert set(v.notes) == {"Open"} and v.exclude == ("journal",)
    assert v.private == ["Notes/Diary.md"] and sorted(v.links_out) == ["Notes/Into.md", "Notes/Leak.md"]
    hits = v.search("zebra plan", 20)
    assert [h["note"] for h in hits] == ["Open"]
    assert not any(m in s["text"] for s in v.sections for m in MARKS)
    # without the folder exclusion, the journal is read; a private note and a link out never are
    v = V.Vault(str(tmp_path / "vault"), fetch_timeout=None)
    assert set(v.notes) == {"Open", "Day", "Into"} and v.private == ["Notes/Diary.md"]


@pytest.mark.parametrize("value", ["true", "True", "yes", "on", "1", '"true"', "true # mine"])
def test_e5_a_private_note_is_read_no_further_than_its_frontmatter(tmp_path, monkeypatch, value):
    note = tmp_path / "Private.md"
    head = f"---\ntitle: x\nprivate: {value}\n---\n"
    note.write_text(head + "# Body\n" + "PRIVATE-NOTE-MARK and more\n" * 20000)
    got = []
    real = open

    class Spy:
        def __init__(self, f):
            self.f = f

        def readline(self):
            s = self.f.readline()
            got.append(s)
            return s

        def read(self, *a):
            s = self.f.read(*a)
            got.append(s)
            return s

        def __enter__(self):
            return self

        def __exit__(self, *a):
            self.f.close()
    monkeypatch.setattr(V, "open", lambda *a, **k: Spy(real(*a, **k)), raising=False)
    assert V.read_note(note) is None
    assert "".join(got) == head  # the body was never asked for
    note.write_text("---\nprivate: false\n---\n# Body\nshared\n")
    assert V.read_note(note) == "---\nprivate: false\n---\n# Body\nshared\n"


def test_e5_vault_exclude_is_set_like_vault_path_and_checked(env, capsys):
    vault = _vault(env)
    assert cli.main(["init", "--user", "u", "--providers", "mock"]) == 0
    assert alter.main(["config", "set", "vault.path", str(vault)]) == 0
    capsys.readouterr()
    assert alter.main(["config", "set", "vault.exclude", "Journal, Privat/"]) == 0
    out = capsys.readouterr().out
    assert "vault.exclude = Journal,Privat" in out and "private: true" in out
    assert "(yet): Privat" in out  # a typo is pointed out, and a folder made later still counts
    assert alter.main(["config", "get", "vault.exclude"]) == 0 and capsys.readouterr().out.strip() == "Journal,Privat"
    assert alter.main(["config", "list", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["vault.exclude"] == "Journal,Privat"
    for bad in ("/srv/vault/Journal", "../outside", ".", "~/Journal"):
        assert alter.main(["config", "set", "vault.exclude", bad]) == 2
        assert "vault.exclude" in capsys.readouterr().err
    assert alter.main(["config", "get", "vault.exclude"]) == 0 and capsys.readouterr().out.strip() == "Journal,Privat"
    ci, uid = terminal._open()
    logged = [json.loads(e["payload"]) for e in ci.store.query("SELECT payload FROM audit WHERE event='alter.vault_exclude'")]
    assert logged == [{"n": 2}]  # how many folders, never their names
    assert alter.main(["config", "set", "vault.exclude", ""]) == 0 and "vault.exclude = (none)" in capsys.readouterr().out
    assert alter.main(["config", "get", "vault.exclude"]) == 0 and capsys.readouterr().out.strip() == ""
    assert thirdeye.settings(Workspace(ci), uid)["vault_exclude"] == []
    assert alter.main(["config", "--help"]) == 0 and "vault.exclude" in capsys.readouterr().out


def test_e5_every_reader_of_the_vault_leaves_them_out(env, capsys, monkeypatch):
    """Search (`alter vault`), the goal brief, `alter ask` and MAYANK all read the vault through Vault."""
    vault = _vault(env)
    assert cli.main(["init", "--user", "u", "--providers", "mock"]) == 0
    for argv in (["vault.path", str(vault)], ["vault", "on"], ["vault.exclude", "Journal"], ["vault.providers", "mock"]):
        assert alter.main(["config", "set", *argv]) == 0
    capsys.readouterr()

    assert alter.main(["vault", "search", "zebra", "plan"]) == 0
    out = capsys.readouterr().out
    assert "[[Open]]" in out and not any(m in out for m in MARKS)
    assert "1 private note(s), 2 symlink(s) not followed, the folders Journal (vault.exclude)" in out

    ci, uid = terminal._open()
    ws = Workspace(ci)
    repo = env / "repo"
    repo.mkdir()
    p = ws.create_project(uid, "Zebra", providers=["mock"])
    ws.authorize_workspace(uid, p.id, str(repo), allow_write=True)
    g = G.GoalRunner(ci, uid, Here(p.id, "Zebra", {"mock"}, str(repo))).start("finish the zebra plan", provider="mock")
    brief = g.payload["context"]["text"]  # the first message of the goal's session
    assert "[Open]" in brief and not any(m in brief for m in MARKS)

    sent = []

    class Answer:
        text = "ok"
    monkeypatch.setattr(PersonalCI, "ask_routed", lambda self, uid, prompt, **kw: sent.append(prompt) or Answer())
    assert alter.main(["ask", "what is the zebra plan?"]) == 0  # outside a project: the vault alone
    assert "[Open]" in sent[0] and not any(m in sent[0] for m in MARKS)

    led = ClaimLedger(ws)
    f = mayank.build(ci, uid, ws=ws, queue=TaskQueue(ws, Governor(ws), claims=led), ledger=led)
    shown = {e["label"]: e for e in f["entities"] if e["kind"] == "knowledge"}
    assert set(shown) == {"Open"}, set(shown)
    assert not any(m in json.dumps(f, default=str) for m in MARKS)


def test_e5_vault_download_never_asks_icloud_for_an_excluded_folder(env, capsys, monkeypatch):
    vault = _vault(env)
    assert cli.main(["init", "--user", "u", "--providers", "mock"]) == 0
    for argv in (["vault.path", str(vault)], ["vault.exclude", "Journal"]):
        assert alter.main(["config", "set", *argv]) == 0
    monkeypatch.setattr(V, "dataless", lambda p: True)  # every note a placeholder
    asked = []
    monkeypatch.setattr(V, "materialize", lambda paths, timeout=20.0: asked.extend(os.path.relpath(p, vault) for p in paths))
    alter.main(["vault", "download"])
    assert sorted(asked) == ["Notes/Diary.md", "Notes/Open.md"]  # never the journal, never a link out


# --------------------------------------------------------------------------- R9: the data folder and lock files
def _new_home_by(how: str, home: Path, monkeypatch) -> None:
    monkeypatch.setenv("PCIM_HOME", str(home))
    if how == "pcim init":
        assert cli.main(["init", "--user", "u", "--providers", "mock"]) == 0
    elif how == "alter setup":
        assert alter.main(["setup", "--providers", "mock"]) == 0
    elif how == "store":
        PersonalCI(home)
    elif how == "master key":
        KeyRing.load_or_create(home / "master.key")
    elif how == "identity probe":
        cli_probe.record({"cli_version": "0.0.0-test", "probed_at": "now", "clean": True, "found": [],
                          "markers_checked": [], "profile_keys": [], "trials": []})
    elif how == "claude cli sandbox":  # no temporary folder outside $HOME: the adapter works in $PCIM_HOME
        monkeypatch.setattr("pcim.adapters.claude_cli.neutral_base", lambda: None)
        ClaudeCLIAdapter()._workdir()


@pytest.mark.parametrize("how", ["pcim init", "alter setup", "store", "master key", "identity probe",
                                 "claude cli sandbox"])
def test_r9_every_way_a_data_folder_is_made_makes_it_owner_only(env, monkeypatch, how):
    old = os.umask(0o022)  # the usual umask, which gives a plain mkdir 0755
    try:
        home = env / "deep" / "pcim"
        _new_home_by(how, home, monkeypatch)
    finally:
        os.umask(old)
    assert _mode(home) == 0o700, how


def _access_warning(capsys, *doctor):
    doctor[0].main([*doctor[1:], "--json"])
    return next((c for c in json.loads(capsys.readouterr().out)["checks"] if c["name"] == "pcim_home_access"), None)


def test_r9_an_existing_data_folder_open_to_others_is_tightened_when_the_store_opens(env, capsys, monkeypatch):
    home = env / "shared"
    home.mkdir()
    home.chmod(0o755)  # made by an earlier version, or by hand
    monkeypatch.setenv("PCIM_HOME", str(home))
    assert alter.main(["setup", "--providers", "mock"]) == 0
    assert _mode(home) == 0o700  # as on main (da9b1f3)
    capsys.readouterr()
    assert _access_warning(capsys, alter, "doctor") is None


def test_r9_doctor_prints_the_chmod_when_the_folder_stays_open(env, capsys, monkeypatch):
    """The tightening cannot always be done: the chmod fails, or the folder is another user's. Opening
    the store still works, and both doctors say what is open and print the command."""
    home = env / "shared"
    home.mkdir()
    home.chmod(0o755)
    monkeypatch.setenv("PCIM_HOME", str(home))
    real = os.chmod

    def chmod(p, mode, **kw):
        if Path(p) == home:
            raise PermissionError(1, "Operation not permitted", str(p))
        return real(p, mode, **kw)
    monkeypatch.setattr(os, "chmod", chmod)
    assert alter.main(["setup", "--providers", "mock"]) == 0 and _mode(home) == 0o755
    capsys.readouterr()
    for doctor in ((alter, "doctor"), (terminal, "doctor")):
        c = _access_warning(capsys, *doctor)
        assert c["status"] == "warn" and "mode 0755" in c["detail"] and f"chmod 700 {home}" in c["detail"]
    monkeypatch.setattr(os, "chmod", real)
    home.chmod(0o700)
    assert _access_warning(capsys, alter, "doctor") is None


def _agent_env(tmp_path):
    ci = PersonalCI(tmp_path / "data", seed=0)
    ci.onboard("u", "U", providers=("mock",))
    ws = Workspace(ci)
    repo = tmp_path / "repo"
    repo.mkdir()
    p = ws.create_project("u", "R", providers=["mock"])
    ws.authorize_workspace("u", p.id, str(repo))
    return ci, Agent(ci, ws, TaskQueue(ws, Governor(ws))), p


def _locks(d: Path) -> list[str]:
    return sorted(x.name for x in d.glob(".session-*.lock"))


def test_r9_session_lock_files_no_longer_pile_up(tmp_path):
    ci, agent, p = _agent_env(tmp_path)
    d = tmp_path / "data"
    for _ in range(4):  # each its own session, closed by the next
        agent.send("u", p.id, "hello", "mock", new_session=True)
    agent.close_session("u", p.id)
    assert _locks(d) == []


def test_r9_a_stale_lock_is_removed_and_a_held_one_never(tmp_path):
    ci, agent, p = _agent_env(tmp_path)
    d = tmp_path / "data"
    for sid in ("ses_stale", "ses_held"):
        (d / f".session-{sid}.lock").touch(mode=0o600)
    held = os.open(d / ".session-ses_held.lock", os.O_RDWR)
    fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)  # a turn running in another process
    outside = tmp_path / "keep.txt"
    outside.write_text("mine")
    os.symlink(outside, d / ".session-ses_link.lock")  # never followed, never removed through
    try:
        agent.send("u", p.id, "hello", "mock")  # opening a session sweeps
        left = _locks(d)
        assert ".session-ses_stale.lock" not in left
        assert ".session-ses_held.lock" in left and ".session-ses_link.lock" in left
        with pytest.raises(RuntimeError, match="another process"):
            with agent._lock("ses_held"):
                pass
    finally:
        os.close(held)
    assert outside.read_text() == "mine"
    from pcim.agent import sweep_session_locks
    assert sweep_session_locks(d) >= 1 and _locks(d) == [".session-ses_link.lock"]


def test_r9_a_lock_file_removed_between_open_and_lock_is_taken_again(tmp_path, monkeypatch):
    """The sweep unlinks only what it holds, so a process that opened the file just before can lock an
    orphan. It checks afterwards that it holds the file at the path, and if not, takes that one."""
    from pcim import agent as A
    path = tmp_path / ".session-ses_x.lock"
    path.touch()
    real, calls = fcntl.flock, []

    def flock(fd, op):
        if not calls:  # a sweep removes the file after this process opened it and before it locks
            path.unlink()
        calls.append(op)
        return real(fd, op)
    monkeypatch.setattr(A.fcntl, "flock", flock)
    fd = A._hold_session_lock(path)
    try:
        assert len(calls) == 2 and os.path.samestat(os.fstat(fd), os.stat(path))
    finally:
        os.close(fd)


# --------------------------------------------------------------------------- E8: what a goal worker's log holds
SITE = '''import os, warnings
what = os.environ.get("ALTER_TEST_WORKER")
if what:
    print("STRAY-STDOUT-MARK")
    warnings.warn("WARNING-MARK from a library", UserWarning)
if what == "crash":
    import pcim.terminal
    def _boom(ci):
        raise ZeroDivisionError("SECRET-MODEL-TEXT-MARK")
    pcim.terminal._workspace_agent = _boom
'''


@pytest.fixture
def worker(env, monkeypatch):
    """A goal ready for a background worker, whose interpreter a sitecustomize can make misbehave."""
    hooks = env / "hooks"
    hooks.mkdir()
    (hooks / "sitecustomize.py").write_text(SITE)
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join([str(hooks), SRC]))
    assert cli.main(["init", "--user", "u", "--providers", "mock"]) == 0
    ci, uid = terminal._open()
    ws = Workspace(ci)
    repo = env / "repo"
    repo.mkdir()
    p = ws.create_project(uid, "R", providers=["mock"])
    ws.authorize_workspace(uid, p.id, str(repo), allow_write=True)
    g = G.GoalRunner(ci, uid, G.here_for(ci, uid, p.id), out=lambda s: None).start("say hello", provider="mock")
    procs = []
    real = subprocess.Popen
    monkeypatch.setattr(G.subprocess, "Popen", lambda *a, **k: procs.append(real(*a, **k)) or procs[-1])

    def run(what: str | None):
        if what:
            monkeypatch.setenv("ALTER_TEST_WORKER", what)
        else:
            monkeypatch.delenv("ALTER_TEST_WORKER", raising=False)
        G.spawn_worker(ci, g.id, str(repo), 60)
        procs[-1].wait(timeout=120)
        gs = G.GoalStore(ci)
        log = (gs.dir / f"{g.id}.log").read_text()
        return [json.loads(x) for x in log.splitlines() if x.startswith("{")], log, gs.dir / f"{g.id}.crash"
    return ci, uid, g, run


def test_e8_a_crash_leaves_its_type_in_the_log_and_its_traceback_beside_it(worker):
    ci, uid, g, run = worker
    lines, log, crash = run("crash")
    assert [{k: v for k, v in x.items() if k != "at"} for x in lines] == [
        {"goal": g.id, "status": "crashed", "error": "ZeroDivisionError", "traceback": f"{g.id}.crash"}]
    for mark in ("Traceback", "SECRET-MODEL-TEXT-MARK", "WARNING-MARK", "STRAY-STDOUT-MARK"):
        assert mark not in log
    text = crash.read_text()
    assert "Traceback" in text and "ZeroDivisionError: SECRET-MODEL-TEXT-MARK" in text
    assert "WARNING-MARK" in text and "STRAY-STDOUT-MARK" in text  # from the interpreter's start on
    assert _mode(crash) == 0o600 and _mode(crash.with_suffix(".log")) == 0o600
    assert str(crash) in G.report(ci, uid, G.GoalStore(ci).get(uid, g.id))  # alter goals show names it
    G.GoalStore(ci).delete(uid, g.id)  # alter goals forget
    assert not crash.exists() and not crash.with_suffix(".log").exists()


def test_e8_warnings_go_beside_the_log_and_a_clean_run_leaves_no_crash_file(worker):
    ci, uid, g, run = worker
    lines, log, crash = run("warn")
    assert [set(x) for x in lines] == [{"goal", "status", "at"}] and lines[0]["status"] != "crashed"
    assert "WARNING-MARK" not in log and "STRAY-STDOUT-MARK" not in log
    assert "WARNING-MARK" in crash.read_text() and "STRAY-STDOUT-MARK" in crash.read_text()
    crash.unlink()
    lines, log, crash = run(None)  # nothing on stderr: the empty crash file is removed again
    assert all(set(x) <= {"goal", "status", "at", "error"} for x in lines) and not crash.exists()


# --------------------------------------------------------------------------- E2: who vault sections may go to
def _e2_home(env, providers=("claude-cli", "mock")):
    """An identity whose own statements may go to these providers, and a vault of one note."""
    assert cli.main(["init", "--user", "u", "--providers", *providers]) == 0
    vault = env / "vault"
    (vault / "Notes").mkdir(parents=True)
    (vault / "Notes" / "Zebra.md").write_text("# Zebra\nThe zebra plan, VAULT-TEXT-MARK, is due on Friday.\n")
    return vault


def _vault_audit(ci) -> list[dict]:
    return [json.loads(r["payload"]) for r in ci.store.query("SELECT payload FROM audit WHERE event='alter.vault_vendors'")]


def test_e2_an_opt_in_that_named_no_vendor_is_held_once_to_the_grants_of_that_moment(env, capsys):
    vault = _e2_home(env)  # as on the owner's machine: the claude CLI, and the test double
    ci, uid = terminal._open()
    ws = Workspace(ci)
    allu = ws._settings(uid)  # an opt-in made before the vendors were recorded
    allu[thirdeye.SETTINGS_KEY] = {"vault": True, "vault_path": str(vault)}
    ws.store.update_settings(uid, allu)
    assert _vault_audit(ci) == []
    assert thirdeye.settings(ws, uid)["vault_vendors"] == ["anthropic"]  # at the first read; never the test double
    assert _vault_audit(ci) == [{"vendors": ["anthropic"], "how": "held to your grants of the moment"}]
    ci.ledger.grant(uid, "user", "egress", "openai", Sensitivity.PERSONAL, note="granted later")
    assert "openai" in ci.authorized_vendors(uid)
    assert thirdeye.settings(ws, uid)["vault_vendors"] == ["anthropic"] and len(_vault_audit(ci)) == 1  # not widened
    capsys.readouterr()
    alter.main(["doctor", "--json"])
    c = next(c for c in json.loads(capsys.readouterr().out)["checks"] if c["name"] == "vault")
    assert c["status"] == "ok" and c["detail"].startswith("on, to anthropic;"), c


def test_e2_turning_the_vault_on_without_naming_a_vendor_holds_it_to_the_grants_then(env, capsys):
    vault = _e2_home(env)
    assert alter.main(["config", "set", "vault.path", str(vault)]) == 0
    assert alter.main(["config", "set", "vault", "on"]) == 0
    assert "go only to anthropic" in capsys.readouterr().out
    ci, uid = terminal._open()
    assert _vault_audit(ci) == [{"vendors": ["anthropic"], "how": "held to your grants of the moment"}]
    assert alter.main(["config", "set", "vault", "off"]) == 0 and alter.main(["config", "set", "vault", "on"]) == 0
    assert len(_vault_audit(ci)) == 1  # on again: the same list


def test_e2_the_opt_in_names_its_vendors_and_refuses_an_unknown_one(env, capsys):
    vault = _e2_home(env)
    assert alter.main(["permissions", "vault", "on", "--path", str(vault), "--provider", "nope"]) == 2
    assert "unknown provider" in capsys.readouterr().err
    assert alter.main(["config", "get", "vault"]) == 0 and capsys.readouterr().out.strip() == "off"  # nothing changed
    assert alter.main(["permissions", "vault", "on", "--path", str(vault), "--provider", "claude-cli",
                       "--provider", "openai"]) == 0
    out = capsys.readouterr().out
    assert "go only to anthropic, openai" in out and "not yet: openai" in out  # no grant for openai yet
    assert alter.main(["config", "get", "vault.providers"]) == 0 and capsys.readouterr().out.strip() == "anthropic,openai"
    assert alter.main(["permissions", "github", "on", "--provider", "mock"]) == 2
    assert alter.main(["permissions", "vault", "on", "--provider"]) == 2
    assert alter.main(["config", "set", "vault.providers", ""]) == 2
    capsys.readouterr()
    assert alter.main(["config", "set", "vault.providers", "claude-cli"]) == 0
    assert "go only to anthropic" in capsys.readouterr().out
    assert alter.main(["permissions"]) == 0 and "vault on, to anthropic" in capsys.readouterr().out
    ci, uid = terminal._open()
    assert [(a["vendors"], a["how"]) for a in _vault_audit(ci)] == [(["anthropic", "openai"], "named"),
                                                                   (["anthropic"], "named")]


def test_e2_a_question_outside_a_project_takes_the_vault_only_to_its_vendors(env, capsys, monkeypatch):
    vault = _e2_home(env, ("mock",))
    assert alter.main(["permissions", "vault", "on", "--path", str(vault), "--provider", "claude-cli"]) == 0
    sent, routed = [], []
    ask, ask_routed = PersonalCI.ask, PersonalCI.ask_routed
    monkeypatch.setattr(PersonalCI, "ask", lambda self, u, task, provider, *a, **k:
                        sent.append((provider, task)) or ask(self, u, task, provider, *a, **k))
    monkeypatch.setattr(PersonalCI, "ask_routed", lambda self, *a, **k:
                        routed.append(k.get("project_vendors")) or ask_routed(self, *a, **k))
    capsys.readouterr()
    # the test double is the only one that may answer, and the vault's list does not name it
    assert alter.main(["ask", "what is the zebra plan?"]) == 0
    assert [p for p, _ in sent] == ["mock"] and "VAULT-TEXT-MARK" not in sent[0][1] and routed == [None]
    assert "vault: not sent to mock" in capsys.readouterr().out
    assert alter.main(["permissions", "vault", "on", "--provider", "mock"]) == 0  # now it does
    sent.clear()
    routed.clear()
    assert alter.main(["ask", "what is the zebra plan?"]) == 0
    assert routed == [{"mock"}] and [p for p, _ in sent] == ["mock"] and "VAULT-TEXT-MARK" in sent[0][1]


def test_e2_a_question_in_a_project_is_answered_only_by_a_vendor_the_vault_may_go_to(env, monkeypatch):
    vault = _e2_home(env)
    assert alter.main(["permissions", "vault", "on", "--path", str(vault), "--provider", "mock"]) == 0
    ci, uid = terminal._open()
    ws = Workspace(ci)
    repo = env / "repo"
    repo.mkdir()
    p = ws.create_project(uid, "Zebra", providers=["claude-cli", "mock"])
    ws.authorize_workspace(uid, p.id, str(repo))
    monkeypatch.chdir(repo)
    seen = []

    class Answer:
        text = "ok"
    monkeypatch.setattr(PersonalCI, "ask_routed", lambda self, u, prompt, **k: seen.append((prompt, k)) or Answer())
    assert alter.main(["ask", "what is the zebra plan?"]) == 0
    prompt, k = seen[-1]
    assert "VAULT-TEXT-MARK" in prompt and k["project_vendors"] == {"mock"} and k["project_id"] == p.id
    assert alter.main(["permissions", "vault", "on", "--provider", "openai"]) == 0  # no vendor of this project
    assert alter.main(["ask", "what is the zebra plan?"]) == 0
    prompt, k = seen[-1]
    assert "VAULT-TEXT-MARK" not in prompt and k["project_vendors"] is None and "vault: not sent to" in prompt


def test_e2_a_goal_brief_carries_the_vault_only_to_a_vendor_on_its_list(env):
    vault = _e2_home(env)
    assert alter.main(["permissions", "vault", "on", "--path", str(vault)]) == 0  # held to anthropic
    ci, uid = terminal._open()
    ci.ledger.grant(uid, "user", "egress", "openai", Sensitivity.PERSONAL, note="granted later")
    ws = Workspace(ci)
    repo = env / "repo"
    repo.mkdir()
    p = ws.create_project(uid, "Zebra", providers=["claude-cli", "openai", "mock"])
    ws.authorize_workspace(uid, p.id, str(repo))
    here = Here(p.id, "Zebra", set(ws.provider_vendors(uid, p.id)), str(repo))
    b = thirdeye.gather(ci, uid, here, "zebra plan", vendor="anthropic")
    assert "VAULT-TEXT-MARK" in b.for_model() and b.vault_to == ["anthropic"]
    for vendor in ("openai", "mock"):  # granted later, or the test double: no vault
        b = thirdeye.gather(ci, uid, here, "zebra plan", vendor=vendor)
        assert "VAULT-TEXT-MARK" not in b.for_model() and b.vault_to is None
        assert any(w.startswith(f"vault: not sent to {vendor}") for w in b.withheld)
    g = G.GoalRunner(ci, uid, here).start("finish the zebra plan", provider="openai")
    assert "VAULT-TEXT-MARK" not in g.payload["context"]["text"]  # the first message of the goal's session
