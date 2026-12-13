# Invalidation head-to-head: protocol (written before any held-out run)

**Question.** Given a researcher's hypothesis and their notes, does MAYANK's pipeline (`src/pcim/invalidate.py`) find
more of what could invalidate it than the same model given every note at once, without more false alarms?

**Material.** Research scenarios, each a hypothesis and 70-90 notes with planted invalidators and decoys (notes that
look like threats and are not), written by a separate writer who never saw the pipeline (see each file):
- `scenarios/dev/` (6): used to build and tune the pipeline;
- `scenarios/heldout/` (14): sealed. `HELDOUT_SEAL.json` holds each file's sha256, committed before the pipeline was
  run on any of them. Nobody tuning the pipeline reads them. They are run once per model, after tuning stops.

**Arms** (same model, same notes): `plain` (the question as a person would ask it), `checklist` (the same plus the
guidance the pipeline's judge gets, in one pass), `mayank` (the pipeline; its live threats are its answer).

**Sizes.** `native` (the scenario's own notes) and `400` (padded with other held-out scenarios' notes, shuffled with
seed 7, fresh ids).

**Measures**, scored automatically from the note ids each arm names:
1. **recall**: planted invalidators named, of all planted (primary); and recall of the "indirect via assumption" type;
2. **decoy rate**: decoys named, of all decoys;
3. **other flags**: named notes that are neither. The writers' labels are not exhaustive (on the development set
   several unlabelled flags were real threats: non-random assignment, a baseline imbalance), so these are not counted
   as wrong. A blind adjudicator (a stronger model, never told which arm named a note) rates each as a genuine threat
   or not, and that precision is reported as secondary.

**What counts as a win** (decided now): on the held-out set, at both sizes, MAYANK's recall exceeds `checklist`'s by
at least 10 points, with a decoy rate no more than 10 points higher. Anything else is reported as it is, losses
included. A per-scenario paired comparison (sign test) is reported with the totals.

**Budget.** At most $10 of model calls for the whole experiment, development included, as reported by the provider.
