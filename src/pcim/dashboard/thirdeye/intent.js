// Third Eye, layer 3: intention. A hidden Markov forward filter over what the person means to do:
//   idle (or accidental) · explore · select · manipulate · navigate · execute
// Transitions are continuous-time (a leave rate per state and where it tends to go), so the filter means the same at
// 15, 30 or 60 frames a second. The observation is the gesture layer's evidence, used as soft (virtual) evidence:
// each state has a distribution over which gesture it shows, and the likelihood is that distribution weighed by the
// evidence. A doubtful frame is tempered (likelihood to the power of the confidence), so it barely moves the belief.
//
// Out: the posterior; a committed state with hysteresis (commit above `commit` held for `dwell`, kept until it falls
// below `release`); and, while nothing is sure enough to commit, a reversible PREVIEW of the most likely state.
// "execute" never commits without an explicit confirm event (confirm: true on the frame, or within confirmWindow
// seconds before it); without one it is only ever previewed, marked needsConfirm. One confirm buys one commit.
// Pure: no DOM. Copyright The ALTER authors. Apache-2.0.
import { clamp } from "./signal.js";

export const INTENTS = ["idle", "explore", "select", "manipulate", "navigate", "execute"];
const OBS = ["none", "summon", "capture", "freeze", "spread", "compress", "scrub", "portal", "reset"];

export const DEFAULT_INTENT = Object.freeze({
  // how often each state is left, per second, and where it goes when it is
  leave: { idle: 2, explore: 2.5, select: 3, manipulate: 1.5, navigate: 2, execute: 4 },
  to: {
    idle:       { explore: 0.9, select: 0.03, manipulate: 0.03, navigate: 0.03, execute: 0.01 },
    explore:    { idle: 0.35, select: 0.3, manipulate: 0.1, navigate: 0.2, execute: 0.05 },
    select:     { idle: 0.15, explore: 0.3, manipulate: 0.5, navigate: 0.03, execute: 0.02 },
    manipulate: { idle: 0.15, explore: 0.35, select: 0.3, navigate: 0.1, execute: 0.1 },
    navigate:   { idle: 0.2, explore: 0.5, select: 0.1, manipulate: 0.1, execute: 0.1 },
    execute:    { idle: 0.4, explore: 0.5, select: 0.05, manipulate: 0.03, navigate: 0.02 },
  },
  // what each state shows (rows sum to 1 over none and the eight gestures)
  emit: {
    idle:       { none: 0.94, summon: 0.01, capture: 0.01, freeze: 0.01, spread: 0.005, compress: 0.005, scrub: 0.01, portal: 0.005, reset: 0.005 },
    explore:    { none: 0.72, summon: 0.2, capture: 0.02, freeze: 0.01, spread: 0.01, compress: 0.01, scrub: 0.01, portal: 0.01, reset: 0.01 },
    select:     { none: 0.12, summon: 0.01, capture: 0.82, freeze: 0.01, spread: 0.01, compress: 0.01, scrub: 0.005, portal: 0.005, reset: 0.01 },
    manipulate: { none: 0.1, summon: 0.01, capture: 0.4, freeze: 0.2, spread: 0.13, compress: 0.13, scrub: 0.01, portal: 0.01, reset: 0.01 },
    navigate:   { none: 0.12, summon: 0.01, capture: 0.02, freeze: 0.01, spread: 0.06, compress: 0.06, scrub: 0.35, portal: 0.36, reset: 0.01 },
    execute:    { none: 0.12, summon: 0.01, capture: 0.01, freeze: 0.01, spread: 0.01, compress: 0.01, scrub: 0.01, portal: 0.1, reset: 0.72 },
  },
  commit: 0.6, release: 0.35, dwell: 0.03, preview: 0.25, confirmWindow: 0.6, floor: 1e-4,
  inactive: 0.02,
  engagedIdle: 0.25,             // a hand presented to the camera (the gesture layer's engagement): idle this much less likely                // a hand absent, out of its zone or suspended: every state but idle is this much less likely
});
export const intentConfig = (over = {}) => {
  const out = { ...DEFAULT_INTENT, ...over };
  for (const k of ["leave", "to", "emit"]) if (over[k]) out[k] = { ...DEFAULT_INTENT[k], ...over[k] };
  return out;
};

export class IntentFilter {
  constructor(config = {}) { this.c = intentConfig(config); this.reset(); }
  reset() {
    this.p = Object.fromEntries(INTENTS.map(s => [s, s === "idle" ? 1 : 0]));
    this.committed = "idle"; this.cand = null; this.candSince = null; this.t = null; this.lastConfirm = -Infinity;
  }
  // The soft observation: each gesture's evidence, and "none" for whatever evidence is missing.
  observation(evidence) {
    const w = { none: Math.max(0.02, 1 - Math.max(0, ...OBS.slice(1).map(g => evidence[g] || 0))) };
    for (const g of OBS.slice(1)) w[g] = clamp(evidence[g] || 0);
    const z = Object.values(w).reduce((a, b) => a + b, 0);
    for (const k of OBS) w[k] /= z;
    return w;
  }
  // one step: { t, evidence (gesture layer), context { present, inZone, suspended, confidence }, confirm }
  update({ t, evidence = {}, context = {}, confirm = false }) {
    const c = this.c, dt = this.t === null ? 1 / 30 : Math.max(1e-4, Math.min(0.5, t - this.t)); this.t = t;
    if (confirm) this.lastConfirm = t;
    // predict: stay with probability exp(-leave dt), otherwise move as `to` says
    const prior = Object.fromEntries(INTENTS.map(s => [s, 0]));
    for (const r of INTENTS) {
      const stay = Math.exp(-c.leave[r] * dt), go = 1 - stay, row = c.to[r], tot = Object.values(row).reduce((a, b) => a + b, 0);
      prior[r] += this.p[r] * stay;
      for (const [s, w] of Object.entries(row)) prior[s] += this.p[r] * go * w / tot;
    }
    // update: soft evidence, tempered by confidence; nothing but idle where the hand is not in play
    const q = this.observation(evidence), conf = clamp(context.confidence ?? 1);
    const active = context.present && context.inZone && !context.suspended;
    let z = 0; const post = {};
    for (const s of INTENTS) {
      let L = 0; for (const o of OBS) L += c.emit[s][o] * q[o];
      L = Math.pow(L, conf);
      if (!active && s !== "idle") L *= c.inactive;
      if (active && context.engaged && s === "idle") L *= c.engagedIdle;   // a presented hand is attending, not idle
      post[s] = Math.max(c.floor, prior[s] * L); z += post[s];
    }
    for (const s of INTENTS) post[s] /= z;
    this.p = post;
    // commit with hysteresis; execute only on a confirm
    const events = [], best = INTENTS.reduce((a, b) => (post[b] > post[a] ? b : a), "idle");
    const confirmed = t - this.lastConfirm <= c.confirmWindow;
    const can = s => s !== "execute" || confirmed;
    if (best !== this.committed && post[best] >= c.commit && can(best)) {
      if (this.cand !== best) { this.cand = best; this.candSince = t; }
      if (t - this.candSince >= c.dwell - 1e-9) {
        events.push({ type: "commit", from: this.committed, to: best, t }); this.committed = best; this.cand = null;
        if (best === "execute") this.lastConfirm = -Infinity;     // one confirm, one execute
      }
    } else this.cand = null;
    if (this.committed !== "idle" && post[this.committed] < c.release) {
      const fallback = INTENTS.filter(s => s !== this.committed && can(s)).reduce((a, b) => (post[b] > post[a] ? b : a), "idle");
      const to = post[fallback] >= c.commit ? fallback : "idle";
      events.push({ type: "release", from: this.committed, to, t }); this.committed = to;
    }
    let preview = null;
    if (best !== this.committed && post[best] >= c.preview && (post[best] < c.commit || !can(best)))
      preview = { state: best, p: post[best], needsConfirm: best === "execute" && !confirmed };
    return { t, posterior: { ...post }, committed: this.committed, best, maxP: post[best], preview, events, confirmed };
  }
}
