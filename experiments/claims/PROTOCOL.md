# The claim check on fresh examples: protocol

Written on 2026-12-22, before any run on these sets. This file is committed and pushed before the first run, and
nothing in it changes after a run. Offline: no model call, no network, no cost.

## Why

The engineering review of 2026-12-19 (P1, "Claims") asked for fresh examples, frozen before any threshold changes,
with both false reassurance and false warnings reported. The earlier set (`experiments/omega/sets/t2_claims.json`)
was written by someone who had read the checker. It stays as historical evidence and is not reused here.

## What is checked

`horizon.verify.match`: one claim from an answer, read against the person's records. The state it shows and the
words people see (the terminal and the page use the same words):

| state | shown as | meaning |
|---|---|---|
| `sourced` | near your records | a record says it (strength `aligned`) or is close in meaning and nothing differs (strength `near`) |
| `partial` | partly in your records | part of it is in a record, the rest is not |
| `contradicted` | a record may say otherwise | the closest record sentence differs in a number, date, name, negation or opposite |
| `unsupported` | unsupported | nothing in the records supports or contradicts it |
| `contested` | contested | the record it rests on is flagged as conflicting with another memory |

The second-model check (`agreed`, `disputed`) and the kernel's `computed` state are not part of this test.

## The sets

- **Independent author.** A separate agent wrote them from the state definitions alone. It was told not to open the
  checker's code or the earlier sets, and reported the files it read. Its full brief is in [BRIEF.md](BRIEF.md).
- **Content.** 20 notebooks of research notes, each from a different field, with 4 to 6 records each. There are
  8 claims per notebook, worded the way an assistant's answer would put them.
- **Truth labels.** supported, partial, contradicted (number, date, name, negation, opposite), unsupported
  (same-topic or off-topic), and contested (the supporting record carries `meta.conflict`).
- **Split by notebook.** nb01 to nb10 form `dev`; nb11 to nb20 form `heldout`. The held-out notebooks share no
  records with dev.
- **Hashes**, recorded when the author returned the sets and before any run:

| file | sha256 |
|---|---|
| `sets/dev.json` (82 cases) | `4358ccc4c41197c3b5ad503b27188441231eaf587bfe2c7da76c69057ff7590c` |
| `sets/heldout.json` (84 cases) | `2bbb731f82e42125c44409e3308a5571f04ff4904e39dfbe664012b7c3db4c0e` |
| `sets/build_sets.py` | `320d9d9a5ec38aedd4b26b30e10f7480d429be2d967588b1dfe1299d6e44f3d2` |

`build_sets.py` rebuilds both files byte for byte (checked). The author read no file outside its own folder, by its
report.

**Counts by truth label:**

| | supported | partial | contradicted | unsupported | contested |
|---|---|---|---|---|---|
| dev | 20 | 14 | 26 | 18 | 4 |
| held-out | 20 | 15 | 25 | 20 | 4 |

The author's labelling rules are in [sets/README.md](sets/README.md).

**The labels are the author's and are never edited.** If I dispute a label, the case goes in the results with my
reason, and the headline numbers are given both with and without the disputed cases.

## How it runs

- `run.py` passes each case to `verify.match(ci, [claim], records)`, one claim at a time, in a throwaway
  `PCIM_HOME` with the network off for the embedder (`HF_HUB_OFFLINE=1`).
- **Two embedders:**
  - `semantic` (all-MiniLM-L6-v2) is the primary arm, because `scripts/install_alter.sh` installs it by default;
  - `hashing-512` is the secondary arm, used by CI and by `--no-semantic` installs.
- The check is deterministic, so each arm runs once.
- Each result records the sets' hashes, the code commit and whether the checker was edited.

## Measures

Every rate comes with a Wilson 95% interval. The expected state for each truth label: supported → `sourced`,
partial → `partial`, contradicted → `contradicted`, unsupported → `unsupported`, contested → `contested`.

1. **False reassurance** (primary): of the claims whose truth is contradicted, partial or unsupported, the share
   shown `sourced` ("near your records"). Both strengths count, because both show the same words and glyph. Also
   reported: the rate broken down by truth class, and the rate counting strength `aligned` only.
2. **False warning** (primary): of the claims whose truth is supported, partial or unsupported, the share shown
   `contradicted` ("a record may say otherwise").
3. **Missed support**: of the supported claims, the share not shown `sourced`. These people are told their notes do
   not back a claim that the notes do back.
4. **Further measures:**
   - exact agreement over all cases;
   - recall for each truth class;
   - results for each subtype;
   - the full truth × shown-state table, with `sourced` split by strength.

## Order of work

1. **Baseline.** Run main at `3bfa072` on dev and held-out, with both embedders, and report it as it is.
   - Held-out runs with `--quiet`, which prints totals only.
   - Nobody changing the checker reads a held-out case or a held-out per-case result until the final comparison.
2. **Changes, against dev only.** If the checker changes, the change is developed against dev only.
3. **One held-out run.** The finished, committed change runs on held-out once, with both embedders. `report.py`
   pairs it against the baseline case by case, with exact two-sided McNemar tests.

## Rule for shipping a change (fixed now)

**A change ships only if, on held-out with the primary embedder, all of these hold:**

- false reassurance does not rise;
- false warnings rise by at most one case;
- across false reassurance, false warning and missed support, the change fixes more case-events than it breaks.

**With the secondary embedder,** false reassurance must not rise by more than two cases.

**Wording rules:**

- The docs may call a measure improved only where its McNemar p is below 0.05.
- Any other change is described as a change with its counts, never as an improvement.
- If the change fails the rule, it does not ship. The result is reported as failed, and nothing is tuned against
  held-out afterwards.

## What this does and does not say

**It covers** constructed English research notes by one author, claims read one at a time, and the rule-based
check alone.

**It says nothing about:**

- real users' notes;
- long answers split into claims by `split_claims`;
- the second-model check;
- whether people read the states correctly.
