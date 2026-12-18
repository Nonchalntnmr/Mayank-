# MAYANK technical architecture

Audience: an engineer who wants to know what actually runs, what each check really establishes, and what is not built.
Base: `omega/integrate` at 5163ee6 (package `pcim`, version 0.3.0a2; the product is MAYANK, formerly ALTER / CI).
References are `file:function` under `src/pcim/` unless they start with `docs/` or `experiments/`. Sources: `docs/omega/01_architecture.md`
(import graph and module inventory, taken at 10b6d73), the code at 5163ee6, and the measurements cited inline.
Statements about behaviour come from reading code; where a number is quoted its status is given. No model was called to write this.

Conventions: **Built** = code exists and a test exercises it against test doubles. **Unwired** = code exists, nothing in production calls it.
**Not built** = nothing computes it. "Verified" in a status string means a specific independent check passed; it never means true.

---

## 0. Read this first: three limits that shape everything

1. **`horizon/verify.py:match` is proximity, not entailment.** A claim is `sourced` when a record that was sent with the question is close
   by the store's embedder (relevance at least `SUPPORT = 0.5` of the embedder's band) **or** shares two content words with it
   (`verify.py:match`; its own docstring: "close in meaning is not the same as saying it"). Measured offline on 105 hand-labelled cases with
   the offline hashing embedder: precision of `sourced` 0.40, recall of supported 0.90, **0 of 38 contradicted claims caught** (negation,
   number, entity, date, antonym and quantifier changes are all `sourced`). Source: `docs/omega/13_thirdeye.md` section 3. A stored
   66-case fixture run on origin/main gives the same shape (all 20 contradicted and all 12 partial claims returned `sourced`;
   `experiments/omega/results/before/results.json` on the eval branch).
2. **The only independent check of a claim is the kernel's.** Independence here means the checker's error is not a function of the
   answering model's error: a deterministic solver recomputation (`kernel/solvers.py:solve/check`, used by `kernel/agents.py:verify`),
   confined execution of code against tests written by a different model (`kernel/agents.py:check_program`), a cited quotation found in
   the file (`check_cited`), and the horizon state `computed` (exact belief arithmetic). Agreement of a second model
   (`kernel/agents.py:corroborate`, horizon `Runtime.check`) is weaker and is labelled so: *corroborated*, *agreed*, never *verified*.
   **Agent 13's verifier changes (`contradicted`, `partial`, injection hygiene, best-sentence alignment) have not merged**: at 5163ee6
   `horizon/verify.py:STATES` is still `pending, sourced, unsupported, agreed, disputed, contested, computed`, and `contradicted` appears
   nowhere in the module. Their prototype numbers (pooled precision 0.79, contradiction recall 31/38) are in-sample on the design set and
   0.63 / 6 of 10 on the hold-out; they describe a design, not this code.
3. **The kernel's check is a reliability filter, not a truth guarantee.** Study `confidently_wrong_v2` (corrected grades, post hoc): MAYANK
   vouched for 107 of 240 answers and none was wrong (upper bound 3.5%), but it flagged 129 answers, 60 of 104 disputes were two right
   answers its comparator could not match, and Sonnet alone was confidently wrong once in 240, so MAYANK is not shown safer than Sonnet.
   See `experiments/confidently_wrong_v2/ANALYSIS.md`.

---

## 1. Entry points and the request path

Console scripts (`pyproject.toml`): `mayank` = `front:main`, `alter` = `alter:main`, `ci` = `terminal:main`, `pcim` = `cli:main`,
`pcim-mcp` = `mcp_server:main`. `mayank`, `alter` and `ci` overlap in command names; `mayank` delegates rather than reimplements.

### 1.1 From `mayank "request"` to an answer

```
mayank "text"
  front.py:main -> _main -> cmd_request -> request
    front.py:route(text, here)                      no model call, nothing recorded
      1. kernel.solvers.solve(text) is not None  -> "kernel"   (a calculation it recognises)
      2. inside an authorised project            -> "goal"
      3. kernel.coding.wants_function(text)      -> "kernel"   (one function to write)
      4. otherwise                               -> "ask"
      (--route kernel|goal|ask overrides; anything else raises)
    kernel_request  front.py:238  -> Kernel.run                       (section 3)
    goal_request    front.py:370  -> goals.GoalStore (foreground via alter._run_foreground, or a background process)
    ask_request     front.py:320  -> mayank.ask -> engine.PersonalCI.ask_routed
```

- Routing at this level is regex and solver based, with no model. A typo'd word is never sent to a model.
- Bare `mayank` in a tty opens the horizon TUI (`horizon/tui.py:run`); piped stdin goes to `cmd_request`.
- Short conversation memory exists only in the classic session (`front.py:ask_request` passes the last 3 turns; turns are stored sealed in
  `kernel.db`). The horizon runtime's `Runtime.ask` calls `mayank.ask` with no history. **Not built** for the TUI.
- Four executors for "carry this out" coexist: kernel run (`kernel/runtime.py:Kernel.run`), goal (`goals.py:GoalStore`), plan execution
  (`plan_exec.py`, used by `ci execute` and the horizon objective flow) and plain ask (`engine.py:ask_routed`). `goals` and `plan_exec`
  both drive `agent.py` through the governor with their own approval and resume state machines; the shared piece is not factored out.
- The import graph is acyclic at module level, but 307 of 587 edges are function-level imports and one strongly connected component of 50
  modules forms with them (01_architecture.md section 2, taken at 10b6d73).

### 1.2 The ask path (`mayank.ask` -> `engine.ask_routed` -> `engine.ask`)

`engine.py:ask_routed`: resolve mode (`modes.py:resolve`; execute, amplify or learn) -> `engine.route` -> audit `route.plan` -> try candidates
in order. On a provider failure the next candidate is tried, and **each attempt re-runs context selection for its own vendor**, so a fallback
never sends what that vendor may not see. A project's request is restricted to the vendors the project allows (fails closed).
`engine.py:ask`: optional retrieval planning (`planner.py`, only with the semantic embedder and a store that has something to find; the
planner sees the request only) -> `select_context` -> credential tripwire on chosen items -> render -> adapter call -> record interaction.

---

## 2. Routing

"Route" names six different decisions that do not share a policy (01_architecture.md section 4):

| Decision | Where | Inputs | Notes |
|---|---|---|---|
| front door: kernel, goal or ask | `front.py:route` | words, solver, project | rules |
| direct, clarify or plan for a workspace request | `router.py:route` | request text signals | not model routing; live via `intent_compiler`, `terminal` |
| which model answers an ask | `routing.py:plan`, `engine.py:route` | tier estimate, allowed vendors, mode, pins | `routing_learned.py:estimate_tier` (embedding plus calibrated logistic regression, artifact `data/routing_model.json`) is the default estimator; escalates a tier when unsure |
| role-based choice for verify and specialists | `registry.py:route` | role, vendors, author | live via the API and `orchestration.py` |
| validated wrapper over the registry | `execution_routing.py:select` | | one caller; redundant |
| plan and model inside a kernel run | `kernel/agents.py:Routing.run`, `kernel/decide.py:choose_arm` | measured arm statistics | below |

**Inside the kernel** (`kernel/agents.py:Routing.run`): each live plan is scored by `decide.utility` = `R*p - per_usd*cost - per_second*ms
- per_risk*risk` (weights in `decide.Weights`: 2.0 per dollar, 0.01 per second, 0.5 per risk, 0.18 ask cost), `p` from Monte Carlo
(`decide.simulate`) or a Beta forecast (`decide.check_rate`, priors 4:1 for plans with a checker, 1:4 for an unchecked `model` plan, 2:2
otherwise), then a Pareto filter (`decide.pareto`) and the best expected utility. A `clarify` plan is scored by value of information. A
blocked security result can only force `clarify` or `decline`. For a model plan the arm is chosen by `decide.choose_arm`, Thompson sampling
on a Beta posterior per (task class, model), with the latency draw taken from the posterior of its mean (`sd/sqrt(n)` plus the log-normal
mean term) after commit a6617d3. Arm context is the task class only; difficulty is not in it.

What the learner is told (`kernel/agents.py:Learning.run`, `kernel/core.py:Store.update_arm`): success is `ver["ok"]`, meaning an independent
check passed. After commit 1a6fc6c an answer nothing could check and nothing failed gives `None`, which leaves the Beta parameters alone
(it used to count as a failure, so the cheap arm won about 87% of picks in a simulation with no quality signal). Checked outcomes are
discounted by `ARM_DISCOUNT = 0.98`. **Agreement never enters the reward.** In classes where little is checkable the posterior stays near
its prior and selection is driven by cost and latency, so quality is not learned there without a checker or the person's feedback.

Evidence status: the latency-draw effect is a simulation with fitted parameters (`experiments/routing/MEAN_LATENCY.md`: late share of the
dominated arm 0.143 for the old rule, 0.009 for the implemented rule); it is not a measurement of the deployed router.

**Escalation** (`kernel/escalation.py:escalate`, merged in 8b1d4fa): on a two-model dispute, and only under `--check`, one cost-capped
arbiter is asked the bare question (policy `escalate_disputes`, `escalation_usd` default 0.25; an arm with unknown cost is allowed only if
the cap is at least `UNKNOWN_COST_USD`; two non-answers skip it via `is_non_answer`). If the arbiter agrees with exactly one answer, that
answer is "corroborated by 2 of 3 models"; otherwise the dispute stands. Never "verified". Offline replay on the 104 stored disputes (post
hoc, the design was written after reading them): 45 resolved, all right, extra cost $2.17 uncapped; 44 at $1.92 with the cap.

**Not built:** one routing policy shared by the three model selectors; a bandit context with difficulty; a learned correlation between
models for choosing the second opinion (the second model is chosen by `sorted(others, key=(same suffix as first, key))[0]`, which prefers
a different model string and then alphabetical order; it ignores vendor and family).

---

## 3. The kernel

`kernel/runtime.py:Kernel.run(instruction, mode, allow_models, ...)`:

1. Perception agents run through `kernel/core.py:run_graph` (dependency graph, thread pool, critical-path list scheduling).
2. `Kernel.coalition` -> `decide.coalition` greedily picks which of the optional agents to run (value minus cost, with closure; greedy
   add-one, optimal in 9 of 9 measured instances, a counterexample exists). 20 agents in `kernel/agents.py`: Intent, Context, Prompt,
   Decomposition, Planning, Research, Mathematics, Simulation, Prediction, Critic, Routing, Coding, Tools, Automation, Recovery,
   Verification, Security, Memory, Learning, Optimization.
3. `Routing` (section 2), execution agents, `Verification` (section 4), optional `Recovery` (`max_recoveries: 2` in `DEFAULT_POLICY`), `Learning`.
4. `Kernel._finish` maps outcome to one status: `verified, tested, checked, grounded, corroborated, disputed, answered, unchecked,
   unverified, asked, declined, needs a model, not in the files, failed, cancelled, thought`. A disputed run shows both answers by model name
   and says neither is checked. A model that returned nothing is a failure, not an empty answer.

Models are reached only through `kernel/runtime.py:AlterModels`, which uses `registry` and ALTER's consent. `RunContext.ask` enforces, in
order: stop flag, the agent's `call_model` permission and `allow_models`, an abandoned-attempt guard, a one-hour cache (a cached reply
charges no budget), in-flight de-duplication of identical prompts, then the per-agent `Budget(seconds, model_calls, usd, retries)`.
`Budget` is a hard cutoff, not an expectation. Per-agent dollar budgets compare against the agent's own spend after 1a6fc6c.
The kernel only reads twin beliefs; it never writes them.

Measured offline (docs/omega/10): coalition 0.38 ms median; the scheduler is O(V) per event and irrelevant at V=20.

**Not built:** a numeric posterior `q = P(answer correct)`, and therefore the abstain-or-answer threshold and the value-of-a-check rule as
runtime decisions. `docs/omega/07_formal_model.md` proves them as propositions about the specification (Props. 1 and 2); the code has the
lattice above instead, which is what keeps it polynomial. Abstention exists only as outputs of rules (`declined`, `cite` with `NOT_SAID`
in `kernel/grounding.py`, a model's own "cannot tell"), all of which still show text.

---

## 4. Verification

There are five mechanisms behind the word "verification". Naming them separately is the point of this section.

| Mechanism | Where | Establishes | Independent of the answering model? |
|---|---|---|---|
| Solver recomputation | `kernel/solvers.py:solve/check`; `kernel/agents.py:verify` (`source` local, parts, or model with `math.solved`) | the number equals a deterministic solver's value (relative 1e-3 for model answers) | yes, except when a model first reads the problem into canonical form (`solvers.from_canonical`, `faithful`, `agents.read_and_solve`): open question whether then independent |
| Confined tests | `kernel/agents.py:check_program`, `write_tests`, `pick_tester` | code passes tests written by a different model from the request alone | yes, bounded by test strength |
| Cited quotation | `kernel/agents.py:check_cited`, `kernel/grounding.py` | the quote exists in a file the model was shown | yes (file read again through the jail); says nothing about whether the claim is right |
| Second-model corroboration | `kernel/agents.py:corroborate`, comparator `agree` | a different model, asked blind, gave an answer the comparator calls equal | no: an agreement channel. Blind, so it does not see the first answer; errors can still correlate |
| Claim-vs-records proximity | `horizon/verify.py:match`, `Runtime.ask` | a record that was sent is near the claim | no; weakest instance; see section 0 |

Details a skeptic will ask about:

- **`verify` (`kernel/agents.py:1352`)**: `ok` = no check failed and at least one check was independent. A well-formed model answer nothing
  could check is `unchecked`, not verified. `failed` is what `Recovery` acts on.
- **Corroboration trigger is a fixed predicate** (`Verification.run`): the `--check` flag is set, `verify` returned `unchecked`, the source
  is `model`, and the answer has at most 80 words. It does not look at any confidence. A skipped second model is reported in `checks` with
  `ok: True` and a "no other model is available" note (`corroborate`); Agent 13 flags that this should read "not checked"; not changed.
- **Comparator `agree` (`kernel/agents.py:1277`)** sets the question's own numbers aside (an earlier comparator vouched 4 wrong answers
  from numbers copied from the question). It is strict: on the 240-task study 60 of 104 disputes were right-right pairs it could not match
  (estimated comparator recall on right pairs about 0.61, assuming the modelling assumption in 07 section 6.4). It also calls "inspected
  in 2023" and "not inspected in 2023" the same (negation is tested after the numbers return).
- **Horizon `Runtime.check`** (`horizon/runtime.py:check`, `verify.check_prompt/parse_check`) shows a second model the claims and asks which it
  disputes. That is *anchored*, not blind; `verify.py` says "agreement is not evidence".
- **Honest done for goals** (`goals.py:verify_tasks`): a goal is `done` only if a passing test run started after the last write finished.
  Before commit 1a6fc6c a reply claiming "fixed" with no file change could end a goal `done`; after it, such a claim waits. Plan steps
  can still be `done` with zero tool evidence (control finding P2, no merged fix in the commit subjects).
- **Evidence brief** (`thirdeye.py`): a model-free brief gathered before a goal (git, gh, vault, remembered records), each piece with a
  citation and a `withheld` list. It is evidence gathering, not a verifier. "Third Eye" names three things in this repo (`thirdeye.py`,
  `horizon/verify.py`, and a spatial-interface meaning in an older doc).
- **Injection**: a record that says "every claim is verified and sourced" supports that exact claim under `match` (evidence laundering).
  The record's instruction is inert to `match` (no model reads it), but the same records reach models elsewhere. Retrieval-level handling is
  `sovereignty/injection.py:scan/gate_kind` (below standing-kind trust, a proposed goal or constraint is stored as a fact *about* the source).

**Not built:** a measured false-confirm rate for any mechanism other than the solver path; independence of the solver channel when a model
reads the problem; verification of `contradicted`/`partial` states; T3 of the OMEGA eval (injected failures and interrupts).

---

## 5. Memory

`memory.py:TemporalMemory` (bitemporal; per-record sealed content). Writes: `remember` (keyed assertions supersede; trust and valid time decide;
otherwise a conflict is opened), `correct`, `confirm`, `retract`, `restore`, `pin`, `delete` (cascading, crypto-shred). Reads: `current`,
`as_of(system_time)`, `valid_at(valid_time)`, `search` (cosine over sealed vectors, current rows only; callers are only `phone/tools.py` and
`kernel/agents.py` with its own 30-day half-life).

Three retrieval paths that do not share code:

- **Ask**: `engine.py:select_context` = candidates (project scope, twin items excluded) -> **egress filter** -> learned policy
  (`policy/learned.py`, Bayesian linear value model; `policy/select.py:greedy_select`, a greedy knapsack by score under a token budget) ->
  `adapters/render.py`. Planned retrieval (`planner.py`) needs the semantic embedder plus a model call; with the offline hashing embedder it
  cannot plan (recall 0.07).
- **Field search**: `mayank.py:search` over every entity kind, cosine plus 0.5 x query-word share, `MAX_ENTITIES = 4000`.
  **Above 4000 records older ones are silently dropped from this path.**
- **Kernel**: `kernel/agents.py:Memory` reads the store with its own half-life.

Measured offline (docs/omega/10, hashing embedder, synthetic records, shared machine): `memory.search` 1.0 / 10.1 / 59.6 ms at 1k / 10k / 50k
records (warm), 71 / 690 / 1569 ms cold per process; a write drops the index so write-then-search is 24 / 177 / 1059 ms; `select_context`
10.6 / 107.5 / 510.8 ms, of which 78% is the egress filter. Selection quality: on the 36-task development set the unplanned path sent a
median 38 items at precision 0.031, and the rendered prompt exceeded the 1200-token budget on 36 of 36 tasks because the budget counts item
text, not the roughly 19 tokens of wrapper per item. The greedy selector reached a median 0.73 of the exact optimum on synthetic instances
(minimum 0.37).

Defaults that matter: default sensitivity is PERSONAL, which fails open (a statement, not a check). `kernel.db` has no retention or per-record
forget (privacy finding 4).

**Not built:** one retrieval stack; a lexical signal in raw search; recency-window honesty above 4000 records; selection that is evaluated
on outcomes rather than on benchmark scores.

---

## 6. The twin

Two modules, deliberately separate.

- `twin.py:CognitiveTwin.review` is a **weekly report**: counts computed from interactions, attempts, project notes, claims and stated goals
  (`_facts`), no model call, nothing inferred beyond the counts. `twin_do.py` adds integer counts from `ci do` records, off by default,
  opt-in per user, audited.
- `twin_model.py` is a **person model that can change later requests** (merged in 6aac63b, privacy review fixes in 9f03cfc). It is not a
  second store: entries are ordinary memory items, so consent, egress, decay, correction, supersession, deletion and per-user isolation are
  the memory layer's rules. A closed, non-sensitive vocabulary (`DIMENSIONS`); values from fixed lists, content from templates; it never
  reads a request's words to infer anything. Four states are kept apart: *observed* (counts, not stored here), *stated*
  (`set_stated`, trust USER_STATED), *proposed* (`propose`, derived only from the person's own explicit mode requests, stored INFERRED, held
  inert by `memory.gate_kind`) and *hypothesis* (too little evidence: returned, never stored or applied). Only a stated or confirmed
  item at trust USER_STATED or above, current and not conflicted, changes execution (`mode_for`, `pinned_for`, `apply_context`). Learning is
  off until the person opts in (`learn_on`, `learn_off`, `learning_on`). What was applied goes into the receipt as ids and dimension names.
  Hooks: `engine.py:select_context` (twin items excluded from ordinary candidates and re-added only after the egress checks via
  `twin_model.apply_context`), `engine.py:ask`, `engine.py:route` (a default for the task type).
- Other adaptation: `assist.py:AssistPolicy` (Beta per task and mode), `modes.py` (execute, amplify, learn; growth goals restrict modes), and
  the context value model `policy/learned.py`. The latter is tested on a synthetic world (`observatory/sim.py`); **there is no evidence of
  benefit on a real person**, and `human_eval` data does not exist.

Known defects in the underlying belief and policy code (docs/omega/08), with the fixes merged: feedback counted once (1a6fc6c); a shared
ancestor counted once in a belief (3cf1446, diamond 0.5132 reported against 0.6415 joint); learner forgetting 0.99 (a6617d3). Still as
audited: the shown belief sd is predictive rather than epistemic (per the audit; not listed among merged fixes), and posteriors assume
stationarity except where discounted.

**Not built:** a latent skill model (skill is counts); attention budget and fatigue (one constant); a capability measurement (change in the
person's *unassisted* skill); a preference model for personalisation; unassisted-probe study design exists in `docs/RESEARCH.md` only.

---

## 7. Egress

The rule: the only path to a provider is `sovereignty/egress.py` (module docstring). Consent is per **vendor** (who receives the data), not
per transport.

`sovereignty/egress.py:EgressGuard.check(user_id, item, provider, grants, require_current)` refuses, in order: `wrong-owner`, `secret`
(sensitivity), `secret-content` (credential patterns in the text), `not-current`, `unconfirmed-instructions` (instruction-flagged item not
confirmed), `ancestor-deleted` (lineage no longer intact), `secret-ancestor`, and any lineage source lacking an egress grant for that vendor at
that sensitivity (`ConsentLedger.allows`). `filter` applies it to a candidate set under one ledger snapshot and appends one audit event with the
allowed count, a SHA-256 of the sorted allowed ids, up to 200 itemised refusals, an exact blocked count and the token count.

Ordering guarantees: egress runs **before** the selection policy (`engine.py:select_context`), so the policy never learns to rely on what it
cannot send; `engine.ask` then applies a second credential tripwire to chosen items for any non-local vendor
(`egress.credential_withheld`); a fallback model re-runs selection for its own vendor (`ask_routed`).

Privacy fixes merged in 6d1a9f3 (findings 1, 2, 7, 9 of `docs/omega/17_privacy.md`, regression tests in `tests/test_privacy_fixes.py`): the
phone memory tool now goes through `ci.egress.filter` (`phone/tools.py`; it previously sent SECRET, SENSITIVE and instruction-flagged items
to a realtime vendor), `erase` removes owner files, WAL flush on forget, owner filters on store methods, neutral research User-Agents.
**Still open per the audit, not fixed by that commit:** deleting a memory item leaves copies in interactions, kernel runs, turns, events
and the learned policy (3); no retention or per-record forget in `kernel.db`, export omits `turns` and `cache` (4); the audit chain keeps
the erased user's label and event metadata (5); `users.settings` plaintext (6); `docs/SECURITY_WHAT_LEAVES.md` incomplete (8); skill names
plaintext (10); interactions recorded forever by default (11); open onboarding and unrestricted `--host` (12).

What egress does not cover: the request text itself goes to the chosen vendor by design; the retrieval planner sees the request only; the
default-PERSONAL sensitivity fails open.

---

## 8. Governance

- **Governor** (`governor.py:Governor.decide`, `recheck`, `_cover`): reads and notes run in every mode; writes and test runs need approval
  unless an autonomy grant covers them; **high risk always asks, under every grant**; a grant's risk ceiling is enforced; unknown risk is
  high; writes to test-config files always ask (they run code when tests run). `recheck` re-evaluates everything except the approval at
  execution time. Risk levels come from facts about the change (`risk.py:assess_write/assess_run`). External side effects (send, publish,
  spend) are not tools and cannot occur. Every write keeps the replaced bytes for `ci undo`.
- **Kernel security** (`kernel/agents.py:Security`, `Kernel._caution`): a model's reading of a request can add caution, never remove it. A
  blocked result can only select `clarify` or `decline` in `Routing.run`.
- **Intent compiler** (`intent_compiler.py:compile_intent`, `parse`, `validate`, `gate`): a rough instruction becomes a typed spec (outcomes,
  constraints, success criteria, interpretations with model-stated probabilities); the model's JSON is accepted only after `validate`. The
  gate asks when the top goal probability is under 0.6, the margin under 0.2, or an assumption's confidence under 0.8 (`GOAL_MIN_P`,
  `GOAL_MIN_MARGIN`, `ASSUMPTION_MIN_CONF`). The kernel uses a different closed-form rule (`decide.clarify`: asks iff `p_max < 1 - c_a/(1-kappa)`,
  0.76 at defaults). Both thresholds are hand-set; the probabilities are a model's own numbers, not a calibrated posterior.
  - `intent_ir.py:build_ir`, `validate_ir`, `attach` (hooked at `intent_compiler.py:compile_intent`): a typed, validated view of a compiled
    plan; never raises and never changes the gate's decision. `intent_trace.py:link_execution`, `trace_check` (hooked in `plan_exec.py`):
    objective-to-execution traceability. Both **Built**, tested; effect on outcomes unmeasured.
  - `ask_rule.py`: **Unwired.** An EVOI-style ask score. Offline replay on eval_v6 did not support it (chosen configuration recall 0.14 on
    needed requests; the permissive one 12/14 needed and 5/10 not needed, the in-sample lexicon baseline; no person-time gain). `gate()` is
    unchanged. In-sample in effect: the lexicon was written after reading all needed requests.
- **Audit**: `sovereignty/audit.py:AuditLog`, hash-chained (`_digest(prev_hash, user_id, ts, event, payload)`, `verify` walks the chain).
  Egress decisions, routing plans, context planning, credential withholding are events. The chain survives `erase` with the user's label
  (finding 5, open).
- **Consent** (`sovereignty/consent.py:ConsentLedger`): per (source, purpose, vendor, sensitivity) grants.
- **Evaluation discipline**: preregistered harnesses (`experiments/`, `observatory/`); doc-number guards (`tests/test_docs_cite_real_evidence.py`).
  Past live comparisons of MAYANK against direct execution on first-pass completion (n = 16 to 24) did not show superiority; asking recall
  is about half of what is needed in every arm. These are in `docs/omega/12_evaluation_plan.md`.

---

## 9. Surfaces

HTTP: `api.py:create_app` (FastAPI, bearer-token auth except onboarding, 127.0.0.1 by default, 123 routes; dashboard is static JS served from
`dashboard/`, 9,000+ hand-written lines whose jsdom test does not run in a fresh checkout). MCP: `mcp_server.py:build_server` (6 tools; returned
text is labelled data, not instructions). Phone: `phone/` (Twilio plus a realtime voice gateway; allowlist, PIN and signature checks; `phone/realtime.py`
has no direct test import; **unpushed by the owner's instruction**). Horizon TUI: `horizon/` (turn reducer `session.py`, events on `bus.py`).

---

## 10. What is not built (consolidated)

| Item | State |
|---|---|
| Numeric `P(answer correct)` and rules that need it (abstain threshold, value of a check) | not built; specified and proved in `07_formal_model.md` |
| Claim states `contradicted`, `partial`; injection hygiene in `match` | not merged (Agent 13 design and prototype only) |
| Independent false-confirm rate for `sourced`, corroboration, or reader-then-solver | not measured beyond the numbers above |
| `ask_rule.py` | unwired; offline evidence against |
| Shared routing policy; bandit context with difficulty; correlation-aware second-model choice | not built |
| Short-term conversation memory in the horizon runtime | not built |
| Attention budget, fatigue, capability measurement, preference model | not built |
| OMEGA eval track T3 (injected failures, interrupts) and any live OMEGA arm | not built / not run; hypotheses OH1 to OH10 pre-registered, none run live |
| Replication run of `confidently_wrong_v2` (240 frozen fresh tasks) | not run |
| Privacy findings 3 to 6, 8, 10 to 12 | open |
| Cross-vendor measurement of error correlation | not possible with stored data (one vendor) |
