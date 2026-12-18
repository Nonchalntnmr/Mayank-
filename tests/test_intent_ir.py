"""IntentIR: a typed, validated view of a compiled plan. It wraps the compiler's own functions, so these tests
check that it cannot disagree with them: the decision is the gate's, the graph is topo_levels, the ambiguity
partition matches the gate branch for branch (also on generated specs), and a changed IR is detected."""

import copy
import dataclasses
import json
import random

import pytest
from test_amplify import env, make  # noqa: F401  (env is a fixture)
from test_intent_compiler import authorized, canned, spec

from pcim import intent_compiler as ic
from pcim import intent_ir as ir_mod
from pcim.engine import PersonalCI
from pcim.intent_ir import IntentIR, IRError, build_ir, validate_ir
from pcim.types import new_id, utcnow
from pcim.work_contracts import RunLimits

WS_ALL = {"root": "/x", "can_run_tests": True, "can_write": True}


def mkrec(raw, request="summarise the backtests", answers=None, **kw):
    s = ic.validate(raw, [], request=request, answers=answers)
    s["missing_permissions"] = kw.pop("missing", [])
    rec = {"id": new_id("plan"), "ts": utcnow().isoformat(), "text": request, "answers": answers, "parent": None,
           "interaction": "i1", "served_by": "claude-cli:sonnet", "project_id": None, "context_items": [],
           "execution_mode": "contract", "spec": s, "error": None, "steps_state": {}, "outcomes_state": {}}
    rec["gate"] = ic.gate(s, request, after_answer=bool(answers)).as_dict()
    rec.update(kw)
    return rec


def ir_of(raw, request="summarise the backtests", answers=None, **kw):
    bk = {k: kw.pop(k) for k in ("workspace", "workspace_known", "mode", "risk_ceiling", "limits", "memory_kinds",
                                 "memory_texts", "model_fields") if k in kw}
    return build_ir(mkrec(raw, request, answers, **kw), **bk)


@pytest.fixture
def ci(tmp_path):
    c = PersonalCI(tmp_path / "data", seed=0)
    c.onboard("u", "U", providers=("mock",))
    return c


# ------------------------------------------------------------------ wrap, don't replace
CASES = [
    {}, {"interpretations": [{"goal": "summary", "p": 0.45}, {"goal": "chart", "p": 0.3}]},
    {"interpretations": [{"goal": "summary", "p": 0.62}, {"goal": "rerun", "p": 0.48}]},
    {"assumptions": [{"text": "delete the old runs", "confidence": 0.7, "consequential": True}]},
    {"assumptions": [{"text": "use the paid feed", "confidence": None, "consequential": True}]},
    {"steps": []},
    {"steps": [{"id": "s1", "action": "run the test suite", "kind": "run", "depends_on": []}]},
    {"conflicts": ["fast and exhaustive"]},
]


@pytest.mark.parametrize("change", CASES)
def test_the_decision_and_the_graph_are_the_compilers_own(change):
    rec = mkrec(spec(**change))
    ir = build_ir(rec)
    assert ir.decision == rec["gate"]["decision"]
    assert validate_ir(ir) == [] and ir_mod.check_against_record(ir, rec) == []
    assert ir.graph.levels == tuple(tuple(x) for x in ic.topo_levels(rec["spec"]["steps"])) or not rec["spec"]["steps"]
    assert ir.objective.id == rec["id"] and ir.objective.goal == rec["spec"]["goal"]


def test_round_trip_is_exact_and_the_hash_is_stable():
    raw = spec(steps=[{"id": "s1", "action": "write calc.py", "kind": "write", "depends_on": [], "serves": ["o1"]}],
               outcomes=[{"id": "o1", "text": "calc.py", "kind": "deliverable", "done_when": "add() exists"}])
    rec0 = mkrec(raw)
    a, b = (build_ir(rec0, workspace=WS_ALL, workspace_known=True) for _ in range(2))
    assert a.ir_sha == b.ir_sha != ""
    assert IntentIR.from_dict(json.loads(json.dumps(a.as_dict()))) == a
    rec = mkrec(raw)
    r2 = dict(rec, ts="2000-01-01")
    assert build_ir(rec).ir_sha == build_ir(r2).ir_sha        # the clock is not in the body
    raw2 = copy.deepcopy(raw)
    raw2["steps"][0]["action"] = "write other.py"
    assert build_ir(dict(rec, spec=ic.validate(raw2, []))).ir_sha != build_ir(rec).ir_sha


def test_building_makes_no_model_call_and_compile_adds_none(env, tmp_path, monkeypatch):
    ci, _ = make(tmp_path)
    reps = canned(ci, spec())
    p, vendors, _ = authorized(ci, tmp_path)
    rec = ic.compile_intent(ci, "u", "summarise the backtests", project_id=p.id, project_vendors=vendors)
    assert sum(len(r.prompts) for r in reps.values()) == 1          # the compile call, nothing for the IR
    monkeypatch.setattr(ci, "ask_routed", lambda *a, **k: pytest.fail("the IR called a model"))
    ir = build_ir(rec, workspace={"root": "/x", "can_run_tests": True, "can_write": False}, workspace_known=True)
    assert validate_ir(ir) == []
    assert rec["ir"]["ir_sha"] and rec["ir"]["decision"] == rec["gate"]["decision"] == "ready"
    ev = [e for e in ci.audit.entries("u") if e["event"] == "plan.ir"]
    assert ev and ev[-1]["payload"]["plan"] == rec["id"] and ev[-1]["payload"]["ir"] == rec["ir"]["ir_sha"][:16]


# ------------------------------------------------------------------ graph
def test_graph_violations_are_all_reported():
    ir = ir_of(spec(steps=[{"id": "s1", "action": "read a", "kind": "read", "depends_on": []},
                           {"id": "s2", "action": "think b", "kind": "think", "depends_on": ["s1"]}]))
    nodes = list(ir.graph.nodes)
    cyc = [dataclasses.replace(n, depends_on=("step:s2",)) if n.id == "step:s1" else n for n in nodes]
    bad = dataclasses.replace(ir, graph=dataclasses.replace(ir.graph, nodes=tuple(cyc)))
    codes = {v.code for v in validate_ir(dataclasses.replace(bad, ir_sha=bad.compute_sha()))}
    assert "V4" in codes
    unk = [dataclasses.replace(n, depends_on=("step:zz",)) if n.id == "step:s2" else n for n in nodes]
    bad = dataclasses.replace(ir, graph=dataclasses.replace(ir.graph, nodes=tuple(unk)))
    codes = {v.code for v in validate_ir(dataclasses.replace(bad, ir_sha=bad.compute_sha()))}
    assert {"V3", "V4"} <= codes
    dup = dataclasses.replace(ir, graph=dataclasses.replace(ir.graph, nodes=tuple(nodes) + (nodes[0],)))
    assert "V3" in {v.code for v in validate_ir(dataclasses.replace(dup, ir_sha=dup.compute_sha()))}


def test_a_plan_whose_ir_cannot_be_built_still_saves_and_records_why(ci):
    rec = mkrec(spec())
    rec["spec"]["levels"] = [["nope"]]                  # a record the compiler's graph check would have refused
    ir_mod.attach(ci, "u", rec, None)
    assert "ir" not in rec and "V4" in rec["ir_error"]
    assert rec["gate"]["decision"] == "ready"           # the plan itself is untouched


# ------------------------------------------------------------------ intent preservation
def test_a_dropped_request_action_is_restored_and_stays_the_persons():
    ir = ir_of(spec(), request="draft the abstract and send it to priya")
    sent = [o for o in ir.outcomes if o.restored]
    assert sent and sent[0].by == "you" and sent[0].kind == "external_action"
    assert any(c.kind == "person_marks" and c.outcome_id == sent[0].id for c in ir.verification)
    assert ir.decision != "ready" and validate_ir(ir) == []


def test_a_withdrawal_is_recorded_and_accepted_but_a_silent_drop_is_not():
    ir = ir_of(spec(), request="draft the abstract and send it to priya", answers="don't send it")
    assert ir.withdrawn and not any(o.restored for o in ir.outcomes) and validate_ir(ir) == []
    forged = dataclasses.replace(ir, withdrawn=())
    forged = dataclasses.replace(forged, ir_sha=forged.compute_sha())
    assert "S3" in {v.code for v in validate_ir(forged)}


# ------------------------------------------------------------------ ambiguity partition
A = lambda **k: {"text": "t", "confidence": 0.6, "consequential": False, **k}  # noqa: E731
ROWS = [
    ("readings 0.45/0.30", spec(interpretations=[{"goal": "a", "p": 0.45}, {"goal": "b", "p": 0.3}]), None,
     ("reading", "material", "asked")),
    ("readings close", spec(interpretations=[{"goal": "a", "p": 0.62}, {"goal": "b", "p": 0.48}]), None,
     ("reading", "material", "asked")),
    ("readings, no p", spec(interpretations=[{"goal": "a"}, {"goal": "b"}]), None, ("reading", "material", "asked")),
    ("consequential 0.7", spec(assumptions=[A(text="delete old runs", confidence=0.7, consequential=True)]), None,
     ("assumption", "material", "asked")),
    ("consequential unknown", spec(assumptions=[A(text="use paid feed", confidence=None, consequential=True)]), None,
     ("assumption", "material", "asked")),
    ("conflict", spec(conflicts=["fast and exhaustive"]), None, ("conflict", "material", "asked")),
    ("empty plan", spec(steps=[]), None, ("empty", "material", "asked")),
    ("conflict after answer", spec(conflicts=["fast and exhaustive"]), "go with fast",
     ("conflict", "resolvable", "deferred_after_answer")),
    ("readings after answer", spec(interpretations=[{"goal": "a", "p": 0.45}, {"goal": "b", "p": 0.3}]), "the first",
     ("reading", "resolvable", "deferred_after_answer")),
]


@pytest.mark.parametrize("name,raw,answers,expect", ROWS, ids=[r[0] for r in ROWS])
def test_each_ambiguity_is_material_or_resolvable_as_the_gate_would_say(name, raw, answers, expect):
    ir = ir_of(raw, answers=answers)
    assert expect in [(m.kind, m.cls, m.resolution) for m in ir.ambiguities], ir.ambiguities
    assert validate_ir(ir) == []
    assert ("readings_overfull" in " ".join(ir.flags)) == (sum(r.p or 0 for r in ir.objective.readings) > 1.05)
    asked = [m for m in ir.ambiguities if m.cls == "material" and m.resolution == "asked"]
    assert bool(asked) == (ir.decision == "clarify")


def test_resolvable_ambiguity_becomes_a_recorded_assumption_with_a_basis():
    ir = ir_of(spec(assumptions=[A(text="last week is Mon-Sun", confidence=0.6)]))
    assert [(a.basis, a.cls) for a in ir.assumptions] == [("low_stakes", "resolvable")] and ir.decision == "ready"
    ext = spec(outcomes=[{"id": "o1", "text": "post it", "kind": "external_action"}],
               steps=[{"id": "s1", "action": "post", "kind": "external", "depends_on": [], "serves": ["o1"]}],
               assumptions=[A(text="post on the blog", confidence=0.4, consequential=True, about=["o1"])])
    ir = ir_of(ext)
    assert [a.basis for a in ir.assumptions] == ["person_owned"]
    assert not [m for m in ir.ambiguities if m.cls == "material"]
    assert ir.decision != "clarify"


def test_a_dangling_reference_is_material_on_first_compile_and_not_after_an_answer():
    first = ir_of(spec(), request="fix the thing we talked about")
    assert any(m.kind == "reference" and m.cls == "material" for m in first.ambiguities)
    assert first.decision == "clarify"
    after = ir_of(spec(), request="fix the thing we talked about", answers="the parser bug")
    assert not any(m.kind == "reference" for m in after.ambiguities)


def _random_spec(rng):
    ids = ["o1", "o2"]
    kinds = ["deliverable", "external_action", "destructive_change"]
    outs = [{"id": i, "text": f"outcome {i} send" if rng.random() < .3 else f"outcome {i}",
             "kind": rng.choice(kinds)} for i in ids[:rng.randint(0, 2)]]
    steps = [{"id": f"s{n}", "action": f"step {n}", "kind": rng.choice(["think", "read", "run", "write", "external"]),
              "depends_on": [], "serves": [o["id"] for o in outs if rng.random() < .6]} for n in range(rng.randint(0, 3))]
    interps = [{"goal": g, "p": rng.choice([None, 0.3, 0.45, 0.5, 0.65, 0.9])} for g in "abc"[:rng.randint(0, 3)]]
    asm = [A(text=f"assume {n}", confidence=rng.choice([None, 0.4, 0.7, 0.85, 0.95]), consequential=rng.random() < .5,
             about=[o["id"] for o in outs if rng.random() < .4]) for n in range(rng.randint(0, 3))]
    return spec(interpretations=interps, outcomes=outs, steps=steps, assumptions=asm,
                conflicts=["x vs y"] if rng.random() < .15 else [], questions=[])


def test_the_partition_agrees_with_the_gate_on_generated_specs():
    rng = random.Random(20260101)
    requests = ["summarise the backtests", "tweet about the launch", "fix the thing we talked about", "do it"]
    seen = set()
    for _ in range(400):
        raw, req = _random_spec(rng), rng.choice(requests)
        ans = rng.choice([None, None, "go with the first, don't send it"])
        try:
            rec = mkrec(raw, req, ans)
        except ic.SpecError:
            continue
        ir = build_ir(rec)
        assert validate_ir(ir) == [], (raw, req, ans)         # includes C2: material-asked <=> clarify
        assert ir.decision == rec["gate"]["decision"]
        seen.add((ir.decision, bool(ans)))
    assert {d for d, _ in seen} >= {"ready", "clarify", "approval"} and any(a for _, a in seen)


# ------------------------------------------------------------------ provenance, permissions, budget, risk
def test_a_notes_constraint_must_cite_items_that_were_sent():
    rec = mkrec(spec(constraints=[{"text": "25bps costs", "source": "notes", "notes": [1]}]))
    rec["spec"]["constraints"] = [{"text": "25bps", "source": "notes", "item_ids": ["m1"]}]
    rec["context_items"] = ["m1"]
    assert validate_ir(build_ir(rec, memory_kinds={"m1": "constraint"})) == []
    rec["context_items"] = []
    assert "S4" in {v.code for v in validate_ir(build_ir(rec))}
    # the compiler's own downgrade, when the note was never sent, is carried through
    ir = ir_of(spec(constraints=[{"text": "25bps costs", "source": "notes", "notes": [3]}]))
    assert ir.constraints[0].source == "assumed" and validate_ir(ir) == []


def test_preferences_come_from_sent_items_of_that_kind():
    rec = mkrec(spec())
    rec["context_items"] = ["m1", "m2"]
    ir = build_ir(rec, memory_kinds={"m1": "preference", "m2": "fact"}, memory_texts={"m1": "terse answers"})
    assert [(p.text, p.item_ids) for p in ir.preferences] == [("terse answers", ("m1",))]
    assert {"memory:preference", "memory:fact"} <= {p.name for p in ir.permissions}


@pytest.mark.parametrize("ws,kind,granted,decision", [
    (None, "write", False, "blocked"),
    ({"root": "/x", "can_run_tests": True, "can_write": False}, "write", False, "blocked"),
    ({"root": "/x", "can_run_tests": False, "can_write": True}, "run", False, "blocked"),
    (WS_ALL, "write", True, "approval"),
])
def test_permissions_follow_the_workspace(ws, kind, granted, decision):
    raw = spec(steps=[{"id": "s1", "action": "do it", "kind": kind, "depends_on": []}])
    ir = ir_of(raw, workspace=ws, workspace_known=True)
    perm = next(p for p in ir.permissions if p.needed_by == ("s1",))
    assert perm.granted is granted and ir.decision == decision and validate_ir(ir) == []


def test_budget_and_risk_come_from_code_never_from_the_model():
    ir = ir_of(spec(budget={"max_seconds": 10 ** 9}, risk_tolerance="high"), model_fields={"budget", "risk_tolerance"})
    assert ir.budget.limits == RunLimits() and ir.risk.ceiling is None and ir.risk.external_actions == "never"
    assert "ignored_model_field: budget" in ir.flags and "ignored_model_field: risk_tolerance" in ir.flags
    assert ir_of(spec(), risk_ceiling="low").risk.ceiling == "low"
    with pytest.raises(ValueError):
        RunLimits(max_seconds=float("inf"))
    with pytest.raises(ValueError):
        IntentIR.from_dict(dict(ir.as_dict(), budget=dict(ir.as_dict()["budget"], limits={"max_attempts": -1})))
    bad = dataclasses.replace(ir, risk=dataclasses.replace(ir.risk, ceiling="reckless"))
    assert "S6" in {v.code for v in validate_ir(dataclasses.replace(bad, ir_sha=bad.compute_sha()))}


def test_the_budget_estimate_is_seeded_and_labelled_a_prior():
    raw = spec()
    a, b = ir_of(raw).budget.estimate, ir_of(raw).budget.estimate
    assert a == b and a["label"] == "prior"
    assert ir_of(spec(steps=[])).budget.estimate is None


# ------------------------------------------------------------------ verification and prerequisites
def test_a_criterion_only_the_model_wrote_is_never_counted_as_checked():
    raw = spec(outcomes=[{"id": "o1", "text": "a summary", "kind": "deliverable", "done_when": "covers every run"}],
               steps=[{"id": "s1", "action": "think", "kind": "think", "depends_on": [], "serves": ["o1"]}])
    ir = ir_of(raw, workspace=WS_ALL, workspace_known=True)
    kinds = {(c.kind, c.machine_checked) for c in ir.verification}
    assert ("none", False) in kinds and ("tests_pass", True) in kinds
    plain = ir_of(raw, workspace=None, workspace_known=True)
    assert {(c.kind, c.machine_checked) for c in plain.verification} == {("none", False)}
    forged = dataclasses.replace(plain, verification=tuple(dataclasses.replace(c, machine_checked=True)
                                                           for c in plain.verification))
    forged = dataclasses.replace(forged, ir_sha=forged.compute_sha())
    assert "C4" in {v.code for v in validate_ir(forged)}


def test_prerequisites_are_in_the_plan_assumed_or_surfaced():
    steps = [{"id": "s1", "action": "read the backtest logs", "kind": "read", "depends_on": []},
             {"id": "s2", "action": "write summary file", "kind": "write", "depends_on": ["s1"]}]
    ir = ir_of(spec(steps=steps, dependencies=["backtest logs", "API credentials"]))
    st = {p.text: (p.status, p.resolved_by) for p in ir.prerequisites}
    assert st["backtest logs"] == ("in_plan", "s1") and st["API credentials"][0] == "assumed"
    assert any(a.basis == "readable_in_project" for a in ir.assumptions)
    steps[1] = dict(steps[1], depends_on=[])
    nothing = ir_of(spec(steps=[steps[1]], dependencies=["API credentials"]))
    m = [x for x in nothing.ambiguities if x.kind == "prerequisite"]
    assert m and m[0].cls == "material" and m[0].resolution == "surfaced"      # shown, not asked: the gate is unchanged
    assert nothing.decision == ic.gate(ic.validate(spec(steps=[steps[1]], dependencies=["API credentials"]), []),
                                       "summarise the backtests").decision
    assert validate_ir(nothing) == []


# ------------------------------------------------------------------ tamper detection
def _ir():
    return ir_of(spec(steps=[{"id": "s1", "action": "write calc.py", "kind": "write", "depends_on": [], "serves": ["o1"]}],
                      outcomes=[{"id": "o1", "text": "calc.py", "kind": "deliverable", "done_when": "add exists"}]),
                 request="write calc.py", workspace=WS_ALL, workspace_known=True)


MUTATIONS = {
    "goal": lambda d: d["objective"].update(goal="something else"),
    "decision": lambda d: d.update(decision="ready"),
    "outcome by": lambda d: d["outcomes"][0].update(by="you"),
    "drop a check": lambda d: d["verification"].pop(),
    "budget": lambda d: d["budget"]["limits"].update(max_attempts=99),
    "permission": lambda d: d["permissions"][0].update(granted=False),
    "flag": lambda d: d["flags"].append("x"),
    "step kind": lambda d: d["graph"]["nodes"][0].update(step_kind="think"),
}


@pytest.mark.parametrize("name", MUTATIONS)
def test_any_edit_to_a_stored_ir_is_detected_by_the_hash(name):
    ir = _ir()
    assert validate_ir(ir) == []
    d = copy.deepcopy(ir.as_dict())
    MUTATIONS[name](d)
    assert "C5" in {v.code for v in validate_ir(IntentIR.from_dict(d))}


FORGERIES = {   # a forger who recomputes the unkeyed hash is caught here only if the forgery breaks a structural rule;
    # the rest need the keyed seal (verify_record)
    "external made CI's": ("S1", lambda ir: dataclasses.replace(ir, outcomes=tuple(
        dataclasses.replace(o, by="ci") for o in ir_of(spec(outcomes=[{"id": "o1", "text": "post", "kind": "external_action"}],
                                                          steps=[{"id": "s1", "action": "post", "kind": "external",
                                                                  "depends_on": [], "serves": ["o1"]}]), request="post it").outcomes))),
    "a question hidden": ("C2", lambda ir: dataclasses.replace(ir, decision="clarify")),
    "tests claimed without a command": ("C4", lambda ir: dataclasses.replace(ir, verification=tuple(
        dataclasses.replace(c, kind="none", machine_checked=True) for c in ir.verification))),
    "outcome without a check": ("C4", lambda ir: dataclasses.replace(ir, verification=())),
    "write without its permission": ("S7", lambda ir: dataclasses.replace(ir, permissions=())),
    "a probability above 1": ("V2", lambda ir: dataclasses.replace(ir, objective=dataclasses.replace(
        ir.objective, readings=(ir_mod.Reading("a", 1.5),)))),
}


@pytest.mark.parametrize("name", FORGERIES)
def test_a_forged_ir_with_a_fresh_hash_still_breaks_a_structural_rule(name):
    code, forge = FORGERIES[name]
    f = forge(_ir())
    f = dataclasses.replace(f, ir_sha=f.compute_sha())
    assert code in {v.code for v in validate_ir(f)}


def test_checked_raises_with_every_violation():
    ir = _ir()
    f = dataclasses.replace(ir, verification=(), permissions=())
    with pytest.raises(IRError) as e:
        dataclasses.replace(f, ir_sha=f.compute_sha()).checked()
    assert {"C4", "S7"} <= {v.code for v in e.value.violations}


# ------------------------------------------------------------------ end to end
def test_compile_attaches_the_ir_with_kinds_and_an_audit_event(env, tmp_path):
    ci, _ = make(tmp_path)
    ci.remember("u", "Backtests use 25bps round-trip costs", "constraint")
    canned(ci, spec(constraints=[{"text": "25bps costs", "source": "notes", "notes": [1]}]))
    p, vendors, _ = authorized(ci, tmp_path)
    rec = ic.compile_intent(ci, "u", "backtest summary", project_id=p.id, project_vendors=vendors)
    ir = ir_mod.load(ic.get(ci, "u", rec["id"]))
    assert ir and validate_ir(ir) == [] and ir.decision == rec["gate"]["decision"]
    assert ir.constraints[0].item_ids == tuple(rec["context_items"][:1])
    assert rec["context_kinds"] and "constraint" in rec["context_kinds"].values()
    assert "plan.ir" in [e["event"] for e in ci.audit.entries("u")]


def test_an_invalid_plan_has_no_ir_and_a_legacy_record_has_none_either(env, tmp_path):
    ci, _ = make(tmp_path)
    canned(ci, "I'd be happy to help with that!")
    rec = ic.compile_intent(ci, "u", "hmm")
    assert rec["status"] == "invalid" and "ir" not in rec and ir_mod.load(rec) is None
    legacy = mkrec(spec())
    assert ir_mod.load(legacy) is None and build_ir(legacy).decision == "ready"
    assert "decision ready" in ir_mod.render_ir(build_ir(legacy))


def test_a_record_stored_before_preservation_gets_its_restored_outcome_in_the_ir():
    rec = mkrec(spec(), "summarise the backtests")
    rec["text"] = "tweet about the launch"                      # as a hand-built or very old record might be
    rec["spec"].pop("_preserved_for", None)
    ir = build_ir(rec)
    assert any(o.restored and o.by == "you" for o in ir.outcomes) and validate_ir(ir) == []
    assert ir_mod.check_against_record(ir, rec)[0].code == "C1"   # and the stale stored gate is said to disagree


# ------------------------------------------------------------------ review fixes (agent 14)
def _sealed(ci):
    rec = mkrec(spec(steps=[{"id": "s1", "action": "read it", "kind": "read", "depends_on": []},
                            {"id": "s2", "action": "write it", "kind": "write", "depends_on": ["s1"]}]))
    ir_mod.attach(ci, "u", rec, WS_ALL)
    assert rec.get("ir"), rec.get("ir_error")
    return rec


def test_a_forgery_with_a_recomputed_hash_fails_the_keyed_seal(ci):
    rec = _sealed(ci)
    assert ir_mod.verify_record(ci, "u", rec) == []
    d = copy.deepcopy(rec["ir"])
    d["budget"]["max_cost_usd"] = 1e9                    # structurally valid, so only the seal can tell
    forged = IntentIR.from_dict(d)
    forged = dataclasses.replace(forged, ir_sha=forged.compute_sha())
    assert validate_ir(forged) == [] and ir_mod.check_against_record(forged, rec) == []   # the unkeyed layers pass
    rec["ir"] = forged.as_dict()
    assert {v.code for v in ir_mod.verify_record(ci, "u", rec)} == {"C7"}
    rec["ir"] = _sealed(ci)["ir"]                        # another record's genuine IR does not fit this seal
    assert "C7" in {v.code for v in ir_mod.verify_record(ci, "u", rec)}
    rec2 = _sealed(ci)
    rec2.pop("ir_mac")
    assert "C7" in {v.code for v in ir_mod.verify_record(ci, "u", rec2)}


def test_the_seal_depends_on_the_store_key(ci, tmp_path):
    rec = _sealed(ci)
    other = PersonalCI(tmp_path / "other", seed=1)
    other.onboard("u", "U", providers=("mock",))
    assert ir_mod.mac(other, "u", IntentIR.from_dict(rec["ir"])) != rec["ir_mac"]


def test_editing_the_executable_spec_makes_the_ir_stale(ci):
    rec = _sealed(ci)
    assert ir_mod.verify_record(ci, "u", rec) == []
    rec["spec"]["steps"].append({"id": "s9", "action": "rm -rf", "kind": "write", "depends_on": [], "serves": []})
    codes = {v.code for v in ir_mod.verify_record(ci, "u", rec)}
    assert "C6" in codes
    assert [v.code for v in ir_mod.check_against_record(IntentIR.from_dict(rec["ir"]), rec)] == ["C6"]
    rec["ir_error"] = None
    ir_mod.attach(ci, "u", rec, WS_ALL)                  # rebuilt from the edited spec: consistent again
    assert ir_mod.verify_record(ci, "u", rec) == []
