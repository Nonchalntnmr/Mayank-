// Third Eye, layer 4: targeting, in screen pixels.
// - Magnetic selection: each target pulls the cursor in from further than its own radius; how much further scales
//   with how sure the tracking is (a doubtful cursor gets little help, so noise never snaps it onto something), and
//   a lock, once taken, holds until the cursor is clearly away (a larger release radius, held for a moment). Taking a
//   neighbour over needs it to be clearly nearer for a moment too.
// - Prediction: a constant-velocity Kalman filter per axis, extrapolated at most 100 ms ahead (clamped, and the lead
//   itself capped in pixels), so the target a reach is heading for can light up before the hand arrives.
// - Smooth correction: what is shown follows the prediction through a critically damped spring, so when a prediction
//   turns out wrong (a reach that stops, or reverses) the shown point slides back; it never jumps. A run of wrong
//   predictions shortens the horizon; good ones lengthen it again, never past the cap.
// Pure: no DOM. Copyright The ALTER authors. Apache-2.0.
import { springStep } from "./signal.js";

export const MAX_HORIZON = 0.1;          // seconds: the hard cap on any prediction

// One axis, state [x, v], white-acceleration process noise q (units^2/s^3), measurement noise r (units^2).
export class KalmanCV {
  constructor({ q = 4e5, r = 9 } = {}) { this.q = q; this.r = r; this.reset(); }
  reset(x = null) { this.x = x; this.v = 0; this.P = [[x === null ? 1e6 : this.r, 0], [0, 1e6]]; }
  predict(dt) {
    if (this.x === null || !(dt > 0)) return;
    const [[a, b], [c, d]] = this.P, q = this.q;
    this.x += this.v * dt;
    // F P F' + Q, with F = [[1, dt], [0, 1]] and Q the white-acceleration discretisation
    this.P = [[a + dt * (b + c) + dt * dt * d + q * dt ** 3 / 3, b + dt * d + q * dt * dt / 2],
              [c + dt * d + q * dt * dt / 2, d + q * dt]];
  }
  update(z) {
    if (this.x === null) { this.reset(z); return; }
    const [[a, b], [c, d]] = this.P, s = a + this.r, k0 = a / s, k1 = c / s, y = z - this.x;
    this.x += k0 * y; this.v += k1 * y;
    this.P = [[(1 - k0) * a, (1 - k0) * b], [c - k1 * a, d - k1 * b]];
  }
  step(z, dt) { this.predict(dt); this.update(z); return this.x; }
  ahead(h) { return this.x + this.v * Math.max(0, Math.min(MAX_HORIZON, h)); }
}
export class KalmanCV2 {
  constructor(opt) { this.ax = [new KalmanCV(opt), new KalmanCV(opt)]; }
  reset(p = null) { this.ax.forEach((k, i) => k.reset(p ? p[i] : null)); }
  step(p, dt) { return this.ax.map((k, i) => k.step(p[i], dt)); }
  get x() { return this.ax.map(k => k.x); }
  get v() { return this.ax.map(k => k.v); }
  ahead(h) { return this.ax.map(k => k.ahead(h)); }
}

export const DEFAULT_TARGETING = Object.freeze({
  magnet: 1.0,          // extra capture radius at full confidence, as a multiple of the target's radius
  minMagnet: 0.15,      // ... and at no confidence
  release: 1.35,        // the lock lets go beyond this multiple of its capture radius ...
  releaseDwell: 0.08,   // ... held this long (s)
  switchRatio: 0.7,     // a neighbour takes over when it is this much nearer (as a fraction of the locked distance) ...
  switchDwell: 0.06,    // ... for this long
  horizon: MAX_HORIZON, maxLead: 50, spring: 30, q: 6e4, r: 30, restSpeed: 150,
});

export class MagneticSelector {
  constructor(config = {}) { this.c = { ...DEFAULT_TARGETING, ...config }; this.reset(); }
  reset() { this.locked = null; this.outSince = null; this.cand = null; this.candSince = null; }
  radiusOf(target, confidence) { const c = this.c; return target.r * (1 + c.minMagnet + (c.magnet - c.minMagnet) * Math.max(0, Math.min(1, confidence))); }
  update(cursor, confidence, targets, t) {
    const events = [];
    if (!cursor) { return { locked: this.locked, candidate: null, events }; }
    let best = null, bd = Infinity;
    for (const g of targets) { const d = Math.hypot(cursor[0] - g.x, cursor[1] - g.y) / this.radiusOf(g, confidence); if (d < bd) { bd = d; best = g; } }
    let cur = this.locked !== null ? targets.find(g => g.id === this.locked) : null;
    if (this.locked !== null && !cur) { events.push({ type: "unlock", id: this.locked, t }); this.locked = null; cur = null; }   // it is gone
    if (cur) {
      const d = Math.hypot(cursor[0] - cur.x, cursor[1] - cur.y) / this.radiusOf(cur, confidence);
      if (d > this.c.release) { this.outSince ??= t; if (t - this.outSince >= this.c.releaseDwell - 1e-9) { events.push({ type: "unlock", id: cur.id, t }); this.locked = null; this.outSince = null; } }
      else this.outSince = null;
      if (this.locked !== null && best && best.id !== cur.id && bd <= 1 && bd < this.c.switchRatio * d) {
        if (this.cand !== best.id) { this.cand = best.id; this.candSince = t; }
        if (t - this.candSince >= this.c.switchDwell - 1e-9) { events.push({ type: "lock", id: best.id, from: cur.id, t }); this.locked = best.id; this.cand = null; }
      } else this.cand = null;
    }
    if (this.locked === null && best && bd <= 1) { this.locked = best.id; this.outSince = null; events.push({ type: "lock", id: best.id, t }); }
    return { locked: this.locked, candidate: best && bd <= 1 ? best.id : null, events };
  }
}

// Predictive highlighting: where the cursor will be in up to 100 ms, shown without jumps, and the target there.
export class PredictiveHighlighter {
  constructor(config = {}) { this.c = { ...DEFAULT_TARGETING, ...config }; this.c.horizon = Math.min(MAX_HORIZON, this.c.horizon); this.k = new KalmanCV2({ q: this.c.q, r: this.c.r }); this.reset(); }
  reset() { this.k.reset(); this.t = null; this.shown = null; this.sv = [0, 0]; this.h = this.c.horizon; this.pending = []; this.err = 0; }
  update(cursor, t, targets = [], confidence = 1) {
    if (!cursor) { this.t = t; return { predicted: this.shown, shown: this.shown, highlight: null, horizon: this.h }; }
    const dt = this.t === null ? 0 : t - this.t; this.t = t;
    this.k.step(cursor, dt);
    // how good were the predictions that have come due? (a prediction made for this moment, against where it is)
    while (this.pending.length && this.pending[0].due <= t) {
      const p = this.pending.shift(), e = Math.hypot(p.at[0] - cursor[0], p.at[1] - cursor[1]);
      this.err = 0.8 * this.err + 0.2 * e;
      this.h = this.err > 25 ? Math.max(0.02, this.h * 0.8) : Math.min(this.c.horizon, this.h + 0.1 * Math.max(dt, 1 / 60));
    }
    const h = Math.min(MAX_HORIZON, this.h) * Math.max(0, Math.min(1, confidence));
    // lead only for real motion: at rest the velocity estimate is noise, and leading by it would add jitter
    const sp = Math.hypot(...this.k.v), real = Math.max(0, Math.min(1, (sp - this.c.restSpeed) / this.c.restSpeed));   // 0 below restSpeed px/s
    let lead = this.k.ahead(h).map((v, i) => (v - this.k.x[i]) * real);
    const L = Math.hypot(...lead); if (L > this.c.maxLead) lead = lead.map(v => v * this.c.maxLead / L);
    const predicted = [this.k.x[0] + lead[0], this.k.x[1] + lead[1]];
    this.pending.push({ due: t + h, at: predicted }); if (this.pending.length > 64) this.pending.shift();
    if (!this.shown || dt <= 0 || dt > 0.25) { this.shown = [...predicted]; this.sv = [0, 0]; }
    else for (let i = 0; i < 2; i++) [this.shown[i], this.sv[i]] = springStep(this.shown[i], this.sv[i], predicted[i], this.c.spring, dt);
    let highlight = null, bd = Infinity;
    for (const g of targets) { const d = Math.hypot(this.shown[0] - g.x, this.shown[1] - g.y) / g.r; if (d < 1.5 && d < bd) { bd = d; highlight = g.id; } }
    return { predicted, shown: [...this.shown], filtered: this.k.x, velocity: this.k.v, highlight, horizon: h };
  }
}
