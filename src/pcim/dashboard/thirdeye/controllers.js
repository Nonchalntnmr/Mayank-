// Third Eye, layer 5: controllers. Three interchangeable ways to turn the hand, its gestures and the intent posterior
// into what happens to a manipulated object (a position on screen, a scale, a rotation, a time). Same inputs, same
// outputs, so the lab can run all three on the very same frames.
//
//   A  precision-first  acts only once the intent filter has COMMITTED to a compatible intent; maps the smooth cursor
//                       directly, through a deadband (a still hand moves nothing), and snaps on release.
//   B  physics-first    acts as soon as a gesture is on and the hand is not judged idle; the object follows through a
//                       critically damped spring, and keeps a flick's momentum on release (friction, no bounce).
//   C  predictive       acts on the gesture evidence extrapolated by a constant-velocity Kalman filter (at most
//                       100 ms ahead: the known pipeline latency plus half a frame), committing outright when the
//                       intent is sure and only PREVIEWING (reversibly) when it is not; the object follows the cursor's
//                       Kalman prediction, corrected through a spring when the prediction was wrong.
//
// Every action has an "activate" (commit) and a "deactivate" event; previews are "preview" and then "promote" or
// "retract". The reset gesture only ever ARMS a reset (reversible); the reset is "executed" only when the intent
// filter commits to execute, which itself needs an explicit confirm.
// Pure: no DOM. Copyright The ALTER authors. Apache-2.0.
import { GESTURES, Hysteresis, DEFAULT_GESTURES } from "./gestures.js";
import { SpringN, springStep } from "./signal.js";
import { KalmanCV, KalmanCV2, MagneticSelector, PredictiveHighlighter, MAX_HORIZON } from "./targeting.js";

export const ACTIONS = GESTURES;   // one action per gesture: summon, capture, freeze, spread, compress, scrub, portal, reset
// which intents an action belongs to
export const COMPATIBLE = { summon: ["explore", "select", "manipulate", "navigate"], capture: ["select", "manipulate"], freeze: ["manipulate", "select"],
  spread: ["manipulate", "navigate"], compress: ["manipulate", "navigate"], scrub: ["navigate"], portal: ["navigate"], reset: ["execute"] };
export const DEFAULT_CONTROLLER = Object.freeze({
  idleGate: 0.5,          // B and C: no action while P(idle) is at least this
  deadband: 6,            // A: pixels a held object ignores
  snap: 10,               // A: a released object lands on this grid (px); scale on quarter-octaves
  spring: 40,             // B: the follow spring (rad/s): about 2 / 40 s = 50 ms behind a steady move
  friction: 8,            // B: a flick's momentum decays at this rate (1/s) ...
  flick: 600,             // ... and only a release faster than this (px/s) keeps any
  latency: 0,             // C: the known delay from capture to here (s), compensated up to MAX_HORIZON
  correct: 40,            // C: how quickly a wrong prediction is corrected (rad/s)
  previewTimeout: 0.3,    // C: a preview not promoted by then is retracted
  armWindow: 1.5,         // a reset armed this recently executes on the intent's execute commit
  scrubGain: 1,           // time units per radian of roll
});

class Base {
  constructor(name, config = {}) { this.name = name; this.c = { ...DEFAULT_CONTROLLER, ...config }; this.sel = new MagneticSelector(config.targeting); this.reset(); }
  reset() {
    this.active = Object.fromEntries(ACTIONS.map(a => [a, false])); this.preview = {}; this.t = null;
    this.obj = { id: null, pos: [640, 400], scale: 1, roll: 0, time: 0 }; this.grab = null; this.armedAt = null; this.cursor = null;
    this.sel.reset(); this.vel = [0, 0];
  }
  // the cursor this controller shows (px), from the frame
  cursorOf(f) { return f.cursor; }
  wants(a, f) { return false; }
  step(f) {
    const dt = this.t === null ? 1 / 30 : Math.max(1e-4, f.t - this.t); this.t = f.t;
    const events = [], cur = this.cursor = this.cursorOf(f, dt);
    const lock = this.sel.update(cur, f.confidence, f.targets || [], f.t);
    for (const a of ACTIONS) {
      const want = this.wants(a, f, dt);           // "commit", "preview" or false
      const was = this.active[a] ? "commit" : this.preview[a] ? "preview" : false;
      if (want === "commit" && was !== "commit") {
        events.push({ type: was === "preview" ? "promote" : "activate", action: a, t: f.t, target: lock.locked });
        this.active[a] = true; delete this.preview[a]; this.begin(a, f, lock);
      } else if (want === "preview" && !was) { events.push({ type: "preview", action: a, t: f.t }); this.preview[a] = f.t; }
      else if (!want && was === "commit") { events.push({ type: "deactivate", action: a, t: f.t }); this.active[a] = false; this.end(a, f); }
      else if (!want && was === "preview") { events.push({ type: "retract", action: a, t: f.t }); delete this.preview[a]; }
      else if (want === "preview" && was === "preview" && f.t - this.preview[a] > this.c.previewTimeout) { events.push({ type: "retract", action: a, t: f.t }); delete this.preview[a]; this.preview["_" + a] = f.t; }
    }
    // a reset is armed by its gesture and executed only by a committed execute intent (which needs a confirm)
    if (this.active.reset) this.armedAt = f.t;
    if (f.intent && f.intent.events.some(e => e.type === "commit" && e.to === "execute") && this.armedAt !== null && f.t - this.armedAt <= this.c.armWindow) {
      events.push({ type: "execute", action: "reset", t: f.t }); this.armedAt = null;
    }
    this.move(f, dt, events);
    return { t: f.t, name: this.name, cursor: cur ? [...cur] : null, object: { ...this.obj, pos: [...this.obj.pos] }, active: { ...this.active },
             previews: Object.keys(this.preview).filter(k => !k.startsWith("_")), events, lock: lock.locked, tracking: !!(f.hand && f.hand.fresh) };
  }
  begin(a, f, lock) {
    if (a === "capture" && this.cursor) {
      const g = lock.locked !== null ? (f.targets || []).find(x => x.id === lock.locked) : null;
      if (g) this.obj = { ...this.obj, id: g.id, pos: [g.x, g.y] };
      else this.obj = { ...this.obj, id: null, pos: [...this.cursor] };
      this.grab = { at: [...this.cursor], from: [...this.obj.pos] };
    }
    if ((a === "spread" || a === "compress") && !this.zoom) this.zoom = { from: this.obj.scale };
    if (a === "scrub") this.scrub = { from: this.obj.time };
  }
  end(a) {
    if (a === "capture") { this.release(); this.grab = null; }
    if ((a === "spread" || a === "compress") && !this.active.spread && !this.active.compress) { this.zoom = null; this.obj.scale = this.snapScale(this.obj.scale); }
    if (a === "scrub") this.scrub = null;
  }
  release() {}
  snapScale(s) { return s; }
  // where the held object wants to be: where it was grabbed, plus how far the cursor has moved since
  goal() { return this.grab && this.cursor ? [this.grab.from[0] + this.cursor[0] - this.grab.at[0], this.grab.from[1] + this.cursor[1] - this.grab.at[1]] : null; }
  move(f) {
    const d = f.gestures && f.gestures.detail;
    if (this.zoom && d && d.two) this.obj.scale = this.zoom.from * d.two.ratio;
    if (this.scrub && d && d.scrub) this.obj.time = this.scrub.from + d.scrub.angle * this.c.scrubGain;
  }
}
const compat = (a, intent) => intent && COMPATIBLE[a].includes(intent.committed);
const notIdle = (f, g) => !f.intent || f.intent.posterior.idle < g;

// A: precision first. Commit only with a committed compatible intent; a deadband and snapping.
export class PrecisionController extends Base {
  constructor(c) { super("A", c); }
  cursorOf(f) {                         // the smooth cursor, through a deadband that follows once pushed (continuous)
    if (!f.cursor) return this.cursor;
    if (!this.cursor) return [...f.cursor];
    const e = this.c.deadband, d = Math.hypot(f.cursor[0] - this.cursor[0], f.cursor[1] - this.cursor[1]);
    return d <= e ? [...this.cursor] : [f.cursor[0] - (f.cursor[0] - this.cursor[0]) * e / d, f.cursor[1] - (f.cursor[1] - this.cursor[1]) * e / d];
  }
  wants(a, f) {
    if (a === "reset") return f.gestures.active.reset && f.intent && (f.intent.best === "execute" || f.intent.committed === "execute") ? "commit" : false;
    return f.gestures.active[a] && compat(a, f.intent) ? "commit" : (this.active[a] && f.gestures.active[a] ? "commit" : false);
  }
  move(f, dt) {
    super.move(f, dt);
    if (this.active.freeze) return;
    const g = this.goal(); if (g) this.obj.pos = g;
  }
  release() { const s = this.c.snap; this.obj.pos = this.obj.pos.map(v => Math.round(v / s) * s); }
  snapScale(x) { return Math.pow(2, Math.round(Math.log2(x) * 4) / 4); }
}

// B: physics first. Commit on the gesture when the hand is not idle; springs and momentum.
export class PhysicsController extends Base {
  constructor(c) { super("B", c); this.cs = new SpringN(this.c.spring, [640, 400]); this.os = new SpringN(this.c.spring, [640, 400]); this.coast = null; }
  reset() { super.reset(); if (this.cs) { this.cs.reset([640, 400]); this.os.reset([640, 400]); } this.coast = null; this.cInit = false; }
  cursorOf(f, dt) {
    if (!f.cursor) return this.cursor;
    if (!this.cInit) { this.cs.reset(f.cursor); this.cInit = true; return [...f.cursor]; }
    return this.cs.step(f.cursor, dt);
  }
  wants(a, f) { return f.gestures.active[a] && notIdle(f, this.c.idleGate) ? "commit" : (this.active[a] && f.gestures.active[a] ? "commit" : false); }
  begin(a, f, lock) { super.begin(a, f, lock); if (a === "capture") { this.os.reset(this.obj.pos); this.coast = null; } }
  release() {
    const v = this.os.v, sp = Math.hypot(v[0], v[1]);
    this.coast = sp > this.c.flick ? [...v] : null;      // a flick keeps its momentum; a placed object stays placed
  }
  move(f, dt) {
    super.move(f, dt);
    if (this.active.freeze) return;
    const g = this.goal();
    if (g) this.obj.pos = this.os.step(g, dt);
    else if (this.coast) {
      const k = Math.exp(-this.c.friction * dt);
      this.obj.pos = [this.obj.pos[0] + this.coast[0] * (1 - k) / this.c.friction, this.obj.pos[1] + this.coast[1] * (1 - k) / this.c.friction];
      this.coast = this.coast.map(v => v * k); if (Math.hypot(...this.coast) < 5) this.coast = null;
    }
  }
}

// C: predictive. Gesture evidence and the cursor, each extrapolated by a Kalman filter; previews when unsure.
export class PredictiveController extends Base {
  constructor(c) {
    super("C", c);
    this.hl = new PredictiveHighlighter({ ...(c && c.targeting), spring: this.c.correct });
  }
  reset() {
    super.reset();
    if (this.hl) this.hl.reset();
    this.ek = Object.fromEntries(ACTIONS.map(a => [a, new KalmanCV({ q: 400, r: 0.004 })]));
    this.ph = Object.fromEntries(ACTIONS.map(a => [a, new Hysteresis(DEFAULT_GESTURES[a])]));
    this.lastH = 0;
  }
  horizon(dt) { return Math.min(MAX_HORIZON, this.c.latency + 0.5 * dt); }
  cursorOf(f, dt) {
    const src = f.cursorQuick || f.cursor;
    if (!src) return this.cursor;
    const r = this.hl.update(src, f.t, f.targets || [], f.confidence);
    this.highlight = r.highlight; return r.shown;
  }
  wants(a, f, dt) {
    const e = f.gestures.evidence[a] ?? 0, k = this.ek[a], h = this.horizon(dt);
    k.step(e, dt); this.lastH = h;
    const ahead = Math.max(0, Math.min(1, k.ahead(h))), on = DEFAULT_GESTURES[a].on;
    const predicted = this.ph[a].update(e >= 0.6 * on ? Math.max(e, ahead) : e, f.t), pActive = this.ph[a].active;
    void predicted;
    if (!notIdle(f, this.c.idleGate)) return this.active[a] && f.gestures.active[a] ? "commit" : false;
    if (a === "reset") return (f.gestures.active.reset || pActive) && f.intent && f.intent.best === "execute" ? "commit" : false;
    if (f.gestures.active[a]) return "commit";
    if (pActive) {
      const sure = f.intent && f.intent.maxP >= 0.6 && f.intent.best !== "idle";
      if (this.active[a]) return "commit";
      if (this.preview["_" + a] && f.t - this.preview["_" + a] < 0.5) return false;   // just retracted: not again at once
      return sure ? "commit" : "preview";
    }
    return false;
  }
  move(f, dt) {
    super.move(f, dt);
    if (this.active.freeze) return;
    const g = this.goal(); if (g) this.obj.pos = g;
  }
}

export const CONTROLLERS = { A: PrecisionController, B: PhysicsController, C: PredictiveController };
export const makeController = (name, config) => new (CONTROLLERS[name] || PredictiveController)(config);
export { springStep, KalmanCV2 };
