// Third Eye, layer 2: gestures. Each gesture is a temporal classifier: an instantaneous score from the hand states
// (0..1), turned into evidence that only moves as far as the hands are trusted (confidence weighting: a doubtful
// frame barely counts, a missing hand freezes it), then switched with hysteresis (an on threshold above an off
// threshold, each held for a dwell) so nothing flickers.
//
//   summon    an open palm facing the camera, held still for 0.3 s          (one hand)
//   capture   a pinch, held, and its release                                (one hand)
//   freeze    a closed fist, held still                                     (one hand)
//   spread    both hands pinching, moving apart (the normalised rate of change of the distance between them)
//   compress  both hands pinching, moving together
//   scrub     the wrist rolled about the forearm with the hand otherwise still (a temporal scrub)
//   portal    an open palm pushed toward the camera
//   reset     both palms open to the camera, held still for 0.25 s
//
// Bimanual, after Guiard's kinematic chain: the non-dominant hand sets the frame, the dominant hand acts. A dominant
// pinch while the non-dominant hand already holds a pinch is the two-hand hold (spread or compress), not a capture;
// a palm while the other palm is also up is the reset, not a summon. Which hand dominates is configurable.
// Pure: no DOM. Copyright The ALTER authors. Apache-2.0.
import { clamp, ramp, dist2 } from "./signal.js";

export const GESTURES = ["summon", "capture", "freeze", "spread", "compress", "scrub", "portal", "reset"];
export const DEFAULT_GESTURES = Object.freeze({
  tau: 0.012,                    // evidence time constant (s), before confidence weighting
  grace: 0.5,                    // a hand lost this long keeps what it was doing (a held pinch survives a dropout)
  speed: 1,                      // the person's typical speed, from calibration: stillness thresholds scale with it
  summon:   { on: 0.6,  off: 0.35, dwellOn: 0.3,  dwellOff: 0.12 },   // held 0.3 s, by definition
  capture:  { on: 0.6,  off: 0.3,  dwellOn: 0.02, dwellOff: 0.06 },   // a one-frame pinch is never a capture
  freeze:   { on: 0.6,  off: 0.35, dwellOn: 0.03, dwellOff: 0.12 },
  spread:   { on: 0.55, off: 0.2,  dwellOn: 0.02, dwellOff: 0.2 },
  compress: { on: 0.55, off: 0.2,  dwellOn: 0.02, dwellOff: 0.2 },
  scrub:    { on: 0.6,  off: 0.25, dwellOn: 0.02, dwellOff: 0.25 },
  portal:   { on: 0.6,  off: 0.3,  dwellOn: 0.02, dwellOff: 0.25 },
  // engagement: a hand is listened to once it has been presented (in its zone, palm toward the camera, steady) for
  // `presented` seconds; it stays engaged while it is in its zone and not turned away for longer than `away` seconds
  engage: { presented: 0.4, facing: 0.65, speed: 0.8, away: 0.25, awayFacing: 0.5 },
  reset:    { on: 0.6,  off: 0.35, dwellOn: 0.25, dwellOff: 0.12 },   // held a quarter second, by definition
});
export const gestureConfig = (over = {}) => {
  const out = { ...DEFAULT_GESTURES };
  for (const [k, v] of Object.entries(over)) out[k] = v && typeof v === "object" ? { ...DEFAULT_GESTURES[k], ...v } : v;
  return out;
};

// On above `on` for `dwellOn` seconds; off below `off` for `dwellOff` seconds. Between the two it keeps its state.
// All in seconds of the frames' own timestamps, never in frames.
export class Hysteresis {
  constructor({ on, off, dwellOn = 0, dwellOff = 0 }) { Object.assign(this, { on, off, dwellOn, dwellOff }); this.reset(); }
  reset() { this.active = false; this.since = null; }
  // While a dwell is running, a dip that stays between the two thresholds pauses nothing: only falling back past the
  // other threshold starts it again (so a held pose's noise cannot keep restarting its hold).
  update(x, t) {
    const crossing = this.active ? x <= this.off : x >= this.on, holding = this.active ? x < this.on : x > this.off;
    if (!crossing && !(this.since !== null && holding)) { this.since = null; return false; }
    if (this.since === null) this.since = t;
    if (!crossing) return false;
    if (t - this.since >= (this.active ? this.dwellOff : this.dwellOn) - 1e-9) { this.active = !this.active; this.since = null; return true; }
    return false;
  }
}

const usable = h => !!(h && h.present);
const inPlay = h => usable(h) && h.inZone && !h.suspended;
// open: every finger straight (mean curl low, none clearly bent), palm toward the camera
const openPalm = h => ramp(1 - h.openness, 0.18, 0.1) * ramp(h.maxCurl, 0.3, 0.2) * ramp(h.facing, 0.5, 0.8);
const fistOf = h => ramp(h.minCurl, 0.55, 0.75);
const stillOf = (h, s, lo = 1.0, hi = 2.5) => ramp(h.speedHS, hi * s, lo * s) * ramp(Math.abs(h.sizeRate), 1.0, 0.5);

// A short history per hand, for "how much has it rolled / grown over the last fraction of a second".
class History {
  constructor(span = 0.6) { this.span = span; this.q = []; }
  push(t, v) { this.q.push([t, v]); while (this.q.length > 2 && this.q[1][0] <= t - this.span) this.q.shift(); }
  ago(t, dt) { let best = null; for (const e of this.q) { if (e[0] <= t - dt) best = e; else break; } return best ?? this.q[0] ?? null; }
  clear() { this.q = []; }
}

export class GestureClassifier {
  constructor(config = {}, dominant = "Right") {
    this.c = gestureConfig(config); this.dominant = dominant === "Left" ? "Left" : "Right"; this.reset();
  }
  setConfig(config, dominant = this.dominant) { this.c = gestureConfig(config); this.dominant = dominant === "Left" ? "Left" : "Right"; this.reset(); }
  reset() {
    this.h = Object.fromEntries(GESTURES.map(g => [g, new Hysteresis(this.c[g])]));
    this.e = Object.fromEntries(GESTURES.map(g => [g, 0]));
    this.t = null; this.lastSeen = { dom: null, sup: null }; this.two = null; this.supPinchAt = null; this.domPinchAt = null;
    this.hist = { roll: new History(), size: new History(), dom: null };
    this.engage = {}; this.eng = { Right: null, Left: null }; this.curlHist = new History();
  }
  // engagement, per hand: { since (presented), engaged, awayAt }
  engaged(h, t, busy) {
    const c = this.c.engage, E = (this.eng[h ? h.label : "x"] ??= { since: null, engaged: false, awayAt: null });
    if (!h || !inPlay(h)) { E.since = null; E.awayAt = null; E.engaged = false; return false; }
    const presented = h.facing >= c.facing && h.speedHS < c.speed * this.c.speed && h.pinch < 0.4 && h.minCurl < 0.6;
    if (!E.engaged) {
      if (presented) { E.since ??= t; if (t - E.since >= c.presented - 1e-9) { E.engaged = true; E.awayAt = null; } } else E.since = null;
    } else if (h.facing < c.awayFacing && !busy) {
      E.awayAt ??= t; if (t - E.awayAt >= c.away - 1e-9) { E.engaged = false; E.since = null; }
    } else E.awayAt = null;
    return E.engaged;
  }

  // hands: { Right, Left } hand states from signal.js (or null). Returns this frame's scores, evidence, states, events.
  update(t, hands) {
    const dt = this.t === null ? 1 / 30 : Math.max(1e-3, t - this.t); this.t = t;
    const D = hands[this.dominant], S = hands[this.dominant === "Right" ? "Left" : "Right"], c = this.c, sp = c.speed;
    const dom = usable(D) ? D : null, sup = usable(S) ? S : null;
    if (dom) this.lastSeen.dom = t; if (sup) this.lastSeen.sup = t;
    // the hand that acts has changed track (gone and back): its histories start again
    if (dom && (dom.reacquired || this.hist.dom !== dom.label)) { this.hist.roll.clear(); this.hist.size.clear(); this.hist.dom = dom.label; }
    if (dom) { this.hist.roll.push(t, dom.rollValid ? dom.roll : null); this.hist.size.push(t, Math.log(dom.scale)); }
    // pinch onsets, for who led a two-hand hold
    const pinched = h => h && h.pinch > 0.6;
    if (pinched(sup)) this.supPinchAt ??= t; else this.supPinchAt = null;
    if (pinched(dom)) this.domPinchAt ??= t; else this.domPinchAt = null;

    const s = Object.fromEntries(GESTURES.map(g => [g, 0])), detail = {};
    const busy = GESTURES.some(g => this.h[g].active);
    const domEng = this.engaged(dom, t, busy), supEng = this.engaged(sup, t, busy);
    const domIn = !!dom && inPlay(dom) && domEng, supIn = !!sup && inPlay(sup) && supEng;
    if (dom) this.curlHist.push(t, 1 - dom.openness);
    // summon and reset are presentations themselves (an open palm, or two, held to the camera): they need a hand in
    // play, not one already engaged; a summon engages the hand that made it
    const domPlay = !!dom && inPlay(dom), supPlay = !!sup && inPlay(sup);
    if (domPlay) {
      const supPalm = supPlay ? openPalm(sup) : 0;
      s.summon = supPalm > 0.2 ? 0 : openPalm(dom) * stillOf(dom, sp) * (1 - dom.pinch);
    }
    if (domIn) {
      const supLed = supIn && this.supPinchAt !== null && (this.domPinchAt === null || this.supPinchAt < this.domPinchAt);
      s.capture = ramp(dom.pinch, 0.45, 0.85) * (this.h.capture.active || !supLed ? 1 : 0);
      s.freeze = fistOf(dom) * stillOf(dom, sp, 1.5, 3);
      // the wrist's roll over the last 0.4 s, with the hand open-ish (not pinching, not a fist) and not travelling
      const r0 = this.hist.roll.ago(t, 0.4);
      const dr = dom.rollValid && r0 && r0[1] !== null ? dom.roll - r0[1] : 0;
      // ... and the hand keeping its shape: a palm opening toward the camera turns the wrist too, and is not a scrub
      const c0 = this.curlHist.ago(t, 0.4), dc = c0 ? Math.abs(1 - dom.openness - c0[1]) : 0;
      s.scrub = ramp(Math.abs(dr), 0.22, 0.36) * ramp(dom.pinch, 0.5, 0.3) * (1 - fistOf(dom)) * ramp(dom.speedHS, 2.5 * sp, 1.2 * sp) * ramp(dc, 0.15, 0.07);
      if (this.h.scrub.active) detail.scrub = { angle: dom.roll - this.engage.scrub, dir: Math.sign(dom.roll - this.engage.scrub) };
      else detail.scrub = { angle: 0, dir: Math.sign(dr) };
    }
    if (dom && !dom.suspended && dom.zoneDist < 1.1 && (domEng || this.h.portal.active)) {
      // portal: an open palm, nearer by about 9% in the last 0.35 s and still coming (depth leaves the zone's depth gate)
      const z0 = this.hist.size.ago(t, 0.35), dls = z0 ? Math.log(dom.scale) - z0[1] : 0;
      s.portal = ramp(dom.maxCurl, 0.55, 0.3) * ramp(dom.facing, 0.3, 0.6) * ramp(dls, 0.05, 0.09) * ramp(dom.sizeRate, 0.2, 0.5);
      detail.push = { nearer: dls, rate: dom.sizeRate };
    }
    if (domPlay && supPlay) s.reset = openPalm(dom) * openPalm(sup) * stillOf(dom, sp) * stillOf(sup, sp);
    if (s.reset > 0.3) s.summon = 0;
    if (domIn && supIn) {
      // two hands pinching hold the space between them: its log distance's rate of change is the measure
      // measured between the knuckles (the aim points), which a pinch closing does not move
      const engaged = ramp(Math.min(dom.pinch, sup.pinch), 0.5, 0.8), D2 = Math.max(1e-3, dist2(dom.aim, sup.aim));
      if (engaged >= 0.5) {
        const T = this.two;
        if (!T) this.two = { D0: D2, last: Math.log(D2), rate: 0 };
        else { const a = 1 - Math.exp(-dt / 0.03); T.rate += a * ((Math.log(D2) - T.last) / dt - T.rate); T.last = Math.log(D2); }
        const lr = Math.log(D2 / this.two.D0), rate = this.two.rate;
        s.spread = engaged * ramp(lr, 0.015, 0.045) * ramp(rate, 0.1, 0.3);
        s.compress = engaged * ramp(-lr, 0.015, 0.045) * ramp(-rate, 0.1, 0.3);
        detail.two = { ratio: D2 / this.two.D0, rate };
      } else if (!this.two || t - (this.two.lostAt ??= t) > 0.2) this.two = null;    // a moment's doubt keeps the baseline
      if (this.two && engaged >= 0.5) this.two.lostAt = null;
      if (s.spread > 0 || s.compress > 0) s.capture = this.h.capture.active ? s.capture : 0;
    } else this.two = null;

    // evidence: confidence-weighted, so a doubtful frame barely moves it and a missing hand freezes it (for a grace)
    const confOf = g => (["spread", "compress", "reset"].includes(g) ? Math.min(dom ? dom.confidence : 0, sup ? sup.confidence : 0) : dom ? dom.confidence : 0);
    const gone = g => { const need = ["spread", "compress", "reset"].includes(g) ? ["dom", "sup"] : ["dom"];
      return need.some(k => this.lastSeen[k] === null || t - this.lastSeen[k] > c.grace); };
    const k = 1 - Math.exp(-dt / c.tau), events = [], active = {};
    for (const g of GESTURES) {
      const conf = clamp(confOf(g));
      if (gone(g)) this.e[g] = 0;
      else this.e[g] += conf * k * (s[g] - this.e[g]);
      if (this.h[g].update(this.e[g], t)) {
        events.push({ type: this.h[g].active ? "start" : "end", gesture: g, t });
        if (g === "scrub" && this.h[g].active && dom) this.engage.scrub = dom.roll - (dom.rollValid ? 0 : 0);
      }
      active[g] = this.h[g].active;
    }
    if (active.summon && dom && this.eng[dom.label]) this.eng[dom.label].engaged = true;
    if (active.capture) detail.pinch = { strength: dom ? dom.pinch : null, held: true };
    return { t, scores: s, evidence: { ...this.e }, active, events, detail,
             engaged: { dominant: domEng, support: supEng },
             context: { present: !!dom, inZone: !!dom && inPlay(dom), engaged: domEng, suspended: dom ? dom.suspended : false, confidence: dom ? dom.confidence : 0,
                        speedHS: dom ? dom.speedHS : 0, facing: dom ? dom.facing : 0, two: !!(domIn && supIn) } };
  }
}
