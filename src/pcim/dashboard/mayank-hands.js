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

const GRAB_TURN = 0.7;    // turn per image width moved, as a share of the mouse's per-pixel turn
const PUSH_ZOOM = 1.6;    // zoom exponent on the change in hand size (closer: larger: in)
const WHEEL_ZOOM = 1.5;   // zoom exponent on the change in distance between two closed hands
const WHEEL_TURN = 1.6;   // turn per radian the line between them turns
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
    this.seen = 0; this.frames = 0; this.gestures = []; this.smooth = {}; this.held = null; this.wheel = null;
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
    this.stream = this.tracker = null; this.grab = this.spread = this.held = this.wheel = null; this.smooth = {};
    this.h.preview(null); this.h.render(null);
  }

  // Each landmark through its own One-Euro filter; a hand gone for half a second starts afresh.
  smoothed(label, lm, t) {
    let f = this.smooth[label];
    if (!f || t - f.t > 0.5) f = this.smooth[label] = { t, k: lm.map(() => [new OneEuro(), new OneEuro(), new OneEuro()]) };
    f.t = t;
    return lm.map((p, i) => p.map((v, j) => f.k[i][j].filter(v, t)));
  }

  // One frame of tracked hands -> what MAYANK draws and does. Called by the camera loop, or by tests.
  process(frame) {
    const t = frame.t ?? performance.now() / 1000, dt = Math.max(1 / 120, Math.min(0.2, t - (this.lastT || t - 1 / 30)));
    this.lastT = t; this.frames++;
    const hands = (frame.hands || []).map(x => ({ ...x, lm: this.smoothed(x.label, x.lm, t) }));
    if (hands.length) this.seen++;
    const holding = x => this.hand[x.label]?.pinched || this.hand[x.label]?.fist;   // a hand that holds lights up
    this.h.render(hands.length ? hands.map(x => x.lm) : null, hands.map(holding));
    if (!hands.length) { this.release(); this.held = this.wheel = null; this.h.caption("camera on · show a hand"); return; }
    const W = this.h.size();
    const by = {};
    for (const x of hands) {
      const f = features(x.lm), prev = this.hand[x.label] || {};
      const pinched = prev.pinched ? f.pinch < 0.42 : f.pinch < 0.28;          // hysteresis: no flicker at the edge
      const vx = prev.wrist ? (f.wrist[0] - prev.wrist[0]) / dt : 0;
      this.hand[x.label] = { ...f, pinched, vx: (prev.vx || 0) * 0.6 + vx * 0.4, rollPrev: prev.roll };
      by[x.label] = this.hand[x.label];
    }
    const p = by.Right || by.Left, other = by.Right && by.Left ? by.Left : null;
    const px = p.tip[0] * W[0], py = p.tip[1] * W[1];

    // two hands pinching: spread them apart to fan out what the selection touches, together to put back
    if (other && p.pinched && other.pinched) {
      this.held = this.wheel = null;
      const d = d2(p.mid, other.mid);
      if (!this.spread) this.spread = { d0: d, done: false };
      else if (!this.spread.done && d > this.spread.d0 * 1.35) { this.spread.done = true; this.fire("spread", () => this.h.expand()); }
      else if (!this.spread.done && d < this.spread.d0 * 0.7) { this.spread.done = true; this.fire("together", () => this.h.putBack()); }
      this.h.caption("two hands: apart to spread, together to put back");
      return;
    }
    this.spread = null;

    // both hands closed: the field is between them. Apart or together zooms, turning them like a wheel turns
    // it, and moving both moves it.
    if (other && p.fist && other.fist && !p.pinched && !other.pinched) {
      this.held = null;
      const d = d2(p.palm, other.palm), a = Math.atan2(p.palm[1] - other.palm[1], p.palm[0] - other.palm[0]);
      const m = [(p.palm[0] + other.palm[0]) / 2, (p.palm[1] + other.palm[1]) / 2];
      if (!this.wheel) this.fire("wheel", () => {});
      else {
        if (d > 1e-4 && this.wheel.d > 1e-4) this.h.zoom(Math.pow(this.wheel.d / d, WHEEL_ZOOM));
        const da = wrap(a - this.wheel.a);
        if (Math.abs(da) > 0.003) this.h.rotate(da * WHEEL_TURN);
        this.h.pan((m[0] - this.wheel.m[0]) * W[0], (m[1] - this.wheel.m[1]) * W[1]);
      }
      this.wheel = { d, a, m };
      this.h.caption("both hands closed: apart to zoom in · turn them like a wheel · move both to pan");
      return;
    }
    this.wheel = null;

    if (p.pinched) {
      this.held = null;
      if (!this.grab) {
        const i = this.h.hovered() >= 0 ? this.h.hovered() : this.h.pick(px, py);
        if (i >= 0) { this.grab = { i }; this.fire("pinch", () => this.h.select(i)); }
      } else this.h.pullTo(this.grab.i, p.mid[0] * W[0], p.mid[1] * W[1]);
      this.h.caption(this.grab ? "pinch held: move to pull it out, open to leave it" : "pinch: point at a record first");
      return;
    }
    if (this.grab) this.release();

    // one hand closed: the field is in it. Move to turn it, push toward the camera or pull back to zoom;
    // open the hand and it keeps the spin it was given.
    if (p.fist) {
      if (!this.held) this.fire("grab", () => {});
      else {
        this.h.orbit((p.palm[0] - this.held.palm[0]) * W[0] * GRAB_TURN, (p.palm[1] - this.held.palm[1]) * W[1] * GRAB_TURN);
        const z = Math.log(p.size / this.held.size);
        if (Math.abs(z) > 0.004) this.h.zoom(Math.exp(-z * PUSH_ZOOM));
      }
      this.held = { palm: p.palm, size: p.size };
      this.h.caption("hand closed: move to turn the field · push or pull to zoom · open to let it spin");
      return;
    }
    if (this.held) { this.held = null; this.fire("let go", () => {}); }

    if (p.open && Math.abs(p.vx) > 1.6 && t > this.cool) {                   // swipe
      this.cool = t + 1.2;
      this.fire(p.vx < 0 ? "swipe left" : "swipe right", () => this.h.nextForm(p.vx < 0 ? 1 : -1));
    }
    if (other && p.open && other.open && Math.abs(p.vx) < 0.25 && Math.abs(other.vx) < 0.25) {   // both palms, held
      this.calm += dt;
      if (this.calm > 1.2 && t > this.cool) { this.cool = t + 2; this.calm = 0; this.fire("palms", () => { this.h.select(-1); this.h.putBack(); }); }
    } else this.calm = 0;

    const i = this.h.pick(px, py);
    this.h.hover(i);
    if (!(p.open && Math.abs(p.vx) > 1.6))
      this.h.caption(p.point ? "pointing: pinch to select · close your hand to hold the field" : "open hand: swipe to change form · close it to hold the field · both palms to put back");
  }

  release() { if (this.grab) { this.grab = null; this.fire("release", () => {}); } }
  fire(name, fn) { this.gestures.push(name); if (this.gestures.length > 50) this.gestures.shift(); fn(); }
}
