// Third Eye, layer 1: the signal. From one hand's 21 tracked landmarks to a hand state the layers above can trust:
// filtered landmarks, a scale-normalised hand frame, the palm's orientation (a quaternion) and the wrist's roll, a
// continuous pinch strength, finger curls, velocity and acceleration, depth from the hand's size, how sure we are
// (presence, plausibility, jumps, occlusion) and whether the hand is in the zone where it means anything.
// Pure: no DOM, no clock, no network. Every function here runs in node and is tested there.
//
// Coordinates. Frames arrive as CameraHands gives them (mayank-hands.js): x, y in 0..1 of the MIRRORED camera image
// (x right, y down) and z MediaPipe's relative depth (the wrist is 0, nearer the camera is negative, in about the units
// of x). Inside, a point is (x, y / aspect, z): one unit is the image's width on every axis, so a distance or an angle
// does not depend on the camera's shape. A "hand scale" is the hand's own palm length; speeds and distances divided by
// it mean the same near the camera or far from it.
//
// Copyright The ALTER authors. Apache-2.0.

export const LM = Object.freeze({ WRIST: 0, THUMB_CMC: 1, THUMB_MCP: 2, THUMB_IP: 3, THUMB_TIP: 4, INDEX_MCP: 5, INDEX_PIP: 6,
  INDEX_DIP: 7, INDEX_TIP: 8, MIDDLE_MCP: 9, MIDDLE_TIP: 12, RING_MCP: 13, RING_TIP: 16, PINKY_MCP: 17, PINKY_TIP: 20 });
export const FINGERS = [[5, 6, 7, 8], [9, 10, 11, 12], [13, 14, 15, 16], [17, 18, 19, 20]];   // index, middle, ring, pinky
const PALM = [0, 5, 9, 13, 17];

// ---------------------------------------------------------------- small vector algebra (3-vectors as arrays)
export const add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
export const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
export const mul = (a, k) => [a[0] * k, a[1] * k, a[2] * k];
export const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
export const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
export const len = a => Math.hypot(a[0], a[1], a[2]);
export const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
export const dist2 = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
export const norm = a => { const n = len(a); return n > 1e-12 ? [a[0] / n, a[1] / n, a[2] / n] : [0, 0, 0]; };
export const lerp = (a, b, u) => a + (b - a) * u;
export const lerp3 = (a, b, u) => [a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u, a[2] + (b[2] - a[2]) * u];
export const clamp = (x, lo = 0, hi = 1) => (x < lo ? lo : x > hi ? hi : x);
// 0 at a, 1 at b, linear between (a > b gives a falling ramp)
export const ramp = (x, a, b) => clamp((x - a) / (b - a));
export const angleBetween = (a, b) => Math.atan2(len(cross(a, b)), dot(a, b));
export const wrapPi = a => a - 2 * Math.PI * Math.floor((a + Math.PI) / (2 * Math.PI));
const mean = (pts, idx) => { const s = [0, 0, 0]; for (const i of idx) { s[0] += pts[i][0]; s[1] += pts[i][1]; s[2] += pts[i][2]; } return mul(s, 1 / idx.length); };
// a time-aware exponential smoother's weight for a cutoff (Hz) over dt (s)
export const alphaFor = (cutoff, dt) => { const tau = 1 / (2 * Math.PI * cutoff); return dt > 0 ? 1 / (1 + tau / dt) : 0; };

// ---------------------------------------------------------------- quaternions, [x, y, z, w]
export const quat = {
  identity: () => [0, 0, 0, 1],
  dot: (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2] + a[3] * b[3],
  normalize(q) { const n = Math.hypot(q[0], q[1], q[2], q[3]) || 1; return [q[0] / n, q[1] / n, q[2] / n, q[3] / n]; },
  conj: q => [-q[0], -q[1], -q[2], q[3]],
  mul(a, b) {          // Hamilton product: a after b
    const [ax, ay, az, aw] = a, [bx, by, bz, bw] = b;
    return [aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz];
  },
  fromAxisAngle(axis, a) { const n = norm(axis), s = Math.sin(a / 2); return [n[0] * s, n[1] * s, n[2] * s, Math.cos(a / 2)]; },
  rotate(q, v) { const p = quat.mul(quat.mul(q, [v[0], v[1], v[2], 0]), quat.conj(q)); return [p[0], p[1], p[2]]; },
  // the rotation whose matrix has these columns (an orthonormal, right-handed basis): Shepperd's method
  fromBasis(x, y, z) {
    const m00 = x[0], m10 = x[1], m20 = x[2], m01 = y[0], m11 = y[1], m21 = y[2], m02 = z[0], m12 = z[1], m22 = z[2];
    const tr = m00 + m11 + m22; let q;
    if (tr > 0) { const s = Math.sqrt(tr + 1) * 2; q = [(m21 - m12) / s, (m02 - m20) / s, (m10 - m01) / s, 0.25 * s]; }
    else if (m00 > m11 && m00 > m22) { const s = Math.sqrt(1 + m00 - m11 - m22) * 2; q = [0.25 * s, (m01 + m10) / s, (m02 + m20) / s, (m21 - m12) / s]; }
    else if (m11 > m22) { const s = Math.sqrt(1 + m11 - m00 - m22) * 2; q = [(m01 + m10) / s, 0.25 * s, (m12 + m21) / s, (m02 - m20) / s]; }
    else { const s = Math.sqrt(1 + m22 - m00 - m11) * 2; q = [(m02 + m20) / s, (m12 + m21) / s, 0.25 * s, (m10 - m01) / s]; }
    return quat.normalize(q);
  },
  // the shortest arc from a to b at u in 0..1; nearly equal rotations are blended linearly (no division by ~0)
  slerp(a, b, u) {
    let d = quat.dot(a, b), c = b;
    if (d < 0) { d = -d; c = [-b[0], -b[1], -b[2], -b[3]]; }
    if (d > 0.9995) return quat.normalize([lerp(a[0], c[0], u), lerp(a[1], c[1], u), lerp(a[2], c[2], u), lerp(a[3], c[3], u)]);
    const th = Math.acos(d), s = Math.sin(th), wa = Math.sin((1 - u) * th) / s, wb = Math.sin(u * th) / s;
    return [a[0] * wa + c[0] * wb, a[1] * wa + c[1] * wb, a[2] * wa + c[2] * wb, a[3] * wa + c[3] * wb];
  },
  angle: q => 2 * Math.acos(Math.min(1, Math.abs(q[3]))),            // how far it turns, 0..pi
  // the twist about a unit axis (swing-twist decomposition), as a signed angle in (-pi, pi]
  twist: (q, axis) => wrapPi(2 * Math.atan2(q[0] * axis[0] + q[1] * axis[1] + q[2] * axis[2], q[3])),
  toRotVec(q) {        // log map: axis times angle, the short way round
    const w = q[3] < 0 ? -1 : 1, v = [q[0] * w, q[1] * w, q[2] * w], s = len(v);
    if (s < 1e-9) return [0, 0, 0];
    return mul(v, 2 * Math.atan2(s, q[3] * w) / s);
  },
  fromRotVec(r) { const a = len(r); return a < 1e-12 ? [0, 0, 0, 1] : quat.fromAxisAngle(r, a); },
};

// ---------------------------------------------------------------- One-Euro filter (Casiez, Roussel and Vogel, CHI 2012)
// A low-pass whose cutoff rises with the signal's speed: still, the jitter is smoothed away; moving, little lag.
// Per coordinate; cutoffs in Hz; beta in Hz per (unit per second) of the filtered derivative.
export class OneEuroFilter {
  constructor({ minCutoff = 1, beta = 0, dCutoff = 1 } = {}) { this.minCutoff = minCutoff; this.beta = beta; this.dCutoff = dCutoff; this.reset(); }
  reset(x = null, t = null) { this.x = x; this.dx = 0; this.t = t; }
  get cutoff() { return this.minCutoff + this.beta * Math.abs(this.dx); }
  filter(x, t) {
    if (this.x === null || this.t === null) { this.reset(x, t); return x; }
    const dt = t - this.t;
    if (!(dt > 0)) return this.x;                      // an old or repeated timestamp changes nothing
    this.t = t;
    this.dx += alphaFor(this.dCutoff, dt) * ((x - this.x) / dt - this.dx);
    this.x += alphaFor(this.cutoff, dt) * (x - this.x);
    return this.x;
  }
}
// The same for every coordinate of 21 landmarks.
export class LandmarkFilter {
  constructor(params, n = 21) { this.params = { ...params }; this.n = n; this.f = Array.from({ length: n * 3 }, () => new OneEuroFilter(this.params)); }
  reset() { for (const f of this.f) f.reset(); }
  set(lm, t) { lm.forEach((p, i) => { for (let j = 0; j < 3; j++) this.f[i * 3 + j].reset(p[j], t); }); return lm.map(p => [...p]); }
  filter(lm, t) { return lm.map((p, i) => [this.f[i * 3].filter(p[0], t), this.f[i * 3 + 1].filter(p[1], t), this.f[i * 3 + 2].filter(p[2], t)]); }
}

// ---------------------------------------------------------------- critically damped springs
// x'' = -2w x' - w^2 (x - target), solved exactly over dt, so any frame rate is stable and nothing overshoots a target
// that holds still. w (rad/s) sets the speed: the error falls to 1% in about 6.6 / w seconds.
export function springStep(x, v, target, w, dt) {
  const e = x - target, k = Math.exp(-w * dt), c = v + w * e;
  return [target + (e + c * dt) * k, (v - w * c * dt) * k];
}
export class Spring {
  constructor(w = 20, x = 0) { this.w = w; this.x = x; this.v = 0; }
  reset(x) { this.x = x; this.v = 0; }
  step(target, dt) { [this.x, this.v] = springStep(this.x, this.v, target, this.w, dt); return this.x; }
}
export class SpringN {
  constructor(w = 20, x = [0, 0]) { this.w = w; this.x = [...x]; this.v = x.map(() => 0); }
  reset(x) { this.x = [...x]; this.v = x.map(() => 0); }
  step(target, dt) {
    for (let i = 0; i < this.x.length; i++) [this.x[i], this.v[i]] = springStep(this.x[i], this.v[i], target[i], this.w, dt);
    return [...this.x];
  }
}
// An orientation that follows a target the same way: the error as a rotation vector, each component sprung.
export class QuatSpring {
  constructor(w = 20, q = [0, 0, 0, 1]) { this.w = w; this.q = [...q]; this.v = [0, 0, 0]; }
  reset(q) { this.q = [...q]; this.v = [0, 0, 0]; }
  step(target, dt) {
    const e = quat.toRotVec(quat.mul(this.q, quat.conj(target)));      // how far q is from the target, in world axes
    const ne = [0, 0, 0];
    for (let i = 0; i < 3; i++) [ne[i], this.v[i]] = springStep(e[i], this.v[i], 0, this.w, dt);
    this.q = quat.normalize(quat.mul(quat.fromRotVec(ne), target));
    return [...this.q];
  }
}

// ---------------------------------------------------------------- what a hand is, geometrically
// A palm's proportions (wrist to middle knuckle = 1). The size estimate is the mean of four palm distances, each
// divided by its share: rigid bones, so it barely moves as fingers bend, and it uses depth, so it turns with the hand.
const PALM_PAIRS = [[0, 9, 1.0], [5, 17, 0.58], [0, 5, 0.97], [0, 17, 0.86]];
const CHAIN = [0.95, 1.02, 0.95, 0.76];          // each finger's knuckle-to-tip bone length, in palm lengths
const STRAIGHT = 0.985, FIST = 0.66;            // wrist-to-tip over bone length: a straight finger, a closed fist

// each finger's bone length over the palm's: rigid, so a sudden change is the tracker's, not the hand's
export function chainRatios(P) {
  const s = scaleOf(P).scale;
  return FINGERS.map(([m, , , tp]) => { let L = 0; for (let j = m; j < tp; j++) L += dist(P[j], P[j + 1]); return L / s; });
}
export function scaleOf(P) {
  let s = 0, w = 0; const est = [];
  for (const [a, b, r] of PALM_PAIRS) { const d = dist(P[a], P[b]); s += d; w += r; est.push(d / r); }
  const m = s / w, sd = Math.sqrt(est.reduce((u, e) => u + (e - m) ** 2, 0) / est.length);
  return { scale: m, spread: m > 0 ? sd / m : 1 };        // spread: how much the four disagree (a misshapen hand)
}
// How far each finger is bent, 0 straight to 1 a closed fist: from how straight it is, wrist to fingertip over the length
// of its bones (1 when straight). Distances, not angles: summed joint angles are biased upward by tracker noise (a
// noisy straight finger has a bend at every joint), a ratio of distances is not.
export function curls(P) {
  return FINGERS.map(([m, p, d, t]) => {
    const chain = dist(P[0], P[m]) + dist(P[m], P[p]) + dist(P[p], P[d]) + dist(P[d], P[t]);
    return ramp(chain > 0 ? dist(P[0], P[t]) / chain : 1, STRAIGHT, FIST);
  });
}
// the hand's frame: y up the hand (wrist to middle knuckle), z out of the palm, x = y cross z (right-handed). The
// tracker's image is a mirror, so the palm's side depends on which hand it is; `chir` is -1 for a right hand.
export function handFrame(P, label) {
  const y = norm(sub(P[9], P[0])), across = sub(P[5], P[17]);
  const xh = norm(sub(across, mul(y, dot(across, y))));
  const zh = cross(xh, y), z = label === "Left" ? zh : mul(zh, -1);
  return { origin: [...P[0]], x: cross(y, z), y, z };
}
// rotation of the palm against "facing the camera, fingers up", in camera axes (identity there, for either hand)
const Q_REF_INV = quat.conj(quat.fromBasis([1, 0, 0], [0, -1, 0], [0, 0, -1]));
export const palmQuat = F => quat.normalize(quat.mul(quat.fromBasis(F.x, F.y, F.z), Q_REF_INV));
// The wrist's roll: how far the palm has turned about the hand's long axis away from facing the camera (0 facing,
// +-pi its back to the camera), signed so that turning the thumb away from the camera is positive for either hand.
// Undefined when the hand points straight at the camera (valid false).
export function rollOf(F, label) {
  const a = F.y, c = [0, 0, -1], cp = sub(c, mul(a, dot(c, a)));
  if (len(cp) < 0.25) return { roll: 0, valid: false };
  const cn = norm(cp), r = Math.atan2(dot(a, cross(cn, F.z)), dot(cn, F.z));
  return { roll: label === "Left" ? -r : r, valid: true };
}
// the point a hand aims with: its knuckles, not a fingertip, so closing a pinch does not move what it points at
export const aimOf = P => [0.5 * P[5][0] + 0.25 * P[2][0] + 0.25 * P[9][0], 0.5 * P[5][1] + 0.25 * P[2][1] + 0.25 * P[9][1],
                           0.5 * P[5][2] + 0.25 * P[2][2] + 0.25 * P[9][2]];

// ---------------------------------------------------------------- one hand, over time
export const DEFAULT_SIGNAL = Object.freeze({
  aspect: 4 / 3,                        // the camera image's width / height (CameraHands asks for 640 x 480)
  zWeight: 1,                           // MediaPipe's z, in units of x
  filter: { minCutoff: 1.0, beta: 4, dCutoff: 1.0 },      // where the hand is: smooth when still (image widths)
  poseFilter: { minCutoff: 8.0, beta: 1, dCutoff: 2.0 },  // what the hand is doing: quick, for the gestures
  pinch: { closed: 0.16, open: 0.75, zWeight: 0.5 },      // thumb-to-index tip distance in hand scales: closed .. open
  zone: { center: [0.5, 0.36], radius: 0.3, depth: [-0.8, 0.7], enter: 0.92, exit: 1.0, enterDwell: 0.12, suspendAfter: 0.5 },
  presence: { minScore: 0.5, coast: 0.25, lose: 0.6, rampIn: 0.1 },
  jump: { hand: 0.25, perSecond: 4, scale: 0.25, finger: 0.35, curlRate: 12, accept: 3 },  // a glitch: the median landmark off its prediction by more
                                                               // than hand + perSecond*dt hand scales, or the size by 25%
  restScale: null,                      // the hand's size at rest (calibration); null learns it as it goes
  restAdapt: 4,                         // seconds: how slowly a learned rest size follows posture
  velocityCutoff: 8, accelCutoff: 4, rateCutoff: 6,
  mirrorZone: false,                    // the support hand's zone mirrored about the image's centre line
});

const merge = (base, over) => {
  const out = { ...base };
  for (const [k, v] of Object.entries(over || {})) out[k] = v && typeof v === "object" && !Array.isArray(v) && base[k] && typeof base[k] === "object" ? { ...base[k], ...v } : v;
  return out;
};
export const signalConfig = over => merge(DEFAULT_SIGNAL, over);

// One hand's signal. update(observation, t) once per tracker frame; the observation is { lm, score, label } or null
// for a frame the hand was not seen in. Returns the hand state; `present` stays true through a short dropout
// (coasting on its last velocity), and a hand back after one picks up without a jump.
export class HandSignal {
  constructor(config = {}, label = "Right") {
    this.c = signalConfig(config); this.label = label;
    this.pos = new LandmarkFilter(this.c.filter); this.pose = new LandmarkFilter(this.c.poseFilter);
    this.reset();
  }
  reset() {
    this.pos.reset(); this.pose.reset();
    this.state = null; this.lastSeen = null; this.firstSeen = null; this.t = null; this.jumps = 0;
    this.rest = this.c.restScale; this.roll = 0; this.rollPrev = null; this.kin = null;
    this.zone = { inside: false, since: null, outSince: null, suspended: false };
  }
  setZone(z) { this.c.zone = { ...this.c.zone, ...z }; }
  setRestScale(s) { this.rest = s; this.c.restScale = s; }
  restart(raw, t, keepZone) {                         // the filters start where the hand is now: no catching up
    this.pos.set(raw, t); this.pose.set(raw, t); this.kin = null; this.rollPrev = null; this.jumps = 0;
    if (!keepZone) { this.firstSeen = t; this.zone = { inside: false, since: null, outSince: null, suspended: false }; }
  }

  update(obs, t) {
    if (this.t !== null && !(t > this.t)) return this.state;           // an old or repeated frame: ignore it
    this.t = t;
    if (!obs || !obs.lm || obs.lm.length < 21 || (obs.score ?? 1) < this.c.presence.minScore) return this.missing(t);
    const A = this.c.aspect, zw = this.c.zWeight;
    const raw = obs.lm.map(p => [p[0], p[1] / A, (p[2] || 0) * zw]);
    const gap = this.lastSeen === null ? Infinity : t - this.lastSeen;
    const prev = gap <= this.c.presence.lose ? this.state : null;       // the same hand, here a moment ago
    let reacquired = false;
    if (!prev) { reacquired = this.lastSeen !== null; this.restart(raw, t, false); }
    else {
      // A glitch: the hand somewhere it cannot have got to, or a different size, in one frame. Tested on the median
      // landmark against where the last state was heading, so fingers moving fast are not a jump.
      const dt = Math.min(0.25, t - prev.t), mv = [prev.vel[0] * dt, prev.vel[1] * dt, 0];
      const off = raw.map((p, i) => dist2(p, add(prev.pose[i], mv))).sort((a, b) => a - b)[10];
      const sj = Math.abs(Math.log(scaleOf(raw).scale / prev.scale));
      // ... or a finger whose bones changed length by a third in a frame (the tracker collapsing a fingertip)
      // ... or a finger going from straight to curled faster than a finger can (curl units per second, in seconds)
      const ratios = chainRatios(raw), rc = curls(raw);
      const bent = (prev.chain ? ratios.some((v, i) => Math.abs(Math.log(v / prev.chain[i])) > this.c.jump.finger) : false)
                || (prev.rawCurl ? rc.some((v, i) => Math.abs(v - prev.rawCurl[i]) > 0.15 + this.c.jump.curlRate * dt) : false);
      const far = off > (this.c.jump.hand + this.c.jump.perSecond * dt) * prev.scale || sj > this.c.jump.scale || bent;
      if (far && gap <= this.c.presence.coast) {
        if (++this.jumps < this.c.jump.accept) {                        // keep the last good state, trusted less
          return (this.state = { ...prev, t, fresh: false, jump: true, confidence: prev.confidence * 0.5, events: ["jump"] });
        }
        this.restart(raw, t, true); reacquired = true;                  // it stayed there: it really moved
      } else if (far) { this.restart(raw, t, true); reacquired = true; }  // back after a dropout, somewhere else
      else { this.jumps = 0; if (!prev.present) reacquired = true; }
    }
    this.lastSeen = t;
    const lm = this.pos.filter(raw, t), pose = this.pose.filter(raw, t);
    return (this.state = this.describe({ raw, lm, pose, t, score: obs.score ?? 1, label: obs.label || this.label, reacquired }));
  }

  // A frame without this hand: present for a moment (coasting on its velocity, trusted less and less), then not.
  missing(t) {
    const s = this.state;
    if (!s) return null;
    if (!s.present) return (this.state = { ...s, t, missingFor: t - (this.lastSeen ?? t) });
    const away = t - this.lastSeen;
    if (away > this.c.presence.coast)
      return (this.state = { ...s, t, present: false, fresh: false, coasting: false, missingFor: away, confidence: 0, inZone: false, events: ["lost"] });
    const dt = t - s.t, d = [s.vel[0] * dt, s.vel[1] * dt, 0], shift = p => add(p, d);
    return (this.state = { ...s, t, fresh: false, coasting: true, missingFor: away, jump: false, events: ["coasting"],
      lm: s.lm.map(shift), pose: s.pose.map(shift), palm: shift(s.palm), palmPose: shift(s.palmPose), aim: shift(s.aim),
      pinchPoint: shift(s.pinchPoint), confidence: s.confidence * Math.exp(-dt / 0.1) });
  }

  describe({ raw, lm, pose, t, score, label, reacquired }) {
    const c = this.c;
    const { scale, spread } = scaleOf(pose), { scale: posScale } = scaleOf(lm);
    const F = handFrame(pose, label), q = palmQuat(F), facing = -F.z[2];
    // roll, unwrapped so a turn past +-pi carries on rather than flipping
    const r = rollOf(F, label);
    let roll = this.roll;
    if (r.valid) { roll = this.rollPrev === null ? r.roll : this.roll + wrapPi(r.roll - this.rollPrev); this.rollPrev = r.roll; }
    this.roll = roll;
    // the scale-normalised hand frame: every landmark in the hand's own axes, in hand scales
    const local = pose.map(p => { const d = sub(p, F.origin); return [dot(d, F.x) / scale, dot(d, F.y) / scale, dot(d, F.z) / scale]; });
    const pw = c.pinch.zWeight, d3 = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], (a[2] - b[2]) * pw);
    const pinchDist = d3(pose[4], pose[8]) / scale, rawPinchDist = d3(raw[4], raw[8]) / scaleOf(raw).scale;
    const pinch = ramp(pinchDist, c.pinch.open, c.pinch.closed), rawPinch = ramp(rawPinchDist, c.pinch.open, c.pinch.closed);
    const curl = curls(pose), maxCurl = Math.max(...curl), minCurl = Math.min(...curl);
    const thumbOut = ramp(dist(pose[4], pose[5]) / scale, 0.35, 0.7);
    // where it is: the smooth landmarks (lm) for where it points and holds, the quick ones (pose) for how it moves
    const palm = mean(lm, PALM), palmPose = mean(pose, PALM), aim = aimOf(lm), aimRaw = aimOf(raw);
    const pinchPoint = lerp3(lm[4], lm[8], 0.5);
    // velocity and acceleration of the palm, and the rate the hand's size changes (positive: coming nearer)
    const k = this.kin, dt = k ? Math.max(1e-3, t - k.t) : 0;
    let vel = [0, 0], acc = [0, 0], sizeRate = 0, rollRate = 0;
    if (k) {
      const av = alphaFor(c.velocityCutoff, dt), aa = alphaFor(c.accelCutoff, dt), ar = alphaFor(c.rateCutoff, dt);
      const vr = [(palmPose[0] - k.p[0]) / dt, (palmPose[1] - k.p[1]) / dt];
      vel = [k.v[0] + av * (vr[0] - k.v[0]), k.v[1] + av * (vr[1] - k.v[1])];
      acc = [k.a[0] + aa * ((vel[0] - k.v[0]) / dt - k.a[0]), k.a[1] + aa * ((vel[1] - k.v[1]) / dt - k.a[1])];
      sizeRate = k.s + ar * (Math.log(scale / k.scale) / dt - k.s);
      rollRate = k.r + ar * ((roll - k.roll) / dt - k.r);
    }
    this.kin = { t, p: palmPose, v: vel, a: acc, scale, s: sizeRate, roll, r: rollRate };
    const speed = Math.hypot(vel[0], vel[1]), speedHS = speed / scale;
    // depth from size: 0 at the rest size, negative nearer the camera (in log units: -0.1 is about 10% nearer)
    if (this.rest == null) this.rest = posScale;
    else if (!c.restScale && speedHS < 1) this.rest *= Math.exp(Math.log(posScale / this.rest) * Math.min(1, dt / c.restAdapt));
    const depth = Math.log(this.rest / posScale);
    // how sure: the tracker's score, a plausible hand shape, inside the image, and newly seen hands trusted a little less
    const chainOk = FINGERS.map(([m, , , tp], f) => {
      let L = 0; for (let j = m; j < tp; j++) L += dist(pose[j], pose[j + 1]);
      return 1 - ramp(Math.abs(Math.log(L / (CHAIN[f] * scale))), 0.35, 0.8);
    });
    const plausibility = Math.min(1 - ramp(spread, 0.15, 0.4), ...chainOk);
    const outside = raw.filter(p => p[0] < 0.01 || p[0] > 0.99 || p[1] < 0.01 / c.aspect || p[1] > 0.99 / c.aspect).length / raw.length;
    const presentFor = t - this.firstSeen;
    const confidence = clamp(ramp(score, c.presence.minScore, 0.85)) * plausibility * (1 - outside)
                     * (0.5 + 0.5 * ramp(presentFor, 0, c.presence.rampIn));
    // the zone: near the resting place, at a sensible depth; out of it for a while, the hand is suspended
    const z = c.zone, zc = c.mirrorZone ? [1 - z.center[0], z.center[1]] : z.center;
    const zoneDist = Math.hypot(palm[0] - zc[0], palm[1] - zc[1]) / z.radius, depthOk = depth >= z.depth[0] && depth <= z.depth[1];
    const Z = this.zone, wantIn = Z.inside ? zoneDist <= z.exit && depthOk : zoneDist <= z.enter && depthOk;
    if (wantIn) {
      Z.outSince = null; if (Z.since === null) Z.since = t;
      if (!Z.inside && t - Z.since >= z.enterDwell - 1e-9) { Z.inside = true; Z.suspended = false; }
    } else {
      Z.since = null; if (Z.inside || Z.outSince === null) { if (Z.outSince === null) Z.outSince = t; Z.inside = false; }
      if (t - Z.outSince >= z.suspendAfter - 1e-9) Z.suspended = true;
    }
    return {
      t, label, present: true, fresh: true, coasting: false, missingFor: 0, presentFor, reacquired, jump: false,
      events: reacquired ? ["reacquired"] : [],
      score, confidence, plausibility, occlusion: outside, chain: chainRatios(raw), rawCurl: curls(raw),
      raw, lm, pose, local, frame: F, quat: q, normal: F.z, facing, roll, rollValid: r.valid, rollRate,
      scale, restScale: this.rest, depth, sizeRate,
      palm, palmPose, aim, aimRaw, pinchPoint,
      vel, acc, speed, speedHS, accel: Math.hypot(acc[0], acc[1]),
      pinchDist, pinch, rawPinchDist, rawPinch, curl, maxCurl, minCurl, thumbOut,
      openness: 1 - curl.reduce((a, b) => a + b, 0) / 4,
      inZone: Z.inside, zoneDist, suspended: Z.suspended,
    };
  }
}

// Which hand is which, frame to frame, reusing the hand engine's own matcher (CameraHands.identify: by where each
// hand was heading and what it was doing; the tracker's left/right label only breaks ties), so Third Eye and the
// camera hands always agree on who is who. `identify` is passed in, so this module needs nothing but itself. The
// dominant hand's zone is the calibrated one; the other hand's is its mirror image about the image's centre line.
export class HandRoles {
  constructor(identify, config = {}, dominant = "Right") {
    this.identify = identify; this.idState = { tracks: {} }; this.dominant = dominant === "Left" ? "Left" : "Right";
    this.hands = { Right: new HandSignal({}, "Right"), Left: new HandSignal({}, "Left") };
    this.setConfig(config);
  }
  dt(t) { return this.lastT == null ? 1 / 30 : Math.max(0, Math.min(0.25, t - this.lastT)); }
  setConfig(config, dominant = this.dominant) {
    this.dominant = dominant === "Left" ? "Left" : "Right";
    for (const k of ["Right", "Left"]) {
      const h = this.hands[k]; h.c = signalConfig({ ...config, mirrorZone: k !== this.dominant });
      h.pos = new LandmarkFilter(h.c.filter); h.pose = new LandmarkFilter(h.c.poseFilter); h.reset();
    }
  }
  reset() { this.idState = { tracks: {} }; this.votes = { Right: 1, Left: 1 }; for (const h of Object.values(this.hands)) h.reset(); }
  update(frame) {
    const t = frame.t, minScore = this.hands.Right.c.presence.minScore;
    const seen = (frame.hands || []).filter(h => h && h.lm && h.lm.length >= 21 && (h.score ?? 1) >= minScore);
    const named = this.identify ? this.identify.call(this.idState, seen, t) : seen;
    // Continuity keeps a hand's name, so a wrong first label would stick. Each name keeps a vote: how often the
    // tracker's own label agrees (time-weighted, about half a second). A lone hand the tracker keeps calling the other
    // hand is renamed, its state carried over, so the dominant hand is the dominant hand.
    this.votes ??= { Right: 1, Left: 1 };
    for (const h of named) {
      const src = seen.find(x => x.lm === h.lm), a = 1 - Math.exp(-(this.dt(t)) / 0.5);
      if (src) this.votes[h.label] += a * ((src.label === h.label ? 1 : 0) - this.votes[h.label]);
    }
    if (named.length === 1) {
      const k = named[0].label, o = k === "Right" ? "Left" : "Right";
      if (this.votes[k] < 0.2 && !(this.hands[o].state && this.hands[o].state.present)) {
        const tr = this.idState.tracks; if (tr[k]) { tr[o] = tr[k]; delete tr[k]; }
        const hk = this.hands[k], ho = this.hands[o];
        [hk.state, ho.state] = [ho.state, hk.state]; [hk.pos, ho.pos] = [ho.pos, hk.pos]; [hk.pose, ho.pose] = [ho.pose, hk.pose];
        for (const f of ["lastSeen", "firstSeen", "t", "jumps", "rest", "roll", "rollPrev", "kin", "zone"]) [hk[f], ho[f]] = [ho[f], hk[f]];
        if (ho.state) ho.state = { ...ho.state, label: o };
        this.votes[o] = 1; this.votes[k] = 1; named[0] = { ...named[0], label: o };
      }
    }
    this.lastT = t;
    const out = {};
    for (const k of ["Right", "Left"]) { const o = named.find(h => h.label === k); out[k] = this.hands[k].update(o ? { ...o, label: k } : null, t); }
    return out;
  }
}
