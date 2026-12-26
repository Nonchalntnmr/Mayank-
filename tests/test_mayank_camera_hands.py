"""Camera hands, in node: the one hand engine (CameraHands.process, the same entry the camera loop uses) and the
controller each form gives it (formGoal), with synthetic hands in each pose and the tracker's own jitter. Held here:
- a hold, by a closed hand or a pinch on empty space, is measured from where it began: a resting hand moves nothing,
  a 40% sweep is 40% of the image, and moving back comes back; size wobble is not a push; a one-frame flicker does
  nothing; letting go keeps a little, capped spin; a swipe needs a resting open hand, then a quick move;
- two holding hands hold the world between them: apart, together, turned and moved, continuously;
- a pinch on a record takes it out instead; doubtful detections are ignored; a hand lost for under half a second
  keeps its hold and picks up again from where things are; the hover holds steady in dense places; a changing form
  pauses everything; a recording replays exactly;
- which hand is which goes by where it was heading, not the tracker's label: a label swap moves nothing, hands crossing
  keep who they are, a second hand coming into view takes nothing over, the holding hand out of view is lost (not let
  go) and picks up again without any drift, one hand reported twice is one hand, and across a whole move of hand-overs
  the field never jumps;
- direct manipulation: past the dead zone a move is followed exactly; a pan moves what was under the hand as far as the
  hand moves on the screen, on any screen; two hands zoom and turn about the point between them, up to the zoom limits;
- a hold's reference is where the hand is (the unsmoothed landmarks, settled over its first frames), not where the
  smoothing had got to, so a hand that closes as it arrives measures a later move exactly, with one hand or two;
- the lens: a pointing finger that rests asks for one where it points, once per resting place; pointing or pinching a
  record inside keeps it; an open hand, moving away, or holding the field closes it;
- tuning: a sensitivity per kind of move, smoothing (with the camera's follow time), the still zone, pinch firmness,
  the hand that points, spin and the lens, each kept in range, the defaults exactly as measured;
- the drawn hand is where the hand is on every drawn frame, also between two pictures from the camera, while the view
  turns after a hold, flies or spins on (the page's own functions and renderer, without a graphics card);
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
  assert.ok(Math.abs(last(c).dx - 0.4) < 0.006, `a 40% sweep measured ${last(c).dx}: past the dead zone, a move is followed exactly`);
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
  assert.equal(c.starts.at(-1).again, true, "picking up again is the same move");
  assert.deepEqual(c.end, [0], "a long loss lets go, with no spin");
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
  assert.ok(Math.abs(oz.radius - BASE.radius * 0.5) < 1e-9 && oz.target[0] > 0.4, "hands twice as far apart: twice as near, toward the point between them");
  assert.ok(oz.theta > BASE.theta && fz.theta === BASE.theta, "they turn a world, never a diagram");
  assert.ok(Math.abs(formGoal("network", sweep, BASE, 0.6).theta - BASE.theta) < Math.abs(o.theta - BASE.theta), "hand speed scales it");
  assert.deepEqual(Object.keys(FORM_CONTROL).sort(), ["constellation", "execution", "grid", "human", "hypotheses", "intention", "mastery", "network", "timeline", "you"]);
}
// the head: a second's rest calibrates; small shifts are ignored; the reach is bounded; leaning in is z
{
  const { headPose, headState } = await import("./hands.mjs");
  const st = headState(); let t = 0;
  const at = (x, y, d) => headPose({ t: (t++) / 15, x, y, d }, st);
  for (let n = 0; n < 15; n++) assert.deepEqual(at(0.5 + noise(0.002), 0.4, 0.1), { x: 0, y: 0, z: 0 });
  let p; for (let n = 0; n < 20; n++) p = at(0.508, 0.4, 0.1);   // a posture shift of under 1%
  assert.equal(p.x, 0);
  for (let n = 0; n < 30; n++) p = at(0.575, 0.4, 0.1);          // 7.5% to the right
  assert.ok(p.x > 0.3 && p.x < 0.5 && p.y === 0, `head x ${p.x}`);
  for (let n = 0; n < 30; n++) p = at(0.9, 0.2, 0.1);            // far beyond the reach
  assert.ok(p.x === 1 && p.y === 1, `bounded ${p.x} ${p.y}`);
  const st2 = headState(); t = 0;
  for (let n = 0; n < 15; n++) headPose({ t: (t++) / 15, x: 0.5, y: 0.4, d: 0.1 }, st2);
  for (let n = 0; n < 30; n++) p = headPose({ t: (t++) / 15, x: 0.5, y: 0.4, d: 0.13 }, st2);   // leaning in
  assert.ok(p.z > 0.6 && p.x === 0, `lean ${p.z}`);
}

// frames that stop (a hidden tab) never resume a stale hold: it picks up from where things are
{
  const [h, c] = rig();
  feed(h, Array.from({ length: 8 }, () => one(0.4, 0.5, 1, "fist")));
  feed(h, Array.from({ length: 10 }, (_, n) => one(0.4 + 0.1 * n / 9, 0.5, 1, "fist")));
  const starts = c.starts.length; T += 30;                        // a second with no frames at all
  feed(h, Array.from({ length: 3 }, () => one(0.7, 0.5, 1, "fist")));
  assert.equal(c.starts.length, starts + 1); assert.ok(Math.abs(last(c).dx) < 0.03, "a stale hold jumped");
}

// one hand leaving a two-hand hold: the other keeps holding, from where things are, without a snap
{
  const [h, c] = rig();
  feed(h, Array.from({ length: 8 }, () => pair(0.35, 0.65)));
  feed(h, Array.from({ length: 10 }, (_, n) => pair(0.35 - 0.05 * n / 9, 0.65 + 0.05 * n / 9)));
  feed(h, Array.from({ length: 10 }, () => [{ label: "Right", lm: hand(0.7, 0.5, 1, "fist") }]));
  assert.equal(c.starts.at(-1).n, 1, "the remaining hand did not take over");
  assert.ok(Math.abs(last(c).dx) < 0.03 && c.end.every(s => s === 0), "the hand-over snapped or spun");
}
// Which hand is which goes by where each hand was a moment ago, not by the tracker's left/right label (it swaps them,
// for closed hands especially). And the app's side: a hold that picks up again (a hand-over, a re-anchor) carries on
// from where the last hold put the field (`again`), so across everything below the field never jumps.
function world(form = "constellation") {
  const [h, c] = rig();
  const cam = { theta: 0.5, phi: 1.3, radius: 4, target: [0, 0, 0] };
  let base = null, goal = null; const path = [];
  h.h.holdStart = info => { c.starts.push(info); const from = info.again && goal ? goal : cam;
                            base = { ...from, target: [...from.target], W: 1200, H: 800 }; goal = { ...from, target: [...from.target] }; };
  h.h.holdTo = m => { c.to.push(m); if (base) { goal = formGoal(form, m, base); path.push(goal); } };
  h.h.holdEnd = s => { c.end.push(s); base = null; };
  const jump = () => Math.max(0, ...path.map((g, i) => i ? Math.max(Math.abs(g.theta - path[i - 1].theta),
                                                                  Math.abs(Math.log(g.radius / path[i - 1].radius))) : 0));
  return [h, c, path, jump];
}
const H = (label, x, pose = "fist", y = 0.5, s = 1) => ({ label, lm: hand(x, y, s, pose) });

// the tracker exchanging the labels of two holding hands moves nothing: no spin, no zoom
{
  const [h, c, path, jump] = world();
  feed(h, Array.from({ length: 8 }, () => [H("Left", 0.35), H("Right", 0.65)]));
  feed(h, Array.from({ length: 8 }, () => [H("Right", 0.35), H("Left", 0.65)]));
  assert.ok(c.to.every(m => Math.abs(m.rot) < 0.05 && Math.abs(m.sep) < 0.05), "a label swap moved the world");
  assert.ok(jump() < 0.05, `a label swap jumped ${jump()}`);
}
// one holding hand the tracker relabels: no jump, and the field keeps following it
{
  const [h, c, path, jump] = world();
  feed(h, Array.from({ length: 8 }, () => [H("Right", 0.4)]));
  feed(h, Array.from({ length: 10 }, (_, n) => [H("Right", 0.4 + 0.1 * n / 9)]));
  const at = path.at(-1).theta;
  feed(h, Array.from({ length: 10 }, (_, n) => [H("Left", 0.5 + 0.1 * n / 9)]));
  feed(h, Array.from({ length: 6 }, () => [H("Left", 0.6)]));
  assert.ok(jump() < 0.1, `a relabel jumped ${jump()}`);
  assert.ok(at - path.at(-1).theta > 0.2, `it stopped following: ${at - path.at(-1).theta}`);
  assert.equal(c.end.length, 0);
}
// a second hand coming into view, open, neither ends a one-hand hold nor moves it
{
  const [h, c, path, jump] = world();
  feed(h, Array.from({ length: 8 }, () => [H("Left", 0.3)]));
  feed(h, Array.from({ length: 10 }, (_, n) => [H("Left", 0.3 + 0.1 * n / 9)]));
  feed(h, Array.from({ length: 10 }, () => [H("Left", 0.4)]));               // at rest, then
  const at = path.at(-1).theta;
  feed(h, Array.from({ length: 12 }, () => [H("Left", 0.4), H("Right", 0.75, "open")]));
  assert.equal(c.end.length, 0, "a hand coming into view ended the hold");
  assert.ok(Math.abs(path.at(-1).theta - at) < 0.03 && jump() < 0.1, `a hand coming into view moved the field ${jump()}`);
}
// the holding hand leaving while the other stays in view: nothing moves; it waits half a second, then lets go still
{
  const [h, c, path, jump] = world();
  feed(h, Array.from({ length: 8 }, () => [H("Right", 0.6), H("Left", 0.25, "open")]));
  feed(h, Array.from({ length: 10 }, (_, n) => [H("Right", 0.6 + 0.05 * n / 9), H("Left", 0.25, "open")]));
  feed(h, Array.from({ length: 10 }, () => [H("Right", 0.65), H("Left", 0.25, "open")]));   // at rest, then
  const at = path.at(-1).theta;
  feed(h, Array.from({ length: 6 }, () => [H("Left", 0.25, "open")]));
  assert.equal(c.end.length, 0, "a short loss let go");
  feed(h, Array.from({ length: 20 }, () => [H("Left", 0.25, "open")]));
  assert.deepEqual(c.end, [0], "it did not let go, or let go spinning");
  assert.ok(Math.abs(path.at(-1).theta - at) < 0.03 && jump() < 0.1, `the other hand moved the field ${jump()}`);
}
// one hand the tracker reports twice is one hand, never two holding the world
{
  const [h, c] = rig();
  feed(h, Array.from({ length: 12 }, () => [H("Right", 0.5), { ...H("Left", 0.505), score: 0.7 }]));
  assert.ok(c.starts.length === 1 && c.starts[0].n === 1, `a double detection held with two hands: ${JSON.stringify(c.starts)}`);
}
// one move, many hand-overs: one hand, a second joins, one lets go, lost and back; the field never jumps, and U
// (the app's history, pushed on a hold that is not `again`) undoes the whole move at once
{
  const [h, c, path, jump] = world();
  feed(h, Array.from({ length: 8 }, () => [H("Right", 0.6)]));
  feed(h, Array.from({ length: 10 }, (_, n) => [H("Right", 0.6 + 0.05 * n / 9)]));
  feed(h, Array.from({ length: 8 }, () => [H("Right", 0.65), H("Left", 0.35)]));
  feed(h, Array.from({ length: 12 }, (_, n) => [H("Right", 0.65 + 0.05 * n / 11), H("Left", 0.35 - 0.05 * n / 11)]));
  feed(h, Array.from({ length: 10 }, () => [H("Right", 0.7), H("Left", 0.3, "open")]));
  feed(h, Array.from({ length: 5 }, () => []));
  feed(h, Array.from({ length: 10 }, (_, n) => [H("Right", 0.72 + 0.05 * n / 9)]));
  assert.ok(c.starts.length >= 4 && c.starts[0].again === false && c.starts.slice(1).every(s => s.again === true),
            `hand-overs: ${JSON.stringify(c.starts.map(s => [s.n, s.again]))}`);
  assert.deepEqual(c.end, [], "a hand-over let go");
  assert.ok(jump() < 0.1, `the field jumped ${jump()} across hand-overs`);
}
// gauntlet 08: the holding hand hidden a moment and back somewhere else, then still: after picking up, nothing moves
// at all (the landmarks start afresh where the hand came back, so no smoothing catches up after the pick-up)
{
  const [h, c] = rig();
  feed(h, Array.from({ length: 8 }, () => one(0.4, 0.5, 1, "fist")));
  feed(h, Array.from({ length: 10 }, (_, n) => one(0.4 + 0.1 * n / 9, 0.5, 1, "fist")));
  feed(h, Array.from({ length: 6 }, () => []));
  const k = c.to.length;
  feed(h, Array.from({ length: 30 }, () => one(0.7, 0.4, 1.15, "fist")));
  const after = c.to.slice(k);
  assert.ok(after.length === 30 && after.every(m => m.dx === 0 && m.dy === 0 && m.push === 0),
            `moved after picking up: ${JSON.stringify(after.find(m => m.dx || m.dy || m.push))}`);
}
// gauntlet 07: hands crossing never swap who is who, even when the tracker swaps their labels as they cross: one
// passing above the other, and one passing in front of the other (hidden for a few frames)
for (const [dy, hidden] of [[0.12, 0], [0, 4]]) {
  const [h, c, path, jump] = world();
  feed(h, Array.from({ length: 8 }, () => [H("Right", 0.75, "fist", 0.5), H("Left", 0.25, "open", 0.5 + dy)]));
  for (let n = 0; n <= 30; n++) {
    const x = 0.75 - 0.5 * n / 30, y = 0.25 + 0.5 * n / 30, crossed = n >= 15;
    const fist = H(crossed ? "Left" : "Right", x, "fist", 0.5), palm = H(crossed ? "Right" : "Left", y, "open", 0.5 + dy);
    feed(h, [Math.abs(n - 15) < hidden / 2 ? [fist] : [fist, palm]]);
  }
  feed(h, Array.from({ length: 10 }, () => [H("Left", 0.25, "fist", 0.5), H("Right", 0.75, "open", 0.5 + dy)]));
  assert.deepEqual(c.end, [], `crossing (dy ${dy}, hidden ${hidden}) let go`);
  assert.equal(c.starts.length, 1, `who is who switched at the crossing (dy ${dy}, hidden ${hidden}): the hold changed hands`);
  assert.ok(jump() < 0.1, `crossing (dy ${dy}, hidden ${hidden}) jumped ${jump()}`);
  assert.ok(path.at(-1).theta - 0.5 > 1.2, `the field stopped following the closed hand: ${path.at(-1).theta - 0.5}`);
}
// A hand that closes the moment it arrives: the hold's reference is where the hand is, not where the smoothing had
// got to, so once it rests the measure is nothing, and a later move is measured exactly. Two hands the same.
{
  const [h, c] = rig();
  feed(h, Array.from({ length: 10 }, (_, n) => one(0.3 + 0.2 * n / 9, 0.5, 1, "open", 0)));
  feed(h, Array.from({ length: 40 }, () => one(0.5, 0.5, 1, "fist", 0)));
  assert.ok(Math.abs(last(c).dx) < 1e-6, `at rest, the reference left a measure of ${last(c).dx}`);
  feed(h, Array.from({ length: 20 }, (_, n) => one(0.5 + 0.2 * n / 19, 0.5, 1, "fist", 0)));
  feed(h, Array.from({ length: 40 }, () => one(0.7, 0.5, 1, "fist", 0)));
  assert.ok(Math.abs(last(c).dx - 0.2) < 1e-3, `a 0.2 move measured ${last(c).dx}`);
  const [h2, c2] = rig();
  const two = (l, r, pose) => [{ label: "Left", lm: hand(l, 0.5, 1, pose, 0) }, { label: "Right", lm: hand(r, 0.5, 1, pose, 0) }];
  feed(h2, Array.from({ length: 10 }, (_, n) => two(0.3 + 0.1 * n / 9, 0.7 - 0.1 * n / 9, "open")));
  feed(h2, Array.from({ length: 40 }, () => two(0.4, 0.6, "fist")));
  feed(h2, Array.from({ length: 20 }, (_, n) => two(0.4 - 0.1 * n / 19, 0.6 + 0.1 * n / 19, "fist")));
  feed(h2, Array.from({ length: 40 }, () => two(0.3, 0.7, "fist")));
  assert.ok(Math.abs(last(c2).sep - Math.log(2)) < 2e-3, `hands twice as far apart measured ${last(c2).sep}, not ${Math.log(2)}`);
}
// Direct manipulation, as if the structure were held: with the natural profile, what is on the target plane moves
// exactly as far as the hand does on the screen, on any screen; with two hands, the point between them stays between
// them while they zoom, turn and move it, up to the zoom's limits.
{
  const TH = Math.tan(0.31);
  const basis = c => { const s = Math.sin(c.phi), e = [c.target[0] + c.radius * s * Math.sin(c.theta), c.target[1] + c.radius * Math.cos(c.phi), c.target[2] + c.radius * s * Math.cos(c.theta)];
    return { e, f: c.target.map((v, i) => (v - e[i]) / c.radius), r: [Math.cos(c.theta), 0, -Math.sin(c.theta)],
             u: [-Math.sin(c.theta) * Math.cos(c.phi), Math.sin(c.phi), -Math.cos(c.theta) * Math.cos(c.phi)] }; };
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const screen = (c, W, H, P) => { const B = basis(c), d = P.map((v, i) => v - B.e[i]), z = dot(d, B.f);
    return [(dot(d, B.r) / (z * TH * W / H) + 1) / 2 * W, (1 - dot(d, B.u) / (z * TH)) / 2 * H]; };
  const onPlane = (c, W, H, sx, sy) => { const B = basis(c), nx = sx / W * 2 - 1, ny = 1 - sy / H * 2;
    return c.target.map((v, i) => v + B.r[i] * nx * TH * (W / H) * c.radius + B.u[i] * ny * TH * c.radius); };
  for (const [W, H] of [[1280, 800], [3440, 1440], [800, 1200]]) {
    const base = { theta: 0.7, phi: 1.2, radius: 3, target: [0.2, 0.1, -0.3], W, H, tanHalf: TH };
    const P = onPlane(base, W, H, 0.4 * W, 0.6 * H), s0 = screen(base, W, H, P);
    const flat = formGoal("timeline", { n: 1, dx: 0.25, dy: -0.1, push: 0, sep: 0, rot: 0, mx: 0, my: 0 }, base);
    const s1 = screen({ ...base, ...flat }, W, H, P);
    assert.ok(Math.abs(s1[0] - s0[0] - 0.25 * W) < 0.5 && Math.abs(s1[1] - s0[1] + 0.1 * H) < 0.5,
              `${W}x${H}: a diagram moved ${(s1[0] - s0[0]).toFixed(1)}, ${(s1[1] - s0[1]).toFixed(1)} px for a hand's ${0.25 * W}, ${-0.1 * H}`);
    // what the hand took hold of nearer than the target plane moves with the hand, not the target plane
    const B0 = basis(base), Q = P.map((x, i) => B0.e[i] + (x - B0.e[i]) * 0.6), q0 = screen(base, W, H, Q);
    const near = formGoal("grid", { n: 1, dx: 0.25, dy: -0.1, push: 0, sep: 0, rot: 0, mx: 0, my: 0 }, { ...base, depth: 0.6 * base.radius });
    const q1 = screen({ ...base, ...near }, W, H, Q);
    assert.ok(Math.abs(q1[0] - q0[0] - 0.25 * W) < 0.5 && Math.abs(q1[1] - q0[1] + 0.1 * H) < 0.5,
              `${W}x${H}: a record held nearer moved ${(q1[0] - q0[0]).toFixed(1)}, ${(q1[1] - q0[1]).toFixed(1)}`);
    for (const form of ["constellation", "grid", "human"]) for (const sep of [Math.log(1.5), -Math.log(1.3), 6]) {
      const piv = { ...base, pivot: P }, m = { n: 2, dx: 0, dy: 0, push: 0, sep, rot: 0.3, mx: 0.1, my: -0.05 };
      const g = formGoal(form, m, piv), s2 = screen({ ...base, ...g }, W, H, P);
      assert.ok(Math.abs(s2[0] - s0[0] - 0.1 * W) < 0.5 && Math.abs(s2[1] - s0[1] + 0.05 * H) < 0.5,
                `${form} ${W}x${H} sep ${sep.toFixed(2)}: the point between the hands slid to ${(s2[0] - s0[0]).toFixed(1)}, ${(s2[1] - s0[1]).toFixed(1)}`);
    }
  }
}
// The lens: a pointing finger that rests a moment asks for one where it points (the page opens it only where records
// crowd); it stays while the finger points or pinches there, and closes when the hand opens, leaves, or moves away.
{
  const [h, c] = rig({ pick: 7 });                     // records under the finger, as in a lens
  const opened = [], closed = [];
  h.h.lens = (x, y) => { opened.push([x, y]); return { r: 120 }; }; h.h.lensClose = () => closed.push(1);
  feed(h, Array.from({ length: 6 }, (_, n) => one(0.3 + 0.02 * n, 0.5, 1, "point", 0.002)));
  assert.equal(opened.length, 0, "a moving finger opened a lens");
  feed(h, Array.from({ length: 14 }, () => one(0.4, 0.5, 1, "point", 0.002)));
  assert.equal(opened.length, 1, `a resting finger asked for ${opened.length} lenses`);
  assert.ok(Math.abs(opened[0][0] - (0.4 - 0.03) * 1200) < 6 && Math.abs(opened[0][1] - (0.5 - 0.1) * 800) < 6, `the lens is not at the fingertip: ${opened[0]}`);
  feed(h, Array.from({ length: 20 }, (_, n) => one(0.4 + 0.04 * n / 19, 0.5, 1, n < 10 ? "point" : "pinch", 0.002)));
  assert.deepEqual(closed, [], "pointing and pinching inside the lens closed it");
  assert.deepEqual(c.select, [7], "the pinch inside the lens did not take the record");
  feed(h, Array.from({ length: 15 }, () => one(0.44, 0.5, 1, "open", 0.002)));
  assert.equal(closed.length, 1, "an open hand did not close the lens");
  feed(h, Array.from({ length: 14 }, () => one(0.6, 0.5, 1, "point", 0.002)));
  feed(h, Array.from({ length: 10 }, (_, n) => one(0.6 + 0.03 * n, 0.5, 1, "point", 0.002)));
  assert.equal(closed.length, 2, "moving well away did not close it");
  const [h3, c3] = rig(); let shut = 0; h3.h.lens = () => ({ r: 120 }); h3.h.lensClose = () => shut++;   // pinching empty space
  feed(h3, Array.from({ length: 14 }, () => one(0.4, 0.5, 1, "point", 0.002)));
  feed(h3, Array.from({ length: 10 }, () => one(0.4, 0.5, 1, "pinch", 0.002)));
  assert.ok(c3.starts.length === 1 && shut === 1, "holding the field did not close the lens (the camera moves under it)");
  const [h2] = rig(); let asked = 0; h2.h.lens = () => { asked++; return null; };   // the page found nothing crowded there
  feed(h2, Array.from({ length: 40 }, () => one(0.4, 0.5, 1, "point", 0.002)));
  assert.equal(asked, 1, "a refused lens was asked for again and again");
}
// Tuning: every setting a person can change, and the defaults left exactly as they were.
{
  const sweep = { n: 1, dx: 0.2, dy: -0.1, push: 0.3, sep: 0, rot: 0, mx: 0, my: 0 };
  const a = formGoal("constellation", sweep, BASE), b = formGoal("constellation", sweep, BASE, { turn: 2, tilt: 0.5, push: 0 });
  assert.ok(Math.abs((b.theta - BASE.theta) - 2 * (a.theta - BASE.theta)) < 1e-12, "turn sensitivity");
  assert.ok(Math.abs((b.phi - BASE.phi) - 0.5 * (a.phi - BASE.phi)) < 1e-12 && b.radius === BASE.radius, "tilt sensitivity, depth off");
  const f1 = formGoal("grid", sweep, BASE), f2 = formGoal("grid", sweep, BASE, { pan: 0.5 });
  assert.ok(Math.abs(Math.hypot(...f2.target) - 0.5 * Math.hypot(...f1.target)) < 1e-9, "pan sensitivity");
  const two = { n: 2, dx: 0, dy: 0, push: 0, sep: Math.log(2), rot: 0.4, mx: 0, my: 0 };
  const z = formGoal("network", two, BASE, { zoom: 2, wheel: 0 });
  assert.ok(Math.abs(z.radius - BASE.radius / 4) < 1e-9 && z.theta === BASE.theta, "two-hand zoom and turn sensitivity");
  const g = formGoal("network", sweep, BASE, 0.5), go = formGoal("network", sweep, BASE, { turn: 0.5, tilt: 0.5, pan: 0.5, push: 0.5, zoom: 0.5, wheel: 0.5 });
  assert.deepEqual(g, go, "a single number is every axis at once, as before");

  const [h0] = rig(); assert.deepEqual(h0.tune, { smooth: 0.5, still: 1, pinch: 1, hand: "Right", spin: true, lens: true }, "the defaults");
  assert.equal(h0.follow, 0.035);
  // a larger still zone holds a small move still; a smaller one lets it through
  const small = (still) => { const [h, c] = rig(); h.setTune({ still });
    feed(h, Array.from({ length: 8 }, () => one(0.5, 0.5, 1, "fist", 0)));
    feed(h, Array.from({ length: 20 }, (_, n) => one(0.5 + 0.02 * n / 19, 0.5, 1, "fist", 0)));
    feed(h, Array.from({ length: 30 }, () => one(0.52, 0.5, 1, "fist", 0)));
    return last(c).dx; };
  assert.ok(small(2) === 0 && small(1) > 0.004 && small(0.5) > small(1), `still zone: ${small(2)} ${small(1)} ${small(0.5)}`);
  // a firmer pinch needs the fingers nearer
  const pinches = k => { const [h, c] = rig({ pick: 3 }); h.setTune({ pinch: k });
    const lm = () => { const P = hand(0.5, 0.5, 1, "pinch", 0); P[4] = [P[8][0] + 0.022, P[8][1], 0]; return P; };   // fingers a little apart
    feed(h, Array.from({ length: 8 }, () => [{ label: "Right", lm: lm() }])); return c.select.length; };
  assert.ok(pinches(1.3) === 1 && pinches(0.6) === 0, `pinch firmness: ${pinches(1.3)} ${pinches(0.6)}`);
  // the leading hand points
  const [hl, cl] = rig({ pick: () => 9 }); hl.setTune({ hand: "Left" });
  feed(hl, Array.from({ length: 6 }, () => [{ label: "Right", lm: hand(0.7, 0.5, 1, "open", 0) }, { label: "Left", lm: hand(0.3, 0.5, 1, "point", 0) }]));
  assert.equal(hl.diag.state, "pointing", "the left hand did not lead");
  // no spin on letting go; no lens
  const [hs, cs] = rig(); hs.setTune({ spin: false });
  feed(hs, Array.from({ length: 8 }, () => one(0.3, 0.5, 1, "fist")));
  feed(hs, Array.from({ length: 10 }, (_, n) => one(0.3 + 0.4 * n / 9, 0.5, 1, "fist")));
  feed(hs, Array.from({ length: 12 }, (_, n) => one(0.7 + 0.03 * n, 0.5, 1, "open")));
  assert.deepEqual(cs.end, [0], "spin was off, yet it spun");
  const [hn] = rig(); let asks = 0; hn.h.lens = () => { asks++; return { r: 100 }; }; hn.setTune({ lens: false });
  feed(hn, Array.from({ length: 20 }, () => one(0.4, 0.5, 1, "point", 0.002)));
  assert.equal(asks, 0, "the lens was off, yet it was asked for");
  // smoothing: quicker follows sooner, steadier later; the camera's follow time goes with it
  const lagAt = smooth => { const [h, c] = rig(); h.setTune({ smooth });
    feed(h, Array.from({ length: 8 }, () => one(0.4, 0.5, 1, "fist", 0)));
    feed(h, Array.from({ length: 3 }, () => one(0.5, 0.5, 1, "fist", 0))); return [last(c).dx, h.follow]; };
  const [q, fq] = lagAt(0), [d, fd] = lagAt(0.5), [s, fs] = lagAt(1);
  assert.ok(q > d && d > s && fq < fd && fd < fs, `smoothing: ${q} ${d} ${s}, follow ${fq} ${fd} ${fs}`);
  // unknown or out-of-range settings are ignored or kept in range
  const [hx] = rig(); hx.setTune({ still: 99, pinch: -1, hand: "Middle", bogus: 1 });
  assert.ok(hx.tune.still <= 3 && hx.tune.pinch >= 0.5 && hx.tune.hand === "Right" && !("bogus" in hx.tune), JSON.stringify(hx.tune));
}
// A record held by a pinch stops when the hand stops: after a move, at rest, it is held still (to well under a pixel),
// where the fingers are, not where the smoothing had got to
{
  const at = []; const [h] = rig({ pick: 4 }); h.h.pullTo = (i, x, y) => at.push([x, y]);
  feed(h, Array.from({ length: 8 }, () => one(0.4, 0.5, 1, "point")));
  feed(h, Array.from({ length: 6 }, () => one(0.4, 0.5, 1, "pinch")));
  feed(h, Array.from({ length: 30 }, (_, n) => one(0.4 + 0.2 * n / 29, 0.5, 1, "pinch")));
  feed(h, Array.from({ length: 30 }, () => one(0.6, 0.5, 1, "pinch")));
  const k = at.length;
  feed(h, Array.from({ length: 90 }, () => one(0.6, 0.5, 1, "pinch")));
  const rest = at.slice(k), [x0, y0] = rest[0];
  const wander = Math.max(...rest.map(([x, y]) => Math.hypot(x - x0, y - y0)));
  const want = [(0.6 - 0.055) * 1200, (0.5 - 0.0375) * 800], off = Math.hypot(rest.at(-1)[0] - want[0], rest.at(-1)[1] - want[1]);
  assert.ok(wander < 0.5, `a held record at rest wandered ${wander.toFixed(2)} px`);
  assert.ok(off < 1.5, `and rests ${off.toFixed(2)} px from the fingers`);
}
console.log("camera hands ok");
"""

GL_SCRIPT = r"""
import assert from "node:assert/strict";
import { offAxis, perspective, lookAt, project, mul } from "./gl.mjs";
const eye = [0, 0.5, 4], target = [0, 0, 0], asp = 16 / 9;
const plain = offAxis(eye, target, { x: 0, y: 0, z: 0 }, 0.62, asp, 0.02, 60);
const P = perspective(0.62, asp, 0.02, 60), V = lookAt(eye, target);
for (let i = 0; i < 16; i++) { assert.ok(Math.abs(plain.proj[i] - P[i]) < 1e-5, `proj ${i}`); assert.ok(Math.abs(plain.view[i] - V[i]) < 1e-5, `view ${i}`); }
const ndc = (o, p) => project(mul(o.proj, o.view), ...p);
const right = offAxis(eye, target, { x: 0.8, y: 0, z: 0 }, 0.62, asp, 0.02, 60);
const t0 = ndc(plain, target), t1 = ndc(right, target);
assert.ok(Math.abs(t0[0] - t1[0]) < 1e-5 && Math.abs(t0[1] - t1[1]) < 1e-5, "the window plane moved on screen");
const near = [0, 0.25, 2], far = [0, -0.5, -4];
assert.ok(ndc(right, near)[0] < ndc(plain, near)[0], "what is nearer slides against the head");
assert.ok(ndc(right, far)[0] > ndc(plain, far)[0], "what is further slides with it");
const lean = offAxis(eye, target, { x: 0, y: 0, z: 1 }, 0.62, asp, 0.02, 60);
assert.ok(Math.abs(ndc(lean, [0.5, 0, 0])[0] - ndc(plain, [0.5, 0, 0])[0]) < 1e-5, "leaning keeps the window plane in place");
assert.ok(Math.abs(ndc(lean, near)[0]) <= Math.abs(ndc(plain, near)[0]) + 1e-9, "and draws what is in front of it nearer");
console.log("head view ok");
"""

DRAWN_SCRIPT = r"""
import assert from "node:assert/strict";
import { mul, project } from "./gl.mjs";
import { CAM, R, STARK, camRender, easeCamera } from "./page.mjs";
const DT = 1 / 60, W = R.canvas.clientWidth, H = R.canvas.clientHeight;
const HAND = Array.from({ length: 21 }, (_, k) => [0.55 + 0.012 * (k % 5), 0.62 - 0.02 * k, 0.01 * (k % 3)]);   // 21 landmarks, held still
const PALM = [0, 1].map(i => [0, 5, 9, 13, 17].reduce((s, k) => s + HAND[k][i] / 5, 0));
let seen = null, placed = 0;
R.setHands = (bones, boneColor, joints) => { R.joints = joints; placed++; };
R.clearHands = () => { R.joints = null; };
R.drawScene = (t, view, proj) => { seen = { pv: mul(proj, view), joints: R.joints }; };
// how far, in pixels, joint k of what this frame drew is from a landmark
const off = (k, [x, y]) => { const [u, v] = project(seen.pv, ...seen.joints.slice(k * 3, k * 3 + 3)); return Math.hypot((u + 1) / 2 - x, ((1 - v) / 2 - y) * H / W) * W; };
const light = () => Math.max(...HAND.map((q, k) => off(k, q))), calm = () => off(0, PALM);
// 60 drawn frames a second and 20 pictures from the camera: the worst distance over n drawn frames
function worst(n, far) {
  let w = 0; placed = 0;
  for (let i = 0; i < n; i++) {
    if (i % 3 === 0) camRender([HAND], [true]);
    if (CAM.goal) easeCamera(DT);                      // as the page's frame loop does
    R.draw(i * DT, DT); w = Math.max(w, far());
  }
  return w;
}
for (const [mode, far] of [["the hand of light", light], ["the calm point", calm]]) {
  STARK.on = far === light; R.camera.touch(); R.camera.vt = R.camera.vp = 0; CAM.goal = null;
  assert.ok(worst(6, far) < 0.5, `${mode}, the view at rest`);
  const c = R.camera, turned = { theta: c.theta + 0.6, phi: c.phi - 0.2, radius: c.radius * 0.7, target: [0.2, 0.1, 0] };
  CAM.base = {}; CAM.goal = turned;
  const eased = worst(24, far); assert.ok(eased < 1.5, `${mode} was ${eased.toFixed(0)} px from the hand while the view eased after a hold`);
  assert.equal(placed, 24, `${mode}: placed once for each drawn frame`);
  CAM.base = CAM.goal = null; c.frame(c.theta + 0.5, c.phi, c.radius, [0, 0, 0], 60000); c.fly.t0 -= 30000;   // half way through a flight, the fastest part
  const step = () => { c.fly.t0 -= 400; return far(); };
  const flew = worst(24, step); assert.ok(flew < 1.5, `${mode} was ${flew.toFixed(0)} px from the hand while the view flew`);
  c.touch(); c.vt = 0.03;
  const spun = worst(24, far); assert.ok(spun < 1.5, `${mode} was ${spun.toFixed(0)} px from the hand while the view spun on`);
  camRender(null); R.draw(0, DT); assert.equal(seen.joints, null, `${mode}: no hand in view, nothing drawn`);
}
console.log("drawn hand ok");
"""


def _page_module():
    """The page's own code for a drawn hand (mayank-app.js), as a module that runs without a page or a graphics card."""
    app = (DASH / "mayank-app.js").read_text()
    part = lambda a, b: app[app.index(a):app.index(b, app.index(a))]
    return "\n".join(['import { Camera, Renderer } from "./gl.mjs"; import { BONES } from "./xr.mjs";',
                      "const canvas = { width: 1280, height: 720, clientWidth: 1280, clientHeight: 720 }, S = { hovered: -1 };",
                      "const $ = () => null, localGet = (k, d) => d;",
                      "const R = Object.assign(Object.create(Renderer.prototype), { canvas, camera: new Camera(), immersive: false, mix: 1,",
                      "  parallax: { x: 0, y: 0, z: 0 }, floorK: 0, drawMs: 0, awakenAt: null, embody: { step() {} }, resize() {}, _humanWeight: () => 0 });",
                      part("function viewerBasis()", "function anchorForScreen("),
                      part("const CAM = {", "// What a record bursts into:"),
                      part("function easeCamera(dt)", "// The world point under a screen position"),
                      "CAM.hands = { follow: 0.12 };",
                      "export { CAM, R, STARK, camRender, easeCamera };"])


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_the_drawn_hand_stays_on_the_hand_while_the_view_moves(tmp_path):
    shutil.copy(DASH / "mayank-gl.js", tmp_path / "gl.mjs")
    shutil.copy(DASH / "mayank-xr.js", tmp_path / "xr.mjs")
    (tmp_path / "page.mjs").write_text(_page_module())
    (tmp_path / "t.mjs").write_text(DRAWN_SCRIPT)
    r = subprocess.run(["node", str(tmp_path / "t.mjs")], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "drawn hand ok" in r.stdout


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_the_hand_engine_and_each_forms_controller(tmp_path):
    shutil.copy(DASH / "mayank-hands.js", tmp_path / "hands.mjs")
    (tmp_path / "t.mjs").write_text(SCRIPT)
    r = subprocess.run(["node", str(tmp_path / "t.mjs")], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "camera hands ok" in r.stdout


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_head_view_moves_the_eye_and_keeps_the_window_plane_on_the_screen(tmp_path):
    shutil.copy(DASH / "mayank-gl.js", tmp_path / "gl.mjs")
    (tmp_path / "t.mjs").write_text(GL_SCRIPT)
    r = subprocess.run(["node", str(tmp_path / "t.mjs")], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "head view ok" in r.stdout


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
    assert 'id="headbtn"' in html and "finds where your" in html and "headWanted()" in app   # head view: opt-in, said
    assert 'e.key === "u" || e.key === "U") undoHandMove()' in app                          # U undoes a hand move
    assert "precision" in app and "cinematic" in app                                          # the three profiles
    cam = app[app.index("function camRender("):app.index("// ---------------------------------------------------------------- Stark mode")]
    assert "BONES" not in cam and "one small luminous point per hand" in cam                  # calm: a cursor, not a skeleton
    assert "if (STARK.on) { starkRender(hands, pinched); return; }" in cam                    # Stark (the default): the hands as light
    assert 'addEventListener("visibilitychange"' in app                                      # a hidden tab lets go
    hooks = app[app.index("holdStart: ({ n, at, again })"):app.index("gain: () => 1,")]
    assert "again && CAM.goal ? CAM.goal : c" in hooks and "if (again) return;" in hooks   # a hand-over carries on; U undoes all
    assert "if (spin) { CAM.goal = null;" in hooks and "CAM.settle" in hooks               # a let-go settles where it was put
    assert "if (!CAM.base && (off < 1e-3 || performance.now() > CAM.settle)) CAM.goal = null;" in app
    assert "now / 1000 - (CAM.hands.lastT || -1e9) < 2) R.camera.idleSince = now;" in app   # hands tracked: never turns by itself
    assert "function mouseTakesOver()" in app and 'suspend(0.5, "the mouse has it")' in app           # the mouse takes over at once
    assert app.count("mouseTakesOver();") >= 3                                                       # click, drag and wheel
    lens = app[app.index("function lensOpen("):app.index("function lensClose(")]
    assert "if (gap >= LENS_GAP) return null;" in lens and "(k * u) / ((k - 1) * u + 1)" in lens   # only where records crowd; a fisheye
    assert "lens: (x, y) => lensOpen(x, y), lensClose: () => lensClose()," in app                   # the engine asks; the page decides
    assert "lensClose(false);" in app and "LENS.on = null;" in app and "CAM.goal = CAM.base = null; lensClose();" in app
    assert 'id="tune"' in html and 'id="tunebtn"' in html and 'id="tune-reset"' in html      # tune hands, and a way back
    assert 'localGet("mayank.handsTune"' in app and "formGoal(S.form, m, CAM.base, handGains())" in app
    assert "CAM.hands.follow" in app and "headGain: () => handsTune().head" in app and "applyTune();" in app
