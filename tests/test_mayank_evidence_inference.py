"""MAYANK keeps evidence apart from inference: in the field, a relation that is not a recorded fact says so. A model's
suggestions (a hypothesis's assumptions, counterexamples, strongest objection and proposed test; a debate's
arguments) are "inferred", a contradiction ALTER's own check found between memories is "detected", and what ALTER
recorded (structure, the audit, the person's own note links and stated dependencies) carries no mark. Built from the
demonstration seeder's home, through the same mayank.build the page reads."""
import subprocess
import sys
from collections import Counter
from pathlib import Path

from pcim import mayank
from pcim.engine import PersonalCI
from pcim.exchange import ClaimLedger
from pcim.governor import Governor
from pcim.tasks import TaskQueue
from pcim.workspace import Workspace

REPO = Path(__file__).resolve().parents[1]
JUDGED = {("counter", "contradicts"), ("alternative", "contradicts"), ("assumption", "supports"), ("experiment", "tests"),
          ("argument", "supports"), ("argument", "contradicts")}


def test_relations_say_when_they_are_a_models_suggestion_or_alters_finding(tmp_path):
    home = tmp_path / "demo"
    r = subprocess.run([sys.executable, str(REPO / "scripts" / "mayank_demo.py"), "--home", str(home)], capture_output=True,
                       text=True, env={"PCIM_EMBEDDER": "hashing-512", "PATH": "/usr/bin:/bin"}, timeout=300)
    assert r.returncode == 0, r.stderr
    ci = PersonalCI(home)
    uid = ci.user_for_token((home / "token").read_text().strip())
    ws = Workspace(ci)
    ledger = ClaimLedger(ws)
    f = mayank.build(ci, uid, ws=ws, queue=TaskQueue(ws, Governor(ws), claims=ledger), ledger=ledger)
    kind = {e["id"]: e["kind"] for e in f["entities"]}
    seen = Counter()
    for ln in f["links"]:
        k = (kind.get(ln["a"]), ln["rel"])
        if k in JUDGED:
            assert ln.get("how") == "inferred", ln                      # a model wrote it: never shown as a fact
            seen["inferred"] += 1
        elif ln.get("how") == "detected":
            assert ln["rel"] == "contradicts", ln
            seen["detected"] += 1
        else:
            assert "how" not in ln, ln                                   # everything else is a recorded fact
            seen[ln["rel"]] += 1
    assert seen["inferred"] >= 5, seen                                   # the demonstration has the model's work to mark
    for rel in ("part_of", "rests_on", "informed"):
        assert seen[rel] > 0, (rel, seen)                                # and recorded facts stay unmarked


DASH = REPO / "src" / "pcim" / "dashboard"


def test_the_page_draws_and_names_what_is_not_a_recorded_fact():
    app = (DASH / "mayank-app.js").read_text()
    lines = app[app.index("function buildLines() {"):app.index("function buildLines() {") + 6000]
    assert "gap = l.how && j % 2 === 1" in lines                                # dashed in the field
    assert 'const HOW_WORDS = { inferred: "a model\'s suggestion", detected: "found by ALTER\'s check" };' in app
    assert "rel(j, n, how)" in app and "relPhrase(l.rel, true)" in app            # marked, and in plain words, in the inspector
    assert "Lines: solid, a relation ALTER recorded; dashed, a model's suggestion or ALTER's own check" in app
    assert "Every filament is a relation ALTER recorded" not in app               # the network's note no longer says so


def test_the_inspector_says_why_a_record_is_here_from_what_is_recorded():
    app = (DASH / "mayank-app.js").read_text()
    why = app[app.index("function whyHere(i) {"):app.index("function whyHere(i) {") + 2500]
    for k in ('"came from"', '"sits"', '"lit"', '"holds"', '"judged"'):
        assert k in why, k
    origin = app[app.index("function originOf(e) {"):app.index("function placeOf(e) {")]
    assert "From your notes folder" in origin and "Made up for this demonstration; no model was called." in origin
    assert "a model's work, not a recorded fact." in origin
    assert "h += whyHere(i);" in app
