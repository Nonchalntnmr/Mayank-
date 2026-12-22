"""What the person decided after an alert, and why (mayank.alert_decide, watch_history). Checked:
- keep (retain) or revise, with the reasons; a revision is what the watch checks from then on; empty reasons, a
  revision with no new wording or the same wording, an unknown alert or watch are refused;
- the reasons are kept as a note of the person's, known to this watch at once (no check, no call), or not (--no-note);
- a check that saves after a decision keeps the decision, the new wording and the history;
- the history (first wording, each decision, the wording now); the report counts decisions, never their words;
- the audit log records each decision and never its words; the CLI, the API and the panel."""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from pcim import alter, mayank
from pcim.api import create_app
from pcim.engine import PersonalCI
from pcim.workspace import Workspace

ROOT = Path(__file__).resolve().parents[1]
WHY = "the humid days were excluded before the analysis"


class Model:
    model = "m-1"

    def __init__(self):
        self.detects = 0

    def generate(self, prompt, max_tokens=None):
        from pcim import watch as W
        from pcim.adapters.base import ModelResponse, Usage
        if prompt.system == W.DETECT_SYSTEM:
            self.detects += 1
        text = {W.START_SYSTEM: {"assumptions": [{"text": "the loggers read true"}]},
                W.DETECT_SYSTEM: {"threatens": True, "strength": "strong", "why": "w"}}.get(prompt.system, {"answered_by": None})
        return ModelResponse(text=json.dumps(text), usage=Usage(1, 1), cost_usd=0.001, latency_ms=1.0,
                             stop_reason="end", model="m-1", provider="mock")


@pytest.fixture
def watched(tmp_path, monkeypatch):
    monkeypatch.setenv("PCIM_HOME", str(tmp_path / "home"))
    ci = PersonalCI(tmp_path / "home", seed=0)
    token = ci.onboard("ana", "", ("mock",))["api_token"]
    ci.consent("ana", "user", "egress", provider="anthropic")
    model = Model()
    ci.set_adapter("anthropic", "m-1", model)
    ws = Workspace(ci)
    w = mayank.watch_start(ci, "ana", "Street trees cool city blocks", provider="anthropic", model="m-1", ws=ws)
    ci.remember("ana", "The new thermistors drift 2 C in humid air", "fact")
    r = mayank.watch_check(ci, "ana", ws=ws)
    assert len(r["alerts"]) == 1
    return {"ci": ci, "w": w["id"], "alert": r["alerts"][0], "token": token, "tmp": tmp_path, "ws": ws, "model": model}


def test_keep_then_revise_with_reasons_and_the_history(watched):
    ci, wid, note = watched["ci"], watched["w"], watched["alert"]["note"]
    for bad in ((note, "retain", "  ", None), (note, "revise", "dry days only", None), (note, "maybe", WHY, None),
                (note, "revise", "same words", "Street trees cool city blocks")):
        with pytest.raises(ValueError):
            mayank.alert_decide(ci, "ana", wid, bad[0], bad[1], bad[2], to=bad[3])
    with pytest.raises(KeyError):
        mayank.alert_decide(ci, "ana", wid, "no-such-alert", "retain", WHY)
    with pytest.raises(KeyError):
        mayank.alert_decide(ci, "ana", "wat_none", note, "retain", WHY)
    r = mayank.alert_decide(ci, "ana", wid, note, "retain", WHY)
    assert r["decision"] == "retain" and r["kept_note"] and r["history"] == 1
    listed = mayank.watches(ci, "ana")["watches"][0]
    assert listed["alerts"][0]["decision"]["why"] == WHY and listed["hypothesis"] == "Street trees cool city blocks"
    r = mayank.alert_decide(ci, "ana", wid, note, "revise", "it holds on dry days only",
                            to="Street trees cool city blocks on dry days", keep_note=False)
    assert r["kept_note"] is None and r["hypothesis"].endswith("on dry days")
    h = mayank.watch_history(ci, "ana", wid)
    assert h["first"] == "Street trees cool city blocks" and h["now"] == "Street trees cool city blocks on dry days"
    assert [e["decision"] for e in h["history"]] == ["retain", "revise"] and "note" in h["history"][0]
    assert "note" not in h["history"][1] and h["history"][1]["alert_text"].startswith("The new thermistors")
    t = mayank.watch_report(ci, "ana")["total"]
    assert (t["retained"], t["revised"]) == (1, 1) and "dry days" not in json.dumps(mayank.watch_report(ci, "ana"))
    events = [e for e in ci.audit.entries("ana") if e["event"] == "mayank.watch.decision"]
    assert [e["payload"]["decision"] for e in events] == ["retain", "revise"]
    assert all("humid" not in json.dumps(e) and "dry days" not in json.dumps(e) for e in events)


def test_the_reasons_are_a_note_known_to_the_watch_at_once(watched):
    ci, wid, note, model, ws = watched["ci"], watched["w"], watched["alert"]["note"], watched["model"], watched["ws"]
    r = mayank.alert_decide(ci, "ana", wid, note, "retain", WHY)
    kept = [i for i in ci.memory.current("ana", __import__("pcim.types", fromlist=["utcnow"]).utcnow()) if i.id == r["kept_note"]]
    assert kept and WHY in kept[0].content and "kept it" in kept[0].content
    before = model.detects
    assert mayank.watch_check(ci, "ana", ws=ws)["checked"] == 0 and model.detects == before      # not checked by it
    assert r["kept_note"] in mayank._watches(ci, "ana")["watches"][wid]["seen"]


def test_a_check_saving_after_a_decision_keeps_it(watched):
    ci, wid, note = watched["ci"], watched["w"], watched["alert"]["note"]
    stale = json.loads(json.dumps(mayank._watches(ci, "ana")["watches"][wid]))       # what a running check holds
    r = mayank.alert_decide(ci, "ana", wid, note, "revise", "dry days only", to="Street trees cool blocks on dry days")
    mayank._save_checked(ci, "ana", stale)
    now = mayank._watches(ci, "ana")["watches"][wid]
    assert now["hypothesis"] == "Street trees cool blocks on dry days" and len(now["history"]) == 1
    assert now["alerts"][0]["decision"]["decision"] == "revise" and r["kept_note"] in now["seen"]
    assert now["assumptions_from"] == "Street trees cool city blocks"


def test_cli_decide_history_and_report(watched, monkeypatch, capsys):
    ci, wid, note = watched["ci"], watched["w"], watched["alert"]["note"]
    monkeypatch.setattr(alter.T, "_open", lambda: (ci, "ana"))
    assert alter.cmd_research(["decide", wid, note, "retain", "the", "humid", "days", "were", "excluded"]) == 0
    assert "Kept as it is" in capsys.readouterr().out
    assert alter.cmd_research(["decide", wid, note, "revise", "dry", "days", "only", "--to", "Trees cool blocks on dry days",
                               "--no-note"]) == 0
    out = capsys.readouterr().out
    assert "The watch now checks" in out and "kept as a note" not in out
    assert alter.cmd_research(["decide", wid, note, "revise", "no", "wording"]) == 2
    capsys.readouterr()
    assert alter.cmd_research(["history", wid]) == 0
    out = capsys.readouterr().out
    assert "Street trees cool city blocks" in out and "kept it" in out and "revised it to" in out
    assert "Now: \u201cTrees cool blocks on dry days\u201d" in out
    assert alter.cmd_research(["report"]) == 0 and "Decided: 1 kept the hypothesis, 1 revised it." in capsys.readouterr().out


def test_api_decision_and_history(watched):
    c = TestClient(create_app(PersonalCI(watched["tmp"] / "home", seed=0)))
    h = {"Authorization": "Bearer " + watched["token"]}
    base = f"/v1/mayank/watches/{watched['w']}"
    url = f"{base}/alerts/{watched['alert']['note']}/decision"
    assert c.post(url, json={"decision": "retain", "why": WHY}, headers=h).json()["decision"] == "retain"
    assert c.post(url, json={"decision": "retain", "why": 3}, headers=h).status_code == 422
    assert c.post(url, json={"decision": "keep", "why": WHY}, headers=h).status_code == 422
    assert c.post(url, json={"decision": "revise", "why": WHY, "note": "no"}, headers=h).status_code == 422
    assert c.post(url, json={"decision": "revise", "why": WHY}, headers=h).status_code in (400, 422)   # no new wording
    assert c.post(f"{base}/alerts/nope/decision", json={"decision": "retain", "why": WHY}, headers=h).status_code == 404
    assert [e["decision"] for e in c.get(f"{base}/history", headers=h).json()["history"]] == ["retain"]


def test_the_panel_offers_the_decision_off_the_demo():
    js = (ROOT / "src" / "pcim" / "dashboard" / "mayank-app.js").read_text()
    assert '${STATIC ? "" : decideBlock(w.id, a)}' in js and "/decision`" in js and "historyBlock(w)" in js
    assert 'data-decide="retain"' in js and 'data-decide="revise"' in js
