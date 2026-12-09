"""A project's notes and fields are written as one read-modify-write under SQLite's write lock, so concurrent writers,
threads or processes, never overwrite each other. Before, eight threads adding 200 notes kept 30 to 39 of them, and
four processes adding 100 kept 25 to 36. Throwaway homes only."""
from __future__ import annotations

import os
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from pcim.engine import PersonalCI
from pcim.workspace import Workspace

SRC = Path(__file__).resolve().parents[1] / "src"


@pytest.fixture
def ws(tmp_path, monkeypatch):
    monkeypatch.setenv("PCIM_EMBEDDER", "hashing-512")
    ci = PersonalCI(tmp_path / "home", seed=0)
    ci.onboard("u", "", ("mock",))
    return Workspace(ci)


def test_threads_adding_notes_at_once_keep_every_note(ws):
    p = ws.create_project("u", "busy")
    threads = [threading.Thread(target=lambda w=w: [ws.add_note("u", p.id, "decision", f"t{w}-{i}") for i in range(25)])
               for w in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(n["text"] for n in ws.get_project("u", p.id).notes) == sorted(f"t{w}-{i}" for w in range(8) for i in range(25))


def test_processes_adding_notes_at_once_keep_every_note(ws, tmp_path):
    p = ws.create_project("u", "busy")
    child = ("import os, sys; from pathlib import Path; os.environ['PCIM_EMBEDDER'] = 'hashing-512'\n"
             "from pcim.engine import PersonalCI; from pcim.workspace import Workspace\n"
             "w = Workspace(PersonalCI(Path(sys.argv[1])))\n"
             "for i in range(25): w.add_note('u', sys.argv[2], 'decision', f'{sys.argv[3]}-{i}')\n")
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(SRC), os.environ.get("PYTHONPATH", "")])}
    procs = [subprocess.Popen([sys.executable, "-c", child, str(tmp_path / "home"), p.id, f"p{w}"], env=env,
                              stderr=subprocess.PIPE) for w in range(4)]
    for proc in procs:
        assert proc.wait(timeout=120) == 0, proc.stderr.read().decode()[-600:]
    fresh = Workspace(PersonalCI(tmp_path / "home"))
    assert len(fresh.get_project("u", p.id).notes) == 100


def test_notes_and_edits_at_the_same_moment_lose_neither(ws):
    p = ws.create_project("u", "busy", objective="first")
    notes = threading.Thread(target=lambda: [ws.add_note("u", p.id, "decision", f"n{i}") for i in range(60)])
    edits = threading.Thread(target=lambda: [ws.update_project("u", p.id, objective=f"objective {i}") for i in range(60)])
    notes.start()
    edits.start()
    notes.join()
    edits.join()
    got = ws.get_project("u", p.id)
    assert len(got.notes) == 60 and got.objective == "objective 59"


def test_a_change_that_fails_writes_nothing(ws):
    p = ws.create_project("u", "steady")
    ws.add_note("u", p.id, "decision", "kept")
    before = ws.store.query("SELECT payload_ct, updated_at FROM projects WHERE id=?", (p.id,))[0]
    with pytest.raises(KeyError):
        ws.resolve_note("u", p.id, "note_that_does_not_exist")
    after = ws.store.query("SELECT payload_ct, updated_at FROM projects WHERE id=?", (p.id,))[0]
    assert (after["payload_ct"], after["updated_at"]) == (before["payload_ct"], before["updated_at"])


def test_a_write_inside_an_outer_transaction_is_part_of_it(ws):
    p = ws.create_project("u", "nested")
    with pytest.raises(RuntimeError):
        with ws.store.write_transaction():
            ws.add_note("u", p.id, "decision", "rolled back with the outer transaction")
            raise RuntimeError("the outer work fails")
    assert ws.get_project("u", p.id).notes == []
    with ws.store.write_transaction():
        ws.add_note("u", p.id, "decision", "committed with it")
    assert [n["text"] for n in ws.get_project("u", p.id).notes] == ["committed with it"]


def test_verifiers_assessing_one_claim_at_once_keep_every_assessment(ws):
    """The same read-modify-write in the claim ledger kept 43 to 49 of 200 assessments."""
    from pcim.exchange import ClaimLedger
    ledger = ClaimLedger(ws)
    p = ws.create_project("u", "claims")
    c = ledger.add("u", p.id, "x holds")

    def assess(w):
        for i in range(25):
            ledger.add_assessment("u", p.id, c["id"], {"by": {"provider": "mock", "model": f"m{w}"}, "verdict": "supports", "i": i})
    threads = [threading.Thread(target=assess, args=(w,)) for w in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(ledger.get("u", p.id, c["id"])["assessments"]) == 200
