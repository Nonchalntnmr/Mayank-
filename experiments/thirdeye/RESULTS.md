# Third Eye: claim verification against records, before and after

Offline, no model call. Embedder `hashing-512` (lexical; a semantic embedder was not run). Sets in `tests/data/`:
- `thirdeye_design.json` (79 cases): written first, used to build and tune claimcheck. In-sample.
- `thirdeye_holdout1.json` (26): written after a first prototype. I saw its results and made generic fixes afterwards (abbreviation-safe sentence split, negation scope, unit alias, number words, closed classes, name swap needs a swap). **Contaminated**: reported, not a final number.
- `thirdeye_holdout2.json` (16): written before the final code and run only after it was frozen. Not tuned on. This is the honest number, and it is small and written by the same author.

Command (change the set name; `BEFORE` = same command with `PYTHONPATH` pointing at origin/main 10b6d73):

    PYTHONPATH=src PCIM_EMBEDDER=hashing-512 python experiments/thirdeye/measure.py tests/data/thirdeye_design.json --misses

"Supported" = state `sourced`. Contradiction recall = truth `contradicted` and state `contradicted`.

| | design (79) before | design after | holdout1 (26) before | after | holdout2 (16) before | after |
|---|---|---|---|---|---|---|
| precision of `sourced` | 0.40 | 0.90 | 0.41 | 1.00 | 0.29 | 1.00 |
| recall of supported + paraphrased | 0.87 | 0.60 | 1.00 | 0.56 | 0.80 | 0.80 |
| contradictions caught | 0/28 | 26/28 | 0/10 | 9/10 | 0/7 | 7/7 |
| false `contradicted` (non-contradicted claims) | 0 | 0/51 | 0 | 0/16 | 0 | 0/9 |
| unsupported called unsupported or partial | 10/21 | 20/21 | 4/7 | 7/7 | 1/4 | 4/4 |

Cost of the change: recall of paraphrase fell on design and holdout1 (the shipped rule called any record sharing two words
"sourced"). Paraphrases without shared words or figures now read `partial` or `unsupported`; with a semantic embedder
(relevance >= 0.5) they read `sourced` with strength `near`, which the interface words as "close, may not say it". Paraphrase
is not shown as aligned support. Strong (`aligned`) sourced: design 17 (16 right).

Remaining misses (design): "metformin" for "lisinopril" (a lowercase swap, no rule), "autumn" for "spring" now caught by the closed
class; "All of the budget" is `partial` not `contradicted`; one lexical coincidence stays `near`. Holdout1: "kept live and
never reversed" (no antonym pair). Holdout2: one paraphrase ("You may not keep animals" for "pets are not allowed").
Rules do not read meaning: unit conversion, implied negation and synonyms are not caught.

Timing (agent 10's `bench_text.py`, this machine): split_claims 20,000 lines 1.1 ms (target 5 ms); match 12 claims x 1000 records
87 ms warm (target 100 ms; the first call also embeds the records, once per record text per process).
