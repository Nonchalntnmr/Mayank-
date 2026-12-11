"""Third Eye (src/pcim/dashboard/thirdeye/), layer by layer, in node, on synthetic hands (SIMULATED: mayank-xr.js's
kinematic hand through a modelled webcam and tracker). Held here:
- signal: the One-Euro filter stills jitter and follows motion; quaternions, slerp and the critically damped springs are
  exact and frame-rate independent; a hand's state reads the generator's own pose back (facing, roll for either hand,
  pinch strength, curls, the scale-normalised frame, depth from size); a one-frame glitch is caught, a short dropout
  coasts, a hand out of its zone is suspended;
- gestures: dwells are seconds, not frames (the same at 15, 30 and 60 frames a second); a dip between the thresholds
  does not restart a hold; a one-frame pinch never captures; a pinch held captures and its release ends it; a closed
  hand moving fast never freezes; a pinch while the other hand already holds one is the two-hand hold, not a capture;
- intent: the posterior is a distribution; "execute" never commits without a confirm, over thousands of random
  sequences; one confirm buys one commit; an unsure posterior gives a preview, not a commit;
- targeting: prediction is capped at 100 ms and its lead in pixels; a doubtful cursor gets a smaller magnet; a lock
  holds until the cursor is clearly away; a wrong prediction is corrected without a jump, and a hand at rest gets no
  added jitter from it;
- controllers: A's deadband holds a jittery hand still; B places without overshoot; C previews and retracts; a reset
  is armed by its gesture and executed only after a confirm;
- the lab runs end to end on a small configuration and its figures are in sane bounds; the accident probes give 0
  commits; the flag is off by default, forced off in a static build, and the new files stay out of it; the lab page is
  served locally."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
DASH = REPO / "src" / "pcim" / "dashboard"
TE = DASH / "thirdeye"
node = pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")


def _copy(tmp_path):
    """The dashboard's modules as node will load them: a folder whose package.json says ES modules."""
    d = tmp_path / "dash"
    shutil.copytree(TE, d / "thirdeye")
    for f in ("mayank-hands.js", "mayank-xr.js"):
        shutil.copy(DASH / f, d / f)
    (d / "package.json").write_text('{"type": "module"}')
    return d


def _run(tmp_path, script, ok):
    d = _copy(tmp_path)
    (d / "t.mjs").write_text(PRELUDE + script + f'\nconsole.log("{ok}");\n')
    r = subprocess.run(["node", str(d / "t.mjs")], capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]
    assert ok in r.stdout


PRELUDE = r"""
import assert from "node:assert/strict";
import * as S from "./thirdeye/signal.js";
import * as Y from "./thirdeye/synth.js";
import { GestureClassifier, Hysteresis, GESTURES } from "./thirdeye/gestures.js";
import { IntentFilter, INTENTS } from "./thirdeye/intent.js";
import { KalmanCV, MagneticSelector, PredictiveHighlighter, MAX_HORIZON } from "./thirdeye/targeting.js";
import { ThirdEyeEngine, thirdEyeWanted, calibrationConfig } from "./thirdeye/engine.js";
const iso = lm => lm.map(p => [p[0], p[1] / Y.CAMERA.aspect, p[2]]);
const hand = (o = {}) => ({ label: "Right", x: 0.55, y: 0.5, depth: 0.6, ...Y.READY, roll: 0.1, pitch: 0.2, turn: 0, ...o });
// one hand's frames through a HandSignal, noise-free unless a tracker is given
function signalRun(path, secs, fps = 30, tracker = null, cfg = {}) {
  const sig = new S.HandSignal({ restScale: Y.apparentScale(0.6), ...cfg }, path.label), out = [];
  for (let k = 0; k <= secs * fps; k++) { const t = k / fps, p = path.at(t);
    const f = tracker ? tracker.sample(t, [p]).hands[0] : (p.hidden ? null : { label: p.label, score: 0.95, lm: Y.landmarks(p) });
    out.push(sig.update(f || null, t)); }
  return out;
}
"""

SIGNAL = r"""
// One-Euro: still jitter shrinks; a quick ramp is followed closely
{ const r = Y.rng(1), f = new S.OneEuroFilter({ minCutoff: 1, beta: 4 }), inp = [], out = [];
  for (let n = 0; n < 300; n++) { const x = 0.5 + r.gauss(0.003); inp.push(x); out.push(f.filter(x, n / 30)); }
  const sd = a => { const m = a.reduce((s, v) => s + v, 0) / a.length; return Math.sqrt(a.reduce((s, v) => s + (v - m) ** 2, 0) / a.length); };
  assert.ok(sd(out.slice(60)) < 0.5 * sd(inp.slice(60)), "jitter not reduced");
  const g = new S.OneEuroFilter({ minCutoff: 1, beta: 4 }); let y = 0;
  for (let n = 0; n <= 15; n++) y = g.filter(0.4 * n / 15, n / 30);
  assert.ok(0.4 - y < 0.06, `lag ${0.4 - y}`); }
// quaternions: rotation, basis round trip, slerp halves the angle, twist about an axis
{ const q = S.quat.fromAxisAngle([0, 1, 0], 0.7), v = S.quat.rotate(q, [1, 0, 0]);
  assert.ok(Math.abs(v[0] - Math.cos(0.7)) < 1e-12 && Math.abs(v[2] + Math.sin(0.7)) < 1e-12);
  const b = S.quat.fromBasis(S.quat.rotate(q, [1, 0, 0]), S.quat.rotate(q, [0, 1, 0]), S.quat.rotate(q, [0, 0, 1]));
  assert.ok(Math.abs(Math.abs(S.quat.dot(b, q)) - 1) < 1e-9, "basis round trip");
  assert.ok(Math.abs(S.quat.angle(S.quat.slerp([0, 0, 0, 1], q, 0.5)) - 0.35) < 1e-9 && Math.abs(S.quat.twist(q, [0, 1, 0]) - 0.7) < 1e-12);
  const rv = S.quat.toRotVec(q); assert.ok(Math.abs(rv[1] - 0.7) < 1e-12 && Math.abs(S.quat.dot(S.quat.fromRotVec(rv), q) - 1) < 1e-12); }
// springs: no overshoot, and the same position at t = 0.5 s whatever the frame rate (exact solution)
{ const at = fps => { let x = 0, v = 0, mx = 0; for (let k = 0; k < fps / 2; k++) { [x, v] = S.springStep(x, v, 1, 20, 1 / fps); mx = Math.max(mx, x); } return [x, mx]; };
  const [a, ma] = at(20), [b] = at(30), [c] = at(60), [d] = at(144);
  assert.ok(ma <= 1 && Math.abs(a - b) < 1e-9 && Math.abs(b - c) < 1e-9 && Math.abs(c - d) < 1e-9, `${a} ${b} ${c} ${d}`);
  const qs = new S.QuatSpring(20); for (let k = 0; k < 60; k++) qs.step(S.quat.fromAxisAngle([0, 0, 1], 1), 1 / 30);
  assert.ok(Math.abs(S.quat.twist(qs.q, [0, 0, 1]) - 1) < 1e-3, "quaternion spring reaches its target"); }
// a hand's state reads the pose back
for (const label of ["Right", "Left"]) {
  const P = iso(Y.landmarks(hand({ label, roll: 0, pitch: 0 }))), F = S.handFrame(P, label);
  assert.ok(-F.z[2] > 0.95, `${label} palm facing ${-F.z[2]}`);
  for (const roll of [-0.8, -0.4, 0.4, 0.8]) {
    const Q = iso(Y.landmarks(hand({ label, roll, pitch: 0 }))), r0 = S.rollOf(S.handFrame(P, label), label).roll, r = S.rollOf(S.handFrame(Q, label), label).roll;
    assert.ok(Math.abs(r - r0 - roll) < 0.15, `${label} roll ${roll}: read ${r - r0}`);
  }
  const q = S.palmQuat(F); assert.ok(S.quat.angle(q) < 0.2, `${label} palm quaternion near identity facing the camera: ${S.quat.angle(q)}`);
}
{ const sig = new S.HandSignal({ restScale: Y.apparentScale(0.6) }), st = sig.update({ label: "Right", score: 0.95, lm: Y.landmarks(hand(Y.POSE.pinch)) }, 0);
  assert.ok(st.pinch > 0.95, `pinch ${st.pinch}`);
  assert.ok(new S.HandSignal().update({ label: "Right", score: 0.95, lm: Y.landmarks(hand()) }, 0).pinch === 0, "a relaxed hand is not pinching");
  const fist = new S.HandSignal().update({ label: "Right", score: 0.95, lm: Y.landmarks(hand(Y.POSE.fist)) }, 0), open = new S.HandSignal().update({ label: "Right", score: 0.95, lm: Y.landmarks(hand(Y.POSE.open)) }, 0);
  assert.ok(fist.minCurl > 0.85 && open.maxCurl < 0.1, `curls ${fist.curl} ${open.curl}`);
  assert.ok(Math.hypot(...st.local[0]) < 1e-9 && Math.abs(st.local[9][1] - 1) < 0.05, `local frame ${st.local[9]}`);    // wrist at 0; middle knuckle 1 up
  const at = d => new S.HandSignal({ restScale: Y.apparentScale(0.6) }).update({ label: "Right", score: 0.95, lm: Y.landmarks(hand({ depth: d })) }, 0).depth;
  assert.ok(Math.abs(at(0.5) - at(0.6) - Math.log(0.5 / 0.6)) < 0.03 && at(0.45) < at(0.5), `depth from size ${at(0.5) - at(0.6)}`); }
// a one-frame glitch is caught; a short dropout coasts and picks up; a hand out of its zone is suspended
{ const r = Y.rng(2), p = new Y.Path("Right", hand(), r, { drift: 0 }); p.wait(3);
  const sig = new S.HandSignal({ restScale: Y.apparentScale(0.6) }); let st;
  for (let k = 0; k < 30; k++) st = sig.update({ label: "Right", score: 0.95, lm: Y.landmarks(p.at(k / 30)) }, k / 30);
  const bad = Y.landmarks(p.at(1)).map(([x, y, z]) => [x + 0.1, y, z]), g = sig.update({ label: "Right", score: 0.95, lm: bad }, 1);
  assert.ok(g.jump && g.confidence < st.confidence, "a glitch was not caught");
  for (let k = 31; k < 34; k++) st = sig.update(null, k / 30);
  assert.ok(st.present && st.coasting, "a short dropout is not coasting");
  st = sig.update({ label: "Right", score: 0.95, lm: Y.landmarks(p.at(34 / 30)) }, 34 / 30);
  assert.ok(st.present && st.fresh && !st.jump, "it did not pick up after the dropout");
  for (let k = 35; k < 60; k++) st = sig.update(null, k / 30);
  assert.ok(!st.present, "a long dropout is still present");
  const far = new Y.Path("Right", hand({ x: 0.95, y: 0.95 }), r, { drift: 0 }); far.wait(2);
  const s2 = signalRun(far, 1.5);
  assert.ok(!s2.at(-1).inZone && s2.at(-1).suspended, "out of the zone is not suspended"); }
"""

GESTURES = r"""
// time-based hysteresis: the same dwell in seconds at 15, 30 and 60 frames a second
{ for (const fps of [15, 30, 60]) { const h = new Hysteresis({ on: 0.6, off: 0.3, dwellOn: 0.2, dwellOff: 0 }); let at = null;
    for (let k = 0; k < fps; k++) if (h.update(1, k / fps) && at === null) at = k / fps;
    assert.ok(Math.abs(at - 0.2) <= 1 / fps + 1e-9, `${fps} fps: on after ${at}`); }
  const h = new Hysteresis({ on: 0.6, off: 0.3, dwellOn: 0.2 }); let on = null;
  [1, 1, 0.5, 1, 1, 1, 1, 1].forEach((x, k) => { if (h.update(x, k / 30) && on === null) on = k / 30; });
  assert.ok(on !== null && on <= 0.2 + 1e-9, `a dip between the thresholds restarted the hold: ${on}`); }
function feed(paths, secs, { fps = 30, dominant = "Right", noise = Y.NOISE.none, override } = {}) {
  const roles = new S.HandRoles(null, { restScale: Y.apparentScale(0.6) }, dominant), g = new GestureClassifier({}, dominant), tr = new Y.Tracker(noise, 3), ev = [];
  for (let k = 0; k <= secs * fps; k++) { const t = k / fps; let poses = paths.map(p => p.at(t)); if (override) poses = override(t, poses);
    const f = tr.sample(t, poses); f.hands = f.hands.map(h => ({ ...h, label: h.truth }));
    const out = g.update(t, roles.update(f)); ev.push(...out.events); }
  return ev;
}
const starts = (ev, gst) => ev.filter(e => e.type === "start" && e.gesture === gst);
{ const r = Y.rng(4), p = new Y.Path("Right", hand(), r, { drift: 0 }); p.wait(1.2).to(Y.POSE.pinch, 0.18).wait(0.6).to(Y.READY, 0.2).wait(0.5);
  const ev = feed([p], p.end);
  assert.equal(starts(ev, "capture").length, 1, JSON.stringify(ev)); assert.ok(ev.some(e => e.type === "end" && e.gesture === "capture"), "release did not end the capture");
  // the same at 15 and 60 frames a second, within a frame of the slower rate
  const at = fps => starts(feed([p], p.end, { fps }), "capture")[0]?.t;
  assert.ok(Math.abs(at(15) - at(60)) <= 1 / 15 + 1e-9, `capture at ${at(15)} vs ${at(60)}`);
  // a one-frame (and a two-frame) near-pinch never captures
  for (const L of [1, 2]) { const q = new Y.Path("Right", hand(Y.POSE.point), r, { drift: 0 }); q.wait(4);
    const ev2 = feed([q], 4, { override: (t, ps) => (Math.round(t * 30) % 30 < L && t > 1.5 ? ps.map(h => ({ ...h, pinch: 0.9 })) : ps) });
    assert.equal(starts(ev2, "capture").length, 0, `${L}-frame pinch bursts captured`); } }
// a fist moving fast across the frame does not freeze; a fist held still does
{ const r = Y.rng(5), p = new Y.Path("Right", hand(Y.POSE.fist), r, { drift: 0 }); p.wait(0.6).to({ x: 0.3 }, 0.4).to({ x: 0.75 }, 0.4).wait(0.05);
  assert.equal(starts(feed([p], p.end), "freeze").length, 0, "a moving fist froze");
  const q = new Y.Path("Right", hand(), r, { drift: 0 }); q.wait(1.2).to(Y.POSE.fist, 0.2).wait(0.6);
  assert.equal(starts(feed([q], q.end), "freeze").length, 1, "a still fist did not freeze"); }
// bimanual: the support hand pinching first makes the dominant pinch a two-hand hold; with handedness swapped too
for (const dominant of ["Right", "Left"]) {
  const r = Y.rng(6), sup = dominant === "Right" ? "Left" : "Right", sx = dominant === "Right" ? 1 : -1;
  const d = new Y.Path(dominant, hand({ label: dominant, x: 0.5 + 0.11 * sx }), r, { drift: 0 }), s = new Y.Path(sup, hand({ label: sup, x: 0.5 - 0.11 * sx }), r, { drift: 0 });
  d.wait(1.3).to(Y.POSE.pinch, 0.18).wait(0.3).to({ x: 0.5 + 0.17 * sx }, 0.5).wait(0.4); s.wait(1.1).to(Y.POSE.pinch, 0.18).wait(0.5).to({ x: 0.5 - 0.17 * sx }, 0.5).wait(0.4);
  const ev = feed([d, s], d.end, { dominant });
  assert.equal(starts(ev, "capture").length, 0, `${dominant}: the dominant pinch was taken as a capture`);
  assert.equal(starts(ev, "spread").length, 1, `${dominant}: no spread: ${JSON.stringify(ev)}`); }
"""

INTENT = r"""
// execute never commits without a confirm, whatever the evidence
{ const r = Y.rng(7);
  for (let run = 0; run < 200; run++) {
    const f = new IntentFilter(); let t = 0;
    for (let k = 0; k < 60; k++) {
      t += r.uniform(1 / 60, 1 / 15);
      const evidence = Object.fromEntries(GESTURES.map(g => [g, r.chance(0.3) ? r.next() : 0]));
      if (r.chance(0.2)) evidence.reset = 1;
      const o = f.update({ t, evidence, context: { present: true, inZone: r.chance(0.9), engaged: r.chance(0.5), confidence: r.next() } });
      assert.ok(o.committed !== "execute" && !o.events.some(e => e.to === "execute" && e.type === "commit"), "execute committed without a confirm");
      const sum = INTENTS.reduce((s, x) => s + o.posterior[x], 0); assert.ok(Math.abs(sum - 1) < 1e-9);
    }
  }
  // with one confirm, it commits once; strong reset evidence without one gives a preview that needs it
  const f = new IntentFilter(); let o, t = 0, commits = 0, sawPreview = false;
  for (let k = 0; k < 40; k++) { t += 1 / 30; o = f.update({ t, evidence: { reset: 1 }, context: { present: true, inZone: true, engaged: true, confidence: 1 }, confirm: k === 25 });
    if (o.preview && o.preview.state === "execute" && o.preview.needsConfirm) sawPreview = true; commits += o.events.filter(e => e.type === "commit" && e.to === "execute").length; }
  assert.ok(sawPreview && commits === 1, `preview ${sawPreview}, commits ${commits}`); }
// time-based: the same evidence at 30 and 60 frames a second ends at about the same belief
{ const end = fps => { const f = new IntentFilter(); let o; for (let k = 0; k <= fps; k++) o = f.update({ t: k / fps, evidence: { capture: k > fps / 2 ? 1 : 0 }, context: { present: true, inZone: true, engaged: true, confidence: 1 } }); return o; };
  const a = end(30), b = end(60); assert.equal(a.committed, b.committed); assert.ok(Math.abs(a.posterior.select - b.posterior.select) < 0.15, `${a.posterior.select} ${b.posterior.select}`); }
"""

TARGETING = r"""
// prediction: capped at 100 ms; follows a ramp; its lead capped in pixels; no jumps on a wrong prediction; no added
// jitter at rest
{ const k = new KalmanCV({ q: 6e4, r: 30 }); for (let n = 0; n < 60; n++) k.step(500 * n / 30, 1 / 30);
  assert.equal(k.ahead(5), k.ahead(MAX_HORIZON)); assert.ok(Math.abs(k.v - 500) < 25, `velocity ${k.v}`);
  const h = new PredictiveHighlighter({ horizon: 0.1, maxLead: 50 }); let last = null, step = 0, lead = 0;
  for (let n = 0; n < 90; n++) { const x = n < 45 ? 200 + 30 * n : 200 + 30 * 45 - 30 * (n - 45);       // a fast move that reverses
    const o = h.update([x, 300], n / 30); if (last) step = Math.max(step, Math.hypot(o.shown[0] - last[0], o.shown[1] - last[1])); last = o.shown;
    lead = Math.max(lead, Math.hypot(o.predicted[0] - o.filtered[0], o.predicted[1] - o.filtered[1])); }
  assert.ok(lead <= 50 + 1e-9, `lead ${lead}`); assert.ok(step < 60, `the shown point jumped ${step} px`);
  const r = Y.rng(8), s = new PredictiveHighlighter({ horizon: 0.1 }); const dev = [];
  for (let n = 0; n < 120; n++) { const o = s.update([400 + r.gauss(4), 300 + r.gauss(4)], n / 30); if (n > 30) dev.push(Math.hypot(o.predicted[0] - o.filtered[0], o.predicted[1] - o.filtered[1])); }
  assert.ok(Math.max(...dev) < 1e-9, `lead at rest ${Math.max(...dev)}`); }
// magnetism: confidence scales the capture radius; a lock holds until clearly away
{ const m = new MagneticSelector(), T = [{ id: 1, x: 100, y: 100, r: 20 }];
  assert.ok(m.radiusOf(T[0], 1) > m.radiusOf(T[0], 0.2), "confidence does not scale the radius");
  assert.equal(m.update([135, 100], 1, T, 0).locked, 1, "inside the magnet, not locked");
  m.reset(); assert.equal(m.update([135, 100], 0.1, T, 0).locked, null, "a doubtful cursor was pulled in");
  m.reset(); m.update([110, 100], 1, T, 0);
  assert.equal(m.update([142, 100], 1, T, 0.05).locked, 1, "let go just past its edge");
  let L = 1; for (let k = 0; k < 10; k++) L = m.update([200, 100], 1, T, 0.1 + k / 30).locked; assert.equal(L, null, "never let go"); }
"""

CONTROLLERS = r"""
function engineRun(paths, secs, { names = ["A", "B", "C"], noise = Y.noiseLevel(1), confirmAt = null, targets = [] } = {}) {
  const eng = new ThirdEyeEngine({ controllers: names, calibration: { restScale: Y.apparentScale(0.6) } }), tr = new Y.Tracker(noise, 11), outs = [];
  eng.setTargets(targets);
  for (let k = 0; k <= secs * 30; k++) { const t = k / 30; if (confirmAt !== null && Math.abs(t - confirmAt) < 1 / 60) eng.confirm(); outs.push(eng.process(tr.sample(t, paths.map(p => p.at(t))))); }
  return outs;
}
const evs = (outs, n) => outs.flatMap(o => o.controllers[n].events);
// held still: A's deadband holds the object still; B and C stay well under the raw jitter
{ const r = Y.rng(9), p = new Y.Path("Right", hand(), r, { drift: 0 }); p.wait(1.2).to(Y.POSE.pinch, 0.18).wait(3);
  const outs = engineRun([p], p.end), late = outs.filter(o => o.t > 2.2), dev = pts => { const m = [0, 1].map(i => pts.reduce((s, q) => s + q[i], 0) / pts.length);
    return Math.sqrt(pts.reduce((s, q) => s + (q[0] - m[0]) ** 2 + (q[1] - m[1]) ** 2, 0) / pts.length); };
  const raw = dev(late.filter(o => o.cursorRaw).map(o => o.cursorRaw));
  for (const n of ["A", "B", "C"]) { assert.ok(late.every(o => o.controllers[n].active.capture), `${n} lost the capture`);
    assert.ok(dev(late.map(o => o.controllers[n].object.pos)) < 0.7 * raw, `${n} jitter ${dev(late.map(o => o.controllers[n].object.pos))} vs raw ${raw}`); }
  assert.ok(dev(late.map(o => o.controllers.A.object.pos)) < 2, "A's deadband"); }
// B places a held object without overshoot (noise-free move and stop)
{ const r = Y.rng(10), p = new Y.Path("Right", hand(), r, { drift: 0, tremor: 0 }); p.wait(1.2).to(Y.POSE.pinch, 0.18).wait(0.4).to({ x: 0.75 }, 0.5).wait(1.2);
  const outs = engineRun([p], p.end, { noise: Y.NOISE.none }), xs = outs.filter(o => o.controllers.B.active.capture).map(o => o.controllers.B.object.pos[0]);
  assert.ok(Math.max(...xs) - xs.at(-1) < 0.5, `B overshot ${Math.max(...xs) - xs.at(-1)} px`); }
// a reset is armed by two still palms and executed only with a confirm
{ const mk = (confirmAt) => { const r = Y.rng(12), a = new Y.Path("Right", hand({ x: 0.65 }), r, { drift: 0 }), b = new Y.Path("Left", hand({ label: "Left", x: 0.35 }), r, { drift: 0 });
    a.wait(1).to({ ...Y.POSE.open, roll: 0, pitch: 0 }, 0.2).wait(1.5); b.wait(1).to({ ...Y.POSE.open, roll: 0, pitch: 0 }, 0.2).wait(1.5);
    return engineRun([a, b], a.end, { confirmAt }); };
  const none = mk(null), yes = mk(2.0);
  for (const n of ["A", "B", "C"]) {
    assert.equal(evs(none, n).filter(e => e.type === "execute").length, 0, `${n} executed without a confirm`);
    assert.equal(evs(yes, n).filter(e => e.type === "execute").length, 1, `${n} did not execute on the confirm: ${JSON.stringify(evs(yes, n))}`); } }
// C previews what it predicts while the intent is unsure, and every preview ends (promoted or retracted)
{ const r = Y.rng(13), p = new Y.Path("Right", hand(), r); p.wait(1.2).to(Y.POSE.pinch, 0.16).wait(0.5).to(Y.READY, 0.2).wait(0.6);
  const e = evs(engineRun([p], p.end, { names: ["C"] }), "C");
  assert.ok(e.some(x => (x.type === "activate" || x.type === "promote") && x.action === "capture"), "C did not capture");
  const open = new Set(); for (const x of e) { if (x.type === "preview") open.add(x.action); if (x.type === "promote" || x.type === "retract") open.delete(x.action); }
  assert.equal(open.size, 0, "a preview never ended"); }
// the flag: URL first, then the stored setting, else off; a static build is always off
{ for (const s of ["", "?thirdeye=1", "?thirdeye=0"]) for (const st of [null, "on", "off"]) assert.equal(thirdEyeWanted(s, st, true), false);
  assert.equal(thirdEyeWanted("", null, false), false); assert.equal(thirdEyeWanted("?thirdeye=1", null, false), true);
  assert.equal(thirdEyeWanted("?thirdeye=0", "on", false), false); assert.equal(thirdEyeWanted("", "on", false), true);
  const c = calibrationConfig({ hand: "Left", rest: [0.4, 0.3], radius: 0.25, restScale: 0.1, pinch: { closed: 0.1, open: 0.8 }, speed: 1.4 });
  assert.equal(c.dominant, "Left"); assert.deepEqual(c.signal.zone, { center: [0.4, 0.3], radius: 0.25 }); assert.equal(c.gestures.speed, 1.4);
  assert.deepEqual(calibrationConfig({ radius: "nonsense", speed: 99 }).gestures, { speed: 3 }); }
"""


@node
def test_signal_filters_quaternions_springs_and_the_hand_state(tmp_path):
    _run(tmp_path, SIGNAL, "signal ok")


@node
def test_gestures_are_time_based_debounced_and_bimanual(tmp_path):
    _run(tmp_path, GESTURES, "gestures ok")


@node
def test_intent_never_executes_without_a_confirm(tmp_path):
    _run(tmp_path, INTENT, "intent ok")


@node
def test_targeting_predicts_within_bounds_and_locks_with_hysteresis(tmp_path):
    _run(tmp_path, TARGETING, "targeting ok")


@node
def test_controllers_a_b_c_and_the_flag(tmp_path):
    _run(tmp_path, CONTROLLERS, "controllers ok")


@node
def test_every_third_eye_module_parses_as_a_module(tmp_path):
    for f in sorted(TE.glob("*.js")):
        copy = tmp_path / (f.stem + ".mjs")
        shutil.copyfile(f, copy)
        r = subprocess.run(["node", "--check", str(copy)], capture_output=True, text=True, timeout=60)
        assert r.returncode == 0, f.name + r.stderr[-1500:]


@node
def test_the_lab_runs_small_and_its_simulated_figures_are_sane(tmp_path):
    d = _copy(tmp_path)
    out, rec = tmp_path / "lab.json", tmp_path / "rec.json"
    env = {**os.environ, "THIRDEYE_DIR": str(d / "thirdeye")}
    r = subprocess.run(["node", str(REPO / "scripts" / "thirdeye_lab.mjs"), "--small", "--json", str(out), "--write-recording", str(rec)],
                       capture_output=True, text=True, timeout=600, env=env)
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]
    assert "SIMULATED" in r.stdout.splitlines()[0] and "SIMULATED" in r.stdout.splitlines()[-1]
    R = json.loads(out.read_text())
    assert R["label"] == "SIMULATED"
    for n in "ABC":
        assert 0 < R["stillness"]["objectRmsPx"][n] < R["stillness"]["rawRmsPx"], n              # quieter than the raw input
        assert R["latency"][n]["perGesture"]["capture"]["p95"] < 150, n
        assert R["idle"]["byKind"]["typing"]["commits"][n] == 0 and R["idle"]["byKind"]["scratching"]["commits"][n] == 0, n
        assert R["dropouts"][n]["holdsLostDuringDropout"] == 0, n
        assert R["targetCapture"][n]["captured"] >= R["targetCapture"][n]["trials"] - 1, n
    assert R["idle"]["executes"] == 0                                                            # never without a confirm
    for name, v in R["probes"].items():                                                          # the accident probes
        if "3-frame" in name:
            continue                      # 100 ms of pinch is a pinch: reported, not gated (the latency trade-off)
        for n in "ABC":
            x = v[n]
            assert x.get("commits", 0) == 0 and x.get("commitsAfterItAppears", 0) == 0 and x.get("captures", 0) == 0, (name, n, x)
            assert x.get("executes", 0) == 0 and x.get("otherCommits", 0) == 0 and abs(x.get("scaleChangePct", 0)) < 1e-9, (name, n, x)
    for n in "BC":
        assert R["rates"]["noiseFree"][n]["sameDecisionWithinOneSlowFrame"] >= 0.8 * R["rates"]["noiseFree"][n]["trials"], n
    # the recording it wrote replays through the same engine
    r2 = subprocess.run(["node", str(REPO / "scripts" / "thirdeye_lab.mjs"), "--small", "--trials", "1", "--idle", "0.2", "--recording", str(rec)],
                        capture_output=True, text=True, timeout=600, env=env)
    assert r2.returncode == 0 and "recording rec.json" in r2.stdout, r2.stderr[-2000:]
    assert json.loads(rec.read_text())["synthetic"] is True


def test_the_flag_is_off_by_default_and_forced_off_in_a_static_build(tmp_path):
    app = (DASH / "mayank-app.js").read_text()
    hook = app[app.index("// ------------------------------------------------------------------ Third Eye"):app.index("// ------------------------------------------------------------------ two models debate")]
    assert 'THIRDEYE.on = !STATIC && (params.get("thirdeye") === "1" || (params.get("thirdeye") !== "0" && localGet("mayank.thirdeye", "") === "on"));' in hook
    assert hook.count('import("/static/thirdeye/engine.js")') == 1 and "if (THIRDEYE.on) {" in hook.split('import("/static/thirdeye/engine.js")')[0]
    assert app.count('"/static/thirdeye/') == 2                                             # the engine and the north star, both
    assert hook.count('"/static/thirdeye/') == 2 and all(hook.index("if (THIRDEYE.on) {") < i for i in    # inside the flag
               [hook.index('import("/static/thirdeye/engine.js")'), hook.index('import("/static/thirdeye/northstar.js")')])
    assert not any("thirdeye" in line for line in app.splitlines()[:12])                    # no static import at the top
    sys.path.insert(0, str(REPO / "scripts"))
    import mayank_static
    assert not any("thirdeye" in a for a in mayank_static.ASSETS)
    field, replay = (json.loads((DASH / f).read_text()) for f in ("demo-field.json", "demo-replay.json"))
    out = tmp_path / "site"
    mayank_static.build(out, field, replay)
    built = [p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()]
    assert not any("thirdeye" in p for p in built), built                                    # no module, no lab page
    assert "window.MAYANK_STATIC" in (out / "index.html").read_text()                       # STATIC is set: the flag is off


def test_the_lab_page_is_served_locally_and_the_modules_ship():
    from fastapi.testclient import TestClient
    from pcim.api import create_app
    from pcim.engine import PersonalCI
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        c = TestClient(create_app(PersonalCI(d, seed=0)))
        page = c.get("/thirdeye-lab")
        assert page.status_code == 200 and "<title>Third Eye lab</title>" in page.text and "/static/thirdeye/lab-page.js" in page.text
        assert "LIVE" in page.text and "never leaves the browser" in page.text
        for f in ("engine.js", "signal.js", "gestures.js", "intent.js", "targeting.js", "controllers.js", "synth.js", "lab-page.js"):
            r = c.get(f"/static/thirdeye/{f}")
            assert r.status_code == 200 and "javascript" in r.headers["content-type"], f
        assert c.get("/static/thirdeye-lab.html").status_code == 200
    pkg = (REPO / "pyproject.toml").read_text()
    assert '"dashboard/thirdeye/*"' in pkg                                                       # the modules ship in the package
