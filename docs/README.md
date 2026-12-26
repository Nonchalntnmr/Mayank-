# ALTER documentation

ALTER (package `contextual-intelligence` 0.3.0a2) is an alpha research prototype. Its release gate is
CONDITIONAL until the human pilot runs. Every file under `docs/` is listed below exactly once
(`tests/test_docs_index.py` enforces this). Documents under History carry a banner saying what
superseded them. Dates are the last commit date.

## Start here

- `docs/MASTER_CONTEXT.md`: one page of orientation: the mission, what exists, what the evidence says, where to look (2026-12-24).
- `docs/HANDOFF.md`: where the last session stopped and what comes first (2026-12-24).
- `docs/FINAL_SPRINT_REPORT.md`: the 2026-12-24 sprint: what improved, where, the evidence, what is still broken (2026-12-24).
- `docs/SPRINT_5H.md`: that sprint's objectives and whether each was met (2026-12-24).
- `docs/LIVE_PROGRESS.md`: its dated progress log (2026-12-24).
- `docs/DEMO_SCRIPT.md`: the two-minute demonstration with `mayank demo`, and what not to claim (2026-12-24).
- `docs/PRODUCT_THESIS.md`: who it is for, what is unproven, what would show that people want it (2026-12-24).
- `docs/NEXT_30_DAYS.md`: the plan to find out whether anyone wants it (2026-12-24).
- `docs/PROJECT_CONTEXT.md`: the living context every session starts from: what MAYANK is meant to be, its verified state, the merge and identity rules, and a dated session log (2026-12-15).
- `docs/TRACEABILITY.md`: every requirement of the two founding documents with its status, code, tests, evidence and next action; the smallest runnable MVP; historical claims checked (2026-12-15).
- `docs/ALTER.md`: the product as built, one loop, what is and is not claimed (2026-11-28).
- `docs/MAYANK.md`: the spatial view of ALTER's state served at `/mayank`, and its public demonstration (2026-12-02).
- `docs/ENGINEERING_LEDGER.md`: what MAYANK/ALTER demonstrably does (with its evidence), open risks ranked, active experiments, and the 20 highest-leverage improvements; updated with the pull requests that change it (2026-12-07).
- `docs/MAYANK_PHONE.md`: MAYANK by phone: a Twilio number, the PIN before any model, OpenAI's Realtime SIP connector, the tools a call may use and what it can never do; built and tested with stand-ins, not yet run with a real call, and the steps that are the owner's (2026-12-15).
- `docs/MAYANK_CLI.md`: `mayank` from any terminal: the front door over the kernel, ALTER's goals and questions; routing with no model, the JSON schema and exit codes for scripts, the session, the installer, what was measured, and the decisions behind it (2026-12-15).
- `docs/MAYANK_KERNEL.md`: MAYANK's kernel and the `mayank` command: twenty agents, one store, one scheduler; how a run goes, the mathematics it uses, what is done and its limits (2026-12-06).
- `docs/MAYANK_PAGE.md`: the MAYANK page's five sections (Now, Mind, Intentions, Authority, Capture), the endpoint each reads, the demonstration badge and the gaps (2026-12-22).
- `docs/MAYANK_TERMINAL.md`: `mayank` in the terminal and `mayank cockpit`: one runtime, two windows, the shared session log and its events, what every visual means, what was measured and what is not done (2026-12-17).
- `docs/BELIEFS.md`: how beliefs and their calibration work (2026-11-28).
- `docs/HYPOTHESIS_TESTING.md`: test a hypothesis against your notes, then keep watching it; what leaves your computer, and what was measured (2026-12-13).
- `docs/MAYANK_API_V1.md`: contract mayank/1: the record of one hypothesis (wordings, assumptions, objections, decisions, supporting notes) as the terminal, the page and the HTTP API show it; routes, errors, versioning, and its schema and sample (2026-12-22).
- `docs/api/mayank-v1.schema.json`: the JSON Schema of contract mayank/1 (2026-12-22).
- `docs/api/mayank-v1-sample.json`: a synthetic record of contract mayank/1, the fixture every client decodes (2026-12-22).
- `docs/release/RESEARCH_PILOT_PROTOCOL.md`: the researcher pilot's protocol and stop rule, written before anyone starts: five researchers, 14 days, counts only from `alter research report --json`, continue or stop by fixed thresholds (2026-12-23).
- `docs/RESEARCH_PILOT.md`: a one-page guide for a researcher trying MAYANK on their own research for two weeks: setup, each day, what leaves the computer, what to share, how to stop (2026-12-22).
- `docs/release/INSTALL.md`: install, upgrade, rollback and uninstall for 0.3.0a2 (2026-12-01).
- `docs/release/CONFIG.md`: environment variables and configuration reference (2026-12-01).

## Architecture and design

- `docs/ARCHITECTURE.md`: the map in one page, with what changed on 2026-12-24 (2026-12-24).
- `docs/DECISIONS.md`: dated decisions and their reasons (2026-12-24).
- `docs/CI_ARCHITECTURE.md`: components, dependencies and measured status as of 2026-10-26 (older than the code; check against `docs/ALTER.md`).
- `docs/specialist-engine.md`: the builder, interface, verifier plan service (ALT-4).
- `docs/CLI_WEB_EXECUTION.md`: shared terminal and web execution adapter (ALT-4/ALT-5).
- `docs/engineering/PIPELINE_MAP.md`: stage-by-stage map from intent to execution, against 0.2.0rc2.
- `docs/engineering/TWIN_DO_OUTCOMES.md`: design and first slice of the cognitive twin and `ci do` outcomes.
- `docs/COGNITIVE_SYSTEM_AUDIT.md`: where MAYANK stands against the cognitive-system brief (2026-11-28).
- `docs/engineering/PROGRESS.json`: machine-readable progress record from 2026-11-17.

## Security

- `docs/CI_SECURITY_MODEL.md`: the security model: scope, assets, guarantees (2026-10-26).
- `docs/SECURITY_WHAT_LEAVES.md`: what leaves the machine, measured on CLI 2.1.316.
- `docs/SECURITY_CLI_IDENTITY.md`: the CLI adapter identity-exposure issue and its mitigation.
- `docs/SECURITY_CLI_IDENTITY_REVIEW.md`: independent review of that mitigation.
- `docs/release/SAFETY_AUDIT_0.3.0a1.md`: safety audit of 0.3.0a1 (2026-11-21).
- `docs/release/RUNBOOK.md`: operations and security runbook (stop-all, recovery).
- `docs/release/MERGING.md`: how pull requests are merged without publishing an email address (`scripts/merge_pr.py`, the commit-identity CI job, the pre-push hook), and its validation (2026-12-11).

## Evidence and evaluation

- `docs/BENCHMARKS.md`: the front door on requests written blind, against main and against a model asked directly (2026-12-24).
- `docs/FAILURES.md`: what is still broken, what was found and fixed, and wrong turns (2026-12-24).
- `docs/RESEARCH_ROADMAP.md`: open research questions, each with the result that would end it (2026-12-24).
- `docs/COMPETITIVE_DEFENSIBILITY.md`: what sets MAYANK apart, and why none of it is a moat today (2026-12-24).
- `docs/CI_BENCHMARKS.md`: every measured number, each tied to a recorded run.
- `docs/TEST_STRATEGY.md`: what counts as working, live and tested.
- `docs/RESEARCH.md`: research plan, experiments and evidence bar (2026-10-17).
- `docs/REFERENCES.md`: verified bibliography.
- `docs/STRATEGY.md`: business, competition and positioning notes (2026-10-17).
- `docs/engineering/INTERMITTENT_FAILURE.md`: one unidentified intermittent test failure (2026-11-17).
- `docs/release/V1_GATE.md`: the V1 gate and its criteria, written before pilot data.
- `docs/release/HUMAN_EVAL.md`: human evaluation protocol (designed, not run).
- `docs/release/PILOT.md`: pilot protocol with the owner's decisions (designed, not run).
- `docs/release/pilot/CONSENT.md`: pilot consent note.
- `docs/release/pilot/PILOT_SHEET.csv`: pilot data sheet (blank template).
- `docs/release/pilot/SOLO_CHECKS.csv`: solo-check sheet (blank template).
- `docs/review_2026_10_26_pending_tests.py`: draft regression tests from the 2026-10-26 review; not collected by pytest, only partly adopted in `tests/test_review_2026_10_26.py`.

## Release and operations

- `docs/RELEASE.md`: how the public demonstration is released: the gates, automatic rollback, the rollback drill, and why merges do not deploy it (2026-12-10).
- `docs/release/READINESS.md`: release readiness and the CONDITIONAL gate decision (2026-12-01).
- `docs/release/RELEASE_NOTES_0.3.0a2.md`: current release notes (2026-12-01).
- `docs/release/PR_DESCRIPTION_0.3.0a1.md`: the 0.3.0a1 pull request text.
- `docs/release/ROLLBACK.md`: rollback procedure for 0.3.0a2 (2026-12-01).
- `docs/release/SMOKE.md`: smoke procedure.
- `docs/release/HISTORY_REWRITE.md`: record of the 2026-11-17 history rewrite.
- `docs/release/HISTORY_REWRITE_MAP.txt`: old-to-new commit id map for that rewrite.
- `docs/SECURITY_V1_INTEGRATION.md`: execution and acceptance integration slice for ALT-7 (banner inside).



## OMEGA (2026-12-17)

Working papers of the OMEGA multi-agent effort: Wave 1 audits and designs (some name tests and files before they existed; those are marked proposed), cross-examinations, and the results.

- `docs/omega/OMEGA_RESULTS.md`: what OMEGA changed, measured before and after, and what it did not show (start here).
- `docs/omega/OMEGA_BASELINE.md`: MAYANK at 10b6d73 before OMEGA, measured offline.
- `docs/omega/OMEGA_COORDINATION.md`: coordination ledger: every agent, its branch, its review and its status.
- `docs/omega/01_architecture.md`: architecture map and capability classification.
- `docs/omega/02_intent.md`: intent compiler: IntentIR design (phase 1: reconnaissance and design).
- `docs/omega/03_twin.md`: cognitive Twin: reconnaissance and design (Phase 1).
- `docs/omega/04_memory.md`: long-term memory: reconnaissance and design (Agent 04, phase 1).
- `docs/omega/05_planning.md`: planning, interruption and recovery (Agent 05).
- `docs/omega/06_routing.md`: model orchestration: what routes, what the data says, the smallest improvement.
- `docs/omega/07_formal_model.md`: MAYANK as a constrained sequential decision process.
- `docs/omega/08_bayes.md`: bayesian machinery: what is implemented, whether it is right, whether the numbers are calibrated.
- `docs/omega/09_control.md`: control theory review: every closed loop in MAYANK.
- `docs/omega/10_complexity.md`: complexity and measured bottlenecks.
- `docs/omega/11_information.md`: information: when to ask, and what to send.
- `docs/omega/12_evaluation_plan.md`: evaluation inventory and the OMEGA evaluation design.
- `docs/omega/12_invest_review.md`: cross-examination of the investment research workflow (`mayank memo`, commit ee194e5).
- `docs/omega/13_thirdeye.md`: third Eye: epistemic verification (phase 1: recon, measurement, design).
- `docs/omega/14_intent_review.md`: adversarial review of commit dfab1c8 (omega/intent).
- `docs/omega/15_execution_integrity.md`: execution integrity: do executed actions stay aligned with the person's intent, and can that be shown afterwards?
- `docs/omega/16_security.md`: security audit (Agent 16, read-only, with reproducers).
- `docs/omega/17_privacy.md`: privacy and governance audit.
- `docs/omega/17_twin_review.md`: cross-examination of `twin_model` (commit 6aac63b, branch omega/twin).
- `docs/omega/18_reliability_review.md`: reliability review of omega/planning crash safety.
- `docs/omega/19_terminal.md`: terminal experience: audit and design (phase 1).
- `docs/omega/19_terminal_after.md`: terminal: frames after the fixes (phase 2).
- `docs/omega/25_investment.md`: verified investment research: workflow design (phase 1).
- `docs/omega/26_commercial.md`: commercial case: claims audit, positioning, design-partner plan, demo script.
- `docs/omega/26_deliverables/demo_script.md`: five-minute demonstration script.
- `docs/omega/26_deliverables/design_partner_proposal.md`: design-partner proposal (draft; fee, term and legal wording in [brackets] are open).
- `docs/omega/26_deliverables/investor_brief.md`: MAYANK investor brief (draft, two pages).
- `docs/omega/27_competition.md`: competition: AI for investment research, and assistants that cite or verify.
- `docs/omega/29_redteam_thirdeye.md`: red team: Third Eye claim verifier.
- `docs/omega/30_baseline.md`: baseline at origin/main.
- `docs/omega/ARCHITECTURE.md`: architecture specification after OMEGA.
- `docs/omega/manuscript/omega.tex`: manuscript: the formal model and the measurements (LaTeX).
- `docs/omega/manuscript/refs.bib`: manuscript bibliography.

## History (superseded)

- `docs/TEST_COMMANDS.md`: test commands for `integration/intent-compiler`; superseded by `scripts/check.sh` (2026-11-16).
- `docs/INTENT_V2_REPORT.md`: intent compiler V2 report; branch merged (PR #7); superseded by `docs/ALTER.md` (2026-11-17).
- `docs/CI_INTENT_MESH.md`: intent compiler and compute mesh notes; superseded by `docs/ALTER.md` (2026-11-16).
- `docs/CI_AMPLIFY.md`: amplification slice status; PR #4 merged, superseded by `docs/ALTER.md` (2026-11-28).
- `docs/CI_ROADMAP.md`: roadmap of 2026-10-27; superseded by `docs/release/V1_GATE.md` and `docs/release/PILOT.md`.
- `docs/CI_ENGINEERING_AUDIT.md`: audit of 2026-10-27; superseded by `docs/release/SAFETY_AUDIT_0.3.0a1.md`.
- `docs/EXISTING_SYSTEM_AUDIT.md`: earlier audits; superseded by `docs/CI_ENGINEERING_AUDIT.md` (2026-10-26).
- `docs/IMPLEMENTATION_PLAN.md`: Milestone 1 plan; delivered, see `docs/MILESTONE1_RESULTS.md` (2026-10-26).
- `docs/MILESTONE1_RESULTS.md`: Milestone 1 sixteen-step results (2026-10-24).
- `docs/release/RELEASE_NOTES_0.3.0a1.md`: superseded by the 0.3.0a2 notes (2026-11-21).
- `docs/release/RELEASE_NOTES_0.2.0rc1.md`: superseded by the rc2 notes (2026-11-16).
- `docs/release/RELEASE_NOTES_0.2.0rc2.md`: superseded by the 0.3.0a1 notes (2026-11-17).
- `docs/release/PR_DESCRIPTION.md`: 0.2.0rc2 pull request text; superseded by `docs/release/PR_DESCRIPTION_0.3.0a1.md` (2026-11-18).
