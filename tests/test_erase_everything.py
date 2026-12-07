"""Erasing a person removes everything about them: every table that holds their rows, their goals' files beside the
database, and MAYANK's kernel.db when they are the identity it runs as. Another person on the same home keeps theirs."""
from __future__ import annotations

import json

from pcim import goals as G
from pcim.engine import PersonalCI
from pcim.kernel import telemetry
from pcim.kernel.runtime import Kernel
from pcim.run_state import RunStateStore
from pcim.store import Store

NOT_ERASED_BY_ROW = {"keys": "destroyed with the person's keys", "audit": "the record of the erasure, pseudonymous ids only"}


def _user_tables(store: Store) -> set[str]:
    db = store._db
    names = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    return {n for n in names if any(c[1] == "user_id" for c in db.execute(f"PRAGMA table_info({n})"))}


def _home(tmp_path, monkeypatch):
    monkeypatch.setenv("PCIM_EMBEDDER", "hashing-512")
    home = tmp_path / "home"
    ci = PersonalCI(home, seed=0)
    G.GoalStore(ci)              # goals and specialist runs make their tables when first used
    RunStateStore(ci.store)
    return home, ci


def test_every_table_that_holds_a_persons_rows_is_erased(tmp_path, monkeypatch):
    _, ci = _home(tmp_path, monkeypatch)
    missing = _user_tables(ci.store) - set(Store.USER_TABLES) - set(NOT_ERASED_BY_ROW)
    assert not missing, f"tables with a user_id that erase does not cover: {sorted(missing)}"


def test_erasing_the_owner_leaves_nothing_of_theirs_and_everything_of_another(tmp_path, monkeypatch):
    home, ci = _home(tmp_path, monkeypatch)
    ana = ci.onboard("ana", "", ("mock",))
    (home / "token").write_text(ana["api_token"])                 # ana is the identity `mayank` runs as
    ci.onboard("ben", "", ("mock",))
    db = ci.store._db
    for uid, gid in (("ana", "goal_ana1"), ("ben", "goal_ben1")):
        db.execute("INSERT INTO goals (id, user_id, project_id, created_at, updated_at, status, payload_ct) VALUES (?,?,?,?,?,?,?)",
                   (gid, uid, "p1", "t", "t", "done", b"x"))
        db.execute("INSERT INTO goal_events (goal_id, user_id, at, kind, payload_ct) VALUES (?,?,?,?,?)", (gid, uid, "t", "note", b"x"))
        db.execute("INSERT INTO specialist_runs (id, user_id, project_id, revision, payload_ct) VALUES (?,?,?,?,?)", (f"r_{uid}", uid, "p1", 1, b"x"))
        db.execute("INSERT INTO specialist_events (run_id, user_id, project_id, idem, payload_ct) VALUES (?,?,?,?,?)", (f"r_{uid}", uid, "p1", "i", b"x"))
        db.execute("INSERT INTO specialist_leases (user_id, project_id, resource, holder, fence, expires) VALUES (?,?,?,?,?,?)", (uid, "p1", "r", "h", 1, 0.0))
        (home / "goals").mkdir(exist_ok=True)
        for suffix in (".log", ".lock", ".crash"):
            (home / "goals" / f"{gid}{suffix}").write_text(json.dumps({"goal": gid}))
    Kernel.open(home).run("what is 15% of 80")                    # ana's instruction and answer, in kernel.db
    assert telemetry.snapshot(home)["runs"]                       # this process has the kernel's view open

    counts = ci.erase("ana")

    for table in sorted(_user_tables(ci.store) - {"audit"}):
        assert db.execute(f"SELECT COUNT(*) FROM {table} WHERE user_id='ana'").fetchone()[0] == 0, table
        if table not in ("keys",):
            assert db.execute(f"SELECT COUNT(*) FROM {table} WHERE user_id='ben'").fetchone()[0] >= (1 if table in (
                "goals", "goal_events", "specialist_runs", "specialist_events", "specialist_leases") else 0), table
    assert not any((home / "goals").glob("goal_ana1.*")) and len(list((home / "goals").glob("goal_ben1.*"))) == 3
    assert not (home / "kernel" / "kernel.db").exists() and counts["kernel_db"] == 1 and counts["goal_files"] == 3
    assert telemetry.snapshot(home)["available"] is False         # the old view is gone, not served from memory
    Kernel.open(home).run("what is 2 + 2")                        # the next `mayank` run: a new kernel.db, only what comes after
    runs = telemetry.snapshot(home)["runs"]
    assert [r["instruction"] for r in runs] == ["what is 2 + 2"]


def test_erasing_someone_who_is_not_the_owner_keeps_the_kernels_runs(tmp_path, monkeypatch):
    home, ci = _home(tmp_path, monkeypatch)
    ana = ci.onboard("ana", "", ("mock",))
    (home / "token").write_text(ana["api_token"])
    ci.onboard("ben", "", ("mock",))
    Kernel.open(home).run("what is 15% of 80")
    counts = ci.erase("ben")
    assert "kernel_db" not in counts and (home / "kernel" / "kernel.db").exists() and telemetry.snapshot(home)["runs"]
