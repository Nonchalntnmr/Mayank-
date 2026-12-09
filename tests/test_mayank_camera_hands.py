"""Camera hands, in node: the one hand engine (CameraHands.process, the same entry the camera loop uses) and the
controller each form gives it (formGoal), with synthetic hands in each pose and the tracker's own jitter. Held here:
- a hold, by a closed hand or a pinch on empty space, is measured from where it began: a resting hand moves nothing,
  a 40% sweep is 40% of the image, and moving back comes back; size wobble is not a push; a one-frame flicker does
  nothing; letting go keeps a little, capped spin; a swipe needs a resting open hand, then a quick move;
- two holding hands hold the world between them: apart, together, turned and moved, continuously;
- a pinch on a record takes it out instead; doubtful detections are ignored; a hand lost for under half a second
  keeps its hold and picks up again from where things are; the hover holds steady in dense places; a changing form
  pauses everything; a recording replays exactly;
- each form's physics: worlds turn, the body turns and is travelled along, diagrams pan like a map and never turn."""
import shutil
import subprocess
from pathlib import Path

import pytest

DASH = Path(__file__).resolve().parents[1] / "src" / "pcim" / "dashboard"

SCRIPT = r"""
import assert from "node:assert/strict";
import { CameraHands, OneEuro, features, formGoal, FORM_CONTROL } from "./hands.mjs";

let seed = 11;
const noise = (a = 0.004) => ((seed = (seed * 16807) % 2147483647) / 2147483647 - 0.5) * 2 * a;   // tracker jitter
// a hand at (cx, cy), scale s, in a pose: landmarks as MediaPipe gives them (x, y in 0..1, mirrored), jittered
function hand(cx, cy, s, pose, jitter = 0.004) {
  const P = Array.from({ length: 21 }, () => [cx, cy, 0]);
  const at = (i, x, y) => { P[i] = [cx + x * s + noise(jitter), cy + y * s + noise(jitter), 0]; };
  at(0, 0, 0.10);
  const cols = [-0.03, -0.01, 0.01, 0.03];
  [[5, 6, 7, 8], [9, 10, 11, 12], [13, 14, 15, 16], [17, 18, 19, 20]].forEach(([m, p, d, t], f) => {
    const x = cols[f]; at(m, x, 0);
    const curled = pose === "fist" || (pose === "point" && f > 0);
    if (pose === "pinch" && f === 0) { at(p, -0.03, -0.04); at(d, -0.045, -0.05); at(t, -0.055, -0.04); return; }
    if (curled) { at(p, x, -0.03); at(d, x, -0.01); at(t, x, 0.02); } else { at(p, x, -0.04); at(d, x, -0.07); at(t, x, -0.10); }
  });
  at(1, -0.04, 0.07); at(2, -0.06, 0.04);
  if (pose === "open") { at(3, -0.07, 0.02); at(4, -0.09, 0.0); }
  else if (pose === "pinch") { at(3, -0.065, 0.0); at(4, -0.055, -0.035); }
  else { at(3, -0.03, 0.0); at(4, 0.005, -0.025); }
  return P;
}

assert.ok(features(hand(0.5, 0.5, 1, "fist", 0)).fist && features(hand(0.5, 0.5, 1, "open", 0)).open);
assert.ok(features(hand(0.5, 0.5, 1, "point", 0)).point && features(hand(0.5, 0.5, 1, "pinch", 0)).pinch < 0.28);

function rig({ pick = -1 } = {}) {
  const c = { starts: [], to: [], end: [], select: [], hover: [], nextForm: [], expand: 0, putBack: 0, flags: [] };
  const h = new CameraHands({
    size: () => [1200, 800], pick: () => (typeof pick === "function" ? pick() : pick), hovered: () => -1, hover: i => c.hover.push(i),
    select: i => c.select.push(i), pullTo: () => {}, expand: () => c.expand++, putBack: () => c.putBack++,
    nextForm: d => c.nextForm.push(d), holdStart: info => c.starts.push(info), holdTo: m => c.to.push(m), holdEnd: s => c.end.push(s),
    caption: () => {}, render: (lm, f) => c.flags.push(f), preview: () => {},
  });
  return [h, c];
}
let T = 0;
const feed = (h, frames) => frames.forEach(hands => h.process({ t: (T++) / 30, hands }));
const one = (x, y, s, pose, j, score) => [{ label: "Right", score, lm: hand(x, y, s, pose, j) }];
const pair = (l, r, pose = "fist", dy = 0) => [{ label: "Left", lm: hand(l, 0.5 + dy, 1, pose) }, { label: "Right", lm: hand(r, 0.5 - dy, 1, pose) }];
const last = c => c.to.at(-1);
const BASE = { theta: 0.5, phi: 1.3, radius: 4, target: [0, 0, 0], W: 1200, H: 800 };

// One-Euro: a still hand's jitter is stilled; a fast move is followed with little lag
{
  const f = new OneEuro(), inp = [], out = [];
  for (let n = 0; n < 120; n++) { const x = 0.5 + noise(0.004); inp.push(x); out.push(f.filter(x, n / 30)); }
  const sd = a => { const m = a.reduce((s, v) => s + v, 0) / a.length; return Math.sqrt(a.reduce((s, v) => s + (v - m) ** 2, 0) / a.length); };
  assert.ok(sd(out.slice(30)) < 0.5 * sd(inp.slice(30)));
  const g = new OneEuro(); let y = 0;
  for (let n = 0; n <= 15; n++) y = g.filter(n / 15 * 0.5, n / 30);
  assert.ok(0.5 - y < 0.06, `lag ${0.5 - y}`);
}

// a resting closed hand measures nothing at all, jitter and all
{
  const [h, c] = rig();
  feed(h, Array.from({ length: 90 }, () => one(0.5, 0.5, 1, "fist")));
  assert.equal(c.starts.length, 1); assert.equal(c.starts[0].n, 1);
  assert.ok(c.to.length > 80 && c.to.every(m => m.dx === 0 && m.dy === 0 && m.push === 0), "a resting hand moved the field");
}

// a 40% sweep measures 40% (less the dead zone), level; moving back comes back; nothing jumps
{
  const [h, c] = rig();
  feed(h, Array.from({ length: 8 }, () => one(0.3, 0.5, 1, "fist")));
  feed(h, Array.from({ length: 31 }, (_, n) => one(0.3 + 0.4 * n / 30, 0.5, 1, "fist")));
  feed(h, Array.from({ length: 15 }, () => one(0.7, 0.5, 1, "fist")));
  assert.ok(last(c).dx > 0.33 && last(c).dx < 0.4, `sweep ${last(c).dx}`);
  assert.ok(Math.abs(last(c).dy) < 0.02 && last(c).push === 0);
  const steps = c.to.map((m, i) => i ? m.dx - c.to[i - 1].dx : 0);
  assert.ok(Math.max(...steps.map(Math.abs)) < 0.03, "no frame jumps");
  feed(h, Array.from({ length: 31 }, (_, n) => one(0.7 - 0.4 * n / 30, 0.5, 1, "fist")));
  feed(h, Array.from({ length: 15 }, () => one(0.3, 0.5, 1, "fist")));
  assert.ok(Math.abs(last(c).dx) < 0.02, `moving back left ${last(c).dx}`);
}

// a push half as near again is a push; a 10% size wobble, as a hand tilts, is not
{
  const [h, c] = rig();
  feed(h, Array.from({ length: 12 }, () => one(0.5, 0.5, 1, "fist")));
  feed(h, Array.from({ length: 31 }, (_, n) => one(0.5, 0.5, 1 + 0.5 * n / 30, "fist")));
  feed(h, Array.from({ length: 15 }, () => one(0.5, 0.5, 1.5, "fist")));
  assert.ok(last(c).push > 0.1 && last(c).push < 0.3, `push ${last(c).push}`);
  const [h2, c2] = rig();
  feed(h2, Array.from({ length: 60 }, (_, n) => one(0.5, 0.5, 1 + 0.1 * Math.sin(n / 4), "fist")));
  assert.ok(c2.to.every(m => m.push === 0), "a wobble pushed");
}

// a one-frame flicker neither starts nor ends a hold
{
  const [h, c] = rig();
  feed(h, Array.from({ length: 10 }, () => one(0.5, 0.5, 1, "open")));
  feed(h, [one(0.5, 0.5, 1, "fist")]);
  feed(h, Array.from({ length: 5 }, () => one(0.5, 0.5, 1, "open")));
  assert.equal(c.starts.length, 0, "one closed frame started a hold");
  feed(h, Array.from({ length: 10 }, () => one(0.5, 0.5, 1, "fist")));
  feed(h, [one(0.5, 0.5, 1, "open")]);
  feed(h, Array.from({ length: 10 }, () => one(0.5, 0.5, 1, "fist")));
  assert.equal(c.starts.length, 1); assert.equal(c.end.length, 0, "one open frame ended the hold");
}

// letting go after a quick turn keeps a little spin, capped; no swipe follows
{
  const [h, c] = rig();
  feed(h, Array.from({ length: 8 }, () => one(0.3, 0.5, 1, "fist")));
  feed(h, Array.from({ length: 10 }, (_, n) => one(0.3 + 0.4 * n / 9, 0.5, 1, "fist")));
  feed(h, Array.from({ length: 12 }, (_, n) => one(0.7 + 0.03 * n, 0.5, 1, "open")));
  assert.equal(c.end.length, 1);
  assert.ok(c.end[0] < 0 && c.end[0] >= -0.03, `spin ${c.end[0]}`);
  assert.deepEqual(c.nextForm, []);
}

// a swipe needs an open hand at rest a moment, then a quick move
{
  const [h, c] = rig();
  feed(h, Array.from({ length: 4 }, () => one(0.8, 0.5, 1, "open")));
  feed(h, Array.from({ length: 6 }, (_, n) => one(0.8 - 0.1 * n, 0.5, 1, "open")));
  assert.deepEqual(c.nextForm, []);
  feed(h, Array.from({ length: 20 }, () => one(0.8, 0.5, 1, "open")));
  feed(h, Array.from({ length: 8 }, (_, n) => one(0.8 - 0.1 * n, 0.5, 1, "open")));
  assert.deepEqual(c.nextForm, [1]);
}

// two holding hands, closed or pinched on empty space: apart, turned and moved, continuously; no one-off "expand"
for (const pose of ["fist", "pinch"]) {
  const [h, c] = rig();
  feed(h, Array.from({ length: 8 }, () => pair(0.4, 0.6, pose)));
  feed(h, Array.from({ length: 31 }, (_, n) => pair(0.4 - 0.1 * n / 30, 0.6 + 0.1 * n / 30, pose)));
  assert.ok(c.starts.length >= 1 && c.starts.at(-1).n === 2, pose);
  assert.ok(Math.abs(c.starts.at(-1).at[0] - 0.5) < 0.03, "the pivot is between the hands");
  assert.ok(last(c).sep > 0.4, `${pose} apart ${last(c).sep}`);
  const seps = c.to.filter(m => m.n === 2).map(m => m.sep);
  assert.ok(seps.every((v, i) => !i || v >= seps[i - 1] - 0.01), "the zoom grows as the hands part");
  assert.equal(c.expand, 0, "two hands no longer fire a one-off expand");
}
{
  const [h, c] = rig();
  feed(h, Array.from({ length: 8 }, () => pair(0.35, 0.65)));
  feed(h, Array.from({ length: 31 }, (_, n) => pair(0.35, 0.65, "fist", 0.08 * n / 30)));
  assert.ok(Math.abs(last(c).rot) > 0.2, `wheel ${last(c).rot}`);
  const [h2, c2] = rig();
  feed(h2, Array.from({ length: 8 }, () => pair(0.3, 0.5)));
  feed(h2, Array.from({ length: 31 }, (_, n) => pair(0.3 + 0.2 * n / 30, 0.5 + 0.2 * n / 30)));
  feed(h2, Array.from({ length: 12 }, () => pair(0.5, 0.7)));
  assert.ok(last(c2).mx > 0.15 && Math.abs(last(c2).sep) < 0.05, `pan ${last(c2).mx}`);
}

// a pinch on a record takes that record out; a pinch on empty space holds the field
{
  const [h, c] = rig({ pick: 7 });
  feed(h, Array.from({ length: 10 }, () => one(0.5, 0.5, 1, "pinch")));
  assert.deepEqual(c.select, [7]); assert.equal(c.starts.length, 0);
  const [h2, c2] = rig({ pick: -1 });
  feed(h2, Array.from({ length: 8 }, () => one(0.4, 0.5, 1, "pinch")));
  feed(h2, Array.from({ length: 20 }, (_, n) => one(0.4 + 0.2 * n / 19, 0.5, 1, "pinch")));
  assert.equal(c2.select.length, 0); assert.equal(c2.starts.length, 1);
  assert.ok(last(c2).dx > 0.15, `pinch-drag ${last(c2).dx}`);
}

// a hand lost for under half a second keeps its hold and picks up from where things are; longer, it lets go still
{
  const [h, c] = rig();
  feed(h, Array.from({ length: 8 }, () => one(0.4, 0.5, 1, "fist")));
  feed(h, Array.from({ length: 10 }, (_, n) => one(0.4 + 0.1 * n / 9, 0.5, 1, "fist")));
  feed(h, Array.from({ length: 6 }, () => []));                 // 0.2 s out of frame
  assert.equal(c.end.length, 0, "a short loss let go");
  const before = c.starts.length;
  feed(h, Array.from({ length: 6 }, () => one(0.65, 0.5, 1, "fist")));   // back, somewhere else
  assert.equal(c.starts.length, before + 1, "it picks up again");
  assert.ok(Math.abs(last(c).dx) < 0.03, "from where it came back: no jump");
  feed(h, Array.from({ length: 20 }, () => []));                // 0.67 s
  assert.equal(c.end.length, 2); assert.equal(c.end.at(-1), 0, "a long loss lets go with no spin");
}

// a doubtful detection is not a hand
{
  const [h, c] = rig();
  feed(h, Array.from({ length: 20 }, () => one(0.5, 0.5, 1, "fist", 0.004, 0.3)));
  assert.equal(c.starts.length, 0);
}

// the hover holds steady where records are dense
{
  let k = 0; const alternating = () => (k++ % 2 ? 4 : 3);
  const [h, c] = rig({ pick: alternating });
  feed(h, Array.from({ length: 12 }, () => one(0.5, 0.5, 1, "point")));
  assert.deepEqual([...new Set(c.hover)], [3], "flickered between neighbours");
  const [h2, c2] = rig({ pick: 5 });
  feed(h2, Array.from({ length: 2 }, () => one(0.5, 0.5, 1, "point")));
  assert.deepEqual(c2.hover, [5]);
}

// a changing form pauses holds
{
  const [h, c] = rig();
  feed(h, Array.from({ length: 2 }, () => one(0.5, 0.5, 1, "open")));
  h.suspend(1.0);
  feed(h, Array.from({ length: 20 }, () => one(0.5, 0.5, 1, "fist")));
  assert.equal(c.starts.length, 0, "held while the form was changing");
  feed(h, Array.from({ length: 20 }, () => one(0.5, 0.5, 1, "fist")));
  assert.equal(c.starts.length, 1);
}

// a recording replays exactly
{
  const [h, c] = rig();
  h.record(true);
  feed(h, Array.from({ length: 8 }, () => one(0.3, 0.5, 1, "fist")));
  feed(h, Array.from({ length: 20 }, (_, n) => one(0.3 + 0.3 * n / 19, 0.5, 1, "fist")));
  const rec = JSON.parse(JSON.stringify(h.record(false)));
  assert.equal(rec.format, "mayank-hands/1"); assert.equal(rec.frames.length, 28);
  const [h2, c2] = rig();
  h2.replay(rec);
  assert.deepEqual(c2.to, c.to);
}

// each form's physics, from the same measures
{
  const sweep = { n: 1, dx: 0.2, dy: 0, push: 0, sep: 0, rot: 0, mx: 0, my: 0 };
  const lift = { ...sweep, dx: 0, dy: -0.1 };
  const o = formGoal("constellation", sweep, BASE), b = formGoal("human", lift, BASE), f = formGoal("timeline", sweep, BASE);
  assert.ok(Math.abs(o.theta - (BASE.theta - 0.2 * Math.PI)) < 1e-9 && o.target.every(v => v === 0), "a world turns");
  assert.ok(formGoal("constellation", lift, BASE).phi > BASE.phi, "and tilts");
  assert.ok(b.phi === BASE.phi && b.target[1] < 0, "the body is travelled along, not tilted");
  assert.ok(formGoal("human", sweep, BASE).theta < BASE.theta, "and turned around");
  assert.ok(f.theta === BASE.theta && f.phi === BASE.phi && Math.hypot(...f.target) > 0.5, "a diagram pans like a map");
  const two = { n: 2, dx: 0, dy: 0, push: 0, sep: Math.log(2), rot: 0.4, mx: 0, my: 0 }, piv = { ...BASE, pivot: [1, 0, 0] };
  const oz = formGoal("network", two, piv), fz = formGoal("grid", two, piv);
  assert.ok(oz.radius < BASE.radius * 0.5 && oz.target[0] > 0.4, "two hands apart move in, toward the point between them");
  assert.ok(oz.theta > BASE.theta && fz.theta === BASE.theta, "they turn a world, never a diagram");
  assert.ok(Math.abs(formGoal("network", sweep, BASE, 0.6).theta - BASE.theta) < Math.abs(o.theta - BASE.theta), "hand speed scales it");
  assert.deepEqual(Object.keys(FORM_CONTROL).sort(), ["constellation", "execution", "grid", "human", "hypotheses", "intention", "mastery", "network", "timeline", "you"]);
}
console.log("camera hands ok");
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_the_hand_engine_and_each_forms_controller(tmp_path):
    shutil.copy(DASH / "mayank-hands.js", tmp_path / "hands.mjs")
    (tmp_path / "t.mjs").write_text(SCRIPT)
    r = subprocess.run(["node", str(tmp_path / "t.mjs")], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "camera hands ok" in r.stdout


def test_the_tour_the_help_and_the_app_agree_on_the_gestures():
    xr, html, app = ((DASH / f).read_text() for f in ("mayank-xr.js", "mayank.html", "mayank-app.js"))
    assert "twist" not in xr.lower() + html.lower() + app.lower()
    assert 'act: "grab"' in xr and 'st.act === "grab"' in app and "move into the structure" in xr
    assert "close your hand and move to turn the field" in html and "two hands, closed or pinched: apart to move in" in html
    for hook in ("holdStart:", "holdTo:", "holdEnd:", "diag:"):
        assert hook in app, hook
    assert "formGoal(S.form, m, CAM.base" in app                   # every form brings its own controller
    assert "CAM.hands.suspend(1.4)" in app                          # and a changing form pauses holds
    assert "if (CAM.goal) easeCamera(dt);" in app                  # the camera follows smoothly
    assert 'id="handspeed"' in html and "mayank.handSpeed" in app  # each person can slow it down
    assert 'id="handrec"' in html and 'id="camdiag"' in html       # record real hands; see the engine's numbers
