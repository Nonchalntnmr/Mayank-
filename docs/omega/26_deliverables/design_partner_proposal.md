# Design-partner proposal (draft; fee, term and legal wording in [brackets] are open)

**Status of the product.** Alpha, one builder, no users, human pilot not run. The memo workflow (`mayank memo`) is on branch omega/invest and still being fixed. It is a research aid that checks documents you supply; it gives no buy, sell or hold recommendation.

## 1. Pilot scope
- 6 to 8 weeks, [fee: HYPOTHESIS, set after discovery calls].
- One workflow: comparative memo and claim check over your own documents (filings, transcripts, notes, price files you may share).
- Out of scope: licensed data feeds, tables-from-PDF extraction, multi-user use, model-written text (not built).

## 2. Your documents and data residency
- Runs on your analysts' own Mac or Linux machines; store encrypted locally (`README.md:6`).
- Core memo path uses no model (`--no-model`): documents do not leave the machine.
- Any model use is opt-in per provider; the audit chain records what left (`src/pcim/terminal.py:751`). Residency equals your chosen provider's; no region control exists. A local model keeps data on the machine, with unmeasured quality.
- At pilot end the store is deleted and the audit chain exported to you.

## 3. Acceptance criteria (proposed; signed before any run, an independent person seeds and scores)
| # | Criterion | Measure | Proposed bar (HYPOTHESIS) |
|---|---|---|---|
| A1 | Numbers traceable | Share of memo figures whose quote appears verbatim at the named file and line | 100% (reviewed 26/26 and 24/24 on fictional files, `docs/omega/12_invest_review.md:20`) |
| A2 | Seeded contradictions found | Recall on N planted in your documents | Set after the fix; currently 4/8 (`12_invest_review.md:24`) so not met today |
| A3 | False contradiction rate | Supported claims wrongly called contradicted | At most [x]%; the verifier's red-team figure is 29%, fix in progress (`29_redteam_thirdeye.md:27`) |
| A4 | Leader stability disclosed | Every outcome-changing assumption shown before the verdict | 100% |
| A5 | Reproducible | Same inputs, identical bytes | 100% |
| A6 | Time | Paired timed task vs your manual process | at least [25]% lower median |
| A7 | Data path | Documents sent to unapproved providers | 0, checked from the audit chain by your reviewer |
| A8 | Willingness | You state, in writing and before results, a buy price if A1 to A7 hold | recorded only |

A2 or A3 failing ends the claim that this verifies investment documents.

## 4. Timeline
Wk 0 terms, consent, data-path approval. Wk 1 install, 20+ of your past claims with sources, independent seeding. Wk 2 to 5 runs and timed sessions. Wk 6 scoring by the independent checker. Wk 7 to 8 report, exit interview.

## 5. You provide
An owner; a reviewer; 20 or more shareable past claims with source documents; two timed analyst sessions; a security contact; the model account if any is used.

## 6. MAYANK provides
Install and weekly support; every run's receipt (`experiments/invest/demo/receipt.md` on omega/invest shows the format); audit export; a written results report including failures; nothing about you published without written consent.

## 7. Exit criteria
Stop if: A2 or A3 fails after one fix cycle; any A7 violation; partner withdraws. Continue to a paid licence discussion only if A1 to A7 are met and A8 is recorded. No commitment either way.
