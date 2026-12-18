"""Smoke test: the scoped OMEGA offline harness (experiments/omega) runs against this checkout."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
OMEGA = REPO / "experiments" / "omega"


def test_sets_match_preregistration():
    prereg = (OMEGA / "PREREGISTRATION.md").read_text()
    for name in ("t2_claims.json", "t7_followups.json"):
        assert hashlib.sha256((OMEGA / "sets" / name).read_bytes()).hexdigest() in prereg
    cases = json.loads((OMEGA / "sets" / "t2_claims.json").read_text())["cases"]
    assert len(cases) >= 60 and {c["truth"] for c in cases} == {"supported", "contested", "unsupported", "contradicted", "partial"}


def test_harness_runs_and_pairs(tmp_path):
    out = tmp_path / "res"
    r = subprocess.run([sys.executable, str(OMEGA / "run.py"), "--src", str(REPO / "src"), "--label", "smoke",
                        "--tracks", "t2,t7", "--out", str(out), "--timeout", "300"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    res = json.loads((out / "results.json").read_text())
    assert res["tracks"]["t2"]["status"] == "ok" and len(res["tracks"]["t2"]["rows"]) >= 60
    assert res["tracks"]["t7"]["status"] == "ok"
    rep = subprocess.run([sys.executable, str(OMEGA / "report.py"), "--before", str(out), "--after", str(out)], capture_output=True, text=True)
    assert rep.returncode == 0 and "McNemar" in rep.stdout


def test_missing_feature_is_not_available(tmp_path):
    empty = tmp_path / "src"
    empty.mkdir()
    out = tmp_path / "res"
    r = subprocess.run([sys.executable, str(OMEGA / "run.py"), "--src", str(empty), "--label", "none", "--tracks", "t2", "--out", str(out)],
                       capture_output=True, text=True)
    assert r.returncode == 0
    assert json.loads((out / "results.json").read_text())["tracks"]["t2"]["status"] in ("not_available", "error")
