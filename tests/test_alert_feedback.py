"""Rating alerts: what a pilot measures. Checked:
- an alert is rated useful / knew / noise, changed, or cleared; an unknown watch, alert or verdict is refused;
- the audit log records the verdict and never the alert's text;
- `watch_report` has counts only (no hypothesis, note or paper text) and the share of rated alerts that were useful;
- the CLI (`rate`, `report`, `report --json`) and the API route; the panel shows the buttons only off the demo."""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from pcim import alter, mayank
from pcim.api import create_app
from pcim.engine import PersonalCI
from pcim.workspace import Workspace

ROOT = Path(__file__).resolve().parents[1]
SECRET = "Loggers at the mill read 3 C high"


class Model:
    model = "m-1"

    def generate(self, prompt, max_tokens=None):
        from pcim import watch as W
        from pcim.adapters.base import ModelResponse, Usage
        text = {W.START_SYSTEM: {"assumptions": [{"text": "the loggers read true"}]},
                W.DETECT_SYSTEM: {"threatens": True, "strength": "strong", "why": "w"}}.get(prompt.system, {"answered_by": None})
        return ModelResponse(text=json.dumps(text), usage=Usage(1, 1), cost_usd=0.001, latency_ms=1.0,
                             stop_reason="end", model="m-1", provider="mock")


@pytest.fixture
def watched(tmp_path, monkeypatch):
    monkeypatch.setenv("PCIM_HOME", str(tmp_path / "home"))
    ci = PersonalCI(tmp_path / "home", seed=0)
    token = ci.onboard("ana", "", ("mock",))["api_token"]
    (tmp_path / "home" / "token").write_text(token)
    ci.consent("ana", "user", "egress", provider="anthropic")
    ci.set_adapter("anthropic", "m-1", Model())
    ws = Workspace(ci)
    w = mayank.watch_start(ci, "ana", "Street trees cool city blocks", provider="anthropic", model="m-1", ws=ws)
    ci.remember("ana", SECRET, "fact")
    ci.remember("ana", "Canopy survey flown at noon in May", "fact")
    r = mayank.watch_check(ci, "ana", ws=ws)
    assert len(r["alerts"]) == 2
    return {"ci": ci, "w": w["id"], "alerts": r["alerts"], "token": token, "tmp": tmp_path}


def test_rate_change_clear_and_refuse(watched):
    ci, wid, a1, a2 = watched["ci"], watched["w"], watched["alerts"][0], watched["alerts"][1]
    r = mayank.alert_feedback(ci, "ana", wid, a1["note"], "useful")
    assert (r["useful"], r["unrated"], r["alerts"]) == (1, 1, 2)
    assert mayank.alert_feedback(ci, "ana", wid, a1["note"], "noise")["noise"] == 1          # changed, not added
    mayank.alert_feedback(ci, "ana", wid, a2["note"], "knew")
    assert mayank.alert_feedback(ci, "ana", wid, a1["note"], "clear")["unrated"] == 1
    with pytest.raises(ValueError):
        mayank.alert_feedback(ci, "ana", wid, a1["note"], "great")
    with pytest.raises(KeyError):
        mayank.alert_feedback(ci, "ana", wid, "no-such-alert", "useful")
    with pytest.raises(KeyError):
        mayank.alert_feedback(ci, "ana", "wat_none", a1["note"], "useful")
    events = [e for e in ci.audit.entries("ana") if e["event"] == "mayank.watch.feedback"]
    assert len(events) == 4 and {e["payload"]["verdict"] for e in events} == {"useful", "noise", "knew", "clear"}
    assert all(SECRET not in json.dumps(e) for e in events)


def test_report_is_counts_only(watched):
    ci, wid, alerts = watched["ci"], watched["w"], watched["alerts"]
    mayank.alert_feedback(ci, "ana", wid, alerts[0]["note"], "useful")
    mayank.alert_feedback(ci, "ana", wid, alerts[1]["note"], "noise")
    rep = mayank.watch_report(ci, "ana")
    blob = json.dumps(rep)
    assert SECRET not in blob and "Street trees" not in blob and "loggers read true" not in blob
    t = rep["total"]
    assert (t["alerts"], t["useful"], t["noise"], t["unrated"], t["useful_share"]) == (2, 1, 1, 0, 0.5)
    assert rep["watches"][0]["days"] == 0 and rep["watches"][0]["cost_usd"] > 0


def test_cli_rate_and_report(watched, monkeypatch, capsys):
    ci, wid, a1 = watched["ci"], watched["w"], watched["alerts"][0]
    monkeypatch.setattr(alter.T, "_open", lambda: (ci, "ana"))
    assert alter.cmd_research(["rate", wid, a1["note"], "useful"]) == 0
    assert "1 useful" in capsys.readouterr().out
    assert alter.cmd_research(["rate", wid, a1["note"], "amazing"]) == 2
    assert alter.cmd_research(["rate", "wat_none", a1["note"], "useful"]) == 2
    capsys.readouterr()
    assert alter.cmd_research(["report"]) == 0
    assert "Useful: 100% of those rated" in capsys.readouterr().out
    assert alter.cmd_research(["report", "--json"]) == 0
    out = capsys.readouterr().out
    assert json.loads(out)["total"]["useful"] == 1 and SECRET not in out


def test_api_rate_and_report(watched):
    c = TestClient(create_app(PersonalCI(watched["tmp"] / "home", seed=0)))
    h = {"Authorization": "Bearer " + watched["token"]}
    note = watched["alerts"][0]["note"]
    url = f"/v1/mayank/watches/{watched['w']}/alerts/{note}/feedback"
    assert c.post(url, json={"verdict": "knew"}, headers=h).json()["knew"] == 1
    assert c.post(url, json={"verdict": 1}, headers=h).status_code == 422
    assert c.post(url, json={"verdict": "great"}, headers=h).status_code == 422
    assert c.post(f"/v1/mayank/watches/{watched['w']}/alerts/nope/feedback", json={"verdict": "knew"}, headers=h).status_code == 404
    assert c.get("/v1/mayank/watches/report", headers=h).json()["total"]["knew"] == 1


def test_panel_has_rating_buttons_off_the_demo():
    js = (ROOT / "src" / "pcim" / "dashboard" / "mayank-app.js").read_text()
    assert '${STATIC ? "" : fbButtons(w.id, a)}' in js and "/feedback`" in js and 'verdict = on ? "clear"' in js


def test_the_report_says_which_weeks_had_activity_as_offsets_not_dates(watched):
    import datetime as dt
    ci, wid = watched["ci"], watched["w"]
    t0 = dt.datetime(2026, 11, 1, 9, tzinfo=dt.timezone.utc)
    at = lambda d: (t0 + dt.timedelta(days=d)).isoformat()                        # noqa: E731

    def back(w):
        w["created"] = at(0)
        w["log"] = [{"at": at(d), "checked": 2, "papers": 0} for d in (1, 9, 23)]
        w["log"].append({"at": at(30), "checked": 0, "papers": 4})              # papers only: the watch's doing
        w["alerts"][0]["feedback"] = {"verdict": "useful", "at": at(24)}
        w["history"] = [{"at": at(24), "decision": "retain", "alert": w["alerts"][0]["note"], "why": "x",
                         "hypothesis": w["hypothesis"]}]
    mayank._update_watch(ci, "ana", wid, back)
    rep = mayank.watch_report(ci, "ana")
    t = rep["total"]
    assert t["active_day_offsets"] == [0, 1, 9, 23, 24] and t["active_days"] == 5 and t["weeks_active"] == [1, 2, 4]
    assert rep["watches"][0]["active_days"] == 5 and "2026-11" not in json.dumps(rep)


def test_the_cli_report_says_the_weeks(watched, monkeypatch, capsys):
    monkeypatch.setattr(alter.T, "_open", lambda: (watched["ci"], "ana"))
    assert alter.cmd_research(["report"]) == 0
    assert "Active on 1 day(s); weeks with activity: 1" in capsys.readouterr().out
