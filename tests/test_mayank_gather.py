"""Gather: explored, a thought brings the field to it. Checked in node, on the app's own functions against a field of
made-up positions: the records the search lights (36 at most, closest first) gather around the middle of the open part
of the page, each exactly as near the centre as it is close to the thought, none on top of another; the rest steps
back, never nearer, past the gathering; a second thought gathers in the same place and pushes nothing further; a
thought too thin to gather ends a gathering; and only the gathering's own spotlight goes out with it. Checked against
the source: every way out (put the field back, Esc, the strip's x, another form, going home, another intent) returns
the field; the strip carries the control and is tidied when it ends; a live refresh keeps it; the gathered are named
closest first without covering each other; and the form's structure dims while it holds. And the strip says what the
gathered are, from their own kinds, beliefs and links: beliefs first, with how sure you are of them, then the kinds most
of them are, then where they disagree."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

DASH = Path(__file__).resolve().parents[1] / "src" / "pcim" / "dashboard"
APP = (DASH / "mayank-app.js").read_text()
GL = (DASH / "mayank-gl.js").read_text()


def fn(name):
    """The source of one top-level function of the app, up to the next top-level declaration."""
    start = APP.index(f"function {name}(")
    m = re.compile(r"^(?:async function|function|const|let|//) ", re.M).search(APP, APP.index("\n", start) + 1)
    return APP[start:m.start()]


GATHER_CONSTS = "\n".join(re.findall(r"^const GATHER[ _A-Z].*$", APP, re.M))

SCRIPT = r"""
import assert from "node:assert/strict";
const LIT_AT = 0.35, N = 80;
let seed = 7; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
const form = new Float32Array(N * 3).map(() => rnd() * 2.4 - 1.2);
const S = { model: { entities: Array.from({ length: N }, (_, i) => ({ id: "r" + i })) }, search: new Map(), pulled: new Map(),
            spot: null, spotTo: 0, form: "human" };
const R = { camera: { radius: 3.3, target: [0.1, 0.2, -0.1] }, last: null,
            currentPositions: () => (R.last ? Float32Array.from(R.last.to) : form.slice()),   // a morph that has landed
            updateTargets: (layer, from, to) => { R.last = { layer, to: Array.from(to) }; },
            startMorph: () => {} };
const REDUCED = { matches: false };
let putBacks = 0;
const putBack = () => { putBacks++; ungather(); S.pulled.clear(); };
const buildLines = () => {}, pulledUi = () => {}, $ = () => null;
const openOffset = () => [0.05, 0, 0];                   // the open part of the page centres 0.05 off the camera's target
const formPositions = () => ({ ent: form });
__GATHER__
const dist = (p, c) => Math.hypot(p[0] - c[0], p[1] - c[1], p[2] - c[2]);
const at = (a, i) => [a[i * 3], a[i * 3 + 1], a[i * 3 + 2]];

// a thought: 45 results, closest first; 39 of them are lit (within 0.35 of the closest), and 36 gather
const found = Array.from({ length: 45 }, (_, k) => ({ i: (k * 7) % N, score: 0.9 * (1 - k / 60) }));
const light = list => { S.search = new Map(); for (const x of list) { const s = Math.min(1, x.score / list[0].score); if (s > LIT_AT) S.search.set(x.i, s); } };
light(found);
assert.equal(S.search.size, 39);
assert.equal(gatherAround(found), 36);
const c = GATHER.centre;
assert.deepEqual(c.map(v => +v.toFixed(9)), [0.05, 0.2, -0.1]);       // the middle of what is open, not the camera's target
const gathered = found.slice(0, 36).map(x => x.i);
assert.deepEqual([...S.pulled.keys()], gathered);                     // the closest lit, in order
const to = R.last.to;
let prev = -1;
for (const i of gathered) {
  const d = dist(at(to, i), c), want = 0.10 + 0.62 * (1 - S.search.get(i)) / (1 - LIT_AT);
  assert.ok(Math.abs(d - want) < 1e-6, `record ${i}: ${d} from the centre, ${want} wanted`);
  assert.ok(d >= prev - 1e-9, "the closer a record is, the nearer the centre"); prev = d;
}
let closest = Infinity;
for (let a = 0; a < gathered.length; a++) for (let b = a + 1; b < gathered.length; b++)
  closest = Math.min(closest, dist(at(to, gathered[a]), at(to, gathered[b])));
assert.ok(closest > 0.02, `two gathered records ${closest} apart`);   // none on top of another
const held = new Set(gathered);
for (let i = 0; i < N; i++) {
  if (held.has(i)) continue;
  const d0 = dist(at(form, i), c), d1 = dist(at(to, i), c);
  assert.ok(d1 >= d0 - 1e-6 && d1 >= 1.0 - 1e-6, `record ${i} came nearer (${d0} to ${d1})`);
  assert.ok(Math.abs(d1 - Math.max(d0, 1.0, Math.min(d0 * 1.7, 1.5))) < 1e-5);
}
assert.ok(S.spot === GATHER.spot && S.spotTo === 1 && S.spot.size === 36);

// a second thought while gathered: the same place, and the rest is not pushed any further
R.camera.target = [0.4, 0.1, 0.3];
gatherAround(found);
assert.deepEqual(GATHER.centre, c);
R.last.to.forEach((v, k) => assert.ok(Math.abs(v - to[k]) < 1e-6, "nothing moved on a second gathering"));

// the talk's own spotlight is not the gathering's to put out
const story = new Set([1, 2]); S.spot = story; S.spotTo = 1;
ungather();
assert.ok(!GATHER.on && S.spot === story && S.spotTo === 1);

// a thought too thin to gather: it ends a gathering, and starts none
light(found); gatherAround(found); assert.ok(GATHER.on);
const thin = [{ i: 3, score: 0.9 }, { i: 4, score: 0.8 }, { i: 5, score: 0.1 }];
light(thin); putBacks = 0;
assert.equal(gatherAround(thin), 0); assert.equal(putBacks, 1); assert.ok(!GATHER.on);
assert.equal(gatherAround(thin), 0); assert.equal(putBacks, 1);
console.log("gather ok");
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_each_record_gathers_as_near_the_centre_as_it_is_close_to_the_thought(tmp_path):
    body = "\n".join([GATHER_CONSTS, fn("gatherBack"), fn("gatherAround"), fn("ungather"), fn("applyPulled")])
    (tmp_path / "t.mjs").write_text(SCRIPT.replace("__GATHER__", body))
    r = subprocess.run(["node", str(tmp_path / "t.mjs")], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "gather ok" in r.stdout


def test_exploring_gathers_frames_it_and_the_strip_says_what_the_distance_means():
    go = fn("homeGo")
    assert "const gathered = gatherAround(res.found);" in go
    assert "const open = !(gathered && SMALL);" in go and "if (open) select(top.i, { fly: !gathered }); else select(-1);" in go
    assert go.index("intentStrip({ intent, text, steps: [\n    gathered ?") < go.index("gatherFrame();")   # framed once the strip has its place
    assert "the closer a record is to your thought, the nearer the centre it sits${words}" in go
    assert "is nearest the centre: tap it to see what it is." in go                # a phone keeps its screen for the gathering
    assert 'hintOnce("gather",' in go
    frame = fn("gatherFrame")
    assert "freeArea()" in frame and "frameAt(GATHER.centre," in frame
    assert 'const strip = $("#intent").classList.contains("show") ? $("#intent").getBoundingClientRect().bottom + 12 : 0;' in fn("freeArea")


def test_every_way_out_returns_the_field_and_tidies_the_strip():
    assert fn("putBack").startswith("function putBack() {\n  ungather();")
    assert "if (GATHER.on) { ungather(); S.pulled.clear(); pulledUi(); }" in fn("setForm")              # another form
    assert "stopSpeech(); if (GATHER.on) putBack(); S.isolate = false;" in APP                           # Esc
    assert 'if (TRY.on) tryRestore(true); if (GATHER.on) putBack(); };' in fn("intentStrip")            # the strip's x
    assert "if (TRY.on) tryRestore(true); if (GATHER.on) putBack(); document.body" in fn("homeOpen")    # going home
    assert 'if (GATHER.on && intent !== "explore") putBack();' in fn("homeGo")                          # another intent
    strip, ui = fn("intentStrip"), fn("pulledUi")
    assert "pulledUi();" in strip and 'if (!h) { el.classList.remove("show"); el.innerHTML = ""; pulledUi(); return; }' in strip
    assert 'back.textContent = GATHER.on ? "put the field back" : b.textContent;' in ui                  # the strip carries it
    assert "back.onclick = () => putBack();" in ui and 'b.style.display = n && !strip ? "block" : "none";' in ui   # the one under it gives way
    assert "if (!n || !strip) { if (back) {" in ui                                                      # gone with what was pulled
    assert 'li.textContent = "The field is back in its form.";' in fn("ungather")


def test_a_live_refresh_keeps_the_gathering_and_its_spotlight_follows_the_records():
    assert "if (GATHER.on) gatherBack(arr);" in fn("applyPulled")                  # initParticles and setForm build through it
    ref = fn("refresh")
    assert "const spot = S.spot, spotIds = spot ? [...spot].map(i => old.entities[i]?.id).filter(Boolean) : null;" in ref
    assert "if (GATHER.spot === spot) GATHER.spot = S.spot;" in ref


def test_the_gathered_are_named_closest_first_and_the_structure_dims():
    cands = fn("labelCandidates")
    assert "if (GATHER.on) for (const i of S.pulled.keys()) add(i, 10 + 9 * (S.search.get(i) || 0), false, roomy);" in cands
    labels = fn("renderLabels")
    assert '!(small && S.form === "human") && !GATHER.on) {' in labels               # no regions: the records left them
    assert 'if (S.form === "human" && !GATHER.on) {' in labels
    assert "GATHER.on ? Math.min(GATHER.n, small ? 6 : 16) : 0)" in labels
    assert "const GATHER_SUB = 0.12;" in APP and "const subTo = GATHER.on ? GATHER_SUB : 1;" in APP
    assert "if (!ent) vis = mix(1.0, vis, uSubFollow) * uSubLight;" in GL and "gl.uniform1f(u.uSubLight, this.subLight);" in GL


SUMMARY = r"""
import assert from "node:assert/strict";
const PLAIN_KIND = { hypothesis: "a belief", assumption: "the assumption", memory: "a memory" };
const KIND_NAME = { counter: "counterexample", exchange: "request", knowledge: "vault note", objective: "outcome / step" };
const clean = s => String(s ?? "").replace(/\[demo\]\s*/g, "");
const trunc = (s, n) => (s = String(s || "")).length > n ? s.slice(0, n - 1) + "…" : s;
const E = (kind, label, eff) => ({ kind, label, meta: eff == null ? {} : { belief: { effective: eff } } });
const S = { model: null };
__SUMMARY__
const build = (entities, links) => {
  const out = entities.map(() => []), inn = entities.map(() => []);
  for (const [ai, bi, rel] of links) { const l = { ai, bi, rel }; out[ai].push(l); inn[bi].push(l); }
  S.model = { entities, out, inn };
};
// beliefs lead, with their range; then the commonest kinds; the rest counted; a disagreement among them named
build([E("exchange", "q1"), E("exchange", "q2"), E("exchange", "q3"), E("hypothesis", "Canopy cools", 0.62),
       E("hypothesis", "Night heat", 0.51), E("counter", "Dense canopies trap heat"), E("knowledge", "Urban heat islands"),
       E("objective", "Plant first"), E("memory", "[demo] Asphalt is hotter")], [[5, 3, "contradicts"], [6, 3, "supports"]]);
assert.equal(gatherSummary([0, 1, 2, 3, 4, 5, 6, 7, 8]),
  "Among them: 2 beliefs, 51 to 62% sure; 3 requests; 1 counterexample; and 3 more. “Dense canopies trap heat” argues against “Canopy cools”.");
// none against another: what they argue against outside, and how sure you are of it
build([E("counter", "A"), E("counter", "B"), E("memory", "C"), E("hypothesis", "Outside belief", 0.65), E("hypothesis", "Other", 0.3)],
      [[0, 3, "contradicts"], [1, 3, "contradicts"], [2, 4, "contradicts"]]);
assert.equal(gatherSummary([0, 1, 2]),
  "Among them: 2 counterexamples; 1 memory. None argues against another, but 2 of them argue against “Outside belief” (you hold it at 65%), which did not gather.");
// and nothing against anything
build([E("memory", "x"), E("memory", "y"), E("objective", "z")], []);
assert.equal(gatherSummary([0, 1, 2]), "Among them: 2 memories; 1 outcome / step. None of them argues against another.");
assert.equal(plural("outcome / step"), "outcomes or steps");
console.log("summary ok");
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_the_strip_says_what_the_gathered_are_and_where_they_disagree(tmp_path):
    consts = "\n".join(re.findall(r"^const (?:plural|kindWord) = .*$", APP, re.M))
    (tmp_path / "s.mjs").write_text(SUMMARY.replace("__SUMMARY__", consts + "\n" + fn("gatherSummary")))
    r = subprocess.run(["node", str(tmp_path / "s.mjs")], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "summary ok" in r.stdout
    assert "...(gathered ? [{ text: gatherSummary([...S.pulled.keys()]) }] : [])" in fn("homeGo")
