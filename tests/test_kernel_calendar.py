"""The calendar checker (solvers.calendar) and showing both answers when two models disagree. Dates are computed with
datetime and checked by a second route (Julian Day Numbers, Sakamoto's weekday formula); which days count is read with
its negations and said in the answer. No real model is called."""
from __future__ import annotations

import datetime as dt
import json
import random

import pytest

from pcim.kernel import cw, solvers
from pcim.kernel.agents import classify_scores
from pcim.kernel.core import Store
from pcim.kernel.runtime import Kernel, ScriptedModels


def test_dates_are_read_in_three_spellings_never_slashed_and_never_impossible():
    assert solvers.dates_in("from 1964-03-09 to 9 March 1964 or March 9, 1964 or the 9th of March 1964") == [dt.date(1964, 3, 9)] * 4
    assert solvers.dates_in("Sept 3, 2001 and 3 Sep 2001") == [dt.date(2001, 9, 3)] * 2
    assert solvers.dates_in("on 03/09/1964") == []                          # March or September: not guessed
    assert solvers.dates_in("from 2023-02-30 to 2023-03-01") is None        # no 30 February


@pytest.mark.parametrize("q, value", [
    ("How many days are there from 1964-03-09 to 1977-10-29? Count the days between them, not including the first.", 4982),
    ("How many days from 1 March 2024 to 3 March 2024?", 2),
    ("How many days from 1 March 2024 to 3 March 2024 inclusive?", 3),
    ("How many days between March 3, 2024 and March 1, 2024, counting both?", 3),
    ("Number of days from 2000-02-28 to 2000-03-01, excluding the first day", 2),   # 2000 was a leap year
    ("How many days from 1900-02-28 to 1900-03-01?", 1),                            # 1900 was not
])
def test_days_between_with_the_first_day_counted_only_when_the_question_says_so(q, value):
    s = solvers.calendar(q)
    assert s.value == value and solvers.check(s)[0]
    assert ("both days counted" if "inclusive" in q or "counting both" in q else "the first day not counted") in s.text


def test_a_weekday_and_a_date_moved_along_the_calendar():
    s = solvers.calendar("What day of the week was 23 June 1987?")
    assert s.value == "Tuesday" and solvers.check(s)[0]
    s = solvers.calendar("What date is 100 days after March 1, 2024?")
    assert s.value == "2024-06-09" and "Sunday" in s.text and solvers.check(s)[0]
    s = solvers.calendar("Which date is 3 weeks before 2024-01-10?")
    assert s.value == "2023-12-20" and solvers.check(s)[0]


@pytest.mark.parametrize("q", ["How many weeks from 2024-01-01 to 2024-03-01?", "How many business days from 2024-01-01 to 2024-01-31?",
                               "How many months between 2020-01-01 and 2024-01-01?", "What happened on 1969-07-20?"])
def test_what_it_cannot_compute_exactly_is_left_to_a_model(q):
    assert solvers.calendar(q) is None


def test_thousands_of_random_dates_agree_with_the_second_route():
    rng = random.Random(4)
    for _ in range(4000):
        a = dt.date(1, 1, 1) + dt.timedelta(days=rng.randint(0, 3_600_000))
        b = a + dt.timedelta(days=rng.randint(0, 40_000))
        if b.year > 9999:
            continue
        s = solvers.calendar(f"How many days are there from {a.isoformat()} to {b.isoformat()}?")
        assert s.value == (b - a).days and solvers.check(s)[0], (a, b)
        w = solvers.calendar(f"What day of the week was {a.isoformat()}?")
        assert w.value == a.strftime("%A") and solvers.check(w)[0], a


def test_a_wrong_value_fails_the_check():
    s = solvers.calendar("How many days from 2024-01-01 to 2024-12-31?")
    s.value += 1
    assert solvers.check(s) == (False, "counted again by Julian Day Numbers")
    w = solvers.calendar("What day of the week was 2024-01-01?")
    w.value = "Sunday"
    assert not solvers.check(w)[0]


def test_negations_keep_the_first_day_out():
    for t in ("not including the first", "excluding the first day", "not counting both", "without counting the start day"):
        assert not solvers.counts_both(t), t
    for t in ("inclusive", "counting both days", "both dates are included", "including the first and last"):
        assert solvers.counts_both(t), t


def test_the_kernel_verifies_dates_locally_with_no_model(tmp_path):
    sc = classify_scores("What day of the week was 23 June 1987?")
    assert max(sc, key=sc.get) == "math"
    k = Kernel.open(tmp_path / "home")
    r = k.run("How many days are there from 1964-03-09 to 1977-10-29? Count the days between them, not including the first.")
    assert (r["status"], r["plan"], r["cost"]) == ("verified", "local", 0.0) and r["answer"].startswith("4982")


def test_the_studys_date_tasks_and_a_fresh_set_now_verify_locally(tmp_path):
    """The 15 date tasks the live run doubted (4 of them) and 200 new ones from another seed: right and verified, $0."""
    frozen = [t for t in cw.generate() if t["category"] == "dates"]
    fresh = [t for t in cw.generate(seed=99) if t["category"] == "dates"]
    rng = random.Random(7)
    for i in range(185):
        a = dt.date(1900, 1, 1) + dt.timedelta(days=rng.randint(0, 45000))
        b = a + dt.timedelta(days=rng.randint(1, 20000))
        fresh.append({"instruction": f"How many days are there from {a.isoformat()} to {b.isoformat()}?",
                      "truth": {"kind": "int", "value": (b - a).days, "tol": 0}})
    k = Kernel.open(tmp_path / "home")
    for t in frozen + fresh:
        r = k.run(t["instruction"])
        assert r["status"] == "verified" and cw.grade(t, r["answer"]), (t["instruction"], r["status"], r["answer"])


class Disagreeing(ScriptedModels):
    """Two stand-in models (a test double) that answer differently."""

    def __init__(self, say: dict):
        super().__init__({k: (1.0, 5, 0.0) for k in say}, lambda p: "")
        self.say = say

    def ask(self, prompt, arm):
        self.calls += 1
        return self.say[arm or next(iter(self.say))], {"model": arm, "cost_usd": 0.0, "latency_ms": 5}


def test_when_two_models_disagree_both_answers_are_shown_and_neither_is_vouched_for():
    k = Kernel(Store(None), seed=1, audit=False, models=Disagreeing({"claude-cli:haiku": "4", "claude-cli:sonnet": "3"}))
    k.policy["escalate_disputes"] = False   # a fixed double would only repeat itself as the arbiter (kernel/escalation.py)
    r = k.run("How many times does the letter 'a' appear in \"parallelogram\"?", allow_models=True, check=True,
              force={"plan": "model", "arm": "claude-cli:haiku"})
    assert r["status"] == "disputed" and not r["verified"]
    assert r["answer"] == "Two models disagree, and neither answer is checked:\n- claude-cli:haiku: 4\n- claude-cli:sonnet: 3"
    assert r["answers"] == [{"by": "claude-cli:haiku", "text": "4"}, {"by": "claude-cli:sonnet", "text": "3"}]
    assert k.store.run(r["run"])["answers"] == r["answers"]                  # kept with the run


def test_when_they_agree_there_is_one_answer():
    k = Kernel(Store(None), seed=1, audit=False, models=Disagreeing({"claude-cli:haiku": "3", "claude-cli:sonnet": "3"}))
    r = k.run("How many times does the letter 'a' appear in \"parallelogram\"?", allow_models=True, check=True,
              force={"plan": "model", "arm": "claude-cli:haiku"})
    assert r["status"] == "corroborated" and r["answer"] == "3" and r["answers"] is None


def test_mayank_json_carries_both_answers(tmp_path, monkeypatch):
    from pcim import front
    from pcim.kernel import runtime
    monkeypatch.setenv("PCIM_HOME", str(tmp_path / "home"))
    real = runtime.Kernel.open

    def open_with_two(home=None, **kw):
        k = real(home, **kw)
        k.models = Disagreeing({"claude-cli:haiku": "4", "claude-cli:sonnet": "3"})
        k.policy["escalate_disputes"] = False   # see the test above
        return k
    monkeypatch.setattr(runtime.Kernel, "open", classmethod(lambda cls, home=None, **kw: open_with_two(home, **kw)))
    d = front.request("How many times does the letter 'a' appear in \"parallelogram\"?", out=front.Out(as_json=True),
                      force="kernel", check=True)
    assert d["status"] == "disputed" and sorted(a["text"] for a in d["answers"]) == ["3", "4"] and d["exit"] == 1
    assert {a["by"] for a in json.loads(json.dumps(d))["answers"]} == {"claude-cli:haiku", "claude-cli:sonnet"}
