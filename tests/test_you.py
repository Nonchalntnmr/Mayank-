"""The living model of you (pcim/you.py, /you and /try in the view, `mayank you`): measured on what the person did
without help, never on the AI's success; a check's question is written from the skill's name only, and the person's
answer and mark never leave the computer."""

from __future__ import annotations

import datetime as dt
import json
import queue
import threading
import time

import pytest

from pcim import beliefs, front, you
from pcim.adapters.base import ModelResponse, Usage
from pcim.engine import PersonalCI
from pcim.horizon import tui
from pcim.horizon.runtime import Runtime


@pytest.fixture
def ci(tmp_path):
    c = PersonalCI(tmp_path / "data", seed=0)
    c.onboard("ana", "", ("mock",))
    return c


def _attempts(ci):
    for _ in range(4):
        ci.probe("ana", "fractions", True)                       # alone, right: know
    for _ in range(3):
        ci.probe("ana", "proofs", True, assisted=True)           # with help, right
    for _ in range(3):
        ci.probe("ana", "proofs", False)                         # alone, wrong: leaning on help
    for _ in range(3):
        beliefs.record_selfcheck(ci, "ana", "derivatives", False, 0.9)   # very sure, wrong
    for _ in range(2):
        ci.probe("ana", "statistics", True, assisted=True)       # only ever with help


def test_the_three_groups_come_from_what_was_done_alone(ci):
    _attempts(ci)
    m = you.model(ci, "ana")
    assert [r["skill"] for r in m["know"]] == ["fractions"] and "alone 4/4" in m["know"][0]["evidence"]
    think = {(r["skill"], r["why"]) for r in m["think"]}
    assert ("proofs", "help") in think and ("derivatives", "sure") in think
    assert "with help 3/3, alone 0/3" in next(r["evidence"] for r in m["think"] if r["skill"] == "proofs")
    assert "90% sure" in next(r["evidence"] for r in m["think"] if r["skill"] == "derivatives")
    assert [r["skill"] for r in m["discover"]] == ["statistics"]
    assert m["alone"]["n"] == 10 and m["with_help"]["n"] == 5


def test_are_you_getting_better_on_your_own_reads_only_unassisted_attempts(ci):
    for ok in (False, False, False, True, True, True):
        ci.probe("ana", "fractions", ok)
    for _ in range(5):
        ci.probe("ana", "fractions", True, assisted=True)        # help never counts toward the answer
    m = you.model(ci, "ana")
    assert m["trend"]["direction"] == "improving" and m["trend"]["early"]["correct"] == 0
    assert m["trend"]["late"]["correct"] == 3
    assert you.headline(m).startswith("You are getting better on your own: right 3/3 alone lately, against 0/3")


def test_until_there_is_enough_it_says_how_many_more(ci):
    ci.probe("ana", "fractions", True)
    m = you.model(ci, "ana")
    assert m["trend"]["direction"] == "not enough evidence"
    assert "1 attempt on your own, 5 more" in you.headline(m)
    text = you.render(m)
    assert "Know:" in text and "Think you know:" in text and "Yet to discover:" in text and m["basis"] in text


def test_a_skill_due_again_is_listed(ci):
    for _ in range(3):
        ci.probe("ana", "fractions", True)
    later = dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=400)
    m = you.model(ci, "ana", now=later)
    assert [r["skill"] for r in m["review"]] == ["fractions"]


class _Writer:
    model = "x"
    provider = "mock"
    can_plan = False

    def __init__(self, text):
        self.text, self.prompts = text, []

    def generate(self, prompt, max_tokens=None):
        self.prompts.append(prompt)
        return ModelResponse(text=self.text, usage=Usage(), cost_usd=0.0001, latency_ms=1, stop_reason="end_turn",
                             model="mock-writer", provider="mock")


def test_a_check_is_written_from_the_skills_name_alone(ci):
    ci.remember("ana", "My bank PIN is not something to send anywhere", "fact")
    w = _Writer('```json\n{"question": "What is 3/4 + 1/8?", "answer": "7/8"}\n```')
    ci.set_adapter("mock", "mock-agent", w)
    q = you.write_check(ci, "ana", "  fractions ", pinned="mock:mock-agent")
    assert q["question"] == "What is 3/4 + 1/8?" and q["answer"] == "7/8" and q["model"] == "mock-writer"
    p = w.prompts[0]
    assert p.user == "Skill: fractions" and p.system == you.CHECK_SYSTEM      # nothing else of the person's
    rows = ci.store.query("SELECT payload FROM audit WHERE user_id=? AND event='growth.check_written'", ("ana",))
    assert len(rows) == 1 and "fractions" not in rows[0]["payload"]          # a keyed tag, never the skill's name


@pytest.mark.parametrize("text", ["not json", '{"question": "", "answer": "x"}', '["a list"]'])
def test_an_unusable_reply_is_said_plainly(ci, text):
    ci.set_adapter("mock", "mock-agent", _Writer(text))
    with pytest.raises(ValueError):
        you.write_check(ci, "ana", "fractions", pinned="mock:mock-agent")


def test_your_own_mark_is_recorded_as_a_check_done_alone(ci):
    r = you.mark(ci, "ana", "fractions", True, 0.7)
    assert r["mastery_before"] is None and r["mastery_after"] > 0.2 and r["confidence"] == 0.7
    a = ci.attempts("ana")[-1]
    assert a["skill"] == "fractions" and not a["assisted"] and a["source"] == "mayank"
    assert beliefs.selfchecks(ci, "ana")[-1]["confidence"] == 0.7
    r2 = you.mark(ci, "ana", "fractions", False, 0.9)
    assert r2["mastery_before"] == r["mastery_after"]


def test_the_view_levels_are_the_self_check_levels():
    assert tui.SURE == tuple(round(x * 100) for x in beliefs.SELFCHECK_LEVELS)


def test_a_check_in_the_view_never_sends_your_answer():
    app = tui.App(130, 40, depth=24)
    app.submit("/you")
    assert app.mode == "you" and app.jobs.get_nowait() == ("you", None)
    app.submit("/right")
    assert "nothing to mark" in app.notice[0]
    app.submit("/try")
    assert app.mode == "try" and app.jobs.get_nowait() == ("try_start", (None, None))
    app.trying = {"skill": "fractions", "step": "sure", "question": "What is 3/4 + 1/8?", "reference": "7/8",
                  "model": "mock-writer"}                          # written while the person decides how sure
    assert "3/4" not in _lines(app.view_try(120))                 # never shown before how sure has been said
    app.submit("75")
    assert "50 60 70 80 90 99" in app.notice[0] and app.trying["step"] == "sure"
    app.submit("70%")
    assert app.jobs.empty() and app.trying["step"] == "answer" and app.trying["confidence"] == 0.7
    assert "What is 3/4 + 1/8?" in _lines(app.view_try(120))
    app.submit("seven eighths")
    assert app.jobs.empty() and app.trying["mine"] == "seven eighths" and app.trying["step"] == "mark"
    text = tui.plain_lines(app.view_try(120)) if hasattr(tui, "plain_lines") else "\n".join(
        "".join(seg for seg, _ in line) for line in app.view_try(120))
    assert "What is 3/4 + 1/8?" in text and "seven eighths" in text and "7/8" in text and "/right or /wrong" in text
    app.submit("/right")
    assert app.jobs.get_nowait() == ("try_mark", ("fractions", True, 0.7)) and app.trying["step"] == "marking"


def test_esc_abandons_a_check_and_records_nothing():
    app = tui.App(130, 40, depth=24)
    app.submit("/try fractions")
    app.jobs.get_nowait()
    app.trying = {"skill": "fractions", "step": "sure"}
    app.key("esc")
    assert app.trying is None and app.mode != "try" and app.jobs.empty()


def _lines(view):
    return "\n".join("".join(seg for seg, _ in line) for line in view)


def test_the_you_view_shows_each_group_with_its_evidence(ci):
    _attempts(ci)
    app = tui.App(130, 40, depth=24)
    app.you = you.model(ci, "ana")
    app.mode = "you"
    text = _lines(app.view_you(120))
    for s in ("K N O W", "T H I N K", "Y E T", "fractions", "alone 4/4", "proofs", "statistics", "/try"):
        assert s in text, s


def test_the_worker_runs_checks_and_says_when_there_is_no_skill_yet(ci, monkeypatch):
    rt = Runtime(ci, "ana")
    monkeypatch.setattr(tui, "_open_kernel", lambda: None)
    monkeypatch.setattr(rt, "write_check", lambda skill, pinned=None: (_ for _ in ()).throw(ValueError("no model")))
    app = tui.App(100, 30, depth=24)
    events: queue.Queue = queue.Queue()
    threading.Thread(target=tui.worker, args=(app, events, lambda: rt), daemon=True).start()
    for job in (("try_start", (None, None)), ("try_start", ("fractions", None)), ("try_mark", ("fractions", True, 0.8))):
        app.jobs.put(job)
    seen, t0 = {}, time.monotonic()
    while time.monotonic() - t0 < 5 and not {"try", "try_q", "try_done"} <= set(seen):
        try:
            kind, val = events.get(timeout=0.2)
        except queue.Empty:
            continue
        seen.setdefault(kind, val)
    app.jobs.put(("stop", None))
    assert seen["try"] == {"skill": None, "step": "none"}            # no skills yet, and none named
    assert "no model" in seen["try_q"]["error"]
    assert seen["try_done"]["skill"] == "fractions" and seen["try_done"]["confidence"] == 0.8


def test_mayank_you_prints_the_model_and_json(ci, monkeypatch, capsys):
    _attempts(ci)
    from pcim import terminal
    monkeypatch.setattr(terminal, "_open", lambda: (ci, "ana"))
    assert front.main(["you"]) == 0
    out = capsys.readouterr().out
    assert "W H A T   Y O U   K N O W" in out and "fractions: alone 4/4" in out
    assert front.main(["you", "--json"]) == 0
    d = json.loads(capsys.readouterr().out)
    assert {"know", "think", "discover", "review", "trend", "basis"} <= set(d)


def test_a_question_that_arrives_before_how_sure_waits_and_one_after_is_shown_at_once():
    app = tui.App(130, 40, depth=24)
    app.submit("/try fractions")
    app.jobs.get_nowait()
    app.trying = {"skill": "fractions", "step": "sure"}
    app.submit("80")
    assert app.trying["step"] == "writing"                         # not written yet: it shows when it comes


def test_a_pinned_check_goes_through_consent_at_the_moment_of_use(ci):
    """A pin is resolved by routing when the question is written: once the grant is revoked, or for a pin that is no
    model CI knows, nothing is sent and no other model is tried."""
    w = _Writer('{"question": "What is 3/4 + 1/8?", "answer": "7/8"}')
    ci.set_adapter("mock", "mock-agent", w)
    assert you.write_check(ci, "ana", "fractions", pinned="mock:mock-agent")["answer"] == "7/8" and len(w.prompts) == 1
    with pytest.raises(ValueError, match="not a model CI knows"):
        you.write_check(ci, "ana", "fractions", pinned="mock:x")
    for g in ci.ledger.grants("ana"):
        ci.revoke("ana", g.id)
    assert "mock" not in ci.authorized_vendors("ana")
    with pytest.raises(ValueError, match="not authorized"):
        you.write_check(ci, "ana", "fractions", pinned="mock:mock-agent")
    with pytest.raises(ValueError):
        you.write_check(ci, "ana", "fractions")                                  # unpinned: refused the same way
    assert len(w.prompts) == 1                                                   # nothing after the first


@pytest.mark.parametrize("counts,direction", [
    ((2, 5, 3, 5), "improving"),        # exactly 0.2: 0.6 - 0.4 was 0.19999999999999996, read as flat
    ((3, 5, 2, 5), "declining"),
    ((0, 5, 1, 5), "improving"),
    ((2, 10, 4, 10), "improving"),
    ((2, 5, 3, 6), "flat"),             # unequal halves: 0.1
    ((2, 5, 11, 19), "flat"),           # 0.179, just below
    ((1, 3, 3, 4), "improving"),        # 0.417
])
def test_the_trend_compares_the_counts_exactly(counts, direction):
    from pcim import growth
    assert growth.trend_direction(*counts) == direction


def test_two_of_five_then_three_of_five_alone_is_getting_better_in_both_readings(ci):
    for ok in (True, True, False, False, False, True, True, True, False, False):
        ci.probe("ana", "fractions", ok)
    m = you.model(ci, "ana")
    assert m["trend"]["direction"] == "improving" and (m["trend"]["early"]["correct"], m["trend"]["late"]["correct"]) == (2, 3)
    assert you.headline(m).startswith("You are getting better on your own: right 3/5 alone lately, against 2/5")
    assert "different skills" not in you.headline(m) and m["trend"]["mix"]["same_skills"] == 1.0
    from pcim import growth
    rep = growth.independence_report(ci.store.list_skills("ana"), ci.attempts("ana"), dt.datetime.now(dt.timezone.utc))
    assert rep["skills"]["fractions"]["trend"]["direction"] == "improving"


def test_when_the_halves_practised_different_skills_the_line_says_so(ci):
    for _ in range(4):
        ci.probe("ana", "proofs", False)
    for _ in range(4):
        ci.probe("ana", "fractions", True)
    m = you.model(ci, "ana")
    assert m["trend"]["mix"] == {"early": {"proofs": 4}, "late": {"fractions": 4}, "same_skills": 0.0}
    line = you.headline(m)
    assert line.startswith("You are getting better on your own") and "at first mostly proofs, lately mostly fractions" in line
