"""Camera hands, in node: what each tracked hand does to the field, frame by frame, through CameraHands.process
(the same entry the camera loop uses), with synthetic hands in each pose. The rules held here: the One-Euro filter
stills a still hand without lagging a fast one; a closed hand turns the field as it moves and zooms as it is
pushed or pulled; two closed hands zoom, turn like a wheel and pan; and pinch, spread, swipe and both palms still
do what they did."""
import shutil
import subprocess
from pathlib import Path

import pytest

DASH = Path(__file__).resolve().parents[1] / "src" / "pcim" / "dashboard"

SCRIPT = r"""
import assert from "node:assert/strict";
import { CameraHands, OneEuro, features } from "./hands.mjs";

// a hand at (cx, cy), scale s, in a pose: landmarks as MediaPipe gives them (x, y in 0..1, mirrored)
function hand(cx, cy, s, pose) {
  const P = Array.from({ length: 21 }, () => [cx, cy, 0]);
  const at = (i, x, y) => { P[i] = [cx + x * s, cy + y * s, 0]; };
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

// the poses read as what they are
assert.ok(features(hand(0.5, 0.5, 1, "fist")).fist && !features(hand(0.5, 0.5, 1, "open")).fist);
assert.ok(features(hand(0.5, 0.5, 1, "open")).open && features(hand(0.5, 0.5, 1, "point")).point);
assert.ok(features(hand(0.5, 0.5, 1, "pinch")).pinch < 0.28 && features(hand(0.5, 0.5, 1, "fist")).pinch > 0.42);

function rig(pickResult = -1) {
  const c = { orbit: [], zoom: [], pan: [], rotate: [], select: [], nextForm: [], expand: 0, putBack: 0, flags: [] };
  const h = new CameraHands({
    size: () => [1200, 800], pick: () => pickResult, hovered: () => -1, hover: () => {},
    select: i => c.select.push(i), pullTo: () => {}, expand: () => c.expand++, putBack: () => c.putBack++,
    nextForm: d => c.nextForm.push(d), rotate: d => c.rotate.push(d), orbit: (x, y) => c.orbit.push([x, y]),
    zoom: f => c.zoom.push(f), pan: (x, y) => c.pan.push([x, y]), caption: () => {}, render: (lm, f) => c.flags.push(f),
    preview: () => {},
  });
  return [h, c];
}
const sum = (a, k) => a.reduce((s, v) => s + (k === undefined ? v : v[k]), 0);
const prod = a => a.reduce((s, v) => s * v, 1);
const run = (h, frames) => frames.forEach((hands, n) => h.process({ t: n / 30, hands }));

// One-Euro: a still hand with tracker noise is stilled; a fast move is followed with little lag
{
  let seed = 7; const noise = () => ((seed = (seed * 16807) % 2147483647) / 2147483647 - 0.5) * 0.008;
  const f = new OneEuro(), inp = [], out = [];
  for (let n = 0; n < 120; n++) { const x = 0.5 + noise(); inp.push(x); out.push(f.filter(x, n / 30)); }
  const sd = a => { const m = sum(a) / a.length; return Math.sqrt(sum(a.map(v => (v - m) ** 2)) / a.length); };
  assert.ok(sd(out.slice(30)) < 0.5 * sd(inp.slice(30)), `jitter ${sd(out.slice(30))} vs ${sd(inp.slice(30))}`);
  const g = new OneEuro(); let y = 0;
  for (let n = 0; n <= 15; n++) y = g.filter(n / 15 * 0.5, n / 30);   // half the image in half a second
  assert.ok(0.5 - y < 0.06, `lag ${0.5 - y}`);
}

// one closed hand: moving it turns the field (right: positive), steadily, with nothing selected or switched
{
  const [h, c] = rig(3);
  run(h, Array.from({ length: 31 }, (_, n) => [{ label: "Right", lm: hand(0.3 + 0.3 * n / 30, 0.5, 1, "fist") }]));
  const dx = sum(c.orbit, 0), dy = sum(c.orbit, 1);
  assert.ok(dx > 0.6 * 0.3 * 1200 * 0.7 && dx < 1.05 * 0.3 * 1200 * 0.7, `turned ${dx}`);
  assert.ok(Math.abs(dy) < 0.05 * Math.abs(dx), `tilted ${dy}`);
  assert.deepEqual(c.select, []); assert.deepEqual(c.nextForm, []);
  assert.ok(c.flags.at(-1)[0] === true, "a closed hand lights up");
  assert.ok(h.gestures.includes("grab"));
  // opening it lets go: within a frame or two (the filter's settling), no more turning; the spin it was given
  // stays with the camera
  const open = n => [{ label: "Right", lm: hand(0.6, 0.5, 1, "open") }];
  for (let n = 0; n < 3; n++) h.process({ t: (31 + n) / 30, hands: open(n) });
  const settled = c.orbit.length;
  for (let n = 3; n < 12; n++) h.process({ t: (31 + n) / 30, hands: open(n) });
  assert.equal(c.orbit.length, settled, "an open hand turns nothing"); assert.ok(h.gestures.includes("let go"));
}

// pushing the closed hand toward the camera zooms in; pulling it back zooms out
{
  const [h, c] = rig();
  run(h, Array.from({ length: 31 }, (_, n) => [{ label: "Right", lm: hand(0.5, 0.5, 1 + 0.5 * n / 30, "fist") }]));
  assert.ok(prod(c.zoom) < 0.65, `push ${prod(c.zoom)}`);
  const [h2, c2] = rig();
  run(h2, Array.from({ length: 31 }, (_, n) => [{ label: "Right", lm: hand(0.5, 0.5, 1.5 - 0.5 * n / 30, "fist") }]));
  assert.ok(prod(c2.zoom) > 1.5, `pull ${prod(c2.zoom)}`);
  const [h3, c3] = rig();                      // held still: no drift in or out
  run(h3, Array.from({ length: 31 }, () => [{ label: "Right", lm: hand(0.5, 0.5, 1, "fist") }]));
  assert.ok(Math.abs(Math.log(prod(c3.zoom))) < 0.01 && Math.abs(sum(c3.orbit, 0)) < 1);
}

// both hands closed: apart zooms in, a wheel turn turns the field, moving both pans
{
  const pair = (l, r, dy = 0) => [{ label: "Left", lm: hand(l, 0.5 + dy, 1, "fist") }, { label: "Right", lm: hand(r, 0.5 - dy, 1, "fist") }];
  const [h, c] = rig();
  run(h, Array.from({ length: 31 }, (_, n) => pair(0.4 - 0.1 * n / 30, 0.6 + 0.1 * n / 30)));
  assert.ok(prod(c.zoom) < 0.7, `apart ${prod(c.zoom)}`); assert.equal(c.orbit.length, 0);
  assert.ok(h.gestures.includes("wheel"));
  const [h2, c2] = rig();
  run(h2, Array.from({ length: 31 }, (_, n) => pair(0.35, 0.65, 0.08 * n / 30)));
  assert.ok(Math.abs(sum(c2.rotate)) > 0.3, `wheel ${sum(c2.rotate)}`);
  const [h3, c3] = rig();
  run(h3, Array.from({ length: 31 }, (_, n) => pair(0.3 + 0.2 * n / 30, 0.5 + 0.2 * n / 30)));
  assert.ok(sum(c3.pan, 0) > 0.6 * 0.2 * 1200, `pan ${sum(c3.pan, 0)}`);
  assert.ok(Math.abs(Math.log(prod(c3.zoom))) < 0.05, "moving together keeps the zoom");
}

// what was there still is: a pinch selects (and holds the turn off), two pinches spread, a swipe changes form
{
  const [h, c] = rig(7);
  run(h, Array.from({ length: 10 }, () => [{ label: "Right", lm: hand(0.5, 0.5, 1, "pinch") }]));
  assert.deepEqual(c.select, [7]); assert.equal(c.orbit.length, 0);
  const [h2, c2] = rig(7);
  run(h2, Array.from({ length: 20 }, (_, n) => [{ label: "Left", lm: hand(0.45 - 0.15 * n / 19, 0.5, 1, "pinch") },
                                               { label: "Right", lm: hand(0.55 + 0.15 * n / 19, 0.5, 1, "pinch") }]));
  assert.equal(c2.expand, 1);
  const [h3, c3] = rig();
  run(h3, Array.from({ length: 12 }, (_, n) => [{ label: "Right", lm: hand(0.8 - 0.06 * n, 0.5, 1, "open") }]));
  assert.deepEqual(c3.nextForm, [1]);
}
console.log("camera hands ok");
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_camera_hands_turn_zoom_and_pan_the_field(tmp_path):
    shutil.copy(DASH / "mayank-hands.js", tmp_path / "hands.mjs")
    (tmp_path / "t.mjs").write_text(SCRIPT)
    r = subprocess.run(["node", str(tmp_path / "t.mjs")], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "camera hands ok" in r.stdout


def test_the_tour_and_the_help_teach_the_gestures_the_camera_knows():
    xr, html, app = ((DASH / f).read_text() for f in ("mayank-xr.js", "mayank.html", "mayank-app.js"))
    assert "twist" not in xr.lower() + html.lower() + app.lower()
    assert 'act: "grab"' in xr and 'st.act === "grab"' in app
    assert "close your hand and move to turn the field" in html
    for hook in ("orbit:", "zoom:", "pan:"):
        assert hook in app, hook
