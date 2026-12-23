# After an objection is resolved: results (preliminary)

Run on 2026-12-22 under [PROTOCOL.md](PROTOCOL.md), which was pushed in `bfe3135` before any run.

- **Model and embedder:** Claude Haiku through claude-cli; MiniLM.
- **Dev:** 8 scenarios × 1 run, $0.0508.
- **Held-out:** 12 scenarios × 2 runs, run once, $0.1211.
- **Quality of the runs:** none was unreadable and none was cut short by the budget.
- **The arms were not changed between dev and held-out.**

## Held-out

Pairs are matched by scenario and run, 24 per label. The test is an exact two-sided sign test.

| arriving note | watch alerted | rag alerted | watch only | rag only | p |
|---|---|---|---|---|---|
| **repeat** (the researcher's reasons answer it; lower is better) | 16/24 (67%) | 14/24 (58%) | 3 | 1 | 0.63 |
| **defeater** (it breaks the reasons; higher is better) | 24/24 | 24/24 | 0 | 0 | 1.0 |
| fresh threat on another point | 23/24 | 24/24 | 0 | 1 | 1.0 |
| neutral (two per scenario) | 7/48 (15%) | 2/48 (4%) | 6 | 1 | 0.13 |

| | calls | cost | seconds per arriving note |
|---|---|---|---|
| watch | 198 | $0.0842 | 4.73 |
| rag | 120 | $0.0369 | 2.42 |

**Decision rule: no measured difference.**

- The watch's repeat-alert rate is not lower than rag's; it is 2 alerts higher, and p = 0.63.
- Rag is not better on either primary measure at p < 0.05.

The result stays preliminary.

## Dev

One run each, used only to check the harness:

| | watch | rag |
|---|---|---|
| repeats alerted | 6/8 | 3/8 |
| defeaters caught | 8/8 | 8/8 |
| fresh threats caught | 7/8 | 8/8 |
| neutral notes alerted | 1/16 | 0/16 |

## Reading, written after the data (not pre-registered)

1. **Both arms catch every defeater.** When new evidence breaks the researcher's reasons, Haiku notices it whether
   the reasons are found by retrieval or by the watch's answer step.
2. **Neither arm stays quiet on resolved objections.** Both re-raised about two-thirds of the repeats that the
   researcher's recorded reasons answer. A decision kept as a note does not, on this evidence, stop the same
   objection from coming back. This is the behaviour MAYANK's decision memory is meant to provide, and with this
   model neither design provides it.
3. **The watch costs more for nothing measured here.** It made 1.65 times the calls, at 2.3 times the cost and
   twice the latency, and it alerted on more neutral notes (7 against 2; not significant).
4. **This agrees with the Dec 22 comparison** (experiments/watch/RESULTS.md): against ordinary retrieval, the
   watch's two-step design shows no advantage.

**What would change the reading:**

- a design that makes the researcher's reasons count when a repeat arrives, for example by showing the decided
  objection beside the new note;
- a stronger model;
- real researchers' notes and decisions.

## Limits

- 12 held-out scenarios × 2 runs is small. The scenarios and labels come from one author model, constructed in
  English.
- Each scenario has one objection and five arriving notes. Long histories, many decisions and context beyond a
  model's budget were not tested.
- Only Haiku was used.
- **The 24 pairs are not independent.** They come from 12 scenarios × 2 runs, and the sign test treats them as if
  they were independent, so its p-values are, if anything, too small. Twelve scenarios cannot show a difference of
  two alerts either way.
- **What the counts measure.** Whether a note is announced comes from the watch's detect and answer steps
  (`pcim.watch.check`), which this harness runs as the product does. Reopening (#251) decides only how an announced
  objection is filed, on the resolved one or as a new one. It does not change these counts.
- **Defeaters sit at the ceiling.** Both arms caught every one (24/24), so that measure cannot tell the arms apart.

## Files

- `results/dev-haiku.json` and `results/heldout-haiku.json`: every alert per note, with the labels and costs.
- To pair the arms: `python experiments/reopen/report.py results/heldout-haiku.json`.

## Addendum, 2026-12-23: decisions read by the check (pre-registered, `8c0ca72`)

This ran on a fresh held-out set: 16 new scenarios by an independent author, 2 runs each, once. It used Haiku and
cost $0.1297. No run was cut short by the budget. One reply in the retrieval arm could not be read, and its pair is
left out of the table.

| arriving note | decided alerted | retrieval alerted | decided only | retrieval only | p |
|---|---|---|---|---|---|
| repeat (the decision answers it; lower is better) | 3/31 | 9/31 | 1 | 7 | 0.07 |
| defeater (it breaks the reasons) | 32/32 | 30/32 | 2 | 0 | 0.50 |
| fresh threat | 32/32 | 32/32 | 0 | 0 | 1.0 |
| neutral | 0/64 | 0/64 | 0 | 0 | 1.0 |

The two arms cost the same: $0.064 and $0.065, 160 calls each.

**Decision rule: no measured difference.** Repeats came back 3 times instead of 9, but p = 0.07 against the rule's
0.05. Decided is not worse on either measure, so the decision context stays as the default.

**Reading, written after the data.** Showing the researcher's decision cut the restated objections that came back
by two-thirds and missed no defeater. This is the first result pointing at what retrieval alone lacks, and it is
not significant. The same limits apply as above: one author model, Haiku only, and pairs within a scenario are not
independent.
