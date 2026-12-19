# OMEGA coordination ledger

Base: origin/main at 10b6d73 (mayank 0.3.0a2). Integration branch: `omega/integrate` (worktree `alter-omega`).
Local only: nothing is pushed, merged into main or deployed without the owner's word.

Rules every agent was given: offline only (no paid model calls), a temporary PCIM_HOME (never the owner's data), no
git state changes outside its assigned worktree, no identifiers in files, every claim cites code or a command's
output or is marked a proposal. No agent certified its own work: each implementation was reviewed or attacked by
another agent, and the coordinator reran the reviews' measurements where they decide a claim.

The first coordinating session hit its usage limit during Wave 4 (2026-12-17, about 43 minutes in). A second
session took over from the branches, this ledger's earlier version and the agents' working papers; agents still
running at the cut-off were relaunched fresh with their full context restated (marked "relaunched" below).

## Agents

| Agent | Mission | Deliverable | Reviewed by | Status |
|---|---|---|---|---|
| 01 | Architecture map, capability classification | 01_architecture.md, ARCHITECTURE.md (with 28) | coordinator | done |
| 02 | IntentIR: typed plan view, traceability, keyed seal | omega/intent (dfab1c8, 96927a9, 13f3c1b, 4ecc0b7) | 14 (attack), 15 (integrity) | merged |
| 02 (relaunched) | Enforce the IR at execution (15's finding: recorded, never enforced) | omega/enforce 34c083f | coordinator | merged |
| 03 | Cognitive twin: dimensions, proposals, opt-in learning | omega/twin (6aac63b, 9f03cfc) | 17 (privacy) | merged after fixes |
| 04 | Memory: shared recall with provenance, kind-aware decay, compaction | omega/memory (d674802, a8bed6a) | coordinator (MiniLM regression made the drop opt-in) | merged |
| 05 | Planning: write-ahead intent, reconcile, durable stop, per-step evidence | omega/planning (8 commits to e55b70b) | 18 (attack: 12 hold, 5 broken) | merged |
| 05 (relaunched) | Fix 18's B1–B5 | omega/reliability fc6d80c | coordinator reran 18's reproducers | merged |
| 06 | Routing: escalate a model dispute to one cost-capped arbiter | omega/routing 8b1d4fa | 08 | merged |
| 07 | Formal model (constrained sequential decision process) | 07_formal_model.md | 10 | done |
| 08 | Bayesian machinery and calibration | omega/bayes (3 commits) | 09, 07 | merged |
| 09 | Closed loops and their bounds | omega/loops 1a6fc6c | 08 | merged |
| 10 | Complexity and measured bottlenecks | 10_complexity.md, omega/perf 061927d | 04, 13 (fixes routed to owners) | merged |
| 11 | Clarification as value of information | omega/askrule aa3afc8 (rule unwired: not supported by the data) | coordinator | merged, unwired |
| 12 | OMEGA offline evaluation, preregistered | omega/eval (ff2c39b, 6025fd4); 12_invest_review.md | coordinator reran it | merged |
| 13 | Third Eye: claim-level states (contradicted, partial) | omega/thirdeye (c2e5de8, 86e6ee9, e5646ae) | 29 (two red-team sets) | merged |
| 13 (relaunched) | Round 3: steering records never evidence; antonyms and hedges abstain | omega/thirdeye3 5b12ef2 | coordinator reran 29's set 2 | merged |
| 14 | Adversarial review of IntentIR | 14_intent_review.md | — | done; 4 findings fixed with tests |
| 15 | Execution integrity review | 15_execution_integrity.md | — | done; led to the enforcement work |
| 16 | Security audit and fixes S1, S2, S3, S7, S8; security docs corrected | omega/security 599e6bd | coordinator | merged |
| 17 | Privacy audit and fixes; twin cross-examination | omega/privacy 6d1a9f3; 17_twin_review.md | coordinator | merged |
| 18 | Reliability attack on crash safety | 18_reliability_review.md | — | done |
| 19 | Terminal audit in a real pty, and fixes | omega/terminal (4 commits); 19_terminal*.md | coordinator | merged |
| 20, 21, 22, 24 | Interaction, visualization, performance, product integration | not launched as separate agents: 19 covered interaction, 10 performance, the coordinator integration | — | folded |
| 23 | Personalisation measured first vs later | omega/personal aee81cd | coordinator | merged |
| 25 | `mayank memo`: verified investment research over the person's documents | omega/invest (ee194e5, e496b74, c084fe5) | 12 (two rounds, unseen folders) | merged |
| 26 | Commercial claims audit and deliverables | 26_commercial.md, 26_deliverables/ | coordinator | done (drafts) |
| 27 | Competitive landscape | 27_competition.md | — | done |
| 28 | Manuscript and architecture specification | manuscript/, ARCHITECTURE.md | — | done (draft) |
| 29 | Red team on Third Eye, two frozen sets | 29_redteam_thirdeye.md | — | done |
| 30 | Baseline, release gate | 30_baseline.md; the final gate was run by the coordinator | — | done |
| coordinator | Follow-up questions read as one conversation; Third Eye display wording | feat/mayank-followups (247acf9, 50579a1); omega/display 97b7288 | 23 measured the follow-ups | merged |

## Cross-examinations required by the brief

| Under examination | Examiner | Outcome |
|---|---|---|
| Intent compiler | 14 | 4 findings, all fixed with regression tests (96927a9, 13f3c1b) |
| Cognitive twin | 17 | system-evidence, free-text correction, inert proposals, learn-off fixed (9f03cfc) |
| Mathematical formulation | 10 | complexity review in 10_complexity.md |
| Third Eye | 29 | set 1: 0.29 false contradicted on supported; set 2 (unseen): 10/46; round 3 rerun by the coordinator in OMEGA_RESULTS.md |
| Investment research | 12 | round 2 on 5 unseen folders: contradiction recall 10/13, precision 10/16; currency mixing and guidance-as-fact fixed (c084fe5) |
| Crash safety | 18 | 12 attacks hold; B1–B5 broke and are fixed (fc6d80c), confirmed with 18's reproducers |
| Complete system | 30 (coordinator) | OMEGA_RESULTS.md, release gate |

## Blockers and unresolved items

- Third Eye still calls about one supported claim in five `contradicted` on unseen data; the terminal and the page
  therefore word it "a record may say otherwise".
- Scope is checked after a plan's actions run, not before: prevention needs `Governor.decide(scope=)` (Agent 16's
  file), not done.
- Task rows do not carry plan_id and step_id; goals are not tied to an IR.
- The preregistered follow-up hypothesis (H7) failed as written; see OMEGA_RESULTS.md for why and a labelled
  post-hoc probe.
