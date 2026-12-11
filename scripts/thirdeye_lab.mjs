// The Third Eye lab: controllers A (precision-first), B (physics-first) and C (predictive) measured side by side on
// the same SIMULATED hands (src/pcim/dashboard/thirdeye/synth.js: mayank-xr.js's kinematic hand, a webcam's
// projection, and modelled tracker faults). Every figure it prints or writes is SIMULATED: no camera, no person.
//
//   node scripts/thirdeye_lab.mjs                          the full run, at 30 fps, realistic noise, no added latency
//   node scripts/thirdeye_lab.mjs --fps 15 --latency 0.05  another frame rate, and 50 ms of capture-to-engine delay
//   node scripts/thirdeye_lab.mjs --small                  a quick run (the test suite's)
//   node scripts/thirdeye_lab.mjs --recording hands.json   and replay a real recording ("record hands", format
//                                                          mayank-hands/1) through all three: descriptive figures only
//   node scripts/thirdeye_lab.mjs --write-recording f.json write one synthetic session in that format (labelled synthetic)
//   --json out.json  the results as JSON     --noise 1.5  the tracker faults, scaled     --trials 40  per gesture
//   --idle 60  minutes of idle motion        --seed 1     --dominant Left
//
// Ground truth. Each gesture's moment is fixed by its geometry on the noise-free hand, never by a classifier
// threshold: capture when the thumb and index tips are within 0.12 hand scales; freeze when every finger's curl is
// at least 0.75; summon, a held gesture by definition, 0.3 s after the palm is open (max curl <= 0.2) and facing the
// camera (>= 0.9); spread and compress
// when the distance between the hands has changed by 10%; scrub at 25 degrees of roll; portal at 10% nearer; reset,
// a held gesture by definition, 0.25 s after both palms are open and facing. Latency is the activation's delivery
// time minus that moment: it can be negative (the system saw it coming).
//
// Copyright The ALTER authors. Apache-2.0.
import { readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join, basename } from "node:path";

process.removeAllListeners("warning");          // node notes that ../mayank-xr.js has no package type: harmless
const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
const TE = process.env.THIRDEYE_DIR || join(ROOT, "src/pcim/dashboard/thirdeye");   // the tests run a copy
const Y = await import(join(TE, "synth.js"));
const S = await import(join(TE, "signal.js"));
const { ThirdEyeEngine, VERSION } = await import(join(TE, "engine.js"));
const { GESTURES } = await import(join(TE, "gestures.js"));

const args = process.argv.slice(2), opt = (k, d) => { const i = args.indexOf(k); return i >= 0 ? args[i + 1] : d; };
const SMALL = args.includes("--small");
const CFG = {
  fps: Number(opt("--fps", 30)), noise: Number(opt("--noise", 1)), latency: Number(opt("--latency", 0)),
  trials: Number(opt("--trials", SMALL ? 6 : 40)), idleMinutes: Number(opt("--idle", SMALL ? 3 : 60)), seed: Number(opt("--seed", 1)),
  dominant: opt("--dominant", "Right") === "Left" ? "Left" : "Right", screen: [1280, 800], restDepth: 0.6,
  rates: SMALL ? [15, 30, 60] : [15, 30, 60], rateTrials: SMALL ? 3 : 12,
};
const NAMES = ["A", "B", "C"];
const SUP = CFG.dominant === "Right" ? "Left" : "Right";
let NOISE_OVERRIDE = null;                       // the frame-rate comparison runs on noise-free hands
const noise = () => NOISE_OVERRIDE || Y.noiseLevel(CFG.noise);
// the simulated person's calibration: their hand's size at rest, measured the way the lab page measures it
const REST_SCALE = S.scaleOf(Y.landmarks({ label: CFG.dominant, x: 0.55, y: 0.5, depth: CFG.restDepth, ...Y.READY, roll: 0, pitch: 0.3 })
  .map(p => [p[0], p[1] / Y.CAMERA.aspect, p[2]])).scale;
const engineFor = (names = NAMES, extra = {}) => new ThirdEyeEngine({ controllers: names, dominant: CFG.dominant, screen: CFG.screen,
  calibration: { restScale: REST_SCALE, hand: CFG.dominant }, controller: { latency: CFG.latency, targeting: { horizon: Math.min(0.1, 0.05 + CFG.latency) } }, ...extra });

// ---------------------------------------------------------------- statistics
const pct = (a, p) => { if (!a.length) return NaN; const s = [...a].sort((x, y) => x - y); return s[Math.min(s.length - 1, Math.max(0, Math.ceil(p / 100 * s.length) - 1))]; };
const rms = a => Math.sqrt(a.reduce((s, v) => s + v * v, 0) / Math.max(1, a.length));
// 95% upper bound of a Poisson rate given k events (exact, by bisection on the chi-square relation)
function poissonUpper(k, conf = 0.95) {
  const cdf = (k, m) => { let s = 0, term = Math.exp(-m); for (let i = 0; i <= k; i++) { s += term; term *= m / (i + 1); } return s; };
  let lo = 0, hi = k + 50; for (let i = 0; i < 100; i++) { const m = (lo + hi) / 2; if (cdf(k, m) > 1 - conf) lo = m; else hi = m; } return hi;
}

// ---------------------------------------------------------------- running hands through the engine
// paths: Y.Path per hand (or null); runs the tracker at the configured rate and the engine on what it delivers.
// override(t, poses) may change the poses of a frame (one-frame bursts); onFrame(out, frame, truthPoses) sees each.
function run(paths, duration, { fps = CFG.fps, seed = 1, eng = engineFor(), onFrame, override, confirmAt = [] } = {}) {
  const r = Y.rng(seed * 7919 + 13), tr = new Y.Tracker(noise(), seed * 104729 + 7);
  const times = Y.frameTimes(duration, fps, r, { latency: CFG.latency, jitter: noise().frameJitter });
  const conf = [...confirmAt];
  for (const ft of times) {
    let poses = paths.filter(Boolean).map(p => p.at(ft.capture));
    if (override) poses = override(ft.capture, poses) || poses;
    const frame = tr.sample(ft.capture, poses); frame.t = ft.deliver;
    if (conf.length && ft.capture >= conf[0]) { conf.shift(); eng.confirm(); }
    const out = eng.process(frame);
    if (onFrame) onFrame(out, frame, poses, ft);
  }
  return eng;
}
const zoneCentre = () => [0.5, 0.36 * (4 / 3)];       // the default zone's centre, in image coordinates
function readyHand(label, r, { x, y, depth } = {}) {
  const c = zoneCentre(), off = label === CFG.dominant ? 1 : -1;
  return { label, x: x ?? c[0] + off * r.uniform(0.02, 0.12), y: y ?? c[1] + r.uniform(-0.1, 0.1), depth: depth ?? r.uniform(0.5, 0.68),
           ...Y.READY, roll: r.gauss(0.2), pitch: r.uniform(0.15, 0.45), turn: r.gauss(0.12) };
}
// enter from below the frame, then rest in the ready pose
function entering(label, r, start, wait, opts) {
  const p = new Y.Path(label, { ...start, y: 1.12 }, r, opts);
  p.to({ y: start.y }, r.uniform(0.35, 0.5)).wait(wait);
  return p;
}

// ---------------------------------------------------------------- ground truth from the noise-free hand
const iso = lm => lm.map(p => [p[0], p[1] / Y.CAMERA.aspect, p[2]]);
function truthOf(pose) {
  const P = iso(Y.landmarks(pose)), sc = S.scaleOf(P).scale, F = S.handFrame(P, pose.label);
  const d = Math.hypot(P[4][0] - P[8][0], P[4][1] - P[8][1], (P[4][2] - P[8][2]) * 0.5) / sc;
  const c = S.curls(P);
  return { pinchDist: d, curl: c, minCurl: Math.min(...c), maxCurl: Math.max(...c), facing: -F.z[2], roll: S.rollOf(F, pose.label).roll, scale: sc,
           pinchPoint: S.lerp3(P[4], P[8], 0.5) };
}
// the first moment in [t0, t1] (2 ms steps) the predicate holds on the noise-free hands
function firstTime(paths, t0, t1, pred) {
  for (let t = t0; t <= t1; t += 0.002) { const T = paths.map(p => (p ? truthOf(p.at(t)) : null)); if (pred(T, t)) return t; }
  return null;
}

// ---------------------------------------------------------------- the gesture trials
// Each returns { paths, duration, tGt (the gesture's moment), window [a, b] (when activations belong to the trial) }.
function trial(kind, r) {
  const D = CFG.dominant, wait = r.uniform(0.6, 1.0);
  const two = ["spread", "compress", "reset"].includes(kind);
  let dStart, sStart;
  if (two) {
    const c = zoneCentre(), h = kind === "compress" ? r.uniform(0.17, 0.22) : r.uniform(0.09, 0.13), y = c[1] + r.uniform(-0.06, 0.06), depth = r.uniform(0.52, 0.65);
    const sx = D === "Right" ? 1 : -1;
    dStart = readyHand(D, r, { x: c[0] + sx * h, y, depth }); sStart = readyHand(SUP, r, { x: c[0] - sx * h, y, depth });
  } else dStart = readyHand(D, r);
  const dp = entering(D, r, dStart, wait), sp = two ? entering(SUP, r, sStart, wait) : null;
  const t0 = Math.max(dp.end, sp ? sp.end : 0);
  dp.keys.push({ t: t0, p: dp.at(t0, true) }); if (sp) sp.keys.push({ t: t0, p: sp.at(t0, true) });
  let tGt = null, holdEnd;
  const dur = r.uniform(0.12, 0.28);
  if (kind === "summon") {
    dp.to({ ...Y.POSE.open, roll: r.gauss(0.08), pitch: r.gauss(0.08) }, dur, t0).wait(0.8); holdEnd = dp.end; dp.to(Y.READY, 0.25).wait(0.4);
    const formed = firstTime([dp], t0, t0 + dur + 0.2, ([h]) => h.maxCurl <= 0.2 && h.facing >= 0.9);
    tGt = formed === null ? null : formed + 0.3;                          // a held gesture: 0.3 s once formed
  } else if (kind === "capture") {
    dp.to(Y.POSE.pinch, dur, t0).wait(r.uniform(0.5, 0.8)); holdEnd = dp.end; dp.to(Y.READY, 0.2).wait(0.4);
    tGt = firstTime([dp], t0, t0 + dur + 0.1, ([h]) => h.pinchDist <= 0.12);
  } else if (kind === "freeze") {
    dp.to(Y.POSE.fist, dur + 0.05, t0).wait(0.7); holdEnd = dp.end; dp.to(Y.READY, 0.25).wait(0.4);
    tGt = firstTime([dp], t0, t0 + dur + 0.2, ([h]) => h.minCurl >= 0.75);
  } else if (kind === "spread" || kind === "compress") {
    const supFirst = r.chance(0.8), lead = r.uniform(0.05, 0.25), pd = r.uniform(0.15, 0.22);
    const ts = supFirst ? t0 : t0 + r.uniform(0.03, 0.15), td = supFirst ? t0 + lead : t0;
    sp.to(Y.POSE.pinch, pd, ts); dp.to(Y.POSE.pinch, pd, td);
    const tm = Math.max(sp.end, dp.end) + r.uniform(0.2, 0.35), ratio = kind === "spread" ? r.uniform(1.3, 1.6) : r.uniform(0.6, 0.75), md = r.uniform(0.4, 0.7);
    const c = (dStart.x + sStart.x) / 2, hd = (dStart.x - sStart.x) / 2;
    dp.wait(tm - dp.end); sp.wait(tm - sp.end);
    dp.to({ x: c + hd * ratio }, md, tm).wait(0.4); sp.to({ x: c - hd * ratio }, md, tm).wait(0.4); holdEnd = dp.end;
    dp.to(Y.READY, 0.2).wait(0.4); sp.to(Y.READY, 0.2).wait(0.4);
    const D0 = (() => { const a = truthOf(dp.at(tm)), b = truthOf(sp.at(tm)); return S.dist2(a.pinchPoint, b.pinchPoint); })();
    tGt = firstTime([dp, sp], tm, tm + md, ([a, b]) => { const q = S.dist2(a.pinchPoint, b.pinchPoint) / D0; return kind === "spread" ? q >= 1.1 : q <= 1 / 1.1; });
  } else if (kind === "scrub") {
    const ang = (r.chance(0.5) ? 1 : -1) * r.uniform(0.8, 1.4), md = r.uniform(0.4, 0.8), r0 = truthOf(dp.at(t0)).roll;
    dp.to({ roll: dStart.roll + ang }, md, t0).wait(0.3); holdEnd = dp.end; dp.to({ roll: dStart.roll }, 0.5).wait(0.4);
    tGt = firstTime([dp], t0, t0 + md, ([h]) => Math.abs(h.roll - r0) >= 25 * Math.PI / 180);
  } else if (kind === "portal") {
    const md = r.uniform(0.25, 0.45), s0 = truthOf(dp.at(t0)).scale;
    dp.to({ ...Y.POSE.open, roll: r.gauss(0.08), pitch: r.gauss(0.08) }, md * 0.5, t0);
    dp.to({ depth: dStart.depth * r.uniform(0.75, 0.85) }, md, t0).wait(0.3); holdEnd = dp.end; dp.to({ ...Y.READY, depth: dStart.depth }, 0.4).wait(0.4);
    tGt = firstTime([dp], t0, t0 + md, ([h]) => Math.log(h.scale / s0) >= 0.0953);
  } else if (kind === "reset") {
    const lead = r.uniform(0, 0.1);
    sp.to({ ...Y.POSE.open, roll: r.gauss(0.08), pitch: r.gauss(0.08) }, dur, t0).wait(1.2);
    dp.to({ ...Y.POSE.open, roll: r.gauss(0.08), pitch: r.gauss(0.08) }, dur, t0 + lead).wait(1.2 - lead); holdEnd = dp.end;
    dp.to(Y.READY, 0.25).wait(0.4); sp.to(Y.READY, 0.25).wait(0.4);
    const formed = firstTime([dp, sp], t0, t0 + dur + 0.3, ([a, b]) => a.maxCurl <= 0.2 && a.facing >= 0.9 && b.maxCurl <= 0.2 && b.facing >= 0.9);
    tGt = formed === null ? null : formed + 0.25;
  }
  const duration = Math.max(dp.end, sp ? sp.end : 0);
  return { kind, paths: [dp, sp], duration, tGt, window: [t0 - 0.05, holdEnd + 0.1], t0 };
}

function gestureTrials(fps = CFG.fps, nTrials = CFG.trials, seedBase = 1000) {
  const lat = Object.fromEntries(NAMES.map(n => [n, Object.fromEntries(GESTURES.map(g => [g, []]))]));
  const prev = Object.fromEntries(GESTURES.map(g => [g, []]));       // C's first preview, where it came before the commit
  const conf = Object.fromEntries(NAMES.map(n => [n, Object.fromEntries(GESTURES.map(g => [g, Object.fromEntries([...GESTURES, "none"].map(x => [x, 0]))]))]));
  const missed = Object.fromEntries(NAMES.map(n => [n, Object.fromEntries(GESTURES.map(g => [g, 0]))]));
  const perTrial = [];
  for (const g of GESTURES) for (let i = 0; i < nTrials; i++) {
    const seed = seedBase + GESTURES.indexOf(g) * 1000 + i + CFG.seed * 100000, r = Y.rng(seed), T = trial(g, r);
    const first = Object.fromEntries(NAMES.map(n => [n, {}])); let firstPrev = null;
    run(T.paths, T.duration, { fps, seed, onFrame: out => {
      for (const n of NAMES) for (const e of out.controllers[n].events) {
        if ((e.type === "activate" || e.type === "promote") && e.t >= T.window[0] && e.t <= T.window[1]) first[n][e.action] ??= e.t;
        if (n === "C" && e.type === "preview" && e.action === g && e.t >= T.window[0] && e.t <= T.window[1]) firstPrev ??= e.t;
      }
    } });
    const row = { gesture: g, seed, tGt: T.tGt };
    for (const n of NAMES) {
      const got = Object.keys(first[n]);
      if (first[n][g] !== undefined && T.tGt !== null) lat[n][g].push(first[n][g] - T.tGt); else missed[n][g]++;
      if (!got.length) conf[n][g].none++;
      for (const a of got) conf[n][g][a]++;
      row[n] = first[n][g] !== undefined && T.tGt !== null ? first[n][g] - T.tGt : null;
    }
    if (T.tGt !== null) { const c = first.C[g]; const p = firstPrev !== null && (c === undefined || firstPrev < c) ? firstPrev : c; if (p !== undefined && p !== null) prev[g].push(p - T.tGt); }
    perTrial.push(row);
  }
  return { lat, prev, conf, missed, perTrial };
}

// ---------------------------------------------------------------- idle motion: typing, fidgeting, scratching
function idleEpisode(kind, r, dur) {
  const D = CFG.dominant;
  if (kind === "typing") {      // both hands at the bottom of the frame, palms down, fingers tapping
    const mk = (label, x) => {
      const p = new Y.Path(label, { label, x, y: r.uniform(0.88, 1.0), depth: r.uniform(0.55, 0.75), curl: [0.3, 0.35, 0.35, 0.4, 0.45], pinch: 0, spread: 0.4,
                                    roll: r.gauss(0.2), pitch: r.uniform(1.3, 1.6), turn: r.gauss(0.15) }, r, { drift: 0.006 });
      let t = 0;
      while (t < dur) {
        const f = r.int(1, 4), c = [0.3, 0.35, 0.35, 0.4, 0.45]; const hit = [...c]; hit[f] = 0.75;
        const gap = r.uniform(0.12, 0.45); p.to({ curl: hit }, 0.06, t + gap); p.to({ curl: c }, 0.07); t = p.end;
        if (r.chance(0.08)) { p.to({ x: x + r.uniform(-0.04, 0.04), y: r.uniform(0.86, 1.02) }, r.uniform(0.15, 0.3)); t = p.end; }
      }
      return p;
    };
    return [mk(D, D === "Right" ? r.uniform(0.58, 0.7) : r.uniform(0.3, 0.42)), mk(SUP, SUP === "Right" ? r.uniform(0.58, 0.7) : r.uniform(0.3, 0.42))];
  }
  if (kind === "fidgeting") {   // one hand, in the zone, never still for long: curls wander, fingers rub, the wrist turns
    const label = r.chance(0.6) ? D : SUP, c = zoneCentre();
    const p = new Y.Path(label, { label, x: c[0] + r.uniform(-0.15, 0.15), y: c[1] + r.uniform(-0.1, 0.15), depth: r.uniform(0.45, 0.8), curl: [0.3, 0.3, 0.4, 0.45, 0.5],
                                  pinch: 0, spread: 0.5, roll: r.uniform(0.3, 1.6) * (r.chance(0.5) ? 1 : -1), pitch: r.uniform(0.2, 1.1), turn: r.gauss(0.4) }, r, { drift: 0.01 });
    let t = 0;
    while (t < dur) {
      const e = r.next(), at = t + r.uniform(0.1, 0.6);
      if (e < 0.3) p.to({ curl: Array.from({ length: 5 }, () => r.uniform(0.1, 0.8)) }, r.uniform(0.2, 0.6), at);
      else if (e < 0.45) { const n = r.int(2, 5); let tt = at; for (let k = 0; k < n; k++) { p.to({ pinch: r.uniform(0.35, 0.85) }, r.uniform(0.1, 0.25), tt); p.to({ pinch: r.uniform(0, 0.3) }, r.uniform(0.1, 0.25)); tt = p.end; } }
      else if (e < 0.5) { p.to({ pinch: 1 }, r.uniform(0.12, 0.25), at); p.wait(r.uniform(0.05, 0.3)); p.to({ pinch: 0 }, 0.2); }       // fingertips meet
      else if (e < 0.62) p.to({ roll: r.uniform(-1.6, 1.6), pitch: r.uniform(0, 1.2) }, r.uniform(0.3, 0.8), at);                      // the wrist turns
      else if (e < 0.7) { p.to({ ...Y.POSE.open, roll: r.uniform(-1.2, 1.2) }, r.uniform(0.2, 0.4), at); p.wait(r.uniform(0.05, 0.25)); }   // the hand opens (and moves on)
      else if (e < 0.78) { p.to({ curl: [0.7, 0.85, 0.9, 0.9, 0.9] }, r.uniform(0.2, 0.4), at); p.wait(r.uniform(0.2, 1.2)); }            // a loose fist
      else if (e < 0.92) p.to({ x: c[0] + r.uniform(-0.2, 0.2), y: c[1] + r.uniform(-0.15, 0.2), depth: r.uniform(0.45, 0.8) }, r.uniform(0.3, 0.7), at);
      else p.wait(r.uniform(0.2, 0.6));
      t = p.end;
    }
    return [p];
  }
  // scratching: a hand goes up to the face, palm toward it, fingers working fast, then down again
  const label = r.chance(0.6) ? D : SUP;
  const p = new Y.Path(label, { label, x: r.uniform(0.4, 0.6), y: 1.12, depth: r.uniform(0.5, 0.62), curl: [0.4, 0.4, 0.45, 0.5, 0.5], pinch: 0, spread: 0.4,
                                roll: r.uniform(2.4, 3.1) * (r.chance(0.5) ? 1 : -1), pitch: r.uniform(-0.3, 0.3), turn: r.gauss(0.3) }, r);
  p.to({ y: r.uniform(0.12, 0.32) }, r.uniform(0.3, 0.5), 0.1);
  const f = r.uniform(3, 6); let t = p.end; const tEnd = Math.max(t + 1, dur - 0.6);
  while (t < tEnd) { p.to({ curl: [0.4, 0.8, 0.85, 0.85, 0.85] }, 0.5 / f, t); p.to({ curl: [0.4, 0.3, 0.35, 0.4, 0.4] }, 0.5 / f); t = p.end; }
  p.to({ y: 1.15 }, 0.4);
  return [p];
}
function idle(minutes, seedBase = 5000) {
  const total = minutes * 60, kinds = ["typing", "fidgeting", "scratching"], per = {};
  for (const k of kinds) per[k] = { seconds: 0, commits: Object.fromEntries(NAMES.map(n => [n, 0])), previews: 0, executes: 0, arms: Object.fromEntries(NAMES.map(n => [n, 0])),
                                    byAction: Object.fromEntries(NAMES.map(n => [n, {}])) };
  let t = 0, i = 0;
  while (t < total) {
    const kind = kinds[i % 3], seed = seedBase + i + CFG.seed * 100000, r = Y.rng(seed), dur = kind === "scratching" ? r.uniform(3, 7) : r.uniform(15, 40);
    const paths = idleEpisode(kind, r, dur), end = Math.max(...paths.map(p => p.end)) + 0.3;
    run(paths, end, { seed, onFrame: out => {
      for (const n of NAMES) for (const e of out.controllers[n].events) {
        if (e.type === "activate" || e.type === "promote") {
          if (e.action === "reset") per[kind].arms[n]++; else { per[kind].commits[n]++; per[kind].byAction[n][e.action] = (per[kind].byAction[n][e.action] || 0) + 1; }
        }
        if (e.type === "execute") per[kind].executes++;
        if (n === "C" && e.type === "preview") per[kind].previews++;
      }
    } });
    per[kind].seconds += end; t += end; i++;
  }
  const out = { minutes: +(t / 60).toFixed(1), byKind: per, rate: {} };
  for (const n of NAMES) {
    const k = kinds.reduce((s, x) => s + per[x].commits[n], 0), sec = kinds.reduce((s, x) => s + per[x].seconds, 0);
    out.rate[n] = { commits: k, per30min: k / sec * 1800, upper95per30min: poissonUpper(k) / sec * 1800,
                    resetArms: kinds.reduce((s, x) => s + per[x].arms[n], 0) };
  }
  out.rate.C.previews = kinds.reduce((s, x) => s + per[x].previews, 0);
  out.rate.C.previewsPer30min = out.rate.C.previews / (t) * 1800;
  out.executes = kinds.reduce((s, x) => s + per[x].executes, 0);
  return out;
}

// ---------------------------------------------------------------- held: stationary jitter, a move and stop, a dropout
// held trials: the hand's own drift is off (a physiological tremor of 0.0004 image widths stays), so "still" is still
function heldTrial(r, extend) {
  const D = CFG.dominant, start = readyHand(D, r);
  const p = entering(D, r, start, r.uniform(0.5, 0.8), { drift: 0 }); const t0 = p.end;
  p.to(Y.POSE.pinch, 0.18, t0).wait(0.5);
  return { p, tPinch: t0, ...extend(p) };
}
function stillness(n) {
  const obj = Object.fromEntries(NAMES.map(k => [k, []])), raw = [], cursor = Object.fromEntries(NAMES.map(k => [k, []]));
  for (let i = 0; i < n; i++) {
    const seed = 7000 + i + CFG.seed * 100000, r = Y.rng(seed);
    const T = heldTrial(r, p => { const a = p.end; p.wait(3); return { from: a + 0.5, to: a + 3 }; });
    const series = Object.fromEntries(NAMES.map(k => [k, []])), rs = [];
    const eng = engineFor();
    run([T.p], T.p.end, { seed, eng, onFrame: (out, fr) => {
      if (out.t < T.from || out.t > T.to) return;
      for (const k of NAMES) if (out.controllers[k].active.capture) series[k].push(out.controllers[k].object.pos);
      const h = fr.hands[0]; if (h) rs.push(eng.toScreen(S.aimOf(iso(h.lm))));      // the tracker's own aim point, every frame
    } });
    const dev = pts => { if (pts.length < 10) return []; const m = [pts.reduce((s, q) => s + q[0], 0) / pts.length, pts.reduce((s, q) => s + q[1], 0) / pts.length]; return pts.map(q => Math.hypot(q[0] - m[0], q[1] - m[1])); };
    for (const k of NAMES) obj[k].push(...dev(series[k]));
    raw.push(...dev(rs));
    void cursor;
  }
  return { rawRmsPx: rms(raw), rawMedianPx: pct(raw, 50), objectMedianPx: Object.fromEntries(NAMES.map(k => [k, pct(obj[k], 50)])), objectRmsPx: Object.fromEntries(NAMES.map(k => [k, rms(obj[k])])), samples: raw.length };
}
// A held object moved 0.2 image widths along a minimum-jerk reach, then stopped: how far behind the hand (time and
// pixels) it runs, and how far past where it settles it goes. The "hand" truth is the noise-free aim point.
function reaches(n, durations = [0.25, 0.5, 1.0]) {
  const res = {};
  for (const md of durations) {
    const lag = Object.fromEntries(NAMES.map(k => [k, []])), behind = Object.fromEntries(NAMES.map(k => [k, []])), over = Object.fromEntries(NAMES.map(k => [k, []])), overPct = Object.fromEntries(NAMES.map(k => [k, []]));
    for (let i = 0; i < n; i++) {
      const seed = 8000 + i + Math.round(md * 1000) + CFG.seed * 100000, r = Y.rng(seed), dir = r.chance(0.5) ? 1 : -1;
      let tm = 0, x0 = 0;
      const T = heldTrial(r, p => { tm = p.end; x0 = p.at(tm, true).x; p.to({ x: x0 + dir * 0.2 }, md, tm).wait(1.2); return {}; });
      const eng = engineFor();
      const truthPx = t => { const a = S.aimOf(iso(Y.landmarks(T.p.at(t)))); return eng.toScreen(a); };
      const p0 = truthPx(tm), p1 = truthPx(tm + md + 1.2), dist = Math.hypot(p1[0] - p0[0], p1[1] - p0[1]);
      const along = q => ((q[0] - p0[0]) * (p1[0] - p0[0]) + (q[1] - p0[1]) * (p1[1] - p0[1])) / dist;
      const traj = Object.fromEntries(NAMES.map(k => [k, []]));
      run([T.p], T.p.end, { seed, eng, onFrame: (out, fr, poses, ft) => {
        if (ft.capture < tm - 0.1) return;
        for (const k of NAMES) if (out.controllers[k].active.capture) traj[k].push([ft.capture, along(out.controllers[k].object.pos), out.t]);
      } });
      // the truth along the path, finely, to find when the hand was where the object is (the time shift)
      const fine = []; for (let t = tm; t <= tm + md; t += 0.001) fine.push([t, along(truthPx(t))]);
      for (const k of NAMES) {
        const tr = traj[k]; if (tr.length < 5) continue;
        const startAt = tr.find(q => q[0] >= tm - 0.05); if (!startAt) continue;
        const base = startAt[1];
        for (const [, a, tDeliver] of tr) {
          const u = (a - base) / dist; if (u < 0.05 || u > 0.95) continue;
          const hit = fine.find(q => (q[1] - fine[0][1]) / dist >= u); if (hit && tDeliver <= tm + md) lag[k].push(tDeliver - hit[0]);
        }
        for (const [tc, a] of tr) if (tc > tm + 0.1 * md && tc < tm + 0.9 * md) behind[k].push(Math.abs(along(truthPx(tc)) - fine[0][1] - (a - base)));
        const settled = tr.filter(q => q[0] > tm + md + 0.9).map(q => q[1]);
        if (settled.length) { const fin = settled.reduce((s, v) => s + v, 0) / settled.length, mx = Math.max(...tr.map(q => q[1]));
          over[k].push(Math.max(0, mx - fin)); overPct[k].push(Math.max(0, mx - fin) / Math.max(1, fin - base) * 100); }
      }
    }
    res[`${Math.round(md * 1000)} ms`] = Object.fromEntries(NAMES.map(k => [k, { lagMsP50: pct(lag[k], 50) * 1000, lagMsP95: pct(lag[k], 95) * 1000,
      behindPxP50: pct(behind[k], 50), overshootPxMax: over[k].length ? Math.max(...over[k]) : NaN, overshootPctP95: pct(overPct[k], 95) }]));
  }
  return res;
}
// A step: the held hand jumps 0.1 image widths at once; when does the object get 50% and 90% of the way?
function steps(n) {
  const t50 = Object.fromEntries(NAMES.map(k => [k, []])), t90 = Object.fromEntries(NAMES.map(k => [k, []]));
  for (let i = 0; i < n; i++) {
    const seed = 8500 + i + CFG.seed * 100000, r = Y.rng(seed); let tm = 0;
    const T = heldTrial(r, p => { tm = p.end + 0.3; const x = p.at(tm, true).x; p.wait(0.3); p.to({ x: x + 0.1 }, 0.001, tm).wait(1.0); return {}; });
    const pos = Object.fromEntries(NAMES.map(k => [k, []]));
    run([T.p], T.p.end, { seed, onFrame: (out, fr, poses, ft) => { for (const k of NAMES) if (out.controllers[k].active.capture) pos[k].push([ft.capture, out.controllers[k].object.pos[0], out.t]); } });
    for (const k of NAMES) {
      const before = pos[k].filter(q => q[0] < tm && q[0] > tm - 0.25), after = pos[k].filter(q => q[0] > tm + 0.8);
      if (!before.length || !after.length) continue;
      const a = before.reduce((s, q) => s + q[1], 0) / before.length, b = after.reduce((s, q) => s + q[1], 0) / after.length;
      const f = q => (q[1] - a) / (b - a);
      const h50 = pos[k].find(q => q[0] >= tm && f(q) >= 0.5), h90 = pos[k].find(q => q[0] >= tm && f(q) >= 0.9);
      if (h50) t50[k].push(h50[2] - tm); if (h90) t90[k].push(h90[2] - tm);
    }
  }
  return Object.fromEntries(NAMES.map(k => [k, { ms50P50: pct(t50[k], 50) * 1000, ms90P50: pct(t90[k], 50) * 1000, ms90P95: pct(t90[k], 95) * 1000 }]));
}
// The holding hand hidden for 0.15-0.5 s, back up to 0.02 image widths from where it went: from the first frame it is
// seen again to the first frame the object is held and tracking again.
function dropouts(n) {
  const times = Object.fromEntries(NAMES.map(k => [k, []])), lost = Object.fromEntries(NAMES.map(k => [k, 0]));
  for (let i = 0; i < n; i++) {
    const seed = 9000 + i + CFG.seed * 100000, r = Y.rng(seed); let h0 = 0, h1 = 0;
    const T = heldTrial(r, p => { h0 = p.end + 0.2; h1 = h0 + r.uniform(0.15, 0.5); const x = p.at(h0, true).x; p.wait(0.2); p.to({ x: x + r.uniform(-0.02, 0.02) }, h1 - h0, h0).wait(1); p.hide(h0, h1); return {}; });
    const back = Object.fromEntries(NAMES.map(k => [k, null])), held = Object.fromEntries(NAMES.map(k => [k, true]));
    let seenAt = null;
    run([T.p], T.p.end, { seed, onFrame: (out, fr, poses, ft) => {
      if (ft.capture >= h0 && ft.capture < h1) { for (const k of NAMES) if (!out.controllers[k].active.capture) held[k] = false; return; }
      if (ft.capture >= h1 && fr.hands.length && seenAt === null) seenAt = out.t;
      if (seenAt !== null) for (const k of NAMES) if (back[k] === null && out.controllers[k].active.capture && out.controllers[k].tracking) back[k] = out.t - seenAt;
    } });
    for (const k of NAMES) { if (back[k] !== null) times[k].push(back[k]); if (!held[k]) lost[k]++; }
  }
  return Object.fromEntries(NAMES.map(k => [k, { msP50: pct(times[k], 50) * 1000, msP95: pct(times[k], 95) * 1000, holdsLostDuringDropout: lost[k], trials: n }]));
}

// ---------------------------------------------------------------- target capture: a simulated person, closed loop
// Ten targets (radius 24 px) on a 1280 x 800 screen. The person reaches for one (minimum jerk; Fitts-like time; the
// endpoint off by a motor error), looks (180 ms reaction) at whether it is the one lit, corrects if not (up to four
// times), then pinches. Done when the controller captures it; a capture of another target counts as wrong.
function targetCapture(n) {
  const res = Object.fromEntries(NAMES.map(k => [k, { times: [], wrong: 0, timeouts: 0 }]));
  for (const name of NAMES) for (let i = 0; i < n; i++) {
    const seed = 9500 + i + CFG.seed * 100000, r = Y.rng(seed), targets = [];
    while (targets.length < 10) { const c = { id: targets.length, x: r.uniform(160, 1120), y: r.uniform(130, 670), r: 24 }; if (targets.every(o => Math.hypot(o.x - c.x, o.y - c.y) > 110)) targets.push(c); }
    const goal = targets[r.int(0, 9)], eng = engineFor([name]); eng.setTargets(targets);
    const D = CFG.dominant, start = readyHand(D, r), p = entering(D, r, start, 0.6);
    const off = (() => { const pose = p.at(p.end), a = S.aimOf(iso(Y.landmarks(pose))); return [a[0] - pose.x, a[1] - pose.y / Y.CAMERA.aspect]; })();
    const z = eng.sigCfg.zone, k = eng.gain * CFG.screen[0] / (2 * z.radius);
    const handFor = (px, py) => { const ax = z.center[0] + (px - CFG.screen[0] / 2) / k, ay = z.center[1] + (py - CFG.screen[1] / 2) / k; return { x: ax - off[0], y: (ay - off[1]) * Y.CAMERA.aspect }; };
    let phase = "reach", next = p.end, corrections = 0, tStart = p.end, done = null, lastLock = [];
    const aimAt = sigma => { const h = handFor(goal.x + r.gauss(sigma), goal.y + r.gauss(sigma)), here = p.at(next, true), d = Math.hypot((h.x - here.x) * k, (h.y - here.y) * k / Y.CAMERA.aspect);
      const mt = 0.2 + 0.1 * Math.log2(d / (2 * goal.r) + 1); p.to(h, mt, next); next = p.end + 0.18; };
    aimAt(goal.r * 0.6);
    const r2 = Y.rng(seed + 1), tr = new Y.Tracker(noise(), seed * 31 + 5), dt = 1 / CFG.fps;
    for (let t = 0; t < tStart + 6 && done === null; t += dt) {
      const ft = t + r2.gauss(noise().frameJitter);
      const fr = tr.sample(ft, [p.at(ft)]); fr.t = ft + CFG.latency;
      const out = eng.process(fr), c = out.controllers[name];
      lastLock.push([ft, c.lock]); while (lastLock.length > 2 && lastLock[1][0] <= ft - 0.18) lastLock.shift();
      for (const e of c.events) if ((e.type === "activate" || e.type === "promote") && e.action === "capture") {
        if (e.target === goal.id) done = out.t - tStart; else { res[name].wrong++; done = -1; }
      }
      if (done !== null) break;
      if (ft >= next && phase !== "pinched") {
        const seen = lastLock[0][1];                    // what the person saw, a reaction time ago
        if (seen === goal.id || corrections >= 4) { p.to(Y.POSE.pinch, 0.18, ft); phase = "pinched"; next = Infinity; }
        else { corrections++; aimAt(goal.r * 0.3); }
      }
    }
    if (done === null) res[name].timeouts++; else if (done >= 0) res[name].times.push(done);
  }
  return Object.fromEntries(NAMES.map(k => [k, { msP50: pct(res[k].times, 50) * 1000, msP95: pct(res[k].times, 95) * 1000, captured: res[k].times.length,
                                                 wrong: res[k].wrong, timeouts: res[k].timeouts, trials: n }]));
}

// ---------------------------------------------------------------- accident probes (the design inspection's, reproduced)
function commitsIn(outs, name, filter = () => true) { return outs.flatMap(o => o.controllers[name].events).filter(e => (e.type === "activate" || e.type === "promote") && filter(e)); }
function probes() {
  const res = {};
  // P1: a closed hand carried across the frame at 0.6 image widths a second (a mug, a reach across)
  { const r = Y.rng(41), outs = [], p = new Y.Path(CFG.dominant, { label: CFG.dominant, x: 0.95, y: 0.6, depth: 0.6, ...Y.POSE.fist, roll: 0.3, pitch: 0.3 }, r);
    p.to({ x: 0.05 }, 0.9 / 0.6).wait(0.3);
    run([p], p.end, { seed: 41, onFrame: o => outs.push(o) });
    res["closed hand carried across the frame (0.6 widths/s)"] = Object.fromEntries(NAMES.map(n => [n, { commits: commitsIn(outs, n).length,
      objectMovedPx: Math.hypot(outs.at(-1).controllers[n].object.pos[0] - 640, outs.at(-1).controllers[n].object.pos[1] - 400) }])); }
  // P2: the user holds a capture still; a bystander's closed hand comes into view beside it and moves
  { const r = Y.rng(42), outs = [], user = entering(CFG.dominant, r, readyHand(CFG.dominant, r, { x: 0.62, y: 0.55, depth: 0.58 }), 0.6);
    const t0 = user.end; user.to(Y.POSE.pinch, 0.18, t0).wait(3);
    const by = new Y.Path(SUP, { label: SUP, x: 0.3, y: 0.42, depth: 0.7, ...Y.POSE.fist, roll: 0.4, pitch: 0.2 }, r); by.hide(0, t0 + 1);
    by.wait(t0 + 1).to({ x: 0.15, y: 0.47 }, 1.0, t0 + 1).to({ x: 0.22, y: 0.4 }, 0.8);
    let scale0 = null, pos0 = null;
    run([user, by], user.end, { seed: 42, onFrame: o => { outs.push(o); if (o.t >= t0 + 0.9 && scale0 === null) { scale0 = Object.fromEntries(NAMES.map(n => [n, o.controllers[n].object.scale])); pos0 = Object.fromEntries(NAMES.map(n => [n, [...o.controllers[n].object.pos]])); } } });
    const late = outs.filter(o => o.t > t0 + 1);
    res["a bystander's fist joins while the user holds still"] = Object.fromEntries(NAMES.map(n => [n, {
      commitsAfterItAppears: commitsIn(late, n).length, captureKept: late.every(o => o.controllers[n].active.capture),
      scaleChangePct: (late.at(-1).controllers[n].object.scale / scale0[n] - 1) * 100,
      objectMovedPx: Math.hypot(late.at(-1).controllers[n].object.pos[0] - pos0[n][0], late.at(-1).controllers[n].object.pos[1] - pos0[n][1]) }])); }
  // P3: pointing at a record for 60 s; now and then (about every 3 s) the thumb meets the index for 1, 2 or 3 frames
  for (const L of [1, 2, 3]) {
    const r = Y.rng(43 + L), outs = [], start = { ...readyHand(CFG.dominant, r), ...Y.POSE.point, roll: 0.2, pitch: 0.3 };
    const p = entering(CFG.dominant, r, start, 60);
    let left = 0, bursts = 0; const fr = Y.rng(99 + L);
    const eng = engineFor(); eng.setTargets([{ id: 7, x: 640, y: 400, r: 400 }]);        // the record is under the finger, always
    run([p], p.end, { seed: 43 + L, eng, override: (t, poses) => {
      if (t < 1) return poses;
      if (left <= 0 && fr.chance(1 / (3 * CFG.fps))) { left = L; bursts++; }
      if (left-- > 0) return poses.map(h => ({ ...h, pinch: 0.85 }));                 // thumb to about 0.2 hand scales of the index tip
      return poses;
    }, onFrame: o => outs.push(o) });
    res[`pointing at a record, ${L}-frame near-pinch bursts, 60 s`] = { bursts, ...Object.fromEntries(NAMES.map(n => [n, { captures: commitsIn(outs, n, e => e.action === "capture").length,
      commits: commitsIn(outs, n).length, what: [...new Set(commitsIn(outs, n).map(e => e.action))].join(" "), previews: outs.flatMap(o => o.controllers[n].events).filter(e => e.type === "preview").length }])) };
  }
  // P4: two open palms held still for 1.5 s (stretching, talking with the hands), no confirm
  { const r = Y.rng(45), outs = [], c = zoneCentre();
    const a = entering(CFG.dominant, r, { ...readyHand(CFG.dominant, r, { x: c[0] + 0.15, y: c[1] }), ...Y.POSE.open, roll: 0, pitch: 0 }, 1.5);
    const b = entering(SUP, r, { ...readyHand(SUP, r, { x: c[0] - 0.15, y: c[1] }), ...Y.POSE.open, roll: 0, pitch: 0 }, 1.5);
    run([a, b], Math.max(a.end, b.end) + 0.5, { seed: 45, onFrame: o => outs.push(o) });
    res["two open palms held 1.5 s, no confirm"] = Object.fromEntries(NAMES.map(n => [n, {
      executes: outs.flatMap(o => o.controllers[n].events).filter(e => e.type === "execute").length,
      resetArmed: commitsIn(outs, n, e => e.action === "reset").length, otherCommits: commitsIn(outs, n, e => e.action !== "reset").length }])); }
  return res;
}

// ---------------------------------------------------------------- the same decisions at 15, 30 and 60 frames a second
function rateAgreement() {
  const by = {}, noisy = {};
  for (const fps of CFG.rates) {             // with the tracker's noise: each rate's own latency
    const G = gestureTrials(fps, CFG.rateTrials, 20000);
    noisy[fps] = Object.fromEntries(NAMES.map(n => { const all = GESTURES.flatMap(g => G.lat[n][g]); return [n, { p50: pct(all, 50) * 1000, p95: pct(all, 95) * 1000,
      missed: GESTURES.reduce((s, g) => s + G.missed[n][g], 0) }]; }));
  }
  NOISE_OVERRIDE = Y.NOISE.none;             // without it: the same hands, so any difference is the frame rate's
  for (const fps of CFG.rates) by[fps] = gestureTrials(fps, CFG.rateTrials, 20000).perTrial;
  NOISE_OVERRIDE = null;
  const rows = by[CFG.rates[0]].map((_, i) => CFG.rates.map(f => by[f][i]));
  const out = {};
  for (const n of NAMES) {
    let same = 0, both = 0, worst = 0;
    for (const rs of rows) {
      const v = rs.map(x => x[n]), fired = v.map(x => x !== null);
      if (fired.every(Boolean)) { both++; const spread = Math.max(...v) - Math.min(...v); worst = Math.max(worst, spread); if (spread <= 1 / Math.min(...CFG.rates) + 1e-9) same++; }
      else if (fired.every(x => !x)) same++;
    }
    out[n] = { trials: rows.length, sameDecisionWithinOneSlowFrame: same, firedAtAllRates: both, worstSpreadMs: worst * 1000 };
  }
  return { noiseFree: out, withNoise: noisy, note: "noise-free: identical hands at each rate; with noise: each rate's own latency (ms)" };
}

// ---------------------------------------------------------------- a recording, replayed (descriptive only)
function replay(file) {
  const rec = JSON.parse(readFileSync(file, "utf8")), F = rec.frames || [];
  const eng = engineFor(), counts = Object.fromEntries(NAMES.map(n => [n, {}])), intents = {}, conf = [], gaps = [];
  let prev = null;
  for (const f of F) {
    const o = eng.process(f);
    if (prev !== null) gaps.push((f.t - prev) * 1000); prev = f.t;
    for (const n of NAMES) for (const e of o.controllers[n].events) if (e.type === "activate" || e.type === "promote") counts[n][e.action] = (counts[n][e.action] || 0) + 1;
    intents[o.intent.committed] = (intents[o.intent.committed] || 0) + 1;
    for (const h of f.hands || []) conf.push(h.score ?? 1);
  }
  return { file: basename(file), format: rec.format || "unknown", frames: F.length, seconds: F.length ? F.at(-1).t - F[0].t : 0,
           frameIntervalMs: { p50: pct(gaps, 50), p95: pct(gaps, 95) }, trackerScore: { p50: pct(conf, 50), p05: pct(conf, 5) },
           activations: counts, committedIntentFrames: intents, note: "descriptive: a recording has no ground truth" };
}
function writeRecording(file) {
  const r = Y.rng(77), T = trial("capture", r), frames = [];
  run(T.paths, T.duration, { seed: 77, onFrame: (o, fr) => frames.push({ t: fr.t, hands: fr.hands.map(({ label, score, lm }) => ({ label, score, lm })) }) });
  writeFileSync(file, JSON.stringify({ format: "mayank-hands/1", synthetic: true, note: "SIMULATED hands from the Third Eye lab, not a person", frames }));
  return frames.length;
}

// ---------------------------------------------------------------- --trace <gesture> [--seed n]: one trial, frame by frame
if (opt("--trace")) {
  const g = opt("--trace"), seed = 1000 + GESTURES.indexOf(g) * 1000 + Number(opt("--i", 0)) + CFG.seed * 100000, T = trial(g, Y.rng(seed));
  console.log(`trace ${g} seed ${seed}: tGt ${T.tGt?.toFixed(3)} window ${T.window.map(v => v.toFixed(2))}`);
  run(T.paths, T.duration, { seed, onFrame: (o, fr, poses, ft) => {
    if (ft.capture < T.t0 - 0.3 || ft.capture > T.window[1]) return;
    const h = o.hands[CFG.dominant], e = o.gestures.evidence, sc = o.gestures.scores;
    const ev = NAMES.flatMap(n => o.controllers[n].events.map(x => `${n}:${x.type}:${x.action}`)).concat(o.gestures.events.map(x => `g:${x.type}:${x.gesture}`));
    console.log(`${(o.t - (T.tGt ?? 0)).toFixed(3).padStart(7)} eng ${+o.gestures.engaged.dominant}${+o.gestures.engaged.support} conf ${h && h.present ? h.confidence.toFixed(2) : "-"} ` +
      `curl ${h && h.present ? h.curl.map(c => c.toFixed(2)).join(",") : "-"} face ${h && h.present ? h.facing.toFixed(2) : "-"} sp ${h && h.present ? h.speedHS.toFixed(2) : "-"} ` +
      `sr ${h && h.present ? h.sizeRate.toFixed(2) : "-"} pinch ${h && h.present ? h.pinch.toFixed(2) : "-"} roll ${h && h.present ? h.roll.toFixed(2) : "-"} | ` +
      `${GESTURES.filter(x => e[x] > 0.05 || sc[x] > 0.05).map(x => `${x} ${sc[x].toFixed(2)}/${e[x].toFixed(2)}`).join(" ")} | idle ${o.intent.posterior.idle.toFixed(2)} ${o.intent.committed} ${ev.join(" ")}`);
  } });
  process.exit(0);
}

// ---------------------------------------------------------------- run it all
const t0 = Date.now(), R = { label: "SIMULATED", version: VERSION, config: { ...CFG, noiseModel: noise() } };
if (opt("--write-recording")) R.wroteRecording = { file: basename(opt("--write-recording")), frames: writeRecording(opt("--write-recording")) };
const G = gestureTrials();
R.latency = Object.fromEntries(NAMES.map(n => { const all = GESTURES.flatMap(g => G.lat[n][g]), fast = GESTURES.filter(g => g !== "reset").flatMap(g => G.lat[n][g]);
  return [n, { allMsP50: pct(all, 50) * 1000, allMsP95: pct(all, 95) * 1000, exceptResetMsP95: pct(fast, 95) * 1000,
               framesP95: pct(all, 95) * CFG.fps, perGesture: Object.fromEntries(GESTURES.map(g => [g, { p50: pct(G.lat[n][g], 50) * 1000, p95: pct(G.lat[n][g], 95) * 1000, n: G.lat[n][g].length, missed: G.missed[n][g] }])) }]; }));
R.latency.C.firstResponseIncludingPreviewMsP95 = pct(GESTURES.flatMap(g => G.prev[g]), 95) * 1000;
R.confusion = G.conf;
R.trials = G.perTrial;
R.idle = idle(CFG.idleMinutes);
R.stillness = stillness(SMALL ? 3 : 12);
R.reaches = reaches(SMALL ? 3 : 10);
R.steps = steps(SMALL ? 3 : 10);
R.dropouts = dropouts(SMALL ? 4 : 30);
R.targetCapture = targetCapture(SMALL ? 4 : 30);
R.probes = probes();
R.rates = rateAgreement();
if (opt("--recording")) R.recording = replay(opt("--recording"));
R.seconds = (Date.now() - t0) / 1000;

// ---------------------------------------------------------------- the table
const f1 = v => (v === undefined || v === null || Number.isNaN(v) ? "-" : Math.abs(v) >= 100 ? v.toFixed(0) : Math.abs(v) >= 10 ? v.toFixed(1) : v.toFixed(2));
const row = (name, get) => `${name.padEnd(58)}${NAMES.map(n => f1(get(n)).padStart(10)).join("")}`;
const L = [];
L.push(`THIRD EYE LAB · SIMULATED (synthetic hands, modelled tracker faults; no camera, no person)`);
L.push(`${CFG.fps} fps · noise x${CFG.noise} · injected latency ${CFG.latency * 1000} ms · ${CFG.trials} trials per gesture · ${R.idle.minutes} min idle · seed ${CFG.seed}`);
L.push("");
L.push(`${"".padEnd(58)}${NAMES.map(n => n.padStart(10)).join("")}`);
L.push(row("activation latency, all gestures, p50 (ms)", n => R.latency[n].allMsP50));
L.push(row("activation latency, all gestures, p95 (ms)", n => R.latency[n].allMsP95));
L.push(row("activation latency, all but reset, p95 (ms)", n => R.latency[n].exceptResetMsP95));
L.push(row("activation latency, all gestures, p95 (frames)", n => R.latency[n].framesP95));
L.push(row("gestures missed (of " + CFG.trials * GESTURES.length + ")", n => GESTURES.reduce((s, g) => s + G.missed[n][g], 0)));
L.push(row("false activations per 30 min idle (commits)", n => R.idle.rate[n].per30min));
L.push(row("  95% upper bound", n => R.idle.rate[n].upper95per30min));
L.push(row("  reset armed in idle (reversible; executed: " + R.idle.executes + ")", n => R.idle.rate[n].resetArms));
L.push(row("stationary jitter, held object RMS (px; raw " + f1(R.stillness.rawRmsPx) + ")", n => R.stillness.objectRmsPx[n]));
for (const [k, v] of Object.entries(R.reaches)) {
  L.push(row(`reach ${k}: lag behind the hand p50 (ms)`, n => v[n].lagMsP50));
  L.push(row(`reach ${k}: overshoot max (px)`, n => v[n].overshootPxMax));
}
L.push(row("step 0.1 widths: 90% of the way, p50 (ms)", n => R.steps[n].ms90P50));
L.push(row("reacquisition after a 0.15-0.5 s dropout, p95 (ms)", n => R.dropouts[n].msP95));
L.push(row("  holds lost during the dropout (of " + R.dropouts.A.trials + ")", n => R.dropouts[n].holdsLostDuringDropout));
L.push(row("target capture time p50 (ms)", n => R.targetCapture[n].msP50));
L.push(row("target capture time p95 (ms)", n => R.targetCapture[n].msP95));
L.push(row("  wrong target / timed out (of " + R.targetCapture.A.trials + ")", n => R.targetCapture[n].wrong * 1000 + R.targetCapture[n].timeouts));
L.push("  (wrong x1000 + timeouts)");
L.push("");
L.push("per gesture, latency p95 (ms) / missed:");
for (const g of GESTURES) L.push(`  ${g.padEnd(10)}${NAMES.map(n => `${n} ${f1(R.latency[n].perGesture[g].p95)}/${R.latency[n].perGesture[g].missed}`.padStart(16)).join("")}`);
L.push(`  C's first response including previews, all gestures, p95: ${f1(R.latency.C.firstResponseIncludingPreviewMsP95)} ms; C previews in idle: ${R.idle.rate.C.previews}`);
L.push("");
L.push("idle commits by kind (A / B / C):");
for (const [k, v] of Object.entries(R.idle.byKind)) L.push(`  ${k.padEnd(11)} ${(v.seconds / 60).toFixed(1)} min: ${NAMES.map(n => v.commits[n]).join(" / ")}   ${NAMES.map(n => JSON.stringify(v.byAction[n])).join(" ")}`);
L.push("");
L.push("confusion (rows: performed; columns: activated, multi-label), controller C:");
L.push(`  ${"".padEnd(10)}${[...GESTURES, "none"].map(g => g.slice(0, 8).padStart(9)).join("")}`);
for (const g of GESTURES) L.push(`  ${g.padEnd(10)}${[...GESTURES, "none"].map(x => String(R.confusion.C[g][x]).padStart(9)).join("")}`);
L.push("");
L.push("accident probes (commits must be 0):");
for (const [k, v] of Object.entries(R.probes)) L.push(`  ${k}: ${JSON.stringify(v)}`);
L.push("");
L.push(`15/30/60 fps, noise-free hands: same decision, activation times within one 15 fps frame (67 ms): ${NAMES.map(n => `${n} ${R.rates.noiseFree[n].sameDecisionWithinOneSlowFrame}/${R.rates.noiseFree[n].trials} (worst spread ${f1(R.rates.noiseFree[n].worstSpreadMs)} ms)`).join(" · ")}`);
for (const f of CFG.rates) L.push(`  ${String(f).padStart(2)} fps with noise, latency p50/p95 ms (missed): ${NAMES.map(n => `${n} ${f1(R.rates.withNoise[f][n].p50)}/${f1(R.rates.withNoise[f][n].p95)} (${R.rates.withNoise[f][n].missed})`).join(" · ")}`);
if (R.recording) L.push(`\nrecording ${R.recording.file}: ${JSON.stringify(R.recording)}`);
L.push(`\nSIMULATED · ${R.seconds.toFixed(1)} s`);
console.log(L.join("\n"));
if (opt("--json")) writeFileSync(opt("--json"), JSON.stringify(R, null, 1));
