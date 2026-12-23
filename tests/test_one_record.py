"""One record per hypothesis (contract mayank/1): `alter research start` keeps its test on the watch. Checked:
- the test's threats become open objections with ids, the passage, its file and sha256; answered threats are kept as
  answered; the notes the judge read as supporting are kept (they used to be dropped); the watch reuses the test's
  assumptions (no second model call); what the test could not decide is kept;
- the person confirms, corrects, drops, restores or adds assumptions; the next test reads them as left;
- a decision is made on an objection by its id, resolves it, and a second decision is added, never written over;
- a check saving after the person acted keeps what they did; old records read with ids that do not change;
- the same record through the CLI (show, assume, retest), the API, and watch_show's shape."""
import json

import pytest
from fastapi.testclient import TestClient

from pcim import alter, mayank
from pcim.api import create_app
from pcim.engine import PersonalCI

FLAGS = ["--provider", "anthropic", "--model", "m-1"]
HYP = "Street trees cool city blocks"


class Model:
    model = "m-1"

    def __init__(self):
        self.systems, self.users = [], []

    def generate(self, prompt, max_tokens=None):
        from pcim import invalidate as INV
        from pcim import watch as W
        from pcim.adapters.base import ModelResponse, Usage
        self.systems.append(prompt.system)
        self.users.append(prompt.user)
        text = {INV.DECOMPOSE_SYSTEM: {"assumptions": [{"id": "a1", "text": "the loggers read true"},
                                                       {"id": "a2", "text": "the blocks were measured at the same hour"}]},
                INV.TOGETHER_SYSTEM: {"invalidators": []}, INV.COVERAGE_SYSTEM: {"coverage": []},
                W.DETECT_SYSTEM: {"threatens": True, "strength": "strong", "why": "new"}}.get(prompt.system, {"answered_by": None})
        if prompt.system in (INV.JUDGE_SYSTEM, INV.VERIFY_SYSTEM):
            lines = prompt.user.split("<notes>\n")[1].split("\n</notes>")[0].splitlines()
            notes = {ln.split("]")[0][1:]: ln for ln in lines if ln.startswith("[")}
            if prompt.system == INV.JUDGE_SYSTEM:
                text = {"verdicts": [{"note": i, "target": "a1", "strength": "strong", "type": "confound", "why": "drift",
                                      "verdict": "invalidates" if "drift" in ln or "Humidity" in ln
                                      else "supports" if "calibrated" in ln else "neutral"}
                                     for i, ln in notes.items()]}
            else:
                text = {"items": [{"note": i, "keep": True, "answered_by": None, "strength": "strong", "why": "stands"}
                                  for i, ln in notes.items() if "drift" in ln or "Humidity" in ln]}
        return ModelResponse(text=json.dumps(text), usage=Usage(1, 1), cost_usd=0.001, latency_ms=1.0,
                             stop_reason="end", model="m-1", provider="mock")


@pytest.fixture
def started(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("PCIM_HOME", str(tmp_path / "home"))
    ci = PersonalCI(tmp_path / "home", seed=0)
    token = ci.onboard("ana", "", ("mock",))["api_token"]
    ci.consent("ana", "user", "egress", provider="anthropic")
    model = Model()
    ci.set_adapter("anthropic", "m-1", model)
    monkeypatch.setattr(alter.T, "_open", lambda: (ci, "ana"))
    notes = tmp_path / "notes"
    notes.mkdir()
    (notes / "methods.md").write_text("Loggers were calibrated in June against a reference thermometer.\n\n"
                                      "The new thermistors drift 2 C in humid air.\n\nThe canopy survey was flown at noon.\n")
    assert alter.cmd_research(["start", str(notes), "--hypothesis", HYP, "--yes", *FLAGS]) == 0
    out = capsys.readouterr().out
    wid = mayank.watches(ci, "ana")["watches"][0]["id"]
    return {"ci": ci, "model": model, "wid": wid, "out": out, "token": token, "notes": notes}


def test_start_keeps_the_test_on_the_watch(started):
    from pcim import watch as W
    ci, wid = started["ci"], started["wid"]
    rec = mayank.watch_show(ci, "ana", wid)
    assert rec["contract"] == "mayank/1" and rec["hypothesis"] == HYP
    assert W.START_SYSTEM not in started["model"].systems          # the test's assumptions, no second call
    assert [x["text"] for x in rec["assumptions"]] == ["the loggers read true", "the blocks were measured at the same hour"]
    assert all(x["status"] == "proposed" for x in rec["assumptions"])
    (o,) = rec["objections"]
    assert o["origin"] == "test" and o["state"] == "open" and o["id"].startswith("obj_") and o["strength"] == "strong"
    assert "drift" in o["text"] and o["file"] == "methods.md" and len(o["sha256"]) == 64
    assert o["target"] == "a1" and o["assumption_status"] == "proposed"
    (sup,) = rec["support"]
    assert "calibrated" in sup["text"] and len(sup["sha256"]) == 64
    assert rec["test"]["notes"] == 3 and rec["test"]["unread"] == []
    assert "It rests on these assumptions" in started["out"] and "alter research assume" in started["out"]


def test_assumptions_confirmed_corrected_dropped_restored_and_added(started):
    ci, wid = started["ci"], started["wid"]
    with pytest.raises(ValueError):
        mayank.assumption_set(ci, "ana", wid, "1", "maybe")
    with pytest.raises(ValueError):
        mayank.assumption_set(ci, "ana", wid, "1", "correct", "  ")
    with pytest.raises(KeyError):
        mayank.assumption_set(ci, "ana", wid, "9", "drop")
    mayank.assumption_set(ci, "ana", wid, "1", "correct", "the loggers read within 0.2 C")
    mayank.assumption_set(ci, "ana", wid, "all", "confirm")          # only a2 is still proposed
    mayank.assumption_set(ci, "ana", wid, "a2", "drop")
    mayank.assumption_set(ci, "ana", wid, "a2", "restore")
    mayank.assumption_set(ci, "ana", wid, "-", "add", "street trees are watered")
    rec = mayank.watch_show(ci, "ana", wid)
    a = {x["id"]: x for x in rec["assumptions"]}
    assert a["a1"]["status"] == "corrected" and a["a1"]["was"] == "the loggers read true"
    assert a["a2"]["status"] == "proposed" and a["a3"] == {"id": "a3", "text": "street trees are watered", "status": "added", "was": None}
    assert [e["action"] for e in rec["assumption_log"]] == ["correct", "confirm", "drop", "restore", "add"]
    audit = json.dumps(list(ci.audit.entries("ana")), default=str)
    assert "mayank.watch.assumption" in audit and "street trees are watered" not in audit


def test_a_decision_resolves_an_objection_and_a_second_is_added_not_written_over(started):
    ci, wid = started["ci"], started["wid"]
    oid = mayank.watch_show(ci, "ana", wid)["objections"][0]["id"]
    mayank.alert_decide(ci, "ana", wid, oid, "retain", "the humid days were excluded")
    mayank.alert_decide(ci, "ana", wid, oid, "revise", "humid days matter after all", to="Street trees cool dry city blocks")
    rec = mayank.watch_show(ci, "ana", wid)
    (o,) = rec["objections"]
    assert o["state"] == "resolved" and [d["decision"] for d in o["decisions"]] == ["retain", "revise"]
    assert rec["hypothesis"] == "Street trees cool dry city blocks"
    assert [v["wording"] for v in rec["versions"]] == [HYP, "Street trees cool dry city blocks"]
    assert [h["objection"] for h in rec["history"]] == [oid, oid]


def test_retest_reads_the_assumptions_as_the_person_left_them(started):
    from pcim import invalidate as INV
    ci, wid, model = started["ci"], started["wid"], started["model"]
    mayank.assumption_set(ci, "ana", wid, "1", "correct", "the loggers read within 0.2 C")
    mayank.assumption_set(ci, "ana", wid, "2", "drop")
    ci.remember("ana", "Humidity sensors failed on the hottest days", "fact")
    model.systems.clear()
    model.users.clear()
    r = mayank.watch_retest(ci, "ana", wid)
    assert INV.DECOMPOSE_SYSTEM not in model.systems                 # the person's list, not worked out again
    judged = " ".join(u for s, u in zip(model.systems, model.users) if s == INV.JUDGE_SYSTEM)
    assert "within 0.2 C" in judged and "same hour" not in judged
    rec = mayank.watch_show(ci, "ana", wid)
    assert r["objections_added"] == 1 and len(rec["objections"]) == 2       # the drift note kept its objection
    assert {o["origin"] for o in rec["objections"]} == {"test"}


def test_a_check_saving_after_the_person_acted_keeps_what_they_did(started):
    ci, wid = started["ci"], started["wid"]
    stale = mayank._watches(ci, "ana")["watches"][wid]               # what a check loaded before the person acted
    oid = mayank.watch_show(ci, "ana", wid)["objections"][0]["id"]
    mayank.alert_decide(ci, "ana", wid, oid, "retain", "excluded")
    mayank.assumption_set(ci, "ana", wid, "all", "confirm")
    mayank._save_checked(ci, "ana", stale)
    rec = mayank.watch_show(ci, "ana", wid)
    assert rec["objections"][0]["state"] == "resolved" and len(rec["objections"][0]["decisions"]) == 1
    assert {x["status"] for x in rec["assumptions"]} == {"confirmed"}


def test_old_records_read_with_ids_that_do_not_change(started):
    ci, wid = started["ci"], started["wid"]

    def old_style(w):
        for a in w["alerts"]:
            for k in ("id", "state", "decisions", "origin"):
                a.pop(k, None)
        for x in w["assumptions"]:
            x.pop("status", None)
    mayank._update_watch(ci, "ana", wid, old_style)
    one, two = (mayank.watch_show(ci, "ana", wid) for _ in range(2))
    assert one["objections"][0]["id"] == two["objections"][0]["id"] and one["objections"][0]["state"] == "open"
    assert one["assumptions"][0]["status"] == "proposed"
    mayank.alert_decide(ci, "ana", wid, one["objections"][0]["id"], "retain", "fine")      # the id works for a decision


def test_the_cli_shows_assumes_and_retests(started, capsys):
    wid = started["wid"]
    assert alter.cmd_research(["assume", wid, "correct", "1", "the loggers read within 0.2 C", *FLAGS]) == 0
    assert alter.cmd_research(["show", wid, *FLAGS]) == 0
    out = capsys.readouterr().out
    assert "corrected" in out and "(was: the loggers read true)" in out and "obj_" in out and "supports:" in out
    assert "methods.md, sha256" in out and "alter research decide" in out
    assert alter.cmd_research(["show", wid, "--json", *FLAGS]) == 0
    assert json.loads(capsys.readouterr().out)["contract"] == "mayank/1"
    assert alter.cmd_research(["retest", wid, *FLAGS]) == 0
    assert "new objection(s)" in capsys.readouterr().out


def test_the_api_serves_the_same_record(started):
    ci, wid = started["ci"], started["wid"]
    c = TestClient(create_app(ci))
    h = {"Authorization": f"Bearer {started['token']}"}
    rec = c.get(f"/v1/mayank/watches/{wid}", headers=h).json()
    assert rec == mayank.watch_show(ci, "ana", wid)
    r = c.post(f"/v1/mayank/watches/{wid}/assumptions/a1", headers=h, json={"action": "confirm"})
    assert r.status_code == 200 and r.json()["changed"] == ["a1"]
    r = c.post(f"/v1/mayank/watches/{wid}/assumptions", headers=h, json={"text": "street trees are watered"})
    assert r.status_code == 200 and r.json()["changed"] == ["a3"]
    oid = rec["objections"][0]["id"]
    r = c.post(f"/v1/mayank/watches/{wid}/alerts/{oid}/decision", headers=h, json={"decision": "retain", "why": "fine"})
    assert r.status_code == 200
    assert c.get(f"/v1/mayank/watches/{wid}", headers=h).json()["objections"][0]["state"] == "resolved"
    assert c.get(f"/v1/mayank/watches/{wid}").status_code == 401
    assert c.get("/v1/mayank/watches/wat_nope", headers=h).status_code == 404


def test_a_retest_during_a_check_keeps_its_objections(started):
    ci, wid = started["ci"], started["wid"]
    stale = mayank._watches(ci, "ana")["watches"][wid]
    ci.remember("ana", "Humidity sensors failed on the hottest days", "fact")
    assert mayank.watch_retest(ci, "ana", wid)["objections_added"] == 1
    mayank._save_checked(ci, "ana", stale)
    assert len(mayank.watch_show(ci, "ana", wid)["objections"]) == 2


ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "docs" / "api" / "mayank-v1.schema.json"
SAMPLE = ROOT / "docs" / "api" / "mayank-v1-sample.json"
IOS_SAMPLES = (ROOT / "ios" / "MayankKit" / "Sources" / "MayankKit" / "Resources" / "mayank-v1-sample.json",
               ROOT / "ios" / "MayankKit" / "Tests" / "MayankKitTests" / "Resources" / "mayank-v1-sample.json")


def _valid(x, s, path="$"):
    """The subset of JSON Schema the contract uses: type, enum, const, required, properties, items."""
    t = s.get("type")
    kinds = {"string": str, "integer": int, "number": (int, float), "boolean": bool, "object": dict, "array": list,
             "null": type(None)}
    if t is not None:
        ok = any(isinstance(x, kinds[k]) and not (k in ("integer", "number") and isinstance(x, bool))
                 for k in ([t] if isinstance(t, str) else t))
        assert ok, f"{path}: {type(x).__name__} is not {t}"
    if "enum" in s:
        assert x in s["enum"], f"{path}: {x!r} not in {s['enum']}"
    if "const" in s:
        assert x == s["const"], f"{path}: {x!r} is not {s['const']!r}"
    if isinstance(x, dict):
        for k in s.get("required", []):
            assert k in x, f"{path}: missing {k}"
        for k, sub in s.get("properties", {}).items():
            if k in x:
                _valid(x[k], sub, f"{path}.{k}")
    if isinstance(x, list) and "items" in s:
        for i, v in enumerate(x):
            _valid(v, s["items"], f"{path}[{i}]")


def test_the_record_and_its_sample_keep_to_contract_mayank_1(started):
    """docs/api/mayank-v1.schema.json is what the page and the iOS app read; the sample is their shared fixture.
    PCIM_WRITE_SAMPLE=1 writes the sample again from this synthetic record."""
    import os
    ci, wid = started["ci"], started["wid"]
    mayank.assumption_set(ci, "ana", wid, "1", "correct", "the loggers read within 0.2 C")
    mayank.assumption_set(ci, "ana", wid, "2", "confirm")
    ci.remember("ana", "Humidity sensors failed on the hottest days", "fact")
    mayank.watch_retest(ci, "ana", wid)
    first = mayank.watch_show(ci, "ana", wid)["objections"][-1]["id"]
    mayank.alert_decide(ci, "ana", wid, first, "retain", "the humid days were excluded before the analysis", keep_note=False)
    rec = mayank.watch_show(ci, "ana", wid)
    schema = json.loads(SCHEMA.read_text())
    _valid(rec, schema)
    if os.environ.get("PCIM_WRITE_SAMPLE"):
        for p in (SAMPLE, *IOS_SAMPLES):
            p.write_text(json.dumps(rec, indent=1, sort_keys=True) + "\n")
    sample = json.loads(SAMPLE.read_text())
    _valid(sample, schema)
    assert {o["state"] for o in sample["objections"]} == {"open", "resolved"} and sample["support"]


def test_the_ios_app_reads_the_same_sample():
    """The iOS package bundles the contract's sample twice (for the app and for its tests). A copy that drifts from
    docs/api/mayank-v1-sample.json tests the Swift models against a record the server no longer writes."""
    for p in IOS_SAMPLES:
        assert p.read_bytes() == SAMPLE.read_bytes(), \
            f"{p.relative_to(ROOT)} differs from the contract's sample: PCIM_WRITE_SAMPLE=1 writes all three"
