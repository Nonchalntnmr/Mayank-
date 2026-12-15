# MAYANK: project context

The living context every engineering session starts from. It records what MAYANK is meant to be, what the code
shows it is today, and how work is done here. It links to the documents that hold the detail instead of
repeating them. Every requirement, with its status and evidence, is in `docs/TRACEABILITY.md`.

The repository is public. Nothing here names a person, gives an email address, or holds credentials,
fundraising material or correspondence. Those stay out of the repository.

## Session protocol

**At the start of a session:**
1. Read this file and the last entry of the session log at the bottom.
2. Check the state instead of trusting this file:
   - `git fetch origin`, then compare `origin/main` with the SHA recorded below;
   - list the open pull requests and the worktrees in use;
   - read CI on main;
   - read the newest release record in `~/.alter/releases/`, which lives outside the repository.
3. Never discard uncommitted work, never reset a checkout someone else is using, and never assume that an old
   claim still holds.

**At the end of a session:** add a dated entry to the session log saying what changed, what was verified (with the
command or result file), what failed, and what remains unresolved. Update "Verified state" if it moved.

## What MAYANK is

MAYANK is meant to be a cognitive operating system: infrastructure between what a person intends and what
computers carry out. It is not a chatbot, a browser assistant or a wrapper around one model. Its founding
principles:
- human ambition should not be limited by human bandwidth;
- intelligence should compound instead of resetting with every conversation;
- AI should reinforce human intelligence, not replace it;
- the person stays the final authority;
- an inexpensive laptop should be able to reach extraordinary computation by orchestrating it.

The intended pipeline runs from intention through context, interpretation, ambiguity detection, decomposition,
planning, model and tool selection, permission evaluation, execution, independent verification and an
evidence-backed result, to memory and learning. Each stage should have an explicit contract, observable state and
measurable failure conditions. Deterministic computation is used wherever it is enough, and reasoning effort
should scale with complexity, uncertainty, cost and the consequences of failure.

**Three modes:**
- **Execute:** do authorized work with little interruption.
- **Amplify:** improve the person's reasoning (alternatives, trade-offs, challenged assumptions).
- **Learn:** build durable understanding instead of handing over answers.

**The trust promise:** you set the authority, and MAYANK makes software stay inside it. Intelligence and authority
are architecturally separate. An inferred intention is never an authorization. Trust is enforced by code
(default-deny permissions, approvals, audit), not promised.

**The commercial wedge:** an inspectable research workspace for people doing consequential intellectual work. The
first users are researchers, who ask "what could break my hypothesis?". The narrow market is a commercial choice,
not a limit of the architecture.

**Names in the code:**
- **ALTER:** the Python package `contextual-intelligence`, with the commands `alter`, `ci` and `pcim`.
- **MAYANK:** the product identity. In the code it is also the kernel (the `mayank` command, twenty agents) and the
  spatial view served at `/mayank`.
- **Third Eye:**
  - in the founding documents, the spatial and multimodal interaction subsystem;
  - in the code, `src/pcim/thirdeye.py`, a model-free context brief with citations;
  - the spatial and gesture work itself lives in the dashboard (`src/pcim/dashboard/mayank-hands.js`,
    `src/pcim/dashboard/mayank-xr.js`).

  This naming gap is recorded in `docs/TRACEABILITY.md`.

## Verified state (2026-12-15)

| item | state | how it was checked |
|---|---|---|
| package version | 0.3.0a2 | `pyproject.toml` |
| main | 61d8e31 (merge of #202) | `git fetch`; `git log origin/main` |
| tests on main | 1694 passed, 13 skipped | full suite, run on 61d8e31 for this document |
| CI on main | supply chain, commit identity and CodeQL passed on 61d8e31 | `gh run list --branch main` |
| public demonstration | released from f24118e (#199), all 12 gates passing; main is ahead of it by #200 and #202, not yet released | newest release record in `~/.alter/releases/` |
| public URL | `/`, `/evidence.html`, `/why.html` and `/data/invalidate.json` answered 200 | HTTP request, 2026-12-15 |
| error monitoring on the public site | none: no log drain or error tracker is configured | `docs/RELEASE.md` names none |
| release gate for real users | CONDITIONAL: no human pilot has run | `docs/release/READINESS.md`, `docs/release/V1_GATE.md` |
| people who have used it | 0 | `docs/release/PILOT.md` is designed, not run |

**Open work at this writing:**
- open pull requests #201, #203, #204 and #205;
- other pull requests may be in flight from parallel sessions: list them first.

## The research wedge: what is measured

Each number below is from a results file, quoted exactly. "Not measured" means no result file exists.

| capability | result | file |
|---|---|---|
| keeps watching a hypothesis (14 held-out scenarios, 3 runs, Haiku) | threats caught: plain 93%, context 85%, MAYANK 89%. Already-answered objections raised again: plain 67%, context 14%, MAYANK 27%. MAYANK raised fewer than plain in 8 scenarios and more in 0 (p = 0.008) | `experiments/watch/RESULTS.md` |
| one-off test of a hypothesis (development set only) | at equal list length it is not better than one well-prompted call (34/45 against the checklist's 37/45); no claim of beating the model directly is made | `experiments/invalidate/RESULTS.md` |
| retraction watch (pre-registered) | 99/100 retracted papers alerted, 0/100 controls; the one miss is fixed, and the re-run after the fix is labelled not blind | `experiments/retractions/RESULTS.md` |
| kernel, live calculations | over four runs plain prompting was right on 95 of 96; in the last run the hybrid was right on, and verified, all 24 | `experiments/mayank_kernel/RESULTS.md` |
| kernel, local reading on held-out phrasings | v2 (never tuned on) 13/88; no wrong answer was marked verified | `experiments/mayank_kernel/RESULTS.md` |
| context engine (E1, confirmatory) | 46/48 against 44/48 for naive history, with 0% private data in prompts against 100% | `experiments/e1/REPORT.md` |
| paper watch, the blind-spot map, the new threat types, local models | not measured | none |
| any outcome for a real person | not measured | none |

The comparison that matters next: the watch beats "plain" on already-answered objections, but "context" (all notes
re-read) raised fewer of them. Whether MAYANK beats "context" once the notes no longer fit in one prompt is the open
question, and it should be pre-registered before it is run.

## Merging, identity and publishing

The full procedure is in `docs/release/MERGING.md`.

- **How pull requests merge:**
  - only with `scripts/merge_pr.py --pr N --head SHA`, never with GitHub's merge button or `gh pr merge`;
  - a past merge made by GitHub exposed a personal address, which is why this procedure exists;
  - the script makes the merge commit locally under the account's noreply identity and checks every address in it
    (fail closed);
  - CI runs on that exact commit, then main is fast-forwarded without force;
  - branch protection (four required checks, enforced for admins) still decides.
- **Commit identity:** author and committer are the account's noreply identity.
- **Before every push:** `scripts/scan_identity.py --history origin/main` must exit 0. Check its exit code directly,
  not through a pipe. The commit-identity CI job checks the same thing on every pull request.
- **History:** published history is never rewritten without separate, explicit approval from the owner (see
  `docs/release/HISTORY_REWRITE.md` for the one rewrite that was approved).
- **Discrepancy found 2026-12-15:** main's tip 61d8e31 is a merge commit made by GitHub, with "GitHub" as its
  committer and the account's noreply address as its author. It was made after `scripts/merge_pr.py` had pushed its
  own merge commit, ee7830e, to the branch. The identity scan passes, and no personal address was published. It is
  still outside the documented procedure, so whoever merges should use the script.
- **The public demonstration** holds made-up data only, and is released by `scripts/mayank_site/release.py` alone
  (`docs/RELEASE.md`). A merge never deploys. Rollback is automatic when a public check fails, and
  `--drill-rollback` rehearses it on the real infrastructure.

## Operating principles

- Audit before modifying. Preserve working code, and protect uncommitted changes.
- Separate verified functionality from placeholders. "Verified" means a test or a measurement you can name.
- Prefer one vertical slice over disconnected features. Write tests that establish behaviour.
- Treat security as foundational. Never silently bypass an approval boundary.
- Keep experiments isolated: pre-register, freeze the sample, then measure, and label post-hoc results as post-hoc.
- Never fabricate a result. Never present simulated or fixture results as live, or a local build as a working
  deployment.
- Do not confuse ambition with evidence, activity with progress, or complexity with intelligence.

Tests enforce some of these. `tests/test_docs_cite_real_evidence.py` fails a document that cites a missing test or
file, `tests/test_docs_index.py` requires every document to be indexed, and `tests/test_changelog.py` checks the
changelog's form.

## Where the detail lives

- `docs/README.md`: the index of every document.
- `docs/ENGINEERING_LEDGER.md`: what is demonstrated, with evidence, and the ranked open risks.
- `docs/MAYANK_KERNEL.md`: the kernel's twenty agents, scheduler and limits.
- `docs/HYPOTHESIS_TESTING.md`: the research tools, what leaves the computer, and what was measured.
- `docs/ALTER.md`: the product as built, and what is and is not claimed.
- `docs/CI_SECURITY_MODEL.md`: the security model.
- `docs/STRATEGY.md`: older positioning notes (2026-10-17).
- `docs/TRACEABILITY.md`: every founding requirement, its status, evidence and next action.

## Session log

### 2026-12-15

- **Changed:** added this file and `docs/TRACEABILITY.md`, reconciling the founding directive and the cognitive
  intelligence mandate with the repository.
- **Verified:**
  - main 61d8e31, with 1694 tests passing and 13 skipped;
  - the public URL answering 200;
  - the newest release record at f24118e with every gate passing;
  - Milestone 1's live record present (`experiments/milestone1/live-run3-2026-10-24.json`).
- **Failed or found:** main's tip was merged by GitHub rather than by the script (above). The directive's "645
  passing tests" has no artifact; the 645 in the records is a measure of person-time in seconds (see
  `docs/TRACEABILITY.md`).
- **Unresolved:**
  - no human pilot has run;
  - the research slice of the MVP has never run live end to end on current main;
  - the public site has no error monitoring;
  - main is ahead of production.
