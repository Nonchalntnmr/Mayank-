# Benchmarks

Earlier results: `docs/ENGINEERING_LEDGER.md` section 2 and `docs/CI_BENCHMARKS.md`. This page holds the 2026-12-24 runs.

## The front door, on requests written blind

`experiments/front_door/`. A separate agent wrote 80 requests with sums (50 with an answer, 30 without) and 80 that
do or do not want something done, without seeing the code. The branch was committed before the set was opened.

| | main `4b6a5f6` | branch, first run (blind) | branch, after reading the set (**not blind**) |
|---|---|---|---|
| right | 8 | 13 | 24 |
| wrong | 3 | 0 | 0 |
| answered though it had no answer | 1 | 0 | 0 |
| left to a model | 39 | 37 | 26 |
| wanted or asked, read correctly | 55/80 | 79/80 | 79/80 |

Limits: one author, a model, English only. The author's covering note quoted about ten of the requests before the
freeze; no rule was changed between that note and the run. 0 wrong of 13 leaves an upper bound near 21% (95%).

    PYTHONPATH=src python experiments/front_door/run.py

## The same 50 sums, asked of a model directly

Claude Haiku 5.5 through the Claude CLI, one run, after the set had been read.

| | right | wrong | declined | model calls | median time | list price |
|---|---|---|---|---|---|---|
| asked directly | **50** | 0 | 0 | 50 | 1.28 s | $0.0083 |
| MAYANK: computed here, else read by the model and checked | 31 | 0 | 19 | 26 | 0.69 s | $0.0096 |

**Asking directly was better.** Most of the 19 were declined because the reading check refuses constants the person did
not say (100 in a percentage, 60 in an hour). At the front door a sum that is not read locally goes to a model as a
plain question, so a person sees an answer, not a refusal; the refusal is the kernel path's.

    PCIM_HOME=$(mktemp -d) PYTHONPATH=src python experiments/front_door/models.py haiku out.json

## The demonstration, live

Three runs of `mayank demo --live` (Haiku, seven made-up notes, one later note): 3 of 3 found both planted threats, 0
raised the two irrelevant notes, 3 of 3 raised the later note. 5 calls and about $0.007 for the first reading.
Transcripts: `experiments/demo/school/`. The notes were written to contain these threats, so this shows that the flow
works, not how well it finds threats in real notes.

## Tests

| | passed | failed |
|---|---|---|
| main at the start | 2,840 | 0 |
| branch at the end | 2,914 | 0 |

Not measured in this sprint: planning quality, unnecessary questions, recovery rates, coding goals, any human outcome.
