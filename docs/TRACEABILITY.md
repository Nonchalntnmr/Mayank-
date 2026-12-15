# Requirements traceability

Each requirement of the two founding documents of 2026-12-15 is checked here against the code on main 61d8e31:
- the **founding directive** (rows D1 to D30);
- the **cognitive intelligence mandate** (rows M1 to M37).

Closely related sections share a row. Every file cited exists, and `tests/test_docs_cite_real_evidence.py` checks
that. The context every session starts from is in `docs/PROJECT_CONTEXT.md`.

**Statuses:**

| code | meaning |
|---|---|
| **VER** | implemented and verified: a test exercises it, or a results file measures it |
| **UNV** | implemented but unverified: the code exists; it is tested only on fixtures or a stand-in model, or its value on real work is unmeasured |
| **PART** | partially implemented: some of the requirement exists |
| **EXP** | experimental: built behind an opt-in, and not validated on real input |
| **PROP** | architectural proposal: a direction with no implementation to speak of |
| **RES** | research problem: needs an open question answered before code |
| **MISS** | missing |
| **CONTRA** | contradicted by the current implementation, often deliberately |

"Fixture" means synthetic and offline; "live" means real models.

## The smallest runnable MVP (directive §12)

**What already exists:** Milestone 1 (2026-10-24) is a sixteen-step flow that covers most of the twelve steps.
- **The project:** a toy code repository.
- **Offline:** it passes over HTTP with a real restart (`tests/test_milestone1_demo.py`), with the second provider on a
  recorded wire format.
- **Live:** it passed 16 of 16 on its third run, with Anthropic models only
  (`experiments/milestone1/live-run3-2026-10-24.json`, `docs/MILESTONE1_RESULTS.md`).

**What the MVP adds:**
- a research objective over real evidence, with evidence kept separate from assumptions;
- a readable receipt of the whole run;
- a re-run live on current code.

| # | MVP step | existing code | state |
|---|---|---|---|
| 1 | a meaningful research objective | `alter research test` and `watch` (`src/pcim/alter.py`); `mayank do` (`src/pcim/kernel/cli.py`); project goals (`src/pcim/workspace.py`) | **exists** |
| 2 | an inspectable plan | intent compiler (`src/pcim/intent_compiler.py`): a typed specification with a gate decided by code; the kernel's Planning agent with every decision recorded (`mayank show RUN`) | **exists**; the research tools show assumptions, but no plan |
| 3 | a real model provider | adapters (`src/pcim/adapters/__init__.py`); `claude-cli` used live in every experiment; research tools can name other providers (#202) | **exists**; only Anthropic models have run live |
| 4 | real evidence retrieved or processed | notes and PDFs (`src/pcim/pdftext.py`), the Obsidian vault (`src/pcim/vault.py`), OpenAlex (`src/pcim/papers.py`), Crossref (`src/pcim/retractions.py`), Third Eye's brief over git and GitHub (`src/pcim/thirdeye.py`) | **exists**; Milestone 1 read a toy repository, not research evidence |
| 5 | evidence kept separate from assumptions | `src/pcim/invalidate.py` (assumptions, threats from notes, coverage); intent specs (assumptions, provenance checked); claim statuses (`src/pcim/exchange.py`); Third Eye (remembered, sourced, recommendation) | **exists in pieces**; no single record joins them |
| 6 | the cognitive context saved | encrypted SQLite store (`src/pcim/store.py`), project notes and claims, watch state (`src/pcim/mayank.py`) | **exists** (Milestone 1 step 5) |
| 7 | the application restarts | a new process on the same store; the kernel queue resumes interrupted jobs (`src/pcim/kernel/queue.py`) | **exists** (Milestone 1 step 6, live) |
| 8 | the context recovered | `Agent.briefing` (`src/pcim/agent.py`) | **exists** (Milestone 1 step 7: decisions and claims identical) |
| 9 | a consequential action authorized | governor decide and approve (`src/pcim/governor.py`); approvals over the API | **exists**: a file write and a test run. External actions (send, publish, spend) do not exist as tools, on purpose |
| 10 | executed within the granted permissions | governor recheck at execution time; path jail; Seatbelt confinement (`src/pcim/sandbox.py`, `src/pcim/kernel/confine.py`) | **exists** (Milestone 1 steps 12 to 14, live) |
| 11 | the result independently checked | `Gateway.verify_claim` (`src/pcim/exchange.py`); kernel Verification; corroboration by a second model (`--check`) | **exists**; live it was same-vendor only ("weaker independence") |
| 12 | a readable execution and evidence receipt | an ask's receipt (`src/pcim/engine.py`); the kernel's event log; the hash-chained audit (`src/pcim/sovereignty/audit.py`) | **missing as one artifact**: the parts exist, with no readable receipt of a whole run |

**Smallest runnable MVP:**
- **Scope:** Milestone 1's flow, re-pointed at a research objective.
  1. Add a folder of real papers.
  2. Test a hypothesis, keeping assumptions and evidence apart.
  3. Record the findings as claims.
  4. Restart, and resume from the briefing.
  5. Approve one write: a findings note in the project.
  6. Verify one claim independently.
  7. Print one receipt joining the plan, the evidence cited, the model calls, the approvals, the verification and
     the audit entries.
- **Acceptance:** two runs of `scripts/milestone1_live.py`, extended with these steps, pass live on current main, each
  with a recorded JSON file. The receipt names every note and model call, and no mocked step counts.
- **Missing pieces:** the receipt, and the research steps in the live script. Everything else exists.

## Founding directive

| § | requirement | status | code | tests · evidence | limits · security | acceptance · next action |
|---|---|---|---|---|---|---|
| D1–2 | vision and product identity: a cognitive OS, not a chatbot | PROP | the components in the rows below | the rows below | the vision is wider than the code: see M1, M2, M10 | guides the work; held in `docs/PROJECT_CONTEXT.md` |
| D3 | the pipeline from intention to learning, each stage with a contract, observable state and failure conditions; no needless model calls; effort scaled to the task | PART | `src/pcim/intent_compiler.py`; `src/pcim/kernel/agents.py` (twenty agents as a graph); `src/pcim/kernel/decide.py` (coalition, clarify, simulate) | `tests/test_kernel.py`, `tests/test_intent_compiler.py`; `experiments/mayank_kernel/RESULTS.md` (1000/1000 fixture, 0/813 needless asks) | coalition values are hand-set priors; stages emit events, but not every stage has a measured failure rate | every stage has a typed input and output and a failure counter in `mayank status`; next: record the failure rate per stage from kernel.db |
| D4 | terminal-native: plan, do, debate, learn, weekly, models, status | PART | `src/pcim/terminal.py` (`ci plan`, `do`, `learn`, `weekly`, `models`, `status`, `mode`, `challenge`); `src/pcim/kernel/cli.py` (`mayank do`, `think`, `simulate`, `status`, `runs`, `show`, `queue`, `learn`, `benchmark`); `src/pcim/alter.py` | `tests/test_alter_cli.py`, `tests/test_kernel_queue.py`, `tests/test_terminal_twin_audit.py` | the commands are split across `ci`, `alter` and `mayank`; there is no `mayank debate`, `plan` or `weekly` (debates exist in the panel and API) | one front door; next: alias `mayank plan`, `weekly` and `debate` to their existing implementations, without breaking `ci` |
| D5 | Execute, Amplify and Learn change behaviour, permissions, strategy and evaluation | PART; CONTRA on permissions | `src/pcim/modes.py`, `src/pcim/assist.py` | `tests/test_amplify.py`, `tests/test_mayank_amplify.py` | `src/pcim/modes.py` states that a mode "changes how CI answers, never what it is allowed to do", which matches M11 (intelligence apart from authority) | a decision for the owner: keep modes out of permissions (recommended, per M11), or let a mode narrow but never widen them |
| D6 | twenty specialised asynchronous agents: concurrent, observable, cancellable, worth their cost | UNV | `src/pcim/kernel/agents.py` (20 classes), `src/pcim/kernel/core.py`, `src/pcim/kernel/queue.py` | `tests/test_kernel.py`; scheduler 7.48× at 8 workers on simulated work, and ablations, in `experiments/mayank_kernel/RESULTS.md` | the speed-up is on simulated work; the reader scores 13/88 on held-out phrasings; agent value is a prior, not learned | the gain over a single call measured on real tasks; next: a live paired study of kernel against a single call on research tasks |
| D7–8 | Third Eye as a multimodal subsystem; practical, Stark-level camera interaction | EXP | `src/pcim/thirdeye.py` (context brief); `src/pcim/dashboard/mayank-hands.js`, `src/pcim/dashboard/mayank-xr.js` (camera hands, opt-in, behind a consent dialog) | `tests/test_mayank_camera_hands.py`, `tests/test_mayank_gauntlet.py`, `tests/test_mayank_stark.py`; `scripts/mayank_gauntlet.mjs` (engine 14 of 15, the miss being latency) | synthetic hands only, with no real-hand recording measured; the name Third Eye means different things in the documents and the code | false activations, precision, recovery time and end-to-end latency measured on real recordings; next: record five real sessions and replay them through the gauntlet |
| D9 | restrained design where every visual maps to real state | PART | `src/pcim/dashboard/mayank-app.js`; agent activity built only from kernel.db (#141) | `tests/test_mayank_trust.py`, `tests/test_mayank_queue_view.py`; axe: 0 WCAG A or AA violations (`docs/ENGINEERING_LEDGER.md`) | reviews found the visuals ahead of the function | each indicator traced to its data source in a test; next: an audit of the remaining decorative motion |
| D10 | a website that answers what, why, why better, what now, and why trust it; guided onboarding | PART | `scripts/mayank_static.py`, `scripts/mayank_site/why.html`, `scripts/mayank_site/evidence.html` | `scripts/mayank_site/smoke.cjs`, `tests/test_mayank_site.py`; startup block 0.85 to 0.08 s, and the "2 FPS" traced to a browser without a GPU (`docs/ENGINEERING_LEDGER.md`) | no measure of first-use activation with real visitors | a visitor reaches a meaningful result within 60 s; next: the test panel as the main view (in progress in a parallel pull request) |
| D11 | a verified production deployment, smoke tests, monitoring, and a rollback that works | PART | `scripts/mayank_site/release.py` (12 gates, automatic rollback, `--drill-rollback`) | `tests/test_mayank_release.py`; the newest release record (outside the repository) has every gate passing at f24118e | no error monitoring; main is ahead of production | a record per release, and a rollback drill recorded; next: add monitoring, and release main |
| D12 | one real vertical slice | PART | the MVP section above | `tests/test_milestone1_demo.py`; `experiments/milestone1/live-run3-2026-10-24.json` | a code task, not research; Anthropic only; not re-run since 2026-10-24 | the MVP acceptance above |
| D13–14 | the historical audit and evaluation numbers | see "Historical claims checked" | | | | |
| D15 | private merges: noreply identity, every commit checked, CI on the exact merge, safe against a moving main, proven in a test repository, documented | VER, with one exception | `scripts/merge_pr.py`, `scripts/merge_check.py`, `scripts/scan_identity.py` | `tests/test_merge_pr.py`, `tests/test_merge_check.py`, `tests/test_scan_identity_tree.py`, `tests/test_scan_identity_untracked.py`; the commit-identity CI job; the test-repository proof in `docs/release/MERGING.md` | main's tip 61d8e31 is a merge commit made by GitHub (noreply author, scan passes), outside the procedure | every merge commit on main made by the script; next: find what merged #202 through GitHub and route it through the script |
| D16 | the outstanding workstreams | PART | | #167, #169, #170, #111, #112 and #114 are merged; open at this writing: #201, #203, #204, #205 | the history clean-up awaits the owner's approval (`scripts/rewrite_history.py`, `docs/release/HISTORY_REWRITE.md`) | recorded per session in `docs/PROJECT_CONTEXT.md` |
| D17 | trust by architecture: default deny, scoped and revocable authority, previews, cancel, audit, secrets, editable memory, local-first | VER | `src/pcim/governor.py`, `src/pcim/workspace.py`, `src/pcim/sovereignty/egress.py`, `src/pcim/sovereignty/consent.py`, `src/pcim/sovereignty/credentials.py`, `src/pcim/sovereignty/audit.py`, `src/pcim/sandbox.py` | `tests/test_workspace.py`, `tests/test_memory_and_sovereignty.py`, `tests/test_withheld_credentials.py`, `tests/test_execution_boundaries_v1.py`, `tests/test_cancel_across_processes.py`, `tests/test_erase_everything.py`, `tests/test_export_everything.py`, `tests/test_mayank_undo.py` | security is lexical in places; under an autonomy grant, test runs default to no confinement on macOS (`docs/ENGINEERING_LEDGER.md` risk 2) | keep the rule that code, not a model, grants authority; next: confinement on by default under autonomy |
| D18 | intelligence amplification shown by controlled evidence | RES | `src/pcim/modes.py`, `src/pcim/growth.py`, `src/pcim/beliefs.py` (calibration) | Amplify's loop on fixtures only; `docs/release/HUMAN_EVAL.md` designed, not run | no claim that MAYANK raises ability is made | a controlled study of later unassisted performance; next: run the designed human evaluation within the pilot |
| D19 | own the orchestration layer: model-independent routing, long-running state, verification, permissions | PART | `src/pcim/routing.py`, `src/pcim/registry.py`, `src/pcim/routing_learned.py`, `src/pcim/policy/select.py`, `src/pcim/adapters/__init__.py` | `tests/test_router.py`, `tests/test_routing_learned.py`, `tests/test_exchange_and_providers.py` | only Anthropic models run live; the keyword router was not better than direct (`docs/release/V1_GATE.md`) | a live run on a second vendor; next: one paid cross-vendor run when a key exists |
| D20–21 | commercial wedge, revenue, fundraising | PROP; kept out of the repository | the research tools (rows M13, M28) | `alter research report --json` gives counts for a pilot (`tests/test_alert_feedback.py`) | there is no billing; fundraising material is not tracked here | paying use by a narrow segment; next: the pilot |
| D22 | a demonstration on a real research problem, from primary evidence | PART; the named rehearsal is MISS | `scripts/mayank_site/demo-invalidate.json` (a recorded test on a made-up notebook), `scripts/mayank_site/demo.mp4` | `scripts/mayank_site/smoke.cjs` | the public demonstration is synthetic by rule; no artifact of the merger-dispute rehearsal exists in the repository | a repeatable local run on public primary sources with a receipt (the MVP); next: build it after the MVP receipt |
| D23 | human pilots measuring activation, completion, retention, trust and willingness to pay | PART: instruments exist, no pilot | `src/pcim/pilot.py`, `src/pcim/alter.py` (`research rate`, `research report`) | `tests/test_alter_pilot_steps.py`, `tests/test_alert_feedback.py`; `docs/release/PILOT.md` | zero participants | five to ten researchers for three weeks, with the report exported; next: the owner recruits |
| D24 | mobile and other devices | PART | phone journeys on the public site (`scripts/mayank_site/smoke.cjs`); local server and API (`src/pcim/api.py`) | `tests/test_mayank_layout.py` | no native app, no installable web app, no approvals from a phone | do not build before the core is used (§24); next: none |
| D25 | a mathematical foundation turned into algorithms | PART | `src/pcim/beliefs.py` (Bayes factors with source reliability), `src/pcim/kernel/decide.py` (Thompson sampling, Monte Carlo, value of information, Brier), `src/pcim/growth.py` | `tests/test_beliefs.py`, `tests/test_kernel_forecast.py` | there are no papers in the repository; `docs/RESEARCH.md` holds the research plan | each formal claim tied to a test; next: write it up from the code that exists |
| D26 | performance measured against baselines | VER, for what was measured | `src/pcim/kernel/queue.py`, `scripts/bench_runtime.py` | `experiments/bench/baseline-2026-10-26.json`; startup 900 to about 150 ms (#171); queue timings (#200) | measured on one device | every optimisation has a baseline file |
| D27–30 | operating principles, execution order, the required response | process | `docs/PROJECT_CONTEXT.md` | `tests/test_docs_cite_real_evidence.py`, `tests/test_docs_index.py`, `tests/test_changelog.py` | | the session protocol in `docs/PROJECT_CONTEXT.md` |

## Cognitive intelligence mandate

| § | requirement | status | code | tests · evidence | limits · security | acceptance · next action |
|---|---|---|---|---|---|---|
| M1–2 | intention as the interface; a universal intent taxonomy with combined intents | PART | `src/pcim/kernel/agents.py` (12 request classes, from math to what-if); `src/pcim/intent_compiler.py` (outcome kinds: deliverable, external action, destructive change; several outcomes per request) | `tests/test_intent_compiler.py`, `tests/test_intent_preservation.py` | 12 classes against a taxonomy of about a hundred verbs | a measured map from taxonomy to classes; next: no expansion before the wedge is used |
| M3 | an intent compiler producing structured, executable objects | PART | `src/pcim/intent_compiler.py`: outcomes, steps, assumptions, conflicts, missing permissions, dependency graph, gate, sealed record | `tests/test_intent_compiler.py`; `experiments/eval_v4/` (needless asks 1/21 against 10/21) | no posterior over interpretations, budget, risk class or recovery strategy on the object | add the missing fields when a consumer needs them |
| M4 | composable intents: parallel, conditional, recurring, event-triggered, long-horizon | PART | dependency graphs; durable goals (`src/pcim/goals.py`); watches are persistent and event-triggered (`src/pcim/mayank.py`); the kernel queue | `tests/test_alter_goals.py`, `tests/test_watch.py`, `tests/test_kernel_queue.py` | no general conditional or recursive composition | next: none until a workflow needs it |
| M5 | Bayesian inference over intent | RES | the kernel Intent agent merges readings that lead to the same action before deciding to ask (`src/pcim/kernel/agents.py`) | none calibrated | a model's confidence is not used as a probability | a calibration study of interpretation confidence |
| M6 | ask only when the value of asking exceeds its cost | VER on fixtures and evaluations | `src/pcim/intent.py` (value of information), `src/pcim/kernel/decide.py` | kernel: asked 125/125 when needed, 0/813 when not (fixture); held-out v2 3/11 asked when needed; `experiments/eval_v4/` | weaker on held-out phrasings | the ten-point satisfaction goal pre-registered on a held-out ambiguous set |
| M7–9 | a cognitive twin, a latent human state H(t), adaptation to the person | PART; H(t) is RES | `src/pcim/twin.py` (weekly review), `src/pcim/profile.py`, `src/pcim/growth.py` (knowledge tracing), `src/pcim/assist.py` (bandit over styles) | `tests/test_twin_do.py`, `tests/test_terminal_twin_audit.py`, `tests/test_adapters_and_learning.py` | no H(t) in code, and no profiling of emotion, on purpose | the person can inspect, correct and delete every inferred field |
| M10 | universal cognitive infrastructure | PROP | | | | |
| M11 | the person is sovereign; inferred intent is not authorization | VER | `src/pcim/governor.py`; the intent compiler's gate is decided by code; `src/pcim/modes.py` never touches authority | `tests/test_execution_boundaries_v1.py`, `tests/test_specialist_gate_order.py`, `tests/test_workspace.py` | | keep |
| M12 | anti-dependency: the person's long-term capability | RES | Learn mode, unassisted checks and calibration (`src/pcim/beliefs.py`, `src/pcim/dashboard/mayank-learn.js`) | calibration panel on fixtures only | unmeasured on people | independent performance measured in the pilot |
| M13 | adversarial reasoning that improves outcomes | PART | `src/pcim/challenge.py`, `src/pcim/invalidate.py`, `src/pcim/watch.py`, kernel Critic, debates (`src/pcim/mayank.py`), corroboration (`--check`) | `experiments/invalidate/RESULTS.md` (not better than one call at equal length); `experiments/watch/RESULTS.md` (better than plain on answered objections, not better than context); corroboration made one catch in 52 | the narrow claim is the watch against plain; the test against the model is not won | pre-register MAYANK against context at a scale where the notes do not fit one prompt |
| M14 | a Bayesian belief engine: provenance, contradictions, independence of sources | VER, unit-level | `src/pcim/beliefs.py` (evidence, propagation, calibration, source reliability; one fact no longer moves every belief by one ratio, #173) | `tests/test_beliefs.py`, `tests/test_belief_resolve_by.py` | copies of one source counted as independent are not detected automatically | duplicate sources collapsed, with a test |
| M15 | an evidence ledger separating source kinds | PART | `src/pcim/exchange.py` (claims with statuses), Third Eye (remembered, sourced, recommendation), intent provenance | `tests/test_mcp_and_slice_api.py`, `tests/test_specialist_receipts.py` | primary and secondary sources are not distinguished | one ledger schema with source kinds |
| M16 | causal reasoning | PART | `src/pcim/invalidate.py` threat types (confounding; reverse causation and identification in #204, not yet merged) | `tests/test_invalidate.py` | no causal-inference engine; threat labels come from a model | next: none beyond the research tools |
| M17 | counterfactuals with assumptions and sensitivity | PART | `mayank simulate`: Monte Carlo over plans, and a what-if on beliefs (`src/pcim/kernel/decide.py`, `src/pcim/beliefs.py`) | `tests/test_kernel.py`, `tests/test_beliefs.py` | no sensitivity analysis is reported | sensitivity reported with each what-if |
| M18 | bounded, reversible, evaluated self-improvement | PART | `mayank learn` (refits the forecast correction, `--rollback N`); `--improve` keeps only a strict improvement; learned routing | `tests/test_kernel_forecast.py`, `tests/test_routing_learned.py` | only the forecast correction is refitted; alert ratings are collected but not yet used | ratings feed the watch threshold, with a held-out check |
| M19 | a temporal knowledge graph | PART | the field's typed "rests on" links, belief histories (#160), week by week (#149) in the dashboard; `src/pcim/beliefs.py` | `tests/test_mayank_weeks.py`, `tests/test_mayank_semantic_field.py` | no general typed temporal graph store | next: none until a measured need |
| M20 | layered memory: export, delete, correct, retain | PART | `src/pcim/memory.py`, `src/pcim/store.py`, `src/pcim/vault.py` (Obsidian, opt-in), `src/pcim/embed.py` | `tests/test_memory_and_sovereignty.py`, `tests/test_erase_everything.py`, `tests/test_export_everything.py`, `tests/test_research_sources.py` | no episodic, procedural or semantic split | next: none until retrieval quality is measured |
| M21 | a world model refreshed before acting | PART | `mayank status`; Third Eye's brief; the governor's recheck at execution time; `src/pcim/mesh.py` (measured local compute) | `tests/test_mesh.py`, `tests/test_workspace.py` | | |
| M22 | routing by task, cost, privacy and reliability, with fallback | UNV, live | `src/pcim/routing.py`, `src/pcim/registry.py`, `src/pcim/kernel/decide.py` (Thompson sampling over models) | `tests/test_router.py`, `tests/test_routing_live_harness.py` | live on Anthropic only; model choice is split across several paths (`docs/ENGINEERING_LEDGER.md` risk 4) | one routing path, measured on two vendors |
| M23 | distributed computation, honestly described | PART | `src/pcim/mesh.py` (discover, bench, place: privacy first) | `tests/test_mesh.py` | no remote workers | |
| M24 | one unified runtime | PART | one package, four entry points (`pcim`, `ci`, `alter`, `mayank`; `pyproject.toml`) | | the brands MAYANK, ALTER and PCIM all appear | one front-door command |
| M25 | the action space: reason, clarify, execute, verify, recover, escalate, stop | PART | kernel plans include answer, clarify, model, ALTER, decline (`src/pcim/kernel/agents.py`); Recovery and Verification agents | `tests/test_kernel.py`; `experiments/mayank_kernel/RESULTS.md` (recovery numbers from a scripted stand-in) | there is no explicit "stop" or "escalate" policy | the actions named in kernel events |
| M26 | a trusted execution kernel separate from the model | VER, with limits | `src/pcim/governor.py`, `src/pcim/sandbox.py`, `src/pcim/kernel/confine.py` | `tests/test_test_confinement_modes.py`, `tests/test_isolation.py`, `tests/test_safety_followups.py`, `tests/test_linux_sandbox_setup.py` | full sandboxing is not claimed; the sandbox is probed per machine | |
| M27 | feedback from execution: intended, expected, observed, verified | PART | goals' verified outcomes (`src/pcim/goals.py`), kernel forecasts against outcomes | `tests/test_goal_honest_done.py`, `tests/test_kernel_forecast.py` | | |
| M28 | proactive, permissioned intelligence | PART | research watches, paper watch, retraction watch, daily digest (`src/pcim/mayank.py`, `src/pcim/papers.py`, `src/pcim/retractions.py`) | `tests/test_watch.py`, `tests/test_retractions.py`, `tests/test_research_digest.py`; `experiments/retractions/RESULTS.md` (99/100, 0/100) | the paper watch is not measured; checks run on demand or by cron | measured usefulness in the pilot (alert ratings) |
| M29–30 | Third Eye as spatial intelligence; natural interaction (voice, gesture, cross-device) | EXP | `src/pcim/dashboard/mayank-hands.js`, `src/pcim/dashboard/mayank-xr.js`, `src/pcim/voice.py`, `src/pcim/mcp_server.py` | `tests/test_voice.py`, `tests/test_mayank_voice_states.py`, `tests/test_mcp_and_slice_api.py` | fixture only: stand-in recognizer, synthetic hands | as D7–8 |
| M31 | composable modes that keep context across changes | PART | the mode is chosen per request (`src/pcim/modes.py`) | `tests/test_amplify.py` | carrying context across a change of mode is untested | a test that changes modes in one session |
| M32–33 | a unified objective J under hard constraints; the mathematical agenda | RES | the kernel's utility: p × R minus weighted cost and time (`src/pcim/kernel/decide.py`); hard limits enforced outside it by the governor | | J is not implemented as stated | each term of J estimated from logged runs |
| M34 | evaluation beyond benchmarks | PART | `experiments/` (clarification, verified completion, calibration, permission tests) | `docs/CI_BENCHMARKS.md` | human learning, independent performance and decision quality are unmeasured | the pilot's instruments |
| M35–37 | why MAYANK, the ultimate experience, instructions | PROP | this matrix and `docs/PROJECT_CONTEXT.md` | | | updated each session |

## Historical claims checked (directive §13 and §14)

| claim | artifact found | verdict |
|---|---|---|
| package 0.3.0a2 | `pyproject.toml` | **current** |
| about 1,249 tests | `docs/release/READINESS.md`: "1249 passed, 13 skipped" | **outdated**: 1694 passed, 13 skipped on main 61d8e31 |
| twenty typed agents | `src/pcim/kernel/agents.py`: 20 classes | **current**; their value is measured on fixtures and simulated work (row D6) |
| scheduler, durable goals, governor, Claude adapter, verification, SQLite memory | `src/pcim/kernel/core.py`, `src/pcim/goals.py`, `src/pcim/governor.py`, `src/pcim/adapters/claude_cli.py`, `src/pcim/exchange.py`, `src/pcim/store.py` | **current** |
| 16/16 mocked milestone steps | `tests/test_milestone1_demo.py`; `docs/MILESTONE1_RESULTS.md` | **understated**: there is also a live 16/16 (third run, 2026-10-24, Anthropic only), in `experiments/milestone1/live-run3-2026-10-24.json` |
| human pilot count zero | `docs/release/PILOT.md` | **current** |
| 154 tests passing | `docs/CI_AMPLIFY.md`: 132 before the amplification slice, 154 after it (2026-11-11) | **historical**, accurate for that slice |
| 645 passing tests | none | **unsupported**: the 645 in `docs/CI_INTENT_MESH.md` and `docs/INTENT_V2_REPORT.md` is 645 s of modelled person time for direct execution |
| 24/24 live tests | `experiments/mayank_kernel/RESULTS.md`; `docs/release/V1_GATE.md` | **ambiguous**: several different 24/24 results exist (kernel calculations verified 24/24; direct and router 24/24); do not combine them |
| V3 better than V2.1, p = 0.016 | `docs/CI_INTENT_MESH.md` §5c | **accurate, needs context**: V3 14/16 against V2.1+ 7/16 (p = 0.0156). Direct execution scored 16/16, V3 did not beat it (p = 0.50), and direct stayed the default. The other p = 0.016 (`docs/INTENT_V2_REPORT.md`) is direct 16/16 against V2.1's planning 9/16 |
| needless questions 10/21 to 1/21 | `docs/release/READINESS.md`; `experiments/eval_v4/` | **accurate**: V3.3 against V3.2 on clear requests, McNemar p = 0.004 |
| cost $2.92 to $2.57 | `docs/release/READINESS.md` | **accurate**: the eval_v4 intent runs, V3.2 against V3.3 (85 against 72 calls) |
| direct 24/24, router 24/24, V3.3 21/24, planning-assisted 22/24 | `docs/release/READINESS.md`, `docs/release/V1_GATE.md` | **accurate, needs context**: planning and the router were "not shown better" than direct; these are not wins |
| local end-to-end 37/37 | `docs/release/PR_DESCRIPTION.md` and `docs/engineering/PIPELINE_MAP.md` (`scripts/e2e_terminal.py`) | **historical**: the 2026-11 terminal e2e. A separate 37/37 is H4 in the intent evaluations, and another is the 37 "tested" coding answers |
| 0.2.0rc2 CONDITIONAL | `docs/release/RELEASE_NOTES_0.2.0rc2.md`, `docs/release/READINESS.md` | **historical**; the current release is 0.3.0a2, still CONDITIONAL |
| main is exactly #170, merges paused | git history | **outdated**: #171 to #202 merged since, through `scripts/merge_pr.py`, except main's tip (row D15) |

## Status counts

Over the 53 rows of the two matrices: 23 for the directive and 30 for the mandate. A row with two statuses is
counted under the first. The directive's row D13–14 points to the section above, so it is left out.

| status | directive | mandate | total |
|---|---|---|---|
| VER | 3 | 4 | 7 |
| UNV | 1 | 1 | 2 |
| PART | 13 | 19 | 32 |
| EXP | 1 | 1 | 2 |
| PROP | 2 | 2 | 4 |
| RES | 1 | 3 | 4 |
| MISS | 0 | 0 | 0 |
| CONTRA | 0 | 0 | 0 |
| process, not a requirement | 1 | 0 | 1 |

**Two findings stand apart from the counts:**
- **MISS, inside two rows:** the demonstration rehearsal (D22) and the single readable receipt (MVP step 12).
- **CONTRA, deliberately:** a mode never changes permissions (D5), on the principle of M11.
