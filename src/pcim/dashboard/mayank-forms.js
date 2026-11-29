// MAYANK geometry: the body, and every form the same particles can take.
// Pure functions of the field (entities, links) and a seed, so a form is reproducible and the
// same entity is the same particle in every form. Units: the body stands about 2 tall, y up.

export function rng(seed) {
  let s = seed >>> 0 || 1;
  return () => {
    s ^= s << 13; s >>>= 0; s ^= s >>> 17; s ^= s << 5; s >>>= 0;
    return s / 4294967296;
  };
}

export function hash01(str) {
  let h = 2166136261;
  for (let i = 0; i < str.length; i++) { h ^= str.charCodeAt(i); h = Math.imul(h, 16777619); }
  return ((h >>> 0) % 100000) / 100000;
}

function gauss(r) { // Box-Muller
  const u = Math.max(1e-9, r()), v = r();
  return Math.sqrt(-2 * Math.log(u)) * Math.cos(6.283185307 * v);
}

// ------------------------------------------------------------------ the body (signed distance)
// A gender-neutral figure in a relaxed contrapposto: weight on the +x leg, that hip a little higher, the
// shoulder line tilting the other way, arms hanging a little away from the body with soft elbows,
// hands with a palm and five gently curled fingers. Units: about 1.87 tall, y up, the face toward +z.
const caps = [];   // [ax, ay, az, bx, by, bz, r0, r1, region, blend]   (a tapered capsule)
const ells = [];   // [cx, cy, cz, rx, ry, rz, region, blend]
function cap(a, b, r0, r1, region, k = 0.04) { caps.push([...a, ...b, r0, r1 === null ? r0 : r1, region, k]); }
function ell(c, rr, region, k = 0.05) { ells.push([...c, ...rr, region, k]); }

// head: cranium, jaw and chin, then the face plane through a few ridges (density shows them, nothing is drawn on)
ell([0.006, 0.815, -0.004], [0.098, 0.118, 0.108], "head", 0.03);
ell([0.006, 0.738, 0.03], [0.060, 0.058, 0.066], "head", 0.03);
ell([0.006, 0.706, 0.062], [0.026, 0.022, 0.026], "head", 0.02);
cap([-0.056, 0.843, 0.094], [0.068, 0.843, 0.094], 0.013, 0.013, "head", 0.014);     // brow ridge
cap([0.006, 0.812, 0.100], [0.006, 0.756, 0.124], 0.008, 0.010, "head", 0.008);       // nose ridge
for (const s of [-1, 1]) ell([0.006 + 0.050 * s, 0.776, 0.080], [0.026, 0.017, 0.022], "head", 0.01); // cheekbones
// neck, trapezius slope and clavicles
cap([0.006, 0.598, -0.012], [0.006, 0.700, 0.004], 0.046, 0.041, "torso", 0.06);
cap([0.006, 0.660, -0.032], [-0.145, 0.572, -0.02], 0.034, 0.028, "torso", 0.04);
cap([0.006, 0.660, -0.032], [0.145, 0.556, -0.02], 0.034, 0.028, "torso", 0.04);
cap([0.012, 0.574, 0.046], [-0.168, 0.566, 0.016], 0.014, 0.013, "torso", 0.012);
cap([0.012, 0.574, 0.046], [0.168, 0.552, 0.016], 0.014, 0.013, "torso", 0.012);
// trunk: a tapered rib cage, then a distinct abdomen, then the pelvis (tilted: the weight-bearing hip is higher)
ell([0.002, 0.462, 0.006], [0.158, 0.105, 0.106], "torso");
ell([0.000, 0.372, 0.006], [0.140, 0.098, 0.100], "torso");
ell([-0.002, 0.286, 0.002], [0.106, 0.070, 0.080], "torso");
ell([-0.004, 0.200, 0.016], [0.116, 0.088, 0.086], "torso");
ell([0.012, 0.050, -0.004], [0.148, 0.085, 0.094], "legs");
cap([-0.080, 0.030, -0.004], [0.090, 0.058, -0.004], 0.078, 0.078, "legs");
cap([-0.115, 0.560, -0.012], [0.115, 0.544, -0.012], 0.040, 0.040, "torso");

export const ARM = {   // shoulder, elbow, wrist per side (+1 = the weight-bearing side)
  1: { sh: [0.190, 0.530, -0.008], el: [0.256, 0.262, -0.026], wr: [0.282, 0.030, 0.044] },
  [-1]: { sh: [-0.190, 0.550, -0.008], el: [-0.268, 0.288, -0.012], wr: [-0.294, 0.044, 0.056] },
};
export const LEG = {   // hip, knee, ankle, ball of foot, toe
  1: { hip: [0.092, 0.010, 0.0], kn: [0.102, -0.470, 0.012], an: [0.108, -0.885, -0.012], ball: [0.118, -0.930, 0.085], toe: [0.124, -0.940, 0.128] },
  [-1]: { hip: [-0.092, -0.006, 0.0], kn: [-0.120, -0.465, 0.046], an: [-0.152, -0.878, 0.016], ball: [-0.176, -0.930, 0.098], toe: [-0.190, -0.940, 0.140] },
};
export const FINGERS = { 1: [], [-1]: [] };   // centre-lines of each finger, for the nerves that run into them
export const PALM = {};

for (const s of [-1, 1]) {
  const A = ARM[s], L = LEG[s];
  ell([A.sh[0] - 0.004 * s, A.sh[1] - 0.004, A.sh[2]], [0.054, 0.062, 0.056], "arms", 0.05);    // deltoid
  const mid = (a, b, t) => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
  cap(A.sh, mid(A.sh, A.el, 0.55), 0.042, 0.038, "arms");
  cap(mid(A.sh, A.el, 0.55), A.el, 0.038, 0.033, "arms");
  cap(A.el, mid(A.el, A.wr, 0.4), 0.034, 0.033, "arms");                                          // forearm bulges, then tapers
  cap(mid(A.el, A.wr, 0.4), A.wr, 0.033, 0.025, "arms");
  // the hand hangs with the palm toward the thigh: a palm, four curled fingers and a thumb
  const inward = -s, w = A.wr;
  const palm = [w[0] - 0.002 * s, w[1] - 0.050, w[2] + 0.010];
  PALM[s] = palm;
  ell(palm, [0.015, 0.047, 0.038], "arms", 0.006);
  const zo = [-0.027, -0.009, 0.009, 0.027], len = [0.070, 0.080, 0.076, 0.060], curl = [0.8, 1.0, 1.1, 1.25];
  zo.forEach((z0, f) => {
    const k = [palm[0] - 0.003 * s, w[1] - 0.093, palm[2] + z0], q = len[f] / 0.075, c = curl[f];
    const p1 = [k[0] + inward * 0.006 * c, k[1] - 0.040 * q, k[2]];
    const p2 = [p1[0] + inward * 0.014 * c, p1[1] - 0.034 * q, p1[2] + 0.002];
    cap(k, p1, 0.0088, 0.0080, "arms", 0.004); cap(p1, p2, 0.0080, 0.0066, "arms", 0.004);
    FINGERS[s].push([k, p1, p2]);
  });
  const t0 = [palm[0], w[1] - 0.045, palm[2] + 0.036];
  const t1 = [t0[0] + inward * 0.004, t0[1] - 0.030, t0[2] + 0.018], t2 = [t1[0] + inward * 0.010, t1[1] - 0.026, t1[2] + 0.010];
  cap(t0, t1, 0.0108, 0.0095, "arms", 0.004); cap(t1, t2, 0.0095, 0.0075, "arms", 0.004);
  FINGERS[s].push([t0, t1, t2]);
  // legs: thigh and calf taper; the calf has its own belly; the foot has heel, ball and toes
  cap(L.hip, L.kn, 0.078, 0.054, "legs");
  cap(L.kn, L.an, 0.052, 0.028, "legs");
  ell(mid(L.kn, L.an, 0.28), [0.046, 0.105, 0.050], "legs", 0.03);
  cap(L.an, L.ball, 0.030, 0.026, "legs", 0.02);
  ell([L.an[0] + 0.0, L.an[1] - 0.030, L.an[2] - 0.026], [0.030, 0.026, 0.036], "legs", 0.02);
  cap(L.ball, L.toe, 0.024, 0.013, "legs", 0.01);
}

function sdCap(px, py, pz, c) {
  const bax = c[3] - c[0], bay = c[4] - c[1], baz = c[5] - c[2];
  const pax = px - c[0], pay = py - c[1], paz = pz - c[2];
  const h = Math.max(0, Math.min(1, (pax * bax + pay * bay + paz * baz) / (bax * bax + bay * bay + baz * baz)));
  const dx = pax - bax * h, dy = pay - bay * h, dz = paz - baz * h;
  return Math.sqrt(dx * dx + dy * dy + dz * dz) - (c[6] + (c[7] - c[6]) * h);
}
function sdEll(px, py, pz, e) { // approximate, good near the surface
  const x = (px - e[0]) / e[3], y = (py - e[1]) / e[4], z = (pz - e[2]) / e[5];
  const k0 = Math.sqrt(x * x + y * y + z * z);
  return (k0 - 1) * Math.min(e[3], e[4], e[5]);
}
function smin(a, b, k) { const h = Math.max(k - Math.abs(a - b), 0) / k; return Math.min(a, b) - h * h * k * 0.25; }

let _reg = "torso";
function sdf(x, y, z) {
  let d = 1e9, best = 1e9;
  for (const e of ells) { const v = sdEll(x, y, z, e); d = smin(d, v, e[7]); if (v < best) { best = v; _reg = e[6]; } }
  for (const c of caps) { const v = sdCap(x, y, z, c); d = smin(d, v, c[9]); if (v < best) { best = v; _reg = c[8]; } }
  return d;
}
export function bodySDF(x, y, z) { const d = sdf(x, y, z); return [d, _reg]; }
function gradient(x, y, z, out) {
  const e = 0.004;
  let nx = sdf(x + e, y, z) - sdf(x - e, y, z), ny = sdf(x, y + e, z) - sdf(x, y - e, z), nz = sdf(x, y, z + e) - sdf(x, y, z - e);
  const l = Math.hypot(nx, ny, nz) || 1;
  out[0] = nx / l; out[1] = ny / l; out[2] = nz / l;
}

// ------------------------------------------------------------------ anatomical weights
// The same formulas are in the vertex shader (for records, which have no stored weights), so a record
// and the structure around it move together when the body breathes.
const ss = (a, b, x) => { const t = Math.max(0, Math.min(1, (x - a) / (b - a))); return t * t * (3 - 2 * t); };
const band = (y, a, b, s) => ss(a - s, a + s, y) * (1 - ss(b - s, b + s, y));
export function anatomy(x, y, z, reg) {
  const ax = Math.abs(x);
  const chest = band(y, 0.29, 0.52, 0.05) * (1 - ss(0.15, 0.21, ax));
  const abdomen = band(y, 0.10, 0.28, 0.05) * (1 - ss(0.13, 0.18, ax)) * (0.45 + 0.55 * ss(-0.03, 0.06, z));
  const shoulders = Math.exp(-Math.pow(Math.hypot(ax - 0.19, y - 0.54) / 0.11, 2));
  const neck = band(y, 0.60, 0.70, 0.03) * (1 - ss(0.05, 0.09, ax));
  const head = ss(0.64, 0.72, y) * (1 - ss(0.12, 0.2, ax));
  const hand = reg === "arms" ? ss(-0.03, -0.19, y) * ss(0.22, 0.26, ax) : 0;
  return [chest, abdomen, shoulders, neck, head, hand];
}

// ------------------------------------------------------------------ the nervous tree
// A spine from the sacrum to the skull base, intercostal arcs around the rib cage, trunks into each limb,
// side branches off every trunk, twigs off every branch, and fine fibres into each finger and toe.
// Every segment keeps the distance along the tree from the spine's root (the sacrum), for the shader.
function spinePt(y) {
  return [0.012 * (1 - y / 0.66), y, -0.060 + 0.020 * Math.sin(y * 5.5 + 0.5) + 0.045 * ss(0.45, 0.68, y)];
}
function buildTree(r) {
  const segs = [], D = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
  const chain = (pts, d0, w) => {
    let d = d0; const cum = [d0];
    for (let k = 0; k < pts.length - 1; k++) { const len = D(pts[k], pts[k + 1]); segs.push({ a: pts[k], b: pts[k + 1], d0: d, len, w }); d += len; cum.push(d); }
    return cum;
  };
  const dSpine = y => (y - 0.03) * 1.03;
  const unit = () => { const v = [gauss(r), gauss(r), gauss(r)], l = Math.hypot(...v) || 1; return v.map(x => x / l); };
  // branches off a trunk: a branch, then two twigs off its end
  const sprout = (pts, cum, count, radius, w) => {
    for (let c = 0; c < count; c++) {
      const k = Math.floor(r() * (pts.length - 1)), t = r(), a = pts[k], b = pts[k + 1];
      const P = [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
      const d = cum[k] + (cum[k + 1] - cum[k]) * t, u = unit(), L = radius * (0.55 + 0.4 * r());
      const E = [P[0] + u[0] * L, P[1] + u[1] * L - 0.008, P[2] + u[2] * L];
      const M = [(P[0] + E[0]) / 2 + gauss(r) * 0.004, (P[1] + E[1]) / 2, (P[2] + E[2]) / 2 + gauss(r) * 0.004];
      const cb = chain([P, M, E], d, w * 0.6);
      for (let q = 0; q < 2; q++) { const v = unit(); chain([E, [E[0] + v[0] * L * 0.45, E[1] + v[1] * L * 0.45 - 0.006, E[2] + v[2] * L * 0.45]], cb[2], w * 0.3); }
    }
  };
  const spinePts = [0.03, 0.13, 0.23, 0.33, 0.43, 0.53, 0.64].map(spinePt);
  chain(spinePts, 0, 3);
  chain([spinePt(0.64), [0.006, 0.72, -0.04], [0.006, 0.78, -0.03]], dSpine(0.64), 3);
  // intercostal arcs: from the spine around the rib cage toward the sternum, sloping down to the front
  for (const s of [-1, 1]) for (let lv = 0; lv < 8; lv++) {
    const y0 = 0.52 - lv * 0.03, rx = 0.158 - 0.006 * lv, rz = 0.105 - 0.001 * lv, pts = [];
    for (let k = 0; k <= 9; k++) {
      const a = 0.3 + 2.6 * k / 9;
      pts.push([s * 0.80 * rx * Math.sin(a), y0 - 0.034 * a / Math.PI, 0.004 - 0.80 * rz * Math.cos(a)]);
    }
    chain(pts, dSpine(y0) + 0.02, 1.0);
  }
  for (const s of [-1, 1]) {
    const A = ARM[s], L = LEG[s], P = PALM[s];
    const arm = [spinePt(0.52), [s * 0.07, 0.552, -0.05], [s * 0.14, 0.558, -0.032], A.sh, A.el, A.wr, [P[0], P[1] + 0.012, P[2]]];
    const ca = chain(arm, dSpine(0.52), 3);
    sprout(arm.slice(3), ca.slice(3), 7, 0.045, 1.2);
    const dh = ca[ca.length - 1];
    for (const f of FINGERS[s]) {
      const cf = chain([[P[0], P[1] - 0.03, P[2]], ...f], dh, 1.0);
      const e = f[2];
      for (let q = 0; q < 2; q++) { const v = unit(); chain([e, [e[0] + v[0] * 0.012, e[1] + v[1] * 0.01 - 0.008, e[2] + v[2] * 0.012]], cf[3], 0.5); }
    }
    const leg = [spinePt(0.03), [s * 0.045, 0.018, -0.032], L.hip, L.kn, L.an, L.ball, L.toe];
    const cl = chain(leg, 0.02, 1.4);
    sprout(leg.slice(2), cl.slice(2), 12, 0.06, 1.2);
    for (let q = 0; q < 3; q++) chain([L.toe, [L.toe[0] + (q - 1) * 0.012, L.toe[1] - 0.002, L.toe[2] + 0.02]], cl[cl.length - 1], 0.6);
  }
  return segs;
}

// ------------------------------------------------------------------ sampling the body
// Layers (info.x): 0 membrane, 1 neural, 2 field, 3 atmosphere, 4 brain. info.y is the distance along the
// nervous tree (neural) or the depth into the brain, 0 cortex to 1 core (brain). info.z is the head weight,
// info.w the hand weight; anat holds chest, abdomen, shoulders, neck.
export const LAYER = { membrane: 0, neural: 1, field: 2, atmosphere: 3, brain: 4 };
const TREE_SPAN = 1.45;     // the longest path from the root, so distances normalise to about 0..1

export function sampleBody(n, seed = 11) {
  const r = rng(seed), pos = new Float32Array(n * 3), normal = new Float32Array(n * 3);
  const info = new Float32Array(n * 4), anat = new Float32Array(n * 4), region = new Array(n), layer = new Uint8Array(n);
  let i = 0;
  const nm = [0, 0, 1];
  const put = (x, y, z, lay, a, reg, nrm) => {
    pos[i * 3] = x; pos[i * 3 + 1] = y; pos[i * 3 + 2] = z;
    normal[i * 3] = nrm[0]; normal[i * 3 + 1] = nrm[1]; normal[i * 3 + 2] = nrm[2];
    const w = anatomy(x, y, z, reg);
    info[i * 4] = lay; info[i * 4 + 1] = a; info[i * 4 + 2] = lay === 4 ? 1 : w[4]; info[i * 4 + 3] = w[5];
    anat[i * 4] = w[0]; anat[i * 4 + 1] = w[1]; anat[i * 4 + 2] = w[2]; anat[i * 4 + 3] = w[3];
    layer[i] = lay; region[i] = reg; i++;
  };
  const nBrain = Math.floor(n * 0.10), nNeural = Math.floor(n * 0.13), nField = Math.floor(n * 0.07), nAtm = Math.floor(n * 0.08);
  const nMem = n - nBrain - nNeural - nField - nAtm;

  // brain: layered cortex shells (folded, with a longitudinal groove), then the thalamus, the corpus callosum,
  // a ridged cerebellum and the brainstem
  const BC = [0.006, 0.838, 0.0], BR = [0.074, 0.080, 0.086];
  const cortex = (s, f, count) => {
    for (let k = 0; k < count; k++) {
      const u = r() * Math.PI * 2, v = Math.acos(2 * r() - 1);
      const dx = Math.sin(v) * Math.cos(u), dy = Math.cos(v), dz = Math.sin(v) * Math.sin(u);
      let fac = s * (1 + f * Math.sin(9 * u + 3 * Math.sin(5 * v)) * Math.sin(7 * v + 2 * Math.cos(4 * u)));
      fac -= 0.10 * Math.exp(-Math.pow(dx / 0.07, 2)) * Math.max(0, dy) * s;
      const x = BC[0] + dx * BR[0] * fac, y = BC[1] + dy * BR[1] * fac, z = BC[2] + dz * BR[2] * fac;
      if (dy < -0.55 && dz < 0.2) continue;   // the cerebellum and stem sit there
      put(x, y, z, 4, 1 - s, "head", [dx, dy, dz]);
    }
  };
  const brainStart = i;
  cortex(1.0, 0.07, Math.floor(nBrain * 0.42)); cortex(0.80, 0.05, Math.floor(nBrain * 0.18)); cortex(0.60, 0.04, Math.floor(nBrain * 0.14));
  for (let k = 0; k < Math.floor(nBrain * 0.07); k++) put(0.006 + gauss(r) * 0.014, 0.835 + gauss(r) * 0.012, 0.005 + gauss(r) * 0.014, 4, 1, "head", nm);
  for (let k = 0; k < Math.floor(nBrain * 0.04); k++) { const t = r(); put(0.006 + gauss(r) * 0.005, 0.862 + 0.032 * Math.sin(Math.PI * t) + gauss(r) * 0.003, -0.048 + 0.096 * t, 4, 0.85, "head", nm); }
  for (let k = 0; k < Math.floor(nBrain * 0.11); k++) {
    const u = r() * Math.PI * 2, v = Math.acos(2 * r() - 1), rr = 1 + 0.12 * Math.sin(38 * Math.cos(v));
    put(0.006 + Math.sin(v) * Math.cos(u) * 0.044 * rr, 0.776 + Math.cos(v) * 0.024 * rr, -0.062 + Math.sin(v) * Math.sin(u) * 0.030 * rr, 4, 0.3, "head", [Math.sin(v) * Math.cos(u), Math.cos(v), Math.sin(v) * Math.sin(u)]);
  }
  while (i - brainStart < nBrain) { const t = r(); put(0.006 + gauss(r) * 0.009, 0.79 - 0.13 * t, -0.03 - 0.02 * t + gauss(r) * 0.009, 4, 0.45, "head", nm); }

  // the nervous tree
  const segs = buildTree(r), tot = segs.reduce((a, s) => a + s.len * s.w, 0), g = [0, 0, 1];
  const neuralEnd = i + nNeural;
  for (const sg of segs) {
    const cnt = Math.round(nNeural * sg.len * sg.w / tot);
    for (let k = 0; k < cnt && i < neuralEnd; k++) {
      const t = r();
      const x = sg.a[0] + (sg.b[0] - sg.a[0]) * t + gauss(r) * 0.0022, y = sg.a[1] + (sg.b[1] - sg.a[1]) * t + gauss(r) * 0.0022, z = sg.a[2] + (sg.b[2] - sg.a[2]) * t + gauss(r) * 0.0022;
      sdf(x, y, z); gradient(x, y, z, g);
      put(x, y, z, 1, Math.min(1, (sg.d0 + t * sg.len) / TREE_SPAN), _reg, g);
    }
  }
  while (i < neuralEnd) { const sg = segs[Math.floor(r() * 12)], t = r(); const x = sg.a[0] + (sg.b[0] - sg.a[0]) * t, y = sg.a[1] + (sg.b[1] - sg.a[1]) * t, z = sg.a[2] + (sg.b[2] - sg.a[2]) * t; sdf(x, y, z); put(x, y, z, 1, (sg.d0 + t * sg.len) / TREE_SPAN, _reg, nm); }

  // a sparse volumetric field inside the body
  const fieldEnd = i + nField;
  while (i < fieldEnd) {
    const x = (r() - 0.5) * 0.8, y = -0.97 + r() * 1.92, z = (r() - 0.5) * 0.36;
    const d = sdf(x, y, z);
    if (d < -0.03 && d > -0.09) { gradient(x, y, z, g); put(x, y, z, 2, 0, _reg, g); }
  }

  // points on the surface: pick a point near it, project it onto it, then place it up to 11 mm under the skin.
  // Silhouette bias: accept more readily where the normal turns away from the main view (+z).
  const surf = (box, bias) => {
    for (let guard = 0; guard < 4000; guard++) {
      const x = box[0] + r() * (box[1] - box[0]), y = box[2] + r() * (box[3] - box[2]), z = box[4] + r() * (box[5] - box[4]);
      const d = sdf(x, y, z);
      if (Math.abs(d) > 0.022) continue;   // a thin slab, so thin parts (neck, fingers) are not over-dense after projection
      gradient(x, y, z, g);
      const qx = x - g[0] * d, qy = y - g[1] * d, qz = z - g[2] * d;
      gradient(qx, qy, qz, g);
      const side = 1 - Math.abs(g[2]);
      if (r() > bias[0] + bias[1] * side * side) continue;
      if (sdf(qx + g[0] * 0.05, qy + g[1] * 0.05, qz + g[2] * 0.05) < 0.012 && r() < 0.8) continue;   // a crease, not a contour
      return [qx, qy, qz, g[0], g[1], g[2]];
    }
    return null;
  };
  const boxes = {
    body: [[-0.45, 0.45, -0.97, 0.95, -0.2, 0.2], [0.30, 0.70], 0.60],
    head: [[-0.12, 0.13, 0.68, 0.94, -0.13, 0.14], [0.55, 0.45], 0.18],
    handA: [[ARM[1].wr[0] - 0.07, ARM[1].wr[0] + 0.07, ARM[1].wr[1] - 0.22, ARM[1].wr[1] + 0.02, ARM[1].wr[2] - 0.05, ARM[1].wr[2] + 0.13], [0.7, 0.3], 0.06],
    handB: [[ARM[-1].wr[0] - 0.07, ARM[-1].wr[0] + 0.07, ARM[-1].wr[1] - 0.22, ARM[-1].wr[1] + 0.02, ARM[-1].wr[2] - 0.05, ARM[-1].wr[2] + 0.13], [0.7, 0.3], 0.06],
    feet: [[-0.24, 0.24, -0.96, -0.86, -0.07, 0.15], [0.6, 0.4], 0.04],
  };
  // atmosphere: points drawn out from the surface along its normal, thinning with distance
  const atmEnd = i + nAtm;
  while (i < atmEnd) {
    const s = surf(boxes.body[0], [0.5, 0.5]); if (!s) continue;
    const off = 0.025 + 0.24 * r() * r();
    put(s[0] + s[3] * off + gauss(r) * 0.012, s[1] + s[4] * off + gauss(r) * 0.012, s[2] + s[5] * off + gauss(r) * 0.012, 3, 0, _reg, [s[3], s[4], s[5]]);
  }
  // the membrane
  for (const [name, [box, bias, share]] of Object.entries(boxes)) {
    const end = name === "body" ? n : Math.min(n, i + Math.floor(nMem * share));
    const stop = name === "body" ? n : end;
    while (i < stop) {
      const s = surf(box, bias); if (!s) continue;
      const depth = r() * r() * 0.011;
      const x = s[0] - s[3] * depth, y = s[1] - s[4] * depth, z = s[2] - s[5] * depth;
      sdf(x, y, z);
      put(x, y, z, 0, 0, _reg, [s[3], s[4], s[5]]);
    }
  }
  return { pos, region, normal, info, anat, layer };
}

// Region volumes for entity anchors: points well inside each part of the body.
const DEEP = { head: -0.03, torso: -0.03, legs: -0.03, arms: -0.016 };
function sampleRegion(reg, count, r) {
  const out = [];
  let guard = 0;
  while (out.length < count && guard++ < count * 4000) {
    const x = (r() - 0.5) * 0.8, y = -0.97 + r() * 1.92, z = (r() - 0.5) * 0.36;
    const [d, rr] = bodySDF(x, y, z);
    if (d < (DEEP[reg] ?? -0.008) && rr === reg) out.push([x, y, z]);   // records sit well inside the silhouette, so their halos do not rough its edge
  }
  while (out.length < count) out.push([0, 0.3, 0]);
  return out;
}

const REGION_AXIS = { // how each region is ordered, so semantic neighbours sit side by side
  head: p => Math.atan2(p[2], p[0]) + p[1] * 3,
  torso: p => p[1] * 4 + p[0],
  arms: p => (p[0] < 0 ? -1 : 1) * (1 - p[1]),
  legs: p => (p[0] < 0 ? -1 : 1) * (1 - p[1]),
};

// ------------------------------------------------------------------ forms
// Each returns Float32Array(3*E) of entity positions.
export const FORMS = ["human", "constellation", "network", "timeline", "grid", "execution", "hypotheses", "mastery"];

export function humanEntities(model) {
  const E = model.entities.length, out = new Float32Array(E * 3), r = rng(5);
  const byRegion = {};
  model.entities.forEach((e, i) => { (byRegion[e.region] = byRegion[e.region] || []).push(i); });
  for (const [reg, idx] of Object.entries(byRegion)) {
    const anchors = sampleRegion(reg, idx.length, r);
    const key = REGION_AXIS[reg] || REGION_AXIS.torso;
    anchors.sort((a, b) => key(a) - key(b));
    idx.sort((a, b) => model.semantic(a) - model.semantic(b));
    idx.forEach((ei, k) => out.set(anchors[k], ei * 3));
  }
  return out;
}

export function constellationEntities(model) {
  const E = model.entities.length, out = new Float32Array(E * 3);
  model.entities.forEach((e, i) => {
    const [x, y, z] = e.xyz || [0, 0, 0];
    out[i * 3] = x * 1.25; out[i * 3 + 1] = 0.15 + y * 0.75; out[i * 3 + 2] = z * 1.25;
  });
  return out;
}

export function networkEntities(model) {
  // force layout seeded from the semantic positions: springs along links, repulsion on a grid
  const E = model.entities.length, p = constellationEntities(model), v = new Float32Array(E * 3);
  const links = model.links, iters = E > 1500 ? 60 : 140, cell = 0.25;
  for (let it = 0; it < iters; it++) {
    const grid = new Map();
    for (let i = 0; i < E; i++) {
      const k = `${Math.floor(p[i * 3] / cell)},${Math.floor(p[i * 3 + 1] / cell)},${Math.floor(p[i * 3 + 2] / cell)}`;
      (grid.get(k) || grid.set(k, []).get(k)).push(i);
    }
    for (let i = 0; i < E; i++) {
      const cx = Math.floor(p[i * 3] / cell), cy = Math.floor(p[i * 3 + 1] / cell), cz = Math.floor(p[i * 3 + 2] / cell);
      for (let dx = -1; dx <= 1; dx++) for (let dy = -1; dy <= 1; dy++) for (let dz = -1; dz <= 1; dz++) {
        const g = grid.get(`${cx + dx},${cy + dy},${cz + dz}`);
        if (!g) continue;
        for (const j of g) {
          if (j <= i) continue;
          let ax = p[i * 3] - p[j * 3], ay = p[i * 3 + 1] - p[j * 3 + 1], az = p[i * 3 + 2] - p[j * 3 + 2];
          const d2 = ax * ax + ay * ay + az * az + 1e-4;
          if (d2 > cell * cell) continue;
          const f = 0.0009 / d2;
          ax *= f; ay *= f; az *= f;
          v[i * 3] += ax; v[i * 3 + 1] += ay; v[i * 3 + 2] += az;
          v[j * 3] -= ax; v[j * 3 + 1] -= ay; v[j * 3 + 2] -= az;
        }
      }
    }
    for (const l of links) {
      const a = l.ai, b = l.bi;
      const dx = p[b * 3] - p[a * 3], dy = p[b * 3 + 1] - p[a * 3 + 1], dz = p[b * 3 + 2] - p[a * 3 + 2];
      const d = Math.sqrt(dx * dx + dy * dy + dz * dz) + 1e-6, f = (d - 0.16) * 0.02 / d;
      v[a * 3] += dx * f; v[a * 3 + 1] += dy * f; v[a * 3 + 2] += dz * f;
      v[b * 3] -= dx * f; v[b * 3 + 1] -= dy * f; v[b * 3 + 2] -= dz * f;
    }
    for (let i = 0; i < E * 3; i++) {
      const c = (i % 3 === 1 ? 0.15 : 0);
      v[i] += (c - p[i]) * 0.002; // gentle pull to the centre
      p[i] += Math.max(-0.05, Math.min(0.05, v[i]));
      v[i] *= 0.82;
    }
  }
  return p;
}

export function timelineEntities(model) {
  // a rising helix: time runs up and around; each kind keeps its own lane (radius)
  const E = model.entities.length, out = new Float32Array(E * 3);
  const ts = model.entities.map(e => (e.t ? Date.parse(e.t) : NaN));
  const valid = ts.filter(t => !isNaN(t));
  const t0 = valid.length ? Math.min(...valid) : 0, t1 = valid.length ? Math.max(...valid) : 1;
  const order = [...Array(E).keys()].sort((a, b) => (ts[a] || 0) - (ts[b] || 0) || a - b);
  const kinds = model.kindList;
  order.forEach((i, rank) => {
    const u = (t1 > t0 && !isNaN(ts[i])) ? (ts[i] - t0) / (t1 - t0) : rank / Math.max(1, E - 1);
    const w = 0.7 * u + 0.3 * rank / Math.max(1, E - 1); // even out bursts recorded in one session
    const ang = w * Math.PI * 2 * 2.25, lane = kinds.indexOf(model.entities[i].kind);
    const rad = 0.55 + 0.035 * lane;
    out[i * 3] = Math.cos(ang) * rad; out[i * 3 + 1] = -0.85 + w * 1.85; out[i * 3 + 2] = Math.sin(ang) * rad;
  });
  return out;
}

export const GRID = { top: 0.86, height: 1.42, left: -1.1, width: 2.2 };
export function gridEntities(model) {
  // horizontal bands, one per kind, oldest first left to right: the archive laid flat
  const E = model.entities.length, out = new Float32Array(E * 3), kinds = model.kindList, n = kinds.length;
  const rows = {};
  model.entities.forEach((e, i) => { (rows[e.kind] = rows[e.kind] || []).push(i); });
  kinds.forEach((k, ri) => {
    const idx = (rows[k] || []).sort((a, b) => String(model.entities[a].t).localeCompare(String(model.entities[b].t)) || a - b);
    const y = GRID.top - (ri + 0.5) * GRID.height / n, perRow = Math.max(1, Math.min(idx.length, 64));
    idx.forEach((ei, j) => {
      const sub = Math.floor(j / perRow), col = j % perRow;
      out[ei * 3] = GRID.left + GRID.width * (col + 0.5) / perRow;
      out[ei * 3 + 1] = y + sub * 0.012;
      out[ei * 3 + 2] = 0.03;
    });
  });
  return out;
}

function layered(model, members, depOf) {
  // a left-to-right layout of a dependency graph: layer = longest path from a root
  const layer = new Map();
  const visit = (i, seen = new Set()) => {
    if (layer.has(i)) return layer.get(i);
    if (seen.has(i)) return 0;
    seen.add(i);
    const deps = depOf(i).filter(j => members.has(j));
    const L = deps.length ? 1 + Math.max(...deps.map(j => visit(j, seen))) : 0;
    layer.set(i, L);
    return L;
  };
  members.forEach(i => visit(i));
  return layer;
}

export function executionEntities(model) {
  // goals, runs, plans -> agents, objectives -> tasks -> evidence and claims, left to right.
  const E = model.entities.length, out = new Float32Array(E * 3);
  const exec = new Set(["project", "goal", "run", "agent", "task", "plan", "objective", "claim", "evidence"]);
  const members = new Set(model.entities.map((e, i) => exec.has(e.kind) ? i : -1).filter(i => i >= 0));
  const parents = i => model.out[i].filter(l => ["part_of", "ran_for", "depends_on", "serves"].includes(l.rel)).map(l => l.bi)
    .concat(model.inn[i].filter(l => l.rel === "evidence").map(l => l.ai));
  const layer = layered(model, members, parents);
  const maxL = Math.max(1, ...layer.values());
  const cols = {};
  members.forEach(i => { const L = layer.get(i) || 0; (cols[L] = cols[L] || []).push(i); });
  for (const [L, idx] of Object.entries(cols)) {
    idx.sort((a, b) => model.semantic(a) - model.semantic(b));
    idx.forEach((i, k) => {
      const n = idx.length;
      out[i * 3] = -1.2 + 2.4 * (+L) / maxL;
      out[i * 3 + 1] = 0.12 + (n > 1 ? (k / (n - 1) - 0.5) * Math.min(1.5, 0.11 * n) : 0);
      out[i * 3 + 2] = 0.12 * Math.sin(k * 1.7 + +L);
    });
  }
  background(model, out, members, 2.4);
  return out;
}

// A peak's height: the person's effective probability where they hold a belief in it (beliefs.py),
// otherwise the model's estimate, which the page labels as an estimate, not a measurement.
export function peakP(e) {
  const b = e.meta && e.meta.belief;
  if (b && b.effective != null) return b.effective;
  return e.meta && e.meta.p_claim_holds != null ? e.meta.p_claim_holds : null;
}
// hypotheses and debates are peaks; so is a claim once the person has said how sure they are of it
export function isPeak(e) {
  return e.kind === "hypothesis" || e.kind === "debate" || (e.kind === "claim" && !!(e.meta && e.meta.belief && e.meta.belief.effective != null));
}

export function hypothesesEntities(model) {
  // each hypothesis is a peak (height = your effective probability, else the model's estimate); what
  // supports it rings its base, what argues against it sits in the valleys beyond.
  const E = model.entities.length, out = new Float32Array(E * 3);
  const hyps = model.entities.map((e, i) => isPeak(e) ? i : -1).filter(i => i >= 0);
  const members = new Set();
  const peaks = [];
  hyps.forEach((h, k) => {
    const ang = k / Math.max(1, hyps.length) * Math.PI * 2 + 0.4, R = hyps.length > 1 ? 0.62 : 0;
    const p = peakP(model.entities[h]);
    const cx = Math.cos(ang) * R, cz = Math.sin(ang) * R, top = -0.55 + 1.1 * (p == null ? 0.5 : p);
    out.set([cx, top, cz], h * 3); members.add(h);
    peaks.push({ x: cx, z: cz, h: top + 0.62, s: 0.22, i: h });
    const around = model.inn[h];
    let ka = 0, kc = 0, kx = 0;
    const nA = around.filter(l => l.rel === "supports").length || 1;
    const nC = around.filter(l => l.rel === "contradicts").length || 1;
    for (const l of around) {
      const j = l.ai; members.add(j);
      if (l.rel === "supports") {
        const a = ka++ / nA * Math.PI * 2, rr = 0.11 + 0.08 * (1 - model.entities[j].weight);
        out.set([cx + Math.cos(a) * rr, top - 0.16 - 0.1 * (1 - model.entities[j].weight), cz + Math.sin(a) * rr], j * 3);
      } else if (l.rel === "contradicts") {
        const a = ang + (kc++ / nC - 0.5) * 1.3, rr = 0.34;
        out.set([cx + Math.cos(a) * rr, -0.6 + (model.entities[j].kind === "alternative" ? 0.25 : 0), cz + Math.sin(a) * rr], j * 3);
      } else if (l.rel === "tests") {
        out.set([cx * 0.4, top + 0.18, cz * 0.4], j * 3);
      } else if (l.rel === "revises") {
        kx++;
      }
    }
  });
  background(model, out, members, 2.3);
  model._peaks = peaks;
  return out;
}

export function masteryEntities(model) {
  // the skill tree by path ("mathematics / linear algebra / eigenvalues"): domains inside,
  // skills outside; height is mastery (gaps sink).
  const E = model.entities.length, out = new Float32Array(E * 3);
  const skills = model.entities.map((e, i) => e.kind === "skill" ? i : -1).filter(i => i >= 0);
  const domains = [...new Set(skills.map(i => (model.entities[i].meta.path || [])[0] || "skills"))].sort();
  const members = new Set(skills);
  const tree = {};
  skills.forEach(i => {
    const path = model.entities[i].meta.path || [model.entities[i].label];
    const d = path[0] || "skills", mid = path.length > 2 ? path[1] : "";
    ((tree[d] = tree[d] || {})[mid] = tree[d][mid] || []).push(i);
  });
  const nodes = [];
  domains.forEach((d, di) => {
    const a0 = di / domains.length * Math.PI * 2, span = Math.PI * 2 / domains.length;
    const mids = Object.keys(tree[d]).sort();
    nodes.push({ label: d, x: Math.cos(a0 + span / 2) * 0.22, y: -0.5, z: Math.sin(a0 + span / 2) * 0.22, level: 0 });
    mids.forEach((m, mi) => {
      const am = a0 + span * (mi + 0.5) / mids.length;
      if (m) nodes.push({ label: m, x: Math.cos(am) * 0.55, y: -0.48, z: Math.sin(am) * 0.55, level: 1, parent: d });
      const leaf = tree[d][m];
      leaf.forEach((i, li) => {
        const al = a0 + span * (mi + (li + 0.5) / leaf.length) / mids.length;
        const p = model.entities[i].meta.p_mastery || 0;
        out.set([Math.cos(al) * 0.95, -0.45 + p * 1.05, Math.sin(al) * 0.95], i * 3);
      });
    });
  });
  model._treeNodes = nodes;
  background(model, out, members, 2.3);
  return out;
}

function background(model, out, members, R) {
  // entities a form is not about keep their particle: a quiet ring far behind, out of focus
  const rest = model.entities.map((e, i) => members.has(i) ? -1 : i).filter(i => i >= 0);
  rest.forEach((i, k) => {
    const a = k / Math.max(1, rest.length) * Math.PI * 2;
    out[i * 3] = Math.cos(a) * R; out[i * 3 + 1] = -0.9 + 0.05 * Math.sin(k); out[i * 3 + 2] = Math.sin(a) * R;
  });
  model._focus = members;
}

export const ENTITY_FORMS = {
  human: humanEntities, constellation: constellationEntities, network: networkEntities,
  timeline: timelineEntities, grid: gridEntities, execution: executionEntities,
  hypotheses: hypothesesEntities, mastery: masteryEntities,
};

// ------------------------------------------------------------------ substrate per form
// The dim particles: structure, not records. Each belongs to the entity nearest it in the body
// (`parent`), so when an entity activates, its part of the body lights.
export function substrateFor(form, model, ent, body, parent, seeds) {
  const S = parent.length, out = new Float32Array(S * 3), r = rng(17 + FORMS.indexOf(form));
  const E = model.entities.length;
  if (form === "human") { out.set(body.pos); return out; }
  if (form === "constellation") {
    for (let s = 0; s < S; s++) {
      const p = parent[s], u = seeds[s];
      if (u < 0.7 && p >= 0) { // nebula around its entity
        const spread = 0.035 + 0.06 * (model.entities[p].weight || 0.5);
        out[s * 3] = ent[p * 3] + gauss(r) * spread; out[s * 3 + 1] = ent[p * 3 + 1] + gauss(r) * spread * 0.7;
        out[s * 3 + 2] = ent[p * 3 + 2] + gauss(r) * spread;
      } else { // the galactic disc: logarithmic spiral arms
        const arm = Math.floor(r() * 3), t = Math.pow(r(), 0.6), ang = arm * 2.094 + t * 5.2 + gauss(r) * 0.25;
        const rad = 0.1 + t * 1.35;
        out[s * 3] = Math.cos(ang) * rad; out[s * 3 + 1] = -0.25 + gauss(r) * 0.03 * (1.2 - t); out[s * 3 + 2] = Math.sin(ang) * rad;
      }
    }
    return out;
  }
  if (form === "network" || form === "execution") {
    const links = form === "execution" ? model.links.filter(l => model._focus.has(l.ai) && model._focus.has(l.bi)) : model.links;
    for (let s = 0; s < S; s++) {
      const u = seeds[s];
      if (links.length && u < 0.8) { // filaments: particles strung along each relation
        const l = links[s % links.length], t = r();
        const a = l.ai * 3, b = l.bi * 3, bow = Math.sin(t * Math.PI) * 0.03;
        out[s * 3] = ent[a] + (ent[b] - ent[a]) * t + gauss(r) * 0.006;
        out[s * 3 + 1] = ent[a + 1] + (ent[b + 1] - ent[a + 1]) * t + bow + gauss(r) * 0.006;
        out[s * 3 + 2] = ent[a + 2] + (ent[b + 2] - ent[a + 2]) * t + gauss(r) * 0.006;
      } else { // a faint halo around each entity
        const p = parent[s] >= 0 ? parent[s] : Math.floor(r() * E);
        out[s * 3] = ent[p * 3] + gauss(r) * 0.025; out[s * 3 + 1] = ent[p * 3 + 1] + gauss(r) * 0.025;
        out[s * 3 + 2] = ent[p * 3 + 2] + gauss(r) * 0.025;
      }
    }
    return out;
  }
  if (form === "timeline") { // the helix itself, in strands, and a ring for each tenth of the span
    for (let s = 0; s < S; s++) {
      const u = r(), strand = Math.floor(r() * 5);
      if (seeds[s] < 0.85) {
        const ang = u * Math.PI * 2 * 2.25, rad = 0.52 + strand * 0.03 + gauss(r) * 0.004;
        out[s * 3] = Math.cos(ang) * rad; out[s * 3 + 1] = -0.85 + u * 1.85 + gauss(r) * 0.004; out[s * 3 + 2] = Math.sin(ang) * rad;
      } else {
        const ring = Math.floor(r() * 10) / 10, a = r() * Math.PI * 2;
        out[s * 3] = Math.cos(a) * 0.95; out[s * 3 + 1] = -0.85 + ring * 1.85; out[s * 3 + 2] = Math.sin(a) * 0.95;
      }
    }
    return out;
  }
  if (form === "grid") { // each band filled by the structure of its kind: dense where a kind is large
    const kinds = model.kindList, n = kinds.length, bandH = GRID.height / n;
    for (let s = 0; s < S; s++) {
      const p = parent[s], ri = p >= 0 ? kinds.indexOf(model.entities[p].kind) : Math.floor(r() * n);
      out[s * 3] = GRID.left - 0.04 + (GRID.width + 0.08) * r();
      out[s * 3 + 1] = GRID.top - (ri + 0.5) * bandH + (r() - 0.5) * bandH * 0.58;
      out[s * 3 + 2] = (r() - 0.5) * 0.03;
    }
    return out;
  }
  if (form === "hypotheses") { // the landscape: a height field with a peak per hypothesis
    const peaks = model._peaks || [], side = Math.ceil(Math.sqrt(S));
    for (let s = 0; s < S; s++) {
      const gx = (s % side) / side, gz = Math.floor(s / side) / side;
      const x = (gx - 0.5) * 2.6 + (r() - 0.5) * 0.01, z = (gz - 0.5) * 2.6 + (r() - 0.5) * 0.01;
      let y = -0.78;
      for (const p of peaks) { const d2 = (x - p.x) ** 2 + (z - p.z) ** 2; y += p.h * Math.exp(-d2 / (2 * p.s * p.s)); }
      y += 0.015 * Math.sin(x * 9) * Math.cos(z * 7);
      out[s * 3] = x; out[s * 3 + 1] = y - 0.05; out[s * 3 + 2] = z;
    }
    return out;
  }
  if (form === "mastery") { // branches from domain to area to skill, and a ground disc
    const nodes = model._treeNodes || [], skills = model.entities.map((e, i) => e.kind === "skill" ? i : -1).filter(i => i >= 0);
    const segs = [];
    for (const n of nodes) {
      if (n.level === 1) { const d = nodes.find(m => m.level === 0 && m.label === n.parent); if (d) segs.push([d.x, d.y, d.z, n.x, n.y, n.z]); }
      else segs.push([0, -0.62, 0, n.x, n.y, n.z]);
    }
    skills.forEach(i => {
      const path = model.entities[i].meta.path || [];
      const n = nodes.find(m => m.level === 1 && m.label === path[1] && m.parent === path[0]) ||
                nodes.find(m => m.level === 0 && m.label === path[0]);
      if (n) segs.push([n.x, n.y, n.z, ent[i * 3], ent[i * 3 + 1], ent[i * 3 + 2]]);
    });
    for (let s = 0; s < S; s++) {
      if (segs.length && seeds[s] < 0.7) {
        const g = segs[s % segs.length], t = r();
        out[s * 3] = g[0] + (g[3] - g[0]) * t + gauss(r) * 0.004; out[s * 3 + 1] = g[1] + (g[4] - g[1]) * t + gauss(r) * 0.004;
        out[s * 3 + 2] = g[2] + (g[5] - g[2]) * t + gauss(r) * 0.004;
      } else {
        const a = r() * Math.PI * 2, rad = Math.sqrt(r()) * 1.15;
        out[s * 3] = Math.cos(a) * rad; out[s * 3 + 1] = -0.64; out[s * 3 + 2] = Math.sin(a) * rad;
      }
    }
    return out;
  }
  out.set(body.pos);
  return out;
}

// Each body particle's nearest entity (in the human form), through a uniform grid.
export function assignParents(bodyPos, entPos, E) {
  const S = bodyPos.length / 3, parent = new Int32Array(S).fill(-1);
  if (!E) return parent;
  const cell = 0.08, grid = new Map(), key = (x, y, z) => `${x},${y},${z}`;
  for (let i = 0; i < E; i++) {
    const k = key(Math.floor(entPos[i * 3] / cell), Math.floor(entPos[i * 3 + 1] / cell), Math.floor(entPos[i * 3 + 2] / cell));
    (grid.get(k) || grid.set(k, []).get(k)).push(i);
  }
  for (let s = 0; s < S; s++) {
    const x = bodyPos[s * 3], y = bodyPos[s * 3 + 1], z = bodyPos[s * 3 + 2];
    const cx = Math.floor(x / cell), cy = Math.floor(y / cell), cz = Math.floor(z / cell);
    let best = -1, bd = 1e9;
    for (let ring = 1; ring <= 4 && best < 0; ring++) {
      for (let dx = -ring; dx <= ring; dx++) for (let dy = -ring; dy <= ring; dy++) for (let dz = -ring; dz <= ring; dz++) {
        const g = grid.get(key(cx + dx, cy + dy, cz + dz));
        if (!g) continue;
        for (const i of g) {
          const d = (entPos[i * 3] - x) ** 2 + (entPos[i * 3 + 1] - y) ** 2 + (entPos[i * 3 + 2] - z) ** 2;
          if (d < bd) { bd = d; best = i; }
        }
      }
    }
    parent[s] = best;
  }
  return parent;
}
