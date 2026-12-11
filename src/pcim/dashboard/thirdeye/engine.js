// Third Eye: the engine, wired. One frame of tracked hands (exactly what CameraHands.process receives: { t, hands:
// [{ label, score, lm }] }) goes through the layers in order and comes out as what the controller does:
//   signal (HandRoles: who is who, then each hand's state) -> gestures -> intent -> controller(s), targeting inside.
// Several controllers can run on the same frames at once (the lab runs A, B and C side by side; the page runs one).
// Everything is in seconds of the frames' own timestamps: no frame counts, so 15, 30 or 60 frames a second mean the
// same. Pure: no DOM, no clock, no network. Copyright The ALTER authors. Apache-2.0.
import { CameraHands } from "../mayank-hands.js";
import { HandRoles, DEFAULT_SIGNAL, signalConfig } from "./signal.js";
import { GestureClassifier } from "./gestures.js";
import { IntentFilter } from "./intent.js";
import { makeController } from "./controllers.js";

export const VERSION = "third-eye/1";
const identify = CameraHands.prototype.identify;          // the hand engine's own who-is-who

// A person's calibration (the lab page saves it in this browser, under CALIBRATION_KEY) into the layers' settings.
export const CALIBRATION_KEY = "mayank.thirdeye.calibration";
export function calibrationConfig(cal) {
  if (!cal || typeof cal !== "object") return { signal: {}, gestures: {}, dominant: "Right" };
  const num = (v, lo, hi) => (Number.isFinite(+v) ? Math.max(lo, Math.min(hi, +v)) : null);
  const signal = {}, gestures = {};
  const cx = num(cal.rest?.[0], 0, 1), cy = num(cal.rest?.[1], 0, 1.5), r = num(cal.radius, 0.08, 0.6);
  if (cx !== null && cy !== null) signal.zone = { center: [cx, cy], ...(r !== null ? { radius: r } : {}) };
  else if (r !== null) signal.zone = { radius: r };
  const rs = num(cal.restScale, 0.02, 0.6); if (rs !== null) signal.restScale = rs;
  const lo = num(cal.pinch?.closed, 0, 1), hi = num(cal.pinch?.open, 0.2, 2);
  if (lo !== null && hi !== null && hi - lo > 0.15) signal.pinch = { closed: lo, open: hi };
  const sp = num(cal.speed, 0.3, 3); if (sp !== null) gestures.speed = sp;
  const aspect = num(cal.aspect, 0.5, 3); if (aspect !== null) signal.aspect = aspect;
  return { signal, gestures, dominant: cal.hand === "Left" ? "Left" : "Right" };
}

export class ThirdEyeEngine {
  // controllers: "A" | "B" | "C" or an array of them; screen: [W, H] in px; gain: how far the cursor moves for the
  // zone's width (1: the zone's width is the screen's)
  constructor({ controllers = "C", dominant, calibration = null, signal = {}, gestures = {}, intent = {}, controller = {},
                screen = [1280, 800], gain = 1, targets = [] } = {}) {
    const cal = calibrationConfig(calibration);
    this.dominant = dominant || cal.dominant;
    this.sigCfg = signalConfig({ ...signal, ...cal.signal, zone: { ...DEFAULT_SIGNAL.zone, ...(signal.zone || {}), ...(cal.signal.zone || {}) } });
    this.roles = new HandRoles(identify, this.sigCfg, this.dominant);
    this.gestures = new GestureClassifier({ ...gestures, ...cal.gestures }, this.dominant);
    this.intent = new IntentFilter(intent);
    this.names = Array.isArray(controllers) ? controllers : [controllers];
    this.ctl = Object.fromEntries(this.names.map(n => [n, makeController(n, controller)]));
    this.screen = screen; this.gain = gain; this.targets = targets; this.pendingConfirm = false; this.last = null;
  }
  setTargets(list) { this.targets = list || []; }
  confirm() { this.pendingConfirm = true; }                // an explicit confirm (a click, Enter, a spoken "yes")
  reset() { this.roles.reset(); this.gestures.reset(); this.intent.reset(); for (const c of Object.values(this.ctl)) c.reset(); this.last = null; }
  // where on the screen an image point (image widths, isotropic) is: the zone's width spans the screen's, times gain
  toScreen(p) {
    if (!p) return null;
    const z = this.sigCfg.zone, k = this.gain * this.screen[0] / (2 * z.radius);
    return [this.screen[0] / 2 + (p[0] - z.center[0]) * k, this.screen[1] / 2 + (p[1] - z.center[1]) * k];
  }
  process(frame) {
    const t = frame.t;
    const hands = this.roles.update(frame);
    const g = this.gestures.update(t, hands);
    const confirm = this.pendingConfirm || !!frame.confirm; this.pendingConfirm = false;
    const it = this.intent.update({ t, evidence: g.evidence, context: g.context, confirm });
    const dom = hands[this.dominant], live = dom && dom.present ? dom : null;
    const f = { t, hand: live, gestures: g, intent: it, targets: this.targets, confidence: live ? live.confidence : 0,
                cursor: live ? this.toScreen(live.aim) : null, cursorQuick: live ? this.toScreen(aimOfPose(live)) : null,
                cursorRaw: live && live.fresh ? this.toScreen(live.aimRaw) : null };
    const out = {};
    for (const [n, c] of Object.entries(this.ctl)) out[n] = c.step(f);
    return (this.last = { t, version: VERSION, hands, gestures: g, intent: it, controllers: out, controller: out[this.names[0]],
                          cursor: f.cursor, cursorRaw: f.cursorRaw });
  }
}
// the quick (pose-filtered) aim point, for the predictive controller
const aimOfPose = h => { const P = h.pose; return [0.5 * P[5][0] + 0.25 * P[2][0] + 0.25 * P[9][0], 0.5 * P[5][1] + 0.25 * P[2][1] + 0.25 * P[9][1], 0]; };

// The flag: ?thirdeye=1 (or 0), else localStorage["mayank.thirdeye"] = "on". A static build always says off.
export function thirdEyeWanted(search, stored, isStatic) {
  if (isStatic) return false;
  const q = new URLSearchParams(search || "").get("thirdeye");
  if (q === "1") return true;
  if (q === "0") return false;
  return stored === "on";
}
