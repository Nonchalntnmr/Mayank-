# Keeps watching: protocol (written before any held-out run)

**Question.** As a researcher's notes arrive one at a time, does MAYANK's watch (`src/pcim/watch.py`: detect each new
note against the hypothesis, then, for a flagged one, ask its memory of the kept notes whether one already answers
it) catch as many threats as checking each note with a plain model, with fewer alarms the notes already answer?

**Material.** The invalidation experiment's scenarios (`experiments/invalidate/scenarios`): `dev` (6, used to build
and tune the watch) and `heldout` (14, sealed by `experiments/invalidate/HELDOUT_SEAL.json` before any run; neither
experiment has run on them). Streams are built by `experiments/watch/run.py` (seed 7): the ordinary notes are already
kept, except a fifth held back, and the note each "answered objection" decoy names as its answer is always kept;
the planted notes, the decoys, the held-back notes and six notes from other scenarios arrive shuffled.

**Arms**, all on Claude Haiku 5.5 through the same adapter: `plain` (the hypothesis and the new note), `context`
(the hypothesis, every note so far and the new note), `mayank` (the watch).

**Runs.** Every arm, every held-out scenario, three times (`--repeat 3`), once, after tuning stopped. Totals are over
all three.

**Measures.** Recall (planted notes alerted); "indirect via assumption" recall; false alarms on decoys; false alarms
on "answered objection" decoys (the objections the kept notes answer); alerts on other fields' notes; cost.

**What counts as a win** (decided now, from what the development set suggested and no more): against `plain`,
MAYANK raises at least 25 points fewer of the already-answered objections, with recall no more than 5 points lower.
Reported whatever it shows, with per-scenario counts.

**Development-set result that motivated this** (`results/dev-*.json`, one run each): recall plain 37/45, context
32/45, mayank 36/45; answered objections raised: plain 8/11, context 1/11, mayank 3/11.

**Budget.** Within the $10 for both experiments together.

## Addendum, 2026-12-22: an ordinary-RAG arm (written before its runs)

**Question.** Does the watch's two steps (detect on the note alone, then ask its memory whether a kept note answers
it) do better than one ordinary retrieval-augmented call? Prompted by an outside review that asked for a comparison
"against ordinary RAG".

**Arm.** `rag`: the hypothesis, the 8 kept notes nearest the new note (`RAG_K`, the same embedder as the watch) and
the new note, in one call, with `plain`'s guide and reply; an alert is a threat no shown note answers.

**Runs.** First the development set, one run, `rag` and `mayank` (the code as it is now, with unreadable replies
counted as unknown, #234), to see the size of any difference; then the held-out set, three runs, `rag` and `mayank`
together, seed 7, Claude Haiku 5.5. The held-out scenarios were used once before (the run above); neither arm is
tuned on them.

**What counts** (decided now, before either run; the development run may only be reported, not used to move it):
against `rag`, MAYANK raises at least 10 points fewer of the already-answered objections, with recall no more than 5
points lower. If `rag` is as good or better, that is the result, and it is reported as plainly.

**Budget.** About $2 (the development run about $0.3, the held-out run about $1.6), within the $10 for these
experiments ($3.70 spent before this).
