"""Goal predictions: "this goal ends done, with no correction from you". The person may say how sure they
are when a goal starts; ALTER's own goal record settles it (held, failed, or failed after a correction),
nothing is created for a goal they did not answer for, and it goes when the goal is forgotten.

No model is called: the scripted mock agent, temp homes, and a fake terminal for the question."""

import sys

import pytest

from pcim import alter, beliefs
from pcim import goals as G

from test_alter_cli import home  # noqa: F401  (a fixture)
from test_alter_goals import RUN, W, env, runner, start  # noqa: F401  (env is a fixture)
from test_beliefs import conf, post, stored, world  # noqa: F401  (world is a fixture)

DONE = [W(), RUN(), {"text": "Changed calc.py; 1 passed.\n\nOutcome: reached"}]


def belief(ci, gid):
    return next((b for b in beliefs.export(ci, "u")["beliefs"] if b["id"] == gid), None)


def said(r, p=0.8, text="fix add() so it returns the sum"):
    g = start(r, text)
    beliefs.state_confidence(r.ci, "u", g.id, p)
    return g


def test_a_stated_prediction_resolves_held_when_the_goal_finishes_done(env):
    ci, ws, p, repo, here = env
    r, _ = runner(ci, here, list(DONE))
    g = said(r, 0.8)
    b = belief(ci, g.id)
    assert b["kind"] == "goal" and b["label"] == "Done with no correction from you: fix add() so it returns the sum"
    assert b["resolution"] is None
    g = r.run(g.id)
    assert g.status == "done"
    b = belief(ci, g.id)
    assert b["resolution"]["outcome"] == "held" and b["resolution"]["by"] == "ALTER's goal record"
    assert b["resolution"]["first"] == pytest.approx(0.8)
    row = next(x for x in beliefs.calibration(ci, "u")["rows"] if x["id"] == g.id)
    assert row["kind"] == "goal" and row["outcome"] == "held" and row["brier_first"] == pytest.approx(0.04)
    assert "prediction: you said 80% · it held" in G.report(ci, "u", g)


def test_a_goal_accepted_by_the_person_is_done_and_holds(env):
    ci, ws, p, repo, here = env
    r, _ = runner(ci, here, [{"text": "Looked at it; I need your call.\n\nOutcome: not reached"}])
    g = said(r)
    g = r.run(g.id)
    assert g.status == "waiting_answer" and belief(ci, g.id)["resolution"] is None
    g = r.accept(g.id)
    assert g.payload["done_by"] == "person" and belief(ci, g.id)["resolution"]["outcome"] == "held"


@pytest.mark.parametrize("status", ["unverified", "failed", "stopped", "cancelled"])
def test_every_other_ending_fails_the_prediction_cancelled_included(env, status):
    ci, ws, p, repo, here = env
    r, _ = runner(ci, here, [])
    g = said(r, 0.9)
    r._finish(g, status, "ended")
    b = belief(ci, g.id)
    assert b["resolution"]["outcome"] == "failed" and b["resolution"]["by"] == "ALTER's goal record"
    assert "you said 90% · it failed" in G.report(ci, "u", G.GoalStore(ci).get("u", g.id))


def test_unverified_through_a_real_run_and_a_cancel_through_the_events(env):
    ci, ws, p, repo, here = env
    bad = "def add(a, b):\n    return a * b\n"
    r, _ = runner(ci, here, [W(content=bad), RUN(1), {"text": "Fixed."}, RUN(2), {"text": "Fixed."}, RUN(3),
                              {"text": "Fixed."}])
    g = r.run(said(r).id)
    assert g.status == "unverified" and belief(ci, g.id)["resolution"]["outcome"] == "failed"
    r2, _ = runner(ci, here, [])
    g2 = said(r2, 0.7)
    r2.gs.add_event("u", g2.id, "cancel")
    assert r2.apply_events(g2.id).status == "cancelled"
    assert belief(ci, g2.id)["resolution"]["outcome"] == "failed"


def test_a_correction_turns_a_held_prediction_into_a_failed_one(env):
    ci, ws, p, repo, here = env
    r, _ = runner(ci, here, list(DONE) + [W(), RUN(), {"text": "Fixed it again.\n\nOutcome: reached"}])
    first = r.run(said(r, 0.9).id)
    assert belief(ci, first.id)["resolution"]["outcome"] == "held"
    follow = r.correct(first, "it must also accept strings")
    b = belief(ci, first.id)
    assert b["resolution"]["outcome"] == "failed" and b["resolution"]["corrected_at"]
    assert b["resolution"]["by"] == "ALTER's goal record" and b["resolution"]["first"] == pytest.approx(0.9)
    assert "you said 90% · it failed after your correction" in G.report(ci, "u", first)
    assert belief(ci, follow.id) is None  # the follow-up is a new prediction, only if the person makes one
    beliefs.state_confidence(ci, "u", follow.id, 0.6)
    assert r.run(follow.id).status == "done" and belief(ci, follow.id)["resolution"]["outcome"] == "held"


def test_a_manual_resolve_that_disagrees_with_the_record_is_refused(env):
    ci, ws, p, repo, here = env
    r, _ = runner(ci, here, [])
    g = said(r, 0.5)
    r._finish(g, "failed", "x")  # ALTER's record settled it failed
    with pytest.raises(beliefs.Closed, match="goal record says it failed"):
        beliefs.resolve(ci, "u", g.id, "held")
    assert belief(ci, g.id)["resolution"]["outcome"] == "failed"
    r2, _ = runner(ci, here, list(DONE))
    g2 = r2.run(said(r2, 0.5).id)
    assert belief(ci, g2.id)["resolution"]["outcome"] == "held"
    with pytest.raises(beliefs.Closed, match="goal record says it held"):
        beliefs.resolve(ci, "u", g2.id, "failed")
    assert belief(ci, g2.id)["resolution"]["outcome"] == "held"
    # while the goal is still going, nobody resolves its prediction by hand, either way
    g4 = said(r2, 0.6, "still going")
    for outcome in ("held", "failed"):
        with pytest.raises(beliefs.Closed, match="still going"):
            beliefs.resolve(ci, "u", g4.id, outcome)
    assert belief(ci, g4.id)["resolution"] is None
    # and agreeing with the record by hand is not a way in either: only the record settles it
    r2._finish(g4, "failed", "x")
    with pytest.raises(beliefs.Closed):
        beliefs.resolve(ci, "u", g4.id, "failed")


def test_no_prediction_or_evidence_about_a_goal_after_it_has_ended(env):
    ci, ws, p, repo, here = env
    r, _ = runner(ci, here, [])
    g = start(r, "later")
    r._finish(g, "stopped", "x")  # hindsight is not a prediction: it would flatter the calibration
    with pytest.raises(beliefs.Closed, match="has ended"):
        beliefs.state_confidence(ci, "u", g.id, 0.4)
    with pytest.raises(beliefs.Closed, match="has ended"):
        beliefs.add_evidence(ci, "u", g.id, direction="supports", text="it looked fine")
    assert belief(ci, g.id) is None


def test_a_goal_with_no_prediction_makes_no_belief(env):
    ci, ws, p, repo, here = env
    r, _ = runner(ci, here, list(DONE))
    g = r.run(start(r).id)
    assert g.status == "done" and beliefs.export(ci, "u")["beliefs"] == []
    r._finish(start(r), "failed", "x")
    r.correct(g, "again")
    assert beliefs.export(ci, "u")["beliefs"] == []


def test_a_failure_while_settling_never_loses_the_goals_outcome(env, monkeypatch):
    ci, ws, p, repo, here = env
    r, _ = runner(ci, here, [])
    g = said(r)

    def boom(*a, **k):
        raise RuntimeError("no")
    monkeypatch.setattr(beliefs, "settle_goal", boom)
    g = r._finish(g, "stopped", "why")
    assert G.GoalStore(ci).get("u", g.id).status == "stopped"
    assert belief(ci, g.id)["resolution"] is None


def test_forgetting_a_goal_deletes_its_belief_and_so_does_deleting_its_project(env):
    ci, ws, p, repo, here = env
    r, _ = runner(ci, here, [])
    g = said(r)
    r._finish(g, "failed", "x")
    other = ws.create_project("u", "Other", objective="o")
    g2 = G.GoalStore(ci).create("u", other.id, "secret objective words")
    beliefs.state_confidence(ci, "u", g2.id, 0.3)
    assert belief(ci, g.id) and belief(ci, g2.id)
    G.GoalStore(ci).delete("u", g.id)
    assert belief(ci, g.id) is None and belief(ci, g2.id)
    ws.delete_project("u", other.id)
    assert belief(ci, g2.id) is None and beliefs.export(ci, "u")["beliefs"] == []


def test_the_question_is_never_asked_without_a_terminal_or_when_it_is_off(env, monkeypatch):
    ci, ws, p, repo, here = env
    r, _ = runner(ci, here, [])
    g = start(r)

    def never(prompt):
        raise AssertionError("a prompt would block here")
    assert alter.ask_prediction(ci, "u", g, ask=never) is None  # not a terminal (as under pytest)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    assert alter.ask_prediction(ci, "u", g, quiet=True, ask=never) is None
    beliefs.set_predictions(ci, "u", False)
    assert alter.ask_prediction(ci, "u", g, ask=never) is None
    assert beliefs.export(ci, "u")["beliefs"] == []
    beliefs.set_predictions(ci, "u", True)
    assert alter.ask_prediction(ci, "u", g, ask=lambda q: "80 %") == pytest.approx(0.8)
    assert belief(ci, g.id)["stated"]["p"] == pytest.approx(0.8)


def test_enter_skips_and_a_bad_answer_is_asked_once_more(env, monkeypatch):
    ci, ws, p, repo, here = env
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    r, _ = runner(ci, here, [])
    asked = []

    def answers(*seq):
        it = iter(seq)

        def ask(q):
            asked.append(q)
            return next(it)
        return ask
    g = start(r)
    assert alter.ask_prediction(ci, "u", g, ask=answers("")) is None and len(asked) == 1
    asked.clear()
    assert alter.ask_prediction(ci, "u", g, ask=answers("lots", "150")) is None and len(asked) == 2
    asked.clear()
    assert alter.ask_prediction(ci, "u", g, ask=answers("0", "35")) == pytest.approx(0.35) and len(asked) == 2
    assert asked[0].startswith("How sure are you it ends done with no correction from you? 1–99 %")
    assert belief(ci, g.id)["stated"]["p"] == pytest.approx(0.35)


def test_the_config_switch_defaults_on_and_turns_off(home, capsys):
    assert alter.main(["config", "get", "predictions"]) == 0
    assert capsys.readouterr().out.strip() == "on"
    assert alter.main(["config", "set", "predictions", "off"]) == 0
    assert "predictions = off" in capsys.readouterr().out
    assert alter.main(["config", "get", "predictions"]) == 0 and capsys.readouterr().out.strip() == "off"
    assert alter.main(["config", "set", "predictions", "maybe"]) == 2


def test_observed_evidence_from_a_finished_goal_goes_both_ways_and_only_when_finished(env):
    ci, ws, p, repo, here = env
    r, _ = runner(ci, here, [])
    store = G.GoalStore(ci)
    won, lost, running = (store.create("u", p.id, t) for t in ("one", "two", "three"))
    won.status = "done"
    store.save(won)
    lost.status = "cancelled"
    store.save(lost)
    mine = store.create("u", p.id, "mine")
    beliefs.state_confidence(ci, "u", mine.id, 0.5)
    b = beliefs.add_evidence(ci, "u", mine.id, provenance="observed", ref=won.id, strength="strong")["belief"]
    ev = b["evidence"][-1]
    assert (ev["direction"], ev["text"], ev["by"], ev["ref"]) == ("supports", f"goal {won.id}: done", "ALTER's goal record", won.id)
    b = beliefs.add_evidence(ci, "u", mine.id, provenance="observed", ref=lost.id)["belief"]
    assert b["evidence"][-1]["direction"] == "contradicts" and b["evidence"][-1]["text"] == f"goal {lost.id}: cancelled"
    assert b["own"] == pytest.approx(beliefs.own(0.5, [("supports", "strong"), ("contradicts", "moderate")]))
    fixed = store.create("u", p.id, "four")  # done, then corrected: read as its prediction is, a miss
    fixed.status = "done"
    store.save(fixed)
    follow = store.create("u", p.id, "four, again")
    follow.payload["corrects"] = fixed.id
    store.save(follow)
    b = beliefs.add_evidence(ci, "u", mine.id, provenance="observed", ref=fixed.id)["belief"]
    assert (b["evidence"][-1]["direction"], b["evidence"][-1]["text"]) == (
        "contradicts", f"goal {fixed.id}: done, then corrected by you")
    for bad in (running.id, mine.id):  # still going; and a goal is not evidence for its own prediction
        with pytest.raises(ValueError):
            beliefs.add_evidence(ci, "u", mine.id, provenance="observed", ref=bad)
    with pytest.raises(KeyError):
        beliefs.add_evidence(ci, "u", mine.id, provenance="observed", ref="goal_nope")


def test_the_api_takes_a_goal_as_observed_evidence(world):
    ci, pid = world["ci"], world["pid"]
    store = G.GoalStore(ci)
    g = store.create("ana", pid, "ship it")
    g.status = "failed"
    store.save(g)
    bid = world["claim"]
    conf(world, bid, 0.6)
    r = post(world, f"/v1/mayank/beliefs/{bid}/evidence", {"provenance": "observed", "ref": g.id})
    assert r.status_code == 200, r.text
    ev = r.json()["belief"]["evidence"][-1]
    assert ev["direction"] == "contradicts" and ev["text"] == f"goal {g.id}: failed"
    live = store.create("ana", pid, "still going")
    assert post(world, f"/v1/mayank/beliefs/{bid}/evidence", {"provenance": "observed", "ref": live.id}).status_code == 422
    # a goal still going takes a confidence through the same route; one that has ended does not (hindsight)
    r = conf(world, live.id, 0.7)
    assert r["belief"]["kind"] == "goal" and stored(world, live.id)["label"].startswith("Done with no correction from you: still going")
    assert post(world, f"/v1/mayank/beliefs/{g.id}/confidence", {"p": 0.7}).status_code == 409


def test_resolved_goal_predictions_do_not_count_against_the_belief_cap(env, monkeypatch):
    ci, ws, p, repo, here = env
    monkeypatch.setattr(beliefs, "MAX_BELIEFS", 2)
    r, _ = runner(ci, here, [])
    a, b, c = (G.GoalStore(ci).create("u", p.id, t) for t in "abc")
    beliefs.state_confidence(ci, "u", a.id, 0.5)
    beliefs.state_confidence(ci, "u", b.id, 0.5)
    with pytest.raises(ValueError, match="at most 2 beliefs"):
        beliefs.state_confidence(ci, "u", c.id, 0.5)
    r._finish(a, "done", "x")
    r._finish(b, "failed", "x")
    beliefs.state_confidence(ci, "u", c.id, 0.5)  # both resolved: room again
    assert {x["id"] for x in beliefs.calibration(ci, "u")["rows"]} == {a.id, b.id}
