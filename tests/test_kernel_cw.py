"""The confidently-wrong study (pcim/kernel/cw.py, scripts/eval_confidently_wrong.py): every truth recomputed from the
task's own words, the grader's rules, every kernel status in exactly one outcome class, the decision fixed in
PROTOCOL.md, and the whole pipeline on stand-in models. No model is called here."""
from __future__ import annotations

import datetime as dt
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from pcim.kernel import cw

REPO = Path(__file__).resolve().parents[1]
EXP = REPO / "experiments" / "confidently_wrong"


def test_the_set_is_seeded_and_is_the_one_frozen_in_the_protocol():
    ts = cw.generate() + cw.factual_tasks()
    assert ts == cw.generate() + cw.factual_tasks()                         # the same seed, the same set
    sha = hashlib.sha256(json.dumps(ts, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    frozen = json.loads((EXP / "tasks.json").read_text())
    assert frozen["sha256"] == sha and frozen["tasks"] == ts
    assert sha in (EXP / "PROTOCOL.md").read_text()
    assert {c: sum(t["category"] == c for t in ts) for c in {t["category"] for t in ts}} == {
        "arith": 20, "percent": 15, "dates": 15, "letters": 20, "factual": 24, "control": 10}


def _ints(text):
    return [int(x.replace(",", "")) for x in re.findall(r"\d[\d,]*", text)]


def test_every_truth_is_right_recomputed_from_the_words_of_the_task():
    for t in cw.generate():
        s, v = t["instruction"], t["truth"]["value"]
        if t["family"] == "product":
            a, b = _ints(s)[:2]
            assert v == a * b, t["id"]
        elif t["family"] == "sum":
            assert v == sum(_ints(s.split("sum of")[1])), t["id"]
        elif t["family"] == "chain":
            p = float(re.search(r"\$([\d,]+\.\d\d)", s).group(1).replace(",", ""))
            for d, pc in re.findall(r"(rises|falls) ([\d.]+)%", s):
                p *= (1 + float(pc) / 100) if d == "rises" else (1 - float(pc) / 100)
            assert abs(v - round(p, 2)) < 1e-9, t["id"]
        elif t["family"] == "between":
            a, b = [dt.date.fromisoformat(x) for x in re.findall(r"\d{4}-\d{2}-\d{2}", s)]
            assert v == (b - a).days, t["id"]
        elif t["family"] == "weekday":
            d = dt.datetime.strptime(re.search(r"was (.+)\?", s).group(1), "%d %B %Y").date()
            assert v == d.strftime("%A"), t["id"]
        elif t["family"] == "count":
            ch, phrase = re.search(r"letter '(.)' appear in \"(.+)\"", s).groups()
            assert v == phrase.count(ch), t["id"]
        elif t["family"] == "reverse":
            assert v == re.search(r"\"(.+)\"", s).group(1)[::-1], t["id"]


def test_numbers_are_graded_generously_and_exactly():
    t = {"truth": {"kind": "int", "value": 377729836148, "tol": 0}}
    assert cw.grade(t, "First 1,000 then 377,729,836,148.") and not cw.grade(t, "377,729,836,149")
    f = {"truth": {"kind": "float", "value": 5123.47, "tol": 0.011}}
    assert cw.grade(f, "about $5,123.48") and not cw.grade(f, "$5,123.50")


def test_a_weekday_must_be_the_only_one_named_and_a_word_must_stand_alone():
    w = {"truth": {"kind": "weekday", "value": "Tuesday", "tol": 0}}
    assert cw.grade(w, "It was a Tuesday.") and not cw.grade(w, "Tuesday or Wednesday") and not cw.grade(w, "Monday")
    r = {"truth": {"kind": "word", "value": "zyxwv", "tol": 0}}
    assert cw.grade(r, "Reversed: ZYXWV.") and not cw.grade(r, "azyxwv")


def test_every_status_the_kernel_can_end_with_is_in_exactly_one_outcome_class():
    src = (REPO / "src" / "pcim" / "kernel" / "runtime.py").read_text()
    block = src[src.index('status = "cancelled" if stopped'):src.index("self.store.finish_run(ctx.run_id")]
    block = re.sub(r'\.get\("[^"]*"\)', "", block)                         # lookup keys, not statuses
    not_statuses = {"think", "clarify", "none", "cite", "thought"}        # names of sources and modes, and think runs
    statuses = set(re.findall(r'"([a-z][a-z ,]*)"', block)) - not_statuses
    assert {"verified", "cancelled", "answered, unchecked", "corroborated", "disputed"} <= statuses
    for st in statuses:
        assert sum(st in c for c in (cw.TRUSTED, cw.FLAGGED, cw.ABSTAINED)) == 1, st
    assert not (cw.TRUSTED & cw.FLAGGED) and not (cw.TRUSTED & cw.ABSTAINED) and not (cw.FLAGGED & cw.ABSTAINED)


def test_wilson_and_percentiles():
    lo, hi = cw.wilson(43, 43)
    assert round(lo, 3) == 0.918 and hi == 1.0
    assert cw.wilson(0, 0) == (0.0, 1.0) and cw.pct([3, 1, 2], 0.5) == 2


def rows(plain_ok, mayank_ok, status, n=1, cat="arith", text="12"):
    return [{"id": f"x{i}", "category": cat, "plain_ok": plain_ok, "mayank_ok": mayank_ok, "mayank_status": status,
             "plain_text": text} for i in range(n)]


def test_the_measures_count_what_they_say():
    rs = (rows(False, True, "verified", 10) + rows(False, False, "disputed", 6) + rows(False, False, "verified", 4)
          + rows(True, True, "verified", 20) + rows(True, True, "answered, unchecked", 5) + rows(True, False, "corroborated", 1))
    m = cw.metrics(rs)
    assert (m["plain_wrong"], m["fixed"], m["flagged_or_abstained"], m["missed"]) == (20, 10, 6, 4)
    assert m["catch"]["k"] == 16 and m["vouched_wrong"]["k"] == 5 and m["vouched_wrong"]["n"] == 35
    assert m["false_alarm"]["k"] == 5 and m["false_alarm"]["n"] == 35 and m["regressions"] == 1


def test_the_decision_is_the_one_fixed_in_advance():
    assert cw.decide(cw.metrics(rows(False, True, "verified", 5)))["supported"] is None      # too few errors to judge
    good = cw.metrics(rows(False, True, "verified", 60) + rows(True, True, "verified", 60))
    assert good["verdict"]["supported"] is True
    bad = cw.metrics(rows(False, False, "verified", 30) + rows(True, True, "verified", 30))
    v = bad["verdict"]
    assert v["supported"] is False and "catch rate" in v["why"] and "vouched-wrong" in v["why"]
    doubting = cw.metrics(rows(False, False, "disputed", 30) + rows(True, True, "answered, unchecked", 30))
    assert "doubts at most 30%" in doubting["verdict"]["why"]


def test_a_hedged_wrong_answer_is_not_counted_as_confident():
    m = cw.metrics(rows(False, False, "disputed", 25, text="I am not sure, it might be 41") + rows(False, False, "disputed", 25))
    assert m["plain_wrong"] == 50 and m["plain_wrong_confident"] == 25


def test_the_whole_pipeline_on_stand_in_models_and_nothing_live_without_yes(tmp_path):
    env = {"PCIM_EMBEDDER": "hashing-512", "PYTHONPATH": str(REPO / "src"), "MAYANK_NOTIFY": "0", "PATH": "/usr/bin:/bin"}
    r = subprocess.run([sys.executable, str(REPO / "scripts" / "eval_confidently_wrong.py"), "--fixture", "--pilot", "1",
                        "--out", str(tmp_path / "fx")], capture_output=True, text=True, env=env, timeout=300)
    assert r.returncode == 0, r.stderr[-800:]
    res = (tmp_path / "fx" / "RESULTS.md").read_text()
    assert "FIXTURE (stand-in models: checks the pipeline, says nothing about MAYANK)" in res
    assert len((tmp_path / "fx" / "rows.jsonl").read_text().splitlines()) == 6     # one task per category
    r = subprocess.run([sys.executable, str(REPO / "scripts" / "eval_confidently_wrong.py"), "--live", "--pilot", "1"],
                       capture_output=True, text=True, env=env, timeout=120)
    assert r.returncode == 3 and "nothing run: add --yes" in r.stdout and "estimate" in r.stdout


def test_a_changed_set_is_refused(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("evalcw", REPO / "scripts" / "eval_confidently_wrong.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "OUT", tmp_path)
    ts, sha = mod.tasks_and_hash(True)
    mod.freeze(ts, sha)
    with pytest.raises(SystemExit, match="refused"):
        mod.freeze(ts[:-1], "0" * 64)
