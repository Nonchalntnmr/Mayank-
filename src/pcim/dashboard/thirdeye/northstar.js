// Third Eye, the north star: one whole interaction, behind the same flag as the engine (?thirdeye=1).
//
//   "Show me everything that could invalidate my research hypothesis", typed or spoken. The field reorganises around
//   the hypothesis: it at the centre, what could invalidate it on rings whose distance is a number (how many points of
//   its probability each would cost), grouped by kind, with the paths to what it rests on drawn. Two hypotheses
//   captured (a pinch, a click, or Tab and Space) and brought together (two hands closing, or Q) show where they agree,
//   what contradicts them (outside), the evidence missing and the beliefs near 50%, and whether both numbers can hold
//   (P(a) + P(b) against 1, and the overlap bound). A hypothesis pulled apart (two hands opening, or E) shows its
//   independent parts and its open questions, each with a research task. Gathered into a plan (a pinch, a drag, or
//   G), the questions become research runs that start only after BOTH a deliberate confirm (the engine's execute
//   intent, or Enter) AND a press of "Authorise N research runs", which sends the plan's own token. Their real states
//   then show in the field, as shape and colour chosen by the state alone. Stop-all is always one press away; Esc, or
//   both palms held 1.5 s and confirmed (the engine's reset), returns the field to its form.
//
// Every number comes from thirdeye_ops.py: the person's own beliefs and links, no model call. A gesture never commits
// anything consequential by itself: while the intent filter is unsure it only previews, reversibly. The camera moves
// only on a discrete step, never while the person is moving it, and reduced motion is respected.
//
// The first half is pure (the phrase, the three layouts, the state machine, the gesture router), tested in node. The
// second half is the page's, wired from mayank-app.js through a small host object; it is loaded only when the flag is
// on, and never in a static build. Copyright The ALTER authors. Apache-2.0.
import { springStep } from "./signal.js";

export const NS_VERSION = "northstar/1";
export const BELIEF = new Set(["hypothesis", "assumption", "claim", "debate"]);

// ---------------------------------------------------------------- the phrase
const VERBS = "invalidate|disprove|refute|falsify|undermine|overturn|break|sink";
const PHRASE = new RegExp(String.raw`^\s*(?:(?:please|ok|okay|so|hey mayank|mayank)[,\s]+)*(?:(?:show|tell|give|find)\s+me\s+)?`
  + String.raw`(?:(?:everything|anything|all|whatever|what|the things)\s+)?(?:(?:that|which)\s+)?(?:could|might|would|can|may)\s+`
  + String.raw`(?:${VERBS})\b\s*(.*?)\s*[?.!]*\s*$`, "i");
// "my research hypothesis", "this", "the hypothesis": no words to search by; the selected belief if there is one
const GENERIC = /^(?:(?:my|the|this|that|our)\s+)?(?:(?:main|research|current|working|central|core|selected|own)\s+)*(?:hypothesis|belief|claim|idea|theory)?$|^(?:it|this|that|this one|that one)$/i;
export function parsePhrase(text) {
  const m = PHRASE.exec(String(text || "").replace(/[“”]/g, '"'));
  if (!m) return null;
  const target = m[1].replace(/^["']+|["']+$/g, "").trim();
  return { op: "invalidators", target, generic: GENERIC.test(target) };
}

// ---------------------------------------------------------------- layouts (a plane facing the camera: x right, y up)
// World units from the gathering's centre. Pure functions of what the operation returned.
export const RINGS = Object.freeze({ inner: 0.26, outer: 0.64, none: 0.76, slot: [[-0.98, 0.52], [0.98, 0.52]] });
export function niceCeil(x) {
  if (!(x > 0)) return 0.1;
  const e = Math.pow(10, Math.floor(Math.log10(x))), f = x / e;
  return ([1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10].find(v => f <= v + 1e-9) || 10) * e;
}
// the stronger an invalidator (points of P it costs), the nearer the centre; one with no number on the outer ring
export const radiusOf = (s, smax) => (s == null || !(smax > 0) ? RINGS.none
  : RINGS.inner + (RINGS.outer - RINGS.inner) * (1 - Math.max(0, Math.min(1, s / smax))));
export const GROUPS = ["contradictions", "counterexamples", "foundation contradictions", "weak links", "sensitivity"];
export const GROUP_WORD = { contradictions: "contradicts it", counterexamples: "counterexamples", "foundation contradictions": "against what it rests on",
                            "weak links": "weak links", sensitivity: "it is most sensitive to" };
const GROUP_OF = { contradiction: "contradictions", counterexample: "counterexamples", "foundation contradiction": "foundation contradictions",
                   "weak link": "weak links", sensitivity: "sensitivity" };
const GAP = 0.9;                       // the angular gap between two groups, in items
const TAU = 2 * Math.PI;
const polar = (r, a) => [r * Math.cos(a), r * Math.sin(a)];

export function invalidatorsLayout(inv) {
  const s = inv && inv.subject;
  if (!s) return null;
  const first = new Map();                                   // one place per record: its first (strongest) reason
  for (const it of inv.items || []) if (it.entity && it.entity !== s.id && !first.has(it.entity)) first.set(it.entity, it);
  const items = [...first.values()];
  const smax = niceCeil(Math.max(0, ...items.map(it => it.strength ?? 0)));
  const groups = GROUPS.map(name => ({ name, list: items.filter(it => (it.group || GROUP_OF[it.kind]) === name)
    .sort((p, q) => (q.strength ?? -1) - (p.strength ?? -1)) })).filter(g => g.list.length);
  const total = groups.reduce((n, g) => n + g.list.length + GAP, 0), unit = total ? TAU / total : 0;
  const nodes = [{ id: s.id, x: 0, y: 0, r: 0, a: 0, role: "subject", kind: s.kind, p: s.p }], at = new Map([[s.id, [0, 0]]]), sectors = [];
  let a = Math.PI / 2 + (GAP / 2) * unit;                    // from the top, clockwise
  for (const g of groups) {
    const a0 = a;
    g.list.forEach((it, k) => {
      const ang = a - (GAP / 2 + k + 0.5) * unit, r = radiusOf(it.strength, smax), [x, y] = polar(r, ang);
      nodes.push({ id: it.entity, x, y, r, a: ang, role: "item", group: g.name, kind: it.kind, strength: it.strength, status: it.status, rank: it.rank,
                   text: it.text, numbers: it.numbers || null });
      at.set(it.entity, [x, y]);
    });
    a -= (g.list.length + GAP) * unit;
    const mid = (a0 + a) / 2, [lx, ly] = polar(RINGS.none + 0.13, mid);
    sectors.push({ name: g.name, label: GROUP_WORD[g.name], n: g.list.length, a0, a1: a, mid, x: lx, y: ly });
  }
  // a record on a path that is not an invalidator itself (what one rests on): near the centre, toward what it leads to
  const via = new Map();
  for (const it of inv.items || []) for (const id of it.path || []) if (!at.has(id)) (via.get(id) || via.set(id, []).get(id)).push(it.entity);
  for (const [id, ends] of via) {
    const ps = ends.map(e => at.get(e)).filter(Boolean);
    if (!ps.length) continue;
    const ang = Math.atan2(ps.reduce((t, p) => t + p[1], 0), ps.reduce((t, p) => t + p[0], 0)), [x, y] = polar(RINGS.inner * 0.6, ang);
    nodes.push({ id, x, y, r: RINGS.inner * 0.6, a: ang, role: "path" }); at.set(id, [x, y]);
  }
  const step = smax / 4, rings = [1, 2, 3, 4].map(k => ({ r: radiusOf(k * step, smax), value: k * step }));
  if (items.some(it => it.strength == null)) rings.push({ r: RINGS.none, value: null });
  const paths = (inv.items || []).filter(it => it.path && it.path.length >= 2).map(it => ({ ids: it.path.filter(id => at.has(id)), kind: it.kind, entity: it.entity }))
    .filter(p => p.ids.length >= 2);
  return { kind: "invalidators", nodes, rings, sectors, paths, smax, centre: s.id, span: 1.12 };
}

const spread = (n, half, gap) => Array.from({ length: n }, (_, k) => (n === 1 ? 0 : -Math.min(half, gap * (n - 1) / 2) + k * Math.min(2 * half / (n - 1), gap)));
export function convergeLayout(cv) {
  const A = cv && cv.subjects && cv.subjects.a, B = cv && cv.subjects && cv.subjects.b;
  if (!A || !B) return null;
  const nodes = [], at = new Map(), links = [], groups = [];
  const put = (id, x, y, role, extra = {}) => { if (!id || at.has(id)) return false; at.set(id, [x, y]); nodes.push({ id, x, y, role, ...extra }); return true; };
  put(A.id, -0.55, 0, "a", { kind: A.kind, p: A.p }); put(B.id, 0.55, 0, "b", { kind: B.kind, p: B.p });
  const sideOf = (ids, paths) => (ids.includes(A.id) || (paths.a && !paths.b) ? "a" : ids.includes(B.id) || (paths.b && !paths.a) ? "b" : null);
  // agreements: between the two
  const ag = []; for (const g of cv.agreements || []) for (const id of (g.ids || [g.id]).filter(Boolean)) ag.push({ id, g });
  const agFree = ag.filter(x => !at.has(x.id)), ys = spread(agFree.length, 0.36, 0.15);
  agFree.forEach((x, k) => put(x.id, 0, -ys[k], "agree", { label: x.g.kind }));
  for (const x of ag) if (x.id !== A.id && x.id !== B.id) links.push({ from: x.id, to: A.id, kind: "agree" }, { from: x.id, to: B.id, kind: "agree" });
  if (ag.length) groups.push({ name: "agree", label: "where they agree", x: 0, y: Math.max(0.12, ...ys.map(v => -v)) + 0.13, n: ag.length });
  // contradictions: outside, on the side of the one each bears on
  const con = { a: [], b: [] }; let flip = 0;
  for (const c of cv.contradictions || []) {
    const ends = [c.from, c.to, ...(c.ids || [])].filter(Boolean), other = ends.find(id => id !== A.id && id !== B.id);
    const side = sideOf(ends, { a: ends.includes(A.id), b: ends.includes(B.id) }) || (flip++ % 2 ? "b" : "a");
    if (other) con[side].push({ id: other, c });
    links.push({ from: c.from, to: c.to, kind: "against" });
  }
  for (const side of ["a", "b"]) {
    const L = con[side].filter(x => !at.has(x.id)), yy = spread(L.length, 0.4, 0.15), x0 = side === "a" ? -1.05 : 1.05;
    L.forEach((x, k) => put(x.id, x0, -yy[k], "against", { label: x.c.kind }));
    if (con[side].length) groups.push({ name: "against " + side, label: side === "a" ? "against the first" : "against the second", x: x0, y: Math.max(0.12, ...yy.map(v => -v)) + 0.13, n: con[side].length });
  }
  // missing evidence: below; the first's at the left, the second's at the right
  const order = { a: 0, both: 1, b: 2 }, sideKey = m => (m.of && m.of.length > 1 ? "both" : (m.of && m.of[0]) || "both");
  const miss = (cv.missing_evidence || []).filter(m => !at.has(m.id)).sort((p, q) => order[sideKey(p)] - order[sideKey(q)]);
  const xs = spread(miss.length, 0.8, 0.24);
  miss.forEach((m, k) => put(m.id, xs[k], -0.58 - (k % 2) * 0.08, "missing", { p: m.p, unrated: m.unrated }));
  for (const m of cv.missing_evidence || []) for (const w of m.of || []) links.push({ from: m.id, to: w === "a" ? A.id : B.id, kind: "missing" });
  const elsewhere = (cv.missing_evidence || []).length - miss.length;   // missing evidence that is also an agreement: shown there, marked
  for (const n of nodes) if ((cv.missing_evidence || []).some(m => m.id === n.id) && n.role !== "missing") n.missing = true;
  if ((cv.missing_evidence || []).length) groups.push({ name: "missing", label: "evidence missing", x: 0, y: -0.8, n: cv.missing_evidence.length, sub: elsewhere ? `${miss.length} here, ${elsewhere} among the agreements` : null });
  // near 50%: above (the beliefs within 10 points of even, and the debates left open)
  const U = cv.uncertainty || {}, near = [...(U.near_even || []).map(x => ({ id: x.id, p: x.p })), ...(U.open_debates || []).map(x => ({ id: x.id, p: x.p, debate: true }))]
    .filter(x => !at.has(x.id));
  const xn = spread(near.length, 0.6, 0.24);
  near.forEach((x, k) => put(x.id, xn[k], 0.58, "near", { p: x.p, debate: !!x.debate }));
  const nearAll = (U.near_even || []).length + (U.open_debates || []).length;
  if (nearAll) groups.push({ name: "near", label: "near 50%, or still argued", x: 0, y: 0.76, n: nearAll, sub: nearAll > near.length ? `${near.length} here; ${nearAll - near.length} of them are A or B` : null });
  return { kind: "converge", nodes, links, groups, a: A.id, b: B.id, span: 1.2 };
}

export function fractureLayout(fr) {
  const s = fr && fr.subject;
  if (!s) return null;
  const nodes = [], at = new Map(), parts = [], qnodes = [];
  const put = (id, x, y, role, extra = {}) => { if (!id || at.has(id)) return false; at.set(id, [x, y]); nodes.push({ id, x, y, role, ...extra }); return true; };
  put(s.id, 0, 0, "subject", { kind: s.kind, p: s.p });
  const comps = fr.components || [], k = Math.max(1, comps.length), TOP = Math.PI / 2;
  let reach = 0.3;
  comps.forEach((c, ci) => {
    const mid = TOP - (ci + 0.5) * TAU / k, half = Math.min(1.0, (Math.PI / k) * 0.7), out = 0.1;   // each part pushed out along its own direction
    const depth = m => Math.max(1, ((c.paths && c.paths[m]) || [s.id, m]).length - 1), byD = new Map();
    for (const m of c.members || []) (byD.get(depth(m)) || byD.set(depth(m), []).get(depth(m))).push(m);
    let rmax = 0.3;
    for (const [d, ms] of [...byD].sort((p, q) => p[0] - q[0])) {
      const r = Math.min(0.95, 0.3 + 0.2 * (d - 1)), angs = spread(ms.length, half, 0.22 / r);
      ms.forEach((m, j) => { const [x, y] = polar(r + out, mid + angs[j]); put(m, x, y, "member", { part: c.id, depth: d, inArithmetic: c.in_arithmetic }); });
      rmax = Math.max(rmax, r + out);
    }
    const [lx, ly] = polar(rmax + 0.17, mid);
    parts.push({ id: c.id, mid, r: rmax, factor: c.factor, inArithmetic: c.in_arithmetic, n: (c.members || []).length, x: lx, y: ly, roots: c.roots || [] });
    reach = Math.max(reach, rmax + 0.17);
  });
  // the evidence on each record: just outside it (on the hypothesis itself: above it, between the parts)
  for (const e of fr.evidence || []) {
    const items = (e.items || []).filter(it => it.entity && !at.has(it.entity));
    const base = at.get(e.on); if (!base || !items.length) continue;
    const isS = e.on === s.id, r0 = isS ? 0.2 : Math.hypot(base[0], base[1]) + 0.14, a0 = isS ? TOP : Math.atan2(base[1], base[0]);
    const angs = spread(items.length, 0.5, 0.16 / r0);
    items.forEach((it, j) => { const [x, y] = polar(r0, a0 + angs[j]); put(it.entity, x, y, "evidence", { direction: it.direction, status: it.status, on: e.on }); });
    reach = Math.max(reach, r0);
  }
  // the open questions: entities of their own on a corona outside everything, each as near the direction of what it
  // is about as an even spacing allows (so none covers another), and joined to it
  const qs = fr.questions || [], n = qs.length, R = reach + 0.3;
  const want = qs.map(q => { const b = at.get(q.about); return b && q.about !== s.id ? Math.atan2(b[1], b[0]) : TOP; });
  const order = qs.map((q, j) => j).sort((p, q) => want[p] - want[q] || p - q);
  const stepA = n ? TAU / n : 0;
  const off = Math.atan2(order.reduce((t, j, kk) => t + Math.sin(want[j] - kk * stepA), 0), order.reduce((t, j, kk) => t + Math.cos(want[j] - kk * stepA), 0));
  order.forEach((j, kk) => { const q = qs[j], [x, y] = polar(R, off + kk * stepA); qnodes.push({ id: q.id, x, y, about: q.about, kind: q.kind, weight: q.weight }); });
  return { kind: "fracture", nodes, parts, qnodes, subject: s.id, structure: fr.structure || null, span: R + 0.12 };
}

// ---------------------------------------------------------------- what an agent's state looks like (and nothing else does)
export const STATE_LOOK = Object.freeze({
  queued: { shape: "ring", colour: "#a39d92", dash: true, word: "queued" },
  running: { shape: "arc", colour: "#86c9cf", spin: true, word: "running" },
  "waiting for approval": { shape: "diamond", colour: "#dba857", word: "needs approval" },
  done: { shape: "disc", colour: "#efe8db", word: "done" },
  failed: { shape: "cross", colour: "#ec8a74", word: "failed" },
  unknown: { shape: "square", colour: "#6f6a63", word: "unknown" },
});
export const AGENT_LOOK = Object.freeze({ running: "#86c9cf", done: "#efe8db", failed: "#ec8a74", skipped: "#6f6a63" });
export const lookOf = state => STATE_LOOK[state] || STATE_LOOK.unknown;

// ---------------------------------------------------------------- the state machine
// idle -> invalidators -> converge / fracture -> planned -> armed -> running. Every event returns { ok, effects, why }.
// The ONLY way to an {call: "execute"} effect: "authorise" while armed, with the plan's own token, at least armDelay
// after the confirm that armed it and within armWindow of it; and the only way to armed is a "confirm" while the plan
// has been on screen for at least readDelay. A changed plan, Esc, a reset, an error or Stop-all disarms.
export const DEFAULT_GUARD = Object.freeze({ readDelay: 0.8, armDelay: 0.6, armWindow: 30 });
export const FIELD_STAGES = new Set(["invalidators", "converge", "fracture", "planned", "armed", "running"]);
export class NorthStarMachine {
  constructor({ clock = () => Date.now() / 1000, guard = {} } = {}) { this.clock = clock; this.g = { ...DEFAULT_GUARD, ...guard }; this.reset(); }
  reset() {
    this.stage = "idle"; this.subject = null; this.captured = []; this.focus = null; this.exclusive = false; this.gathered = [];
    this.plan = null; this.planAt = null; this.armedAt = null; this.confirmedBy = null; this.authorisedAt = null; this.assignment = null;
    this.inv = null; this.cv = null; this.fr = null; this.fracturedId = null; this.pending = null; this.why = ""; this.phrase = null; this.how = "";
  }
  get active() { return this.stage !== "idle" || !!this.pending; }
  no(why) { this.why = why; return { ok: false, effects: [], why }; }
  yes(effects = []) { this.why = ""; return { ok: true, effects }; }
  disarm() { if (this.stage === "armed") this.stage = "planned"; this.armedAt = null; this.confirmedBy = null; }
  send(ev) {
    const now = this.clock(), st = this.stage;
    switch (ev.type) {
      case "phrase": {
        const p = parsePhrase(ev.text);
        if (!p) return this.no("not the phrase");
        if (st === "running") return this.no("research is running: Esc or Stop-all first");
        this.phrase = { ...p, text: ev.text, how: ev.how || "typed" }; this.pending = "invalidators";
        return this.yes([{ call: "invalidators", target: p.target, generic: p.generic }]);
      }
      case "loaded": {
        this.pending = null;
        const d = ev.data || {};
        if (ev.op === "invalidators") {
          if (!d.subject) return this.no((d.resolution && d.resolution.note) || "no hypothesis");
          const keepRun = st === "running";
          this.inv = d; this.subject = d.subject.id; this.captured = []; this.focus = d.subject.id; this.how = ev.how || "";
          if (!keepRun) { this.stage = "invalidators"; this.plan = null; this.gathered = []; this.disarm(); }
          return this.yes([{ place: true }, { frame: true }]);
        }
        if (ev.op === "converge") { this.cv = d; this.stage = "converge"; this.plan = null; this.gathered = []; this.disarm(); return this.yes([{ place: true }, { frame: !ev.refresh }]); }
        if (ev.op === "fracture") {
          this.fr = d; this.fracturedId = d.subject && d.subject.id; this.stage = "fracture"; this.plan = null; this.gathered = []; this.disarm();
          return this.yes([{ place: true }, { frame: true }]);
        }
        if (ev.op === "plan") { this.plan = d; this.planAt = now; this.stage = "planned"; this.armedAt = null; this.confirmedBy = null; return this.yes([]); }
        if (ev.op === "execute") { this.assignment = d; this.stage = "running"; this.plan = null; return this.yes([{ poll: d.id }]); }
        if (ev.op === "assignment") { this.assignment = d; return this.yes([]); }
        return this.yes([]);
      }
      case "error": {
        this.pending = null; this.disarm();                                     // whatever failed, a confirm does not outlive it
        if (ev.op === "execute") { this.stage = this.fr ? "fracture" : "invalidators"; this.plan = null; }   // a token is spent once
        return this.no(ev.message || "it failed");
      }
      case "capture": {
        if (!["invalidators", "converge", "fracture"].includes(st)) return this.no("nothing to capture here");
        if (!ev.sure) return { ok: false, effects: [{ preview: ev.id }], why: "unsure: a preview only" };
        const k = this.captured.indexOf(ev.id);
        if (k >= 0) this.captured.splice(k, 1); else { this.captured.push(ev.id); if (this.captured.length > 2) this.captured.shift(); }
        this.focus = ev.id;
        return this.yes([{ place: true }]);
      }
      case "focus": this.focus = ev.id; return this.yes([]);
      case "converge": {
        if (!["invalidators", "converge", "fracture"].includes(st)) return this.no("bring two together from the field");
        if (this.captured.length !== 2) return this.no("capture two hypotheses first");
        this.pending = "converge";
        return this.yes([{ call: "converge", a: this.captured[0], b: this.captured[1], exclusive: this.exclusive }]);
      }
      case "exclusive": {
        this.exclusive = !this.exclusive;
        if (st === "converge" && this.cv) { this.pending = "converge"; return this.yes([{ call: "converge", a: this.cv.subjects.a.id, b: this.cv.subjects.b.id, exclusive: this.exclusive, refresh: true }]); }
        return this.yes([]);
      }
      case "fracture": {
        if (!["invalidators", "converge", "fracture"].includes(st)) return this.no("pull a hypothesis apart from the field");
        const h = ev.id || this.focus || this.captured[this.captured.length - 1] || this.subject;
        if (!h) return this.no("no hypothesis to pull apart");
        this.pending = "fracture";
        return this.yes([{ call: "fracture", h }]);
      }
      case "gather": {
        if (!["fracture", "planned", "armed"].includes(st)) return this.no("pull a hypothesis apart first: its open questions are what a plan is made of");
        const q = (this.fr && this.fr.questions || []).find(x => x.id === ev.qid);
        if (!q) return this.no("no such open question");
        if (st !== "fracture") { this.plan = null; this.disarm(); this.stage = "fracture"; }   // a changed mind un-confirms
        const k = this.gathered.indexOf(ev.qid);
        if (ev.add === false || (k >= 0 && ev.add !== true)) { if (k >= 0) this.gathered.splice(k, 1); } else if (k < 0) this.gathered.push(ev.qid);
        return this.yes([]);
      }
      case "plan": {
        if (st !== "fracture") return this.no(st === "planned" || st === "armed" ? "already planned" : "pull a hypothesis apart first");
        if (!this.gathered.length) return this.no("gather at least one open question into the plan");
        this.pending = "plan";
        return this.yes([{ call: "plan", about: [this.fracturedId], questions: this.gathered.slice() }]);
      }
      case "confirm": {
        if (st === "armed") return this.no("already confirmed: now the Authorise button");
        if (st !== "planned" || !this.plan) return this.no("nothing to confirm");
        if (now - this.planAt < this.g.readDelay) return this.no("the plan has only just appeared: read it first");
        this.stage = "armed"; this.armedAt = now; this.confirmedBy = ev.source || "key";
        return this.yes([]);
      }
      case "authorise": {
        if (st !== "armed" || this.armedAt === null) return this.no("confirm the plan first (Enter, or the execute gesture)");
        if (ev.trusted === false) return this.no("the press must be a person's: a click, or Space or Enter on the button");
        const dt = now - this.armedAt;
        if (dt < this.g.armDelay) return this.no("too soon after the confirm: a second, separate press");
        if (dt > this.g.armWindow) { this.disarm(); return this.no("the confirm has lapsed: confirm again"); }
        if (!this.plan || !this.plan.confirm || ev.token !== this.plan.confirm.token) return this.no("not this plan's token");
        const exp = Date.parse(this.plan.confirm.expires_at);
        if (Number.isFinite(exp) && ev.wall != null && ev.wall > exp) { this.plan = null; this.disarm(); this.stage = "fracture"; return this.no("the plan has expired: plan again"); }
        this.authorisedAt = now; this.pending = "execute";
        return this.yes([{ call: "execute", token: ev.token }]);
      }
      case "stop": this.disarm(); return this.yes([{ call: "halt" }]);
      case "resume": return this.yes([{ call: "resume" }]);
      case "reset": { const was = st; this.reset(); return this.yes(was === "idle" ? [] : [{ putBack: true }]); }
      default: return this.no("unknown event");
    }
  }
}

// ---------------------------------------------------------------- the gesture router
// The engine's output for a frame (engine.js: hands, intent, gestures, the controller's events) -> what the page does.
// - A capture is aimed where the hand pointed BEFORE it began to pinch (the target locked while the pinch was still
//   open): closing a pinch moves the aim point (about 36 px at a 1440 px screen, in the synthetic hand), enough to
//   slide the lock onto a neighbour just as the capture commits.
// - A capture, or a two-hand close or open, that the controller commits while the intent filter is unsure is only a
//   preview, kept reversible until the intent firms up (the gesture still held) or the gesture ends.
// - The execute intent (which intent.js commits only on a confirm) is the reset if both palms were held for resetHold
//   seconds, else the plan's confirm.
export class GestureRouter {
  constructor({ resetHold = 1.5, sure = 0.5, dominant = "Right", aimMemory = 0.8 } = {}) { this.c = { resetHold, sure, dominant, aimMemory }; this.reset(); }
  reset() { this.resetSince = null; this.pending = null; this.held = null; this.move = null; this.aim = null; }
  resetHeld(t) { return this.resetSince === null ? 0 : t - this.resetSince; }
  step(out) {
    const res = [], t = out.t, c = out.controller, it = out.intent, P = it.posterior || {}, act = c.active || {};
    if (out.gestures.active.reset) this.resetSince ??= t; else this.resetSince = null;
    const dom = out.hands && out.hands[this.c.dominant], open = dom && dom.present && dom.pinch < 0.3;
    if (open && c.lock != null) this.aim = { id: c.lock, t }; else if (open) this.aim = null;
    const aimed = fallback => (this.aim && t - this.aim.t <= this.c.aimMemory ? this.aim.id : fallback);
    const sure = ["select", "manipulate"].includes(it.committed) || (P.select || 0) + (P.manipulate || 0) >= this.c.sure;
    const sureMove = sure || it.committed === "navigate" || (P.navigate || 0) + (P.manipulate || 0) >= this.c.sure;
    for (const e of c.events) {
      if (e.action === "capture") {
        if (e.type === "preview") { const id = aimed(c.lock); if (id != null) res.push({ type: "preview", id }); }
        else if (e.type === "retract") { if (!this.held) { this.pending = null; res.push({ type: "unpreview" }); } }
        else if (e.type === "activate" || e.type === "promote") {
          const id = aimed(e.target ?? c.lock);
          if (id == null) continue;
          if (sure) { this.held = { id }; this.pending = null; res.push({ type: "hold", id }); }
          else { this.pending = { id }; res.push({ type: "preview", id }); }
        } else if (e.type === "deactivate") {
          if (this.held) res.push({ type: "release", id: this.held.id }); else if (this.pending) res.push({ type: "unpreview" });
          this.held = null; this.pending = null;
        }
      } else if (e.action === "compress" || e.action === "spread") {
        const what = e.action === "compress" ? "converge" : "fracture";
        if (e.type === "activate" || e.type === "promote") { if (sureMove) { res.push({ type: what }); this.move = null; } else { this.move = { what, gesture: e.action }; res.push({ type: "preview-" + what }); } }
        else if (e.type === "preview") res.push({ type: "preview-" + what });
        else if (e.type === "retract" || e.type === "deactivate") { if (this.move && this.move.gesture === e.action) { this.move = null; res.push({ type: "unpreview" }); } else if (e.type === "retract") res.push({ type: "unpreview" }); }
      }
    }
    if (this.pending && act.capture && sure) { this.held = { id: this.pending.id }; res.push({ type: "hold", id: this.pending.id }); this.pending = null; }
    if (this.move && act[this.move.gesture] && sureMove) { res.push({ type: this.move.what }); this.move = null; }
    const exec = (it.events || []).some(e => e.type === "commit" && e.to === "execute") || c.events.some(e => e.type === "execute");
    if (exec) res.push(this.resetHeld(t) >= this.c.resetHold - 1e-9 ? { type: "reset" } : { type: "confirm", source: "gesture" });
    return res;
  }
}

// ================================================================ the page (only ever loaded behind the flag)
const SVGNS = "http://www.w3.org/2000/svg";
const CSS = `
#ns-svg { position: fixed; inset: 0; width: 100vw; height: 100vh; pointer-events: none; overflow: visible; }
#ns-dots { position: fixed; inset: 0; pointer-events: none; }
#ns-dots button { position: absolute; width: 18px; height: 18px; margin: -9px 0 0 -9px; padding: 0; border-radius: 3px; transform: rotate(45deg);
  pointer-events: auto; background: rgba(9, 7, 7, .75); border: 1.5px solid var(--cyan); cursor: grab; touch-action: none; }
#ns-dots button.in { background: var(--cyan); }
#ns-dots button.focus { box-shadow: 0 0 0 3px var(--bg), 0 0 0 5px var(--copper); }
#ns-dots button.drag { cursor: grabbing; }
#ns-panel { position: fixed; right: var(--edge); top: 244px; bottom: 96px; width: 340px; overflow: auto; padding: 16px 18px 18px; display: none; z-index: 3; }
#ns-panel.show { display: block; }
@media (max-width: 800px) { #ns-panel { left: 12px; right: 12px; top: auto; bottom: 12px; width: auto; max-height: 42vh; } }
#ns-panel h2 { font-size: 16px; margin: 4px 0 6px; font-weight: 400; }
#ns-panel .caps { display: block; margin: 14px 0 6px; }
#ns-panel .row { display: flex; gap: 8px; align-items: baseline; margin: 4px 0; color: var(--ink2); font-size: var(--t-small); }
#ns-panel .row b { color: var(--ink); font-weight: 500; }
#ns-panel .num { font-family: var(--mono); font-variant-numeric: tabular-nums; color: var(--ink); }
#ns-panel .note { color: var(--ink3); font-size: var(--t-small); margin: 6px 0; }
#ns-panel .acts { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px; }
#ns-panel .acts button { padding: 4px 11px; font-size: var(--t-small); }
#ns-panel .bar { position: relative; height: 14px; border: 1px solid var(--line2); border-radius: 3px; margin: 8px 0 18px; }
#ns-panel .bar i { position: absolute; top: 0; bottom: 0; }
#ns-panel .bar .mk { position: absolute; top: -4px; bottom: -4px; width: 2px; background: var(--ink); }
#ns-panel .bar .mk span { position: absolute; top: 18px; left: -10px; font: 500 10px var(--mono); color: var(--ink3); white-space: nowrap; }
#ns-panel .verdict { padding: 8px 10px; border-left: 2px solid var(--copper); background: rgba(214, 147, 95, .07); margin: 8px 0; font-size: var(--t-small); }
#ns-panel .verdict.bad { border-left-color: var(--rec); background: rgba(236, 138, 116, .08); }
#ns-panel .q { padding: 6px 8px; margin: 4px -8px; border-radius: 8px; cursor: pointer; font-size: var(--t-small); color: var(--ink2); }
#ns-panel .q:hover, #ns-panel .q.focus { background: rgba(239, 232, 219, .07); color: var(--ink); }
#ns-panel .q.in { box-shadow: inset 2px 0 0 var(--cyan); }
#ns-panel .q small, #ns-panel .ws small { display: block; color: var(--ink3); }
#ns-panel .well { position: sticky; top: -16px; z-index: 1; background: rgba(15, 13, 12, .96); border: 1px dashed var(--line2); border-radius: 10px; padding: 8px 10px; margin-top: 8px; min-height: 34px; color: var(--ink3); font-size: var(--t-small); }
#ns-panel .well.over { border-color: var(--cyan); background: rgba(134, 201, 207, .08); }
#ns-panel .ws { padding: 6px 0; border-top: 1px solid var(--line); font-size: var(--t-small); color: var(--ink2); }
#ns-panel .ws .st { font: 500 var(--t-label) var(--mono); text-transform: uppercase; letter-spacing: .08em; }
#ns-panel .chips { display: flex; flex-wrap: wrap; gap: 3px; margin-top: 3px; }
#ns-panel .chips span { font: 500 10px var(--mono); padding: 1px 5px; border: 1px solid var(--line); border-radius: 999px; color: var(--ink3); }
#ns-panel .chips span.m { border-color: var(--copper); color: var(--copper); }
#ns-panel button.authorise { width: 100%; margin-top: 10px; padding: 8px 12px; }
#ns-panel button.authorise:disabled { opacity: .45; cursor: not-allowed; }
#ns-panel .stop { border-color: var(--rec); color: var(--rec); }
#ns-panel .keys { color: var(--ink3); font-size: var(--t-label); margin-top: 12px; line-height: 1.8; }
#ns-hand { position: fixed; left: 50%; bottom: 112px; transform: translateX(-50%); padding: 5px 12px; border-radius: 999px; background: rgba(9,7,7,.7);
  border: 1px solid var(--line); color: var(--ink2); font-size: var(--t-small); display: none; pointer-events: none; }
#ns-hand.show { display: block; }
`;
const enc = encodeURIComponent;
const pts = v => (v == null ? "no number" : `${(100 * v).toFixed(1)} pts`);
const pct = v => (v == null ? "unrated" : `${(100 * v).toFixed(1)}%`);
const escH = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const cut = (s, n) => ((s = String(s || "")).length > n ? s.slice(0, n - 1) + "…" : s);
const KIND_TAG = { contradiction: "contradicts it", counterexample: "counterexample", "foundation contradiction": "against a foundation",
                   "weak link": "weak link", sensitivity: "most sensitive" };

// host (mayank-app.js): api, model (S.model), entity(id) -> {i, e} | null, selectedBelief(), place(items) -> plane,
// planeToScreen(x, y), screenOf(id), screenToWorld(i, px, py), pullTo(i, pos), light(map id -> 0..1), putBack(),
// gathered(), frame(span), userBusy(), strip(h), toast(msg), labelKit(), engine(), canvas, reduced(), cameraAuto(on)
export function mountNorthStar(host) {
  const M = new NorthStarMachine({ clock: () => performance.now() / 1000 });
  const G = new GestureRouter({ dominant: (host.engine() && host.engine().dominant) || "Right" });
  const V = { k: 1, lay: null, qfocus: -1, tfocus: -1, preview: null, previewMove: null, held: null, cursor: null, lock: null, pollTimer: 0, armTimer: 0,
              halted: null, spin: 0, frameN: 0, labPrev: new Set(), drag: null, camAuto: null, handHint: "", handHintAt: 0, svgKey: "" };
  if (!document.getElementById("ns-style")) { const st = document.createElement("style"); st.id = "ns-style"; st.textContent = CSS; document.head.appendChild(st); }
  const svg = document.createElementNS(SVGNS, "svg"); svg.id = "ns-svg"; svg.setAttribute("aria-hidden", "true"); svg.style.display = "none";
  host.canvas.after(svg);
  const dots = document.createElement("div"); dots.id = "ns-dots";
  (document.getElementById("labels") || svg).after(dots);
  const panel = document.createElement("aside"); panel.id = "ns-panel"; panel.className = "panel"; panel.setAttribute("aria-label", "Third Eye");
  const live = document.createElement("div"); live.className = "sr"; live.setAttribute("aria-live", "polite");
  const hand = document.createElement("div"); hand.id = "ns-hand";
  document.body.append(panel, live, hand);
  const say = text => { live.textContent = text; };
  // every layout is drawn at one size in the world (FIT across its span), so the camera can always frame it whole
  const FIT = 0.8, PL = (x, y) => host.planeToScreen(x * V.k, y * V.k);
  const handHint = (text) => { V.handHint = text; V.handHintAt = performance.now(); };

  // ------------------------------------------------ effects
  // ctx.before runs once the state has changed and before the field moves: the strip and the panel take their places
  // first, so the field is placed and framed in what they leave open
  async function apply(res, ctx = {}) {
    if (res.why && !res.ok) { if (ctx.loud) host.toast(res.why); say(res.why); }
    if (res.ok && ctx.before) { renderPanel(); ctx.before(); }
    for (const e of res.effects || []) {
      if (e.call) await call(e);
      else if (e.place) place();
      else if (e.frame) direct();
      else if (e.preview) setPreview(e.preview);
      else if (e.poll) poll(e.poll);
      else if (e.putBack) teardown();
    }
    renderPanel();
  }
  const send = (ev, ctx) => apply(M.send(ev), ctx);
  async function call(e) {
    renderPanel();
    try {
      if (e.call === "invalidators") return await resolveAndLoad(e);
      if (e.call === "converge") {
        const d = await host.api(`/v1/mayank/thirdeye/converge?a=${enc(e.a)}&b=${enc(e.b)}${e.exclusive ? "&exclusive=true" : ""}`);
        return await apply(M.send({ type: "loaded", op: "converge", data: d, refresh: e.refresh }), { before: stripConverge });
      }
      if (e.call === "fracture") {
        const d = await host.api(`/v1/mayank/thirdeye/fracture?h=${enc(e.h)}`);
        V.tfocus = -1; return await apply(M.send({ type: "loaded", op: "fracture", data: d }), { before: stripFracture });
      }
      if (e.call === "plan") {
        const d = await host.api("/v1/mayank/thirdeye/plan", { method: "POST", body: { about: e.about, questions: e.questions, models: false } });
        await apply(M.send({ type: "loaded", op: "plan", data: d }), { before: stripPlan });
        clearTimeout(V.armTimer); V.armTimer = setTimeout(renderPanel, (M.g.readDelay + 0.05) * 1000);
        return;
      }
      if (e.call === "execute") {
        const d = await host.api("/v1/mayank/thirdeye/execute", { method: "POST", body: { token: e.token } });
        return await apply(M.send({ type: "loaded", op: "execute", data: d }), { before: stripRun });
      }
      if (e.call === "halt") { await host.api("/v1/autonomy/halt", { method: "POST" }); V.halted = true; host.toast("Stop-all is on: no research run, tool or model call starts until you resume."); say("Stop-all is on."); renderPanel(); return; }
      if (e.call === "resume") { await host.api("/v1/autonomy/resume", { method: "POST" }); V.halted = false; say("Stop-all lifted."); renderPanel(); return; }
    } catch (err) {
      await apply(M.send({ type: "error", op: e.call, message: err.message }), { loud: true });
    }
  }
  async function resolveAndLoad(e) {
    const sel = host.selectedBelief(); let how = "";
    let h = e.generic && sel ? sel.id : (e.target || "hypothesis");
    if (e.generic && sel) how = `the selected ${sel.kind}`;
    let d = await host.api(`/v1/mayank/thirdeye/invalidators?h=${enc(h)}`);
    if (!d.subject && d.resolution && d.resolution.nearest) {
      how = `${d.resolution.note || "nothing matched by its words"} The nearest of yours is shown.`;
      d = await host.api(`/v1/mayank/thirdeye/invalidators?h=${enc(d.resolution.nearest)}`);
    } else if (d.resolution && d.resolution.by === "query" && d.subject) how = `matched by the words ${(d.resolution.shared || []).map(w => `“${w}”`).join(", ") || "it shares"}.`;
    const r = M.send({ type: "loaded", op: "invalidators", data: d, how });
    if (!r.ok) { host.strip({ intent: "third eye", text: M.phrase ? M.phrase.text : "", steps: [{ text: r.why }, { text: "Computed from your records; no model was called.", note: true }] }); say(r.why); renderPanel(); return; }
    await apply(r, { before: stripInvalidators });
  }
  function poll(id) {
    clearTimeout(V.pollTimer);
    const tick = async () => {
      if (M.stage !== "running" || !M.assignment || M.assignment.id !== id) return;
      try {
        const a = await host.api(`/v1/mayank/thirdeye/assignments/${enc(id)}`);
        M.send({ type: "loaded", op: "assignment", data: a }); renderPanel(); stripRun();
        const open = a.workstreams.some(w => w.state === "queued" || w.state === "running");
        if (a.live || open) V.pollTimer = setTimeout(tick, 700);
      } catch (err) { say(err.message); V.pollTimer = setTimeout(tick, 2000); }
    };
    V.pollTimer = setTimeout(tick, 250);
  }

  // ------------------------------------------------ the field: layout, placing and framing
  function layout() {
    if (M.stage === "invalidators" || ((M.stage === "running") && !M.fr && M.inv)) return invalidatorsLayout(M.inv);
    if (M.stage === "converge") return convergeLayout(M.cv);
    if (["fracture", "planned", "armed", "running"].includes(M.stage) && M.fr) return fractureLayout(M.fr);
    return null;
  }
  function place() {
    const L = layout(); V.lay = L;
    if (!L) return;
    const items = [], light = new Map(), slot = new Map();
    if (L.kind === "invalidators") M.captured.forEach((id, k) => slot.set(id, RINGS.slot[k]));
    for (const n of L.nodes) {
      const s = slot.get(n.id), x = s ? s[0] : n.x, y = s ? s[1] : n.y;
      items.push({ id: n.id, x, y });
      light.set(n.id, n.role === "subject" || n.role === "a" || n.role === "b" ? 1 : n.role === "path" ? 0.55
        : n.strength != null && L.smax ? 0.55 + 0.45 * n.strength / L.smax : 0.7);
    }
    V.k = FIT / L.span;
    V.plane = host.place(items.map(it => ({ id: it.id, x: it.x * V.k, y: it.y * V.k }))); host.light(light);
    if (V.camAuto === null) V.camAuto = host.cameraAuto(false);
    svg.style.display = ""; dots.style.display = "";
  }
  // The interaction director: the camera moves on a discrete step only, and never while the person is moving it.
  function direct() { if (V.lay && !host.userBusy()) host.frame(FIT); }
  function teardown() {
    clearTimeout(V.pollTimer); clearTimeout(V.armTimer);
    V.lay = null; V.preview = null; V.previewMove = null; V.held = null; V.qfocus = -1; V.tfocus = -1; G.reset();
    host.light(null); if (host.gathered()) host.putBack();
    if (V.camAuto !== null) { host.cameraAuto(V.camAuto); V.camAuto = null; }
    svg.style.display = "none"; svg.innerHTML = ""; V.svgKey = ""; dots.innerHTML = ""; dots.style.display = "none";
    host.strip(null); host.setEngineTargets([]);
    panel.classList.remove("show"); hand.classList.remove("show");
  }
  function setPreview(id) { V.preview = id == null ? null : { id, t: performance.now() }; }

  // ------------------------------------------------ the strip: what is shown, and how it was computed
  const NO_MODEL = "Computed from your records (beliefs, evidence, links) by ALTER's own arithmetic: no model was called, nothing was saved.";
  function stripInvalidators() {
    const d = M.inv, s = d.subject, c = d.counts || {}, items = (d.items || []).filter(it => it.entity);
    const strongest = items.find(it => it.strength != null), parts = Object.entries(c).map(([k, n]) => `${n} ${n === 1 ? k : k.replace(/y$/, "ie") + "s"}`);
    host.strip({ intent: "third eye · what could invalidate it", text: s.label, steps: [
      { text: `${items.length} thing${items.length === 1 ? "" : "s"} could invalidate it (you hold it at ${pct(s.p)}): ${parts.join(", ")}. The nearer the centre, the more points of its probability it would cost${strongest ? ` (nearest: ${pts(strongest.strength)})` : ""}; the dotted ring has no number. Lines follow what it rests on.` },
      { text: `${M.how ? M.how + " " : ""}${NO_MODEL}`, note: true }] });
    say(`${items.length} things could invalidate ${s.label}.`);
  }
  function stripConverge() {
    const d = M.cv, m = d.math, A = d.subjects.a, B = d.subjects.b, U = d.uncertainty || {};
    host.strip({ intent: "third eye · brought together", text: `${cut(A.label, 54)}  ·  ${cut(B.label, 54)}`, steps: [
      { text: `${d.agreements.length} agreement${d.agreements.length === 1 ? "" : "s"} between them, ${d.contradictions.length} contradiction${d.contradictions.length === 1 ? "" : "s"} outside, ${d.missing_evidence.length} missing evidence below, ${(U.near_even || []).length + (U.open_debates || []).length} near 50% or still argued above. P(a) + P(b) = ${pct(m.sum)}${m.sum > 1 ? ", more than 1" : ""}; they overlap by at least ${pct(m.overlap_at_least)}.${m.incoherent ? " As exclusive, they cannot both hold." : ""}` },
      { text: NO_MODEL, note: true }] });
    say(`Brought together. P of a plus P of b is ${pct(m.sum)}.`);
  }
  function stripFracture() {
    const d = M.fr, s = d.subject, n = (d.questions || []).length;
    host.strip({ intent: "third eye · pulled apart", text: s.label, steps: [
      { text: `${d.components.length} independent part${d.components.length === 1 ? "" : "s"} (${d.structure.shape}), each moved apart in its own direction; ${n} open question${n === 1 ? "" : "s"} came out as diamonds, each with its research task. Gather some into a plan: pinch or drag a diamond, or Tab to one and press G.` },
      { text: NO_MODEL, note: true }] });
    say(`Pulled apart into ${d.components.length} parts and ${n} open questions.`);
  }
  function stripPlan() {
    const p = M.plan; if (!p) return;
    host.strip({ intent: "third eye · a plan", text: `${p.workstreams.length} research run${p.workstreams.length === 1 ? "" : "s"}, nothing running`, steps: [
      { text: `One workstream per question, in dependency order, with the agents ALTER's kernel would assign and its own estimate (${p.models.allowed ? "a ceiling" : "no model allowed: $0"}).` },
      { text: "Nothing runs until you confirm (Enter, or the execute gesture) and then press “Authorise”, which sends this plan's one-time token.", note: true }] });
    say(`A plan of ${p.workstreams.length} research runs. Nothing runs yet.`);
  }
  function stripRun() {
    const a = M.assignment; if (!a) return;
    const c = Object.entries(a.counts || {}).map(([k, n]) => `${n} ${lookOf(k).word}`).join(", ");
    host.strip({ intent: "third eye · research running", text: `${a.workstreams.length} research run${a.workstreams.length === 1 ? "" : "s"}${a.live ? "" : ", finished"}`, steps: [
      { text: `From the kernel's own run records: ${c}. Each run's shape and colour is its state and nothing else: dashed ring queued, turning arc running, diamond needs approval, disc done, cross failed.` },
      { text: `${a.models ? "A model may be called through ALTER's routing." : "No model may be called: the agents work locally."} Stop-all stops what has not started.`, note: true }] });
  }

  // ------------------------------------------------ input: the phrase, keys, clicks, the engine
  function phrase(text, how = "typed") {
    if (!parsePhrase(text)) return false;
    send({ type: "phrase", text, how }, { loud: true });
    return true;
  }
  const capturables = () => {
    if (!V.lay) return [];
    if (V.lay.kind === "fracture" && ["fracture", "planned", "armed"].includes(M.stage)) return V.lay.qnodes.map(q => q.id);
    return V.lay.nodes.filter(n => { const E = host.entity(n.id); return E && BELIEF.has(E.e.kind); }).map(n => n.id);
  };
  const isQuestion = id => typeof id === "string" && id.startsWith("q_");
  function captureOrGather(id, how) {
    if (isQuestion(id)) return send({ type: "gather", qid: id }, { loud: how !== "gesture" });
    return send({ type: "capture", id, sure: true }, { loud: how !== "gesture" });
  }
  function focusable() { const a = document.activeElement; return !a || a === document.body || a === host.canvas; }
  function key(e) {
    if (!M.active) return false;
    const k = e.key, free = focusable();
    if (k === "Escape") { send({ type: "reset" }); return false; }   // the page's own Escape goes on (it closes the rest)
    if (k === "Tab") {
      if (!free) return false;
      if (M.stage === "armed") { const b = panel.querySelector("button.authorise"); if (b) { e.preventDefault(); b.focus(); return true; } }
      const list = capturables(); if (!list.length) return false;
      e.preventDefault();
      V.tfocus = (V.tfocus + (e.shiftKey ? -1 : 1) + list.length) % list.length;
      const id = list[V.tfocus]; send({ type: "focus", id });
      const E = host.entity(id); say(isQuestion(id) ? questionWords(id) : E ? `${E.e.kind}: ${E.e.label}` : id);
      return true;
    }
    if (k === " " || k === "Spacebar") {
      if (!free) return false;
      const list = capturables(), id = list[V.tfocus] ?? M.focus;
      if (id == null || !list.includes(id)) return false;
      e.preventDefault(); captureOrGather(id, "key"); return true;
    }
    if (k === "Enter") {
      if (!free) return false;
      e.preventDefault();
      const out = host.engineLast && host.engineLast();
      if (out && out.gestures && out.gestures.active.reset && host.engine()) { host.engine().confirm(); return true; }   // the palms are up: the engine decides
      if (M.stage === "planned" || M.stage === "armed") { send({ type: "confirm", source: "enter" }, { loud: true }); if (M.stage === "armed") { clearTimeout(V.armTimer); V.armTimer = setTimeout(renderPanel, (M.g.armDelay + 0.05) * 1000); } return true; }
      return true;
    }
    const lower = k.length === 1 ? k.toLowerCase() : "";
    if (lower === "q") { send({ type: "converge" }, { loud: true }); return true; }
    if (lower === "e") { send({ type: "fracture", id: M.focus }, { loud: true }); return true; }
    if (lower === "x" && M.stage === "converge") { send({ type: "exclusive" }); return true; }
    if (lower === "g" && ["fracture", "planned", "armed"].includes(M.stage)) {
      const id = capturables()[V.tfocus] ?? null; if (isQuestion(id)) send({ type: "gather", qid: id }, { loud: true }); else host.toast("Tab to an open question first, then G.");
      return true;
    }
    if (lower === "p" && M.stage === "fracture") { send({ type: "plan" }, { loud: true }); return true; }
    if (lower === "s" && ["planned", "armed", "running"].includes(M.stage)) { send({ type: "stop" }); return true; }
    return ["q", "e", "x", "g", "p"].includes(lower);    // the stage's own keys are not the page's while Third Eye leads
  }
  function click(i) {
    if (!M.active || i == null || i < 0 || !V.lay) return false;
    const E = host.entityAt(i); if (!E) return false;
    if (!capturables().includes(E.e.id)) return false;
    captureOrGather(E.e.id, "click"); return true;
  }
  function onEngine(out) {
    if (!M.active || !out || !out.controller) return;
    V.cursor = out.controller.cursor; V.lock = out.controller.lock; V.tracking = out.controller.tracking;
    for (const a of G.step(out)) {
      if (a.type === "preview") { setPreview(a.id); handHint("capture? pinch firmer, or press Space"); }
      else if (a.type === "unpreview") { V.preview = null; V.previewMove = null; }
      else if (a.type === "hold") {
        V.preview = null;
        if (isQuestion(a.id)) { send({ type: "gather", qid: a.id }); handHint("gathered into the plan"); continue; }
        const E = host.entity(a.id); if (!E) continue;
        const p = host.screenOf(a.id), o = host.engineObject && host.engineObject(), x = p ? [p[0], p[1]] : [...(V.cursor || [0, 0])];
        V.held = { id: a.id, i: E.i, x, v: [0, 0], off: o ? [x[0] - o[0], x[1] - o[1]] : [0, 0] };
        send({ type: "capture", id: a.id, sure: true }); handHint(M.captured.includes(a.id) ? "captured: let go to set it down" : "released");
      } else if (a.type === "release") { V.held = null; place(); }
      else if (a.type === "converge") { if (M.captured.length === 2) { send({ type: "converge" }); handHint("brought together"); } else handHint("capture two hypotheses first, then close both hands"); }
      else if (a.type === "fracture") { send({ type: "fracture", id: M.focus }); handHint("pulled apart"); }
      else if (a.type === "preview-converge") { V.previewMove = "converge"; handHint("bring together? keep closing both hands, or press Q"); }
      else if (a.type === "preview-fracture") { V.previewMove = "fracture"; handHint("pull apart? keep opening, or press E"); }
      else if (a.type === "confirm") { send({ type: "confirm", source: "gesture" }); if (M.stage === "armed") { handHint("confirmed: now press Authorise"); clearTimeout(V.armTimer); V.armTimer = setTimeout(renderPanel, (M.g.armDelay + 0.05) * 1000); } }
      else if (a.type === "reset") { send({ type: "reset" }); host.toast("The field is back in its form."); }
    }
  }

  // ------------------------------------------------ every frame: the held record's spring, the overlay, the targets
  function frame(now, dt) {
    if (!M.active) return;
    if (V.lay && FIELD_STAGES.has(M.stage) && !host.gathered() && !M.pending) { send({ type: "reset" }); return; }   // put back from elsewhere
    if (V.held) {
      const o = host.engineObject && host.engineObject(), goal = o ? [o[0] + V.held.off[0], o[1] + V.held.off[1]] : null;
      if (goal) {
        if (host.reduced()) V.held.x = [...goal];
        else for (let k = 0; k < 2; k++) [V.held.x[k], V.held.v[k]] = springStep(V.held.x[k], V.held.v[k], goal[k], 18, Math.min(0.05, dt));
        host.pullTo(V.held.i, host.screenToWorld(V.held.i, V.held.x[0], V.held.x[1]));
      }
    }
    if (!host.reduced()) V.spin = (V.spin + dt * 2.4) % TAU;
    const targets = [];
    const main = V.lay ? new Set([V.lay.centre, V.lay.subject, V.lay.a, V.lay.b].filter(Boolean)) : new Set();
    if (V.lay) for (const id of capturables()) { const p = isQuestion(id) ? qScreen(id) : host.screenOf(id); if (p && p[2] > 0) targets.push({ id, x: p[0], y: p[1], r: main.has(id) ? 28 : 20 }); }
    host.setEngineTargets(targets);
    if (++V.frameN % 2 === 0) drawOverlay();
    const show = V.handHint && now - V.handHintAt < 2600;
    hand.classList.toggle("show", !!show); if (show) hand.textContent = V.handHint;
  }
  const qnode = id => V.lay && V.lay.qnodes && V.lay.qnodes.find(q => q.id === id);
  function qScreen(id) { const q = qnode(id); return q ? PL(q.x, q.y) : null; }
  function drawOverlay() {
    const L = V.lay; if (!L) { svg.innerHTML = ""; return; }
    const out = [], P = (x, y) => PL(x, y), S = id => host.screenOf(id);
    const poly = (ps, attrs) => ps.every(Boolean) && ps.length > 1 ? out.push(`<polyline points="${ps.map(p => `${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(" ")}" fill="none" ${attrs}/>`) : 0;
    if (L.kind === "invalidators") {
      for (const ring of L.rings) {
        const ps = []; for (let k = 0; k <= 72; k++) ps.push(P(ring.r * Math.cos(k * TAU / 72), ring.r * Math.sin(k * TAU / 72)));
        poly(ps, `stroke="rgba(239,232,219,${ring.value == null ? 0.22 : 0.2})" stroke-width="1" ${ring.value == null ? 'stroke-dasharray="2 5"' : ""}`);
      }
      for (const s of L.sectors) {      // a group's arc, just outside the rings
        const ps = []; for (let k = 0; k <= 24; k++) { const a = s.a0 - (s.a0 - s.a1) * (0.08 + 0.84 * k / 24); ps.push(P((RINGS.none + 0.05) * Math.cos(a), (RINGS.none + 0.05) * Math.sin(a))); }
        poly(ps, 'stroke="rgba(214,147,95,.55)" stroke-width="2"');
      }
      const ring = id => { if (!M.captured.includes(id)) return S(id); const n = L.nodes.find(x => x.id === id); return n ? P(n.x, n.y) : S(id); };
      for (const p of L.paths) {
        const amber = p.kind === "foundation contradiction" || p.kind === "contradiction" || p.kind === "counterexample";
        poly(p.ids.map(ring), `stroke="${amber ? "rgba(219,168,87,.8)" : "rgba(134,201,207,.55)"}" stroke-width="${amber ? 1.6 : 1.1}" ${p.kind === "sensitivity" ? 'stroke-dasharray="5 4"' : ""}`);
      }
      M.captured.forEach((id, k) => { const a = S(id); if (a) out.push(`<circle cx="${a[0]}" cy="${a[1]}" r="15" fill="none" stroke="#d6935f" stroke-width="2"/><text x="${a[0] - 4}" y="${a[1] - 20}" fill="#d6935f" font-size="12" font-weight="600">${"AB"[k]}</text>`);
        const n = L.nodes.find(x => x.id === id), g = n && P(n.x, n.y); if (g) out.push(`<circle cx="${g[0]}" cy="${g[1]}" r="6" fill="none" stroke="rgba(214,147,95,.6)" stroke-dasharray="2 3"/>`); });
    } else if (L.kind === "converge") {
      const a = S(L.a), b = S(L.b);
      for (const l of L.links) { const f = S(l.from), t = S(l.to); if (!f || !t) continue;
        const st = l.kind === "against" ? 'stroke="rgba(219,168,87,.85)" stroke-width="1.6"' : l.kind === "missing" ? 'stroke="rgba(239,232,219,.3)" stroke-dasharray="3 4"' : 'stroke="rgba(134,201,207,.5)" stroke-width="1.2"';
        out.push(`<line x1="${f[0]}" y1="${f[1]}" x2="${t[0]}" y2="${t[1]}" ${st}/>`); }
      for (const [p, k] of [[a, "A"], [b, "B"]]) if (p) out.push(`<circle cx="${p[0]}" cy="${p[1]}" r="17" fill="none" stroke="#d6935f" stroke-width="2"/><text x="${p[0] - 4}" y="${p[1] - 23}" fill="#d6935f" font-size="12" font-weight="600">${k}</text>`);
    } else if (L.kind === "fracture") {
      const s = S(L.subject);
      for (const n of L.nodes) if (n.role === "member" && n.depth === 1 && s) { const p = S(n.id); if (p) out.push(`<line x1="${s[0]}" y1="${s[1]}" x2="${p[0]}" y2="${p[1]}" stroke="rgba(239,232,219,.22)" stroke-dasharray="4 5"/>`); }
      for (const part of L.parts) {      // each part's sector
        const r = Math.hypot(part.x, part.y) - 0.06, ps = [];
        for (let k = 0; k <= 20; k++) { const a = part.mid - 0.6 + 1.2 * k / 20; ps.push(P(r * Math.cos(a), r * Math.sin(a))); }
        poly(ps, `stroke="${part.inArithmetic ? "rgba(214,147,95,.5)" : "rgba(239,232,219,.2)"}" stroke-width="2" ${part.inArithmetic ? "" : 'stroke-dasharray="3 4"'}`);
      }
      for (const q of L.qnodes) { const a = S(q.about) || s, p = P(q.x, q.y); if (a && p) out.push(`<line x1="${a[0]}" y1="${a[1]}" x2="${p[0]}" y2="${p[1]}" stroke="rgba(134,201,207,.35)" stroke-width="1"/>`); }
      if (M.assignment) drawAgents(out);
      else if (M.plan) for (const w of M.plan.workstreams) for (const dep of w.depends_on) {   // a plan's dependencies
        const from = M.plan.workstreams.find(x => x.id === dep), p = qScreen(w.question.id), q = from && qScreen(from.question.id);
        if (p && q) out.push(`<line x1="${q[0]}" y1="${q[1]}" x2="${p[0]}" y2="${p[1]}" stroke="rgba(214,147,95,.6)" stroke-width="1.2" stroke-dasharray="6 3" marker-end="url(#ns-arrow)"/>`);
      }
    }
    if (V.preview) { const p = isQuestion(V.preview.id) ? qScreen(V.preview.id) : S(V.preview.id); if (p) out.push(`<circle cx="${p[0]}" cy="${p[1]}" r="20" fill="rgba(214,147,95,.10)" stroke="#d6935f" stroke-width="1.5" stroke-dasharray="4 3"/>`); }
    if (V.previewMove === "converge" && M.captured.length === 2) { const a = S(M.captured[0]), b = S(M.captured[1]); if (a && b) out.push(`<line x1="${a[0]}" y1="${a[1]}" x2="${b[0]}" y2="${b[1]}" stroke="#d6935f" stroke-width="1.5" stroke-dasharray="6 5"/>`); }
    const list = capturables(), fid = list[V.tfocus];
    if (fid != null && !isQuestion(fid)) { const p = S(fid); if (p) out.push(`<rect x="${p[0] - 13}" y="${p[1] - 13}" width="26" height="26" rx="6" fill="none" stroke="#d6935f" stroke-width="2"/>`); }
    if (V.cursor && V.tracking) {
      out.push(`<circle cx="${V.cursor[0]}" cy="${V.cursor[1]}" r="9" fill="none" stroke="rgba(239,232,219,.85)" stroke-width="1.5"/>`);
      if (V.lock != null) { const p = isQuestion(V.lock) ? qScreen(V.lock) : S(V.lock); if (p) out.push(`<circle cx="${p[0]}" cy="${p[1]}" r="13" fill="none" stroke="rgba(239,232,219,.7)" stroke-width="1"/>`); }
    }
    const html = `<defs><marker id="ns-arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L8,4 L0,8 z" fill="rgba(214,147,95,.8)"/></marker></defs>` + out.join("");
    if (html !== V.svgKey) { svg.innerHTML = html; V.svgKey = html; }
    drawDots();
  }
  // each research run's real state, as geometry and colour chosen by the state alone; its agents as dots around it
  function drawAgents(out) {
    const a = M.assignment, ws = a.workstreams || [];
    ws.forEach((w, k) => {
      let p = qScreen(w.question && w.question.id);
      if (!p) { const s = host.screenOf(M.fracturedId); p = s ? [s[0] - 80 + 40 * k, s[1] + 90] : null; }
      if (!p) return;
      const look = lookOf(w.state), x = p[0], y = p[1] + 30, c = look.colour;
      if (look.shape === "ring") out.push(`<circle cx="${x}" cy="${y}" r="11" fill="none" stroke="${c}" stroke-width="2" stroke-dasharray="3 3"/>`);
      else if (look.shape === "arc") { const a0 = V.spin, a1 = a0 + 4.2, r = 11;
        out.push(`<circle cx="${x}" cy="${y}" r="${r}" fill="none" stroke="${c}" stroke-opacity=".25" stroke-width="2"/><path d="M${x + r * Math.cos(a0)},${y + r * Math.sin(a0)} A${r},${r} 0 1 1 ${x + r * Math.cos(a1)},${y + r * Math.sin(a1)}" fill="none" stroke="${c}" stroke-width="2.5"/>`); }
      else if (look.shape === "diamond") out.push(`<path d="M${x},${y - 13} L${x + 13},${y} L${x},${y + 13} L${x - 13},${y} z" fill="${c}" fill-opacity=".25" stroke="${c}" stroke-width="2"/>`);
      else if (look.shape === "disc") out.push(`<circle cx="${x}" cy="${y}" r="10" fill="${c}"/>${w.trusted ? `<circle cx="${x}" cy="${y}" r="14" fill="none" stroke="${c}" stroke-width="1"/>` : ""}`);
      else if (look.shape === "cross") out.push(`<path d="M${x - 9},${y - 9} L${x + 9},${y + 9} M${x + 9},${y - 9} L${x - 9},${y + 9}" stroke="${c}" stroke-width="3" stroke-linecap="round"/>`);
      else out.push(`<rect x="${x - 8}" y="${y - 8}" width="16" height="16" fill="none" stroke="${c}" stroke-width="2"/>`);
      const ag = w.agents || [];
      ag.forEach((g, j) => { const t = -Math.PI / 2 + j * TAU / Math.max(ag.length, 1); out.push(`<circle cx="${(x + 21 * Math.cos(t)).toFixed(1)}" cy="${(y + 21 * Math.sin(t)).toFixed(1)}" r="2.6" fill="${AGENT_LOOK[g.state] || AGENT_LOOK.skipped}"/>`); });
    });
  }
  function drawDots() {
    const L = V.lay, want = L && L.kind === "fracture" ? L.qnodes : [], have = new Map([...dots.children].map(b => [b.dataset.q, b]));
    for (const [id, b] of have) if (!want.some(q => q.id === id)) b.remove();
    const list = capturables();
    for (const q of want) {
      let b = have.get(q.id);
      if (!b) {
        b = document.createElement("button"); b.dataset.q = q.id; b.tabIndex = -1;
        b.addEventListener("pointerdown", ev => startDrag(ev, q.id));
        dots.appendChild(b);
      }
      const p = V.drag && V.drag.id === q.id ? V.drag.at : qScreen(q.id);
      if (!p) { b.style.display = "none"; continue; }
      b.style.display = ""; b.style.left = `${p[0].toFixed(1)}px`; b.style.top = `${p[1].toFixed(1)}px`;
      b.classList.toggle("in", M.gathered.includes(q.id)); b.classList.toggle("focus", list[V.tfocus] === q.id); b.classList.toggle("drag", !!(V.drag && V.drag.id === q.id));
      b.setAttribute("aria-label", `${M.gathered.includes(q.id) ? "in the plan: " : ""}${questionWords(q.id)}`);
    }
  }
  // a question's diamond, dragged: dropped on the plan's well (or anywhere in the panel) it joins the plan; a click toggles it
  function startDrag(ev, id) {
    ev.preventDefault(); ev.stopPropagation();
    const b = ev.currentTarget; b.setPointerCapture(ev.pointerId);
    V.drag = { id, at: [ev.clientX, ev.clientY], x0: ev.clientX, y0: ev.clientY, moved: false };
    const move = e => { V.drag.at = [e.clientX, e.clientY]; if (Math.hypot(e.clientX - V.drag.x0, e.clientY - V.drag.y0) > 6) V.drag.moved = true;
      const w = panel.querySelector(".well"); if (w) w.classList.toggle("over", overPanel(e)); drawDots(); };
    const up = e => {
      b.removeEventListener("pointermove", move); b.removeEventListener("pointerup", up); b.removeEventListener("pointercancel", up);
      const d = V.drag; V.drag = null;
      if (!d.moved) send({ type: "gather", qid: id }, { loud: true });
      else if (overPanel(e)) send({ type: "gather", qid: id, add: true }, { loud: true });
      drawDots();
    };
    b.addEventListener("pointermove", move); b.addEventListener("pointerup", up); b.addEventListener("pointercancel", up);
  }
  const overPanel = e => { const r = panel.getBoundingClientRect(); return panel.classList.contains("show") && e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom; };
  const question = id => (M.fr && M.fr.questions || []).find(q => q.id === id);
  const questionWords = id => { const q = question(id); return q ? `open question, ${q.kind}: ${q.text}` : id; };

  // ------------------------------------------------ the labels (the page's renderLabels hands them over while active)
  function labels(kit) {
    if (!M.active || !V.lay) return false;
    const L = V.lay, items = [], meta = new Map(), T = kit.T, W = innerWidth, H = innerHeight;
    const rec = (key, p, tag, name, prio, must = false) => {
      if (!p || p[2] <= 0) return;
      const w = Math.max(kit.textW(name, T.name), kit.textW(T.tagCaps ? tag.toUpperCase() : tag, T.tag, T.tagEm)) * 1.06 + 18;
      items.push({ key, x: p[0], y: p[1], w, h: T.h + 2, prio, must, kind: "rec" });
      meta.set(key, `<div class="lab at" style="left:%Xpx;top:%Ypx"><small>${escH(tag)}</small>${escH(name)}</div>`);
    };
    const zone = (key, p, text, sub, prio) => {
      if (!p || p[2] <= 0) return;
      const Z = T.tight, w = Math.max(kit.textW(text.toUpperCase(), Z.px, Z.em), sub ? kit.textW(sub, Z.sub, Z.subEm) : 0) * 1.06 + 16;
      items.push({ key, x: p[0], y: p[1], w, h: (sub ? Z.hSub : Z.h) + 2, prio, kind: "zone" });
      meta.set(key, `<div class="zone at tight keep" style="left:%Xpx;top:%Ypx">${escH(text)}${sub ? `<small>${escH(sub)}</small>` : ""}</div>`);
    };
    const nameOf = id => { const E = host.entity(id); return E ? E.e.label : id; };
    const pOf = id => { const E = host.entity(id), b = E && E.e.meta && E.e.meta.belief; return b && b.effective != null ? b.effective : null; };
    if (L.kind === "invalidators") {
      for (const n of L.nodes) {
        const tag = n.role === "subject" ? `your hypothesis · ${pct(n.p)}` : n.role === "path" ? "on the path" : `${KIND_TAG[n.kind] || n.kind} · ${n.strength == null ? "no number" : "−" + pts(n.strength)}`;
        rec("n" + n.id, host.screenOf(n.id), tag, cut(nameOf(n.id), n.role === "subject" ? 44 : 36), n.role === "subject" ? 30 : 10 + (n.strength || 0) * 20, n.role === "subject" || M.captured.includes(n.id));
      }
      for (const s of L.sectors) zone("s" + s.name, PL(s.x, s.y), s.label, `${s.n}`, 8);
      L.rings.forEach((g, k) => zone("r" + k, PL(0, g.r), g.value == null ? "no number" : `−${(100 * g.value).toFixed(g.value < 0.01 ? 1 : 0)} pts`, "", 6));   // the scale, up the gap at the top
    } else if (L.kind === "converge") {
      for (const n of L.nodes) {
        const p = n.p ?? pOf(n.id);
        const tag = n.role === "a" ? `A · ${pct(p)}` : n.role === "b" ? `B · ${pct(p)}` : n.role === "agree" ? `${n.label} · ${pct(p)}${n.missing ? " · no evidence" : ""}` : n.role === "against" ? n.label
          : n.role === "missing" ? `no evidence counted · ${n.unrated ? "unrated" : pct(n.p)}` : `${n.debate ? "debate" : "near even"} · ${pct(n.p)}`;
        rec("n" + n.id, host.screenOf(n.id), tag, cut(nameOf(n.id), n.role === "a" || n.role === "b" ? 54 : 36), n.role === "a" || n.role === "b" ? 30 : 12, n.role === "a" || n.role === "b");
      }
      for (const g of L.groups) zone("g" + g.name, PL(g.x, g.y), g.label, g.sub || `${g.n}`, 8);
    } else if (L.kind === "fracture") {
      for (const n of L.nodes) {
        const p = n.p ?? pOf(n.id);
        const tag = n.role === "subject" ? `pulled apart · ${pct(p)}` : n.role === "evidence" ? `evidence · ${n.direction} · ${n.status}` : `part ${String(n.part || "").replace(/^c/, "")} · ${pct(p)}`;
        rec("n" + n.id, host.screenOf(n.id), tag, cut(nameOf(n.id), n.role === "subject" ? 44 : 32), n.role === "subject" ? 30 : n.role === "evidence" ? 5 : 14 - (n.depth || 1), n.role === "subject");
      }
      for (const part of L.parts) zone("p" + part.id, PL(part.x, part.y), `part ${part.id.replace(/^c/, "")}`, part.inArithmetic ? `×${(part.factor ?? 1).toFixed(2)} in P` : "not in the arithmetic", 9);
      for (const q of L.qnodes) {
        const Q = question(q.id); if (!Q) continue;
        const w = M.assignment && M.assignment.workstreams.find(x => x.question && x.question.id === q.id);
        const tag = w ? lookOf(w.state).word : `${M.gathered.includes(q.id) ? "in the plan · " : ""}${Q.kind}`;
        const focused = capturables()[V.tfocus] === q.id;
        rec("q" + q.id, qScreen(q.id), `${w ? "" : "open question · "}${tag}`, cut(Q.text.replace(/^(What evidence bears on|Does this hold:|Does) /, ""), 30), M.gathered.includes(q.id) || w || focused ? 14 : 6 + (q.weight || 0) * 5, !!w || focused);
      }
    }
    const avoid = kit.avoid.concat([{ x: 0, y: H - 120, w: W, h: 120 }]);
    const pr = panel.getBoundingClientRect(); if (panel.classList.contains("show")) avoid.push({ x: pr.left - 6, y: pr.top - 6, w: pr.width + 12, h: pr.height + 12 });
    const ring = (p, r) => { if (p && p[2] > 0) avoid.push({ x: p[0] - r, y: p[1] - r, w: 2 * r, h: 2 * r }); };   // what the overlay draws: no label over it
    if (L.kind === "converge") { ring(host.screenOf(L.a), 18); ring(host.screenOf(L.b), 18); }
    if (L.kind === "invalidators") for (const id of M.captured) ring(host.screenOf(id), 16);
    if (L.kind === "fracture") for (const q of L.qnodes) ring(qScreen(q.id), 11);
    if (L.kind === "fracture" && M.assignment) for (const w of M.assignment.workstreams) { const q = qScreen(w.question && w.question.id); if (q) ring([q[0], q[1] + 30, 1], 24); }
    const placed = kit.layoutLabels(items, { W, H, cap: 24, zoneCap: 10, avoid, prev: V.labPrev });
    V.labPrev = new Set(placed.keys());
    let html = ""; for (const [k, b] of placed) html += meta.get(k).replace("%X", Math.round(b.x)).replace("%Y", Math.round(b.y));
    kit.write(html);
    return true;
  }

  // ------------------------------------------------ the panel
  function renderPanel() {
    if (!M.active) { panel.classList.remove("show"); return; }
    const st = M.stage, h = [];
    const btn = (k, label, attrs = "") => `<button data-ns="${k}" ${attrs}>${escH(label)}</button>`;
    h.push(`<span class="caps">third eye${M.pending ? ` · ${escH(M.pending)}…` : ""}</span>`);
    if (st === "idle") h.push(`<div class="note">Reading your records…</div>`);
    if (st === "invalidators" && M.inv) {
      const s = M.inv.subject, c = M.inv.counts || {};
      h.push(`<h2>What could invalidate it</h2><div class="row"><b>${escH(cut(s.label, 90))}</b></div><div class="row">you hold it at <span class="num">${pct(s.p)}</span> (its own ${pct(s.own)})</div>`);
      h.push(`<span class="caps">by kind</span>${Object.entries(c).map(([k, n]) => `<div class="row"><span class="num">${n}</span> ${escH(k)}</div>`).join("")}`);
      h.push(`<div class="note">Rings: points of P(it) each would cost, ${pts(V.lay ? V.lay.smax : null)} at the innermost; the dotted outer ring has no number.</div>`);
      h.push(`<span class="caps">captured</span>${[0, 1].map(k => `<div class="row"><b style="color:var(--copper)">${"AB"[k]}</b> ${M.captured[k] ? escH(cut(host.entity(M.captured[k])?.e.label || M.captured[k], 60)) : '<span class="note">pinch, click, or Tab and Space</span>'}</div>`).join("")}`);
      h.push(`<div class="acts">${btn("converge", "bring together · Q", M.captured.length === 2 ? "" : "disabled")}${btn("fracture", "pull apart · E")}</div>`);
    }
    if (st === "converge" && M.cv) {
      const d = M.cv, m = d.math, A = d.subjects.a, B = d.subjects.b, x = m.if_exclusive || {};
      h.push(`<h2>Brought together</h2><div class="row"><b style="color:var(--copper)">A</b> ${escH(cut(A.label, 70))} <span class="num">${pct(A.p)}</span></div><div class="row"><b style="color:var(--copper)">B</b> ${escH(cut(B.label, 70))} <span class="num">${pct(B.p)}</span></div>`);
      const scale = Math.max(1.05, m.sum + 0.05), w = v => `${(100 * Math.min(v, scale) / scale).toFixed(2)}%`;
      h.push(`<span class="caps">can both hold?</span><div class="bar" role="img" aria-label="P(a) ${pct(m.p.a)} plus P(b) ${pct(m.p.b)} is ${pct(m.sum)}, against 1">`
        + `<i style="left:0;width:${w(m.p.a)};background:rgba(214,147,95,.7)"></i><i style="left:${w(m.p.a)};width:${w(m.p.b)};background:rgba(134,201,207,.6)"></i>`
        + `<span class="mk" style="left:${w(1)}"><span>1</span></span>${x.bound != null ? `<span class="mk" style="left:${w(x.bound)};background:var(--rec)"><span>P(N)</span></span>` : ""}</div>`);
      h.push(`<div class="row">P(a) + P(b) = <span class="num">${pct(m.p.a)} + ${pct(m.p.b)} = ${pct(m.sum)}</span></div>`);
      h.push(`<div class="row">overlap: P(a and b) ≥ <span class="num">${pct(m.overlap_at_least)}</span></div>`);
      if (m.overlap_rule) h.push(`<div class="note">${escH(m.overlap_rule)}</div>`);
      const bad = m.incoherent === true;
      h.push(`<div class="verdict${bad ? " bad" : ""}">${M.exclusive
        ? (bad ? `Incompatible as you state them: if at most one can hold, P(a) + P(b) must be ≤ ${x.bound_by ? `P(N) = ${pct(x.bound)}, the probability of what both rest on` : "1"}; it is ${pct(m.sum)}, over by <b class="num">${pts(x.excess)}</b>.` : `Exclusive, and still coherent: the sum is within ${pct(x.bound ?? 1)}.`)
        : `Not marked exclusive: both can hold, overlapping by at least ${pct(m.overlap_at_least)}. If at most one can hold, the sum must be ≤ ${pct(x.bound ?? 1)}${x.coherent === false ? `, which it exceeds by ${pts(x.excess)}` : ""}.`}</div>`);
      h.push(`<div class="acts">${btn("exclusive", `${M.exclusive ? "exclusive: on" : "exclusive: off"} · X`, `aria-pressed="${M.exclusive}"`)}</div><div class="note">${escH(m.exclusive.note)}</div>`);
      if ((m.violations || []).length) h.push(`<div class="verdict bad">${m.violations.length} chain violation${m.violations.length === 1 ? "" : "s"}: a belief above what it rests on.</div>`);
      h.push(`<span class="caps">groups</span><div class="row"><span class="num">${d.agreements.length}</span> agreements · <span class="num">${d.contradictions.length}</span> contradictions · <span class="num">${d.missing_evidence.length}</span> missing · <span class="num">${(d.uncertainty.near_even || []).length + (d.uncertainty.open_debates || []).length}</span> near 50%</div>`);
      h.push(`<div class="acts">${btn("fracture-a", "pull A apart · E")}${btn("fracture-b", "pull B apart")}</div>`);
    }
    if (["fracture", "planned", "armed"].includes(st) && M.fr) {
      const d = M.fr, S = d.structure;
      h.push(`<h2>Pulled apart</h2><div class="row"><b>${escH(cut(d.subject.label, 90))}</b></div><div class="note">${escH(S.rule)}</div>`);
      h.push(`<div class="row">${S.factors.map(f => `<span class="num">${(f.own ?? 0).toFixed(2)}${f.times > 1 ? `^${f.times}` : ""}</span>`).join(" × ")} = <span class="num">${(S.product ?? 0).toFixed(3)}</span></div>`);
      if (st === "fracture") {
        h.push(`<div class="well">${M.gathered.length ? `the plan: ${M.gathered.map(id => escH(cut(question(id)?.text, 44))).join("<br>")}` : "the plan: drop open questions here (drag a diamond), click one, or Tab to it and press G"}</div>`);
        h.push(`<div class="acts">${btn("plan", `plan ${M.gathered.length || ""} research run${M.gathered.length === 1 ? "" : "s"} · P`, M.gathered.length ? "" : "disabled")}</div>`);
        h.push(`<span class="caps">${d.questions.length} open questions · ${M.gathered.length} in the plan</span>`);
        const list = capturables();
        for (const q of d.questions) h.push(`<div class="q${M.gathered.includes(q.id) ? " in" : ""}${list[V.tfocus] === q.id ? " focus" : ""}" data-q="${q.id}" role="checkbox" aria-checked="${M.gathered.includes(q.id)}" tabindex="0">${escH(q.text)}<small>${escH(q.kind)}${q.weight != null ? ` · ${pts(q.weight)}` : ""} · task: ${escH(cut(q.task, 90))}</small></div>`);
      }
    }
    if ((st === "planned" || st === "armed") && M.plan) {
      const p = M.plan, n = p.workstreams.length, now = performance.now() / 1000;
      h.push(`<span class="caps">the plan · nothing runs yet</span>`);
      let prev = "";
      for (const id of p.order) {
        const w = p.workstreams.find(x => x.id === id), deps = w.depends_on.map(d => p.order.indexOf(d) + 1), names = w.agents.map(a => a.name + (a.uses_model ? "*" : "")).join(",");
        h.push(`<div class="ws"><span class="num">${p.order.indexOf(id) + 1}</span> ${escH(cut(w.question.text, 80))}<small>${deps.length ? `after ${deps.join(", ")} · ` : "first · "}${escH(w.kernel.reads_as || "")} · risk ${escH(w.kernel.security.risk)} · ≤ $${(w.estimate.usd_cap ?? 0).toFixed(2)} · ${Math.round(w.estimate.ms_critical_path)} ms</small>`
          + (names === prev ? `<small>the same ${w.agents.length} agents</small>` : `<div class="chips">${w.agents.map(a => `<span class="${a.uses_model ? "m" : ""}">${escH(a.name)}</span>`).join("")}</div>`) + `</div>`);
        prev = names;
      }
      h.push(`<div class="row">estimate: <span class="num">≤ $${(p.estimate.usd_cap ?? 0).toFixed(2)}</span> · <span class="num">${Math.round(p.estimate.ms_critical_path)} ms</span> · ${p.models.allowed ? "a model may be called" : "no model call"}</div>`);
      const armed = st === "armed", ready = armed && now - M.armedAt >= M.g.armDelay;
      if (!armed) h.push(`<div class="acts">${btn("confirm", "confirm the plan · Enter", now - M.planAt >= M.g.readDelay ? "" : "disabled")}</div><div class="note">Step 1 of 2: confirm. Then a separate press authorises the runs.</div>`);
      else h.push(`<div class="note">Confirmed by ${escH(M.confirmedBy)}. Step 2 of 2:</div>`);
      h.push(`<button class="primary authorise" data-ns="authorise" ${ready ? "" : "disabled"} data-token-hash="${escH(p.confirm.plan_hash)}">Authorise ${n} research run${n === 1 ? "" : "s"}</button>`);
      h.push(`<div class="note">One-time token, expires ${escH(new Date(p.confirm.expires_at).toLocaleTimeString())}.</div>`);
    }
    if (st === "running" && M.assignment) {
      const a = M.assignment;
      h.push(`<h2>Research ${a.live ? "running" : "finished"}</h2><div class="row">${Object.entries(a.counts || {}).map(([k, n]) => `<span class="num">${n}</span> ${escH(lookOf(k).word)}`).join(" · ")}</div>`);
      for (const id of a.order || a.workstreams.map(w => w.id)) {
        const w = a.workstreams.find(x => x.id === id); if (!w) continue;
        const look = lookOf(w.state);
        h.push(`<div class="ws"><span class="st" style="color:${look.colour}">${escH(look.word)}</span> ${escH(cut(w.question.text, 76))}<small>${w.kernel_status ? `kernel: ${escH(w.kernel_status)}` : ""}${w.needs ? ` · needs ${escH(w.needs)}` : ""}${w.why && w.state !== "done" ? ` · ${escH(cut(w.why, 90))}` : ""}${w.ms != null ? ` · ${Math.round(w.ms)} ms` : ""}</small>`
          + `<div class="chips">${(w.agents || []).map(g => `<span style="color:${AGENT_LOOK[g.state] || "inherit"}" title="${escH(g.state)}">${escH(g.name)}</span>`).join("")}</div></div>`);
      }
    }
    if (["planned", "armed", "running"].includes(st)) h.push(`<div class="acts">${btn("stop", "Stop-all · S", 'class="stop"')}${V.halted ? btn("resume", "resume") : ""}</div>`);
    h.push(`<div class="acts">${btn("reset", "put the field back · Esc")}</div>`);
    h.push(`<div class="keys">Tab / Space capture · Q bring together · E pull apart · X exclusive · G gather · P plan · Enter confirm · S Stop-all · Esc back${host.engine() ? "<br>hands: pinch capture · both hands close / open · both palms 1.5 s and confirm: back" : ""}</div>`);
    const focusKey = document.activeElement && panel.contains(document.activeElement) ? document.activeElement.dataset.ns || document.activeElement.dataset.q : null;
    panel.innerHTML = h.join(""); panel.classList.add("show");
    if (focusKey) { const el = panel.querySelector(`[data-ns="${focusKey}"], [data-q="${focusKey}"]`); if (el && !el.disabled) el.focus(); }
    panel.querySelectorAll("button[data-ns]").forEach(b => { b.onclick = ev => panelAct(b.dataset.ns, ev); });
    panel.querySelectorAll(".q[data-q]").forEach(r => {
      r.onclick = () => send({ type: "gather", qid: r.dataset.q }, { loud: true });
      r.onkeydown = ev => { if (ev.key === " " || ev.key === "Enter") { ev.preventDefault(); ev.stopPropagation(); send({ type: "gather", qid: r.dataset.q }, { loud: true }); } };
    });
  }
  function panelAct(k, ev) {
    if (k === "converge") send({ type: "converge" }, { loud: true });
    else if (k === "fracture") send({ type: "fracture", id: M.focus }, { loud: true });
    else if (k === "fracture-a") send({ type: "fracture", id: M.cv.subjects.a.id }, { loud: true });
    else if (k === "fracture-b") send({ type: "fracture", id: M.cv.subjects.b.id }, { loud: true });
    else if (k === "exclusive") send({ type: "exclusive" });
    else if (k === "plan") send({ type: "plan" }, { loud: true });
    else if (k === "confirm") { send({ type: "confirm", source: "click" }, { loud: true }); clearTimeout(V.armTimer); V.armTimer = setTimeout(renderPanel, (M.g.armDelay + 0.05) * 1000); }
    else if (k === "authorise") send({ type: "authorise", token: M.plan && M.plan.confirm.token, wall: Date.now(), trusted: !!(ev && ev.isTrusted) }, { loud: true });
    else if (k === "stop") send({ type: "stop" });
    else if (k === "resume") send({ type: "resume" });
    else if (k === "reset") send({ type: "reset" });
  }

  return {
    get active() { return M.active; },
    phrase, key, click, onEngine, frame, labels,
    get state() {
      return { stage: M.stage, pending: M.pending, subject: M.subject, captured: M.captured.slice(), focus: M.focus, exclusive: M.exclusive,
               gathered: M.gathered.slice(), why: M.why, preview: V.preview ? V.preview.id : null, held: V.held ? V.held.id : null,
               layout: V.lay ? { kind: V.lay.kind, ids: V.lay.nodes.map(n => n.id), questions: (V.lay.qnodes || []).map(q => q.id) } : null,
               plan: M.plan ? { workstreams: M.plan.workstreams.length, order: M.plan.order.slice(), usd_cap: M.plan.estimate.usd_cap } : null,
               armed: M.stage === "armed", confirmedBy: M.confirmedBy, halted: V.halted,
               assignment: M.assignment ? { id: M.assignment.id, live: M.assignment.live, counts: { ...M.assignment.counts },
                                            states: M.assignment.workstreams.map(w => w.state) } : null,
               converge: M.cv ? { sum: M.cv.math.sum, incoherent: M.cv.math.incoherent, overlap: M.cv.math.overlap_at_least } : null };
    },
    reset: () => send({ type: "reset" }),
  };
}
