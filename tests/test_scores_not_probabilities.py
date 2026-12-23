"""Backlog item 6 (docs/ENGINEERING_LEDGER.md): heuristic scores must not read as probabilities.

Two such scores reach a person. One is the keyword score behind a route's task type: intent.classify_task, a softmax
of keyword counts. The other is the model's own p for each reading of a request, which the intent gate compares with
its thresholds. Neither has been calibrated. Calibrating the second would need labelled data saying which reading
people meant, and the held-out sets record only whether a plan should be ready or ask. So the person sees each named
for what it is: a keyword score, the model's own rating. The thresholds and every decision stay as they were.
"""

import ast
from pathlib import Path

import pytest
from test_amplify import env  # noqa: F401  (a fixture)
from test_intent_compiler import spec

from pcim import intent_compiler as ic
from pcim import intent_ir, routing

SRC = Path(__file__).resolve().parents[1] / "src" / "pcim"
LOW = [{"goal": "summary", "p": 0.45}, {"goal": "chart", "p": 0.3}]
CLOSE = [{"goal": "summary", "p": 0.62}, {"goal": "rerun", "p": 0.48}]
UNRATED = [{"goal": "summary", "p": None}, {"goal": "chart", "p": None}]


def _gate(interps):
    return ic.gate(ic.validate(spec(interpretations=interps), []))


def _ir_reading(interps):
    amb, _ = intent_ir.partition(ic.validate(spec(interpretations=interps), []), None, False)
    return [a.why for a in amb if a.kind == "reading"]


@pytest.mark.parametrize("interps,words", [
    (LOW, "the model rates the most likely reading 0.45, under 0.6 (its own rating, not a measured probability)"),
    (CLOSE, "two readings are close: the model rates them 0.62 and 0.48 (its own ratings, not measured probabilities)"),
    (UNRATED, "several readings of the request, none rated by the model"),
])
def test_both_gates_name_the_reading_score_as_the_models_own_rating(interps, words):
    g = _gate(interps)
    assert g.decision == "clarify", "only the wording changed: the same readings still ask"
    assert words in g.reasons
    assert _ir_reading(interps) == [words], "the IR gate says the same as the plan gate"
    assert not any("p=" in r for r in g.reasons)


def test_the_thresholds_are_unchanged():
    assert (ic.GOAL_MIN_P, ic.GOAL_MIN_MARGIN, ic.ASSUMPTION_MIN_CONF) == (0.6, 0.2, 0.8)
    assert _gate([{"goal": "summary", "p": 0.9}]).decision == "ready"
    assert _gate([{"goal": "summary", "p": 0.61}, {"goal": "rerun", "p": 0.2}]).decision == "ready"


def test_the_plan_view_calls_the_readings_ratings_not_probabilities():
    s = ic.validate(spec(interpretations=LOW), [])
    text = ic.render({"id": "plan_x", "spec": s, "gate": ic.gate(s).as_dict(), "status": "needs_answers"})
    line = next(ln for ln in text.splitlines() if ln.startswith("Readings"))
    assert line == "Readings, as the model rates them (not measured probabilities): summary (0.45); chart (0.3)"
    s = ic.validate(spec(interpretations=UNRATED), [])
    text = ic.render({"id": "plan_y", "spec": s, "gate": ic.gate(s).as_dict(), "status": "needs_answers"})
    assert "summary (not rated); chart (not rated)" in text


def test_a_routes_explanation_calls_the_task_type_weight_a_keyword_score(env):  # noqa: F811
    r = routing.plan("Write unit tests for a function that validates email addresses.", allowed_vendors={"anthropic"})
    needs = next(ln for ln in r.explain() if ln.strip().startswith("Needs:"))
    assert f"{r.requirement.task_type} task (keyword score {r.requirement.task_type_p})" in needs
    assert "task (p=" not in needs
    # The same line keeps the learned estimate's "p=": that one is a probability, temperature-calibrated on
    # out-of-fold logits with its error recorded (routing_learned, src/pcim/data/routing_model.json).


def test_no_string_in_the_gate_or_routing_shows_a_score_as_p_equals():
    """A guard against the old wording coming back: no string these modules build says "p=" (the keys stay "p")."""
    found = []
    for name in ("intent_compiler.py", "intent_ir.py", "routing.py"):
        for node in ast.walk(ast.parse((SRC / name).read_text(encoding="utf-8"))):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and "p=" in node.value:
                found.append(f"{name}:{node.lineno}: {node.value[:60]!r}")
    assert not found, "say what the score is (the model's rating, a keyword score), not p=:\n  " + "\n  ".join(found)
