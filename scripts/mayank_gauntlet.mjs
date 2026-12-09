// The MAYANK interaction gauntlet: the spatial brief's twenty tests and its quantitative targets, run on the real hand
// engine (src/pcim/dashboard/mayank-hands.js, with the renderer's own camera from mayank-gl.js) fed synthetic hands that
// carry the tracker's jitter, through the page's hooks and easing; and, given a built page, in the real page. Where a
// test has a distribution it reports the median, p95 and p99, and it names every target it misses. A test that needs a
// person, a camera or particular hardware is listed as such and never counted as passed.
//
//   node scripts/mayank_gauntlet.mjs                           the engine tests (node only)
//   node scripts/mayank_gauntlet.mjs --recording hands.json    and figures from a real recording (the "record hands" button)
//   PLAYWRIGHT_CORE=/path/to/node_modules/playwright-core node scripts/mayank_gauntlet.mjs --page http://127.0.0.1:8899
//                                                              and the in-page tests, on a build from scripts/mayank_static.py
//   --json   the same as JSON      --jitter 0.003   the tracker's noise      --seconds 60   how long the still tests last
//   --tune '{"smooth":0.2}'        the engine with a person's settings (the "tune hands" panel's), on the same trajectories
//
// Copyright The ALTER authors. Synthetic hands and demonstration data only: nothing here reads a person's records.
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import { createRequire } from "node:module";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
const load = f => import("data:text/javascript;base64," + readFileSync(join(ROOT, "src/pcim/dashboard", f)).toString("base64"));
const { CameraHands, formGoal, FORM_CONTROL } = await load("mayank-hands.js");
const { Camera } = await load("mayank-gl.js");

const args = process.argv.slice(2), opt = k => { const i = args.indexOf(k); return i >= 0 ? args[i + 1] : null; };
const JSON_OUT = args.includes("--json"), JIT = Number(opt("--jitter") ?? 0.003), SECS = Number(opt("--seconds") ?? 60);
const PAGE = opt("--page"), REC = opt("--recording"), TUNED = opt("--tune") ? JSON.parse(opt("--tune")) : null;

// ------------------------------------------------------------------ synthetic hands, as MediaPipe reports them
// (the same source runs in the page, for the in-page tests)
const HANDS_SRC = `
let seed = 1;
const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
const reseed = s => { seed = s; };
const gauss = s => s * Math.sqrt(-2 * Math.log(rnd() + 1e-12)) * Math.cos(2 * Math.PI * rnd());
// 21 landmarks of a hand at (cx, cy), scale s, in a pose; x, y in 0..1 of the mirrored image; each landmark jittered
function handLm(cx, cy, s, pose, j) {
  const P = Array.from({ length: 21 }, () => [cx, cy, 0]);
  const at = (i, x, y) => { P[i] = [cx + x * s + gauss(j), cy + y * s + gauss(j), 0]; };
  at(0, 0, 0.10);
  const cols = [-0.03, -0.01, 0.01, 0.03];
  [[5, 6, 7, 8], [9, 10, 11, 12], [13, 14, 15, 16], [17, 18, 19, 20]].forEach(([m, p, d, t], f) => {
    const x = cols[f]; at(m, x, 0);
    const curled = pose === "fist" || (pose === "point" && f > 0);
    if (pose === "pinch" && f === 0) { at(p, -0.03, -0.04); at(d, -0.045, -0.05); at(t, -0.055, -0.04); return; }
    if (curled) { at(p, x, -0.03); at(d, x, -0.01); at(t, x, 0.02); } else { at(p, x, -0.04); at(d, x, -0.07); at(t, x, -0.10); }
  });
  at(1, -0.04, 0.07); at(2, -0.06, 0.04);
  if (pose === "open") { at(3, -0.07, 0.02); at(4, -0.09, 0.0); }
  else if (pose === "pinch") { at(3, -0.065, 0.0); at(4, -0.055, -0.035); }
  else { at(3, -0.03, 0.0); at(4, 0.005, -0.025); }
  return P;
}
// where a pose puts the point that acts (the fingertip that points, between the pinching fingers), from the hand's centre
const ACTS = { point: [-0.03, -0.10], pinch: [-0.055, -0.0375], fist: [0, 0.02], open: [0, 0.02] };
`;
const { handLm, rnd, reseed, gauss } = await import("data:text/javascript;base64,"
  + Buffer.from(HANDS_SRC + "export { handLm, rnd, reseed, gauss, ACTS };").toString("base64"));
const HND = (label, x, pose = "fist", y = 0.5, s = 1, j = JIT) => ({ label, score: 0.95, lm: handLm(x, y, s, pose, j) });

// ------------------------------------------------------------------ the page's camera, as a model
const TH = Math.tan(0.31);
const copy = c => ({ theta: c.theta, phi: c.phi, radius: c.radius, target: [...c.target] });
function basis(c) {
  const s = Math.sin(c.phi), e = [c.target[0] + c.radius * s * Math.sin(c.theta), c.target[1] + c.radius * Math.cos(c.phi), c.target[2] + c.radius * s * Math.cos(c.theta)];
  return { e, f: c.target.map((v, i) => (v - e[i]) / c.radius), r: [Math.cos(c.theta), 0, -Math.sin(c.theta)],
           u: [-Math.sin(c.theta) * Math.cos(c.phi), Math.sin(c.phi), -Math.cos(c.theta) * Math.cos(c.phi)] };
}
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const screen = (c, W, H, P) => { const B = basis(c), d = P.map((v, i) => v - B.e[i]), z = dot(d, B.f);
  return [(dot(d, B.r) / (z * TH * W / H) + 1) / 2 * W, (1 - dot(d, B.u) / (z * TH)) / 2 * H]; };
const onPlane = (c, W, H, sx, sy, q = 1) => { const B = basis(c), nx = sx / W * 2 - 1, ny = 1 - sy / H * 2, z = c.radius * q;
  return B.e.map((e, i) => e + (B.f[i] + B.r[i] * nx * TH * (W / H) + B.u[i] * ny * TH) * z); };
const px = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);

// A world the engine drives through the page's own hooks (mayank-app.js: holdStart, holdTo, holdEnd and the settling
// after a let-go) and the renderer's Camera (eased toward the hand's goal at tau 0.05 s; spin decaying by 0.9 a frame),
// drawn at 60 frames a second.
function world({ form = "constellation", W = 1280, H = 800, gain = 1, q = null } = {}) {
  const cam = new Camera(); Object.assign(cam, { theta: 0.5, phi: 1.3, radius: 4, target: [0, 0, 0], auto: false });
  const S = { cam, goal: null, base: null, settle: 0, starts: [], ends: [], t: 0, W, H };
  const h = new CameraHands({
    size: () => [W, H], pick: () => -1, hovered: () => -1, hover: () => {}, select: () => {}, pullTo: () => {},
    expand: () => {}, putBack: () => {}, nextForm: () => {}, caption: () => {}, render: () => {}, preview: () => {},
    holdStart: ({ n, at, again }) => {
      S.starts.push({ n, again, t: S.t }); const from = again && S.goal ? S.goal : cam;
      S.base = { ...copy(from), W, H, tanHalf: TH, depth: q ? q * from.radius : null,
                 pivot: n === 2 ? onPlane(from, W, H, at[0] * W, at[1] * H, q || 1) : null };
      S.goal = copy(from); cam.vt = cam.vp = 0;
    },
    holdTo: m => { if (S.base) S.goal = formGoal(form, m, S.base, gain); },
    holdEnd: spin => { S.ends.push(spin); S.base = null; S.settle = S.t + 0.4; if (FORM_CONTROL[form] === "flat") spin = 0;
                       if (spin) { S.goal = null; cam.vt = spin; } },
  });
  if (TUNED) h.setTune(TUNED);
  const draw = dt => {                                   // one frame of the page: easeCamera, then the camera's own update
    const g = S.goal;
    if (g) {
      const e = 1 - Math.exp(-dt / h.follow);
      cam.theta += (g.theta - cam.theta) * e; cam.phi += (g.phi - cam.phi) * e; cam.radius += (g.radius - cam.radius) * e;
      cam.target = cam.target.map((v, i) => v + (g.target[i] - v) * e); cam.vt = cam.vp = 0;
      const off = Math.abs(g.theta - cam.theta) + Math.abs(g.phi - cam.phi) + Math.abs(Math.log(g.radius / cam.radius))
                + cam.target.reduce((s, v, i) => s + Math.abs(g.target[i] - v), 0);
      if (!S.base && (off < 1e-3 || S.t > S.settle)) S.goal = null;
    }
    cam.theta += cam.vt; cam.phi += cam.vp; cam.vt *= 0.9; cam.vp *= 0.9;
  };
  S.frame = hands => { h.process({ t: S.t, hands }); draw(1 / 60); draw(1 / 60); S.t += 1 / 30; };
  S.replay = f => { const dt = Math.max(0, Math.min(0.2, f.t - S.t)); S.t = f.t; h.process(f); const n = Math.max(1, Math.round(dt * 60)); for (let k = 0; k < n; k++) draw(dt / n); };
  S.run = (n, mk) => { for (let k = 0; k < n; k++) S.frame(mk(k)); };
  S.anchorAt = (sx, sy) => onPlane(cam, W, H, sx, sy, q || 1);   // the world point under a screen point, where the hand holds
  return { h, S };
}

// ------------------------------------------------------------------ reporting
const R = [];
const pct = (a, p) => { if (!a.length) return NaN; const s = [...a].sort((x, y) => x - y); return s[Math.min(s.length - 1, Math.max(0, Math.ceil(p / 100 * s.length) - 1))]; };
const dist = a => ({ p50: pct(a, 50), p95: pct(a, 95), p99: pct(a, 99), max: a.length ? Math.max(...a) : NaN });
const add = (id, name, kind, figures, target, pass, note = "") => R.push({ id, name, kind, figures, target, pass, note });

// ------------------------------------------------------------------ the engine tests
// 01: one hand held still; the field stays still
{
  reseed(7); const { S } = world(); const W = S.W, H = S.H;
  S.run(10, () => [HND("Right", 0.5)]);
  const P = S.anchorAt(0.5 * W, 0.52 * H), a0 = screen(S.cam, W, H, P), dev = [];
  for (let k = 0; k < SECS * 30; k++) { S.frame([HND("Right", 0.5)]); dev.push(px(screen(S.cam, W, H, P), a0)); }
  const d = dist(dev);
  add("01", `one hand held still for ${SECS} s: the field stays still`, "engine", { "deviation px": d }, "max < 1 px", d.max < 1);
}
// 01b, and the brief's "zero unintended transformation while disengaged": an open hand wandering, now and then pointing,
// with a one-frame flicker into a fist now and then, never takes hold of the field and never moves it
{
  reseed(8); const { S } = world(); const W = S.W, H = S.H, P = S.anchorAt(0.5 * W, 0.5 * H), a0 = screen(S.cam, W, H, P), dev = [];
  let x = 0.5, y = 0.5;
  for (let k = 0; k < SECS * 30; k++) {
    x = Math.max(0.15, Math.min(0.85, x + gauss(0.004))); y = Math.max(0.2, Math.min(0.8, y + gauss(0.003)));
    S.frame([HND("Right", x, rnd() < 0.02 ? "fist" : k % 300 < 150 ? "open" : "point", y)]);
    dev.push(px(screen(S.cam, W, H, P), a0));
  }
  const d = dist(dev);
  add("01b", `an open hand wandering for ${SECS} s, flickering closed now and then: nothing moves`, "engine",
      { "holds started": S.starts.length, "deviation px": d }, "no hold, 0 px", S.starts.length === 0 && d.max === 0);
}

// 01c: held still after a move: past the dead zone the tracker's jitter is no longer held back, only smoothed
{
  const fig = {}; let worst = 0;
  for (const form of ["constellation", "grid"]) {
    const devs = [];
    for (let s = 0; s < 5; s++) {
      reseed(60 + s); const { S } = world({ form }); const W = S.W, H = S.H;
      S.run(8, () => [HND("Right", 0.4)]); S.run(20, k => [HND("Right", 0.4 + 0.2 * k / 19)]); S.run(30, () => [HND("Right", 0.6)]);
      const P = S.anchorAt(0.6 * W, 0.52 * H), a0 = screen(S.cam, W, H, P);
      for (let k = 0; k < 300; k++) { S.frame([HND("Right", 0.6)]); devs.push(px(screen(S.cam, W, H, P), a0)); }
    }
    const d = dist(devs); fig[`${FORM_CONTROL[form]} (${form}), deviation px over 10 s, 5 runs`] = d; worst = Math.max(worst, d.max);
  }
  add("01c", "one hand held still after a move: the field stays still", "engine", fig, "max < 1 px", worst < 1,
      "at 1280x800; on a wider screen a diagram's jitter grows with the screen");
}

// 03: complete rotations again and again: turning forward and back by the same moves comes back
const ratchet = (S, grabs, a, b, j) => {
  const mk = (x, pose) => [{ label: "Right", score: 0.95, lm: handLm(x, 0.5, 1, pose, j) }];
  for (let g = 0; g < grabs; g++) {
    S.run(8, () => mk(a, "fist")); S.run(30, k => mk(a + (b - a) * k / 29, "fist")); S.run(15, () => mk(b, "fist"));
    S.run(8, () => mk(b, "open")); S.run(20, k => mk(b + (a - b) * k / 19, "open")); S.run(6, () => mk(a, "open"));
  }
};
{
  const fig = {};
  for (const j of [0, JIT]) {
    const errs = [];
    for (let s = 0; s < (j ? 5 : 1); s++) {
      reseed(100 + s); const { S } = world(); const th0 = S.cam.theta;
      ratchet(S, 12, 0.3, 0.7, j); if (!j) fig["turned forward, full turns"] = Math.abs(S.cam.theta - th0) / (2 * Math.PI);
      ratchet(S, 12, 0.7, 0.3, j); S.run(30, () => [HND("Right", 0.3, "open", 0.5, 1, j)]);
      errs.push(Math.abs(S.cam.theta - th0));
    }
    fig[j ? `error rad, jitter ${j}, 5 runs` : "error rad, noiseless"] = j ? dist(errs) : errs[0];
  }
  const e0 = fig["error rad, noiseless"];
  add("03", "complete rotations, forward then back by the same moves: nothing accumulates", "engine", fig,
      "noiseless error < 1e-3 rad", e0 < 1e-3, "with jitter, the error is where the hand itself started and stopped");
}

// 04: scale up and down again and again, in one hold and across holds: no drift
{
  const mk = (lab, x, pose = "fist") => ({ label: lab, score: 0.95, lm: handLm(x, 0.5, 1, pose, 0) });
  const { S } = world(); const r0 = S.cam.radius, t0 = [...S.cam.target];
  S.run(8, () => [mk("Left", 0.4), mk("Right", 0.6)]);
  for (let c = 0; c < 10; c++) {
    S.run(20, k => [mk("Left", 0.4 - 0.12 * k / 19), mk("Right", 0.6 + 0.12 * k / 19)]);
    S.run(20, k => [mk("Left", 0.28 + 0.12 * k / 19), mk("Right", 0.72 - 0.12 * k / 19)]);
  }
  S.run(15, () => [mk("Left", 0.4), mk("Right", 0.6)]); S.run(40, () => [mk("Left", 0.4, "open"), mk("Right", 0.6, "open")]);
  const inOne = Math.abs(S.cam.radius / r0 - 1), moved = Math.hypot(...S.cam.target.map((v, i) => v - t0[i]));
  const { S: S2 } = world(); const r1 = S2.cam.radius;
  const hold = (a, b) => {
    S2.run(8, () => [mk("Left", a), mk("Right", 1 - a)]); S2.run(20, k => [mk("Left", a + (b - a) * k / 19), mk("Right", 1 - a - (b - a) * k / 19)]);
    S2.run(10, () => [mk("Left", b), mk("Right", 1 - b)]); S2.run(8, () => [mk("Left", b, "open"), mk("Right", 1 - b, "open")]);
    S2.run(15, k => [mk("Left", b + (a - b) * k / 14, "open"), mk("Right", 1 - b - (a - b) * k / 14, "open")]);
  };
  for (let c = 0; c < 5; c++) hold(0.42, 0.38);       // hands 1.5 times as far apart, five times: well inside the zoom's range
  for (let c = 0; c < 5; c++) hold(0.38, 0.42);
  S2.run(30, () => [mk("Left", 0.4, "open"), mk("Right", 0.6, "open")]);
  const across = Math.abs(S2.cam.radius / r1 - 1);
  add("04", "scaling up and down again and again: no drift", "engine",
      { "one hold, 10 cycles: radius error": inOne, "one hold: target moved": moved, "10 holds, 5 in and 5 out: radius error": across },
      "< 1e-3 relative", inOne < 1e-3 && across < 1e-3 && moved < 1e-3);
}

// 05 and 06: one hand to two while moving, and a hand taken away from two: no snap, nothing corrupted
{
  reseed(21); const { S } = world(); const W = S.W, H = S.H, P = S.anchorAt(0.5 * W, 0.5 * H);
  const steps = [], tag = []; let last = screen(S.cam, W, H, P);
  const go = (n, mk, t) => { for (let k = 0; k < n; k++) { S.frame(mk(k)); const s = screen(S.cam, W, H, P); steps.push(px(s, last)); tag.push(t); last = s; } };
  go(8, () => [HND("Right", 0.6)], "start");
  go(30, k => [HND("Right", 0.6 + 0.1 * k / 29)], "steady");
  go(15, k => [HND("Right", 0.7 + 0.03 * k / 14), HND("Left", 0.35)], "one to two");
  go(30, k => [HND("Right", 0.73 + 0.05 * k / 29), HND("Left", 0.35 - 0.05 * k / 29)], "steady");
  const before = copy(S.goal || S.cam);
  go(20, () => [HND("Right", 0.78)], "two to one");
  const after = copy(S.goal || S.cam);
  go(30, k => [HND("Right", 0.78 + 0.05 * k / 29)], "steady");
  const of = t => dist(steps.filter((_, i) => tag[i] === t)), steady = of("steady"), t12 = of("one to two"), t21 = of("two to one");
  const changed = Math.max(Math.abs(after.theta - before.theta), Math.abs(after.radius / before.radius - 1), Math.hypot(...after.target.map((v, i) => v - before.target[i])));
  add("05", "one hand to two while moving: no snap", "engine", { "step px, steady motion": steady, "step px, one to two": t12 },
      "transition max <= steady max + 1 px", t12.max <= steady.max + 1);
  add("06", "a hand taken away from a two-hand hold: no snap, nothing lost", "engine",
      { "step px, two to one": t21, "camera change across the hand-over": changed, "holds": S.starts.map(s => `${s.n}${s.again ? "*" : ""}`).join(" ") },
      "max step <= steady max + 1 px; change < 1e-6", t21.max <= steady.max + 1 && changed < 1e-6, "* a hold that carries on (again)");
}

// 07: hands crossing never swap who is who, whether the tracker keeps or swaps their labels as they cross
{
  const rows = [];
  for (const [dy, hidden] of [[0.12, 0], [0, 4], [0, 0]]) for (const swap of [false, true]) for (let s = 0; s < 10; s++) {
    reseed(40 + rows.length); const { S } = world();
    S.run(8, () => [HND("Right", 0.75, "fist", 0.5), HND("Left", 0.25, "open", 0.5 + dy)]);
    for (let n = 0; n <= 30; n++) {
      const x = 0.75 - 0.5 * n / 30, y = 0.25 + 0.5 * n / 30, crossed = swap && n >= 15;
      const fist = HND(crossed ? "Left" : "Right", x, "fist", 0.5), palm = HND(crossed ? "Right" : "Left", y, "open", 0.5 + dy);
      S.frame(Math.abs(n - 15) < hidden / 2 ? [fist] : [fist, palm]);
    }
    S.run(10, () => [HND(swap ? "Left" : "Right", 0.25, "fist", 0.5), HND(swap ? "Right" : "Left", 0.75, "open", 0.5 + dy)]);
    rows.push({ crossing: dy ? "one above" : hidden ? "one in front" : "level, both seen", labels: swap ? "swapped" : "kept", holds: S.starts.length, "let go": S.ends.length });
  }
  const bad = rows.filter(r => r.holds !== 1 || r["let go"] !== 0), kinds = [...new Set(bad.map(r => `${r.crossing}/${r.labels}`))];
  add("07", "hands crossing: no identity switch (one above, one in front, level; labels kept or swapped; 10 runs each)", "engine",
      { "crossings": rows.length, "switched or let go": bad.length, "which": kinds.length ? kinds.join("; ") : undefined },
      `0 of ${rows.length}`, bad.length === 0);
}

// 08: the holding hand hidden for 0.2 s and back somewhere else: it picks up at once, and nothing moves
{
  reseed(9); const { S, h } = world(); const W = S.W, H = S.H;
  S.run(8, () => [HND("Right", 0.4)]); S.run(10, k => [HND("Right", 0.4 + 0.1 * k / 9)]); S.run(15, () => [HND("Right", 0.5)]);
  S.run(6, () => []);
  let back = -1;
  for (let k = 0; k < 10 && back < 0; k++) { S.frame([HND("Right", 0.7, "fist", 0.4)]); if (h.diag.state === "holding") back = k + 1; }
  const P = S.anchorAt(0.7 * W, 0.42 * H), a0 = screen(S.cam, W, H, P), dev = [];
  for (let k = 0; k < 60; k++) { S.frame([HND("Right", 0.7, "fist", 0.4)]); dev.push(px(screen(S.cam, W, H, P), a0)); }
  const ms = back * 1000 / 30, d = dist(dev);
  add("08", "the holding hand hidden 0.2 s, back elsewhere: holds again at once, and nothing moves", "engine",
      { "holding again after, ms": ms, "deviation px, the 2 s after": d }, "< 200 ms; max < 1 px", back > 0 && ms < 200 && d.max < 1);
}

// 11: the timeline and every other diagram: panned and zoomed, never turned or tilted, whatever the hands do
{
  let worst = 0;
  for (const form of ["timeline", "grid", "execution", "intention", "you"]) for (let s = 0; s < 3; s++) {
    reseed(300 + s); const { S } = world({ form }); const th = S.cam.theta, ph = S.cam.phi;
    for (let b = 0; b < 8; b++) {
      const two = rnd() < 0.5, x0 = 0.3 + 0.4 * rnd(), dx = (rnd() - 0.5) * 0.3, dr = (rnd() - 0.5) * 0.1;
      S.run(8, () => two ? [HND("Left", x0 - 0.15), HND("Right", x0 + 0.15)] : [HND("Right", x0)]);
      S.run(20, k => two ? [HND("Left", x0 - 0.15 - dr * k / 19, "fist", 0.5 + dx * k / 19), HND("Right", x0 + 0.15 + dr * k / 19, "fist", 0.5 - dx * k / 19)]
                         : [HND("Right", x0 + dx * k / 19, "fist", 0.5 + dr * k / 19)]);
      S.run(10, () => [HND("Right", x0, "open")]);
    }
    worst = Math.max(worst, Math.abs(S.cam.theta - th), Math.abs(S.cam.phi - ph));
  }
  add("11", "the timeline, and every diagram, keeps its orientation", "engine", { "largest turn or tilt, rad, 5 forms x 3 runs": worst }, "0", worst === 0);
}

// 12 (in part): the body is never zoomed through: pushed and spread hard, the camera stops at the zoom's floor
{
  reseed(12); const { S } = world({ form: "human" }); let low = Infinity;
  S.run(8, () => [HND("Right", 0.5, "fist", 0.5, 1)]);
  for (let k = 0; k < 40; k++) { S.frame([HND("Right", 0.5, "fist", 0.5, 1 + 1.5 * k / 39)]); low = Math.min(low, S.cam.radius); }
  S.run(10, () => [HND("Right", 0.5, "open", 0.5, 2.5)]);
  S.run(8, () => [HND("Left", 0.45), HND("Right", 0.55)]);
  for (let k = 0; k < 60; k++) { S.frame([HND("Left", 0.45 - 0.35 * Math.min(1, k / 39)), HND("Right", 0.55 + 0.35 * Math.min(1, k / 39))]); low = Math.min(low, S.cam.radius); }
  add("12", "the body, pushed into and spread hard: the camera stops at the zoom floor", "engine", { "nearest radius": low },
      ">= 0.35", low >= 0.35 - 1e-9, "in part: whether the figure itself is clipped up close needs the page and a person");
}

// 18 (in part): an ultrawide screen: the same move turns a world by the same angle; a diagram is still under the hand
{
  const turnAt = (W, H) => { reseed(5); const { S } = world({ W, H }); const t0 = S.cam.theta;
    S.run(8, () => [HND("Right", 0.3, "fist", 0.5, 1, 0)]); S.run(30, k => [HND("Right", 0.3 + 0.4 * k / 29, "fist", 0.5, 1, 0)]); S.run(30, () => [HND("Right", 0.7, "fist", 0.5, 1, 0)]);
    return S.cam.theta - t0; };
  const drift = (W, H) => { const { S } = world({ form: "timeline", W, H }); S.run(8, () => [HND("Right", 0.35, "fist", 0.5, 1, 0)]);
    const P = S.anchorAt(0.35 * W, 0.52 * H), a0 = screen(S.cam, W, H, P);
    S.run(40, k => [HND("Right", 0.35 + 0.3 * k / 39, "fist", 0.5, 1, 0)]); S.run(30, () => [HND("Right", 0.65, "fist", 0.5, 1, 0)]);
    const a1 = screen(S.cam, W, H, P); return Math.hypot(a1[0] - a0[0] - 0.3 * W, a1[1] - a0[1]); };
  const t1 = turnAt(1280, 800), t2 = turnAt(3440, 1440), f1 = drift(1280, 800), f2 = drift(3440, 1440);
  add("18", "an ultrawide screen: the same turn, and a diagram still under the hand", "engine",
      { "turn at 1280x800, rad": t1, "turn at 3440x1440, rad": t2, "drift px at 1280x800": f1, "drift px at 3440x1440": f2 },
      "the same turn; drift < 2 px", Math.abs(t1 - t2) < 1e-9 && f1 < 2 && f2 < 2, "in part: a person at a real ultrawide monitor is the rest of it");
}

// section 22: latency, the engine and the page's easing (the camera's capture, the tracker and the display add to it)
{
  const { S } = world({ form: "timeline" }); const W = S.W, H = S.H;
  S.run(8, () => [HND("Right", 0.4, "fist", 0.5, 1, 0)]);
  const P = S.anchorAt(0.4 * W, 0.52 * H), a0 = screen(S.cam, W, H, P)[0];
  let k63 = -1, k90 = -1;
  for (let k = 0; k < 60; k++) {
    S.frame([HND("Right", 0.5, "fist", 0.5, 1, 0)]);
    const f = (screen(S.cam, W, H, P)[0] - a0) / (0.1 * W);
    if (k63 < 0 && f >= 0.63) k63 = k + 1;
    if (k90 < 0 && f >= 0.9) k90 = k + 1;
  }
  const ms = k => (k < 0 ? "not reached in 2 s" : k * 1000 / 30), ms63 = ms(k63), ms90 = ms(k90);
  add("22a", "latency from a hand's move to the camera: the engine and the easing only", "engine",
      { "63% of a step, ms": ms63, "90% of a step, ms": ms90 }, "< 50 ms motion to photon", k90 > 0 && k90 * 1000 / 30 < 50,
      "counted in 30 Hz tracker frames; the camera's capture, the tracker and the display add to it");
}
// section 22: drift of what the hand holds: during a controlled move, and once it has stopped
{
  reseed(22); const { S } = world({ form: "grid" }); const W = S.W, H = S.H;
  S.run(8, () => [HND("Right", 0.3)]);
  const P = S.anchorAt(0.3 * W, 0.52 * H), a0 = screen(S.cam, W, H, P), lag = [];
  for (let k = 0; k < 60; k++) { const x = 0.3 + 0.4 * k / 59; S.frame([HND("Right", x)]); const a = screen(S.cam, W, H, P); lag.push(Math.abs(a[0] - a0[0] - (x - 0.3) * W)); }
  S.run(30, () => [HND("Right", 0.7)]);
  const a1 = screen(S.cam, W, H, P), drift = Math.hypot(a1[0] - a0[0] - 0.4 * W, a1[1] - a0[1]);
  add("22b", "what the hand holds stays under it: drift once a controlled move stops", "engine",
      { "drift px once stopped": drift, "behind the hand while moving (0.2 screen/s), px": dist(lag) }, "drift < 2 px", drift < 2,
      "behind the hand while moving is the latency above, in pixels");
}
// section 22: no overshoot when the camera flies to a record (the renderer's own camera and easing)
{
  const c = new Camera(); Object.assign(c, { theta: 0, phi: 1.3, radius: 4, target: [0, 0, 0], auto: false });
  const from = [0, 1.3, 4, 0, 0, 0], to = [1.2, 1.1, 2, 0.5, 0.2, -0.3];
  const real = performance.now; let now = 0; performance.now = () => now;
  c.frame(1.2, 1.1, 2, [0.5, 0.2, -0.3], 1400);
  let over = 0;
  for (let k = 0; k <= 120; k++) {
    now = k * 1000 / 60; c.update(1 / 60);
    const v = [c.theta, c.phi, c.radius, ...c.target];
    v.forEach((x, i) => { over = Math.max(over, (x - from[i]) / (to[i] - from[i]) - 1); });
  }
  performance.now = real;
  add("22c", "flying to a record: no overshoot", "engine", { "overshoot %": Math.max(0, over) * 100 }, "< 1%", over < 0.01);
}

// the tests no machine can pass on its own
for (const [id, name] of [["16", "reduced lighting"], ["17", "a standard laptop webcam"],
                          ["19", "performance with the hand tracker running (the real tracker, a GPU)"],
                          ["20", "a thirty-minute session: no recurring accidental activations, no fatigue"],
                          ["22d", "60 FPS sustained (120 on capable hardware), 30-60 Hz tracking, on reference hardware"]])
  add(id, name, "person", {}, "", null);

// ------------------------------------------------------------------ a real recording, replayed through the engine
if (REC) {
  const rec = JSON.parse(readFileSync(REC, "utf8")), F = rec.frames || [];
  const { S, h } = world(); const W = S.W, H = S.H;
  const gaps = F.slice(1).map((f, i) => (f.t - F[i].t) * 1000), conf = F.flatMap(f => (f.hands || []).map(x => x.score ?? 1));
  let relabeled = 0; const id0 = h.identify.bind(h);
  h.identify = (hands, t) => { const out = id0(hands, t); for (const o of out) { const x = hands.find(y => y.lm === o.lm); if (x && x.label !== o.label) relabeled++; } return out; };
  const P = S.anchorAt(0.5 * W, 0.5 * H); let last = screen(S.cam, W, H, P), still = null;
  const stepHeld = [], stepFree = [], restHeld = [];
  for (const f of F) {
    S.replay(f);
    const s = screen(S.cam, W, H, P), step = px(s, last); last = s;
    (h.hold ? stepHeld : stepFree).push(step);
    const p = h.hold && (h.hold.key === "both" ? null : h.hand[h.hold.key]);
    if (p) { if (still && Math.hypot(p.palm[0] - still[0], p.palm[1] - still[1]) < 0.003) restHeld.push(step); still = p.palm; } else still = null;
  }
  add("rec", `a real recording, replayed: ${F.length} frames over ${F.length ? (F.at(-1).t - F[0].t).toFixed(1) : 0} s`, "recording", {
    "tracker frame interval, ms": dist(gaps), "gaps over 100 ms": gaps.filter(g => g > 100).length, "tracker confidence": dist(conf),
    "holds": S.starts.length, "let go": S.ends.filter(x => x !== undefined).length, "labels the tracker got the other way round": relabeled,
    "camera step px while holding": dist(stepHeld), "camera step px while the hand rests in a hold": dist(restHeld),
    "camera step px with no hold (should be 0 but for spin)": dist(stepFree), "last gestures": h.gestures.slice(-10).join(", ") },
    "", null, "figures to tune by: a person's own hands, through the same engine");
}

// ------------------------------------------------------------------ the in-page tests
if (PAGE) {
  const require = createRequire(import.meta.url);
  const { chromium } = require(process.env.PLAYWRIGHT_CORE || "playwright-core");
  const browser = await chromium.launch({ executablePath: process.env.CHROME || undefined,
                                          args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"] });
  const open = async (width = 1280, height = 800) => {
    const page = await browser.newPage({ viewport: { width, height } });
    const errors = []; page.on("pageerror", e => errors.push(e.message));
    await page.addInitScript({ content: HANDS_SRC + "window.__G = { handLm, reseed, gauss, ACTS };" });
    await page.goto(PAGE, { waitUntil: "load" });
    await page.waitForFunction(() => window.__mayank && window.__mayank.ready, null, { timeout: 45000 });
    await page.keyboard.press("Escape"); await page.waitForTimeout(800);
    await page.evaluate(async () => {                     // the page's opening camera move done: the camera at rest
      const v = () => JSON.stringify(window.__mayank.camera.view); let last = v(), same = 0;
      for (let k = 0; k < 120 && same < 6; k++) { await new Promise(r => setTimeout(r, 100)); const now = v(); same = now === last ? same + 1 : 0; last = now; }
    });
    // in the page: feed hands frame by frame at 30 Hz, two drawn frames each, as a camera would
    await page.evaluate(() => {
      const M = window.__mayank, G = window.__G, raf = () => new Promise(r => requestAnimationFrame(() => r()));
      window.__T = {
        M, G, raf,
        H: (label, cx, cy, pose = "fist", j = 0.003, s = 1) => ({ label, score: 0.95, lm: G.handLm(cx, cy, s, pose, j) }),
        feed: async (n, mk, each) => { for (let k = 0; k < n; k++) { M.camera.inject({ t: performance.now() / 1000, hands: mk(k) }); await raf(); await raf(); if (each) each(k); } },
        // the hand's centre that puts the acting point of a pose on screen point (sx, sy)
        at: (pose, sx, sy) => [sx / innerWidth - G.ACTS[pose][0], sy / innerHeight - G.ACTS[pose][1]],
        ids: async () => (await (await fetch("data/field.json")).json()).entities.map(e => e.id),
        onScreen: (ids, x0 = 0.1, x1 = 0.9, y0 = 0.15, y1 = 0.85) => ids.map(id => [id, M.screenOf(id)]).filter(([, p]) => p && p[2] > 0
          && p[0] > x0 * innerWidth && p[0] < x1 * innerWidth && p[1] > y0 * innerHeight && p[1] < y1 * innerHeight),
        // records shown in a region, each with how far its nearest neighbour on screen is, the most isolated first
        isolated: (ids, ...box) => { const all = ids.map(id => [id, M.screenOf(id)]).filter(([, p]) => p && p[2] > 0), inBox = window.__T.onScreen(ids, ...box);
          return inBox.map(([id, p]) => [id, p, Math.min(...all.filter(([j]) => j !== id).map(([, q]) => Math.hypot(q[0] - p[0], q[1] - p[1])))]).sort((a, b) => b[2] - a[2]); },
        // a spot of screen with no record within r pixels
        empty: (ids, r = 40) => { const all = ids.map(id => M.screenOf(id)).filter(p => p && p[2] > 0);
          for (let y = 0.3; y <= 0.7; y += 0.05) for (let x = 0.25; x <= 0.75; x += 0.05) { const sx = x * innerWidth, sy = y * innerHeight;
            if (all.every(p => Math.hypot(p[0] - sx, p[1] - sy) > r)) return [sx, sy]; } return null; },
      };
    });
    return { page, errors };
  };
  const pageTest = async (id, name, fn, { width, height } = {}) => {
    const { page, errors } = await open(width, height);
    try { const r = await fn(page); add(id, name, "page", { ...r.figures, ...(errors.length ? { "page errors": errors.slice(0, 3).join(" | ") } : {}) }, r.target, r.pass && !errors.length, r.note || ""); }
    catch (e) { add(id, name, "page", { "failed to run": e.message.split("\n")[0] }, "", false); }
    await page.close();
  };

  await pageTest("P01", `in the page: one hand held still ${SECS} s, the record under it stays still`, async page => {
    const r = await page.evaluate(async secs => {
      const { M, H, feed, ids, onScreen } = window.__T, W = innerWidth, Hh = innerHeight;
      const near = onScreen(await ids()).map(([id, p]) => [id, p, Math.hypot(p[0] - 0.5 * W, p[1] - 0.52 * Hh)]).sort((a, b) => a[2] - b[2])[0];
      await feed(10, () => [H("Right", 0.5, 0.5)]);
      const a0 = M.screenOf(near[0]), dev = [];
      await feed(secs * 30, () => [H("Right", 0.5, 0.5)], () => { const p = M.screenOf(near[0]); dev.push(Math.hypot(p[0] - a0[0], p[1] - a0[1])); });
      return dev;
    }, SECS);
    const d = dist(r); return { figures: { "deviation px": d }, target: "max < 1 px", pass: d.max < 1 };
  });
  await pageTest("P01b", `in the page: an open hand wandering ${SECS} s, nothing held: the field never moves (no idle turn)`, async page => {
    const r = await page.evaluate(async secs => {
      const { M, H, feed, G } = window.__T, v0 = M.camera.view; let x = 0.5, y = 0.5, worst = 0; G.reseed(3);
      await feed(secs * 30, k => { x = Math.max(0.15, Math.min(0.85, x + G.gauss(0.004))); y = Math.max(0.2, Math.min(0.8, y + G.gauss(0.003)));
        return [H("Right", x, y, k % 300 < 150 ? "open" : "point")]; }, () => {
        const v = M.camera.view; worst = Math.max(worst, Math.abs(v.theta - v0.theta), Math.abs(v.phi - v0.phi), Math.abs(v.radius - v0.radius), ...v.target.map((t, i) => Math.abs(t - v0.target[i]))); });
      return { worst, gestures: M.camera.gestures };
    }, SECS);
    return { figures: { "largest camera change": r.worst, "gestures": r.gestures.join(", ") || "none" }, target: "0", pass: r.worst === 0 };
  });
  await pageTest("P02", "in the page: a record taken out and moved slowly across the screen stays on the fingers", async page => {
    const r = await page.evaluate(async () => {
      const { M, H, feed, at, ids, onScreen, G } = window.__T, W = innerWidth; G.reseed(2);
      const [id, p] = window.__T.isolated(await ids(), 0.15, 0.45, 0.25, 0.75)[0];
      let [cx, cy] = at("point", p[0], p[1]);
      await feed(10, () => [H("Right", cx, cy, "point")]);
      [cx, cy] = at("pinch", p[0], p[1]);
      await feed(6, () => [H("Right", cx, cy, "pinch")]);
      const off = [], took = M.pulled().includes(id);
      await feed(120, k => [H("Right", cx + 0.45 * k / 119, cy, "pinch")], k => {
        const q = M.screenOf(id), want = [(cx + 0.45 * k / 119 - 0.055) * W, (cy - 0.0375) * innerHeight]; off.push(Math.hypot(q[0] - want[0], q[1] - want[1])); });
      const rest = [], want = [(cx + 0.45 - 0.055) * W, (cy - 0.0375) * innerHeight];
      await feed(20, () => [H("Right", cx + 0.45, cy, "pinch")], k => { if (k >= 10) { const q = M.screenOf(id); rest.push(Math.hypot(q[0] - want[0], q[1] - want[1])); } });
      return { took, held: M.pulled().includes(id), off, settled: rest.reduce((a, b) => a + b, 0) / rest.length };
    });
    const d = dist(r.off);
    return { figures: { "took the record": r.took, "still held at the end": r.held, "settled px from the fingers (mean of 10 frames)": r.settled, "behind the fingers while moving, px": d },
             target: "held all the way; settled < 2 px", pass: r.took && r.held && r.settled < 2 };
  });
  await pageTest("P09", "in the page: ten records taken out one by one, then all put back where they were", async page => {
    const r = await page.evaluate(async () => {
      const { M, H, feed, at, ids, onScreen } = window.__T;
      const chosen = [];
      for (const [id, p, room] of window.__T.isolated(await ids(), 0.12, 0.88, 0.15, 0.85))
        if (room > 9 && chosen.every(([, q]) => Math.hypot(q[0] - p[0], q[1] - p[1]) > 36)) { chosen.push([id, p]); if (chosen.length === 10) break; }
      const home = new Map(chosen.map(([id]) => [id, M.worldOf(id)]));
      for (const [id] of chosen) {
        const p = M.screenOf(id); let [cx, cy] = at("point", p[0], p[1]);
        await feed(10, () => [H("Right", cx, cy, "point")]); [cx, cy] = at("pinch", p[0], p[1]);
        await feed(5, () => [H("Right", cx, cy, "pinch")]); await feed(15, k => [H("Right", cx + 0.05 * k / 14, cy + 0.04 * k / 14, "pinch")]);
        await feed(8, () => [H("Right", cx + 0.05, cy + 0.04, "open")]); await feed(8, () => []);
      }
      const out = M.pulled().length;
      await feed(50, () => [H("Left", 0.3, 0.5, "open"), H("Right", 0.7, 0.5, "open")]); await feed(8, () => []);
      await new Promise(res => setTimeout(res, 2500));
      const err = chosen.map(([id]) => { const a = home.get(id), b = M.worldOf(id); return Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]); });
      return { n: chosen.length, out, back: M.pulled().length, err };
    });
    const e = Math.max(...r.err);
    return { figures: { "records": r.n, "taken out": r.out, "still out after both palms": r.back, "largest distance from home": e },
             target: "10 out, all back, distance < 1e-3", pass: r.n === 10 && r.out === 10 && r.back === 0 && e < 1e-3 };
  });
  await pageTest("P10", "in the page: picking one record inside the densest clusters (through the lens)", async page => {
    const r = await page.evaluate(async () => {
      const { M, H, feed, at, ids, onScreen, G } = window.__T; G.reseed(10);
      const every = await ids(), all = onScreen(every), W = innerWidth, Hh = innerHeight, R1 = 0.16 * Math.max(W, Hh);
      const dens = all.map(([id, p]) => [id, p, all.filter(([, q]) => Math.hypot(q[0] - p[0], q[1] - p[1]) < 20).length]).sort((a, b) => b[2] - a[2]);
      const picks = [];
      for (const d of dens) if (picks.every(([, q]) => Math.hypot(q[0] - d[1][0], q[1] - d[1][1]) > 80)) { picks.push(d); if (picks.length === 5) break; }
      const home = new Map(every.map(id => [id, M.worldOf(id)])), res = [];
      for (const [id, p, n] of picks) {
        M.select(null);
        let [cx, cy] = at("point", p[0], p[1]);
        await feed(14, () => [H("Right", cx, cy, "point")]);                   // the finger rests: where records crowd, a lens
        const lens = M.lens; await new Promise(res2 => setTimeout(res2, 450));
        const q = M.screenOf(id); [cx, cy] = at("point", q[0], q[1]);          // aim again, at where the record is drawn now
        await feed(12, () => [H("Right", cx, cy, "point")]);
        const hov = M.xr.hovered, [px, py] = at("pinch", q[0], q[1]);
        await feed(4, () => [H("Right", px, py, "pinch")]); await feed(12, () => [H("Right", px, py, "open")]); await feed(6, () => []);
        res.push({ n, lens: lens ? +lens.k.toFixed(1) : 0, hovered: hov === id, selected: M.selected === id, closed: !M.lens });
        await feed(45, () => [H("Left", 0.3, 0.5, "open"), H("Right", 0.7, 0.5, "open")]); await feed(5, () => []);   // both palms: put back
      }
      await new Promise(res2 => setTimeout(res2, 2200));
      const moved = Math.max(...every.map(id => { const a = home.get(id), b = M.worldOf(id); return Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]); }));
      return { res, moved };
    });
    const hit = r.res.filter(x => x.selected).length;
    return { figures: { "clusters (records within 20 px)": r.res.map(x => x.n).join(", "), "lens opened, k": r.res.map(x => x.lens).join(", "),
                        "pointed at the right one": r.res.filter(x => x.hovered).length, "took the right one": `${hit} of ${r.res.length}`,
                        "lens closed after": r.res.filter(x => x.closed).length, "largest distance from home after, all records": r.moved },
             target: "all taken; every record back home (< 1e-3)", pass: hit === r.res.length && r.moved < 1e-3 };
  });
  await pageTest("P11", "in the page: a diagram panned and let go mid-move is never turned", async page => {
    const r = await page.evaluate(async () => {
      const { M, H, feed } = window.__T;
      M.setForm("timeline"); await new Promise(res => setTimeout(res, 2600));
      const v0 = M.camera.view;
      await feed(8, () => [H("Right", 0.35, 0.5)]); await feed(12, k => [H("Right", 0.35 + 0.3 * k / 11, 0.5)]);
      await feed(10, k => [H("Right", 0.65 + 0.03 * k, 0.5, "open")]); await feed(40, () => []);
      const v1 = M.camera.view; return { turn: Math.abs(v1.theta - v0.theta), tilt: Math.abs(v1.phi - v0.phi) };
    });
    return { figures: { "turned, rad": r.turn, "tilted, rad": r.tilt }, target: "0", pass: r.turn === 0 && r.tilt === 0 };
  });
  await pageTest("P13", "in the page: the grid, one cell at a time", async page => {
    const r = await page.evaluate(async () => {
      const { M, H, feed, at, ids, onScreen, G } = window.__T; G.reseed(13);
      M.setForm("grid"); await new Promise(res => setTimeout(res, 2600));
      const all = window.__T.isolated(await ids()).filter(([, , room]) => room > 10), picks = [];
      for (let k = 0; k < all.length && picks.length < 20; k += Math.max(1, Math.floor(all.length / 20))) picks.push(all[k]);
      let hit = 0;
      for (const [id] of picks) { const p = M.screenOf(id), [cx, cy] = at("point", p[0], p[1]); await feed(8, () => [H("Right", cx, cy, "point")]); if (M.xr.hovered === id) hit++; }
      return { n: picks.length, hit, form: M.form };
    });
    return { figures: { "cells (at least 10 px from the next)": r.n, "pointed at the right one": `${r.hit} of ${r.n}` }, target: "all", pass: r.n > 0 && r.hit === r.n };
  });
  await pageTest("P14", "in the page: a record held while the representation changes", async page => {
    const r = await page.evaluate(async () => {
      const { M, H, feed, at, ids, onScreen, G } = window.__T; G.reseed(14);
      const [id, p] = window.__T.isolated(await ids(), 0.25, 0.6, 0.25, 0.75)[0];
      let [cx, cy] = at("point", p[0], p[1]); await feed(10, () => [H("Right", cx, cy, "point")]);
      [cx, cy] = at("pinch", p[0], p[1]); await feed(8, () => [H("Right", cx, cy, "pinch")]);
      const took = M.pulled().includes(id);
      M.setForm("network");
      await feed(50, k => [H("Right", cx + 0.1 * k / 49, cy, "pinch")]);
      const want = [(cx + 0.1 - 0.055) * innerWidth, (cy - 0.0375) * innerHeight], off = [];
      // still pinching while the change completes (the camera flies to the new form meanwhile), then measured
      await feed(75, () => [H("Right", cx + 0.1, cy, "pinch")], k => { if (k >= 65) { const q = M.screenOf(id); off.push(Math.hypot(q[0] - want[0], q[1] - want[1])); } });
      return { took, still: M.pulled().includes(id), off: off.reduce((a, b) => a + b, 0) / off.length, form: M.form };
    });
    return { figures: { "took it": r.took, "still held in the new form": r.still, "px from the fingers once the change is done (mean of 10 frames)": r.off },
             target: "held through the change, < 2 px", pass: r.took && r.still && r.off < 2 };
  });
  await pageTest("P15", "in the page: from hands to the mouse at once: the mouse takes over, nothing pulls back", async page => {
    await page.evaluate(async () => {
      const { H, feed } = window.__T;
      await feed(8, () => [H("Right", 0.4, 0.5)]); await feed(20, k => [H("Right", 0.4 + 0.2 * k / 19, 0.5)]);
      await feed(1, () => [H("Right", 0.6, 0.5, "open")]);
    });
    const spot = await page.evaluate(async () => window.__T.empty(await window.__T.ids())) || [640, 400];
    const v0 = await page.evaluate(() => window.__mayank.camera.view);
    await page.mouse.move(spot[0], spot[1]); await page.mouse.down();      // on empty space: a drag there turns the field
    for (let k = 1; k <= 20; k++) { await page.mouse.move(spot[0] - 10 * k, spot[1]); await page.waitForTimeout(16); }
    await page.waitForTimeout(700); await page.mouse.up();                 // the mouse at rest first: no fling of its own
    const v1 = await page.evaluate(() => window.__mayank.camera.view);
    await page.waitForTimeout(700);
    const v2 = await page.evaluate(() => window.__mayank.camera.view);
    const turn = v1.theta - v0.theta, after = v2.theta - v1.theta, back = Math.sign(after) !== Math.sign(turn) ? Math.abs(after) : 0;
    return { figures: { "the mouse turned it, rad": Math.abs(turn), "then glided on the mouse's way, rad": back ? 0 : Math.abs(after),
                        "then pulled back, rad": back }, target: "the mouse turns it; nothing pulls back (< 0.01 rad)", pass: Math.abs(turn) > 0.05 && back < 0.01 };
  });
  await pageTest("P18", "in the page, 3440x1440: a diagram held by one hand moves with it", async page => {
    const r = await page.evaluate(async () => {
      const { M, H, feed, ids, onScreen } = window.__T, W = innerWidth, Hh = innerHeight;
      M.setForm("timeline"); await new Promise(res => setTimeout(res, 2600));
      const near = onScreen(await ids()).map(([id, p]) => [id, Math.hypot(p[0] - 0.35 * W, p[1] - 0.52 * Hh)]).sort((a, b) => a[1] - b[1])[0][0];
      const s0 = M.screenOf(near);
      await feed(8, () => [H("Right", 0.35, 0.5)]); await feed(30, k => [H("Right", 0.35 + 0.25 * k / 29, 0.5)]); await feed(20, () => [H("Right", 0.6, 0.5)]);
      const s1 = M.screenOf(near);
      return { ratio: (s1[0] - s0[0]) / (0.25 * W), dy: s1[1] - s0[1] };
    });
    return { figures: { "record / hand": r.ratio, "vertical px": r.dy }, target: "1.00 ± 0.02", pass: Math.abs(r.ratio - 1) < 0.02 && Math.abs(r.dy) < 2 };
  }, { width: 3440, height: 1440 });
  await pageTest("P19", "in the page: frame rate while two hands work the field (software GL here)", async page => {
    const r = await page.evaluate(async () => {
      const { M, H, feed } = window.__T, fps = [], ms = [];
      await feed(8, () => [H("Left", 0.4, 0.5), H("Right", 0.6, 0.5)]);
      await feed(150, k => [H("Left", 0.4 - 0.1 * Math.sin(k / 20), 0.5 + 0.05 * Math.sin(k / 13)), H("Right", 0.6 + 0.1 * Math.sin(k / 20), 0.5)], () => { fps.push(M.fps); ms.push(M.drawMs); });
      return { fps, ms };
    });
    return { figures: { "fps": dist(r.fps), "draw ms": dist(r.ms.filter(x => x != null)) }, target: "", pass: null,
             note: "headless software rendering: says nothing about the reference hardware's 60/120 FPS" };
  });
  await pageTest("P20", "in the page: a person's tuning takes effect, is kept across a reload, and resets", async page => {
    const sweep = async () => page.evaluate(async () => {
      const { M, H, feed } = window.__T, v0 = M.camera.view;
      await feed(8, () => [H("Right", 0.35, 0.5, "fist", 0)]); await feed(30, k => [H("Right", 0.35 + 0.2 * k / 29, 0.5, "fist", 0)]);
      await feed(25, () => [H("Right", 0.55, 0.5, "fist", 0)]); const v1 = M.camera.view;
      await feed(8, () => [H("Right", 0.55, 0.5, "open", 0)]); await feed(10, () => []);
      return v1.theta - v0.theta;
    });
    const plain = await sweep();
    await page.click("#morebtn"); await page.click("#tunebtn");
    await page.$eval('#tune-sliders input[data-k="turn"]', el => { el.value = "2"; el.dispatchEvent(new Event("input", { bubbles: true })); });
    await page.$eval('#tune-sliders input[data-k="smooth"]', el => { el.value = "0.2"; el.dispatchEvent(new Event("input", { bubbles: true })); });
    const tuned = await sweep(), seen = await page.evaluate(() => window.__mayank.camera.tune);
    await page.reload({ waitUntil: "load" }); await page.waitForFunction(() => window.__mayank && window.__mayank.ready, null, { timeout: 45000 });
    const kept = await page.evaluate(() => window.__mayank.camera.tune);
    await page.click("#morebtn"); await page.click("#tunebtn"); await page.click("#tune-reset");
    const reset = await page.evaluate(() => window.__mayank.camera.tune);
    const ratio = tuned / plain;
    return { figures: { "turn at 1x, rad": plain, "turn at 2x, rad": tuned, "ratio": ratio, "kept after a reload": `turn ${kept.gains.turn}, smoothing ${kept.engine.smooth}, follow ${kept.follow} s`,
                        "after reset": `turn ${reset.gains.turn}, smoothing ${reset.engine.smooth}, follow ${reset.follow} s` },
             target: "twice the turn; kept; reset to 1 and 0.5", pass: Math.abs(ratio - 2) < 0.05 && kept.gains.turn === 2 && kept.engine.smooth === 0.2
               && seen.follow < 0.035 && reset.gains.turn === 1 && reset.engine.smooth === 0.5 && reset.follow === 0.035 };
  });
  await pageTest("P22", "in the page: every record and the selection kept through all ten representations", async page => {
    const r = await page.evaluate(async () => {
      const { M, ids } = window.__T, all = await ids(), sel = all[5];
      M.select(sel); const n0 = M.counts.entities, forms = ["constellation", "network", "timeline", "grid", "execution", "hypotheses", "mastery", "intention", "you", "human"];
      const lost = [];
      for (const f of forms) { M.setForm(f); await new Promise(res => setTimeout(res, 900)); if (M.counts.entities !== n0) lost.push(`${f}: ${M.counts.entities}`); if (M.selected !== sel) lost.push(`${f}: selection`); }
      return { n0, lost };
    });
    return { figures: { "records": r.n0, "lost along the way": r.lost.length ? r.lost.join("; ") : "none" }, target: "none lost", pass: r.lost.length === 0 };
  });
  await browser.close();
}

// ------------------------------------------------------------------ out
const fmt = v => typeof v === "number" ? (Number.isInteger(v) ? String(v) : v !== 0 && Math.abs(v) < 1e-3 ? v.toExponential(1) : v.toFixed(Math.abs(v) < 10 ? 3 : 1))
  : v && typeof v === "object" && "p50" in v ? `p50 ${fmt(v.p50)} · p95 ${fmt(v.p95)} · p99 ${fmt(v.p99)} · max ${fmt(v.max)}` : String(v);
if (JSON_OUT) console.log(JSON.stringify({ jitter: JIT, seconds: SECS, tune: TUNED, tests: R }, null, 1));
else {
  console.log(`MAYANK interaction gauntlet · synthetic hands with ${JIT} of the image of jitter per landmark, 30 Hz`
              + `${TUNED ? ` · tuned ${JSON.stringify(TUNED)}` : ""}\n`);
  for (const t of R) {
    const mark = t.pass === true ? "PASS" : t.pass === false ? "MISS" : t.kind === "person" ? "needs a person" : "figures";
    console.log(`${t.id.padEnd(5)}${mark.padEnd(15)}${t.name}`);
    for (const [k, v] of Object.entries(t.figures)) if (v !== undefined) console.log(`       ${k}: ${fmt(v)}`);
    if (t.target) console.log(`       target: ${t.target}`);
    if (t.note) console.log(`       (${t.note})`);
  }
  const miss = R.filter(t => t.pass === false);
  console.log(`\n${R.filter(t => t.pass === true).length} passed · ${miss.length} missed${miss.length ? ` (${miss.map(t => t.id).join(", ")})` : ""}`
              + ` · ${R.filter(t => t.kind === "person").length} need a person`);
}
