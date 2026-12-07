"""An export carries everything ALTER holds about a person, opened: every table that holds their rows, and MAYANK's runs
when they are the identity it runs as. Nothing of another person's is in it. Throwaway homes only."""
from __future__ import annotations

import dataclasses
import json
import sqlite3
import sys

import pytest

from pcim.agent import Agent
from pcim.engine import PersonalCI
from pcim.exchange import ClaimLedger, Gateway
from pcim.goals import GoalStore
from pcim.growth import BKT
from pcim.governor import Governor
from pcim.kernel import telemetry
from pcim.kernel.runtime import Kernel
from pcim.run_state import RunStateStore
from pcim.store import Store
from pcim.tasks import TaskQueue
from pcim.workspace import Workspace

EXPORTED = {   # each table that holds a person's rows, and how many of them an export carries
    "items": lambda e: len(e["memory"]["items"]),
    "conflicts": lambda e: len(e["conflicts"]),
    "grants": lambda e: len(e["consent"]),
    "interactions": lambda e: len(e["interactions"]),
    "policy_states": lambda e: len(e["policy_states"]),
    "skills": lambda e: len(e["skills"]),
    "projects": lambda e: len(e["projects"]),
    "sessions": lambda e: sum(len(p["sessions"]) for p in e["projects"]),
    "tasks": lambda e: sum(len(p["tasks"]) for p in e["projects"]),
    "authorizations": lambda e: len(e["authorizations"]),
    "claims": lambda e: sum(len(p["claims"]) for p in e["projects"]),
    "exchange_messages": lambda e: sum(len(p["exchange"]) for p in e["projects"]),
    "goals": lambda e: sum(len(p["goals"]) for p in e["projects"]),
    "goal_events": lambda e: sum(len(g["events"]) for p in e["projects"] for g in p["goals"]),
    "specialist_runs": lambda e: sum(len(p["specialist_runs"]) for p in e["projects"]),
    "specialist_revisions": lambda e: sum(len(r["revisions"]) for p in e["projects"] for r in p["specialist_runs"]),
    "specialist_events": lambda e: sum(len(r["events"]) for p in e["projects"] for r in p["specialist_runs"]),
}
LEFT_OUT = {"specialist_leases": "transient locks (a holder, a fence and an expiry): nothing the person wrote or was told"}


def test_every_table_with_a_persons_rows_is_exported_or_left_out_with_a_reason():
    assert set(Store.USER_TABLES) == set(EXPORTED) | set(LEFT_OUT)
    assert not set(EXPORTED) & set(LEFT_OUT)


@pytest.fixture
def home(tmp_path, monkeypatch):
    """Two people, each with a row in every table that can hold one; `u` is the identity MAYANK runs as."""
    monkeypatch.setenv("PCIM_EMBEDDER", "hashing-512")
    monkeypatch.delenv("PCIM_MASTER_KEY", raising=False)
    home = tmp_path / "home"
    ci = PersonalCI(home, seed=0)
    u = ci.onboard("u", "", ("mock", "anthropic"))
    (home / "token").write_text(u["api_token"])
    ci.onboard("v", "", ("mock", "anthropic"))
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "a.txt").write_text("alpha\n")
    ws = Workspace(ci)
    ledger = ClaimLedger(ws)
    q = TaskQueue(ws, Governor(ws), claims=ledger)
    agent = Agent(ci, ws, q, ledger)
    gw = Gateway(ci, ws, q, ledger, agent.adapter)
    goals, runs = GoalStore(ci), RunStateStore(ci.store)
    for uid in ("u", "v"):
        ci.remember(uid, f"{uid}-marker likes tea", "preference")
        ci.remember(uid, f"{uid}-marker likes coffee", "preference")
        a, b = [r["id"] for r in ci.store.query("SELECT id FROM items WHERE user_id=? ORDER BY rowid LIMIT 2", (uid,))]
        ci.store.add_conflict(uid, a, b)
        ci.store.insert_interaction({"id": f"int_{uid}", "user_id": uid, "ts": "2026-12-07T00:00:00+00:00"},
                                    f"{uid}-marker task", f"{uid}-marker answer", {})
        ci.store.save_policy_state(uid, "export-test", json.dumps({"who": f"{uid}-marker"}).encode())
        ci.store.save_policy_state(uid, "export-test-bytes", b"\x00\xff not json")
        ci.store.put_skill(uid, "python", dataclasses.asdict(BKT()))
        p = ws.create_project(uid, f"{uid}-marker project")
        ws.authorize_workspace(uid, p.id, str(repo), run_argv=[sys.executable, "-c", "pass"])
        agent.send(uid, p.id, f"{uid}-marker says hello")
        q.propose(uid, p.id, "read_file", {"path": "a.txt"})
        c = ledger.add(uid, p.id, f"{uid}-marker claim holds", author={"kind": "model", "provider": "anthropic", "model": "m"})
        gw.verify_claim(uid, p.id, c["id"], "mock")
        g = goals.create(uid, p.id, f"{uid}-marker goal")
        goals.add_event(uid, g.id, "steer", f"{uid}-marker note")
        run = runs.create(uid, p.id, {"work": f"{uid}-marker run"})
        runs.append_event(uid, p.id, run["id"], {"kind": "note", "text": f"{uid}-marker event"}, f"idem-{uid}")
        runs.claim_lease(uid, p.id, "resource", "holder")
    Kernel.open(home).run("what is 15% of 80")
    return home, ci


def _rows(ci, table, uid):
    return ci.store.query(f"SELECT COUNT(*) AS n FROM {table} WHERE user_id=?", (uid,))[0]["n"]


def test_an_export_carries_every_row_a_person_has_opened_and_none_of_anothers(home):
    _, ci = home
    for uid, other in (("u", "v"), ("v", "u")):
        e = ci.export(uid)
        assert e["format"] == "pcim-export/2"
        for table, count in EXPORTED.items():
            n = _rows(ci, table, uid)
            assert n > 0, f"the fixture left {table} empty, so this test would prove nothing about it"
            assert count(e) == n, table
        text = json.dumps(e, default=str)
        assert f"{other}-marker" not in text                     # nothing of the other person's
        for said in ("marker goal", "marker note", "marker claim holds", "marker says hello", "marker run",
                     "marker event", "marker task", "marker answer", "marker project", "a.txt"):
            assert f"{uid}-{said}" in text or (said == "a.txt" and said in text), said   # opened, not ciphertext
        states = {s["name"]: s for s in e["policy_states"]}
        assert states["export-test"]["state"] == {"who": f"{uid}-marker"} and states["export-test-bytes"]["encoding"] == "base64"


def test_mayanks_runs_go_only_to_the_identity_they_belong_to(home):
    _, ci = home
    runs = ci.export("u")["mayank"]["runs"]
    assert [r["instruction"] for r in runs] == ["what is 15% of 80"] and runs[0]["status"] == "verified"
    assert runs[0]["events"] and all(ev["run"] == runs[0]["id"] for ev in runs[0]["events"])
    assert ci.export("v")["mayank"]["runs"] is None           # v is not the identity MAYANK runs as


def test_the_export_endpoint_serves_all_of_it_and_adds_what_only_the_server_knows(home):
    """It used to rebuild `projects` itself, which would have dropped goals, sessions and specialist runs."""
    from fastapi.testclient import TestClient

    from pcim.api import create_app
    path, ci = home
    c = TestClient(create_app(ci))
    got = c.get("/v1/export", headers={"Authorization": "Bearer " + (path / "token").read_text().strip()}).json()
    want = json.loads(json.dumps(ci.export("u"), default=str))
    assert set(got) == set(want) and len(got["projects"]) == len(want["projects"]) == 1
    p, w = got["projects"][0], want["projects"][0]
    for k in ("sessions", "tasks", "claims", "exchange", "goals", "specialist_runs"):
        assert len(p[k]) == len(w[k]) > 0, k
    assert p["providers"] and p["disclosures"]                 # the server's own two, per project
    assert [r["instruction"] for r in got["mayank"]["runs"]] == ["what is 15% of 80"]


def test_one_damaged_record_is_named_and_everything_else_still_exports(home):
    _, ci = home
    before = ci.export("u")["projects"][0]
    for table in ("sessions", "tasks", "claims", "exchange_messages", "specialist_runs"):
        column = {"sessions": "state_ct", "tasks": "args_ct"}.get(table, "payload_ct")
        rid = ci.store.query(f"SELECT id FROM {table} WHERE user_id='u' LIMIT 1")[0]["id"]
        ci.store.execute(f"UPDATE {table} SET {column}=? WHERE id=?", (b"\x00" * 40, rid))   # a record no key opens
    ci.store.execute("UPDATE goals SET payload_ct=? WHERE user_id='u'", (b"\x00" * 40,))
    after = ci.export("u")["projects"][0]
    assert {x["table"] for x in after["unreadable"]} == {"sessions", "tasks", "claims", "exchange_messages",
                                                          "specialist_runs", "goals"}
    for k in ("sessions", "tasks", "claims", "exchange", "specialist_runs", "goals"):
        assert len(after[k]) == len(before[k]) - 1, k            # only the damaged one is missing, and it is named


def test_damage_anywhere_is_named_and_never_stops_the_export(home):
    """A damaged goal event, policy version, skill or MAYANK run, or a project whose key is gone: each is named, and
    everything else still goes."""
    path, ci = home
    bad = b"\x00" * 40                                                   # a record no key opens
    eid = ci.store.query("SELECT id FROM goal_events WHERE user_id='u' LIMIT 1")[0]["id"]
    ci.store.execute("UPDATE goal_events SET payload_ct=? WHERE id=?", (bad, eid))
    ci.store.execute("UPDATE policy_states SET state_ct=? WHERE user_id='u' AND name='export-test'", (bad,))
    ci.store.execute("UPDATE skills SET state_ct=? WHERE user_id='u'", (bad,))
    k = sqlite3.connect(path / "kernel" / "kernel.db")
    k.execute("UPDATE runs SET body=?", (bad,))
    k.commit()
    k.close()
    e = ci.export("u")
    p = e["projects"][0]
    assert {"table": "goal_events", "id": eid, "error": "InvalidTag"} in p["unreadable"] and len(p["goals"]) == 1
    assert {s["name"]: s["encoding"] for s in e["policy_states"]}["export-test"] == "unreadable"
    assert {"skills", "dna"} <= {x["section"] for x in e["unreadable"]}
    assert e["mayank"]["runs"][0]["unreadable"] is True and e["mayank"]["runs"][0]["events"]
    assert e["memory"]["items"] and len(p["tasks"]) == 1                 # the rest is all there

    second = Workspace(ci).create_project("u", "a second project")
    ci.store.execute("UPDATE projects SET key_id='gone' WHERE id=?", (e["projects"][0]["project"]["id"],))
    e = ci.export("u")
    named = [x for x in e["projects"] if x["unreadable"] and x["unreadable"][0]["table"] == "projects"]
    assert len(named) == 1 and any(x["project"]["id"] == second.id and x["project"]["name"] for x in e["projects"])


def test_mayanks_runs_need_the_token_that_says_whose_they_are(home):
    path, ci = home
    telemetry.forget(path)
    (path / "token").unlink()
    assert ci.export("u")["mayank"]["runs"] is None


def test_the_export_endpoint_still_answers_when_a_project_cannot_be_opened(home):
    from fastapi.testclient import TestClient

    from pcim.api import create_app
    path, ci = home
    pid = ci.export("u")["projects"][0]["project"]["id"]
    ci.store.execute("UPDATE projects SET key_id='gone' WHERE id=?", (pid,))
    r = TestClient(create_app(ci)).get("/v1/export", headers={"Authorization": "Bearer " + (path / "token").read_text().strip()})
    assert r.status_code == 200
    entry = r.json()["projects"][0]
    assert entry["project"]["id"] == pid and entry["providers"] == [] and entry["unreadable"]
