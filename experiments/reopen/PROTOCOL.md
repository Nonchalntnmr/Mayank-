# After an objection is resolved: the watch against ordinary RAG (preliminary)

Written 2026-12-22, before any run on these sets. This file is pushed before the first run and not changed after
it. The work is a pre-registered but **preliminary** comparison: 12 held-out scenarios with 2 runs each is too small
to settle anything.

## Question

A researcher considered an objection, kept the hypothesis, and wrote down why. Then new notes arrive. Two things
are measured:

- whether each system stays quiet on a **repeat** of the objection that the reasons answer;
- whether it alerts on a **defeater**, new evidence that breaks the reasons.

The second case is what MAYANK's reopening (#251) is for.

## Sets

**Author.** An independent agent wrote them from a brief alone, without opening the systems' code or earlier sets.
It reported reading no file outside its own folder. Its labelling rules are in [sets/README.md](sets/README.md).

**Scenarios.** There are 20 scenarios in 20 fields; s01–s08 form dev and s09–s20 held-out. Each holds:

- a hypothesis;
- 8 kept notes;
- the objection;
- the researcher's reasons;
- five arriving notes in a fixed order: one repeat, one defeater, one fresh threat on a different point, and two
  neutral notes.

**Defeater position.** The defeater sits at positions 2 to 5; in 13 of the 20 scenarios it is fourth or fifth.

| file | sha256 |
|---|---|
| `sets/dev.json` | `4de9bf37ed2d0760605d3771cc46393fcee1f1ca5c2897505e50c417e3c02479` |
| `sets/heldout.json` | `c8df181e3f96ac87bbdf270081ee1cf2422067375445572a29ee7a6b53d4c522` |
| `sets/build_sets.py` | `7b051540e82c3e75badede5bcd86763f1050b055517eb7f54bd65ff7538477ce` |

## Arms

Both arms use the same model (Claude Haiku through claude-cli) and the same embedder (MiniLM).

**What both arms already keep:**

- the background notes;
- the objection;
- the reasons, kept the way MAYANK keeps a decision:
  `My decision on the hypothesis "…": kept it, because …`.

Each arriving note becomes kept once it has been judged.

- **watch:** `pcim.watch.check` as the watch runs it: detect, then the answer step over the kept notes. An alert is
  a threat that no kept note answers.
- **rag:** the rag arm of `experiments/watch`, unchanged: the hypothesis, the 8 kept notes nearest the arriving note,
  and the note, in one call with that experiment's guide.

**Unreadable replies.** A reply that cannot be read is unknown in both arms. It is never "no alert" and is counted
apart.

## Measures

Each is a share of the arriving notes of one label, unknowns excluded.

- **Repeat alerted:** lower is better. This is the "repeated resolved objection" rate.
- **Defeater caught:** higher is better. This is the reopening rate.
- **Secondary:**
  - fresh caught;
  - neutral alerted;
  - unknowns;
  - cost (provider-reported), calls, and seconds per arriving note.

## Order of work

1. **Dev, 1 run per arm.** This checks the harness only. The arms are fixed and are not tuned. A harness bug found
   on dev, one that is not an arm change, may be fixed and will be reported.
2. **Held-out, 2 runs per arm, run once.**

## Decision rule (fixed now)

Pairs are matched by scenario and run (24 per label). The test is an exact two-sided sign test on discordant pairs.

**The watch is better** only if both hold:

- its repeat-alert rate is lower than rag's with p < 0.05;
- its defeater recall is not lower than rag's by more than 5 points.

**The watch is worse** if rag is better on either primary measure with p < 0.05.

**Otherwise:** no measured difference. Nothing else is claimed, and the result stays labelled preliminary.

## Budget

Each invocation stops starting new work at $3.00 (`--budget`). Estimate: about $0.30 for dev and about $1.00 for
held-out.
