// Third Eye, synthetic hands for the lab and the tests: SIMULATED data, never a measurement of a person.
// The hand itself is mayank-xr.js's 21-joint kinematic model (handJoints: per-finger curl, a pinch that brings the thumb
// to the index tip, finger spread), the same one the tour's simulated hands use. Here it is placed in front of a
// camera (position, depth, the palm's roll, pitch and in-plane turn), projected as MediaPipe reports it (x, y in 0..1
// of the image, z relative to the wrist in units of x), mirrored as CameraHands passes it on, and given the tracker's
// faults: per-landmark jitter, a whole-hand wobble, size wobble, one-frame glitches, low scores near the image's edge,
// swapped left/right labels and dropouts. Every one of those is an assumption with a number on it (NOISE below),
// chosen to resemble a laptop webcam at arm's length; none was measured here. A real recording ("record hands" in
// MAYANK, or the Third Eye lab page) replays through the same engine for that.
//
// Copyright The ALTER authors. Apache-2.0.
import { handJoints } from "../mayank-xr.js";

// ---------------------------------------------------------------- seeded randomness
export function rng(seed = 1) {            // mulberry32: small, fast, and the same everywhere
  let a = seed >>> 0;
  const next = () => { a = (a + 0x6D2B79F5) >>> 0; let t = a; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
  const r = { next, uniform: (lo = 0, hi = 1) => lo + (hi - lo) * next(), int: (lo, hi) => lo + Math.floor(next() * (hi - lo + 1)),
    chance: p => next() < p, pick: arr => arr[Math.floor(next() * arr.length)],
    gauss: (s = 1) => s * Math.sqrt(-2 * Math.log(next() + 1e-12)) * Math.cos(2 * Math.PI * next()) };
  return r;
}
export const minJerk = u => (u <= 0 ? 0 : u >= 1 ? 1 : u * u * u * (10 - 15 * u + 6 * u * u));

// ---------------------------------------------------------------- the camera and the hand in front of it
export const CAMERA = Object.freeze({ aspect: 4 / 3, fovX: 1.1 });     // a laptop webcam: 4:3, about 63 degrees across
const FW = 1 / (2 * Math.tan(CAMERA.fovX / 2));                         // focal length in image widths
const PALM = [0, 5, 9, 13, 17];
// hand space (mayank-xr.js: x right, y the back of the hand, z toward the wrist; the fingers point along -z) to the
// camera's (x right, y down, z away): palm toward the camera, fingers up
const R0 = [[-1, 0, 0], [0, 0, 1], [0, 1, 0]];        // columns: where hand x, y, z go
const matCol = (M, v) => [M[0][0] * v[0] + M[1][0] * v[1] + M[2][0] * v[2], M[0][1] * v[0] + M[1][1] * v[1] + M[2][1] * v[2], M[0][2] * v[0] + M[1][2] * v[1] + M[2][2] * v[2]];
const lerp3 = (a, b, u) => [a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u, a[2] + (b[2] - a[2]) * u];
const rotX = a => { const c = Math.cos(a), s = Math.sin(a); return v => [v[0], c * v[1] - s * v[2], s * v[1] + c * v[2]]; };
const rotZ = a => { const c = Math.cos(a), s = Math.sin(a); return v => [c * v[0] - s * v[1], s * v[0] + c * v[1], v[2]]; };

// A hand pose: { label, x, y (where its palm is, in 0..1 of the mirrored image), depth (m), roll (about the hand's
// long axis; 0 palm to the camera), pitch (fingers toward the camera, +), turn (in the image plane), curl[5]
// (thumb first), pinch 0..1, spread 0..1 }. Returns the 21 landmarks without noise, as CameraHands passes them on.
export function landmarks(h) {
  const side = h.label === "Left" ? -1 : 1;
  const J = handJoints({ curl: h.curl, pinch: 0, spread: h.spread ?? 0.5 }, side);
  // The pinch is done here: handJoints' own pinch blends the thumb's joints one index off and never moves its tip
  // (harmless for the tour's look, but a pinch it draws does not close). The thumb's tip goes to the index tip,
  // its middle joints along the way, by the pinch amount.
  const k = Math.max(0, Math.min(1, h.pinch || 0));
  if (k > 0) {
    const base = J[1], tip = J[8], goal = [base, lerp3(base, tip, 0.45), lerp3(base, tip, 0.78), tip];
    for (let j = 2; j <= 4; j++) J[j] = lerp3(J[j], goal[j - 1], k);
  }
  const roll = rotZ((h.roll || 0) * side), pitch = rotX(h.pitch || 0), turn = rotZ(h.turn || 0);
  const C = J.map(p => turn(matCol(R0, roll(pitch(p)))));                  // camera axes, wrist at the origin
  const pc = PALM.reduce((s, i) => [s[0] + C[i][0] / 5, s[1] + C[i][1] / 5, s[2] + C[i][2] / 5], [0, 0, 0]);
  const Z0 = h.depth, X0 = ((1 - h.x) - 0.5) * Z0 / FW, Y0 = (h.y - 0.5) / CAMERA.aspect * Z0 / FW;   // un-mirror x
  const W = C.map(p => [p[0] - pc[0] + X0, p[1] - pc[1] + Y0, p[2] - pc[2] + Z0]);
  const zw = W[0][2];
  return W.map(([X, Y, Z]) => [1 - (0.5 + FW * X / Z), 0.5 + FW * Y / Z * CAMERA.aspect, FW * (Z - zw) / zw]);
}
// how big a hand of 9.4 cm looks at a depth, in image widths (wrist to middle knuckle)
export const apparentScale = depth => 0.0936 * FW / depth;

// ---------------------------------------------------------------- the tracker's faults
export const NOISE = Object.freeze({
  realistic: { jitter: 0.003, zJitter: 0.006, wobble: 0.0015, wobbleTau: 0.12, size: 0.012, sizeTau: 0.2,
               glitch: 0.003, fingerGlitch: 0.002, labelSwap: 0.01, score: [0.93, 0.03], dropoutRate: 1 / 20, dropoutFrames: [2, 6],
               frameJitter: 0.0015 },
  none: { jitter: 0, zJitter: 0, wobble: 0, wobbleTau: 0.12, size: 0, sizeTau: 0.2, glitch: 0, fingerGlitch: 0, labelSwap: 0,
          score: [0.95, 0], dropoutRate: 0, dropoutFrames: [0, 0], frameJitter: 0 },
});
export const noiseLevel = (k = 1) => { const n = NOISE.realistic;   // the realistic faults, all scaled by k
  return { ...n, jitter: n.jitter * k, zJitter: n.zJitter * k, wobble: n.wobble * k, size: n.size * k, glitch: n.glitch * k,
           fingerGlitch: n.fingerGlitch * k, labelSwap: n.labelSwap * k, dropoutRate: n.dropoutRate * k }; };

// A tracker that sees hand poses through those faults. sample(t, poses) -> the frame CameraHands would have passed on:
// { t, hands: [{ label, score, lm }] }. Hands with their palm outside the image are not seen; near the edge, less surely.
export class Tracker {
  constructor(noise = NOISE.realistic, seed = 1) {
    this.n = { ...NOISE.realistic, ...noise }; this.r = rng(seed); this.state = {}; this.t = null; this.glitchLeft = {};
  }
  ou(key, sigma, tau, dt) {                 // an Ornstein-Uhlenbeck wobble: stationary sd sigma, correlation time tau
    const s = (this.state[key] ??= 0), rho = Math.exp(-dt / tau);
    return (this.state[key] = rho * s + Math.sqrt(1 - rho * rho) * this.r.gauss(sigma));
  }
  sample(t, poses) {
    const dt = this.t === null ? 1 / 30 : Math.max(1e-3, t - this.t); this.t = t;
    const n = this.n, hands = [];
    for (const h of poses) {
      if (!h) continue;
      const k = h.label;
      // a dropout: the tracker loses this hand for a few frames
      const D = (this.state["drop" + k] ??= 0);
      if (D > 0) { this.state["drop" + k] = D - 1; continue; }
      if (n.dropoutRate > 0 && this.r.chance(n.dropoutRate * dt)) { this.state["drop" + k] = this.r.int(n.dropoutFrames[0], n.dropoutFrames[1]) - 1; continue; }
      const px = h.x, py = h.y;
      if (px < -0.02 || px > 1.02 || py < -0.02 || py > 1.02 || h.hidden) continue;
      let lm = landmarks(h);
      // size wobble about the palm, a whole-hand wobble, then each landmark's own jitter
      const sz = Math.exp(this.ou("size" + k, n.size, n.sizeTau, dt)), wx = this.ou("wx" + k, n.wobble, n.wobbleTau, dt),
            wy = this.ou("wy" + k, n.wobble, n.wobbleTau, dt);
      const c = PALM.reduce((s, i) => [s[0] + lm[i][0] / 5, s[1] + lm[i][1] / 5], [0, 0]);
      lm = lm.map(([x, y, z]) => [c[0] + (x - c[0]) * sz + wx + this.r.gauss(n.jitter), c[1] + (y - c[1]) * sz + (wy + this.r.gauss(n.jitter)) * CAMERA.aspect,
                                  z * sz + this.r.gauss(n.zJitter)]);
      // one-frame glitches: the whole hand misplaced, or two fingertips collapsed onto the palm
      if (n.glitch > 0 && this.r.chance(n.glitch)) {
        const a = this.r.uniform(0, 2 * Math.PI), d = this.r.uniform(0.04, 0.12);
        lm = lm.map(([x, y, z]) => [x + d * Math.cos(a), y + d * Math.sin(a) * CAMERA.aspect, z]);
      } else if ((this.glitchLeft[k] || 0) > 0 || (n.fingerGlitch > 0 && this.r.chance(n.fingerGlitch))) {
        this.glitchLeft[k] = (this.glitchLeft[k] || this.r.int(1, 2)) - 1;
        for (const i of [7, 8, 11, 12]) lm[i] = [c[0] + this.r.gauss(0.005), c[1] + this.r.gauss(0.005), lm[i][2]];
      }
      const edge = Math.min(px, 1 - px, py, 1 - py);
      const score = Math.max(0.3, Math.min(1, n.score[0] + this.r.gauss(n.score[1]) - (edge < 0.08 ? 0.35 * (1 - edge / 0.08) : 0)));
      const label = n.labelSwap > 0 && this.r.chance(n.labelSwap) ? (k === "Left" ? "Right" : "Left") : k;
      hands.push({ label, score, lm, truth: k });
    }
    return { t, hands };
  }
}

// ---------------------------------------------------------------- moving hands: keyframed, eased, with a living drift
// a relaxed hand: fingers loosely bent (the tour's "relaxed" is straighter than a resting hand is)
export const READY = { curl: [0.35, 0.45, 0.5, 0.55, 0.6], pinch: 0, spread: 0.5 };
export const POSE = {
  ready: READY, open: { curl: [0, 0, 0, 0, 0], pinch: 0, spread: 1 }, pinch: { curl: [0.2, 0.42, 0.5, 0.6, 0.65], pinch: 1, spread: 0.3 },
  fist: { curl: [0.8, 1, 1, 1, 1], pinch: 0, spread: 0 }, point: { curl: [0.7, 0, 0.95, 1, 1], pinch: 0, spread: 0.2 },
};
const KEYS = ["x", "y", "depth", "roll", "pitch", "turn", "pinch", "spread", "c0", "c1", "c2", "c3", "c4"];
const flat = h => ({ x: h.x, y: h.y, depth: h.depth, roll: h.roll || 0, pitch: h.pitch || 0, turn: h.turn || 0, pinch: h.pinch || 0,
                     spread: h.spread ?? 0.5, c0: h.curl[0], c1: h.curl[1], c2: h.curl[2], c3: h.curl[3], c4: h.curl[4] });
// A hand's path: from a pose, eased (minimum jerk) to the next over a duration, and so on; small drift and a
// physiological tremor ride on top (amplitudes in image widths), so a "still" hand is as still as a real one.
export class Path {
  constructor(label, start, r, { drift = 0.004, tremor = 0.0004 } = {}) {
    this.label = label; this.keys = [{ t: 0, p: flat(start) }]; this.hidden = [];
    this.drift = Array.from({ length: 3 }, () => ({ f: r.uniform(0.15, 0.9), ph: r.uniform(0, 6.3), a: drift * r.uniform(0.3, 1), fy: r.uniform(0.15, 0.9), py: r.uniform(0, 6.3) }));
    this.trem = { f: r.uniform(8, 11), ph: r.uniform(0, 6.3), a: tremor };
  }
  get end() { return this.keys.at(-1).t; }
  // move to `to` (any of the pose fields) starting at t0 (default: when the last move ended), over dur seconds
  to(to, dur, t0 = this.end) {
    const last = this.at(t0, true), p = { ...last };
    for (const [k, v] of Object.entries(to)) { if (k === "curl") v.forEach((c, i) => { p["c" + i] = c; }); else if (k in p) p[k] = v; }
    this.keys.push({ t: t0, p: last, hold: true }, { t: t0 + dur, p });
    this.keys.sort((a, b) => a.t - b.t);
    return this;
  }
  wait(dur) { const p = this.at(this.end, true); this.keys.push({ t: this.end + dur, p }); return this; }
  hide(t0, t1) { this.hidden.push([t0, t1]); return this; }
  at(t, bare = false) {
    const K = this.keys; let i = 0;
    while (i + 1 < K.length && K[i + 1].t <= t) i++;
    let p;
    if (i + 1 >= K.length || K[i].t >= t) p = { ...K[i].p };
    else { const a = K[i], b = K[i + 1], u = minJerk((t - a.t) / Math.max(1e-6, b.t - a.t)); p = {}; for (const k of KEYS) p[k] = a.p[k] + (b.p[k] - a.p[k]) * u; }
    if (bare) return p;
    let dx = 0, dy = 0;
    for (const d of this.drift) { dx += d.a * Math.sin(2 * Math.PI * d.f * t + d.ph); dy += d.a * Math.sin(2 * Math.PI * d.fy * t + d.py); }
    dx += this.trem.a * Math.sin(2 * Math.PI * this.trem.f * t + this.trem.ph); dy += this.trem.a * Math.cos(2 * Math.PI * this.trem.f * 1.07 * t + this.trem.ph);
    return { label: this.label, x: p.x + dx, y: p.y + dy * CAMERA.aspect, depth: p.depth, roll: p.roll, pitch: p.pitch, turn: p.turn,
             pinch: Math.max(0, Math.min(1, p.pinch)), spread: p.spread, curl: [p.c0, p.c1, p.c2, p.c3, p.c4].map(c => Math.max(0, Math.min(1, c))),
             hidden: this.hidden.some(([a, b]) => t >= a && t < b) };
  }
}

// The times a person's camera would deliver frames at: fps, with a little timing jitter, each delivered `latency`
// seconds after it was captured (the engine only ever sees delivery times, as in the page).
export function frameTimes(duration, fps, r, { latency = 0, jitter = 0.0015, t0 = 0 } = {}) {
  const out = [];
  for (let k = 0; t0 + k / fps <= t0 + duration; k++) {
    const capture = t0 + k / fps + (jitter ? r.gauss(jitter) : 0);
    out.push({ capture, deliver: capture + latency });
  }
  for (let i = 1; i < out.length; i++) if (out[i].deliver <= out[i - 1].deliver) out[i].deliver = out[i - 1].deliver + 1e-4;
  return out;
}
