"""Repairs after the sprint's own reviews and MAYANK's run on itself. Checked:
- a table fragment or a few words is not shown as support; what is shown is the judge's reading, `verified` false;
- a file name two added files share is shown with its folder (one used alone keeps its name);
- a test's objections carry the argument they make, so the same argument can be shown once;
- confirming every assumption at once is logged as such;
- an objection the person resolved, or a threat only their own reasons answered, can be reopened by them, with
  their reason, without deleting anything; the record and the digest say when the answer was their own reasons."""
import json

import pytest
from fastapi.testclient import TestClient

from pcim import alter, invalidate as INV, mayank
from pcim.api import create_app
from test_one_record import HYP, started  # noqa: F401  (the fixture)
from test_reopen import check, w  # noqa: F401  (the fixture)


def test_a_table_fragment_or_a_few_words_is_not_evidence():
    assert INV.evidence_like("Loggers were calibrated in June against a reference thermometer.")
    assert not INV.evidence_like("| arm | threats caught | decoys alerted |\n|---|---|---|")
    assert not INV.evidence_like("Calibrated in June.")


def test_supporting_notes_are_the_judges_unverified_reading(started):
    (sup,) = mayank.watch_show(started["ci"], "ana", started["wid"])["support"]
    assert sup["verified"] is False and "calibrated" in sup["text"]


def test_a_shared_file_name_is_shown_with_its_folder(tmp_path, started):
    ci = started["ci"]
    for d in ("watch", "invalidate"):
        (tmp_path / d).mkdir()
        (tmp_path / d / "RESULTS.md").write_text(f"The {d} experiment found nothing remarkable in its runs.\n")
    (tmp_path / "alone.md").write_text("A note that has a file name of its own and no twin anywhere.\n")
    alter.research_add(ci, "ana", [str(tmp_path / "watch"), str(tmp_path / "invalidate"), str(tmp_path / "alone.md")])
    from pcim.types import utcnow
    names = {(i.provenance or {}).get("title") for i in ci.memory.current("ana", utcnow())}
    assert {"watch/RESULTS.md", "invalidate/RESULTS.md", "alone.md"} <= names


def test_a_tests_objections_carry_their_argument(started):
    (o,) = mayank.watch_show(started["ci"], "ana", started["wid"])["objections"]
    assert o["argument"] and o["argument"].endswith(":1")


def test_confirming_all_at_once_is_logged_as_such(started):
    ci, wid = started["ci"], started["wid"]
    mayank.assumption_set(ci, "ana", wid, "1", "confirm")
    mayank.assumption_set(ci, "ana", wid, "all", "confirm")
    log = mayank.watch_show(ci, "ana", wid)["assumption_log"]
    assert [e.get("bulk", False) for e in log] == [False, True]


def test_the_person_reopens_a_resolved_objection_with_their_reason(w):
    ci, wid, oid = w["ci"], w["wid"], w["oid"]
    mayank.alert_decide(ci, "ana", wid, oid, "retain", "the humid days were excluded", keep_note=False)
    with pytest.raises(ValueError):
        mayank.objection_reopen(ci, "ana", wid, oid, "  ")
    with pytest.raises(KeyError):
        mayank.objection_reopen(ci, "ana", wid, "obj_nope", "why not")
    mayank.objection_reopen(ci, "ana", wid, oid, "the exclusion script may have failed")
    (o,) = mayank.watch_show(ci, "ana", wid)["objections"]
    assert o["state"] == "reopened" and o["reopened"][-1]["by"] == "you" and len(o["decisions"]) == 1
    audit = json.dumps(list(ci.audit.entries("ana")), default=str)
    assert "mayank.watch.reopen" in audit and "exclusion script" not in audit


def test_a_threat_only_their_own_reasons_answered_is_flagged_and_can_be_reopened(w, capsys, monkeypatch):
    ci, wid, oid = w["ci"], w["wid"], w["oid"]
    mayank.alert_decide(ci, "ana", wid, oid, "retain", "the humid days were excluded")
    mayank.digest(ci, "ana")
    check(w, "repeat: humid air again biases the loggers")
    rec = mayank.watch_show(ci, "ana", wid)
    (muted,) = rec["answered"]
    assert muted["by_your_reasons"] is True
    d = mayank.digest(ci, "ana", mark=False)
    assert d["muted"]["count"] == 1 and d["muted"]["examples"][0]["by_your_reasons"] is True
    monkeypatch.setattr(alter.T, "_open", lambda: (ci, "ana"))
    assert alter.cmd_research(["show", wid]) == 0
    assert "answered only by your own earlier reasons" in capsys.readouterr().out
    assert alter.cmd_research(["reopen", wid, muted["note"], "my", "reasons", "do", "not", "cover", "this"]) == 0
    rec = mayank.watch_show(ci, "ana", wid)
    assert rec["counts"]["answered"] == 0 and any(o["state"] == "reopened" and o["note"] == muted["note"]
                                                   for o in rec["objections"])


def test_the_api_reopens(started):
    ci, wid = started["ci"], started["wid"]
    oid = mayank.watch_show(ci, "ana", wid)["objections"][0]["id"]
    mayank.alert_decide(ci, "ana", wid, oid, "retain", "fine", keep_note=False)
    c = TestClient(create_app(ci))
    h = {"Authorization": f"Bearer {started['token']}"}
    assert c.post(f"/v1/mayank/watches/{wid}/alerts/{oid}/reopen", headers=h, json={}).status_code == 422
    r = c.post(f"/v1/mayank/watches/{wid}/alerts/{oid}/reopen", headers=h, json={"why": "it should stand"})
    assert r.status_code == 200 and r.json()["state"] == "reopened"
    assert c.post(f"/v1/mayank/watches/{wid}/alerts/{oid}/reopen", json={"why": "x"}).status_code == 401


def test_show_prints_an_argument_once_and_all_with_all(started, capsys, monkeypatch):
    ci, wid = started["ci"], started["wid"]

    def twin(w):    # a second objection making the first one's argument
        a = dict(w["alerts"][0])
        a.update(note="other", at="2026-12-23T00:00:00+00:00", id="obj_twin")
        w["alerts"].append(a)
    mayank._update_watch(ci, "ana", wid, twin)
    monkeypatch.setattr(alter.T, "_open", lambda: (ci, "ana"))
    assert alter.cmd_research(["show", wid]) == 0
    out = capsys.readouterr().out
    ids = [o["id"] for o in mayank.watch_show(ci, "ana", wid)["objections"]]
    assert f"  {ids[0]}  open" in out and f"+ 1 more objection(s) making an argument shown above: {ids[1]}" in out
    assert f"  {ids[1]}  open" not in out
    assert alter.cmd_research(["show", wid, "--all"]) == 0
    out = capsys.readouterr().out
    assert f"  {ids[1]}  open" in out and "more objection(s)" not in out


def test_the_report_counts_what_was_done_with_the_record_never_its_words(started):
    ci, wid = started["ci"], started["wid"]
    mayank.assumption_set(ci, "ana", wid, "1", "correct", "the loggers read within 0.2 C")
    mayank.assumption_set(ci, "ana", wid, "all", "confirm")
    oid = mayank.watch_show(ci, "ana", wid)["objections"][0]["id"]
    mayank.alert_decide(ci, "ana", wid, oid, "retain", "excluded", keep_note=False)
    mayank.objection_reopen(ci, "ana", wid, oid, "on second thought")
    rep = mayank.watch_report(ci, "ana")
    t = rep["total"]
    assert (t["assumptions_corrected"], t["assumptions_confirmed"], t["assumptions_confirmed_in_bulk"]) == (1, 1, 1)
    assert (t["objections_reopened"], t["reopened_by_you"], t["reopened_by_evidence"]) == (1, 1, 0)
    text = json.dumps(rep)
    assert "within 0.2 C" not in text and "second thought" not in text and HYP not in text
