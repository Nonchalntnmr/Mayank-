"""MAYANK's forms, in node: the pure layout, curve, clustering, time-axis and label-placement functions.

No DOM or WebGL here. What must not drift: a record keeps its identity (same index, finite position) in every
form; a peak stands at its probability; tick marks sit at real dates in order; no two placed labels overlap and
none sits under a reserved rectangle; relations fade with length."""
import shutil
import subprocess
from pathlib import Path

import pytest

DASH = Path(__file__).resolve().parents[1] / "src" / "pcim" / "dashboard"

SCRIPT = r"""
import assert from "node:assert/strict";
import * as F from "./forms.mjs";

const kinds = ["memory", "hypothesis", "assumption", "skill", "task", "claim"];
const ents = [];
for (let i = 0; i < 90; i++) {
  const k = kinds[i % kinds.length], c = i % 3;
  const e = { id: `e${i}`, kind: k, label: `${k} ${i}`, status: i % 4 ? "open" : "held", weight: 0.5 + 0.4 * ((i * 7) % 10) / 10, region: "head", meta: {},
    t: i % 10 === 0 ? null : new Date(Date.UTC(2026, 0, 1) + i * 86400000 * 3).toISOString(), xyz: [c + Math.sin(i), Math.cos(i * 1.3) + c * 0.5, Math.sin(i * 0.7)] };
  if (k === "hypothesis") e.meta = { p_claim_holds: ((i * 13) % 100) / 100 };
  if (k === "skill") e.meta = { p_mastery: ((i * 17) % 100) / 100, path: ["maths", "algebra", `s${i}`] };
  ents.push(e);
}
const links = [];
for (let i = 1; i < 90; i++) links.push({ rel: ["supports", "contradicts", "part_of", "derived_from", "tests"][i % 5], ai: i, bi: (i * 5) % i });
const out = ents.map(() => []), inn = ents.map(() => []);
links.forEach(l => { out[l.ai].push(l); inn[l.bi].push(l); });
const order = kinds;
const model = { entities: ents, links, out, inn, kindList: kinds, semantic: i => ents[i].xyz[0] + 0.001 * F.hash01(ents[i].id) };

// every form places every record, finitely; hypotheses peaks stand at -0.55 + 1.1 p
for (const f of F.FORMS) {
  model._focus = null; model._lay = null;
  const p = F.ENTITY_FORMS[f](model);
  assert.equal(p.length, 90 * 3, f);
  for (const v of p) assert.ok(Number.isFinite(v), `${f} finite`);
}
model._focus = null; const hp = F.ENTITY_FORMS.hypotheses(model);
ents.forEach((e, i) => { if (e.kind === "hypothesis") assert.ok(Math.abs(hp[i * 3 + 1] - (-0.55 + 1.1 * e.meta.p_claim_holds)) < 1e-6, "peak height is the probability"); });
// mastery: a skill stands as high as its mastery
model._focus = null; const mp = F.ENTITY_FORMS.mastery(model);
ents.forEach((e, i) => { if (e.kind === "skill") assert.ok(Math.abs(mp[i * 3 + 1] - (F.MASTERY.base + e.meta.p_mastery * F.MASTERY.rise)) < 1e-6); });

// clusters are deterministic and cover every record once
const a = F.semanticClusters(model), b = (model._cl = null, F.semanticClusters(model));
assert.deepEqual(Array.from(a.id), Array.from(b.id));
assert.equal(a.clusters.reduce((n, c) => n + c.members.length, 0), 90);

// time: ticks are real dates, in order, inside the span; the axis is monotone in time
const day = 86400000, t0 = Date.UTC(2026, 0, 1), t1 = Date.UTC(2026, 10, 1);
const ticks = F.timeTicks(t0, t1);
assert.ok(ticks.length >= 3 && ticks.length <= 12, "ticks " + ticks.length);
ticks.forEach((k, i) => { assert.ok(k.t >= t0 && k.t <= t1); if (i) assert.ok(k.t > ticks[i - 1].t); });
assert.equal(F.timeTicks(Date.UTC(2020, 0, 1), Date.UTC(2026, 0, 1)).every(k => /^\d{4}$/.test(k.label)), true);
const ax = F.timeAxis(model, Date.UTC(2026, 6, 1));
const dated = ents.map((e, i) => i).filter(i => ents[i].t).sort((x, y) => Date.parse(ents[x].t) - Date.parse(ents[y].t));
for (let i = 1; i < dated.length; i++) assert.ok(ax.w[dated[i]] >= ax.w[dated[i - 1]]);
assert.equal(ax.undated, 9, "records with no time are counted, not placed in time");
assert.ok(ax.ticks.every((k, i) => i === 0 || k.w > ax.ticks[i - 1].w));
assert.ok(ax.w[dated[dated.length - 1]] <= 1 + 1e-9);

// curves end where the relation does; a bundled curve stays near its endpoints' span
const A = [0, 0, 0], B = [1, 0.5, 0], C = [null, null];
F.edgeControls("flow", A, B, null, null, C);
const q = [0, 0, 0]; F.bezierAt(A, C[0], C[1], B, 0, q); assert.deepEqual(q, A); F.bezierAt(A, C[0], C[1], B, 1, q); assert.deepEqual(q, B);
F.edgeControls("flow", B, A, null, null, C); assert.ok(C[0][0] < B[0], "a flow channel leaves along its direction of travel, so it cannot loop");
// relations fade with length
const pos = new Float32Array([0, 0, 0, 0.2, 0, 0, 5, 0, 0]);
assert.equal(F.linkFade("network", pos, { ai: 0, bi: 1 }), 1);
assert.equal(F.linkFade("network", pos, { ai: 0, bi: 2 }), 0);
assert.equal(F.relGroup("contradicts"), 1); assert.equal(F.relGroup("nonsense"), 3);

// substrate: same particle count in every form, stable roles, records bright, nothing NaN
const body = F.sampleBody(6000, 11), human = F.ENTITY_FORMS.human(model), parent = F.assignParents(body.pos, human, 90);
const seeds = new Float32Array(6000).map((_, i) => F.hash01("s" + i));
for (const f of F.FORMS) {
  model._focus = null; model._lay = null;
  const ent = F.ENTITY_FORMS[f](model), sub = F.substrateFor(f, model, ent, body, parent, seeds);
  assert.equal(sub.length, 6000 * 3); assert.equal(sub.role.length, 6000); assert.equal(sub.ref.length, 6000);
  for (const v of sub) assert.ok(Number.isFinite(v), f + " substrate finite");
  const look = F.lookFor(f, model, sub, { sColor: new Float32Array(6000 * 3).fill(0.6), colorOfKind: () => [0.8, 0.5, 0.3] });
  for (let s = 0; s < 6000; s++) assert.ok(look.a[s * 4 + 3] <= 1 && look.a[s * 4 + 3] >= 0, "structure opacity stays under a record's");
  for (const r of sub.ref) assert.ok(r >= -1 && r < 90);
}

// label placement: no overlaps, priority wins, the cap holds, reserved rectangles stay clear
const items = [];
for (let i = 0; i < 60; i++) items.push({ key: "r" + i, x: 400 + (i % 6) * 20, y: 300 + Math.floor(i / 6) * 9, w: 140, h: 34, prio: i % 10, kind: "rec" });
items.push({ key: "sel", x: 430, y: 330, w: 150, h: 38, prio: 30, must: true, kind: "rec" });
const avoid = [{ x: 0, y: 0, w: 300, h: 900 }];
const got = F.layoutLabels(items, { W: 1440, H: 900, cap: 9, avoid });
assert.ok(got.has("sel"), "the selected record is always named");
assert.ok(got.size <= 10, "cap " + got.size);
const bx = [...got.values()];
for (let i = 0; i < bx.length; i++) {
  assert.ok(bx[i].x >= 300, "clear of the HUD");
  for (let j = i + 1; j < bx.length; j++) assert.ok(bx[i].x + bx[i].w <= bx[j].x || bx[j].x + bx[j].w <= bx[i].x || bx[i].y + bx[i].h <= bx[j].y || bx[j].y + bx[j].h <= bx[i].y, "no overlap");
}
const strong = items.filter(i => i.prio === 9).map(i => i.key);
assert.ok(strong.some(k => got.has(k)), "higher priority is placed before lower");
console.log("forms ok");
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_forms_pure_functions(tmp_path):
    shutil.copy(DASH / "mayank-forms.js", tmp_path / "forms.mjs")
    (tmp_path / "t.mjs").write_text(SCRIPT)
    r = subprocess.run(["node", str(tmp_path / "t.mjs")], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "forms ok" in r.stdout


INTENTION_AND_YOU = r"""
import assert from "node:assert/strict";
import * as F from "./forms.mjs";

// two outcomes, the work that serves them, a claim that only contradicts, ALTER's own agent, memories of each kind
const E = [["g1", "goal"], ["p1", "project"], ["pl", "plan"], ["t1", "task"], ["t2", "task"], ["ev", "evidence"],
  ["c1", "claim"], ["x1", "hypothesis"], ["ag", "agent"], ["m_f", "memory", "fact"], ["m_p", "memory", "preference"],
  ["m_c", "memory", "constraint"], ["m_g", "memory", "goal"], ["m_e", "memory", "episode"], ["far", "note"],
  ["sk", "skill"], ["dc", "decision"], ["cm", "commit"]];
const world = (rows, rels) => {
  const ents = rows.map(([id, kind, mk], i) => ({ id, kind, label: id, status: "open", weight: 0.3 + 0.04 * i, meta: mk ? { memory_kind: mk } : {}, xyz: [Math.sin(i), Math.cos(i), 0] }));
  const links = rels.map(([rel, a, b]) => ({ rel, ai: a, bi: b })), out = ents.map(() => []), inn = ents.map(() => []);
  links.forEach(l => { out[l.ai].push(l); inn[l.bi].push(l); });
  return { entities: ents, links, out, inn, semantic: i => i };
};
// plan -> goal (1), task -> plan (2), evidence -> task (3), claim -> evidence (4: too far), note -> claim (5);
// a task ran for the project; the agent ran for the goal and informed the task; a decision is part of the agent;
// the goal depends on a commit; a skill depends on the plan; a hypothesis only contradicts the goal
const model = world(E, [["part_of", 2, 0], ["part_of", 3, 2], ["ran_for", 4, 1], ["evidence", 5, 3], ["supports", 6, 5],
  ["contradicts", 7, 0], ["links_to", 14, 6], ["informed", 8, 4], ["ran_for", 8, 0], ["part_of", 16, 8],
  ["depends_on", 0, 17], ["depends_on", 15, 2]]);

const ip = F.ENTITY_FORMS.intention(model), lay = model._lay;
assert.ok(Math.abs(ip[0] - F.INTENT.fx) < 1e-6 && Math.abs(ip[3] - F.INTENT.fx) < 1e-6);   // the outcomes stand at the right (float32)
for (const [j, v] of lay.via) {
  assert.ok(Math.abs(ip[j * 3] - (F.INTENT.fx - F.INTENT.step * v.d)) < 0.06, "a column for each relation away");
  assert.ok((v.l.ai === j && v.l.bi === v.from) || (v.l.bi === j && v.l.ai === v.from), "every trail is a recorded relation");
  assert.notEqual(F.relGroup(v.l.rel), 1, "a contradiction does not serve");
  assert.equal(F.serverOf(v.l, v.from), j, "the relation says this record serves the one nearer the outcome");
  if (v.from !== v.f) assert.equal(lay.via.get(v.from).f, v.f, "a chain stays with one outcome");
}
assert.deepEqual([2, 3, 5].map(j => lay.via.get(j).d), [1, 2, 3]);
assert.ok(!lay.via.has(6) && !lay.via.has(14), "more than three relations away is out of the picture");
assert.ok(!lay.via.has(7), "what only contradicts an outcome does not serve it");
assert.equal(lay.via.get(4).f, 1);                                             // the task ran for the project
assert.equal(lay.via.get(8).d, 1); assert.equal(lay.via.get(8).l.rel, "ran_for"); // the agent ran for the goal; "informed" is not service
assert.ok(!lay.via.has(16), "nothing is reached through ALTER's own agents");
assert.equal(lay.via.get(17).d, 1, "what an outcome depends on serves it");
assert.ok(!lay.via.has(15), "what depends on the work does not serve it: direction matters");
assert.deepEqual(new Set(F.formLinks("intention", model, model._focus, lay)), new Set(lay.tree));
assert.ok(model._focus.has(0) && model._focus.has(5) && !model._focus.has(7));
const body = F.sampleBody(3000, 11), human = F.ENTITY_FORMS.human(model), parent = F.assignParents(body.pos, human, E.length);
const seeds = new Float32Array(3000).map((_, i) => F.hash01("s" + i));
model._focus = null; model._lay = null;
const ip2 = F.ENTITY_FORMS.intention(model), sub = F.substrateFor("intention", model, ip2, body, parent, seeds);
assert.ok([...sub.role].some(r => r === F.ROLE.edge), "the chains are drawn, flowing");
for (const v of sub) assert.ok(Number.isFinite(v));
const none = world([["t1", "task"], ["m_f", "memory", "fact"]], [["informed", 1, 0]]);
const ipn = F.ENTITY_FORMS.intention(none);
assert.ok(F.zoneLabelData("intention", none, ipn, none._lay).some(l => l.text === "no goals, objectives or projects yet"));

model._focus = null; model._lay = null;
const yp = F.ENTITY_FORMS.you(model), ylay = model._lay, facetIdx = new Map();
ylay.facets.forEach(f => f.members.forEach(i => facetIdx.set(i, f)));
const expect = { g1: "ambitions", p1: "ambitions", pl: "ambitions", t1: "experiences", t2: "experiences", ev: "knowledge", c1: "knowledge",
  x1: "decisions", m_f: "knowledge", m_p: "preferences", m_c: "preferences", m_g: "ambitions", m_e: "experiences", far: "knowledge",
  sk: "skills", dc: "decisions", cm: "experiences" };
model.entities.forEach((e, i) => {
  if (e.kind === "agent") { assert.ok(!facetIdx.has(i), "ALTER's own agent is not about the person"); return; }
  const f = facetIdx.get(i); assert.equal(f.key, expect[e.id], e.id);
  const a = Math.atan2((yp[i * 3 + 1] - F.YOU.y) / F.YOU.sy, yp[i * 3] / F.YOU.sx);
  let da = Math.abs(a - f.rad); da = Math.min(da, 2 * Math.PI - da);
  assert.ok(da <= F.YOU.spread / 2 + 1e-6, `${e.id} sits on the ${f.key} spoke`);
});
for (const f of ylay.facets) {
  const r = f.members.map(i => Math.hypot(yp[i * 3] / F.YOU.sx, (yp[i * 3 + 1] - F.YOU.y) / F.YOU.sy));
  for (let k = 1; k < r.length; k++) {
    assert.ok(r[k] >= r[k - 1] - 1e-9, `${f.key}: the weightier nearer the centre`);
    assert.ok(model.entities[f.members[k]].weight <= model.entities[f.members[k - 1]].weight);
  }
}
assert.equal(F.zoneLabelData("you", model, yp, ylay).length, 7);              // you, and six facets
const thin = world([["t1", "task"]], []), tp = F.ENTITY_FORMS.you(thin);
const empty = F.zoneLabelData("you", thin, tp, thin._lay).filter(l => l.sub === "none recorded yet").map(l => l.text);
assert.deepEqual(empty.sort(), ["ambitions", "decisions", "knowledge", "preferences", "skills"], "an empty facet says so");
console.log("intention and you ok");
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_intention_and_you_place_records_by_what_the_records_say(tmp_path):
    shutil.copy(DASH / "mayank-forms.js", tmp_path / "forms.mjs")
    (tmp_path / "t.mjs").write_text(INTENTION_AND_YOU)
    r = subprocess.run(["node", str(tmp_path / "t.mjs")], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "intention and you ok" in r.stdout


def test_every_form_has_its_framing_and_its_note():
    """A form without a camera framing breaks the page when it is chosen; one without a note leaves it unexplained."""
    import re
    forms = re.findall(r'"([a-z]+)"', re.search(r"export const FORMS = \[([^\]]+)\]", (DASH / "mayank-forms.js").read_text()).group(1))
    app = (DASH / "mayank-app.js").read_text()
    framing = re.search(r"const FRAMING = \{(.*?)\n\};", app, re.S).group(1)
    note = re.search(r"const FORM_NOTE = \{(.*?)\n\};", app, re.S).group(1)
    for f in forms:
        assert re.search(rf"\b{f}: \[", framing), f"{f} has no FRAMING"
        assert re.search(rf"^  {f}: \(\) =>", note, re.M), f"{f} has no FORM_NOTE"
    assert len(forms) == 10 and forms[-2:] == ["intention", "you"]


def test_the_page_has_one_main_landmark_and_no_aria_label_on_a_plain_div():
    """axe-core on the live page: the activity ticker had aria-label with no role (ignored by assistive tech),
    and the field's panels sat outside any landmark."""
    import re
    page = (DASH / "mayank.html").read_text()
    body = page[page.index("<body>"):page.index("</body>")]
    assert body.count("<main") == 1 and body.count("</main>") == 1
    assert body.index("<main") < body.index('<canvas id="gl"') and body.index('<div id="fatal">') < body.index("</main>")
    plain = [m.group(0)[:60] for m in re.finditer(r"<div\b[^>]*\baria-label=[^>]*>", body) if "role=" not in m.group(0)]
    assert not plain, plain
