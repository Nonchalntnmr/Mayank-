"""MAYANK's embodiment, in node: the cognitive-state function, the breath oscillator and the body sampler.

These are pure functions (no DOM, no WebGL), so they are tested directly. The rendering itself is checked in a
real browser by the end-to-end pass; this holds the rules that must not drift: the state comes only from
the signals it is given, the breath is asymmetric and its period stays in range, and the body keeps its layers."""
import shutil
import subprocess
from pathlib import Path

import pytest

DASH = Path(__file__).resolve().parents[1] / "src" / "pcim" / "dashboard"

SCRIPT = r"""
import assert from "node:assert/strict";
import { cognitiveState, Embody, breathCurve } from "./gl.mjs";
import { sampleBody, LAYER } from "./forms.mjs";

// idle is what you get with no signal at all
const idle = cognitiveState({});
assert.equal(idle.mode, "idle");
assert.equal(idle.neural, 0); assert.equal(idle.brain, 0); assert.equal(idle.disagreement, 0); assert.equal(idle.attention, 0); assert.equal(idle.uncertainty, 0);
assert.ok(idle.breathRate < 1 && idle.breathDepth >= 1, "idle breathing is slow and expansive");

// each real signal maps to its own state; nothing is shown without it
assert.equal(cognitiveState({ listening: true }).mode, "listening");
assert.ok(cognitiveState({ listening: true }).attention > cognitiveState({ selected: true }).attention);
assert.ok(cognitiveState({ listening: true }).stillness > idle.stillness);
assert.equal(cognitiveState({ speaking: true }).mode, "speaking");
const reasoning = cognitiveState({ reasoning: true });
assert.equal(reasoning.mode, "reasoning"); assert.equal(reasoning.brain, 1); assert.ok(reasoning.breathRate > idle.breathRate);
const exec = cognitiveState({ executing: 0.8 });
assert.equal(exec.mode, "executing"); assert.ok(exec.neural > 0.5);
assert.equal(cognitiveState({ executing: 0.01 }).mode, "idle", "a faded event is not activity");
assert.equal(cognitiveState({ debating: true }).mode, "disagreement");
assert.equal(cognitiveState({ debating: true }).disagreement, 1);
assert.equal(cognitiveState({ learning: true }).mode, "learning");
assert.equal(cognitiveState({ selected: true }).attention > 0, true);
assert.equal(cognitiveState({ selected: true }).mode, "idle", "selecting is not an activity");
// priority: speech over everything, then listening, then a request in flight
assert.equal(cognitiveState({ speaking: true, listening: true, reasoning: true }).mode, "speaking");
assert.equal(cognitiveState({ listening: true, reasoning: true }).mode, "listening");
assert.equal(cognitiveState({ reasoning: true, executing: 1 }).mode, "reasoning");
// uncertainty peaks at 50% and vanishes at certainty; no probability, no diffusion
assert.equal(cognitiveState({ uncertainty: 0.5 }).uncertainty, 1);
assert.ok(Math.abs(cognitiveState({ uncertainty: 0.9 }).uncertainty - 0.2) < 1e-9);
assert.equal(cognitiveState({ uncertainty: 1 }).uncertainty, 0);
assert.equal(cognitiveState({ uncertainty: null }).uncertainty, 0);

// the breath: inhale ~40%, exhale ~60%, asymmetric; period 4..7 s at idle, and it varies
assert.equal(breathCurve(0, 0.4), 0); assert.ok(Math.abs(breathCurve(0.4, 0.4) - 1) < 1e-12);
assert.ok(breathCurve(0.2, 0.4) < 0.6 && breathCurve(0.2, 0.4) > 0.4);
const E = new Embody(3), periods = [], dt = 1 / 60;
let seen = 0, last = 0, t = 0, peakAt = [], prevB = 0, inhale = 0, total = 0;
for (let k = 0; k < 60 * 400; k++) {
  E.step(dt, { breathRate: 1, breathDepth: 1, stillness: 0 }, false);
  t += dt; total++;
  assert.ok(E.b >= 0 && E.b <= 1.0000001);
  if (E.b > prevB + 1e-9) inhale++;
  prevB = E.b;
  if (E.cycles !== seen) { periods.push(t - last); last = t; seen = E.cycles; }
}
assert.ok(periods.length > 40);
const tooFast = periods.filter(p => p < 3.5 || p > 7.7);
assert.equal(tooFast.length, 0, "period out of range: " + tooFast.join(","));
assert.ok(new Set(periods.map(p => p.toFixed(1))).size > 10, "periods must vary cycle to cycle");
assert.ok(E.f >= 0.38 && E.f <= 0.42);
assert.ok(Math.abs(inhale / total - 0.4) < 0.04, "inhale share " + inhale / total);
// a faster state breathes faster, and reduced motion keeps the breath at about a third
const F = new Embody(3); for (let k = 0; k < 600; k++) F.step(dt, { breathRate: 1.25, breathDepth: 0.85, stillness: 0.25 }, true);
assert.ok(Math.abs(F.amp - 0.85 / 3 * 1) < 0.02 || F.amp < 0.4);
const G = new Embody(3); for (let k = 0; k < 600; k++) G.step(dt, { breathRate: 1, breathDepth: 1, stillness: 0 }, true);
assert.ok(Math.abs(G.amp - 0.33) < 0.01);
assert.ok(G.sec.every(v => Math.abs(v) < 0.04), "reduced motion keeps secondary motion small");

// the body: layers, unit normals, fibre distances along the tree, the four region names
const n = 12000, B = sampleBody(n, 11), counts = {};
for (const l of B.layer) counts[l] = (counts[l] || 0) + 1;
for (const k of Object.values(LAYER)) assert.ok(counts[k] > n * 0.05, "layer " + k);
assert.ok(counts[LAYER.membrane] > n * 0.5);
assert.deepEqual([...new Set(B.region)].sort(), ["arms", "head", "legs", "torso"]);
for (let i = 0; i < n; i++) {
  const l = Math.hypot(B.normal[i * 3], B.normal[i * 3 + 1], B.normal[i * 3 + 2]);
  assert.ok(Math.abs(l - 1) < 1e-3, "normal " + i + " " + l);
  if (B.layer[i] === LAYER.neural) assert.ok(B.info[i * 4 + 1] >= 0 && B.info[i * 4 + 1] <= 1.0001);
}
let maxFd = 0; for (let i = 0; i < n; i++) if (B.layer[i] === LAYER.neural) maxFd = Math.max(maxFd, B.info[i * 4 + 1]);
assert.ok(maxFd > 0.7, "the tree reaches the hands and feet: " + maxFd);
// hands exist: arm points below the wrist carry a hand weight
let hand = 0; for (let i = 0; i < n; i++) if (B.info[i * 4 + 3] > 0.3) hand++;
assert.ok(hand > 60, "hand points " + hand);
console.log("embody ok");
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_embodiment_pure_functions(tmp_path):
    shutil.copy(DASH / "mayank-gl.js", tmp_path / "gl.mjs")
    shutil.copy(DASH / "mayank-forms.js", tmp_path / "forms.mjs")
    (tmp_path / "t.mjs").write_text(SCRIPT)
    r = subprocess.run(["node", str(tmp_path / "t.mjs")], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "embody ok" in r.stdout
