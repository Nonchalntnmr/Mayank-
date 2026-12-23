# MAYANK on itself

On 2026-12-22, MAYANK's real pipeline was run on two of the founder's claims. The script is
[`scripts/dogfood/mayank_on_itself.py`](../../scripts/dogfood/mayank_on_itself.py).

- **What ran.** `alter research start` added four of the repository's own result and protocol files as notes, then
  tested each claim and kept the test on a watch:
  - `experiments/watch/RESULTS.md` and `PROTOCOL.md`;
  - `experiments/invalidate/RESULTS.md` and `PROTOCOL.md`.
- **Model.** Claude Haiku through claude-cli.
- **Size and cost.** 51 notes, 9 model calls per claim, $0.0613 in all (provider-reported).
- **Nothing was staged or tuned.** The claims are written as the founder makes them, and the records are saved as
  the pipeline produced them.

| claim | open objections | supporting notes | the strongest objection |
|---|---|---|---|
| "MAYANK's hypothesis watch catches threats to a researcher's hypothesis better than ordinary retrieval-augmented checking does." | 23 | 4 | The Dec 22 addendum in `experiments/watch/RESULTS.md`: against ordinary RAG the watch shows no advantage, the pre-registered criterion was not met, and RAG costs about a third as much |
| "A researcher gets more from MAYANK's hypothesis test than from asking a general-purpose chatbot to critique the same notes." | 20 | 8 | The same passage. Next in line, from `experiments/invalidate`: at an equal number of flags the pipeline is no better than one well-prompted call, and the held-out run was never made because the development set did not meet the protocol's claim |

**What it shows.** Read against its own evidence, MAYANK's pipeline rejects both claims. Its strongest objections
are the project's own pre-registered results. Every objection carries the passage, its file and the passage's
sha256, and none was decided.

**What it showed about MAYANK.** Written after the run:

- **Weak supporting notes.** Table headers and protocol descriptions were read as support. The judge's "supports"
  verdict needs a stricter reading before it is shown as evidence.
- **Duplicate arguments.** The 51 notes produced 23 objections, many making the same argument. The record does not
  group objections by argument yet; the test's own view does (`condense`).
- **Ambiguous file names.** Every objection's file shows as `RESULTS.md`. Two files have that name, because
  `research add` keeps only the base name. Only the passage's sha256 tells them apart.

**To reproduce:**

```
PCIM_HOME=<throwaway> PYTHONPATH=src python scripts/dogfood/mayank_on_itself.py --out experiments/dogfood
```

The output files are `watch-beats-rag.json` and `beats-chatbot.json` (the records, contract mayank/1), each with a
`.txt` of the terminal output, plus `summary.json`.
