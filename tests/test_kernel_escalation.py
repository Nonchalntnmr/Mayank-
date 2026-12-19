"""Dispute escalation (kernel/escalation.py): test doubles only, no network, no model."""
from __future__ import annotations

import importlib.util
from pathlib import Path

from pcim.kernel import escalation
from pcim.kernel.core import Store
from pcim.kernel.runtime import Kernel, ScriptedModels

REPO = Path(__file__).resolve().parents[1]
Q = "What is the capital of Australia?"
FORCE = {"plan": "model", "arm": "sim:haiku"}


def run(replies, arms=None, policy=None, check=True):
    it = iter(replies)
    arms = arms or {"sim:haiku": (1.0, 1, 0.0), "sim:sonnet": (1.0, 1, 0.0), "sim:opus": (1.0, 1, 0.0)}
    models = ScriptedModels(arms, lambda p: next(it, replies[-1]))
    k = Kernel(Store(None), seed=1, audit=False, models=models)
    k.policy.update(policy or {})
    return k.run(Q, allow_models=True, check=check, force=FORCE), models


def test_dispute_escalates_and_second_wins():
    r, m = run(["Canberra.", "Sydney.", "Sydney."])   # haiku, then opus as the second model, then sonnet as arbiter
    v = r["state"]["verification"]
    assert r["status"] == "corroborated" and not r["verified"] and m.calls == 3
    assert v["escalation"]["sided_with"] == "second" and v["escalation"]["arbiter"] == "sim:sonnet"
    assert r["answer"] == "Sydney."


def test_arbiter_agrees_with_neither_stays_disputed():
    r, m = run(["Canberra.", "Sydney.", "Melbourne."])
    v = r["state"]["verification"]
    assert r["status"] == "disputed" and m.calls == 3
    assert v["second_opinions"][0]["text"] == "Melbourne." and v["escalation"]["sided_with"] is None


def test_agreement_does_not_escalate():
    r, m = run(["Canberra."] * 2)
    assert r["status"] == "corroborated" and m.calls == 2


def test_no_check_no_second_call():
    r, m = run(["Canberra."], check=False)
    assert r["status"] == "answered, unchecked" and m.calls == 1


def test_escalation_cost_cap():
    arms = {k: (1.0, 1, 0.20) for k in ("sim:haiku", "sim:sonnet", "sim:opus")}
    r, m = run(["Canberra.", "Sydney.", "Sydney."], arms=arms, policy={"escalation_usd": 0.25})
    assert r["status"] == "disputed" and m.calls == 2
    assert any("cost cap" in c["how"] for c in r["state"]["verification"]["checks"])


def test_escalation_off():
    r, m = run(["Canberra.", "Sydney.", "Sydney."], policy={"escalation_usd": 0})
    assert r["status"] == "disputed" and m.calls == 2
    r, m = run(["Canberra.", "Sydney.", "Sydney."], policy={"escalate_disputes": False})
    assert r["status"] == "disputed" and m.calls == 2


def test_two_non_answers_do_not_escalate():
    msg = "I can't tell this without running a computation."
    r, m = run([msg, msg + " Truly."])
    v = r["state"]["verification"]
    assert m.calls <= 2 and not (v.get("escalation") or {}).get("used")


def test_arbiter_is_strongest_unused_arm():
    assert escalation.pick_arbiter(["sim:haiku", "sim:sonnet", "sim:opus"], ["sim:haiku", "sim:opus"]) == "sim:sonnet"
    assert escalation.pick_arbiter(["sim:haiku", "sim:sonnet"], ["sim:haiku", "sim:sonnet"]) == "sim:sonnet"
    two = {"sim:haiku": (1.0, 1, 0.0), "sim:sonnet": (1.0, 1, 0.0)}
    r, m = run(["Canberra.", "Sydney.", "Sydney."], arms=two)
    assert m.calls == 3 and r["state"]["verification"]["escalation"]["arbiter"] == "sim:sonnet"   # asked again, independently


def test_arbiter_failure_is_not_fatal():
    class Dead(ScriptedModels):
        def ask(self, prompt, arm):
            if "Work it out yourself" in prompt:
                self.calls += 1
                return None, {"error": "down"}
            return super().ask(prompt, arm)
    it = iter(["Canberra.", "Sydney."])
    m = Dead({"sim:haiku": (1.0, 1, 0.0), "sim:sonnet": (1.0, 1, 0.0), "sim:opus": (1.0, 1, 0.0)}, lambda p: next(it))
    r = Kernel(Store(None), seed=1, audit=False, models=m).run(Q, allow_models=True, check=True, force=FORCE)
    assert r["status"] == "disputed" and any("could not be asked" in c["how"] for c in r["state"]["verification"]["checks"])


def test_call_budget_is_unchanged_for_other_calls():
    from pcim.kernel.agents import Verification
    assert Verification.spec.budget.model_calls == 2   # the extra call goes through a copy, only for the arbiter


def test_replay_of_recorded_disputes():
    spec = importlib.util.spec_from_file_location("escalation_replay", REPO / "experiments/routing/escalation_replay.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    out = mod.replay()
    assert out["disputed"] == 104 and out["resolved"] > 0
    assert out.get("resolved_not_right", 0) == 0          # a regression guard on the comparator, not new evidence
    assert out["resolved"] + out.get("skipped", 0) + out["still_disputed"] == 104
