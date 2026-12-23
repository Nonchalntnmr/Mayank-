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

// The local page holds this person's token, so it runs no code fetched from a third party: camera hands' files come
// from this computer (`alter hands install`, pinned and SHA-256 checked; served under a script-src 'self' policy). The
// public demonstration holds no token and has no server, so it still loads them from the CDN.
const LOCAL = typeof window === "undefined" || !window.MAYANK_STATIC || !!window.MAYANK_STATIC.private;
const CDN_MP = "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14";
const CDN_MODELS = "https://storage.googleapis.com/mediapipe-models";
const MP = LOCAL ? "/vendor/mediapipe" : CDN_MP;
const MODEL = LOCAL ? "/vendor/mediapipe/hand_landmarker.task" : `${CDN_MODELS}/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task`;
const TIPS = [4, 8, 12, 16, 20], PIPS = [2, 6, 10, 14, 18];
const FACE_MODEL = LOCAL ? "/vendor/mediapipe/blaze_face_short_range.tflite" : `${CDN_MODELS}/face_detector/blaze_face_short_range/float16/1/blaze_face_short_range.tflite`;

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
const SETTLE = 6;               // frames whose mean hand position and size is the grab's reference (a fifth of a second)
const SMOOTH = [0.8, 5];        // the landmarks' One-Euro filter: cutoff at rest (Hz), and how fast it opens up with speed
const SLOP = 0.0008, SIZE_SLOP = 0.01;   // a hand at rest within this much of the image (or log size) moves nothing...
const REST_V = 0.2;             // ...at rest: the slop fades out as the hand moves, gone at this speed (image widths a second)
const REST_T = 0.25, GLIDE = 0.25;    // resting this long (s), the held point glides (a quarter of the slop a frame) to where
                                      // the hand rests: the mean of its unsmoothed positions since it came to rest. Resting:
const REST_SLOW = 0.03, REST_NEAR = 4; // slower than this (image widths a second), and still within 4 slops of that mean
export const FOLLOW = 0.035;    // seconds the camera eases behind the hand (the page's easeCamera): smooth between the
                                // tracker's frames at 30 Hz, and no more behind than that (the gauntlet's latency figures)
const WHEEL_DEAD = 0.04, WHEEL_ZOOM = 1.0, WHEEL_TURN = 1.0;   // 4% apart or 2.3° turned ignored; twice as far apart, twice as large
const STEADY = 3, STEADY_END = 4;   // frames a pose must hold to start a grab (a tenth of a second), and to end one
const SPIN = 0.25, SPIN_MAX = 0.03;   // share of the last turning speed kept as spin on letting go; its cap, per frame
const SWIPE_V = 2.2, SWIPE_OPEN = 0.3; // a swipe: this fast (image widths per second), from a hand open and resting this long (s)
const DWELL_R = 14, DWELL_T = 0.3;    // a pointing fingertip resting within 14 px for 0.3 s asks for a lens where it points
const LENS_MARGIN = 40, LENS_LET = 0.3;   // the lens closes past its edge and 40 px more, or with the hand open 0.3 s
const dz = (v, z) => Math.sign(v) * Math.max(0, Math.abs(v) - z);
const midOf = (a, b) => [(a.palm[0] + b.palm[0]) / 2, (a.palm[1] + b.palm[1]) / 2];
const angleOf = (a, b) => Math.atan2(a.palm[1] - b.palm[1], a.palm[0] - b.palm[0]);
const MIN_SCORE = 0.55;         // a detection the tracker is less sure of than this is not a hand
const THROW_V = 1.4;            // a record let go faster than this (image widths a second, the palm's smoothed speed) is thrown back
const OPEN_PULL = 1.35;         // a held record pulled toward you until the hand looks this much larger opens it
const RIP_MIN = 0.03;           // image fractions: the least distance two pinches start a rip from (a rip measures from there)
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
// hand speed, one number for every axis or one per axis ({ turn, tilt, pan, push, zoom, wheel }, each 1 if left out). Direct manipulation, as if the structure were held: a pan moves what was under the hand exactly as far as
// the hand moves on the screen (at g = 1, on any screen), and two hands zoom and turn about the point between them, so
// it stays between them.
const clampR = r => Math.max(0.35, Math.min(9, r));
export function formGoal(form, m, base, g = 1) {
  const kind = FORM_CONTROL[form] || "orbit", th = base.tanHalf || Math.tan(0.31), q = base.depth ? base.depth / base.radius : 1;
  const G = typeof g === "number" ? { turn: g, tilt: g, pan: g, push: g, zoom: g, wheel: g } : { turn: 1, tilt: 1, pan: 1, push: 1, zoom: 1, wheel: 1, ...g };
  let theta = base.theta, phi = base.phi, radius = base.radius, target = [...base.target];
  // a pan of (px, py) screen pixels: along the screen's right and up (or the world's up, travelling along the body)
  const pan = (px, py, alongBody = false) => {
    const k = 2 * radius * q * th / base.H, r = [Math.cos(theta), 0, -Math.sin(theta)];   // world per pixel, that deep
    const u = alongBody ? [0, 1, 0] : [-Math.sin(theta) * Math.cos(phi), Math.sin(phi), -Math.cos(theta) * Math.cos(phi)];
    target = target.map((v, i) => v - r[i] * px * k + u[i] * py * k);
  };
  if (m.n === 1) {
    if (kind === "orbit") { theta -= m.dx * TURN * G.turn; phi -= m.dy * TILT * G.tilt; }
    else if (kind === "body") { theta -= m.dx * TURN * G.turn; pan(0, m.dy * base.H * G.pan, true); }   // around it, and along it
    else pan(m.dx * base.W * G.pan, m.dy * base.H * G.pan);                                            // a diagram follows the hand
    radius = clampR(radius * Math.exp(-m.push * PUSH_ZOOM * G.push));
  } else {
    const P = base.pivot || target;
    const s = clampR(radius * Math.exp(-m.sep * WHEEL_ZOOM * G.zoom)) / radius;     // apart: in, toward the hands
    radius *= s; target = target.map((v, i) => P[i] + (v - P[i]) * s);
    if (kind !== "flat") {                                                            // a world turns about them
      const a = m.rot * WHEEL_TURN * G.wheel, x = target[0] - P[0], z = target[2] - P[2];
      target = [P[0] + x * Math.cos(a) + z * Math.sin(a), target[1], P[2] - x * Math.sin(a) + z * Math.cos(a)]; theta += a;
    }
    pan(m.mx * base.W * G.pan, m.my * base.H * G.pan);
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
// slop: a held value follows only once it is more than e away (continuous; e = 0 follows exactly)
const slip = (q, v, e) => { const d = Math.hypot(v[0] - q[0], v[1] - q[1]); return d <= e ? q : [v[0] - (v[0] - q[0]) * e / d, v[1] - (v[1] - q[1]) * e / d]; };
const slip1 = (q, v, e) => (Math.abs(v - q) <= e ? q : v - Math.sign(v - q) * e);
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

// What a person can tune (the page's "tune hands" panel keeps it in this browser). smooth: 0 quickest to 1 steadiest
// (the landmarks' filter and how far behind the camera follows, together); still: the dead zones, as a multiple;
// pinch: how near the fingers must come, as a multiple (smaller is firmer); hand: which hand points; spin: a little
// turn kept on letting go; lens: the lens where records crowd. The defaults are what the gauntlet measures.
export const TUNE = { smooth: 0.5, still: 1, pinch: 1, hand: "Right", spin: true, lens: true };
const RANGE = { smooth: [0, 1], still: [0.5, 3], pinch: [0.5, 1.5] };
// smoothing, from quickest through the default to steadiest: [the filter's cutoff at rest (Hz), its speed term, follow (s)]
const SMOOTHING = [[2.0, 15, 0.02], [SMOOTH[0], SMOOTH[1], FOLLOW], [0.45, 3, 0.06]];
const smoothAt = v => { const [a, b] = v <= 0.5 ? [SMOOTHING[0], SMOOTHING[1]] : [SMOOTHING[1], SMOOTHING[2]], u = v <= 0.5 ? v / 0.5 : (v - 0.5) / 0.5;
  return a.map((x, i) => x * Math.pow(b[i] / x, u)); };

export class CameraHands {
  constructor(hooks) {
    this.h = hooks; this.on = false; this.status = "off";
    this.hand = {}; this.grab = null; this.cool = 0; this.calm = 0; this.lastT = 0; this.tune = { ...TUNE }; this.sm = smoothAt(0.5);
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
    let vision;
    try { vision = await import(/* webpackIgnore: true */ `${MP}/vision_bundle.mjs`); }
    catch (e) {   // locally, the files come only from this computer: say how to put them there
      throw LOCAL ? new Error("camera hands' files are not on this computer yet: run `alter hands install`, then try again") : e;
    }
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
    this.endHold(0, false); this.closeLens();
    if (this.face) this.face.close();
    this.stream = this.tracker = this.face = null; this.grab = null; this.smooth = {}; this.tracks = {};
    this.headSt = headState(); this.headPose = { x: 0, y: 0, z: 0 }; if (this.h.head) this.h.head(this.headPose);
    this.h.preview(null); this.h.render(null);
  }

  // A person's settings: only the known ones, each kept in its range; smoothing takes effect from the next frame.
  setTune(t = {}) {
    for (const [k, v] of Object.entries(t)) {
      if (!(k in TUNE)) continue;
      if (RANGE[k]) { const n = Number(v); if (Number.isFinite(n)) this.tune[k] = Math.max(RANGE[k][0], Math.min(RANGE[k][1], n)); }
      else if (k === "hand") { if (v === "Right" || v === "Left") this.tune.hand = v; }
      else this.tune[k] = !!v;
    }
    const sm = smoothAt(this.tune.smooth);
    if (sm.some((x, i) => x !== this.sm[i])) { this.sm = sm; this.smooth = {}; }
    if (!this.tune.lens) this.closeLens();
    return { ...this.tune };
  }
  get follow() { return +this.sm[2].toFixed(4); }   // how far behind the camera eases (seconds), with the smoothing

  // Each landmark through its own One-Euro filter. A hand unseen for more than a few frames starts afresh where it is
  // now: carried over, the filter would still be catching up after a hold has picked up again, and move the field.
  smoothed(label, lm, t) {
    let f = this.smooth[label];
    const [mc, beta] = this.sm;
    if (!f || t - f.t > 0.1) f = this.smooth[label] = { t, k: lm.map(() => [new OneEuro(mc, beta), new OneEuro(mc, beta), new OneEuro(mc, beta)]) };
    f.t = t;
    return lm.map((p, i) => p.map((v, j) => f.k[i][j].filter(v, t)));
  }

  // Which hand is which, by where each was heading a moment ago (its wrist, carried on at its own speed) and what it
  // was doing (a hand does not go from open to closed in a frame), so hands crossing, or one passing in front of the
  // other, keep who they are; in a tie, the hand seen most recently wins. The tracker's left/right label only names a
  // hand not seen before and breaks what is left of a tie: it swaps the labels now and then, closed hands above all,
  // and a swap must never swap the hands. Two detections of one hand (the tracker does that too: the same place, the
  // same pose) are one hand, the surer kept.
  identify(hands, t) {
    for (const k of Object.keys(this.tracks)) if (t - this.tracks[k].t > LOST_GRACE) delete this.tracks[k];
    const poseOf = lm => { const f = features(lm); return f.pinch < 0.28 ? "pinch" : f.fist ? "fist" : f.open ? "open" : f.point ? "point" : "other"; };
    const sure = hands.slice().sort((a, b) => (b.score ?? 1) - (a.score ?? 1)).map(x => ({ x, pose: poseOf(x.lm) }));
    const ds = sure.filter((d, i) => !sure.slice(0, i).some(e => e.pose === d.pose && d2(d.x.lm[0], e.x.lm[0]) < 0.04)).slice(0, 2);
    const ahead = k => { const r = this.tracks[k], h = Math.min(t - r.t, 0.2); return [r.w[0] + r.v[0] * h, r.w[1] + r.v[1] * h]; };
    // a hand seen just now is likelier than one hidden a while (the hidden one is behind it, or gone)
    const cost = (d, k) => { const r = this.tracks[k];
      return (r ? d2(d.x.lm[0], ahead(k)) + 0.3 * (t - r.t) + (r.pose === d.pose ? 0 : 0.02) : 0.3) + (d.x.label === k ? 0 : 0.005); };
    const ways = ds.length === 2 ? [["Right", "Left"], ["Left", "Right"]] : ds.length ? [["Right"], ["Left"]] : [[]];
    const best = ways.reduce((b, w) => { const c = w.reduce((s, k, i) => s + cost(ds[i], k), 0); return c < b.c ? { w, c } : b; },
                             { w: ways[0], c: Infinity }).w;
    return ds.map(({ x, pose }, i) => {
      const k = best[i], r = this.tracks[k], w = x.lm[0], dt = r ? Math.max(1 / 120, t - r.t) : 0;
      const v = r ? [0.5 * r.v[0] + 0.5 * (w[0] - r.w[0]) / dt, 0.5 * r.v[1] + 0.5 * (w[1] - r.w[1]) / dt] : [0, 0];
      this.tracks[k] = { w, v, t, pose };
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
      if (this.lens) { this.lensGoneAt ??= t; if (t - this.lensGoneAt > LOST_GRACE) this.closeLens(); }
      if (this.hold && this.lostAt === null) this.lostAt = t;
      if (this.hold && t - this.lostAt > LOST_GRACE) { this.endHold(t, false); this.lostAt = null; }
      if (!this.hold) this.lostAt = null;
      this.run = 0; this.diag.state = this.hold ? "lost, waiting" : "no hand";
      this.h.caption(this.hold ? "hand lost · bring it back to keep holding" : "camera on · show a hand");
      this.report(); return;
    }
    this.lensGoneAt = null;
    if (t < this.suspendUntil) {                        // the form is changing: hands are seen, nothing is moved
      this.endHold(t, false); this.diag.state = this.suspendWhy || "form changing"; this.h.caption(this.suspendWhy || "changing form…"); this.report(); return;
    }
    const W = this.h.size();
    const by = {};
    for (const x of hands) {
      const r = features(x.raw), f = { ...features(x.lm), fist: r.fist, open: r.open, point: r.point, pinch: r.pinch, raw: r };
      const prev = this.hand[x.label] || {};
      const pinched = prev.pinched ? f.pinch < 0.42 * this.tune.pinch : f.pinch < 0.28 * this.tune.pinch;   // hysteresis: no flicker
      const vx = prev.wrist ? (f.wrist[0] - prev.wrist[0]) / dt : 0;
      // Where the hand holds: the smoothed palm, through a little slop while the hand rests, so a hand at rest after a
      // move is still (a diagram is held one to one: the tracker's jitter would pass straight through). The slop fades
      // as the hand moves, so a move is followed exactly; continuous throughout, so it never jumps.
      const sp = prev.palm ? Math.hypot(f.palm[0] - prev.palm[0], f.palm[1] - prev.palm[1]) / dt : 0;
      const sz = prev.size ? Math.abs(Math.log(f.size / prev.size)) / dt : 0;          // pushing or pulling: size changing
      const sv = (prev.sv ?? 0) * 0.7 + sp * 0.3, svz = (prev.svz ?? 0) * 0.7 + sz * 0.3;
      const rest = Math.max(0, 1 - Math.max(sv / REST_V, svz / (10 * REST_V)));
      const ls = Math.log(f.size), rl = Math.log(r.size);
      let hp = prev.hp ? slip(prev.hp, f.palm, SLOP * rest) : f.palm, hs = prev.hs == null ? ls : slip1(prev.hs, ls, SIZE_SLOP * rest);
      let hm = prev.hm ? slip(prev.hm, f.mid, SLOP * rest) : f.mid;      // where a pinch holds a record, the same way
      // resting a while, the held point goes to where the hand rests (unbiased: the smoothing's tail does not count) and
      // stays: the mean of the unsmoothed positions since it came to rest, which only steadies as it goes on
      const q = prev.rs, near = !q || q.n < 3 || (Math.hypot(f.palm[0] - q.p[0] / q.n, f.palm[1] - q.p[1] / q.n) < REST_NEAR * SLOP
                                                  && Math.abs(ls - q.l / q.n) < REST_NEAR * SIZE_SLOP);
      const rs = sv < REST_SLOW && svz < 10 * REST_SLOW && near
        ? (q ? { t0: q.t0, n: q.n + 1, p: [q.p[0] + r.palm[0], q.p[1] + r.palm[1]], l: q.l + rl, m: [q.m[0] + r.mid[0], q.m[1] + r.mid[1]] }
             : { t0: t, n: 1, p: [...r.palm], l: rl, m: [...r.mid] }) : null;
      if (rs && t - rs.t0 > REST_T && prev.hp) {
        const at = [rs.p[0] / rs.n, rs.p[1] / rs.n], g = SLOP * GLIDE, d = Math.hypot(at[0] - prev.hp[0], at[1] - prev.hp[1]);
        hp = d <= g ? at : [prev.hp[0] + (at[0] - prev.hp[0]) * g / d, prev.hp[1] + (at[1] - prev.hp[1]) * g / d];
        const ml = rs.l / rs.n, gl = SIZE_SLOP * GLIDE; hs = Math.abs(ml - prev.hs) <= gl ? ml : prev.hs + Math.sign(ml - prev.hs) * gl;
        if (prev.hm) { const am = [rs.m[0] / rs.n, rs.m[1] / rs.n], dm = Math.hypot(am[0] - prev.hm[0], am[1] - prev.hm[1]);
                       hm = dm <= g ? am : [prev.hm[0] + (am[0] - prev.hm[0]) * g / dm, prev.hm[1] + (am[1] - prev.hm[1]) * g / dm]; }
      }
      const vpx = prev.palm ? (f.palm[0] - prev.palm[0]) / dt : 0, vpy = prev.palm ? (f.palm[1] - prev.palm[1]) / dt : 0;
      const vp = [(prev.vp?.[0] || 0) * 0.6 + vpx * 0.4, (prev.vp?.[1] || 0) * 0.6 + vpy * 0.4];   // the palm's velocity, for a throw
      this.hand[x.label] = { ...f, hp, hs, hm, sv, svz, rest, rs, pinched, vp, vx: (prev.vx || 0) * 0.6 + vx * 0.4, label: x.label };
      by[x.label] = this.hand[x.label];
      if (!pinched) delete this.pinchWorld[x.label];
    }
    const lead = this.tune.hand, off = lead === "Right" ? "Left" : "Right";      // the hand that points leads
    const p = by[lead] || by[off], other = by[lead] && by[off] ? by[off] : null;
    const px = p.tip[0] * W[0], py = p.tip[1] * W[1];

    // A pinch on a record takes that record out (put back later); a pinch on empty space holds the world, as a
    // closed hand does. Decided once, when the pinch begins.
    if (p.pinched && !this.grab && this.pinchWorld[p.label] === undefined) {
      const i = this.hov.i >= 0 ? this.hov.i : this.h.pick(px, py);
      if (i >= 0 && !(other && other.pinched)) { this.grab = { i, size0: p.size, opened: false }; this.fire("pinch", () => this.h.select(i)); }
      else this.pinchWorld[p.label] = true;
    }
    // Holding a record, the other hand pinches too: the record is ripped open between them. How far apart the two
    // pinches are, against where they started, is how far it opens; letting either go closes it where it is.
    if (this.grab && p.pinched && other && other.pinched) {
      this.endHold(t, false);
      const d = Math.hypot(p.hm[0] - other.hm[0], p.hm[1] - other.hm[1]);
      if (!this.rip) { this.rip = { i: this.grab.i, d0: Math.max(RIP_MIN, d), spread: 1 }; this.fire("rip", () => {}); }
      this.rip.spread = d / this.rip.d0;
      this.h.rip?.(this.rip.i, this.rip.spread, [(p.hm[0] + other.hm[0]) / 2 * W[0], (p.hm[1] + other.hm[1]) / 2 * W[1]]);
      this.diag.state = "ripping a record open"; this.h.caption("apart: open it up · together: close");
      this.report(); return;
    }
    if (this.rip) { this.h.ripEnd?.(this.rip.i, this.rip.spread); this.rip = null; }
    if (this.grab && p.pinched && !(other && (other.pinched || other.fist))) {
      this.endHold(t, false);
      this.h.pullTo(this.grab.i, p.hm[0] * W[0], p.hm[1] * W[1]);       // held through the slop, still at rest
      if (!this.grab.opened && p.size / this.grab.size0 > OPEN_PULL) {   // pulled toward you: it opens
        this.grab.opened = true; this.fire("pull open", () => this.h.expand());
      }
      this.diag.state = "pulling a record"; this.h.caption("pulling it out · toward you: open · flick: throw back · other hand pinch: rip open");
      this.report(); return;
    }
    if (this.grab) {
      const g = this.grab, v = p.sv;                // let go fast: a throw, back where it belongs
      this.release();
      if (v > THROW_V) this.fire("throw", () => (this.h.throwBack ? this.h.throwBack(g.i, p.vp) : this.h.putBack()));
    }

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

    this.lensWatch(p, px, py, t, dt);
    this.hover(this.h.pick(px, py));
    this.diag.state = this.lens ? "pointing, lens open" : p.point ? "pointing" : p.open ? "open hand" : "hand";
    if (!(p.open && Math.abs(p.vx) > SWIPE_V))
      this.h.caption(p.point ? "pointing: pinch to take it out · pinch empty space or close your hand to hold the field"
                             : "open hand: swipe to change form · close it, or pinch, to hold the field · both palms to put back");
    this.report();
  }

  // The lens: where records crowd too close to point at one, a pointing finger that rests a moment asks the page to
  // open them out where it points (the page says no where nothing crowds, and is not asked again until the finger
  // moves on). It stays while the finger points or pinches inside it, and closes when the hand opens, leaves, holds the
  // field, or moves past its edge.
  lensWatch(p, px, py, t, dt) {
    if (!this.tune.lens) return;
    const L = this.lens;
    if (L) {
      L.idle = p.point || p.pinched ? 0 : (L.idle || 0) + dt;
      if (Math.hypot(px - L.x, py - L.y) > L.r + LENS_MARGIN || L.idle > LENS_LET) this.closeLens();
      return;
    }
    if (!p.point) { this.dwell = null; return; }
    const D = this.dwell;
    if (!D || Math.hypot(px - D.x, py - D.y) > DWELL_R) { this.dwell = { x: px, y: py, t0: t, asked: false }; return; }
    if (!D.asked && t - D.t0 >= DWELL_T) {
      D.asked = true;
      const r = this.h.lens && this.h.lens(px, py);
      if (r) { this.lens = { x: px, y: py, r: r.r }; this.fire("lens", () => {}); }
    }
  }
  closeLens() { if (!this.lens) return; this.lens = null; this.dwell = null; if (this.h.lensClose) this.h.lensClose(); }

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
    if (!again) this.closeLens();
    this.hold = null;
    this.h.holdStart({ n, at: n === 2 ? midOf(a, b) : a.palm, again });
    // The reference is where the hand is, from the unsmoothed landmarks, averaged over the hold's first frames while it
    // rests inside the dead zone: the smoothed position lags a hand that closes as it arrives, and a reference taken
    // from it would put every later move off by that lag.
    if (n === 1) this.hold = { key, n, palm: a.raw.palm, sum: [...a.raw.palm], k: 1, size: a.raw.size, t, v: 0, last: 0 };
    else {
      const ang = angleOf({ palm: a.hp }, { palm: b.hp });
      this.hold = { key, n, t, v: 0, last: 0, k: 1, a: ang, first: ang, turned: 0,
                    logd: Math.log(sepOf(a.raw, b.raw)), m: midOf(a.raw, b.raw), rel: half(angleOf(a.raw, b.raw) - ang) };
      this.hold.sum = { logd: this.hold.logd, m: [...this.hold.m], rel: this.hold.rel };
    }
    this.palmTrail = [];
    if (!again || was !== n) this.fire(n === 1 ? "grab" : "two hands", () => {});
  }

  // What the hands did since the hold began, dead zones applied; the form's controller (formGoal) turns it into a
  // camera, so a grab is exact: noise never builds up, and moving back brings the view back.
  moveHold(p, other, t) {   // p, other: the hold's own hands (right, then left, for two)
    const H = this.hold, m = { n: H.n, dx: 0, dy: 0, push: 0, sep: 0, rot: 0, mx: 0, my: 0 };
    const k = this.tune.still, D = DEAD * k, WD = WHEEL_DEAD * k, PD = PUSH_DEAD * k;   // the person's still zone
    if (H.n === 1) {
      if (H.k < SETTLE) {                                // the reference settles while the hand rests inside the dead zone
        if (Math.abs(p.hp[0] - H.palm[0]) < D && Math.abs(p.hp[1] - H.palm[1]) < D) {
          H.sum = [H.sum[0] + p.raw.palm[0], H.sum[1] + p.raw.palm[1]]; H.size = (H.size * H.k + p.raw.size) / (H.k + 1); H.k++;
          H.palm = [H.sum[0] / H.k, H.sum[1] / H.k];
        } else H.k = SETTLE;
      }
      m.dx = dzc(p.hp[0] - H.palm[0], D); m.dy = dzc(p.hp[1] - H.palm[1], D);
      if (H.k >= SETTLE) m.push = dz(p.hs - Math.log(H.size), PD);
      this.palmTrail.push(p.palm); if (this.palmTrail.length > 30) this.palmTrail.shift();
    } else {
      const A = { palm: p.hp }, B = { palm: other.hp }, ang = angleOf(A, B);   // where each hand holds
      const mid = midOf(A, B); H.hl = Math.log(sepOf(A, B));
      H.turned += half(ang - H.a); H.a = ang;          // the turn so far, unwrapped: hands passing each other never spin it
      if (H.k < SETTLE) {                                // the reference settles while both rest inside the dead zones
        const still = Math.abs(H.hl - H.logd) < WD && Math.abs(H.turned - H.rel) < WD
                    && Math.abs(mid[0] - H.m[0]) < D && Math.abs(mid[1] - H.m[1]) < D;
        if (still) {
          const S = H.sum, rm = midOf(p.raw, other.raw);
          S.logd += Math.log(sepOf(p.raw, other.raw)); S.m = [S.m[0] + rm[0], S.m[1] + rm[1]];
          S.rel += H.turned + half(angleOf(p.raw, other.raw) - ang); H.k++;
          H.logd = S.logd / H.k; H.m = [S.m[0] / H.k, S.m[1] / H.k]; H.rel = S.rel / H.k;
        } else H.k = SETTLE;
      }
      m.sep = dzc(H.hl - H.logd, WD, 3 * WD);
      m.rot = dzc(H.turned - H.rel, WD, 3 * WD);
      m.mx = dzc(mid[0] - H.m[0], D); m.my = dzc(mid[1] - H.m[1], D);
    }
    const step = Math.max(1e-3, t - H.t), turn = H.n === 1 ? -m.dx * TURN : m.rot * WHEEL_TURN;
    H.v = 0.7 * H.v + 0.3 * (turn - H.last) / step;   // turning speed (rad/s), smoothed: a little is kept on letting go
    H.last = turn; H.t = t;
    this.diag.measure = m;
    this.h.holdTo(m);
  }

  endHold(t, letGo, quiet = false) {
    if (!this.hold) return;
    if (letGo) this.settleHold(t);
    const H = this.hold; this.hold = null;
    const spin = letGo && H.n === 1 && this.tune.spin ? Math.max(-SPIN_MAX, Math.min(SPIN_MAX, H.v * SPIN / 60)) : 0;
    this.h.holdEnd(spin);
    if (quiet) return;
    this.cool = Math.max(this.cool, t + 0.6);         // the hand opening after a grab is not a swipe
    this.openFor = 0;
    if (letGo) this.fire("let go", () => {});
  }

  // Letting go: the last measure from where the hands came to rest (the mean of their unsmoothed positions), so no
  // slop or smoothing is left in where the field stays, and the same move back undoes it exactly.
  settleHold(t) {
    const H = this.hold, at = x => (x && x.rs && x.rs.n >= 3 ? { ...x, hp: [x.rs.p[0] / x.rs.n, x.rs.p[1] / x.rs.n], hs: x.rs.l / x.rs.n } : x);
    const [a, b] = H.key === "both" ? [this.hand.Right, this.hand.Left] : [this.hand[H.key], null];
    if (a && (H.n === 1 || b)) this.moveHold(at(a), at(b), t);
  }

  // The form is changing, or the mouse has taken over: let go now, and move nothing for a moment.
  suspend(seconds, why = "changing form…") {
    this.endHold(this.lastT, false); this.closeLens(); this.suspendUntil = Math.max(this.suspendUntil, (this.lastT || 0) + seconds); this.suspendWhy = why;
  }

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
