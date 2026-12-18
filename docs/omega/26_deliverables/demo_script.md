# Five-minute demonstration script

**Say first:** alpha, no users, fictional companies, no recommendation, no model in this path.

Every command was read in source; none was executed by me. Branch status is stated per step.

| Time | Command | Shows | Branch / status |
|---|---|---|---|
| 0:00 | (none) | Positioning and limits | none |
| 0:30 | `mayank memo tests/fixtures/invest/fictional_pair "Is Northwind Quillworks a better buy than its peer after the last quarter?" --no-model --yes --no-save --out /tmp/memo-demo` | Counts of computed, sourced, model-inference, unsupported claims; contradictions recorded; decisions left to you | **omega/invest, NOT merged**, still being fixed. Real output of this exact command is saved at `experiments/invest/demo/console.txt` on that branch |
| 1:30 | `less /tmp/memo-demo/memo.md` | "Assumptions" block: the metric basis changes which side leads; every line starts with how it is known; "contested" markers | omega/invest |
| 2:30 | `less /tmp/memo-demo/receipt.md` | Actions table: code, 0 model calls; evidence files with sha256; what ran | omega/invest |
| 3:15 | Re-run with `--basis growth-led` into a second folder, then `diff` the two memos | Leader can flip with a stated assumption; run twice with the same inputs and `diff` to show identical bytes | omega/invest |
| 4:00 | `ci audit` | Hash-chained audit verified | On main (`src/pcim/terminal.py:751`) |
| 4:30 | (none) | Limits: contradiction recall 4/8 and the verifier's false alarms are being fixed; synthetic data only; no data connectors | `docs/omega/12_invest_review.md:24`, `29_redteam_thirdeye.md:27` |

Optional, on main, no paid call: `mayank --local "what is 10000 dollars worth after investing at 6 % compounded monthly for 5 years"` (the calculator recognises few phrasings; rehearse first, `experiments/mayank_kernel/RESULTS.md`).

Follow-up questions in the terminal ("times 3" computed by the solvers) and the escalation arbiter are described by the coordinator as existing; I could not confirm their commands on omega/integrate, so they are not in this script.

**Do not claim:** two independent routes (they are not); verification of contradictions as solved; any number from branches still being fixed as final.
