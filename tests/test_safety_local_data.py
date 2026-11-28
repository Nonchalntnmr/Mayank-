"""Safety-audit findings about local data: E5 (the vault cannot keep notes out).

Every vault here is a throwaway folder of made-up notes, every PCIM_HOME and HOME a temporary folder,
and the only model is the mock agent."""

import json
import os
from pathlib import Path

import pytest

from pcim import alter, cli, mayank, terminal, thirdeye
from pcim import goals as G
from pcim import vault as V
from pcim.engine import PersonalCI
from pcim.exchange import ClaimLedger
from pcim.governor import Governor
from pcim.tasks import TaskQueue
from pcim.terminal import Here
from pcim.workspace import Workspace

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
    for argv in (["vault.path", str(vault)], ["vault", "on"], ["vault.exclude", "Journal"]):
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
