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
