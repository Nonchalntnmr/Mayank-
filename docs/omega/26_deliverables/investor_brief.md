# MAYANK investor brief (draft, two pages)

Status labels: **MEASURED** (result file exists), **REVIEWED** (independent review, not a pre-registered experiment), **IN PROGRESS** (being fixed; not final), **REPORTED** (stated by the coordinator; I did not find a result file on omega/integrate), **HYPOTHESIS** (no evidence). No customers, revenue, partnerships or traction exist and none is implied. The human pilot has not run (`docs/PROJECT_CONTEXT.md:78-79`).

## Problem
An analyst's comparison or claim gets reviewed by someone who asks: where does each number come from, what in the record contradicts it, and which choices decided the answer? Generic assistants answer fluently but do not show a traceable source for every figure. Licensed-data platforms win on data and connectors (`docs/omega/27_competition.md`, section 3), so we do not compete there.

## Wedge
Verification over documents the user supplies, run locally, with no model required for the core path: `mayank memo FOLDER "question" --no-model` (branch omega/invest, **IN PROGRESS**, not merged). The niche is checking, not data coverage (`27_competition.md`, section 4, item 2). The output makes no buy, sell or hold call.

## What is built
- Every number is traced to a file, a line and a verbatim quote. **REVIEWED:** 26/26 and 24/24 facts quote the real line (`docs/omega/12_invest_review.md:20`).
- Each calculation is evaluated two ways (float and exact fraction). These are **not independent routes**; they catch arithmetic slips, not wrong inputs (`12_invest_review.md:21`).
- Claim tags are set by code: computed, sourced, model-inference, unsupported. Demo run on invented companies: 32 computed, 20 sourced, 4 model-inference, 3 unsupported, 5 contradictions recorded, 8 decisions left to the user (`experiments/invest/demo/console.txt` on omega/invest).
- A question is asked only when the answer changes which side leads; output is byte-for-byte reproducible (coordinator statement; demo files on omega/invest).
- Local-first, per-provider consent, hash-chained audit (`README.md:6`, `src/pcim/terminal.py:751`).

## Measured evidence, with status
| Item | Result | Status | Source |
|---|---|---|---|
| Planted contradictions found by the memo tool | 4/8 recall; fix in progress | **REVIEWED, below target, IN PROGRESS** | `12_invest_review.md:24` |
| Third Eye claim verifier on origin/main | 0/56 contradictions caught | **MEASURED** | `docs/omega/29_redteam_thirdeye.md:16-17` |
| Same, fixed branch, red team's 130-case set | recall 37/56 (0.66); precision of "sourced" 0.51; 12 of 42 supported claims wrongly called contradicted (29%) | **IN PROGRESS.** A final measurement on an unseen second set is pending; quote no number as final | `29_redteam_thirdeye.md:16-17, 25-27` |
| Research watch vs paste-into-chat, synthetic notes | 39 points fewer already-answered objections; 4 points lower recall (interval spans zero) | **MEASURED**, not finance | `experiments/watch/RESULTS.md` |
| Memory: superseded rows in top 5 | 9 to 0 on 28 labelled queries | **REPORTED** | no file located |
| Context selection at 50k records | 504 ms to 122 ms | **REPORTED** | no file located |
| Disagreement arbiter | 44 of 104 disputes resolved, all correctly, +$1.92, post-hoc replay; never labelled "verified" | **REPORTED** | no file located |

Every result so far is on synthetic or non-financial documents, a single builder's alpha, one model family for live calls.

## What is not built
Model stages of the memo workflow; filing ingestion beyond text (no tables, no XBRL, no EDGAR connector); any licensed data; multi-user, access control, external security review; any measurement on real analyst documents; any user. A one-off test is not better than one good prompt (`experiments/invalidate/RESULTS.md`).

## Risks
Incumbents with data and customers can copy status labels and quote checking in weeks (`27_competition.md`, "What is easy to copy"). Contradiction recall is not yet adequate. False contradiction alarms cost reviewer trust. Single-person alpha. Regulatory wording (research aid, not advice) not yet cleared by counsel. Default model path depends on a third-party CLI whose commercial terms are unchecked.

## Plan and the ask (all provisional)
1. Close contradiction recall and false-alarm gaps; re-measure on a sealed set.
2. Build a filing-shaped evidence set; pre-register a seeded-defect test.
3. Run 2 to 4 paid design-partner pilots (see `design_partner_proposal.md`).

Ask: **[amount]** at **[instrument / valuation cap]**, **[term]**, to fund **[months]** of **[headcount]**. Use of funds, milestones and kill rules: **[to be set by the founder]**. Pricing is a **HYPOTHESIS** to be tested after pilot value data exists; no price has been tested with any buyer.
