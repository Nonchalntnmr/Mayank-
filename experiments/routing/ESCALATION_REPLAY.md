# Dispute escalation: offline replay (post hoc)

**Status: post hoc, not evidence.** The escalation design (`docs/omega/06_routing.md`) was written after reading these
rows, so this replay cannot confirm it. It is an estimate and a regression guard on the comparator. The claim must be
tested on the frozen replication set (`experiments/confidently_wrong_v2/sets/replication.json`) in a live run.

Command (no model is called; fresh `PCIM_HOME`):

    PCIM_HOME=/private/tmp/claude-501/omega/a06/home PCIM_EMBEDDER=hashing-512 PYTHONPATH=src \
      python experiments/routing/escalation_replay.py [--cap 0.25]

Data: `experiments/confidently_wrong_v2/results/test-live/rows.jsonl` (the 104 MAYANK runs with status `disputed`). The
arbiter is each task's recorded sonnet-alone answer, at that row's recorded cost: an independent sample from a model
already in the room, not a stronger one. Real code under test: `pcim.kernel.escalation.escalate` and `kernel.agents.agree`.

| run | resolved (corroborated 2 of 3) | resolved and right | skipped | still disputed | extra cost |
|---|---|---|---|---|---|
| uncapped | 45 | 45 | 26 | 33 | $2.17 |
| `--cap 0.25` (the run's recorded spend counts) | 44 | 44 | 28 | 32 | $1.92 |

Both runs resolve 0 answers that are not right (the 3-4 "resolved but not right" cases of the first design pass were two
non-answers agreeing; the shipped rule does not corroborate a non-answer). The design note's earlier figure of 53 resolved
for $3.58 came from a looser skip rule and counted agreed non-answers; the shipped rule is stricter and resolves fewer.
Limits: 45 resolved cases give a 95% upper bound on a vouched-wrong rate near 8%; the skip rule (`is_non_answer`) skips 26
disputes, some of which a model could have resolved.
