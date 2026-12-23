# The claim check on fresh examples: results

Run on 2026-12-22 under [PROTOCOL.md](PROTOCOL.md). The protocol was pushed before any run, in commit `2299e78`.
Everything ran offline, with no model call, so the cost was $0.

- **Baseline:** main at `3bfa072`, run as `2299e78`. The checker is the same at both commits.
- **Change:** `ee4fffa`, developed against dev only, then run once on held-out.
- **Labels:** no label is disputed, so no case is excluded.

## Held-out (84 cases, 10 notebooks never used to develop the change)

**Primary embedder: all-MiniLM-L6-v2,** which `scripts/install_alter.sh` installs by default.

| measure | baseline | change | fixed / broken | McNemar p |
|---|---|---|---|---|
| False reassurance: a claim the notes do not back, shown "near your records" | 15/60 (25%) [0.16, 0.37] | 7/60 (12%) [0.06, 0.22] | 9 / 1 | **0.02** |
| False warning: a claim nothing contradicts, shown "a record may say otherwise" | 7/55 (13%) [0.06, 0.24] | 7/55 (13%) [0.06, 0.24] | 1 / 1 | 1.0 |
| Missed support: a backed claim not shown "near your records" | 7/20 (35%) [0.18, 0.57] | 7/20 (35%) [0.18, 0.57] | 1 / 1 | 1.0 |
| Exact agreement | 52/84 (62%) | 58/84 (69%) | 8 / 2 | 0.11 |

**Secondary embedder: hashing-512,** used by CI and by `--no-semantic` installs.

| measure | baseline | change | fixed / broken | McNemar p |
|---|---|---|---|---|
| False reassurance | 7/60 (12%) | 6/60 (10%) | 2 / 1 | 1.0 |
| False warning | 7/55 (13%) | 7/55 (13%) | 1 / 1 | 1.0 |
| Missed support | 13/20 (65%) | 12/20 (60%) | 1 / 0 | 1.0 |
| Exact agreement | 53/84 (63%) | 54/84 (64%) | 2 / 1 | 1.0 |

**Decision: the change ships.** Every condition of the pre-registered rule holds:

- on the primary arm, false reassurance did not rise (15 → 7);
- on the primary arm, false warnings did not rise (7 → 7);
- across the three error measures, 11 case-events were fixed and 3 broken;
- on the secondary arm, false reassurance fell (7 → 6).

**What may be called improved:** only false reassurance with the primary embedder (p = 0.02). The other measures
did not change measurably.

## Where the false reassurance went

| truth of the claim | shown "near your records", baseline | change |
|---|---|---|
| unsupported (the notes never say it) | 5/20 | 0/20 |
| partial (the notes say part of it) | 9/15 | 5/15 |
| contradicted (a note says otherwise) | 1/25 | 2/25 |

**The main fix** is that three or more content words in a row that the note does not have now count as a part of
the claim the note does not say. With MiniLM, a claim about the same project used to be shown "near your records"
because the whole sentence was close in meaning, even when the note never said what the claim added.

## Dev against held-out: what generalized and what did not

On dev, the change also cut false warnings from 4/52 to 1/52 and missed support from 8/20 to 3/20. Neither gain
carried over to held-out. The rules fixed there (scientific notation, "single", number context, negation word order,
month ranges, name order, function words) matched the dev cases and missed held-out's different ones. The fall in
false reassurance did carry over.

## What is still wrong on held-out (MiniLM, after the change)

**False reassurance (7):**

| count | cause | example |
|---|---|---|
| 5 | a short added clause of two content words | "…under an argon atmosphere", "…as confirmed by histology" |
| 1 | an implied negation | "adjusted for education" against "education was not available" |
| 1 | a comparison visible only in the figures | "higher in conventional plots" against 2.9% no-till, 2.2% conventional |

- Two-word runs cannot be told from paraphrase by length ("effect size" for "d").
- The comparison case was partial on main only by accident: a function word ("than" for "and") was read as a
  changed word. That rule was fixed in the change itself (`ee4fffa`, committed before the held-out run), so the case
  reads as aligned.

**False warnings (7):**

| count | cause | example |
|---|---|---|
| 3 | a different quantity on the same subject, read as a changed figure | type 1 against type 2 diabetes; a 20:1 column eluent against a 9:1 TLC solvent; a 14% response rate against a 2.0-point margin |
| 1 | a compound read as a negation | "no-till" |
| 1 | negations with different heads | "not statistically significant" against "no significant effect" |
| 1 | an equivalent form not read | "38% higher hazard" for "HR 1.38" |
| 1 | a dimension read as a figure | "2x2 binning". New in this change: a figure's context now reaches past stopwords |

**Missed support (7):** paraphrases, synonyms and claims that combine two notes. Each note is read one sentence at a
time.

## What this means for someone reading the states

- **"near your records"** was wrong about one time in four for claims the notes do not back. It is now wrong about
  one time in eight. Open the record before relying on it.
- **"a record may say otherwise"** fires on about one claim in eight that nothing contradicts. It is a flag to look
  at, not a verdict.
- These figures come from constructed English research notes by one author, one claim at a time. Real notes and
  real answers will differ.

## Limits of this test

- **Independence.** Cases cluster in 10 notebooks, so they are not independent. McNemar treats them as if they
  were, which makes its p-values, if anything, too small.
- **Who read what.** The same agent built the change and ran the held-out comparison. That no held-out case was read
  before the final run rests on its own report. The git order is checkable: protocol `2299e78`, change `ee4fffa`,
  results `7738756`.
- **The threshold.** The three-word threshold was set on dev. Five of the seven remaining false reassurances on
  held-out are two-word clauses, just below it.
- **The CI embedder.** With hashing-512, the embedder CI and `--no-semantic` installs use, the change moved false
  reassurance from 7 to 6 of 60, not significantly. The 12% headline is the default embedder's figure.

## Files

- `results/baseline-{dev,heldout}-{semantic,hashing}.json` and `results/change-…json`: every case's state, with
  the code commit and the set's sha256.
- To reproduce:

  ```
  PCIM_HOME=<throwaway> PYTHONPATH=src python experiments/claims/run.py --split heldout --embedder semantic --out out.json
  ```
- To pair two runs: `python experiments/claims/report.py base.json change.json`.
