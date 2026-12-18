"""Beliefs (beliefs.py, /v1/mayank/beliefs*): a stated confidence, updated by evidence through Bayes' rule,
propagated to what rests on it, and scored when it resolves. The arithmetic must reproduce the reference
vectors (tests/fixtures/beliefs_vectors.json, shared with the browser sandbox) to 1e-9; a model's output
never counts until the person accepts it; nothing here calls a model except the offline mock."""
import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from pcim import beliefs, challenge, mayank
from pcim.api import create_app
from pcim.engine import PersonalCI
from pcim.exchange import ClaimLedger
from pcim.governor import Governor
from pcim.tasks import TaskQueue
from pcim.types import new_id, utcnow
from pcim.workspace import Workspace

REPO = Path(__file__).resolve().parents[1]
VECTORS = json.loads((REPO / "tests" / "fixtures" / "beliefs_vectors.json").read_text())


def _challenge(ci, claim, assumptions=("It can be measured",), counter=("A counterexample. With more words.",), p=0.4,
               status="open", objection=""):
    version, log = challenge._log(ci, "ana")
    rec = {"id": new_id("ch"), "ts": utcnow().isoformat(), "interaction": None, "claim": claim, "parsed": True,
           "served_by": "model-x", "status": status, "resolved_at": None, "note": None,
           "challenge": {"claim": claim, "assumptions": [{"text": a, "load_bearing": "high", "evidence_given": "none"}
                                                         for a in assumptions],
                         "counterexamples": list(counter), "strongest_objection": objection,
                         "uncertainty": {"p_claim_holds": p, "drivers": [], "label": "the model's estimate, not a measurement"},
                         "falsification": {"experiment": "test it", "if_true": "", "if_false": "", "cost": ""},
                         "what_would_change_my_mind": "", "verdict": "", "complete": True}}
    challenge._write(ci, "ana", version, log + [rec])
    return rec["id"]


@pytest.fixture
def world(tmp_path):
    """Records that can hold beliefs (hypotheses with assumptions, a claim, test runs), made through ALTER's objects."""
    ci = PersonalCI(tmp_path / "data", seed=0)
    token = ci.onboard("ana", "", ("mock",))["api_token"]
    ci.remember("ana", "Trees shade the street by day", "fact")
    ws = Workspace(ci)
    ledger = ClaimLedger(ws)
    queue = TaskQueue(ws, Governor(ws), claims=ledger)
    root = tmp_path / "proj"
    root.mkdir()
    (root / "check.py").write_text("import pathlib, sys\nsys.exit(1 if pathlib.Path('fail.flag').exists() else 0)\n")
    p = ws.create_project("ana", "Heat study", objective="test canopy cooling", providers=["mock"])
    ws.authorize_workspace("ana", p.id, str(root), run_argv=[sys.executable, "check.py"], allow_write=True)
    passed = queue.approve("ana", queue.propose("ana", p.id, "run_tests", {"reason": "check"}).id)
    (root / "fail.flag").write_text("x")
    failed = queue.approve("ana", queue.propose("ana", p.id, "run_tests", {"reason": "check again"}).id)
    wrote = queue.approve("ana", queue.propose("ana", p.id, "write_file", {"path": "a.md", "content": "x", "reason": "d"}).id)
    claim = ledger.add("ana", p.id, "The loggers are calibrated", evidence_refs=[passed.id])
    h = _challenge(ci, "Canopy cools streets at night", ("Canopy is the cause", "Loggers measure what people feel"),
                   ("Dense canopy traps heat at night. It blocks the sky.", "Wind cooled open blocks faster."),
                   objection="Night and day differ")
    mayank._fields.clear()
    c = TestClient(create_app(PersonalCI(tmp_path / "data", seed=0)))
    return {"ci": ci, "c": c, "h": {"Authorization": "Bearer " + token}, "hyp": h, "a0": f"{h}/a0", "a1": f"{h}/a1",
            "claim": claim["id"], "pid": p.id, "passed": passed.id, "failed": failed.id, "wrote": wrote.id,
            "data": tmp_path / "data", "ledger": ledger, "queue": queue}


def post(w, path, body=None):
    return w["c"].post(path, json=body, headers=w["h"])


def conf(w, bid, p):
    r = post(w, f"/v1/mayank/beliefs/{bid}/confidence", {"p": p})
    assert r.status_code == 200, r.text
    return r.json()


def stored(w, bid):
    return next(b for b in w["c"].get("/v1/mayank/beliefs", headers=w["h"]).json()["beliefs"] if b["id"] == bid)


# ---------------------------------------------------------------- the arithmetic
def test_the_engine_reproduces_every_reference_vector():
    assert VECTORS["bayes_factors"] == beliefs.BF
    assert VECTORS["stated_clamp"] == [beliefs.P_MIN, beliefs.P_MAX]
    assert VECTORS["posterior_clamp"] == [beliefs.POST_MIN, beliefs.POST_MAX]
    checked = 0
    for case in VECTORS["cases"]:
        if "own" in case:
            got, want = beliefs.own(case["p0"], [tuple(e) for e in case["evidence"]]), case["own"]
        elif "effective" in case:
            got, want = beliefs.effective(case["own_p"], case["assumption_ps"]), case["effective"]
        else:
            got, want = beliefs.brier(case["p"], case["outcome"]), case["brier"]
        assert abs(got - want) <= 1e-9, case["name"]
        checked += 1
    assert checked == len(VECTORS["cases"]) == 10


def test_stored_beliefs_reproduce_the_vectors_through_the_api(world):
    """The same numbers through the whole path: a stated confidence, each item posted as evidence, the
    computed belief read back; and the propagation case, with the assumption weakened by real evidence."""
    for case in [c for c in VECTORS["cases"] if "own" in c]:
        bid = _challenge(world["ci"], case["name"])
        conf(world, bid, case["p0"])
        b = None
        for d, s in case["evidence"]:
            r = post(world, f"/v1/mayank/beliefs/{bid}/evidence", {"direction": d, "strength": s, "text": f"{d} {s}"})
            assert r.status_code == 200, r.text
            b = r.json()["belief"]
        b = b or stored(world, bid)
        assert abs(b["own"] - case["own"]) <= 1e-9 and b["effective"] == b["own"], case["name"]
    case = next(c for c in VECTORS["cases"] if c["name"] == "an assumption weakens and the claim follows")
    a, other, claim = world["a0"], world["a1"], world["hyp"]
    conf(world, a, 0.9)
    conf(world, other, case["assumption_ps"][1])
    conf(world, claim, case["own_p"])
    post(world, f"/v1/mayank/beliefs/{claim}/rests_on", {"on": a})
    r = post(world, f"/v1/mayank/beliefs/{claim}/rests_on", {"on": other}).json()
    assert abs(r["belief"]["effective"] - 0.8 * 0.9 * 0.6) <= 1e-9
    r = post(world, f"/v1/mayank/beliefs/{a}/evidence", {"direction": "contradicts", "strength": "strong", "text": "it failed"})
    assert abs(r.json()["belief"]["own"] - case["assumption_ps"][0]) <= 1e-9
    assert abs(r.json()["dependents"][0]["effective"] - case["effective"]) <= 1e-9


def test_stated_and_observed_evidence_count_and_the_arithmetic_is_shown(world):
    bid = world["claim"]
    first = conf(world, bid, 0.7)["belief"]
    assert first["own"] == pytest.approx(0.7) and first["kind"] == "claim" and first["label"] == "The loggers are calibrated"
    r = post(world, f"/v1/mayank/beliefs/{bid}/evidence", {"provenance": "observed", "ref": world["passed"], "strength": "strong"})
    assert r.status_code == 200, r.text
    ev = r.json()["belief"]["evidence"][-1]
    assert ev["provenance"] == "observed" and ev["direction"] == "supports" and ev["status"] == "accepted"
    assert "passed" in ev["text"] and ev["ref"] == world["passed"]
    r = post(world, f"/v1/mayank/beliefs/{bid}/evidence", {"provenance": "observed", "ref": world["failed"]})
    b = r.json()["belief"]
    assert b["evidence"][-1]["direction"] == "contradicts" and "failed" in b["evidence"][-1]["text"]  # the record decides
    assert b["own"] == pytest.approx(beliefs.own(0.7, [("supports", "strong"), ("contradicts", "moderate")]), abs=1e-12)
    ar = b["arithmetic"]
    assert ar["prior"] == 0.7 and [s["factor"] for s in ar["steps"]] == [10.0, pytest.approx(1 / 3)]
    assert ar["own"] == b["own"] and ar["effective"] == b["effective"]
    for bad in ({"provenance": "observed", "ref": world["wrote"]},              # not a test run
                {"provenance": "observed", "ref": world["passed"]},             # already evidence here
                {"provenance": "observed"},                                      # names no record
                {"provenance": "stated", "direction": "supports", "text": " "},  # says nothing
                {"provenance": "stated", "text": "no direction"}):
        assert post(world, f"/v1/mayank/beliefs/{bid}/evidence", bad).status_code == 422, bad
    assert post(world, f"/v1/mayank/beliefs/{bid}/evidence", {"provenance": "observed", "ref": "task_nope"}).status_code == 404
    causes = [h["cause"] for h in stored(world, bid)["history"]]
    assert causes == ["you said 70%", "observed: supports, strong", "observed: contradicts, moderate"]


def test_a_models_proposals_never_count_until_accepted(world):
    w, h = world, world["hyp"]
    # the challenger's counterexamples and objection arrive as proposals when the person first states a belief
    b = conf(w, h, 0.6)["belief"]
    props = [e for e in b["evidence"] if e["provenance"] == "proposed"]
    assert [(e["direction"], e["status"], e["by"]) for e in props] == [("contradicts", "pending", "model-x")] * 3
    assert props[0]["text"] == "Dense canopy traps heat at night." and b["own"] == pytest.approx(0.6) and b["pending"] == 3
    # a debate about it: each turn is a proposal on this belief, side decides direction, strength moderate
    d = post(w, "/v1/mayank/debates", {"claim": "Canopy cools streets at night", "about": h}).json()
    for _ in range(2):
        assert post(w, f"/v1/mayank/debates/{d['id']}/turn").status_code == 200
    b = stored(w, h)
    turns = [e for e in b["evidence"] if (e.get("source") or "").startswith(d["id"])]
    assert [(e["direction"], e["strength"], e["status"]) for e in turns] == [("supports", "moderate", "pending"),
                                                                            ("contradicts", "moderate", "pending")]
    assert turns[0]["by"] == "mock:mock-agent" and turns[0]["text"].startswith("[mock model]")
    assert b["own"] == pytest.approx(0.6)                                    # five proposals: nothing moved
    # a model's output cannot be posted as evidence at all
    assert post(w, f"/v1/mayank/beliefs/{h}/evidence", {"provenance": "proposed", "direction": "supports",
                                                        "text": "trust me"}).status_code == 422
    # accepting counts it (at a strength the person may change); rejecting never does
    r = post(w, f"/v1/mayank/beliefs/{h}/evidence/{turns[0]['id']}/accept", {"strength": "strong"}).json()["belief"]
    assert r["own"] == pytest.approx(beliefs.own(0.6, [("supports", "strong")]), abs=1e-12)
    acc = next(e for e in r["evidence"] if e["id"] == turns[0]["id"])
    assert acc["status"] == "accepted" and acc["strength"] == "strong" and acc["strength_proposed"] == "moderate"
    r = post(w, f"/v1/mayank/beliefs/{h}/evidence/{turns[1]['id']}/reject").json()["belief"]
    assert r["own"] == pytest.approx(beliefs.own(0.6, [("supports", "strong")]), abs=1e-12)
    assert post(w, f"/v1/mayank/beliefs/{h}/evidence/{turns[1]['id']}/reject").status_code == 422   # already
    mine = post(w, f"/v1/mayank/beliefs/{h}/evidence", {"direction": "supports", "text": "mine"}).json()["belief"]["evidence"][-1]
    assert post(w, f"/v1/mayank/beliefs/{h}/evidence/{mine['id']}/accept").status_code == 422      # yours already counts
    assert post(w, f"/v1/mayank/beliefs/{h}/evidence/bev_nope/accept").status_code == 404
    causes = [x["cause"] for x in stored(w, h)["history"]]
    assert causes[0] == "3 model proposals arrived: pending, not counted" and causes[1] == "you said 60%"
    assert "you accepted a proposal by mock:mock-agent: supports, strong" in causes
    assert "you rejected a proposal by mock:mock-agent" in causes
    # a debate about nothing in particular proposes on the person's belief in the debate itself, once they hold one
    d2 = post(w, "/v1/mayank/debates", {"claim": "Shade is enough"}).json()
    post(w, f"/v1/mayank/debates/{d2['id']}/turn")
    assert not beliefs.exists(w["ci"], "ana", d2["id"])                    # a model never creates a belief
    b2 = conf(w, d2["id"], 0.5)["belief"]
    assert b2["kind"] == "debate" and b2["pending"] == 1
    assert post(w, "/v1/mayank/debates", {"claim": "x y z", "about": "mem_nope"}).status_code == 404


def test_a_change_propagates_transitively_in_topological_order(world):
    """A diamond under a chain: B and C rest on A, D on both, E on D. Changing A reaches B and C, then D
    (once), then E, each with a history entry naming what it rests on that changed."""
    w = world
    a, b, c, d, e = (_challenge(w["ci"], name) for name in "ABCDE")
    for bid, p in ((a, 0.9), (b, 0.8), (c, 0.7), (d, 0.6), (e, 0.5)):
        conf(w, bid, p)
    for x, on in ((b, a), (c, a), (d, b), (d, c), (e, d)):
        assert post(w, f"/v1/mayank/beliefs/{x}/rests_on", {"on": on}).status_code == 200
    r = post(w, f"/v1/mayank/beliefs/{a}/evidence", {"direction": "contradicts", "strength": "strong", "text": "no"}).json()
    order = [p["id"] for p in r["propagated"]]
    assert set(order[:2]) == {b, c} and order[2:] == [d, e]
    assert {p["id"]: p["depth"] for p in r["propagated"]} == {b: 1, c: 1, d: 2, e: 3}
    assert sorted(next(p for p in r["propagated"] if p["id"] == d)["via"]) == sorted([b, c])
    pa = beliefs.own(0.9, [("contradicts", "strong")])
    want = {b: 0.8 * pa, c: 0.7 * pa}
    # B and C share A: A counts once (the joint of B and C holding is 0.8 * 0.7 * own(A)), not once per path
    want[d], want[e] = 0.6 * 0.8 * 0.7 * pa, None
    want[e] = 0.5 * want[d]
    for p in r["propagated"]:
        assert p["after"] == pytest.approx(want[p["id"]], abs=1e-12) and p["before"] > p["after"]
    for dep in r["dependents"]:
        assert dep["effective"] == pytest.approx(want[dep["id"]], abs=1e-12)
    hd = stored(w, d)["history"][-1]
    assert hd["root"] == a and hd["effective"] == pytest.approx(want[d], abs=1e-12) and "changed" in hd["cause"]
    assert stored(w, e)["history"][-1]["cause"] == f"assumption {d} changed"
    # removing a link propagates too, and a belief with no number gives what rests on it none
    r = w["c"].delete(f"/v1/mayank/beliefs/{e}/rests_on/{d}", headers=w["h"]).json()
    assert r["belief"]["effective"] == pytest.approx(0.5) and r["belief"]["rests_on"] == []


def _odds(p):
    return p / (1 - p)


def test_direct_evidence_is_odds_form_bayes_and_weaker_evidence_moves_less():
    """The demo's assumption: 60%, one slight support (69.2%), then one contradiction. Each strength multiplies the
    odds by exactly 1/BF; a source trusted with reliability r multiplies them by BF^-r. Weaker moves less."""
    base = [("supports", "slight")]
    before = beliefs.own(0.6, base)
    assert before == pytest.approx(0.6923077, abs=1e-6)
    after = {s: beliefs.own(0.6, base + [("contradicts", s)]) for s in ("slight", "moderate", "strong")}
    assert after == pytest.approx({"slight": 0.6, "moderate": 0.4285714, "strong": 0.1836735}, abs=1e-6)   # 69 -> 18
    for s, p in after.items():
        assert _odds(p) == pytest.approx(_odds(before) / beliefs.BF[s], rel=1e-12)
    assert before - after["slight"] < before - after["moderate"] < before - after["strong"]
    # reliability: BF^r, so strong at r = 0.4 counts as 10^0.4 (about 2.5), and r = 1 is the old rule exactly
    trusted = {r: beliefs.own(0.6, base + [("contradicts", "strong", r)]) for r in (1.0, 0.7, 0.4)}
    assert trusted[1.0] == after["strong"]
    assert trusted[1.0] < trusted[0.7] < trusted[0.4] < before
    for r, p in trusted.items():
        assert _odds(p) == pytest.approx(_odds(before) / 10 ** r, rel=1e-12)


def test_probabilities_stay_in_range_and_a_belief_is_never_hurt_by_what_it_rests_on_holding():
    grid = [0.0, 0.001, 0.2, 0.5, 0.8, 0.999, 1.0]
    for p0 in grid:
        for ev in ([], [("supports", "strong")] * 5, [("contradicts", "strong")] * 5, [("supports", "moderate", 0.3)]):
            o = beliefs.own(p0, ev)
            assert beliefs.POST_MIN <= o <= beliefs.POST_MAX
            for q in grid:
                prev = None
                for a in grid:
                    e = beliefs.effective(o, [a, 0.9], q)
                    assert 0.0 <= e <= o + 1e-15
                    assert e >= min(q, o) * (1 - a * 0.9) - 1e-15
                    assert prev is None or e >= prev - 1e-15        # more likely to hold: never less likely
                    prev = e
    assert beliefs.effective(0.7, [0.5, 0.4]) == beliefs.effective(0.7, [0.5, 0.4], 0.0) == 0.7 * 0.5 * 0.4
    assert beliefs.effective(0.7, [0.5], 0.3) == pytest.approx(0.7 * 0.5 + 0.3 * 0.5, abs=1e-15)
    assert beliefs.effective(0.4, [0.5], 0.9) == pytest.approx(0.4, abs=1e-15)     # other support is capped at own
    assert beliefs.effective(0.7, [], 0.3) == 0.7                                   # nothing to rest on: own


def test_a_child_with_other_support_moves_less_than_one_without(world):
    """A at 90%. B, C and D rest on A at 80%; D also rests on E. C has other support: 50% even if A fails.
    One strong contradiction on A scales B, and D (two necessary assumptions), by exactly A's ratio; C moves less."""
    w = world
    a, b, c, d, e = (_challenge(w["ci"], f"claim {k}") for k in "abcde")
    for bid, p in ((a, 0.9), (b, 0.8), (c, 0.8), (d, 0.8), (e, 0.7)):
        conf(w, bid, p)
    for x, on in ((b, a), (c, a), (d, a), (d, e)):
        assert post(w, f"/v1/mayank/beliefs/{x}/rests_on", {"on": on}).status_code == 200
    r = post(w, f"/v1/mayank/beliefs/{c}/otherwise", {"p": 0.5})
    assert r.status_code == 200 and r.json()["belief"]["otherwise"] == 0.5
    assert r.json()["belief"]["effective"] == pytest.approx(0.8 * 0.9 + 0.5 * 0.1, abs=1e-12)
    assert r.json()["belief"]["arithmetic"]["otherwise_used"] == 0.5
    assert "even if what it rests on fails" in stored(w, c)["history"][-1]["cause"]
    assert post(w, f"/v1/mayank/beliefs/{c}/otherwise", {"p": 1.5}).status_code == 422
    r = post(w, f"/v1/mayank/beliefs/{a}/evidence", {"direction": "contradicts", "strength": "strong", "text": "no"}).json()
    pa = beliefs.own(0.9, [("contradicts", "strong")])
    ratio = {p["id"]: p["after"] / p["before"] for p in r["propagated"]}
    drop = {p["id"]: p["before"] - p["after"] for p in r["propagated"]}
    assert ratio[b] == pytest.approx(pa / 0.9, abs=1e-12) and ratio[d] == pytest.approx(pa / 0.9, abs=1e-12)
    assert ratio[c] > ratio[b] and drop[c] < drop[b]
    after_c = next(p for p in r["propagated"] if p["id"] == c)["after"]
    assert after_c == pytest.approx(0.8 * pa + 0.5 * (1 - pa), abs=1e-12)
    # if A is settled as failed, C keeps its other support and B has none
    post(w, f"/v1/mayank/beliefs/{a}/resolve", {"outcome": "failed"})
    assert stored(w, b)["effective"] == 0.0 and stored(w, c)["effective"] == pytest.approx(0.5, abs=1e-12)


def test_a_less_trusted_source_counts_for_less_through_the_api(world):
    w = world
    a, b = (_challenge(w["ci"], f"claim {k}") for k in "ab")
    conf(w, a, 0.7)
    conf(w, b, 0.7)
    full = post(w, f"/v1/mayank/beliefs/{a}/evidence", {"direction": "contradicts", "strength": "strong", "text": "a study"}).json()
    half = post(w, f"/v1/mayank/beliefs/{b}/evidence",
                {"direction": "contradicts", "strength": "strong", "text": "a rumour", "reliability": 0.5}).json()
    assert _odds(full["belief"]["own"]) == pytest.approx(_odds(0.7) / 10, rel=1e-12)
    assert _odds(half["belief"]["own"]) == pytest.approx(_odds(0.7) / 10 ** 0.5, rel=1e-12)
    step = half["belief"]["arithmetic"]["steps"][-1]
    assert step["reliability"] == 0.5 and step["factor"] == pytest.approx(10 ** -0.5, rel=1e-12)
    assert "reliability" not in full["belief"]["evidence"][-1]          # a fully trusted item is stored as before
    assert "trusted 50%" in stored(w, b)["history"][-1]["cause"]
    for bad in (0.0, 0.01, 1.2):
        assert post(w, f"/v1/mayank/beliefs/{b}/evidence",
                    {"direction": "supports", "strength": "slight", "text": "x", "reliability": bad}).status_code == 422
    with pytest.raises(ValueError):
        beliefs.add_evidence(w["ci"], "ana", b, direction="supports", strength="slight", text="x", reliability=0.0)


def test_cycles_and_bad_links_are_refused(world):
    w = world
    a, b, c = (_challenge(w["ci"], f"claim {k}") for k in "abc")
    for x in (a, b, c):
        conf(w, x, 0.7)
    assert post(w, f"/v1/mayank/beliefs/{a}/rests_on", {"on": b}).status_code == 200
    assert post(w, f"/v1/mayank/beliefs/{b}/rests_on", {"on": c}).status_code == 200
    r = post(w, f"/v1/mayank/beliefs/{c}/rests_on", {"on": a})                  # c -> a -> b -> c
    assert r.status_code == 422 and "loop" in r.json()["detail"] and "claim a" in r.json()["detail"]
    assert post(w, f"/v1/mayank/beliefs/{b}/rests_on", {"on": a}).status_code == 422          # two-cycle
    assert post(w, f"/v1/mayank/beliefs/{a}/rests_on", {"on": a}).status_code == 422          # itself
    assert post(w, f"/v1/mayank/beliefs/{a}/rests_on", {"on": b}).status_code == 422          # already
    r = post(w, f"/v1/mayank/beliefs/{a}/rests_on", {"on": w["a0"]})                         # no number yet
    assert r.status_code == 422 and "say how sure you are of it first" in r.json()["detail"]
    assert w["c"].delete(f"/v1/mayank/beliefs/{a}/rests_on/{c}", headers=w["h"]).status_code == 404
    assert stored(w, a)["rests_on"] == [b] and stored(w, c)["rests_on"] == []


def test_only_this_persons_records_can_hold_beliefs(world, tmp_path):
    w = world
    for bad in ("mem_nope", "ch_nope", f"{w['hyp']}/a9", "clm_nope", "deb_nope", "anything"):
        assert post(w, f"/v1/mayank/beliefs/{bad}/confidence", {"p": 0.5}).status_code == 404, bad
    assert post(w, f"/v1/mayank/beliefs/{w['hyp']}/confidence", {"p": 1.5}).status_code == 422
    other = PersonalCI(w["data"], seed=0)
    import os
    os.environ["PCIM_ALLOW_ONBOARD"] = "1"
    try:
        tok = other.onboard("bo", "", ("mock",))["api_token"]
    finally:
        del os.environ["PCIM_ALLOW_ONBOARD"]
    hb = {"Authorization": "Bearer " + tok}
    conf(w, w["hyp"], 0.6)
    assert w["c"].post(f"/v1/mayank/beliefs/{w['hyp']}/confidence", json={"p": 0.1}, headers=hb).status_code == 404
    assert w["c"].get("/v1/mayank/beliefs", headers=hb).json()["beliefs"] == []
    assert w["c"].get("/v1/mayank/beliefs").status_code == 401


def test_resolution_freezes_what_was_believed_and_settles_the_record_the_same_way(world):
    w = world
    a, h = w["a0"], w["hyp"]
    conf(w, a, 0.8)
    conf(w, h, 0.7)
    post(w, f"/v1/mayank/beliefs/{h}/rests_on", {"on": a})
    post(w, f"/v1/mayank/beliefs/{h}/evidence", {"direction": "supports", "strength": "moderate", "text": "3 of 4 nights"})
    before = stored(w, h)
    r = post(w, f"/v1/mayank/beliefs/{a}/resolve", {"outcome": "failed"}).json()
    assert r["belief"]["resolution"]["effective"] == pytest.approx(0.8) and r["belief"]["effective"] == 0.0
    assert r["propagated"][0]["id"] == h and r["dependents"][0]["effective"] == 0.0   # a necessary assumption failed
    assert post(w, f"/v1/mayank/beliefs/{a}/confidence", {"p": 0.3}).status_code == 409  # closed
    assert post(w, f"/v1/mayank/beliefs/{a}/resolve", {"outcome": "failed"}).status_code == 409
    r = post(w, f"/v1/mayank/beliefs/{a}/resolve", {"outcome": "held"}).json()             # a correction
    assert r["belief"]["resolution"]["outcome"] == "held" and r["belief"]["resolution"]["effective"] == pytest.approx(0.8)
    assert r["dependents"][0]["effective"] == pytest.approx(before["own"])                 # x 1 now
    res = post(w, f"/v1/mayank/beliefs/{h}/resolve", {"outcome": "held"}).json()["belief"]["resolution"]
    assert res["first"] == 0.7 and res["effective"] == pytest.approx(before["own"]) and res["outcome"] == "held"
    rec = next(x for x in challenge.records(w["ci"], "ana") if x["id"] == h)
    assert rec["status"] == "held"                                   # the challenger is scored on the same outcome
    # a claim: the ledger is settled by the person, the same way; a record settled otherwise is a conflict
    conf(w, w["claim"], 0.6)
    post(w, f"/v1/mayank/beliefs/{w['claim']}/resolve", {"outcome": "failed"})
    assert w["ledger"].get("ana", w["pid"], w["claim"])["status"] == "refuted"
    h2 = _challenge(w["ci"], "Shade is enough", status="failed")
    conf(w, h2, 0.9)
    r = post(w, f"/v1/mayank/beliefs/{h2}/resolve", {"outcome": "held"})
    assert r.status_code == 409 and "already says it failed" in r.json()["detail"]
    # the hypothesis route (it held / failed / inconclusive) resolves the belief too, when there is one
    h3 = _challenge(w["ci"], "Wind matters more")
    conf(w, h3, 0.4)
    assert post(w, f"/v1/mayank/hypotheses/{h3}/resolve", {"outcome": "inconclusive"}).json()["status"] == "inconclusive"
    assert stored(w, h3)["resolution"] is None
    post(w, f"/v1/mayank/hypotheses/{h3}/resolve", {"outcome": "held"})
    assert stored(w, h3)["resolution"]["outcome"] == "held"


def _resolved(w, n, start=0):
    rows = []
    for k in range(start, start + n):
        bid = _challenge(w["ci"], f"claim {k}")
        p = 0.55 + 0.04 * (k % 10)
        conf(w, bid, p)
        held = k % 3 != 0
        post(w, f"/v1/mayank/beliefs/{bid}/evidence", {"direction": "supports" if held else "contradicts",
                                                       "strength": "slight", "text": "seen"})
        b = post(w, f"/v1/mayank/beliefs/{bid}/resolve", {"outcome": "held" if held else "failed"}).json()["belief"]
        rows.append((p, b["resolution"]["effective"], 1 if held else 0))
    return rows


def test_calibration_below_ten_says_how_many_more_and_bins_from_ten(world):
    w = world
    rows = _resolved(w, 3)
    no_number = _challenge(w["ci"], "never rated")
    post(w, f"/v1/mayank/beliefs/{no_number}/resolve", {"outcome": "held"})   # resolved, but nothing to score
    cal = w["c"].get("/v1/mayank/calibration", headers=w["h"]).json()
    assert cal["n"] == 3 and cal["unscored"] == 1 and cal["bins"] is None and cal["small_n"]
    assert cal["note"] == "3 resolved; 7 more needed" and cal["needed"] == 7
    bf = sum((p - y) ** 2 for p, _, y in rows) / 3
    bl = sum((e - y) ** 2 for _, e, y in rows) / 3
    assert cal["brier_first"] == pytest.approx(bf, abs=1e-12) and cal["brier_final"] == pytest.approx(bl, abs=1e-12)
    assert cal["updating_helped"] == pytest.approx(bf - bl, abs=1e-12) and cal["updating_helped"] > 0
    assert "challenger_brier" in cal["challenger"] and cal["challenger"]["challenger_brier"] is None   # challenge.py's own
    rows += _resolved(w, 7, start=3)
    cal = w["c"].get("/v1/mayank/calibration", headers=w["h"]).json()
    assert cal["n"] == 10 and not cal["small_n"] and cal["note"] == "10 resolved" and len(cal["bins"]) == 10
    assert sum(c["first"]["n"] for c in cal["bins"]) == 10 and sum(c["final"]["n"] for c in cal["bins"]) == 10
    for cell in cal["bins"]:
        inside = [(p, y) for p, _, y in rows if cell["lo"] <= p < cell["hi"] or (cell["hi"] == 1.0 and p == 1.0)]
        assert cell["first"]["n"] == len(inside)
        if inside:
            assert cell["first"]["held"] == pytest.approx(sum(y for _, y in inside) / len(inside))
    assert [r["outcome"] for r in cal["rows"]] == ["held" if y else "failed" for *_, y in rows]
    assert cal["challenger"] == challenge.metrics(challenge.records(w["ci"], "ana"))
    assert cal["challenger"]["held"] == 7 and cal["challenger"]["failed"] == 4   # same outcomes, scored for the model


def test_export_is_complete_and_delete_removes_a_belief_with_its_history(world):
    w = world
    a, h = w["a0"], w["hyp"]
    conf(w, a, 0.9)
    conf(w, h, 0.7)
    post(w, f"/v1/mayank/beliefs/{h}/rests_on", {"on": a})
    post(w, f"/v1/mayank/beliefs/{a}/evidence", {"direction": "supports", "text": "a very particular phrase"})
    out = w["c"].get("/v1/mayank/beliefs", headers=w["h"]).json()
    assert out["format"] == "mayank-beliefs/1" and out["constants"]["bayes_factors"] == beliefs.BF
    by = {b["id"]: b for b in out["beliefs"]}
    assert set(by) == {a, h} and by[a]["dependents"] == [h] and by[h]["rests_on"] == [a]
    assert by[a]["history"] and by[a]["evidence"][-1]["text"] == "a very particular phrase" and by[a]["stated_log"]
    assert w["ci"].export("ana")["mayank"]["beliefs"]["beliefs"][a]["label"] == "Canopy is the cause"   # /v1/export too
    r = w["c"].delete(f"/v1/mayank/beliefs/{a}", headers=w["h"])
    assert r.status_code == 200 and r.json()["deleted"] == a
    prop = r.json()["propagated"]
    was = 0.7 * beliefs.own(0.9, [("supports", "moderate")])
    assert prop == [{"id": h, "via": [a], "depth": 1, "before": pytest.approx(was, abs=1e-12), "after": pytest.approx(0.7)}]
    left = w["c"].get("/v1/mayank/beliefs", headers=w["h"]).json()["beliefs"]
    assert [b["id"] for b in left] == [h] and left[0]["rests_on"] == []
    assert left[0]["history"][-1]["cause"] == f"assumption {a} was deleted"
    raw = w["ci"].store.load_policy_state("ana", beliefs.BELIEFS_STATE)[1].decode()
    assert "a very particular phrase" not in raw and "Canopy is the cause" not in raw
    assert w["c"].delete(f"/v1/mayank/beliefs/{a}", headers=w["h"]).status_code == 404
    db = b"".join(p.read_bytes() for p in w["data"].glob("pcim.db*"))
    assert b"belief.delete" in db and b"a very particular phrase" not in db   # sealed, and gone from the WAL


def test_beliefs_are_sealed_and_the_audit_names_ids_only(world):
    w = world
    conf(w, w["hyp"], 0.65)
    post(w, f"/v1/mayank/beliefs/{w['hyp']}/evidence", {"direction": "supports", "text": "unmistakable-marker-words"})
    db = b"".join(p.read_bytes() for p in w["data"].glob("pcim.db*"))
    assert b"belief.evidence" in db                                  # the scan sees the store (the audit is plaintext)
    assert b"unmistakable-marker-words" not in db                    # the belief is not
    audit = w["ci"].audit.entries("ana")
    events = [e for e in audit if e["event"].startswith("belief.")]
    assert [e["event"] for e in events] == ["belief.confidence", "belief.evidence"]
    assert "unmistakable" not in json.dumps(audit) and "Canopy" not in json.dumps(events)


def test_self_check_confidence_rides_beside_the_attempt_and_mastery_moves_as_before(world):
    w, ci = world, world["ci"]
    skill = "mathematics / linear algebra / eigenvalues"
    answers = [(True, 0.9), (True, 0.8), (False, 0.9), (True, 0.99), (False, 0.6)]
    last = None
    for ok, c in answers:
        r = post(w, "/v1/mayank/tests/answer", {"skill": skill, "correct": ok, "confidence": c})
        assert r.status_code == 200, r.text
        last = r.json()
    # mastery: the same BKT update as /v1/growth/probe, on a twin skill with the same answers
    for ok, _ in answers:
        twin = post(w, "/v1/growth/probe", {"skill": "twin skill", "correct": ok, "assisted": False}).json()
    assert last["p_mastery"] == pytest.approx(twin["p_mastery"], abs=1e-12) and last["counted"]
    attempts = [a for a in ci.attempts("ana") if a["skill"] == skill]
    assert [a["correct"] for a in attempts] == [ok for ok, _ in answers] and all(not a["assisted"] for a in attempts)
    side = beliefs.selfchecks(ci, "ana")
    assert [s["attempt"] for s in side] == [a["ts"] for a in attempts]          # keyed by the attempt itself
    assert [s["confidence"] for s in side] == [c for _, c in answers]
    for bad in (0.75, 0.4, 1.0):
        assert post(w, "/v1/mayank/tests/answer", {"skill": skill, "correct": True, "confidence": bad}).status_code == 422
    cal = w["c"].get("/v1/mayank/calibration", headers=w["h"]).json()["selfchecks"]
    acc, mc = 3 / 5, sum(c for _, c in answers) / 5
    assert cal["n"] == 5 and cal["accuracy"] == pytest.approx(acc) and cal["mean_confidence"] == pytest.approx(mc)
    assert cal["brier"] == pytest.approx(sum((c - ok) ** 2 for ok, c in answers) / 5)
    assert cal["over"] == pytest.approx(mc - acc) and cal["reading"] == "overconfident by 24 points" and cal["small_n"]
    assert [s["skill"] for s in cal["skills"]] == [skill] and cal["skills"][0]["n"] == 5
    assert {lv["confidence"]: lv["n"] for lv in cal["levels"]} == {0.5: 0, 0.6: 1, 0.7: 0, 0.8: 1, 0.9: 2, 0.99: 1}
    ci.forget_skill("ana", skill)                                   # forgetting the skill forgets how sure you were
    assert beliefs.selfchecks(ci, "ana") == []
    assert w["c"].get("/v1/mayank/calibration", headers=w["h"]).json()["selfchecks"]["n"] == 0


def test_the_field_carries_beliefs_their_links_and_calibration(world):
    w = world
    conf(w, w["a0"], 0.8)
    conf(w, w["hyp"], 0.7)
    post(w, f"/v1/mayank/beliefs/{w['hyp']}/rests_on", {"on": w["a0"]})
    d = post(w, "/v1/mayank/debates", {"claim": "Canopy cools streets at night", "about": w["hyp"]}).json()
    mayank._fields.clear()
    f = w["c"].get("/v1/mayank/field", headers=w["h"]).json()
    assert all(s["error"] is None for s in f["sources"]) and any(s["name"] == "beliefs" for s in f["sources"])
    by = {e["id"]: e for e in f["entities"]}
    hb = by[w["hyp"]]["meta"]["belief"]
    assert hb["effective"] == pytest.approx(0.7 * 0.8) and hb["arithmetic"]["assumptions"][0]["id"] == w["a0"]
    assert by[w["hyp"]]["meta"]["p_claim_holds"] == 0.4                     # the model's estimate stays beside it
    assert any(l["rel"] == "rests_on" and l["a"] == w["hyp"] and l["b"] == w["a0"] for l in f["links"])
    assert any(l["rel"] == "debates" and l["a"] == d["id"] and l["b"] == w["hyp"] for l in f["links"])
    assert f["calibration"]["n"] == 0 and f["calibration"]["note"] == "0 resolved; 10 more needed"
    assert "belief" not in by[w["claim"]]["meta"]                           # no belief stated: nothing invented


def test_a_shared_ancestor_is_counted_once_not_once_per_path():
    """D rests on A and B, which both rest on C: P(A and B and C) = .9 * .9 * .8, not .9 * .9 * .8 * .8."""
    def b(p, rests):
        return {"stated": [{"p": p}], "evidence": [], "rests_on": rests, "kind": "claim", "label": "x"}
    vals = beliefs._values({"beliefs": {"C": b(0.8, []), "A": b(0.9, ["C"]), "B": b(0.9, ["C"]), "D": b(0.99, ["A", "B"])}})
    assert abs(vals["D"][1] - 0.99 * 0.9 * 0.9 * 0.8) < 1e-9
    assert abs(vals["A"][1] - 0.72) < 1e-9      # a tree is unchanged
