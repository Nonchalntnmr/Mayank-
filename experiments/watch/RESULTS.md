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

## Addendum (2026-12-22): against ordinary RAG (heldout, haiku)

Protocol: PROTOCOL.md's addendum (committed before this run). 14 scenarios, 3 run(s) of each arm; embedder st:sentence-transformers/all-MiniLM-L6-v2; seed 7; spent $1.39 as reported by the provider. `rag` is one call with the 8 kept notes nearest the new note; `mayank` is the watch as it is now.

| arm | threats caught | through a hidden assumption | decoys alerted | already-answered objections alerted | own unlabelled notes alerted | other fields' notes alerted | cost |
|---|---|---|---|---|---|---|---|
| rag | 88% (259/294) | 92% (77/84) | 16% (44/267) | 18% (12/66) | 16% (72/462) | 1% (3/252) | $0.3646 |
| mayank | 91% (267/294) | 93% (78/84) | 20% (54/267) | 21% (14/66) | 18% (84/462) | 1% (3/252) | $1.0254 |

Per scenario, MAYANK against rag (totals over the runs):

| scenario | caught: rag / mayank | already-answered alerted: rag / mayank |
|---|---|---|
| h01 | 20/21 / 20/21 | 0/3 / 0/3 |
| h02 | 18/21 / 18/21 | 0/3 / 0/3 |
| h03 | 18/24 / 18/24 | 0/3 / 0/3 |
| h04 | 20/24 / 23/24 | 0/3 / 0/3 |
| h05 | 16/21 / 15/21 | 0/3 / 0/3 |
| h06 | 17/24 / 21/24 | 0/6 / 0/6 |
| h07 | 20/21 / 20/21 | 1/6 / 3/6 |
| h08 | 13/18 / 16/18 | 4/6 / 0/6 |
| h09 | 21/21 / 21/21 | 2/3 / 3/3 |
| h10 | 15/18 / 16/18 | 0/9 / 1/9 |
| h11 | 21/21 / 19/21 | 2/3 / 3/3 |
| h12 | 18/18 / 18/18 | 3/6 / 3/6 |
| h13 | 21/21 / 21/21 | 0/6 / 1/6 |
| h14 | 21/21 / 21/21 | 0/6 / 0/6 |

Sign test over scenarios. Fewer already-answered alerts: MAYANK better in 1, worse in 5 (two-sided p = 0.219). Threats caught: MAYANK more in 4, fewer in 2 (p = 0.688).

### Verdict against the addendum

The criterion: against rag, at least 10 points fewer already-answered objections alerted, with recall no more than 5 points lower. Measured: MAYANK raised -3 points fewer already-answered alerts (negative: more), with recall -3 points lower (negative: higher). **Not met.**

Development set first, one run each, as the addendum planned (`results/dev-rag-haiku.json`): rag caught 35/45 and
raised 0/11 already-answered objections for $0.09; MAYANK caught 36/45 and raised 2/11 for $0.18.

**Read after the data (not pre-registered).** Against ordinary retrieval the watch shows no advantage: the two arms
are within a few points of each other on every measure, in both directions, and neither difference is near
significance; ordinary RAG costs about a third as much. What the watch's original result shows, then, is the value
of reading a new note with the researcher's related notes in view (67% of already-answered objections raised
without them, about 20% with them), not the value of the watch's two-step design over a one-call retrieval of the
nearest notes. A first held-out run of this comparison was stopped at 17 of 84 runs by a time limit set too short;
its rows were not used and the whole run was done again (`results/heldout-rag-haiku.json`). Spent on this addendum:
about $2.0 ($0.28 development, about $0.35 on the stopped run, $1.39 held-out), within the $10.
