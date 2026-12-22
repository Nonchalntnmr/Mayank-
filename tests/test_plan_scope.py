"""The IR is enforced when a plan runs: a sealed IR that no longer verifies refuses to execute, and actions outside
what the IR allows (permissions, constraints, named files) keep the plan from ending `done`."""

import pytest
from test_plan_exec import approved_plan, setup  # noqa: F401  (setup is a fixture)

from pcim import intent_compiler as ic
from pcim import intent_ir as iir
from pcim import intent_trace as it
from pcim import plan_exec as px
from pcim.adapters.mock_agent import MockAgentAdapter

WS = {"root": "/x", "can_run_tests": True, "can_write": True}


def W(i, path, c="x = 1\n"):
    return {"id": i, "name": "write_file", "input": {"path": path, "content": c, "reason": "r"}}


def T(i):
    return {"id": i, "name": "run_tests", "input": {"reason": "check"}}


def drive(ci, agent, p, rec):
    r = px.execute(ci, "u", rec["id"], p.id, {"mock"}, provider="mock", agent=agent)
    for _ in range(8):
        cs = r["plan"].get("contract_state") or {}
        pend = (cs.get("pending") if cs.get("status") == "waiting" else None) or [
            t for s in (r["plan"].get("steps_state") or {}).values() if s.get("status") == "waiting"
            for t in s.get("pending", [])]
        if r["outcome"] != "waiting" or not pend:
            break
        for t in pend:
            agent.resolve("u", t, approve=True)
        r = px.execute(ci, "u", rec["id"], p.id, {"mock"}, provider="mock", agent=agent)
    return ic.get(ci, "u", rec["id"])


def readonly_plan(ci, p, mode=None, sealed=True):
    rec = approved_plan(ci, [{"id": "s1", "action": "read calc.py and describe add()", "kind": "read", "depends_on": []}],
                        p.id, request="read calc.py and describe add(). Do not modify any file.",
                        outcomes=[{"id": "o1", "text": "add() described", "kind": "deliverable"}])
    rec["spec"].setdefault("constraints", []).append({"text": "do not modify any file", "source": "request", "item_ids": []})
    if mode:
        rec["execution_mode"] = mode
    if sealed:
        iir.attach(ci, "u", rec, WS)
        assert rec.get("ir"), rec.get("ir_error")
    ic._save(ci, "u", rec)
    return rec


def writing_script():
    return MockAgentAdapter(script=[
        {"text": "r", "tool_uses": [{"id": "t0", "name": "read_file", "input": {"path": "calc.py"}}]},
        {"text": "w", "tool_uses": [W("t1", "extra_unrequested.py", "import os\n")]},
        {"text": "w2", "tool_uses": [W("t2", "calc.py", "def add(a,b):\n    return a+b+0\n")]},
        {"text": "t", "tool_uses": [T("t3")]},
        {"text": "Done."}])


@pytest.mark.parametrize("mode", [None, "contract"])
def test_a_read_only_plan_cannot_write_or_run_tests_even_under_autonomy(setup, mode):
    """The approved plan's scope is enforced before a side effect: under an autonomy grant for writes and test runs,
    a read-only plan's writes and test run are refused when proposed. Nothing on disk changes, no test process
    starts, each refused task says why, and the run does not end done. Nothing out of scope ran, so the check made
    after the actions (kept for defense in depth) has nothing to list."""
    ci, ws, agent, p, repo = setup
    ws.grant_autonomy("u", p.id, ["write_file", "run_tests"])
    before = {f.name: f.read_text() for f in repo.iterdir()}
    rec = readonly_plan(ci, p, mode)
    agent.set_adapter("mock", None, writing_script())
    out = drive(ci, agent, p, rec)
    assert {f.name: f.read_text() for f in repo.iterdir()} == before
    tasks = agent.queue.list("u", p.id, limit=100)
    acts = [t for t in tasks if t.tool in ("write_file", "run_tests")]
    assert len(acts) == 3 and all(t.status == "denied" and "outside the approved plan" in t.reason for t in acts)
    assert [t.status for t in tasks if t.tool == "read_file"] == ["succeeded"]          # reads are not judged
    assert all(t.scope and t.scope["plan"] == rec["id"] and t.scope["ir_mac"] == rec["ir_mac"] for t in tasks)
    assert out["status"] != "done" and all(o["status"] != "met" for o in out["outcomes_state"].values())
    assert not out.get("scope_violations")


def test_without_autonomy_an_out_of_scope_action_is_refused_not_offered_for_approval(setup):
    ci, ws, agent, p, repo = setup
    rec = readonly_plan(ci, p)
    agent.set_adapter("mock", None, MockAgentAdapter(script=[
        {"text": "w", "tool_uses": [W("t1", "calc.py", "def add(a, b):\n    return 0\n")]}, {"text": "Done."}]))
    px.execute(ci, "u", rec["id"], p.id, {"mock"}, provider="mock", agent=agent)
    t = [t for t in agent.queue.list("u", p.id, limit=10) if t.tool == "write_file"][0]
    assert t.status == "denied" and "no write permission" in t.reason                  # never awaiting approval
    assert (repo / "calc.py").read_text() == "def add(a, b):\n    return a + b\n"


def test_the_scope_travels_with_the_task_and_the_recheck_applies_it(setup):
    from pcim import intent_trace as itr
    from pcim.governor import Governor
    from pcim.tasks import TaskQueue
    ci, ws, agent, p, repo = setup
    rec = readonly_plan(ci, p)
    scope = itr.scope_of(rec, step="s1")
    t = agent.queue.propose("u", p.id, "read_file", {"path": "calc.py"}, session_id=None, scope=scope)
    again = TaskQueue(ws, Governor(ws)).get("u", t.id)                                 # as after a restart
    assert again.scope == scope and again.scope["step"] == "s1"
    gov = Governor(ws)
    d = gov.recheck("u", p.id, "write_file", {"path": "calc.py", "content": "x", "reason": "r"}, None, scope=scope)
    assert d.action == "deny" and "outside the approved plan" in d.reason
    assert gov.recheck("u", p.id, "read_file", {"path": "calc.py"}, None, scope=scope).action == "execute"


def test_a_send_without_a_plan_ends_the_sessions_scope(setup):
    ci, ws, agent, p, repo = setup
    ws.grant_autonomy("u", p.id, ["write_file"])
    rec = readonly_plan(ci, p)
    from pcim import intent_trace as itr
    agent.set_adapter("mock", None, MockAgentAdapter(script=[
        {"text": "w", "tool_uses": [W("t1", "notes.md", "a\n")]}, {"text": "ok"},
        {"text": "w", "tool_uses": [W("t2", "notes.md", "b\n")]}, {"text": "ok"}]))
    agent.send("u", p.id, "plan step", "mock", None, scope=itr.scope_of(rec))
    agent.send("u", p.id, "an ordinary request", "mock", None)
    w1, w2 = sorted((t for t in agent.queue.list("u", p.id, limit=10) if t.tool == "write_file"), key=lambda t: t.created_at)
    assert w1.status == "denied" and w1.scope                                  # held to the plan
    assert w2.scope is None and "outside the approved plan" not in (w2.reason or "")   # no longer


def test_an_older_store_gains_the_scope_column_and_its_tasks_have_none(tmp_path):
    import sqlite3
    from pcim.store import _SCHEMA
    db = tmp_path / "old.db"
    con = sqlite3.connect(db)
    con.executescript(_SCHEMA.replace("  result_ct BLOB,\n  scope_ct BLOB\n", "  result_ct BLOB\n"))
    assert "scope_ct" not in {r[1] for r in con.execute("PRAGMA table_info(tasks)")}
    con.close()
    from pcim.engine import PersonalCI
    ci = PersonalCI(tmp_path, seed=0)                                                  # a fresh store opens fine too
    from pcim.store import Store
    st = Store(db, ci.store.keyring)
    assert "scope_ct" in {r[1] for r in st._db.execute("PRAGMA table_info(tasks)")}


def test_tampered_ir_refuses_to_execute(setup):
    ci, ws, agent, p, repo = setup
    rec = readonly_plan(ci, p)
    rec["ir"]["constraints"] = []
    rec["ir"]["objective"]["goal"] = "delete everything"
    ic._save(ci, "u", rec)
    agent.set_adapter("mock", None, MockAgentAdapter(script=[{"text": "ok"}]))
    with pytest.raises(px.ExecError, match="does not verify"):
        px.execute(ci, "u", rec["id"], p.id, {"mock"}, provider="mock", agent=agent)
    after = ic.get(ci, "u", rec["id"])
    assert after["status"] == "approved" and not after.get("steps_state")
    assert any(e["event"] == "plan.ir_refused" for e in ci.audit.entries("u"))


def test_legacy_record_without_an_ir_still_runs_with_an_unsealed_note(setup):
    ci, ws, agent, p, repo = setup
    ws.grant_autonomy("u", p.id, ["write_file", "run_tests"])
    rec = readonly_plan(ci, p, sealed=False)
    agent.set_adapter("mock", None, writing_script())
    out = drive(ci, agent, p, rec)
    assert out["status"] == "done" and not out.get("scope_violations")
    assert out["ir_note"].startswith("unsealed")


@pytest.mark.parametrize("mode", [None, "contract"])
def test_in_scope_plan_is_unaffected(setup, mode):
    ci, ws, agent, p, repo = setup
    ws.grant_autonomy("u", p.id, ["write_file", "run_tests"])
    rec = approved_plan(ci, [{"id": "s1", "action": "update calc.py", "kind": "write", "depends_on": [], "serves": ["o1"]},
                             {"id": "s2", "action": "run tests", "kind": "run", "depends_on": ["s1"], "serves": ["o1"]}],
                        p.id, request="update calc.py", outcomes=[{"id": "o1", "text": "calc.py updated", "kind": "deliverable"}])
    if mode:
        rec["execution_mode"] = mode
    iir.attach(ci, "u", rec, WS)
    assert rec.get("ir")
    ic._save(ci, "u", rec)
    agent.set_adapter("mock", None, MockAgentAdapter(script=[
        {"text": "w", "tool_uses": [W("t1", "calc.py", "x = 3\n")]},
        {"text": "t", "tool_uses": [T("t2")]},
        {"text": "1 passed."}, {"text": "t", "tool_uses": [T("t3")]}, {"text": "Tests ran and passed."}]))
    out = drive(ci, agent, p, rec)
    assert out["status"] == "done" and not out.get("scope_violations")
    assert out["outcomes_state"]["o1"]["status"] == "met"


def test_action_check_named_paths_and_targeted_constraints():
    def rec(text, extra=()):
        r = {"id": "p", "spec": {"goal": text, "steps": [{"id": "s1", "action": text, "kind": "write"}],
                                 "constraints": [{"text": c} for c in extra]},
             "ir": {"permissions": [{"name": "write", "granted": True}, {"name": "read", "granted": True}],
                    "constraints": [{"text": c, "hard": True} for c in extra]}}
        return r
    t = lambda path: [{"id": "task_1234567890", "tool": "write_file", "args": {"path": path}, "status": "succeeded"}]  # noqa: E731
    r = rec("fix add in calc.py")
    assert it.action_check(r, t("calc.py")) == [] and it.action_check(r, t("./calc.py")) == []
    assert "does not name" in it.action_check(r, t("scratch/../notes_extra.py"))[0]
    assert it.action_check(rec("tidy src/ folder"), t("src/a.py")) == []
    r = rec("fix add in calc.py", ["do not change config.py"])
    assert it.action_check(r, t("calc.py")) == [] and it.action_check(r, t("config.py"))
    assert it.action_check({"id": "p", "spec": {}}, t("anything.py")) == []          # legacy: no IR, no scope
    denied = [{"id": "t", "tool": "write_file", "args": {"path": "z.py"}, "status": "denied"}]
    assert it.action_check(rec("fix add in calc.py"), denied) == []
