"""Camera hands, in node: what each tracked hand does to the field, frame by frame, through CameraHands.process
(the same entry the camera loop uses), with synthetic hands in each pose and the tracker's own jitter. The rules
held here, after a first version that the owner found far too sensitive:
- a grab is measured from where it began, so a resting hand holds the field still and moving back brings it back;
- a comfortable sweep, 40% of the image, turns the field about 70°; hand-size wobble does not zoom;
- a pose must hold for a few frames to start or end a grab, so a one-frame flicker does nothing;
- letting go keeps only a little, capped spin; a swipe needs an open hand, held, then a quick move;
- pinch, spread and both palms still do what they did; hand speed scales the motion."""
import shutil
import subprocess
from pathlib import Path

import pytest

DASH = Path(__file__).resolve().parents[1] / "src" / "pcim" / "dashboard"

SCRIPT = r"""
import assert from "node:assert/strict";
import { CameraHands, OneEuro, features } from "./hands.mjs";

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

function rig({ pick = -1, gain = 1 } = {}) {
  const c = { start: 0, to: [], end: [], select: [], nextForm: [], expand: 0, putBack: 0, flags: [] };
  const h = new CameraHands({
    size: () => [1200, 800], pick: () => pick, hovered: () => -1, hover: () => {},
    select: i => c.select.push(i), pullTo: () => {}, expand: () => c.expand++, putBack: () => c.putBack++,
    nextForm: d => c.nextForm.push(d), holdStart: () => c.start++, holdTo: g => c.to.push(g), holdEnd: s => c.end.push(s),
    gain: () => gain, caption: () => {}, render: (lm, f) => c.flags.push(f), preview: () => {},
  });
  return [h, c];
}
let T = 0;
const feed = (h, frames) => frames.forEach(hands => h.process({ t: (T++) / 30, hands }));
const one = (x, y, s, pose, j) => [{ label: "Right", lm: hand(x, y, s, pose, j) }];
const last = c => c.to.at(-1);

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

// a resting closed hand holds the field exactly still, jitter and all
{
  const [h, c] = rig();
  feed(h, Array.from({ length: 90 }, () => one(0.5, 0.5, 1, "fist")));
  assert.equal(c.start, 1);
  assert.ok(c.to.length > 80 && c.to.every(g => g.turn === 0 && g.tilt === 0 && g.zoom === 1), "a resting hand moved the field");
}

// a comfortable sweep, 40% of the image, turns it about 70°; moving back brings it back; nothing jumps
{
  const [h, c] = rig();
  feed(h, Array.from({ length: 8 }, () => one(0.3, 0.5, 1, "fist")));
  feed(h, Array.from({ length: 31 }, (_, n) => one(0.3 + 0.4 * n / 30, 0.5, 1, "fist")));
  feed(h, Array.from({ length: 15 }, () => one(0.7, 0.5, 1, "fist")));
  const turned = last(c).turn;
  assert.ok(turned < -0.95 && turned > -1.35, `a 40% sweep turned ${(turned * 180 / Math.PI).toFixed(0)}°`);
  const steps = c.to.map((g, i) => i ? g.turn - c.to[i - 1].turn : 0);
  assert.ok(Math.max(...steps.map(Math.abs)) < 0.09, "no frame jumps the field");
  assert.ok(Math.abs(last(c).tilt) < 0.05 && Math.abs(Math.log(last(c).zoom)) < 0.01, "a level sweep neither tilts nor zooms");
  feed(h, Array.from({ length: 31 }, (_, n) => one(0.7 - 0.4 * n / 30, 0.5, 1, "fist")));
  feed(h, Array.from({ length: 15 }, () => one(0.3, 0.5, 1, "fist")));
  assert.ok(Math.abs(last(c).turn) < 0.05, `moving back left it at ${last(c).turn}`);
}

// pushing a hand half as near again zooms in a little; a size wobble of 10%, as a hand tilts, does nothing
{
  const [h, c] = rig();
  feed(h, Array.from({ length: 12 }, () => one(0.5, 0.5, 1, "fist")));
  feed(h, Array.from({ length: 31 }, (_, n) => one(0.5, 0.5, 1 + 0.5 * n / 30, "fist")));
  feed(h, Array.from({ length: 15 }, () => one(0.5, 0.5, 1.5, "fist")));
  assert.ok(last(c).zoom > 0.75 && last(c).zoom < 0.9, `push ${last(c).zoom}`);
  const [h2, c2] = rig();
  feed(h2, Array.from({ length: 60 }, (_, n) => one(0.5, 0.5, 1 + 0.1 * Math.sin(n / 4), "fist")));
  assert.ok(c2.to.every(g => g.zoom === 1), "a wobble zoomed");
}

// a one-frame flicker neither starts nor ends a grab
{
  const [h, c] = rig();
  feed(h, Array.from({ length: 10 }, () => one(0.5, 0.5, 1, "open")));
  feed(h, [one(0.5, 0.5, 1, "fist")]);
  feed(h, Array.from({ length: 5 }, () => one(0.5, 0.5, 1, "open")));
  assert.equal(c.start, 0, "one closed frame started a grab");
  feed(h, Array.from({ length: 10 }, () => one(0.5, 0.5, 1, "fist")));
  feed(h, [one(0.5, 0.5, 1, "open")]);
  feed(h, Array.from({ length: 10 }, () => one(0.5, 0.5, 1, "fist")));
  assert.equal(c.start, 1); assert.equal(c.end.length, 0, "one open frame ended the grab");
}

// letting go after a quick turn keeps a little spin, capped, in the same direction; then no swipe follows
{
  const [h, c] = rig();
  feed(h, Array.from({ length: 8 }, () => one(0.3, 0.5, 1, "fist")));
  feed(h, Array.from({ length: 10 }, (_, n) => one(0.3 + 0.4 * n / 9, 0.5, 1, "fist")));
  feed(h, Array.from({ length: 12 }, (_, n) => one(0.7 + 0.03 * n, 0.5, 1, "open")));   // opens while still moving fast
  assert.equal(c.end.length, 1);
  assert.ok(c.end[0] < 0 && c.end[0] >= -0.03, `spin ${c.end[0]}`);
  assert.deepEqual(c.nextForm, [], "letting go swiped");
}

// a swipe: an open hand held a moment, then a quick move; not a hand that only just opened
{
  const [h, c] = rig();
  feed(h, Array.from({ length: 4 }, () => one(0.8, 0.5, 1, "open")));
  feed(h, Array.from({ length: 6 }, (_, n) => one(0.8 - 0.1 * n, 0.5, 1, "open")));
  assert.deepEqual(c.nextForm, [], "a hand that had just opened swiped");
  feed(h, Array.from({ length: 20 }, () => one(0.8, 0.5, 1, "open")));
  feed(h, Array.from({ length: 8 }, (_, n) => one(0.8 - 0.1 * n, 0.5, 1, "open")));
  assert.deepEqual(c.nextForm, [1]);
}

// both hands closed: apart zooms in, a wheel turn turns the field, moving both pans
{
  const pair = (l, r, dy = 0) => [{ label: "Left", lm: hand(l, 0.5 + dy, 1, "fist") }, { label: "Right", lm: hand(r, 0.5 - dy, 1, "fist") }];
  const [h, c] = rig();
  feed(h, Array.from({ length: 8 }, () => pair(0.4, 0.6)));
  feed(h, Array.from({ length: 31 }, (_, n) => pair(0.4 - 0.1 * n / 30, 0.6 + 0.1 * n / 30)));
  feed(h, Array.from({ length: 12 }, () => pair(0.3, 0.7)));
  assert.ok(last(c).zoom < 0.65, `apart ${last(c).zoom}`);
  const [h2, c2] = rig();
  feed(h2, Array.from({ length: 8 }, () => pair(0.35, 0.65)));
  feed(h2, Array.from({ length: 31 }, (_, n) => pair(0.35, 0.65, 0.08 * n / 30)));
  assert.ok(Math.abs(last(c2).turn) > 0.2, `wheel ${last(c2).turn}`);
  const [h3, c3] = rig();
  feed(h3, Array.from({ length: 8 }, () => pair(0.3, 0.5)));
  feed(h3, Array.from({ length: 31 }, (_, n) => pair(0.3 + 0.2 * n / 30, 0.5 + 0.2 * n / 30)));
  feed(h3, Array.from({ length: 12 }, () => pair(0.5, 0.7)));
  assert.ok(last(c3).pan[0] > 150, `pan ${last(c3).pan[0]}`);
  assert.ok(Math.abs(Math.log(last(c3).zoom)) < 0.05, "moving together keeps the zoom");
}

// hand speed scales the turn
{
  const sweep = gain => {
    const [h, c] = rig({ gain });
    feed(h, Array.from({ length: 8 }, () => one(0.3, 0.5, 1, "fist")));
    feed(h, Array.from({ length: 31 }, (_, n) => one(0.3 + 0.4 * n / 30, 0.5, 1, "fist")));
    feed(h, Array.from({ length: 15 }, () => one(0.7, 0.5, 1, "fist")));
    return last(c).turn;
  };
  const gentle = sweep(0.6), normal = sweep(1);
  assert.ok(Math.abs(gentle / normal - 0.6) < 0.05, `${gentle} vs ${normal}`);
}

// what was there still is: a pinch selects, two pinches spread
{
  const [h, c] = rig({ pick: 7 });
  feed(h, Array.from({ length: 10 }, () => one(0.5, 0.5, 1, "pinch")));
  assert.deepEqual(c.select, [7]); assert.equal(c.start, 0);
  const [h2, c2] = rig({ pick: 7 });
  feed(h2, Array.from({ length: 20 }, (_, n) => [{ label: "Left", lm: hand(0.45 - 0.15 * n / 19, 0.5, 1, "pinch") },
                                                 { label: "Right", lm: hand(0.55 + 0.15 * n / 19, 0.5, 1, "pinch") }]));
  assert.equal(c2.expand, 1);
}
console.log("camera hands ok");
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_camera_hands_hold_the_field_steadily_and_move_it_as_far_as_the_hand_moves(tmp_path):
    shutil.copy(DASH / "mayank-hands.js", tmp_path / "hands.mjs")
    (tmp_path / "t.mjs").write_text(SCRIPT)
    r = subprocess.run(["node", str(tmp_path / "t.mjs")], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "camera hands ok" in r.stdout


def test_the_tour_the_help_and_the_app_agree_on_the_gestures():
    xr, html, app = ((DASH / f).read_text() for f in ("mayank-xr.js", "mayank.html", "mayank-app.js"))
    assert "twist" not in xr.lower() + html.lower() + app.lower()
    assert 'act: "grab"' in xr and 'st.act === "grab"' in app
    assert "close your hand and move to turn the field" in html
    for hook in ("holdStart:", "holdTo:", "holdEnd:", "gain:"):
        assert hook in app, hook
    assert "if (CAM.goal) easeCamera(dt);" in app                  # the camera follows the hand smoothly
    assert 'id="handspeed"' in html and "mayank.handSpeed" in app  # and each person can slow it down
