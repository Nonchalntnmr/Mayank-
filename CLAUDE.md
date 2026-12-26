# Working on MAYANK / ALTER

MAYANK reads a person's own notes, on their computer, and says what in them could break an idea; then it keeps
watching. The Python package is `src/pcim` (command names: `mayank`, `alter`, `ci`, `pcim`). It is an alpha with no
outside users.

Start with `docs/HANDOFF.md`, then `docs/ENGINEERING_LEDGER.md` (what is demonstrated, open risks). The session
protocol is in `docs/PROJECT_CONTEXT.md`.

## Rules

- **This repository is public.** No personal names, addresses, fundraising details, keys or private data. Synthetic
  notes only. Never read or print anything under a person's real `PCIM_HOME`.
- **Merging:** only `scripts/merge_pr.py`; never GitHub's merge button or `gh pr merge` (`docs/release/MERGING.md`).
  Run `scripts/scan_identity.py --history origin/main --head HEAD` before every push. No force-push.
- **Pushing, merging and deploying need the owner's yes.** A merge never deploys.
- **Never state more than was measured.** Name the test or the experiment. Label post-hoc results as post-hoc.
- Improve what exists; one vertical slice before a new subsystem.

## Principles the code holds to

- What can be computed is computed here and checked by a second route. A request not read whole is declined, not guessed.
- Consent is per provider and per kind of data; above PERSONAL sensitivity only a model on this computer may answer;
  secret text goes to no model.
- A plan is never an approval. Changing what an approval covered ends it.
- A failure is said as one ("not done: no model answered"), never as an empty success.
- Text from a model or a file never drives the terminal (`src/pcim/textsafe.py`).

## Commands

    PYTHONPATH=src python -m pytest -q -p no:cacheprovider -m "not slow"     # about 6 minutes in one process
    PYTHONPATH=src python -m pcim.front demo                                 # the product in two minutes, no setup
    PYTHONPATH=src python experiments/front_door/run.py                      # calculator and intent reading, no model

Split the suite by test file to run it faster; the files do not depend on each other (give each process its own
`--basetemp`). Tests that guard the documents: `tests/test_docs_index.py`, `tests/test_docs_cite_real_evidence.py`,
`tests/test_changelog.py`. Every place that calls a model is listed in `tests/test_one_gate.py`.
