"""The MAYANK interaction gauntlet (scripts/mayank_gauntlet.mjs), engine part, in node: the spatial brief's tests that
need no person, on the real hand engine and the renderer's camera, fed synthetic hands with the tracker's jitter.

Every test it counts as passed must still pass; a target it misses must be reported as missed, with its figures, never
quietly dropped; and the tests that need a person, a camera or particular hardware are never counted as passed."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MUST_PASS = {"01", "01b", "01c", "03", "04", "05", "06", "07", "08", "11", "12", "18", "22b", "22c"}
MEASURED = {"22a"}                                   # reported with its figures; a miss until the latency target is met
PERSON = {"16", "17", "19", "20", "22d"}


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_the_gauntlet_engine_tests_pass_and_say_what_they_miss():
    r = subprocess.run(["node", str(ROOT / "scripts" / "mayank_gauntlet.mjs"), "--json", "--seconds", "20"],
                       capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    out = json.loads(r.stdout)
    tests = {t["id"]: t for t in out["tests"]}
    assert MUST_PASS | MEASURED | PERSON <= set(tests), sorted(set(tests))
    failed = {i: tests[i]["figures"] for i in MUST_PASS if tests[i]["pass"] is not True}
    assert not failed, json.dumps(failed, indent=1)[:3000]
    for i in MEASURED:
        assert tests[i]["pass"] in (True, False) and tests[i]["figures"] and tests[i]["target"], tests[i]
    for i in PERSON:
        assert tests[i]["kind"] == "person" and tests[i]["pass"] is None, tests[i]
    assert all(t["kind"] in ("engine", "person") for t in out["tests"]), "the page tests run only when asked (--page)"


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_the_gauntlet_replays_a_recording(tmp_path):
    frames = []
    for k in range(60):                                # a hand that closes, moves a little, opens: mayank-hands/1
        x = 0.4 + (0.1 * (k - 20) / 20 if 20 <= k < 40 else 0.1 if k >= 40 else 0)
        pose_fist = 5 <= k < 50
        lm = [[x, 0.6, 0]] + [[x + (i % 4 - 1.5) * 0.02, 0.5 - (0 if pose_fist else 0.05 * (i % 4)), 0] for i in range(20)]
        frames.append({"t": k / 30, "hands": [{"label": "Right", "score": 0.9, "lm": lm}]})
    rec = tmp_path / "hands.json"
    rec.write_text(json.dumps({"format": "mayank-hands/1", "frames": frames}))
    r = subprocess.run(["node", str(ROOT / "scripts" / "mayank_gauntlet.mjs"), "--json", "--seconds", "5", "--recording", str(rec)],
                       capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr[-2000:]
    rec_t = [t for t in json.loads(r.stdout)["tests"] if t["id"] == "rec"]
    assert rec_t and rec_t[0]["kind"] == "recording" and "60 frames" in rec_t[0]["name"], rec_t
    figs = rec_t[0]["figures"]
    assert figs["gaps over 100 ms"] == 0 and abs(figs["tracker frame interval, ms"]["p50"] - 33.3) < 0.5, figs
