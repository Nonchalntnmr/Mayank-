# Handoff

**State, 2026-12-24.** Branch `sprint/build-2026-12-24`, local only, from main `4b6a5f6`. Not pushed, merged or deployed.
The public site still serves main.

**First, in order**
1. Read `docs/FINAL_SPRINT_REPORT.md`, then `docs/FAILURES.md`.
2. With the owner's yes: run the identity scan, push, open the pull request, wait for CI, merge with `scripts/merge_pr.py`.
3. After the merge, the check page's privacy fix is live only when the site is released; that needs its own yes.
4. `docs/NEXT_30_DAYS.md`.

**Watch out for**
- `experiments/front_door/requests.json` has been read. Any new claim about unseen requests needs a new set.
- Edits to `src/pcim/kernel/solvers.py`: a wrong answer is worse than a declined one. Keep the "uses every number" rule.
- `tests/test_personal_effect.py` changed on purpose: requests no word places are "general" now, not "code".
- Ledger item 5 (confined tests on the host) belongs to another session.
- The new strategy documents become public when this branch is pushed.
