"""The person measured alone: what they expected before MAYANK spoke (mayank.prediction_set, watch_stop outcome).
Checked: start takes --predict and --expect and keeps them as given before results; the expected threat is matched
to an objection found (or not); stopping with --held/--failed scores the prediction (Brier) in the report, which
holds counts and numbers, never the words; a prediction given later is marked after results; bad input is refused."""
import json

import pytest
from fastapi.testclient import TestClient

from pcim import alter, mayank
from pcim.api import create_app
from test_one_record import FLAGS, HYP, Model  # noqa: F401
from pcim.engine import PersonalCI


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("PCIM_HOME", str(tmp_path / "home"))
    ci = PersonalCI(tmp_path / "home", seed=0)
    token = ci.onboard("ana", "", ("mock",))["api_token"]
    ci.consent("ana", "user", "egress", provider="anthropic")
    ci.set_adapter("anthropic", "m-1", Model())
    monkeypatch.setattr(alter.T, "_open", lambda: (ci, "ana"))
    notes = tmp_path / "notes"
    notes.mkdir()
    (notes / "methods.md").write_text("Loggers were calibrated in June against a reference thermometer.\n\n"
                                      "The new thermistors drift 2 C in humid air.\n\nThe canopy survey was flown at noon.\n")
    return {"ci": ci, "notes": notes, "token": token}


def start(home, *extra):
    assert alter.cmd_research(["start", str(home["notes"]), "--hypothesis", HYP, "--yes", *extra, *FLAGS]) == 0
    return mayank.watches(home["ci"], "ana")["watches"][-1]["id"]


def test_a_prediction_before_results_and_an_expected_threat_found(home, capsys):
    wid = start(home, "--predict", "70", "--expect", "the new thermistors drift in humid air")
    out = capsys.readouterr().out
    p = mayank.watch_show(home["ci"], "ana", wid)["prediction"]
    assert p["confidence"] == 70 and p["before_results"] is True and p["matched"].startswith("obj_")
    assert "MAYANK found it too" in out and "--held|--failed" in out


def test_an_expected_threat_not_found_is_said(home, capsys):
    wid = start(home, "--expect", "the sampling missed shaded blocks entirely")
    assert mayank.watch_show(home["ci"], "ana", wid)["prediction"]["matched"] is None
    assert "not among what MAYANK found" in capsys.readouterr().out


def test_stopping_with_an_outcome_scores_the_prediction(home):
    wid = start(home, "--predict", "80")
    assert alter.cmd_research(["stop", wid, "--failed", *FLAGS]) == 0
    rep = mayank.watch_report(home["ci"], "ana")
    t = rep["total"]
    assert (t["predictions"], t["predictions_before_results"], t["outcomes"]) == (1, 1, 1)
    assert t["brier"] == pytest.approx(0.64)
    assert HYP not in json.dumps(rep)


def test_a_later_prediction_is_marked_and_bad_input_refused(home):
    wid = start(home)
    with pytest.raises(ValueError):
        mayank.prediction_set(home["ci"], "ana", wid, 101, None)
    with pytest.raises(ValueError):
        mayank.prediction_set(home["ci"], "ana", wid, None, "  ")
    with pytest.raises(ValueError):
        mayank.watch_stop(home["ci"], "ana", wid, "maybe")
    assert alter.cmd_research(["predict", wid, "40", "drift", *FLAGS]) == 0
    assert mayank.watch_show(home["ci"], "ana", wid)["prediction"]["before_results"] is False
    assert alter.cmd_research(["start", str(home["notes"]), "--hypothesis", HYP, "--yes", "--predict", "150", *FLAGS]) == 2


def test_the_api_takes_a_prediction_and_an_outcome(home):
    wid = start(home)
    c = TestClient(create_app(home["ci"]))
    h = {"Authorization": f"Bearer {home['token']}"}
    assert c.post(f"/v1/mayank/watches/{wid}/prediction", headers=h, json={"confidence": "x"}).status_code == 422
    assert c.post(f"/v1/mayank/watches/{wid}/prediction", headers=h, json={"confidence": 55}).json()["confidence"] == 55
    assert c.post(f"/v1/mayank/watches/{wid}/stop", headers=h, json={"outcome": "nope"}).status_code == 422
    assert c.post(f"/v1/mayank/watches/{wid}/stop", headers=h, json={"outcome": "held"}).json()["outcome"] == "held"
    assert c.post(f"/v1/mayank/watches/{wid}/stop", headers=h).status_code == 200
