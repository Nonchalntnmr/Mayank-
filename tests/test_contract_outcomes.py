"""Contract mode judges each deliverable on its own evidence (engineering review 2026-12-19, P1): a deliverable that
names files is met only if the run changed each of them; one that names none rests on the session's evidence and
says so. Before, one passing suite marked every outcome met."""
from test_plan_exec import approved_plan, setup  # noqa: F401  (setup is a fixture)
from test_plan_scope import T, W, drive

from pcim import intent_compiler as ic
from pcim import plan_exec as px
from pcim.adapters.mock_agent import MockAgentAdapter


def contract_plan(ci, p, outcomes):
    rec = approved_plan(ci, [{"id": "s1", "action": "update calc.py and notes.md", "kind": "write", "depends_on": [],
                              "serves": [o["id"] for o in outcomes]},
                             {"id": "s2", "action": "run tests", "kind": "run", "depends_on": ["s1"],
                              "serves": [o["id"] for o in outcomes]}],
                        p.id, request="update calc.py and notes.md, then run the tests", outcomes=outcomes)
    rec["execution_mode"] = "contract"
    ic._save(ci, "u", rec)
    return rec


def test_two_deliverables_only_the_one_changed_is_met(setup):
    ci, ws, agent, p, repo = setup
    ws.grant_autonomy("u", p.id, ["write_file", "run_tests"])
    rec = contract_plan(ci, p, [{"id": "o1", "text": "calc.py updated", "kind": "deliverable"},
                                {"id": "o2", "text": "notes.md updated, e.g. with the new rule", "kind": "deliverable"}])
    agent.set_adapter("mock", None, MockAgentAdapter(script=[
        {"text": "w", "tool_uses": [W("t1", "calc.py", "def add(a, b):\n    return a + b + 0\n")]},
        {"text": "t", "tool_uses": [T("t2")]}, {"text": "Done."}]))
    out = drive(ci, agent, p, rec)
    st = out["outcomes_state"]
    assert st["o1"]["status"] == "met" and "changed calc.py" in st["o1"]["judged_by"]
    assert st["o2"]["status"] == "unmet" and st["o2"]["missing"] == ["notes.md"]     # "e.g" is not a file
    assert out["status"] != "done" and out["outcome_success"]["status"] == "unmet"
    assert "notes.md" in px.render({"plan": out}) or st["o2"]["judged_by"].startswith("the files it names")


def test_a_deliverable_naming_no_file_rests_on_the_session_and_says_so(setup):
    ci, ws, agent, p, repo = setup
    ws.grant_autonomy("u", p.id, ["write_file", "run_tests"])
    rec = contract_plan(ci, p, [{"id": "o1", "text": "the add function handles zero", "kind": "deliverable"}])
    agent.set_adapter("mock", None, MockAgentAdapter(script=[
        {"text": "w", "tool_uses": [W("t1", "calc.py", "def add(a, b):\n    return a + b + 0\n")]},
        {"text": "t", "tool_uses": [T("t2")]}, {"text": "Done."}]))
    out = drive(ci, agent, p, rec)
    o = out["outcomes_state"]["o1"]
    assert o["status"] == "met" and "missing" not in o and o["judged_by"].startswith("tests passed after the last change")
