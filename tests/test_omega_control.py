"""Control-loop fixes (docs/omega/09_control.md): P1 done-claim, P3 bandit reward, P4 feedback replay, P6 agent budget,
P7 idle turns, P8 unpriced cost, P9 empty model answer. Offline: mock agent and scripted models, no model is called."""
import math
import random

import pytest
from test_alter_goals import RUN, W, env, runner, start  # noqa: F401  (env is a fixture)

from pcim.agent import AgentTurn
from pcim.kernel import decide
from pcim.kernel.agents import all_agents, verify
from pcim.kernel.core import Store
from pcim.kernel.runtime import Kernel, RunContext, ScriptedModels


def _stub(r, make):
    n = {"calls": 0}

    def send(uid, pid, text, provider, model, new_session=False, briefed=None):
        n["calls"] += 1
        return make(n["calls"])
    r.agent.send = send
    return n


# ---- P1
def test_p1_a_done_claim_with_no_change_waits_for_the_person_not_done(env):
    ci, ws, p, repo, here = env
    r, _ = runner(ci, here, [{"text": "Fixed it. All tests pass. Done."}])
    g = r.run(start(r).id)
    assert g.status == "waiting_answer" and "no file was changed" in g.payload["reason"]
    assert "a - b" in (repo / "calc.py").read_text()


def test_p1_a_plain_answer_and_an_explicit_reached_are_still_done(env):
    ci, ws, p, repo, here = env
    r, _ = runner(ci, here, [{"text": "The function adds two numbers."}])
    assert r.run(start(r, "what does add() do").id).status == "done"
    r2, _ = runner(ci, here, [{"text": "Nothing to change; it is already right. Done.\nOutcome: reached"}])
    assert r2.run(start(r2).id).status == "done"


# ---- P7
def test_p7_turns_with_no_model_step_stop_as_no_progress_and_checkpoints_are_capped(env):
    ci, ws, p, repo, here = env
    r, _ = runner(ci, here, [W()])
    n = _stub(r, lambda i: AgentTurn("s1", "stopped", "", [], [], 0.0, "max_seconds", {"steps": 0}, []))
    g = r.run(start(r).id, window_s=60)
    assert g.status == "stopped" and "no progress" in g.payload["reason"] and n["calls"] == 5
    assert len(g.payload["checkpoints"]) <= 50


# ---- P8
def test_p8_an_unpriced_step_stops_the_goal_at_half_the_turns(env):
    ci, ws, p, repo, here = env
    r, _ = runner(ci, here, [W()])
    n = _stub(r, lambda i: AgentTurn("s1", "stopped", "", [], [], None, "max_rounds", {"steps": 8}, []))
    g = r.run(start(r, max_cost_usd=0.01).id, window_s=60)
    assert g.status == "stopped" and "cost unknown" in g.payload["reason"] and n["calls"] == 3


# ---- P3
def _simulate(unchecked_is_failure: bool, seed: int = 0, runs: int = 300):
    class Ctx:
        def get(self, k, d=None):
            return d
    ver = verify(Ctx(), {"source": "model", "ok": True, "text": "A fluent answer."})
    assert ver["unchecked"] and not ver["ok"]
    st, rng = Store(None), random.Random(seed)
    cost = {"good_expensive": 0.05, "bad_cheap": 0.005}
    picks = dict.fromkeys(cost, 0)
    for _ in range(runs):
        arms = []
        for k in cost:
            s = st.arm("chat", k)
            arms.append(decide.Arm(k, s["a"], s["b"], math.log(1500), 0.3, s["cost"] or cost[k], True))
        k, _s = decide.choose_arm(arms, rng, decide.Weights())
        picks[k] += 1
        seen = False if unchecked_is_failure else (None if ver["unchecked"] and not ver["failed"] else bool(ver["ok"]))
        st.update_arm("chat", k, seen, 1500.0, cost[k])
    return picks, {k: st.arm("chat", k) for k in cost}


def test_p3_unchecked_answers_leave_the_posterior_alone():
    _, post = _simulate(False)
    assert all(v["a"] == 1.0 and v["b"] == 1.0 and v["n"] > 0 for v in post.values())
    _, old = _simulate(True)
    assert all(v["b"] > 5 for v in old.values())   # the old behaviour, for contrast


def test_p3_checked_outcomes_still_learn_and_old_evidence_fades():
    st = Store(None)
    for _ in range(50):
        st.update_arm("c", "m", True, 10.0, 0.0)
    s = st.arm("c", "m")
    assert s["a"] / (s["a"] + s["b"]) > 0.9
    for _ in range(80):
        st.update_arm("c", "m", False, 10.0, 0.0)
    s = st.arm("c", "m")
    assert s["a"] / (s["a"] + s["b"]) < 0.5


# ---- P4
def test_p4_feedback_on_one_interaction_teaches_the_policy_once(tmp_path):
    from pcim.engine import PersonalCI
    ci = PersonalCI(tmp_path, seed=1, propensity_samples=4)
    ci.onboard("u")
    ci.remember("u", "no meetings on Fridays", "constraint")
    res = ci.ask("u", "plan my week of meetings")
    ci.feedback("u", res.interaction_id, thumbs=1)
    with pytest.raises(ValueError):
        ci.feedback("u", res.interaction_id, thumbs=1)
    assert ci.learner.policy_for("u").n_updates == 1


# ---- P6
def test_p6_an_agents_budget_is_its_own_spend_not_the_runs():
    k = Kernel(Store(None), seed=1, audit=False, models=ScriptedModels({"a": (1.0, 5, 0.0)}, lambda p: "ok"))
    ctx = RunContext(k, "run_x", "hi", allow_models=True, allow_goals=False, authorized=False, files_root=None, here=None, workers=2)
    agent = next(a for a in all_agents().values() if "call_model" in a.spec.permissions and 0 < a.spec.budget.usd <= 0.5)
    ctx.spent = 0.6   # another agent spent it
    text, _meta = ctx.ask(agent, "hi", "a")
    assert text == "ok"
    ctx.spent_by[agent.spec.name] = agent.spec.budget.usd
    text, meta = ctx.ask(agent, "hi again", "a")
    assert text is None and "used its budget" in meta["error"]


# ---- P9
def test_p9_an_empty_model_answer_is_a_failure_that_says_why():
    class Err(ScriptedModels):
        def ask(self, prompt, arm):
            self.calls += 1
            return None, {"model": arm, "error": "transient 503", "cost_usd": 0.0}
    k = Kernel(Store(None), seed=1, audit=False, models=Err({"a": (1.0, 1, 0.0)}, lambda p: ""))
    r = k.run("write a poem about rain", allow_models=True)
    assert r["status"] == "failed" and "transient 503" in r["answer"] and not r["verified"]
