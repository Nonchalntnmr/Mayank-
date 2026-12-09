// MAYANK with your real hands, from the computer's camera. Hand tracking runs in this browser
// (Google's MediaPipe HandLandmarker, WebAssembly); the video never leaves the machine and is never
// recorded. The tracker itself (~17 MB) is fetched once from jsdelivr and Google, only when you turn
// camera hands on. MediaPipe's 21 landmarks per hand are the same layout as MAYANK's hand model, so
// the gestures are the ones the tour shows, now driven by your hands.
//
// One hand engine, a controller per form. Close a hand, or pinch empty space, and the field is held: moved by how far
// the hand has gone since it closed (never by frame-to-frame noise), through the form's own physics: worlds turn,
// the body turns and is travelled along, diagrams pan like a map. Two holding hands hold the world between them:
// apart moves in toward them, together steps back, turning rotates, moving both pans. A pinch on a record takes it
// out, as before. Detections the tracker doubts are ignored; which hand is which goes by where each hand was, not by
// the tracker's left/right label; a hold is its own hand's, and a hand lost for half a second keeps its hold and picks
// up again without a jump. Every landmark goes through a One-Euro filter first (Casiez et al., 2012).

const MP = "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14";
const MODEL = "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task";
const TIPS = [4, 8, 12, 16, 20], PIPS = [2, 6, 10, 14, 18];
const FACE_MODEL = "https://storage.googleapis.com/mediapipe-models/face_detector/blaze_face_short_range/float16/1/blaze_face_short_range.tflite";

// ---------------------------------------------------------------- head-coupled perspective
// Where the viewer's head is, from the eyes the face detector finds: x and y (the midpoint between the eyes, in the
// mirrored image) and d (the distance between them, larger when leaning in). The resting position is the mean of the
// first second, and drifts slowly after, so an ordinary change of posture is absorbed; small movements are ignored,
// and the result is bounded to -1..1 (renderer: offAxis). Pure, for tests; st holds the filters and the calibration.
const HEAD_CAL = 15, HEAD_DEAD = { x: 0.015, y: 0.015, z: 0.04 }, HEAD_FULL = { x: 0.15, y: 0.12, z: 0.25 }, HEAD_DRIFT = 30;
export const headState = () => ({ neutral: null, n: 0, t: null, f: [new OneEuro(0.6, 2), new OneEuro(0.6, 2), new OneEuro(0.6, 2)] });
export function headPose(obs, st, gain = 1) {
  const x = st.f[0].filter(obs.x, obs.t), y = st.f[1].filter(obs.y, obs.t), d = st.f[2].filter(obs.d, obs.t);
  const dt = st.t === null ? 0 : Math.max(0, obs.t - st.t); st.t = obs.t;
  if (st.n < HEAD_CAL) {                                       // calibrating: the mean resting position
    const N = st.n++, m = st.neutral || { x, y, d };
    st.neutral = { x: (m.x * N + x) / (N + 1), y: (m.y * N + y) / (N + 1), d: (m.d * N + d) / (N + 1) };
    return { x: 0, y: 0, z: 0 };
  }
  const k = Math.min(1, dt / HEAD_DRIFT), q = st.neutral;    // the resting position follows posture, slowly
  st.neutral = { x: q.x + (x - q.x) * k, y: q.y + (y - q.y) * k, d: q.d + (d - q.d) * k };
  const clamp = v => Math.max(-1, Math.min(1, v));
  return { x: clamp(dz(x - q.x, HEAD_DEAD.x) / HEAD_FULL.x * gain), y: clamp(-dz(y - q.y, HEAD_DEAD.y) / HEAD_FULL.y * gain),
           z: clamp(dz(Math.log(d / q.d), HEAD_DEAD.z) / HEAD_FULL.z * gain) };
}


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
const WHEEL_DEAD = 0.06, WHEEL_ZOOM = 1.0, WHEEL_TURN = 1.0;   // hands twice as far apart: the structure twice as large
const STEADY = 3, STEADY_END = 4;   // frames a pose must hold to start a grab (a tenth of a second), and to end one
const SPIN = 0.25, SPIN_MAX = 0.03;   // share of the last turning speed kept as spin on letting go; its cap, per frame
const SWIPE_V = 2.2, SWIPE_OPEN = 0.3; // a swipe: this fast (image widths per second), from a hand open and resting this long (s)
const dz = (v, z) => Math.sign(v) * Math.max(0, Math.abs(v) - z);
const midOf = (a, b) => [(a.palm[0] + b.palm[0]) / 2, (a.palm[1] + b.palm[1]) / 2];
const angleOf = (a, b) => Math.atan2(a.palm[1] - b.palm[1], a.palm[0] - b.palm[0]);
const MIN_SCORE = 0.55;         // a detection the tracker is less sure of than this is not a hand
const LOST_GRACE = 0.5;         // seconds a held hand may vanish (out of frame, occluded) and still be holding
const HOVER_STEADY = 3, HOVER_KEEP = 6;   // frames a new target must hold to take over; frames an old one is kept unseen

// ---------------------------------------------------------------- one hand engine, a controller per form
// The engine says what the hands did since a hold began (m: image fractions, log ratios, radians, dead zones
// applied); each form's controller says what the camera does with that. Orbit forms are worlds to turn; the body is
// turned and travelled along; the flat forms are diagrams, panned like a map and never turned edge-on.
export const FORM_CONTROL = { constellation: "orbit", network: "orbit", hypotheses: "orbit", mastery: "orbit", human: "body",
                              timeline: "flat", grid: "flat", execution: "flat", intention: "flat", you: "flat" };

// The camera a form asks for. base: the camera when the hold began ({ theta, phi, radius, target, W, H, tanHalf }; depth,
// how far ahead what was under the hand is; and for two hands the world point between them, pivot); g: the person's
// hand speed. Direct manipulation, as if the structure were held: a pan moves what was under the hand exactly as far as
// the hand moves on the screen (at g = 1, on any screen), and two hands zoom and turn about the point between them, so
// it stays between them.
const clampR = r => Math.max(0.35, Math.min(9, r));
export function formGoal(form, m, base, g = 1) {
  const kind = FORM_CONTROL[form] || "orbit", th = base.tanHalf || Math.tan(0.31), q = base.depth ? base.depth / base.radius : 1;
  let theta = base.theta, phi = base.phi, radius = base.radius, target = [...base.target];
  // a pan of (px, py) screen pixels: along the screen's right and up (or the world's up, travelling along the body)
  const pan = (px, py, alongBody = false) => {
    const k = 2 * radius * q * th / base.H, r = [Math.cos(theta), 0, -Math.sin(theta)];   // world per pixel, that deep
    const u = alongBody ? [0, 1, 0] : [-Math.sin(theta) * Math.cos(phi), Math.sin(phi), -Math.cos(theta) * Math.cos(phi)];
    target = target.map((v, i) => v - r[i] * px * k + u[i] * py * k);
  };
  if (m.n === 1) {
    if (kind === "orbit") { theta -= m.dx * TURN * g; phi -= m.dy * TILT * g; }
    else if (kind === "body") { theta -= m.dx * TURN * g; pan(0, m.dy * base.H * g, true); }   // around it, and along it
    else pan(m.dx * base.W * g, m.dy * base.H * g);                                            // a diagram follows the hand
    radius = clampR(radius * Math.exp(-m.push * PUSH_ZOOM * g));
  } else {
    const P = base.pivot || target;
    const s = clampR(radius * Math.exp(-m.sep * WHEEL_ZOOM * g)) / radius;          // apart: in, toward the hands
    radius *= s; target = target.map((v, i) => P[i] + (v - P[i]) * s);
    if (kind !== "flat") {                                                            // a world turns about them
      const a = m.rot * WHEEL_TURN * g, x = target[0] - P[0], z = target[2] - P[2];
      target = [P[0] + x * Math.cos(a) + z * Math.sin(a), target[1], P[2] - x * Math.sin(a) + z * Math.cos(a)]; theta += a;
    }
    pan(m.mx * base.W * g, m.my * base.H * g);
  }
  return { theta, phi: Math.max(0.15, Math.min(Math.PI - 0.15, phi)), radius, target };
}
const palm = lm => [0, 5, 9, 13, 17].reduce((a, i) => [a[0] + lm[i][0] / 5, a[1] + lm[i][1] / 5], [0, 0]);

const d2 = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
// A dead zone that catches up: nothing inside it, so a resting hand holds the field still; past it, its width fades out
// of the measure, so a deliberate move is followed exactly (what was under the hand stays under it) rather than lagging
// by the zone. Monotonic, and a function of where the hand is: moving back still brings the field back.
const dzc = (v, d, c = 4 * d) => { const a = Math.abs(v); return a <= d ? 0 : Math.sign(v) * (a - d * Math.exp(-(a - d) / c)); };
const half = a => a - Math.PI * Math.round(a / Math.PI);   // an angle between two hands, folded to ±90°: a line has no arrow
const sepOf = (a, b) => Math.max(0.05, d2(a.palm, b.palm)); // hands touching are not a zero to divide by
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
    this.hand = {}; this.grab = null; this.cool = 0; this.calm = 0; this.lastT = 0;
    this.seen = 0; this.frames = 0; this.gestures = []; this.smooth = {}; this.hold = null; this.run = 0; this.runOf = ""; this.tracks = {};
    this.openFor = 0; this.lostAt = null; this.reanchor = false; this.suspendUntil = 0; this.pinchWorld = {};
    this.hov = { i: -1, cand: -1, run: 0, unseen: 0 }; this.rec = null; this.diag = { state: "off" }; this.palmTrail = [];
    this.headOn = false; this.headSt = headState(); this.headSeen = null; this.headPose = { x: 0, y: 0, z: 0 }; this.face = null;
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
    this._vision = vision; this._files = files;
    if (this.headOn) await this.loadFace();
    this.on = true; this.status = "watching for hands";
    const loop = () => {
      if (!this.on) return;
      if (this.video.readyState >= 2 && this.video.currentTime !== this._vt) {
        this._vt = this.video.currentTime;
        const r = this.tracker.detectForVideo(this.video, performance.now());
        if (this.face && this.headOn && this.frames % 2 === 0) {       // the head, every other frame
          const fd = this.face.detectForVideo(this.video, performance.now()), e = fd.detections?.[0]?.keypoints;
          this.processHead(e && e.length >= 2 ? { t: performance.now() / 1000, x: 1 - (e[0].x + e[1].x) / 2, y: (e[0].y + e[1].y) / 2,
                                                  d: Math.hypot(e[0].x - e[1].x, e[0].y - e[1].y) } : { t: performance.now() / 1000, none: true });
        }
        this.process({ t: performance.now() / 1000, hands: (r.landmarks || []).map((lm, k) => ({
          label: ((r.handedness || r.handednesses || [])[k] || [{}])[0].categoryName || "Right",
          score: ((r.handedness || r.handednesses || [])[k] || [{}])[0].score ?? 1,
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
    if (this.face) this.face.close();
    this.stream = this.tracker = this.face = null; this.grab = null; this.smooth = {}; this.tracks = {};
    this.headSt = headState(); this.headPose = { x: 0, y: 0, z: 0 }; if (this.h.head) this.h.head(this.headPose);
    this.h.preview(null); this.h.render(null);
  }

  // Each landmark through its own One-Euro filter. A hand unseen for more than a few frames starts afresh where it is
  // now: carried over, the filter would still be catching up after a hold has picked up again, and move the field.
  smoothed(label, lm, t) {
    let f = this.smooth[label];
    if (!f || t - f.t > 0.1) f = this.smooth[label] = { t, k: lm.map(() => [new OneEuro(0.8, 5), new OneEuro(0.8, 5), new OneEuro(0.8, 5)]) };
    f.t = t;
    return lm.map((p, i) => p.map((v, j) => f.k[i][j].filter(v, t)));
  }

  // Which hand is which, by where each was heading a moment ago (its wrist, carried on at its own speed), so hands
  // crossing, or one passing in front of the other, keep who they are; in a tie, the hand seen most recently wins.
  // The tracker's left/right label only names a hand not seen before and breaks what is left of a tie: it swaps the
  // labels now and then, closed hands above all, and a swap must never swap the hands. Two detections of one hand (the
  // tracker does that too) are one hand, the surer kept.
  identify(hands, t) {
    for (const k of Object.keys(this.tracks)) if (t - this.tracks[k].t > LOST_GRACE) delete this.tracks[k];
    const sure = hands.slice().sort((a, b) => (b.score ?? 1) - (a.score ?? 1));
    const ds = sure.filter((x, i) => !sure.slice(0, i).some(y => d2(x.lm[0], y.lm[0]) < 0.04)).slice(0, 2);
    const ahead = k => { const r = this.tracks[k], h = Math.min(t - r.t, 0.2); return [r.w[0] + r.v[0] * h, r.w[1] + r.v[1] * h]; };
    // a hand seen just now is likelier than one hidden a while (the hidden one is behind it, or gone)
    const cost = (x, k) => (this.tracks[k] ? d2(x.lm[0], ahead(k)) + 0.3 * (t - this.tracks[k].t) : 0.3) + (x.label === k ? 0 : 0.005);
    const ways = ds.length === 2 ? [["Right", "Left"], ["Left", "Right"]] : ds.length ? [["Right"], ["Left"]] : [[]];
    const best = ways.reduce((b, w) => { const c = w.reduce((s, k, i) => s + cost(ds[i], k), 0); return c < b.c ? { w, c } : b; },
                             { w: ways[0], c: Infinity }).w;
    return ds.map((x, i) => {
      const k = best[i], r = this.tracks[k], w = x.lm[0], dt = r ? Math.max(1 / 120, t - r.t) : 0;
      const v = r ? [0.5 * r.v[0] + 0.5 * (w[0] - r.w[0]) / dt, 0.5 * r.v[1] + 0.5 * (w[1] - r.w[1]) / dt] : [0, 0];
      this.tracks[k] = { w, v, t };
      return { ...x, label: k };
    });
  }

  // One frame of tracked hands -> what MAYANK draws and does. Called by the camera loop, by a replay, or by tests.
  process(frame) {
    const t = frame.t ?? performance.now() / 1000, dt = Math.max(1 / 120, Math.min(0.2, t - (this.lastT || t - 1 / 30)));
    if (this.hold && this.lastT && t - this.lastT > LOST_GRACE) this.reanchor = true;   // frames stopped: never a stale hold
    this.lastT = t; this.frames++;
    if (this.rec) this.rec.push({ t, hands: (frame.hands || []).map(({ label, score, lm }) => ({ label, score, lm })) });
    // Only confident detections are hands. Motion from the smoothed landmarks; the pose from the raw ones, where a
    // glitch lasts one frame and the debounce below absorbs it (smoothing would smear it over several).
    const hands = this.identify((frame.hands || []).filter(x => (x.score ?? 1) >= MIN_SCORE), t)
      .map(x => ({ ...x, raw: x.lm, lm: this.smoothed(x.label, x.lm, t) }));
    if (hands.length) this.seen++;
    const holding = x => this.hand[x.label]?.pinched || (this.hold && this.hand[x.label]?.fist);   // a hand that holds lights up
    this.h.render(hands.length ? hands.map(x => x.lm) : null, hands.map(holding));
    this.diag = { ...this.diag, t, hands: hands.length, conf: hands.length ? Math.min(...hands.map(x => x.score ?? 1)) : 0,
                  fps: 0.9 * (this.diag.fps || 30) + 0.1 / dt };

    if (!hands.length) {                                // out of frame or occluded: a hold waits a moment, then lets go
      this.release();
      if (this.hold && this.lostAt === null) this.lostAt = t;
      if (this.hold && t - this.lostAt > LOST_GRACE) { this.endHold(t, false); this.lostAt = null; }
      if (!this.hold) this.lostAt = null;
      this.run = 0; this.diag.state = this.hold ? "lost, waiting" : "no hand";
      this.h.caption(this.hold ? "hand lost · bring it back to keep holding" : "camera on · show a hand");
      this.report(); return;
    }
    if (t < this.suspendUntil) {                        // the form is changing: hands are seen, nothing is moved
      this.endHold(t, false); this.diag.state = "form changing"; this.h.caption("changing form…"); this.report(); return;
    }
    const W = this.h.size();
    const by = {};
    for (const x of hands) {
      const r = features(x.raw), f = { ...features(x.lm), fist: r.fist, open: r.open, point: r.point, pinch: r.pinch };
      const prev = this.hand[x.label] || {};
      const pinched = prev.pinched ? f.pinch < 0.42 : f.pinch < 0.28;          // hysteresis: no flicker at the edge
      const vx = prev.wrist ? (f.wrist[0] - prev.wrist[0]) / dt : 0;
      this.hand[x.label] = { ...f, pinched, vx: (prev.vx || 0) * 0.6 + vx * 0.4, label: x.label };
      by[x.label] = this.hand[x.label];
      if (!pinched) delete this.pinchWorld[x.label];
    }
    const p = by.Right || by.Left, other = by.Right && by.Left ? by.Left : null;
    const px = p.tip[0] * W[0], py = p.tip[1] * W[1];

    // A pinch on a record takes that record out (put back later); a pinch on empty space holds the world, as a
    // closed hand does. Decided once, when the pinch begins.
    if (p.pinched && !this.grab && this.pinchWorld[p.label] === undefined) {
      const i = this.hov.i >= 0 ? this.hov.i : this.h.pick(px, py);
      if (i >= 0 && !(other && other.pinched)) { this.grab = { i }; this.fire("pinch", () => this.h.select(i)); }
      else this.pinchWorld[p.label] = true;
    }
    if (this.grab && p.pinched && !(other && (other.pinched || other.fist))) {
      this.endHold(t, false);
      this.h.pullTo(this.grab.i, p.mid[0] * W[0], p.mid[1] * W[1]);
      this.diag.state = "pulling a record"; this.h.caption("pinch held: move to pull it out, open to leave it");
      this.report(); return;
    }
    if (this.grab) this.release();

    // Holding: a closed hand, or a pinch on empty space; two of them hold the world between them. Counted only once
    // the pose has held for a few frames, so a flicker never jerks the field. A hold belongs to its own hand (or both):
    // another hand coming into view changes nothing, the holding hand out of view is lost (not let go), and when the
    // holding changes hands it carries on from where the field is, never measured from the wrong hand.
    const holds = x => x && (x.fist || (x.pinched && this.pinchWorld[x.label]));
    if (other && other.pinched && this.pinchWorld[other.label] === undefined && !this.grab) this.pinchWorld[other.label] = true;
    const R = by.Right, L = by.Left, own = k => (k === "both" ? (R && L ? [R, L] : null) : by[k] ? [by[k], null] : null);
    const key = holds(R) && holds(L) ? "both" : holds(R) ? "Right" : holds(L) ? "Left" : "";
    this.run = key === this.runOf ? this.run + 1 : 1; this.runOf = key;
    const cur = this.hold ? this.hold.key : "";
    let held = this.run >= (this.hold && key !== "both" ? STEADY_END : STEADY) ? key : cur;
    if (!held && cur && !own(cur)) held = cur;           // out of view is not letting go
    if (held && !own(held)) {                            // the holding hand out of view: wait for it, then let go still
      if (this.lostAt === null) this.lostAt = t;
      if (t - this.lostAt <= LOST_GRACE) {
        this.diag.state = "holding, a hand out of view"; this.h.caption("hand out of view · bring it back to keep holding");
        this.report(); return;
      }
      this.endHold(t, false); this.lostAt = null; held = "";
    } else if (this.lostAt !== null) { this.lostAt = null; this.reanchor = true; }   // back: on from where things are now
    if (held && (held !== cur || this.reanchor)) { this.startHold(held, ...own(held), t); this.reanchor = false; }
    else if (!held && this.hold) this.endHold(t, true);
    if (this.hold) {
      this.moveHold(...own(held), t);
      this.diag.state = this.hold.n === 2 ? "holding with two hands" : "holding";
      this.h.caption(this.hold.n === 2 ? "two hands: apart to move in · together to step back · turn to rotate · move to pan"
                                       : "holding: move to turn or pan · push or pull to zoom · open to let go");
      this.report(); return;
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

    this.hover(this.h.pick(px, py));
    this.diag.state = p.point ? "pointing" : p.open ? "open hand" : "hand";
    if (!(p.open && Math.abs(p.vx) > SWIPE_V))
      this.h.caption(p.point ? "pointing: pinch to take it out · pinch empty space or close your hand to hold the field"
                             : "open hand: swipe to change form · close it, or pinch, to hold the field · both palms to put back");
    this.report();
  }

  // The record under the finger, held steady: a new one takes over only after a few frames, and one the finger
  // slips off is kept a moment, so dense regions do not flicker between neighbours.
  hover(c) {
    const H = this.hov;
    if (c === H.i) { H.unseen = 0; H.run = 0; return; }
    if (c < 0) { if (H.i >= 0 && ++H.unseen > HOVER_KEEP) { H.i = -1; this.h.hover(-1); } return; }
    H.run = c === H.cand ? H.run + 1 : 1; H.cand = c;
    if (H.i < 0 || H.run >= HOVER_STEADY) { H.i = c; H.run = 0; H.unseen = 0; this.h.hover(c); }
  }

  gain() { return (this.h.gain && this.h.gain()) || 1; }

  // A hold begins, or carries on with other hands (`again`: a hand-over, or picking up after a loss), from where the
  // field is: the app starts the new hold where the last one put the field, so the move goes on without a jump.
  startHold(key, a, b, t) {
    const again = !!this.hold, was = again && this.hold.n, n = key === "both" ? 2 : 1;
    this.hold = null;
    this.h.holdStart({ n, at: n === 2 ? midOf(a, b) : a.palm, again });
    this.hold = n === 1 ? { key, n, palm: a.palm, size: a.size, sizeN: 1, t, v: 0, last: 0 }
                        : { key, n, d: sepOf(a, b), a: angleOf(a, b), turned: 0, m: midOf(a, b), t, v: 0, last: 0 };
    this.palmTrail = [];
    if (!again || was !== n) this.fire(n === 1 ? "grab" : "two hands", () => {});
  }

  // What the hands did since the hold began, dead zones applied; the form's controller (formGoal) turns it into a
  // camera, so a grab is exact: noise never builds up, and moving back brings the view back.
  moveHold(p, other, t) {   // p, other: the hold's own hands (right, then left, for two)
    const H = this.hold, m = { n: H.n, dx: 0, dy: 0, push: 0, sep: 0, rot: 0, mx: 0, my: 0 };
    if (H.n === 1) {
      m.dx = dzc(p.palm[0] - H.palm[0], DEAD); m.dy = dzc(p.palm[1] - H.palm[1], DEAD);
      if (H.sizeN < SETTLE) { H.size = (H.size * H.sizeN + p.size) / (H.sizeN + 1); H.sizeN++; }   // the reference settles first
      else m.push = dz(Math.log(p.size / H.size), PUSH_DEAD);
      this.palmTrail.push(p.palm); if (this.palmTrail.length > 30) this.palmTrail.shift();
    } else {
      const mid = midOf(p, other), ang = angleOf(p, other);
      H.turned += half(ang - H.a); H.a = ang;          // the turn so far, unwrapped: hands passing each other never spin it
      m.sep = dzc(Math.log(sepOf(p, other) / H.d), WHEEL_DEAD);
      m.rot = dzc(H.turned, WHEEL_DEAD);
      m.mx = dzc(mid[0] - H.m[0], DEAD); m.my = dzc(mid[1] - H.m[1], DEAD);
    }
    const step = Math.max(1e-3, t - H.t), turn = H.n === 1 ? -m.dx * TURN : m.rot * WHEEL_TURN;
    H.v = 0.7 * H.v + 0.3 * (turn - H.last) / step;   // turning speed (rad/s), smoothed: a little is kept on letting go
    H.last = turn; H.t = t;
    this.diag.measure = m;
    this.h.holdTo(m);
  }

  endHold(t, letGo, quiet = false) {
    if (!this.hold) return;
    const H = this.hold; this.hold = null;
    const spin = letGo && H.n === 1 ? Math.max(-SPIN_MAX, Math.min(SPIN_MAX, H.v * SPIN / 60)) : 0;
    this.h.holdEnd(spin);
    if (quiet) return;
    this.cool = Math.max(this.cool, t + 0.6);         // the hand opening after a grab is not a swipe
    this.openFor = 0;
    if (letGo) this.fire("let go", () => {});
  }

  // The form is changing: let go now, and move nothing until the new form has settled.
  suspend(seconds) { this.endHold(this.lastT, false); this.suspendUntil = (this.lastT || 0) + seconds; }

  // How steady a resting held hand is (pixels, along the wider screen side) and the state, for the diagnostics.
  report() {
    const tr = this.palmTrail;
    if (tr.length >= 10) {
      const mx = tr.reduce((s, q) => s + q[0], 0) / tr.length, my = tr.reduce((s, q) => s + q[1], 0) / tr.length;
      const sd = Math.sqrt(tr.reduce((s, q) => s + (q[0] - mx) ** 2 + (q[1] - my) ** 2, 0) / tr.length);
      this.diag.jitter = sd * Math.max(...this.h.size());
    }
    if (this.h.diag) this.h.diag(this.diag);
  }

  // Record what the tracker saw, frame by frame, to replay later exactly (tests, tuning on real hands).
  record(on) { if (on) { this.rec = []; return null; } const out = { format: "mayank-hands/1", frames: this.rec || [] }; this.rec = null; return out; }
  replay(recording) { for (const f of recording.frames || []) this.process(f); }

  // Head-coupled perspective on or off (it needs the camera on); off brings the view back to rest.
  async setHead(on) {
    this.headOn = on; this.headSt = headState(); this.headSeen = null;
    if (!on) { this.headPose = { x: 0, y: 0, z: 0 }; if (this.h.head) this.h.head(this.headPose); return; }
    if (this.on && !this.face) await this.loadFace();
  }
  async loadFace() {
    if (!this._vision) return;
    this.face = await this._vision.FaceDetector.createFromOptions(this._files, {
      baseOptions: { modelAssetPath: FACE_MODEL, delegate: "GPU" }, runningMode: "VIDEO", minDetectionConfidence: 0.5 });
  }
  // One head observation (or none). A face lost keeps the view where it is for half a second, then lets it relax.
  processHead(o) {
    if (!this.headOn) return;
    if (o.none) {
      if (this.headSeen !== null && o.t - this.headSeen > LOST_GRACE) {
        this.headPose = { x: this.headPose.x * 0.9, y: this.headPose.y * 0.9, z: this.headPose.z * 0.9 };
        if (this.h.head) this.h.head(this.headPose);
      }
      return;
    }
    this.headSeen = o.t;
    this.headPose = headPose(o, this.headSt, (this.h.headGain && this.h.headGain()) || 1);
    this.diag.head = this.headPose;
    if (this.h.head) this.h.head(this.headPose);
  }
  recentreHead() { this.headSt = headState(); }

  release() { if (this.grab) { this.grab = null; this.fire("release", () => {}); } }
  fire(name, fn) { this.gestures.push(name); if (this.gestures.length > 50) this.gestures.shift(); fn(); }
}
