"use strict";
const assert = require("node:assert/strict");
const math = require("../site/assets/beliefs.js");
const questions = require("../site/assets/statements.js");
const vectors = require("./fixtures/beliefs_vectors.json");

function close(actual, expected, message) {
  assert.ok(Math.abs(actual - expected) <= 1e-9, message + ": " + actual + " vs " + expected);
}
assert.deepEqual(math.BF, vectors.bayes_factors);
assert.deepEqual(math.STATED, vectors.stated_clamp);
assert.deepEqual(math.POSTERIOR, vectors.posterior_clamp);
for (const v of vectors.cases) {
  if ("p0" in v) {
    close(math.own(v.p0, v.evidence), v.own, v.name);
    close(math.trace(v.p0, v.evidence).p, v.own, v.name);
  } else if ("assumption_ps" in v) {
    close(math.effective(v.own_p, v.assumption_ps), v.effective, v.name);
  } else {
    close(math.brier(v.p, v.outcome), v.brier, v.name);
  }
}
assert.equal(questions.length, 30);
assert.equal(new Set(questions.map(q => q.id)).size, 30);
assert.equal(questions.filter(q => q.truth).length, 15);
for (const q of questions) assert.ok(q.why && new URL(q.source).protocol === "https:");
const report = math.scoreQuiz([
  { truth: true, answer: true, confidence: 90 },
  { truth: false, answer: true, confidence: 90 },
  { truth: false, answer: false, confidence: 60 },
]);
close(report.brier, (.01 + .81 + .16) / 3, "mean Brier");
close(report.gap, .8 - 2 / 3, "confidence minus accuracy");
assert.deepEqual(report.bins.map(b => [b.level, b.n, b.right]), [[60, 1, 1], [90, 2, 1]]);
