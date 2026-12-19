"""Traceability: every session and task a plan ran links back to the objective that started it, in both execution
modes, for legacy records (no IR) as well, and a missing or foreign link is found."""

import copy

import pytest
from test_plan_exec import approved_plan, setup  # noqa: F401  (setup is a fixture)

from pcim import intent_compiler as ic
from pcim import intent_ir as iir
from pcim import intent_trace as it
from pcim import plan_exec as px
from pcim.adapters.mock_agent import MockAgentAdapter


def audit(ci, event):
    return [e["payload"] for e in ci.audit.entries("u") if e["event"] == event]


def run_contract(ci, ws, agent, p, with_ir=True):
    ws.grant_autonomy("u", p.id, ["write_file", "run_tests"])
    rec = approved_plan(ci, [
        {"id": "s1", "action": "update calc.py", "kind": "write", "depends_on": [], "serves": ["o1"]},
        {"id": "s2", "action": "run tests", "kind": "run", "depends_on": ["s1"], "serves": ["o1"]},
    ], p.id, outcomes=[{"id": "o1", "text": "calc.py updated", "kind": "deliverable"},
                       {"id": "o2", "text": "post it", "kind": "external_action"}], request="update calc.py")
    rec["execution_mode"] = "contract"
    if with_ir:
        iir.attach(ci, "u", rec, {"root": "/x", "can_run_tests": True, "can_write": True})
        assert rec.get("ir"), rec.get("ir_error")
    ic._save(ci, "u", rec)
    agent.set_adapter("mock", None, MockAgentAdapter(script=[
        {"text": "Wrote.", "tool_uses": [{"id": "t1", "name": "write_file",
                                           "input": {"path": "calc.py", "content": "x = 3\n", "reason": "fix"}}]},
        {"text": "Running.", "tool_uses": [{"id": "t2", "name": "run_tests", "input": {"reason": "check"}}]},
        {"text": "1 passed."},
    ]))
    r = px.execute(ci, "u", rec["id"], p.id, {"mock"}, provider="mock", agent=agent)
    for _ in range(4):
        pend = r["plan"].get("contract_state", {}).get("pending") or []
        if r["outcome"] != "waiting" or not pend:
            break
        for t in pend:
            agent.resolve("u", t, approve=True)
        r = px.execute(ci, "u", rec["id"], p.id, {"mock"}, provider="mock", agent=agent)
    return ic.get(ci, "u", rec["id"])


def test_contract_run_links_session_and_every_task_to_the_objective(setup):
    ci, ws, agent, p, repo = setup
    rec = run_contract(ci, ws, agent, p)
    tasks = rec["contract_state"]["tasks"]
    assert tasks and rec["contract_state"].get("session")
    by = {(e["kind"], e["ref"]): e for e in rec["ir_trace"]}
    for t in tasks:
        e = by[("task", t)]
        assert e["objective_id"] == rec["id"] and e["ir_sha16"] == rec["ir"]["ir_sha"][:16]
        assert e["outcome_ids"] == ["o1"]            # the CI outcome; o2 is the person's and has no CI task
        assert e["step_id"] is None                  # one session: a task links to the plan, not to one step
    assert ("session", rec["contract_state"]["session"]) in by
    assert it.trace_check(rec) == []
    assert it.trace_check_plan(ci, "u", rec["id"]) == []


def test_audit_events_carry_the_plan_and_ir_hash(setup):
    ci, ws, agent, p, repo = setup
    rec = run_contract(ci, ws, agent, p)
    ev = audit(ci, "plan.trace")
    assert ev and all(e["plan"] == rec["id"] and e["ir"] == rec["ir"]["ir_sha"][:16] for e in ev)
    assert ev[-1]["entries"] == len(rec["ir_trace"])
    assert audit(ci, "plan.execute")[-1]["plan"] == rec["id"]


def test_a_missing_entry_a_foreign_objective_and_a_foreign_ir_are_all_found(setup):
    ci, ws, agent, p, repo = setup
    rec = run_contract(ci, ws, agent, p)
    gone = copy.deepcopy(rec)
    victim = next(e for e in gone["ir_trace"] if e["kind"] == "task")
    gone["ir_trace"].remove(victim)
    assert any(victim["ref"] in x and "orphan" in x for x in it.trace_check(gone))
    foreign = copy.deepcopy(rec)
    foreign["ir_trace"][0]["objective_id"] = "plan_other"
    assert any("plan_other" in x for x in it.trace_check(foreign))
    stale = copy.deepcopy(rec)
    stale["ir_trace"][-1]["ir_sha16"] = "0" * 16
    assert any("different IR" in x for x in it.trace_check(stale))
    ghost = copy.deepcopy(rec)
    ghost["ir_trace"][-1]["outcome_ids"] = ["o99"]
    assert any("o99" in x for x in it.trace_check(ghost))


def test_relinking_after_a_resume_adds_nothing_twice(setup):
    ci, ws, agent, p, repo = setup
    rec = run_contract(ci, ws, agent, p)
    n = len(rec["ir_trace"])
    it.link_execution(rec)
    it.link_execution(rec)
    assert len(rec["ir_trace"]) == n


def test_a_legacy_record_with_no_ir_still_runs_and_still_traces(setup):
    ci, ws, agent, p, repo = setup
    rec = run_contract(ci, ws, agent, p, with_ir=False)
    assert "ir" not in rec and rec["ir_trace"] and all(e["ir_sha16"] == "" for e in rec["ir_trace"])
    assert it.trace_check(rec) == [] and rec["status"] in ("done", "incomplete", "waiting", "awaiting_you")


def test_step_mode_links_each_task_to_its_step_and_what_it_serves(setup):
    ci, ws, agent, p, repo = setup
    agent.set_adapter("mock", None, MockAgentAdapter(script=[
        {"text": "Reading.", "tool_uses": [{"id": "t1", "name": "read_file", "input": {"path": "calc.py"}}]},
        {"text": "add() returns a + b; verified by reading it."},
    ]))
    rec = approved_plan(ci, [{"id": "s1", "action": "read calc.py", "kind": "read", "depends_on": [], "serves": ["o1"]}],
                        p.id, outcomes=[{"id": "o1", "text": "understood", "kind": "deliverable"}])
    assert rec.get("execution_mode") != "contract"
    px.execute(ci, "u", rec["id"], p.id, {"mock"}, provider="mock", agent=agent)
    got = ic.get(ci, "u", rec["id"])
    tasks = [e for e in got["ir_trace"] if e["kind"] == "task"]
    assert tasks and all(e["step_id"] == "s1" and e["outcome_ids"] == ["o1"] and e["objective_id"] == rec["id"] for e in tasks)
    assert it.trace_check(got) == []


def test_a_persons_own_mark_on_an_external_outcome_is_a_trace_entry(setup):
    ci, ws, agent, p, repo = setup
    rec = approved_plan(ci, [{"id": "s1", "action": "post it", "kind": "external", "depends_on": [], "serves": ["o1"]}],
                        p.id, outcomes=[{"id": "o1", "text": "post it", "kind": "external_action"}])
    px.execute(ci, "u", rec["id"], p.id, {"mock"}, provider="mock", agent=agent, done=["o1"])
    got = ic.get(ci, "u", rec["id"])
    assert [(e["kind"], e["ref"]) for e in got["ir_trace"] if e["kind"] == "person_mark"] == [("person_mark", "o1")]


@pytest.mark.parametrize("bad", [None, {}])
def test_linking_a_record_with_no_execution_state_is_harmless(bad):
    rec = {"id": "plan_x", "spec": {"steps": [], "outcomes": []}, "contract_state": bad, "steps_state": bad,
           "execution_mode": "contract"}
    assert it.link_execution(rec)["ir_trace"] == [] and it.trace_check(rec) == []


# ------------------------------------------------------------------ review fixes (agent 14)
def test_a_trace_failure_never_costs_the_run_its_result(setup, monkeypatch):
    """A malformed steps_state the executor tolerated must not make the trace hook lose the final save."""
    ci, ws, agent, p, repo = setup
    agent.set_adapter("mock", None, MockAgentAdapter(script=[
        {"text": "Reading.", "tool_uses": [{"id": "t1", "name": "read_file", "input": {"path": "calc.py"}}]},
        {"text": "add() returns a+b; verified by reading."}]))
    rec = approved_plan(ci, [{"id": "s1", "action": "read calc.py", "kind": "read", "depends_on": [], "serves": ["o1"]}],
                        p.id, outcomes=[{"id": "o1", "text": "understood", "kind": "deliverable"}])
    rec["steps_state"] = {"legacy_gone_step": None}
    ic._save(ci, "u", rec)
    r = px.execute(ci, "u", rec["id"], p.id, {"mock"}, provider="mock", agent=agent)
    assert r["outcome"] == "done" and ic.get(ci, "u", rec["id"])["status"] == "done"
    # and when the hook itself blows up, the run is still saved and the failure is flagged on the record
    monkeypatch.setattr(it, "link_execution", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    rec2 = approved_plan(ci, [{"id": "s1", "action": "read calc.py", "kind": "read", "depends_on": []}], p.id)
    agent.set_adapter("mock", None, MockAgentAdapter(script=[
        {"text": "Reading.", "tool_uses": [{"id": "t3", "name": "read_file", "input": {"path": "calc.py"}}]},
        {"text": "add() returns a+b; verified by reading."}]))
    r2 = px.execute(ci, "u", rec2["id"], p.id, {"mock"}, provider="mock", agent=agent)
    got = ic.get(ci, "u", rec2["id"])
    assert r2["outcome"] == "done" and got["status"] == "done" and "RuntimeError" in got["ir_trace_error"]


def test_trace_check_and_link_tolerate_malformed_state():
    for bad in ({"steps_state": {"z": None}}, {"steps_state": {"z": "x"}}, {"outcomes_state": {"o1": "yours_done"}},
                {"contract_state": {"tasks": 5}, "execution_mode": "contract"}):
        rec = {"id": "p", "spec": {"steps": [], "outcomes": []}, **bad}
        it.link_execution_safe(rec)
        it.trace_check(rec)


class _Crash(MockAgentAdapter):
    def agent_step(self, *a, **k):
        if self._n_calls >= 1:
            raise OSError("simulated crash mid-run")
        self._n_calls += 1
        return super().agent_step(*a, **k)


def test_a_task_made_before_a_crash_is_listed_as_an_orphan(setup):
    ci, ws, agent, p, repo = setup
    rec = approved_plan(ci, [{"id": "s1", "action": "read calc.py", "kind": "read", "depends_on": [], "serves": ["o1"]}],
                        p.id, outcomes=[{"id": "o1", "text": "understood", "kind": "deliverable"}],
                        request="read calc.py")
    rec["execution_mode"] = "contract"
    iir.attach(ci, "u", rec, {"root": "/x", "can_run_tests": True, "can_write": True})
    ic._save(ci, "u", rec)
    ad = _Crash(script=[{"text": "Reading.", "tool_uses": [{"id": "t1", "name": "read_file", "input": {"path": "calc.py"}}]}])
    ad._n_calls = 0
    agent.set_adapter("mock", None, ad)
    with pytest.raises(OSError):
        px.execute(ci, "u", rec["id"], p.id, {"mock"}, provider="mock", agent=agent)
    got = ic.get(ci, "u", rec["id"])
    made = [t.id for t in agent.queue.list("u", p.id)]
    assert made and got["contract_state"]["status"] == "in_progress" and not got.get("ir_trace")
    problems = it.trace_check_plan(ci, "u", rec["id"])
    assert all(any(t in x and "orphan task" in x for x in problems) for t in made), problems
    assert it.trace_check(got) == []          # without the task records, the pure check cannot know
