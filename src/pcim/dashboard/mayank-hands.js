// MAYANK with your real hands, from the computer's camera. Hand tracking runs in this browser
// (Google's MediaPipe HandLandmarker, WebAssembly); the video never leaves the machine and is never
// recorded. The tracker itself (~17 MB) is fetched once from jsdelivr and Google, only when you turn
// camera hands on. MediaPipe's 21 landmarks per hand are the same layout as MAYANK's hand model, so
// the gestures are the ones the tour shows, now driven by your hands.
//
// Motion is direct: close a hand and the field is in it. Move it to turn the field, push or pull to zoom,
// let go and it keeps spinning; with both hands closed, apart or together zooms, turning them like a wheel
// turns it, and moving both pans. Every landmark goes through a One-Euro filter first (Casiez et al., 2012):
// still when the hand is still, with almost no lag when it moves fast.

const MP = "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14";
const MODEL = "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task";
const TIPS = [4, 8, 12, 16, 20], PIPS = [2, 6, 10, 14, 18];

// One-Euro filter: a low-pass whose cutoff rises with speed, so slow jitter is smoothed away and fast motion
// is not delayed. Cutoffs in Hz; landmark speed in image widths per second.
export class OneEuro {
  constructor(minCutoff = 1.0, beta = 8, dCutoff = 1.0) { this.min = minCutoff; this.beta = beta; this.dc = dCutoff; this.x = null; }
  static a(cutoff, dt) { const r = 2 * Math.PI * cutoff * dt; return r / (r + 1); }
  filter(x, t) {
    if (this.x === null) { this.x = x; this.dx = 0; this.t = t; return x; }
    const dt = Math.max(1e-3, t - this.t); this.t = t;
    const dx = (x - this.x) / dt, ad = OneEuro.a(this.dc, dt);
    this.dx = ad * dx + (1 - ad) * this.dx;
    const ax = OneEuro.a(this.min + this.beta * Math.abs(this.dx), dt);
    this.x = ax * x + (1 - ax) * this.x;
    return this.x;
  }
}

// A grab is measured from where it started, not frame by frame, so noise never builds up into motion and moving the
// hand back brings the field back. Small movements are ignored, so a resting hand holds the field still.
const TURN = Math.PI;           // radians per image width a closed hand moves: a comfortable sweep, 40% of it, is about 70°
const TILT = 0.5 * Math.PI;     // radians per image height
const DEAD = 0.015;             // image fractions ignored around where the hand closed: it can rest without the field drifting
const PUSH_DEAD = 0.2;          // ±20% change in hand size ignored: its estimate wobbles as a hand tilts and turns
const PUSH_ZOOM = 1.0;          // then: a hand half as near again zooms in by about a fifth
const SETTLE = 6;               // frames whose mean hand size is the grab's reference (a fifth of a second)
const WHEEL_DEAD = 0.06, WHEEL_ZOOM = 1.2, WHEEL_TURN = 1.0;
const STEADY = 3, STEADY_END = 4;   // frames a pose must hold to start a grab (a tenth of a second), and to end one
const SPIN = 0.25, SPIN_MAX = 0.03;   // share of the last turning speed kept as spin on letting go; its cap, per frame
const SWIPE_V = 2.2, SWIPE_OPEN = 0.3; // a swipe: this fast (image widths per second), from a hand open and resting this long (s)
const dz = (v, z) => Math.sign(v) * Math.max(0, Math.abs(v) - z);
const midOf = (a, b) => [(a.palm[0] + b.palm[0]) / 2, (a.palm[1] + b.palm[1]) / 2];
const angleOf = (a, b) => Math.atan2(a.palm[1] - b.palm[1], a.palm[0] - b.palm[0]);
const palm = lm => [0, 5, 9, 13, 17].reduce((a, i) => [a[0] + lm[i][0] / 5, a[1] + lm[i][1] / 5], [0, 0]);
const wrap = a => (a > Math.PI ? a - 2 * Math.PI : a < -Math.PI ? a + 2 * Math.PI : a);

const d2 = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
const d3 = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], (a[2] - b[2]) * 0.5);

// What a hand is doing, from its landmarks alone (x, y in 0..1 of the mirrored image; z relative depth).
export function features(lm) {
  const size = d3(lm[0], lm[9]) || 1e-6;
  const ext = TIPS.map((t, f) => f === 0 ? d3(lm[4], lm[17]) > d3(lm[3], lm[17]) * 1.08 : d3(lm[0], lm[t]) > d3(lm[0], lm[PIPS[f]]) * 1.18);
  const fingers = ext.slice(1).filter(Boolean).length;
  return {
    size, pinch: d3(lm[4], lm[8]) / size,
    point: ext[1] && !ext[2] && !ext[3] && !ext[4],
    open: fingers === 4, fist: fingers === 0,
    roll: Math.atan2(lm[9][1] - lm[0][1], lm[9][0] - lm[0][0]),
    tip: lm[8], wrist: lm[0], mid: [(lm[4][0] + lm[8][0]) / 2, (lm[4][1] + lm[8][1]) / 2], palm: palm(lm),
  };
}

export class CameraHands {
  constructor(hooks) {
    this.h = hooks; this.on = false; this.status = "off";
    this.hand = {}; this.grab = null; this.spread = null; this.cool = 0; this.calm = 0; this.lastT = 0;
    this.seen = 0; this.frames = 0; this.gestures = []; this.smooth = {}; this.hold = null; this.run = 0; this.runOf = 0;
    this.openFor = 0;
  }

  async start() {
    this.status = "starting";
    this.video = document.createElement("video");
    this.video.playsInline = true; this.video.muted = true;
    this.stream = await navigator.mediaDevices.getUserMedia({ video: { width: 640, height: 480, facingMode: "user" }, audio: false });
    this.video.srcObject = this.stream; await this.video.play();
    this.h.preview(this.video);
    this.status = "loading the hand tracker";
    const vision = await import(/* webpackIgnore: true */ `${MP}/vision_bundle.mjs`);
    const files = await vision.FilesetResolver.forVisionTasks(`${MP}/wasm`);
    this.tracker = await vision.HandLandmarker.createFromOptions(files, {
      baseOptions: { modelAssetPath: MODEL, delegate: "GPU" }, runningMode: "VIDEO", numHands: 2,
    });
    this.on = true; this.status = "watching for hands";
    const loop = () => {
      if (!this.on) return;
      if (this.video.readyState >= 2 && this.video.currentTime !== this._vt) {
        this._vt = this.video.currentTime;
        const r = this.tracker.detectForVideo(this.video, performance.now());
        this.process({ t: performance.now() / 1000, hands: (r.landmarks || []).map((lm, k) => ({
          label: ((r.handedness || r.handednesses || [])[k] || [{}])[0].categoryName || "Right",
          lm: lm.map(p => [1 - p.x, p.y, p.z]),     // mirrored, like a mirror: your right hand on the right
        })) });
      }
      this._raf = requestAnimationFrame(loop);
    };
    loop();
  }

  stop() {
    this.on = false; this.status = "off";
    cancelAnimationFrame(this._raf);
    if (this.stream) this.stream.getTracks().forEach(t => t.stop());
    if (this.tracker) this.tracker.close();
    this.endHold(0, false);
    this.stream = this.tracker = null; this.grab = this.spread = null; this.smooth = {};
    this.h.preview(null); this.h.render(null);
  }

  // Each landmark through its own One-Euro filter; a hand gone for half a second starts afresh.
  smoothed(label, lm, t) {
    let f = this.smooth[label];
    if (!f || t - f.t > 0.5) f = this.smooth[label] = { t, k: lm.map(() => [new OneEuro(0.8, 5), new OneEuro(0.8, 5), new OneEuro(0.8, 5)]) };
    f.t = t;
    return lm.map((p, i) => p.map((v, j) => f.k[i][j].filter(v, t)));
  }

  // One frame of tracked hands -> what MAYANK draws and does. Called by the camera loop, or by tests.
  process(frame) {
    const t = frame.t ?? performance.now() / 1000, dt = Math.max(1 / 120, Math.min(0.2, t - (this.lastT || t - 1 / 30)));
    this.lastT = t; this.frames++;
    // Motion from the smoothed landmarks; the pose from the raw ones, where a glitch lasts one frame and the debounce
    // below absorbs it (smoothing would smear it over several).
    const hands = (frame.hands || []).map(x => ({ ...x, raw: x.lm, lm: this.smoothed(x.label, x.lm, t) }));
    if (hands.length) this.seen++;
    const holding = x => this.hand[x.label]?.pinched || (this.hold && this.hand[x.label]?.fist);   // a hand that holds lights up
    this.h.render(hands.length ? hands.map(x => x.lm) : null, hands.map(holding));
    if (!hands.length) { this.release(); this.endHold(t, false); this.run = 0; this.h.caption("camera on · show a hand"); return; }
    const W = this.h.size();
    const by = {};
    for (const x of hands) {
      const r = features(x.raw), f = { ...features(x.lm), fist: r.fist, open: r.open, point: r.point, pinch: r.pinch };
      const prev = this.hand[x.label] || {};
      const pinched = prev.pinched ? f.pinch < 0.42 : f.pinch < 0.28;          // hysteresis: no flicker at the edge
      const vx = prev.wrist ? (f.wrist[0] - prev.wrist[0]) / dt : 0;
      this.hand[x.label] = { ...f, pinched, vx: (prev.vx || 0) * 0.6 + vx * 0.4 };
      by[x.label] = this.hand[x.label];
    }
    const p = by.Right || by.Left, other = by.Right && by.Left ? by.Left : null;
    const px = p.tip[0] * W[0], py = p.tip[1] * W[1];

    // two hands pinching: spread them apart to fan out what the selection touches, together to put back
    if (other && p.pinched && other.pinched) {
      this.endHold(t, false);
      const d = d2(p.mid, other.mid);
      if (!this.spread) this.spread = { d0: d, done: false };
      else if (!this.spread.done && d > this.spread.d0 * 1.35) { this.spread.done = true; this.fire("spread", () => this.h.expand()); }
      else if (!this.spread.done && d < this.spread.d0 * 0.7) { this.spread.done = true; this.fire("together", () => this.h.putBack()); }
      this.h.caption("two hands: apart to spread, together to put back");
      return;
    }
    this.spread = null;

    if (p.pinched) {
      this.endHold(t, false);
      if (!this.grab) {
        const i = this.h.hovered() >= 0 ? this.h.hovered() : this.h.pick(px, py);
        if (i >= 0) { this.grab = { i }; this.fire("pinch", () => this.h.select(i)); }
      } else this.h.pullTo(this.grab.i, p.mid[0] * W[0], p.mid[1] * W[1]);
      this.h.caption(this.grab ? "pinch held: move to pull it out, open to leave it" : "pinch: point at a record first");
      return;
    }
    if (this.grab) this.release();

    // Closed hands: how many, counted only once the pose has held for a few frames, so a flicker never jerks the field.
    const now = other && p.fist && other.fist ? 2 : p.fist ? 1 : 0;
    this.run = now === this.runOf ? this.run + 1 : 1; this.runOf = now;
    const held = this.run >= (this.hold && now < this.hold.n ? STEADY_END : STEADY) ? now : this.hold ? this.hold.n : 0;
    if (held && (!this.hold || this.hold.n !== held)) this.startHold(held, p, other, t);   // one hand to two: from here
    else if (!held && this.hold) this.endHold(t, true);
    if (this.hold) {
      this.moveHold(p, other, W, t);
      this.h.caption(this.hold.n === 2 ? "both hands closed: apart to zoom in · turn them like a wheel · move both to pan"
                                       : "hand closed: move to turn the field · push or pull to zoom · open to let go");
      return;
    }

    this.openFor = !p.open ? 0 : Math.abs(p.vx) < 0.6 ? this.openFor + dt : this.openFor;   // open and resting: a swipe's start
    if (p.open && this.openFor > SWIPE_OPEN && Math.abs(p.vx) > SWIPE_V && t > this.cool) {    // swipe: open, then quick
      this.cool = t + 1.5;
      this.fire(p.vx < 0 ? "swipe left" : "swipe right", () => this.h.nextForm(p.vx < 0 ? 1 : -1));
    }
    if (other && p.open && other.open && Math.abs(p.vx) < 0.25 && Math.abs(other.vx) < 0.25) {   // both palms, held
      this.calm += dt;
      if (this.calm > 1.2 && t > this.cool) { this.cool = t + 2; this.calm = 0; this.fire("palms", () => { this.h.select(-1); this.h.putBack(); }); }
    } else this.calm = 0;

    const i = this.h.pick(px, py);
    this.h.hover(i);
    if (!(p.open && Math.abs(p.vx) > SWIPE_V))
      this.h.caption(p.point ? "pointing: pinch to select · close your hand to hold the field" : "open hand: swipe to change form · close it to hold the field · both palms to put back");
  }

  gain() { return (this.h.gain && this.h.gain()) || 1; }

  startHold(n, p, other, t) {
    this.endHold(t, false);
    this.h.holdStart();
    this.hold = n === 1 ? { n, palm: p.palm, size: p.size, sizeN: 1, turn: 0, t, v: 0 }
                        : { n, d: d2(p.palm, other.palm), a: angleOf(p, other), m: midOf(p, other), turn: 0, t, v: 0 };
    this.fire(n === 1 ? "grab" : "wheel", () => {});
  }

  // Where the field should be, measured from where the grab began; the camera eases toward it.
  moveHold(p, other, W, t) {
    const H = this.hold, g = this.gain();
    let turn = 0, tilt = 0, zoom = 1, pan = [0, 0];
    if (H.n === 1) {
      turn = -dz(p.palm[0] - H.palm[0], DEAD) * TURN * g;
      tilt = -dz(p.palm[1] - H.palm[1], DEAD) * TILT * g;
      if (H.sizeN < SETTLE) { H.size = (H.size * H.sizeN + p.size) / (H.sizeN + 1); H.sizeN++; }   // the reference settles first
      else zoom = Math.exp(-dz(Math.log(p.size / H.size), PUSH_DEAD) * PUSH_ZOOM * g);
    } else {
      const d = d2(p.palm, other.palm), m = midOf(p, other);
      zoom = Math.exp(-dz(Math.log(d / H.d), WHEEL_DEAD) * WHEEL_ZOOM * g);
      turn = dz(wrap(angleOf(p, other) - H.a), WHEEL_DEAD) * WHEEL_TURN * g;
      pan = [dz(m[0] - H.m[0], DEAD) * W[0] * g, dz(m[1] - H.m[1], DEAD) * W[1] * g];
    }
    const step = Math.max(1e-3, t - H.t);
    H.v = 0.7 * H.v + 0.3 * (turn - H.turn) / step;   // turning speed (rad/s), smoothed: a little of it is kept on letting go
    H.turn = turn; H.t = t;
    this.h.holdTo({ turn, tilt, zoom, pan });
  }

  endHold(t, letGo) {
    if (!this.hold) return;
    const H = this.hold; this.hold = null;
    const spin = letGo && H.n === 1 ? Math.max(-SPIN_MAX, Math.min(SPIN_MAX, H.v * SPIN / 60)) : 0;
    this.h.holdEnd(spin);
    this.cool = Math.max(this.cool, t + 0.6);         // the hand opening after a grab is not a swipe
    this.openFor = 0;
    if (letGo) this.fire("let go", () => {});
  }

  release() { if (this.grab) { this.grab = null; this.fire("release", () => {}); } }
  fire(name, fn) { this.gestures.push(name); if (this.gestures.length > 50) this.gestures.shift(); fn(); }
}
