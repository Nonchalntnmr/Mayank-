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

// The body is the same 42,000 points for everyone (a fixed seed), so the build computes it once and ships it:
// a gzipped binary (scripts/mayank_body.mjs), read back here in a few milliseconds instead of computed in
// about 0.7 s. A missing or unreadable file is never an error: the points are computed, exactly as before.
const BODY_REGIONS = ["torso", "head", "legs", "arms"];
export function packBody(b) {
  const n = b.layer.length, out = new Uint8Array(8 + n * 56 + 2 * n);
  new Uint32Array(out.buffer, 0, 2).set([0x3144424d, n]);                  // "MBD1", count
  let o = 8;
  for (const a of [b.pos, b.normal, b.info, b.anat]) { new Float32Array(out.buffer, o, a.length).set(a); o += a.length * 4; }
  out.set(b.layer, o); o += n;
  for (let i = 0; i < n; i++) out[o + i] = BODY_REGIONS.indexOf(b.region[i]);
  return out;
}
export function unpackBody(buf, n) {
  const u = buf instanceof Uint8Array ? buf : new Uint8Array(buf);
  if (u.byteLength !== 8 + n * 58 || u.byteOffset % 4) {                   // aligned copy when the view is not
    if (u.byteLength !== 8 + n * 58) return null;
    return unpackBody(u.slice(), n);
  }
  const h = new Uint32Array(u.buffer, u.byteOffset, 2);
  if (h[0] !== 0x3144424d || h[1] !== n) return null;
  let o = u.byteOffset + 8;
  const f = len => { const a = new Float32Array(u.buffer, o, len); o += len * 4; return a; };
  const pos = f(n * 3), normal = f(n * 3), info = f(n * 4), anat = f(n * 4);
  const layer = u.slice(o - u.byteOffset, o - u.byteOffset + n), codes = u.subarray(o - u.byteOffset + n, o - u.byteOffset + 2 * n);
  const region = new Array(n);
  for (let i = 0; i < n; i++) { region[i] = BODY_REGIONS[codes[i]]; if (!region[i]) return null; }
  return { pos, region, normal, info, anat, layer };
}
// the body for n points. A worker that computes the points and a fetch of the shipped file run side by side and
// the first to finish wins, so a slow connection never waits longer than computing would take, and neither path
// blocks the main thread. The worker goes first and the fetch starts once the worker's code has arrived (or
// at once, with no worker), at low priority, so the 1.2 MB download does not starve the page's own files on a
// slow link; whichever loses is stopped. Without fetch, a worker or the file: computed here, as before.
export function loadBody(n, seed = 11, url = `/static/mayank-body-${n}.bin.gz`, workerUrl = "/static/mayank-body-worker.js") {
  return new Promise(resolve => {
    let done = false, worker = null, failed = 0, started = false;
    const abort = typeof AbortController === "function" ? new AbortController() : null;
    const finish = b => { if (done) return; done = true; if (worker) worker.terminate(); if (abort) abort.abort(); resolve(b); };
    const lose = () => { if (!done && ++failed === 2) finish(sampleBody(n, seed)); };   // both ways failed: compute here
    const get = () => {
      if (started) return; started = true;
      if (!(seed === 11 && url && typeof fetch === "function" && typeof DecompressionStream === "function")) return lose();
      fetch(url, { priority: "low", signal: abort && abort.signal }).then(r => r.ok ? new Response(r.body.pipeThrough(new DecompressionStream("gzip"))).arrayBuffer() : null)
        .then(buf => { const b = buf && unpackBody(new Uint8Array(buf), n); b ? finish(b) : lose(); }, lose);
    };
    if (typeof Worker === "function" && workerUrl) {
      try {
        worker = new Worker(workerUrl, { type: "module" });
        worker.onmessage = e => { if (e.data && e.data.hello) get(); else finish(e.data); };
        worker.onerror = () => { if (worker) worker.terminate(); worker = null; get(); lose(); };
        worker.postMessage({ n, seed });
        setTimeout(get, 400);        // the worker's code is slow to arrive: the file is not waiting on it any longer
        return;
      } catch (_) { worker = null; }
    }
    lose(); get();
  });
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
export const FORMS = ["human", "constellation", "network", "timeline", "grid", "execution", "hypotheses", "mastery", "intention", "you"];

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

// ------------------------------------------------------------------ shared structure
// Relations fall into four families, each with its own colour and motion, so a network reads as a structure
// and not a hairball. `flow` is the direction a packet travels along the relation (+1 from a to b, -1 from b to a, 0 none).
export const EDGE_GROUPS = [
  { key: "supports", name: "supports · evidence · tests", rels: ["supports", "evidence", "tests", "produced"], color: [0.98, 0.84, 0.66], flow: 1, w: 2.0 },
  { key: "contradicts", name: "contradicts", rels: ["contradicts", "interrogates"], color: [0.96, 0.62, 0.20], flow: 0, w: 3.0 },
  { key: "derived", name: "derived · depends on · supersedes", rels: ["derived_from", "supersedes", "revises", "rests_on", "depends_on", "serves", "follows"], color: [0.44, 0.76, 0.86], flow: -1, w: 1.5 },
  { key: "structure", name: "part of · informed · linked", rels: ["part_of", "ran_for", "informed", "links_to", "used", "served_by", "debates"], color: [0.58, 0.52, 0.80], flow: 0, w: 0.55 },
];
const REL_GROUP = {};
EDGE_GROUPS.forEach((g, i) => g.rels.forEach(r => { REL_GROUP[r] = i; }));
export function relGroup(rel) { return REL_GROUP[rel] ?? 3; }

const sub3 = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const len3 = a => Math.hypot(a[0], a[1], a[2]);

// k-means over the records' own semantic positions (the store's embedder, projected). Deterministic.
// Each cluster carries its dominant kinds, the record nearest its centre, and how spread it is.
export function semanticClusters(model, kWanted) {
  const E = model.entities.length;
  if (model._cl && model._cl.E === E) return model._cl;
  const pts = model.entities.map(e => e.xyz || [0, 0, 0]);
  const k = Math.max(1, Math.min(kWanted || Math.round(Math.sqrt(E / 5)), 10, E));
  const id = new Int16Array(E);
  let cen = [];
  if (E) {
    const r = rng(101);
    cen.push(pts[Math.floor(r() * E)].slice());
    while (cen.length < k) {
      const d = pts.map(p => Math.min(...cen.map(c => (p[0] - c[0]) ** 2 + (p[1] - c[1]) ** 2 + (p[2] - c[2]) ** 2)));
      const sum = d.reduce((a, b) => a + b, 0) || 1;
      let x = r() * sum, j = 0;
      for (; j < E - 1; j++) { x -= d[j]; if (x <= 0) break; }
      cen.push(pts[j].slice());
    }
    for (let it = 0; it < 16; it++) {
      for (let i = 0; i < E; i++) {
        let best = 0, bd = 1e9;
        for (let c = 0; c < k; c++) { const d = (pts[i][0] - cen[c][0]) ** 2 + (pts[i][1] - cen[c][1]) ** 2 + (pts[i][2] - cen[c][2]) ** 2; if (d < bd) { bd = d; best = c; } }
        id[i] = best;
      }
      const sum = cen.map(() => [0, 0, 0, 0]);
      for (let i = 0; i < E; i++) { const s = sum[id[i]]; s[0] += pts[i][0]; s[1] += pts[i][1]; s[2] += pts[i][2]; s[3]++; }
      cen = cen.map((c, j) => sum[j][3] ? [sum[j][0] / sum[j][3], sum[j][1] / sum[j][3], sum[j][2] / sum[j][3]] : c);
    }
  }
  // order the clusters along the first axis, so ids are stable in meaning and a sweep reads left to right
  const order = [...Array(cen.length).keys()].sort((a, b) => cen[a][0] - cen[b][0]);
  const remap = new Int16Array(cen.length); order.forEach((o, n) => { remap[o] = n; });
  for (let i = 0; i < E; i++) id[i] = remap[id[i]];
  const centers = order.map(o => cen[o]);
  const clusters = centers.map((c, n) => ({ n, center: c, members: [], kinds: {}, spread: 0, central: -1 }));
  for (let i = 0; i < E; i++) { const c = clusters[id[i]]; c.members.push(i); c.kinds[model.entities[i].kind] = (c.kinds[model.entities[i].kind] || 0) + 1; }
  for (const c of clusters) {
    let best = 1e9, s = 0;
    for (const i of c.members) {
      const d = (pts[i][0] - c.center[0]) ** 2 + (pts[i][1] - c.center[1]) ** 2 + (pts[i][2] - c.center[2]) ** 2;
      s += d; if (d < best) { best = d; c.central = i; }
    }
    c.spread = c.members.length ? Math.sqrt(s / c.members.length) : 0;
    c.kindList = Object.entries(c.kinds).sort((a, b) => b[1] - a[1]);
  }
  return (model._cl = { E, id, clusters });
}

// ------------------------------------------------------------------ curves: bundled, flowing, arced
// Every relation is drawn, and every particle strung along one, on the same cubic Bezier, so the filament
// and the line agree. `style` says how it bends: "bundle" pulls the path toward the two clusters' centres
// (edge bundling in the manner of Holten), "flow" leaves and enters horizontally (a channel), "arc" lifts.
export function edgeControls(style, a, b, ca, cb, out) {
  const d = sub3(b, a), L = len3(d);
  if (style === "flow") {
    const k = Math.min(0.45, Math.max(0.12, Math.abs(d[0]) * 0.4)), sg = d[0] >= 0 ? 1 : -1;   // leave and enter along the direction of travel: no loops
    out[0] = [a[0] + sg * k, a[1], a[2]]; out[1] = [b[0] - sg * k, b[1], b[2]]; return out;
  }
  if (style === "bundle" && ca && cb) {
    const beta = 0.5;                      // a gentle pull toward the clusters, not a loop
    for (let j = 0; j < 2; j++) {
      const t = (j + 1) / 3, c = j ? cb : ca;
      out[j] = [0, 1, 2].map(i => beta * c[i] + (1 - beta) * (a[i] + d[i] * t));
    }
    return out;
  }
  const lift = 0.1 * L, mid = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2 + lift, (a[2] + b[2]) / 2];
  out[0] = [a[0] + (mid[0] - a[0]) * 0.8, a[1] + (mid[1] - a[1]) * 0.9, a[2] + (mid[2] - a[2]) * 0.8];
  out[1] = [b[0] + (mid[0] - b[0]) * 0.8, b[1] + (mid[1] - b[1]) * 0.9, b[2] + (mid[2] - b[2]) * 0.8];
  return out;
}
export function bezierAt(a, c1, c2, b, t, out, o = 0) {
  const u = 1 - t, w0 = u * u * u, w1 = 3 * u * u * t, w2 = 3 * u * t * t, w3 = t * t * t;
  for (let i = 0; i < 3; i++) out[o + i] = w0 * a[i] + w1 * c1[i] + w2 * c2[i] + w3 * b[i];
  return out;
}

// How much of a relation to draw given how far apart its ends are: nothing crosses the whole scene. Short ones are
// full, and a relation fades out as it grows long (earlier in the network, later in execution, whose columns are far apart).
export function linkFade(form, ent, l, lim = 0) {
  const d = Math.hypot(ent[l.ai * 3] - ent[l.bi * 3], ent[l.ai * 3 + 1] - ent[l.bi * 3 + 1], ent[l.ai * 3 + 2] - ent[l.bi * 3 + 2]);
  const L = lim || (form === "execution" || form === "intention" ? 1.7 : form === "network" ? 1.2 : 1.3), t = Math.max(0, Math.min(1, (d - 0.5 * L) / (0.8 * L)));
  return 1 - t * t * (3 - 2 * t);
}
// Which relations a form draws as its own structure. Contradictions are drawn in every form (the page adds those).
export function formLinks(form, model, focus = model._focus, lay = model._lay) {
  if (form === "network") return model.links;
  if ((form === "execution" || form === "hypotheses") && focus) return model.links.filter(l => focus.has(l.ai) && focus.has(l.bi));
  if (form === "intention") return (lay && lay.tree) || [];     // the chains each trail is made of: that form's own layout, passed in
  return [];
}
const FORM_CURVE = { network: "bundle", execution: "flow", hypotheses: "arc", intention: "flow" };
const FLOWS_RIGHT = new Set(["execution", "intention"]);       // forms whose relations run toward the right: work toward what it is for
// A curve function for a form over a set of entity positions: (link, n, out) fills out with n + 1 points (x, y, z).
export function makeCurves(form, model, ent) {
  const style = FORM_CURVE[form] || "arc", cl = model._cl && model._cl.E === model.entities.length ? model._cl : (model.entities.length ? semanticClusters(model) : null);
  let cent = null;
  if (style === "bundle" && cl) {
    cent = cl.clusters.map(() => [0, 0, 0, 0]);
    for (let i = 0; i < model.entities.length; i++) { const c = cent[cl.id[i]]; c[0] += ent[i * 3]; c[1] += ent[i * 3 + 1]; c[2] += ent[i * 3 + 2]; c[3]++; }
    cent = cent.map(c => c[3] ? [c[0] / c[3], c[1] / c[3], c[2] / c[3]] : null);
  }
  const A = [0, 0, 0], B = [0, 0, 0], C = [null, null];
  return (l, n, out) => {
    for (let i = 0; i < 3; i++) { A[i] = ent[l.ai * 3 + i]; B[i] = ent[l.bi * 3 + i]; }
    edgeControls(style, A, B, cent && cent[cl.id[l.ai]], cent && cent[cl.id[l.bi]], C);
    for (let k = 0; k <= n; k++) bezierAt(A, C[0], C[1], B, k / n, out, k * 3);
    return out;
  };
}

// ------------------------------------------------------------------ the layouts of each form
// Position is meaning. The records' own semantic coordinates, centred on their median and scaled together
// (one factor for all three axes, so what is near stays near) to fill the frame; far outliers are eased in.
export function constellationFrame(model) {
  const pts = model.entities.map(e => e.xyz || [0, 0, 0]), E = pts.length;
  if (!E) return { c: [0, 0, 0], s: 1 };
  const med = i => { const v = pts.map(p => p[i]).sort((a, b) => a - b); return v[Math.floor(E / 2)]; };
  const c = [med(0), med(1), med(2)];
  const rs = pts.map(p => Math.hypot(p[0] - c[0], p[1] - c[1], p[2] - c[2])).sort((a, b) => a - b);
  const r90 = rs[Math.min(E - 1, Math.floor(E * 0.9))] || 1;
  return { c, s: 1.2 / Math.max(r90, 1e-3) };
}
export function constellationEntities(model) {
  const E = model.entities.length, out = new Float32Array(E * 3), { c, s } = constellationFrame(model), R = 1.55;
  model.entities.forEach((e, i) => {
    const p = e.xyz || [0, 0, 0];
    let x = (p[0] - c[0]) * s, y = (p[1] - c[1]) * s, z = (p[2] - c[2]) * s;
    const r = Math.hypot(x, y, z);
    if (r > R) { const k = (R + (r - R) / (1 + (r - R) * 2)) / r; x *= k; y *= k; z *= k; }
    out[i * 3] = x; out[i * 3 + 1] = 0.1 + y; out[i * 3 + 2] = z;
  });
  model._lay = { clusters: true };
  return out;
}

export function networkEntities(model) {
  // force layout seeded from the semantic positions: springs along links, repulsion on a grid, and a pull
  // toward each record's semantic cluster, so the structure of the relations sits on the structure of meaning
  const E = model.entities.length, p = constellationEntities(model), v = new Float32Array(E * 3);
  const cl = semanticClusters(model), links = model.links, iters = E > 1500 ? 60 : 140, cell = 0.25, K = cl.clusters.length;
  const cen = new Float32Array(K * 3);
  for (let it = 0; it < iters; it++) {
    if (it % 8 === 0) {
      cen.fill(0); const cnt = new Float32Array(K);
      for (let i = 0; i < E; i++) { const c = cl.id[i]; cen[c * 3] += p[i * 3]; cen[c * 3 + 1] += p[i * 3 + 1]; cen[c * 3 + 2] += p[i * 3 + 2]; cnt[c]++; }
      for (let c = 0; c < K; c++) if (cnt[c]) { cen[c * 3] /= cnt[c]; cen[c * 3 + 1] /= cnt[c]; cen[c * 3 + 2] /= cnt[c]; }
    }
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
      const a = l.ai, b = l.bi, w = relGroup(l.rel) === 3 ? 0.6 : 1;
      const dx = p[b * 3] - p[a * 3], dy = p[b * 3 + 1] - p[a * 3 + 1], dz = p[b * 3 + 2] - p[a * 3 + 2];
      const d = Math.sqrt(dx * dx + dy * dy + dz * dz) + 1e-6, f = (d - 0.16) * 0.02 * w / d;
      v[a * 3] += dx * f; v[a * 3 + 1] += dy * f; v[a * 3 + 2] += dz * f;
      v[b * 3] -= dx * f; v[b * 3 + 1] -= dy * f; v[b * 3 + 2] -= dz * f;
    }
    for (let i = 0; i < E; i++) {
      const c = cl.id[i];
      for (let k = 0; k < 3; k++) {
        const ctr = k === 1 ? 0.1 : 0;
        v[i * 3 + k] += (cen[c * 3 + k] - p[i * 3 + k]) * 0.008 + (ctr - p[i * 3 + k]) * 0.002;
        p[i * 3 + k] += Math.max(-0.05, Math.min(0.05, v[i * 3 + k]));
        v[i * 3 + k] *= 0.82;
      }
    }
  }
  // settle into the frame: recentre, and scale so the bulk of the records fill it
  if (E) {
    let cx = 0, cy = 0, cz = 0;
    for (let i = 0; i < E; i++) { cx += p[i * 3]; cy += p[i * 3 + 1]; cz += p[i * 3 + 2]; }
    cx /= E; cy /= E; cz /= E;
    const rs = []; for (let i = 0; i < E; i++) rs.push(Math.hypot(p[i * 3] - cx, p[i * 3 + 1] - cy, p[i * 3 + 2] - cz));
    rs.sort((a, b) => a - b);
    const s = 1.25 / Math.max(0.2, rs[Math.min(E - 1, Math.floor(E * 0.92))]);
    for (let i = 0; i < E; i++) { p[i * 3] = (p[i * 3] - cx) * s; p[i * 3 + 1] = 0.1 + (p[i * 3 + 1] - cy) * s; p[i * 3 + 2] = (p[i * 3 + 2] - cz) * s; }
  }
  model._lay = { clusters: true };
  return p;
}

// ---- time
const DAY = 86400000;
// Tick marks at real calendar boundaries: 4 to 9 of them across the span, at the coarsest unit that gives that many.
export function timeTicks(t0, t1) {
  const span = Math.max(1, t1 - t0), out = [];
  const units = [["day", 1], ["day", 2], ["day", 7], ["month", 1], ["month", 2], ["month", 3], ["month", 6], ["year", 1], ["year", 2], ["year", 5]];
  let pick = units[units.length - 1];
  for (const u of units) {
    const approx = (u[0] === "day" ? u[1] : u[0] === "month" ? u[1] * 30.4 : u[1] * 365.25) * DAY;
    if (span / approx <= 9) { pick = u; break; }
  }
  const [unit, step] = pick, d0 = new Date(t0);
  let y = d0.getUTCFullYear(), mo = d0.getUTCMonth(), dd = d0.getUTCDate();
  const mk = () => unit === "day" ? Date.UTC(y, mo, dd) : unit === "month" ? Date.UTC(y, mo, 1) : Date.UTC(y, 0, 1);
  if (unit === "month") mo = Math.floor(mo / step) * step;
  if (unit === "year") y = Math.floor(y / step) * step;
  const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  for (let guard = 0; guard < 400; guard++) {
    const t = mk();
    if (t > t1) break;
    if (t >= t0) {
      const d = new Date(t);
      const label = unit === "year" ? String(d.getUTCFullYear()) : unit === "month" ? (d.getUTCMonth() === 0 || step >= 3 ? `${MON[d.getUTCMonth()]} ${d.getUTCFullYear()}` : MON[d.getUTCMonth()]) : `${d.getUTCDate()} ${MON[d.getUTCMonth()]}`;
      out.push({ t, label });
    }
    if (unit === "day") dd += step; else if (unit === "month") { mo += step; if (mo > 11) { y += Math.floor(mo / 12); mo %= 12; } } else y += step;
  }
  return out;
}
// The time axis: where each record's recorded time puts it, 0 (oldest) to 1 (now). Real time is blended with
// order (62/38), so a burst of records written in one session is spread out and readable; the tick marks sit
// at the true dates and follow the same easing, so a date label is always where that date really falls.
export function timeAxis(model, nowMs = Date.now()) {
  const E = model.entities.length, ts = model.entities.map(e => (e.t ? Date.parse(e.t) : NaN));
  const dated = [...Array(E).keys()].filter(i => !isNaN(ts[i])).sort((a, b) => ts[a] - ts[b] || a - b);
  const w = new Float32Array(E).fill(NaN);
  if (!dated.length) return { w, t0: 0, t1: 1, ticks: [], undated: E, sorted: [] };
  const t0 = ts[dated[0]], t1 = Math.max(ts[dated[dated.length - 1]], nowMs), n = dated.length;
  const ease = (lin, q) => 0.5 * lin + 0.5 * q;
  dated.forEach((i, rank) => { w[i] = ease((ts[i] - t0) / Math.max(1, t1 - t0), n > 1 ? rank / (n - 1) : 1); });
  const sorted = dated.map(i => ts[i]);
  const qAt = t => { let lo = 0, hi = n; while (lo < hi) { const m = (lo + hi) >> 1; if (sorted[m] <= t) lo = m + 1; else hi = m; } return lo / n; };
  const ticks = timeTicks(t0, t1).map(k => ({ ...k, w: ease((k.t - t0) / Math.max(1, t1 - t0), qAt(k.t)) }));
  return { w, t0, t1, ticks, undated: E - n, sorted, nowIsNewest: nowMs <= ts[dated[n - 1]] };
}
// The timeline is a tube lying along the time axis: time runs along it, left (oldest) to right (now); each kind is a
// strand that winds around it at its own angle. A gentle bend gives it a river's shape.
export const TL = { x0: -1.6, x1: 1.6, R: 0.55, gutter: -1.98, top: 0.62, bottom: -0.62 };
export const tlBend = x => 0.14 * Math.sin(x * 1.25 + 0.4);
export function tlLane(k, n, x, rad = TL.R) { const a = 6.2832 * k / Math.max(1, n) + 0.5; return [tlBend(x) + rad * Math.sin(a), rad * Math.cos(a)]; }
export function timelineEntities(model, nowMs = Date.now()) {
  const E = model.entities.length, out = new Float32Array(E * 3), ax = timeAxis(model, nowMs), kinds = model.kindList, nk = Math.max(1, kinds.length);
  model.entities.forEach((e, i) => {
    const lane = kinds.indexOf(e.kind), dated = !isNaN(ax.w[i]);
    const x = dated ? TL.x0 + ax.w[i] * (TL.x1 - TL.x0) : TL.gutter;
    const [y, z] = tlLane(lane, nk, x, TL.R * (1 + (hash01(e.id + "j") - 0.5) * 0.16));
    out[i * 3] = x + (hash01(e.id + "x") - 0.5) * 0.01; out[i * 3 + 1] = y; out[i * 3 + 2] = z;
  });
  const byLane = kinds.map(() => []), byKind = kinds.map(() => []);
  model.entities.forEach((e, i) => { const k = kinds.indexOf(e.kind); byKind[k].push(i); if (!isNaN(ax.w[i])) byLane[k].push(i); });
  model._lay = { axis: ax, kinds, byLane, byKind, nk };
  return out;
}

// ---- the grid: an analytical cross-tabulation. Rows are kinds, columns are the statuses records hold; each cell
// holds its own records, oldest first. Nothing is binned or averaged: a record is a point in its cell.
export const GRID = { top: 0.86, height: 1.55, left: -1.3, width: 2.6 };
export function gridEntities(model) {
  const E = model.entities.length, out = new Float32Array(E * 3), kinds = model.kindList;
  const sc = {};
  model.entities.forEach(e => { const s = e.status || "none"; sc[s] = (sc[s] || 0) + 1; });
  let stats = Object.keys(sc).sort((a, b) => sc[b] - sc[a]);
  const keep = stats.slice(0, 11), colOf = s => { const k = keep.indexOf(s || "none"); return k < 0 ? keep.length : k; };
  const hasOther = stats.length > keep.length;
  // order columns by the average row of their records, which gathers the table toward its diagonal
  const rowOf = new Map(kinds.map((k, i) => [k, i]));
  const avg = keep.map(s => { let t = 0, n = 0; model.entities.forEach(e => { if ((e.status || "none") === s) { t += rowOf.get(e.kind); n++; } }); return t / Math.max(1, n); });
  const ord = keep.map((s, i) => i).sort((a, b) => avg[a] - avg[b]);
  const cols = ord.map(i => keep[i]); if (hasOther) cols.push("other");
  const colIndex = s => { const k = keep.indexOf(s || "none"); return k < 0 ? cols.length - 1 : ord.indexOf(k); };
  const cells = new Map();
  model.entities.forEach((e, i) => { const key = rowOf.get(e.kind) * 64 + colIndex(e.status); (cells.get(key) || cells.set(key, []).get(key)).push(i); });
  const nr = Math.max(1, kinds.length), nc = Math.max(1, cols.length), colW = GRID.width / nc;
  let pitch = 0.05, rowH = [];
  for (let it = 0; it < 14; it++) {
    const per = Math.max(1, Math.floor((colW - 0.02) / pitch));
    rowH = kinds.map((k, r) => { let mx = 1; for (let c = 0; c < nc; c++) { const n = (cells.get(r * 64 + c) || []).length; mx = Math.max(mx, Math.ceil(n / per)); } return mx * pitch + 0.014; });
    if (rowH.reduce((a, b) => a + b, 0) <= GRID.height) break;
    pitch *= 0.88;
  }
  const per = Math.max(1, Math.floor((colW - 0.02) / pitch));
  const rowTop = []; let y = GRID.top;
  rowH.forEach(h => { rowTop.push(y); y -= h; });
  for (const [key, idx] of cells) {
    const r = Math.floor(key / 64), c = key % 64;
    idx.sort((a, b) => String(model.entities[a].t).localeCompare(String(model.entities[b].t)) || a - b);
    const used = Math.min(per, idx.length), x0 = GRID.left + c * colW + (colW - used * pitch) / 2;
    idx.forEach((ei, j) => {
      const col = j % per, row = Math.floor(j / per);
      out[ei * 3] = x0 + (col + 0.5) * pitch; out[ei * 3 + 1] = rowTop[r] - 0.007 - (row + 0.5) * pitch; out[ei * 3 + 2] = 0.05;
    });
  }
  const tiles = []; let cum = 0;
  for (const [key, members] of cells) { const row = Math.floor(key / 64), col = key % 64; cum += colW * rowH[row]; tiles.push({ row, col, n: members.length, members, cum }); }
  model._lay = { kinds, cols, rowTop, rowH, colW, pitch, cells, colIndex, rowOf, nr, nc, bottom: y, tiles };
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

export const EXEC_KINDS = new Set(["project", "goal", "run", "agent", "task", "plan", "objective", "claim", "evidence"]);
export function executionEntities(model) {
  // goals, runs, plans -> agents, objectives -> tasks -> evidence and claims, left to right. Each column is a
  // stage of work; the filaments between them are the recorded relations, and packets travel along them toward
  // the claims they support.
  const E = model.entities.length, out = new Float32Array(E * 3);
  const members = new Set(model.entities.map((e, i) => EXEC_KINDS.has(e.kind) ? i : -1).filter(i => i >= 0));
  const parents = i => model.out[i].filter(l => ["part_of", "ran_for", "depends_on", "serves"].includes(l.rel)).map(l => l.bi)
    .concat(model.inn[i].filter(l => l.rel === "evidence").map(l => l.ai));
  const layer = layered(model, members, parents);
  const maxL = Math.max(1, ...layer.values());
  const cols = {};
  members.forEach(i => { const L = layer.get(i) || 0; (cols[L] = cols[L] || []).push(i); });
  const X0 = -1.62, X1 = 1.62, columns = [];
  for (const [L, idx] of Object.entries(cols)) {
    idx.sort((a, b) => String(model.entities[a].project).localeCompare(String(model.entities[b].project)) || model.semantic(a) - model.semantic(b));
    const n = idx.length, x = X0 + (X1 - X0) * (+L) / maxL, step = n > 1 ? Math.min(0.3, 1.45 / (n - 1)) : 0;
    idx.forEach((i, k) => {
      out[i * 3] = x;
      out[i * 3 + 1] = 0.08 + (n > 1 ? (k - (n - 1) / 2) * step : 0);
      out[i * 3 + 2] = 0.16 * Math.sin(k * 1.7 + +L);
    });
    const kinds = {}; idx.forEach(i => { kinds[model.entities[i].kind] = (kinds[model.entities[i].kind] || 0) + 1; });
    columns.push({ L: +L, x, n, members: idx, kinds: Object.entries(kinds).sort((a, b) => b[1] - a[1]), top: 0.08 + (n > 1 ? ((n - 1) / 2) * step : 0), bottom: 0.08 - (n > 1 ? ((n - 1) / 2) * step : 0) });
  }
  background(model, out, members, 2.7);
  model._lay = { columns: columns.sort((a, b) => a.L - b.L), X0, X1, layer };
  return out;
}

// A peak's height: the person's effective probability where they hold a belief in it (beliefs.py),
// otherwise the model's estimate, which the page labels as an estimate, not a measurement.
export function peakP(e) {
  const b = e.meta && e.meta.belief;
  if (b && b.effective != null) return b.effective;
  return e.meta && e.meta.p_claim_holds != null ? e.meta.p_claim_holds : null;
}
// hypotheses and debates are peaks; so is a claim or an assumption once the person has said how sure they are of it
export function isPeak(e) {
  return e.kind === "hypothesis" || e.kind === "debate"
    || ((e.kind === "claim" || e.kind === "assumption") && !!(e.meta && e.meta.belief && e.meta.belief.effective != null));
}

// A what-if, by ALTER's own rule (src/pcim/beliefs.py: own, effective, _propagate), for the demo: one more piece of
// evidence on one belief, and what it does to everything resting on it. The same arithmetic in the same order:
// own = clamp(σ(logit p₀ + Σ ± r ln BF)) (r: how far the source is trusted, 1 unless said), H = Π the effective
// probability of each belief it rests on, effective = own · H + min(otherwise, own) · (1 − H) (otherwise: how likely
// it is even if something it rests on fails, 0 unless the person said), and the same depths. Pure: `beliefs` (id → the page's belief view) is read and never changed; the answer has the
// server's shape ({belief, dependents, propagated}), every view in it marked `whatif`.
export const BAYES = { BF: { slight: 1.5, moderate: 3, strong: 10 }, POST_MIN: 0.001, POST_MAX: 0.999, RELIABILITY_MIN: 0.05 };
const logit = p => Math.log(p / (1 - p)), sigmoid = x => (x < -700 ? 0 : 1 / (1 + Math.exp(-x)));
// what rests on `id`, directly or through others; a resolved belief is closed, so a change stops there
export function restingOn(beliefs, id) {
  const out = new Set(), stack = [id];
  while (stack.length) for (const d of beliefs.get(stack.pop())?.dependents || []) {
    const b = beliefs.get(d);
    if (d === id || out.has(d) || !b || b.resolution) continue;
    out.add(d); stack.push(d);
  }
  return out;
}
// the open belief the most others rest on: where one piece of evidence reaches furthest
export function loadBearing(beliefs) {
  let best = null, most = 0;
  for (const [id, b] of beliefs) {
    if (b.resolution || !b.arithmetic) continue;
    const n = restingOn(beliefs, id).size;
    if (n > most) { best = id; most = n; }
  }
  return best;
}
export function whatIf(beliefs, rootId, direction, strength, reliability = 1) {
  const root = beliefs.get(rootId), bf = BAYES.BF[strength];
  if (!root || root.resolution || !root.arithmetic || !bf || !["supports", "contradicts"].includes(direction)) return null;
  if (!(reliability >= BAYES.RELIABILITY_MIN && reliability <= 1)) return null;
  const a = root.arithmetic, sign = direction === "supports" ? 1 : -1, lf = sign * reliability * Math.log(bf);
  const step = { id: "what-if", direction, strength, provenance: "what-if", by: "the demo", bf, reliability,
    factor: reliability === 1 ? (sign > 0 ? bf : 1 / bf) : Math.exp(lf), log_bf: lf };
  let sum = 0;
  for (const s of [...a.steps, step]) sum += s.log_bf;
  const x = logit(a.prior_used) + sum, raw = sigmoid(x), own = Math.min(BAYES.POST_MAX, Math.max(BAYES.POST_MIN, raw));
  const eff = new Map(), depth = new Map([[rootId, 0]]), views = new Map(), propagated = [];
  const p = id => (eff.has(id) ? eff.get(id) : beliefs.get(id)?.effective ?? null);
  const effective = (o, ids, otherwise) => {     // beliefs.py's effective: the same products, in the same order
    let out = o, h = 1;
    for (const id of ids) { const v = p(id); if (v == null) return null; out *= v; h *= v; }
    const q = Math.min(otherwise || 0, o);
    return q > 0 ? out + q * (1 - h) : out;
  };
  eff.set(rootId, effective(own, root.rests_on, root.otherwise));
  views.set(rootId, { ...root, own, effective: eff.get(rootId), whatif: true,
    arithmetic: { ...a, steps: [...a.steps, step], log_odds: x, posterior: raw, own, own_clamped: own !== raw,
      otherwise_used: Math.min(root.otherwise || 0, own), effective: eff.get(rootId) } });
  const todo = [...restingOn(beliefs, rootId)], affected = new Set(todo);
  while (todo.length) {               // each after everything it rests on, as beliefs.py's _order has them
    const k = todo.findIndex(id => beliefs.get(id).rests_on.every(r => !affected.has(r) || eff.has(r)));
    if (k < 0) break;                 // a cycle: beliefs.py never writes one
    const id = todo.splice(k, 1)[0], b = beliefs.get(id), via = b.rests_on.filter(r => depth.has(r));
    depth.set(id, 1 + Math.max(0, ...via.map(r => depth.get(r))));
    eff.set(id, b.own == null ? null : effective(b.own, b.rests_on, b.otherwise));
    views.set(id, { ...b, effective: eff.get(id), whatif: true, arithmetic: b.arithmetic && { ...b.arithmetic, effective: eff.get(id),
      assumptions: b.arithmetic.assumptions.map(s => (eff.has(s.id) ? { ...s, p: eff.get(s.id) } : s)) } });
    propagated.push({ id, via, depth: depth.get(id), before: b.effective, after: eff.get(id) });
  }
  return { belief: views.get(rootId), dependents: propagated.map(s => views.get(s.id)), propagated, whatif: { direction, strength, before: root.effective } };
}

// The landscape: a floor with one Gaussian hill per peak. A record stands a little above its hill's summit, at
// y = -0.55 + 1.1 p, and the hill's height above the floor is that minus the floor. Floor, hill width and
// the gap are fixed, so the same probability is always the same height.
export const TERRAIN = { y0: -0.8, s: 0.17, gap: 0.07, span: 3.4 };
export const peakTop = p => -0.55 + 1.1 * (p == null ? 0.5 : p);
export function terrainY(peaks, x, z) {
  let y = TERRAIN.y0 + 0.012 * Math.sin(x * 9) * Math.cos(z * 7);
  for (const p of peaks) { const d2 = (x - p.x) ** 2 + (z - p.z) ** 2; y += p.h * Math.exp(-d2 / (2 * p.s * p.s)); }
  return y;
}
export function hypothesesEntities(model) {
  // each hypothesis is a peak (height = your effective probability, else the model's estimate); what
  // supports it ring its base, what argues against it sits in the valleys beyond.
  const E = model.entities.length, out = new Float32Array(E * 3);
  const hyps = model.entities.map((e, i) => isPeak(e) ? i : -1).filter(i => i >= 0), peakSet = new Set(hyps);
  const members = new Set(), peaks = [], pend = [];
  hyps.forEach((h, k) => {
    const ang = k * 2.39996 + 0.3, R = hyps.length > 1 ? 0.31 * Math.sqrt(k + 0.6) : 0;
    const p = peakP(model.entities[h]);
    const cx = Math.cos(ang) * R, cz = Math.sin(ang) * R, top = peakTop(p);
    out.set([cx, top, cz], h * 3); members.add(h);
    peaks.push({ x: cx, z: cz, h: top - TERRAIN.gap - TERRAIN.y0, s: TERRAIN.s, i: h, ang });
    const around = model.inn[h];
    let ka = 0, kc = 0;
    const nA = around.filter(l => l.rel === "supports" && !peakSet.has(l.ai)).length || 1;
    const nC = around.filter(l => l.rel === "contradicts" && !peakSet.has(l.ai)).length || 1;
    for (const l of around) {
      const j = l.ai; if (peakSet.has(j)) continue;
      const w = model.entities[j].weight ?? 0.5;
      if (l.rel === "supports") {                   // assumptions ring the base, nearer the summit the more they carry
        members.add(j); const a = ka++ / nA * Math.PI * 2 + ang, rr = 0.18 + 0.13 * (1 - w);
        pend.push([j, cx + Math.cos(a) * rr, cz + Math.sin(a) * rr, 0.05, 0]);
      } else if (l.rel === "contradicts") {          // what argues against it sits in the valley, out beyond the ring
        members.add(j); const a = ang + (kc++ / nC - 0.5) * 1.5, rr = 0.5;
        pend.push([j, cx + Math.cos(a) * rr, cz + Math.sin(a) * rr, 0.05 + (model.entities[j].kind === "alternative" ? 0.1 : 0), 1]);
      } else if (l.rel === "tests") {                // the experiment that could settle it, above the summit
        members.add(j); out.set([cx, top + 0.2, cz], j * 3);
      }
    }
  });
  for (const [j, x, z, up] of pend) out.set([x, terrainY(peaks, x, z) + up, z], j * 3);
  background(model, out, members, 2.8);
  model._peaks = peaks;
  const ext = Math.max(1.0, ...peaks.map(p => Math.hypot(p.x, p.z) + 0.62));
  model._lay = { peaks, ring: 0.3, ext };
  return out;
}

export const MASTERY = { ground: -0.62, base: -0.45, rise: 1.15 };
export function masteryEntities(model) {
  // the skill tree by path ("mathematics / linear algebra / eigenvalues"): domains grow into areas and areas into
  // skills. A skill stands as high as its Bayesian-knowledge-tracing mastery; a gap stays low.
  const E = model.entities.length, out = new Float32Array(E * 3);
  const skills = model.entities.map((e, i) => e.kind === "skill" ? i : -1).filter(i => i >= 0);
  const domains = [...new Set(skills.map(i => (model.entities[i].meta.path || [])[0] || "skills"))].sort();
  const members = new Set(skills), tree = {};
  skills.forEach(i => {
    const path = model.entities[i].meta.path || [model.entities[i].label];
    const d = path[0] || "skills", mid = path.length > 2 ? path[1] : "";
    ((tree[d] = tree[d] || {})[mid] = tree[d][mid] || []).push(i);
  });
  const nodes = [], leaves = [];
  domains.forEach((d, di) => {
    const a0 = di / domains.length * Math.PI * 2, span = Math.PI * 2 / domains.length;
    const mids = Object.keys(tree[d]).sort();
    const dn = { label: d, x: Math.cos(a0 + span / 2) * 0.3, y: -0.4, z: Math.sin(a0 + span / 2) * 0.3, level: 0 };
    nodes.push(dn);
    mids.forEach((m, mi) => {
      const am = a0 + span * (mi + 0.5) / mids.length;
      const leaf = tree[d][m].slice().sort((a, b) => String(model.entities[a].label).localeCompare(String(model.entities[b].label)));
      const mean = leaf.reduce((s, i) => s + (model.entities[i].meta.p_mastery || 0), 0) / Math.max(1, leaf.length);
      let mn = null;
      if (m) { mn = { label: m, x: Math.cos(am) * 0.66, y: -0.34 + 0.3 * mean, z: Math.sin(am) * 0.66, level: 1, parent: d }; nodes.push(mn); }
      leaf.forEach((i, li) => {
        const al = a0 + span * (mi + (li + 0.5) / leaf.length) / mids.length;
        const p = model.entities[i].meta.p_mastery || 0, rad = 1.0 + 0.1 * Math.sin(li * 2.3 + di);
        const pos = [Math.cos(al) * rad, MASTERY.base + p * MASTERY.rise, Math.sin(al) * rad];
        out.set(pos, i * 3); leaves.push({ i, pos, from: mn || dn, p });
      });
    });
  });
  background(model, out, members, 2.8);
  model._treeNodes = nodes;
  model._lay = { nodes, domains, leaves, root: [0, MASTERY.ground, 0] };
  return out;
}

// Where the work goes. Each outcome a person is after (a goal, an objective or a project) is a bright point on the
// right. What serves it comes in from the left, along relations that say one record serves another: a record one
// relation away sits nearest, then two, then three, each joined to the record it was reached through, so every trail
// into an outcome is a chain of recorded relations. A record that serves several outcomes joins the one it is fewest
// relations from (one search from all of them at once); a record that serves none stays out of the picture.
export const INTENT = { fx: 0.9, step: 0.62, depth: 3, top: 0.72 };
export const INTENT_KINDS = new Set(["goal", "objective", "project"]);
const INTENT_ORDER = { project: 0, goal: 1, objective: 2 };
// Which relations say that one record serves another, and which end serves. The record a relation starts from serves
// when it is part of, runs for, serves, supports, is evidence for or tests the other; the record it points to serves
// when the other depends on it, is served by it, or produced it as its work. Other relations join records without one
// serving the other (informed, linked, follows, derived from, supersedes, debates), and a contradiction argues.
const SERVED_BY_SOURCE = new Set(["part_of", "ran_for", "serves", "supports", "evidence", "tests"]);
const SERVED_BY_TARGET = new Set(["depends_on", "served_by", "produced"]);
const HUB_KINDS = new Set(["agent", "model"]);   // ALTER's own machinery may serve an outcome; nothing is reached through it
export function serverOf(l, i) {                 // the record that serves i through relation l, or -1
  if (SERVED_BY_SOURCE.has(l.rel) && l.bi === i) return l.ai;
  if (SERVED_BY_TARGET.has(l.rel) && l.ai === i) return l.bi;
  return -1;
}
export function intentionEntities(model) {
  const E = model.entities.length, out = new Float32Array(E * 3), ents = model.entities;
  const foci = ents.map((e, i) => INTENT_KINDS.has(e.kind) ? i : -1).filter(i => i >= 0)
    .sort((a, b) => INTENT_ORDER[ents[a].kind] - INTENT_ORDER[ents[b].kind] || String(ents[a].project).localeCompare(String(ents[b].project))
      || (ents[b].weight ?? 0.5) - (ents[a].weight ?? 0.5) || String(ents[a].id).localeCompare(String(ents[b].id)));
  const owner = new Map(foci.map(f => [f, f])), via = new Map();   // record -> { f, d, l: the relation it came by, from }
  let frontier = foci.slice();
  for (let d = 1; d <= INTENT.depth && frontier.length; d++) {
    const next = [];
    for (const i of frontier) for (const l of model.inn[i].concat(model.out[i])) {
      const j = serverOf(l, i);
      if (j < 0 || owner.has(j) || INTENT_KINDS.has(ents[j].kind)) continue;
      owner.set(j, owner.get(i)); via.set(j, { f: owner.get(i), d, l, from: i });
      if (!HUB_KINDS.has(ents[j].kind)) next.push(j);
    }
    frontier = next;
  }
  const lay = { foci: [], tree: [], x0: INTENT.fx - INTENT.step * INTENT.depth, via };
  const byFocus = new Map(foci.map(f => [f, []]));
  via.forEach((v, j) => byFocus.get(v.f).push(j));
  // each outcome a band of the height, in proportion to what serves it: a busy funnel opens out, a lone outcome packs close
  const wt = foci.map(f => 1 + Math.sqrt(byFocus.get(f).length)), W = wt.reduce((a, b) => a + b, 0) || 1;
  let acc = 0;
  foci.forEach((f, k) => {
    const band = 2 * INTENT.top * wt[k] / W, y = INTENT.top - acc - band / 2;
    acc += band;
    out.set([INTENT.fx, y, 0], f * 3);
    const mine = byFocus.get(f);
    for (let d = 1; d <= INTENT.depth; d++) {          // a column per distance; the further from the outcome, the wider it fans
      const col = mine.filter(j => via.get(j).d === d).sort((a, b) => model.semantic(a) - model.semantic(b));
      const n = col.length, h = Math.max(0.03, band / 2 * Math.min(1, 0.45 + 0.18 * d));
      col.forEach((j, q) => {
        const t = n > 1 ? q / (n - 1) - 0.5 : 0;
        out.set([INTENT.fx - INTENT.step * d + 0.05 * Math.sin(q * 2.1 + d), y + 2 * t * h, 0.11 * d * Math.sin(q * 1.7 + k)], j * 3);
      });
    }
    lay.foci.push({ i: f, k, x: INTENT.fx, y, z: 0, n: mine.length });
  });
  via.forEach(v => lay.tree.push(v.l));
  background(model, out, new Set([...foci, ...via.keys()]), 2.9);
  model._lay = lay;
  return out;
}

// The person at the centre, and every record ALTER holds placed by what it says about them, in six facets. A record
// sits on its facet's spoke, ranked by weight: the weightiest nearest the centre. A memory goes where its own kind
// says (a fact to knowledge, a preference or a constraint to preferences, a goal to ambitions, a skill to skills, an
// episode to experiences, any other kind to knowledge). ALTER's own agents and models are not about the person, and
// stay out of the picture.
export const FACETS = [
  { key: "ambitions", a: 90 }, { key: "preferences", a: 30 }, { key: "decisions", a: -30 },
  { key: "experiences", a: -90 }, { key: "skills", a: -150 }, { key: "knowledge", a: 150 },
];
const FACET_OF_KIND = {
  objective: "ambitions", goal: "ambitions", project: "ambitions", plan: "ambitions",
  skill: "skills",
  decision: "decisions", alternative: "decisions", debate: "decisions", argument: "decisions",
  hypothesis: "decisions", assumption: "decisions", counter: "decisions",
  run: "experiences", task: "experiences", commit: "experiences", exchange: "experiences", experiment: "experiences",
  knowledge: "knowledge", note: "knowledge", claim: "knowledge", evidence: "knowledge",
};
const FACET_OF_MEMORY = { fact: "knowledge", preference: "preferences", constraint: "preferences", goal: "ambitions", skill: "skills", episode: "experiences" };
export function facetOf(e) {
  if (e.kind === "memory") return FACET_OF_MEMORY[e.meta && e.meta.memory_kind] || "knowledge";
  return FACET_OF_KIND[e.kind] || null;
}
export const YOU = { r0: 0.3, r1: 0.98, sx: 1.18, sy: 0.74, y: 0.02, spread: 0.72 };
export function youEntities(model) {
  const E = model.entities.length, out = new Float32Array(E * 3), members = new Set();
  const facets = FACETS.map(f => ({ ...f, rad: f.a * Math.PI / 180, members: [] })), byKey = new Map(facets.map(f => [f.key, f]));
  model.entities.forEach((e, i) => { const k = facetOf(e); if (k) { byKey.get(k).members.push(i); members.add(i); } });
  for (const f of facets) {
    const ents = model.entities;
    f.members.sort((a, b) => (ents[b].weight ?? 0.5) - (ents[a].weight ?? 0.5) || String(ents[a].id).localeCompare(String(ents[b].id)));
    const n = f.members.length;
    f.members.forEach((i, q) => {
      const r = YOU.r0 + (YOU.r1 - YOU.r0) * (n > 1 ? Math.pow(q / (n - 1), 0.8) : 0.3), a = f.rad + ((q * 0.6180339) % 1 - 0.5) * YOU.spread;
      out.set([Math.cos(a) * r * YOU.sx, YOU.y + Math.sin(a) * r * YOU.sy, 0.14 * Math.sin(q * 2.3 + f.rad)], i * 3);
    });
    f.n = n;
    f.anchor = [Math.cos(f.rad) * (YOU.r1 + 0.16) * YOU.sx, YOU.y + Math.sin(f.rad) * (YOU.r1 + 0.16) * YOU.sy, 0];
  }
  background(model, out, members, 2.9);
  model._lay = { facets, center: [0, YOU.y, 0] };
  return out;
}

function background(model, out, members, R) {
  // records a form is not about keep their particle: a quiet shell of distant points around the scene, out of focus
  const rest = model.entities.map((e, i) => members.has(i) ? -1 : i).filter(i => i >= 0), n = Math.max(1, rest.length);
  rest.forEach((i, k) => {
    const y = 1 - 2 * (k + 0.5) / n, rr = Math.sqrt(1 - y * y), a = k * 2.39996, rad = R * (0.92 + 0.16 * hash01(model.entities[i].id + "s"));
    out[i * 3] = Math.cos(a) * rr * rad; out[i * 3 + 1] = 0.1 + y * rad * 0.62; out[i * 3 + 2] = Math.sin(a) * rr * rad;
  });
  model._focus = members;
}

export const ENTITY_FORMS = {
  human: humanEntities, constellation: constellationEntities, network: networkEntities,
  timeline: timelineEntities, grid: gridEntities, execution: executionEntities,
  hypotheses: hypothesesEntities, mastery: masteryEntities, intention: intentionEntities, you: youEntities,
};

// ------------------------------------------------------------------ substrate per form
// The dim particles: structure, not records. Each belongs to an owner record (`ref`), so when that record is
// active, found by a search or part of an answer, its structure lights with it. Each one also has a role in
// the form's scaffolding (a cluster's nebula, a filament along a relation, a lane, terrain...), which
// `lookFor` turns into colour, size and motion. The same particle keeps its place in the body's layers
// across forms: the nervous tree becomes the relations, the brain the clusters, the membrane the scaffold.
export const ROLE = { plain: 0, halo: 1, nebula: 2, axis: 3, edge: 4, terrain: 5, ring: 6, branch: 7, tile: 8, now: 9, stem: 10 };
const LAYER_MEMBRANE = 0, LAYER_NEURAL = 1, LAYER_FIELD = 2, LAYER_ATM = 3, LAYER_BRAIN = 4;

export function substrateFor(form, model, ent, body, parent, seeds) {
  const S = parent.length, pos = new Float32Array(S * 3), role = new Uint8Array(S), p1 = new Float32Array(S), p2 = new Float32Array(S), ref = new Float32Array(S);
  pos.role = role; pos.p1 = p1; pos.p2 = p2; pos.ref = ref;
  if (form === "human") { pos.set(body.pos); ref.set(parent); return pos; }
  const r = rng(17 + 7 * FORMS.indexOf(form)), E = model.entities.length, lay = model._lay || {}, layer = body.layer;
  const focus = model._focus, members = focus ? [...focus] : null;
  const owner = s => {                       // the record a particle belongs to; in a form about some records, one of those
    const p = parent[s];
    if (!focus) return p;
    if (p >= 0 && focus.has(p)) return p;
    return members.length ? members[(s * 7919) % members.length] : -1;
  };
  const halo = (s, spread, dust) => {
    const o = owner(s), k = o >= 0 ? o : (E ? Math.floor(r() * E) : -1);
    const w = k >= 0 ? (model.entities[k].weight || 0.5) : 0.5, sp = dust ? 0.1 + 0.08 * r() : spread * (0.6 + 0.8 * w);
    if (k < 0) { pos[s * 3] = gauss(r) * 0.5; pos[s * 3 + 1] = gauss(r) * 0.5; pos[s * 3 + 2] = gauss(r) * 0.5; }
    else { pos[s * 3] = ent[k * 3] + gauss(r) * sp; pos[s * 3 + 1] = ent[k * 3 + 1] + gauss(r) * sp; pos[s * 3 + 2] = ent[k * 3 + 2] + gauss(r) * sp; }
    role[s] = ROLE.halo; p2[s] = dust ? 1 : 0; ref[s] = o;
  };
  const at = (s, x, y, z, ro, a = 0, b = 0, rf = -1) => { pos[s * 3] = x; pos[s * 3 + 1] = y; pos[s * 3 + 2] = z; role[s] = ro; p1[s] = a; p2[s] = b; ref[s] = rf; };

  // links a form draws as filaments, grouped by the record each touches
  const fl = formLinks(form, model).filter(l => linkFade(form, ent, l) > 0.2), adj = new Map();
  fl.forEach((l, k) => { for (const e of [l.ai, l.bi]) (adj.get(e) || adj.set(e, []).get(e)).push(k); });
  const wsum = []; { let t = 0; for (const l of fl) { t += EDGE_GROUPS[relGroup(l.rel)].w; wsum.push(t); } }
  const cl = model._cl && model._cl.E === E ? model._cl : (E ? semanticClusters(model) : null);
  const edge = (s, jit) => {
    const o = owner(s), mine = o >= 0 && adj.get(o);
    let k;
    if (mine && mine.length) k = mine[(s * 31) % mine.length];
    else { const x = r() * wsum[wsum.length - 1]; let lo = 0, hi = wsum.length - 1; while (lo < hi) { const m = (lo + hi) >> 1; if (wsum[m] < x) lo = m + 1; else hi = m; } k = lo; }
    const l = fl[k], g = relGroup(l.rel), t = Math.max(0, Math.min(1, r()));
    const c = edgeCache(l, k, t);
    const flowDir = FLOWS_RIGHT.has(form) ? (ent[l.bi * 3] >= ent[l.ai * 3] ? 1 : -1) : (EDGE_GROUPS[g].flow || 1);
    at(s, c[0] + gauss(r) * jit, c[1] + gauss(r) * jit, c[2] + gauss(r) * jit, ROLE.edge, flowDir > 0 ? t : 1 - t, g, l.ai);
  };
  const ctlCache = new Map(), tmp = new Float32Array(3);
  const edgeCache = (l, k, t) => {
    let c = ctlCache.get(k);
    if (!c) {
      const A = [ent[l.ai * 3], ent[l.ai * 3 + 1], ent[l.ai * 3 + 2]], B = [ent[l.bi * 3], ent[l.bi * 3 + 1], ent[l.bi * 3 + 2]], C = [null, null];
      let ca = null, cb = null;
      if (form === "network" && cl) { ca = clCenter(cl.id[l.ai]); cb = clCenter(cl.id[l.bi]); }
      edgeControls(FORM_CURVE[form] || "arc", A, B, ca, cb, C);
      c = { A, B, C }; ctlCache.set(k, c);
    }
    return bezierAt(c.A, c.C[0], c.C[1], c.B, t, tmp);
  };
  const cc = cl ? cl.clusters.map(() => [0, 0, 0, 0]) : [];
  if (cl) { for (let i = 0; i < E; i++) { const c = cc[cl.id[i]]; c[0] += ent[i * 3]; c[1] += ent[i * 3 + 1]; c[2] += ent[i * 3 + 2]; c[3]++; } }
  const clCen = cc.map(c => c[3] ? [c[0] / c[3], c[1] / c[3], c[2] / c[3]] : [0, 0, 0]);
  const clRms = cl ? cl.clusters.map((c, n) => { let t = 0; for (const i of c.members) t += (ent[i * 3] - clCen[n][0]) ** 2 + (ent[i * 3 + 1] - clCen[n][1]) ** 2 + (ent[i * 3 + 2] - clCen[n][2]) ** 2; return Math.sqrt(t / Math.max(1, c.members.length)); }) : [];
  function clCenter(n) { return clCen[n]; }
  const nebula = (s, k) => {
    const c = k, rms = clRms[c] * 0.85 + 0.05, m = cl.clusters[c].members;
    at(s, clCen[c][0] + gauss(r) * rms, clCen[c][1] + gauss(r) * rms * 0.85, clCen[c][2] + gauss(r) * rms, ROLE.nebula, 0, c, m.length ? m[(s * 13) % m.length] : -1);
  };
  const nebulaOf = s => { const o = owner(s); return o >= 0 && cl ? cl.id[o] : (cl ? Math.floor(r() * cl.clusters.length) : -1); };

  for (let s = 0; s < S; s++) {
    const u = seeds[s], ly = layer[s];
    if (form === "constellation") {
      if (ly === LAYER_ATM) halo(s, 0.05, true);
      else if (ly === LAYER_BRAIN || ly === LAYER_FIELD) { const k = nebulaOf(s); if (k >= 0) nebula(s, k); else halo(s, 0.05); }
      else if (ly === LAYER_NEURAL) halo(s, 0.05);
      else if (u < 0.5) halo(s, 0.05);
      else if (u < 0.93) { const k = nebulaOf(s); if (k >= 0) nebula(s, k); else halo(s, 0.05); }
      else {            // the floor: concentric rings and spokes, and the vertical axis, to give the cloud depth
        const q = r();
        if (q < 0.55) { const ring = 0.6 * (1 + Math.floor(r() * 3)), a = r() * 6.2832; at(s, Math.cos(a) * ring, -1.0, Math.sin(a) * ring, ROLE.axis, ring / 1.8); }
        else if (q < 0.8) { const a = Math.floor(r() * 6) * 1.0472, d = r() * 1.8; at(s, Math.cos(a) * d, -1.0, Math.sin(a) * d, ROLE.axis, d / 1.8); }
        else at(s, gauss(r) * 0.004, -1.0 + r() * 2.2, gauss(r) * 0.004, ROLE.axis, 0.5);
      }
    } else if (form === "network") {
      if (ly === LAYER_ATM) halo(s, 0.04, true);
      else if (ly === LAYER_BRAIN) { const k = nebulaOf(s); if (k >= 0 && r() < 0.8) nebula(s, k); else halo(s, 0.03); }
      else if (!fl.length) halo(s, 0.04);
      else if (ly === LAYER_NEURAL || (ly === LAYER_MEMBRANE && u < 0.84)) edge(s, 0.004);
      else halo(s, 0.03);
    } else if (form === "timeline") {
      const ax = lay.axis, kinds = lay.kinds || [], xOf = w => TL.x0 + w * (TL.x1 - TL.x0);
      // each strand is a continuous thread along the whole axis with a glow where its own records fall in time; strands
      // with more records are a little heavier
      if (!lay.laneCum) { let t = 0; lay.laneCum = kinds.map((k, ln) => lay.byKind[ln].length ? (t += 1 + Math.sqrt(lay.byKind[ln].length)) : t); }
      const lane = s => {
        const tot = lay.laneCum[lay.laneCum.length - 1]; if (!tot) { halo(s, 0.04); return; }
        const q = r() * tot; let ln = 0; while (ln < lay.laneCum.length - 1 && lay.laneCum[ln] < q) ln++;
        const mine = lay.byLane[ln], any = lay.byKind[ln]; let x, ref = -1;
        if (mine.length && r() < 0.45) { ref = mine[Math.floor(r() * mine.length)]; x = ent[ref * 3] + gauss(r) * 0.05; }
        else { x = TL.x0 + r() * (TL.x1 - TL.x0); ref = any.length ? any[Math.floor(r() * any.length)] : -1; }
        x = Math.max(TL.x0 - 0.04, Math.min(TL.x1 + 0.03, x));
        const [y, z] = tlLane(ln, lay.nk, x);
        at(s, x, y + gauss(r) * 0.004, z + gauss(r) * 0.004, ROLE.axis, 0.2, 1, ref);
      };
      const ring = (x, rad, ro, b) => { const a = r() * 6.2832; at(s, x, tlBend(x) + Math.sin(a) * rad, Math.cos(a) * rad, ro, 0.5, b); };
      if (ly === LAYER_ATM || ly === LAYER_FIELD) halo(s, 0.04, ly === LAYER_ATM);
      else if (ly === LAYER_NEURAL || ly === LAYER_BRAIN) lane(s);
      else if (u < 0.5) lane(s);
      else if (u < 0.6 && ax && ax.ticks.length) { const k = ax.ticks[Math.floor(r() * ax.ticks.length)]; ring(xOf(k.w), TL.R * 1.12, ROLE.axis, 2); }
      else if (u < 0.66) { const rad = TL.R * 1.12 * Math.sqrt(r()), a = r() * 6.2832, x = xOf(1) + 0.03; at(s, x, tlBend(x) + Math.sin(a) * rad, Math.cos(a) * rad, ROLE.now, r(), 0); }
      else if (u < 0.72) { const x = TL.x0 + r() * (TL.x1 - TL.x0); at(s, x, tlBend(x) + gauss(r) * 0.004, gauss(r) * 0.004, ROLE.axis, 0.5, 2); }
      else halo(s, 0.035);
    } else if (form === "grid") {
      const G = lay, left = GRID.left, bottom = G.bottom;
      const cellAt = () => {
        const o = owner(s); if (o < 0) return null;
        const e = model.entities[o], row = G.rowOf.get(e.kind), col = G.colIndex(e.status);
        return { row, col };
      };
      const tile = () => {         // a cell's tile is filled evenly; its brightness, not its crowding, says how many records it holds
        if (!G.tiles.length) { halo(s, 0.03); return; }
        let x = r() * G.tiles[G.tiles.length - 1].cum, lo = 0, hi = G.tiles.length - 1;
        while (lo < hi) { const m = (lo + hi) >> 1; if (G.tiles[m].cum < x) lo = m + 1; else hi = m; }
        const t = G.tiles[lo], px = left + t.col * G.colW + 0.008 + r() * (G.colW - 0.016), py = G.rowTop[t.row] - 0.005 - r() * (G.rowH[t.row] - 0.01);
        at(s, px, py, 0, ROLE.tile, 0, t.n, t.members[(s * 7) % t.members.length]);
      };
      if (ly === LAYER_ATM) halo(s, 0.04, true);
      else if (ly === LAYER_BRAIN || ly === LAYER_FIELD) tile();
      else if (ly === LAYER_NEURAL) {
        if (r() < 0.6) { const k = Math.floor(r() * (G.nr + 1)), y = k < G.nr ? G.rowTop[k] : bottom; at(s, left + r() * GRID.width, y, 0, ROLE.axis, 0); }
        else { const k = Math.floor(r() * (G.nc + 1)); at(s, left + k * G.colW, bottom + r() * (GRID.top - bottom), 0, ROLE.axis, 0); }
      } else if (u < 0.4) tile();
      else if (u < 0.6) { const k = Math.floor(r() * (G.nr + 1)), y = k < G.nr ? G.rowTop[k] : bottom; at(s, left + r() * GRID.width, y, 0, ROLE.axis, 0.5); }
      else if (u < 0.7) { const rr = Math.floor(r() * (G.nr + 1)), cc2 = Math.floor(r() * (G.nc + 1)); at(s, left + cc2 * G.colW + gauss(r) * 0.006, (rr < G.nr ? G.rowTop[rr] : bottom) + gauss(r) * 0.006, 0, ROLE.axis, 1); }
      else halo(s, 0.03);
    } else if (form === "execution") {
      const cols = lay.columns || [];
      if (ly === LAYER_ATM) halo(s, 0.04, true);
      else if (ly === LAYER_BRAIN) halo(s, 0.03);
      else if (fl.length && (ly === LAYER_NEURAL || (ly === LAYER_MEMBRANE && u < 0.58))) edge(s, 0.005);
      else if (cols.length && (ly === LAYER_FIELD || (ly === LAYER_MEMBRANE && u < 0.7))) {
        const c = cols[Math.floor(r() * cols.length)];
        at(s, c.x + gauss(r) * 0.006, c.bottom - 0.25 + r() * (c.top - c.bottom + 0.5), (r() - 0.5) * 0.7, ROLE.axis, 0.5, 3);
      } else halo(s, 0.035);
    } else if (form === "hypotheses") {
      const peaks = lay.peaks || [];
      const ext = lay.ext;
      if (ly === LAYER_ATM || ly === LAYER_BRAIN || ly === LAYER_FIELD) halo(s, 0.04, ly === LAYER_ATM);
      else if (ly === LAYER_NEURAL || (ly === LAYER_MEMBRANE && u > 0.9)) {
        const q = r();
        if (q < 0.55 && peaks.length) {          // an assumption ring at each hill's foot
          const pk = peaks[Math.floor(r() * peaks.length)], a = r() * 6.2832;
          at(s, pk.x + Math.cos(a) * lay.ring, terrainY(peaks, pk.x + Math.cos(a) * lay.ring, pk.z + Math.sin(a) * lay.ring) + 0.012, pk.z + Math.sin(a) * lay.ring, ROLE.ring, 0, 0, pk.i);
        } else if (q < 0.9) {                    // the scale: a ring at each quarter, at the exact height of a record at that probability
          const lv = Math.floor(r() * 5) / 4, a = r() * 6.2832;
          at(s, Math.cos(a) * (ext + 0.02), peakTop(lv), Math.sin(a) * (ext + 0.02), ROLE.axis, lv, 4);
        } else at(s, -ext - 0.02, -0.55 + r() * 1.1, 0, ROLE.axis, 0.5, 5);
      } else if (u > 0.82 && u < 0.9 && peaks.length) {      // a stem from each record down to the floor: the height is the probability
        const pk = peaks[Math.floor(r() * peaks.length)], top = ent[pk.i * 3 + 1], k = r();
        at(s, pk.x + gauss(r) * 0.003, TERRAIN.y0 + (top - TERRAIN.y0) * k, pk.z + gauss(r) * 0.003, ROLE.stem, k, (top + 0.55) / 1.1, pk.i);
      } else if (u < 0.9) {                       // the terrain: a wire mesh over the floor, lifted by each hill, and a thin fill between
        let x, z, fill = 0, own = -1;
        if (r() < 0.55 && peaks.length) {          // each hill is drawn as contour rings and spokes, so its height reads; they are its peak's
          if (!lay.hillCum) { let t = 0; lay.hillCum = peaks.map(p => (t += 0.15 + p.h)); }
          const q = r() * lay.hillCum[lay.hillCum.length - 1]; let k = 0; while (k < peaks.length - 1 && lay.hillCum[k] < q) k++;
          const pk = peaks[k], rings = [0.05, 0.1, 0.17, 0.26, 0.37, 0.5], ringed = r() < 0.62;
          const rho = ringed ? rings[Math.floor(r() * rings.length)] : r() * 0.55, ang = ringed ? r() * 6.2832 : Math.floor(r() * 12) / 12 * 6.2832;
          x = pk.x + Math.cos(ang) * rho; z = pk.z + Math.sin(ang) * rho; own = pk.i;
        } else if (r() < 0.8) {                    // the floor between them: a coarse grid
          const g = 0.2, k = Math.round((r() * 2 - 1) * ext / g) * g, w = (r() * 2 - 1) * ext;
          if (r() < 0.5) { x = k; z = w; } else { x = w; z = k; }
          if (Math.hypot(x, z) > ext) { const f = ext / Math.hypot(x, z); x *= f; z *= f; }
          fill = 1;
        } else { const rr = ext * Math.sqrt(r()), a = r() * 6.2832; x = Math.cos(a) * rr; z = Math.sin(a) * rr; fill = 1; }
        at(s, x, terrainY(peaks, x, z) - 0.02, z, ROLE.terrain, Math.hypot(x, z) / ext, fill, own);
      } else halo(s, 0.035);
    } else if (form === "mastery") {
      const leaves = lay.leaves || [], root = lay.root || [0, MASTERY.ground, 0];
      const leafOf = () => { const o = owner(s); return leaves.find(l => l.i === o) || leaves[Math.floor(r() * leaves.length)]; };
      const branch = () => {
        const lf = leafOf(); if (!lf) { halo(s, 0.04); return; }
        const dn = lay.nodes.find(n => n.level === 0 && (lf.from.level === 0 ? n === lf.from : n.label === lf.from.parent));
        const stops = [root, dn ? [dn.x, dn.y, dn.z] : root]; if (lf.from.level === 1) stops.push([lf.from.x, lf.from.y, lf.from.z]); stops.push(lf.pos);
        const segs = stops.length - 1, q = r(), seg = q < 0.12 ? 0 : (q < 0.36 && segs === 3 ? 1 : segs - 1), t = r();
        const a = stops[seg], b = stops[seg + 1], sw = seg === 0 ? 0.012 : seg === 1 ? 0.008 : 0.0045, bulge = Math.sin(t * Math.PI) * 0.06 * (seg + 1) / segs;
        at(s, a[0] + (b[0] - a[0]) * t + gauss(r) * sw, a[1] + (b[1] - a[1]) * t + bulge + gauss(r) * sw, a[2] + (b[2] - a[2]) * t + gauss(r) * sw, ROLE.branch, (seg + t) / segs, lf.p, lf.i);
      };
      const ground = () => {
        const q = r(), g = MASTERY.ground;
        if (q < 0.5) { const rr = [0.5, 0.8, 1.1, 1.4][Math.floor(r() * 4)], a = r() * 6.2832; at(s, Math.cos(a) * rr, g, Math.sin(a) * rr, ROLE.axis, rr / 1.4, 0); }
        else if (q < 0.7 && lay.domains && lay.domains.length) { const n = lay.domains.length, a = Math.floor(r() * n) / n * 6.2832, d = r() * 1.45; at(s, Math.cos(a) * d, g, Math.sin(a) * d, ROLE.axis, d / 1.4, 0); }
        else if (q < 0.8) { const lv = Math.floor(r() * 5) / 4; at(s, -1.55 + gauss(r) * 0.004, MASTERY.base + lv * MASTERY.rise, gauss(r) * 0.004, ROLE.axis, lv, 6); }
        else { const rr = 1.45 * Math.sqrt(r()), a = r() * 6.2832; at(s, Math.cos(rr * 0 + a) * rr, g, Math.sin(a) * rr, ROLE.axis, rr / 1.45, 0); }
      };
      const stem = () => {
        const lf = leafOf(); if (!lf) { halo(s, 0.04); return; }
        const k = r(), y = MASTERY.ground + (lf.pos[1] - MASTERY.ground) * k;
        at(s, lf.pos[0] + gauss(r) * 0.003, y, lf.pos[2] + gauss(r) * 0.003, ROLE.stem, k, lf.p, lf.i);
      };
      if (ly === LAYER_ATM) halo(s, 0.04, true);
      else if (ly === LAYER_BRAIN) { const lf = leafOf(); if (lf) { const sp = 0.03 + 0.05 * lf.p; at(s, lf.pos[0] + gauss(r) * sp, lf.pos[1] + gauss(r) * sp, lf.pos[2] + gauss(r) * sp, ROLE.halo, 0, 0, lf.i); } else halo(s, 0.04); }
      else if (ly === LAYER_NEURAL) branch();
      else if (ly === LAYER_FIELD) ground();
      else if (u < 0.3) branch();
      else if (u < 0.5) stem();
      else if (u < 0.82) ground();
      else halo(s, 0.04);
    } else if (form === "intention") {
      const foci = lay.foci || [];
      if (ly === LAYER_ATM) halo(s, 0.04, true);
      else if (!foci.length) halo(s, 0.04);
      else if (ly === LAYER_BRAIN) {               // each outcome glows where its work arrives: wider the more serves it, a small glow if none does
        if (!lay.glowCum) { let t = 0; lay.glowCum = foci.map(f => (t += 1 + f.n)); }
        const q = r() * lay.glowCum[lay.glowCum.length - 1]; let lo = 0, hi = foci.length - 1;
        while (lo < hi) { const m = (lo + hi) >> 1; if (lay.glowCum[m] < q) lo = m + 1; else hi = m; }
        const fc = foci[lo], sp = 0.02 + 0.05 * Math.min(1, fc.n / 12);
        at(s, fc.x + gauss(r) * sp, fc.y + gauss(r) * sp, fc.z + gauss(r) * sp, ROLE.halo, 0, 0, fc.i);
      } else if (fl.length && (ly === LAYER_NEURAL || (ly === LAYER_MEMBRANE && u < 0.6))) edge(s, 0.004);   // the chains, flowing in
      else halo(s, 0.035);       // nothing else: only what the records and their relations give
    } else if (form === "you") {
      const facets = lay.facets || [], c = lay.center || [0, 0, 0];
      const memberOf = f => f.members.length ? f.members[(s * 13) % f.members.length] : -1;
      if (ly === LAYER_ATM) halo(s, 0.04, true);
      else if (ly === LAYER_BRAIN) {               // the person: a dense core
        const rr = 0.075 * Math.cbrt(r()), th = r() * 6.2832, ph = Math.acos(2 * r() - 1);
        at(s, c[0] + rr * Math.sin(ph) * Math.cos(th), c[1] + rr * Math.cos(ph), c[2] + rr * Math.sin(ph) * Math.sin(th), ROLE.now, r(), 0);
      } else if (ly === LAYER_NEURAL) {            // orbits around it, each on its own tilt
        const k = Math.floor(r() * 9), rad = 0.16 + 0.018 * k, a = r() * 6.2832, tx = k * 0.7, tz = k * 1.3;
        let x = Math.cos(a) * rad, y = Math.sin(a) * rad, z = 0;
        [y, z] = [y * Math.cos(tx), y * Math.sin(tx)];
        [x, y] = [x * Math.cos(tz) - y * Math.sin(tz), x * Math.sin(tz) + y * Math.cos(tz)];
        at(s, c[0] + x, c[1] + y, c[2] + z, ROLE.ring, 0, 0, -1);
      } else if (facets.length && (ly === LAYER_FIELD || (ly === LAYER_MEMBRANE && u < 0.3))) {   // a spoke to each facet, a little curved
        const f = facets[Math.floor(r() * facets.length)], t = 0.22 + 0.78 * r(), bend = 0.12 * Math.sin(t * Math.PI);
        at(s, f.anchor[0] * t - Math.sin(f.rad) * bend, c[1] + (f.anchor[1] - c[1]) * t + Math.cos(f.rad) * bend, 0, ROLE.axis, t, 0, memberOf(f));
      } else if (facets.length && ly === LAYER_MEMBRANE && u < 0.45) {        // each facet's own node
        const f = facets[Math.floor(r() * facets.length)];
        at(s, f.anchor[0] + gauss(r) * 0.025, f.anchor[1] + gauss(r) * 0.025, gauss(r) * 0.025, ROLE.axis, 0.5, 2, memberOf(f));
      } else halo(s, 0.035);
    } else halo(s, 0.04);
  }
  return pos;
}

// How each role looks, per particle: a = (r, g, b, opacity), b = (size, flow speed, phase, mode). Mode 1 shades by
// height, 2 breathes (a contradiction does not rest). Structure stays well under a record's brightness.
const PLAT_ = [0.98, 0.90, 0.80];
export function lookFor(form, model, sub, ctx) {
  const S = sub.length / 3, a = new Float32Array(S * 4), b = new Float32Array(S * 4);
  const { role, p1, p2 } = sub, sColor = ctx.sColor, cl = model._cl, exec = FLOWS_RIGHT.has(form);
  const dom = cl ? cl.clusters.map(c => (c.kindList[0] ? ctx.colorOfKind(c.kindList[0][0]) : [0.8, 0.55, 0.38])) : [];
  const setA = (s, c, al) => { a[s * 4] = c[0]; a[s * 4 + 1] = c[1]; a[s * 4 + 2] = c[2]; a[s * 4 + 3] = al; };
  const setB = (s, size, flow = 0, phase = 0, mode = 0) => { b[s * 4] = size; b[s * 4 + 1] = flow; b[s * 4 + 2] = phase; b[s * 4 + 3] = mode; };
  for (let s = 0; s < S; s++) {
    const sc = [sColor[s * 3], sColor[s * 3 + 1], sColor[s * 3 + 2]], v = 0.8 + 0.4 * ((s * 0.6180339) % 1);
    switch (role[s]) {
      case ROLE.halo: if (p2[s] > 0.5) { setA(s, sc, 0.5); setB(s, 0.9); } else { setA(s, sc, 0.9); setB(s, 1.0); } break;
      case ROLE.nebula: { const c = dom[p2[s]] || sc; setA(s, [c[0] * 0.75 * v + 0.06, c[1] * 0.75 * v + 0.04, c[2] * 0.75 * v + 0.04], 0.5); setB(s, 3.0); break; }
      case ROLE.axis: setA(s, [0.95 * v, 0.88 * v, 0.80 * v], p2[s] === 1 ? 0.8 : 0.6); setB(s, p2[s] === 2 ? 1.9 : 1.8); break;
      case ROLE.edge: {
        const g = EDGE_GROUPS[p2[s]], flows = exec || g.flow !== 0;
        const c = g.color; setA(s, [c[0] * 0.9 * v, c[1] * 0.9 * v, c[2] * 0.9 * v], p2[s] === 1 ? 0.85 : (p2[s] === 3 ? 0.4 : 0.72));
        setB(s, p2[s] === 3 ? 1.1 : 1.6, flows ? 0.26 : 0, p1[s] * (exec ? 7 : 5) + (s % 7) * 0.13, p2[s] === 1 ? 2 : 0); break;
      }
      case ROLE.terrain: setA(s, [0.95 * v, 0.62 * v, 0.40 * v], (p2[s] > 0.5 ? 0.42 : 0.9) * (1 - 0.85 * Math.max(0, p1[s] - 0.7) / 0.3)); setB(s, p2[s] > 0.5 ? 1.2 : 1.7, 0, 0, 1); break;
      case ROLE.ring: setA(s, [PLAT_[0] * 0.95 * v, PLAT_[1] * 0.95 * v, PLAT_[2] * 0.95 * v], 0.9); setB(s, 1.8); break;
      case ROLE.branch: { const m = p2[s], t = 0.18 + 0.82 * m; setA(s, [(0.62 + 0.36 * t) * v, (0.34 + 0.56 * t) * v, (0.22 + 0.58 * t) * v], 0.8 + 0.2 * m); setB(s, 1.6, 0.1, p1[s] * 5, 0); break; }
      case ROLE.stem: { const m = p2[s], t = 0.18 + 0.82 * m; setA(s, [(0.62 + 0.36 * t) * v, (0.34 + 0.56 * t) * v, (0.22 + 0.58 * t) * v], (0.4 + 0.5 * m) * (0.5 + 0.5 * p1[s])); setB(s, 1.4, 0.08, p1[s] * 3, 0); break; }
      case ROLE.tile: setA(s, [0.74 * v, 0.70 * v, 0.86 * v], 0.16 + 0.34 * Math.min(1, p2[s] / 6)); setB(s, 1.7); break;
      case ROLE.now: setA(s, [PLAT_[0] * 0.9, PLAT_[1] * 0.9, PLAT_[2] * 0.9], 0.4); setB(s, 2.2); break;
      default: setA(s, [sc[0] * 1.6, sc[1] * 1.6, sc[2] * 1.6], 1); setB(s, 1.1);   // the body's own look in transit
    }
  }
  return { a, b };
}

// ------------------------------------------------------------------ labels
// What each form names about its own structure, from the records themselves: cluster kinds and titles, real
// dates, kinds and statuses, probabilities, skill paths. Positions are in world space; the page projects them.
// Each item: { key, p: [x, y, z], text, sub?, prio (0..10), align?: "left" | "right" | "center" }.
const pluralize = n => (/s$/.test(n) ? n : n.replace(/y$/, "ie") + "s");
const clip = (s, n) => (s = String(s || "")).length > n ? s.slice(0, n - 1) + "…" : s;
export function zoneLabelData(form, model, ent, lay, nameOf = k => k) {
  const out = [], clean = s => String(s || "").replace(/\[demo\]\s*/g, "");
  lay = lay || {};
  if (form === "human") {
    return [{ key: "h0", p: [0.5, 0.84, 0], text: "memory · skills · hypotheses", prio: 6, align: "left" }, { key: "h1", p: [0.5, 0.38, 0], text: "projects · goals · plans", prio: 6, align: "left" },
            { key: "h2", p: [-0.55, 0.1, 0], text: "runs · agents · tasks", prio: 6, align: "right" }, { key: "h3", p: [0.5, -0.5, 0], text: "claims · evidence · requests", prio: 6, align: "left" }];
  }
  if ((form === "constellation" || form === "network") && model._cl) {
    for (const c of model._cl.clusters) {
      if (!c.members.length) continue;
      let cx = 0, cy = 0, cz = 0, ymax = -9;
      for (const i of c.members) { cx += ent[i * 3]; cy += ent[i * 3 + 1]; cz += ent[i * 3 + 2]; ymax = Math.max(ymax, ent[i * 3 + 1]); }
      const n = c.members.length; cx /= n; cy /= n; cz /= n;
      const kinds = c.kindList.slice(0, 2).map(([k]) => nameOf(k)).join(" · ");
      const t = c.central >= 0 ? clean(model.entities[c.central].label) : "";
      out.push({ key: `cl${c.n}`, p: [cx, Math.max(cy + 0.14, ymax + 0.1), cz], text: kinds, sub: `${n} · ${clip(t, 34)}`, prio: 5 + 3 * n / model.entities.length });
    }
  } else if (form === "timeline" && lay.axis) {
    const ax = lay.axis, xOf = w => TL.x0 + w * (TL.x1 - TL.x0);
    for (const t of ax.ticks) out.push({ key: `t${t.t}`, p: [xOf(t.w), tlBend(xOf(t.w)) - TL.R * 1.12 - 0.12, 0], text: t.label, prio: 9, align: "center" });
    out.push({ key: "now", p: [xOf(1) + 0.03, tlBend(xOf(1)) + TL.R * 1.12 + 0.14, 0], text: "now", prio: 10, align: "center" });
    if (ax.undated) out.push({ key: "undated", p: [TL.gutter, tlBend(TL.gutter) + TL.R * 1.12 + 0.14, 0], text: "undated", sub: `${ax.undated} records`, prio: 7, align: "center" });
    const cnt = {}; model.entities.forEach(e => { cnt[e.kind] = (cnt[e.kind] || 0) + 1; });
    lay.kinds.forEach((k, ln) => { const [y, z] = tlLane(ln, lay.nk, TL.x0 - 0.05); out.push({ key: `ln${k}`, p: [TL.x0 - 0.05, y, z], text: nameOf(k), prio: 2 + 3 * cnt[k] / Math.max(1, model.entities.length), align: "right" }); });
  } else if (form === "grid" && lay.kinds) {
    const cnt = {}; model.entities.forEach(e => { cnt[e.kind] = (cnt[e.kind] || 0) + 1; });
    lay.kinds.forEach((k, r) => out.push({ key: `r${k}`, p: [GRID.left - 0.03, lay.rowTop[r] - lay.rowH[r] / 2, 0], text: nameOf(k), sub: String(cnt[k]), prio: 6, align: "right" }));
    lay.cols.forEach((c, i) => out.push({ key: `c${c}`, p: [GRID.left + (i + 0.5) * lay.colW, GRID.top + 0.05 + (i % 2) * 0.075, 0], text: c.replace(/_/g, " "), prio: 8, align: "center" }));
  } else if (form === "execution" && lay.columns) {
    for (const c of lay.columns) out.push({ key: `x${c.L}`, p: [c.x, c.top + 0.26, 0], text: c.kinds.slice(0, 2).map(([k]) => nameOf(k)).join(" · "), sub: `${c.n} record${c.n === 1 ? "" : "s"}`, prio: 9, align: "center" });
  } else if (form === "hypotheses" && lay.peaks) {
    for (let q = 0; q <= 4; q++) out.push({ key: `p${q}`, p: [-(lay.ext + 0.07), peakTop(q / 4), 0], text: `${q * 25}%`, prio: 9, align: "right" });
  } else if (form === "mastery" && lay.nodes) {
    for (const nd of lay.nodes) out.push({ key: `m${nd.level}${nd.label}`, p: [nd.x, nd.y - 0.07, nd.z], text: clean(nd.label), prio: nd.level === 0 ? 8 : 6, align: "center" });
    for (let q = 0; q <= 4; q++) out.push({ key: `s${q}`, p: [-1.6, MASTERY.base + (q / 4) * MASTERY.rise, 0], text: `${q * 25}%`, prio: 7, align: "right" });
  } else if (form === "intention" && lay.foci) {
    if (!lay.foci.length) out.push({ key: "i0", p: [0, 0.1, 0], text: "no goals, objectives or projects yet", prio: 9, align: "center", keep: true });
    if (lay.foci.length) {     // the outcomes themselves are named by their record labels, which the page ranks first
      out.push({ key: "iw", p: [lay.x0, INTENT.top + 0.2, 0], text: "the work", prio: 9, align: "center", keep: true });
      out.push({ key: "io", p: [INTENT.fx, INTENT.top + 0.2, 0], text: "what it is for", prio: 9, align: "center", keep: true });
    }
  } else if (form === "you" && lay.facets) {
    out.push({ key: "you", p: [0, (lay.center || [0, 0, 0])[1] - 0.2, 0], text: "you", prio: 10, align: "center", keep: true });   // keep: named on a phone too
    for (const f of lay.facets) {
      // a side facet is named on its inner side, toward you, where the page's panels never are; top and bottom, beyond the node
      const side = Math.cos(f.rad), mid = Math.abs(side) < 0.2;
      out.push({ key: `y${f.key}`, p: [f.anchor[0] - 0.07 * Math.sign(side), f.anchor[1] + (mid ? 0.09 * Math.sign(Math.sin(f.rad)) : -0.06), 0],
                 text: f.key, sub: f.n ? `${f.n} record${f.n === 1 ? "" : "s"}` : "none recorded yet", prio: 9, align: mid ? "center" : side > 0 ? "right" : "left", keep: true });
    }
  }
  return out;
}

// Screen-space label placement with collision avoidance. Items are placed in order of importance: must-haves
// first (the selected and hovered record), then by `prio`; a label that was showing a moment ago gets a small
// bonus, so the set does not flicker. A record label tries eight slots around its point, a zone label stays on
// its anchor (nudged up or down); anything that would overlap a placed label, leave the screen or cover one of
// the `avoid` rectangles is not shown. Records are capped; zone labels have a cap of their own.
// item: { key, x, y, w, h, prio, kind: "rec" | "zone", must?, align? } with x, y the anchor in pixels.
export function layoutLabels(items, o) {
  const { W, H, cap = 14, zoneCap = 40, avoid = [], prev = null, pad = 3, margin = 6 } = o;
  const placed = [], out = new Map();
  const hit = (b, list) => list.some(q => b.x < q.x + q.w + pad && b.x + b.w + pad > q.x && b.y < q.y + q.h + pad && b.y + b.h + pad > q.y);
  const inside = b => b.x >= margin && b.y >= margin && b.x + b.w <= W - margin && b.y + b.h <= H - margin;
  const score = it => (it.must ? 1000 : 0) + it.prio + (prev && prev.has(it.key) ? 0.75 : 0);
  const order = items.slice().sort((a, b) => score(b) - score(a));
  let nRec = 0, nZone = 0;
  for (const it of order) {
    const rec = it.kind === "rec";
    if (!it.must && (rec ? nRec >= cap : nZone >= zoneCap)) continue;
    const { x, y, w, h } = it, al = it.align || "center", slots = [];
    if (rec) {
      slots.push([x + 12, y - h / 2], [x - 12 - w, y - h / 2], [x - w / 2, y - 14 - h], [x - w / 2, y + 14], [x + 10, y - h - 6], [x + 10, y + 6], [x - 10 - w, y - h - 6], [x - 10 - w, y + 6]);
      if (it.must) slots.push([x + 10, y - 2 * h - 10], [x + 10, y + h + 10], [x - 10 - w, y - 2 * h - 10], [x - 10 - w, y + h + 10]);   // a must-show label tries a step farther before it covers another
    } else {
      const bx = al === "right" ? x - w : al === "left" ? x : x - w / 2;
      slots.push([bx, y - h / 2], [bx, y - h / 2 - h - 2], [bx, y - h / 2 + h + 2]);
    }
    let chosen = null;
    for (const [bx, by] of slots) {
      const b = { x: bx, y: by, w, h };
      if (inside(b) && !hit(b, placed) && !hit(b, avoid)) { chosen = b; break; }
    }
    if (!chosen && it.must) {     // no free slot: a must-show label takes the one that covers the least of what is placed,
      // counting what it would hide under a panel four times over (a label beside another can still be read; under a panel, not)
      const fit = ([bx, by]) => ({ x: Math.max(margin, Math.min(W - w - margin, bx)), y: Math.max(margin, Math.min(H - h - margin, by)), w, h });
      const area = (b, q) => Math.max(0, Math.min(b.x + b.w, q.x + q.w) - Math.max(b.x, q.x)) * Math.max(0, Math.min(b.y + b.h, q.y + q.h) - Math.max(b.y, q.y));
      const cover = b => placed.reduce((s, q) => s + area(b, q), 0) + 4 * avoid.reduce((s, q) => s + area(b, q), 0);
      chosen = slots.map(fit).reduce((a, b) => (cover(b) < cover(a) ? b : a));
    }
    if (!chosen) continue;
    placed.push(chosen); out.set(it.key, chosen); if (rec) nRec++; else nZone++;
  }
  return out;
}

// Each body particle's nearest entity (in the human form), through a uniform grid. The grid is a dense array of
// cells (counting sort, so each cell keeps its entities in index order), not a map of string keys: same answer, a
// fraction of the time.
export function assignParents(bodyPos, entPos, E) {
  const S = bodyPos.length / 3, parent = new Int32Array(S).fill(-1);
  if (!E) return parent;
  const cell = 0.08, RING = 4;
  const ex = new Int32Array(E), ey = new Int32Array(E), ez = new Int32Array(E);
  let x0 = Infinity, y0 = Infinity, z0 = Infinity, x1 = -Infinity, y1 = -Infinity, z1 = -Infinity;
  for (let i = 0; i < E; i++) {
    const a = Math.floor(entPos[i * 3] / cell), b = Math.floor(entPos[i * 3 + 1] / cell), c = Math.floor(entPos[i * 3 + 2] / cell);
    ex[i] = a; ey[i] = b; ez[i] = c;
    if (a < x0) x0 = a; if (a > x1) x1 = a; if (b < y0) y0 = b; if (b > y1) y1 = b; if (c < z0) z0 = c; if (c > z1) z1 = c;
  }
  const nx = x1 - x0 + 1, ny = y1 - y0 + 1, nz = z1 - z0 + 1;
  if (!(nx * ny * nz <= 4e6)) return assignParentsMap(bodyPos, entPos, E);   // a field spread too thin for a dense grid (or not finite)
  const start = new Int32Array(nx * ny * nz + 1), items = new Int32Array(E);
  for (let i = 0; i < E; i++) start[((ex[i] - x0) * ny + (ey[i] - y0)) * nz + (ez[i] - z0) + 1]++;
  for (let k = 0; k < start.length - 1; k++) start[k + 1] += start[k];
  const fill = start.slice(0, -1);
  for (let i = 0; i < E; i++) items[fill[((ex[i] - x0) * ny + (ey[i] - y0)) * nz + (ez[i] - z0)]++] = i;
  for (let s = 0; s < S; s++) {
    const x = bodyPos[s * 3], y = bodyPos[s * 3 + 1], z = bodyPos[s * 3 + 2];
    const cx = Math.floor(x / cell), cy = Math.floor(y / cell), cz = Math.floor(z / cell);
    let best = -1, bd = 1e9;
    for (let ring = 1; ring <= RING && best < 0; ring++) {
      for (let dx = -ring; dx <= ring; dx++) {
        const gx = cx + dx - x0; if (gx < 0 || gx >= nx) continue;
        for (let dy = -ring; dy <= ring; dy++) {
          const gy = cy + dy - y0; if (gy < 0 || gy >= ny) continue;
          for (let dz = -ring; dz <= ring; dz++) {
            const gz = cz + dz - z0; if (gz < 0 || gz >= nz) continue;
            const c = (gx * ny + gy) * nz + gz;
            for (let k = start[c], e = start[c + 1]; k < e; k++) {
              const i = items[k];
              const d = (entPos[i * 3] - x) ** 2 + (entPos[i * 3 + 1] - y) ** 2 + (entPos[i * 3 + 2] - z) ** 2;
              if (d < bd) { bd = d; best = i; }
            }
          }
        }
      }
    }
    parent[s] = best;
  }
  return parent;
}
// the original, kept as the fallback and as the reference the dense grid is tested against
export function assignParentsMap(bodyPos, entPos, E) {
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
