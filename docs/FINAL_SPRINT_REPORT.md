# Sprint report, 2026-12-24

Branch `sprint/build-2026-12-24`, from main `4b6a5f6`; opened as pull request #275 after the sprint. The sprint merged and deployed nothing.

## 1. What materially improved

- **MAYANK stops giving wrong sums as checked.** On requests written blind: 0 wrong of 13 given, against 4 of 12 on main.
- **It tells something wanted from something asked:** 79 of 80, against 55.
- **A stranger can see what it does** in one command with no setup: `mayank demo`.
- **Failures keep the work and say what happened**, and private notes stay private in four cases where they did not.
- **A model on the same computer can be used**, and must be for sensitive text.

## 2. What was implemented, and where

| what | where |
|---|---|
| Sums not read whole are declined; everyday forms added | `src/pcim/kernel/solvers.py` |
| Something wanted becomes a plan; short help; unquoted requests get their quotes | `src/pcim/front.py`, `src/pcim/horizon/objective.py` |
| The demonstration | `src/pcim/demo.py`, `src/pcim/data/demo_run.json` |
| Local model, `--on-device`, secret text refused | `src/pcim/local_model.py`, `src/pcim/routing.py`, `src/pcim/terminal.py` |
| Goals keep their session; the model fits the task and says why; one wait on a hung login | `src/pcim/goals.py`, `src/pcim/plan_exec.py`, `src/pcim/engine.py` |
| A run no model answered is failed and can be retried | `src/pcim/kernel/runtime.py`, `src/pcim/kernel/queue.py` |
| Privacy: Windows-saved private notes, sensitive DOIs, reference-manager notes, stale autonomy | `src/pcim/vault.py`, `src/pcim/mayank.py`, `scripts/mayank_site/check.js`, `src/pcim/workspace.py` |
| "Nothing was tested" instead of "nothing threatens it" when no note was read | `src/pcim/alter.py`, `src/pcim/dashboard/mayank-app.js` |

## 3. Measurable evidence

`docs/BENCHMARKS.md` has the tables, limits and commands. The least comfortable number: **a small model asked directly
got all 50 sums right for under a cent; MAYANK's checked path got 31 and declined 19.** Local arithmetic is worth having for
privacy and for use offline, not as an advantage in accuracy.

## 4. Tests

| | passed | failed | skipped | expected failure |
|---|---|---|---|---|
| main at the start | 2,840 | 0 | 17 | 1 |
| branch at the end | 2,914 | 0 | 17 | 1 |

The two slow packaging tests pass (they build, install, upgrade and remove the package); the first run caught a dropped credit line in
the new help. Two existing tests were changed on purpose: the exact text sent for a reference
lookup (`tests/test_check_page.py`) and which requests count as code (`tests/test_personal_effect.py`).

Not run: CI on GitHub, iOS, and the public site's release gates.

## 5. What remains broken

`docs/FAILURES.md`. The main ones: a killed MAYANK leaves its `claude` process running; the server token alone can grant
a provider consent; the kernel's reading check declines correct readings; no real local model has been tried.

## 6. The strongest demonstration

`mayank demo`, with the words in `docs/DEMO_SCRIPT.md`. Three live runs out of three found both threats and raised the later note.
The notes are made up and contain the threats on purpose.

## 7. What the next session should do

`docs/HANDOFF.md`: review, then push and merge with the owner's yes. After that the useful work is people, not code:
`docs/NEXT_30_DAYS.md`.

## 8. Is MAYANK closer to a defensible, scalable product?

**Closer to a trustworthy one, and to one that can be shown. Not closer to a defensible one.** Nothing measured in this
sprint gives it an edge over a good model with the same notes, and one measurement went the other way. It runs for one
person on one computer; scale was not worked on. It still has no outside users, and no amount of engineering
changes that.
