# OMEGA results: what changed in MAYANK, measured, and what it did not show

Branch `omega/integrate` on 10b6d73 (mayank 0.3.0a2). Local only: not pushed, not merged into main, not installed
over the owner's `mayank`. Every number below was produced offline (no paid model call, temporary PCIM_HOME) and
names its source. Where an agent measured its own work, the coordinator or another agent reran or attacked it; the
cross-examinations are listed in `docs/omega/OMEGA_COORDINATION.md`. The starting point is in
`docs/omega/OMEGA_BASELINE.md`.

## Release gate

| Check | Before (10b6d73) | After (omega/integrate) |
|---|---|---|
| Full suite, hashing-512 | 2145 passed, 1 failed (an untracked docs file), 17 skipped | 2606 passed, 0 failed, 17 skipped, 2 xfailed (strict xfails mark security S4 and S11) |
| Syntax gate (ruff E9, F63, F7, F82 over src, tests, scripts, experiments) | clean | clean |
| `scripts/e2e_terminal.py` (37 local end-to-end checks, fake `claude`) | 37/37 | 37/37 |
| Identity scan, `scripts/scan_identity.py 10b6d73 --untracked` | — | 0 in the final tree. Two earlier commits on this branch (6025fd4, aee81cd) carried the home path in a result file; the files are fixed, the commits are not rewritten (only matters if the branch is pushed) |

## Third Eye (claim checking against the person's records)

Before, `horizon/verify.match` was proximity to records: it had no way to say a record contradicts a claim.

Preregistered evaluation (`experiments/omega/PREREGISTRATION.md`, frozen 66-case set, results in
`experiments/omega/results/after/REPORT.md`):

| Metric | Before | After |
|---|---|---|
| Exact state | 34/66 | 49/66 (McNemar p = 0.0007) |
| Contradiction recall (strict) | 0/20 | 17/20 |
| Contradicted, partial or unsupported claims shown `sourced` | 32/44 | 11/44 |
| Precision of `sourced` | 12/44 | 10/21 |
| Supported recall | 12/12 | 10/12 |
| Partial recall | 0/12 | 0/12 |

Independent red team (Agent 29), set 2: 133 cases written and hashed before any of the new code was seen, never
shown to the agent that built it (`docs/omega/29_redteam_thirdeye.md`). The coordinator reran it on each version:

| Metric (Wilson 95%) | main | round 2 (e5646ae) | round 3, final (5b12ef2) |
|---|---|---|---|
| Precision of `sourced` | 0.35 [0.28, 0.44] | 0.57 [0.44, 0.70] | 0.76 [0.60, 0.87] |
| Non-supported claims shown `sourced` | 84/87 | 23/87 | 9/87 |
| Contradiction recall | 0/62 | 34/62 | 34/62 |
| Contradiction caught or at least not `sourced` | 0/62 | 51/62 | 57/62 |
| Supported claims called `contradicted` | 0/46 | 10/46 | 10/46 |
| Supported recall | 46/46 | 31/46 | 28/46 |

What this shows: Third Eye now finds about half of contradictions on unseen text and rarely vouches for a claim the
records do not support. What it does not show: a trustworthy `contradicted`. About one supported claim in five is
called contradicted, so the terminal and the page word that state "a record may say otherwise", a flag to look at,
not a verdict (`tests/test_horizon.py::test_terminal_and_page_word_every_claim_state_the_same_and_a_contradiction_is_a_flag`).
Round 3 made a record that instructs the verifier, or claims the check passed, never count as evidence. Caveat on
round 3's set-2 numbers: the coordinator's brief for round 3 quoted example phrasings from the red team's set-2
report, so for the injection, antonym and hedge classes set 2 is no longer fully unseen.

## Plans that stay inside what was asked

Agent 15 reproduced a plan constrained to "do not modify any file" reaching `done`, outcome `met`, after the model
wrote an unrequested file and rewrote another; the IR's keyed seal and the intent monitor had no live callers. Now
(omega/enforce, 34c083f; `tests/test_plan_scope.py`):

- a plan whose stored IR fails its seal is refused before anything runs, with an audit event;
- the actions a run took are checked against the IR's permissions, hard constraints and named paths; any out-of-scope
  action turns met outcomes unmet and the plan ends `incomplete`, listing the actions. Agent 15's case now ends
  `incomplete` with the two files and the test run listed, in both step and contract mode.

Not done: the check runs after the actions, so it detects rather than prevents (prevention needs a scope argument to
the governor's decision); task rows carry no plan or step id; goals have no IR link.

## Crash safety

Agent 05's write-ahead intent and reconcile were attacked by Agent 18 with real SIGKILL and SIGINT
(`docs/omega/18_reliability_review.md`): 12 attacks held, five broke. All five are fixed (omega/reliability,
fc6d80c; `tests/test_reliability_fixes.py`), and the coordinator reran Agent 18's own reproducers against the fix:

| Finding | Before | After |
|---|---|---|
| B1: a server start erased a live worker's write intent; the landed write was recorded "not changed", undo refused | task `interrupted`, undo refused | task `succeeded`, undo restores the file |
| B2: Ctrl-C inside a write left the task `running` | `running` | `succeeded` |
| B3: a crash in a plain chat session never settled | `running` after two resumes | `succeeded` on the next send |
| B4: a kill mid-write left a hidden temp file in the workspace | left behind | removed and named in the evidence |
| B5: the run clock charged crash downtime and went negative under clock skew | 0.2, 3.3, 6.6 s and climbing; -3595 s | 0.0 s; clamped |

## Follow-up questions

The full-screen terminal sent every question alone; now a follow-up carries the sitting's earlier exchanges as fenced
data, only where their records may go, and is classified and routed on what was asked
(`tests/test_conversation.py`). Agent 23's scripted measurement (`experiments/personal/RESULTS.md`): the earlier
question reached the follow-up's prompt in 3/3 chains, 0/3 cold; the twin's stated answer style reached 11/11
prompts; context costs about 99 input tokens per request; a stated mode default applied to 5 of 7 code requests (two
follow-ups were classified as learning, which led to classifying on the person's own words).

The preregistered follow-up hypothesis H7 **failed as written**: 0/12. The frozen probe asks the first question
without `follow` and only the second with it, and `Runtime.ask` adds an exchange to the conversation only when that
call has `follow=True`; the terminal passes it on every question, the API deliberately does not. A post-hoc probe,
not preregistered, with both questions in the conversation: 12/12 (0/12 plain). H8 (follow-up calculations through
`Runtime.ask` with the mock model) is 0/6: the terminal computes those through the kernel path instead
(`tests/test_conversation.py::test_a_kernel_follow_up_is_computed_from_the_last_result`).

## Other measured changes

| Area | Change | Evidence |
|---|---|---|
| Memory | superseded rows in `mayank.search`'s top 5 over 28 labelled queries: 9 (hashing) / 7 (MiniLM) before, 0 / 0 after; recall carries provenance; constraints and stated items never decay | `experiments/recall/README.md` |
| Performance | `select_context` at 50k records 504 to 122 ms; `mayank.build` at 50k 379 to 34 ms | commit 061927d |
| Security | S1 (a host test run could read the API token and approve its own tasks), S2, S3, S7, S8 fixed; security docs now say what the code does; S4 and S11 remain, marked by strict xfail tests | `docs/omega/16_security.md`, commit 599e6bd |
| Privacy | the phone memory tool goes through the egress guard; `erase` removes the owner's leftover files; forget flushes the WAL; grant revocation is owner-filtered | `docs/omega/17_privacy.md`, commit 6d1a9f3 |
| Routing | a dispute between two models escalates to one cost-capped arbiter (corroborated or disputed, never verified) | commit 8b1d4fa, `experiments/routing/ESCALATION_REPLAY.md` |
| Learning loops | an unchecked answer is no longer a bandit failure; feedback counts once; a goal saying "fixed" with no change waits | commit 1a6fc6c, `docs/omega/09_control.md` |
| Calibration | the refit is fit and judged on the raw forecast in time order (Brier within 0.005 of the floor) | commit e44fdc4 |
| Investment research | new `mayank memo` over the person's own documents; on 5 unseen folders contradiction recall 10/13, precision 10/16; mixed currencies are refused, guidance is never compared as fact | `docs/omega/12_invest_review.md`, commit c084fe5 |
| Terminal | screen restored on SIGTERM and SIGHUP, answer first at small sizes, honest with no store | `docs/omega/19_terminal_after.md` |
| Solvers | unchanged: 271/346 before and after, no item differs | `experiments/omega/results/after/REPORT.md` |

## Not supported or not done

- Preregistered H2, H3, H4, H5 (Third Eye false support, easy-class recall, `sourced` precision, partial recall) are
  not supported; H7 and H8 as above. Thresholds were not changed after the fact.
- The clarification rule from value of information was built and measured but left unwired: the data did not
  support it over the current gate (commit aa3afc8).
- Nothing was run against a live model. The live comparisons in the repository's history found no gain over direct
  execution in first-pass completion; OMEGA does not change that finding.
- Commercial deliverables in `docs/omega/26_deliverables/` are drafts aligned to the measured capability; the
  manuscript in `docs/omega/manuscript/` is a draft.
- Agents 20, 21, 22 and 24 were not launched separately; their scope was covered by 19, 10 and the coordinator.

## Gate run

Full suite on omega/integrate at 0ce8dbf plus the docs commit: `2606 passed, 17 skipped, 2 xfailed, 8 warnings in
313.45s`, PCIM_EMBEDDER=hashing-512, a temporary PCIM_HOME. Syntax gate clean; `scripts/e2e_terminal.py` 37/37.
