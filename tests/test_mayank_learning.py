"""The product review's three measures of demonstrated learning, read from what ALTER already records: explaining it
yourself (unassisted checks, and how many were right; an assisted one never counts), finding your own mistakes (Amplify
answers you marked as not holding; a belief the evidence moved is updating, counted apart), and keeping it (a
check at a skill a week or more after you first got it right, and how often it was still right)."""
import datetime as dt
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from pcim import beliefs
from pcim.api import create_app
from pcim.engine import PersonalCI

APP = (Path(__file__).resolve().parents[1] / "src" / "pcim" / "dashboard" / "mayank-app.js").read_text()
DAY0 = dt.datetime(2026, 11, 2, 9, tzinfo=dt.timezone.utc)


@pytest.fixture
def ci(tmp_path):
    c = PersonalCI(tmp_path / "data", seed=0)
    c.token = c.onboard("ana", "", ("mock",))["api_token"]
    return c


def attempt(ci, days, skill, correct, assisted=False):
    ci._log_attempt("ana", {"ts": (DAY0 + dt.timedelta(days=days)).isoformat(), "skill": skill, "correct": correct,
                            "assisted": assisted, "source": "test", "interaction": None})


def test_explaining_it_yourself_counts_unassisted_checks_only(ci):
    attempt(ci, 0, "bayes", True); attempt(ci, 0, "bayes", False); attempt(ci, 1, "bayes", True, assisted=True)
    assert beliefs.learning(ci, "ana")["explained"] == {"checks": 2, "right": 1}


def test_kept_is_a_check_a_week_or_more_after_first_getting_it_right(ci):
    attempt(ci, 0, "bayes", False)        # not yet right: nothing to keep
    attempt(ci, 1, "bayes", True)         # first right
    attempt(ci, 4, "bayes", True)         # three days on: practice, not yet a week
    attempt(ci, 8, "bayes", True)         # a week on, still right
    attempt(ci, 10, "bayes", False)       # nine days on, wrong
    attempt(ci, 9, "albedo", True)        # another skill, never checked again
    attempt(ci, 12, "bayes", True, assisted=True)   # assisted: never counts
    assert beliefs.learning(ci, "ana")["kept"] == {"after_days": 7, "checks": 2, "right": 1}


def test_your_own_mistakes_found_are_the_answers_you_marked_wrong(ci):
    for iid, conf, held in (("int_a", 0.8, False), ("int_b", 0.6, True), ("int_c", 0.9, None)):
        beliefs.record_amplify_ask(ci, "ana", iid, conf)
        if held is not None:
            beliefs.mark_amplify(ci, "ana", iid, held)
    m = beliefs.learning(ci, "ana")["mistakes"]
    assert m == {"amplify_marked": 2, "amplify_wrong": 1}             # unmarked is not counted either way
    assert beliefs.learning(ci, "ana")["updating"] == {"beliefs_resolved": 0, "toward_outcome": 0}   # apart from mistakes


def test_calibration_carries_it_and_the_panel_shows_it(ci):
    attempt(ci, 0, "bayes", True)
    c = TestClient(create_app(ci)).get("/v1/mayank/calibration", headers={"Authorization": "Bearer " + ci.token}).json()
    assert c["learning"]["explained"] == {"checks": 1, "right": 1}
    assert "<h3 style=\"margin-top:14px\">What you can show you learned</h3>" in APP
    assert "still right a week or more after you first were: kept it" in APP and "unassisted checks right: explained it yourself" in APP
    assert "of your answers before MAYANK's, marked as not holding: mistakes you found yourself" in APP
    assert "L.mistakes.amplify_wrong + L.mistakes.updating_helped" not in APP   # a belief that moved is not a mistake found
    assert "None of these yet: take an unassisted check on a skill" in APP
    assert "if (!L.explained.checks && !L.mistakes.amplify_marked)" in APP and "L.mistakes.beliefs_resolved" not in APP
