# 01. Architecture map and capability classification

Agent 01. Base: omega/integrate = origin/main 10b6d73 (package version 0.3.0a2, pyproject.toml:8). Offline only. Method: `ast` import graph (script `/private/tmp/claude-501/omega/a01/graph.py`, scratch, not committed), reading code, and targeted pytest runs with `PCIM_EMBEDDER=hashing-512` and a temporary `PCIM_HOME`. Docs were used only to find where to look. Where a claim is a judgment rather than a measurement it says "hypothesis" or "proposal".

Scale: 142 modules (incl. 8 `__init__`), 47,335 lines under src/pcim; 169 test files, 30,629 test lines; 7,209 lines of docs/*.md.

## 0. Findings that matter most

1. The top-level import graph is acyclic (SCC over module-body imports: none), but 307 of 587 import edges are function-level (lazy) imports, and with them one strongly connected component of 50 modules forms (section 2). Layering is held together by deferred imports, not by structure.
2. "Third Eye" names three different things. `thirdeye.py` is a model-free evidence brief for goals, not a verifier (thirdeye.py:1-3). `horizon/verify.py:1` calls itself "Third Eye for an answer" and is the claim-vs-records matcher. `docs/PROJECT_CONTEXT.md:59-65` says the founding meaning is spatial/multimodal interaction (dashboard hands/xr JS). Anyone reading "Third Eye verification" must say which.
3. Claim verification is lexical/embedding proximity, not truth checking. `horizon/verify.match` (verify.py:78-125) marks a claim "sourced" if a sent record is within the embedder band or shares two content words. The only state backed by an independent method is `computed` (kernel solvers). `agreed` needs a second model call and is explicitly not "verified" (verify.py:9-12).
4. Four ways a request is carried out coexist: kernel run (`kernel/runtime.py:410`), goal (`goals.GoalStore`), plan execution (`plan_exec`, used by `ci execute` and the horizon objective flow) and plain ask (`engine.ask_routed`). `mayank execute` goes to goals; the TUI objective flow goes to plan_exec (`horizon/runtime.py:399,435`; `horizon/tui.py:1242`). Same user intent, two executors.
5. Short-term conversation memory exists only in the classic session: `front.session` passes the last 3 turns into `ask_request` (front.py:326-328) and stores turns sealed in kernel.db (front.py:848-873). The horizon runtime's `ask` calls `mayank.ask(question)` with no history (horizon/runtime.py:123-160); `horizon/session.py:21` keeps `history` "memory only" for display. The coordination ledger lists a coordinator branch working on this.
6. The HTTP surface is large (123 routes in api.py) and thinly tested at the file level: `tests/test_api.py` has one test function. Coverage comes from 23 other test files that use `TestClient`. The dashboard JS (about 9,000 hand-written lines excluding binary assets) has a jsdom test (`tests/test_run_dashboard.cjs`) that cannot run in this checkout: `Cannot find module '../.dev/node_modules/jsdom'` (command output below).
7. Dead-weight and drift: `pyproject.toml:32` documents an extra `neural` for src/pcim/policy/neural.py, which does not exist (`ls src/pcim/policy/`: candidates, features, heuristic, learned, prior, select). `execution_routing.py` is a 35-line wrapper with one caller. `kernel/cw.py` (v1 study) is superseded by `cw2.py` per its own docstring (cw2.py:1-5).

## 1. Module inventory (src/pcim)

Entry points (pyproject.toml:47-52): `pcim`=cli:main, `ci`=terminal:main, `alter`=alter:main, `mayank`=front:main, `pcim-mcp`=mcp_server:main.

### Core engine and storage
| Module | Lines | Purpose |
|---|---|---|
| types.py | 138 | Shared dataclasses/kinds; dependency-free (fan-in 43) |
| engine.py | 943 | `PersonalCI`: orchestration over every layer: remember, ingest, select context, route, ask, feedback |
| store.py | 970 | Encrypted per-record SQLite store: items, grants, audit, interactions, policy state |
| memory.py | 307 | Layer B temporal (bitemporal) memory with supersession, correction, crypto-shred deletion |
| embed.py | 210 | Embedders (hashing-512 offline, sentence-transformers optional) |
| profile.py | 79 | Layer A "Intelligence DNA" document |
| intent.py | 79 | Layer C task classifier and value-of-information clarify rule |
| learning.py | 125 | Layer H controlled continual learning over policy state |
| feedback.py | 56 | Layer G signals to reward |
| assist.py | 96 | Layer E how-to-help adaptation |
| modes.py | 133 | EXECUTE / AMPLIFY / LEARN mode resolution |
| growth.py, spacing.py | 131, 239 | Skill-growth and dependence measurement; spaced review scheduling |
| evaluation.py | 143 | Scorecards (productivity, cognition, orchestration) |
| exchange.py | 425 | Cross-model context exchange and the claim and evidence ledger (`ClaimLedger`, `Gateway`) |
| backup.py | 246 | Consistent backup/restore of `$PCIM_HOME` |
| textsafe.py | 22 | Strip control characters before text reaches the terminal |

### Routing and model registry
| Module | Lines | Purpose |
|---|---|---|
| registry.py | 211 | Model registry, availability, role-based deterministic `route(role, vendors, author)` |
| routing.py | 459 | Task-aware model plan (`estimate`, `plan`): requirement tier, candidates, cost |
| routing_learned.py | 457 | Embedding + calibrated logistic regression tier estimator; trained artifact `data/routing_model.json` |
| execution_routing.py | 35 | `select(role, vendors, provider, model)`: validated wrapper over `registry` for specialists |
| router.py | 215 | NOT model routing: decides direct / clarify / plan for a workspace request |
| mesh.py | 327 | Measured local compute inventory and where a workload may run |
| adapters/* | 44-611 | Provider adapters: anthropic, claude_cli (611), gemini, openai_compat, mock, mock_agent, pricing, render, base, cli_probe |

### Workspace, goals, planning, execution
| Module | Lines | Purpose |
|---|---|---|
| workspace.py | 595 | Projects, autonomy settings, provider grants, project notes |
| goals.py | 1,119 | Durable resumable goals (`GoalStore`), approval pauses, honest-done verification (`verify_tasks`) |
| agent.py | 781 | Governed tool-loop agent: sessions, approvals, reflection |
| governor.py, risk.py | 201, 138 | Authority over every tool call; risk-calibrated authorization |
| tools.py, tasks.py | 424, 518 | Typed tools; durable task queue (row before execution) |
| sandbox.py, _test_worker.py | 209, 73 | bubblewrap adapter (Linux); test runner worker |
| intent_compiler.py | 880 | Rough instruction to typed spec (outcomes, steps, questions, gate); plan records; `compile_intent` (line 747) |
| plan_exec.py | 666 | `ci execute`: runs an approved compiled plan step by step through the agent |
| planner.py | 73 | Retrieval planning only (queries the model wants to run); unrelated to plan_exec |
| orchestration.py, run_service.py, run_state.py, work_contracts.py | 261, 195, 308, 91 | Serialized specialists, run lifecycle, encrypted run snapshots, specialist contracts |
| identity_guard.py, identity_scan.py | 97, 120 | Personal-identifier scan of goal output and diffs (release gate) |
| challenge.py, beliefs.py, twin.py, twin_do.py | 190, 1124, 715, 104 | Adversarial challenge records; belief confidence/outcomes; weekly twin review; twin consent for `ci do` |
| thirdeye.py | 389 | Evidence brief for a goal (git, gh, vault, remembered records), with citations and `withheld` list; no model call |
| discover.py | 396 | Capability discovery shown from the person's own use |

### Front ends and servers
| Module | Lines | Purpose |
|---|---|---|
| front.py | 1,127 | `mayank` front door: route (kernel/goal/ask), session log, command table |
| alter.py | 2,615 | `alter` CLI and classic REPL; goals, permissions, research, backup, pilot |
| terminal.py | 1,376 | `ci` CLI (ask, route, plan, execute, do, weekly, mesh, twin, doctor...) |
| cli.py | 178 | `pcim` CLI (init, remember, ingest, consent, ask, serve...) |
| api.py | 1,049 | FastAPI app, 123 routes, bearer-token auth; serves dashboard |
| mcp_server.py | 170 | MCP server: 6 tools (`ci_list_projects`, `ci_project_briefing`, `ci_personal_context`, `ci_remember`, `ci_add_project_note`, `ci_report_outcome`) |
| mayank.py | 1,852 | The "field": ALTER state as searchable entities; `ask`, debate, hypothesis invalidation, retractions, watches, digest |
| handoff.py, voice.py | 72, 187 | One-time sign-in handoff to the dashboard; local TTS |
| horizon/ (13 files) | 4,968 | TUI and shared runtime (below) |
| phone/ (8 files) | 1,180 | Twilio + OpenAI Realtime gateway |
| dashboard/ | 17,372 lines incl. 2 binary blobs | Static HTML/JS particle UI at `/mayank` |

horizon: tui.py (1,705, `App`, `run`), runtime.py (647, `Runtime.ask/kernel_run/objective/run_objective/check`), nucleus.py (594, point-cloud state), blocks.py, bus.py (event log), session.py (turn reducer), verify.py, screen.py, braille.py, design.py, objective.py.
phone: server.py (webhooks), flow.py (TwiML), security.py (allowlist, PIN, signatures), realtime.py (control socket), tools.py (voice tool set), config.py (Keychain), cli.py.

### Kernel (`mayank do/think/...`)
core.py (agent contract, Store, Bus, scheduler `run_graph`), runtime.py (`Kernel.run`, 549), agents.py (20 agents, 1,519), decide.py (utility, Thompson, VOI math), solvers.py (local math solvers, 668), coding.py + confine.py (write, test, run code confined), writing.py, grounding.py (cite from files), queue.py (background runs), cli.py (kernel commands, 527), telemetry.py, timings.py. Measurement only: scenarios.py, bench.py, code_tasks.py, grounding_tasks.py, writing_tasks.py, mutation.py, cw.py, cw2.py.

### Policy, observatory, sovereignty, research
- policy/ (select, candidates, features, learned, prior used by engine; heuristic = baselines used only by observatory/g0).
- observatory/ (e1, e2, g0, sim, metrics): pre-registered experiment harnesses; reachable only from tests and scripts.
- sovereignty/ (audit, consent, content, credentials, crypto, egress, injection): the only path to a provider is `egress` (docstring egress.py:1).
- Research: papers.py (OpenAlex), pdftext.py, retractions.py (Crossref), invalidate.py, watch.py, vault.py (Obsidian), receipt.py.
- Release/evidence tooling: acceptance_v1.py, acceptance_http.py, pilot.py, pilot_sheet.py.

## 2. Import dependency graph

Command: `python /private/tmp/claude-501/omega/a01/graph.py` (cwd = checkout, `PYTHONPATH=src`). Output, abridged: `modules 142 edges 587 top-level edges 280`. Relative and absolute imports resolved; `from pcim import x` resolved to `pcim.x`. An edge is "top-level" if the import statement is directly in the module body (not inside a function, class or `if`/`try`, hence this is a lower bound on eager edges).

Fan-in (importers): types 43, pcim (package, mostly `__version__`) 27, workspace 22, adapters.base 20, governor 18, registry 18, engine 16, kernel (package) 15, goals 13, tasks 11, sovereignty.crypto 10.
Fan-out (imports): engine 37, alter 30, terminal 26, api 24, mayank 21, front 21, horizon.runtime 21, horizon.tui 21, goals 16, kernel.cli 16, kernel.bench 15.

Most central by in+out degree: engine (16 in, 37 out), types, alter, terminal, goals (13/16), mayank (7/21), front, workspace (22/4), api, horizon.runtime, governor (18/5). Hypothesis: `engine`, `workspace`, `governor`, `registry`, `goals` are the stability-critical nodes; a change there touches most of the system.

Cycles:
- Module-body imports only: no strongly connected component (acyclic).
- All imports: one SCC of 50 modules: agent, alter, api, backup, beliefs, challenge, cli, discover, engine, evaluation, exchange, front, goals, governor, horizon.{runtime,tui,verify}, identity_guard, intent_compiler, kernel.{agents,bench,cli,confine,core,grounding,queue,runtime,scenarios,telemetry}, mayank, orchestration, phone.{cli,flow,realtime,server,tools}, pilot, plan_exec, receipt, risk, router, run_service, sandbox, tasks, terminal, thirdeye, tools, twin, workspace. Plus the SCC routing <-> routing_learned.
- 2-cycles (16): alter-receipt, beliefs-goals, beliefs-mayank, engine-workspace, front-horizon.runtime, front-horizon.tui, front-phone.cli, goals-terminal, goals-thirdeye, goals-workspace, governor-risk, intent_compiler-router, kernel-kernel.runtime, kernel.core-kernel.runtime, routing-routing_learned, sandbox-tools.
- Layering violations worth naming: `horizon.runtime` imports `front.add_turn` (horizon/runtime.py:306) while `front` imports horizon; `goals` imports `terminal` and `plan_exec` (goals.py:429 only to call `px._model`, a private helper); `intent_compiler` imports `router`, which imports `intent_compiler`.

Reachability: every module except the following is statically reachable (including lazy imports) from at least one console entry point. Not reachable from any entry point: `_test_worker` (launched as a subprocess), `acceptance_http`, `acceptance_v1`, `kernel.cw`, `kernel.cw2`, `observatory.*`, `policy` (package), `policy.heuristic`, `sovereignty` (package). Each of these is exercised by tests or scripts (e.g. scripts/eval_cw2.py:35 imports cw2).

Modules never imported by any test (ast over tests/): `_test_worker`, `adapters.mock`, `observatory.g0`, `observatory.metrics`, `phone.realtime`, `policy`, `profile`, `sovereignty`, `sovereignty.consent`, `sovereignty.egress`, `textsafe`. Most of these (egress, consent, profile, mock) are exercised indirectly through the engine; `phone.realtime` (the live voice control socket) and `observatory.g0` have no direct test import (hypothesis: `phone.realtime` is untested end to end).

## 3. Main execution paths

### 3.1 `mayank` front door (front.py)
`main` (989) -> `_main` (1038). No args: `wants_tui()` -> `interactive()` -> `horizon.tui.run`, or `session()` (classic REPL), or piped stdin -> `cmd_request`. Subcommands dispatch by sets `FRONT`, `KERNEL`, `ALTER`, `CI`, `RESEARCH` (front.py:62-71): kernel commands -> `queue_cli` -> kernel/cli.py; alter commands -> `alter.main`; ci commands -> `terminal.main`; phone -> `phone.cli`; `cockpit` -> kernel `cmd_start` then `alter mayank`.
A quoted request: `cmd_request` (481) -> `request` (418) -> `route` (192): (1) `kernel.solvers.solve(text)` recognises a calculation -> kernel; (2) inside an authorised project -> goal; (3) `coding.wants_function` -> kernel; (4) otherwise ask. Routing is regex/solver based, no model. Then `kernel_request` (238), `goal_request` (370; `GoalStore`, foreground via `alter._run_foreground` or background process) or `ask_request` (320; `mayank.ask` -> `ci.ask_routed`). A typo'd word is never sent to a model (front.py:1121).

### 3.2 Horizon terminal (horizon/)
`tui.run` (1588) builds `App`, starts a worker thread that opens a `Runtime` (`open_runtime`) and a poller; raw-mode tty loop, `app.key`, event queue. A turn is `Runtime.ask` (runtime.py:123): intent event, `search` over the field (`mayank.search`), `ci.resolve_mode`, `ci.route`, `mayank.ask` (model call through egress), then `verify.split_claims` and `verify.match`; `Runtime.check` adds an optional second-model dispute pass. Kernel-routed requests use `Runtime.kernel_run` (226). Ambitions go through `objective` (334) -> `intent_compiler`, then `run_objective` (393) -> `plan_exec`. Events go on `horizon.bus` and are reduced by `session.Session`; the web page replays the same events (`mayank.events`).

### 3.3 Kernel (kernel/)
`Kernel.run` (runtime.py:410): perception agents (`PERCEPTION`) through `run_graph` (dependency graph, thread pool, critical-path priority); `coalition` chooses agents (decide.py); selected agents run; `_finish` (runtime.py:~470) sets a status from the verification outcome: verified, tested, checked, grounded, corroborated, disputed, "answered, unchecked", unverified, asked, declined, needs a model, failed, cancelled. Twenty agents in agents.py (Intent, Context, Prompt, Decomposition, Planning, Research, Mathematics, Simulation, Prediction, Critic, Routing, Coding, Tools, Automation, Recovery, Verification, Security, Memory, Learning, Optimization). Models only through `AlterModels` (runtime.py:46) which uses `registry` and ALTER's consent. Background runs: kernel/queue.py.

### 3.4 `ci` and `alter` CLIs
- `ci` (terminal.main, 1349): table of 25 commands; any other first word is a model question (`cmd_ask`).
- `alter` (alter.main, 2562): table of ~30 commands; bare words become a goal (in a project) or a question (alter.py:2606-2611); `CI_COMMANDS` (alter.py:103) delegates to `terminal.main`; `ci` is also an alias subcommand (alter.py:2583). No args in a tty: `repl()` (2200).
- `pcim` (cli.main): init, remember, ingest, consent, memory, ask, feedback, dna, metrics, export, serve.
`mayank`, `alter` and `ci` expose overlapping command names (weekly, status, doctor, models, twin, resume, plan, execute); `mayank` delegates rather than reimplements, but three help texts must be kept in sync.

### 3.5 Dashboard and API
`pcim serve` / `mayank start` run `api.create_app(ci, run_service=...)` (api.py:272) under uvicorn on 127.0.0.1. Route families (count of decorated routes): `/v1/mayank/*` 47, `/v1/projects/*` 34, memory 8, tasks 6, autonomy 6, consent 3, others. Auth: bearer token required except onboarding (api.py:277-278; test: tests/test_api.py asserts 401, 403 after first user). The dashboard is static files in `dashboard/` served by the API; `mayank cockpit` opens it with a one-time handoff code (handoff.py).

### 3.6 MCP (mcp_server.py)
`main` builds `build_server(ci, user_id, provider)` with 6 tools (above); scope and vendor checks via `Workspace.provider_vendors`; returned text is labelled data, not instructions (INSTRUCTIONS, mcp_server.py:30-35). Test: tests/test_mcp_and_slice_api.py (2 tests, `importorskip("mcp")`; mcp is installed here and they ran).

### 3.7 Phone
`mayank voice start` -> `phone.server.main` (uvicorn 127.0.0.1:8790): Twilio incoming -> allowlist + PIN -> SIP handoff -> OpenAI webhook -> `realtime` accepts, voice tools in `phone/tools.py` call `front.request`. Requires external accounts and a tunnel; not exercisable here.

## 4. Duplicated and overlapping logic: which copy is live

| Area | Finding |
|---|---|
| router.py / routing.py / routing_learned.py / execution_routing.py / registry.route / engine.py | Not copies; six different decisions share the word "route". (a) `front.route` (front.py:192): kernel/goal/ask. (b) `router.route` (router.py:154): direct/clarify/plan for a workspace request; live via intent_compiler and terminal. (c) `routing.plan` (routing.py:369) -> `engine.PersonalCI.route` (engine.py:530): which model for a request; live for `ci ask`, horizon, API. (d) `registry.route` (registry.py:166): role-based choice for verify/specialists; live via API `/projects/{pid}/route`, orchestration. (e) `execution_routing.select`: validation wrapper over registry; one caller (orchestration.py:9); effectively redundant. (f) `kernel.agents.Routing` + `kernel.runtime.AlterModels`: plan and model choice by Thompson sampling inside a kernel run. Real overlap: (c), (d), (f) each pick a model with different inputs and no shared policy. `routing_learned` is live (default estimator, routing.py:185 `estimator="learned"`, artifact in package-data, pyproject.toml:58); `engine.py` is the orchestrator, not a router. Dead: none; redundant: (e). |
| intent.py / intent_compiler.py / kernel Intent agent | Three intent mechanisms. `intent.classify_task` (live: engine, routing, kernel.decide): task-class probabilities plus VOI. `intent_compiler` (live: goals, terminal `ci plan`, horizon objectives, plan_exec): typed spec with gate. `kernel.agents.Intent` (agents.py:108): classifier inside kernel runs. No code sharing observed between them (hypothesis: the compiler's `requested_actions` and the kernel Security/Intent agents re-derive the same verbs; see section 5 row 1 for evidence quality). |
| horizon/ vs terminal.py | Not duplicates. terminal.py is the `ci` command line; horizon/ is the full-screen UI. The real duplicate is the interactive surface: `front.session` (classic REPL), `alter.repl` (alter.py:2200) and `horizon.tui`, plus the dashboard, all can take a request. Turn history lives in kernel.db `turns` (front), `horizon.bus` (events) and `engine` interactions. |
| thirdeye.py / horizon/verify.py / kernel Verification / goals.verify_tasks / exchange.ClaimLedger | Different mechanisms behind one idea: `thirdeye` gathers evidence before a goal (live, goals.py:437,518,530); `horizon.verify` matches answer claims to records (live, horizon/runtime.py:168-178; also `discover.py`); `kernel.agents.Verification` (agents.py:1066) checks computed, coded, cited or corroborated results (live via kernel); `goals.verify_tasks` (goals.py:371) says "verified" only if a passing test run started after the last write finished; `exchange.ClaimLedger` is the cross-model claim ledger behind API routes. All live; none dead. Naming collision with "Third Eye" is the defect. |
| planner.py / plan_exec.py / goals.py | planner.py: retrieval queries only (engine.py:377), live. plan_exec: executes compiled plans (`ci execute`, horizon). goals: durable goals (`mayank`/`alter`). plan_exec and goals both drive `agent.py` through the governor with their own approval/resume state machines (plan records vs goal records). Overlap is real; both live. `goals.start` imports `plan_exec._model` (goals.py:429-433), a private helper, showing the shared piece is missing. |
| kernel/cw.py vs cw2.py | cw2 supersedes cw (its docstring: v1 had too few model errors to measure). Both only reached from tests and scripts. cw is the stale copy. |
| policy/heuristic.py | Baselines used only by observatory/g0 and tests; not in any product path. Research code. |

## 5. Capability classification

Tests run for this document (all with `PCIM_EMBEDDER=hashing-512`, offline):

| Group | Files | Result |
|---|---|---|
| intent | test_intent_compiler, test_intent_preservation, test_router | 134 passed |
| planning | test_plan_exec, test_alter_goals, test_goal_honest_done | 52 passed |
| memory and twin | test_memory_and_sovereignty, test_terminal_twin_audit, test_twin_do, test_spacing | 42 passed |
| verification | test_horizon, test_do_verification, test_kernel | 108 passed |
| routing | test_routing_learned, test_exchange_and_providers, test_specialist_gate_order | 30 passed |
| security | test_safety_audit, test_hardening, test_isolation, test_execution_boundaries_v1, test_withheld_credentials, test_risk_autonomy | 130 passed, 1 skipped |
| front and phone | test_mayank_front, test_phone | 76 passed |
| API, MCP | test_api, test_mcp_and_slice_api, test_run_interfaces | 20 passed |
| research | test_research_sources/scan/pdf, test_retractions, test_watch, test_invalidate | 27 passed, 3 skipped |
| eval | test_eval_v6, test_e1_harness, test_policy_and_sim, test_kernel_cw2, test_acceptance_v1 | 162 passed |
| mesh, voice, discover, beliefs | test_mesh, test_voice, test_discover, test_beliefs | 50 passed, 1 skipped |
| dashboard JS | `node tests/test_run_dashboard.cjs` | FAILS to start: `Cannot find module '../.dev/node_modules/jsdom'` (environment, not a code verdict) |

No test failed. These are passing tests, not proof of quality: "verified" below means a test exercises the behavior and passes, not that the behavior is correct for real users or real models. No live model calls were made, so everything that depends on model output is verified only against deterministic doubles.

| Capability | Class | Evidence |
|---|---|---|
| Intent compilation | Implemented and verified (against doubles) | tests/test_intent_compiler.py, test_intent_preservation.py (134 passed). Parse/validate/gate are code; the model's JSON is accepted only after `validate` (intent_compiler.py:413). Quality with a real model: experiments/eval_v5..v8 exist; not re-run here. |
| Planning (compiled plans, execution) | Implemented and verified (step state machine); Partially implemented for recovery | tests/test_plan_exec.py (in the 52 passed): states, interrupted-not-rerun, `--retry`. Two executors (goals, plan_exec) overlap (section 4). |
| Short-term conversation memory | Partially implemented | Works in classic session (front.py:326-328, last 3 turns; tests/test_mayank_front.py). Absent in horizon `Runtime.ask` (runtime.py:123-160 passes no history). In flux: coordinator branch. |
| Long-term memory | Implemented and verified | memory.py bitemporal supersession, correction, crypto-shred delete; tests/test_memory_and_sovereignty.py, test_erase_everything.py, test_export_everything.py. Retrieval quality uses `hashing-512` lexical embedder in tests; semantic embedder not exercised here. |
| Cognitive twin and personalisation | Partially implemented | twin.py `review` is deterministic counts from records, no inference beyond them (twin.py:1-19); tests/test_terminal_twin_audit.py, test_twin_do.py pass. The "person model" that adapts answers is the learned context policy (policy/learned.py, a Bayesian linear value model) tested in tests/test_policy_and_sim.py on a synthetic world (observatory/sim.py); no evidence in this run of benefit on a real person. Classification reflects that the twin is a weekly report plus a policy, not a model of the person. |
| Third Eye verification | Implemented and verified for what it claims, but narrower than the name | `horizon.verify.match` is proximity to records (tests/test_horizon.py). `computed` state is independent (kernel). `thirdeye.py` is evidence gathering (tests/test_alter_goals.py, test_alter_review.py). No test or code measures precision or recall of "sourced" vs actual truth (agent 13 owns that). |
| Model routing | Implemented and verified (rules); Partially implemented (policy unification) | tests/test_routing_learned.py, test_exchange_and_providers.py, test_specialist_gate_order.py (30 passed). Three model selectors with separate logic (section 4). |
| Evaluation harnesses | Implemented and verified (harness mechanics) | tests/test_eval_v6.py, test_e1_harness.py, test_kernel_cw2.py, test_acceptance_v1.py (162 passed); tests/test_docs_cite_real_evidence.py and test_ci_benchmarks_match_records.py guard doc numbers. Live results not re-run (no paid calls). |
| Security boundaries | Implemented and verified (software boundary) | governor + egress + consent + injection + credential tripwire; tests (130 passed, 1 skipped). Sandbox is bubblewrap on Linux only (sandbox.py:1); on macOS confinement relies on other modes (tests/test_test_confinement_modes.py, not run here). Agent 16 audits; this row is test-based only. |
| Deployment configuration | Partially implemented | Local-first only: install.sh, pyproject extras, requirements-lock.txt, six GitHub workflows (tests, codeql, supply-chain, release, merge-check, commit-identity). No Dockerfile, no hosted deployment config, API binds 127.0.0.1 (cli.py serve default). Stale `neural` extra (pyproject.toml:32). |
| Terminal | Implemented and verified (logic); rendering partly unverified | horizon logic: tests/test_horizon.py (108 incl. verify batch); front: tests/test_mayank_front.py. Real-pty behavior is agent 19's scope; not run here. Classic session also works. |
| Dashboard | Implemented but unverified (JS) | Served by API; Python-side tests check headers and static content (tests/test_mayank_site.py, 18 tests). The jsdom test could not run in this checkout. 9,000+ lines of JS with no passing JS test observed. |
| Phone | Implemented and verified (gateway logic); Implemented but unverified (live call) | Signature/PIN/allowlist/idempotency in tests/test_phone.py (76 passed with front). `phone/realtime.py` has no test import; Twilio/OpenAI paths need external accounts. Marked unpushed by owner (project memory note). |
| Research and papers | Implemented and verified (against recorded or mocked HTTP) | tests/test_research_*.py, test_retractions.py, test_watch.py (27 passed, 3 skipped). OpenAlex/Crossref behavior is network-dependent; not exercised live. |
| Investment research | Proposed (docs only) | No module. Only matches: finance keywords and a compound-interest solver (kernel/solvers.py:217, kernel/agents.py:34). Design is in docs/omega/25_investment.md (agent 25). |
| Redundant | Redundant | `execution_routing.py`; `kernel/cw.py` (superseded by cw2); `policy.heuristic` in product terms (baselines only); duplicate REPL surface (front.session vs alter.repl) |
| Broken | None found by tests run | One environmental failure (jsdom missing). The `neural` extra points at a missing file (packaging claim, not runtime). |

## 6. Technical debt, ranked by risk

1. Lazy-import SCC (50 modules). Risk: refactors fail only at runtime in rarely executed branches; import errors surface late. Fix direction (proposal): move shared helpers (`plan_exec._model`, `front.add_turn`, `receipt`) into leaf modules; add an import-lint test that fails on new body-level cycles and on `from . import X` of private names.
2. Verification vocabulary. "Third Eye", "verified", "sourced", "corroborated", "checked", "grounded" mean different evidence strengths across four mechanisms; user-facing claims can outrun the mechanism (finding 3). Fix direction: one evidence-strength enum used by all four, plus a measured precision/recall for `sourced`.
3. Two executors (goals vs plan_exec) with separate approval and resume state. Risk: divergent safety behavior between `mayank execute` and the TUI objective flow. Both pass through `governor`, which limits the damage, but approval UX and recovery differ.
4. Model selection in three places (routing.plan, registry.route, kernel AlterModels/Routing). Risk: consent or cost rule updated in one and not the others. The egress guard is the single enforcement point (sovereignty/egress.py), which bounds data risk but not cost or capability drift.
5. Short-term memory missing on the main UI path (horizon). Follow-up questions are treated as independent. In progress elsewhere.
6. God modules: alter.py 2,615, mayank.py 1,852, horizon/tui.py 1,705, terminal.py 1,376, front.py 1,127, goals.py 1,119, beliefs.py 1,124. High merge-conflict risk for parallel work (section 7).
7. API surface 123 routes with one file-level test; dashboard JS test not runnable in a clean checkout (`.dev/node_modules` untracked). Risk: regressions in UI contract with API go unseen.
8. Evaluation code in the shipped package (kernel/cw*.py, kernel/bench.py, scenarios, observatory/) inflates the installed surface and the import graph. Low runtime risk.
9. Stale references: `neural` extra; `execution_routing`; docs that describe "Third Eye" as spatial (PROJECT_CONTEXT.md:59-65, recorded in docs/TRACEABILITY.md).
10. Platform asymmetry: bubblewrap sandbox is Linux only (sandbox.py:1); macOS runs rely on other confinement modes; CI runs on ubuntu-latest (tests.yml), so macOS-specific paths are not covered by CI (hypothesis from the workflow `runs-on`).

## 7. Proposed file-ownership groups for Wave 2

Edit-disjoint groups; cross-group changes go through the owner or a small interface file.

| Group | Files owned |
|---|---|
| A. Intent and planning | intent_compiler.py, router.py, intent.py, plan_exec.py, planner.py, kernel/agents.py (Intent, Planning only; coordinate) |
| B. Goals and execution | goals.py, agent.py, tasks.py, tools.py, governor.py, risk.py, orchestration.py, run_service.py, run_state.py, work_contracts.py, sandbox.py |
| C. Memory and twin | memory.py, store.py, embed.py, profile.py, twin.py, twin_do.py, growth.py, spacing.py, learning.py, policy/*, assist.py, modes.py |
| D. Routing | registry.py, routing.py, routing_learned.py, execution_routing.py, mesh.py, adapters/* |
| E. Verification | horizon/verify.py, thirdeye.py, exchange.py, kernel/{agents.py Verification, grounding.py, coding.py, confine.py, solvers.py} |
| F. Terminal and front | front.py, horizon/{tui,runtime,session,bus,blocks,nucleus,screen,braille,design,objective}.py, terminal.py, discover.py |
| G. alter CLI and research | alter.py, cli.py, mayank.py, papers.py, pdftext.py, retractions.py, invalidate.py, watch.py, vault.py, receipt.py, beliefs.py, challenge.py |
| H. Servers and UI | api.py, mcp_server.py, handoff.py, dashboard/*, phone/*, voice.py |
| I. Evaluation and release | observatory/*, kernel/{cw,cw2,bench,scenarios,*_tasks,mutation}.py, evaluation.py, pilot*.py, acceptance_*.py, scripts/, experiments/, tests for these |

Collision hot spots: `kernel/agents.py` (A and E), `mayank.py` (field + research + ask; G owns, F and H call it), `engine.py` (shared by C and D; treat as frozen or single-owner: C). `types.py`, `workspace.py` and `sovereignty/*` are shared leaves: change only additively.
