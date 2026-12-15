# Keeps watching: results (heldout, haiku)

Protocol: PROTOCOL.md (committed before this run). 14 scenarios, 3 runs of every arm on each; model haiku through the claude CLI; embedder st:sentence-transformers/all-MiniLM-L6-v2; seed 7; spent $1.8687 as reported by the provider.

| arm | threats caught | through a hidden assumption | decoys alerted | already-answered objections alerted | own unlabelled notes alerted | other fields' notes alerted | cost |
|---|---|---|---|---|---|---|---|
| plain | 93% (274/294) | 96% (81/84) | 28% (75/267) | 67% (44/66) | 16% (72/462) | 1% (3/252) | $0.2878 |
| context | 85% (251/294) | 87% (73/84) | 9% (23/267) | 14% (9/66) | 12% (56/462) | 1% (2/252) | $0.6981 |
| mayank | 89% (262/294) | 88% (74/84) | 19% (51/267) | 27% (18/66) | 18% (81/462) | 1% (3/252) | $0.8829 |

## Per scenario: MAYANK against plain (totals over the runs)

| scenario | caught: plain / mayank | already-answered alerted: plain / mayank |
|---|---|---|
| h01 | 21/21 / 19/21 | 3/3 / 0/3 |
| h02 | 18/21 / 18/21 | 3/3 / 0/3 |
| h03 | 18/24 / 18/24 | 0/3 / 0/3 |
| h04 | 24/24 / 23/24 | 3/3 / 1/3 |
| h05 | 18/21 / 15/21 | 0/3 / 0/3 |
| h06 | 20/24 / 21/24 | 3/6 / 0/6 |
| h07 | 21/21 / 18/21 | 3/6 / 3/6 |
| h08 | 18/18 / 15/18 | 6/6 / 2/6 |
| h09 | 18/21 / 21/21 | 3/3 / 3/3 |
| h10 | 18/18 / 15/18 | 5/9 / 0/9 |
| h11 | 21/21 / 19/21 | 3/3 / 3/3 |
| h12 | 18/18 / 18/18 | 3/6 / 3/6 |
| h13 | 21/21 / 21/21 | 6/6 / 3/6 |
| h14 | 20/21 / 21/21 | 3/6 / 0/6 |

Sign test over scenarios. Fewer already-answered alerts: MAYANK better in 8, worse in 0 (two-sided p = 0.008). Threats caught: MAYANK more in 3, fewer in 7 (p = 0.344).

## Verdict against the protocol

The criterion: against plain, at least 25 points fewer already-answered objections alerted, with recall no more than 5 points lower. Measured: 39 points fewer already-answered alerts; MAYANK's recall 4 points lower. **Met.**

## Addendum (added 2026-12-15, after the run; not pre-registered): intervals

Scenario-cluster bootstrap (14 scenarios resampled with replacement, 20000 draws, seed 7; the runs of a scenario stay together):
- already-answered objections, plain minus MAYANK: 39.4 points, 95% interval 22.7 to 55.1; 4.5% of draws fall below the 25-point criterion;
- threats caught, plain minus MAYANK: 4.1 points, 95% interval -0.7 to 8.7; 34.7% of draws exceed the 5 points the criterion allowed. The recall side of the criterion is met as a point estimate, not shown statistically.

As pre-registered, MAYANK was compared with plain only. Against context (every note re-read), it raises 27% (18/66) of already-answered objections against 14% (9/66), and 19% (51/267) of decoys against 9% (23/267), with recall 89% (262/294) against 85% (251/294).
