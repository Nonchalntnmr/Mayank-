# Long-term memory retrieval: before and after (offline, no model call)

Design and reasons: `docs/omega/04_memory.md` (on omega/integrate). Set: `tests/fixtures/recall_set.py`
(41 fictional records, 28 queries). Run: `PYTHONPATH=src python experiments/recall/run_eval.py --embedder <name> --out <file>`.
Results: `results-hashing-512.json`, `results-minilm.json` (MiniLM cached locally, run with `HF_HUB_OFFLINE=1`).

**Honest labels.** The 20 `dev` queries are in-sample: they were written with the first measurement, and the lexical
weight (0.25) came from the prototype on them. The 8 `held` queries were written afterwards, before the new code was
scored; no setting was chosen on them. Eight queries is a small sample: read the held column as a direction.

recall@5 / MRR (dev | held):

| path | hashing-512 | MiniLM |
|---|---|---|
| before: `memory.search` | 0.517/0.464 \| 0.438/0.268 | 0.958/1.000 \| 1.000/1.000 |
| before: `mayank.search` as on main (history included) | 0.592/0.438 \| 0.375/0.240 | 0.958/0.877 \| 1.000/1.000 |
| after: `mayank.search` (current only) | 0.592/0.471 \| 0.375/0.240 | 0.958/0.910 \| 1.000/1.000 |
| after: `recall` | 0.592/0.481 \| 0.438/0.386 | 0.958/1.000 \| 1.000/1.000 |

Superseded rows in the top 5 over all 28 queries: `mayank.search` before 9 (hashing) / 7 (MiniLM), after 0 / 0.
MRR on the 3 changed-fact queries, `mayank.search`: hashing 0.215 -> 0.361, MiniLM 0.708 -> 0.875 (the D1 target of 0.9
was missed: mayank's own word-share term still ranks one stale-adjacent record above the current one; `recall` reaches 1.0).

Context (`select_context`, budget 1200, two paraphrased duplicate diet notes added):

| | relevant records present | avg tokens | avg items |
|---|---|---|---|
| hashing, before = after | 0.964 | 508 | 36.7 |
| MiniLM before | 1.000 | 492 | 35.6 |
| MiniLM after `compact` | 0.935 | 168 | 12.1 |

Compaction is a no-op with the hashing embedder by design: dropping on a lexical ranking removed half the relevant
notes in the first run (0.488 present), and its paraphrased duplicates are not within the 0.8 fold cosine, so only
exact-ish duplicates fold. With MiniLM tokens fall by two thirds, one of the three diet notes is sent on food queries
and the peanut constraint is always present; the design target of 0.95 relevant records present was missed (0.935).

Not done: D3 (contradiction candidates for unkeyed notes), so unkeyed contradictions are still not detected.
