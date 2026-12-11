// The Third Eye lab page (thirdeye-lab.html): a real camera, through today's camera loading (CameraHands.start: the
// same MediaPipe tracker, loaded the same way), into the Third Eye engine; every layer shown live; a guided
// calibration saved only to this browser; a LIVE false-activation counter and a LIVE capture-to-output latency.
// Nothing here is sent anywhere. Copyright The ALTER authors. Apache-2.0.
import { CameraHands } from "../mayank-hands.js";
import { ThirdEyeEngine, CALIBRATION_KEY } from "./engine.js";
import { GESTURES } from "./gestures.js";
import { INTENTS } from "./intent.js";
import { BONES } from "../mayank-xr.js";

const $ = s => document.querySelector(s);
const store = { get(k) { try { return localStorage.getItem(k); } catch (_) { return null; } }, set(k, v) { try { localStorage.setItem(k, v); } catch (_) {} },
                del(k) { try { localStorage.removeItem(k); } catch (_) {} } };
const loadCal = () => { try { return JSON.parse(store.get(CALIBRATION_KEY) || "null"); } catch (_) { return null; } };
const pct = (a, p) => { if (!a.length) return NaN; const s = [...a].sort((x, y) => x - y); return s[Math.min(s.length - 1, Math.floor(p / 100 * s.length))]; };

const S = { ctl: "C", cal: loadCal(), engine: null, cam: null, last: null, raw: null, idle: { on: false, count: 0, ms: 0, since: null, events: [] },
            lat: [], track: [], capture: null, rec: null, calRun: null };
function build() {
  S.engine = new ThirdEyeEngine({ controllers: ["A", "B", "C"], calibration: S.cal, screen: [640, 480] });
}
build();

// ---------------------------------------------------------------- the camera, through CameraHands' own loading
async function startCamera() {
  const cam = new CameraHands({
    preview: v => { const box = $("#video"); if (v) { box.srcObject = v.srcObject; box.play().catch(() => {}); } else box.srcObject = null; },
    render: () => {}, caption: () => {}, holdEnd: () => {}, lensClose: () => {}, head: () => {}, size: () => [640, 480],
  });
  cam.process = frame => onFrame(frame);           // the camera loop hands every frame to Third Eye instead
  S.cam = cam; $("#status").textContent = "starting the camera…";
  try {
    await cam.start();
    const det = cam.tracker.detectForVideo.bind(cam.tracker);     // how long the tracker itself takes, per frame
    cam.tracker.detectForVideo = (...a) => { const t0 = performance.now(), r = det(...a); S.track.push(performance.now() - t0); if (S.track.length > 300) S.track.shift(); return r; };
    const v = cam.video;
    if (v.requestVideoFrameCallback) {                             // when the browser says the frame was captured
      const on = (now, md) => { S.capture = md.captureTime ?? null; v.requestVideoFrameCallback(on); };
      v.requestVideoFrameCallback(on);
    }
    $("#cam").textContent = "Stop camera"; $("#cam").classList.add("on"); $("#status").textContent = "camera on · show a hand";
  } catch (err) { cam.stop(); S.cam = null; $("#status").textContent = `camera: ${err.message || err}`; }
}
function stopCamera() { if (S.cam) S.cam.stop(); S.cam = null; $("#cam").textContent = "Start camera"; $("#cam").classList.remove("on"); $("#status").textContent = "camera off"; }

// ---------------------------------------------------------------- every frame
function onFrame(frame) {
  const out = S.engine.process(frame), now = performance.now();
  S.last = out; S.raw = frame;
  if (S.capture !== null) { S.lat.push(now - S.capture); if (S.lat.length > 300) S.lat.shift(); }
  if (S.rec) S.rec.push({ t: frame.t, hands: frame.hands.map(({ label, score, lm }) => ({ label, score, lm })) });
  const evs = out.controllers[S.ctl].events.filter(e => e.type === "activate" || e.type === "promote");
  if (S.idle.on) { S.idle.count += evs.length; S.idle.events.push(...evs.map(e => e.action)); }
  if (S.calRun) S.calRun.feed(out);
  draw(out, frame);
}

// ---------------------------------------------------------------- drawing and the panels (a few times a second for text)
const ctx = $("#overlay").getContext("2d");
function draw(out, frame) {
  const W = 640, H = 480; ctx.clearRect(0, 0, W, H);
  for (const h of frame.hands) { ctx.fillStyle = "rgba(255,255,255,.35)"; for (const p of h.lm) ctx.fillRect(p[0] * W - 1.5, p[1] * H - 1.5, 3, 3); }   // raw
  for (const [label, s] of Object.entries(out.hands)) {
    if (!s || !s.present) continue;
    const A = S.engine.sigCfg.aspect, P = s.lm.map(p => [p[0] * W, p[1] * A * H]);
    ctx.strokeStyle = label === S.engine.dominant ? "#86c9cf" : "#e6c29c"; ctx.lineWidth = 2; ctx.beginPath();
    for (const [a, b] of BONES) { ctx.moveTo(...P[a]); ctx.lineTo(...P[b]); }
    ctx.stroke();
  }
  const z = S.engine.sigCfg.zone, A = S.engine.sigCfg.aspect;              // the interaction zone
  ctx.strokeStyle = "rgba(134,201,207,.4)"; ctx.setLineDash([6, 6]); ctx.beginPath();
  ctx.ellipse(z.center[0] * W, z.center[1] * A * H, z.radius * W, z.radius * A * H, 0, 0, 2 * Math.PI); ctx.stroke(); ctx.setLineDash([]);
  const c = out.controllers[S.ctl].cursor;
  if (c) { ctx.fillStyle = out.controllers[S.ctl].active.capture ? "#e6c29c" : "#86c9cf"; ctx.beginPath(); ctx.arc(c[0], c[1], 6, 0, 2 * Math.PI); ctx.fill(); }
}
const bar = (v, active) => `<span class="bar${active ? " active" : ""}"><i style="width:${Math.round(100 * Math.max(0, Math.min(1, v || 0)))}%"></i></span>`;
const kv = (k, html, n = "") => `<span>${k}</span>${html}<span>${n}</span>`;
function panels() {
  const out = S.last;
  // LIVE
  if (S.idle.on && S.idle.since !== null) { S.idle.ms += performance.now() - S.idle.since; S.idle.since = performance.now(); }
  const mins = S.idle.ms / 60000, l50 = pct(S.lat, 50), l95 = pct(S.lat, 95), tr = pct(S.track, 50);
  $("#livekv").innerHTML = [
    kv("false activations", `<b>${S.idle.count}</b>`, S.idle.on ? "counting" : "paused"),
    kv("idle time", `${mins.toFixed(1)} min`, mins > 0 ? `${(S.idle.count / mins * 30).toFixed(1)}/30 min` : ""),
    kv("what fired", `<span class="note">${S.idle.events.slice(-8).join(", ") || "nothing"}</span>`, ""),
    kv("capture → output", Number.isFinite(l50) ? `p50 ${l50.toFixed(0)} ms · p95 ${l95.toFixed(0)} ms` : `<span class="note">the browser does not report capture times</span>`, ""),
    kv("tracker per frame", Number.isFinite(tr) ? `${tr.toFixed(1)} ms (p50)` : "-", ""),
  ].join("");
  if (!out) return;
  const h = out.hands[S.engine.dominant];
  $("#handkv").innerHTML = h && h.present ? [
    kv("present · confidence", bar(h.confidence), h.confidence.toFixed(2)),
    kv("in zone · engaged", `${h.inZone ? "in zone" : "out of zone"}${h.suspended ? " · suspended" : ""} · ${out.gestures.engaged.dominant ? "engaged" : "not engaged"}`, h.zoneDist.toFixed(2)),
    kv("pinch strength", bar(h.pinch, out.gestures.active.capture), h.pinch.toFixed(2)),
    kv("curls (i m r p)", `<span>${h.curl.map(c => c.toFixed(2)).join(" · ")}</span>`, ""),
    kv("palm facing camera", bar((h.facing + 1) / 2), h.facing.toFixed(2)),
    kv("wrist roll", `${(h.roll * 180 / Math.PI).toFixed(0)}°`, h.rollValid ? "" : "n/a"),
    kv("relative depth", `${h.depth.toFixed(2)} (log, − nearer)`, ""),
    kv("speed", `${h.speedHS.toFixed(2)} hand/s`, ""),
    kv("quaternion", `<span class="note">${h.quat.map(v => v.toFixed(2)).join(", ")}</span>`, ""),
  ].join("") : `<span class="note">no ${S.engine.dominant.toLowerCase()} hand</span>`;
  $("#gestkv").innerHTML = GESTURES.map(g => kv(g, bar(out.gestures.evidence[g], out.gestures.active[g]), out.gestures.active[g] ? "ON" : out.controllers[S.ctl].active[g] ? "acting" : "")).join("");
  const it = out.intent;
  $("#intentkv").innerHTML = INTENTS.map(s => kv(s, bar(it.posterior[s], it.committed === s), it.committed === s ? "committed" : it.preview && it.preview.state === s ? "preview" : it.posterior[s].toFixed(2))).join("");
}
setInterval(panels, 200);

// ---------------------------------------------------------------- guided calibration, saved to this browser only
const STEPS = [
  { key: "hand", secs: 2, say: "Raise the hand you point with, open, palm toward the screen." },
  { key: "rest", secs: 3, say: "Hold it where it rests comfortably while you work with the screen." },
  { key: "reach", secs: 5, say: "Move it slowly around the edge of where reaching is still comfortable." },
  { key: "speed", secs: 5, say: "Point at things around the screen, at your normal speed." },
  { key: "pinch", secs: 5, say: "Pinch thumb and index together and apart, a few times." },
];
function calibrate() {
  if (!S.cam) { $("#calstep").textContent = "Start the camera first."; return; }
  const got = { hand: { Right: 0, Left: 0 }, palms: [], scales: [], reach: [], speeds: [], pinch: [] };
  let i = 0, t0 = performance.now();
  S.calRun = { feed(out) {
    const st = STEPS[i]; if (!st) return;
    const dom = got.handPick || "Right", h = out.hands[st.key === "hand" ? (out.hands.Right?.present ? "Right" : "Left") : dom];
    if (st.key === "hand") { for (const k of ["Right", "Left"]) if (out.hands[k] && out.hands[k].present) got.hand[k]++; }
    else if (h && h.present && h.fresh) {
      if (st.key === "rest") { got.palms.push(h.palm); got.scales.push(h.scale); }
      if (st.key === "reach") got.reach.push(h.palm);
      if (st.key === "speed") got.speeds.push(h.speedHS);
      if (st.key === "pinch") got.pinch.push(h.pinchDist);
    }
    const left = st.secs - (performance.now() - t0) / 1000;
    $("#calstep").textContent = `${i + 1}/${STEPS.length} · ${st.say} (${Math.max(0, left).toFixed(1)} s)`;
    if (left <= 0) { if (st.key === "hand") got.handPick = got.hand.Left > got.hand.Right ? "Left" : "Right"; i++; t0 = performance.now(); if (i >= STEPS.length) finish(got); }
  } };
}
function finish(got) {
  S.calRun = null;
  const mean = (a, k) => a.reduce((s, p) => s + p[k], 0) / Math.max(1, a.length);
  const rest = [mean(got.palms, 0), mean(got.palms, 1)];
  const reach = got.reach.map(p => Math.hypot(p[0] - rest[0], p[1] - rest[1]));
  const moving = got.speeds.filter(v => v > 0.5);
  const cal = { version: 1, at: new Date().toISOString().slice(0, 10), hand: got.handPick || "Right", aspect: S.engine.sigCfg.aspect,
    rest: got.palms.length ? rest.map(v => +v.toFixed(4)) : null, restScale: got.scales.length ? +pct(got.scales, 50).toFixed(4) : null,
    radius: reach.length ? +Math.max(0.12, Math.min(0.45, pct(reach, 90) * 1.1)).toFixed(3) : null,
    speed: moving.length ? +Math.max(0.5, Math.min(2, pct(moving, 50) / 2)).toFixed(2) : null,
    pinch: got.pinch.length ? { closed: +(pct(got.pinch, 5) + 0.03).toFixed(3), open: +(pct(got.pinch, 95) * 0.85).toFixed(3) } : null,
    frames: { rest: got.palms.length, reach: reach.length, speed: got.speeds.length, pinch: got.pinch.length } };
  if (cal.pinch && cal.pinch.open - cal.pinch.closed < 0.2) cal.pinch = null;   // too narrow a range to trust
  store.set(CALIBRATION_KEY, JSON.stringify(cal)); S.cal = cal; build(); showCal();
  $("#calstep").textContent = "Saved in this browser. The engine now uses it (MAYANK's ?thirdeye=1 reads the same).";
}
function showCal() { $("#calsaved").textContent = S.cal ? JSON.stringify(S.cal, null, 1) : "no calibration: the defaults"; for (const b of document.querySelectorAll("[data-hand]")) b.classList.toggle("on", (S.cal?.hand || "Right") === b.dataset.hand); }
showCal();

// ---------------------------------------------------------------- controls
$("#cam").onclick = () => (S.cam ? stopCamera() : startCamera());
for (const b of document.querySelectorAll("[data-ctl]")) b.onclick = () => { S.ctl = b.dataset.ctl; for (const x of document.querySelectorAll("[data-ctl]")) x.classList.toggle("on", x === b); };
for (const b of document.querySelectorAll("[data-hand]")) b.onclick = () => { S.cal = { ...(S.cal || { version: 1 }), hand: b.dataset.hand }; store.set(CALIBRATION_KEY, JSON.stringify(S.cal)); build(); showCal(); };
$("#calgo").onclick = calibrate;
$("#calreset").onclick = () => { store.del(CALIBRATION_KEY); S.cal = null; build(); showCal(); };
$("#idle").onclick = () => { S.idle.on = !S.idle.on; S.idle.since = S.idle.on ? performance.now() : null; $("#idle").classList.toggle("on", S.idle.on); };
$("#idlereset").onclick = () => { Object.assign(S.idle, { count: 0, ms: 0, events: [], since: S.idle.on ? performance.now() : null }); };
$("#rec").onclick = () => {
  if (!S.rec) { S.rec = []; $("#rec").textContent = "Stop and save"; $("#rec").classList.add("on"); return; }
  const blob = new Blob([JSON.stringify({ format: "mayank-hands/1", frames: S.rec })], { type: "application/json" });
  const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = `thirdeye-hands-${Date.now()}.json`; a.click();
  S.rec = null; $("#rec").textContent = "Record"; $("#rec").classList.remove("on");
};
window.__thirdeyeLab = { get last() { return S.last; }, inject: f => onFrame(f), get calibration() { return S.cal; } };
