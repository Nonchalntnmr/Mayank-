// MAYANK: the page. Reads the field from /v1/mayank/field, draws it, follows the audit chain live,
// and acts only through ALTER's own routes (approve, deny, pause, steer, halt, probe, challenge).
import { Renderer, cognitiveState } from "/static/mayank-gl.js";
import { FORMS, ENTITY_FORMS, linkFade, sampleBody, loadBody, assignParents, substrateFor, lookFor, zoneLabelData, layoutLabels, semanticClusters, makeCurves, formLinks, relGroup, EDGE_GROUPS, MASTERY, rng, hash01, isPeak, peakP, whatIf, loadBearing } from "/static/mayank-forms.js";
import { generatorFor, difficultyFor, check as checkAnswer, ANSWER_HINT } from "/static/mayank-learn.js";
import { POSES, blendPose, handJoints, BONES, toWorld, roomLines, TOUR } from "/static/mayank-xr.js";
import { CameraHands, formGoal, FORM_CONTROL, TUNE } from "/static/mayank-hands.js";
import { startSession } from "/static/mayank-session.js";

const $ = s => document.querySelector(s);
const params = new URLSearchParams(location.search);
const STATIC = window.MAYANK_STATIC || null;   // a shared snapshot: demonstration data, no ALTER behind it
const SMALL = matchMedia("(max-width: 800px)").matches;
// a slow or metered connection gets the smaller body (752 KB instead of 1.2 MB), as a phone does
const SLOW = (() => { const c = navigator.connection; return !!(c && (c.saveData || /(^|-)(2g|3g)$/.test(c.effectiveType || ""))); })();
const N_SUB = Math.max(4000, Math.min(160000, +params.get("points") || (SMALL || SLOW ? 26000 : 42000)));
const PRIVATE = !!(STATIC && STATIC.private);  // the app's private demonstration: made-up records, ALTER never asked
const READONLY = PRIVATE ? "This is a private demonstration on made-up records: nothing here reaches your ALTER. End it on the banner to come back to your own."
  : "This is a read-only snapshot of demonstration data. With ALTER running (pcim serve), this is where you would act.";
// What a button that calls a model says about itself: plain words, and the system's own at the architect depth.
const MODEL_CALL = () => (depth() === "architect" ? "a routed model call" : "sends this to an AI model");
const BELIEF_KINDS = new Set(["hypothesis", "assumption", "claim", "debate"]);   // records that can hold your belief
const REDUCED = matchMedia("(prefers-reduced-motion: reduce)");
const pct = p => p == null ? "—" : `${+(p * 100).toFixed(1)}%`;
const clean = s => String(s ?? "").replace(/\[demo\]\s*/g, "");

// ------------------------------------------------------------------ token and API
let token = "", handoffCode = "";
try {
  const m = location.hash.match(/token=([^&]+)/), c = location.hash.match(/code=([^&]+)/);
  if (m) { sessionStorage.setItem("pcim_token", decodeURIComponent(m[1])); history.replaceState(null, "", location.pathname + location.search); }
  if (c) { handoffCode = decodeURIComponent(c[1]); history.replaceState(null, "", location.pathname + location.search); }   // alter mayank
  token = sessionStorage.getItem("pcim_token") || "";
} catch (_) {}
if (PRIVATE) token = "";                          // not even held: nothing in a private demonstration may reach the store

let staticField = null;
// Words that carry no subject (the same list as mayank.py's STOPWORDS): sharing them with a record says nothing.
const NO_SUBJECT = new Set("a about above after again all also am an and any are as at be because been being but by can could did do does doing done for from get got had has have having he her here hers him his how i if in into is it its just me more most my myself no nor not now of off on once only or other our ours out over own same she should so some such than that the their them then there these they this those through to too under until up very was we were what when where which while who whom why will with would you your yours yourself think know want need make thing things".split(" "));
const stemWord = w => { for (const s of ["ing", "ed", "ly", "s"]) if (w.endsWith(s) && w.length - s.length >= 3) return w.slice(0, -s.length); return w; };
const contentWords = t => new Set((String(t || "").toLowerCase().match(/[a-z0-9]+/g) || []).filter(w => w.length >= 3 && !NO_SUBJECT.has(w)).map(stemWord));
// What a person knows before what they once asked, as the local search orders it (pcim.mayank.known_first): requests
// after the records about the query, three at most, and a record with the same kind and words as one shown folded in.
const REQUESTS_SHOWN = 3;
function knownFirst(results, entities) {
  const by = new Map(entities.map(e => [e.id, e])), seen = new Map(), known = [], asked = [];
  for (const r of results) {
    const e = by.get(r.id) || { kind: "", label: "" }, key = `${e.kind}\u0000${e.label.toLowerCase().split(/\s+/).join(" ")}`;
    if (seen.has(key)) { const k = seen.get(key); k.copies = (k.copies || 1) + 1; continue; }
    seen.set(key, r); (e.kind === "exchange" ? asked : known).push(r);
  }
  const shown = [...asked.filter(r => r.about), ...asked.filter(r => !r.about)].slice(0, REQUESTS_SHOWN);
  return [...known.filter(r => r.about), ...shown.filter(r => r.about), ...known.filter(r => !r.about), ...shown.filter(r => !r.about)];
}
async function staticApi(path, method) {
  if (method !== "GET") throw new Error(READONLY);
  if (path.startsWith("/v1/mayank/field")) {
    staticField = staticField || await (await fetch(STATIC.field)).json();
    return staticField;
  }
  if (path.startsWith("/v1/mayank/search")) {   // no embedder in a static page: words only, and it says so
    const q = new URLSearchParams(path.split("?")[1]).get("q") || "";
    const words = q.toLowerCase().split(/\W+/).filter(w => w.length > 1), qw = contentWords(q);
    const results = staticField.entities.map(e => {
      const label = e.label.toLowerCase(), hay = label + " " + e.text.toLowerCase();
      const hit = words.filter(w => hay.includes(w)).length, cw = contentWords(hay);
      const shared = [...qw].filter(w => cw.has(w)).slice(0, 4);   // about it only if it shares a word with a subject
      return { id: e.id, score: hit ? hit / words.length + (words.some(w => label.includes(w)) ? 0.2 : 0) : 0, about: shared.length > 0, shared };
    }).filter(r => r.score > 0).sort((a, b) => b.score - a.score);
    return { query: q, embedder: "words", results: knownFirst(results, staticField.entities).slice(0, 40) };
  }
  if (path.startsWith("/v1/mayank/calibration")) {   // computed when the snapshot was built, like the field
    staticField = staticField || await (await fetch(STATIC.field)).json();
    if (staticField.calibration) return staticField.calibration;
    throw new Error("This snapshot has no calibration data.");
  }
  throw new Error(READONLY);
}

// what approves, grants and resumes: given by the server at sign-in (handoff), held for this tab only
function approver() { try { return sessionStorage.getItem("pcim_approver") || ""; } catch (_) { return ""; } }
async function api(path, { method = "GET", body } = {}) {
  if (STATIC) return staticApi(path, method);
  const r = await fetch(path, { method, headers: { Authorization: "Bearer " + token, "Content-Type": "application/json", "X-Mayank-Approver": approver() },
                                body: body ? JSON.stringify(body) : undefined });
  if (r.status === 401) {
    showGate(token ? "That token does not open the store this server reads. Each PCIM_HOME has its own token: use the token file of the home this server was started with." : "");
    throw new Error("unauthorized");
  }
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.detail ? (typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail)) : r.statusText);
  return data;
}

// ------------------------------------------------------------------ palettes and kinds
const PALETTES = {
  copper: ["#4a1f10", "#9c5232", "#cf8a5a", "#e6c29c", "#f5ecdc"],
  lava: ["#3a0a06", "#8f1d0e", "#e0521d", "#f6a640", "#fff1c9"],
  ocean: ["#0b1830", "#1d4a78", "#3f8db0", "#8fd0d6", "#eef8f6"],
  aurora: ["#24123d", "#5b2f86", "#3f8f9a", "#8fd6a8", "#f1f6e2"],
  mono: ["#2a2a2a", "#5c5a57", "#9a9590", "#cfcac2", "#f4f1ea"],
};
const KIND_T = {
  knowledge: 0.97, skill: 0.99, memory: 0.93, debate: 0.9, argument: 0.82, hypothesis: 0.88, experiment: 0.84, alternative: 0.8, assumption: 0.76, counter: 0.72,
  decision: 0.7, project: 0.66, goal: 0.62, plan: 0.58, objective: 0.54, note: 0.5,
  model: 0.46, run: 0.42, agent: 0.37, task: 0.31, claim: 0.24, evidence: 0.16, commit: 0.12, exchange: 0.09,
};
const KIND_NAME = { counter: "counterexample", exchange: "request", objective: "outcome / step", knowledge: "vault note" };
const ROSE = [0.88, 0.64, 0.30],   // contradiction: a restrained amber
   CYAN = [0.53, 0.79, 0.81], IVORY = [1, 0.95, 0.87];
const NEGATIVE = new Set(["failed", "denied", "gap", "contested", "refuted", "expired", "cancelled", "against"]);
const ACTIVE = new Set(["running", "approved", "awaiting_approval", "queued"]);

function hex(h) { const n = parseInt(h.slice(1), 16); return [(n >> 16 & 255) / 255, (n >> 8 & 255) / 255, (n & 255) / 255]; }
function grad(stops, t) {
  t = Math.max(0, Math.min(1, t)) * (stops.length - 1);
  const i = Math.min(stops.length - 2, Math.floor(t)), f = t - i, a = hex(stops[i]), b = hex(stops[i + 1]);
  return [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f];
}
const mixc = (a, b, k) => [a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k];
const css = c => `rgb(${c.map(v => Math.round(v * 255)).join(",")})`;

// ------------------------------------------------------------------ state
const S = {
  field: null, model: null, form: "human", palette: localGet("mayank.palette", "copper"), selected: -1, hovered: -1,
  pulled: new Map(), isolate: false, hiddenKinds: new Set(), search: new Map(), trail: new Set(), path: [],
  act: null, cursor: 0, live: false, body: null, parent: null, subSeeds: null, formCache: new Map(),
  pendingActivate: new Set(), refreshTimer: 0, fps: 0, lastEvents: [], beliefNotes: new Map(),
  spot: null, spotK: 0, spotTo: 0,   // the talk's spotlight: only these records stay lit (spotK eases toward spotTo)
  ghosts: new Map(),                 // where peaks a what-if moved stood before it: index → { y, t }
  // real signals the body reads (see cognitiveSignals)
  inflight: 0, speaking: 0, speakId: 0, debating: 0, debateSet: new Set(), execLevel: 0, learnUntil: 0,
};
function localGet(k, d) { try { return localStorage.getItem(k) || d; } catch (_) { return d; } }
function localSet(k, v) { try { localStorage.setItem(k, v); } catch (_) {} }

const R = (() => {
  try { return new Renderer($("#gl")); }
  catch (e) { fatal(`MAYANK needs WebGL2. ${e.message}`); throw e; }
})();

R.reduced = REDUCED.matches; R.camera.still = REDUCED.matches;
REDUCED.addEventListener?.("change", ev => { R.reduced = ev.matches; R.camera.still = ev.matches; });
function fatal(msg) { const f = $("#fatal"); f.textContent = msg; f.style.display = "grid"; }
function toast(msg, ms = 3800) {
  const t = $("#toast"); t.textContent = msg; toastShow(t, ms);
}
// A toast never sits on what the person is reading: above the search results while they are open (it is placed again when
// they open), and gone when a dialog opens over it (a message about what was done before the dialog is stale there).
function toastPlace() {
  const t = $("#toast"), o = $("#cmdout");
  if (!t.classList.contains("show")) return;
  t.style.bottom = o && o.classList.contains("show") ? `${Math.max(0, Math.round(innerHeight - o.getBoundingClientRect().top + 10))}px` : "";
}
function toastShow(t, ms) {
  t.classList.add("show"); toastPlace();
  clearTimeout(toast._t); toast._t = setTimeout(() => t.classList.remove("show"), ms);
}
function toastDismiss() { clearTimeout(toast._t); $("#toast").classList.remove("show"); }

// ------------------------------------------------------------------ model
function buildModel(field) {
  const ents = field.entities, byId = new Map(ents.map((e, i) => [e.id, i]));
  const links = [];
  for (const l of field.links) {
    const ai = byId.get(l.a), bi = byId.get(l.b);
    if (ai != null && bi != null) links.push({ ...l, ai, bi });
  }
  const out = ents.map(() => []), inn = ents.map(() => []);
  links.forEach(l => { out[l.ai].push(l); inn[l.bi].push(l); });
  const order = Object.keys(KIND_T);
  const kindList = [...new Set(ents.map(e => e.kind))].sort((a, b) => order.indexOf(a) - order.indexOf(b));
  return { entities: ents, links, byId, out, inn, kindList, semantic: i => (ents[i].xyz || [0])[0] + 0.001 * hash01(ents[i].id) };
}

function entityColor(e, palette) {
  let c = grad(PALETTES[palette], KIND_T[e.kind] ?? 0.5);
  if (e.kind === "counter" || NEGATIVE.has(e.status)) c = mixc(c, ROSE, 0.62);
  if (e.kind === "alternative") c = mixc(c, ROSE, 0.3);
  if (e.status === "superseded" || e.status === "closed" || e.status === "retracted") c = c.map(v => v * 0.45);
  if (["held", "mastered", "succeeded", "verified", "supported"].includes(e.status)) c = mixc(c, IVORY, 0.25);
  if (e.status === "running") c = mixc(c, CYAN, 0.5);
  return c;
}

// A record's size means one thing, the same for every kind: how many relations it has, recorded or a model's
// suggestion (the inspector lists them all). A hub is large and a loose end small; each doubling adds the same step.
// (It had been a weight that meant confidence for a memory, mastery for a skill, and a fixed amount for each other kind.)
const SIZE_MAX = 2.3;
function entitySize(m, i) {
  const n = m.out[i].length + m.inn[i].length;
  return Math.min(SIZE_MAX, 0.55 + 0.42 * Math.log2(1 + n));
}

// ------------------------------------------------------------------ building the particles
function formPositions(form) {
  if (S.formCache.has(form)) return S.formCache.get(form);
  const m = S.model;
  m._focus = null; m._lay = null;        // set by the forms that are about some records only
  const ent = ENTITY_FORMS[form](m);
  const sub = substrateFor(form, m, ent, S.body, S.parent, S.subSeeds);
  const res = { ent, sub, focus: m._focus ? new Set(m._focus) : null, layout: m._lay,
                peaks: form === "hypotheses" ? (m._peaks || []).map(p => ({ ...p })) : null };
  S.formCache.set(form, res);
  return res;
}
// structure's look in a form (colour, opacity, size, motion per particle), from its roles; cached with the form
function formLook(form) {
  const res = formPositions(form);
  if (!res.look) res.look = lookFor(form, S.model, res.sub, { sColor: S.sColor, colorOfKind: kind => entityColor({ kind, status: "" }, S.palette) });
  return res;
}
// Choreography: who sets off first. Leaving the body, it dissolves from the head down; coming back, it assembles from
// the feet up; between any two other forms, the records and their structure sweep through the semantic clusters in
// order, so related records travel together. Structure follows the record it belongs to in the form it enters.
function morphDelays(prev, form, curE, curS) {
  const m = S.model, E = m.entities.length, cl = E ? semanticClusters(m) : null, K = Math.max(1, (cl ? cl.clusters.length : 1) - 1);
  const t = formPositions(form), yN = y => Math.max(0, Math.min(1, (y + 0.95) / 1.9)), cut = v => Math.max(0, Math.min(0.97, v));
  const baseE = new Float32Array(E);
  for (let i = 0; i < E; i++) {
    baseE[i] = prev === "human" ? 0.1 + 0.56 * (1 - yN(curE[i * 3 + 1])) : form === "human" ? 0.1 + 0.56 * yN(t.ent[i * 3 + 1]) : 0.1 + 0.56 * cl.id[i] / K;
  }
  const eSeed = new Float32Array(E);
  for (let i = 0; i < E; i++) eSeed[i] = cut(baseE[i] + 0.2 * hash01(m.entities[i].id));
  const n = S.subSeeds.length, sSeed = new Float32Array(n), ref = t.sub.ref;
  for (let s = 0; s < n; s++) {
    const u = S.subSeeds[s];
    if (prev === "human") sSeed[s] = cut(0.1 + 0.56 * (1 - yN(curS[s * 3 + 1])) + 0.24 * u);
    else if (form === "human") sSeed[s] = cut(0.1 + 0.56 * yN(t.sub[s * 3 + 1]) + 0.24 * u);
    else sSeed[s] = ref[s] >= 0 ? cut(baseE[ref[s]] + 0.2 * u) : 0.1 + 0.8 * u;
  }
  return { eSeed, sSeed };
}
// hand the substrate layer its look and owners for a change of form (from the form it leaves to the one it enters)
function pushLook(prev, form) {
  const lt = formLook(form), lf = formLook(prev);
  R.setLook("substrate", { fa: lf.look.a, fb: lf.look.b, ta: lt.look.a, tb: lt.look.b, refT: lt.sub.ref });
  R.setRef("substrate", lf.sub.ref);
}

function initParticles(previous) {
  bodyTint();
  const m = S.model, E = m.entities.length;
  PROP.run = null; R.clearPulses();
  if (!S.body) S.body = sampleBody(N_SUB, 11);   // not fetched (start() does that first): computed here, the same points
  if (!S.subSeeds) { const r = rng(23); S.subSeeds = new Float32Array(N_SUB).map(() => r()); }
  S.formCache.clear();
  m._focus = null; m._lay = null;
  const human = ENTITY_FORMS.human(m);
  S.parent = assignParents(S.body.pos, human, E);
  S.formCache.set("human", { ent: human, sub: substrateFor("human", m, human, S.body, S.parent, S.subSeeds), focus: null });
  structureColors();
  const target = formPositions(S.form);

  // entities: colors, sizes, seeds; positions continue from where each was (or emerge from the head)
  const eColor = new Float32Array(E * 3), eSize = new Float32Array(E), eSeed = new Float32Array(E), eRef = new Float32Array(E);
  const eFrom = new Float32Array(E * 3);
  m.entities.forEach((e, i) => {
    eColor.set(entityColor(e, S.palette), i * 3); eSize[i] = entitySize(m, i); eSeed[i] = hash01(e.id); eRef[i] = i;
    const was = previous?.get(e.id);
    if (was) eFrom.set(was, i * 3);
  });
  const eTo = applyPulled(target.ent.slice());
  // a record with no earlier place (the first load, or one that just arrived) enters from the atmosphere around the body
  m.entities.forEach((e, i) => {
    if (previous?.get(e.id)) return;
    const a = 6.283 * hash01(e.id + "a"), el = (hash01(e.id + "y") - 0.5) * 2.2, rad = (previous ? 0.45 : 0.7) + 0.5 * hash01(e.id + "r");
    eFrom.set([eTo[i * 3] + Math.cos(a) * Math.cos(el) * rad, eTo[i * 3 + 1] + Math.sin(el) * rad * 0.8, eTo[i * 3 + 2] + Math.sin(a) * Math.cos(el) * rad], i * 3);
  });
  R.setLayer("entities", { from: eFrom, to: eTo, seed: eSeed, size: eSize, color: eColor, ref: eRef });

  // substrate: same count across rebuilds, so it continues; on first load it condenses from a cloud
  const sColor = S.sColor.slice(), sSize = new Float32Array(N_SUB), sRef = new Float32Array(N_SUB);
  const r = rng(31);
  for (let s = 0; s < N_SUB; s++) {
    r(); sSize[s] = (0.45 + 0.9 * Math.pow(r(), 3)) * (S.body.region[s] === "head" ? 0.62 : 1); sRef[s] = target.sub.ref[s];
    if (S.body.layer[s] === 1) sSize[s] *= 0.8;
  }
  let sFrom;
  if (previous && R.layers.substrate) sFrom = R.currentPositions("substrate");
  else {
    sFrom = new Float32Array(N_SUB * 3);
    // MAYANK assembles from darkness: every particle starts out in the atmosphere around the body
    const bp = S.body.pos, bn = S.body.normal;
    for (let s = 0; s < N_SUB; s++) {
      const off = 0.25 + 0.95 * r() * r() + (S.body.layer[s] === 3 ? 0 : 0.1);
      for (let c = 0; c < 3; c++) sFrom[s * 3 + c] = bp[s * 3 + c] + bn[s * 3 + c] * off + (r() - 0.5) * 0.3;
    }
  }
  R.setLayer("substrate", { from: sFrom, to: target.sub.slice(), seed: S.subSeeds, size: sSize, color: sColor, ref: sRef,
                            normal: S.body.normal, info: S.body.info, anat: S.body.anat });
  { const lk = formLook(S.form); R.setLook("substrate", { fa: lk.look.a, fb: lk.look.b, ta: lk.look.a, tb: lk.look.b, refT: lk.sub.ref }); }
  if (!previous) { R.awaken(); if (REDUCED.matches) { R.mix = 1; R.humanW = 1; } }
  S.act = new Float32Array(E);
  R.startMorph(previous ? 1800 : 2600);
  if (!previous && REDUCED.matches) { R.mix = 1; R.humanW = 1; R.fromW = 1; }
  buildLines(); legend(); counts(); dueHud(); updateState();
}

// each structure particle's own colour: its owner record's kind, a little dimmer, with a touch of variation
function structureColors() {
  const m = S.model, r = rng(31), sc = S.sColor && S.sColor.length === N_SUB * 3 ? S.sColor : (S.sColor = new Float32Array(N_SUB * 3));
  for (let s = 0; s < N_SUB; s++) {
    const p = S.parent[s], base = p >= 0 ? entityColor(m.entities[p], S.palette) : grad(PALETTES[S.palette], 0.45);
    const k = 0.55 + 0.45 * r(); r();
    sc[s * 3] = base[0] * k; sc[s * 3 + 1] = base[1] * k; sc[s * 3 + 2] = base[2] * k;
    if (S.body.region[s] === "head") { sc[s * 3] *= 0.8; sc[s * 3 + 1] *= 0.62; sc[s * 3 + 2] *= 0.5; }
  }
}

function applyPulled(arr) {
  if (GATHER.on) gatherBack(arr);                 // a gathering holds through a refresh: the rest stays back
  for (const [i, p] of S.pulled) arr.set(p, i * 3);
  return arr;
}

// the body's membrane takes one continuous tint from the palette; only records carry a kind's own colour
function bodyTint() { const c = grad(PALETTES[S.palette], 0.56); R.tint = c.map(v => v * 1.9); }
function recolor() {
  bodyTint();
  const m = S.model, E = m.entities.length, eColor = new Float32Array(E * 3);
  m.entities.forEach((e, i) => eColor.set(entityColor(e, S.palette), i * 3));
  R.updateColors("entities", eColor);
  structureColors(); R.updateColors("substrate", S.sColor.slice());
  for (const res of S.formCache.values()) res.look = null;      // looks carry colour: recompute them for the new palette
  const lk = formLook(S.form);
  R.setLook("substrate", { fa: lk.look.a, fb: lk.look.b, ta: lk.look.a, tb: lk.look.b, refT: lk.sub.ref }); R.setRef("substrate", lk.sub.ref);
  legend(); buildLines();
}

// ------------------------------------------------------------------ forms
const FRAMING = {
  human: [0.0, 1.5, 3.85, [0, -0.04, 0]], constellation: [0.5, 1.2, 3.9, [0, 0.05, 0]], network: [0.35, 1.28, 3.8, [0, 0.08, 0]],
  timeline: [0.5, 1.3, 4.5, [-0.15, 0.0, 0]], grid: [0, 1.52, 4.0, [0, 0.15, 0]], execution: [0.06, 1.5, 3.7, [0, 0.1, 0]],
  hypotheses: [0.5, 1.05, 4.3, [0, -0.12, 0]], mastery: [0.3, 1.1, 4.3, [0, -0.12, 0]],
  intention: [0.12, 1.45, 4.1, [-0.05, 0.0, 0]], you: [0, 1.52, 4.2, [0, 0.0, 0]],
};
// each form fills the frame at any shape: a portrait screen stands further back, in proportion to how narrow it is
const PORTRAIT_PULL = { intention: 1.15, you: 1.15 };   // the wide diagrams stand back enough to keep their width on a phone
function frameFor(form) {
  const f = FRAMING[form], asp = Math.max(0.35, innerWidth / Math.max(1, innerHeight));
  return [f[0], f[1], form === "human" || asp >= 1 ? f[2] : f[2] * Math.pow(1 / asp, PORTRAIT_PULL[form] ?? 0.62), f[3]];
}
const FORM_NOTE = {
  human: () => "Head: memory, skills and hypotheses. Torso: projects, goals, plans and decisions. Arms: runs, agents and tasks. Legs: claims, evidence and requests. Within each part, records that mean similar things sit together.",
  constellation: () => `Position is meaning: each record's text, embedded by this store's own embedder (${S.field.embedder}) and projected to three dimensions. Near means similar. Each glow is a group of records that sit close together, named by the kinds it holds.`,
  network: () => `Every filament is a relation between two records (${S.model.links.length}): solid where ALTER recorded it, dashed where it is a model's suggestion or ALTER's own check found it; coloured by what kind of relation it is: supports and evidence, contradicts, derived from and depends on, or part of, informed and linked. Packets run along the supporting and derived ones, in the direction the support or derivation flows.`,
  timeline: () => "Time runs left to right, oldest at the left and now at the right; one lane per kind. Each tick is a real date. Spacing blends real time with order, so records written in one sitting stay readable. A lane glows where its records fall. Records with no recorded time wait at the far left.",
  grid: () => "The whole record as a table: a row for each kind, a column for each status. Each point is one record, in the cell its kind and status put it in, oldest first. A cell's shading deepens with how many records it holds.",
  execution: () => "Read left to right: what each goal was given (its sources) and its project, then the goal or run, then the agents and every tool call made for it, then the claims those calls support. Packets run left to right along each recorded relation. A cyan pulse is waiting for your approval.",
  hypotheses: () => (S.model.entities.some(e => e.kind === "hypothesis" || e.kind === "debate") ? "" : "Nothing challenged yet: select any record and choose “challenge this” or “two models debate it”, or type :debate <claim>. ") + "Each peak is a claim: a hypothesis you put to MAYANK, a debate, or a claim you said how sure you are of. Its height is your effective probability where you have one (your confidence, moved by the evidence you accepted, times what it rests on); otherwise the model's estimate, which is an estimate, not a measurement. Assumptions ring the base; counterexamples and the strongest alternative sit in the valleys. The rings mark 0, 25, 50, 75 and 100%: a record level with a ring stands at that probability. A change travels as a pulse to what rests on it. B shows your calibration.",
  mastery: () => {
    const now = Date.now(), due = S.model.entities.filter(e => e.kind === "skill" && e.meta.review && Date.parse(e.meta.review.due) <= now);
    return `Your skills, by path, grown from the root: domains, then areas, then skills. A skill stands as high as how much of it you have learned, moved only by checks you did without help: an assisted success never counts.${depth() === "architect" ? " (The estimate is Bayesian knowledge tracing.)" : ""}`
      + (S.field.next_challenge ? ` Next challenge: ${S.field.next_challenge.replace("[demo] ", "")}.` : "")
      + (due.length ? ` Due for review now (FSRS): ${due.slice(0, 5).map(e => e.meta.path[e.meta.path.length - 1]).join(", ")}${due.length > 5 ? ` and ${due.length - 5} more` : ""}.` : "")
      + (STATIC ? "" : S.model.entities.some(e => e.kind === "skill") ? " Select a skill and press T to be tested." : " No skills recorded yet: `alter practice` or `ci practice` records unassisted checks, and each skill appears here as it is checked.");
  },
  intention: () => (S.model.entities.some(e => ["goal", "objective", "project"].includes(e.kind)) ? "" : "No goals, objectives or projects recorded yet. ")
    + "Each bright point at the right is an outcome being worked toward: a goal, an objective or a project. What serves it comes in from the left, along relations that say so: part of it, run for it, serving it, supporting it, evidence for it, testing it, what it depends on, or what its work produced. One relation away nearest, then two, then three, each record joined to the one it was reached through, so every trail is a chain of recorded relations. Other relations (informed, linked, follows, derived from) do not count, contradictions argue rather than serve, and nothing is reached through ALTER's own agents and models. A record that serves several outcomes joins the one it is fewest relations from; one that serves none stays out of the picture.",
  you: () => "You at the centre, and every record ALTER holds by what it says about you, on six spokes: knowledge (notes, claims, evidence and the facts in memory), ambitions (goals, objectives, projects and plans), preferences (the preferences and constraints in memory), skills, decisions (with the reasoning around them: hypotheses, assumptions, alternatives, counterexamples, arguments and debates) and experiences (runs, tasks, commits, requests and experiments). A memory goes where its own kind says. Along each spoke records are ranked by weight, the weightiest nearest the centre. Records that are not about you, like ALTER's own agents and models, stay out of the picture.",
};

function setForm(form, { frame = true } = {}) {
  if (CAM.hands && CAM.hands.on && form !== S.form) CAM.hands.suspend(1.4);   // a held field lets go; the new form settles
  if (form !== S.form) lensClose(false);           // the new form's move starts from where everything is drawn
  if (form !== S.form) CAM.goal = CAM.base = null;
  if (!FORMS.includes(form) || !S.model) return;
  if (TRY.on && form !== "hypotheses") tryRestore(false);   // a visitor's what-if lives on the landscape
  if (GATHER.on) { ungather(); S.pulled.clear(); pulledUi(); }   // a gathering belongs to the form it was made in
  if (PROP.run) finishPropagation();
  const cur = R.currentPositions("entities"), curS = R.currentPositions("substrate"), prev = S.form;
  S.prevForm = prev; S.form = form;
  const t = formPositions(form);
  const d = morphDelays(prev, form, cur, curS);
  R.setSeeds("entities", d.eSeed); R.setSeeds("substrate", d.sSeed);
  R.updateTargets("entities", cur, applyPulled(t.ent.slice()));
  R.updateTargets("substrate", curS, t.sub.slice());
  pushLook(prev, form);
  R.breath = form === "human";
  R.startMorph(REDUCED.matches ? 450 : 1800, true);     // about 1.8 s; under reduced motion a quick crossfade
  R.flow = 0;
  R.subFollow = 1;
  R.floorOn = form === "human" || form === "constellation" || form === "hypotheses" || form === "mastery";
  if (frame) { const f = frameFor(form); R.camera.frame(f[0], f[1], f[2], f[3], REDUCED.matches ? 400 : 1900); }
  document.querySelectorAll("#forms button").forEach(b => b.classList.toggle("on", b.dataset.form === form));
  const fb = $("#forms button.on"), fr = $("#forms");     // the phone's row scrolls sideways: the form in use stays in it
  if (fb && fr.scrollWidth > fr.clientWidth) fr.scrollTo({ left: fb.offsetLeft - (fr.clientWidth - fb.offsetWidth) / 2, behavior: REDUCED.matches ? "auto" : "smooth" });
  $("#formnote").textContent = FORM_NOTE[form]();
  buildLines(); updateState();
}

// ------------------------------------------------------------------ relations (lines)
// Relations are drawn as curves, in the colour of their family (EDGE_GROUPS). In a form that draws them (the network,
// execution, hypotheses) they bend as that form says: bundled through their clusters, or as channels. Everywhere else
// only contradictions, and what touches the selected record or the chain it rests on, are drawn, as gentle arcs.
// During a change of form, each line is the same relation in the old layout and in the new one; those the old form
// did not draw fade in, and those the new form does not draw fade out.
const LINE_ALPHA = [0.34, 0.62, 0.38, 0.12];       // by family: supports, contradicts, derived, structure
function buildLines() {
  const m = S.model; if (!m) return;
  const L = R.layers.entities, from = L.cpu.from, to = L.cpu.to;
  const prev = R.morphing && S.prevForm && S.prevForm !== S.form ? S.prevForm : S.form;
  const sel = S.selected;
  const extra = sel >= 0 ? m.out[sel].concat(m.inn[sel]) : [];
  const trailLinks = m.links.filter(l => S.trail.has(l.ai) && S.trail.has(l.bi));
  const inForm = new Map();
  for (const f of new Set([S.form, prev])) {
    const fp = formPositions(f), set = new Set(formLinks(f, m, fp.focus, fp.layout));   // each form's own cached layout
    inForm.set(f, set);
  }
  const hot = new Set([...extra, ...trailLinks]);
  let all = [...new Set([...inForm.get(S.form), ...inForm.get(prev), ...m.links.filter(l => l.rel === "contradicts"), ...hot])];
  if (TL.on) all = all.filter(l => visibility(l.ai) > 0 && visibility(l.bi) > 0);
  const nseg = all.length > 1500 ? 4 : all.length > 700 ? 7 : 12;
  const cFrom = makeCurves(prev, m, from), cTo = makeCurves(S.form, m, to);
  const V = all.length * nseg * 2, f = new Float32Array(V * 3), t = new Float32Array(V * 3), c = new Float32Array(V * 4), af = new Float32Array(V);
  const pf = new Float32Array((nseg + 1) * 3), pt = new Float32Array((nseg + 1) * 3);
  const toPos = to, fromPos = from;
  const alphaIn = (form, l) => {
    const pos = form === S.form ? toPos : fromPos, fd = linkFade(form, pos, l), fh = linkFade(form, pos, l, 2.6);
    return alphaRaw(form, l) * (hot.has(l) || (sel >= 0 && (l.ai === sel || l.bi === sel)) ? fh : fd);
  };
  const alphaRaw = (form, l) => {
    const g = relGroup(l.rel), isHot = hot.has(l) || (sel >= 0 && (l.ai === sel || l.bi === sel));
    if (isHot) return Math.min(1, LINE_ALPHA[g] * 2.2 + 0.15);
    if (inForm.get(form).has(l)) return LINE_ALPHA[g] * (form === "network" ? 0.8 : 1);
    const fc = formPositions(form).focus;      // in a form about some records, a contradiction between two others is not drawn
    return l.rel === "contradicts" && (!fc || (fc.has(l.ai) && fc.has(l.bi))) ? 0.42 : 0;
  };
  all.forEach((l, k) => {
    cFrom(l, nseg, pf); cTo(l, nseg, pt);
    const col = EDGE_GROUPS[relGroup(l.rel)].color, aT = alphaIn(S.form, l), aF = prev === S.form ? aT : alphaIn(prev, l);
    for (let j = 0; j < nseg; j++) for (let e = 0; e < 2; e++) {
      const v = (k * nseg + j) * 2 + e, q = (j + e) * 3, gap = l.how && j % 2 === 1;   // not a recorded fact: dashed
      f.set(pf.subarray(q, q + 3), v * 3); t.set(pt.subarray(q, q + 3), v * 3);
      c.set([col[0], col[1], col[2], gap ? 0 : aT], v * 4); af[v] = gap ? 0 : aF;
    }
  });
  R.setLines(f, t, c, af);
}

function buildFloor() {
  const segs = [];
  const y = -0.985;
  for (let r = 0.4; r <= 2.01; r += 0.2) {
    const n = 160;
    for (let k = 0; k < n; k++) {
      const a0 = k / n * 6.283, a1 = (k + 1) / n * 6.283;
      segs.push([Math.cos(a0) * r, y, Math.sin(a0) * r, Math.cos(a1) * r, y, Math.sin(a1) * r, r > 1.99 ? 0.07 : 0.035]);
    }
  }
  for (let k = 0; k < 120; k++) {
    const a = k / 120 * 6.283, len = k % 10 === 0 ? 0.1 : 0.04;
    segs.push([Math.cos(a) * 2.03, y, Math.sin(a) * 2.03, Math.cos(a) * (2.03 + len), y, Math.sin(a) * (2.03 + len), 0.1]);
  }
  const f = new Float32Array(segs.length * 6), c = new Float32Array(segs.length * 8);
  segs.forEach((s, i) => { f.set(s.slice(0, 6), i * 6); c.set([0.93, 0.85, 0.75, s[6], 0.93, 0.85, 0.75, s[6]], i * 8); });
  R.setFloor(f, f, c);
}

// ------------------------------------------------------------------ per-entity state (texture)
let stateBuf = null, stateW = 2048, stateH = 1;
function neighbours(i) {
  const m = S.model, set = new Set([i]);
  m.out[i].forEach(l => set.add(l.bi)); m.inn[i].forEach(l => set.add(l.ai));
  return set;
}
function visibility(i) {
  const e = S.model.entities[i];
  if (S.hiddenKinds.has(e.kind)) return 0;
  let v = 1;
  if (TL.on) {                                   // the time-lapse: nothing exists before its moment
    const tn = TL.tnum[i];
    if (tn != null && tn > TL.now) return 0;
    if (TL.tend[i] != null && TL.tend[i] <= TL.now) v = 0.35;
  }
  const focus = formPositions(S.form).focus;
  if (focus && !focus.has(i)) v = 0.07;
  if (S.isolate && S.selected >= 0 && !S._iso.has(i)) v = 0.05;
  if (S.spot && S.spotK > 0 && !S.spot.has(i)) v = Math.min(v, 1 - 0.94 * S.spotK);
  if (S.search.size && !S.search.has(i) && !S.pulled.has(i)) v = Math.min(v, 0.32);
  if (S.pulled.has(i) || i === S.selected) v = 1;
  return v;
}
function updateState() {
  const m = S.model; if (!m) return;
  const E = m.entities.length;
  stateH = Math.max(1, Math.ceil(E / stateW));
  if (!stateBuf || stateBuf.length !== stateW * stateH * 4) stateBuf = new Uint8Array(stateW * stateH * 4);
  if (S.isolate && S.selected >= 0) S._iso = neighbours(S.selected);
  for (let i = 0; i < E; i++) {
    const e = m.entities[i];
    let flags = 0;
    if (i === S.selected) flags |= 1;
    if (i === S.hovered) flags |= 2;
    if (S.trail.has(i)) flags |= 4;
    if (e.status === "awaiting_approval") flags |= 8;
    if (e.meta && e.meta.conflict) flags |= 16;
    if (S.debateSet.has(i)) flags |= 32;
    stateBuf[i * 4] = Math.round(Math.min(1, S.act[i]) * 255);
    stateBuf[i * 4 + 1] = flags;
    stateBuf[i * 4 + 2] = Math.round((S.search.get(i) || 0) * 255);
    stateBuf[i * 4 + 3] = Math.round(visibility(i) * 255);
  }
  R.setStateTexture(stateBuf, stateW, stateH);
}

// ------------------------------------------------------------------ labels
// A label never covers another or the HUD. Each frame the candidates (records and the form's own zone labels) are
// ranked, placed greedily in screen space by layoutLabels (mayank-forms.js) and the rest are left out: the
// selected and hovered record always, then your search hits and the path you are following, then the form's own
// subjects (peaks, goals and runs, skills), then the records with the most relations, the most weight and the
// newest. Hover or focus a point and it is named.
const labelsEl = $("#labels");
const LAB = { font: "", wcache: new Map(), prev: new Set(), html: "", avoid: [], avoidAt: -999, frame: 0, rank: null, rankFor: null, keyTop: 197 };
const labCanvas = document.createElement("canvas").getContext("2d");
// The labels' type comes from the stylesheet, which grows it with the window: one probe of each kind of label is
// measured when the width, the depth or the talk changes, so the boxes the layout places are the boxes drawn.
const LABT = { key: "" };
function labelType() {
  const b = document.body.classList, key = `${innerWidth}|${b.contains("depth-architect")}|${b.contains("story")}|${b.contains("turn")}`;
  if (LABT.key === key) return LABT;
  const probe = document.createElement("div");
  probe.style.cssText = "position:absolute;left:-9999px;top:0;visibility:hidden";
  probe.innerHTML = '<div class="lab at"><small>Ag</small>Ag</div><div class="lab at big"><small>Ag</small>Ag</div>'
    + '<div class="lab at"><small>Ag</small>Ag<em>Ag</em></div>'
    + '<div class="zone at keep">AG</div><div class="zone at keep">AG<small>ag</small></div>'    // kept: a phone hides the rest
    + '<div class="zone at tight keep">AG</div><div class="zone at tight keep">AG<small>ag</small></div><div class="key"><div>Ag</div></div>';
  labelsEl.appendChild(probe);
  const [rec, big, deepEl, zone, zoneSub, tight, tightSub, keyEl] = probe.children;
  const px = el => parseFloat(getComputedStyle(el).fontSize);
  const em = el => { const s = getComputedStyle(el).letterSpacing; return s === "normal" ? 0 : parseFloat(s) / px(el); };
  const caps = el => getComputedStyle(el).textTransform === "uppercase";
  const z = (one, two) => ({ px: px(one), em: em(one), h: one.offsetHeight, hSub: two.offsetHeight,
    sub: px(two.lastElementChild), subEm: em(two.lastElementChild) });
  Object.assign(LABT, { key, name: px(rec), bigName: px(big), tag: px(rec.firstElementChild), tagEm: em(rec.firstElementChild),
    tagCaps: caps(rec.firstElementChild), h: rec.offsetHeight, bigH: big.offsetHeight, zone: z(zone, zoneSub), tight: z(tight, tightSub),
    keyPx: px(keyEl), keyRow: keyEl.firstElementChild.offsetHeight, deepPx: px(deepEl.lastElementChild), deepH: deepEl.offsetHeight });
  probe.remove();
  return LABT;
}
function textW(text, px, spacing = 0) {
  const k = `${px}|${spacing}|${text}`;
  let w = LAB.wcache.get(k);
  if (w == null) {
    if (!LAB.font) LAB.font = getComputedStyle(document.body).fontFamily || "sans-serif";
    labCanvas.font = `${px}px ${LAB.font}`;
    w = labCanvas.measureText(text).width + spacing * px * text.length;
    if (LAB.wcache.size > 3000) LAB.wcache.clear();
    LAB.wcache.set(k, w);
  }
  return w;
}
// the rectangles the HUD occupies, so no label sits under it (looked up a few times a second)
function labelAvoid(now) {
  if (now - LAB.avoidAt < 400) return LAB.avoid;
  LAB.avoidAt = now; LAB.avoid = [];
  LAB.keyTop = 14 + Math.max(176, ...["#status", "#ticker"].map(s => { const el = document.querySelector(s), r = el && el.getBoundingClientRect();
    return r && r.height > 0 && getComputedStyle(el).display !== "none" ? r.bottom : 0; }));
  const ins = $("#inspector"); LAB.edge = ins.classList.contains("show") ? ins.getBoundingClientRect() : null;
  for (const el of document.querySelectorAll("#brand, #status, #forms, #formnote, #legend, #perf, #cmd, #ticker, #demo, #tl, .panel.show, #storyquote.show, #storycount.show")) {
    const cs = getComputedStyle(el); if (cs.display === "none" || cs.visibility === "hidden" || +cs.opacity < 0.05) continue;
    const r = el.getBoundingClientRect(); if (r.width < 4 || r.height < 4) continue;
    LAB.avoid.push({ x: r.left - 4, y: r.top - 4, w: r.width + 8, h: r.height + 8 });
  }
  return LAB.avoid;
}
// how important each record is to name when nothing else decides: its relations, its weight, how recent it is
function labelRank() {
  const m = S.model;
  if (LAB.rank && LAB.rankFor === m) return LAB.rank;
  const E = m.entities.length, deg = m.entities.map((e, i) => m.out[i].length + m.inn[i].length), maxD = Math.max(1, ...deg);
  const ts = m.entities.map(e => (e.t ? Date.parse(e.t) : NaN)), ok = ts.filter(t => !isNaN(t)), t0 = ok.length ? Math.min(...ok) : 0, t1 = ok.length ? Math.max(...ok) : 1;
  const score = m.entities.map((e, i) => deg[i] / maxD * 1.6 + (e.weight ?? 0.5) * 1.4 + (isNaN(ts[i]) ? 0 : (ts[i] - t0) / Math.max(1, t1 - t0)) * 0.8);
  const order = [...Array(E).keys()].sort((a, b) => score[b] - score[a]).slice(0, 24), top = score[order[0]] || 1;
  LAB.rankFor = m; return (LAB.rank = order.map(i => [i, 1 + 3 * score[i] / top]));
}
// ------------------------------------------------------------------ cognitive zoom
// The closer the camera, the finer the grain. Far out, the field names its regions (concepts); closer, the records in
// view; close in, the records at the centre also say what they rest on, read from their own links (no model, nothing
// invented). Measured against each form's own framing, so every form zooms the same way.
const ZOOM_AT = { mid: 0.72, near: 0.42 }, ZOOM_MARGIN = 0.04;
function zoomLevel() {
  // the narrated story and the visitor's turn keep their calm: the camera there is the story's, not a reader zooming in
  if (story || document.body.classList.contains("turn")) return "far";
  const z = R.camera.radius / Math.max(0.1, frameFor(S.form)[2]), was = LAB.zoom || "far";
  const level = z >= ZOOM_AT.mid ? "far" : z >= ZOOM_AT.near ? "mid" : "near";
  const order = ["far", "mid", "near"], edge = { far: ZOOM_AT.mid, mid: ZOOM_AT.near };
  // a step back toward the overview waits until the camera is a margin past the edge it crossed
  if (order.indexOf(level) < order.indexOf(was) && z < edge[order[order.indexOf(was) - 1]] + ZOOM_MARGIN) return was;
  return level;
}
function deepLine(i) {        // close in: what a record rests on, or what argues against it, from its own links
  const m = S.model, t = foundations(i, 1).tree;
  if (t.length) return `rests on “${trunc(clean(m.entities[t[0].i].label), 34)}”${t.length > 1 ? ` and ${t.length - 1} more` : ""}`;
  const against = m.inn[i].filter(l => l.rel === "contradicts").length;
  return against ? `argued against by ${against} record${against === 1 ? "" : "s"}` : "";
}
function labelCandidates() {
  const m = S.model, c = new Map();
  const add = (i, prio, must = false, big = false) => {
    if (i < 0 || visibility(i) <= 0.1) return;
    const o = c.get(i);
    c.set(i, { prio: Math.max(prio, o ? o.prio : 0), must: must || (o && o.must), big: big || (o && o.big) });
  };
  if (S.form !== "human") for (const [i, p] of labelRank()) add(i, p);
  if (S.form === "hypotheses") m.entities.forEach((e, i) => { if (isPeak(e)) add(i, 5.5 + (e.weight ?? 0.5)); });
  if (S.form === "execution") m.entities.forEach((e, i) => { if (["goal", "run", "project", "plan"].includes(e.kind)) add(i, 6.5); else if (["task", "agent", "claim"].includes(e.kind)) add(i, 4.5); });
  if (S.form === "intention") {      // the outcomes first, then what serves them directly
    const via = formPositions("intention").layout?.via;
    m.entities.forEach((e, i) => { if (["goal", "objective", "project"].includes(e.kind)) add(i, 6.5); else if (via?.get(i)?.d === 1) add(i, 4.5); });
  }
  if (S.form === "you") for (const f of formPositions("you").layout?.facets || []) if (f.members.length) add(f.members[0], 5);   // each facet's weightiest record
  if (S.form === "mastery") {
    const now = Date.now();
    m.entities.forEach((e, i) => { if (e.kind === "skill") add(i, 3 + 2 * (1 - (e.meta.p_mastery || 0)) + (e.meta.review && Date.parse(e.meta.review.due) <= now ? 1.5 : 0)); });
  }
  const roomy = !SMALL && !document.body.classList.contains("story");   // a phone, or the talk's chain of four: compact labels, or they cover each other
  for (const [i, n] of S.beliefNotes) { if (n.until > performance.now()) add(i, 20, true, roomy); else S.beliefNotes.delete(i); }
  if (GATHER.on) for (const i of S.pulled.keys()) add(i, 10 + 9 * (S.search.get(i) || 0), false, roomy);   // gathered: closest named first, none over another
  else for (const i of S.pulled.keys()) add(i, 20, true, true);
  for (const [i] of [...S.search.entries()].sort((a, b) => b[1] - a[1]).slice(0, 8)) add(i, 9);
  if (LAB.zoom !== "far") {           // closer in: the records nearest the centre of the view, nearest first
    const W = innerWidth, H = innerHeight, near = [];
    m.entities.forEach((e, i) => {
      if (visibility(i) <= 0.1) return;
      const [x, y, w] = R.toScreen(R.entityPos(i));
      if (w > 0 && x > 0 && y > 0 && x < W && y < H) near.push([Math.hypot(x - W / 2, y - H / 2), i]);
    });
    near.sort((p, q) => p[0] - q[0]).slice(0, LAB.zoom === "near" ? 24 : 16).forEach(([, i], k) => add(i, 4.6 - 0.1 * k));
  }
  S.path.forEach(i => add(i, 8));
  add(S.hovered, 30, true, true); add(S.selected, 30, true, true);
  return c;
}
// A label's tag while the story plays: what the thing is and how sure, in plain words and whole numbers.
const PLAIN_KIND = { hypothesis: "a belief", assumption: "the assumption", item: "a memory", memory: "a memory", project: "a project",
                     goal: "a goal", objective: "a goal", skill: "a skill", decision: "a decision", debate: "a debate", plan: "a plan" };
const wholePct = s => s.replace(/(\d+(?:\.\d+)?)%/g, (_, n) => `${Math.round(+n)}%`);
function plainTag(e, note, b) {
  const kind = PLAIN_KIND[e.kind] || (KIND_NAME[e.kind] || e.kind);
  if (note) return `${kind} · ${wholePct(note.text.replace(/^yours /, ""))}`;
  if (e.kind === "skill") return `a skill · ${Math.round((e.meta.p_mastery || 0) * 100)}% learned`;
  if (b && b.resolution) return `${kind} · ${b.resolution.outcome}`;
  if (b && b.effective != null) return `${kind} · ${Math.round(100 * b.effective)}% sure`;
  return kind;
}
function renderLabels() {
  if (!S.model) return;
  const now = performance.now(), m = S.model, W = innerWidth, H = innerHeight, small = W <= 800;
  if (++LAB.frame % 2) return;            // names need not move at 60 fps
  const items = [], meta = new Map(), T = labelType(), zl = zoomLevel();   // the zoom level (Z, below, is a zone's type)
  if (zl === "near" && LAB.zoom !== "near") hintOnce("zoom", "Close in, a record at the centre says what it rests on. Scroll out for the regions it sits in.");
  LAB.zoom = zl; LAB.deep = [];
  for (const [i, o] of labelCandidates()) {
    const e = m.entities[i], [x, y, w] = R.toScreen(R.entityPos(i));
    if (w <= 0 || x < -40 || y < -40 || x > W + 40 || y > H + 40) continue;
    const b = e.meta.belief, note = S.beliefNotes.get(i), big = o.big;
    let extra = (e.kind === "hypothesis" || e.kind === "debate") && e.meta.p_claim_holds != null ? ` · est. ${Math.round(e.meta.p_claim_holds * 100)}%` : "";
    if (b && b.resolution) extra = e.status === b.resolution.outcome ? "" : ` · ${b.resolution.outcome}`;
    else if (b && b.effective != null) extra = ` · yours ${pct(b.effective)}${b.due ? " · due" : ""}`;
    if (note) extra = ` · ${note.text}`;
    const titled = i === S.selected && !SMALL && $("#inspector").classList.contains("show");   // its panel shows the whole title
    const cap = big ? (SMALL ? 44 : titled ? 40 : 70) : note && document.body.classList.contains("story") ? 30 : 40;   // the talk names many at once: shorter
    const name = trunc(e.kind === "skill" && !big && e.meta.path ? e.meta.path[e.meta.path.length - 1] : e.label, cap);
    const tail = e.kind === "skill" ? ` · ${Math.round((e.meta.p_mastery || 0) * 100)}%` : extra;
    const plain = document.body.classList.contains("story") || document.body.classList.contains("turn") || depth() !== "architect";
    const small1 = plain ? plainTag(e, note, b)   // plain words, unless the architect asks for the system's own
      : `${KIND_NAME[e.kind] || e.kind}${e.status ? " · " + e.status : ""}${tail}`;
    const centre = zl === "near" && Math.abs(x - W / 2) < 0.3 * W && Math.abs(y - H / 2) < 0.3 * H, deep = centre ? deepLine(i) : "";
    const w1 = Math.max(textW(name, big ? T.bigName : T.name), textW(T.tagCaps ? small1.toUpperCase() : small1, T.tag, T.tagEm),
                        deep ? textW(deep, T.deepPx) : 0) * 1.06 + 18;
    const key = "r" + i;
    if (deep) LAB.deep.push({ key, id: e.id, deep });
    items.push({ key, x, y, w: w1, h: (big ? T.bigH : T.h) + (deep ? T.deepH - T.h : 0) + 2, prio: o.prio, must: o.must, kind: "rec" });
    meta.set(key, `<div class="lab at${big ? " big" : ""}" style="left:%Xpx;top:%Ypx"><small>${esc(small1)}</small>${esc(name)}${deep ? `<em>${esc(deep)}</em>` : ""}</div>`);
  }
  if ((!R.morphing || R.mix > 0.85) && !(small && S.form === "human") && !GATHER.on) {   // gathered: the regions are not where it is
    const res = formPositions(S.form);
    if (!res.zones) res.zones = zoneLabelData(S.form, m, res.ent, res.layout, k => KIND_NAME[k] || k);
    for (const z of res.zones) {
      if (zl === "near" && !z.keep) continue;          // close in, the records speak for themselves
      const [x, y, w] = R.toScreen(z.p); if (w <= 0) continue;
      const tight = S.form !== "human", Z = tight ? T.tight : T.zone;
      const w1 = Math.max(textW(z.text.toUpperCase(), Z.px, Z.em), z.sub ? textW(z.sub, Z.sub, Z.subEm) : 0) * 1.06 + 16;
      items.push({ key: "z" + z.key, x, y, w: w1, h: (z.sub ? Z.hSub : Z.h) + 2, prio: z.prio, kind: "zone", align: z.align });
      meta.set("z" + z.key, `<div class="zone at${tight ? " tight" : ""}${z.keep ? " keep" : ""}" style="left:%Xpx;top:%Ypx">${esc(z.text)}${z.sub ? `<small>${esc(z.sub)}</small>` : ""}</div>`);
    }
  }
  const avoid = labelAvoid(now).concat([{ x: 0, y: H - 120, w: W, h: 120 }]);   // the control tray and dock live down there
  const keyed = !small && (S.form === "network" || S.form === "execution");     // the key to the lines, which no label covers
  if (keyed) avoid.push({ x: 20, y: LAB.keyTop - 4, w: 27 + Math.max(...EDGE_GROUPS.map(g => textW(g.name, T.keyPx))) + 12, h: EDGE_GROUPS.length * T.keyRow + 8 });
  if (S.form === "human" && !GATHER.on) {  // and the body's own silhouette (a gathering stands in front of it)
    const q = [[-0.4, 1.0], [0.4, 1.0], [-0.4, -1.0], [0.4, -1.0]].map(([x, y]) => R.toScreen([x, y, 0]));
    const x0 = Math.min(...q.map(v => v[0])), x1 = Math.max(...q.map(v => v[0])), y0 = Math.min(...q.map(v => v[1])), y1 = Math.max(...q.map(v => v[1]));
    avoid.push({ x: x0, y: y0, w: x1 - x0, h: y1 - y0 });
  }
  // a panel at the right (on a phone, its sheet at the bottom) is the edge of the room labels have: none goes under it,
  // and one that must show is set beside it
  const E = LAB.edge, LW = E && !SMALL ? Math.min(W, E.left - 6) : W, LH = E && SMALL ? Math.min(H, E.top - 6) : H;
  const capBase = small ? 4 : ({ hypotheses: 8, execution: 12, mastery: 9 }[S.form] || 6), more = { far: 1, mid: 2, near: 3 }[zl];
  const cap = Math.max(small ? capBase + (more - 1) : Math.min(24, capBase * more), GATHER.on ? Math.min(GATHER.n, small ? 6 : 16) : 0), zoneCap = zl === "far" ? (small ? 12 : 40) : zl === "mid" ? 6 : 12;
  const placed = layoutLabels(items, { W: LW, H: LH, cap, zoneCap, avoid, prev: LAB.prev });
  LAB.prev = new Set(placed.keys());
  let html = "";
  if (keyed) {
    html += `<div class="key" style="top:${Math.round(LAB.keyTop)}px">${EDGE_GROUPS.map(g => `<div><i style="background:rgb(${g.color.map(v => Math.round(v * 255)).join(",")})"></i>${esc(g.name)}</div>`).join("")}</div>`;
  }
  for (const [key, b] of placed) html += meta.get(key).replace("%X", Math.round(b.x)).replace("%Y", Math.round(b.y));
  if (html !== LAB.html) { labelsEl.innerHTML = html; LAB.html = html; }
}
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const trunc = (s, n) => (s = String(s || "")).length > n ? s.slice(0, n - 1) + "…" : s;

// ------------------------------------------------------------------ HUD
// What every visual property of a record means, said once, in the words of what the person sees. Each clause is the
// code: colour by kind (the buttons above), entitySize, the shader's boost from activation and search, entityColor's tints.
const READING = "A point's colour is its kind, and its size how many relations it has. Brighter and larger: close to your "
  + "search or thought, or in use now. Amber: against, or failed. Dimmed: replaced, retracted or closed. Whiter: held, "
  + "verified, mastered or succeeded. Blue‑green: running.";   // (a hyphen that does not break the colour's name)
function legend() {
  const m = S.model, counts = {};
  m.entities.forEach(e => counts[e.kind] = (counts[e.kind] || 0) + 1);
  $("#legend").innerHTML = m.kindList.map(k => {
    const c = css(entityColor({ kind: k, status: "", weight: 1 }, S.palette));
    return `<button data-kind="${k}" class="${S.hiddenKinds.has(k) ? "off" : ""}" title="show or hide"><i style="background:${c}"></i>${esc(KIND_NAME[k] || k)} <span class="n">${counts[k]}</span></button>`;
  }).join("") + (() => {                                  // how to read a point, and what a line is: a recorded fact, or not
    const n = m.links.filter(l => l.how).length;
    return `<div class="reading">${READING}</div>`
      + `<div class="solid-dashed">Lines: solid, a relation ALTER recorded; dashed, a model's suggestion or ALTER's own check (${n} of ${m.links.length}).</div>`;
  })();
  $("#legend").querySelectorAll("button").forEach(b => b.onclick = () => {
    const k = b.dataset.kind; S.hiddenKinds.has(k) ? S.hiddenKinds.delete(k) : S.hiddenKinds.add(k);
    legend(); updateState();
  });
  $("#legenddots").innerHTML = m.kindList.map(k => `<i class="${S.hiddenKinds.has(k) ? "off" : ""}" style="background:${css(entityColor({ kind: k, status: "", weight: 1 }, S.palette))}"></i>`).join("");
  $("#legendtoggle").firstElementChild.textContent = `Records · ${m.kindList.length} kinds`;
}
function setLegend(open, remember = true) {
  $("#legendwrap").classList.toggle("open", open); $("#legendtoggle").setAttribute("aria-expanded", String(open));
  if (remember) localSet("mayank.legend", open ? "open" : "closed");
}
function countsLine() {                              // the instruments' numbers are for the architect
  const f = S.field, c = f.links.filter(l => l.rel === "contradicts").length;
  $("#counts").textContent = depth() === "human" ? `${f.entities.length} records`
    : depth() === "cognitive" ? `${f.entities.length} records · ${f.links.length} relations · ${c} contradiction${c === 1 ? "" : "s"}`
    : `${f.entities.length} entities · ${f.links.length} relations · ${N_SUB.toLocaleString()} structure points`
      + (f.omitted ? ` · ${f.omitted} older left out` : "") + ` · ${c} contradictions`;
}
function counts() {
  const f = S.field;
  countsLine();
  const bad = f.sources.filter(s => s.error);
  if (bad.length) toast(`Could not read: ${bad.map(s => `${s.name} (${s.error})`).join("; ")}. The server log has the details.`, 9000);
  const demo = $("#demo");
  if (PRIVATE) {
    demo.style.display = "block"; demo.classList.add("private"); demo.setAttribute("role", "status");
    demo.innerHTML = `${SMALL ? "Private demo · made-up records" : "Private demonstration · made-up records · nothing of yours is shown or sent"} · <button id="privend" title="back to your own records">end</button>`;
    $("#privend").onclick = () => { try { sessionStorage.removeItem("mayank.private"); } catch (_) {} location.replace(location.pathname + "?private=0"); };
  } else if (STATIC) { demo.style.display = "block"; demo.textContent = SMALL ? "Demo · made-up data · read-only" : "Demonstration snapshot · made-up data · read-only"; }
  else if (f.demo) { demo.style.display = "block"; demo.textContent = SMALL ? `Sample data · ${f.demo} of ${f.entities.length} are samples` : `Sample data · ${f.demo} of ${f.entities.length} records are samples, not yours`; demo.title = "Made by scripts/mayank_demo.py. Real work with ALTER adds records of your own beside them."; }
  else demo.style.display = "none";
  $("#privgrp").hidden = !!STATIC;                // only the app has records of its own to keep off the screen
  $("#privbtn").onclick = () => { try { sessionStorage.setItem("mayank.private", "on"); } catch (_) {} location.replace(location.pathname + "?private=1"); };
}
function buildChrome() {
  setLegend(localGet("mayank.legend", "closed") === "open", false);
  $("#legendtoggle").onclick = () => setLegend(!$("#legendwrap").classList.contains("open"));
  $("#forms").innerHTML = FORMS.map((f, i) => `<button data-form="${f}">${f}<span class="k">${(i + 1) % 10}</span></button>`).join("");   // the tenth is 0
  $("#forms").querySelectorAll("button").forEach(b => b.onclick = () => { stopStory(); setForm(b.dataset.form); chooseForm(b.dataset.form); hintOnce("form", "The same records, arranged another way. Keys 1 to 0 switch between the ten forms."); });
  $("#palettes").innerHTML = Object.keys(PALETTES).map(p => `<button data-p="${p}" class="${p === S.palette ? "on" : ""}">${p}</button>`).join("");
  $("#palettes").querySelectorAll("button").forEach(b => b.onclick = () => {
    S.palette = b.dataset.p; localSet("mayank.palette", S.palette);
    $("#palettes").querySelectorAll("button").forEach(x => x.classList.toggle("on", x === b)); recolor();
  });
  $("#smaller").onclick = () => R.scale = Math.max(0.4, R.scale / 1.2);
  $("#larger").onclick = () => R.scale = Math.min(3, R.scale * 1.2);
  $("#light").onclick = () => { R.light = R.light > 0.9 ? 0.55 : 1; $("#light").textContent = `light: ${R.light > 0.9 ? "full" : "dim"}`; };
  $("#reset").onclick = () => { const f = frameFor(S.form); R.camera.frame(f[0], f[1], f[2], f[3], 1400); };
  $("#putback").onclick = putBack;
  $("#duebtn").onclick = () => {   // the oldest date first; again for the next
    if (!S.dueList || !S.dueList.length) return;
    const at = S.dueList.indexOf(S.selected);
    select(S.dueList[(at + 1) % S.dueList.length], { fly: true });
  };
  $("#depthrow").querySelectorAll("button").forEach(b => { b.onclick = () => { localSet("mayank.depth", b.dataset.d); applyDepth(); toast(`Depth: ${b.dataset.d}`, 1600); }; });
  $("#amprow").querySelectorAll("button").forEach(b => { b.onclick = () => { localSet("mayank.amplify", b.dataset.amp); applyAmp();
    toast(b.dataset.amp === "on" ? "Let me think first: you answer a typed question, then MAYANK" : "MAYANK answers at once", 2400); }; });
  applyAmp();
  applyDepth(false);
  $("#handsbtn").onclick = () => setHands(!XR.hands);
  $("#tourbtn").onclick = startTour;
  const speedLabel = () => { $("#handspeed").textContent = `hands: ${handSpeed()}`; };
  $("#handspeed").onclick = () => {             // precision, natural, cinematic, round again
    const order = Object.keys(HAND_SPEED), next = order[(order.indexOf(handSpeed()) + 1) % order.length];
    localSet("mayank.handSpeed", next); speedLabel(); toast(`Camera hands: ${next}`, 1800);
  };
  speedLabel();
  const headLabel = () => { $("#headbtn").textContent = `head view: ${headWanted() ? "on" : "off"}`; };
  $("#headbtn").onclick = async () => {         // head-coupled perspective: needs the camera; off at once
    const on = !headWanted(); localSet("mayank.headParallax", on ? "on" : "off"); headLabel();
    if (!on) { await CAM.hands.setHead(false); toast("Head view off", 1800); return; }
    if (!CAM.hands.on) { toggleCamera(); return; }            // consent first; it turns on with the camera
    await CAM.hands.setHead(true); toast("Head view on: sit as you normally do for a second while it finds your rest", 3600);
  };
  headLabel();
  // tune hands: the profile, a slider per kind of move and per engine setting, the hand that points, spin and the lens
  const tuneSave = patch => { localSet("mayank.handsTune", JSON.stringify({ ...handsTune(), ...patch })); applyTune(); tuneShow(); };
  const tuneShow = () => {
    const T = handsTune();
    $("#tune-profile").querySelectorAll("button").forEach(b => b.classList.toggle("on", b.dataset.p === handSpeed()));
    $("#tune-hand").querySelectorAll("button").forEach(b => b.classList.toggle("on", b.dataset.h === T.hand));
    $("#tune-spin").setAttribute("aria-pressed", String(T.spin)); $("#tune-lens").setAttribute("aria-pressed", String(T.lens));
    $("#tune-stark").setAttribute("aria-pressed", String(STARK.on)); $("#tune-sound").setAttribute("aria-pressed", String(STARK.sound));
    for (const [k, , lo, hi] of [...TUNE_AXES, ...TUNE_ENGINE]) {
      const el = $(`#tune-sliders input[data-k="${k}"]`); if (!el) continue;
      el.value = String(T[k]); el.nextElementSibling.textContent = k === "smooth" ? `${Math.round(100 * T[k])}%` : `${T[k].toFixed(2)}×`;
    }
  };
  $("#tune-sliders").innerHTML = [...TUNE_ENGINE, ...TUNE_AXES].map(([k, label, lo, hi]) =>
    `<label class="tn"><span>${label}</span><input type="range" data-k="${k}" min="${lo}" max="${hi}" step="0.05" aria-label="${label}"><output></output></label>`).join("");
  $("#tune-sliders").querySelectorAll("input").forEach(el => { el.oninput = () => tuneSave({ [el.dataset.k]: Number(el.value) }); });
  $("#tune-profile").querySelectorAll("button").forEach(b => { b.onclick = () => { localSet("mayank.handSpeed", b.dataset.p); speedLabel(); tuneShow(); }; });
  $("#tune-hand").querySelectorAll("button").forEach(b => { b.onclick = () => tuneSave({ hand: b.dataset.h }); });
  $("#tune-spin").onclick = () => tuneSave({ spin: !handsTune().spin });
  $("#tune-lens").onclick = () => tuneSave({ lens: !handsTune().lens });
  $("#tune-stark").onclick = () => { STARK.on = !STARK.on; localSet("mayank.stark", STARK.on ? "on" : "off"); tuneShow(); };
  $("#tune-sound").onclick = () => { STARK.sound = !STARK.sound; localSet("mayank.starkSound", STARK.sound ? "on" : "off"); tuneShow(); };
  $("#tune-reset").onclick = () => { localSet("mayank.handsTune", "{}"); localSet("mayank.handSpeed", "natural"); speedLabel(); applyTune(); tuneShow(); toast("Camera hands: back to the defaults", 1800); };
  const tuneOpen = open => { $("#tune").classList.toggle("show", open); $("#tunebtn").setAttribute("aria-expanded", String(open)); if (open) tuneShow(); };
  $("#tunebtn").onclick = () => tuneOpen(!$("#tune").classList.contains("show"));
  $("#tune-close").onclick = () => tuneOpen(false);
  applyTune();
  $("#handrec").onclick = () => {               // record what the tracker sees, to replay exactly later
    if (!CAM.hands.on) { toast("Turn camera hands on first (C)", 2400); return; }
    if (!CAM.hands.rec) { CAM.hands.record(true); $("#handrec").textContent = "stop recording"; toast("Recording hands: move as you normally would", 2600); return; }
    const out = CAM.hands.record(false), n = out.frames.length;
    $("#handrec").textContent = "record hands";
    const url = URL.createObjectURL(new Blob([JSON.stringify(out)], { type: "application/json" }));
    const link = document.createElement("a"); link.href = url; link.download = `mayank-hands-${Date.now()}.json`; link.click();
    setTimeout(() => URL.revokeObjectURL(url), 4000);
    toast(`Saved ${n} frames to your downloads: hand positions only, no video`, 4200);
  };
  $("#vrbtn").onclick = () => setImmersive(!R.immersive);
  $("#tlbtn").onclick = toggleTimelapse; $("#talkbtn").onclick = toggleTalk; $("#cambtn").onclick = toggleCamera;
  $("#agentsbtn").onclick = () => toggleKernel();
  $("#weeksbtn").onclick = () => { setMore(false); toggleWeeks(); };
  renderPlaces();
  $("#helpbtn").onclick = help; $("#morebtn").onclick = () => setMore(!$("#morepanel").classList.contains("show"));
  document.addEventListener("pointerdown", e => { if ($("#morepanel").classList.contains("show") && !e.target.closest("#perf")) setMore(false); });
}
function setMore(on) { $("#morepanel").classList.toggle("show", on); $("#morebtn").setAttribute("aria-expanded", String(on)); }

// ------------------------------------------------------------------ selection and inspector
function select(i, { fly = false } = {}) {
  if (i < 0 && TRY.on) tryRestore(true);      // a visitor's what-if lasts while its panel is open
  if (i < 0) document.body.classList.remove("turn");   // the visitor's turn ends with its panel
  S.selected = i; S.trail = new Set(); S.path = [];
  if (i >= 0) { S.trail = foundations(i).nodes; S.act[i] = 1; if (TRY.on) for (const j of TRY.on.P.idx) S.trail.add(j); }
  buildLines(); updateState(); inspector();
  if (fly && i >= 0) flyTo(i, Math.min(R.camera.radius, 1.6));   // after the panel has taken its place, into what it leaves open
}

function foundations(i, depth = 4) {
  // what a record rests on: evidence, support and provenance, followed backwards
  const m = S.model, nodes = new Set([i]), tree = [];
  const back = new Set(["evidence", "supports", "derived_from", "informed", "ran_for", "tests", "produced", "revises", "serves", "depends_on"]);
  const walk = (j, d, into) => {
    if (d >= depth) return;
    for (const l of m.inn[j]) {
      if (!back.has(l.rel) || nodes.has(l.ai)) continue;
      nodes.add(l.ai); const child = { i: l.ai, rel: l.rel, kids: [] }; into.push(child); walk(l.ai, d + 1, child.kids);
    }
    for (const l of m.out[j]) {
      if (!["depends_on", "revises", "derived_from", "rests_on"].includes(l.rel) || nodes.has(l.bi)) continue;
      nodes.add(l.bi); const child = { i: l.bi, rel: l.rel, kids: [] }; into.push(child); walk(l.bi, d + 1, child.kids);
    }
  };
  walk(i, 0, tree);
  return { nodes, tree };
}

function rel(i, name, how = null) {
  const e = S.model.entities[i], c = css(entityColor(e, S.palette)), tag = how ? `<span class="how">${esc(HOW_WORDS[how] || how)}</span>` : "";
  return `<div class="rel${how ? " judged" : ""}" data-i="${i}"><span class="rn">${esc(name)}</span><i style="background:${c}"></i><span>${esc(trunc(e.label, 64))}</span>${tag}</div>`;
}
// Relations in plain words, outgoing and incoming; and what one is when it is not a recorded fact
const REL_PLAIN = {
  part_of: ["part of", "has as a part"], contradicts: ["argues against", "argued against by"], supports: ["supports", "supported by"],
  informed: ["informed", "informed by"], links_to: ["links to", "linked from"], tests: ["tests", "tested by"],
  follows: ["comes after", "comes before"], rests_on: ["rests on", "holds up"], ran_for: ["ran for", "had run for it"],
  evidence: ["evidence for", "evidence"], depends_on: ["depends on", "needed by"], serves: ["serves", "served by"],
  served_by: ["answered by", "answered"], used: ["used", "used by"], produced: ["produced", "produced by"],
  supersedes: ["replaces", "replaced by"], derived_from: ["derived from", "source of"], revises: ["revises", "revised by"],
  interrogates: ["examines", "examined by"], debates: ["debates", "debated in"],
};
const relPhrase = (r, incoming = false) => (REL_PLAIN[r] || [r.replace(/_/g, " "), `← ${r.replace(/_/g, " ")}`])[incoming ? 1 : 0];
const HOW_WORDS = { inferred: "a model's suggestion", detected: "found by ALTER's check" };
// Why a record is here, in plain words, from what is recorded about it: where it came from, where it sits in this form
// and why, why it stands out now, what holds it up, and which of its relations are not recorded facts.
const REGION_HOLDS = { head: "memory, skills and hypotheses", torso: "projects, goals, plans and decisions",
                       arms: "runs, agents and tasks", legs: "claims, evidence and requests" };
function sourceWords(s) {   // where a record came from, for a person; the architect depth shows the raw source
  s = String(s).trim();
  if (/^mock:/.test(s)) return "written by a built-in stand-in";
  if (/^demo\b/.test(s)) return "made-up sample";
  if (s === "user" || s === "stated by the person") return "stated by you";
  if (s === "vault") return "from your notes folder";
  if (s === "git") return "from git history";
  return `from ${trunc(s, 34)}`;
}
function originOf(e) {
  const s = (e.source || "").trim(), m = e.meta || {};
  if (s === "user" || s === "stated by the person") return "You recorded this.";
  if (s === "vault") return `From your notes folder${m.path ? ` (${m.path})` : ""}.`;
  if (s === "git") return "From the project's git history.";
  if (s === "third eye") return "A source a run cited as evidence.";
  if (/^demo\b/.test(s)) return "Made up for this demonstration; no model was called.";
  if (/^mock:/.test(s)) return "Written by a built-in stand-in, not a real AI model.";
  if (s) return `Written by a model (${s}): a model's work, not a recorded fact.`;
  return "Recorded by ALTER as it worked.";
}
function placeOf(e) {
  const k = (KIND_NAME[e.kind] || e.kind).toLowerCase();
  return ({
    human: () => (REGION_HOLDS[e.region] ? `In the ${e.region} of the figure, with ${REGION_HOLDS[e.region]}.` : "In the figure, by its kind."),
    constellation: () => "Near records that mean similar things: its place comes from what its text means.",
    network: () => "Pulled toward the records it is related to.",
    timeline: () => (e.t ? `At ${new Date(e.t).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" })}, in the lane of its kind.` : "In the lane of its kind; it has no date."),
    grid: () => `In the ${k} row${e.status ? `, ${e.status} column` : ""}.`,
    execution: () => "In the chain of what was given, what ran, and what came of it.",
    hypotheses: () => (e.meta?.belief?.effective != null ? `Its height is how sure you are: ${Math.round(100 * e.meta.belief.effective)}%.` : "Placed by the claim it relates to."),
    mastery: () => (e.kind === "skill" ? "Its height is how much of it is learned, from unassisted checks only." : "Placed by the skill it relates to."),
    intention: () => "On the way to the outcome it serves, one recorded relation per step.",
    you: () => "On the spoke of what it says about you.",
  }[S.form] || (() => ""))();
}
function whyHere(i) {
  const m = S.model, e = m.entities[i], lines = [];
  lines.push(["came from", `${originOf(e)}${e.t ? ` ${when(e.t).replace(/^./, c => c.toUpperCase())}.` : ""}`]);
  const place = placeOf(e); if (place) lines.push(["sits", place]);
  const now = [];
  if (S.search.has(i)) now.push($("#intent").classList.contains("show") ? "it is close to your thought" : "it is close to your search");
  if (TRY.on && TRY.on.P.idx.includes(i)) now.push("the what-if moved it");
  if ((S.answerSent || []).includes(e.id)) now.push("the last answer drew on it");
  if (now.length) lines.push(["lit", `Because ${now.join(", and ")}.`]);
  const below = foundations(i).nodes.size - 1, above = m.inn[i].filter(l => l.rel === "rests_on").length
    + m.out[i].filter(l => l.rel === "supports" || l.rel === "evidence").length;
  lines.push(["holds", below || above ? `It rests on ${below} record${below === 1 ? "" : "s"}${above ? `, and holds up ${above}` : ""}.` : "Nothing recorded holds it up, and nothing rests on it."]);
  const all = [...m.out[i], ...m.inn[i]], inf = all.filter(l => l.how === "inferred").length, det = all.filter(l => l.how === "detected").length;
  if (inf || det) lines.push(["judged", `Of its ${all.length} relations, ${[inf && `${inf} ${inf === 1 ? "is a model's suggestion" : "are a model's suggestions"}`, det && `${det} found by ALTER's check`].filter(Boolean).join(", and ")}${e.demo ? " (here made up, like everything in this demonstration)" : ""}; dashed in the field, and marked below.`]);
  return `<div class="sect why"><span class="caps">why it's here</span>${lines.map(([k, v]) => `<div class="wl" data-k="${k}">${esc(v)}</div>`).join("")}</div>`;
}
function when(t) {
  if (!t) return "";
  const d = (Date.now() - Date.parse(t)) / 1000;
  if (isNaN(d)) return t;
  if (STATIC) return `${new Date(t).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" })} (made-up date)`;   // a demonstration has no "now"
  if (d < 90) return "just now"; if (d < 5400) return `${Math.round(d / 60)} min ago`;
  if (d < 129600) return `${Math.round(d / 3600)} h ago`; return new Date(t).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
}

function focusKey(el) {   // how to find the focused control again after the inspector is redrawn
  if (!el || !el.closest || !el.closest("#inspector")) return null;
  if (el.id) return `#${el.id}`;
  for (const a of ["data-acc", "data-rej", "data-rm", "data-out", "data-str", "data-wi"]) if (el.hasAttribute(a)) return `[${a}="${CSS.escape(el.getAttribute(a))}"]`;
  return null;
}
function inspector() {
  const el = $("#inspector"), i = S.selected;
  $("#formnote").style.visibility = i < 0 ? "visible" : "hidden";  // the inspector takes its place
  if (i < 0) { el.classList.remove("show"); return; }
  const m0 = S.model, same = S.inspected === m0.entities[i].id;   // the same record, redrawn (a refresh, an action)
  const refocus = same ? focusKey(document.activeElement) : null, scrolled = same ? el.scrollTop : 0;
  const typed = same ? [...el.querySelectorAll("input[id], select[id], textarea")].map(x => [x.id ? `#${x.id}` : "textarea", x.value]) : [];
  S.inspected = m0.entities[i].id;
  const m = S.model, e = m.entities[i], meta = e.meta || {};
  const proj = e.project != null && m.byId.has(e.project) ? m.entities[m.byId.get(e.project)].label : null;
  let h = `<button class="x" id="close" aria-label="Close (Esc)">×</button>
    <span class="caps"><i style="display:inline-block;width:7px;height:7px;border-radius:50%;background:${css(entityColor(e, S.palette))};margin-right:8px"></i>${esc(KIND_NAME[e.kind] || e.kind)}${e.status ? " · " + esc(e.status) : ""}</span>
    <h2>${esc(e.label)}</h2>
    <div class="meta">${e.t ? `<span>${esc(when(e.t))}</span>` : ""}${proj ? `<span>in <b>${esc(trunc(proj, 40))}</b></span>` : ""}${e.source && !(e.demo && depth() !== "architect") ? `<span>${depth() === "architect" ? `source <b>${esc(trunc(e.source, 40))}</b>` : esc(sourceWords(e.source))}</span>` : ""}${e.demo ? `<span style="color:var(--copper)">${depth() === "architect" ? "demonstration record" : "sample record"}</span>` : ""}</div>`;
  if (e.text && e.text !== e.label) h += e.kind === "exchange"   // a model's answer, with the prompt it was built from: kept out of the way
    ? `<details class="body said"><summary>what the model answered${/^\s*\[mock model\]/i.test(e.text) ? " (a stand-in, not a real model)" : ""}</summary>${esc(e.text)}</details>`
    : `<div class="body">${esc(e.text)}</div>`;
  h += whyHere(i);
  h += kindDetail(e, meta);
  if (BELIEF_KINDS.has(e.kind)) h += `<section class="belief" id="beliefbox" aria-label="Your belief"></section>`;
  h += `<div class="acts" id="acts"></div>`;
  // relations
  const groups = {};
  m.out[i].forEach(l => (groups[l.rel] = groups[l.rel] || []).push([l.bi, relPhrase(l.rel), l.how]));
  m.inn[i].forEach(l => (groups["← " + l.rel] = groups["← " + l.rel] || []).push([l.ai, relPhrase(l.rel, true), l.how]));
  const relHtml = Object.values(groups).flat().slice(0, 40).map(([j, n, how]) => rel(j, n, how)).join("");
  if (relHtml) h += `<div class="sect"><span class="caps">relations</span>${relHtml}</div>`;
  const f = foundations(i);
  if (f.tree.length) {
    const draw = (nodes) => nodes.map(n => rel(n.i, relPhrase(n.rel)) + (n.kids.length ? `<div class="trail">${draw(n.kids)}</div>` : "")).join("");
    h += `<div class="sect"><span class="caps">what this rests on</span><div class="trail">${draw(f.tree)}</div></div>`;
  }
  if (S.path.length > 1) h += `<div class="sect"><span class="caps">path between the two</span>${S.path.map(j => rel(j, "→")).join("")}</div>`;
  h += `<div class="note mono">${esc(e.id)}</div>`;
  el.innerHTML = h; el.classList.add("show");
  el.querySelectorAll(".rel").forEach(r => r.onclick = () => select(+r.dataset.i, { fly: true }));
  $("#close").onclick = () => select(-1);
  $("#close").setAttribute("aria-label", "Close the inspector");
  if ($("#beliefbox")) beliefPanel(e, $("#beliefbox"));
  actions(e, $("#acts"));
  for (const [sel, v] of typed) {          // what you were typing or choosing survives a redraw
    const x = el.querySelector(sel);
    if (x && x.value !== v && (x.tagName !== "SELECT" || [...x.options].some(o => o.value === v))) { x.value = v; if (x.id === "b-conf") x.dispatchEvent(new Event("input")); }
  }
  el.scrollTop = scrolled;
  const tryit = STATIC && el.querySelector(".tryit");    // the static demo: the visitor's turn in view, on a new record or a phone's small panel
  const turned = S.inspTry !== !!TRY.on; S.inspTry = !!TRY.on;    // a what-if began or ended
  if (tryit && TRY.on && SMALL) tryit.scrollIntoView({ block: "start" });
  else if (tryit && same && turned) tryit.scrollIntoView({ block: "nearest" });   // a what-if began here; a new record opens at its title (scrolled = 0)
  if (refocus) { const back = el.querySelector(refocus) || $("#beliefbox"); if (back) { if (!back.hasAttribute("tabindex") && back.id === "beliefbox") back.tabIndex = -1; back.focus({ preventScroll: true }); } }
}

function kindDetail(e, meta) {
  const bar = (p, label) => `<div class="sect"><span class="caps">${label}</span><div class="mono" style="color:var(--ink2)">${Math.round(p * 100)}%</div><div class="bar"><div style="width:${p * 100}%"></div></div></div>`;
  let h = "";
  if (e.kind === "hypothesis") {
    if (meta.p_claim_holds != null) h += bar(meta.p_claim_holds, "the model's own guess that this holds: not your number, and not a measurement");
    if (meta.revises && S.model.byId.has(meta.revises)) {
      const old = S.model.entities[S.model.byId.get(meta.revises)];
      const p0 = old.meta.p_claim_holds;
      h += `<div class="note">Revised after your evidence${p0 != null && meta.p_claim_holds != null ? `: ${Math.round(p0 * 100)}% → ${Math.round(meta.p_claim_holds * 100)}%` : ""}.</div>`;
      if (meta.evidence_offered) h += `<div class="body">“${esc(meta.evidence_offered.replace("[demo] ", ""))}”</div>`;
    }
    if (meta.what_would_change_my_mind) h += `<div class="sect"><span class="caps">what would change its mind</span><div class="body">${esc(meta.what_would_change_my_mind)}</div></div>`;
  } else if (e.kind === "skill") {
    h += bar(meta.p_mastery || 0, "mastery (unassisted checks only)");
    const u = meta.unassisted || {}, as = meta.assisted || {}, rv = meta.review;
    h += `<div class="meta">${u.n ? `<span>unassisted <b>${u.correct}/${u.n}</b></span>` : ""}${as.n ? `<span>assisted <b>${as.correct}/${as.n}</b> (not counted)</span>` : ""}${meta.trend && meta.trend !== "not enough evidence" ? `<span>trend <b>${esc(meta.trend)}</b></span>` : ""}</div>`;
    if (rv && rv.due) h += `<div class="note">Next unassisted check ${Date.parse(rv.due) <= Date.now() ? "<b>is due now</b>" : "due " + esc(when(rv.due).replace(" ago", " from now"))}. ${esc(rv.reason || "")}</div>`;
    h += `<div class="note">${generatorFor(e.label) ? "MAYANK can test this itself: it writes the question, computes the answer and shows the working only after you answer." : "MAYANK has no generator for this skill yet: answer a check elsewhere, then record it honestly."}</div>`;
  } else if (e.kind === "task") {
    h += `<div class="meta"><span>tool <b>${esc(meta.tool)}</b></span><span>risk <b>${esc(meta.risk)}</b></span>${meta.exit_code != null ? `<span>exit <b>${meta.exit_code}</b></span>` : ""}${meta.duration_ms ? `<span><b>${Math.round(meta.duration_ms)}</b> ms</span>` : ""}<span>by <b>${esc(meta.requested_by)}</b></span></div>`;
    if (meta.reason) h += `<div class="note">${esc(meta.reason)}</div>`;
    const tr = meta.trace || {};
    if (Object.keys(tr).length) {
      h += `<div class="sect"><span class="caps">what it actually did</span>`;
      if (tr.argv) h += `<div class="mono" style="color:var(--ink2)">$ ${esc(tr.argv.join(" "))} → exit ${esc(tr.exit_code)}${tr.timed_out ? " (timed out)" : ""}</div>`;
      if (tr.confinement) h += `<div class="note">${tr.confinement.verified ? `ran in a verified ${esc(tr.confinement.backend)} sandbox, network ${esc(tr.confinement.network)}` : "ran on this machine, unconfined (receipt: verified false)"}</div>`;
      if (tr.path) h += `<div class="mono" style="color:var(--ink2)">${tr.created ? "created" : "wrote"} ${esc(tr.path)} · ${esc(tr.bytes)} bytes${tr.sha256_after ? ` · sha256 ${esc(tr.sha256_after.slice(0, 12))}…` : ""}</div>`;
      if (tr.stdout_tail) h += `<pre class="mono trace">${esc(tr.stdout_tail)}</pre>`;
      if (tr.stderr_tail) h += `<pre class="mono trace err">${esc(tr.stderr_tail)}</pre>`;
      h += `</div>`;
    }
  } else if (e.kind === "memory") {
    h += `<div class="meta"><span>trust <b>${esc(meta.trust)}</b></span><span>sensitivity <b>${esc(meta.sensitivity)}</b></span>${meta.pinned ? "<span><b>pinned</b></span>" : ""}</div>`;
    const against = S.model.out[S.selected].concat(S.model.inn[S.selected]).filter(l => l.rel === "contradicts");
    if (against.length) h += `<div class="note" style="color:var(--rose)">In conflict with ${against.length} other record${against.length > 1 ? "s" : ""}: neither wins until you settle it (confirm one, retract the other).</div>`;
  } else if (e.kind === "assumption") {
    h += `<div class="meta"><span>load-bearing <b>${esc(meta.load_bearing)}</b></span></div>`;
  } else if (e.kind === "goal") {
    h += `<div class="meta">${meta.verdict ? `<span>verdict <b>${esc(meta.verdict)}</b></span>` : ""}${meta.model ? `<span>model <b>${esc(meta.model)}</b></span>` : ""}${meta.turns != null ? `<span><b>${meta.turns}</b> turns</span>` : ""}${meta.checkpoints ? `<span><b>${meta.checkpoints}</b> checkpoints</span>` : ""}${meta.cost_usd != null ? `<span><b>$${(+meta.cost_usd).toFixed(4)}</b></span>` : ""}</div>`;
    if (meta.verification && meta.verification.line) h += `<div class="note">${esc(meta.verification.line)}</div>`;
  } else if (e.kind === "claim") {
    const a = meta.assessments || [];
    if (a.length) h += `<div class="note">${a.map(x => esc(`${x.verdict} (${x.by || "?"})`)).join(" · ")}</div>`;
  } else if (e.kind === "run") {
    if (meta.usage) h += `<div class="meta"><span><b>${meta.usage.steps}</b> steps</span><span><b>${meta.usage.tool_calls}</b> tool calls</span>${meta.steers ? `<span><b>${meta.steers}</b> steers</span>` : ""}</div>`;
    if (meta.events && meta.events.length) h += `<div class="sect"><span class="caps">what happened</span>${meta.events.map(ev => `<div class="mono" style="color:var(--ink2)">${esc(when(ev.at))} · ${esc(ev.type)}${ev.reason ? ` · ${esc(ev.reason)}` : ""}</div>`).join("")}</div>`;
    const v = meta.verification || {};
    if (Object.keys(v).length) h += `<div class="note">artifacts current: <b>${v.artifacts_current ? "yes" : "no"}</b> · tests after writes: <b>${v.tests_after_writes ? "yes" : "no"}</b>${v.scope ? ` · ${esc(v.scope)}` : ""}</div>`;
  } else if (e.kind === "agent") {
    h += `<div class="meta"><span>role <b>${esc(meta.role)}</b></span>${(meta.artifacts || []).length ? `<span>makes <b>${esc(meta.artifacts.join(", "))}</b></span>` : ""}${meta.require_tests ? "<span>must pass tests</span>" : ""}</div>`;
    for (const at of meta.attempts || []) h += `<div class="note">attempt: <b>${esc(at.status)}</b>${at.pending ? ` · ${at.pending} waiting for you` : ""}${at.problems.length ? ` · ${esc(at.problems.join("; "))}` : ""}</div>`;
  } else if (e.kind === "debate") {
    if (meta.p_claim_holds != null) h += bar(meta.p_claim_holds, meta.p_label || "estimate");
    h += `<div class="meta"><span><b>${meta.turns}</b> turns</span>${(meta.models || []).length ? `<span>${esc(meta.models.map(m => m || "ALTER's choice").join(" vs "))}</span>` : ""}</div>`;
    const args = S.model.inn[S.selected].filter(l => l.rel === "supports" || l.rel === "contradicts").map(l => S.model.entities[l.ai]);
    args.sort((x, y) => (x.meta.round - y.meta.round) || (x.meta.side === "for" ? -1 : 1));
    if (args.length) h += `<div class="sect"><span class="caps">the debate</span>${args.map(x => `<div class="note"><b style="color:${x.meta.side === "for" ? "var(--copper)" : "var(--rose)"}">${esc(x.meta.side.toUpperCase())}</b> · ${esc(x.meta.model || "")}${x.meta.p != null ? ` · est. ${Math.round(x.meta.p * 100)}%` : ""}</div><div class="body">${esc(x.text)}</div>`).join("")}</div>`;
  } else if (e.kind === "argument") {
    h += `<div class="meta"><span>side <b>${esc(meta.side)}</b></span><span>round <b>${meta.round}</b></span>${meta.model ? `<span>${esc(meta.model)}</span>` : ""}${meta.p != null ? `<span>its estimate <b>${Math.round(meta.p * 100)}%</b></span>` : ""}</div>`;
  } else if (e.kind === "knowledge") {
    h += `<div class="meta">${meta.area ? `<span>in <b>${esc(meta.area)}</b></span>` : ""}<span><b>${meta.backlinks || 0}</b> notes link here</span>${(meta.tags || []).length ? `<span>${esc(meta.tags.map(t => "#" + t).join(" "))}</span>` : ""}</div>`;
    h += `<div class="note">${meta.downloaded === false ? "Still in iCloud: `alter vault download` brings it to this machine." : "From your vault, shown on this machine only. Whether ALTER may send vault notes to a model is a separate setting (alter config vault)."}</div>`;
  } else if (e.kind === "commit") {
    h += `<div class="meta"><span>commit <b>${esc(meta.sha)}</b></span><span>in <b>${esc(meta.repo)}</b></span></div>`;
  } else if (e.kind === "model") {
    const served = S.model.inn[S.selected].filter(l => l.rel === "served_by" || l.rel === "used").length;
    h += `<div class="meta"><span>provider <b>${esc(meta.provider)}</b></span><span>used for <b>${served}</b> record${served === 1 ? "" : "s"} here</span></div>`;
  } else if (e.kind === "exchange") {
    h += `<div class="meta">${meta.model ? `<span>model <b>${esc(meta.model)}</b></span>` : ""}${meta.cost_usd != null ? `<span><b>$${(+meta.cost_usd).toFixed(4)}</b></span>` : ""}<span><b>${meta.context_items}</b> context items</span></div>`;
  }
  return h;
}

function btn(label, fn, cls = "") { const b = document.createElement("button"); b.textContent = label; b.className = cls; b.onclick = fn; return b; }
async function act(desc, fn) {
  try { const r = await fn(); toast(desc); scheduleRefresh(200); return r; }
  catch (err) { toast(`${desc.split(":")[0]} failed: ${err.message}`, 7000); }
}

// ------------------------------------------------------------------ undo, and the second click
// What can be taken back offers to be: its toast carries an undo, and Cmd-Z (Ctrl+Z) takes back the last, up to ten, in
// order. An undo is the action's own inverse, offered only where it puts back exactly what was there, and it is an
// ordinary call recorded like any other, so the history keeps both. What cannot be taken back says so before it acts:
// its button asks for a second click, within four seconds.
const MODKEY = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent) ? "⌘" : "Ctrl+";
const UNDO = [];
function toastUndo(msg, ms = 9000) {
  const t = $("#toast");
  t.innerHTML = `${esc(msg)} <button class="undo" type="button">undo (${MODKEY}Z)</button>`;
  t.querySelector("button.undo").onclick = () => undoLast();
  toastShow(t, ms);
}
function canUndo(label, inverse, msg = label) {
  UNDO.push({ label, inverse }); if (UNDO.length > 10) UNDO.shift();
  toastUndo(msg);
}
async function undoLast() {
  const u = UNDO.pop();
  if (!u) { toast("Nothing here to take back."); return; }
  try { await u.inverse(); toast(`Undone: ${u.label.charAt(0).toLowerCase()}${u.label.slice(1)}`); scheduleRefresh(200); }
  catch (err) { toast(`Could not undo “${u.label}”: ${err.message}`, 7000); }
}
async function actUndo(desc, fn, inverse) {        // act(), and offer to take it back
  try { const r = await fn(); canUndo(desc, inverse); scheduleRefresh(200); return r; }
  catch (err) { toast(`${desc.split(":")[0]} failed: ${err.message}`, 7000); }
}
// ------------------------------------------------------------------ adaptive: what you do, offered back
// The interface follows what the person does and never changes behind their back. It remembers the form they last
// chose themselves (a button or a key; the gesture tour's passes do not count). And when they keep reaching for the
// architect's detail at a simpler depth (the twenty agents, a : command), it suggests the architect depth, once, with a
// way to say no. Counted in this browser only.
const ADAPT_AT = 3;
function chooseForm(form) { if (!STATIC && FORMS.includes(form)) localSet("mayank.form", form); }
function toastChoice(msg, choices, ms = 14000) {
  const t = $("#toast");
  t.innerHTML = `${esc(msg)} ${choices.map(([label], k) => `<button class="undo" type="button" data-c="${k}">${esc(label)}</button>`).join("")}`;
  t.querySelectorAll("button[data-c]").forEach(b => b.onclick = () => { t.classList.remove("show"); choices[+b.dataset.c][1](); });
  toastShow(t, ms);
}
function architectSignal(what) {
  if (STATIC || depth() === "architect" || localGet("mayank.adapt.asked", "") === "yes") return;
  const n = (+localGet("mayank.adapt.architect", "0") || 0) + 1;
  localSet("mayank.adapt.architect", String(n));
  if (n < ADAPT_AT) return;
  localSet("mayank.adapt.asked", "yes");                     // asked once, whatever the answer
  toastChoice(`You often ${what}. The architect depth shows the system's own detail first.`, [
    ["switch to architect", () => { localSet("mayank.depth", "architect"); applyDepth(); toast("Depth: architect. Change it under more → depth.", 2600); }],
    ["keep this depth", () => toast("Kept. MAYANK will not ask again.", 2200)]]);
}
function btnOnce(label, fn, cls = "", why = "it cannot be undone") {   // a one-way action: a second click to act
  const b = btn(label, () => {
    if (b.dataset.armed) { clearTimeout(b._t); delete b.dataset.armed; b.textContent = label; fn(); return; }
    b.dataset.armed = "1"; b.textContent = `${label}? Again to confirm: ${why}`;
    b._t = setTimeout(() => { delete b.dataset.armed; b.textContent = label; }, 4000);
  }, cls);
  return b;
}

function actions(e, box) {
  if (STATIC) {
    if (e.kind === "skill" && generatorFor(e.label)) box.append(btn("practise, unassisted (T)", () => startAssessment(e), "primary"));
    const note = document.createElement("div"); note.className = "note"; note.textContent = READONLY;
    box.append(note, btn(S.isolate ? "show everything" : "isolate", toggleIsolate), btn("expand", expand));
    return;
  }
  const id = e.id, meta = e.meta || {};
  if (e.kind === "task") {
    const viaRun = runOfTask(S.selected);   // a run's task is resolved through the run, so the run moves on
    if (e.status === "awaiting_approval" && viaRun) {
      const path = `/v1/projects/${viaRun.project}/runs/${viaRun.id}/approvals/${id}`;
      box.append(btn("approve and run", () => act("Approved: the run continues", () => api(path, { method: "POST", body: { approve: true } })), "primary"),
                 btnOnce("deny", () => act("Denied", () => api(path, { method: "POST", body: { approve: false } })), "danger", "a denied task never runs"));
    } else if (e.status === "awaiting_approval") {
      box.append(btn("approve and run", () => act("Approved: ALTER ran it", () => api(`/v1/tasks/${id}/approve`, { method: "POST" })), "primary"),
                 btnOnce("deny", () => act("Denied", () => api(`/v1/tasks/${id}/deny`, { method: "POST" })), "danger", "a denied task never runs"));
    } else if (e.status === "approved" || e.status === "running") {
      box.append(btnOnce("cancel", () => act("Cancelled", () => api(`/v1/tasks/${id}/cancel`, { method: "POST" })), "danger", "a cancelled task never runs"));
    }
  }
  if (e.kind === "run" || e.kind === "agent") {
    const rid = e.kind === "run" ? id : meta.run, pid = e.project;
    const run = path => () => api(`/v1/projects/${pid}/runs/${rid}/${path}`, { method: "POST" });
    // an undo only where the click changed something: pausing a running run, resuming a paused one
    box.append(btn("pause", () => e.status === "running" ? actUndo("Run: paused", run("pause"), run("resume")) : act("Run: pause", run("pause"))),
               btn("resume", () => e.status === "paused" ? actUndo("Run: resumed", run("resume"), run("pause")) : act("Run: resume", run("resume"))),
               btnOnce("cancel run", () => act("Run: cancelled", run("cancel")), "danger", "a cancelled run does not start again"));
    box.append(btn("steer…", () => {
      const text = prompt("Steer this run (it reaches the next agent turn):");
      if (text) act("Steered", () => api(`/v1/projects/${pid}/runs/${rid}/steer`, { method: "POST", body: { message: text } }));
    }));
  }
  if (e.kind === "memory") {
    const pinned = !!meta.pinned, mem = path => () => api(`/v1/memory/${id}/${path}`, { method: "POST" });
    box.append(btn("confirm", () => act("Confirmed", mem("confirm"))),
               btn(pinned ? "unpin" : "pin", () => actUndo(pinned ? "Unpinned" : "Pinned", mem(`pin?pinned=${!pinned}`), mem(`pin?pinned=${pinned}`))),
               e.status === "retracted" ? btn("restore", () => actUndo("Restored: in use again", mem("restore"), mem("retract")))
                 : btn("retract", () => actUndo("Retracted: no longer used, still here to read", mem("retract"), mem("restore")), "danger"));
  }
  if (e.kind === "hypothesis") {
    const ta = document.createElement("textarea"); ta.placeholder = "Bring evidence. MAYANK puts it to the same challenge again and must revise only as far as it warrants.";
    box.append(ta, btn(`challenge again with this evidence (${MODEL_CALL()})`, () => {
      if (!ta.value.trim()) return toast("Write the evidence first.");
      if (!confirm("This sends the claim and your evidence to a model through ALTER's routing (consent and audit apply, and it may cost money). Go on?")) return;
      act("Challenged again: the revision is on the record", () => api(`/v1/mayank/hypotheses/${id}/evidence`, { method: "POST", body: { evidence: ta.value } }));
    }, "primary"));
  }
  if (["memory", "claim", "assumption", "decision", "goal"].includes(e.kind)) {
    box.append(btn(`challenge this (${MODEL_CALL()})`, () => challengeClaim(e.label)));   // each asks before it calls
  }
  if (["hypothesis", "memory", "claim", "knowledge", "decision"].includes(e.kind)) {
    box.append(btn(`two models debate it (${MODEL_CALL()})`, () => startDebate(e.label, BELIEF_KINDS.has(e.kind) ? e.id : null)));
  }
  if (e.kind === "assumption") {
    const [cid, k] = [e.id.slice(0, e.id.lastIndexOf("/")), +e.id.slice(e.id.lastIndexOf("/a") + 2)];
    box.append(btn(`interrogate this assumption on its own (${MODEL_CALL()})`, () => {
      if (!confirmModel()) return;
      act("Challenge recorded: it is linked to the assumption it examines", () => api(`/v1/mayank/hypotheses/${cid}/assumptions/${k}/challenge`, { method: "POST" }));
    }));
  }
  if (e.kind === "run") {
    box.append(btn("autopilot", () => autopilot(e.id, e.project), "primary"));
    box.append(btn("advance one agent turn", () => {
      if (!confirmModel()) return;
      act("One agent turn ran: see its tasks", () => api(`/v1/projects/${e.project}/runs/${id}/advance`, { method: "POST" }));
    }, "primary"));
  }
  if (e.kind === "skill" && generatorFor(e.label)) box.append(btn("test me, unassisted (T)", () => startAssessment(e), "primary"));
  if (e.kind === "skill") {
    box.append(btn("I got it right, unassisted", () => act("Recorded an unassisted success", () => api("/v1/growth/probe", { method: "POST", body: { skill: rawSkill(e), correct: true, assisted: false } }))),
               btn("I got it wrong", () => act("Recorded an unassisted miss", () => api("/v1/growth/probe", { method: "POST", body: { skill: rawSkill(e), correct: false, assisted: false } }))));
  }
  box.append(btn(S.isolate ? "show everything" : "isolate", toggleIsolate), btn("expand", expand));
}
function rawSkill(e) { return e.id.startsWith("skill:") ? e.id.slice(6) : e.label; }

function challengeClaim(claim) {
  if (STATIC) { toast(READONLY); return; }
  if (!claim) return;
  if (!confirm(`MAYANK will look for the weakest points in:\n\n“${claim}”\n\nThis sends the claim to an AI model, through ALTER: it follows your consent settings, is logged, and may cost money. Go on?`)) return;
  act("Challenge recorded: see the hypotheses form", async () => { const r = await api("/v1/mayank/hypotheses", { method: "POST", body: { claim } }); setTimeout(() => setForm("hypotheses"), 900); return r; });
}

function toggleIsolate() { S.isolate = !S.isolate && S.selected >= 0; updateState(); inspector(); }

function expand() {
  // spread the selected record's neighbours on a sphere around it
  const i = S.selected; if (i < 0) return;
  const nb = [...neighbours(i)].filter(j => j !== i), c = R.entityPos(i);
  const cur = R.currentPositions("entities"), to = cur.slice();
  nb.forEach((j, k) => {
    const y = 1 - 2 * (k + 0.5) / nb.length, r = Math.sqrt(1 - y * y), a = k * 2.399963;
    const p = [c[0] + Math.cos(a) * r * 0.28, c[1] + y * 0.28, c[2] + Math.sin(a) * r * 0.28];
    to.set(p, j * 3); S.pulled.set(j, p);
  });
  R.updateTargets("entities", cur, to); R.updateTargets("substrate", R.currentPositions("substrate"), R.layers.substrate.cpu.to.slice());
  R.startMorph(1400); buildLines(); pulledUi();
}

// ------------------------------------------------------------------ gather: the field comes to a thought
// Explored, a thought brings the field to it. The records its search lights (the closest 36 at most) gather around the
// middle of the open part of the page, each as near the centre as it is close to the thought: the distance is the
// search's own closeness and nothing else (the closest innermost, the least close lit record outermost), spread on a
// golden spiral so none hides another. The rest of the field steps back past them, never nearer, and dims. Nothing
// moves for show. "put the field back", Esc or another form returns the field to its form; a live refresh keeps it.
const GATHER = { on: false, n: 0, centre: null, spot: null };
const GATHER_MAX = 36, GATHER_IN = 0.10, GATHER_SPAN = 0.62, GATHER_BACK = 1.7, GATHER_CLEAR = 1.0, GATHER_FAR = 1.5;
const GATHER_SUB = 0.12;   // the form's structure, while gathered: it would otherwise stay lit where its records were
function gatherBack(arr) {                                 // the rest steps back from the centre, past the gathering
  const c = GATHER.centre;
  for (let i = 0; i * 3 < arr.length; i++) {
    const v = [arr[i * 3] - c[0], arr[i * 3 + 1] - c[1], arr[i * 3 + 2] - c[2]], d = Math.hypot(v[0], v[1], v[2]);
    const to = Math.max(d, GATHER_CLEAR, Math.min(d * GATHER_BACK, GATHER_FAR));
    if (d > 1e-6) for (let k = 0; k < 3; k++) arr[i * 3 + k] = c[k] + v[k] * to / d;
    else arr[i * 3] = c[0] + to;                           // one at the very centre steps aside
  }
  return arr;
}
function gatherAround(found) {
  if (!S.model) return 0;
  const hits = found.filter(x => S.search.has(x.i)).sort((x, y) => y.score - x.score).slice(0, GATHER_MAX);
  if (hits.length < 3) { if (GATHER.on) putBack(); return 0; }   // too few to gather: the lit field says as much
  const o = openOffset(R.camera.radius, 0.5), c = GATHER.on ? GATHER.centre   // a new thought gathers where the last did
    : [0, 1, 2].map(k => R.camera.target[k] - o[k]);                            // else in the middle of what is open
  S.pulled.clear();
  hits.forEach((x, k) => {
    const r = GATHER_IN + GATHER_SPAN * (1 - S.search.get(x.i)) / (1 - LIT_AT);   // the closer, the nearer the centre
    const y = 1 - 2 * (k + 0.5) / hits.length, ring = Math.sqrt(1 - y * y), turn = k * 2.399963;   // the golden angle
    S.pulled.set(x.i, [c[0] + Math.cos(turn) * ring * r, c[1] + y * r, c[2] + Math.sin(turn) * ring * r]);
  });
  GATHER.on = true; GATHER.n = hits.length; GATHER.centre = c;
  GATHER.spot = S.spot = new Set(S.pulled.keys()); S.spotTo = 1;   // what did not gather dims (the talk's spotlight)
  R.updateTargets("entities", R.currentPositions("entities"), applyPulled(formPositions(S.form).ent.slice()));
  R.startMorph(REDUCED.matches ? 450 : 2200); buildLines(); pulledUi();
  return hits.length;
}
// What the gathered are, read from their own kinds, beliefs and links (no model, nothing invented): the beliefs among
// them first, with how sure you are of them, then the kinds most of them are; and where they disagree: one of them
// against another, or else what most of them argue against outside the gathering.
const plural = w => w.split(" / ").map(p => /[^aeiou]y$/.test(p) ? p.slice(0, -1) + "ies" : /(s|sh|ch|x)$/.test(p) ? p + "es" : p + "s").join(" or ");
const kindWord = e => (PLAIN_KIND[e.kind] || KIND_NAME[e.kind] || e.kind).replace(/^(a|an|the) /, "");
function gatherSummary(idx) {
  const m = S.model, held = new Set(idx), groups = new Map();
  for (const i of idx) { const w = kindWord(m.entities[i]); if (!groups.has(w)) groups.set(w, []); groups.get(w).push(i); }
  const held1 = ([, is]) => is.some(i => m.entities[i].meta?.belief?.effective != null) ? 1 : 0;
  const sorted = [...groups].sort((p, q) => held1(q) - held1(p) || q[1].length - p[1].length || p[0].localeCompare(q[0]));
  const part = ([w, is]) => {
    const sure = is.map(i => m.entities[i].meta?.belief?.effective).filter(v => v != null).map(v => Math.round(100 * v)).sort((x, y) => x - y);
    const range = !sure.length ? "" : sure[0] === sure[sure.length - 1] ? `, ${sure[0]}% sure` : `, ${sure[0]} to ${sure[sure.length - 1]}% sure`;
    return `${is.length} ${is.length === 1 ? w : plural(w)}${range}`;
  };
  const rest = sorted.slice(3).reduce((n, [, is]) => n + is.length, 0);
  let text = `Among them: ${sorted.slice(0, 3).map(part).join("; ")}${rest ? `; and ${rest} more` : ""}.`;
  const out = idx.flatMap(i => m.out[i].filter(l => l.rel === "contradicts").map(l => [i, l.bi]));
  const inside = out.filter(([, j]) => held.has(j));
  if (inside.length) {
    const [x, y] = inside[0];
    text += ` “${trunc(clean(m.entities[x].label), 60)}” argues against “${trunc(clean(m.entities[y].label), 60)}”`
      + `${inside.length > 1 ? `, and ${inside.length - 1} more of them against another` : ""}.`;
  } else if (out.length) {
    const tally = new Map(); for (const [, j] of out) tally.set(j, (tally.get(j) || 0) + 1);
    const [t, n] = [...tally].sort((p, q) => q[1] - p[1])[0], b = m.entities[t].meta?.belief;
    text += ` None argues against another, but ${n === 1 ? "one of them argues" : `${n} of them argue`} against`
      + ` “${trunc(clean(m.entities[t].label), 60)}”${b?.effective != null ? ` (you hold it at ${Math.round(100 * b.effective)}%)` : ""}, which did not gather.`;
  } else text += " None of them argues against another.";
  return text;
}
function gatherFrame() {                                   // the whole gathering, in the open part of the page
  if (!GATHER.on) return;
  const { H, x0, x1, y0, y1 } = freeArea(), fit = Math.min(x1 - x0, y1 - y0) / H;
  const r = 1.15 * (GATHER_IN + GATHER_SPAN) / (Math.tan(0.31) * fit);
  frameAt(GATHER.centre, Math.max(1.2, Math.min(6, r)), REDUCED.matches ? 400 : 2200, 0.5);
}
function ungather() {
  if (!GATHER.on) return;
  if (S.spot === GATHER.spot) S.spotTo = 0;                // only the gathering's own spotlight goes out
  GATHER.on = false; GATHER.n = 0; GATHER.spot = null;
  const li = $("#intent li[data-gathered]");                // (its put-back goes with what was pulled: pulledUi)
  if (li) { li.textContent = "The field is back in its form."; li.removeAttribute("data-gathered"); }
}
function putBack() {
  ungather();
  S.pulled.clear(); pulledUi(); LENS.on = null;
  const cur = R.currentPositions("entities"), t = formPositions(S.form);
  R.updateTargets("entities", cur, t.ent.slice()); R.updateTargets("substrate", R.currentPositions("substrate"), t.sub.slice());
  R.startMorph(1600); buildLines();
}
// Putting back what was pulled or gathered: the floating button, or, while a thought's strip shows (the button would sit
// under it, out of reach), the strip's own, so whatever is pulled can always be put back from what is on top.
function pulledUi() {
  const b = $("#putback"), el = $("#intent"), n = S.pulled.size, strip = el.classList.contains("show");
  b.style.display = n && !strip ? "block" : "none";
  b.textContent = `put back ${n} ${n === 1 ? "entry" : "entries"}`;
  let back = el.querySelector("button[data-back]");
  if (!n || !strip) { if (back) { const p = back.parentElement; back.remove(); if (!p.children.length) p.remove(); } return; }
  if (!back) {
    let acts = el.querySelector(".acts");
    if (!acts) { acts = document.createElement("div"); acts.className = "acts"; el.appendChild(acts); }
    back = document.createElement("button"); back.dataset.back = ""; back.onclick = () => putBack(); acts.appendChild(back);
  }
  back.textContent = GATHER.on ? "put the field back" : b.textContent;
}

function pathBetween(a, b) {
  const m = S.model, prev = new Map([[a, -1]]), q = [a];
  while (q.length) {
    const x = q.shift(); if (x === b) break;
    for (const l of m.out[x].concat(m.inn[x])) { const y = l.ai === x ? l.bi : l.ai; if (!prev.has(y)) { prev.set(y, x); q.push(y); } }
  }
  if (!prev.has(b)) return [];
  const p = []; for (let x = b; x !== -1; x = prev.get(x)) p.unshift(x);
  return p;
}

// ------------------------------------------------------------------ hypothetical hands and headset (simulated)
// No camera, no headset. The hands are a kinematic model driven by the mouse or the tour; their
// gestures call the same real actions as the mouse. The headset view draws the scene once per eye.
const XR = {
  hands: false, tour: null, mouse: [0.62, 0.7], down: false, grab: null, look: false,
  pose: { right: { ...POSES.relaxed }, left: { ...POSES.relaxed } }, want: { right: "relaxed", left: null },
  anchor: { right: [0.2, -0.24, -0.5], left: [-0.24, -0.27, -0.48] }, aim: { right: null, left: null },
  roll: 0, tip: null, target: -1, done: new Set(),
};
function xrActive() { return XR.hands || XR.tour || R.immersive; }
function xrCaption(text) {
  const el = $("#xrcap");
  const mode = R.immersive ? `IMMERSIVE PREVIEW · simulated headset · ${R.showRoom ? "mixed reality: the wireframe room stands in for camera passthrough" : "virtual reality"} · no headset connected`
                           : "SIMULATED HANDS · no camera is used: they show how gestures would work";
  const hov = R.immersive && (S.hovered >= 0 || S.selected >= 0) ? ` · ◎ ${trunc(S.model.entities[S.hovered >= 0 ? S.hovered : S.selected].label, 48)}` : "";
  el.innerHTML = `<span class="caps" style="color:var(--copper)">${esc(mode)}</span>${text ? `<div class="step">${esc(text)}</div>` : ""}${hov ? `<div class="mono" style="color:var(--ink2)">${esc(hov)}</div>` : ""}`;
  el.classList.toggle("show", xrActive());
}
function setHands(on) {
  XR.hands = on; $("#handsbtn").classList.toggle("on", on);
  if (!xrActive()) R.clearHands();
  xrCaption(on ? (R.immersive ? "" : "Move the mouse: the hand follows. Point at a record, click to pinch it, drag to pull it out.") : "");
}
function setImmersive(on) {
  R.immersive = on; document.body.classList.toggle("immersive", on); $("#vrbtn").classList.toggle("on", on);
  if (on && !R.room) { const room = roomLines(); R.setRoom(room.from, room.color); }
  R.head = { yaw: 0, pitch: -0.06 };
  if (!on) { XR.grab = null; if (!XR.hands && !XR.tour) R.clearHands(); }
  xrCaption(on ? "Move the mouse to point · click to pinch · drag while pinching to pull · shift + move to look around · M room · X exit" : "");
}
function pullTo(i, pos) {
  const cur = R.currentPositions("entities"), to = R.layers.entities.cpu.to.slice();
  cur.set(pos, i * 3); to.set(pos, i * 3);
  R.updateTargets("entities", cur, to); R.mix = 1;
  S.pulled.set(i, pos); pulledUi(); buildLines();
}
function viewerBasis() { return R.immersive ? R.headBasis() : R.cameraBasis(); }
const tanHalf = () => Math.tan((R.immersive ? 1.05 : 0.62) / 2);
function aspectNow() { return R.immersive ? (canvas.clientWidth / 2) / canvas.clientHeight : canvas.clientWidth / canvas.clientHeight; }
// a viewer-frame anchor that puts the index fingertip on the line through screen point (sx, sy)
function anchorForScreen(sx, sy, depth = 0.6) {
  const nx = sx * 2 - 1, ny = 1 - sy * 2;
  return [nx * tanHalf() * aspectNow() * depth + 0.03 * HAND_SCALE, ny * tanHalf() * depth - 0.045 * HAND_SCALE, -(depth - 0.16 * HAND_SCALE)];
}
function tipRay(J) {   // from the eye through the index fingertip
  const B = viewerBasis(), tip = J[8], d = tip.map((v, i) => v - B.eye[i]), n = Math.hypot(...d);
  return { origin: B.eye, dir: d.map(v => v / n), tip };
}
function startTour() {
  if (XR.tour) return;
  select(-1); putBack();
  // the record nearest the middle of the view
  let best = -1, bd = 1e9;
  const good = new Set(["goal", "hypothesis", "memory", "claim", "decision", "skill"]);
  S.model.entities.forEach((e, i) => {
    if (visibility(i) < 0.5) return;
    const deg = S.model.out[i].length + S.model.inn[i].length;
    if (!good.has(e.kind) || deg < 1 || deg > 10) return;
    const [x, y, w] = R.toScreen(R.entityPos(i)); if (w <= 0) return;
    const d = (x - canvas.clientWidth * 0.5) ** 2 + (y - canvas.clientHeight * 0.45) ** 2;
    if (d < bd) { bd = d; best = i; }
  });
  if (best < 0) return;
  XR.tour = { t0: performance.now(), target: best, form: S.form, start: R.entityPos(best), theta: R.camera.theta,
              radius: R.camera.radius };
  XR.done = new Set(); R.camera.auto = false;
}
function tourStep(t) { let k = 0; while (k + 1 < TOUR.length && TOUR[k + 1].at <= t) k++; return k; }
const ease = k => k < 0 ? 0 : k > 1 ? 1 : k * k * (3 - 2 * k);
function runTour(now) {
  const T = XR.tour, t = (now - T.t0) / 1000, k = tourStep(t), st = TOUR[k];
  if (st.end) { XR.tour = null; R.camera.auto = true; XR.want = { right: "relaxed", left: null }; xrCaption(XR.hands ? "" : ""); if (!XR.hands && !R.immersive) R.clearHands(); return; }
  const once = (name, fn) => { if (!XR.done.has(name)) { XR.done.add(name); fn(); } };
  const tp = R.toScreen(S.pulled.get(T.target) || R.entityPos(T.target));
  const tx = tp[0] / canvas.clientWidth, ty = tp[1] / canvas.clientHeight;
  XR.want = { right: st.right || "relaxed", left: st.left || null };
  if (st.act === undefined) {                       // point: move from rest onto the record
    XR.aim.right = anchorForScreen(lerpN(0.78, tx, ease(t / 2.2)), lerpN(0.92, ty, ease(t / 2.2)));
    S.hovered = t > 1.6 ? T.target : -1;
  } else if (st.act === "select") {
    XR.aim.right = anchorForScreen(tx, ty);
    if (t > st.at + 0.5) once("select", () => select(T.target));
  } else if (st.act === "pull") {
    const k2 = ease((t - st.at) / 2.0), B = viewerBasis();
    const end = B.eye.map((e, i) => e + B.f[i] * 1.35 + B.r[i] * 0.22 + B.u[i] * 0.02);
    pullTo(T.target, T.start.map((v, i) => lerpN(v, end[i], k2)));
    const sp = R.toScreen(S.pulled.get(T.target));
    XR.aim.right = anchorForScreen(sp[0] / canvas.clientWidth, sp[1] / canvas.clientHeight, lerpN(0.6, 0.5, k2));
  } else if (st.act === "release") {
    XR.aim.right = [XR.anchor.right[0] + 0.03, XR.anchor.right[1] - 0.02, XR.anchor.right[2]];
  } else if (st.act === "spread") {                 // two hands drawn apart: the camera moves in, toward them
    const k2 = ease((t - st.at - 0.4) / 1.6);
    XR.aim.right = [lerpN(0.04, 0.2, k2), -0.06, -0.55]; XR.aim.left = [lerpN(-0.04, -0.2, k2), -0.06, -0.55];
    T.spreadR ??= R.camera.radius;                  // from where the camera is when the step begins: no jump
    R.camera.radius = T.spreadR * (1 - 0.32 * k2);
  } else if (st.act === "swipe") {
    const k2 = ease((t - st.at) / 1.6);
    XR.aim.right = [lerpN(0.26, -0.22, k2), -0.03, -0.55]; XR.roll = -0.9 * Math.sin(k2 * Math.PI) * 0.3;
    if (t > st.at + 0.9) once("swipe", () => { putBack(); select(-1); setForm(FORMS[(FORMS.indexOf(T.form) + 1) % FORMS.length]); });
  } else if (st.act === "grab") {                   // the closed hand moves across and the field turns with it,
    const k2 = ease((t - st.at) / 1.8), push = Math.sin(k2 * Math.PI);   // pushed toward you on the way: a zoom in and out
    XR.aim.right = [lerpN(0.16, -0.1, k2), -0.05, -0.55 + 0.08 * push]; XR.roll = 0;
    T.grabAt ??= { theta: R.camera.theta, radius: R.camera.radius };   // from where the swipe's new form left it
    R.camera.theta = T.grabAt.theta + 1.1 * k2; R.camera.radius = T.grabAt.radius * (1 - 0.22 * push);
  } else if (st.act === "reset") {
    const k2 = ease((t - st.at) / 1.4);
    XR.roll = 0; XR.aim.right = [0.18, lerpN(-0.04, -0.16, k2), -0.55]; XR.aim.left = [-0.18, lerpN(-0.04, -0.16, k2), -0.55];
    if (t > st.at + 0.6) once("reset", () => { select(-1); putBack(); setForm(T.form); });
  }
  xrCaption(st.cap);
}
const lerpN = (a, b, k) => a + (b - a) * k;
const HAND_SCALE = 1.3;
function updateHands(now, dt) {
  if (!xrActive() || !S.model) return;
  if (XR.tour) runTour(now);
  else {
    // the right hand follows the mouse; it points when it is over a record and pinches on click
    const [mx, my] = XR.mouse;
    XR.aim.right = R.immersive ? [lerpN(-0.26, 0.34, mx), lerpN(0.06, -0.34, my), -0.48] : anchorForScreen(mx, my);
    XR.aim.left = R.immersive ? [-0.2, -0.17, -0.5] : null;
    XR.want.right = XR.down ? "pinch" : (S.hovered >= 0 ? "point" : "relaxed");
    XR.want.left = R.immersive ? "relaxed" : null;
    if (!R.immersive) XR.roll *= 0.9;
  }
  const kp = 1 - Math.exp(-dt * 14), ka = 1 - Math.exp(-dt * 12);
  const bones = [], bc = [], joints = [], jc = [];
  for (const side of ["right", "left"]) {
    const want = XR.want[side];
    if (!want) continue;
    XR.pose[side] = blendPose(XR.pose[side], POSES[want], kp);
    if (XR.aim[side]) XR.anchor[side] = XR.anchor[side].map((v, i) => lerpN(v, XR.aim[side][i], ka));
    const J = toWorld(handJoints(XR.pose[side], side === "right" ? 1 : -1), viewerBasis(), XR.anchor[side], side === "right" ? XR.roll : -XR.roll * 0.3, HAND_SCALE);
    for (const [a, b] of BONES) { bones.push(...J[a], ...J[b]); bc.push(0.97, 0.82, 0.68, 0.72, 0.97, 0.82, 0.68, 0.72); }
    J.forEach((p, j) => { joints.push(...p); const tip = [4, 8, 12, 16, 20].includes(j); jc.push(1, 0.94, 0.86, tip ? 0.95 : 0.6); });
    if (side === "right") {
      // aim from where the fingertip would be when pointing, so a pinch (which curls the finger) does not move it
      const aim = toWorld(handJoints(POSES.point, 1), viewerBasis(), XR.anchor.right, XR.roll, HAND_SCALE);
      const ray = { ...tipRay(aim), tip: J[8] }; XR.tip = ray;
      if (R.immersive && !XR.tour) {        // in the headset view a record is chosen by the ray, not the cursor
        const h = XR.grab ? XR.grab.i : R.pickRay(ray.origin, ray.dir, 0.07, i => visibility(i) > 0.1);
        if (h !== S.hovered) { S.hovered = h; updateState(); }
        if (XR.grab) pullTo(XR.grab.i, ray.origin.map((o, i) => o + ray.dir[i] * XR.grab.dist));
      }
      if (XR.want.right === "point" || XR.want.right === "pinch") {
        const target = S.hovered >= 0 ? R.entityPos(S.hovered) : ray.tip.map((v, i) => v + ray.dir[i] * 1.2);
        bones.push(...ray.tip, ...target); bc.push(0.53, 0.79, 0.81, 0.4, 0.53, 0.79, 0.81, 0.08);
      }
    }
  }
  R.setHands(new Float32Array(bones), new Float32Array(bc), new Float32Array(joints), new Float32Array(jc));
  if (R.immersive && !XR.tour) xrCaption("Move the mouse to point · click to pinch · drag while pinching to pull · shift + move to look around · M room · X exit");
}

// ------------------------------------------------------------------ pointer
const canvas = $("#gl");
let drag = null;
canvas.addEventListener("contextmenu", e => e.preventDefault());
const touches = new Map();
let pinch = 0;
canvas.addEventListener("pointerdown", e => {
  XR.down = true;
  mouseTakesOver();
  if (R.immersive) {                       // pinch: select what the ray is on, and hold it to pull it
    if (S.hovered >= 0) {
      select(S.hovered);
      const p = R.entityPos(S.hovered), B = R.headBasis();
      XR.grab = { i: S.hovered, dist: Math.hypot(...p.map((v, i) => v - B.eye[i])) };
    }
    return;
  }
  touches.set(e.pointerId, [e.clientX, e.clientY]);
  if (touches.size === 2) { const [a, b] = [...touches.values()]; pinch = Math.hypot(a[0] - b[0], a[1] - b[1]); drag = null; return; }
  canvas.setPointerCapture(e.pointerId); R.camera.touch();
  const hit = R.pick(e.clientX, e.clientY, 16, i => visibility(i) > 0.1);
  drag = { x: e.clientX, y: e.clientY, button: e.button, shift: e.shiftKey, hit, moved: false, meta: e.metaKey || e.ctrlKey };
});
canvas.addEventListener("pointermove", e => {
  const prev = XR.mouse;
  XR.mouse = [e.clientX / canvas.clientWidth, e.clientY / canvas.clientHeight];
  if (R.immersive) {
    if (e.shiftKey) {                      // look around
      R.head.yaw += (XR.mouse[0] - prev[0]) * 2.2; R.head.pitch = Math.max(-0.7, Math.min(0.6, R.head.pitch - (XR.mouse[1] - prev[1]) * 1.6));
    }
    return;
  }
  if (touches.has(e.pointerId)) touches.set(e.pointerId, [e.clientX, e.clientY]);
  if (touches.size === 2) {
    const [a, b] = [...touches.values()], d = Math.hypot(a[0] - b[0], a[1] - b[1]);
    if (pinch) R.camera.radius *= pinch / Math.max(1, d);
    pinch = d; R.camera.touch(); return;
  }
  if (!drag) {
    const h = R.pick(e.clientX, e.clientY, 14, i => visibility(i) > 0.1);
    if (h !== S.hovered) { S.hovered = h; updateState(); canvas.classList.toggle("pointing", h >= 0); }
    return;
  }
  const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
  if (Math.abs(dx) + Math.abs(dy) > 4) drag.moved = true;
  mouseTakesOver();
  R.camera.touch();
  if (drag.hit >= 0 && drag.button === 0 && drag.moved) { // pull the record out of the field
    canvas.classList.add("grabbing");
    const p = R.entityPos(drag.hit), [, , w] = R.toScreen(p);
    const cam = R.camera, inv = 2 * Math.tan(0.31) * w / canvas.clientHeight;
    const right = [Math.cos(cam.theta), 0, -Math.sin(cam.theta)];
    const up = [-Math.cos(cam.phi) * Math.sin(cam.theta), Math.sin(cam.phi), -Math.cos(cam.phi) * Math.cos(cam.theta)];
    const np = [p[0] + (right[0] * dx - up[0] * dy) * inv, p[1] + (right[1] * dx - up[1] * dy) * inv, p[2] + (right[2] * dx - up[2] * dy) * inv];
    const L = R.layers.entities, cur = R.currentPositions("entities"), to = L.cpu.to.slice();
    cur.set(np, drag.hit * 3); to.set(np, drag.hit * 3);
    R.updateTargets("entities", cur, to);
    R.mix = 1; S.pulled.set(drag.hit, np); drag.x = e.clientX; drag.y = e.clientY; pulledUi(); buildLines();
    return;
  }
  if (drag.button === 2 || drag.shift) { // pan
    const cam = R.camera, k = cam.radius * 0.0012;
    const right = [Math.cos(cam.theta), 0, -Math.sin(cam.theta)];
    cam.target = [cam.target[0] - right[0] * dx * k, cam.target[1] + dy * k, cam.target[2] - right[2] * dx * k];
  } else { R.camera.vt = -dx * 0.0042; R.camera.vp = -dy * 0.0042; }
  drag.x = e.clientX; drag.y = e.clientY;
});
const lift = e => { touches.delete(e.pointerId); if (touches.size < 2) pinch = 0; };
canvas.addEventListener("pointercancel", e => { lift(e); drag = null; });
canvas.addEventListener("pointerup", e => {
  XR.down = false;
  if (R.immersive) { XR.grab = null; return; }
  lift(e);
  canvas.classList.remove("grabbing");
  if (drag && !drag.moved) {
    if (drag.meta && S.selected >= 0 && drag.hit >= 0) { S.path = pathBetween(S.selected, drag.hit); S.trail = new Set(S.path); buildLines(); updateState(); inspector(); }
    else { select(drag.hit); if (drag.hit >= 0) hintOnce("inspect", "Why it is here, and what it rests on. Click another point to move on, or Esc to close."); }
  }
  drag = null;
});
canvas.addEventListener("dblclick", e => { const h = R.pick(e.clientX, e.clientY, 16); if (h >= 0) select(h, { fly: true }); });
canvas.addEventListener("wheel", e => { e.preventDefault(); mouseTakesOver(); R.camera.touch(); R.camera.radius *= Math.exp(e.deltaY * 0.0011); }, { passive: false });

// ------------------------------------------------------------------ command line: search and commands
const q = $("#q"), out = $("#cmdout");
// the results are a listbox the input controls (the combobox pattern): a screen reader hears which result is chosen
const showOut = () => { out.classList.add("show"); q.setAttribute("aria-expanded", "true");
  const sel = out.querySelector(".r.sel"); if (sel && sel.id) q.setAttribute("aria-activedescendant", sel.id); else q.removeAttribute("aria-activedescendant"); };
const hideOut = () => { out.classList.remove("show"); q.setAttribute("aria-expanded", "false"); q.removeAttribute("aria-activedescendant"); };
let searchTimer = 0, results = [], resultSel = 0;
q.addEventListener("input", () => {
  clearTimeout(searchTimer);
  const v = q.value.trim();
  if (!v) { clearSearch(); return; }
  if (v.startsWith(":")) { showCommands(v); return; }
  searchTimer = setTimeout(() => runSearch(v), 220);
});
q.addEventListener("keydown", e => {
  if (e.key === "Escape") { q.value = ""; clearSearch(); q.blur(); return; }
  if (e.key === "ArrowDown" || e.key === "ArrowUp") { resultSel = Math.max(0, Math.min(results.length - 1, resultSel + (e.key === "ArrowDown" ? 1 : -1))); drawResults(); e.preventDefault(); }
  if (e.key === "Enter") {
    const v = q.value.trim();
    if (v.startsWith(":")) { command(v.slice(1)); q.value = ""; hideOut(); architectSignal("type commands"); return; }
    if (results[resultSel]?.ask) askMayank(v);
    else if (results[resultSel]) select(results[resultSel].i, { fly: true });
  }
});
const QUESTION = /\?\s*$|^(what|why|how|which|who|when|where|should|could|can|do|does|did|is|are|was|will|would|explain|tell me|ask)\b/i;
function confirmModel() {
  if (STATIC) { toast(READONLY); return false; }
  try { if (sessionStorage.getItem("mayank.modelok")) return true; } catch (_) {}
  const ok = confirm("This sends your words, and the records ALTER selects for them, to a model through ALTER's routing. Consent, egress checks and the audit apply as always, and it may cost money. Allow model calls for this session?");
  if (ok) try { sessionStorage.setItem("mayank.modelok", "1"); } catch (_) {}
  return ok;
}
// ------------------------------------------------------------------ amplify: your answer first
// MAYANK need not do the thinking. With "let me think first" on (under more), a typed question is not answered at once:
// the person writes their own answer and says how sure they are, while the records closest to the question are lit
// (what they already hold; no model). Then a routed model answers, says what in theirs holds and what does not, and
// ends with one question to check the difference; the person marks whether theirs held, and calibration (B) counts it.
// A spoken question is answered as before: a conversation is not a form.
const AMP_LEVELS = [0.5, 0.6, 0.7, 0.8, 0.9, 0.99];
const ampOn = () => !STATIC && localGet("mayank.amplify", "off") === "on";
function applyAmp() {
  const r = $("#amprow"); if (r) r.querySelectorAll("button").forEach(b => b.classList.toggle("on", (b.dataset.amp === "on") === ampOn()));
}
function amplifyFirst(question) {
  hideOut(); q.value = "";
  const el = $("#answer");
  el.innerHTML = `<button class="x" id="ans-close" aria-label="Close">×</button><span class="caps">mayank · your answer first</span><h3>${esc(question)}</h3>
    <div class="note">Before MAYANK answers: what do you think? The records closest to the question are lit: what you already hold.</div>
    <textarea id="amp-in" rows="3" maxlength="2000" aria-label="Your answer" placeholder="Your answer, in your own words…"></textarea>
    <div class="caps" style="margin-top:12px">how sure are you?</div>
    <div class="sure" id="amp-sure" role="group" aria-label="How sure you are">${AMP_LEVELS.map(c => `<button data-c="${c}">${pct(c)}</button>`).join("")}</div>
    <div class="acts"><button class="primary" id="amp-go" disabled>show MAYANK's answer</button><button id="amp-skip">just tell me</button></div>`;
  el.classList.add("show");
  let conf = null;
  const inp = $("#amp-in"), go = $("#amp-go"), ready = () => { go.disabled = !(inp.value.trim() && conf != null); };
  inp.addEventListener("input", ready);
  el.querySelectorAll("#amp-sure button").forEach(b => b.onclick = () => {
    conf = +b.dataset.c; el.querySelectorAll("#amp-sure button").forEach(x => x.classList.toggle("on", x === b)); ready(); });
  go.onclick = () => askMayank(question, { first: { answer: inp.value.trim(), confidence: conf } });
  $("#amp-skip").onclick = () => askMayank(question, { direct: true });
  $("#ans-close").onclick = () => { showAnswer(null); clearSearch(); };
  homeSearch(question).catch(() => {});
  inp.focus();
}
async function askMayank(question, { spoken = false, first = null, direct = false } = {}) {
  question = question.replace(/^ask\s+/i, "").trim();
  if (!question) return;
  if (!spoken && !first && !direct && ampOn()) { amplifyFirst(question); return; }
  if (!confirmModel()) return;
  hideOut(); q.value = "";   // the question moves to the answer panel
  showAnswer({ question, pending: true });
  S.inflight++; if (spoken) VS.asked++;
  try {
    const r = await api("/v1/mayank/ask", { method: "POST", body: first ? { question, first } : { question } });
    showAnswer({ question, ...r, mine: first });
    S.answerSent = r.sent; showFoundations();
    hintOnce("answer", "“light what it drew on” makes the records sent with the question glow.");
    if (spoken && window.speechSynthesis) speak(r.test_double ? NO_MODEL_LINE : speakable(r.text));
    scheduleRefresh(400);
  } catch (err) { showAnswer({ question, error: err.message }); }
  finally { S.inflight--; if (spoken) VS.asked--; }
}
function showFoundations() {
  S.search = new Map((S.answerSent || []).map(id => [S.model.byId.get(id), 1]).filter(([i]) => i != null));
  updateState();
}
function showAnswer(a) {
  const el = $("#answer");
  if (!a) { el.classList.remove("show"); return; }
  let h = `<button class="x" id="ans-close" aria-label="Close the answer">×</button><span class="caps">mayank · answer</span><h3>${esc(a.question)}</h3>`;
  if (a.pending) h += `<div class="note">Routing your question through ALTER${a.mine ? ", with your answer" : ""}…</div>`;
  else if (a.error) h += `<div class="note" style="color:var(--rose)">${esc(a.error)}</div>`;
  else {
    if (a.mine && !a.amplify) h += `<div class="note" style="color:var(--rose)">Your answer did not go with it: this ALTER is older than the page. Restart <span class="mono">pcim serve</span> for Amplify Mode.</div>`;
    if (a.amplify) {                                    // yours first, then MAYANK's in its parts, then your verdict
      const P = a.amplify.parts;
      h += `<div class="sect"><span class="caps">you said first · ${pct(a.amplify.confidence)} sure</span><div class="body">${esc(a.mine ? a.mine.answer : "")}</div></div>`;
      const verdict = a.test_double ? `<div class="note">The offline stand-in replied, not a model: there is nothing to mark yours against.</div>`
        : `<div class="mark" id="amp-mark"><span>Did yours hold?</span><button data-ok="1">mine held</button><button data-ok="0">mine did not</button></div>`;
      h += P ? `<div class="sect"><span class="caps">mayank's answer</span><div class="body">${esc(P.answer)}</div></div>`
        + `<div class="sect"><span class="caps">on yours</span><div class="body">${esc(P.yours)}</div></div>` + verdict
        + `<div class="sect"><span class="caps">to check it yourself</span><div class="body">${esc(P.check)}</div></div>`
        : `<div class="sect"><span class="caps">mayank's answer</span><div class="body">${esc(a.text)}</div></div>` + verdict;
    } else h += `<div class="body">${esc(a.text)}</div>`;
    h += `<div class="meta">${a.served_by ? `<span>served by <b>${esc(a.served_by)}</b></span>` : ""}${a.cost_usd != null ? `<span><b>$${(+a.cost_usd).toFixed(4)}</b></span>` : ""}<span>drew on <b>${a.sent.length}</b> record${a.sent.length === 1 ? "" : "s"}</span>${a.withheld ? `<span><b>${a.withheld}</b> withheld by egress rules</span>` : ""}</div>`;
    const rows = a.sent.map(id => S.model.byId.get(id)).filter(i => i != null).slice(0, 10).map(i => rel(i, "sent")).join("");
    if (rows) h += `<div class="sect"><span class="caps">what this answer rests on</span>${rows}</div>`;
    h += `<div class="acts"><button id="ans-show">light what it drew on</button>${window.speechSynthesis ? `<button id="ans-speak">read aloud</button>` : ""}</div>`;
  }
  el.innerHTML = h; el.classList.add("show");
  $("#ans-close").onclick = () => { showAnswer(null); S.answerSent = null; clearSearch(); };
  el.querySelectorAll(".rel").forEach(r => r.onclick = () => select(+r.dataset.i, { fly: true }));
  if ($("#ans-show")) $("#ans-show").onclick = showFoundations;
  if ($("#ans-speak")) $("#ans-speak").onclick = () => speak(a.text);
  el.querySelectorAll("#amp-mark button").forEach(b => b.onclick = async () => {
    try {
      const r = await api(`/v1/mayank/amplify/${encodeURIComponent(a.interaction_id)}/mark`, { method: "POST", body: { correct: b.dataset.ok === "1" } });
      const lv = r.calibration.levels.find(x => x.confidence === r.confidence), m = $("#amp-mark");
      if (m && lv) m.innerHTML = `<span>Marked: yours ${r.correct ? "held" : "did not hold"}. When you say ${pct(r.confidence)}, yours have held ${Math.round(lv.accuracy * lv.n)} of ${lv.n}${lv.n < 5 ? " (too few to read much into)" : ""}.</span>`;
    } catch (err) { toast(err.message); }
  });
}

async function runSearch(v) {
  try {
    const r = await api(`/v1/mayank/search?q=${encodeURIComponent(v)}&k=40`);
    if (q.value.trim() !== v) return;
    const top = r.results.length ? r.results[0].score : 1;
    S.search = new Map();
    results = [];
    r.results.forEach(x => {
      const i = S.model.byId.get(x.id); if (i == null) return;
      const s = Math.max(0, Math.min(1, x.score / Math.max(0.05, top)));
      const about = x.about !== false;                   // a server from before `about` says nothing: as before
      if (s > 0.35 && about) S.search.set(i, s);         // only what is about it lights, as on the home
      const same = results.some(r => { const o = S.model.entities[r.i], e = S.model.entities[i]; return o.kind === e.kind && clean(o.label) === clean(e.label); });
      if (!same) results.push({ i, score: x.score, about });   // the same words twice are one row, not a rank
    });
    results = [...results.filter(x => x.about), ...results.filter(x => !x.about)].slice(0, 9); resultSel = 0;   // what is about it first
    if (QUESTION.test(v)) results.unshift({ ask: v });   // a question: offer to ask, first
    drawResults(); updateState();
  } catch (err) { out.innerHTML = `<div class="r" role="option" aria-disabled="true" aria-selected="false">${esc(err.message)}</div>`; showOut(); }
}
// How close a result is, in words. The architect depth still shows the raw score. The words compare a result with the
// best result that is about the search; one that is not about it at all (#169: no shared subject word, not close in
// meaning) is never called close, only the nearest there is, and says so.
const matchWord = (s, top) => s >= 0.7 * top ? "close" : s >= 0.4 * top ? "related" : "loosely related";   // against the best of this search
const NOT_ABOUT = "not about this";
function resultWord(x, topScore) {
  if (x.about === false) return depth() === "architect" ? `${x.score.toFixed(2)} · ${NOT_ABOUT}` : NOT_ABOUT;
  return depth() === "architect" ? x.score.toFixed(2) : matchWord(x.score, topScore);
}
function drawResults() {
  const rows = results.filter(x => !x.ask), topScore = Math.max(0.05, ...rows.filter(x => x.about !== false).map(x => x.score));
  const none = rows.length > 0 && rows.every(x => x.about === false);
  out.innerHTML = (none ? `<div class="r" role="option" id="res-none" aria-disabled="true" aria-selected="false" style="color:var(--ink3)">Nothing your records hold is about this yet. The nearest, for what it is worth:</div>` : "")
    + results.map((x, k) => {
    if (x.ask) return `<div class="r${k === resultSel ? " sel" : ""}" role="option" id="res-${k}" aria-selected="${k === resultSel}" data-ask="1"><i style="background:var(--copper)"></i><span>Ask MAYANK: “${esc(trunc(x.ask, 60))}”</span><span class="s">${STATIC ? "needs ALTER running" : `${MODEL_CALL()} · Enter`}</span></div>`;
    const e = S.model.entities[x.i];
    return `<div class="r${k === resultSel ? " sel" : ""}" role="option" id="res-${k}" aria-selected="${k === resultSel}" data-i="${x.i}"><i style="background:${css(entityColor(e, S.palette))}"></i><span>${esc(trunc(e.label, 70))}</span><span class="s">${esc(KIND_NAME[e.kind] || e.kind)} · <span title="${x.about === false ? "it shares no subject word with what you typed, and is not close to it in meaning" : "how close its words are to what you typed"}">${resultWord(x, topScore)}</span></span></div>`;
  }).join("") || `<div class="r" role="option" aria-disabled="true" aria-selected="false" style="color:var(--ink3)">nothing close</div>`;
  showOut();
  out.querySelectorAll(".r[data-i]").forEach(r => r.onclick = () => select(+r.dataset.i, { fly: true }));
  out.querySelectorAll(".r[data-ask]").forEach(r => r.onclick = () => askMayank(q.value.trim()));
}
function clearSearch() { S.search = new Map(); results = []; hideOut(); updateState(); }

const COMMANDS = {
  debate: "debate <claim>: two models argue opposite sides from your records; a third judges (5 model calls)",
  do: "do <ambition>: start a run and put it on autopilot, stopping at every approval and at its budget",
  timelapse: "timelapse: replay your history, record by record",
  talk: "talk: a spoken conversation; the memories it uses light up as it answers",
  camera: "camera: real hand tracking from your camera (runs in this browser; the video never leaves)",
  ask: "ask <question>: MAYANK answers, and shows the records the answer rests on (sends it to an AI model)",
  goal: "goal <objective>: start a run in the selected record's project; its agents appear in the execution form",
  test: "test: an unassisted check on the selected skill, written and marked by MAYANK (no model)",
  listen: "listen: speak a search or a question",
  form: "form <name>: human, constellation, network, timeline, grid, execution, hypotheses, mastery",
  challenge: "challenge <claim>: MAYANK argues against it (sends it to an AI model)",
  approve: "approve: run the selected task you were asked about", deny: "deny: refuse the selected task",
  isolate: "isolate: only the selection and what touches it", expand: "expand: spread the selection's neighbours",
  putback: "putback: return pulled records", clear: "clear: selection, search and isolation",
  halt: "halt: Stop-all (no tool runs until resume)", resume: "resume: lift Stop-all",
  refresh: "refresh: reload the field", help: "help: keys and commands",
  calibration: "calibration: how sure you were, against what happened (also B)",
};
function showCommands(v) {
  const w = v.slice(1).split(" ")[0];
  out.innerHTML = Object.entries(COMMANDS).filter(([k]) => k.startsWith(w)).map(([k, d]) => `<div class="r" role="option" aria-selected="false"><span class="mono" style="color:var(--copper)">:${k}</span><span style="color:var(--ink2)">${esc(d.split(":").slice(1).join(":"))}</span></div>`).join("");
  showOut();
}
async function command(text) {
  const [cmd, ...rest] = text.trim().split(/\s+/), arg = rest.join(" ");
  const sel = S.selected >= 0 ? S.model.entities[S.selected] : null;
  switch (cmd) {
    case "form": setForm(arg); break;
    case "ask": askMayank(arg); break;
    case "debate": startDebate(arg || sel?.label, !arg && sel && BELIEF_KINDS.has(sel.kind) ? sel.id : null); break;
    case "calibration": toggleCalibration(); break;
    case "agents": toggleKernel(); break;
    case "do": startAmbition(arg, sel); break;
    case "timelapse": toggleTimelapse(); break;
    case "talk": toggleTalk(); break;
    case "camera": toggleCamera(); break;
    case "goal": startGoal(arg, sel); break;
    case "test": if (sel?.kind === "skill") startAssessment(sel); else toast("Select a skill first (the mastery form, 8)."); break;
    case "listen": listen(); break;
    case "challenge": challengeClaim(arg || sel?.label); break;
    case "approve": if (sel?.status === "awaiting_approval") act("Approved: ALTER ran it", () => api(`/v1/tasks/${sel.id}/approve`, { method: "POST" })); else toast("Select a task that is waiting for you."); break;
    case "deny": if (sel?.status === "awaiting_approval") act("Denied", () => api(`/v1/tasks/${sel.id}/deny`, { method: "POST" })); else toast("Select a task that is waiting for you."); break;
    case "isolate": toggleIsolate(); break;
    case "expand": expand(); break;
    case "putback": putBack(); break;
    case "clear": S.isolate = false; select(-1); clearSearch(); break;
    case "halt": if (confirm("Stop-all: no tool runs until you resume. Go on?")) actUndo("Stop-all is on", () => api("/v1/autonomy/halt", { method: "POST" }), () => api("/v1/autonomy/resume", { method: "POST" })); break;
    case "resume": act("Stop-all lifted", () => api("/v1/autonomy/resume", { method: "POST" })); break;
    case "refresh": refresh(); break;
    case "help": default: help(); break;
  }
}
async function startGoal(objective, sel) {
  if (STATIC) { toast(READONLY); return; }
  if (!objective) { toast("Say what the goal is: :goal <objective>"); return; }
  const projects = S.model.entities.filter(e => e.kind === "project");
  const pid = sel?.project || (projects.length === 1 ? projects[0].id : null);
  if (!pid) { toast("Select something in the project this goal belongs to, then try again."); return; }
  await act("Run started: its agents are in the execution form, waiting for you to advance them", () => api(`/v1/projects/${pid}/runs`, { method: "POST", body: { objective } }));
  setTimeout(() => setForm("execution"), 900);
}
function help() {
  const el = $("#help");
  if (el.classList.contains("show")) { closeHelp(); return; }
  const k = (keys, what) => `<dt>${keys.split(" ").map(x => `<kbd>${x}</kbd>`).join(" ")}</dt><dd>${what}</dd>`;
  el.innerHTML = `<button class="x" id="help-close" aria-label="Close help (Esc)">×</button><span class="caps">help</span><h2>${STATIC ? "Search the demonstration" : "Talk to it, or type"}</h2>
    <div class="cols"><div>
      <h3>${STATIC ? "Search" : "Talk"}</h3><dl>${STATIC ? "" : k("K", "start or end a spoken conversation")}${STATIC ? "" : k("V", "speak one search or question")}${k("/ :", STATIC ? "search the made-up records" : "type instead: search, end with ? to ask, : for commands")}${k("Esc", STATIC ? "close this" : "stop talking, close this")}</dl>
      <h3>Move</h3><dl>${k("drag", "turn")}${k("right-drag", "move")}${k("wheel", "zoom")}${k("R", "reset view")}${k("U", "undo a hand move")}${STATIC ? "" : k(`${MODKEY}Z`, "take back the last action that can be")}${k("[ ]", "point size")}${k("L", "light")}</dl>
    </div><div>
      <h3>Forms</h3><dl>${k("1 – 9, 0", "switch form")}${k("Z", "time-lapse")}${k("W", "week by week")}${k("S", "keep this place (more → places)")}${k("B", "calibration")}</dl>
      <h3>Records</h3><dl>${k("click", "inspect")}${k("⌘ click", "path to a second record")}${k("I E P", "isolate, expand, put back")}${STATIC ? "" : k("T", "test a skill (select it first)")}</dl>
      <h3>More</h3><dl>${k("G H", "hands, gesture tour")}${k("C", "camera hands")}${k("X", "headset preview")}</dl>
    </div></div>
    ${STATIC ? "" : `<div class="priv"><p><b>Voice and privacy.</b> ${esc(voicePrivacy().join(" "))}</p>
    <p>If MAYANK talks over itself without headphones, its own voice is reaching the microphone: use headphones, or press K to end.</p></div>`}`;
  el.classList.add("show"); $("#help-close").onclick = closeHelp; $("#help-close").focus();
}
function closeHelp() { $("#help").classList.remove("show"); const b = $("#helpbtn"); b && b.focus(); }

document.addEventListener("keydown", e => {
  if (e.target === q || ["TEXTAREA", "INPUT", "SELECT"].includes(e.target.tagName)) return;
  const dialog = e.target.closest && e.target.closest("#assess, #calib, #weeks, #help, #talknotice, #kernel");
  if (dialog) {                          // keys inside a dialog stay there
    if (e.key === "Escape" || (dialog.id === "calib" && (e.key === "b" || e.key === "B")) || (dialog.id === "weeks" && (e.key === "w" || e.key === "W")) || (dialog.id === "kernel" && (e.key === "a" || e.key === "A"))) {
      e.preventDefault();
      if (dialog.id === "kernel") closeKernel(); else if (dialog.id === "calib") closeCalibration(); else if (dialog.id === "weeks") closeWeeks(); else if (dialog.id === "help") closeHelp(); else if (dialog.id === "talknotice") hideNotice(); else endAssessment();
    }
    return;
  }
  if ((e.metaKey || e.ctrlKey) && !e.shiftKey && !e.altKey && (e.key === "z" || e.key === "Z") && !STATIC) { e.preventDefault(); undoLast(); return; }
  if (e.metaKey || e.ctrlKey || e.altKey) return;   // ⌘0, ⌘1… belong to the browser (zoom, tabs), not to the forms
  if (typeahead(e)) return;          // a sentence typed where no box has focus goes to the box, not to the shortcuts
  shortcut(e);
});
// Typing where no box has focus: almost every letter is a shortcut (C the camera, V and K the microphone, H the tour),
// so a sentence typed there used to set off a dozen of them. A key that could start a word now waits a quarter of a
// second: a second character that soon is typing, and both go to the search box with no shortcut fired; a key on its
// own is the shortcut, a quarter of a second later. Keys no sentence starts with, held keys, and keys that are not
// characters (Escape, the arrows) act at once.
const TYPED = { held: "", timer: 0 };
const TYPED_MS = 250;
function typeahead(e) {
  const k = e.key;
  if (k.length !== 1 || k === " " || e.repeat || "/:[]?".includes(k)) {
    if (TYPED.timer) { clearTimeout(TYPED.timer); TYPED.timer = 0; const held = TYPED.held; TYPED.held = ""; shortcut({ key: held, preventDefault() {} }); }
    return false;
  }
  e.preventDefault();
  if (TYPED.timer) {                                   // a second character this soon: typing
    clearTimeout(TYPED.timer); TYPED.timer = 0;
    q.focus(); q.value += TYPED.held + k; TYPED.held = "";
    q.dispatchEvent(new Event("input", { bubbles: true }));
    return true;
  }
  TYPED.held = k;
  TYPED.timer = setTimeout(() => {
    TYPED.timer = 0; const held = TYPED.held; TYPED.held = "";
    const at = document.activeElement;                // the person went to a box meanwhile: not a shortcut
    if (at && (at === q || ["TEXTAREA", "INPUT", "SELECT"].includes(at.tagName))) return;
    shortcut({ key: held, preventDefault() {} });
  }, TYPED_MS);
  return true;
}
function shortcut(e) {
  const n = e.key === "0" ? 10 : +e.key;
  if (n >= 1 && n <= FORMS.length) { stopStory(); setForm(FORMS[n - 1]); chooseForm(FORMS[n - 1]); hintOnce("form", "The same records, arranged another way. Keys 1 to 0 switch between the ten forms."); }
  else if (e.key === "/" || e.key === ":") { e.preventDefault(); q.focus(); if (e.key === ":") { q.value = ":"; showCommands(":"); } }   // typing is one key away from anywhere
  else if (e.key === "Escape") { if (TALK.on) endTalk(); else if (listening) listening.abort(); if (KER.open) closeKernel(); if ($("#weeks").classList.contains("show")) closeWeeks(); stopStory(); if (R.immersive) setImmersive(false); setMore(false); hideNotice(); stopSpeech(); if (GATHER.on) putBack(); S.isolate = false; select(-1); clearSearch(); if ($("#intent").classList.contains("show")) { intentStrip(null); S.answerSent = null; } }
  else if (e.key === "i" || e.key === "I") toggleIsolate();
  else if (e.key === "e" || e.key === "E") expand();
  else if (e.key === "p" || e.key === "P") putBack();
  else if (e.key === "[") R.scale = Math.max(0.4, R.scale / 1.2);
  else if (e.key === "]") R.scale = Math.min(3, R.scale * 1.2);
  else if (e.key === "l" || e.key === "L") $("#light").click();
  else if (e.key === "r" || e.key === "R") $("#reset").click();
  else if (e.key === "?") help();
  else if (e.key === "t" || e.key === "T") { const sel = S.selected >= 0 ? S.model.entities[S.selected] : null; if (sel?.kind === "skill") startAssessment(sel); }
  else if (e.key === "v" || e.key === "V") listen();
  else if (e.key === "g" || e.key === "G") setHands(!XR.hands);
  else if (e.key === "z" || e.key === "Z") toggleTimelapse();
  else if (e.key === "w" || e.key === "W") toggleWeeks();
  else if (e.key === "s" || e.key === "S") keepPlace();
  else if (e.key === "k" || e.key === "K") toggleTalk();
  else if ((e.key === "a" || e.key === "A") && !STATIC) toggleKernel();
  else if (e.key === "c" || e.key === "C") toggleCamera();
  else if (e.key === "h" || e.key === "H") startTour();
  else if (e.key === "b" || e.key === "B") toggleCalibration();
  else if (e.key === "u" || e.key === "U") undoHandMove();
  else if (e.key === "x" || e.key === "X") setImmersive(!R.immersive);
  else if ((e.key === "m" || e.key === "M") && R.immersive) { R.showRoom = !R.showRoom; xrCaption(""); }
  else if (R.immersive && e.key.startsWith("Arrow")) {
    if (e.key === "ArrowLeft") R.head.yaw -= 0.08; if (e.key === "ArrowRight") R.head.yaw += 0.08;
    if (e.key === "ArrowUp") R.head.pitch = Math.min(0.6, R.head.pitch + 0.06); if (e.key === "ArrowDown") R.head.pitch = Math.max(-0.7, R.head.pitch - 0.06);
  }
}

// ------------------------------------------------------------------ assessments: written and marked by MAYANK
let A = null;
function startAssessment(e) {
  const gen = generatorFor(e.label);
  if (!gen) { toast("MAYANK has no generator for this skill yet."); return; }
  select(-1);
  A = { e, gen, d: difficultyFor(e.meta.p_mastery || 0), n: 0, right: 0, item: null, answered: false, conf: null };
  R.light = 0.45;                       // the field steps back: nothing on screen helps you answer
  $("#assess").classList.add("show");
  $("#as-skill").textContent = e.meta.path ? e.meta.path.join(" / ") : e.label;
  $("#as-rule").textContent = "Answer from your own head. MAYANK wrote this question and computed its answer itself; no model is involved, and the working appears only after you answer. "
    + (STATIC ? "This is a snapshot, so nothing is recorded: practice only." : "Your result is recorded as an unassisted check, and only unassisted checks move mastery.")
    + " Before you check, say how sure you are: it is kept beside the answer, and calibration compares the two.";
  nextQuestion();
}
const SURE = [...document.querySelectorAll("#as-sure [role=radio]")];
function setSure(c, focus = false) {   // a radio group: one tab stop, arrows move, Enter checks the answer
  if (A) A.conf = c;
  SURE.forEach((b, k) => {
    const on = c != null && Math.abs(+b.dataset.c - c) < 1e-9;
    b.setAttribute("aria-checked", on ? "true" : "false");
    b.tabIndex = on || (c == null && k === 0) ? 0 : -1;
    if (on && focus) b.focus();
  });
  $("#as-sure-msg").textContent = "";
}
SURE.forEach((b, k) => {
  b.onclick = () => setSure(+b.dataset.c);
  b.onkeydown = ev => {
    const d = ["ArrowRight", "ArrowDown"].includes(ev.key) ? 1 : ["ArrowLeft", "ArrowUp"].includes(ev.key) ? -1 : 0;
    if (d) { ev.preventDefault(); setSure(+SURE[(k + d + SURE.length) % SURE.length].dataset.c, true); }
    else if (ev.key === "Enter") { ev.preventDefault(); if (!A || !A.conf) setSure(+b.dataset.c, true); submitAnswer(); }
  };
});
function nextQuestion() {
  A.item = A.gen(A.d, Math.random); A.answered = false; setSure(null);
  $("#as-q").textContent = A.item.q;
  $("#as-a").value = ""; $("#as-a").placeholder = ANSWER_HINT[A.item.kind];
  $("#as-result").innerHTML = ""; $("#as-submit").textContent = "check my answer";
  $("#as-level").textContent = ["level 1 of 3", "level 2 of 3", "level 3 of 3"][A.d];
  $("#as-a").focus();
}
async function submitAnswer() {
  if (!A) return;
  if (A.answered) { nextQuestion(); return; }
  if (!$("#as-a").value.trim()) { $("#as-a").focus(); return; }
  if (A.conf == null) {
    $("#as-sure-msg").textContent = "How sure are you? Pick one before you check: it is kept beside your answer.";
    (SURE.find(b => b.tabIndex === 0) || SURE[0]).focus();
    return;
  }
  const ok = checkAnswer(A.item, $("#as-a").value);
  A.answered = true; A.n++; if (ok) A.right++;
  const shown = A.item.kind === "number" ? +A.item.answer.toFixed(4) : A.item.answer;
  $("#as-result").innerHTML = `<div class="${ok ? "right" : "wrong"}">${ok ? "Right." : `Not quite: the answer is ${esc(shown)}.`} <span style="color:var(--ink3)">You said ${pct(A.conf)} sure.</span></div><div class="body">${esc(A.item.why)}</div>`;
  $("#as-score").textContent = `${A.right} of ${A.n} this session`;
  $("#as-submit").textContent = "next question";
  A.d = Math.max(0, Math.min(2, A.d + (ok ? 1 : -1)));
  if (!STATIC) {
    try { const r = await api("/v1/mayank/tests/answer", { method: "POST", body: { skill: rawSkill(A.e), correct: ok, confidence: A.conf } });
          $("#as-score").textContent += ` · recorded, with how sure you were · mastery now ${Math.round(r.p_mastery * 100)}%`; scheduleRefresh(600); }
    catch (err) { $("#as-score").textContent += ` · not recorded: ${err.message}`; }
  }
}
function endAssessment() { $("#assess").classList.remove("show"); A = null; R.light = 1; }
$("#as-submit").onclick = submitAnswer;
$("#as-close").onclick = endAssessment;
// Enter is consumed here: if it moves focus to the confidence choice, it must not also press a choice there
$("#as-a").addEventListener("keydown", ev => { if (ev.key === "Enter") { ev.preventDefault(); submitAnswer(); } if (ev.key === "Escape") endAssessment(); });

// ------------------------------------------------------------------ voice (Web Speech, where the browser has it)
const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
let listening = null;
if (!SR) $("#mic").style.display = "none";
// Talk needs a recognizer and a model to ask. Without them (no recognizer, or a read-only snapshot) the invitation
// becomes typing, and says why.
const VOICE_OK = !!SR && !STATIC;
document.body.classList.toggle("typing-first", !VOICE_OK);
if (!VOICE_OK) {
  $("#talkline").textContent = STATIC ? "Search the demonstration" : "Type to MAYANK";
  $("#talksub").textContent = STATIC ? (SMALL ? "Made-up records, read-only." : "Made-up records, read-only. Asking and talking need ALTER on your own computer.")
                                     : (SMALL ? "No speech recognition here." : "This browser has no speech recognition (Chrome and Safari do).");
}
$("#voicetext").addEventListener("click", () => { if (VOICE_OK) $("#talkbtn").click(); else q.focus(); });   // the words were dead text
const phBase = () => VOICE_OK ? "Type instead" : (SMALL ? "Search, or :" : "Search what ALTER knows, ask, or : for a command");
q.placeholder = phBase();
q.addEventListener("focus", () => { $("#cmd").classList.add("typing"); q.placeholder = SMALL ? "Search, ask (end with ?), or :" : "Search what ALTER knows · end with ? to ask · : for commands"; });
$("#cmd").addEventListener("focusout", ev => {   // typing mode lasts while focus is anywhere in the dock's input (the field, its mic)
  if ($("#cmd").contains(ev.relatedTarget) && ev.relatedTarget !== $("#talkbtn")) return;
  $("#cmd").classList.remove("typing"); if (!listening) q.placeholder = phBase();
});

// What leaves this machine, said before the first use. Recognition is the browser's: the page cannot see where it
// happens, so the notice says what the Web Speech spec and MDN say, and names Chrome only where it is Chrome.
function voicePrivacy() {
  const ua = navigator.userAgent, chrome = /Chrome\//.test(ua) && !/Edg\/|OPR\//.test(ua);
  const where = chrome ? "By default, Chrome sends your audio to Google's servers to recognise it."
                       : "Your browser decides where speech is recognised: it may send your audio to its speech service, or process it on this device.";
  let reply = NV.on ? "Replies are spoken by a voice that runs on this computer; their text stays here." : "";
  try { const v = pickVoice(); if (!NV.on && v && !v.localService) reply = "The spoken reply uses a network voice, so the reply text goes to that voice's provider."; } catch (_) {}
  return [where + " MAYANK does not record audio: it reads only how loud the microphone is, in this tab, to show it is listening.",
          "Your words, and the records ALTER selects for them, go to the model you allow, through ALTER's routing." + (reply ? " " + reply : "")];
}
const NOTICE_KEY = "mayank.voice.noticed";
function hideNotice() { $("#talknotice").classList.remove("show"); }
function voiceGate(go) {
  if (localGet(NOTICE_KEY, "")) { go(); return; }
  const n = $("#talknotice"), [a, b] = voicePrivacy();
  n.innerHTML = `<span class="caps">before you talk</span><h3>What leaves this computer</h3><p>${esc(a)}</p><p>${esc(b)}</p>
    <div class="acts"><button class="primary" id="vn-go">Turn the microphone on</button><button id="vn-no">Not now</button></div>`;
  n.classList.add("show");
  $("#vn-go").onclick = () => { localSet(NOTICE_KEY, "1"); hideNotice(); go(); };
  $("#vn-no").onclick = () => { hideNotice(); $("#talkbtn").focus(); };
  $("#vn-go").focus();
}

// The microphone level: a real signal, read only while the person has asked it to listen. getUserMedia is called
// from their click or key, the stream goes only to an AnalyserNode (never to the speakers, never recorded or sent),
// and the tracks are stopped the moment talk or voice search ends.
const MIC = { stream: null, ctx: null, an: null, buf: null, opening: false, level: 0, error: "" };
async function micOpen() {
  if (MIC.stream || MIC.opening || !navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) return;
  MIC.opening = true; MIC.error = "";
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
    if (!(TALK.on || listening)) { stream.getTracks().forEach(t => t.stop()); return; }   // it ended while the browser was asking
    const AC = window.AudioContext || window.webkitAudioContext, ctx = new AC(), an = ctx.createAnalyser();
    an.fftSize = 1024; an.smoothingTimeConstant = 0;
    ctx.createMediaStreamSource(stream).connect(an);
    Object.assign(MIC, { stream, ctx, an, buf: new Float32Array(an.fftSize) });
    stream.getAudioTracks()[0].addEventListener("ended", micClose);
    if (ctx.state === "suspended") ctx.resume();
  } catch (err) { MIC.error = err.name || String(err); }
  finally { MIC.opening = false; syncMic(); }
}
function micClose() {
  if (MIC.stream) MIC.stream.getTracks().forEach(t => t.stop());
  if (MIC.ctx) MIC.ctx.close().catch(() => {});
  Object.assign(MIC, { stream: null, ctx: null, an: null, buf: null, level: 0 });
  syncMic();
}
function micReadLevel(dt) {   // RMS of the live signal -> 0..1 (-55 dBFS to -15 dBFS): quick attack, slow release
  if (!MIC.an) return null;
  MIC.an.getFloatTimeDomainData(MIC.buf);
  let sum = 0; for (let i = 0; i < MIC.buf.length; i++) sum += MIC.buf[i] * MIC.buf[i];
  const raw = Math.max(0, Math.min(1, (20 * Math.log10(Math.sqrt(sum / MIC.buf.length) + 1e-6) + 55) / 40));
  MIC.level += (raw - MIC.level) * (1 - Math.exp(-dt / (raw > MIC.level ? 0.04 : 0.3)));
  return MIC.level;
}
window.addEventListener("pagehide", micClose);
// One place that says whether the microphone is on, and shows it.
function syncMic() {
  const want = TALK.on || !!listening;
  if (want && !MIC.stream) micOpen(); else if (!want && MIC.stream) { micClose(); return; }
  const live = !!MIC.stream || !!listening || !!S.talkRec;
  $("#micstate").classList.toggle("show", live);
  $("#micwhy").textContent = TALK.on ? " · K or Esc to end" : "";
  $("#talkbtn").classList.toggle("on", TALK.on); $("#talkbtn").setAttribute("aria-pressed", String(TALK.on));
  $("#mic").classList.toggle("on", !!listening);
  if (!live) $("#cmd").style.setProperty("--lvl", "0");
  dock();
}
// The voice is always in one of five states, each read from something that is actually happening, never from a
// timer pretending: listening (a recognizer is running), thinking (a spoken question is with ALTER), speaking (a
// reply is playing), stopped (it has just ended: for a moment the dock says so, and that the microphone is off,
// which it says only once the microphone really is closed), and off. The dock shows the state, the button wears it,
// and it is said once, politely, for anyone not looking at the dock.
const VS = { state: "", said: "", stoppedAt: -1e9, why: "", asked: 0 };
const STOPPED_MS = 2600;
function voiceState(now = performance.now()) {
  if (TALK.on) return TALK.phase === "thinking" || TALK.phase === "speaking" ? TALK.phase : "listening";
  if (listening) return "listening";
  if (VS.asked > 0) return "thinking";
  if (S.speaking) return "speaking";
  return now - VS.stoppedAt < STOPPED_MS ? "stopped" : "off";
}
function voiceStopped(why = "") { VS.stoppedAt = performance.now(); VS.why = why; }
function dock() {
  if (!VOICE_OK) return;
  const st = voiceState(), talk = TALK.on, micOff = !MIC.stream && !MIC.opening;
  const [t, sub] = {
    off: ["Talk to MAYANK", "Click, or press K"],
    listening: talk ? ["Listening", "Say “stop talking” to end"] : ["Listening", "Say a search or a question"],
    thinking: ["Thinking", "Asking through ALTER"],
    speaking: talk ? ["Speaking", "Talk over me to interrupt"] : ["Speaking", "Esc to stop it"],
    stopped: ["Stopped", VS.why || (micOff ? "Microphone off" : "Closing the microphone…")],
  }[st];
  $("#talkline").textContent = t; $("#talksub").textContent = sub;
  $("#cmd").dataset.voice = st;
  $("#talkbtn").setAttribute("aria-label", talk ? "End the conversation (K)" : "Talk to MAYANK (K)");
  VS.state = st;
  const said = { off: "", listening: "Listening.", thinking: "Thinking.", speaking: "Speaking.",
                 stopped: `Stopped.${VS.why ? " " + VS.why + "." : micOff ? " The microphone is off." : ""}` }[st];
  const live = $("#voicestate");                      // (dock runs from the frame loop: a missing element must not stop it)
  if (said !== VS.said) { VS.said = said; if (said && live) live.textContent = said; }   // once per change, and again if the microphone closes after
}
function listen() {
  if (!SR) { toast("This browser has no speech recognition. Chrome and Safari do."); return; }
  if (listening) { listening.stop(); return; }
  voiceGate(startListen);
}
function startListen() {
  if (listening) return;
  const rec = new SR();
  rec.lang = navigator.language || "en-US"; rec.interimResults = true; rec.maxAlternatives = 1;
  listening = rec; $("#mic").classList.add("on"); q.placeholder = "Listening…";
  rec.onresult = ev => {
    const res = ev.results[ev.results.length - 1], text = res[0].transcript.trim();
    q.value = text;
    if (res.isFinal) {
      if (QUESTION.test(text) && !STATIC) askMayank(text, { spoken: true });
      else runSearch(text);
    }
  };
  rec.onerror = ev => { if (ev.error !== "aborted") toast(`Voice: ${ev.error}`); };   // aborted: the person's own Escape
  rec.onend = () => { listening = null; q.placeholder = phBase(); voiceStopped(); syncMic(); };
  rec.start(); syncMic();
}
// ------------------------------------------------------------------ the natural voice (voice.py), on this computer
// When ALTER has its natural voice installed, a reply is spoken by it: each sentence is made on this computer
// (POST /v1/mayank/voice) and played through Web Audio while the next one is made. The body hears the real
// audio: an AnalyserNode gives its loudness, and each rise sends a wave down from the head. A cancel stops
// the sound at once and drops what was still being made. If the voice is missing or fails, the browser's voice speaks.
const NV = { on: false, voice: null, ctx: null, an: null, buf: null, src: null, ctrl: null, level: 0, id: 0, tick: null };
async function natCheck() {
  if (STATIC) return;
  try {
    const st = await api("/v1/mayank/voice"); NV.on = !!st.installed; NV.voice = st.default || null;
    let saved = null; try { saved = localStorage.getItem(VOICE_KEY); } catch (_) {}
    if (NV.on && saved && (st.voices || []).includes(saved)) NV.voice = saved;
    if (NV.on) voicePicker(st.voices || [], NV.voice);
  } catch (_) { NV.on = false; }
}
// Kokoro's voice names: af_heart is American English, female, "Heart".
const VOICE_KEY = "mayank.voice", ACCENT = { a: "US", b: "UK" }, GENDER = { f: "female", m: "male" };
function voiceLabel(v) {
  const m = /^([ab])([fm])_(.+)$/.exec(v);
  return m ? `${m[3][0].toUpperCase()}${m[3].slice(1)} · ${ACCENT[m[1]]}, ${GENDER[m[2]]}` : v;
}
function voicePicker(voices, current) {
  const sel = $("#voicesel"); if (!sel || !voices.length) return;
  sel.innerHTML = voices.map(v => `<option value="${esc(v)}"${v === current ? " selected" : ""}>${esc(voiceLabel(v))}</option>`).join("");
  $("#voicegrp").hidden = false;
  sel.onchange = () => { NV.voice = sel.value; try { localStorage.setItem(VOICE_KEY, sel.value); } catch (_) {} };
  $("#voicehear").onclick = () => speak("Hi. This is how I'll sound when I answer you.");
}
function natStop() {
  NV.id++;
  try { if (NV.ctrl) NV.ctrl.abort(); } catch (_) {}
  try { if (NV.src) NV.src.stop(); } catch (_) {}
  if (NV.tick) { clearInterval(NV.tick); NV.tick = null; }
  NV.src = null; NV.level = 0;
}
function sentences(text) {
  return (String(text).match(/[^.!?]+[.!?]+["'\u201d)\]]*|[^.!?]+$/g) || []).map(x => x.trim()).filter(Boolean);
}
async function natFetch(text, signal) {
  const r = await fetch("/v1/mayank/voice", { method: "POST", signal,
    headers: { Authorization: "Bearer " + token, "Content-Type": "application/json" }, body: JSON.stringify({ text, voice: NV.voice }) });
  if (!r.ok) throw new Error(`voice ${r.status}`);
  return NV.ctx.decodeAudioData(await r.arrayBuffer());
}
async function natSpeak(text, { onRise } = {}) {
  const parts = sentences(text);
  if (!parts.length) return;
  const id = ++NV.id; NV.ctrl = new AbortController();
  NV.ctx = NV.ctx || new (window.AudioContext || window.webkitAudioContext)();
  if (NV.ctx.state === "suspended") await NV.ctx.resume();
  if (!NV.an) { NV.an = NV.ctx.createAnalyser(); NV.an.fftSize = 1024; NV.an.connect(NV.ctx.destination); NV.buf = new Float32Array(NV.an.fftSize); }
  let prev = 0;
  NV.tick = setInterval(() => {                       // the loudness of what is actually playing
    if (!NV.src) { NV.level = 0; return; }
    NV.an.getFloatTimeDomainData(NV.buf);
    let e = 0; for (let i = 0; i < NV.buf.length; i++) e += NV.buf[i] * NV.buf[i];
    const db = 10 * Math.log10(e / NV.buf.length + 1e-10);
    NV.level = Math.max(0, Math.min(1, (db + 50) / 35));
    if (NV.level > 0.35 && prev <= 0.25) { R.pulseWave(0, 0.4 + 0.6 * NV.level); if (onRise) onRise(); }
    prev = NV.level;
  }, 50);
  try {
    let next = natFetch(parts[0], NV.ctrl.signal);
    for (let k = 0; k < parts.length; k++) {
      const audio = await next;
      if (id !== NV.id) return;
      if (k + 1 < parts.length) next = natFetch(parts[k + 1], NV.ctrl.signal);   // made while this one plays
      next && next.catch(() => {});
      await new Promise(res => {
        const src = NV.ctx.createBufferSource(); src.buffer = audio; src.connect(NV.an);
        src.onended = () => res(); NV.src = src; S.speaking = 1; src.start();
      });
      if (id !== NV.id) return;
    }
  } finally {
    if (id === NV.id) { if (NV.tick) { clearInterval(NV.tick); NV.tick = null; } NV.src = null; NV.level = 0; S.speaking = 0; R.clearWaves(); }
  }
}

// Speech the body can see: `speaking` is true only while an utterance is actually playing (onstart to
// onend), each word boundary the engine reports sends a wave down from the head, and a cancel stops it at once.
// What a voice should say: no stand-in tags, note markers, record ids, links or markdown.
function speakable(text) {
  return String(text || "")
    .replace(/```[\s\S]*?```/g, " ")
    .replace(/^\s*\[mock model\][^\n]*$/gim, " ")
    .replace(/\[(?:\d+|n)\]/g, " ")
    .replace(/https?:\/\/\S+/g, " ")
    .replace(/\b(?:mem|clm|ch|deb|goal|plog|bev|run|task|int)_[A-Za-z0-9]+(?:\/[a-z]\d+)?/g, " ")
    .replace(/[*_`#>|]+/g, " ")
    .replace(/\(\s*\)|\[\s*\]/g, " ")
    .replace(/\s+([.,;:!?])/g, "$1")
    .replace(/\s+/g, " ").trim();
}
// The most natural voice this browser offers, on this device first. Novelty voices never.
const NOVELTY = /^(albert|bad news|bahh|bells|boing|bubbles|cellos|fred|good news|jester|junior|kathy|organ|ralph|superstar|trinoids|whisper|wobble|zarvox|eddy|flo|grandma|grandpa|reed|rocko|sandy|shelley)\b/i;
const NATURAL = ["ava", "zoe", "allison", "evan", "nathan", "samantha", "serena", "daniel", "kate", "oliver", "karen", "moira", "tessa"];
function pickVoice() {
  let vs = [];
  try { vs = speechSynthesis.getVoices(); } catch (_) { return null; }
  const lang = (navigator.language || "en-US").slice(0, 2).toLowerCase();
  const score = v => {
    if (NOVELTY.test(v.name)) return -1;
    let s = (v.lang || "").toLowerCase().startsWith(lang) ? 10 : 0;
    if (/premium/i.test(v.name)) s += 8; else if (/enhanced|natural|neural/i.test(v.name)) s += 6;
    const k = NATURAL.findIndex(n => v.name.toLowerCase().startsWith(n));
    if (k >= 0) s += 4 - k * 0.2;
    if (v.localService) s += 3;             // on this device first: the reply text stays here
    return s;
  };
  return vs.filter(v => score(v) >= 0).sort((a, b) => score(b) - score(a))[0] || null;
}
function stopSpeech() {
  natStop();
  S.speakId++; S.speaking = 0; R.clearWaves();
  if (window.speechSynthesis) speechSynthesis.cancel();
}
function utter(text, max, { onEnd } = {}) {
  const u = new SpeechSynthesisUtterance(String(text).slice(0, max)), id = ++S.speakId, v = pickVoice();
  try { if (v) { u.voice = v; u.lang = v.lang; } } catch (_) {}   // a voice the engine refuses: keep its default
  u.rate = 1.0; u.pitch = 1.0;
  u.onstart = () => { if (S.speakId === id) S.speaking = 1; };
  u.onboundary = ev => { if (S.speakId === id && S.speaking && (!ev.name || ev.name === "word")) { R.pulseWave(0, 0.8); S.wordBeat = 1; } };
  u.onend = u.onerror = () => { if (S.speakId === id) { S.speaking = 0; R.clearWaves(); } if (onEnd) onEnd(); };
  return u;
}
function speak(text) {
  if (NV.on) { stopSpeech(); natSpeak(text).catch(err => { if (err.name !== "AbortError") browserSpeak(text); }); return; }
  browserSpeak(text);
}
function browserSpeak(text) {
  if (!window.speechSynthesis) return;
  speechSynthesis.cancel(); S.speaking = 0;
  speechSynthesis.speak(utter(text, 900));
}
$("#mic").onclick = listen;

// ------------------------------------------------------------------ time-lapse: your history, record by record
const TL = { on: false, playing: false, u: 0, now: 0, tnum: [], tend: [], times: [], events: [], evAt: 0, speed: 1, lastLines: 0 };
async function toggleTimelapse() {
  if (TL.on) return endTimelapse();
  const ents = S.model.entities;
  TL.tnum = ents.map(e => e.t ? Date.parse(e.t) : null);
  TL.tend = ents.map(e => e.t_end ? Date.parse(e.t_end) : null);
  let events = [];
  try {
    events = STATIC ? (await (await fetch(STATIC.replay)).json()).events : (await api("/v1/mayank/history")).events;
  } catch (_) { events = []; }
  TL.events = events.map(ev => ({ ...ev, tn: Date.parse(ev.ts) })).filter(ev => !isNaN(ev.tn)).sort((a, b) => a.tn - b.tn);
  // the slider moves through records, not empty months: time is warped by where things happened
  TL.times = [...TL.tnum.filter(x => x != null), ...TL.events.map(e => e.tn)].sort((a, b) => a - b);
  if (TL.times.length < 2) { toast("Not enough dated records for a time-lapse yet."); return; }
  TL.on = true; TL.playing = true; TL.u = 0; TL.evAt = 0; TL.now = TL.times[0] - 1;
  select(-1); putBack();
  $("#timebar").classList.add("show"); $("#tlbtn").classList.add("on");
  updateState(); buildLines(); drawTimebar();
}
function endTimelapse() {
  TL.on = false; TL.playing = false;
  $("#timebar").classList.remove("show"); $("#tlbtn").classList.remove("on");
  updateState(); buildLines();
}
function timeAt(u) {
  const n = TL.times.length, x = Math.max(0, Math.min(1, u)) * (n - 1), k = Math.floor(x);
  return k >= n - 1 ? TL.times[n - 1] : TL.times[k] + (TL.times[k + 1] - TL.times[k]) * (x - k);
}
function setTimelapse(u) {
  const before = TL.now;
  TL.u = Math.max(0, Math.min(1, u)); TL.now = timeAt(TL.u);
  if (TL.now > before) {
    S.model.entities.forEach((e, i) => { const tn = TL.tnum[i]; if (tn != null && tn > before && tn <= TL.now) S.act[i] = 1; });
    while (TL.evAt < TL.events.length && TL.events[TL.evAt].tn <= TL.now) {
      const ev = TL.events[TL.evAt++];
      if (TL.evAt % 2 === 0 || TL.events.length < 400) onEvent({ ...ev, payload: ev.payload || {} }, { replay: true });
    }
  } else if (TL.now < before) {                  // scrubbing back: replay events from the new moment
    TL.evAt = TL.events.findIndex(ev => ev.tn > TL.now); if (TL.evAt < 0) TL.evAt = TL.events.length;
  }
  if (S.form === "mastery") masteryAt(TL.now);
  updateState();
  const nowMs = performance.now();
  if (nowMs - TL.lastLines > 180) { TL.lastLines = nowMs; buildLines(); }
  drawTimebar();
}
function masteryAt(t) {   // in the mastery form, each skill stands as high as it was at that moment
  const to = R.layers.entities.cpu.to.slice(), cur = R.currentPositions("entities");
  let moved = false;
  S.model.entities.forEach((e, i) => {
    if (e.kind !== "skill") return;
    const hist = e.meta.history || [];
    let p = 0;
    for (const [ts, pv] of hist) { if (Date.parse(ts) <= t) p = pv; else break; }
    const y = MASTERY.base + p * MASTERY.rise;
    if (Math.abs(to[i * 3 + 1] - y) > 0.004) { to[i * 3 + 1] = y; moved = true; }
  });
  if (moved) { R.updateTargets("entities", cur, to); R.startMorph(500); }
}
function tickTimelapse(dt) {
  if (!TL.on || !TL.playing) return;
  const u = TL.u + dt / 42 * TL.speed;
  setTimelapse(u);
  if (u >= 1) { TL.playing = false; drawTimebar(); }
}
function drawTimebar() {
  const shown = TL.tnum.filter(x => x == null || x <= TL.now).length;
  const d = new Date(TL.now);
  $("#tl-date").textContent = isNaN(d) ? "" : d.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
  $("#tl-count").textContent = `${shown} of ${S.model.entities.length} records`;
  $("#tl-slider").value = Math.round(TL.u * 1000);
  $("#tl-play").textContent = TL.playing ? "pause" : (TL.u >= 1 ? "replay" : "play");
  document.querySelectorAll("#timebar .speed").forEach(b => b.classList.toggle("on", +b.dataset.s === TL.speed));
}
$("#tl-play").onclick = () => { if (TL.u >= 1) { TL.u = 0; TL.evAt = 0; TL.now = TL.times[0] - 1; } TL.playing = !TL.playing; drawTimebar(); };
$("#tl-slider").oninput = ev => { TL.playing = false; setTimelapse(+ev.target.value / 1000); };
$("#tl-close").onclick = endTimelapse;
document.querySelectorAll("#timebar .speed").forEach(b => b.onclick = () => { TL.speed = +b.dataset.s; drawTimebar(); });

// ------------------------------------------------------------------ talk: a spoken conversation
// listen -> ask -> speak, and listen again. While it speaks a second recognizer stays armed: the person's speech
// (the recognizer's speechstart or a result, above a real microphone level when we have one) cancels the speech
// and the animation at once, and that same recognizer carries on listening to what they say.
const TALK = { on: false, phase: "", cur: null, speakDone: null };
const BARGE_MIN = 0.3;   // mic level (0..1) below which a "speech start" is taken for MAYANK's own voice coming back
function setPhase(p) { TALK.phase = p; dock(); }
function talkCap(text) { const el = $("#talkcap"); el.textContent = text; el.classList.toggle("show", TALK.on && !!text); }
function toggleTalk() {
  if (TALK.on) { endTalk(); return; }
  if (STATIC) { toast(READONLY); return; }
  if (!SR) { toast("This browser has no speech recognition. Chrome and Safari do."); return; }
  voiceGate(() => { if (!confirmModel()) return; TALK.on = true; syncMic(); talkListen(); });
}
function endTalk(why = "") {   // the microphone closes first, so the dock's "stopped" can say it is off
  TALK.on = false; killRec(TALK.cur); TALK.cur = null; stopSpeech(); talkCap(""); TALK.phase = ""; S.talkRec = false; voiceStopped(why); syncMic();
}
function killRec(T) { if (!T) return; T.dead = true; try { T.rec.abort(); } catch (_) {} }
function newTalkRec(barge) {
  const rec = new SR(), T = { rec, heard: "", dead: false, barge, adopted: false };
  rec.lang = navigator.language || "en-US"; rec.interimResults = true;
  rec.onstart = () => { if (!T.dead) { S.talkRec = true; syncMic(); } };
  const spoke = () => { if (!T.dead && T.barge && TALK.phase === "speaking") bargeIn(T); };
  rec.onspeechstart = spoke;
  rec.onresult = ev => {
    if (T.dead) return;
    const r = ev.results[ev.results.length - 1], text = r[0].transcript.trim();
    if (!text) return;
    spoke();
    if (TALK.phase !== "listening") return;
    T.heard = text; talkCap(`“${text}”`);
  };
  rec.onerror = ev => {
    if (T.dead) return;
    if (ev.error === "not-allowed" || ev.error === "service-not-allowed") { toast(`Voice: ${ev.error}. The browser did not allow the microphone or its speech service.`, 7000); endTalk("The browser did not allow the microphone"); return; }
    if (ev.error !== "no-speech" && ev.error !== "aborted") toast(`Voice: ${ev.error}`);
  };
  rec.onend = () => finishRec(T);
  TALK.cur = T;
  try { rec.start(); } catch (_) {}
  return T;
}
function talkListen() {
  if (!TALK.on) return;
  setPhase("listening"); talkCap("Listening… say “stop talking” to end");
  newTalkRec(false);
}
function armBarge() { if (TALK.on && TALK.phase === "speaking") newTalkRec(true); }
function finishRec(T) {   // a recognizer ended
  if (T.dead) return;
  T.dead = true; S.talkRec = false; syncMic();
  if (!TALK.on || TALK.cur !== T) return;
  if (T.barge && !T.adopted) { armBarge(); return; }   // the browser closes quiet sessions: keep one armed while it speaks
  if (!T.heard) { setTimeout(talkListen, 250); return; }
  talkRespond(T.heard);
}
function bargeIn(T) {
  if (T.adopted || TALK.phase !== "speaking") return;
  if (MIC.an && MIC.level < BARGE_MIN) return;      // too quiet to be a voice
  T.adopted = true;
  stopSpeech();                                     // speechSynthesis.cancel() and the speaking animation, now
  if (TALK.speakDone) TALK.speakDone();
  setPhase("listening"); talkCap("Listening…");
}
async function talkRespond(heard) {
  if (/^(stop talking|goodbye|stop)\b/i.test(heard)) { endTalk(); return; }
  setPhase("thinking"); talkCap("Thinking…");
  S.inflight++; let counted = false;
  try {
    const r = await api("/v1/mayank/ask", { method: "POST", body: { question: heard } });
    S.inflight--; counted = true;
    showAnswer({ question: heard, ...r }); S.answerSent = r.sent; scheduleRefresh(400);
    if (!TALK.on) return;
    if (r.test_double) { await speakLighting(TALK.toldNoModel ? "Still no real model connected." : NO_MODEL_LINE, []); TALK.toldNoModel = true; }
    else await speakLighting(speakable(r.text), r.sent);
  } catch (err) { if (!counted) { S.inflight--; counted = true; } talkCap(`could not answer: ${err.message}`); await new Promise(res => setTimeout(res, 1800)); }
  if (!TALK.on) return;
  const T = TALK.cur;
  if (T && T.barge && T.adopted) return;            // they spoke over it: that recognizer is already listening, and finishRec answers it
  killRec(T); talkListen();
}
const NO_MODEL_LINE = "There's no real model connected here, so I can't answer for real. The text on screen is a stand-in.";
function speakLighting(text, sent) {   // as it speaks, the records it was given light up one by one
  if (NV.on) {
    return new Promise(res => {
      setPhase("speaking"); talkCap(trunc(text, 150));
      const ids = (sent || []).map(id => S.model.byId.get(id)).filter(i => i != null);
      let k = 0, done = false;
      const end = () => { if (!done) { done = true; res(); } };
      TALK.speakDone = end;
      stopSpeech();
      natSpeak(text, { onRise: () => { if (ids.length) { const i = ids[k++ % ids.length]; S.act[i] = 1; S.search.set(i, 1); updateState(); } } })
        .then(end, err => { if (err.name === "AbortError" || done) return end(); NV.on = false; browserLighting(text, sent).then(end); });
      armBarge();
    });
  }
  return browserLighting(text, sent);
}
function browserLighting(text, sent) {
  return new Promise(res => {
    if (!window.speechSynthesis) return res();
    setPhase("speaking"); talkCap(trunc(text, 150));
    const ids = (sent || []).map(id => S.model.byId.get(id)).filter(i => i != null);
    let k = 0;
    TALK.speakDone = res;
    const u = utter(text, 1200, { onEnd: res }), body = u.onboundary;
    u.onboundary = ev => { body(ev); if (ids.length) { const i = ids[k++ % ids.length]; S.act[i] = 1; S.search.set(i, 1); updateState(); } };
    speechSynthesis.cancel(); S.speaking = 0; speechSynthesis.speak(u);
    armBarge();
  });
}

// ------------------------------------------------------------------ camera hands (real, local)
const CAM = { hands: null, base: null, goal: null, history: [], settle: 0 };
function camPreview(video) {
  const box = $("#campreview");
  box.innerHTML = "";
  if (!video) { box.classList.remove("show"); return; }
  video.className = "camvideo"; box.append(video);
  const c = document.createElement("canvas"); c.width = 192; c.height = 144; c.className = "camdots"; box.append(c);
  box.classList.add("show");
}
function camRender(hands, pinched) {
  const c = $("#campreview canvas");
  if (c) {
    const g = c.getContext("2d"); g.clearRect(0, 0, c.width, c.height);
    (hands || []).forEach((lm, h) => { g.fillStyle = pinched?.[h] ? "#86c9cf" : "#e6c29c"; lm.forEach(([x, y]) => g.fillRect(x * c.width - 1.5, y * c.height - 1.5, 3, 3)); });
  }
  STARK.hands = hands; STARK.pinched = pinched;   // drawn from the next frame on (placeHands)
  if (!hands) R.clearHands();
}
// A hand is a place on the screen, so it is put into the field again on every drawn frame, after the view has moved for
// that frame. Put there once, when the camera's picture came, it would stay behind in the field as the view turned.
function placeHands() {
  const { hands, pinched } = STARK;
  if (!hands) return;
  if (STARK.on) { starkRender(hands, pinched); return; }
  // Calm: in the field, not a skeleton: one small luminous point per hand where the hand acts (the fingertip when it
  // points, between finger and thumb when it pinches, the palm when it holds), brighter while it holds.
  const B = viewerBasis(), joints = [], jc = [];
  const place = ([x, y, z]) => {
    const D = 0.6 - z * 0.9, nx = x * 2 - 1, ny = 1 - y * 2, cx = nx * tanHalf() * aspectNow() * D, cy = ny * tanHalf() * D;
    return B.eye.map((e, i) => e + B.r[i] * cx + B.u[i] * cy + B.f[i] * D);
  };
  for (const [h, lm] of hands.entries()) {
    const size = Math.hypot(lm[0][0] - lm[9][0], lm[0][1] - lm[9][1]) || 1e-6;
    const pinchK = Math.hypot(lm[4][0] - lm[8][0], lm[4][1] - lm[8][1]) / size, held = !!pinched?.[h];
    const avg = ids => ids.reduce((s, i) => s.map((v, k) => v + lm[i][k] / ids.length), [0, 0, 0]);
    const at = pinchK < 0.35 ? avg([4, 8]) : held ? avg([0, 5, 9, 13, 17]) : lm[8];
    const col = held ? [0.53, 0.86, 0.9] : [0.97, 0.84, 0.7];
    joints.push(...place(at)); jc.push(...col, held ? 1 : 0.75);
    if (pinchK < 0.7) {                          // closing on a pinch: thumb and finger show it, fading in
      const a2 = Math.max(0, Math.min(1, (0.7 - pinchK) / 0.35)) * 0.6;
      joints.push(...place(lm[4]), ...place(lm[8])); jc.push(...col, a2, ...col, a2);
    }
  }
  const bones = [], bc = [];
  R.setHands(new Float32Array(bones), new Float32Array(bc), new Float32Array(joints), new Float32Array(jc));
}
R.onEye = placeHands;

// ---------------------------------------------------------------- Stark mode: your hands, in the field
// With the camera on, your hands are in the field as light: every bone and joint of both hands, fingertips bright, a
// filament between finger and thumb that tightens and sparks as you pinch, a beam from a pointing finger to the record
// it has locked onto and a ring around it. Pinch a record to pull it out; pull it toward you to open it; flick to throw
// it back; hold it and pinch with the other hand, then pull your hands apart, and it bursts open into what it is about:
// the threats of the hypothesis you tested, or else every record it is linked to. Each has its sound (synthesized, no
// files; "sound" in the hands panel turns it off). "calm" keeps the one quiet point per hand instead.
const STARK = { on: localGet("mayank.stark", "on") !== "off", sound: localGet("mayank.starkSound", "on") !== "off",
                hands: null, pinched: null, rip: null, trails: [], ctx: null, lastSfx: {} };
const HOLO = [0.42, 0.86, 0.98], HOLD = [1.0, 0.78, 0.52], SPARK = [1.0, 0.96, 0.86];
function starkPlace([x, y, z], B) {
  const D = 0.6 - z * 0.9, nx = x * 2 - 1, ny = 1 - y * 2, cx = nx * tanHalf() * aspectNow() * D, cy = ny * tanHalf() * D;
  return B.eye.map((e, i) => e + B.r[i] * cx + B.u[i] * cy + B.f[i] * D);
}
function starkRender(hands, pinched) {
  const B = viewerBasis(), bones = [], bc = [], joints = [], jc = [], t = performance.now() / 1000;
  const pt = (p, c, a) => { joints.push(...p); jc.push(...c, a); };
  for (const [h, lm] of hands.entries()) {
    const W = lm.map(q => starkPlace(q, B)), held = !!pinched?.[h], col = held ? HOLD : HOLO;
    const size = Math.hypot(lm[0][0] - lm[9][0], lm[0][1] - lm[9][1]) || 1e-6;
    const pinchK = Math.hypot(lm[4][0] - lm[8][0], lm[4][1] - lm[8][1]) / size;
    for (const [a, b] of BONES) { bones.push(...W[a], ...W[b]); bc.push(...col, 0.55, ...col, 0.85); }
    W.forEach((p, k) => pt(p, col, [4, 8, 12, 16, 20].includes(k) ? 1 : 0.5));
    for (const k of [4, 8, 12, 16, 20]) pt(W[k], SPARK, 0.35 + 0.15 * Math.sin(t * 6 + k));   // fingertips glow
    const close = Math.max(0, Math.min(1, (0.75 - pinchK) / 0.5));
    if (close > 0) {                                     // the filament between finger and thumb, sparking as it closes
      bones.push(...W[4], ...W[8]); bc.push(...SPARK, close, ...SPARK, close);
      for (let s = 1; s < 6; s++) {
        const u = s / 6, j = (held ? 0.004 : 0.0015) * Math.sin(t * 40 + s * 2.3);
        pt(W[4].map((v, k) => v + (W[8][k] - v) * u + B.u[k] * j), SPARK, close * (held ? 0.9 : 0.5));
      }
    }
    if (held) {                                          // a ring of light at the palm while it holds
      const c = [0, 5, 9, 13, 17].reduce((s, i) => s.map((v, k) => v + W[i][k] / 5), [0, 0, 0]), r = 0.022;
      for (let k = 0; k < 14; k++) { const a = k / 14 * Math.PI * 2 + t * 2; pt(c.map((v, i) => v + B.r[i] * Math.cos(a) * r + B.u[i] * Math.sin(a) * r), HOLD, 0.7); }
    }
  }
  const lock = S.hovered >= 0 && !STARK.rip ? S.hovered : -1;
  if (lock >= 0 && hands.length) {                       // the beam, from the pointing fingertip to what it has locked onto
    const lm = hands[0], tip = starkPlace(lm[8], B), at = R.entityPos(lock);
    for (let s = 1; s <= 14; s++) { const u = s / 15; pt(tip.map((v, k) => v + (at[k] - v) * u), HOLO, 0.25 + 0.5 * ((u * 4 - t * 3) % 1 + 1) % 1); }
    const dist = Math.hypot(...at.map((v, k) => v - B.eye[k])), r = 0.035 * dist;
    for (let k = 0; k < 20; k++) { const a = k / 20 * Math.PI * 2 - t * 1.5; pt(at.map((v, i) => v + B.r[i] * Math.cos(a) * r + B.u[i] * Math.sin(a) * r), HOLO, 0.8); }
  }
  if (STARK.rip) {                                       // a record ripped open: a tendril of light to each of its parts
    const c = R.entityPos(STARK.rip.i), pulse = 0.35 + 0.25 * Math.sin(t * 5);
    for (const k of STARK.rip.kids) { const q = R.entityPos(k); bones.push(...c, ...q); bc.push(...HOLD, pulse + 0.2, ...HOLO, pulse * 0.6); }
    for (let k = 0; k < 18; k++) { const a = k / 18 * Math.PI * 2 + t * 3, r = 0.012 + 0.006 * Math.sin(t * 9 + k);
      pt(c.map((v, i) => v + B.r[i] * Math.cos(a) * r + B.u[i] * Math.sin(a) * r), SPARK, 0.8); }
  }
  const now = performance.now();                         // throws in flight: a comet back to where the record belongs
  STARK.trails = STARK.trails.filter(tr => now - tr.t0 < 700);
  for (const tr of STARK.trails) {
    const u = (now - tr.t0) / 700;
    for (let s = 0; s < 10; s++) { const v = Math.max(0, u - s * 0.03); pt(tr.from.map((x, k) => x + (tr.to[k] - x) * (1 - (1 - v) ** 3)), SPARK, (1 - s / 10) * (1 - u)); }
  }
  R.setHands(new Float32Array(bones), new Float32Array(bc), new Float32Array(joints), new Float32Array(jc));
}
// What a record bursts into: the threats of the hypothesis test on screen, if it is among them or the test is open;
// else every record it is linked to, nearest kinds first. Twenty-four at most.
function ripSet(i) {
  const m = S.model, out = [];
  if (BREAKS.rep && $("#breaks").classList.contains("show")) {
    for (const it of BREAKS.rep.items) { const k = breakEntity(it); if (k != null && k !== i && !out.includes(k)) out.push(k); }
  }
  if (!out.length) for (const l of [...m.out[i], ...m.inn[i]]) { const k = l.ai === i ? l.bi : l.ai; if (k !== i && !out.includes(k)) out.push(k); }
  return out.slice(0, 24);
}
function starkRip(i, spread) {
  if (!STARK.rip || STARK.rip.i !== i) {
    const kids = ripSet(i);
    STARK.rip = { i, kids, spread: 1 };
    sfx("rip");
    S.spot = new Set([i, ...kids]); S.spotTo = 1; updateState();
    if (kids.length) toast(`Opening it up: ${kids.length} record${kids.length === 1 ? "" : "s"} ${BREAKS.rep && $("#breaks").classList.contains("show") ? "that could break your hypothesis" : "it is linked to"}. Pull apart to spread them, together to close.`, 4500);
  }
  const R_ = STARK.rip; R_.spread = spread;
  const B = viewerBasis(), c = R.entityPos(i), dist = Math.hypot(...c.map((v, k) => v - B.eye[k]));
  const r = Math.max(0, Math.min(2.6, spread - 1)) * 0.11 * dist;
  const cur = R.currentPositions("entities"), to = R.layers.entities.cpu.to.slice();
  R_.kids.forEach((k, n) => {
    const a = n / R_.kids.length * Math.PI * 2, wob = 1 + 0.08 * Math.sin(n * 2.1);
    const pos = c.map((v, q) => v + (B.r[q] * Math.cos(a) * r + B.u[q] * Math.sin(a) * r * 0.7) * wob);
    cur.set(pos, k * 3); to.set(pos, k * 3); S.pulled.set(k, pos);
  });
  R.updateTargets("entities", cur, to); R.mix = 1; buildLines();
}
function starkRipEnd(i, spread) {
  const R_ = STARK.rip; STARK.rip = null;
  if (!R_) return;
  if (spread < 1.4) { sfx("close"); putBack(); return; }  // brought back together: closed
  sfx("open"); pulledUi();
  toast("Opened. Point at any of them; pinch one to pull it out; both palms put everything back.", 5000);
}
function starkThrow(i, v) {
  const from = R.entityPos(i), to = formPositions(S.form).ent.slice(i * 3, i * 3 + 3);
  STARK.trails.push({ from: [...from], to: [...to], t0: performance.now() });
  sfx("throw"); putBack();
}
// ---- sound: tiny synthesized cues, quiet, never more than one of a kind every 80 ms
function sfx(kind) {
  if (!STARK.sound || !STARK.on || !CAM.hands?.on) return;
  const now = performance.now(); if (now - (STARK.lastSfx[kind] || 0) < 80) return; STARK.lastSfx[kind] = now;
  try {
    const A = STARK.ctx || (STARK.ctx = new (window.AudioContext || window.webkitAudioContext)());
    if (A.state === "suspended") A.resume();
    const t = A.currentTime, out = A.createGain(); out.gain.value = 0.05; out.connect(A.destination);
    const tone = (f0, f1, dur, type = "sine", g = 1, at = 0) => {
      const o = A.createOscillator(), e = A.createGain(); o.type = type;
      o.frequency.setValueAtTime(f0, t + at); o.frequency.exponentialRampToValueAtTime(f1, t + at + dur);
      e.gain.setValueAtTime(0.0001, t + at); e.gain.exponentialRampToValueAtTime(g, t + at + 0.01); e.gain.exponentialRampToValueAtTime(0.0001, t + at + dur);
      o.connect(e).connect(out); o.start(t + at); o.stop(t + at + dur + 0.02);
    };
    const noise = (dur, f0, f1, g = 0.6) => {
      const b = A.createBuffer(1, Math.ceil(A.sampleRate * dur), A.sampleRate), d = b.getChannelData(0);
      for (let k = 0; k < d.length; k++) d[k] = Math.random() * 2 - 1;
      const src = A.createBufferSource(), bp = A.createBiquadFilter(), e = A.createGain();
      src.buffer = b; bp.type = "bandpass"; bp.Q.value = 2; bp.frequency.setValueAtTime(f0, t); bp.frequency.exponentialRampToValueAtTime(f1, t + dur);
      e.gain.setValueAtTime(g, t); e.gain.exponentialRampToValueAtTime(0.0001, t + dur);
      src.connect(bp).connect(e).connect(out); src.start(t);
    };
    if (kind === "lock") { tone(1200, 1500, 0.05, "sine", 0.6); tone(1800, 1800, 0.06, "sine", 0.4, 0.05); }
    else if (kind === "grab") { tone(160, 90, 0.14, "triangle", 1); noise(0.08, 1800, 600, 0.3); }
    else if (kind === "open") { tone(420, 980, 0.22, "sine", 0.7); tone(630, 1470, 0.22, "sine", 0.35, 0.03); }
    else if (kind === "close") { tone(900, 380, 0.18, "sine", 0.6); }
    else if (kind === "throw") { noise(0.35, 3200, 300, 0.8); }
    else if (kind === "rip") { [523, 659, 784, 1046].forEach((f, k) => tone(f, f * 1.01, 0.6, "sine", 0.3, k * 0.025)); noise(0.25, 5000, 1200, 0.25); }
  } catch (_) { /* no audio here: silent */ }
}

function screenToWorldAtDepth(px, py, i) {
  const B = viewerBasis(), p = R.entityPos(i), dist = Math.hypot(...p.map((v, k) => v - B.eye[k]));
  const nx = px / canvas.clientWidth * 2 - 1, ny = 1 - py / canvas.clientHeight * 2;
  let d = B.f.map((f, k) => f + B.r[k] * nx * tanHalf() * aspectNow() + B.u[k] * ny * tanHalf());
  const n = Math.hypot(...d); d = d.map(v => v / n);
  return B.eye.map((e, k) => e + d[k] * dist);
}
// How far the field moves for a hand's move: a person's own choice, kept in this browser.
// Three profiles: precision for one record among many, natural for every day, cinematic for sweeping the whole field.
const HAND_SPEED = { precision: { gain: 0.55 }, natural: { gain: 1 }, cinematic: { gain: 1.6 } };
const OLD_SPEED = { gentle: "precision", normal: "natural", quick: "cinematic" };   // the names hand speed had
const handSpeed = () => { const v = localGet("mayank.handSpeed", "natural"); return HAND_SPEED[v] ? v : OLD_SPEED[v] || "natural"; };
// Head-coupled perspective: on or off (kept in this browser), and where the head says the view's eye should be.
const HEAD = { goal: { x: 0, y: 0, z: 0 } };
const headWanted = () => localGet("mayank.headParallax", "off") === "on";
// A person's tuning of camera hands, kept in this browser ("tune hands"): how far each kind of move goes, on top of the
// profile; and the engine's own settings (smoothing, still zone, pinch, the hand that points, spin, the lens).
const TUNE_AXES = [
  ["turn", "turn", 0.25, 3], ["tilt", "tilt", 0.25, 3], ["pan", "move like a map", 0.25, 3], ["push", "push or pull to zoom", 0, 3],
  ["zoom", "two hands: apart or together", 0.25, 3], ["wheel", "two hands: turning", 0, 3], ["head", "head view", 0.25, 2],
];
const TUNE_ENGINE = [["smooth", "smoothing: quicker to steadier", 0, 1], ["still", "still zone", 0.5, 3], ["pinch", "pinch: firmer to easier", 0.5, 1.5]];
const tuneDefaults = () => ({ ...Object.fromEntries(TUNE_AXES.map(([k]) => [k, 1])), ...TUNE, spin: !REDUCED.matches });
function handsTune() {
  let saved = {}; try { saved = JSON.parse(localGet("mayank.handsTune", "{}")) || {}; } catch { saved = {}; }
  const d = tuneDefaults(), out = { ...d };
  for (const [k, , lo, hi] of [...TUNE_AXES, ...TUNE_ENGINE]) { const v = Number(saved[k]); if (Number.isFinite(v)) out[k] = Math.max(lo, Math.min(hi, v)); }
  if (saved.hand === "Left" || saved.hand === "Right") out.hand = saved.hand;
  for (const k of ["spin", "lens"]) if (typeof saved[k] === "boolean") out[k] = saved[k];
  return out;
}
// how far the field moves, per kind of move: the profile, times the person's own setting for that move
function handGains() {
  const P = HAND_SPEED[handSpeed()].gain, T = handsTune();
  return Object.fromEntries(["turn", "tilt", "pan", "push", "zoom", "wheel"].map(k => [k, P * T[k]]));
}
function applyTune() { const T = handsTune(); CAM.hands.setTune({ smooth: T.smooth, still: T.still, pinch: T.pinch, hand: T.hand, spin: T.spin, lens: T.lens }); }
function easeHead(dt) {                         // the head's eye eases in and out; off, it returns to rest
  const p = R.parallax, g = HEAD.goal, k = 1 - Math.exp(-dt / 0.08);
  p.x += (g.x - p.x) * k; p.y += (g.y - p.y) * k; p.z += (g.z - p.z) * k;
  if (Math.abs(p.x) + Math.abs(p.y) + Math.abs(p.z) < 1e-4 && !g.x && !g.y && !g.z) p.x = p.y = p.z = 0;
}
// The mouse takes over at once: a hand that holds the field lets go, and hands wait while the mouse is in use.
function mouseTakesOver() {
  if (CAM.hands && (CAM.hands.on || CAM.hands.hold)) CAM.hands.suspend(0.5, "the mouse has it");
  CAM.goal = CAM.base = null; lensClose();
}
// The lens: progressive selection where records crowd too close to point at one. A finger resting on them (camera
// hands) opens them out like a magnifier: a fisheye on the screen around the finger, k times apart at its centre and
// not at all at its edge, so neighbours there end up LENS_GAP pixels apart, no record passes another and nothing outside
// moves; each keeps its depth. Pointing then finds one, and a pinch takes it as anywhere else. Closing, they go back to
// where they were. Only where they are drawn changes, for a moment: records, relations and layout are untouched.
const LENS_GAP = 16, LENS = { on: null };
function lensOpen(px, py) {
  if (LENS.on || R.morphing || !S.model || R.immersive) return null;
  const W = canvas.clientWidth, H = canvas.clientHeight, R0 = 0.04 * Math.max(W, H), R1 = 0.16 * Math.max(W, H), shown = [];
  for (let i = 0; i < S.model.entities.length; i++) {
    if (S.pulled.has(i) || visibility(i) <= 0.1) continue;
    const [sx, sy, w] = R.toScreen(R.entityPos(i));
    if (w > 0 && Math.hypot(sx - px, sy - py) < R1) shown.push([i, sx, sy]);
  }
  const near = shown.filter(([, x, y]) => Math.hypot(x - px, y - py) < R0);
  if (near.length < 4) return null;
  const gaps = near.map(([i, x, y]) => Math.min(...near.filter(([j]) => j !== i).map(([, a, b]) => Math.hypot(a - x, b - y)))).sort((a, b) => a - b);
  const gap = gaps[gaps.length >> 1];
  if (gap >= LENS_GAP) return null;                                        // not crowded: pointing works as it is
  const k = Math.max(1.5, Math.min(6, LENS_GAP / Math.max(gap, 0.5)));
  const cur = R.currentPositions("entities"), to = R.layers.entities.cpu.to.slice(), home = new Map();
  for (const [i, x, y] of shown) {
    const r = Math.hypot(x - px, y - py), u = r / R1, s = r > 1e-6 ? R1 * (k * u) / ((k - 1) * u + 1) / r : k;
    home.set(i, to.slice(i * 3, i * 3 + 3));
    to.set(screenToWorldAtDepth(px + (x - px) * s, py + (y - py) * s, i), i * 3);
  }
  R.updateTargets("entities", cur, to); R.startMorph(280); buildLines();
  LENS.on = { home, k, x: px, y: py, n: near.length };
  return { r: R1 };
}
function lensClose(morph = true) {
  const L = LENS.on; LENS.on = null; if (!L || !morph || !S.model) return;
  const cur = R.currentPositions("entities"), to = R.layers.entities.cpu.to.slice();
  for (const [i, p] of L.home) if (!S.pulled.has(i)) to.set(p, i * 3);   // a record taken out of the lens stays out
  R.updateTargets("entities", cur, to); R.startMorph(280); buildLines();
}
// U: back to where the view was before the last move made by hand, in this form.
function undoHandMove() {
  const h = CAM.history.pop();
  if (!h) { toast("Nothing to undo: no move made by hand yet", 2200); return; }
  if (h.form !== S.form) { CAM.history.length = 0; toast("The last hand move was in another form", 2200); return; }
  CAM.goal = CAM.base = null; R.camera.frame(h.theta, h.phi, h.radius, h.target, 600);
}
function easeCamera(dt) {                       // a moment behind the hand (its smoothing's follow time), never a jump
  const c = R.camera, g = CAM.goal, k = 1 - Math.exp(-dt / CAM.hands.follow);
  c.theta += (g.theta - c.theta) * k; c.phi += (g.phi - c.phi) * k; c.radius += (g.radius - c.radius) * k;
  c.target = c.target.map((v, i) => v + (g.target[i] - v) * k); c.vt = c.vp = 0; c.touch();
  const off = Math.abs(g.theta - c.theta) + Math.abs(g.phi - c.phi) + Math.abs(Math.log(g.radius / c.radius))
            + c.target.reduce((s, v, i) => s + Math.abs(g.target[i] - v), 0);
  if (!CAM.base && (off < 1e-3 || performance.now() > CAM.settle)) CAM.goal = null;   // let go, and settled
}
// The world point under a screen position, on the plane through the camera's target that faces it.
function pointOnTargetPlane(px, py, depth = null) {   // or on the plane that far ahead
  const B = viewerBasis(), c = R.camera, nx = px / canvas.clientWidth * 2 - 1, ny = 1 - py / canvas.clientHeight * 2;
  const d = B.f.map((f, k) => f + B.r[k] * nx * tanHalf() * aspectNow() + B.u[k] * ny * tanHalf());
  const z = depth ?? c.target.reduce((s, v, k) => s + (v - B.eye[k]) * B.f[k], 0), along = d.reduce((s, v, k) => s + v * B.f[k], 0);
  return B.eye.map((e, k) => e + d[k] * z / along);
}
// How far ahead what is under a screen point is: the nearest record shown near it, or the target plane if none is.
function depthUnder(px, py) {
  const i = R.pick(px, py, 0.07 * Math.max(canvas.clientWidth, canvas.clientHeight), j => visibility(j) > 0.1); if (i < 0) return null;
  const B = viewerBasis(), p = R.entityPos(i), z = p.reduce((s, v, k) => s + (v - B.eye[k]) * B.f[k], 0);
  return z > 0.05 ? z : null;
}
// What the hand engine sees, under the camera preview: its state, how sure the tracker is, how still a resting hand
// is, and the tracker's frame rate. Numbers to tune by, not decoration.
function camDiag(d) {
  const el = $("#camdiag"); if (!el) return;
  el.textContent = `${d.state} · ${d.hands} hand${d.hands === 1 ? "" : "s"}${d.hands ? ` · ${Math.round(100 * d.conf)}% sure` : ""}`
    + `${d.jitter != null && d.state === "holding" ? ` · rest ${d.jitter.toFixed(1)} px` : ""} · ${Math.round(d.fps || 0)} fps`;
}
CAM.hands = new CameraHands({
  size: () => [canvas.clientWidth, canvas.clientHeight],
  pick: (px, py) => R.pick(px, py, 26, i => visibility(i) > 0.1),
  hovered: () => S.hovered,
  hover: i => { if (i !== S.hovered) { S.hovered = i; updateState(); if (i >= 0) sfx("lock"); } },
  select: i => { select(i); sfx("grab"); },
  pullTo: (i, px, py) => pullTo(i, screenToWorldAtDepth(px, py, i)),
  expand: () => { if (S.selected < 0 && S.hovered >= 0) select(S.hovered); expand(); sfx("open"); },
  rip: (i, spread) => starkRip(i, spread),
  ripEnd: (i, spread) => starkRipEnd(i, spread),
  throwBack: (i, v) => starkThrow(i, v),
  putBack: () => putBack(),
  nextForm: dir => setForm(FORMS[(FORMS.indexOf(S.form) + dir + FORMS.length) % FORMS.length]),
  // A hand holding the field: where the camera was when it closed, and where the hand now says it should be. The frame
  // loop eases toward that (easeCamera), so the field follows the hand smoothly and never jumps.
  // A hold that carries on (again: a hand-over, or a hand back after a moment out of view) starts from where the last
  // one put the field, not from where the easing has got to, so the move goes on without a jump; U undoes all of it.
  holdStart: ({ n, at, again }) => {
    const c = R.camera, W = canvas.clientWidth, H = canvas.clientHeight, from = again && CAM.goal ? CAM.goal : c;
    const depth = depthUnder(at[0] * W, at[1] * H);            // what the hand took hold of moves with it, not the target plane
    CAM.base = { theta: from.theta, phi: from.phi, radius: from.radius, target: [...from.target], W, H, tanHalf: tanHalf(),
                 depth: depth && depth / c.radius * from.radius,
                 pivot: n === 2 ? pointOnTargetPlane(at[0] * W, at[1] * H, depth) : null };   // two hands: about the point between them
    CAM.goal = { theta: from.theta, phi: from.phi, radius: from.radius, target: [...from.target] }; c.vt = c.vp = 0; c.touch();
    if (again) return;
    CAM.history.push({ theta: c.theta, phi: c.phi, radius: c.radius, target: [...c.target], form: S.form });   // for U
    if (CAM.history.length > 30) CAM.history.shift();
  },
  holdTo: m => { if (CAM.base) CAM.goal = formGoal(S.form, m, CAM.base, handGains()); },
  // Letting go: a flick turns on a little; otherwise the field settles where the hand left it (easeCamera), rather
  // than stopping short of it.
  holdEnd: spin => {
    CAM.base = null; CAM.settle = performance.now() + 400;
    if (FORM_CONTROL[S.form] === "flat") spin = 0;    // a diagram is panned, never turned: no turning spin on letting go
    if (spin) { CAM.goal = null; R.camera.vt = spin; R.camera.touch(); }
  },
  gain: () => 1,                                  // the speed is applied by the form's controller, in holdTo
  headGain: () => handsTune().head,
  diag: d => camDiag(d),
  head: p => { HEAD.goal = p; },
  lens: (x, y) => lensOpen(x, y), lensClose: () => lensClose(),
  caption: text => { const el = $("#camcap"); el.textContent = text; },
  render: camRender, preview: camPreview,
});
function toggleCamera() {
  if (CAM.hands.on || CAM.hands.status !== "off") { CAM.hands.stop(); $("#cambtn").classList.remove("on"); $("#camcap").textContent = ""; return; }
  $("#camconsent").classList.add("show");
}
$("#cam-no").onclick = () => $("#camconsent").classList.remove("show");
document.addEventListener("visibilitychange", () => { if (document.hidden && CAM.hands?.on) CAM.hands.suspend(0.6); });
$("#cam-yes").onclick = async () => {
  $("#camconsent").classList.remove("show"); $("#cambtn").classList.add("on");
  if (XR.hands) setHands(false);
  $("#camcap").textContent = "starting the camera…";
  try { CAM.hands.headOn = headWanted(); await CAM.hands.start(); $("#camcap").textContent = "camera on · show a hand"; }
  catch (err) { CAM.hands.stop(); $("#cambtn").classList.remove("on"); toast(`Camera hands: ${err.message || err}`, 7000); }
};

// ------------------------------------------------------------------ two models debate
async function startDebate(claim, about = null) {
  if (STATIC) { toast(READONLY); return; }
  claim = (claim || "").replace(/^\[demo\]\s*/, "").trim();
  if (!claim) { toast("Say the claim: :debate <claim>"); return; }
  if (!confirmModel()) return;
  const panel = $("#debate");
  const top = caps => `<button class="x" id="deb-close" aria-label="Close the debate">×</button><span class="caps">${caps}</span><h3>${esc(claim)}</h3>`;
  let head = top("debate"), turns = "";
  const draw = (tail = "") => { panel.innerHTML = head + turns + tail; panel.classList.add("show"); $("#deb-close").onclick = () => panel.classList.remove("show"); };
  draw(`<div class="note">Opening the debate…</div>`);
  setForm("hypotheses");
  S.debating++;
  const aboutI = about != null ? S.model.byId.get(about) : null;
  const lightSides = () => {   // the competing structures around the record under debate, lit as each real turn arrives
    if (aboutI == null) return;
    const set = new Set([aboutI]);
    for (const l of [...S.model.out[aboutI], ...S.model.inn[aboutI]]) if (l.rel === "supports" || l.rel === "contradicts") set.add(l.ai === aboutI ? l.bi : l.ai);
    for (const i of set) S.act[i] = 1;
    S.debateSet = new Set([...set].filter(i => i !== aboutI)); updateState();
  };
  try {
    // ALTER picks the models: different ones for each side and the judge when it has them and you allow
    // their vendor, otherwise its routing chooses each turn (and every turn says what served it).
    const d = await api("/v1/mayank/debates", { method: "POST", body: about ? { claim, about } : { claim } });
    const m = d.models || [];
    head = top(m[0] && m[1] && m[0] !== m[1] ? "two models debate" : "debate · ALTER chooses each turn's model") +
      `<div class="meta"><span>for: <b>${esc(m[0] || "ALTER's choice")}</b></span><span>against: <b>${esc(m[1] || "ALTER's choice")}</b></span><span>judge: <b>${esc(m[2] || "ALTER's choice")}</b></span></div>` +
      `<div class="note">Each turn becomes a proposal on your belief in ${about ? "this record" : "this claim"}: none counts until you accept it (select the record to decide).</div>`;
    for (let k = 0; k < 4; k++) {
      draw(`<div class="note">${k % 2 ? "AGAINST" : "FOR"} is thinking…</div>`);
      S.inflight++;
      let t; try { t = await api(`/v1/mayank/debates/${d.id}/turn`, { method: "POST" }); } finally { S.inflight--; }
      lightSides();
      turns += `<div class="turn ${t.side}"><div class="who">${t.side.toUpperCase()} · ${esc(t.served_by || "")}${t.p != null ? ` · est. ${Math.round(t.p * 100)}%` : ""}</div><div class="body">${esc(t.text)}</div></div>`;
      S.search = new Map((t.sent || []).map(id => [S.model.byId.get(id), 1]).filter(([i]) => i != null)); updateState();
      draw();
    }
    draw(`<div class="note">The judge is reading both sides…</div>`);
    S.inflight++;
    let j; try { j = await api(`/v1/mayank/debates/${d.id}/judge`, { method: "POST" }); } finally { S.inflight--; }
    turns += `<div class="turn judge"><div class="who">JUDGE · ${esc(j.served_by || "")}${j.p != null ? ` · P(claim holds) = ${j.p}` : ""}</div><div class="body">${esc(j.text)}</div></div>`;
    draw(); scheduleRefresh(300);
  } catch (err) { draw(`<div class="note" style="color:var(--rose)">${esc(err.message)}</div>`); }
  finally { S.debating--; setTimeout(() => { if (!S.debating) { S.debateSet = new Set(); updateState(); } }, 6000); }
}

// ------------------------------------------------------------------ an ambition, on autopilot
const AP = { on: false, run: null, pid: null };
function runOfTask(i) {
  for (const l of S.model.out[i] || []) {
    const t = S.model.entities[l.bi];
    if (l.rel === "ran_for" && t.kind === "agent" && t.meta.run) return { id: t.meta.run, project: t.project };
  }
  return null;
}
function ambitionProject(sel) {                       // the project a run belongs to: the selection's own, or the only one there is
  const projects = S.model.entities.filter(e => e.kind === "project");
  const own = sel && (sel.kind === "project" ? sel.id : sel.project);
  return { projects, pid: own || (projects.length === 1 ? projects[0].id : null) };
}
async function startAmbition(ambition, sel, { pid: forced = null, fail = toast } = {}) {   // fail: where a "cannot" is said (the home says it in its own strip)
  if (STATIC) { fail(READONLY); return; }
  if (!ambition) { fail("Say the ambition: :do <what you want>"); return; }
  const pid = forced || ambitionProject(sel).pid;
  if (!pid) { fail("Select something in the project this belongs to, then try again."); return; }
  try {
    const run = await api(`/v1/projects/${pid}/runs`, { method: "POST", body: { objective: ambition } });
    await refresh(); setForm("execution");
    autopilot(run.id, pid);
  } catch (err) { fail(`Could not start: ${err.message}`, 7000); }
}
function drawAutopilot(note = "") {
  const el = $("#autopilot");
  const i = S.model.byId.get(AP.run);
  if (i == null) { el.innerHTML = `<span class="caps">autopilot</span><div class="note">${esc(note || "starting…")}</div>`; el.classList.add("show"); return; }
  const r = S.model.entities[i], m = r.meta || {}, u = m.usage || {}, lim = m.limits || {};
  const agents = S.model.inn[i].filter(l => S.model.entities[l.ai].kind === "agent").map(l => S.model.entities[l.ai]);
  const meter = (v, max, label) => `<div class="meter"><span>${label}</span><span class="mono">${v ?? 0} / ${max ?? "?"}</span><div class="bar"><div style="width:${Math.min(100, 100 * (v || 0) / (max || 1))}%"></div></div></div>`;
  el.innerHTML = `<button class="x" id="ap-close" aria-label="Close the run">×</button><span class="caps">autopilot · ${esc(r.status)}</span><h3>${esc(r.label)}</h3>
    ${meter(u.steps, lim.max_model_steps, "model steps")}${meter(u.tool_calls, lim.max_tool_calls, "tool calls")}${meter(m.attempts, lim.max_attempts, "agent attempts")}
    <div class="meta"><span>cost so far <b>$${(+m.cost_usd || 0).toFixed(4)}</b></span>${(m.pending || []).length ? `<span style="color:var(--cyan)"><b>${m.pending.length}</b> waiting for you</span>` : ""}</div>
    ${agents.map(a => `<div class="agent"><i class="${esc(a.status)}"></i>${esc(a.meta.role)} · ${esc(a.status)}</div>`).join("")}
    <div class="note">${esc(note)}</div>
    <div class="acts">${AP.on ? `<button id="ap-stop" class="danger">stop autopilot</button>` : `<button id="ap-go" class="primary">continue</button>`}</div>`;
  el.classList.add("show");
  $("#ap-close").onclick = () => { AP.on = false; el.classList.remove("show"); };
  if ($("#ap-stop")) $("#ap-stop").onclick = () => { AP.on = false; drawAutopilot("stopped by you"); };
  if ($("#ap-go")) $("#ap-go").onclick = () => autopilot(AP.run, AP.pid);
}
async function autopilot(rid, pid) {
  if (STATIC) { toast(READONLY); return; }
  if (!confirmModel()) return;
  AP.on = true; AP.run = rid; AP.pid = pid;
  drawAutopilot("each turn is one model call; it stops at your approvals and at the run's budget");
  while (AP.on) {
    const i = S.model.byId.get(rid), r = i != null ? S.model.entities[i] : null;
    if (r && ["succeeded", "cancelled", "exhausted", "incomplete", "failed", "blocked", "interrupted", "paused"].includes(r.status)) {
      const why = [...(r.meta.events || [])].reverse().find(ev => ev.reason)?.reason;
      AP.on = false; drawAutopilot(`the run is ${r.status}${why ? `: ${why}` : ""}`); break;
    }
    if (r && r.status === "awaiting_approval") { AP.on = false; drawAutopilot("waiting for you: approve or deny the cyan tasks, then continue"); break; }
    try { await api(`/v1/projects/${pid}/runs/${rid}/advance`, { method: "POST" }); }
    catch (err) { AP.on = false; drawAutopilot(`stopped: ${err.message}`); break; }
    await refresh(); drawAutopilot("working…");
  }
}

// ------------------------------------------------------------------ beliefs: how sure you are, and why
// Your confidence in a hypothesis, assumption, claim or debate (beliefs.py). The numbers come from the
// server; the page only draws them. A model's words reach a belief only as a proposal you accept or reject.
const bpath = (id, tail = "") => `/v1/mayank/beliefs/${id.split("/").map(encodeURIComponent).join("/")}${tail}`;
const fmtOdds = o => o >= 100 ? o.toFixed(0) : o >= 10 ? o.toFixed(1) : o >= 1 ? o.toFixed(2) : String(+o.toPrecision(3));   // 2.25 ÷ 10 reads 0.225, not 0.22
const IDS = /\b(?:ch|clm|deb)_[0-9a-f]{20}(?:\/a\d+)?/g;
function nameOf(id, n = 34) {
  const j = S.model.byId.get(id);
  return j != null ? `“${trunc(clean(S.model.entities[j].label), n)}”` : "a record no longer shown";
}
const causeText = c => String(c || "").replace(IDS, id => nameOf(id));
function modelArgumentsHere(i) {   // what models have said about this record: proposals once you hold a belief
  const m = S.model, e = m.entities[i];
  let n = m.inn[i].filter(l => (l.rel === "contradicts" && ["counter", "alternative"].includes(m.entities[l.ai].kind))).length;
  for (const l of m.inn[i]) if (l.rel === "debates") n += m.inn[l.ai].filter(x => m.entities[x.ai].kind === "argument").length;
  if (e.kind === "debate") n += m.inn[i].filter(l => m.entities[l.ai].kind === "argument").length;
  return n;
}

// A date you mean to settle an open belief by (beliefs.py set_resolve_by); once it has come the belief is marked due.
const isoDay = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
function resolveByHtml(b) {
  const live = !STATIC, d = b.resolve_by, today = new Date(), last = new Date(today); last.setFullYear(today.getFullYear() + 5);
  let h = `<div class="resolveby${b.due ? " due" : ""}">`;
  if (b.due) h += `<div class="duenote" role="status">Due: you meant to resolve this by ${esc(d)}. Say whether it held or failed.</div>`;
  if (live) {
    h += `<label for="b-rb">Resolve by <i>${d ? "" : "optional: a date to come back to it"}</i></label>
      <div class="row"><input type="date" id="b-rb" value="${esc(d || "")}" min="${isoDay(today)}" max="${isoDay(last)}" aria-label="The date you mean to resolve this belief by">
      <button id="b-rb-set">set</button>${d ? `<button id="b-rb-clear" aria-label="Remove the resolve-by date">clear</button>` : ""}</div>`;
  } else if (d) h += `<div class="note">Resolve by ${esc(d)}</div>`;
  return h + `</div>`;
}
// The HUD count of beliefs whose date has come. It only shows what the server marked due, and a click goes to them in turn.
function dueHud() {
  const btn = $("#duebtn");
  if (!btn || !S.model) return;
  const list = S.model.entities.map((e, i) => [e, i]).filter(([e]) => e.meta.belief && e.meta.belief.due)
    .sort((a, b) => (a[0].meta.belief.resolve_by || "").localeCompare(b[0].meta.belief.resolve_by || ""));
  S.dueList = list.map(([, i]) => i);
  btn.hidden = !list.length;
  if (list.length) btn.textContent = `${list.length} belief${list.length > 1 ? "s" : ""} due to resolve`;
}
// One headline number for a belief, then the others, each in plain words. The architect depth keeps the system's own
// three (effective, own, you said) as chips; the sentence and the explanations are for everyone.
const whole = x => x == null ? "—" : `${Math.round(100 * x)}%`;
function beliefNumbers(b) {
  const said = b.stated.p, own = b.own, eff = b.effective, rests = (b.arithmetic?.assumptions || []).length;
  const movedByEvidence = own != null && Math.round(100 * own) !== Math.round(100 * said);
  const movedByRests = eff != null && own != null && Math.round(100 * eff) !== Math.round(100 * own);
  let line = `You said ${whole(said)}.`;
  if (movedByEvidence) line += ` The evidence you accepted moves that to ${whole(own)}.`;
  if (movedByRests) line += ` It rests on other beliefs that may not hold, which brings it to ${whole(eff)}.`;
  if (!movedByEvidence && !movedByRests) line += " Nothing has changed it.";
  return `<div class="bnum"><b>${whole(eff)}</b><span>how sure, all counted</span></div>
    <div class="note bline">${esc(line)}</div>
    <div class="bnum arch-only" title="the system's own names for these numbers"><span>effective ${pct(eff)}</span><span>own ${pct(own)}</span><span>you said ${pct(said)}</span></div>
    <details class="bwhy"><summary>what the other numbers mean</summary><dl>
      <dt>${whole(said)} · what you said</dt><dd>Your own answer when you first said how sure you were.</dd>
      <dt>${whole(own)} · after the evidence</dt><dd>That answer, moved by each piece of evidence for or against it that you accepted. A model's suggestion does not count until you accept it.</dd>
      <dt>${whole(eff)} · all counted</dt><dd>${rests ? `The number above: the one after the evidence, multiplied by how likely each of the ${rests} belief${rests > 1 ? "s" : ""} it rests on is to hold.` : "The number above. It rests on nothing else, so it is the same as the one after the evidence."}</dd></dl></details>`;
}
function beliefPanel(e, box) {
  const b = e.meta.belief || null, closed = !!(b && b.resolution), live = !STATIC && !closed;
  let h = `<span class="caps">your belief</span>`;
  if (closed) {
    const r = b.resolution, other = r.outcome === "held" ? "failed" : "held";
    h += `<div class="bnum"><b>it ${r.outcome}</b><span>resolved ${esc(when(r.ts))}</span></div>
      <div class="note">When it resolved you were at <b>${pct(r.effective)}</b>${r.first != null ? ` (you first said ${pct(r.first)})` : " (with no number of your own, so it is not scored)"}. For what rests on it, it now counts as ${r.outcome === "held" ? "100%" : "0%"}.</div>`;
    if (!STATIC) h += `<div class="row"><button data-out="${other}" aria-label="Correct the outcome: it ${other}">correct it: it ${other}</button></div>`;
  } else if (b && b.stated) {
    h += beliefNumbers(b);
    if (b.whatif) h += `<div class="note whatif">A what-if, computed in your browser by ALTER's own rule. Nothing is saved.</div>`;
    if (STATIC && !story) h += tryHtml(e, b);
    h += resolveByHtml(b);
  } else {
    const n = modelArgumentsHere(S.selected);
    h += `<div class="note">You haven't said how sure you are.${n ? ` When you do, the ${n} model argument${n > 1 ? "s" : ""} about it arrive here as proposals; none counts until you accept it.` : ""}</div>`;
  }
  if (live) {
    const v = Math.round(100 * (b && b.stated ? Math.min(0.99, Math.max(0.01, b.stated.p)) : 0.5));
    h += `<div class="conf"><label for="b-conf">How sure are you? <i>assuming what it rests on holds</i></label>
      <div class="row"><input type="range" id="b-conf" min="1" max="99" step="1" value="${v}" aria-valuetext="${v}%" aria-label="How sure you are, assuming what it rests on holds">
      <output id="b-conf-out" for="b-conf">${v}%</output><button id="b-conf-set" class="primary">${b && b.stated ? "change it" : "say it"}</button></div></div>`;
    if (b && b.stated && b.rests_on.length) {
      const w = Math.round(100 * (b.otherwise || 0));
      h += `<div class="conf"><label for="b-oth">And if what it rests on fails? <i>its other support; 0 means it needs all of it</i></label>
        <div class="row"><input type="range" id="b-oth" min="0" max="99" step="1" value="${w}" aria-valuetext="${w}%" aria-label="How likely it is even if something it rests on fails">
        <output id="b-oth-out" for="b-oth">${w}%</output><button id="b-oth-set">say it</button></div></div>`;
    }
  }
  if (b && b.arithmetic) h += arithmeticHtml(b.arithmetic, closed);
  if (b && b.history.length) h += sparkline(b.history, REPLAY.bid === e.id ? REPLAY.k : -1);
  h += ledgerHtml(b, live);
  if (live) {
    h += `<form class="evform" id="b-ev" aria-label="Add your own evidence"><span class="caps">add evidence</span>
      <div class="row"><select id="b-ev-dir" aria-label="Does it support or contradict the claim?"><option value="supports">supports</option><option value="contradicts">contradicts</option></select>
      <select id="b-ev-str" aria-label="How strong is it?"><option value="slight">slight (×1.5)</option><option value="moderate" selected>moderate (×3)</option><option value="strong">strong (×10)</option></select>
      <select id="b-ev-rel" aria-label="How far do you trust the source?"><option value="1" selected>source sound</option><option value="0.7">some doubt (counts as BF^0.7)</option><option value="0.4">shaky (counts as BF^0.4)</option></select></div>
      <input type="text" id="b-ev-text" maxlength="300" placeholder="what you know, in a few words" aria-label="Your evidence, in a few words">
      <div class="row"><button type="submit" id="b-ev-add">add it</button></div></form>`;
    const runs = S.model.entities.filter(x => x.kind === "task" && x.meta.tool === "run_tests" && x.status === "succeeded" && x.meta.exit_code != null);
    if (runs.length) h += `<div class="row"><select id="b-ev-run" aria-label="A test run ALTER executed">${runs.slice(-30).reverse().map(t => `<option value="${esc(t.id)}">test run · exit ${esc(t.meta.exit_code)} · ${esc(when(t.t))}</option>`).join("")}</select><button id="b-ev-link" aria-label="Link this test run as observed evidence: a pass supports, a fail contradicts">link test run</button></div>`;
  }
  h += restsOnHtml(e, b, live);
  if (!STATIC && !closed) {
    h += `<div class="acts">` + ["held", "failed"].map(o => `<button data-out="${o}" aria-label="It ${o}: record the outcome">it ${o}</button>`).join("")
      + (e.kind === "hypothesis" && e.status === "open" ? `<button data-out="inconclusive" aria-label="It was inconclusive: record that on the challenge">it was inconclusive</button>` : "")
      + `</div>`;
  }
  if (!STATIC && b) h += `<div class="acts"><button id="b-del" class="danger" aria-label="Delete this belief and its whole history">delete this belief</button></div>`;
  if (STATIC && b) h += `<div class="note">${esc(READONLY)}</div>`;
  box.innerHTML = h;
  const rp = $("#b-replay");
  if (rp) rp.onclick = () => { replayStop(); REPLAY.bid = e.id; REPLAY.k = 0; replayDraw(e, b); };
  if (b && REPLAY.bid === e.id) replayDraw(e, b);                // a redraw keeps the step

  const bid = e.id, conf = $("#b-conf");
  const today = new Date().toISOString().slice(0, 10), prevBy = b ? b.resolve_by || null : null;
  const dateBack = !prevBy || prevBy >= today ? [bpath(bid, "/resolve_by"), { date: prevBy }, "PUT"] : null;   // a passed date cannot be set again
  const prevP = b && b.stated ? b.stated.p : null, evOf = x => (b ? b.evidence : []).find(v => v.id === x);
  box.querySelectorAll("[data-wi]").forEach(x => x.onclick = () => tryWhatIf(bid, x.dataset.wi, $("#b-wi-str").value));
  const wiBack = $("#b-wi-back");
  if (wiBack) wiBack.onclick = () => tryRestore(true);
  const rb = $("#b-rb");
  if (rb) {
    $("#b-rb-set").onclick = () => rb.value ? beliefAct(`Resolve by ${rb.value}`, "set the date", bpath(bid, "/resolve_by"), { date: rb.value }, "PUT", dateBack)
                                            : (toast("Pick a date first."), rb.focus());
    const clr = $("#b-rb-clear");
    if (clr) clr.onclick = () => beliefAct("Removed the date", "remove the date", bpath(bid, "/resolve_by"), { date: null }, "PUT", dateBack);
  }
  if (conf) {
    conf.oninput = () => { $("#b-conf-out").textContent = `${conf.value}%`; conf.setAttribute("aria-valuetext", `${conf.value}%`); };
    // taken back by saying the earlier figure again (both stay in the history); a first statement has none to go back to
    const say = () => beliefAct(`You said ${conf.value}%`, "say how sure you are", bpath(bid, "/confidence"), { p: +conf.value / 100 }, "POST",
                                prevP != null ? [bpath(bid, "/confidence"), { p: prevP }] : null);
    $("#b-conf-set").onclick = say;
    conf.addEventListener("keydown", ev => { if (ev.key === "Enter") say(); });
  }
  const oth = $("#b-oth");
  if (oth) {
    oth.oninput = () => { $("#b-oth-out").textContent = `${oth.value}%`; oth.setAttribute("aria-valuetext", `${oth.value}%`); };
    const prevQ = b.otherwise || 0;
    const sayQ = () => beliefAct(`Even if what it rests on fails: ${oth.value}%`, "say how likely it is without what it rests on",
                                 bpath(bid, "/otherwise"), { p: +oth.value / 100 }, "POST", [bpath(bid, "/otherwise"), { p: prevQ }]);
    $("#b-oth-set").onclick = sayQ;
    oth.addEventListener("keydown", ev => { if (ev.key === "Enter") sayQ(); });
  }
  box.querySelectorAll("[data-acc]").forEach(x => x.onclick = () => {
    const s = box.querySelector(`[data-str="${CSS.escape(x.dataset.acc)}"]`);
    beliefAct("Accepted: it counts now", "accept", bpath(bid, `/evidence/${x.dataset.acc}/accept`), s ? { strength: s.value } : {}, "POST",
              [bpath(bid, `/evidence/${x.dataset.acc}/reject`), {}]);
  });
  box.querySelectorAll("[data-rej]").forEach(x => {
    const ev = evOf(x.dataset.rej), reject = () => beliefAct("Set aside: it no longer counts", "reject", bpath(bid, `/evidence/${x.dataset.rej}/reject`), {}, "POST",
      ev && ev.provenance === "proposed" ? [bpath(bid, `/evidence/${x.dataset.rej}/accept`), { strength: ev.strength }] : null);
    if (ev && ev.provenance !== "proposed") {         // your own or observed evidence, once set aside, cannot be counted again
      const twice = btnOnce(x.textContent, reject, x.className, "it cannot be counted again");
      for (const at of x.getAttributeNames()) if (at !== "class") twice.setAttribute(at, x.getAttribute(at));
      x.replaceWith(twice);
    } else x.onclick = reject;
  });
  // evidence just added is taken back by setting it aside: it stops counting, and the ledger keeps it as set aside
  const addedBack = r => { const ids = new Set((b ? b.evidence : []).map(v => v.id)), nu = (r.belief ? r.belief.evidence : []).find(v => !ids.has(v.id));
    return nu ? [bpath(bid, `/evidence/${nu.id}/reject`), {}] : null; };
  const form = $("#b-ev");
  if (form) form.onsubmit = ev => {
    ev.preventDefault();
    const box = $("#b-ev-text"), text = box.value.trim();
    if (!text) { toast("Say what the evidence is, in a few words."); box.focus(); return; }
    box.value = "";   // sent: a redraw must not bring it back
    beliefAct("Added: your evidence counts", "add evidence", bpath(bid, "/evidence"),
              { provenance: "stated", direction: $("#b-ev-dir").value, strength: $("#b-ev-str").value, reliability: +$("#b-ev-rel").value, text }, "POST", addedBack)
      .then(r => { if (!r && $("#b-ev-text") && !$("#b-ev-text").value) $("#b-ev-text").value = text; });
  };
  const link = $("#b-ev-link");
  if (link) link.onclick = () => beliefAct("Linked: the test run counts as observed evidence", "link the test run", bpath(bid, "/evidence"),
                                          { provenance: "observed", ref: $("#b-ev-run").value, strength: $("#b-ev-str") ? $("#b-ev-str").value : "moderate" }, "POST", addedBack);
  const add = $("#b-ro-add");
  if (add) add.onclick = () => { const on = $("#b-ro-sel").value;
    beliefAct("It rests on that now", "rest it on that", bpath(bid, "/rests_on"), { on }, "POST", [bpath(bid, `/rests_on/${on}`), null, "DELETE"]); };
  box.querySelectorAll("[data-rm]").forEach(x => x.onclick = () =>
    beliefAct("It no longer rests on that", "remove", bpath(bid, `/rests_on/${x.dataset.rm}`), null, "DELETE", [bpath(bid, "/rests_on"), { on: x.dataset.rm }]));
  box.querySelectorAll(".ro .lbl[data-i]").forEach(x => {
    x.onclick = () => select(+x.dataset.i, { fly: true });
    x.onkeydown = ev => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); select(+x.dataset.i, { fly: true }); } };
  });
  box.querySelectorAll("[data-out]").forEach(x => x.onclick = () => {
    const o = x.dataset.out;
    if (o === "inconclusive") return act("Recorded: inconclusive (your belief stays open)", () => api(`/v1/mayank/hypotheses/${bid}/resolve`, { method: "POST", body: { outcome: o } }));
    if (!confirm(`Record that it ${o}? Your belief closes with the numbers it has now; that is what calibration scores.${e.kind === "hypothesis" ? " The challenge is settled the same way, so the challenger is scored on it too." : e.kind === "claim" ? " The claim is settled the same way in its project." : ""}`)) return;
    beliefAct(`Recorded: it ${o}`, "record the outcome", bpath(bid, "/resolve"), { outcome: o });
  });
  const del = $("#b-del");
  if (del) del.onclick = () => {
    if (!confirm("Delete this belief and its whole history? Whatever rests on it stops resting on it. The record itself stays.")) return;
    beliefAct("Deleted, with its history", "delete", bpath(bid), null, "DELETE");
  };
}

function arithmeticHtml(a, closed) {
  const why = s => `${s.strength} ${s.direction === "supports" ? "support" : "contradiction"}${s.reliability != null && s.reliability < 1 ? ` · source trusted ${pct(s.reliability)}` : ""} · ${s.provenance === "what-if" ? "the demo's what-if, not saved" : s.provenance === "proposed" ? `accepted from ${trunc(s.by || "a model", 24)}` : s.provenance === "observed" ? "observed" : "yours"}`;
  let odds = a.prior_odds;
  const rows = [`<tr><td>prior</td><td class="n">${pct(a.prior_used)}</td><td class="o">odds ${fmtOdds(odds)}</td><td>${a.prior !== a.prior_used ? `you said ${pct(a.prior)}, read as ${pct(a.prior_used)}` : "you said"}</td></tr>`];
  for (const s of a.steps) {
    odds *= s.factor;
    const f = s.factor >= 1 ? s.factor : 1 / s.factor;
    rows.push(`<tr><td>${s.factor >= 1 ? "×" : "÷"} ${s.reliability != null && s.reliability < 1 ? +f.toFixed(2) : +s.bf}</td><td class="n"></td><td class="o">odds ${fmtOdds(odds)}</td><td>${esc(why(s))}</td></tr>`);
  }
  rows.push(`<tr class="tot"><td>= own</td><td class="n">${pct(a.own)}</td><td class="o"></td><td>${a.own_clamped ? "kept short of certainty" : "odds ÷ (1 + odds)"}</td></tr>`);
  for (const x of a.assumptions) rows.push(`<tr><td>×</td><td class="n">${pct(x.p)}</td><td class="o"></td><td>rests on ${esc(trunc(clean(x.label), 40))}${x.resolved ? ` (it ${x.resolved})` : ""}</td></tr>`);
  const q = a.otherwise_used || 0;
  if (a.assumptions.length && q > 0) rows.push(`<tr><td>+</td><td class="n">${pct(q)}</td><td class="o"></td><td>× the chance not all of it holds: its other support</td></tr>`);
  if (a.assumptions.length) rows.push(`<tr class="tot"><td>= effective</td><td class="n">${pct(a.effective)}</td><td class="o"></td><td>${q > 0 ? "own × all it rests on, + other support × the rest" : "own × each assumption"}</td></tr>`);
  return `<div class="sect"><span class="caps">the arithmetic${closed ? " · when it resolved" : ""}</span><table class="arith"><caption class="caps" style="position:absolute;left:-9999px">From your stated confidence to the effective probability</caption>${rows.join("")}</table>
    <div class="note">Each factor multiplies the odds (Bayes' rule): slight 1.5, moderate 3, strong 10. A less trusted source counts for less. What it rests on is read as necessary and independent, unless you say how likely it is without it.</div></div>`;
}

function sparkline(hist, at = -1) {
  const pts = hist.map((x, k) => [k, x.effective]).filter(([, v]) => v != null);
  const recent = hist.slice(-4).reverse().map(x => `<li>${esc(when(x.ts))} · ${pct(x.effective)} · ${esc(causeText(x.cause))}</li>`).join("");
  if (!pts.length) return `<div class="sect"><span class="caps">history</span><ul class="hist">${recent}</ul></div>`;
  const W = 300, H = 46, pad = 4, n = Math.max(1, hist.length - 1);
  const X = k => pad + (W - 2 * pad) * k / n, Y = v => H - pad - (H - 2 * pad) * v;
  const d = pts.map(([k, v], j) => `${j ? "L" : "M"}${X(k).toFixed(1)},${Y(v).toFixed(1)}`).join("");
  const desc = `Effective probability across ${hist.length} change${hist.length > 1 ? "s" : ""}: from ${pct(pts[0][1])} to ${pct(pts[pts.length - 1][1])}.`;
  return `<div class="sect"><span class="caps">history</span><svg class="spark" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="${esc(desc)}">
    <line class="mid" x1="${pad}" x2="${W - pad}" y1="${Y(0.5)}" y2="${Y(0.5)}"/><path d="${d}"/>${pts.map(([k, v]) => `<circle data-k="${k}"${k === at ? ' class="on"' : ""} cx="${X(k).toFixed(1)}" cy="${Y(v).toFixed(1)}" r="2.4"/>`).join("")}</svg>
    <ul class="hist" aria-label="The latest changes">${recent}</ul>${hist.length > 1 ? `<button id="b-replay">replay how it came to be</button><div id="b-replay-box"></div>` : ""}</div>`;
}

// ------------------------------------------------------------------ replay: how a belief came to be
// A belief's own history, step by step, from the first statement to now: what it was after each change, what made it
// change, and, when a change came from beliefs it rests on, those beliefs, one click from the field. Each step is a
// record the server kept when it happened: nothing is recomputed here. Its step survives the panel being drawn again.
const REPLAY = { bid: null, k: 0, timer: 0 };
function replayStop() { clearInterval(REPLAY.timer); REPLAY.timer = 0; }
function replayDraw(e, b) {
  const box = $("#b-replay-box"); if (!box || REPLAY.bid !== e.id) return;
  const hist = b.history, k = Math.max(0, Math.min(hist.length - 1, REPLAY.k)), x = hist[k];
  const via = (x.via || []).filter(id => id !== e.id);
  box.innerHTML = `<div class="row"><button id="b-rp-prev" aria-label="The step before" ${k ? "" : "disabled"}>◀</button>
      <span class="caps">step ${k + 1} of ${hist.length}</span><button id="b-rp-next" aria-label="The step after" ${k < hist.length - 1 ? "" : "disabled"}>▶</button>
      <button id="b-rp-play">${REPLAY.timer ? "pause" : k < hist.length - 1 ? "play" : "from the start"}</button><button id="b-rp-close">done</button></div>
    <div class="step" aria-live="polite"><b>${pct(x.effective)}</b> · ${esc(when(x.ts))} · ${esc(causeText(x.cause))}</div>`
    + (via.length ? `<div class="step">because ${via.map(id => S.model.byId.get(id) != null ? `<button data-go="${esc(id)}">${esc(nameOf(id, 40))}</button>` : esc(nameOf(id, 40))).join(" ")} changed</div>` : "");
  const spark = $("#inspector svg.spark"); if (spark) spark.querySelectorAll("circle[data-k]").forEach(c => c.classList.toggle("on", +c.dataset.k === k));
  const go = d => { replayStop(); REPLAY.k = Math.max(0, Math.min(hist.length - 1, REPLAY.k + d)); replayDraw(e, b); };
  $("#b-rp-prev").onclick = () => go(-1); $("#b-rp-next").onclick = () => go(1);
  $("#b-rp-close").onclick = () => { replayStop(); REPLAY.bid = null; box.innerHTML = ""; if (spark) spark.querySelectorAll("circle.on").forEach(c => c.classList.remove("on")); };
  $("#b-rp-play").onclick = () => {
    if (REPLAY.timer) { replayStop(); replayDraw(e, b); return; }
    if (REPLAY.k >= hist.length - 1) REPLAY.k = 0;
    if (REDUCED.matches) { go(1); return; }                 // under reduced motion, one step a press
    REPLAY.timer = setInterval(() => { if (REPLAY.k >= hist.length - 1 || REPLAY.bid !== e.id) { replayStop(); replayDraw(e, b); return; } REPLAY.k++; replayDraw(e, b); }, 1400);
    replayDraw(e, b);
  };
  box.querySelectorAll("button[data-go]").forEach(btn => btn.onclick = () => { replayStop(); select(S.model.byId.get(btn.dataset.go), { fly: true }); });
}
function ledgerHtml(b, live) {
  if (!b || !b.evidence.length) return `<div class="sect"><span class="caps">evidence</span><div class="note">None yet.</div></div>`;
  const rows = b.evidence.map(ev => {
    const badge = ev.provenance === "proposed" ? `proposed · ${esc(trunc(ev.by, 26))}` : ev.provenance === "observed" ? "observed · ALTER's record" : "stated · you";
    const state = ev.status === "pending" ? "pending: not counted" : ev.status === "rejected" ? (ev.provenance === "proposed" ? "rejected" : "set aside") : "counts";
    let acts = "";
    if (live) {
      if (ev.provenance === "proposed" && ev.status !== "accepted")
        acts += `<select data-str="${esc(ev.id)}" aria-label="Strength to accept it at">${["slight", "moderate", "strong"].map(s => `<option${s === ev.strength ? " selected" : ""}>${s}</option>`).join("")}</select><button data-acc="${esc(ev.id)}" aria-label="Accept this proposal; it will count">accept</button>`;
      if (ev.status !== "rejected")
        acts += `<button data-rej="${esc(ev.id)}" aria-label="${ev.provenance === "proposed" ? "Reject this proposal" : "Set this evidence aside"}">${ev.provenance === "proposed" ? "reject" : "set aside"}</button>`;
    }
    return `<li class="ev ${ev.status} ${ev.provenance}"><span class="badge ${ev.provenance}">${badge}</span> <span class="dir ${ev.direction}">${ev.direction}</span> · ${esc(ev.strength)} · <span class="st">${state}</span>
      <div class="evtext">${esc(clean(ev.text))}</div><div class="note">${ev.what ? `${esc(ev.what)} · ` : ""}${esc(when(ev.ts))}</div>${acts ? `<div class="evacts">${acts}</div>` : ""}</li>`;
  }).join("");
  return `<div class="sect"><span class="caps">evidence · ${b.counted} counted · ${b.pending} pending</span><ul class="ledger">${rows}</ul></div>`;
}

function restsOnCandidates(e) {
  const m = S.model, b = e.meta.belief, have = new Set(b ? b.rests_on : []);
  const restsOn = (from, goal) => {   // does `from` already rest, at any depth, on `goal`? Then adding it would loop
    const seen = new Set(), stack = [from];
    while (stack.length) {
      const x = stack.pop(); if (x === goal) return true; if (seen.has(x)) continue; seen.add(x);
      const j = m.byId.get(x), xb = j != null ? m.entities[j].meta.belief : null;
      if (xb) stack.push(...xb.rests_on);
    }
    return false;
  };
  const list = m.entities.filter(x => x.id !== e.id && x.meta.belief && x.meta.belief.effective != null && !have.has(x.id) && !restsOn(x.id, e.id));
  return list.sort((x, y) => (x.id.startsWith(e.id + "/") ? 0 : 1) - (y.id.startsWith(e.id + "/") ? 0 : 1)).slice(0, 80);
}
function restsOnHtml(e, b, live) {
  const m = S.model;
  let h = `<div class="sect"><span class="caps">rests on</span>`;
  const rows = (b ? b.rests_on : []).map(id => {
    const j = m.byId.get(id), x = j != null ? m.entities[j] : null;
    const p = x && x.meta.belief ? x.meta.belief.effective : ((b.arithmetic?.assumptions || []).find(a => a.id === id) || {}).p;
    const name = clean(x ? x.label : id);
    return `<li class="ro"><span class="n">${pct(p)}</span><span class="lbl"${j != null ? ` data-i="${j}" tabindex="0" role="link"` : ""}>${esc(trunc(name, 58))}</span>${live ? `<button data-rm="${esc(id)}" aria-label="Stop resting on ${esc(trunc(name, 40))}">remove</button>` : ""}</li>`;
  }).join("");
  h += rows ? `<ul class="ros">${rows}</ul>` : `<div class="note">Nothing. A belief rests on another when it needs that one to hold.</div>`;
  if (live) {
    const cands = restsOnCandidates(e);
    h += cands.length
      ? `<div class="row"><select id="b-ro-sel" aria-label="A belief this one needs to hold">${cands.map(x => `<option value="${esc(x.id)}">${pct(x.meta.belief.effective)} · ${esc(trunc(clean(x.label), 50))}</option>`).join("")}</select><button id="b-ro-add" aria-label="Rest this belief on the chosen one">add</button></div>`
      : `<div class="note">To rest it on something (one of its assumptions, say), select that record and say how sure you are of it first.</div>`;
  }
  const deps = b ? b.dependents : [];
  if (deps.length) h += `<div class="note">Resting on this: ${deps.map(id => esc(nameOf(id, 40))).join("; ")}</div>`;
  return h + `</div>`;
}

async function beliefAct(done, what, path, body, method = "POST", inverse = null) {
  if (STATIC) { toast(READONLY); return null; }
  try {
    const r = await api(path, { method, body: body || undefined });
    const ch = (r.propagated || []).filter(numChanged), n = ch.length;
    const msg = done + (n ? ` · it reached ${n} belief${n > 1 ? "s" : ""} resting on it: ${ch.slice(0, 3).map(x => `${nameOf(x.id, 26)} ${pct(x.before)} → ${pct(x.after)}`).join("; ")}${n > 3 ? `; and ${n - 3} more` : ""}` : "");
    const back = typeof inverse === "function" ? inverse(r) : inverse;   // some inverses need what the call returned
    if (back) canUndo(done, () => beliefCall(...back), msg); else toast(msg, n ? 7000 : 3800);
    applyBeliefResult(r);
    return r;
  } catch (err) { toast(`Could not ${what}: ${err.message}`, 7000); return null; }
}
async function beliefCall(path, body, method = "POST") {   // an undo's call: its numbers on the page, its error thrown
  const r = await api(path, { method, body: body || undefined });
  applyBeliefResult(r);
  return r;
}

// the server's answer, applied at once: the numbers on each record, the rests_on links, then the pulse
function applyBeliefResult(r, opts) {
  const m = S.model, views = [r.belief, ...(r.dependents || [])].filter(Boolean);
  const before = new Map(views.map(b => [b.id, (m.entities[m.byId.get(b.id)]?.meta.belief || {}).effective]));
  for (const b of views) { const i = m.byId.get(b.id); if (i != null) m.entities[i].meta.belief = b; }
  if (r.deleted) { const i = m.byId.get(r.deleted); if (i != null) delete m.entities[i].meta.belief; }
  relinkBeliefs(views, r.deleted);
  const root = r.belief ? r.belief.id : r.deleted;
  propagate(root, r.propagated || [], r.belief ? { before: before.get(r.belief.id), after: r.belief.effective } : null, opts);
  dueHud();
  if (S.selected >= 0) inspector();
}

function relinkBeliefs(views, deleted) {
  const f = S.field, ids = new Set(views.map(b => b.id));
  const sig = ls => ls.filter(l => l.rel === "rests_on").map(l => `${l.a}>${l.b}`).sort().join("|");
  const next = f.links.filter(l => !(l.rel === "rests_on" && (ids.has(l.a) || l.a === deleted || l.b === deleted)));
  for (const b of views) for (const on of b.rests_on) if (S.model.byId.has(on)) next.push({ a: b.id, b: on, rel: "rests_on" });
  if (sig(next) === sig(f.links)) return false;
  const act = S.act;
  f.links = next; S.model = buildModel(f); S.act = act;   // the same entities in the same order: indices hold
  return true;
}

// ------------------------------------------------------------------ propagation: a change travels to what rests on it
// The only animation beliefs add. A pulse runs along each rests_on link, from the belief that changed to the
// one resting on it, one step at a time in the server's topological order; when it arrives, that record lights,
// its peak moves to its new height and its label shows the change. Its colour says which way it went. Under
// prefers-reduced-motion there is no pulse: the peaks are simply where they now belong. `opts` (the talk's): a slower
// step and move, which records may say their change beside them (`notes`, else all), and `onLand(step, live)` as each
// one is reached (live: by its pulse, not by finishing at once).
const PROP = { run: null, log: null };
const PROP_STEP = 700, PROP_MOVE = 650;
const easeIO = k => k < 0 ? 0 : k > 1 ? 1 : k * k * (3 - 2 * k);
const numChanged = x => x.before !== x.after && !(x.before != null && x.after != null && Math.abs(x.after - x.before) < 1e-12);
function propagate(rootId, prop, rootChange, opts = {}) {
  finishPropagation();
  const STEP = opts.step || PROP_STEP, MOVE = opts.move || PROP_MOVE;
  const m = S.model, ri = m.byId.get(rootId), reduced = REDUCED.matches;
  const was = S.formCache.get(S.form);
  S.formCache.clear();
  const next = formPositions(S.form), L = R.layers.entities;
  const steps = [];
  if (ri != null) steps.push({ i: ri, depth: 0, via: [], before: rootChange?.before, after: rootChange?.after });
  for (const p of prop) {
    const i = m.byId.get(p.id); if (i == null) continue;
    steps.push({ i, depth: p.depth, via: p.via.map(v => m.byId.get(v)).filter(v => v != null), before: p.before, after: p.after });
  }
  // who moves, and with which change: a peak, and what is arranged around it (its assumptions, its experiment)
  const owner = new Map();
  for (const st of steps) {
    owner.set(st.i, st);
    if (S.form === "hypotheses") for (const l of m.inn[st.i]) if (["supports", "tests"].includes(l.rel) && !isPeak(m.entities[l.ai])) owner.set(l.ai, st);
  }
  const moving = new Map(), stray = [];
  for (let j = 0; j < m.entities.length; j++) {
    if (S.pulled.has(j)) continue;
    const a = L.cpu.to, b = next.ent;
    if (Math.abs(a[j * 3] - b[j * 3]) + Math.abs(a[j * 3 + 1] - b[j * 3 + 1]) + Math.abs(a[j * 3 + 2] - b[j * 3 + 2]) < 1e-5) continue;
    const st = owner.get(j);
    if (st) { if (!moving.has(st)) moving.set(st, []); moving.get(st).push(j); } else stray.push(j);
  }
  // the landscape: when only heights changed, each peak's hill rises or sinks with it
  let structural = stray.length > 0;
  const land = [];
  if (S.form === "hypotheses" && was && was.peaks && next.peaks) {
    const oldP = new Map(was.peaks.map(p => [p.i, p])), newP = new Map(next.peaks.map(p => [p.i, p]));
    const same = oldP.size === newP.size && [...newP].every(([i, p]) => oldP.has(i) && Math.abs(oldP.get(i).x - p.x) < 1e-9 && Math.abs(oldP.get(i).z - p.z) < 1e-9);
    if (!same) structural = true;
    else for (const st of steps) {
      const a = oldP.get(st.i), b = newP.get(st.i);
      if (!a || !b || Math.abs(b.h - a.h) < 1e-7) continue;
      const sub = R.layers.substrate.cpu.to, idx = [], g = [], r2 = (4 * b.s) ** 2;
      for (let s = 0; s < sub.length / 3; s++) {
        const dx = sub[s * 3] - b.x, dz = sub[s * 3 + 2] - b.z, d2 = dx * dx + dz * dz;
        if (d2 < r2) { idx.push(s); g.push(Math.exp(-d2 / (2 * b.s * b.s))); }
      }
      land.push({ st, dh: b.h - a.h, idx: Int32Array.from(idx), g: Float32Array.from(g), base: Float32Array.from(idx, s => sub[s * 3 + 1]) });
    }
  }
  const cur = L.cpu.to;
  const groups = [...moving].map(([st, js]) => ({ st, items: js.map(j => [j, Array.from(cur.subarray(j * 3, j * 3 + 3)), Array.from(next.ent.subarray(j * 3, j * 3 + 3))]) }));
  const pulses = [];
  for (const st of steps) for (const v of st.via) {
    if (!numChanged(st)) continue;
    const up = st.after != null && st.before != null ? st.after - st.before : 0;
    pulses.push({ a: v, b: st.i, depth: st.depth, color: up > 1e-9 ? [1.0, 0.82, 0.55] : up < -1e-9 ? [0.95, 0.42, 0.36] : [0.75, 0.72, 0.68] });
  }
  PROP.log = { root: rootId, order: steps.map(s => m.entities[s.i].id), depths: steps.map(s => s.depth),
               changed: steps.filter(numChanged).map(s => m.entities[s.i].id),
               edges: pulses.map(p => [m.entities[p.a].id, m.entities[p.b].id]), pulses: pulses.length, drawn: 0, maxPulses: 0,
               moved: [...moving.values()].flat().map(j => m.entities[j].id), structural, reduced, done: false, form: S.form };
  PROP.run = { steps, groups, land, pulses, next, structural, reduced, t0: null, lastLines: 0, step: STEP, move: MOVE,
               notes: opts.notes || null, onLand: opts.onLand || null,
               end: Math.max(0, ...steps.map(s => s.depth)) * STEP + MOVE + 60 };
  if (reduced) finishPropagation();   // no pulse: everything is where it now belongs, at once
}
function landNote(st) {
  if (!numChanged(st)) return null;
  return `${pct(st.before)} → ${pct(st.after)}`;
}
function landed(P, st, now, live) {        // a record reached: it lights, says what changed (if it may), and tells the talk
  st.lit = true; if (st.depth === 0 || numChanged(st)) S.act[st.i] = 1;
  // the talk's (P.notes) say it only when the pulse arrives: cut short by a change of form, they would be read on the wrong one
  const note = (!P.notes || (live && P.notes.has(st.i))) && landNote(st); if (note) S.beliefNotes.set(st.i, { text: note, until: now + 4500 });
  if (P.onLand) P.onLand(st, live);
}
function tickPropagation(now) {
  const P = PROP.run; if (!P) return;
  if (P.t0 == null) { if (R.morphing) return; P.t0 = now; }
  const t = now - P.t0, L = R.layers.entities, Ls = R.layers.substrate;
  const pts = [], cols = [];
  for (const pu of P.pulses) {
    const k = (t - (pu.depth - 1) * P.step) / P.step;
    if (k < 0 || k > 1) continue;
    const A = R.entityPos(pu.a), B = R.entityPos(pu.b);
    for (let s = 0; s < 7; s++) {           // the head, then a fading tail behind it
      const e = easeIO(Math.max(0, k - s * 0.04));
      pts.push(A[0] + (B[0] - A[0]) * e, A[1] + (B[1] - A[1]) * e, A[2] + (B[2] - A[2]) * e);
      cols.push(...pu.color, s ? 0.5 * (1 - s / 7) : 1);
    }
  }
  if (pts.length) { R.setPulses(new Float32Array(pts), new Float32Array(cols)); PROP.log.drawn++; PROP.log.maxPulses = Math.max(PROP.log.maxPulses, pts.length / 7); }
  else R.clearPulses();
  let movedE = false, movedS = false;
  for (const st of P.steps) {               // a record lights, and says what changed, when its pulse arrives
    if (st.lit || t < st.depth * P.step) continue;
    landed(P, st, now, true);
  }
  for (const g of P.groups) {
    const k = (t - g.st.depth * P.step) / P.move;
    if (k < 0 || g.done) continue;
    const e = easeIO(Math.min(1, k));
    for (const [j, a, b] of g.items) {
      const p = [a[0] + (b[0] - a[0]) * e, a[1] + (b[1] - a[1]) * e, a[2] + (b[2] - a[2]) * e];
      L.cpu.from.set(p, j * 3); L.cpu.to.set(p, j * 3);
    }
    movedE = true; if (k >= 1) g.done = true;
  }
  for (const h of P.land) {
    const k = (t - h.st.depth * P.step) / P.move;
    if (k < 0 || h.done) continue;
    const e = easeIO(Math.min(1, k));
    for (let n = 0; n < h.idx.length; n++) { const y = h.base[n] + h.dh * e * h.g[n], s = h.idx[n]; Ls.cpu.from[s * 3 + 1] = y; Ls.cpu.to[s * 3 + 1] = y; }
    movedS = true; if (k >= 1) h.done = true;
  }
  if (movedE) R.updateTargets("entities", L.cpu.from, L.cpu.to);
  if (movedS) R.updateTargets("substrate", Ls.cpu.from, Ls.cpu.to);
  if (movedE && now - P.lastLines > 90) { P.lastLines = now; buildLines(); }
  if (t >= P.end) finishPropagation();
}
function finishPropagation() {
  const P = PROP.run; if (!P) return;
  PROP.run = null; R.clearPulses();
  const L = R.layers.entities, Ls = R.layers.substrate, now = performance.now();
  for (const st of P.steps) if (!st.lit) landed(P, st, now, false);
  for (const g of P.groups) for (const [j, , b] of g.items) { L.cpu.from.set(b, j * 3); L.cpu.to.set(b, j * 3); }
  for (const h of P.land) for (let n = 0; n < h.idx.length; n++) { const y = h.base[n] + h.dh * h.g[n], s = h.idx[n]; Ls.cpu.from[s * 3 + 1] = y; Ls.cpu.to[s * 3 + 1] = y; }
  if (P.groups.length) R.updateTargets("entities", L.cpu.from, L.cpu.to);
  if (P.land.length) R.updateTargets("substrate", Ls.cpu.from, Ls.cpu.to);
  if (PROP.log) PROP.log.done = true;
  if (P.structural) {                       // the layout itself changed (a peak appeared, a link moved a network)
    if (P.reduced) { const t = formPositions(S.form); R.updateTargets("entities", applyPulled(t.ent.slice()), applyPulled(t.ent.slice())); R.updateTargets("substrate", t.sub.slice(), t.sub.slice()); R.mix = 1; buildLines(); }
    else setForm(S.form, { frame: false });
  } else buildLines();
  updateState();
}

// ------------------------------------------------------------------ calibration: how sure you were, against what happened
let calibReturn = null;

// ------------------------------------------------------------------ week by week: how your thinking moved
// A reading panel (W): each week's records, newest first, as what was done (asked, discussed, challenged, decided,
// noted, built), what it was about (the words most particular to that week's titles, against every other week's), what
// was new that week (words in its titles that no earlier week has), and its notable records, each one click from the
// field. Computed here from the records' own dates and titles: no model, nothing invented. Weeks start on Monday.
// what the person did, and apart from it what models wrote for them (a debate's arguments, a challenge's counterexamples,
// assumptions and alternatives), so a model's words are never counted as the person's thinking (the evidence/inference
// line #134 draws)
const WEEK_DOING = [
  ["asked", ["exchange", "request"]], ["debated", ["debate"]], ["challenged", ["hypothesis"]],
  ["decided", ["decision", "goal", "objective", "project", "plan"]], ["noted", ["note", "knowledge", "memory"]],
  ["built", ["commit", "task", "run", "agent"]], ["models wrote", ["argument", "counter", "alternative", "assumption", "experiment"]],
];
// the words come only from what the person wrote or asked: not from work (a commit's subject is mostly its merge line),
// and not from what models wrote
const THINK_KINDS = new Set(["exchange", "request", "note", "knowledge", "memory", "decision", "goal", "objective", "project", "plan", "hypothesis", "debate"]);
const WEEK_NOTABLE = ["debate", "decision", "goal", "objective", "hypothesis", "project"];
const STOPWORDS = new Set(("about above after again against also among another because been before being below between both "
  + "could does doing down during each from further have having here into just like made make more most much must only other "
  + "over same should since some such than that their them then there these they this those through under until very were what "
  + "when where which while will with would your yours demo mayank alter well good need want best back even ever every last "
  + "next once still take used uses using thing things really today week year time").split(" "));
// a plural counts as its singular: "blocks" and "block" are one word (and "studies" is "study")
const singular = w => /ies$/.test(w) && w.length > 5 ? w.slice(0, -3) + "y" : /[^su]s$/.test(w) && w.length > 4 ? w.slice(0, -1) : w;
const titleWords = s => (clean(s).toLowerCase().match(/[a-z][a-z0-9]{3,}/g) || []).map(singular).filter(w => !STOPWORDS.has(w));
const weekStart = t => { const d = new Date(t); if (isNaN(d)) return null; d.setHours(0, 0, 0, 0); d.setDate(d.getDate() - ((d.getDay() + 6) % 7)); return d; };
function weeksOf(m, max = 12) {
  const by = new Map();
  m.entities.forEach((e, i) => {
    const d = e.t ? weekStart(e.t) : null; if (!d) return;
    const k = d.toISOString().slice(0, 10), w = by.get(k) || by.set(k, { start: d, key: k, idx: [] }).get(k); w.idx.push(i);
  });
  const all = [...by.values()].sort((x, y) => x.start - y.start);       // oldest first, to know what was new when
  const tf = all.map(w => { const c = new Map(); for (const i of w.idx) if (THINK_KINDS.has(m.entities[i].kind)) for (const t of new Set(titleWords(m.entities[i].label))) c.set(t, (c.get(t) || 0) + 1); return c; });
  const df = new Map(); for (const c of tf) for (const t of c.keys()) df.set(t, (df.get(t) || 0) + 1);
  const seen = new Set(), N = all.length, out = [];
  all.forEach((w, k) => {
    const c = tf[k], scored = [...c.entries()].filter(([, n]) => n >= 2).map(([t, n]) => [t, n * Math.log(1 + N / df.get(t))]).sort((p, q) => q[1] - p[1]);
    const fresh = [...c.entries()].filter(([t, n]) => n >= 2 && !seen.has(t)).sort((p, q) => q[1] - p[1]).map(([t]) => t);
    for (const t of c.keys()) seen.add(t);
    const deg = i => m.out[i].length + m.inn[i].length;
    const named = new Set(), notable = w.idx.filter(i => WEEK_NOTABLE.includes(m.entities[i].kind)).sort((p, q) => deg(q) - deg(p))
      .filter(i => { const t = clean(m.entities[i].label).trim().toLowerCase(); return !named.has(t) && named.add(t); }).slice(0, 4);   // one button per title
    const end = new Date(w.start); end.setDate(end.getDate() + 6);
    out.push({ key: w.key, start: w.start, end, n: w.idx.length,
      doing: WEEK_DOING.map(([verb, kinds]) => [verb, w.idx.filter(i => kinds.includes(m.entities[i].kind)).length]).filter(([, n]) => n),
      about: scored.slice(0, 6).map(([t]) => t), fresh: k ? fresh.slice(0, 5) : [], notable });   // the first week has nothing earlier to be new against
  });
  return out.reverse().slice(0, max);                                    // newest first
}
const fmtDay = d => d.toLocaleDateString(undefined, { day: "numeric", month: "short" });
let weeksReturn = null;

// ------------------------------------------------------------------ places: where you were, kept
// S keeps the place you are at: the form, where the camera is, and the record open there. "places" under "more" takes
// you back (the form, then a flight to the same view, then the record, if it is still there). Kept in this browser,
// twelve at most, newest first; a demonstration's places are kept apart from your own. Keeping one can be taken back.
const PLACES_KEY = STATIC ? "mayank.places.demo" : "mayank.places", PLACES_MAX = 12;
const placesAll = () => { try { const v = JSON.parse(localGet(PLACES_KEY, "[]")); return Array.isArray(v) ? v : []; } catch { return []; } };
const placesKeep = list => localSet(PLACES_KEY, JSON.stringify(list.slice(0, PLACES_MAX)));
function keepPlace() {
  if (!S.model) return;
  const c = R.camera, sel = S.selected >= 0 ? S.model.entities[S.selected] : null;
  const name = sel ? trunc(clean(sel.label), 40) : `${S.form}, ${new Date().toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" })}`;
  const place = { id: `p${Date.now().toString(36)}`, name, form: S.form, view: [c.theta, c.phi, c.radius, [...c.target]], record: sel ? sel.id : null, at: new Date().toISOString() };
  placesKeep([place, ...placesAll()]); renderPlaces();
  canUndo(`Kept this place: “${name}”`, async () => { placesKeep(placesAll().filter(p => p.id !== place.id)); renderPlaces(); },
    `Kept this place: “${name}”. Find it under more → your thinking.`);
  flashMore();
}
function flashMore() {   // the place is kept under “more”: the button says so where the eye is
  const b = $("#morebtn"); b.classList.remove("flash"); void b.offsetWidth; b.classList.add("flash");
  setTimeout(() => b.classList.remove("flash"), 1600);
}
function goPlace(id) {
  const p = placesAll().find(x => x.id === id); if (!p || !S.model) return;
  setMore(false);
  if (p.form !== S.form) setForm(p.form, { frame: false });
  const [theta, phi, radius, target] = p.view;
  R.camera.frame(theta, phi, radius, target, REDUCED.matches ? 400 : 1400);
  const i = p.record != null ? S.model.byId.get(p.record) : null;
  if (p.record != null && i == null) toast(`Back at “${p.name}”; its record is no longer shown.`);
  else { select(i == null ? -1 : i); toast(`Back at “${p.name}”.`, 2200); }
}
function renderPlaces() {
  const el = $("#places"); if (!el) return;
  const list = placesAll();
  el.innerHTML = list.length ? list.map(p => `<span class="place"><button data-go="${esc(p.id)}" title="${esc(p.form)}">${esc(p.name)}</button><button class="x" data-rm="${esc(p.id)}" aria-label="Forget the place ${esc(p.name)}">×</button></span>`).join("")
    : `<span class="none">None yet: press S to keep the place you are at.</span>`;
  el.querySelectorAll("button[data-go]").forEach(b => b.onclick = () => goPlace(b.dataset.go));
  el.querySelectorAll("button[data-rm]").forEach(b => b.onclick = () => { placesKeep(placesAll().filter(p => p.id !== b.dataset.rm)); renderPlaces(); });
}
function toggleWeeks() {
  const el = $("#weeks");
  if (el.classList.contains("show")) { closeWeeks(); return; }
  if (!S.model) return;
  weeksReturn = document.activeElement;
  const m = S.model, ws = weeksOf(m), whose = STATIC ? "these records" : "your thinking";
  let h = `<button class="x" id="weeks-close" aria-label="Close week by week">×</button><span class="caps">week by week</span>
    <h2>How ${whose} moved</h2>
    <div class="note">Each week's records, newest first: what was done (and, apart, what models wrote), the words most particular to that week's own questions, notes and decisions, what was new then, and its notable records. From the records' own dates and titles; no model.</div>`;
  if (!ws.length) h += `<div class="note">No dated records yet.</div>`;
  for (const w of ws) {
    h += `<section class="wk"><h3>${esc(fmtDay(w.start))} – ${esc(fmtDay(w.end))}<span class="n">${w.n} record${w.n === 1 ? "" : "s"}</span></h3>
      <div class="doing">${w.doing.map(([verb, n]) => `<span>${verb} <b>${n}</b></span>`).join("")}</div>`
      + (w.about.length ? `<div class="about"><span class="caps">about</span>${w.about.map(esc).join(" · ")}</div>` : "")
      + (w.fresh.length ? `<div class="about"><span class="caps">new that week</span>${w.fresh.map(esc).join(" · ")}</div>` : "")
      + (w.notable.length ? `<div class="acts">${w.notable.map(i => `<button data-id="${esc(m.entities[i].id)}">${esc(trunc(clean(m.entities[i].label), 52))}</button>`).join("")}</div>` : "")
      + `</section>`;
  }
  el.innerHTML = h; el.classList.add("show");
  $("#weeks-close").onclick = closeWeeks;
  // by id, not by index: a refresh while the panel is open may rebuild the model in another order
  el.querySelectorAll("button[data-id]").forEach(b => b.onclick = () => {
    closeWeeks(); const j = S.model.byId.get(b.dataset.id); if (j != null) select(j, { fly: true }); else toast("That record is no longer shown.");
  });
  $("#weeks-close").focus();
}
function closeWeeks() {
  $("#weeks").classList.remove("show");
  if (weeksReturn && weeksReturn.focus && document.contains(weeksReturn)) weeksReturn.focus();
  weeksReturn = null;
}
// ------------------------------------------------------------------ the kernel's twenty agents (`mayank`)
// Read from kernel.db through /v1/mayank/kernel, every 1.2 s while open: a chip lights when its agent starts and
// settles when it finishes, the timeline is the run's own events, and the answer and checks are the run's record.
// With no run yet it says so; nothing here is animated for its own sake.
const KER = { open: false, timer: 0, cursor: 0, data: null, runs: new Map(), current: null, ret: null, sig: "" };
async function toggleKernel() {
  if (KER.open) { closeKernel(); return; }
  KER.open = true; KER.ret = document.activeElement; KER.cursor = 0; KER.runs = new Map(); KER.current = null; KER.sig = ""; KER.agents = false;
  $("#kernel").innerHTML = `<span class="caps">the twenty agents</span><div class="note">Reading what they did…</div>`;
  $("#kernel").classList.add("show");
  await pollKernel();
}
function closeKernel() {
  KER.open = false; clearTimeout(KER.timer);
  $("#kernel").classList.remove("show");
  if (KER.ret && KER.ret.focus && document.contains(KER.ret)) KER.ret.focus();
}
async function pollKernel() {
  if (!KER.open) return;
  try {
    const r = await api(`/v1/mayank/kernel?since=${KER.cursor}`);
    KER.data = r;
    for (const e of r.events || []) kernelEvent(e);
    KER.cursor = Math.max(KER.cursor, r.cursor || 0);
    renderKernel();
  } catch (err) {
    $("#kernel").innerHTML = `<button class="x" id="kernel-close" aria-label="Close the agents">×</button><span class="caps">the twenty agents</span><div class="note" style="color:var(--rec)">${esc(err.message)}</div>`;
    $("#kernel-close").onclick = closeKernel;
  }
  KER.timer = setTimeout(pollKernel, 1200);
}
function kernelEvent(e) {
  let run = KER.runs.get(e.run);
  if (!run) { run = { id: e.run, t0: e.t, agents: new Map(), chosen: new Set(), calls: 0 }; KER.runs.set(e.run, run); }
  const d = e.data || {};
  if (e.kind === "run.start") { run.t0 = e.t; run.instruction = d.instruction || ""; KER.current = e.run; }
  else if (e.kind === "coalition") (d.agents || []).forEach(a => run.chosen.add(a));
  else if (e.kind.startsWith("agent.")) {
    const st = e.kind.slice(6), a = run.agents.get(e.agent) || {};
    if (st === "start") { a.start = e.t; a.state = "run"; }
    else if (st === "done" || st === "fail") { a.end = e.t; a.state = st; a.ms = d.ms; a.note = d.note; }
    else if (st === "retry") a.retries = (a.retries || 0) + 1;
    else if (st === "skip") a.state = "skip";
    run.agents.set(e.agent, a);
  } else if (e.kind === "model.call") run.calls++;
  else if (e.kind === "model.start") run.asking = d.arm || "a model";   // a model is being asked now (the terminal's core shows the same)
  else if (e.kind === "memory.used") run.memory = (d.items || []).length;
  else if (e.kind === "answer.ready") { run.answer = d.text || ""; run.asking = null; }   // the answer, before its check ends
  else if (e.kind === "verify.result") { run.label = d.label; run.evidence = !!d.evidence; run.asking = null; }
  else if (e.kind === "code.run") (run.code = run.code || []).push({ agent: e.agent, ...d });   // each confined run of written code
  else if (e.kind === "run.done") { run.status = d.status; run.ms = d.ms; run.plan = d.plan; }
  if (!KER.current) KER.current = e.run;
}
// The twenty agents as one intelligence. Below the architect's depth a run reads as what MAYANK did, every line from
// the run's own record: how it read the request, the plan it chose, the model calls and confined code runs it made,
// each check and how it was made, and the outcome. Nothing is said for an agent that merely ran (most leave no note,
// and an agent such as Recovery runs whether or not there is anything to recover). The architect, or anyone who asks,
// sees the twenty agents themselves.
const CLS_PLAIN = { math: "a calculation", data: "a question about data", finance: "a money calculation", science: "a science calculation",
  schedule: "a schedule to work out", code: "code to write", write: "a piece of writing", research: "a question to look into",
  plan: "a plan to make", recall: "something to recall from your memory", whatif: "a what-if", chat: "a question" };
const PLAN_PLAIN = { local: "work it out here, on this computer", cached: "use a result it had already verified",
  cite: "answer from the files, quoting them", clarify: "ask what you meant first",
  compose: "have a model write it, then check it against what you asked", decline: "decline it",
  goal: "hand it to ALTER as a goal, which asks before it acts", model: "ask a model (an answer it does not check)",
  parts: "split it into parts and answer each", program: "have a model write the code, then test it confined",
  recall: "recall it from your memory", whatif: "work out the what-if here",
  repair: "repair the code and test it again", requote: "find the quotations again", rewrite: "rewrite it to meet what you asked" };
const plainOf = (map, k) => map[k] || String(k || "").replace(/_/g, " ");
function kernelStory(r, run, rec) {
  let h = `<button class="x" id="kernel-close" aria-label="Close">×</button><span class="caps">MAYANK · what it did</span>`;
  if (!r.available) h += `<div class="note">${esc(r.note || "no kernel runs yet")}</div>`;
  if (run || rec) {
    const x = rec || {}, status = x.status || (run && run.status) || "running", steps = [];
    const plan = x.plan || (run && run.plan), calls = run ? run.calls : 0;
    if (x.cls) steps.push(`Read it as ${plainOf(CLS_PLAIN, x.cls)}.`);
    if (plan) steps.push(`Chose to ${plainOf(PLAN_PLAIN, plan)}.`);
    if (status !== "running") steps.push(calls ? `Asked a model ${calls} time${calls === 1 ? "" : "s"}.` : "Used no model.");
    for (const c of (run && run.code) || []) steps.push(c.ran ? `Ran the code confined: ${c.loaded ? `${c.passed} of ${c.n} tests passed` : "it did not load"}.`
      : `Did not run the code: ${c.why || "no reason recorded"}.`);
    for (const c of x.checks || []) steps.push(`${c.ok ? "✓" : "✗"} Checked: ${c.name} (${c.how})`);
    h += `<div class="instr">${esc(x.instruction || (run && run.instruction) || "")}</div>`;
    h += steps.length ? `<ol class="story">${steps.map(s => `<li>${esc(s)}</li>`).join("")}</ol>` : `<div class="note">Working on it…</div>`;
    h += `<div class="outcome">${esc(status === "running" ? "Still working." : status[0].toUpperCase() + status.slice(1) + ".")}</div>`;
    const ans = x.answer || (run && run.answer);
    if (ans) h += `<div class="ans">${esc(ans)}</div>`;
    const label = x.status || (run && run.label);   // evidence and agreement are never drawn as the same thing
    if (run && run.label && !x.status) h += `<div class="note">${run.evidence ? "✓ checked by evidence: " + esc(run.label)
      : run.label === "corroborated" ? "≈ two models agree: agreement, not evidence" : run.label === "disputed" ? "⚠ two models disagree"
      : esc(run.label)}</div>`;
    else if (run && run.answer && !label) h += `<div class="note">checking…</div>`;
    if (run && run.asking && !ans) h += `<div class="note">asking ${esc(run.asking)}…</div>`;
    const n = x.agents || (run ? [...run.agents.values()].filter(a => a.start != null).length : 0), ms = x.ms ?? (run && run.ms);
    h += `<div class="note">${n} of its twenty agents took part${ms != null ? `, in ${(+ms).toFixed(0)} ms` : ""}.`
      + ` <button type="button" id="kernel-agents">show the twenty agents</button></div>`;
  }
  h += kernelQueue(r);
  if ((r.runs || []).length) h += `<div class="runs"><span class="caps">recent</span>` + r.runs.map(x =>
    `<button type="button" data-run="${esc(x.id)}" class="${x.id === KER.current ? "on" : ""}">${esc(x.status)} · ${esc(trunc(x.instruction || "", 70))}</button>`).join("") + `</div>`;
  h += `<div class="note">Each line is from the run's own record in kernel.db. Run one: <span class="mono">mayank do "what is 15% of 80"</span>`
    + ` · in the background: <span class="mono">mayank do "..." --background</span></div>`;
  return h;
}
// The background queue (`mayank do "..." --background`), from the same read: what is waiting, running and done, each
// job's own words, the run it became one click away, and cancel or retry where the queue allows them. A job recorded as
// running with no live worker is said to be interrupted, as `mayank queue` says it.
const JOB_PLAIN = { queued: "waiting", running: "running", cancelling: "stopping", done: "done", failed: "failed", cancelled: "cancelled",
  interrupted: "waiting for you" };
function kernelQueue(r) {
  const jobs = r.jobs || [];
  if (!jobs.length) return "";
  const n = st => jobs.filter(j => j.status === st && !j.interrupted).length, run = n("running"), wait = n("queued");
  let h = `<div class="queue" aria-live="polite"><span class="caps">in the background</span> <span class="note">`
    + `${run ? `${run} running` : "nothing running"}${wait ? ` · ${wait} waiting` : ""} · ${r.worker ? "the worker is on" : "no worker running"}</span>`;
  for (const j of jobs) {
    const st = j.interrupted ? "interrupted" : j.status;
    const label = j.interrupted ? "interrupted: it resumes when the worker next starts"
      : st === "done" ? `done: ${j.outcome || ""}` : (st === "failed" || st === "interrupted") && j.outcome ? `${JOB_PLAIN[st]}: ${j.outcome}` : JOB_PLAIN[st] || st;
    const acts = (st === "queued" || (st === "running" || st === "interrupted") && !j.interrupted ? `<button type="button" data-qact="cancel" data-job="${esc(j.id)}" data-why="${st === "running" ? "it stops at its next step" : "a cancelled job never runs"}">cancel</button>` : "")
      + (st === "interrupted" && !j.interrupted || st === "failed" ? `<button type="button" data-qact="retry" data-job="${esc(j.id)}">run again</button>` : "");
    h += `<div class="job ${esc(st)}"><span class="dot" aria-hidden="true"></span>`
      + (j.run ? `<button type="button" class="what" data-run="${esc(j.run)}">${esc(trunc(j.unreadable ? "(unreadable)" : j.text || "", 80))}</button>`
               : `<span class="what">${esc(trunc(j.unreadable ? "(unreadable)" : j.text || "", 80))}</span>`)
      + `<span class="st">${esc(label)}${j.cloud ? " · may use a model" : ""}</span>${acts}</div>`;
  }
  return h + `</div>`;
}
// Time by plan (kernel/timings.py, `mayank timings`): each plan's p50, p95 and p99 by nearest rank, and the model calls
// it spends per verified answer, over the latest 500 finished runs. A plan with few runs says so.
const fmtMs = ms => ms == null ? "–" : ms < 1000 ? `${Math.round(ms)} ms` : ms < 60000 ? `${(ms / 1000).toFixed(1)} s`
  : `${Math.floor(Math.round(ms / 1000) / 60)} min ${Math.round(ms / 1000) % 60} s`;
function kernelTimings(r) {
  const t = r.timings || {}, plans = t.plans || [];
  if (!plans.length) return "";
  return `<div class="timings"><span class="caps">time by plan</span> <span class="note">over your latest ${t.runs} runs · p50 / p95 / p99</span>`
    + `<table><thead><tr><th>plan</th><th>runs</th><th>p50</th><th>p95</th><th>p99</th><th>verified</th><th>model calls per verified</th></tr></thead><tbody>`
    + plans.map(p => `<tr${p.few ? ' class="few" title="few runs: p95 and p99 are near the slowest"' : ""}><td>${esc(p.plan)}</td>`
      + `<td>${p.n}</td><td>${fmtMs(p.p50)}</td><td>${fmtMs(p.p95)}</td><td>${fmtMs(p.p99)}</td><td>${p.verified}/${p.n}</td>`
      + `<td>${p.calls_per_verified == null ? "none verified" : p.calls_per_verified}</td></tr>`).join("")
    + `</tbody></table>${t.unreadable ? `<div class="note">${t.unreadable} run(s) could not be opened and are not counted.</div>` : ""}</div>`;
}
async function queueAct(job, action) {
  try {
    const r = await api(`/v1/mayank/queue/${encodeURIComponent(job)}/${action}`, { method: "POST" });
    toast(r.ok ? (action === "cancel" ? "Cancelled: it will not run." : "Queued again: the worker runs it.") : `Not done: ${r.said}.`);
  } catch (err) { toast(`Not done: ${err.message}`); }
  KER.sig = ""; clearTimeout(KER.timer); pollKernel();
}
function kernelWire(el) {
  $("#kernel-close").onclick = closeKernel;
  el.querySelectorAll("[data-run]").forEach(b => b.onclick = () => { KER.current = b.dataset.run; KER.sig = ""; renderKernel(); });
  el.querySelectorAll("[data-qact]").forEach(b => b.onclick = () => {
    if (b.dataset.qact === "cancel" && !b.dataset.armed) {   // one-way, as btnOnce: a cancelled job never runs, and nothing brings it back
      b.dataset.armed = "1"; b.textContent = `cancel? Again to confirm: ${b.dataset.why}`;
      b._t = setTimeout(() => { delete b.dataset.armed; b.textContent = "cancel"; }, 4000);
      return;
    }
    clearTimeout(b._t); b.disabled = true; queueAct(b.dataset.job, b.dataset.qact);
  });
  const a = $("#kernel-agents"); if (a) a.onclick = () => { KER.agents = true; KER.sig = ""; renderKernel(); architectSignal("open the twenty agents"); };
  const s = $("#kernel-story"); if (s) s.onclick = () => { KER.agents = false; KER.sig = ""; renderKernel(); };
}
function renderKernel() {
  const r = KER.data, el = $("#kernel");
  const run = KER.runs.get(KER.current) || null;
  const sig = `${KER.cursor}|${KER.current}|${(r.runs || []).length}|${(r.timings || {}).runs}|${r.worker}|${(r.jobs || []).map(j => j.id + j.status + j.interrupted).join()}`;
  if (sig === KER.sig) return;                        // nothing new: leave focus and scroll where they are
  KER.sig = sig;
  const keep = el.scrollTop;
  const rec = (r.runs || []).find(x => run && x.id === run.id) || null;
  const story = depth() !== "architect" && !KER.agents;
  el.classList.toggle("story", story);
  if (story) { el.innerHTML = kernelStory(r, run, rec); el.scrollTop = keep; kernelWire(el); return; }
  const chip = a => {
    const st = run && run.agents.get(a.name), cls = st ? st.state : (run && run.chosen.has(a.name) ? "chosen" : "");
    const tail = st && st.ms != null ? `${(+st.ms).toFixed(1)} ms` : a.runs ? `${a.runs} runs` : "";
    return `<div class="ag ${cls}" title="${esc(a.does)}"><span><span class="n">${String(a.number).padStart(2, "0")}</span>${esc(a.name)}</span><small>${tail}</small></div>`;
  };
  let h = `<button class="x" id="kernel-close" aria-label="Close the agents">×</button><span class="caps">MAYANK · the twenty agents</span>`
    + (depth() !== "architect" ? ` <button type="button" id="kernel-story">back to what it did</button>` : "");
  if (!r.available) h += `<div class="note">${esc(r.note || "no kernel runs yet")}</div>`;
  h += `<div class="groups">` + ["cognition", "research", "execution", "evolution"].map(g =>
    `<div class="grp"><h3>${g}</h3>${r.agents.filter(a => a.group === g).map(chip).join("")}</div>`).join("") + `</div>`;
  if (run) {
    const status = (rec && rec.status) || run.status || "running";
    h += `<div class="runbox"><span class="caps">${esc(status)}${rec && rec.cls ? " · " + esc(rec.cls) : ""}${(rec && rec.plan) || run.plan ? " · plan " + esc((rec && rec.plan) || run.plan) : ""}${rec && rec.arm ? " · " + esc(rec.arm) : ""}${run.calls ? ` · ${run.calls} model call${run.calls > 1 ? "s" : ""}` : ""}${run.ms != null ? ` · ${(+run.ms).toFixed(0)} ms` : ""}</span>`;
    h += `<div class="instr">${esc((rec && rec.instruction) || run.instruction || "")}</div>`;
    if (rec && rec.answer) h += `<div class="ans">${esc(rec.answer)}</div>`;
    if (rec && rec.checks && rec.checks.length) h += `<div class="note">${rec.checks.map(c => `${c.ok ? "✓" : "✗"} ${esc(c.name)}: ${esc(c.how)}`).join("<br>")}</div>`;
    if (run.code && run.code.length) h += `<div class="note">` + run.code.map(c => c.ran
      ? `${esc(c.agent)} ran the code confined (${esc(c.backend || "sandbox")}): ${c.loaded ? `${c.passed}/${c.n} tests passed` : "it did not load"} · ${(+(c.ms || 0)).toFixed(0)} ms`
      : `${esc(c.agent)} did not run the code: ${esc(c.why || "")}`).join("<br>") + `</div>`;
    const rows = [...run.agents.entries()].filter(([, a]) => a.start != null).sort((x, y) => x[1].start - y[1].start);
    const end = Math.max(run.t0 + 0.001, ...rows.map(([, a]) => a.end || a.start));
    const span = end - run.t0;
    h += `<div class="tl" aria-label="When each agent ran">` + rows.map(([name, a]) => {
      const l = (a.start - run.t0) / span * 100, w = ((a.end || end) - a.start) / span * 100;
      return `<span>${esc(name)}</span><span class="track"><span class="bar ${a.state === "fail" ? "fail" : a.state === "run" ? "run" : ""}" style="left:${l.toFixed(2)}%;width:${Math.max(0.4, w).toFixed(2)}%"></span></span><span>${a.ms != null ? (+a.ms).toFixed(1) + " ms" : ""}</span>`;
    }).join("") + `</div></div>`;
  }
  h += kernelQueue(r);
  if ((r.runs || []).length) {
    h += `<div class="runs"><span class="caps">recent runs</span>` + r.runs.map(x =>
      `<button type="button" data-run="${esc(x.id)}" class="${x.id === KER.current ? "on" : ""}">${esc(x.status)} · ${esc(x.cls || "")} · ${esc(x.plan || "")} · ${(x.ms || 0).toFixed(0)} ms · ${esc((x.instruction || "").slice(0, 70))}</button>`).join("") + `</div>`;
  }
  if (r.available) {                                    // what the kernel has learned so far, from the same store
    const arms = (r.arms || []).slice(0, 6).map(a => `${esc(a.ctx)} · ${esc(a.arm)}: ${Math.round(100 * a.p_mean)}% over ${a.n}`).join(" · ");
    h += `<div class="note">learned · policy ${r.policy ? "v" + r.policy : "default"} · ${r.forecasts} forecast${r.forecasts === 1 ? "" : "s"} scored`
      + (r.brier != null ? ` (Brier ${(+r.brier).toFixed(3)})` : "") + (arms ? ` · models: ${arms}` : "") + `</div>`;
  }
  h += kernelTimings(r);
  h += `<div class="note">Every light here is an event in kernel.db, written by <span class="mono">mayank</span>. Run one: <span class="mono">mayank do "what is 15% of 80"</span></div>`;
  el.innerHTML = h;
  el.scrollTop = keep;
  kernelWire(el);
}

async function toggleCalibration() {
  const el = $("#calib");
  if (el.classList.contains("show")) { closeCalibration(); return; }
  calibReturn = document.activeElement;
  el.innerHTML = `<span class="caps">calibration</span><div class="note">Reading your resolved beliefs…</div>`;
  el.classList.add("show");
  try { renderCalibration(await api("/v1/mayank/calibration")); }
  catch (err) {
    el.innerHTML = `<button class="x" id="calib-close" aria-label="Close calibration">×</button><span class="caps">calibration</span><div class="note" style="color:var(--rose)">${esc(err.message)}</div>`;
    $("#calib-close").onclick = closeCalibration; $("#calib-close").focus();
  }
}
function closeCalibration() {
  $("#calib").classList.remove("show");
  if (calibReturn && calibReturn.focus && document.contains(calibReturn)) calibReturn.focus();
  calibReturn = null;
}
const num = (v, d = 3) => v == null ? "—" : (+v).toFixed(d);
function reliabilitySvg(bins) {
  const W = 340, H = 300, L = 46, Rt = 14, T = 12, Bt = 44, iw = W - L - Rt, ih = H - T - Bt;
  const X = p => L + iw * p, Y = p => T + ih * (1 - p);
  let s = `<svg class="rel" viewBox="0 0 ${W} ${H}" role="group" aria-label="Reliability diagram: the share of beliefs that held, against how sure you were. The table beside it has the same numbers.">`;
  for (const v of [0, 0.25, 0.5, 0.75, 1]) {
    s += `<line class="grid" x1="${X(0)}" x2="${X(1)}" y1="${Y(v)}" y2="${Y(v)}"/><line class="grid" x1="${X(v)}" x2="${X(v)}" y1="${Y(0)}" y2="${Y(1)}"/>`;
    s += `<text x="${L - 7}" y="${Y(v) + 3.5}" text-anchor="end">${v * 100}%</text><text x="${X(v)}" y="${Y(0) + 15}" text-anchor="middle">${v * 100}%</text>`;
  }
  s += `<line class="diag" x1="${X(0)}" y1="${Y(0)}" x2="${X(1)}" y2="${Y(1)}"/>`;
  s += `<text class="ax" x="${L + iw / 2}" y="${H - 8}" text-anchor="middle">how sure you were</text>`;
  s += `<text class="ax" transform="translate(12 ${T + ih / 2}) rotate(-90)" text-anchor="middle">share that held</text>`;
  for (const key of ["first", "final"]) for (const c of bins) {
    const d = c[key]; if (!d.n) continue;
    const r = Math.min(9, 4 + 1.5 * Math.sqrt(d.n)), x = X(d.mean_p).toFixed(1), y = Y(d.held).toFixed(1);
    const tip = `${key === "first" ? "First stated" : "After updating"}: ${d.n} belief${d.n > 1 ? "s" : ""} at ${pct(d.mean_p)} on average; ${pct(d.held)} held.`;
    s += `<g class="pt ${key}" tabindex="0" role="img" aria-label="${esc(tip)}" data-tip="${esc(tip)}"><circle class="hit" cx="${x}" cy="${y}" r="12"/><circle class="mk" cx="${x}" cy="${y}" r="${r.toFixed(1)}"/></g>`;
  }
  return s + `</svg>`;
}
function renderCalibration(c) {
  const el = $("#calib"), sc = c.selfchecks || { n: 0 }, ch = c.challenger || {};
  const helped = c.updating_helped;
  const helpedText = helped == null ? "—" : helped > 1e-9 ? `yes, by ${num(helped)}` : helped < -1e-9 ? `no: worse by ${num(-helped)}` : "no change";
  const range = cell => `${Math.round(cell.lo * 100)}–${Math.round(cell.hi * 100)}%`;
  let h = `<button class="x" id="calib-close" aria-label="Close calibration">×</button><span class="caps">calibration</span>
    <h2>How sure you were, against what happened</h2>
    <div class="note">From resolved beliefs only: your first stated confidence, and your effective probability when the belief resolved, scored against the outcome.</div>`;
  const L = c.learning;
  if (L) {                                   // the review's three measures of demonstrated learning, from the records
    const of = (k, n) => n ? `${k} of ${n}` : "—";
    h += `<h3 style="margin-top:14px">What you can show you learned</h3><div class="tiles">
      <div class="tile"><b>${of(L.explained.right, L.explained.checks)}</b><span>unassisted checks right: explained it yourself</span></div>
      <div class="tile"><b>${of(L.mistakes.amplify_wrong, L.mistakes.amplify_marked)}</b><span>of your answers before MAYANK's, marked as not holding: mistakes you found yourself</span></div>
      <div class="tile"><b>${of(L.kept.right, L.kept.checks)}</b><span>still right a week or more after you first were: kept it</span></div></div>`;
    if (!L.explained.checks && !L.mistakes.amplify_marked)
      h += `<div class="note">None of these yet: take an unassisted check on a skill (select it, T), or answer before MAYANK with “let me think first”. A skill checked again a week after you first get it right counts as kept.</div>`;
  }
  if (!c.n) h += `<div class="smalln">No resolved beliefs with a number of your own yet. Resolve a belief (it held, it failed) to start; ${c.min_for_bins} make a reliability diagram.</div>`;
  else if (c.small_n) h += `<div class="smalln">From ${c.n} resolved belief${c.n > 1 ? "s" : ""}: too few to read much into.</div>`;
  if (c.unscored) h += `<div class="note">${c.unscored} resolved without a number of your own: not scored.</div>`;
  h += `<div class="tiles">
      <div class="tile"><b>${c.n}</b><span>resolved and scored</span></div>
      <div class="tile"><b>${num(c.brier_first)}</b><span>Brier, first stated</span></div>
      <div class="tile"><b>${num(c.brier_final)}</b><span>Brier, after updating</span></div>
      <div class="tile"><b>${esc(helpedText)}</b><span>updating helped (mean drop in Brier)</span></div></div>
    <div class="note">${esc(c.explain || "")}</div>
    <div class="note brierwhy"><b>Brier</b> is a score for how far your confidence was from what happened: 0 is perfect, 1 is as wrong as it gets, and always saying 50% scores 0.25. Lower is better.</div>`;
  if (c.bins) {
    h += `<div class="grid2"><div><div class="legend" aria-hidden="true"><span><i class="first"></i>first stated</span><span><i class="final"></i>when it resolved</span><span><i class="diag"></i>perfectly calibrated</span></div>
      ${reliabilitySvg(c.bins)}<div id="calib-tip" role="status" aria-live="polite"></div></div>
      <table class="dt"><caption>The diagram in numbers</caption><thead><tr><th scope="col">how sure</th><th scope="col">first stated: beliefs</th><th scope="col">held</th><th scope="col">when it resolved: beliefs</th><th scope="col">held</th></tr></thead><tbody>
      ${c.bins.map(cell => `<tr><th scope="row">${range(cell)}</th><td class="n">${cell.first.n}</td><td class="n">${cell.first.n ? pct(cell.first.held) : "—"}</td><td class="n">${cell.final.n}</td><td class="n">${cell.final.n ? pct(cell.final.held) : "—"}</td></tr>`).join("")}
      </tbody></table></div>`;
  } else h += `<div class="note" style="color:var(--ink2);margin-top:12px">${esc(c.note)} for a reliability diagram.</div>`;
  if (c.rows.length) h += `<details><summary>the ${c.rows.length} resolved belief${c.rows.length > 1 ? "s" : ""}</summary><table class="dt"><caption>Each resolved belief</caption><thead><tr><th scope="col">belief</th><th scope="col">first</th><th scope="col">when it resolved</th><th scope="col">outcome</th><th scope="col">Brier first</th><th scope="col">Brier then</th></tr></thead><tbody>
      ${c.rows.map(r => `<tr><td>${esc(trunc(clean(r.label), 60))}</td><td class="n">${pct(r.first)}</td><td class="n">${pct(r.final)}</td><td>${esc(r.outcome)}</td><td class="n">${num(r.brier_first)}</td><td class="n">${num(r.brier_final)}</td></tr>`).join("")}</tbody></table></details>`;
  h += `<h3>Your self-marked checks</h3>`;
  if (!sc.n) h += `<div class="note">None yet: in a test MAYANK marks (select a skill, T), say how sure you are before you check your answer.</div>`;
  else {
    h += `<div class="tiles"><div class="tile"><b>${sc.n}</b><span>answers with a confidence</span></div><div class="tile"><b>${pct(sc.accuracy)}</b><span>right</span></div>
      <div class="tile"><b>${pct(sc.mean_confidence)}</b><span>how sure, on average</span></div><div class="tile"><b>${num(sc.brier)}</b><span>Brier</span></div></div>
      <div class="note">${esc(sc.reading || "")}${sc.small_n ? ` · from ${sc.n} answer${sc.n > 1 ? "s" : ""}: too few to read much into` : ""}</div>
      <table class="dt"><caption>By skill</caption><thead><tr><th scope="col">skill</th><th scope="col">answers</th><th scope="col">right</th><th scope="col">how sure</th><th scope="col">Brier</th><th scope="col">reading</th></tr></thead><tbody>
      ${sc.skills.map(k => `<tr><td>${esc(clean(k.skill))}</td><td class="n">${k.n}</td><td class="n">${pct(k.accuracy)}</td><td class="n">${pct(k.mean_confidence)}</td><td class="n">${num(k.brier)}</td><td>${esc(k.reading || "")}${k.n < 5 ? " (few)" : ""}</td></tr>`).join("")}</tbody></table>
      <table class="dt"><caption>By how sure you said you were</caption><thead><tr><th scope="col">you said</th><th scope="col">answers</th><th scope="col">right</th></tr></thead><tbody>
      ${sc.levels.map(lv => `<tr><th scope="row">${pct(lv.confidence)}</th><td class="n">${lv.n}</td><td class="n">${lv.n ? pct(lv.accuracy) : "—"}</td></tr>`).join("")}</tbody></table>`;
  }
  const am = c.amplify || { n: 0, asked: 0 };
  h += `<h3>Your answers before MAYANK's</h3>`;
  if (!am.asked) h += `<div class="note">None yet: with “let me think first” on (under more), answer a typed question yourself and say how sure you are; once you have read MAYANK's answer, mark whether yours held.</div>`;
  else {
    h += `<div class="tiles"><div class="tile"><b>${am.n}</b><span>marked${am.unmarked ? ` (${am.unmarked} not yet)` : ""}</span></div><div class="tile"><b>${am.n ? pct(am.accuracy) : "—"}</b><span>held</span></div>
      <div class="tile"><b>${am.n ? pct(am.mean_confidence) : "—"}</b><span>how sure, on average</span></div><div class="tile"><b>${am.n ? num(am.brier) : "—"}</b><span>Brier</span></div></div>
      <div class="note">${esc(am.reading || "")}${am.n && am.small_n ? ` · from ${am.n} answer${am.n > 1 ? "s" : ""}: too few to read much into` : ""}</div>`;
    if (am.n) h += `<table class="dt"><caption>By how sure you said you were</caption><thead><tr><th scope="col">you said</th><th scope="col">answers</th><th scope="col">held</th></tr></thead><tbody>
      ${am.levels.map(lv => `<tr><th scope="row">${pct(lv.confidence)}</th><td class="n">${lv.n}</td><td class="n">${lv.n ? pct(lv.accuracy) : "—"}</td></tr>`).join("")}</tbody></table>`;
  }
  h += `<h3>The challenger, beside you</h3><div class="note" style="color:var(--ink2)">${ch.challenger_brier != null
    ? `Brier <b>${num(ch.challenger_brier)}</b> from ${ch.challenger_brier_n} decided challenges: the model's own estimate that each claim holds, scored against the same outcomes.`
    : `Not scored yet: ${ch.challenger_brier_n || 0} decided challenge${(ch.challenger_brier_n || 0) === 1 ? "" : "s"} with an estimate, and it needs 10.`} ${esc(ch.note || "")}</div>`;
  el.innerHTML = h;
  $("#calib-close").onclick = closeCalibration;
  const tip = $("#calib-tip");
  el.querySelectorAll("svg.rel .pt").forEach(g => {
    const show = () => { if (tip) tip.textContent = g.dataset.tip; };
    g.addEventListener("pointerenter", show); g.addEventListener("focus", show);
  });
  $("#calib-close").focus();
}

// ------------------------------------------------------------------ depth: human, cognitive, architect
// One intelligence, shown at the depth a person wants. Human (the default): plain words throughout, readable type, the
// instruments out of the way. Cognitive: also how the knowledge hangs together (relations, contradictions). Architect:
// the system itself, as before: the raw audit events, record ids, agents, the frame rate. Kept in this browser.
const DEPTHS = ["human", "cognitive", "architect"];
const depth = () => { const v = localGet("mayank.depth", "human"); return DEPTHS.includes(v) ? v : "human"; };
function applyDepth(refresh = true) {                // refresh: redraw what is already on screen (not while starting up)
  for (const d of DEPTHS) document.body.classList.toggle(`depth-${d}`, depth() === d);
  const b = $("#depthrow"); if (b) b.querySelectorAll("button").forEach(x => x.classList.toggle("on", x.dataset.d === depth()));
  const ab = $("#agentsbtn");
  if (ab) { const arch = depth() === "architect"; ab.textContent = arch ? "agents" : "what it did";
            ab.title = arch ? "the twenty agents, from what they did (A)" : "what MAYANK did on a run, step by step (A)"; }
  if (KER.open && KER.data) { KER.sig = ""; renderKernel(); }
  if (refresh && S.model) { countsLine(); ticker(); updateState(); }
}
// what each audit event means, in plain words (every event ALTER writes; anything newer reads as "kind: what")
const EVENT_PLAIN = {
  "task.propose": "proposed a task", "task.approve": "a task was approved", "task.deny": "a task was refused",
  "task.finish": "finished a task", "task.cancel": "a task was cancelled", "task.undo": "undid a task",
  "task.expired": "a task's approval ran out", "task.duplicate": "left out a repeated task", "task.not_started": "a task did not start",
  "task.tests_interrupted": "a test run was interrupted", "task.reconciled": "a change cut short by a crash was checked against the file", "task.blocked_at_execution": "a task was stopped before it ran",
  "task.identifiers": "a file a model wrote holds your personal identifiers", "task.identity_unchecked": "could not check a written file for your personal identifiers",
  "run.start": "started a run", "run.done": "finished a run", "run.unaudited": "could not write a run to the audit chain", "run.update": "a run moved on",
  "model.call": "asked a model", "model.start": "began asking a model", "model.error": "a model call failed",
  "memory.used": "drew on your memory",
  "memory.write": "remembered something", "memory.correct": "corrected a memory", "memory.delete": "deleted a memory",
  "memory.retract": "withdrew a memory", "memory.pin": "pinned a memory", "memory.restore": "restored a memory",
  "memory.reembed": "read a memory's meaning again", "memory.reaffirm": "reaffirmed a memory", "memory.confirm": "confirmed a memory",
  "growth.probe": "checked a skill", "growth.forget": "forgot a skill's history", "growth.check_written": "wrote a practice question for a skill",
  "goal.create": "set a goal", "goal.finish": "finished a goal", "goal.park": "set a goal aside", "goal.correct": "corrected a goal",
  "goal.forget": "forgot a goal",
  "plan.execute": "carried out a plan", "plan.compile": "made a plan", "plan.approve": "a plan was approved",
  "plan.cancel": "a plan was cancelled", "plan.close_stale_session": "closed an idle session",
  "plan.ir": "recorded what a plan is for", "plan.trace": "linked what a plan did to what it was for",
  "plan.unsealed": "ran an older plan whose actions are not checked against a scope", "plan.ir_refused": "refused a plan that was changed after it was sealed", "plan.scope": "found a plan's actions outside what it allowed",
  "project.create": "started a project", "project.update": "updated a project", "project.delete": "deleted a project",
  "project.note": "wrote a project note", "project.note_resolved": "settled a project note", "project.note_release": "let go of a project note",
  "claim.add": "recorded a claim", "claim.resolve": "settled a claim", "claim.release": "let go of a claim",
  "challenge.new": "challenged a belief", "challenge.resolve": "settled a challenge", "challenge.forget": "forgot a challenge",
  "belief.evidence": "weighed new evidence", "belief.confidence": "said how sure you are", "belief.otherwise": "said what else supports a belief", "belief.accept": "accepted evidence",
  "belief.reject": "rejected evidence", "belief.resolve": "settled a belief", "belief.resolve_by": "set a date to settle a belief",
  "belief.rests_on": "said what a belief rests on", "belief.rests_on_removed": "took away what a belief rested on",
  "belief.delete": "deleted a belief", "belief.proposal_deferred": "put a proposal off", "belief.goal_unsettled": "a goal's belief is unsettled",
  "debate.new": "started a debate", "debate.turn": "argued one side", "debate.judge": "judged a debate",
  "consent.grant": "consent was given", "consent.revoke": "consent was withdrawn",
  "autonomy.grant": "autonomy was granted", "autonomy.halt": "autonomy was stopped", "autonomy.resume": "autonomy resumed",
  "autonomy.mode": "autonomy changed mode", "workspace.authorize": "a workspace was authorized",
  "exchange.send": "sent to another workspace", "exchange.receive": "received from another workspace", "exchange.failed": "an exchange failed",
};
const plainEvent = e => EVENT_PLAIN[e] || e.replace(".", ": ").replace(/_/g, " ");
const plainLabel = s => String(s).replace(/\b([a-z]+)_([a-z]+)\b/g, "$1 $2");     // write_file notes/… → write file notes/…
// A public demonstration has no live activity: its rows are a recording played again, so they carry the time into the
// recording ("replay 0:12"), never a clock time, and the stand-in file names are not shown as if they were work.
const sampleTime = s => `replay ${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
const sampleLabel = s => plainLabel(s).replace(/notes\/live-\d+\.md/, "a sample note");
function tickerRow(ev, opts = {}) {
  if (opts.sample) return `${sampleTime(ev.sampleAt || 0)} · ${plainEvent(ev.event)}${ev.label ? `: ${trunc(sampleLabel(ev.label), 40)}` : ""}`;
  const label = ev.label || "", d = new Date(ev.ts);
  if (depth() === "architect") {
    const time = opts.replay && TL.on ? d.toLocaleDateString(undefined, { day: "numeric", month: "short" }) : d.toLocaleTimeString(undefined, { hour12: false });
    return `${time}  ${ev.event}${label ? "  " + trunc(label, 38) : ""}${ev.payload.status ? "  · " + ev.payload.status : ""}`;
  }
  const time = opts.replay && TL.on ? d.toLocaleDateString(undefined, { day: "numeric", month: "short" }) : d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit", hour12: false });
  return `${time} · ${plainEvent(ev.event)}${label ? `: ${trunc(plainLabel(label), 40)}` : ""}`;
}
function ticker() {                                   // the latest events, again, at this depth
  const tick = $("#ticker"); tick.innerHTML = "";
  for (const ev of S.lastEvents.slice(-9).reverse()) { const row = document.createElement("div"); row.textContent = tickerRow(ev, ev._opts || {}); tick.append(row); }
}

// ------------------------------------------------------------------ live: the audit chain
const STRUCTURAL = /^(task|goal|memory|claim|challenge|growth|run|project|note|model|plan|workspace|consent|autonomy|exchange|belief|debate)\./;
function onEvent(ev, opts = {}) {
  const m = S.model;
  let label = "";
  for (const ref of ev.refs) {
    const i = m.byId.get(ref);
    // the record an event is about lights fully; its project is context and only glows
    if (i != null) { const ctx = m.entities[i].kind === "project"; S.act[i] = Math.max(S.act[i], ctx ? 0.25 : 1); if (!ctx) label = label || m.entities[i].label; }
    else S.pendingActivate.add(ref);
  }
  if (ev.event === "growth.probe") { m.entities.forEach((e, i) => { if (e.kind === "skill") S.act[i] = Math.max(S.act[i], 0.25); }); }
  const tick = $("#ticker"), row = document.createElement("div");
  ev.label = label; ev._opts = { replay: !!opts.replay, sample: !!opts.sample };
  row.textContent = tickerRow(ev, opts);
  row.className = "fresh"; tick.prepend(row); setTimeout(() => row.classList.remove("fresh"), 2500);
  while (tick.children.length > 9) tick.lastChild.remove();
  S.lastEvents.push(ev); if (S.lastEvents.length > 50) S.lastEvents.shift();
  if (!opts.replay && !opts.sample) {   // a live audit event (not a recorded one a snapshot replays: that moves nothing): the body is executing, and a pulse runs out the nerves
    S.execLevel = Math.min(1, S.execLevel + 0.4); S.execAt = performance.now(); R.pulseWave(1, 0.8);
  }
  if (STRUCTURAL.test(ev.event) && !STATIC && !opts.replay) { scheduleRefresh(); if (/^memory\./.test(ev.event)) setTimeout(watchesCheck, 2000); }
}
function setLive(on, text) {
  S.live = on; $("#livedot").classList.toggle("on", on);
  $("#livetext").textContent = text || (on ? `connected to the audit chain · #${S.cursor}` : "reconnecting");
}
async function replayLoop() {
  // the audit events recorded when this snapshot was made, replayed on a loop with their own timing
  const rec = await (await fetch(STATIC.replay)).json().catch(() => ({ events: [] }));
  setLive(true, rec.events.length ? (SMALL ? "replay of recorded demo activity" : "replay of recorded demonstration activity, played in a loop") : "snapshot");
  $("#livedot").classList.remove("on"); $("#livedot").classList.add("replay");   // not the green of a live feed
  $("#livetext").title = "Nothing here is happening now: these few events were recorded once, on made-up data, and play again and again.";
  if (!rec.events.length) return;
  storyAuditEvent = rec.events[0];
  for (;;) {
    let at = 0;
    for (const ev of rec.events) {
      const wait = Math.max(900, Math.min(4500, ev.dt * 1000));
      await new Promise(res => setTimeout(res, wait));
      at += wait / 1000;
      onEvent({ ...ev, ts: new Date().toISOString(), sampleAt: at }, { sample: true });
    }
    await new Promise(res => setTimeout(res, 5000));
  }
}
async function liveLoop() {
  for (;;) {
    try {
      const r = await api(`/v1/mayank/events?after=${S.cursor}&run_after=${S.runCursor || 0}&wait=20`);
      S.cursor = r.cursor; if (r.run_cursor != null) S.runCursor = r.run_cursor; setLive(true);
      r.events.forEach(onEvent);
    } catch (err) {
      setLive(false, err.message === "unauthorized" ? "token needed" : "reconnecting");
      await new Promise(res => setTimeout(res, 3000));
    }
  }
}
function scheduleRefresh(ms = 1200) { clearTimeout(S.refreshTimer); S.refreshTimer = setTimeout(refresh, ms); }
async function refresh() {
  if (PROP.run) { scheduleRefresh(500); return; }   // let a propagation land where it was going first
  const field = await api("/v1/mayank/field").catch(err => { toast(`Could not refresh: ${err.message}`); return null; });
  if (!field) return;
  const old = S.model, prev = new Map(), selId = S.selected >= 0 ? old.entities[S.selected].id : null;
  const pulledIds = new Map([...S.pulled].map(([i, p]) => [old.entities[i].id, p]));
  const litIds = [...S.search].map(([i, v]) => [old.entities[i]?.id, v]).filter(([id]) => id);   // what is lit stays lit
  const spot = S.spot, spotIds = spot ? [...spot].map(i => old.entities[i]?.id).filter(Boolean) : null;
  old.entities.forEach((e, i) => prev.set(e.id, R.entityPos(i)));
  const sameShape = field.entities.length === old.entities.length && field.entities.every((e, i) => e.id === old.entities[i].id)
    && field.links.length === old.links.length;
  S.field = field; S.model = buildModel(field);
  S.pulled = new Map([...pulledIds].filter(([id]) => S.model.byId.has(id)).map(([id, p]) => [S.model.byId.get(id), p]));
  const keepAct = S.act;
  if (sameShape) {
    S.formCache.clear(); recolor(); S.act = keepAct; counts();
  } else {
    initParticles(prev);
    const fresh = S.model.entities.filter(e => !prev.has(e.id));
    if (fresh.length) {   // new records: they enter from the atmosphere and settle where they belong
      S.learnUntil = performance.now() + 5000; S.learnCount = fresh.length;
      fresh.forEach(e => { S.act[S.model.byId.get(e.id)] = 0.8; });
    }
  }
  dueHud();
  for (const ref of S.pendingActivate) { const i = S.model.byId.get(ref); if (i != null) S.act[i] = 1; }
  S.pendingActivate.clear();
  S.selected = selId && S.model.byId.has(selId) ? S.model.byId.get(selId) : -1;
  S.search = new Map(litIds.filter(([id]) => S.model.byId.has(id)).map(([id, v]) => [S.model.byId.get(id), v]));
  if (spotIds) { S.spot = new Set(spotIds.map(id => S.model.byId.get(id)).filter(i => i != null)); if (GATHER.spot === spot) GATHER.spot = S.spot; }
  if (TL.on) { TL.tnum = S.model.entities.map(e => e.t ? Date.parse(e.t) : null); TL.tend = S.model.entities.map(e => e.t_end ? Date.parse(e.t_end) : null); }
  $("#formnote").textContent = FORM_NOTE[S.form]();
  buildLines(); updateState(); if (S.selected >= 0) inspector();
}

// ------------------------------------------------------------------ frame loop
// The body reads only real signals: each is a variable this page sets from something that actually
// happened (a request in flight, an utterance playing, the recognizer listening, an audit event, new
// records on refresh, a debate running, the selected belief's own probability).
function cognitiveSignals(now) {
  let unc = null;
  if (S.selected >= 0) { const p = peakP(S.model.entities[S.selected]); if (p != null) unc = p; }
  return {
    listening: !!listening || !!S.talkRec, speaking: !!S.speaking, reasoning: S.inflight > 0, executing: S.execLevel,
    debating: S.debating > 0, learning: now < S.learnUntil, selected: S.selected >= 0, uncertainty: unc,
    // the microphone's real level, 0..1, only while it is open and something is listening; null otherwise (never animated without it)
    level: S.micLevel != null && (!!listening || !!S.talkRec) ? S.micLevel : null,
  };
}
const attnNow = [0, 0, 0];
const LEAN = -0.09;   // head pitch (radians) at full voice level
function embodyTick(now, dt) {
  S.execLevel = S.execAt && now - S.execAt < 3500 ? S.execLevel * Math.exp(-dt / 2.2) : 0;
  S.micLevel = micReadLevel(dt);
  const sig = cognitiveSignals(now);
  R.cog = S.cog = cognitiveState(sig);
  // attentive state scaled by the voice: while listening with a live level, attention follows it
  const heard = S.cog.mode === "listening" && sig.level != null;
  if (heard) S.cog.attention = 0.3 + 0.7 * sig.level;
  if (sig.level != null || S.lvlShown) { S.lvlShown = sig.level != null ? sig.level : 0; $("#cmd").style.setProperty("--lvl", S.lvlShown.toFixed(2)); }
  // MAYANK's own voice, for the dock while it speaks: the natural voice's measured loudness, or the browser voice's word beats
  S.wordBeat = (S.wordBeat || 0) * Math.exp(-dt / 0.14);
  const out = S.speaking ? (NV.src ? NV.level : S.wordBeat) : 0;
  if (Math.abs(out - (S.outShown || 0)) > 0.02 || (!out && S.outShown)) { S.outShown = out; $("#cmd").style.setProperty("--out", out.toFixed(2)); }
  if (VOICE_OK && voiceState(now) !== VS.state) dock();   // a reply began or ended, a spoken question came back, "stopped" ran out
  R.unc = sig.uncertainty != null && S.selected >= 0 ? [S.selected, S.cog.uncertainty] : [-1, 0];
  // attention: with a record selected, the head and upper torso turn subtly toward it
  let ty = 0, tp = 0, tt = 0;
  if (S.selected >= 0 && S.form === "human" && !REDUCED.matches) {
    const p = R.entityPos(S.selected), k = S.cog.attention;
    ty = Math.max(-0.3, Math.min(0.3, (p[0] - 0.006) * 1.3)) * k; tp = Math.max(-0.16, Math.min(0.1, (p[1] - 0.82) * 0.12)) * k; tt = ty * 0.3;
  }
  if (heard && S.form === "human" && !REDUCED.matches) tp += LEAN * sig.level;   // the head and shoulders lean in toward the voice
  const k = 1 - Math.exp(-dt / (heard ? 0.3 : 0.7));
  attnNow[0] += (ty - attnNow[0]) * k; attnNow[1] += (tp - attnNow[1]) * k; attnNow[2] += (tt - attnNow[2]) * k;
  R.attn = attnNow;
}
let last = performance.now(), frames = 0, fpsT = last;
function frame(now) {
  const dt = Math.min(0.05, (now - last) / 1000); last = now;
  if (S.model) {
    embodyTick(now, dt);
    let any = false;
    for (let i = 0; i < S.act.length; i++) if (S.act[i] > 0.002) { S.act[i] *= Math.exp(-dt / 2.4); any = true; }
    if (S.spotK !== S.spotTo) {            // the spotlight fades in and out over about 0.8 s
      S.spotK = REDUCED.matches ? S.spotTo : S.spotTo > S.spotK ? Math.min(S.spotTo, S.spotK + dt / 0.8) : Math.max(S.spotTo, S.spotK - dt / 0.8);
      if (!S.spotK && !S.spotTo) S.spot = null;
      any = true;
    }
    const subTo = GATHER.on ? GATHER_SUB : 1;   // a gathering: the structure recedes with the rest, over about 0.9 s
    if (R.subLight !== subTo) R.subLight = REDUCED.matches ? subTo : subTo < R.subLight ? Math.max(subTo, R.subLight - dt / 0.9) : Math.min(subTo, R.subLight + dt / 0.9);
    if (any || R.morphing) updateState();
    tickTimelapse(dt);
    if (!CAM.hands.on) updateHands(now, dt);
    if (CAM.hands.on || now / 1000 - (CAM.hands.lastT || -1e9) < 2) R.camera.idleSince = now;   // hands being tracked: no
                                                // idle turn; nothing moves unless a hand moves it
    tickPropagation(now);
    drawGhosts(now);
    if (CAM.goal) easeCamera(dt);
    easeHead(dt);
    R.draw(now / 1000, dt);
    if (R.immersive) { labelsEl.innerHTML = ""; LAB.html = ""; } else renderLabels();
  }
  frames++;
  if (now - fpsT > 1000) {
    S.fps = frames * 1000 / (now - fpsT); frames = 0; fpsT = now;
    const total = (S.model ? S.model.entities.length : 0) + N_SUB;
    $("#perfline").textContent = `${S.fps.toFixed(0)} fps · ${R.drawMs.toFixed(1)} ms cpu/frame · ${total.toLocaleString()} points · webgl2`;
  }
  requestAnimationFrame(frame);
}

// ------------------------------------------------------------------ start
function showGate(message = "") {
  $("#gate").classList.add("show");
  $("#gateerr").textContent = message;
  setLive(false, "token needed");
  $("#enter").onclick = () => { token = $("#token").value.trim(); try { sessionStorage.setItem("pcim_token", token); } catch (_) {} $("#gate").classList.remove("show"); start(); };
  $("#token").onkeydown = e => { if (e.key === "Enter") $("#enter").click(); };
}
let started = false;
// the body's points are the same for everyone: fetched (gzipped, a few ms) while the field is being fetched,
// and computed here only if the file is missing
const bodyReady = loadBody(N_SUB, 11).then(b => { if (!S.body) S.body = b; }, () => {});
async function start() {
  if (handoffCode && !STATIC) {               // a one-time code from `alter mayank`: traded for the token, once
    const code = handoffCode; handoffCode = "";
    try {
      const r = await fetch("/v1/mayank/handoff", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ code }) });
      if (r.ok) { const got = await r.json(); token = got.token || ""; try { sessionStorage.setItem("pcim_token", token); sessionStorage.setItem("pcim_approver", got.approver || ""); } catch (_) {} }
    } catch (_) {}
  }
  if (!token && !STATIC) { showGate(); return; }
  if (started) return;
  let field;
  try { field = await api("/v1/mayank/field"); }
  catch (err) {
    if (err.message === "unauthorized") return;
    const unreachable = err instanceof TypeError;  // fetch itself failed: no server answered
    fatal(unreachable ? `Can't reach ALTER at ${location.origin}. Is \`pcim serve\` still running there?` : `Could not read the field: ${err.message}`);
    return;
  }
  started = true;
  await bodyReady;
  S.field = field; S.model = buildModel(field); S.cursor = field.cursor; S.runCursor = field.run_cursor || 0;
  buildChrome(); buildFloor();
  initParticles(null);
  if (!STATIC) { const last = localGet("mayank.form", "human"); if (FORMS.includes(last)) S.form = last; }   // where they left off
  setForm(S.form, { frame: false });
  const f = frameFor(S.form); R.camera.theta = 0.9; R.camera.radius = 5.2; R.camera.phi = 1.3; R.camera.frame(f[0], f[1], f[2], f[3], 3800);
  if (STATIC) { replayLoop(); staticChrome(); } else { setLive(false, "connecting to the audit chain"); liveLoop(); startSession({ api, S, R, $ }); watchesChip().then(watchesCheck); $("#watchbtn").onclick = showWatches; }
  sectionsStart();
  fpsT = performance.now(); frames = 0;   // the first second is setup, not drawing
  window.__mayank.ready = true;
  homeWire();
  const toAgents = params.get("view") === "agents" && !STATIC;   // `mayank cockpit`: straight onto the runs the terminal makes
  if (!["#demo", "#try", "#test"].includes(location.hash) && !toAgents) homeOpen(true);   // a link straight into the story, the turn or a test skips it
  if (toAgents) setTimeout(toggleKernel, 300);
  if (HOME.pending) { const p = HOME.pending; HOME.pending = null; if (HOME.open) homeRun(p.intent, p.text); }   // pressed before the field was ready
  if (location.hash === "#test" && STATIC && STATIC.invalidate) testHypothesis(RECORDED_EXAMPLE, { typed: false });   // the recorded test
  natCheck();
  if (!field.entities.length) toast("This store has no records yet. Seed demonstration data with scripts/mayank_demo.py, or start working with ALTER.", 9000);
}

// ---------------------------------------------------------------- the public demonstration (static builds only)
// A short talk in five parts, told over the forms: a mind as a web of beliefs; how one person's beliefs are
// weighed (Bayes' rule); one fact, carried through everything that rests on it; what compounds; whose it is.
// Each step: the form, the caption (narrated), the mathematics it is drawn with (the code's own constants and the
// data's own numbers, shown, not said), and what it does once the form has landed (`act`) or at a point in the
// narration (`then`, at the fraction `at`). `keep`: the step goes on from what the one before it showed.
// The what-if is computed in the browser by ALTER's own rule (whatIf in mayank-forms.js, beliefs.py's arithmetic),
// shown through the same path as a real change, labelled as a what-if, and put back: nothing is sent or saved.
// Only a static build shows any of it: scripts/mayank_static.py passes the links, and the local app has none.
const N_REC = () => S.model.entities.length.toLocaleString(), N_REL = () => S.model.links.length.toLocaleString();
const STORY = [
  { form: "human", text: "Sam is deciding where to spend two million dollars. One study takes confidence in street trees from 69 percent to 18 percent. Which parts of the plan need another look?",
    math: "Made-up city planning case", chapter: "Sam’s decision" },
  { form: "hypotheses", text: "Sam thinks trees cool the street. Wealthier neighbourhoods also have more trees. Fifteen beliefs in the plan depend on telling those effects apart.",
    math: () => chainPlain(false), chapter: "The assumption", act: "web" },
  { form: "hypotheses", text: "In this example, the cooling disappears when streets with similar incomes are compared. Watch confidence change along each connection.",
    math: () => storyEvidence(), chapter: "The new evidence", act: "whatif" },
  { form: "hypotheses", text: "Thirteen beliefs cross below fifty percent. Before shifting money from cool roofs to trees, Sam can inspect the assumption behind that decision.",
    math: () => chainPlain(true), chapter: "What to check first", act: "whatif", then: "first", at: 0.65, keep: true },
  { form: "you", text: "The installed app keeps Sam’s records on Sam’s computer. With permission, selected context can go to the model provider. Sam can inspect the audit log.",
    math: () => storyAudit(), chapter: "What leaves the computer" },
  { form: "hypotheses", text: "Try the same assumption with weaker evidence. Choose a belief, pick a strength, and compare the result. This made-up case runs in your browser.",
    math: '<button type="button" data-s="try" class="primary">Try your own evidence</button>', chapter: "Your turn" },
];
const STORY_END = "ALTER is an early alpha. Whether it improves real decisions is still being tested.";
const STORY_END_QUOTE = "";
function storyEvidence() {
  const plan = story.plan;
  if (!plan) return "";
  const factor = plan.r.belief.arithmetic.steps.at(-1).factor;
  return chainPlain(true) + `<details><summary>Show the rule</summary>The example assigns strong contrary evidence a factor of ${factor}. Multiply the prior odds by this factor, then convert back to a probability. Beliefs that depend on it inherit the change.</details>`;
}
function storyAudit() {
  const ev = storyAuditEvent;
  return ev ? `Recorded demo event #${esc(String(ev.seq))} <code>${esc(String(ev.event || "activity"))}</code>` : "Local audit log";
}
let storyAuditEvent = null;
let story = null, storyAudio = null;
const storyMs = text => Math.max(7000, Math.min(16000, 3200 + 46 * text.length));   // about the time it takes to read
const outward = href => /^https?:/.test(href) ? ' target="_blank" rel="noopener"' : "";
const chapterOf = i => { for (let k = i; k >= 0; k--) if (STORY[k].chapter) return STORY[k].chapter; return ""; };

// The chain the talk turns on, found in the data, not named in the code: the open belief the most others rest on,
// what rests on it, and the what-if (one strong contradiction), computed once from the values as they are. The
// spine is the longest path up from it (the one the talk climbs); the spotlight is the chain and what is drawn with
// each of its peaks; moved and flipped count what the one fact changes, and what it takes below even odds.
const STORY_STEP = 1000, STORY_MOVE = 900;   // the talk's cascade: slower than a real change, so it can be followed
const beliefMap = () => { const b = new Map(); for (const e of S.model.entities) if (e.meta.belief) b.set(e.id, e.meta.belief); return b; };
// one piece of evidence on one belief (by default the talk's: the open belief the most others rest on, one strong
// contradiction), computed from the values as they are now
function cascadePlan(root = null, direction = "contradicts", strength = "strong") {
  const m = S.model, beliefs = beliefMap();
  if (!root) root = loadBearing(beliefs);
  if (!root) return null;
  const r = whatIf(beliefs, root, direction, strength); if (!r) return null;
  const ids = [root, ...r.propagated.map(s => s.id)], idx = ids.map(id => m.byId.get(id)).filter(i => i != null);
  const changes = [{ id: root, depth: 0, before: r.whatif.before, after: r.belief.effective }, ...r.propagated];
  const step = new Map(r.propagated.map(s => [s.id, s])), depthOf = id => step.get(id)?.depth ?? 0;
  const spine = [];
  let cur = r.propagated.reduce((a, s) => (!a || s.depth > a.depth ? s : a), null)?.id;
  while (cur && cur !== root) { spine.unshift(cur); cur = step.get(cur).via.reduce((a, v) => (a == null || depthOf(v) > depthOf(a) ? v : a), null); }
  spine.unshift(root);
  const spot = new Set(idx);
  for (const i of idx) for (const l of m.inn[i]) if (["supports", "tests"].includes(l.rel) && !isPeak(m.entities[l.ai])) spot.add(l.ai);
  const layers = new Map(), waves = [];   // per depth: what those beliefs were and are, on average (the tone's pitch); and which they are
  for (const c of changes) {
    const L = layers.get(c.depth) || { before: 0, after: 0, n: 0 }; L.before += c.before ?? 0; L.after += c.after ?? 0; L.n++; layers.set(c.depth, L);
    const i = m.byId.get(c.id); if (i != null) (waves[c.depth] = waves[c.depth] || []).push(i);
  }
  const up = direction === "supports", crosses = c => c.before != null && c.after != null && (up ? c.before < 0.5 && c.after >= 0.5 : c.before >= 0.5 && c.after < 0.5);
  return { root, r, direction, strength, up, crosses, ids, idx, spine, spineIdx: spine.map(id => m.byId.get(id)).filter(i => i != null), spot, layers,
           waves: Array.from(waves, w => w || []),
           orig: new Map(ids.map(id => [id, beliefs.get(id)])), after: new Map(changes.map(c => [c.id, c.after])),
           moved: changes.filter(numChanged).length, flipped: changes.filter(crosses).length,
           depth: Math.max(0, ...r.propagated.map(s => s.depth)) };
}
const storyPlan = () => cascadePlan();
const viewsOf = P => new Map([P.r.belief, ...P.r.dependents].map(b => [b.id, b]));
// One fact, carried through: the server's own path for a change (applyBeliefResult), fed by the browser. As it lands
// it is counted, heard (one falling tone per depth) and leaves a ghost where each peak stood. The camera goes close to
// the belief the fact hits, then draws back one step of the way per depth until the whole chain is in view: the frame
// grows with the fall.
function runCascade(P, { step, move, notes, alive }) {
  const m = S.model, hyp = S.form === "hypotheses" ? formPositions("hypotheses").ent : null;
  const ghostY = new Map(hyp ? P.idx.filter(i => isPeak(m.entities[i])).map(i => [i, hyp[i * 3 + 1]]) : []);
  const count = { moved: 0, flipped: 0, up: P.up }, heard = new Set();
  const ride = !REDUCED.matches && S.form === "hypotheses";
  const near = ride && chainView(P.idx.slice(0, 1), 1.5), far = ride && chainView(P.idx);
  const along = u => { const r = near.r * Math.pow(far.r / near.r, u); return [r, near.target.map((v, k) => v + (far.target[k] - v) * u)]; };
  if (!ride && S.form === "hypotheses") frameChain(P.idx, 0);    // under reduced motion: the whole chain, framed at once
  storyCount(count);
  applyBeliefResult(P.r, { step, move, notes, onLand: (st, live) => {
    if (!alive()) return;
    if (numChanged(st)) {
      count.moved++;
      const y = ghostY.get(st.i); if (y != null && S.form === "hypotheses") S.ghosts.set(st.i, { y, t: performance.now() - (live ? 0 : 600) });
    }
    if (P.crosses(st)) count.flipped++;
    storyCount(count);
    if (live && !heard.has(st.depth)) {
      heard.add(st.depth);
      const L = P.layers.get(st.depth); if (L) cascadeTone(L.before / L.n, L.after / L.n);
      if (ride) { const [r, at] = along(P.depth ? st.depth / P.depth : 0); R.camera.frame(null, far.ph, r, at, st.depth ? step : 900); }
    }
  } });
  return (P.depth * step + move + 120) * (REDUCED.matches ? 0 : 1);    // when the last of it has landed
}
// beside the spine, each one's change (it stays while the talk, or the visitor, is on it)
function spineNotes(P) {
  for (const i of storySpine(P)) { const id = S.model.entities[i].id; S.beliefNotes.set(i, { text: `${pct(P.orig.get(id).effective)} → ${pct(P.after.get(id))}`, until: Infinity }); }
}
// the what-if taken back: every record that still holds it gets its own values again, and (on the hypotheses form)
// the peaks rise back along the same relations
function undoWhatIf(P, views, animate) {
  const m = S.model, back = [];
  for (const id of P.ids) {
    const i = m.byId.get(id); if (i == null || m.entities[i].meta.belief !== views.get(id)) continue;
    m.entities[i].meta.belief = P.orig.get(id);
    back.push(id);
  }
  for (const i of P.idx) { S.beliefNotes.delete(i); S.ghosts.delete(i); }
  storyCount(null);
  if (animate && S.form === "hypotheses") propagate(P.root, P.r.propagated.filter(s => back.includes(s.id)).map(s => ({ ...s, before: s.after, after: s.before })),
                                         { before: P.r.belief.effective, after: P.orig.get(P.root).effective }, { notes: new Set(storySpine(P)) });
  else { finishPropagation(); S.formCache.delete("hypotheses"); }
  if (S.selected >= 0) inspector();
}
// Where each peak a what-if moved stood before it: a ring at the old height and a dashed line to the peak, so the size
// of the change still reads once it is over (and in a still picture). Only on the hypotheses form, where height is probability.
function drawGhosts(now) {
  if (!S.ghosts.size || S.form !== "hypotheses" || (R.morphing && S.prevForm !== S.form)) { if (R.ghostPts && R.ghostPts.count) R.clearGhosts(); return; }
  const lines = [], lc = [], rings = [], rc = [], col = [0.9, 0.62, 0.42];
  for (const [i, g] of S.ghosts) {
    const k = REDUCED.matches ? 1 : Math.min(1, (now - g.t) / 600); if (k <= 0) continue;
    const p = R.entityPos(i), d = p[1] - g.y;
    if (Math.abs(d) < 0.015) continue;
    rings.push(p[0], g.y, p[2]); rc.push(...col, 0.8 * k);
    const n = Math.max(2, 2 * Math.round(Math.abs(d) / 0.05));      // dashes and gaps of about 0.025
    for (let s = 1; s < n; s += 2) {
      const a = g.y + d * s / n, b = g.y + d * Math.min(n, s + 1) / n;
      lines.push(p[0], a, p[2], p[0], b, p[2]); lc.push(...col, 0.6 * k, ...col, 0.6 * k);
    }
  }
  if (rings.length) R.setGhosts(new Float32Array(lines), new Float32Array(lc), new Float32Array(rings), new Float32Array(rc));
  else if (R.ghostPts && R.ghostPts.count) R.clearGhosts();
}
const shortName = id => {                 // the first words of its label, about twenty letters
  const i = S.model.byId.get(id); if (i == null) return id;
  const words = clean(S.model.entities[i].label).split(/\s+/); let s = "";
  for (const w of words) { if (s.length >= 20) return s.replace(/[,;:.]+$/, "") + "…"; s += (s ? " " : "") + w; }
  return s;
};
// the chain's arithmetic, from the data, up its spine: what each belief is made of, then (after) what the one fact

// The demo's overlays, in plain words, from the same live numbers the cascade uses.
function chainPlain(after) {
  const P = story && story.plan; if (!P) return "";
  const root = P.orig.get(P.root), n = P.ids.length - 1;
  const whole = x => `${Math.round(100 * x)}%`;           // as the voice says them
  if (!after) return `<b>${whole(root.effective)}</b> sure it is the trees<small>${n} of the plan's beliefs rest on this one: ${n + 1} in all, counting itself</small>`;
  return `<b>${whole(root.effective)} → ${whole(P.after.get(P.root))}</b><span class="l2">${P.flipped} of the ${P.ids.length} beliefs in this chain are now more likely wrong than right</span>`
    + `<small>the assumption itself and ${P.flipped - 1} of the ${n} that rest on it${P.ids.length > P.flipped ? `; the other ${P.ids.length - P.flipped} also moved down, but did not tip from likely to unlikely` : ""} · a what-if, worked out in your browser by ALTER's own rule · nothing is sent or saved</small>`;
}
// A concrete case of "checked": the test runs recorded in this demonstration's own activity, counted from the data.
function checkedPlain() {
  const runs = S.model.entities.filter(e => e.kind === "task" && e.meta.tool === "run_tests" && e.meta.exit_code != null);
  const passed = runs.filter(e => e.meta.exit_code === 0);
  if (!runs.length) return `nothing was run in this demonstration<small>with ALTER on your own computer, code is run against tests before it counts as done</small>`;
  const one = passed[0] || runs[0], same = runs.every(e => e.label === one.label);
  return `<b>${passed.length} of ${runs.length}</b> test runs passed<span class="l2">${same ? `each one: “${esc(trunc(clean(one.label), 40))}”` : `for example “${esc(trunc(clean(one.label), 40))}”`}</span>`
    + `<small>recorded in this made-up demonstration: a model's work is run against tests before it counts as done</small>`;
}
function evidencePlain() {
  return `new evidence: strong, and against it<small>streets with the same income compared: the cooling disappears</small>`;
}
function scorePlain() {
  const c = S.field.calibration;
  const better = c && c.n && c.brier_first > 0 && c.brier_final != null ? Math.round(100 * (1 - c.brier_final / c.brier_first)) : null;
  return better != null && better > 0
    ? `<b>${better}% less wrong</b> after weighing the evidence<small>first guesses against updated ones, over ${c.n} questions that resolved · made-up data</small>`
    : `check first what the most rests on<small>the question that, if wrong, would move the most</small>`;
}

function staticChrome() {
  document.body.classList.add("static");
  $("#ticker").setAttribute("aria-label", "Recorded events, replayed in a loop: nothing here is happening now");
  // the audio engine starts on the first press anywhere (once, and it takes a long frame), before that press sets anything
  // moving; after that a cascade's tones cost nothing. Only if they will be heard.
  // The first key pressed in the box already counts as a gesture, so it starts there: by the time of the click it is running.
  const wake = () => {
    if (wake.done) return; wake.done = true;
    for (const t of ["pointerdown", "keydown", "touchstart"]) removeEventListener(t, wake, true);
    if (STATIC.voice && soundOn() && !REDUCED.matches) setTimeout(toneCtx, 80);   // after the key has been drawn: making the engine takes a long frame
  };
  for (const t of ["pointerdown", "keydown", "touchstart"]) addEventListener(t, wake, { capture: true });
  if (STATIC.credit) {                    // who made it (given when the site is built)
    const c = document.createElement("div"); c.className = "credit"; c.textContent = `created by ${STATIC.credit}`;
    $("#brand h1").after(c); document.body.classList.add("credited");
  }
  const L = STATIC.links;
  if (!L) return;
  $("#brandlinks").innerHTML = `<button type="button" id="storybtn" title="a six-step guided demo">▶ demo</button>`
    + `<button type="button" id="brand-results">what was measured</button>`
    + [["check", "retraction check"], ["why", "why"], ["install", "install"], ["source", "source"]].filter(([k]) => L[k])
        .map(([k, label]) => `<a href="${esc(L[k])}"${outward(L[k])}>${label}</a>`).join("");
  $("#storybtn").onclick = () => startStory();
  $("#brand-results").onclick = openDisclosure;
  if (localGet("mayank.demoSeen", "") !== "yes" && !["#demo", "#try"].includes(location.hash)) $("#storybtn").classList.add("invite");   // once: the glow says where to start
  $("#story").onclick = e => {
    const b = e.target.closest("button[data-s]");
    if (!b || !story) return;
    ({ next: () => storyGo(story.i + 1), back: () => storyGo(story.i - 1), again: () => storyGo(0), close: stopStory, try: startTry,
       pace: () => {
         story.auto = !story.auto;
         if (story.auto) storyGo(story.i);
         else {
           clearTimeout(story.timer);
           stopStoryAudio();
           b.textContent = "Play";
         }
       },
       sound: () => {   // blocked: this click is the gesture that lets it play; otherwise a plain on/off
         if (story.blocked) { story.blocked = false; localSet("mayank.storySound", "on"); } else localSet("mayank.storySound", soundOn() ? "off" : "on");
         if (soundOn()) toneCtx();
         storyGo(story.i);
       } })[b.dataset.s]?.();
  };
  if (location.hash === "#demo") setTimeout(startStory, 2600);   // a link that opens straight into the demo
  if (location.hash === "#try") setTimeout(startTry, 2600);       // or straight into the visitor's turn
}
// The narration: each step said in ALTER's own voice (Kokoro-82M), recorded from the caption by
// scripts/mayank_site/narrate.py. The builder includes it only while every caption is the one it says.
// Off until the visitor turns it on: a page that starts talking is not what a person in a library expects.
const soundOn = () => localGet("mayank.storySound", "off") === "on";
function stopStoryAudio() { if (storyAudio) { storyAudio.onended = storyAudio.onerror = null; storyAudio.pause(); storyAudio = null; } }
function sayStory(src, ended, failed = () => {}) {
  stopStoryAudio();
  if (!src || !soundOn() || story.blocked) return false;
  const a = new Audio(src); storyAudio = a;
  a.onended = () => { if (storyAudio === a) ended(); };
  a.onerror = () => { if (storyAudio === a) { storyAudio = null; failed(); } };                 // no file: reading time
  a.play().catch(() => { if (storyAudio === a) { storyAudio = null; story.blocked = true; renderSound(); failed(); } });   // no click yet: captions only
  return true;
}
function soundButton() {
  if (!STATIC.voice) return "";
  const label = story.blocked ? "▶ sound" : soundOn() ? "sound: on" : "sound: off";
  return `<button type="button" data-s="sound" title="${soundOn() ? "turn the narration off" : "turn on the narration: ALTER's own voice, Kokoro-82M"}">${label}</button>`;
}
function renderSound() { const b = $('#story button[data-s="sound"]'); if (b) b.outerHTML = soundButton(); }
// a line of the talk, large, over the field (the caption says it too, so it is hidden from screen readers)
function storyQuote(text, stay = false) {
  const q = $("#storyquote");
  if (!text) { q.classList.remove("show", "stay"); return; }
  q.textContent = text; q.classList.remove("show", "stay"); void q.offsetWidth; q.classList.add("show"); q.classList.toggle("stay", stay);
}
function startStory() {
  if (!STATIC || !S.model || XR.tour) return;
  if (HOME.open) homeOpen(false);                          // the talk is told over the field, not under the home's card
  select(-1); clearSearch();
  localSet("mayank.demoSeen", "yes"); $("#storybtn").classList.remove("invite");
  if (TRY.on) tryRestore(false);
  story = { i: 0, timer: 0, blocked: false, auto: false };
  story.plan = storyPlan();
  if (STATIC.voice && soundOn() && navigator.userActivation?.isActive !== false) toneCtx();   // a click: the gesture that lets the cascade be heard
  document.body.classList.add("story");
  storyGo(0);
}
function storyGo(i) {
  if (!story) return;
  clearTimeout(story.timer); clearTimeout(story.actTimer); clearInterval(story.thenTimer);
  if (i >= STORY.length) return storyEnd();
  story.i = Math.max(0, i);
  const st = STORY[story.i];
  storyUndo(st);
  if (st.form !== S.form) setForm(st.form);
  const el = $("#story"), math = typeof st.math === "function" ? st.math() : st.math;
  el.innerHTML = `<div class="in"><div class="caps">${esc(chapterOf(story.i))} · ${story.i + 1} of ${STORY.length}</div><p>${esc(st.text)}</p>`
    + (math ? `<div class="math">${math}</div>` : "")     // the code's own markup; anything from the data is escaped
    + `<div class="ctl">${soundButton()}<button type="button" data-s="pace">${story.auto ? "Pause" : "Play"}</button><button type="button" data-s="back"${story.i ? "" : " disabled"}>back</button>`
    + `<button type="button" data-s="next">next</button><button type="button" data-s="close" aria-label="Close the demo">close</button></div></div>`;
  el.classList.add("show");
  storyQuote(st.quote);
  const at = story.i, next = () => { if (story && story.auto && story.i === at) storyGo(at + 1); };
  // narrated: the next step comes a beat after the voice ends (and never later than a safety margin); else reading time
  const beat = 900 + (st.pause || 0);
  const after = ms => () => { clearTimeout(story.timer); story.timer = setTimeout(next, ms); };
  const voiced = sayStory(STATIC.voice?.steps?.[at], after(beat), after(storyMs(st.text) + (st.pause || 0)));
  if (story.auto) story.timer = setTimeout(next, voiced ? storyMs(st.text) + 9000 + (st.pause || 0) : 15000);
  storyAct(st, at);
}
// What the form shows best: the busiest goal, the outcome most work serves, the most mastered skill.
function storyPick(what) {
  const m = S.model, deg = i => m.out[i].length + m.inn[i].length;
  const best = (ok, score) => { let b = -1, bs = -Infinity; m.entities.forEach((e, i) => { if (ok(e)) { const v = score(i, e); if (v > bs) { bs = v; b = i; } } }); return b; };
  if (what === "intention") { const f = (formPositions("intention").layout?.foci || []).reduce((a, b) => !a || b.n > a.n ? b : a, null); return f ? f.i : -1; }
  if (what === "execution") return best(e => ["goal", "run", "project", "plan"].includes(e.kind), deg);
  if (what === "mastery") return best(e => e.kind === "skill", (i, e) => (e.meta.p_mastery || 0) + 0.001 * deg(i));
  return -1;
}
function storyFly(i) {
  if (i < 0) return;
  if (SMALL) { S.act[i] = 1; flyTo(i, Math.min(R.camera.radius, 2.2)); }   // a phone: no panel over the caption
  else select(i, { fly: true });
  story.sel = true;
}
// What a step does. Each can run again without harm; storyUndo takes it all back.
const STORY_ACTS = {
  execution: () => storyFly(storyPick("execution")),
  intention: () => storyFly(storyPick("intention")),
  mastery: () => storyFly(storyPick("mastery")),
  timelapse: () => { if (!TL.on) { toggleTimelapse(); story.tl = true; document.body.classList.add("tl"); } },
  // a question, and the field comes to it: the home's own gathering, from the same search (a demonstration's, by
  // words, in this browser), the closest nearest the centre
  gather: () => { storyGather(); },
  // the chain, lit and nothing else: the assumption, what rests on it and the relations between them; the spine's
  // probabilities written beside it (the rest are named as room allows)
  web: () => {
    const P = story.plan; if (!P || !P.idx.length) return;
    S.trail = new Set(P.idx); buildLines();
    S.spot = P.spot; S.spotTo = 1; S.act[P.idx[0]] = 1;
    if (!story.whatIf) {
      storySpine(P).forEach((i, k) => S.beliefNotes.set(i, { text: k ? `yours ${pct(S.model.entities[i].meta.belief.effective)}`
        : `${pct(S.model.entities[i].meta.belief.effective)} · ${P.idx.length - 1} rest on it`, until: Infinity }));
    }
    R.camera.still = true;                                  // no idle turn: the chain stays where it was framed
    frameChain(P.idx);
    story.web = true;
  },
  // one fact, carried through (runCascade), counted as it lands and heard as it falls
  whatif: () => {
    const P = story.plan; if (!P) return;
    if (story.whatIf) { spineNotes(P); return; }           // back from a later step: the change is still there
    STORY_ACTS.web();
    story.whatIf = { r: P.r, views: viewsOf(P) };
    const end = runCascade(P, { step: STORY_STEP, move: STORY_MOVE, notes: new Set(storySpine(P)), alive: () => !!(story && story.whatIf) });
    story.noteTimer = setTimeout(() => {
      if (!story || !story.whatIf) return;
      spineNotes(P); storyCount({ moved: P.moved, flipped: P.flipped });
    }, end);
  },
  // which question to test first: the one the most rests on, named beside it
  first: () => {
    const P = story.plan; if (!P || !P.idx.length) return;
    S.act[P.idx[0]] = 1;
    S.beliefNotes.set(P.idx[0], { text: `test this first · ${P.idx.length - 1} rest on it`, until: Infinity });
  },
};
// the records the talk writes numbers beside: the spine (a phone, its two ends: more would cover each other)
const storySpine = P => (SMALL && P.spineIdx.length > 2 ? [P.spineIdx[0], P.spineIdx[P.spineIdx.length - 1]] : P.spineIdx);
// the count, large at the left (the caption says it too, so it is hidden from screen readers)
function storyCount(c) {
  const el = $("#storycount");
  if (!c) { el.classList.remove("show"); return; }
  el.innerHTML = `<div><b>${c.moved}</b><span>belief${c.moved === 1 ? "" : "s"} moved by one fact</span></div><div><b>${c.flipped}</b><span>now more likely ${c.up ? "true than false" : "false than true"}</span></div>`;
  el.classList.add("show");
}
// The cascade, heard: one falling tone for each depth it reaches, from the pitch of what those beliefs were to what
// they are (two octaves for the whole range). Only with the talk's voice on and allowed; never under reduced motion.
const TONE = { ctx: null };
function toneCtx() {
  try {
    if (!TONE.ctx) { const C = window.AudioContext || window.webkitAudioContext; if (!C) return null; TONE.ctx = new C(); }
    if (TONE.ctx.state === "suspended") TONE.ctx.resume().catch(() => {});
  } catch (_) { return null; }
  return TONE.ctx;
}
function cascadeTone(before, after) {
  if (!STATIC || !STATIC.voice || !soundOn() || (story && story.blocked) || REDUCED.matches) return;
  const c = toneCtx(); if (!c || c.state !== "running") return;
  const hz = p => 220 * Math.pow(2, 2 * Math.min(1, Math.max(0, p))), t = c.currentTime + 0.01;
  for (const [type, mul, vol] of [["sine", 1, 0.05], ["triangle", 2, 0.012]]) {
    const o = c.createOscillator(), g = c.createGain();
    o.type = type; o.frequency.setValueAtTime(hz(before) * mul, t); o.frequency.exponentialRampToValueAtTime(hz(after) * mul, t + 0.7);
    g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(vol, t + 0.03); g.gain.exponentialRampToValueAtTime(0.0001, t + 1.1);
    o.connect(g); g.connect(c.destination); o.start(t); o.stop(t + 1.15);
  }
}
// The chain, framed inside what the page leaves open: below the top controls, above the caption, left of the
// record's panel, with room at the right for the labels. Camera offsets from the vertical field of view (0.62 rad).
// The chain, framed inside what the page leaves open: below the quote and its count, above the caption, left of a
// panel if one is open, with room at the right for the labels. Its extent across and up the screen sets the distance
// (at distance r one pixel is 2 r tan(fov/2) / H, the vertical field of view being 0.62 rad).
function frameChain(idx, ms = 1500, minR = 0.8) {
  const v = chainView(idx, minR); if (v) R.camera.frame(null, v.ph, v.r, v.target, ms);
}
// What the page leaves open for the field: below the top controls, above the caption (or a phone's panel, a sheet at the
// bottom), left of a panel at the right, with room at the right for labels.
function freeArea() {
  const W = innerWidth, H = innerHeight, insp = $("#inspector"), shown = getComputedStyle(insp).display !== "none", open = !SMALL && shown;
  const cap = $("#story").classList.contains("show") ? $("#story").getBoundingClientRect().top : H - (SMALL ? 140 : 110);
  const x0 = SMALL ? 12 : 330, x1 = open ? insp.getBoundingClientRect().left - 24 : W - (SMALL ? 12 : 230);
  const strip = $("#intent").classList.contains("show") ? $("#intent").getBoundingClientRect().bottom + 12 : 0;   // below a thought's strip
  const y0 = Math.max(strip, SMALL ? 150 : Math.round(0.1 * H) + 70), y1 = Math.max(y0 + 120, Math.min(cap, SMALL && shown ? insp.getBoundingClientRect().top : H) - 24);
  return { W, H, x0, x1, y0, y1 };
}
// a record, brought close and placed in the open part of the page (a little left of its middle: its label runs right),
// at the angle the camera has now
function flyTo(i, r, ms = 1300) { frameAt(R.entityPos(i), r, ms); }
function frameAt(p, r, ms = 1300, at) {                 // a point, r away, in the open part of the page
  const o = openOffset(r, at);
  R.camera.frame(null, null, r, [0, 1, 2].map(k => p[k] + o[k]), ms);
}
function openOffset(r, at = SMALL ? 0.5 : 0.44) {       // the camera's target, less the point the open part centres on
  const { W, H, x0, x1, y0, y1 } = freeArea(), th = R.camera.theta, ph = R.camera.phi;
  const right = [Math.cos(th), 0, -Math.sin(th)], d = [Math.sin(ph) * Math.sin(th), Math.cos(ph), Math.sin(ph) * Math.cos(th)];
  const up = [d[1] * right[2], d[2] * right[0] - d[0] * right[2], -d[1] * right[0]], wpp = 2 * r * Math.tan(0.31) / H;
  const dx = x0 + at * (x1 - x0) - W / 2, dy = (y0 + y1) / 2 - H / 2;
  return [0, 1, 2].map(k => -right[k] * dx * wpp + up[k] * dy * wpp);
}
function chainView(idx, minR = 0.8) {
  if (!idx.length) return null;
  const ps = idx.map(i => R.entityPos(i));
  const { W, H, x0, x1, y0, y1 } = freeArea();
  // a wide screen looks from lower, so a peak's height (its probability) reads; a phone looks down more, so the chain spreads up the screen
  const th = R.camera.theta, ph = SMALL ? 1.0 : 1.28, right = [Math.cos(th), 0, -Math.sin(th)];
  const d = [Math.sin(ph) * Math.sin(th), Math.cos(ph), Math.sin(ph) * Math.cos(th)];
  const up = [d[1] * right[2], d[2] * right[0] - d[0] * right[2], -d[1] * right[0]];
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2], xs = ps.map(p => dot(p, right)), ys = ps.map(p => dot(p, up));
  const lo = v => Math.min(...v), hi = v => Math.max(...v), cd = ps.reduce((s, p) => s + dot(p, d), 0) / ps.length;
  const cx = (lo(xs) + hi(xs)) / 2, cy = (lo(ys) + hi(ys)) / 2, c = [0, 1, 2].map(k => right[k] * cx + up[k] * cy + d[k] * cd);
  const t = Math.tan(0.31), aw = (x1 - x0) * (SMALL ? 0.62 : 0.72), ah = (y1 - y0) * (SMALL ? 0.7 : 0.8);
  const hw = Math.max(0.1, (hi(xs) - lo(xs)) / 2), hh = Math.max(0.1, (hi(ys) - lo(ys)) / 2);
  const r = Math.max(minR, Math.min(SMALL ? 9 : 7, Math.max(hw * H / (t * aw), hh * H / (t * ah)))), wpp = 2 * r * t / H;
  const dx = x0 + (SMALL ? 0.5 : 0.44) * (x1 - x0) - W / 2, dy = (y0 + y1) / 2 - H / 2;     // a little left of the middle: the labels run right
  return { ph, r, target: [0, 1, 2].map(k => c[k] - right[k] * dx * wpp + up[k] * dy * wpp) };
}
function storyAct(st, at) {
  const land = REDUCED.matches ? 600 : 1950;            // a change of form takes about 1.8 s
  if (st.act) story.actTimer = setTimeout(() => { if (story && story.i === at) STORY_ACTS[st.act](); }, land);
  if (st.then) {                                         // at a point in the narration: a fraction of the voice, or of the reading time
    const t0 = performance.now();
    story.thenTimer = setInterval(() => {
      if (!story || story.i !== at) return;
      const a = storyAudio, waited = performance.now() - t0;
      if (a && !(a.duration > 0)) return;                // the voice is still loading
      const done = a ? a.currentTime / a.duration : waited / storyMs(st.text);
      if (done < st.at || waited < land + 400) return;
      clearInterval(story.thenTimer); STORY_ACTS[st.then]();
    }, 100);
  }
}
function storyRestore(animate = true) {
  const w = story.whatIf; if (!w) return;
  story.whatIf = null; clearTimeout(story.noteTimer);
  undoWhatIf(story.plan, w.views, animate);
}
const STORY_THOUGHT = "Does tree canopy cool a street?";
async function storyGather() {
  const at = story.i, res = await homeSearch(STORY_THOUGHT).catch(() => null);
  if (!res || !story || story.i !== at) return;          // the talk moved on while it looked
  if (gatherAround(res.found)) { gatherFrame(); story.gather = true; }
}
function storyUndo(next) {             // what the steps did, taken back before the next one (unless it goes on from them)
  if (!story) return;
  if (story.tl) { if (TL.on) endTimelapse(); story.tl = false; document.body.classList.remove("tl"); }
  if (next && next.keep) return;
  if (story.gather) { story.gather = false; if (GATHER.on) putBack(); S.search = new Map(); updateState(); }
  if (story.whatIf) storyRestore(!next || next.form === S.form);    // the peaks rise back only where they are seen
  if (story.web) { story.web = false; R.camera.still = REDUCED.matches; const P = story.plan; for (const i of P.idx) { S.beliefNotes.delete(i); S.ghosts.delete(i); } S.trail = new Set(); S.spotTo = 0; buildLines(); }
  if (story.sel) { select(-1); story.sel = false; }
}
function storyEnd() {
  clearTimeout(story.timer); clearTimeout(story.actTimer); clearInterval(story.thenTimer);
  storyUndo();
  story.i = STORY.length;
  const L = STATIC.links || {};
  const a = (k, label) => L[k] ? `<a href="${esc(L[k])}"${outward(L[k])}>${label}</a>` : "";
  $("#story").innerHTML = `<div class="in"><div class="caps">That was MAYANK, the view of ALTER${STATIC.credit ? ` · created by ${esc(STATIC.credit)}` : ""}</div>`
    + `<p>${esc(STORY_END)}</p>`
    + `<div class="ctl">${soundButton()}${a("why", "why it exists")}${a("install", "install it")}${a("source", "source")}`
    + `<button type="button" data-s="try" class="primary">your turn</button><button type="button" data-s="again">again</button><button type="button" data-s="close" aria-label="Close the demo">close</button></div></div>`;
  storyQuote(STORY_END_QUOTE, true);
  sayStory(STATIC.voice?.end, () => {});
}
function stopStory() {
  if (!story) return;
  clearTimeout(story.timer); clearTimeout(story.actTimer); clearInterval(story.thenTimer); stopStoryAudio(); storyUndo(); story = null;
  storyQuote(null);
  document.body.classList.remove("story");
  $("#story").classList.remove("show");
}

// ------------------------------------------------------------------ your turn: a visitor's own what-if (the static demo)
// Any belief, hit with one piece of evidence of the visitor's choosing, carried through exactly as the talk's one fact
// is (runCascade). Computed in the browser by ALTER's own rule (whatIf), never saved. Put back on request, when the
// panel closes, when the form changes and when the talk starts.
const TRY = { on: null };
const TRY_STEP = 800, TRY_MOVE = 750;
function tryHtml(e, b) {
  const caps = `<span class="caps">your turn · a what-if</span>`, safe = `<div class="note">Worked out in your browser by ALTER's own rule: this belief first, then everything that rests on it. Nothing is sent or saved.</div>`;
  if (TRY.on) {
    const P = TRY.on.P, mine = P.root === e.id, how = `${P.strength} evidence ${P.up ? "for" : "against"}`, me = `<b>${esc(nameOf(e.id, 60))}</b>`;
    const moved = P.after.has(e.id) && numChanged({ before: P.orig.get(e.id).effective, after: P.after.get(e.id) });
    const n = P.ids.length - 1, reach = n ? `It reached ${n} belief${n === 1 ? "" : "s"} resting on it; ${P.flipped} ${P.flipped === 1 ? "is" : "are"} now more likely ${P.up ? "true than false" : "false than true"}.` : "Nothing rests on it, so nothing else moved.";
    const said = mine ? `You added ${how} ${me}: ${pct(P.orig.get(e.id).effective)} → ${pct(P.after.get(e.id))}. ${reach}`
               : moved ? `${me} moved with your what-if, ${pct(P.orig.get(e.id).effective)} → ${pct(P.after.get(e.id))}: ${how} ${esc(nameOf(P.root, 48))}.`
               : `${me} does not rest on ${esc(nameOf(P.root, 48))}, so your what-if leaves it as it was.`;
    return `<div class="sect tryit">${caps}<div class="note">${said}</div><div class="row"><button type="button" id="b-wi-back" class="primary">put it all back</button></div></div>`;
  }
  if (!b.arithmetic || b.resolution) return "";
  const r = whatIf(beliefMap(), e.id, "contradicts", "strong"), n = r ? r.propagated.length : 0;
  const flips = r ? [{ before: r.whatif.before, after: r.belief.effective }, ...r.propagated].filter(c => c.before >= 0.5 && c.after < 0.5).length : 0;
  const lev = n ? `${n} belief${n === 1 ? " rests" : "s rest"} on this, directly or through others. One strong fact against it would leave ${flips} more likely false than true.`
                : "Nothing rests on this, so a fact would move it alone.";
  return `<div class="sect tryit">${caps}<div class="note">${lev}</div>
    <div class="row"><select id="b-wi-str" aria-label="How strong your evidence is"><option value="slight">slight (×1.5)</option><option value="moderate">moderate (×3)</option><option value="strong" selected>strong (×10)</option></select>
    <button type="button" data-wi="contradicts" class="primary">evidence against</button><button type="button" data-wi="supports">evidence for</button></div>${safe}</div>`;
}
function tryWhatIf(id, direction, strength) {
  if (!STATIC || story || !S.model || !id) return;
  if (STATIC.voice && soundOn() && !REDUCED.matches) toneCtx();   // a click: the gesture that lets it be heard (only if it will be)
  if (TRY.on) tryRestore(true);                         // one what-if at a time (the next one finishes this put-back at once)
  if (S.form !== "hypotheses") setForm("hypotheses");
  const P = cascadePlan(id, direction, strength); if (!P) return;
  TRY.on = { P, views: viewsOf(P) };
  document.body.classList.add("trying");               // a phone: the panel shrinks to this, so the field has the room
  S.trail = new Set(P.idx); if (S.selected >= 0) S.trail.add(S.selected);
  buildLines(); S.spot = P.spot; S.spotTo = 1; R.camera.still = true;
  const end = runCascade(P, { step: TRY_STEP, move: TRY_MOVE, notes: new Set(storySpine(P)), alive: () => TRY.on && TRY.on.P === P });
  TRY.on.timer = setTimeout(() => {
    if (!TRY.on || TRY.on.P !== P) return;
    spineNotes(P); storyCount({ moved: P.moved, flipped: P.flipped, up: P.up });
    if (!SMALL) toast(`A what-if: ${P.moved} belief${P.moved === 1 ? "" : "s"} moved; ${P.flipped} now more likely ${P.up ? "true than false" : "false than true"}. Nothing is saved.`, 6000);
  }, end);
}
function tryRestore(animate = true) {
  const w = TRY.on; if (!w) return;
  TRY.on = null; clearTimeout(w.timer);
  document.body.classList.remove("trying");
  S.spotTo = 0; R.camera.still = REDUCED.matches;
  S.trail = S.selected >= 0 ? foundations(S.selected).nodes : new Set();
  undoWhatIf(w.P, w.views, animate);
  buildLines();
}
// the end card's "your turn" (and /#try): the hypotheses form, the belief the most rests on selected, its panel open
function startTry() {
  if (!STATIC || !S.model) return;
  if (story) stopStory();
  document.body.classList.add("turn");        // the visitor's turn keeps the story's calm: the instruments wait
  const root = loadBearing(beliefMap()), i = root ? S.model.byId.get(root) : null;
  if (S.form !== "hypotheses") setForm("hypotheses");
  if (i == null) return;
  setTimeout(() => {
    if (story) return;
    select(i, { fly: true });
    const t = $("#inspector .tryit"); if (t && SMALL) t.scrollIntoView({ block: "nearest" });   // a phone's panel is the turn; elsewhere the title stays in view
    if (!SMALL) toast("Your turn: hit this belief with a fact, or pick any other peak. Nothing is saved.", 6500);
  }, REDUCED.matches ? 500 : 1900);
}

// ---------------------------------------------------------------- home: what's on your mind?
// The first thing MAYANK shows is an invitation to think, not an unexplained field. A thought typed here lights what is
// closest to it as it is typed: the field answers the intention, brighter and larger the closer a record is. Then one
// of three things to do with it: explore it (the closest records, and the nearest flown to), challenge it (the nearest
// belief: here, what would fall if a strong fact went against it; with ALTER, MAYANK argues against it), or build it
// (an ambition run, on ALTER, which asks before anything is done). What it says it did is what it did.
const HOME = { open: false, intent: "test", timer: 0, seq: 0, pending: null };
const RECORDED_EXAMPLE = "street trees cool city blocks canopy temperature";   // the demonstration's recorded test
const HOME_PLACEHOLDER = { test: "A hypothesis you hold…", explore: "Start with anything…", challenge: "A belief of yours to test…", build: "Something you want to build…" };
function homeFocusables() {
  return [...$("#home").querySelectorAll("input, button, select, textarea, [tabindex]")].filter(x => !x.disabled && !x.hidden && x.tabIndex >= 0 && x.offsetParent !== null);
}
function homeTrap(e) {       // the home is a dialog: Tab goes round its own controls, and nothing behind it is reached
  if (e.key !== "Tab" || !HOME.open) return;
  const f = homeFocusables(); if (!f.length) return;
  const at = f.indexOf(document.activeElement);
  if (e.shiftKey ? at <= 0 : at === f.length - 1) { e.preventDefault(); e.stopPropagation(); f[e.shiftKey ? f.length - 1 : 0].focus(); }
  else if (at < 0) { e.preventDefault(); e.stopPropagation(); f[e.shiftKey ? f.length - 1 : 0].focus(); }
}
function homeOpen(open = true, { asked = false } = {}) {   // asked: the person went home (the wordmark): what was showing ends
  if (open && asked) { if (story) stopStory(); if (TRY.on) tryRestore(true); if (GATHER.on) putBack(); document.body.classList.remove("turn"); }
  if (open && (story || TRY.on || R.immersive || !S.model)) return;
  const was = HOME.open;
  HOME.open = open;
  $("#home").classList.toggle("show", open); document.body.classList.toggle("home", open);
  if (!open) {      // focus goes back to where it was when the home opened (the wordmark, if that is gone)
    const back = HOME.ret; HOME.ret = null;
    if (was && document.activeElement && document.activeElement.closest && document.activeElement.closest("#home")) {
      const to = back && document.contains(back) && back.offsetParent !== null ? back : $("#homebtn"); to.focus({ preventScroll: true });
    }
    return;
  }
  if (!was) HOME.ret = document.activeElement && document.activeElement !== document.body && !document.activeElement.closest("#home") ? document.activeElement : null;
  const ready = $("#home-ready");
  ready.classList.toggle("demo", !!STATIC);
  ready.querySelector("span").textContent = STATIC ? "Demonstration · made-up records, nothing here is yours" : "Connected to your ALTER, on this computer";
  ready.title = STATIC ? "" : "The page is signed in to the ALTER running on this computer. Nothing is sent to a model until you press a button that says so.";
  $("#home-mem").textContent = STATIC ? "This demonstration runs in your browser and keeps nothing."
    : "You control what MAYANK remembers: every record can be read, exported and erased.";
  $("#home-story").hidden = !STATIC;
  homeIntent(HOME.intent); homeStarters();
  $("#home-in").focus(); requestAnimationFrame(() => { if (HOME.open) $("#home-in").focus(); });
}
const HOME_DOES = {       // what each intent does with a thought, said under the chips once one is chosen
  test: "Test: reads your notes for everything that could break your hypothesis: what it silently rests on, every note against it, and which of those your notes already answer. It uses a model, and says which.",
  explore: "Explore: the records closest to your thought light up, and the nearest opens.",
  challenge: "Challenge: finds the belief closest to your thought and tests it: what rests on it, and what would move if it were wrong. Type the thought, then press Enter.",
  build: "Build: starts an ambition run in a project, on your own computer. It asks you before anything is done.",
};
function homeIntent(intent) {
  HOME.intent = intent;
  const does = $("#home-does");
  if (does) does.textContent = STATIC && intent === "build" ? "Build: shows what an ambition run would do. This demonstration cannot start one."
    : STATIC && intent === "test" && STATIC.invalidate ? "This demonstration cannot run a new test. Run opens a test recorded once with a real model on its made-up notebook: the one closest to what you write, or the street-trees test if you write nothing."
    : HOME_DOES[intent];
  $("#home").querySelectorAll(".intents button").forEach(b => b.classList.toggle("on", b.dataset.intent === intent));
  $("#home-in").placeholder = HOME_PLACEHOLDER[intent];
}
// the records closest to a thought (the search MAYANK has: meaning with an embedder, words in this demonstration)
const LIT_AT = 0.35;                                    // a search lights what is at least this close, as a share of the closest
async function homeSearch(text) {
  const seq = ++HOME.seq, r = await api(`/v1/mayank/search?q=${encodeURIComponent(text)}&k=40`);
  if (seq !== HOME.seq) return null;                    // a later keystroke has asked since
  const top = r.results.length ? r.results[0].score : 1, found = [];
  S.search = new Map();
  for (const x of r.results) {
    const i = S.model.byId.get(x.id); if (i == null) continue;
    const s = Math.max(0, Math.min(1, x.score / Math.max(0.05, top)));
    const about = x.about !== false;                   // a server from before `about` says nothing: as before
    if (s > LIT_AT && about) S.search.set(i, s);
    found.push({ i, score: x.score, about });
  }
  updateState();
  return { found, embedder: r.embedder, none: !r.results.some(x => x.about !== false) };
}
function homeLive() {                                   // as it is typed: the field leans toward the thought
  clearTimeout(HOME.timer);
  HOME.timer = setTimeout(() => {
    const v = $("#home-in").value.trim();
    if (v.length < 2) { HOME.seq++; S.search = new Map(); updateState(); return; }
    homeSearch(v).catch(() => {});
  }, 160);
}
function intentStrip(h) {
  const el = $("#intent");
  if (!h) { el.classList.remove("show"); el.innerHTML = ""; pulledUi(); return; }
  el.innerHTML = `<button class="x" id="intent-x" aria-label="Clear this thought">×</button><span class="caps">your thought · ${esc(h.intent)}</span>`
    + `<h3>${esc(trunc(h.text, 120))}</h3><ol>${h.steps.map(s => `<li${s.note ? ' class="note"' : ""}${s.gathered && GATHER.on ? " data-gathered" : ""}>${s.html || esc(s.text)}</li>`).join("")}</ol>`
    + (h.think ? `<label class="think"><span>${esc(h.think)}</span><input id="think-in" autocomplete="off" spellcheck="false" placeholder="Your answer, for yourself" aria-describedby="think-note"><small id="think-note">Stays on this page. It is never sent anywhere, and nothing reads it but you.</small></label>` : "")
    + (h.acts && h.acts.length ? `<div class="acts">${h.acts.map((x, k) => `<button data-a="${k}">${esc(x.label)}</button>`).join("")}</div>` : "");
  el.classList.add("show");
  const think = $("#think-in");
  if (think) think.addEventListener("keydown", e => { if (e.key === "Escape") think.blur(); e.stopPropagation(); });   // thinking aloud is not a shortcut
  $("#intent-x").onclick = () => { intentStrip(null); S.answerSent = null; clearSearch(); if (TRY.on) tryRestore(true); if (GATHER.on) putBack(); };
  el.querySelectorAll("button[data-a]").forEach(b => { b.onclick = () => h.acts[+b.dataset.a].go(); });
  pulledUi();                                              // what is pulled or gathered is put back from the strip
}
function hintOnce(key, text, ms = 6500) {             // learning by doing: one line, once, right after the thing it explains
  let seen = []; try { seen = JSON.parse(localGet("mayank.hints", "[]")) || []; } catch { seen = []; }
  if (seen.includes(key) || SMALL || story) return;      // never over the narrated story
  localSet("mayank.hints", JSON.stringify([...seen, key])); toast(text, ms);
}
const beliefOf = i => S.model.entities[i].meta.belief;
// Three questions about the records, each answered from their own structure (no model, no search, nothing invented):
// what is being worked on (the goals, objectives and projects still open), what is held most surely (the unresolved
// belief with the highest confidence), and where two records disagree (the records in a contradiction). One click and
// the field answers, so the first meaningful action needs no typing. A question nothing answers is not offered, and the
// home itself names no record: what is shown is chosen by the person's click.
const STARTERS = [
  { key: "work", mine: "What am I working on?", demo: "What is being worked on here?" },
  { key: "sure", mine: "What am I most sure of?", demo: "What is held most surely here?" },
  { key: "disagree", mine: "Where do my records disagree?", demo: "Where do these records disagree?" },
];
const AMBITION_KINDS = ["goal", "objective", "project"];
const CLOSED = new Set(["done", "closed", "complete", "completed", "abandoned", "cancelled", "canceled", "archived", "retracted",
  "superseded", "failed", "denied", "resolved"]);
const degreeOf = i => S.model.out[i].length + S.model.inn[i].length;
function starterSets() {
  const m = S.model, work = [], sure = [], against = new Map();
  m.entities.forEach((e, i) => {
    if (AMBITION_KINDS.includes(e.kind) && !CLOSED.has(String(e.status || "").toLowerCase())) work.push(i);
    const b = e.meta && e.meta.belief;
    if (b && b.effective != null && !b.resolution) sure.push(i);
  });
  for (const l of m.links) if (l.rel === "contradicts") for (const i of [l.ai, l.bi]) against.set(i, (against.get(i) || 0) + 1);
  work.sort((x, y) => degreeOf(y) - degreeOf(x));
  sure.sort((x, y) => beliefOf(y).effective - beliefOf(x).effective || degreeOf(y) - degreeOf(x));
  const disagree = [...against.keys()].sort((x, y) => against.get(y) - against.get(x) || degreeOf(y) - degreeOf(x));
  return { work, sure, disagree, against, pairs: m.links.filter(l => l.rel === "contradicts").length };
}
function homeStarters() {
  const el = $("#home-starters"); if (!el || !S.model) return;
  const sets = starterSets(), shown = STARTERS.filter(s => sets[s.key].length);
  el.innerHTML = shown.length ? `<span class="lead">or ask</span>${shown.map(s => `<button data-s="${s.key}">${esc(STATIC ? s.demo : s.mine)}</button>`).join("")}` : "";
  el.querySelectorAll("button").forEach(b => { b.onclick = () => homeStart(b.dataset.s); });
}
function homeStart(key) {
  const s = STARTERS.find(x => x.key === key), sets = starterSets(), set = s ? sets[key] : null;
  if (!set || !set.length) return;
  const q = STATIC ? s.demo : s.mine, top = set[0], name = `“${trunc(S.model.entities[top].label, 90)}”`;
  clearTimeout(HOME.timer); HOME.seq++;                 // a thought being typed is not answered after this
  $("#home-in").value = "";
  homeOpen(false);
  if (key === "work") {
    S.search = new Map(set.map((i, k) => [i, k ? 0.75 : 1])); updateState();
    select(top, { fly: true });
    intentStrip({ intent: "a question", text: q, steps: [
      { text: `${set.length} ${set.length === 1 ? "goal, objective or project is" : "goals, objectives and projects are"} still open, and lit.` },
      { text: `The one with the most relations, ${name}, is open: what it is, and what it rests on.` }] });
  } else if (key === "sure") {
    const e = S.model.entities[top], pct = Math.round(100 * beliefOf(top).effective);
    if (STATIC) {
      select(top, { fly: true });                       // a lookup answers the lookup: the what-if is a choice, offered below
      intentStrip({ intent: "a question", text: q, steps: [
        { text: `The belief held most surely here: ${name}, ${pct}% sure. It is open, with what it rests on.` }],
        think: "Before you try a what-if: what would it take to change your mind?",
        acts: [{ label: "what if a strong fact went against it? (a what-if, nothing is saved)", go: () => tryWhatIf(e.id, "contradicts", "strong") }] });
      return;
    }
    select(top, { fly: true });
    intentStrip({ intent: "a question", text: q, steps: [
      { text: `The belief you hold most surely: ${name}, ${pct}% sure. It is open, with what it rests on.` }],
      think: "Before MAYANK argues: what would it take to change your mind?",
      acts: [{ label: `argue against it (${MODEL_CALL()})`, go: () => challengeClaim(e.label) }] });
  } else {
    S.search = new Map(set.map(i => [i, i === top ? 1 : 0.75])); updateState();
    select(top, { fly: true });
    const n = sets.against.get(top);
    intentStrip({ intent: "a question", text: q, steps: [
      { text: `${sets.pairs} pair${sets.pairs === 1 ? "" : "s"} of records contradict each other; the ${set.length} records in them are lit.` },
      { text: `${name} clashes with the most others (${n}). It is open, with the records that argue against it.` }] });
  }
}
// A run belongs to one project. "Starting" is only said once there is one; until then the strip says what is needed and
// lets the person pick it right there, and a start that fails says so in the strip, in place of "starting".
async function homeBuild(text, sel, forced = null) {
  const { projects, pid } = ambitionProject(sel), use = forced || pid;
  if (!use) {
    intentStrip({ intent: "build", text, steps: [
      { text: "Nothing has started yet. An ambition run belongs to one project, and none is chosen." },
      { text: projects.length ? "Which project is this for?" : "There is no project in your records yet, so there is nothing to run it in. Add one, then try again.", note: true }],
      acts: projects.slice(0, 8).map(p => ({ label: trunc(p.label, 36), go: () => homeBuild(text, null, p.id) })) });
    return;
  }
  const into = S.model.entities[S.model.byId.get(use)];
  intentStrip({ intent: "build", text, steps: [{ text: `Starting an ambition run${into ? ` in “${trunc(into.label, 60)}”` : ""}: MAYANK plans it, and every step that would change something waits for your approval.` }] });
  await startAmbition(text, sel, { pid: use, fail: msg => intentStrip({ intent: "build", text, steps: [{ text: `Nothing was started. ${msg}` }] }) });
}
// ---------------------------------------------------------------- test a hypothesis: everything that could break it
// The research question MAYANK is for: write a hypothesis, and it reads the notes for everything that could break it
// (pcim.invalidate on the server: the assumptions it silently rests on, then every note that undercuts it or one of
// them, then which of those another note already answers). The model calls are ALTER's, governed like any; the page
// says which model and how many records went. A static demonstration cannot call a model: it shows a test recorded
// once on its own made-up notebook, and says so.
const BREAKS = { seq: 0, rep: null, t0: 0, timer: 0, ret: null };
const BREAK_TYPE = { "direct contradiction": "contradicts it", "indirect via assumption": "breaks what it rests on",
  counterexample: "a counterexample", confound: "another explanation", "failed replication": "did not replicate",
  "measurement problem": "measures something else", "scope limit": "outside its scope",
  "reverse causation": "the arrow may run backwards", selection: "the sample may make it",
  identification: "the design can't isolate it", "rival interpretation": "another reading fits", other: "a problem" };
// A note that responds to a threat without removing it (an argument, a favourable reading): the threat stays, marked.
const addressedLine = t => `<div class="ba addressed">addressed, still standing${t ? `: your note says ${esc(trunc(demoless(t), 160))}` : ""}</div>`;
const demoless = t => String(t || "").replace(/^\[demo\]\s*/, "");
function breakEntity(it) {        // the field's point for a note: by id, or (a recorded test) by the note's own words
  const m = S.model; if (!m) return null;
  if (m.byId.has(it.note)) return m.byId.get(it.note);
  const want = demoless(it.text).trim();
  const i = m.entities.findIndex(e => demoless(e.label).trim() === want || demoless(e.text).trim() === want);
  return i >= 0 ? i : null;
}
function noteText(id) {          // a record's words, from the field
  const i = id && S.model ? S.model.byId.get(id) : null;
  return i == null ? "" : (S.model.entities[i].text || S.model.entities[i].label);
}
function breaksPanel(html) {
  const el = $("#breaks");
  if (!html) {
    const inside = el.contains(document.activeElement), back = BREAKS.ret; BREAKS.ret = null;
    el.classList.remove("show"); el.innerHTML = ""; clearInterval(BREAKS.timer); document.body.classList.remove("testing");
    if (inside) (back && document.contains(back) && back.offsetParent !== null ? back : $("#homebtn")).focus({ preventScroll: true });
    return;
  }
  const was = el.classList.contains("show");
  if (!was) BREAKS.ret = document.activeElement && document.activeElement !== document.body && !el.contains(document.activeElement) ? document.activeElement : null;
  el.innerHTML = `<button class="x" id="breaks-x" aria-label="Close the hypothesis test">×</button>${html}`;
  el.classList.add("show"); document.body.classList.add("testing");
  $("#breaks-x").onclick = () => { BREAKS.seq++; breaksPanel(null); clearSearch(); if (GATHER.on) putBack(); };
  // a keyboard or screen-reader visitor lands on the result, not 22 Tab stops before it
  const h = el.querySelector("h3");
  if (h) { h.id = "breaks-h"; h.tabIndex = -1; el.setAttribute("aria-labelledby", "breaks-h"); h.focus({ preventScroll: true }); el.scrollTop = 0; }
}
function breakRow(it, k) {
  const i = breakEntity(it), target = it.target === "hypothesis" ? "" : ` · <span class="on">${esc(it.target)}</span>`;
  return `<li class="${it.live ? "live" : ""}"><div class="bt"><b>${esc(BREAK_TYPE[it.type] || it.type)}</b>${target}`
    + `<span class="st ${esc(it.strength)}">${esc(it.strength)}</span></div>`
    + `<div class="bn">${esc(trunc(demoless(it.text), 260))}${it.source && it.source !== "user" ? ` <span class="src">${esc(demoless(it.source))}</span>` : ""}</div>`
    + `<div class="bw">${esc(it.why)}</div>`
    + (it.addressed ? addressedLine(it.addressed.text || noteText(it.addressed.by)) : "")
    + (it.answered ? `<div class="ba">answered by your note: ${esc(trunc(demoless(it.answered.text || noteText(it.answered.by) || it.answered.why || ""), 160))}</div>` : "")
    + (i != null ? `<button data-show="${k}">show in the field</button>` : "") + `</li>`;
}
// What nobody has checked: the assumptions no note gives evidence on (invalidate.coverage). A threat that is not in
// any note cannot be found by reading notes; this is where it would hide.
function uncoveredBlock(rep) {
  const cov = rep.coverage || [], un = cov.filter(c => c.checked === false), part = cov.filter(c => c.grade === "partly");
  if (!un.length && !part.length) return "";
  const row = c => `<li title="${esc(c.text)}"><span class="on">${esc(c.assumption)}</span> ${esc(trunc(c.text, 110))}${c.gap ? `<div class="bw">left unchecked: ${esc(c.gap)}</div>` : ""}</li>`;
  const rec = rep.coverage_recorded ? ` <small class="rec">(added ${esc(rep.coverage_recorded.date)}, ${esc(rep.coverage_recorded.model)})</small>` : "";
  return `<div class="uncovered"><h4>${un.length ? `${un.length} assumption${un.length === 1 ? "" : "s"} nothing in your notes checks` : "What your notes only partly check"}${rec}</h4>`
    + (un.length ? `<ol>${un.map(row).join("")}</ol><small class="rec">No note reports a result that would have come out differently were ${un.length === 1 ? "it" : "these"} false. A reviewer could ask; a threat here would not show up in any note.</small>` : "")
    + (un.length && part.length ? `<details><summary>${part.length} only partly checked</summary><ol>${part.map(row).join("")}</ol></details>` : part.length ? `<ol>${part.map(row).join("")}</ol>` : "")
    + `</div>`;
}
function renderBreaks(rep, opts = {}) {
  if (HOME.open) homeOpen(false);
  BREAKS.rep = rep; clearInterval(BREAKS.timer);
  const live = rep.items.filter(x => x.live && x.strength !== "slight"), minor = rep.items.filter(x => x.live && x.strength === "slight"),
    answered = rep.items.filter(x => x.answered);
  // What the test could not decide (a model reply that could not be read): said before any result, never hidden.
  const unknownBlock = r => {
    const u = [], unread = r.unread || [], nj = (r.unjudged || []).length, nv = (r.unverified || []).length;
    if (nj) u.push(`${nj} record${nj === 1 ? " was" : "s were"} not judged: the model's reply could not be read, twice. Nothing below covers ${nj === 1 ? "it" : "them"}; test again.`);
    if (unread.includes("assumptions")) u.push("What it rests on could not be worked out: the model's reply could not be read.");
    if (unread.includes("together")) u.push("The pass that reads every record together could not be read; the record-by-record verdicts stand.");
    if (nv) u.push(`${nv} threat${nv === 1 ? " was" : "s were"} not double-checked (the reviewer's reply could not be read): shown as found.`);
    return u.map(x => `<p class="rec" role="note"><b>Not decided.</b> ${esc(x)}</p>`).join("");
  };
  // Grouped (invalidate.condense): each argument once, strong ones and the first few moderate ones; the rest folded.
  // Nothing is dropped: every threat is still in "more".
  const groups = rep.groups && rep.groups.length ? rep.groups : null, byNote = new Map(rep.items.map(it => [it.note, it]));
  const shownG = groups ? groups.filter(g => g.shown && byNote.has(g.lead)) : [];
  const main = groups ? shownG.map(g => byNote.get(g.lead)) : live, mainSet = new Set(main);
  const more = groups ? [...live, ...minor].filter(it => !mainSet.has(it)) : minor;
  const order = [...main, ...more, ...answered];
  const backing = it => { const g = groups && shownG.find(x => x.lead === it.note); if (!g || (g.notes.length < 2 && g.sources.length < 2)) return "";
    return `<div class="rec">also in ${g.notes.length - 1} other note${g.notes.length === 2 ? "" : "s"} · ${g.sources.length} distinct source${g.sources.length === 1 ? "" : "s"}</div>`; };
  const row = it => breakRow(groups ? { ...it, strength: (shownG.find(x => x.lead === it.note) || it).strength } : it, order.indexOf(it)).replace(/<\/li>$/, backing(it) + "</li>");
  const closest = opts.recorded && opts.typed && opts.matched !== "same"
    ? `<p class="closest" role="note"><b>${opts.matched === false ? "Nothing recorded matches what you typed." : "Not a test of what you typed."}</b> This page cannot run a new test, so it opens the recorded test closest to “${esc(trunc(opts.typed, 90))}”. On your own computer MAYANK tests your own hypothesis against your own notes.</p>` : "";
  const head = opts.recorded
    ? `<p class="rec">Recorded once with ${esc(opts.recorded.model)} on this demonstration's made-up notebook. This page cannot run a new test: on your own computer MAYANK reads your notes.</p>`
    : `<p class="rec">${esc(rep.model)} read ${rep.considered} of your ${rep.notes} records in ${rep.calls} calls${rep.cost_usd ? ` ($${(+rep.cost_usd).toFixed(3)})` : ""}${rep.withheld ? `; ${rep.withheld} withheld, because they may not go to this model` : ""}. Nothing was saved.</p>`;
  const html = `${closest}<span class="caps">${opts.recorded ? "a recorded test" : "testing your hypothesis"}</span><h3>${esc(rep.hypothesis)}</h3>${head}`
    + (rep.assumptions.length ? `<details class="rests"><summary>it rests on ${rep.assumptions.length} assumptions</summary><ol>${rep.assumptions.map(a => `<li><span class="on">${esc(a.id)}</span> ${esc(a.text)}</li>`).join("")}</ol></details>` : "")
    + unknownBlock(rep) + uncoveredBlock(rep)
    + `<h4>${main.length ? (groups ? `${main.length} argument${main.length === 1 ? "" : "s"} could break it` : `${main.length} thing${main.length === 1 ? "" : "s"} could break it`) : rep.considered === 0 ? "Nothing was tested: no record was read, so this says nothing about your hypothesis" : (rep.unjudged || []).length ? "Nothing in the records it could judge threatens it strongly" : "Nothing in your notes threatens it strongly"}</h4>`
    + `<ol class="threats">${main.map(row).join("")}</ol>`
    + (more.length ? `<details><summary>${groups ? `show all: ${more.length} more, weaker or repeating an argument above` : `${more.length} weaker, worth a look`}</summary><ol class="threats">${more.map(row).join("")}</ol></details>` : "")
    + (answered.length ? `<details><summary>${answered.length} your notes already answer</summary><ol class="threats">${answered.map(it => breakRow(it, order.indexOf(it))).join("")}</ol></details>` : "")
    + (rep.notes === 0 && !opts.recorded ? `<p class="rec">No record could go to ${esc(rep.provider || "the model")}: ${rep.withheld ? "none has consent for it yet (alter permissions provider claude-cli on)" : "there are none yet"}.</p>` : "");
  const replay = opts.recorded && opts.recorded.watch ? `<div class="acts"><button id="breaks-replay">see it keep watching</button><small class="rec">On your computer, MAYANK keeps a hypothesis under watch and checks each new note as it arrives. This replays a watch recorded on these made-up notes.</small><ol class="threats" id="watch-play"></ol></div>` : "";
  breaksPanel(html + replay + (!opts.recorded && !STATIC && rep.considered !== 0 ? `<div class="acts"><button id="breaks-watch">keep watching this hypothesis</button><small class="rec">Every record you add from now on is checked against it, with the same model, and you are told when one could break it.</small></div>` : ""));
  const rb = $("#breaks-replay");
  if (rb) rb.onclick = () => playWatch(opts.recorded.watch, rb);
  const wb = $("#breaks-watch");
  if (wb) wb.onclick = async () => {
    wb.disabled = true; wb.textContent = "setting up the watch…";
    try { await api("/v1/mayank/watches", { method: "POST", body: { hypothesis: rep.hypothesis } }); wb.textContent = "watching"; toast("Watching: every record you add is checked against this hypothesis.", 5000); watchesChip(); }
    catch (err) { wb.disabled = false; wb.textContent = "keep watching this hypothesis"; toast(`The watch could not start: ${err.message}`, 7000); }
  };
  $("#breaks").querySelectorAll("button[data-show]").forEach(b => b.onclick = () => {
    const i = breakEntity(order[+b.dataset.show]); if (i != null) { document.body.classList.remove("testing"); select(i, { fly: true }); }   // the field comes back to show it
  });
  const found = [];       // the field gathers what could break it, the strongest nearest the centre
  S.search = new Map();
  order.forEach((it, k) => { const i = breakEntity(it); if (i == null || S.search.has(i)) return; const sc = it.live ? 1 - k * 0.02 : 0.5; S.search.set(i, Math.max(0.4, sc)); found.push({ i, score: sc, about: true }); });
  updateState();
  if (found.length >= 3) { gatherAround(found); gatherFrame(); }
}
async function playWatch(w, btn) {          // a recorded watch, one arriving note at a time
  const seq = BREAKS.seq, list = $("#watch-play"); if (!list) return;
  btn.disabled = true; list.innerHTML = "";
  for (const a of w.arrivals) {
    if (seq !== BREAKS.seq || !document.contains(list)) return;
    const li = document.createElement("li");
    li.className = a.verdict === "alert" ? "live" : "";
    li.innerHTML = `<div class="bt"><b>${a.verdict === "alert" ? "new note · could break it" : a.verdict === "answered" ? "new note · already answered" : "new note · nothing to flag"}</b>${a.strength && a.verdict === "alert" ? `<span class="st ${esc(a.strength)}">${esc(a.strength)}</span>` : ""}</div>`
      + `<div class="bn">${esc(demoless(a.text))}</div>` + (a.why && a.verdict !== "quiet" ? `<div class="bw">${esc(a.why)}</div>` : "")
      + (a.answered_by ? `<div class="ba">answered by: ${esc(trunc(demoless(a.answered_by), 140))}</div>` : "");
    list.append(li); li.scrollIntoView({ block: "nearest", behavior: REDUCED.matches ? "auto" : "smooth" });
    await new Promise(r => setTimeout(r, REDUCED.matches ? 300 : 1600));
  }
  btn.disabled = false; btn.textContent = "play it again";
}
async function testHypothesis(text, opts = {}) {
  const seq = ++BREAKS.seq;
  intentStrip(null);
  if (STATIC) {
    const pack = STATIC.invalidate ? await (await fetch(STATIC.invalidate)).json().catch(() => null) : null;
    if (seq !== BREAKS.seq) return;
    if (!pack || !(pack.reports || []).length) { breaksPanel(`<span class="caps">testing your hypothesis</span><h3>${esc(text)}</h3><p class="rec">This demonstration has no recorded test.</p>`); return; }
    const want = contentWords(text);
    const scored = pack.reports.map(r => ({ r, n: [...contentWords(r.hypothesis)].filter(w => want.has(w)).length })).sort((a, b) => b.n - a.n);
    const best = scored[0], same = contentWords(best.r.hypothesis).size === want.size && best.n === want.size;
    renderBreaks(best.r, { recorded: pack, typed: opts.typed === false ? "" : text, matched: same ? "same" : best.n > 0 });
    return;
  }
  BREAKS.t0 = Date.now();
  const wait = () => `<span class="caps">testing your hypothesis</span><h3>${esc(text)}</h3><p class="rec">Reading your notes for everything that could break it: what it rests on, then every note against it and each of those. This takes about a minute (${Math.round((Date.now() - BREAKS.t0) / 1000)} s).</p>`;
  breaksPanel(wait());
  BREAKS.timer = setInterval(() => { if (seq === BREAKS.seq && $("#breaks .rec")) $("#breaks .rec").textContent = $(`#breaks .rec`).textContent.replace(/\(\d+ s\)/, `(${Math.round((Date.now() - BREAKS.t0) / 1000)} s)`); }, 1000);
  let rep;
  try { rep = await api("/v1/mayank/invalidate", { method: "POST", body: { hypothesis: text } }); }
  catch (err) { if (seq === BREAKS.seq) { clearInterval(BREAKS.timer); breaksPanel(`<span class="caps">testing your hypothesis</span><h3>${esc(text)}</h3><p class="rec">It could not run: ${esc(err.message)}</p>`); } return; }
  if (seq !== BREAKS.seq) return;
  renderBreaks(rep);
}

// ---------------------------------------------------------------- watches: a hypothesis kept under watch
// A test answers once. A watch keeps going: every record added after it started is checked against the hypothesis
// (pcim.watch on the server: the new record against the hypothesis, then, if it could break it, whether a record
// already kept answers it). The page asks for a check when it opens and after records arrive; only new records cost a
// call. Alerts stay until the person has read them here.
const WATCH = { list: [], checking: false, last: 0, unknownSaid: false };
async function watchesChip() {
  if (STATIC) return;
  try { WATCH.list = (await api("/v1/mayank/watches")).watches.filter(w => !w.stopped); } catch (_) { return; }
  const b = $("#watchbtn"), alerts = WATCH.list.reduce((n, w) => n + w.alerts.length, 0);
  b.hidden = !WATCH.list.length;
  b.textContent = `watching ${WATCH.list.length} hypothes${WATCH.list.length === 1 ? "is" : "es"}${alerts ? ` · ${alerts} could break ${WATCH.list.length === 1 ? "it" : "them"}` : ""}`;
  b.classList.toggle("alert", alerts > 0);
}
async function watchesCheck() {
  if (STATIC || WATCH.checking || !WATCH.list.length || Date.now() - WATCH.last < 20000) return;
  WATCH.checking = true; WATCH.last = Date.now();
  try {
    const r = await api("/v1/mayank/watches/check", { method: "POST" });
    const rt = (r.retractions && r.retractions.alerts) || [];
    if (rt.length) toast(`A paper your notes cite has a new notice (${RETRACT_WORD[rt[0].status] || rt[0].status}): “${trunc(rt[0].title || rt[0].doi, 70)}”. Open “watching” to see which notes cite it.`, 12000);
    if (r.alerts.length) toast(`${r.alerts.length} new ${r.alerts.every(a => a.paper) ? "paper" : "record"}${r.alerts.length === 1 ? "" : "s"} could break a hypothesis you are watching: “${trunc(r.alerts[0].hypothesis, 60)}”. Open “watching” to read ${r.alerts.length === 1 ? "it" : "them"}.`, 9000);
    // A reply that could not be read decides nothing: said once (not at every check), and those come back next time.
    const unknown = (r.watches || []).reduce((s, w) => s + (w.unknown || 0), 0) + (r.unknown_papers || 0);
    if (unknown && !WATCH.unknownSaid && !r.alerts.length) toast(`${unknown} new item${unknown === 1 ? "" : "s"} could not be checked: the model's reply could not be read. The next check tries again.`, 7000);
    WATCH.unknownSaid = unknown > 0;
  } catch (_) { /* a watch that cannot run now runs at the next check */ }
  WATCH.checking = false; watchesChip();
}
// Rating an alert (useful / already knew / noise) is how anyone learns whether the watch is worth reading: it stays
// on this computer, and `alter research report` counts it. Pressing the chosen one again takes it back.
const FEEDBACK = [["useful", "useful"], ["knew", "already knew"], ["noise", "noise"]];
// The decision an alert led to: keep the hypothesis, or revise its wording, with the reasons (kept on this computer,
// and as a note of yours, so a later objection they respond to is shown with them).
function decideBlock(wid, a) {
  if (a.decision) return `<div class="rec decided">${a.decision.decision === "revise" ? `You revised it to “${esc(trunc(a.decision.to || "", 160))}”` : "You kept it"}, because ${esc(trunc(a.decision.why, 240))}</div>`;
  return `<details class="decide"><summary>record your decision</summary><textarea data-why rows="2" placeholder="why: what you concluded, and on what grounds" aria-label="why"></textarea><input data-to placeholder="the new wording, to revise it" aria-label="the new wording"><button data-decide="retain" data-w="${esc(wid)}" data-n="${esc(a.note)}">keep the hypothesis</button> <button data-decide="revise" data-w="${esc(wid)}" data-n="${esc(a.note)}">revise it</button></details>`;
}
function historyBlock(w) {
  const h = w.history || [];
  if (!h.length) return "";
  return `<details class="history"><summary>${h.length} decision${h.length === 1 ? "" : "s"} on this hypothesis</summary><ol>${h.map(e => `<li><span class="rec">${esc(when(e.at))}</span> ${e.decision === "revise" ? `revised from “${esc(trunc(e.hypothesis, 120))}”` : "kept it"}, because ${esc(trunc(e.why, 200))}</li>`).join("")}</ol></details>`;
}
function fbButtons(wid, a) {
  const cur = a.feedback && a.feedback.verdict;
  return `<span class="fb" role="group" aria-label="rate this alert">${FEEDBACK.map(([v, label]) =>
    `<button class="fbb${cur === v ? " on" : ""}" data-fb="${v}" data-w="${esc(wid)}" data-n="${esc(a.note)}" aria-pressed="${cur === v}">${label}</button>`).join("")}</span>`;
}
// Is a paper your notes cite still standing? Retractions, expressions of concern and corrections, from Crossref
// (only the DOIs your notes cite go there, after you turn it on). Shown at the top of the watching panel.
const RETRACT_WORD = { retracted: "retracted", concern: "expression of concern", corrected: "corrected" };
async function retractBlock() {
  const el = $("#retract");
  if (!el) return;
  let k;
  try { k = await api("/v1/mayank/retractions"); } catch (_) { el.innerHTML = `<p class="rec">Could not read the retraction check.</p>`; return; }
  const papers = k.papers.map(p => `<li class="live"><div class="bt"><b>${esc(RETRACT_WORD[p.status] || p.status)}</b><span class="st ${p.status === "retracted" ? "strong" : "moderate"}">${esc((p.notices[0] || {}).date || "")}</span></div><div class="bn">${esc(trunc(p.title || p.doi, 200))}</div><a class="rec" href="https://doi.org/${encodeURIComponent(p.doi).replace(/%2F/g, "/")}" target="_blank" rel="noopener noreferrer">${esc(p.doi)}</a></li>`).join("");
  el.innerHTML = k.on
    ? `<p class="rec">Papers your notes cite: ${k.checked} checked with Crossref${k.last ? ` (${esc(when(k.last))})` : ""}. ${k.papers.length ? "These have a notice:" : "None retracted or corrected."}</p>${papers ? `<ol class="threats">${papers}</ol>` : ""}<button id="retract-check">check them now</button> <button id="retract-off">stop checking</button>`
    : `<p class="rec">Is a paper your notes cite retracted or corrected? MAYANK can check the DOIs your notes and PDFs cite with Crossref, about once a day. Only the DOIs go there.</p><button id="retract-on">check the papers my notes cite</button>`;
  const go = async (b, fn) => { b.disabled = true; try { await fn(); } catch (err) { toast(err.message, 6000); } retractBlock(); };
  if ($("#retract-on")) $("#retract-on").onclick = e => go(e.target, async () => { await api("/v1/mayank/retractions", { method: "POST", body: { on: true } }); await api("/v1/mayank/retractions/check?force=true", { method: "POST" }); });
  if ($("#retract-check")) $("#retract-check").onclick = e => go(e.target, () => api("/v1/mayank/retractions/check?force=true", { method: "POST" }));
  if ($("#retract-off")) $("#retract-off").onclick = e => go(e.target, () => api("/v1/mayank/retractions", { method: "POST", body: { on: false } }));
}
// The digest's headline: what the watches did since the last `alter research digest` (a look here does not reset it).
async function digestLine() {
  const el = $("#digest");
  if (!el) return;
  try { const d = await api("/v1/mayank/digest"); el.textContent = `${d.headline}${d.since ? ` since ${when(d.since)}` : ""}.`; }
  catch (_) { el.remove(); }
}
function showWatches() {
  if (HOME.open) homeOpen(false);
  const rows = WATCH.list.map(w => `<li><h4>${esc(w.hypothesis)}</h4><p class="rec">since ${esc(when(w.created))} · ${w.checked} new record${w.checked === 1 ? "" : "s"} checked · ${esc(w.model || "")}`
    + `${w.answered.length ? ` · ${w.answered.length} raised and already answered by your notes` : ""}</p>`
    + (w.papers && w.papers.on ? `<p class="rec">Also new papers (OpenAlex), searched as: ${w.papers.queries.map(q => `“${esc(q)}”`).join(", ")}. Only these searches go to OpenAlex. ${w.papers.checked || 0} papers checked.${w.papers.problem ? ` ${esc(w.papers.problem)}.` : ""}</p>` : "")
    + (w.alerts.length ? `<ol class="threats">${w.alerts.slice().reverse().map(a => `<li class="live"><div class="bt"><b>${a.paper ? "a new paper · " : ""}${esc(BREAK_TYPE[a.type] || a.type)}</b><span class="st ${esc(a.strength)}">${esc(a.strength)}</span></div><div class="bn">${esc(trunc(demoless(a.text), 260))}${a.source && a.source !== "user" ? ` <span class="src">${esc(demoless(a.source))}</span>` : ""}</div><div class="bw">${esc(a.why)}</div>${a.addressed_by ? addressedLine(a.addressed_text) : ""}${a.url && /^https:\/\//.test(a.url) ? `<a class="rec" href="${esc(a.url)}" target="_blank" rel="noopener noreferrer">read the paper</a> · ` : ""}<span class="rec">${esc(when(a.at))}</span>${STATIC ? "" : fbButtons(w.id, a)}${STATIC ? "" : decideBlock(w.id, a)}</li>`).join("")}</ol>` : `<p class="rec">Nothing new could break it yet.</p>`)
    + historyBlock(w)
    + (w.papers && w.papers.on ? `<button data-papers-off="${esc(w.id)}">stop watching papers</button> ` : `<button data-papers="${esc(w.id)}">also watch new papers</button> `)
    + `<button data-stop="${esc(w.id)}">stop watching</button></li>`).join("");
  breaksPanel(`<span class="caps">watching</span><h3>Your hypotheses, under watch</h3><p class="rec">New records are checked against each one when this page opens and after records arrive, not continuously: only new records cost a model call.</p>${STATIC ? "" : `<p class="rec" id="digest"></p><div id="retract"></div>`}<ol class="watches">${rows}</ol>`);
  if (!STATIC) { retractBlock(); digestLine(); }
  $("#breaks").querySelectorAll("button[data-papers], button[data-papers-off]").forEach(b => b.onclick = async () => {
    const id = b.dataset.papers || b.dataset.papersOff, on = !!b.dataset.papers;
    b.disabled = true; b.textContent = on ? "writing the searches…" : "stopping…";
    try { await api(`/v1/mayank/watches/${encodeURIComponent(id)}/papers`, { method: "POST", body: { on } }); await watchesChip(); showWatches(); if (on) { WATCH.last = 0; watchesCheck(); } }
    catch (err) { b.disabled = false; toast(err.message, 6000); }
  });
  $("#breaks").querySelectorAll("button[data-fb]").forEach(b => b.onclick = async () => {
    const on = b.classList.contains("on"), verdict = on ? "clear" : b.dataset.fb;
    b.disabled = true;
    try { await api(`/v1/mayank/watches/${encodeURIComponent(b.dataset.w)}/alerts/${encodeURIComponent(b.dataset.n)}/feedback`, { method: "POST", body: { verdict } }); await watchesChip(); showWatches(); }
    catch (err) { b.disabled = false; toast(err.message, 6000); }
  });
  $("#breaks").querySelectorAll("button[data-decide]").forEach(b => b.onclick = async () => {
    const box = b.closest("details"), why = box.querySelector("[data-why]").value.trim(), to = box.querySelector("[data-to]").value.trim();
    if (!why) { toast("Say why: the reasons are what the decision keeps.", 5000); return; }
    if (b.dataset.decide === "revise" && !to) { toast("Write the new wording to revise it.", 5000); return; }
    b.disabled = true;
    try { await api(`/v1/mayank/watches/${encodeURIComponent(b.dataset.w)}/alerts/${encodeURIComponent(b.dataset.n)}/decision`, { method: "POST", body: { decision: b.dataset.decide, why, ...(b.dataset.decide === "revise" ? { to } : {}) } }); await watchesChip(); showWatches(); }
    catch (err) { b.disabled = false; toast(err.message, 6000); }
  });
  $("#breaks").querySelectorAll("button[data-stop]").forEach(b => b.onclick = async () => {
    try { await api(`/v1/mayank/watches/${encodeURIComponent(b.dataset.stop)}/stop`, { method: "POST" }); await watchesChip(); showWatches(); }
    catch (err) { toast(err.message, 6000); }
  });
}

// Run: what the chosen mode does with the box. Empty, on the demonstration, it opens the recorded test.
function homeRun(intent = HOME.intent, text = $("#home-in").value) {
  text = (text || "").trim();
  if (!text && STATIC && intent === "test" && STATIC.invalidate) { homeOpen(false); if (GATHER.on) putBack(); return testHypothesis(RECORDED_EXAMPLE, { typed: false }); }
  if (!text) { homeIntent(intent); $("#home-does").textContent = "Write it in the box first, then press Run."; $("#home-in").focus(); return; }
  return homeGo(intent, text);
}
// The public demonstration's front door is drawn at once: the card does not wait for the field and the body's points
// to arrive (about 1.5 MB). A Run pressed before they have is kept, and done as soon as the field is ready (start).
function homeEarly() {
  if (!STATIC || PRIVATE || HOME.open || ["#demo", "#try", "#test"].includes(location.hash)) return;
  HOME.open = true;
  $("#home").classList.add("show"); document.body.classList.add("home");
  const ready = $("#home-ready"); ready.classList.add("demo");
  ready.querySelector("span").textContent = "Demonstration · made-up records, nothing here is yours";
  $("#home-mem").textContent = "This demonstration runs in your browser and keeps nothing.";
  homeIntent(HOME.intent);
  const inp = $("#home-in");
  const keep = () => {
    if (S.model) return false;
    HOME.pending = { intent: HOME.intent, text: inp.value };
    $("#home-does").textContent = "Opening it as soon as the field has loaded…";
    return true;
  };
  $("#home-run").onclick = keep;
  inp.addEventListener("keydown", e => { if (e.key === "Enter" && keep()) { e.preventDefault(); e.stopImmediatePropagation(); } });
  $("#home").querySelectorAll(".intents button").forEach(b => { b.onclick = () => homeIntent(b.dataset.intent); });
  inp.focus();
}
async function homeGo(intent, text) {
  text = (text || "").trim();
  if (!text) { homeIntent(intent); $("#home-in").focus(); return; }
  clearTimeout(HOME.timer);
  homeOpen(false);
  if (intent === "test") { if (GATHER.on) putBack(); return testHypothesis(text); }
  breaksPanel(null);
  const words = STATIC ? " (by their words: this demonstration has no embedder)" : "";
  let res;
  try { res = await homeSearch(text); } catch (err) { intentStrip({ intent, text, steps: [{ text: err.message }] }); return; }
  if (!res) return;
  if (GATHER.on && intent !== "explore") putBack();        // only an exploration holds the field gathered
  if (res.none && intent !== "build") {                    // nothing here is about it: say so, and light, gather and open nothing
    if (GATHER.on) putBack();
    S.search = new Map(); updateState(); select(-1);
    const ask = !STATIC && QUESTION.test(text);
    intentStrip({ intent, text, steps: [
      { text: `Nothing your records hold is about this yet: none shares a word with it that says what it is about${STATIC ? "" : ", or comes close to it in meaning"}.` },
      { text: STATIC ? "These are one made-up person's records: ▶ demo shows what they hold." : "What you keep about it from now on will gather here when you explore it again.", note: true }],
      acts: ask ? [{ label: `ask MAYANK (${MODEL_CALL()})`, go: () => askMayank(text) }] : [] });
    return;
  }
  const lit = S.search.size, top = res.found[0];
  if (intent === "build") {
    if (STATIC) {
      const L = STATIC.links || {};
      intentStrip({ intent, text, steps: [
        { text: "Building runs on your own computer, with ALTER behind it: it plans the work, asks you before anything is done, and stops at its budget." },
        { text: "This demonstration cannot run anything, so nothing was started." },
        { text: lit ? `Meanwhile, the ${lit} records closest to it are lit${words}.` : "Nothing in these made-up records is close to it.", note: true }],
        acts: L.install ? [{ label: "how to install ALTER", go: () => window.open(L.install, "_blank", "noopener") }] : [] });
      return;
    }
    homeBuild(text, S.selected >= 0 ? S.model.entities[S.selected] : null);
    return;
  }
  if (!top) {
    intentStrip({ intent, text, steps: [{ text: `Nothing in ${STATIC ? "these made-up records" : "your records"} is close to it yet${words}.` },
      { text: STATIC ? "Try a word from the field: trees, the plan, the council." : "Write it down as a note, and MAYANK will place it among the rest.", note: true }] });
    return;
  }
  if (intent === "challenge") {
    const b = res.found.find(x => beliefOf(x.i) && beliefOf(x.i).effective != null);
    if (!b) {
      intentStrip({ intent, text, steps: [{ text: `None of the ${lit} records closest to it is a belief with a confidence to test${words}.` },
        { text: "Exploring it instead: the closest is selected.", note: true }] });
      select(top.i, { fly: true });
      return;
    }
    const e = S.model.entities[b.i], pct = Math.round(100 * beliefOf(b.i).effective);
    if (STATIC) {
      intentStrip({ intent, text, steps: [
        { text: `The belief closest to it here: “${trunc(e.label, 90)}”, ${pct}% sure.` },
        { text: "What if a strong fact went against it? Everything that rests on it moves, as ALTER's own rule says it should. Nothing is saved." }],
        think: "Before you look: what would it take to change your mind?" });
      tryWhatIf(e.id, "contradicts", "strong");
      return;
    }
    select(b.i, { fly: true });
    intentStrip({ intent, text, steps: [
      { text: `The belief of yours closest to it: “${trunc(e.label, 90)}”, ${pct}% sure. What rests on it is lit.` }],
      think: "Before MAYANK argues: what would it take to change your mind?",
      acts: [{ label: `argue against it (${MODEL_CALL()})`, go: () => challengeClaim(e.label) }] });
    return;
  }
  const gathered = gatherAround(res.found);              // explore: the field comes to the thought
  const open = !(gathered && SMALL);                     // a phone keeps its screen for the gathering: a tap opens one
  if (open) select(top.i, { fly: !gathered }); else select(-1);
  const ask = !STATIC && QUESTION.test(text);
  intentStrip({ intent, text, steps: [
    gathered ? { gathered: true, text: `The ${gathered} records closest to it have gathered around it: the closer a record is to your thought, the nearer the centre it sits${words}. The rest of the field has stepped back.` }
      : { text: `The ${lit} record${lit === 1 ? "" : "s"} closest to it ${lit === 1 ? "is" : "are"} lit, brighter and larger the closer${words}.` },
    { text: open ? `The closest, “${trunc(S.model.entities[top.i].label, 90)}”, is open: what it is, and what it rests on.`
      : `The closest, “${trunc(S.model.entities[top.i].label, 90)}”, is nearest the centre: tap it to see what it is.` },
    ...(gathered ? [{ text: gatherSummary([...S.pulled.keys()]) }] : [])],
    acts: ask ? [{ label: `ask MAYANK (${MODEL_CALL()})`, go: () => askMayank(text) }] : [] });
  gatherFrame();                                         // after the strip and the panel have taken their places
  if (gathered) hintOnce("gather", "The nearer the centre, and the brighter and larger, the closer a point is to your thought. Click any of them to see what it is.");
  else hintOnce("explore", "The brighter and larger a point, the closer it is to your thought. Click any of them to see what it is.");
}
function homeWire() {
  const inp = $("#home-in");
  inp.addEventListener("input", homeLive);
  inp.addEventListener("keydown", e => {
    if (e.key === "Enter") { e.preventDefault(); homeRun(HOME.intent, inp.value); }
    else if (e.key === "Escape") { e.preventDefault(); homeOpen(false); }
    e.stopPropagation();                                // typing a thought is not a keyboard shortcut
  });
  $("#home").addEventListener("keydown", homeTrap, true);   // capture: the thought box stops its keys from rising
  $("#home").querySelectorAll(".intents button").forEach(b => { b.onclick = () => homeGo(b.dataset.intent, inp.value); });
  $("#home-run").onclick = () => homeRun();
  $("#home-story").onclick = () => { homeOpen(false); startStory(); };
  const again = () => { if (!HOME.open) homeOpen(true, { asked: true }); };
  $("#homebtn").onclick = again;
  $("#homebtn").addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); again(); } });
  canvas.addEventListener("pointerdown", () => { if (HOME.open) homeOpen(false); });   // the field itself: the person goes in
  // While the home is open every typed character is the thought, wherever the focus is: a letter is never a shortcut
  // there (a thought that starts with c would otherwise open the camera, one with h the gesture tour).
  document.addEventListener("keydown", e => {
    if (!HOME.open || e.metaKey || e.ctrlKey || e.altKey || document.activeElement === inp) return;
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); homeOpen(false); return; }
    if (e.key.length !== 1 || document.activeElement?.closest?.("#home .intents")) return;   // Tab, arrows, a focused intent button
    e.preventDefault(); e.stopPropagation();
    inp.focus(); inp.value += e.key; homeLive();
  }, true);
}

// for automated checks (and the curious): read-only views plus the same actions as the keys
window.__mayank = {
  ready: false,
  get fps() { return S.fps; }, get form() { return S.form; }, get story() { return story ? story.i : null; }, get storyWhatIf() { return !!(story && story.whatIf); }, get spotlight() { return S.spot ? { n: S.spot.size, k: S.spotK } : null; },
  get storyPlan() { const P = story && story.plan; return P ? { root: P.root, spine: P.spine.slice(), ids: P.ids.slice(), moved: P.moved, flipped: P.flipped, depth: P.depth } : null; }, startStory, stopStory,
  get tryWhatIf() { const P = TRY.on && TRY.on.P; return P ? { root: P.root, direction: P.direction, strength: P.strength, ids: P.ids.slice(), moved: P.moved, flipped: P.flipped, depth: P.depth } : null; },
  tryIt: (id, direction = "contradicts", strength = "strong") => tryWhatIf(id, direction, strength), tryRestore: () => tryRestore(true), startTry,
  get ghosts() { return { held: S.ghosts.size, drawn: R.ghostPts ? R.ghostPts.count : 0 }; }, get selected() { return S.selected >= 0 ? S.model.entities[S.selected].id : null; },
  get counts() { return { entities: S.model?.entities.length || 0, links: S.model?.links.length || 0, substrate: N_SUB }; },
  get places() { return placesAll(); }, keepPlace, goPlace,   // places
  get adapt() { return { form: localGet("mayank.form", ""), signals: +localGet("mayank.adapt.architect", "0") || 0, asked: localGet("mayank.adapt.asked", "") }; }, architectSignal,   // adaptive
  get replay() { return { bid: REPLAY.bid, k: REPLAY.k, playing: !!REPLAY.timer }; },   // replay
  get weeks() { return S.model ? weeksOf(S.model).map(w => ({ key: w.key, n: w.n, doing: w.doing, about: w.about, fresh: w.fresh, notable: w.notable.map(i => S.model.entities[i].id) })) : []; }, toggleWeeks,   // week by week
  get gather() { return { on: GATHER.on, n: GATHER.n, centre: GATHER.centre, own: !!GATHER.spot && S.spot === GATHER.spot,   // gather
                         spot: GATHER.spot ? [...GATHER.spot].map(i => S.model.entities[i]?.id) : null }; },
  get subLight() { return R.subLight; },   // the form's structure: dims while gathered
  get zoom() { return LAB.zoom || "far"; }, get deepLabels() { const shown = LAB.prev || new Set(); return (LAB.deep || []).filter(d => shown.has(d.key)).map(d => ({ id: d.id, deep: d.deep })); },   // cognitive zoom
  get events() { return S.lastEvents.slice(); }, get morphing() { return R.morphing; }, get drawMs() { return R.drawMs; },
  setForm, select: id => select(S.model.byId.get(id) ?? -1, { fly: true }),
  screenOf: id => { const i = S.model.byId.get(id); return i == null ? null : R.toScreen(R.entityPos(i)); },
  search: v => { q.value = v; return runSearch(v); }, activation: id => S.act[S.model.byId.get(id)] || 0,
  pulled: () => [...S.pulled.keys()].map(i => S.model.entities[i].id),
  ask: (text, opts) => askMayank(text, opts), assess: id => startAssessment(S.model.entities[S.model.byId.get(id)]),
  get amplify() { return ampOn(); }, get undo() { return UNDO.map(u => u.label); }, undoLast,
  get assessment() { return A ? { q: A.item.q, answer: A.item.answer, kind: A.item.kind, d: A.d, n: A.n, right: A.right, conf: A.conf } : null; },
  belief: id => { const i = S.model.byId.get(id); return i == null ? null : S.model.entities[i].meta.belief || null; },
  get propagation() { return PROP.log ? { ...PROP.log, active: !!PROP.run } : null; },
  get pulsesOnScreen() { return R.pulsePts ? R.pulsePts.count : 0; },
  worldOf: id => { const i = S.model.byId.get(id); return i == null ? null : R.entityPos(i); },
  toggleCalibration, get calibrationOpen() { return $("#calib").classList.contains("show"); },
  toggleKernel, get kernel() { const run = KER.runs.get(KER.current); return KER.open ? { open: true, cursor: KER.cursor, current: KER.current,
    lit: run ? [...run.agents.entries()].filter(([, a]) => a.state === "done").map(([n]) => n) : [], runs: (KER.data && KER.data.runs || []).length } : { open: false }; },
  get reducedMotion() { return REDUCED.matches; },
  get highlighted() { return [...S.search.keys()].map(i => S.model.entities[i].id); },
  get lens() { return LENS.on ? { k: LENS.on.k, n: LENS.on.n, x: LENS.on.x, y: LENS.on.y } : null; },
  get xr() { return { hands: XR.hands, immersive: R.immersive, room: R.showRoom, tour: XR.tour ? TOUR[tourStep((performance.now() - XR.tour.t0) / 1000)].cap : null,
                      handJoints: R.handPts ? R.handPts.count : 0, hovered: S.hovered >= 0 ? S.model.entities[S.hovered].id : null }; },
  setHands, setImmersive, startTour,
  get home() { return { open: HOME.open, intent: HOME.intent, strip: $("#intent").classList.contains("show") ? $("#intent").innerText : null }; },
  homeGo: (intent, text) => homeGo(intent, text), homeOpen: (open = true) => homeOpen(open, { asked: true }),
  get starters() { return [...document.querySelectorAll("#home-starters button")].map(b => b.dataset.s); }, homeStart,
  get timelapse() { return TL.on ? { u: TL.u, now: TL.now, shown: TL.tnum.filter(x => x == null || x <= TL.now).length, playing: TL.playing } : null; },
  timelapseTo: u => setTimelapse(u), toggleTimelapse, toggleTalk, startDebate, startAmbition,
  camera: { inject: f => CAM.hands.process(f), get gestures() { return CAM.hands.gestures.slice(); }, get status() { return CAM.hands.status; },
            get tune() { return { engine: { ...CAM.hands.tune }, gains: handGains(), follow: CAM.hands.follow, head: handsTune().head }; },
            get view() { const c = R.camera; return { theta: c.theta, phi: c.phi, radius: c.radius, target: [...c.target] }; } },
  get voiceState() { return { state: voiceState(), shown: $("#cmd").dataset.voice || "", line: $("#talkline").textContent, sub: $("#talksub").textContent, said: $("#voicestate").textContent }; },
  get talk() { return { on: TALK.on, phase: TALK.phase, armed: !!(TALK.cur && TALK.cur.barge && !TALK.cur.dead), adopted: !!(TALK.cur && TALK.cur.adopted) }; },
  get mic() { return { open: !!MIC.stream, level: S.micLevel, error: MIC.error, live: $("#micstate").classList.contains("show") }; },
  get cognitive() { return S.cog || null; },
  get voice() { if (NV.on) return `natural:${NV.voice}`; const v = pickVoice(); return v ? v.name : null; },   // which voice replies are spoken in
  get voiceLevel() { return NV.level; },
  get embody() { const E = R.embody; return { b: E.b, u: E.u, T: E.T, f: E.f, rate: E.rate, cycles: E.cycles, body: R.humanW, awake: R.awake, amp: E.amp, sec: E.sec.slice() }; },
  holdBreath: u => { R.embody.hold = u; },                         // for screenshots: freeze the breath at a phase (null to release)
  simulate: o => { Object.assign(S, o); },                          // for tests: set the real-signal variables the body reads
  waves: (k, v) => R.pulseWave(k, v),
  view: (theta, phi, radius, target, ms = 0) => R.camera.frame(theta, phi, radius, target, ms),   // for screenshots
  get theta() { return R.camera.theta; },
  get radius() { return R.camera.radius; },
};
// toasts and dialogs: a dialog that opens clears the toast under it; the search results moving makes the toast move
for (const id of ["calib", "weeks", "help", "kernel", "assess", "talknotice"]) {
  const d = document.getElementById(id); if (!d) continue;
  let was = d.classList.contains("show");
  new MutationObserver(() => { const on = d.classList.contains("show"); if (on && !was) toastDismiss(); was = on; }).observe(d, { attributes: true, attributeFilter: ["class"] });
}
new MutationObserver(toastPlace).observe($("#cmdout"), { attributes: true, attributeFilter: ["class"], childList: true });
addEventListener("resize", toastPlace);
// A phone: the thought strip sits at the top and the record's sheet rises from the bottom. A tall strip (a question to
// think about, a button or two) reached down over the sheet's title, so the sheet takes only the room below the strip.
function stripRoom() {
  const st = $("#intent"), strip = st.classList.contains("show") && !HOME.open;
  for (const id of ["inspector", "answer"]) {
    const el = $("#" + id); if (!el) continue;
    el.style.maxHeight = "";
    if (!SMALL || !strip || !el.classList.contains("show")) continue;
    const css = parseFloat(getComputedStyle(el).maxHeight) || Infinity, bottom = parseFloat(getComputedStyle(el).bottom) || 0;
    const room = Math.floor(innerHeight - bottom - (st.offsetTop + st.offsetHeight) - 10);   // offsets: not moved by the strip's rise
    el.style.maxHeight = `${Math.max(120, Math.min(css, room))}px`;
  }
}
for (const id of ["intent", "inspector", "answer"]) {
  const el = document.getElementById(id); if (el) new MutationObserver(stripRoom).observe(el, { attributes: true, attributeFilter: ["class"], childList: id === "intent" });
}
new MutationObserver(stripRoom).observe(document.body, { attributes: true, attributeFilter: ["class"] });   // a what-if's smaller sheet, the home
addEventListener("resize", stripRoom);
// ------------------------------------------------------------------ the five sections
// NOW (what needs the person), MIND (hypotheses, evidence, the record of one), INTENTIONS (objectives the person
// confirmed), AUTHORITY (permissions, approvals, receipts), CAPTURE (what the person gives MAYANK, and what leaves this
// machine). Explore is the field of records and its forms, unchanged. Every list is read from an existing endpoint; where
// there is none, the section says so in one line and shows nothing invented. A record of one hypothesis is read from
// contract mayank/1 (docs/MAYANK_API_V1.md). The recorded demonstration has no server behind it: its sections say so.
const SEC = { open: null, ret: null, seq: 0, mind: null, focusObj: null, records: [] };
const SECTION_IDS = ["now", "mind", "intentions", "authority", "capture"];
const STRENGTH_RANK = { strong: 3, moderate: 2, slight: 1 };
const secBody = name => $("#body-" + name);
const secCall = (path, method = "GET", body) => api(path, { method, body });
const secGap = text => `<p class="gap">${esc(text)}</p>`;
const secMC = () => `<span class="model">(${esc(MODEL_CALL())})</span>`;
// What was measured, said plainly wherever the page says what MAYANK can do (the 22 December 2026 comparison, pre-registered).
const DISCLOSURE = `<p>The hypothesis watch was compared, pre-registered, against ordinary retrieval (RAG) on 14 held-out scenarios × 3 runs.</p>
  <p><b>RAG</b> caught 88% of planted threats and alerted on 18% of already-answered objections, for $0.36.<br><b>The watch</b> caught 91% and alerted on 21%, for $1.03.</p>
  <p>The difference is not significant, so <b>the watch is not better than ordinary retrieval</b>. The full tables and the protocol are in <span class="mono">experiments/watch/RESULTS.md</span>.</p>
  <p class="note">Scenarios are synthetic. Nothing here shows that MAYANK helps a researcher decide better; that has not been measured.</p>`;
function openDisclosure() {
  const el = $("#disclosure");
  el.innerHTML = `<button class="x" id="disc-x" aria-label="Close (Esc)">×</button><span class="caps">pre-registered comparison · 22 December 2026</span><h2 id="disc-h" tabindex="-1">What was measured</h2>${DISCLOSURE}`;
  el.classList.add("show"); $("#disc-x").onclick = closeDisclosure; $("#disc-h").focus();
}
function closeDisclosure() { $("#disclosure").classList.remove("show"); const b = $("#resultbtn"); b && b.focus(); }
function secBadge() {      // never ambiguous: made-up data, or this person's own workspace
  const b = $("#wsbadge");
  if (STATIC) { b.className = "demo"; b.textContent = PRIVATE ? "Private demonstration · made-up data" : "Recorded demonstration · made-up data"; b.title = "Nothing on this page is yours: the records are made up, and nothing here reaches an ALTER."; }
  else { b.className = "workspace"; b.textContent = "Your workspace"; b.title = "This page is reading your own ALTER, on this computer."; }
}
function secOpen(name, { focus = true } = {}) {
  if (!SECTION_IDS.includes(name)) return;
  if (HOME.open) homeOpen(false);
  if (SEC.open === null) SEC.ret = document.activeElement && document.activeElement !== document.body ? document.activeElement : null;
  SEC.open = name;
  $("#workspace").hidden = false;
  for (const id of SECTION_IDS) { $("#sec-" + id).hidden = id !== name; const b = $("#secbtn-" + id); if (id === name) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current"); }
  $("#sec-explore").setAttribute("aria-pressed", "false");
  secRender(name);
  if (focus) $("#h-" + name).focus({ preventScroll: true });
}
function secClose() {
  if (SEC.open === null) return;
  SEC.open = null; SEC.seq++;
  $("#workspace").hidden = true;
  SECTION_IDS.forEach(id => $("#secbtn-" + id).removeAttribute("aria-current"));
  $("#sec-explore").setAttribute("aria-pressed", "true");
  const back = SEC.ret; SEC.ret = null;
  if (back && document.contains(back) && back.focus) back.focus({ preventScroll: true });
}
async function secRender(name) {
  const seq = ++SEC.seq, el = secBody(name);
  el.innerHTML = `<p class="rec" role="status">Reading…</p>`;
  let html;
  try { html = await ({ now: secNow, mind: secMind, intentions: secIntentions, authority: secAuthority, capture: secCapture })[name](); }
  catch (err) { html = `<p class="rec" role="alert">Could not read this: ${esc(err.message)}</p>`; }
  if (seq !== SEC.seq || SEC.open !== name) return;
  el.innerHTML = html;
  secWire(el, name);
}
// every watch and its record (contract mayank/1), read with no model call
async function secRecords() {
  const list = (await secCall("/v1/mayank/watches")).watches || [];
  const recs = await Promise.all(list.map(w => secCall(`/v1/mayank/watches/${encodeURIComponent(w.id)}`).catch(() => null)));
  SEC.records = recs.filter(Boolean);
  return SEC.records;
}
const secDemoNote = what => `<p class="rec">This is the recorded demonstration, on made-up data, with no ALTER behind it, so there is no ${esc(what)} to list. In your own workspace this section reads it. The guided demo (▶ demo) and the recorded test show what a hypothesis record looks like.</p>`;
const secFirstRun = () => `<div class="guide"><h3 style="margin-top:0">Start with one hypothesis</h3>
  <ol><li>Write it down below.</li><li>Test it once, or put it under watch: MAYANK reads your notes for what could prove it wrong ${secMC()}.</li>
  <li>Come back to Mind: the record shows the wording, the assumptions, each objection with the passage it comes from, and your decisions.</li></ol>
  <label for="fr-in" class="caps">Your hypothesis</label>
  <input id="fr-in" autocomplete="off" spellcheck="false" placeholder="A hypothesis you hold…">
  <div class="acts"><button class="primary" data-fr="watch">Put it under watch ${secMC()}</button><button data-fr="test">Test it once ${secMC()}</button></div></div>`;

// ---- NOW: open and reopened objections across the watched hypotheses, strongest first, then beliefs due and approvals waiting
async function secNow() {
  if (STATIC) return secDemoNote("inbox");
  const recs = await secRecords();
  const watched = recs.filter(r => !r.stopped);
  const items = [];
  for (const r of watched) for (const o of r.objections || []) if (o.state === "open" || o.state === "reopened") items.push({ r, o });
  items.sort((a, b) => (STRENGTH_RANK[b.o.strength] || 0) - (STRENGTH_RANK[a.o.strength] || 0) || String(b.o.at || "").localeCompare(String(a.o.at || "")));
  const due = await secCall("/v1/mayank/beliefs/due").catch(() => null);
  const tasks = await secCall("/v1/tasks?status=awaiting_approval").catch(() => null);
  const n = items.length + (due ? due.count : 0) + (tasks ? tasks.length : 0);
  const badge = $("#secn-now"); badge.hidden = !n; badge.textContent = n;
  let h = "";
  if (!watched.length) h += `<p class="rec">Nothing is being watched yet, so no objection can need you.</p>` + secFirstRun();
  else h += `<h3>Objections that need your decision</h3>` + (items.length ? `<ol class="items">${items.map(({ r, o }) => `<li>
      <span class="chip ${esc(o.strength)}">${esc(o.strength || "?")}</span><span class="chip ${o.state === "reopened" ? "reopened" : ""}">${esc(o.state)}</span>
      <blockquote>${esc(trunc(demoless(o.text), 420))}</blockquote>
      <div class="rec">${esc(o.file || o.source || "a note")} · against: ${esc(trunc(r.hypothesis, 140))}</div>
      <div class="acts"><button data-inspect="${esc(r.id)}" data-obj="${esc(o.id)}">inspect</button><button data-decide-open="${esc(o.id)}">decide</button></div>
      <div data-decide-box="${esc(o.id)}">${secDecideForm(r.id, o)}</div></li>`).join("")}</ol>`
      : `<p class="rec">No open or reopened objection across ${watched.length} watched hypothes${watched.length === 1 ? "is" : "es"}. That says only that no test or watch has raised one; it does not say your hypotheses hold.</p>`);
  const mine = [];      // muted only by the person's own earlier reasons: a reason is not evidence, so never hidden
  for (const r of watched) for (const x of r.answered || []) if (x.by_your_reasons) mine.push({ r, x });
  if (mine.length) h += `<h3>Kept quiet only by your own earlier reasons</h3><p class="rec">A reason is not evidence. If one of these should stand, open it again, saying why; nothing is deleted.</p><ul class="items">${mine.map(({ r, x }) => `<li>
      <blockquote>${esc(trunc(demoless(x.text || ""), 300))}</blockquote><div class="rec">against: ${esc(trunc(r.hypothesis, 140))}</div>
      <div class="acts"><input data-reopen-why="${esc(x.note)}" aria-label="Why this should be open again" placeholder="why it should stand" style="max-width:300px"><button data-reopen="${esc(r.id)}" data-note="${esc(x.note)}">open it again</button></div></li>`).join("")}</ul>`;
  h += `<h3>Beliefs due to resolve</h3>` + (due === null ? secGap("Could not read the beliefs due.")
    : due.count ? `<ul class="items">${due.due.map(b => `<li>${esc(trunc(b.label, 200))}<div class="rec">resolve by ${esc(b.resolve_by || "")}</div></li>`).join("")}</ul><div class="acts"><button id="now-due">show them in Explore</button></div>`
      : `<p class="rec">None is due.</p>`);
  h += `<h3>Approvals waiting</h3>` + (tasks === null ? secGap("Could not read the approvals.")
    : tasks.length ? `<ul class="items">${tasks.map(t => `<li><b>${esc(t.tool)}</b> <span class="chip">${esc(t.risk)}</span><div class="rec">${esc(trunc(t.reason || JSON.stringify(t.args), 200))}</div>
        <div class="acts"><button class="primary" data-task="approve" data-id="${esc(t.id)}">approve and run</button><button class="danger" data-task="deny" data-id="${esc(t.id)}">deny</button></div></li>`).join("")}</ul>`
      : `<p class="rec">None is waiting.</p>`);
  return h;
}
function secDecideForm(wid, o) {
  if (o.decision && o.decision.decision) return `<div class="rec">Decided: ${o.decision.decision === "revise" ? `revised to “${esc(trunc(o.decision.to || "", 160))}”` : "kept it"}, because ${esc(trunc(o.decision.why || "", 240))}${o.decision.unless ? ` · would change your mind: ${esc(trunc(o.decision.unless, 200))}` : ""}</div>`;
  return `<details class="decide"><summary>record your decision</summary>
    <label class="rec" for="why-${esc(o.id)}">Why (required): what you concluded, on what grounds</label><textarea id="why-${esc(o.id)}" data-why rows="2"></textarea>
    <label class="rec" for="to-${esc(o.id)}">New wording (only to revise it)</label><input id="to-${esc(o.id)}" data-to>
    <label class="rec" for="unless-${esc(o.id)}">What would change your mind (optional: later notes are checked against it)</label><input id="unless-${esc(o.id)}" data-unless>
    <div class="acts"><button data-decision="retain" data-w="${esc(wid)}" data-o="${esc(o.id)}">keep the hypothesis (retain)</button><button data-decision="revise" data-w="${esc(wid)}" data-o="${esc(o.id)}">revise it</button></div></details>`;
}

function secPrediction(r) {     // the person measured alone: what they expected, and how it went
  const p = r.prediction, o = r.outcome;
  let h = `<h4>What you expected</h4>`;
  if (p) h += `<p class="rec">${p.confidence != null ? `${esc(p.confidence)}% sure it holds` : "no confidence given"}${p.expected ? ` · the threat you expected: “${esc(trunc(p.expected, 200))}” — ${p.matched ? `MAYANK found it too (${esc(p.matched)})` : "not among what MAYANK found"}` : ""} · ${p.before_results ? "given before any result" : "given after results"}</p>`;
  else if (!r.stopped) h += `<div class="acts"><input data-psure placeholder="how sure it holds, 0-100" aria-label="How sure you are it holds, 0 to 100" style="max-width:190px"><input data-pexp placeholder="the threat you expect most" aria-label="The threat you expect most" style="max-width:300px"><button data-predict="${esc(r.id)}">keep (marked after results)</button></div>`;
  else h += `<p class="rec">No prediction was recorded.</p>`;
  if (o) h += `<p class="rec">How it went: it ${esc(o.value)} (${esc(secWhen(o.at))}).</p>`;
  return h;
}

// ---- MIND: the hypotheses, then one record (contract mayank/1)
async function secMind() {
  if (STATIC) return secDemoNote("hypothesis record") + `<p class="rec">Is a paper a note cites retracted? <a href="${esc((STATIC.links || {}).check || "/check.html")}">Open the retraction check</a> (the page checks DOIs you paste; nothing is stored).</p><h3>What was measured</h3>${DISCLOSURE}`;
  const recs = await secRecords();
  if (!recs.length) return `<p class="rec">No hypothesis yet.</p>` + secFirstRun() + secTail();
  let h = `<h3>Hypotheses</h3><ul class="items" aria-label="Hypotheses">${recs.map(r => `<li><button data-open-rec="${esc(r.id)}" aria-pressed="${r.id === SEC.mind}">${esc(trunc(r.hypothesis, 110))}</button>
    <span class="rec">${r.stopped ? "stopped · " : ""}${(r.counts && r.counts.open) || 0} open · ${(r.counts && r.counts.reopened) || 0} reopened · ${(r.counts && r.counts.resolved) || 0} resolved</span></li>`).join("")}</ul>
    <details><summary>add another hypothesis</summary>${secFirstRun()}</details>`;
  const r = recs.find(x => x.id === SEC.mind) || (recs.length === 1 ? recs[0] : null);
  if (r) { SEC.mind = r.id; h += secRecord(r); } else h += `<p class="rec">Choose a hypothesis to see its record.</p>`;
  return h + secTail();
}
const secTail = () => `<h3>Retraction check</h3><div id="retract"><p class="rec">Reading…</p></div><h3>What was measured</h3>${DISCLOSURE}`;
const secWhen = t => (STATIC ? "a made-up date" : when(t));
function secRecord(r) {
  const a = r.assumptions || [], t = r.test;
  let h = `<h3 id="rec-top" tabindex="-1">The record</h3>${r.contract && r.contract !== "mayank/1" ? `<p class="rec" role="alert">This record is contract ${esc(r.contract)}; this page reads mayank/1, so some fields may be missing.</p>` : ""}
    <h4>Wording</h4><p>${esc(r.hypothesis)}</p><p class="rec">watching since ${esc(secWhen(r.created))}${r.stopped ? " · stopped (the record stays)" : ""} · ${r.checked || 0} notes checked · ${r.calls || 0} model calls${r.cost_usd != null ? ` · $${(+r.cost_usd).toFixed(4)}` : ""}${r.method ? ` · new notes checked ${r.method === "two-step" ? "in two steps" : "in one call with your nearest notes"}` : ""}</p>` + secPrediction(r);
  if ((r.versions || []).length > 1) h += `<details><summary>${r.versions.length} versions of the wording</summary><ol class="items">${r.versions.map(v => `<li>${esc(v.wording)}<div class="rec">${esc(secWhen(v.at))}${v.why ? ` · because ${esc(trunc(v.why, 200))}` : ""}</div></li>`).join("")}</ol></details>`;
  h += `<h4>Assumptions</h4>` + (r.assumptions_unknown ? `<p class="rec">The model's reply could not be read, so this list is not "none".</p>` : "")
    + (a.length ? `<ul class="items">${a.map(x => `<li><span class="chip">${esc(x.status)}</span>${esc(x.text)}${x.was ? `<div class="rec">first worded: ${esc(trunc(x.was, 200))}</div>` : ""}
        <div class="acts"><input data-atext aria-label="Corrected wording for this assumption" placeholder="corrected wording" style="max-width:260px">
        ${x.status === "dropped" ? `<button data-assume="restore" data-w="${esc(r.id)}" data-a="${esc(x.id)}">restore</button>`
          : (x.status === "confirmed" ? "" : `<button data-assume="confirm" data-w="${esc(r.id)}" data-a="${esc(x.id)}">confirm</button>`)
            + `<button data-assume="correct" data-w="${esc(r.id)}" data-a="${esc(x.id)}">correct</button><button data-assume="drop" data-w="${esc(r.id)}" data-a="${esc(x.id)}">drop</button>`}</div></li>`).join("")}</ul>`
      : `<p class="rec">None recorded.</p>`)
    + `<div class="acts"><label class="sr" for="add-a">Add an assumption</label><input id="add-a" placeholder="an assumption this hypothesis rests on" style="max-width:420px"><button data-assume-add="${esc(r.id)}">add</button></div>`;
  const live = (r.objections || []);
  h += `<h4>Objections</h4>` + (live.length ? `<ol class="items">${live.map(o => `<li id="obj-${esc(o.id)}"><span class="chip ${esc(o.strength)}">${esc(o.strength || "?")}</span><span class="chip ${o.state === "reopened" ? "reopened" : ""}">${esc(o.state)}</span>${o.origin ? `<span class="chip">${esc(o.origin)}</span>` : ""}
      <blockquote>${esc(trunc(demoless(o.text), 600))}</blockquote>
      <div class="rec">${o.file ? `file: ${esc(o.file)}` : `source: ${esc(o.source || "unknown")}`} · sha256 of the passage: <span class="sha">${esc(o.sha256 || "none recorded")}</span></div>
      <div class="rec">why it threatens: ${esc(trunc(o.why || "", 400))}</div>
      ${o.assumption || o.target ? `<div class="rec">attacks assumption: ${esc(trunc(o.assumption || o.target, 200))}${o.assumption_status ? ` (${esc(o.assumption_status)})` : ""}</div>` : ""}
      ${(o.decisions || []).length > 1 ? `<div class="rec">${o.decisions.length} decisions so far; the latest is shown.</div>` : ""}
      ${secDecideForm(r.id, o)}</li>`).join("")}</ol>` : `<p class="rec">No objection recorded.</p>`);
  if ((r.answered || []).length) h += `<details><summary>${r.answered.length} raised, and already answered by your notes</summary><ul class="items">${r.answered.map(x => `<li>${esc(trunc(x.text, 300))}<div class="rec">answered by ${esc(trunc(x.answered_by || "", 200))}${x.why ? ` · ${esc(trunc(x.why, 200))}` : ""}</div></li>`).join("")}</ul></details>`;
  h += `<h4>Decision history</h4>` + ((r.history || []).length ? `<ol class="items">${r.history.map(e => `<li><span class="rec">${esc(secWhen(e.at))}</span> ${e.decision === "revise" ? `revised${e.to ? ` to “${esc(trunc(e.to, 140))}”` : ""}` : "kept it"} against “${esc(trunc(e.alert_text || "", 140))}”, because ${esc(trunc(e.why || "", 240))}</li>`).join("")}</ol>` : `<p class="rec">No decision yet.</p>`);
  h += `<h4>Supporting notes</h4>` + ((r.support || []).length ? `<ul class="items">${r.support.map(x => `<li><blockquote>${esc(trunc(x.text, 360))}</blockquote><div class="rec">${esc(x.source || x.origin || "")}${x.sha256 ? ` · <span class="sha">${esc(x.sha256)}</span>` : ""}${x.why ? ` · ${esc(trunc(x.why, 200))}` : ""}</div></li>`).join("")}</ul>` : `<p class="rec">The last test read no note as supporting it.</p>`);
  const cnt = v => Array.isArray(v) ? v.length : (v || 0);
  h += `<h4>What the last test could not decide</h4>` + (t ? `<p class="rec">Tested ${esc(secWhen(t.at))} · considered ${cnt(t.considered)}, read ${cnt(t.notes)} notes · ${t.calls || 0} model calls${t.cost_usd != null ? ` · $${(+t.cost_usd).toFixed(4)}` : ""}</p>
      <ul class="items"><li>${cnt(t.unread)} could not be read</li><li>${cnt(t.unjudged)} were not judged</li><li>${cnt(t.unverified)} objections could not be verified against their source</li><li>${cnt(t.uncovered)} not covered</li></ul>` : `<p class="rec">No test has been recorded for this hypothesis.</p>`);
  h += `<div class="acts"><button class="primary" id="mind-retest" data-w="${esc(r.id)}">Test again ${secMC()}</button>${r.stopped ? "" : `<button data-stop-watch="${esc(r.id)}" data-outcome="held">stop: it held</button><button data-stop-watch="${esc(r.id)}" data-outcome="failed">stop: it failed</button><button data-stop-watch="${esc(r.id)}">stop watching</button>`}</div>
    <p class="rec">Test again re-reads your notes with the assumptions as you left them. It sends passages of your notes and the hypothesis to the AI model. Contract ${esc(r.contract || "mayank/1")}.</p>`;
  return h;
}

// ---- INTENTIONS: objectives the person created (projects: objective, success criteria), and their runs
async function secIntentions() {
  if (STATIC) return secDemoNote("objective");
  const projects = await secCall("/v1/projects");
  const h = `<p class="rec">Objectives you confirmed by creating them (a project's objective and success criteria), and the runs started toward them.</p>`;
  if (!projects.length) return h + `<p class="rec">No objective exists yet. Create one from a terminal: <span class="mono">alter goals start</span> (list them with <span class="mono">alter goals list</span>).</p>`;
  const runs = await Promise.all(projects.map(p => secCall(`/v1/projects/${encodeURIComponent(p.id)}/runs`).catch(() => null)));
  const runList = i => (runs[i] && (runs[i].runs || (Array.isArray(runs[i]) ? runs[i] : []))) || [];
  return h + `<ol class="items">${projects.map((p, i) => `<li><h4>${esc(p.name)} <span class="chip">${esc(p.status)}</span></h4><p>${esc(trunc(p.objective, 400))}</p>
    ${p.success_criteria ? `<div class="rec">done when: ${esc(trunc(p.success_criteria, 300))}</div>` : ""}${(p.constraints || []).length ? `<div class="rec">constraints: ${esc(p.constraints.join("; "))}</div>` : ""}
    ${runList(i).length ? `<ul>${runList(i).map(x => `<li class="rec">run: ${esc(trunc(x.objective || x.id, 160))} · ${esc(x.status || "")}</li>`).join("")}</ul>` : `<div class="rec">No run yet.</div>`}</li>`).join("")}</ol>`
    + secGap("Plans and compiled intent have no list endpoint yet, so none is shown here.");
}

// ---- AUTHORITY: the mode and grants, consent, approvals, receipts (the audit chain)
async function secAuthority() {
  if (STATIC) return secDemoNote("permission or receipt");
  const [aut, con, tasks, audit] = await Promise.all([secCall("/v1/autonomy").catch(() => null), secCall("/v1/consent").catch(() => null),
    secCall("/v1/tasks").catch(() => null), secCall("/v1/audit?limit=15").catch(() => null)]);
  let h = `<h3>Autonomy</h3>` + (aut ? `<p>Mode: <span class="chip">${esc(aut.mode)}</span>${aut.halted ? ` <span class="chip strong">stop-all is on: no tool runs</span>` : ""}</p>
    ${(aut.grants || []).length ? `<ul class="items">${aut.grants.map(g => `<li class="rec">${esc(typeof g === "string" ? g : JSON.stringify(g).slice(0, 220))}</li>`).join("")}</ul>` : `<p class="rec">No standing grant.</p>`}
    <div class="acts">${aut.halted ? `<button data-aut="resume">lift stop-all</button>` : `<button class="danger" data-aut="halt">stop all</button>`}<button id="aut-did">what it did</button></div>` : secGap("Could not read the autonomy state."));
  h += `<h3>What you allowed to leave this machine (consent)</h3>` + (con ? (con.length ? `<ul class="items">${con.map(g => `<li><b>${esc(g.provider)}</b> · ${esc(g.purpose)} · up to ${esc(g.max_sensitivity)} <span class="chip">${g.active ? "active" : "revoked"}</span><div class="rec">source: ${esc(g.source)}</div></li>`).join("")}</ul>` : `<p class="rec">You have granted none.</p>`) : secGap("Could not read consent."));
  const wait = (tasks || []).filter(t => t.status === "awaiting_approval"), done = (tasks || []).filter(t => t.status !== "awaiting_approval").slice(-8).reverse();
  h += `<h3>Approvals</h3>` + (tasks ? (wait.length ? `<ul class="items">${wait.map(t => `<li><b>${esc(t.tool)}</b> <span class="chip">${esc(t.risk)}</span><div class="rec">${esc(trunc(t.reason || "", 200))}</div><div class="acts"><button class="primary" data-task="approve" data-id="${esc(t.id)}">approve and run</button><button class="danger" data-task="deny" data-id="${esc(t.id)}">deny</button></div></li>`).join("")}</ul>` : `<p class="rec">Nothing is waiting for you.</p>`) : secGap("Could not read the tasks."));
  h += `<h3>Execution receipts</h3>` + (tasks ? (done.length ? `<ul class="items">${done.map(t => `<li><b>${esc(t.tool)}</b> <span class="chip">${esc(t.status)}</span><div class="rec">${esc(secWhen(t.finished_at || t.updated_at))}${t.duration_ms != null ? ` · ${Math.round(t.duration_ms)} ms` : ""}${t.reason ? ` · ${esc(trunc(t.reason, 160))}` : ""}</div></li>`).join("")}</ul>` : `<p class="rec">No task has run.</p>`) : "")
    + (audit ? `<p class="rec">Audit chain: ${audit.chain_ok ? "verified intact" : `BROKEN at entry ${esc(audit.first_bad_seq)}`} · head <span class="sha">${esc(String(audit.head).slice(0, 16))}…</span> · the latest entries are below.</p>
      <details><summary>latest audit entries</summary><ul class="items">${audit.entries.slice().reverse().map(e => `<li class="rec">#${esc(e.seq)} ${esc(e.event)} · ${esc(secWhen(e.ts))}</li>`).join("")}</ul></details>` : secGap("Could not read the audit chain."));
  return h + secGap("No endpoint lists permissions per tool or a receipt per action as a document: the task list and the audit chain are what exist.");
}

// ---- CAPTURE: talk, speak a search, add a note; each says what leaves the machine
async function secCapture() {
  const [where, models] = STATIC ? ["", ""] : voicePrivacy();
  return `<p class="rec">What you give MAYANK, and where it goes.</p>
    <h3>Talk or speak</h3>
    ${STATIC ? `<p class="rec">The recorded demonstration cannot listen. In your own workspace, the microphone controls are here.</p>` : `<div class="acts"><button id="cap-talk">Talk to MAYANK (K)</button><button id="cap-mic">Speak one search or question (V)</button></div>
    <p class="rec"><b>Leaves this machine:</b> ${esc(where)}</p><p class="rec">${esc(models)}</p>`}
    <h3>Add a note</h3>
    ${STATIC ? `<p class="rec">A note cannot be added here: the recorded demonstration keeps nothing.</p>` : `<label class="rec" for="cap-note">A note to remember (kept as a record)</label><textarea id="cap-note" rows="3"></textarea>
    <div class="acts"><button class="primary" id="cap-save">remember this note</button></div>
    <p class="rec"><b>Leaves this machine:</b> saving a note stores it in your ALTER on this computer; it sends nothing to a model by itself. If you keep a hypothesis under watch, this page then checks a new note against it, which sends the note and the hypothesis to the AI model.</p>`}`;
}

// ---- wiring: the controls of the section that is showing
function secWire(el, name) {
  const again = async () => { await secRender(SEC.open); watchesChip(); };
  const guard = async (b, fn, ok) => { b.disabled = true; try { await fn(); if (ok) toast(ok, 2600); await again(); } catch (err) { b.disabled = false; toast(err.message, 6000); } };
  el.querySelectorAll("[data-fr]").forEach(b => b.onclick = async () => {
    const text = $("#fr-in").value.trim();
    if (!text) { toast("Write the hypothesis first.", 3000); $("#fr-in").focus(); return; }
    if (b.dataset.fr === "test") { secClose(); testHypothesis(text); return; }
    b.disabled = true; b.textContent = "reading your notes…";
    try { const w = await secCall("/v1/mayank/watches", "POST", { hypothesis: text }); SEC.mind = w.id; secOpen("mind"); watchesChip(); }
    catch (err) { b.disabled = false; toast(err.message, 6000); await again(); }
  });
  el.querySelectorAll("[data-open-rec]").forEach(b => b.onclick = async () => { SEC.mind = b.dataset.openRec; await secRender("mind"); const t = $("#rec-top"); if (t) t.focus(); });
  el.querySelectorAll("[data-inspect]").forEach(b => b.onclick = () => { SEC.mind = b.dataset.inspect; SEC.focusObj = b.dataset.obj; secOpen("mind", { focus: false }); });
  if (name === "mind" && SEC.focusObj) {
    const t = document.getElementById("obj-" + SEC.focusObj); SEC.focusObj = null;
    if (t) { t.scrollIntoView({ block: "center" }); const f = t.querySelector("summary, button"); if (f) f.focus({ preventScroll: true }); }
  }
  el.querySelectorAll("[data-decide-open]").forEach(b => b.onclick = () => {
    const d = el.querySelector(`[data-decide-box="${CSS.escape(b.dataset.decideOpen)}"] details`);
    if (d) { d.open = true; d.querySelector("textarea").focus(); }
  });
  el.querySelectorAll("button[data-decision]").forEach(b => b.onclick = () => {
    const box = b.closest("details"), why = box.querySelector("[data-why]").value.trim(), to = box.querySelector("[data-to]").value.trim();
    const unless = box.querySelector("[data-unless]") ? box.querySelector("[data-unless]").value.trim() : "";
    if (!why) { toast("Say why: the reasons are what the decision keeps.", 5000); box.querySelector("[data-why]").focus(); return; }
    if (b.dataset.decision === "revise" && !to) { toast("Write the new wording to revise it.", 5000); box.querySelector("[data-to]").focus(); return; }
    guard(b, () => secCall(`/v1/mayank/watches/${encodeURIComponent(b.dataset.w)}/alerts/${encodeURIComponent(b.dataset.o)}/decision`, "POST",
      { decision: b.dataset.decision, why, ...(b.dataset.decision === "revise" ? { to } : {}), ...(unless ? { unless } : {}) }), "Decision recorded");
  });
  el.querySelectorAll("button[data-assume]").forEach(b => b.onclick = () => {
    const text = b.closest("li").querySelector("[data-atext]").value.trim();
    if (b.dataset.assume === "correct" && !text) { toast("Write the corrected wording first.", 4000); return; }
    guard(b, () => secCall(`/v1/mayank/watches/${encodeURIComponent(b.dataset.w)}/assumptions/${encodeURIComponent(b.dataset.a)}`, "POST",
      { action: b.dataset.assume, ...(b.dataset.assume === "correct" ? { text } : {}) }), "Recorded: " + b.dataset.assume);
  });
  el.querySelectorAll("button[data-assume-add]").forEach(b => b.onclick = () => {
    const text = $("#add-a").value.trim(); if (!text) { toast("Write the assumption first.", 3000); return; }
    guard(b, () => secCall(`/v1/mayank/watches/${encodeURIComponent(b.dataset.assumeAdd)}/assumptions`, "POST", { text }), "Assumption added");
  });
  el.querySelectorAll("button[data-reopen]").forEach(b => b.onclick = () => {
    const box = el.querySelector(`input[data-reopen-why="${CSS.escape(b.dataset.note)}"]`);
    const why = box ? box.value.trim() : "";
    if (!why) { toast("Say why it should stand first.", 3000); return; }
    guard(b, () => secCall(`/v1/mayank/watches/${encodeURIComponent(b.dataset.reopen)}/alerts/${encodeURIComponent(b.dataset.note)}/reopen`, "POST", { why }), "Open again, with your reason");
  });
  if (name === "mind" && $("#retract")) retractBlock();
  const rt = $("#mind-retest");
  if (rt) rt.onclick = () => { rt.textContent = "Testing: reading your notes…"; guard(rt, () => secCall(`/v1/mayank/watches/${encodeURIComponent(rt.dataset.w)}/retest`, "POST"), "Tested again"); };
  el.querySelectorAll("button[data-stop-watch]").forEach(b => b.onclick = () => guard(b, () => secCall(`/v1/mayank/watches/${encodeURIComponent(b.dataset.stopWatch)}/stop`, "POST", b.dataset.outcome ? { outcome: b.dataset.outcome } : {}), b.dataset.outcome ? `Stopped: you said it ${b.dataset.outcome}` : "Stopped watching: the record stays"));
  el.querySelectorAll("button[data-predict]").forEach(b => b.onclick = () => {
    const box = b.closest("div"), sure = box.querySelector("[data-psure]").value.trim(), exp = box.querySelector("[data-pexp]").value.trim();
    const n = sure === "" ? null : Number(sure);
    if (n !== null && !(Number.isInteger(n) && n >= 0 && n <= 100)) { toast("How sure is a whole number from 0 to 100.", 4000); return; }
    if (n === null && !exp) { toast("Give how sure you are, the threat you expect, or both.", 4000); return; }
    guard(b, () => secCall(`/v1/mayank/watches/${encodeURIComponent(b.dataset.predict)}/prediction`, "POST", { ...(n !== null ? { confidence: n } : {}), ...(exp ? { expected: exp } : {}) }), "Kept, marked as after results");
  });
  el.querySelectorAll("button[data-task]").forEach(b => b.onclick = () => guard(b, () => secCall(`/v1/tasks/${encodeURIComponent(b.dataset.id)}/${b.dataset.task}`, "POST"), b.dataset.task === "approve" ? "Approved: ALTER ran it" : "Denied"));
  el.querySelectorAll("button[data-aut]").forEach(b => b.onclick = () => {
    if (b.dataset.aut === "halt" && !confirm("Stop-all: no tool runs until you lift it. Go on?")) return;
    guard(b, () => secCall(`/v1/autonomy/${b.dataset.aut}`, "POST"), b.dataset.aut === "halt" ? "Stop-all is on" : "Stop-all lifted");
  });
  const did = $("#aut-did"); if (did) did.onclick = () => { secClose(); toggleKernel(); };
  const due = $("#now-due"); if (due) due.onclick = () => { secClose(); $("#duebtn").click(); };
  const tk = $("#cap-talk"); if (tk) tk.onclick = () => { secClose(); $("#talkbtn").click(); };
  const mc = $("#cap-mic"); if (mc) mc.onclick = () => { secClose(); $("#mic").click(); };
  const sv = $("#cap-save"); if (sv) sv.onclick = () => {
    const content = $("#cap-note").value.trim(); if (!content) { toast("Write the note first.", 3000); return; }
    sv.disabled = true;
    secCall("/v1/memory", "POST", { content, kind: "fact" }).then(() => { toast("Remembered, on this computer", 3000); $("#cap-note").value = ""; sv.disabled = false; }).catch(err => { sv.disabled = false; toast(err.message, 6000); });
  };
}
function sectionsInit() {
  secBadge();
  $("#sections").querySelectorAll("button[data-sec]").forEach(b => b.onclick = () => (SEC.open === b.dataset.sec ? secClose() : secOpen(b.dataset.sec)));
  $("#sec-explore").onclick = secClose; $("#ws-close").onclick = secClose;
  // keys inside the sections stay there (a letter is not a shortcut here); Escape goes back to Explore
  for (const id of ["workspace", "sections", "disclosure"]) $("#" + id).addEventListener("keydown", e => {
    if (["TEXTAREA", "INPUT", "SELECT"].includes(e.target.tagName) && e.key !== "Escape") return;
    if (e.key === "Escape") { e.preventDefault(); if (id === "disclosure") closeDisclosure(); else secClose(); }
    if (e.key.length === 1 || e.key === "Escape") e.stopPropagation();
  });
  $("#resultbtn").onclick = () => ($("#disclosure").classList.contains("show") ? closeDisclosure() : openDisclosure());
  addEventListener("hashchange", () => { const h = location.hash.replace("#", ""); if (SECTION_IDS.includes(h)) secOpen(h); });
}
// after sign-in (start): a section named in the address opens, and NOW carries the number of objections read, not a guess
function sectionsStart() {
  const h = location.hash.replace("#", ""); if (SECTION_IDS.includes(h)) secOpen(h);
  if (STATIC) return;
  secRecords().then(() => {
    const n = SEC.records.filter(r => !r.stopped).reduce((k, r) => k + (r.objections || []).filter(o => o.state === "open" || o.state === "reopened").length, 0);
    const b = $("#secn-now"); b.hidden = !n; b.textContent = n; b.setAttribute("aria-label", `${n} need you`);
  }).catch(() => {});
}
sectionsInit();
requestAnimationFrame(frame);
homeEarly();
start();
