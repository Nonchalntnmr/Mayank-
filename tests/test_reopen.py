"""Objections that come back, and threats worth an alert (mayank._same_resolved, _answer_gone, materiality). Checked:
- a new note making the same argument as a resolved objection, which nothing the person kept answers (their reasons
  included), reopens that objection with the new evidence on it, and is announced; a different argument is a new
  open objection;
- a repeat that the person's kept reasons answer stays quiet: muted, the objection still resolved;
- when the note that answered a threat is deleted, the threat comes back, reopened;
- a slight threat is kept on the record (material false) and not announced; the digest counts it as minor and lists
  a reopening;
- the record still keeps to contract mayank/1."""
import json

import pytest

from pcim import mayank
from pcim.engine import PersonalCI
from pcim.workspace import Workspace

HYP = "Street trees cool city blocks"


class Model:
    model = "m-1"

    def generate(self, prompt, max_tokens=None):
        from pcim import watch as W
        from pcim.adapters.base import ModelResponse, Usage
        u = prompt.user
        if prompt.system == W.START_SYSTEM:
            text = {"assumptions": [{"text": "the loggers read true"}]}
        elif prompt.system == W.DETECT_SYSTEM:
            note = u.split("The new note:")[1].lower()
            text = {"threatens": True, "strength": "slight" if "minor" in note else "strong",
                    "why": "humidity biases the logger readings" if "humid" in note else "the sampling missed shaded blocks"}
        else:      # the answer step: the person's kept decision answers a repeat
            older = u.split("Older notes:\n")[1].split("\n\nThe flagged note")[0]
            mine = [ln.split("]")[0][1:] for ln in older.splitlines() if "My decision" in ln]
            flagged = u.split("The flagged note:")[1].lower()
            text = {"answered_by": mine[0] if mine and "repeat" in flagged else None, "why": "your reasons cover it"}
        return ModelResponse(text=json.dumps(text), usage=Usage(1, 1), cost_usd=0.001, latency_ms=1.0,
                             stop_reason="end", model="m-1", provider="mock")


@pytest.fixture
def w(tmp_path, monkeypatch):
    monkeypatch.setenv("PCIM_HOME", str(tmp_path / "home"))
    ci = PersonalCI(tmp_path / "home", seed=0)
    ci.onboard("ana", "", ("mock",))
    ci.consent("ana", "user", "egress", provider="anthropic")
    ci.set_adapter("anthropic", "m-1", Model())
    ws = Workspace(ci)
    wid = mayank.watch_start(ci, "ana", HYP, provider="anthropic", model="m-1", ws=ws)["id"]
    ci.remember("ana", "The new thermistors drift in humid air", "fact")
    r = mayank.watch_check(ci, "ana", ws=ws)
    assert len(r["alerts"]) == 1
    return {"ci": ci, "wid": wid, "ws": ws, "oid": r["alerts"][0]["id"]}


def check(w, text):
    w["ci"].remember("ana", text, "fact")
    return mayank.watch_check(w["ci"], "ana", ws=w["ws"])


def test_the_same_argument_unanswered_reopens_the_resolved_objection(w):
    ci, wid, oid = w["ci"], w["wid"], w["oid"]
    mayank.alert_decide(ci, "ana", wid, oid, "retain", "the humid days were excluded", keep_note=False)
    r = check(w, "Humid nights bias the second logger set as well")
    assert [a["id"] for a in r["alerts"]] == [oid] and r["alerts"][0]["reopened_by"]
    rec = mayank.watch_show(ci, "ana", wid)
    (o,) = rec["objections"]
    assert o["state"] == "reopened" and "Humid nights" in o["reopened"][0]["text"] and len(o["reopened"][0]["sha256"]) == 64
    assert [d["decision"] for d in o["decisions"]] == ["retain"]            # the earlier decision is kept
    mayank.alert_decide(ci, "ana", wid, oid, "revise", "humidity matters", to="Street trees cool dry city blocks")
    assert mayank.watch_show(ci, "ana", wid)["objections"][0]["state"] == "resolved"


def test_a_different_argument_is_a_new_open_objection(w):
    ci, wid, oid = w["ci"], w["wid"], w["oid"]
    mayank.alert_decide(ci, "ana", wid, oid, "retain", "the humid days were excluded", keep_note=False)
    check(w, "Shaded blocks were never sampled")
    states = sorted(o["state"] for o in mayank.watch_show(ci, "ana", wid)["objections"])
    assert states == ["open", "resolved"]


def test_a_repeat_the_kept_reasons_answer_stays_quiet_until_they_are_deleted(w):
    ci, wid, oid = w["ci"], w["wid"], w["oid"]
    kept = mayank.alert_decide(ci, "ana", wid, oid, "retain", "the humid days were excluded")["kept_note"]
    r = check(w, "repeat: humid air again biases the loggers")
    assert r["alerts"] == []
    rec = mayank.watch_show(ci, "ana", wid)
    assert rec["objections"][0]["state"] == "resolved" and rec["counts"]["answered"] == 1
    ci.memory.delete("ana", kept)                                         # the answer is gone
    r = check(w, "An unrelated note about street names")
    rec = mayank.watch_show(ci, "ana", wid)
    back = [o for o in rec["objections"] if o["state"] == "reopened"]
    assert len(back) == 1 and "repeat" in back[0]["text"] and back[0]["reopened"][0]["answered_by"] == kept
    assert rec["counts"]["answered"] == 0 and any(a["id"] == back[0]["id"] for a in r["alerts"])


def test_a_slight_threat_is_kept_and_not_announced(w):
    ci, wid = w["ci"], w["wid"]
    mayank.digest(ci, "ana")                                              # mark: only what follows is new
    r = check(w, "A minor caveat: the shade cloth frayed")
    assert r["alerts"] == []
    rec = mayank.watch_show(ci, "ana", wid)
    slight = [o for o in rec["objections"] if o["strength"] == "slight"]
    assert len(slight) == 1 and slight[0]["material"] is False and slight[0]["state"] == "open"
    d = mayank.digest(ci, "ana", mark=False)
    assert d["minor"] == 1 and d["alerts"] == []


def test_the_digest_lists_a_reopening(w):
    ci, wid, oid = w["ci"], w["wid"], w["oid"]
    mayank.alert_decide(ci, "ana", wid, oid, "retain", "the humid days were excluded", keep_note=False)
    mayank.digest(ci, "ana")
    check(w, "Humid nights bias the second logger set as well")
    d = mayank.digest(ci, "ana", mark=False)
    assert [a["id"] for a in d["alerts"]] == [oid] and d["alerts"][0]["reopened"]


def test_the_record_still_keeps_to_the_contract(w):
    from test_one_record import SCHEMA, _valid
    ci, wid, oid = w["ci"], w["wid"], w["oid"]
    mayank.alert_decide(ci, "ana", wid, oid, "retain", "excluded", keep_note=False)
    check(w, "Humid nights bias the second logger set as well")
    _valid(mayank.watch_show(ci, "ana", wid), json.loads(SCHEMA.read_text()))
