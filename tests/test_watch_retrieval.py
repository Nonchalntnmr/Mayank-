"""The watch's default check: one call with the kept notes nearest the new note (watch.check_retrieval). Checked:
- retrieval is the default (ALTER_WATCH_METHOD may say two-step); a new watch records its method; an old one without
  it takes the default;
- one call per new note, never the two-step prompts; at most RETRIEVAL_K kept notes shown, the nearest;
- a threat nothing kept answers is announced; one a kept note answers is muted with that note; a slight one is kept
  and not announced; an unreadable reply is unknown (the note comes back at the next check);
- the method can be set per watch (CLI, API), and the record says which."""
import json

import pytest
from fastapi.testclient import TestClient

from pcim import alter, mayank
from pcim import watch as W
from pcim.api import create_app
from pcim.engine import PersonalCI
from pcim.workspace import Workspace

HYP = "Street trees cool city blocks"


class Model:
    model = "m-1"

    def __init__(self):
        self.systems, self.users, self.garble = [], [], False

    def generate(self, prompt, max_tokens=None):
        from pcim.adapters.base import ModelResponse, Usage
        self.systems.append(prompt.system)
        self.users.append(prompt.user)
        u = prompt.user
        if prompt.system == W.START_SYSTEM:
            text = json.dumps({"assumptions": [{"text": "the loggers read true"}]})
        elif prompt.system == W.RETRIEVAL_SYSTEM:
            new = u.split("The new note:")[1].lower()
            older = u.split("The older notes most related to it:\n")[1].split("\n\nThe new note")[0] if "related to it" in u else ""
            mine = [ln.split("]")[0][1:] for ln in older.splitlines() if "calibrated again" in ln]
            text = json.dumps({"threatens": "drift" in new or "minor" in new, "type": "confound",
                               "strength": "slight" if "minor" in new else "strong",
                               "answered_by": mine[0] if mine and "drift" in new else None, "why": "humidity biases the loggers"})
            if self.garble:
                text = "I think it might, maybe"
        else:
            text = json.dumps({"threatens": True, "strength": "strong", "why": "two-step", "answered_by": None})
        return ModelResponse(text=text, usage=Usage(1, 1), cost_usd=0.001, latency_ms=1.0, stop_reason="end",
                             model="m-1", provider="mock")


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.delenv("ALTER_WATCH_METHOD", raising=False)
    monkeypatch.setenv("PCIM_HOME", str(tmp_path / "home"))
    ci = PersonalCI(tmp_path / "home", seed=0)
    token = ci.onboard("ana", "", ("mock",))["api_token"]
    ci.consent("ana", "user", "egress", provider="anthropic")
    model = Model()
    ci.set_adapter("anthropic", "m-1", model)
    ws = Workspace(ci)
    wid = mayank.watch_start(ci, "ana", HYP, provider="anthropic", model="m-1", ws=ws)["id"]
    return {"ci": ci, "model": model, "ws": ws, "wid": wid, "token": token, "monkeypatch": monkeypatch}


def check(h, text):
    h["ci"].remember("ana", text, "fact")
    h["model"].systems.clear()
    h["model"].users.clear()
    return mayank.watch_check(h["ci"], "ana", ws=h["ws"])


def test_retrieval_is_the_default_and_a_watch_records_it(home, monkeypatch):
    assert W.default_method() == "retrieval"
    monkeypatch.setenv("ALTER_WATCH_METHOD", "two-step")
    assert W.default_method() == "two-step"
    monkeypatch.setenv("ALTER_WATCH_METHOD", "anything else")
    assert W.default_method() == "retrieval"
    assert mayank.watch_show(home["ci"], "ana", home["wid"])["method"] == "retrieval"


def test_one_call_per_note_and_an_unanswered_threat_is_announced(home):
    r = check(home, "The new thermistors drift 2 C in humid air")
    assert home["model"].systems == [W.RETRIEVAL_SYSTEM] and len(r["alerts"]) == 1
    assert W.DETECT_SYSTEM not in home["model"].systems and W.ANSWERED_SYSTEM not in home["model"].systems


def test_a_threat_a_kept_note_answers_is_muted_with_that_note(home):
    home["ci"].remember("ana", "The loggers were calibrated again after the humid week", "fact")
    mayank.watch_check(home["ci"], "ana", ws=home["ws"])
    r = check(home, "The new thermistors drift 2 C in humid air")
    rec = mayank.watch_show(home["ci"], "ana", home["wid"])
    assert r["alerts"] == [] and rec["counts"]["answered"] == 1 and rec["answered"][0]["answered_by"]


def test_a_slight_threat_is_kept_and_not_announced(home):
    r = check(home, "A minor caveat about the shade cloth")
    rec = mayank.watch_show(home["ci"], "ana", home["wid"])
    assert r["alerts"] == [] and rec["objections"][0]["material"] is False


def test_an_unreadable_reply_is_unknown_and_comes_back(home):
    home["model"].garble = True
    r = check(home, "The new thermistors drift 2 C in humid air")
    assert r["alerts"] == [] and r["watches"][0].get("unknown") == 1
    home["model"].garble = False
    home["model"].systems.clear()
    assert len(mayank.watch_check(home["ci"], "ana", ws=home["ws"])["alerts"]) == 1


def test_at_most_k_kept_notes_are_shown(home):
    for k in range(W.RETRIEVAL_K + 5):
        home["ci"].remember("ana", f"Routine field note number {k} about the canopy survey schedule", "fact")
    mayank.watch_check(home["ci"], "ana", ws=home["ws"])
    check(home, "The new thermistors drift 2 C in humid air")
    shown = home["model"].users[0].split("The older notes most related to it:\n")[1].split("\n\nThe new note")[0]
    assert len([ln for ln in shown.splitlines() if ln.startswith("[")]) == W.RETRIEVAL_K


def test_the_method_is_set_per_watch_and_an_old_watch_takes_the_default(home, capsys, monkeypatch):
    ci, wid = home["ci"], home["wid"]
    with pytest.raises(ValueError):
        mayank.watch_method(ci, "ana", wid, "both")
    monkeypatch.setattr(alter.T, "_open", lambda: (ci, "ana"))
    assert alter.cmd_research(["method", wid, "two-step"]) == 0
    assert "two-step way" in capsys.readouterr().out
    check(home, "The new thermistors drift 2 C in humid air")
    assert W.DETECT_SYSTEM in home["model"].systems and W.RETRIEVAL_SYSTEM not in home["model"].systems
    mayank._update_watch(ci, "ana", wid, lambda w: w.pop("method"))
    assert mayank.watch_show(ci, "ana", wid)["method"] == "retrieval"
    c = TestClient(create_app(ci))
    h = {"Authorization": f"Bearer {home['token']}"}
    assert c.post(f"/v1/mayank/watches/{wid}/method", headers=h, json={"method": "nope"}).status_code == 422
    assert c.post(f"/v1/mayank/watches/{wid}/method", headers=h, json={"method": "two-step"}).json()["method"] == "two-step"
    audit = json.dumps(list(ci.audit.entries("ana")), default=str)
    assert "mayank.watch.method" in audit
