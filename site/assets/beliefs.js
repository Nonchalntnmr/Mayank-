// The arithmetic behind the sandbox: belief updates in log-odds, assumptions that cap a belief, and
// the Brier score. Every function is pure. The same numbers are pinned by
// tests/fixtures/beliefs_vectors.json, which ALTER's belief engine is checked against too, and
// tests/test_site_beliefs.cjs holds this file to every case within 1e-9.
//
// A classic script, so the browser and Node can both load it: window.AlterMath in a page,
// require("site/assets/beliefs.js") in Node.
(function (root, factory) {
  "use strict";
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.AlterMath = api;
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  // How much more likely the evidence is if the belief is true than if it is false (a Bayes factor).
  const BF = Object.freeze({ slight: 1.5, moderate: 3, strong: 10 });
  const STATED = Object.freeze([0.01, 0.99]);      // a stated confidence is kept inside this range
  const POSTERIOR = Object.freeze([0.001, 0.999]); // an updated belief never reaches certainty
  const LEVELS = Object.freeze([50, 60, 70, 80, 90, 99]); // the quiz's confidence choices, in percent

  const clamp = (x, lo, hi) => Math.min(hi, Math.max(lo, x));
  const logit = p => Math.log(p / (1 - p));
  const sigmoid = x => 1 / (1 + Math.exp(-x));

  function weight(direction, strength) {
    if (!Object.prototype.hasOwnProperty.call(BF, strength)) throw new Error(`unknown strength: ${strength}`);
    if (direction === "supports") return Math.log(BF[strength]);
    if (direction === "contradicts") return -Math.log(BF[strength]);
    throw new Error(`unknown direction: ${direction}`);
  }

  // P(belief | its assumptions hold): the stated prior, then each evidence item by Bayes' rule in log-odds.
  // evidence is a list of [direction, strength] pairs.
  function own(p0, evidence) {
    let sum = 0;
    for (const [direction, strength] of evidence) sum += weight(direction, strength);
    return clamp(sigmoid(logit(clamp(p0, STATED[0], STATED[1])) + sum), POSTERIOR[0], POSTERIOR[1]);
  }

  // The same computation, step by step, for the page to print. steps[k].p equals own(p0, evidence[0..k]).
  function trace(p0, evidence) {
    const stated = clamp(p0, STATED[0], STATED[1]);
    const prior = logit(stated);
    const steps = [];
    let sum = 0;
    evidence.forEach(([direction, strength], k) => {
      const w = weight(direction, strength);
      sum += w;
      const x = prior + sum;
      steps.push({ k, direction, strength, factor: BF[strength], weight: w, logOdds: x,
                   p: clamp(sigmoid(x), POSTERIOR[0], POSTERIOR[1]) });
    });
    const x = prior + sum;
    return { p0, stated, clamped: stated !== p0, prior, steps, logOdds: x, raw: sigmoid(x),
             p: clamp(sigmoid(x), POSTERIOR[0], POSTERIOR[1]) };
  }

  // Assumptions are necessary and independent (a noisy-AND):
  // P(belief) = P(belief | all hold) × the product of P(each assumption).
  function effective(ownP, assumptionPs) {
    let out = ownP;
    for (const a of assumptionPs) out *= a;
    return out;
  }

  // (probability − outcome)², outcome 1 if it held and 0 if it failed. 0 is perfect; always saying 50% earns 0.25.
  function brier(p, outcome) {
    return (p - outcome) ** 2;
  }

  // The calibration quiz. Each answer is { truth, answer, confidence }: whether the statement is true,
  // what the visitor said, and how sure they were (50 to 99). The probability scored is the one the
  // visitor gave to "true".
  function scoreQuiz(answers) {
    const bins = LEVELS.map(level => ({ level, n: 0, right: 0 }));
    let right = 0, confidence = 0, total = 0;
    const items = answers.map(a => {
      const c = a.confidence / 100;
      const pTrue = a.answer ? c : 1 - c;
      const score = brier(pTrue, a.truth ? 1 : 0);
      const ok = a.answer === a.truth;
      right += ok ? 1 : 0;
      confidence += c;
      total += score;
      const bin = bins.find(b => b.level === a.confidence);
      if (bin) { bin.n += 1; bin.right += ok ? 1 : 0; }
      return { ok, pTrue, brier: score };
    });
    const n = answers.length;
    const accuracy = n ? right / n : 0, meanConfidence = n ? confidence / n : 0;
    return { n, right, accuracy, meanConfidence, gap: meanConfidence - accuracy, brier: n ? total / n : 0,
             items, bins: bins.filter(b => b.n > 0).map(b => ({ ...b, rate: b.right / b.n })) };
  }

  return Object.freeze({ BF, STATED, POSTERIOR, LEVELS, clamp, logit, sigmoid, weight, own, trace, effective,
                         brier, scoreQuiz });
});
