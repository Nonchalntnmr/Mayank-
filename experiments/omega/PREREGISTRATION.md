# OMEGA offline evaluation (scoped): preregistration

Written before any arm was run. Offline only: no model call, no network. This is the scoped version of
`docs/omega/12_evaluation_plan.md` (Part 2.4): it measures only what the integration changes, run twice
(before = origin/main at 10b6d73, after = the integrated checkout) on the same tasks.

## What this is and is not

A regression and mechanism test on constructed fixtures with known truth. It says nothing about any real
model, nothing about real users, and nothing about T3 (injected failures and interrupts), which is **not built**
(see "Not built"). The sets were written by the harness author, after reading `horizon/verify.py` and its
documented states, and before running any arm. They were not tuned against any arm. They are independent of the
sets used to tune the new Third Eye states, which this author did not open.

## Frozen inputs (sha256 recorded before the first run)

| file | sha256 |
|---|---|
| `sets/t2_claims.json` (66 cases) | `578f8c48fa92549540dc9f152be06872c674a5e0d3e05134048510cbfe3fb6b6` |
| `sets/t7_followups.json` (12 pairs) | `9ae80345648a61b483f4209a7a8a8ce98ce2b32ec9abdb1cc10721a83aa1e88b` |
| `sets/build_t2.py` (generator, seed 20261217) | `1da4e21a602a0cd872c6c26babc0466da2c47a17822339f71372d4ebbfa6f59e` |

`run.py` records the hashes it finds at run time; `report.py` refuses to pair two results with different hashes.
Fixed seed for T1: 7. Embedder: `hashing-512` (the default offline). The same embedder is used before and after.

## Tracks, metrics, definitions

**T2. Third Eye claim states** (66 cases: supported 12, contested 10, unsupported 12, contradicted 20 [number 8,
negation 6, attribute 6], partial 12). Each case is a small store of records plus one claim, run through
`horizon.verify.match`. Reported `state` is compared to the truth class:
- supported -> `sourced`; contested -> `contested`; unsupported -> `unsupported`;
- contradicted -> `contradicted` (a state that exists only in the integrated code);
- partial -> `partial` (same).

Metrics (Wilson 95% intervals):
- exact accuracy over all 66, and per class recall;
- **contradiction recall (strict)**: contradicted cases reported `contradicted` (expected 0/20 before, by construction);
- **not-sourced rate on contradicted** and **false-support rate**: share of contradicted, partial and unsupported
  claims reported `sourced`. This one is comparable across both checkouts;
- **precision of `sourced`**: of claims reported `sourced`, the share whose truth is supported;
- recall of supported, of contested, of unsupported.

**T1. Kernel solvers, regression.** 160 generated scenarios (seed 7) plus held-out v1 and v2 through
`kernel.bench.run_arm(..., "full")`, fixture models, no network. Metric: per-item `ok`. It is a regression
check: the integration should not change any item.

**T7. Follow-ups** (12 pairs: 6 calculation, 6 conversational), mock test double. `MockAdapter.generate` is spied.
- `prior_in_prompt`: after asking q1 then q2, a distinctive token of q1 (`token`, or q1's number words) appears in a
  prompt sent for q2. Measured twice: plain `Runtime.ask(q2)` (the baseline, measurable before and after) and
  `Runtime.ask(q2, follow=True)` (`not_available` if the signature has no `follow`).
- `calc_correct`: for calculation pairs, the expected number appears in the follow-up turn's answer text (follow=True),
  and, as a baseline that exists in both checkouts, `kernel.solvers.solve(q2)` on the bare follow-up returns it.

**T3: not built.**

## Hypotheses and decision rules (fixed now)

Tests: exact two-sided McNemar on per-case paired outcomes (before vs after); Wilson intervals for rates.

| ID | Hypothesis | Rule for "supported" |
|---|---|---|
| H1 | The integrated Third Eye detects contradictions | strict contradiction recall after >= 14/20 (0.70), and McNemar vs before p < 0.05 |
| H2 | It does not call a contradicted, partial or unsupported claim `sourced` | false-support rate after <= 0.10 of those 44 cases, and not above before |
| H3 | No regression on easy classes | recall of supported, of contested, of unsupported each >= before minus 1 case |
| H4 | `sourced` is trustworthy | precision of `sourced` after >= 0.90 and >= before |
| H5 | Partial claims are recognised | partial recall after >= 6/12 |
| H6 | The solvers did not change | T1: zero items whose `ok` differs |
| H7 | Follow-ups carry the earlier question | `prior_in_prompt` (follow=True) >= 10/12; and > the plain baseline by McNemar p < 0.05 |
| H8 | Follow-up calculations are computed | `calc_correct` (follow=True) >= 5/6 |

A hypothesis whose feature is `not_available` in a checkout is reported as such, never as a failure or a pass.
Any hypothesis that fails is reported as failed; thresholds are not changed after the "before" run. Predictions
about "before" (stated now): H1 strict recall 0/20, a high false-support rate on number, negation and attribute
contradictions (the 3-claim probe in `docs/omega/12_evaluation_plan.md` 1.3 returned `sourced` for all three),
`prior_in_prompt` plain baseline near 0/12, and bare-follow-up `solve` 0/6.

## Not built

T3 (injected failures, interrupts), the personalisation track (T4), the investment track (T5), the asking track
(T6), the simulated-model arms D/T/M0/O. See the plan.
