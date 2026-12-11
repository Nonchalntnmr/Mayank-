"""Third Eye's north star (src/pcim/dashboard/thirdeye/northstar.js): the whole interaction, from "show me everything
that could invalidate my research hypothesis" to research runs and their real states. Held here, in node:
- the phrase: typed or spoken words route to `invalidators`; anything else is left alone; "my research hypothesis",
  "this" and the like say there are no words to search by;
- the layouts, on what thirdeye_ops.py returns for a freshly seeded demonstration home (no model, no network):
  invalidators on rings where distance is strength (the stronger, the nearer; no number, the outer ring), grouped in
  sectors that do not overlap, paths only through what is placed; two hypotheses brought together with A left, B right,
  agreements between, missing evidence below and the near-even above; a fracture whose parts lie in sectors of their
  own and whose open questions are entities of their own, none on another;
- the state machine: execute is emitted ONLY by "authorise" with the plan's own token, while armed by a separate,
  earlier "confirm" made once the plan has been on screen; never by either alone, never by a gesture alone, never
  after a changed plan, an error, a reset or Stop-all; checked on scripted sequences and on thousands of random ones;
- the gesture router: an unsure capture or two-hand move is a preview until the intent firms up; a capture goes to
  what the hand pointed at before it began to pinch; the engine's execute intent is the reset after both palms are
  held 1.5 s, else the plan's confirm; through the real engine on synthetic hands, nothing ever confirms without a
  confirm event;
- each research run's state has a look of its own;
- the page: the module loads only behind the flag, every hook in mayank-app.js is a no-op without it, a static build
  has none of it, the plan never asks for a model, and the execute route is called from one place only."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from pcim import mayank
from pcim import thirdeye_ops as T

REPO = Path(__file__).resolve().parents[1]
DASH = REPO / "src" / "pcim" / "dashboard"
TE = DASH / "thirdeye"
NS = TE / "northstar.js"
node = pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")


def _copy(tmp_path):
    d = tmp_path / "dash"
    shutil.copytree(TE, d / "thirdeye")
    for f in ("mayank-hands.js", "mayank-xr.js"):
        shutil.copy(DASH / f, d / f)
    (d / "package.json").write_text('{"type": "module"}')
    return d


def _run(tmp_path, script, ok, fixtures=None):
    d = _copy(tmp_path)
    if fixtures:
        (d / "fixtures.json").write_text(json.dumps(fixtures))
    (d / "t.mjs").write_text(PRELUDE + script + f'\nconsole.log("{ok}");\n')
    r = subprocess.run(["node", str(d / "t.mjs")], capture_output=True, text=True, timeout=300, cwd=d)
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]
    assert ok in r.stdout


PRELUDE = r"""
import assert from "node:assert/strict";
import fs from "node:fs";
import * as N from "./thirdeye/northstar.js";
import * as Y from "./thirdeye/synth.js";
import { ThirdEyeEngine } from "./thirdeye/engine.js";
const FX = fs.existsSync("./fixtures.json") ? JSON.parse(fs.readFileSync("./fixtures.json", "utf8")) : null;
const clock = () => { const c = { t: 100, now: () => c.t }; return c; };
const has = (r, k) => r.effects.some(e => e.call === k);
"""

PHRASE = r"""
for (const [text, target, generic] of [
  ["Show me everything that could invalidate my research hypothesis.", "my research hypothesis", true],
  ["show me everything that could invalidate my research hypothesis", "my research hypothesis", true],
  ["What could invalidate canopy cools streets?", "canopy cools streets", false],
  ["what might disprove this", "this", true],
  ["Mayank, what would undermine the thesis chapter?", "the thesis chapter", false],
  ["show me what could invalidate “trees cool at night”", "trees cool at night", false],
  ["Show me everything that could invalidate", "", true],
]) { const p = N.parsePhrase(text); assert.ok(p, text); assert.equal(p.op, "invalidators"); assert.equal(p.target, target, text); assert.equal(p.generic, generic, text); }
for (const text of ["what is my research hypothesis", "show me everything", "invalidate my hypothesis", "could you show me the plan", "",
                    "what could validate my hypothesis", "show me everything that could invalidated"])
  assert.equal(N.parsePhrase(text), null, text);
"""

LAYOUTS = r"""
const { inv, cv, cvx, fr } = FX;
// invalidators: rings where the distance is the strength
{ const L = N.invalidatorsLayout(inv), at = new Map(L.nodes.map(n => [n.id, n]));
  assert.equal(L.nodes[0].id, inv.subject.id); assert.equal(L.nodes[0].x, 0); assert.equal(L.nodes[0].y, 0);
  assert.equal(new Set(L.nodes.map(n => n.id)).size, L.nodes.length, "a record placed twice");
  const items = L.nodes.filter(n => n.role === "item");
  for (const it of inv.items) if (it.entity && it.entity !== inv.subject.id) assert.ok(at.has(it.entity), "an invalidator left out: " + it.entity);
  for (const n of items) {
    const r = Math.hypot(n.x, n.y);
    assert.ok(Math.abs(r - N.radiusOf(n.strength, L.smax)) < 1e-9, "not at its strength's radius");
    if (n.strength == null) assert.equal(r, N.RINGS.none);
    else assert.ok(r >= N.RINGS.inner - 1e-9 && r <= N.RINGS.outer + 1e-9);
  }
  const num = items.filter(n => n.strength != null).sort((a, b) => b.strength - a.strength);
  for (let k = 1; k < num.length; k++) assert.ok(Math.hypot(num[k].x, num[k].y) >= Math.hypot(num[k - 1].x, num[k - 1].y) - 1e-9, "a weaker one nearer the centre");
  assert.ok(L.smax >= num[0].strength && L.smax < 2 * num[0].strength, "the scale does not fit the strongest");
  // each group in a sector of its own, its items inside it, the sectors disjoint
  const norm = a => ((a % (2 * Math.PI)) + 2 * Math.PI) % (2 * Math.PI);
  for (const s of L.sectors) for (const n of items.filter(n => n.group === s.name)) {
    const span = s.a0 - s.a1, off = norm(s.a0 - n.a); assert.ok(off > 0 && off < span, `${n.id} outside its group's sector`); }
  const total = L.sectors.reduce((t, s) => t + (s.a0 - s.a1), 0); assert.ok(Math.abs(total - 2 * Math.PI) < 1e-9, "the sectors do not tile the circle");
  for (const p of L.paths) for (const id of p.ids) assert.ok(at.has(id), "a path through something not placed");
  assert.ok(L.paths.some(p => p.kind === "foundation contradiction" && p.ids.length >= 3), "no path through what it rests on");
  assert.ok(L.rings.length >= 4 && L.rings.every((g, k) => k === 0 || g.r < L.rings[k - 1].r || g.value === null)); }
// converge: A left, B right, the agreements between, missing below, the near-even above
{ const L = N.convergeLayout(cv), at = new Map(L.nodes.map(n => [n.id, n]));
  assert.ok(at.get(cv.subjects.a.id).x < 0 && at.get(cv.subjects.b.id).x > 0);
  for (const n of L.nodes) {
    if (n.role === "agree") assert.ok(Math.abs(n.x) < 0.01 && Math.abs(n.y) < 0.4);
    if (n.role === "missing") assert.ok(n.y < -0.5);
    if (n.role === "near") assert.ok(n.y > 0.5);
    if (n.role === "against") assert.ok(Math.abs(n.x) > 1);
  }
  const ids = cv.agreements.flatMap(g => g.ids || [g.id]).concat(cv.missing_evidence.map(m => m.id));
  for (const id of ids) assert.ok(at.has(id), "not shown: " + id);
  const miss = L.groups.find(g => g.name === "missing"); assert.equal(miss.n, cv.missing_evidence.length);
  for (const m of cv.missing_evidence) for (const w of m.of) assert.ok(L.links.some(l => l.kind === "missing" && l.from === m.id && l.to === cv.subjects[w].id));
  assert.equal(new Set(L.nodes.map(n => n.id)).size, L.nodes.length); }
// the math the panel shows is the operation's: P(a) + P(b) against 1 and the overlap bound; exclusive is a toggle
{ assert.ok(Math.abs(cv.math.sum - cv.math.p.a - cv.math.p.b) < 1e-6); assert.equal(cv.math.incoherent, null);
  assert.equal(cvx.math.incoherent, cvx.math.sum > cvx.math.if_exclusive.bound + 1e-9); assert.equal(cvx.math.exclusive.basis, "you said they exclude each other"); }
// fracture: parts in sectors of their own; open questions as entities, none on another
{ const L = N.fractureLayout(fr), at = new Map(L.nodes.map(n => [n.id, n]));
  assert.equal(L.parts.length, fr.components.length);
  for (const c of fr.components) for (const m of c.members) assert.equal(at.get(m).part, c.id);
  const ang = n => Math.atan2(n.y, n.x), k = L.parts.length;
  for (const part of L.parts) for (const n of L.nodes.filter(x => x.part === part.id)) {
    let d = Math.abs(ang(n) - part.mid); d = Math.min(d, 2 * Math.PI - d); assert.ok(d < Math.PI / k, `${n.id} strays out of its part's sector`); }
  for (const c of fr.components) { const depth = m => c.paths[m].length - 1;
    for (const m of c.members) for (const o of c.members) if (depth(m) < depth(o)) assert.ok(Math.hypot(at.get(m).x, at.get(m).y) < Math.hypot(at.get(o).x, at.get(o).y), "a deeper part nearer the centre"); }
  assert.equal(L.qnodes.length, fr.questions.length);
  const reach = Math.max(...L.nodes.map(n => Math.hypot(n.x, n.y)));
  for (const q of L.qnodes) assert.ok(Math.hypot(q.x, q.y) > reach, "a question inside the parts");
  for (const a of L.qnodes) for (const b of L.qnodes) if (a !== b) assert.ok(Math.hypot(a.x - b.x, a.y - b.y) > 0.25, "two questions on each other");
  for (const q of fr.questions) assert.ok(q.task && q.task.length > 10, "a question without its research task"); }
"""

MACHINE = r"""
const PLAN = { workstreams: [{ id: "w_1", question: { id: "q_1" }, depends_on: [] }], order: ["w_1"], estimate: { usd_cap: 0, ms_critical_path: 9 },
               models: { allowed: false }, confirm: { token: "tok-good", expires_at: new Date(Date.now() + 3e5).toISOString(), plan_hash: "h" } };
const FR = { subject: { id: "h_1" }, questions: [{ id: "q_1" }, { id: "q_2" }], components: [], structure: {} };
function toPlanned(c, m) {
  m.send({ type: "phrase", text: "what could invalidate my hypothesis" });
  m.send({ type: "loaded", op: "invalidators", data: { subject: { id: "h_1" }, items: [] } });
  m.send({ type: "fracture" }); m.send({ type: "loaded", op: "fracture", data: FR });
  m.send({ type: "gather", qid: "q_1" }); const r = m.send({ type: "plan" });
  assert.deepEqual(r.effects, [{ call: "plan", about: ["h_1"], questions: ["q_1"] }]);
  m.send({ type: "loaded", op: "plan", data: PLAN }); assert.equal(m.stage, "planned");
}
// the happy path: confirm, then a separate press with the plan's token, then execute; one execute only
{ const c = clock(), m = new N.NorthStarMachine({ clock: c.now }); toPlanned(c, m);
  c.t += 1; assert.ok(!has(m.send({ type: "authorise", token: "tok-good" }), "execute"), "authorised without a confirm");
  assert.ok(m.send({ type: "confirm", source: "enter" }).ok); assert.equal(m.stage, "armed");
  assert.ok(!has(m.send({ type: "authorise", token: "tok-good" }), "execute"), "the same moment as the confirm");
  c.t += 0.7; assert.ok(!has(m.send({ type: "authorise", token: "tok-bad" }), "execute"), "a wrong token");
  assert.ok(!has(m.send({ type: "authorise", token: "tok-good", trusted: false }), "execute"), "a scripted press");
  const r = m.send({ type: "authorise", token: "tok-good" }); assert.deepEqual(r.effects, [{ call: "execute", token: "tok-good" }]);
  m.send({ type: "loaded", op: "execute", data: { id: "tea_1", workstreams: [] } }); assert.equal(m.stage, "running");
  assert.ok(!has(m.send({ type: "authorise", token: "tok-good" }), "execute"), "twice"); }
// a confirm the moment a plan appears does not arm; a lapsed confirm disarms; a changed plan, Stop-all, Esc, an error disarm
{ const c = clock(), m = new N.NorthStarMachine({ clock: c.now }); toPlanned(c, m);
  assert.ok(!m.send({ type: "confirm" }).ok); assert.equal(m.stage, "planned");
  c.t += 1; m.send({ type: "confirm" }); c.t += 31; assert.ok(!has(m.send({ type: "authorise", token: "tok-good" }), "execute")); assert.equal(m.stage, "planned");
  c.t += 1; m.send({ type: "confirm" }); c.t += 1; m.send({ type: "gather", qid: "q_2" }); assert.equal(m.stage, "fracture"); assert.equal(m.plan, null);
  assert.ok(!has(m.send({ type: "authorise", token: "tok-good" }), "execute"));
  m.send({ type: "plan" }); m.send({ type: "loaded", op: "plan", data: PLAN }); c.t += 1; m.send({ type: "confirm" });
  assert.deepEqual(m.send({ type: "stop" }).effects, [{ call: "halt" }]); c.t += 1; assert.ok(!has(m.send({ type: "authorise", token: "tok-good" }), "execute"));
  m.send({ type: "confirm" }); c.t += 1; m.send({ type: "reset" }); assert.equal(m.stage, "idle"); assert.ok(!has(m.send({ type: "authorise", token: "tok-good" }), "execute")); }
// an expired plan is refused at the press
{ const c = clock(), m = new N.NorthStarMachine({ clock: c.now }); toPlanned(c, m); c.t += 1; m.send({ type: "confirm" }); c.t += 1;
  assert.ok(!has(m.send({ type: "authorise", token: "tok-good", wall: Date.now() + 4e5 }), "execute")); assert.equal(m.stage, "fracture"); }
// thousands of random sequences: every execute is an authorise with the plan's token, armed by an earlier, separate
// confirm (armDelay before it) since the plan last changed; and no sequence without an authorise ever executes
{ const r = Y.rng(5), EV = ["phrase", "inv", "capture", "converge", "fracture", "frloaded", "gather", "plan", "planned", "confirm", "authorise", "authorise-bad",
                            "stop", "reset", "error", "tick", "bigtick", "exclusive"];
  const TOWARD = { idle: ["phrase", "inv"], invalidators: ["fracture", "frloaded"], converge: ["frloaded"], fracture: ["gather", "plan", "planned"],
                  planned: ["tick", "confirm"], armed: ["tick", "authorise", "authorise"], running: ["reset", "inv"] };
  let executes = 0;
  for (let run = 0; run < 3000; run++) {
    const c = clock(), m = new N.NorthStarMachine({ clock: c.now }), noAuth = run % 3 === 0;
    let planAt = null, confirmAt = null, disarmed = false;            // the person's acts, kept apart from the machine's own state
    for (let k = 0; k < 40; k++) {
      let e = r.chance(0.6) ? r.pick(TOWARD[m.stage] || EV) : r.pick(EV);         // a walk that leans toward an execute
      if (noAuth && e.startsWith("authorise")) e = "tick";
      let res;
      switch (e) {
        case "phrase": res = m.send({ type: "phrase", text: "what could invalidate it" }); break;
        case "inv": res = m.send({ type: "loaded", op: "invalidators", data: { subject: { id: "h_1" }, items: [] } }); break;
        case "capture": res = m.send({ type: "capture", id: r.pick(["h_1", "h_2", "h_3"]), sure: r.chance(0.7) }); break;
        case "converge": res = m.send({ type: "converge" }); break;
        case "fracture": res = m.send({ type: "fracture" }); break;
        case "frloaded": res = m.send({ type: "loaded", op: "fracture", data: FR }); break;
        case "gather": res = m.send({ type: "gather", qid: r.pick(["q_1", "q_2"]) }); break;
        case "plan": res = m.send({ type: "plan" }); break;
        case "planned": res = m.stage === "fracture" ? m.send({ type: "loaded", op: "plan", data: PLAN }) : { effects: [] }; break;
        case "confirm": res = m.send({ type: "confirm", source: r.pick(["enter", "gesture", "click"]) }); break;
        case "authorise": res = m.send({ type: "authorise", token: "tok-good" }); break;
        case "authorise-bad": res = m.send({ type: "authorise", token: r.pick(["", null, "tok-bad", undefined]) }); break;
        case "stop": res = m.send({ type: "stop" }); break;
        case "reset": res = m.send({ type: "reset" }); break;
        case "error": res = m.send({ type: "error", op: r.pick(["plan", "execute", "converge"]), message: "x" }); break;
        case "exclusive": res = m.send({ type: "exclusive" }); break;
        case "tick": c.t += r.uniform(0, 1); res = { effects: [] }; break;
        case "bigtick": c.t += 40; res = { effects: [] }; break;
      }
      if (e === "planned" && res.ok) { planAt = c.t; confirmAt = null; disarmed = false; }
      if (e === "confirm" && res.ok) { confirmAt = c.t; disarmed = false; }
      if ((e === "gather" && res.ok) || ["stop", "reset", "error", "inv", "frloaded"].includes(e)) disarmed = true;
      if (has(res, "execute")) {
        executes++;
        assert.equal(e, "authorise", "executed on " + e); assert.ok(!noAuth);
        assert.equal(res.effects.find(x => x.call === "execute").token, "tok-good");
        assert.ok(planAt !== null && confirmAt !== null && confirmAt >= planAt + 0.8 - 1e-9, "no confirm of this plan, read first");
        assert.ok(c.t - confirmAt >= 0.6 - 1e-9 && c.t - confirmAt <= 30, "the press not separate from the confirm, or the confirm lapsed");
        assert.ok(!disarmed, "executed after a reset, Stop-all, an error, a new field or a changed plan");
        m.send({ type: "loaded", op: "execute", data: { id: "tea", workstreams: [] } }); planAt = confirmAt = null;
      }
    }
  }
  assert.ok(executes > 20, "the random sequences never reached an execute: the check checked nothing (" + executes + ")"); }
"""

ROUTER = r"""
const post = (o = {}) => ({ idle: 0.05, explore: 0.1, select: 0, manipulate: 0, navigate: 0, execute: 0, ...o });
const out = (t, o = {}) => ({ t, hands: { Right: { present: true, pinch: o.pinch ?? 0 } }, gestures: { active: { reset: !!o.reset } },
  intent: { committed: o.committed || "explore", posterior: post(o.post), events: o.ievents || [] },
  controller: { events: o.events || [], lock: o.lock ?? null, active: o.active || {} } });
// unsure: a preview; firm while still pinching: the capture; let go: released
{ const g = new N.GestureRouter();
  g.step(out(0, { lock: "h_a", pinch: 0.1 }));
  let r = g.step(out(0.1, { lock: "h_b", pinch: 0.7, events: [{ type: "activate", action: "capture", target: "h_b" }], post: { select: 0.2 }, active: { capture: true } }));
  assert.deepEqual(r, [{ type: "preview", id: "h_a" }], "unsure, and aimed before the pinch");
  r = g.step(out(0.2, { lock: "h_b", pinch: 0.9, post: { select: 0.8 }, committed: "select", active: { capture: true } }));
  assert.deepEqual(r, [{ type: "hold", id: "h_a" }]);
  r = g.step(out(0.5, { pinch: 0.1, events: [{ type: "deactivate", action: "capture" }] })); assert.deepEqual(r, [{ type: "release", id: "h_a" }]); }
// an unsure capture let go is only ever retracted
{ const g = new N.GestureRouter(); g.step(out(0, { lock: "h_a" }));
  g.step(out(0.1, { lock: "h_a", pinch: 0.7, events: [{ type: "activate", action: "capture", target: "h_a" }], post: { select: 0.1 }, active: { capture: true } }));
  assert.deepEqual(g.step(out(0.3, { events: [{ type: "deactivate", action: "capture" }] })), [{ type: "unpreview" }]); }
// two hands closing while unsure: a preview; the intent firms while they still close: the converge
{ const g = new N.GestureRouter();
  assert.deepEqual(g.step(out(0, { events: [{ type: "activate", action: "compress" }], post: { navigate: 0.1 }, active: { compress: true } })), [{ type: "preview-converge" }]);
  assert.deepEqual(g.step(out(0.1, { committed: "manipulate", post: { manipulate: 0.7 }, active: { compress: true } })), [{ type: "converge" }]);
  assert.deepEqual(g.step(out(0.2, { committed: "manipulate", post: { manipulate: 0.7 }, active: { compress: true } })), []);
  assert.deepEqual(g.step(out(0, { events: [{ type: "activate", action: "spread" }], committed: "navigate", active: { spread: true } })), [{ type: "fracture" }]); }
// the execute intent: after both palms held 1.5 s it is the reset; briefly, the plan's confirm; without it, nothing
{ const exec = [{ type: "commit", from: "explore", to: "execute" }];
  let g = new N.GestureRouter(); for (let t = 0; t <= 1.6; t += 0.1) g.step(out(t, { reset: true }));
  assert.deepEqual(g.step(out(1.7, { reset: true, ievents: exec })), [{ type: "reset" }]);
  g = new N.GestureRouter(); g.step(out(0, { reset: true }));
  assert.deepEqual(g.step(out(0.4, { reset: true, ievents: exec })), [{ type: "confirm", source: "gesture" }]);
  g = new N.GestureRouter(); for (let t = 0; t <= 3; t += 0.1) assert.deepEqual(g.step(out(t, { reset: true })), []); }
// through the real engine, on synthetic hands: a pinch held on a target captures it, and two still palms with no
// confirm event never confirm nor reset; with one, they confirm (briefly) or reset (held 1.5 s)
function drive(paths, secs, { confirmAt = null, targets = [] } = {}) {
  const eng = new ThirdEyeEngine({ controllers: "C", calibration: { restScale: Y.apparentScale(0.6) } }), tr = new Y.Tracker(Y.noiseLevel(1), 3), g = new N.GestureRouter(), acts = [];
  eng.setTargets(targets);
  for (let k = 0; k <= secs * 30; k++) { const t = k / 30; if (confirmAt !== null && Math.abs(t - confirmAt) < 1 / 60) eng.confirm(); acts.push(...g.step(eng.process(tr.sample(t, paths.map(p => p.at(t)))))); }
  return acts;
}
const hand = (o = {}) => ({ label: "Right", x: 0.55, y: 0.5, depth: 0.6, ...Y.READY, roll: 0.1, pitch: 0.2, turn: 0, ...o });
{ const eng = new ThirdEyeEngine({ controllers: "C" }), iso = lm => lm.map(q => [q[0], q[1] / Y.CAMERA.aspect, q[2]]);
  const r = Y.rng(4), p = new Y.Path("Right", { ...hand(), ...Y.POSE.open, roll: 0, pitch: 0 }, r); p.wait(0.8).to({ ...Y.READY, roll: 0.1, pitch: 0.2 }, 0.3).wait(0.5).to(Y.POSE.pinch, 0.16).wait(0.6).to(Y.READY, 0.2).wait(0.5);
  // the target where the ready hand aims (the engine's own mapping)
  const { aimOf } = await import("./thirdeye/signal.js"), s = eng.toScreen(aimOf(iso(Y.landmarks(p.at(1.5)))));
  const acts = drive([p], p.end, { targets: [{ id: "h_t", x: s[0], y: s[1], r: 24 }, { id: "h_far", x: s[0] + 300, y: s[1], r: 24 }] });
  const held = acts.filter(a => a.type === "hold"); assert.equal(held.length, 1, JSON.stringify(acts)); assert.equal(held[0].id, "h_t");
  assert.ok(acts.some(a => a.type === "release")); }
{ const mk = () => { const r = Y.rng(12), a = new Y.Path("Right", hand({ x: 0.65 }), r, { drift: 0 }), b = new Y.Path("Left", hand({ label: "Left", x: 0.35 }), r, { drift: 0 });
    a.wait(1).to({ ...Y.POSE.open, roll: 0, pitch: 0 }, 0.2).wait(2.6); b.wait(1).to({ ...Y.POSE.open, roll: 0, pitch: 0 }, 0.2).wait(2.6); return [a, b]; };
  const none = drive(mk(), 3.8);
  assert.ok(!none.some(a => a.type === "confirm" || a.type === "reset"), "palms alone confirmed: " + JSON.stringify(none));
  const brief = drive(mk(), 3.8, { confirmAt: 1.75 }), long = drive(mk(), 3.8, { confirmAt: 3.5 });
  assert.deepEqual(brief.filter(a => a.type === "confirm" || a.type === "reset"), [{ type: "confirm", source: "gesture" }]);
  assert.deepEqual(long.filter(a => a.type === "confirm" || a.type === "reset"), [{ type: "reset" }]); }
// a gesture alone never executes a plan: router output on random hands, fed to an armed-able machine, with no press
{ const c = clock(), m = new N.NorthStarMachine({ clock: c.now });
  m.send({ type: "loaded", op: "invalidators", data: { subject: { id: "h_1" }, items: [] } }); m.send({ type: "loaded", op: "fracture", data: { subject: { id: "h_1" }, questions: [{ id: "q_1" }], components: [], structure: {} } });
  m.send({ type: "gather", qid: "q_1" }); m.send({ type: "plan" }); m.send({ type: "loaded", op: "plan", data: { confirm: { token: "t", expires_at: new Date(Date.now() + 3e5).toISOString() }, workstreams: [], order: [] } });
  const r = Y.rng(8);
  for (let trial = 0; trial < 6; trial++) {
    const ps = ["Right", "Left"].map(l => { const p = new Y.Path(l, hand({ label: l, x: l === "Right" ? 0.62 : 0.38 }), r);
      for (let k = 0; k < 6; k++) p.to(r.pick([Y.POSE.open, Y.POSE.pinch, Y.READY, Y.POSE.fist]), r.uniform(0.15, 0.5)).wait(r.uniform(0.1, 0.8)); return p; });
    for (const a of drive(ps, 6, { confirmAt: r.uniform(1, 5) })) { c.t += 0.05; const res = m.send(a.type === "confirm" ? a : { type: "focus", id: null }); assert.ok(!has(res, "execute"), "a gesture executed"); }
  } }
// every state its own look; an unknown one is not dressed as another
{ const S = ["queued", "running", "waiting for approval", "done", "failed"], looks = S.map(N.lookOf);
  assert.equal(new Set(looks.map(l => l.shape)).size, S.length); assert.equal(new Set(looks.map(l => l.colour)).size, S.length);
  assert.equal(N.lookOf("something else").shape, "square"); assert.ok(!S.map(N.lookOf).includes(N.lookOf("x"))); }
"""


@node
def test_the_phrase_routes_to_invalidators_and_nothing_else_does(tmp_path):
    _run(tmp_path, PHRASE, "phrase ok")


@pytest.fixture(scope="module")
def ops_fixtures(tmp_path_factory):
    """What the operations return on a freshly seeded demonstration home: the layouts' input."""
    sys.path.insert(0, str(REPO / "scripts"))
    from mayank_demo import open_home, seed
    from pcim import challenge
    from pcim.exchange import ClaimLedger
    from pcim.governor import Governor
    from pcim.tasks import TaskQueue
    from pcim.workspace import Workspace
    mayank._fields.clear()
    home, ci = open_home(tmp_path_factory.mktemp("northstar") / "home", fresh=True)
    info = seed(home, ci)
    ws = Workspace(ci)
    ledger = ClaimLedger(ws)
    kw = {"ws": ws, "queue": TaskQueue(ws, Governor(ws), claims=ledger), "ledger": ledger}
    uid = info["uid"]
    recs = challenge.records(ci, uid)
    thesis = next(r["id"] for r in recs if "My thesis chapter" in r["claim"])
    double = next(r["id"] for r in recs if "Doubling canopy" in r["claim"])
    fx = {"inv": T.invalidators(ci, uid, thesis, **kw), "cv": T.converge(ci, uid, double, thesis, **kw),
          "cvx": T.converge(ci, uid, double, thesis, exclusive=True, **kw), "fr": T.fracture(ci, uid, thesis, **kw)}
    p = T.plan(ci, uid, [thesis], [q["id"] for q in fx["fr"]["questions"][:2]], **kw)
    fx["plan"] = {k: p[k] for k in ("workstreams", "order", "estimate", "models", "about")} | {"confirm": {"expires_at": p["confirm"]["expires_at"]}}
    mayank._fields.clear()
    return json.loads(json.dumps(fx))


@node
def test_the_layouts_on_the_operations_own_output(tmp_path, ops_fixtures):
    fx = ops_fixtures
    assert fx["inv"]["subject"] and len(fx["inv"]["items"]) >= 5 and fx["fr"]["questions"]       # a real hypothesis, with something to show
    assert fx["plan"]["models"]["allowed"] is False and fx["plan"]["estimate"]["usd_cap"] == 0    # the plan the page asks for calls no model
    _run(tmp_path, LAYOUTS, "layouts ok", fixtures=fx)


@node
def test_execute_needs_a_confirm_and_then_a_separate_authorise_with_the_plans_token(tmp_path):
    _run(tmp_path, MACHINE, "machine ok")


@node
def test_gestures_preview_when_unsure_and_never_execute_alone(tmp_path):
    _run(tmp_path, ROUTER, "router ok")


def test_the_flag_gates_every_hook_and_a_static_build_has_none_of_it(tmp_path):
    app = (DASH / "mayank-app.js").read_text()
    block = app[app.index("// ------------------------------------------------------------------ Third Eye"):app.index("// ------------------------------------------------------------------ two models debate")]
    flag = block.index("if (THIRDEYE.on) {")
    # loaded only inside the flag, and only there
    assert app.count('import("/static/thirdeye/northstar.js")') == 1 and block.index('import("/static/thirdeye/northstar.js")') > flag
    assert block.count("THIRDEYE.north = ns.mountNorthStar(") == 1 and block.index("THIRDEYE.north = ns.mountNorthStar(") > flag
    assert app.count("THIRDEYE.north =") == 1                                                    # nothing else ever sets it
    assert "const THIRDEYE = { on: false, engine: null, last: null, error: null, north: null };" in app
    # every hook outside the block goes through the null check: without the flag each is a no-op
    assert "function northPhrase(text, how) { return !!(THIRDEYE.north && THIRDEYE.north.phrase(text, how)); }" in block
    rest = app.replace(block, "")
    for line in rest.splitlines():
        if "THIRDEYE.north" in line:
            assert "THIRDEYE.north &&" in line or "THIRDEYE.north ?" in line or "if (THIRDEYE.north)" in line, line
    assert rest.count("northPhrase(") == 4                        # the search box, the voice, the talk, the home
    # the classic hand engine stands aside only while the north star leads
    assert "if (!THIRDEYE.north.active) classic(frame);" in block
    sys.path.insert(0, str(REPO / "scripts"))
    import mayank_static
    assert not any("thirdeye" in a or "northstar" in a for a in mayank_static.ASSETS)
    field, replay = (json.loads((DASH / f).read_text()) for f in ("demo-field.json", "demo-replay.json"))
    out = tmp_path / "site"
    mayank_static.build(out, field, replay)
    built = [p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()]
    assert not any("northstar" in p or "thirdeye" in p for p in built), built
    assert "window.MAYANK_STATIC" in (out / "index.html").read_text()                          # STATIC: the flag is forced off


def test_the_page_module_asks_no_model_and_executes_from_one_place():
    src = NS.read_text()
    assert src.count('"/v1/mayank/thirdeye/execute"') == 1
    i = src.index('"/v1/mayank/thirdeye/execute"')
    assert 'if (e.call === "execute")' in src[i - 200:i]                                         # only as the machine's effect
    assert src.count('{ call: "execute", token') == 1                                            # ... which only "authorise" emits
    i = src.index('{ call: "execute", token')
    assert src.rfind('case "authorise":', 0, i) > src.rfind("case ", 0, i) - 1 and "this.armedAt" in src[src.rfind('case "authorise":', 0, i):i]
    assert "models: false" in src and "models: true" not in src                                 # the plan never asks for a model
    for banned in ("/v1/mayank/ask", "/v1/mayank/debate", "askMayank", "localStorage", "fetch("):
        assert banned not in src, banned
    assert "isTrusted" in src                                                                    # the press records whether a person made it
    for word in ("/Users/", "/home/", "/private/"):
        assert word not in src


def test_the_module_is_served_and_ships():
    from fastapi.testclient import TestClient
    from pcim.api import create_app
    from pcim.engine import PersonalCI
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        c = TestClient(create_app(PersonalCI(d, seed=0)))
        r = c.get("/static/thirdeye/northstar.js")
        assert r.status_code == 200 and "javascript" in r.headers["content-type"] and "export function mountNorthStar" in r.text
    assert '"dashboard/thirdeye/*"' in (REPO / "pyproject.toml").read_text()
