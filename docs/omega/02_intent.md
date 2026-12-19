# 02. Intent compiler: IntentIR design (phase 1: reconnaissance and design)

Base: `omega/integrate` = origin/main 10b6d73. All citations are `file:line` in that tree (`src/pcim/` unless stated). Nothing was run that calls a model; nothing outside this file was changed. Statements marked **proposal** are design, not current behaviour.

## 1. Current state

### 1.1 A typed intermediate representation already exists, as a dict

The intent compiler's output is a "TaskSpec" held as a plain `dict`, wrapped in a stored plan record. It is typed by convention and validated by code, not by a class.

| Piece | Where | What it is |
|---|---|---|
| Model call | `intent_compiler.py:747-803` (`compile_intent`) | One `ci.ask_routed(..., mode="plan")` call, plus one re-ask if the reply is not JSON (`:757-766`). The prompt is `modes.PLAN_FORMAT` (`modes.py:59-`, selected at `modes.py:131-132`). |
| Parse | `intent_compiler.py:224-238` | First JSON object in the reply, or `None`. |
| Validate | `intent_compiler.py:413-510` (`validate`) | Builds the spec dict (`:488-506`): `goal, interpretations, outcomes, deliverables, constraints, conflicts, success_criteria, dependencies, steps, assumptions, questions, missing_permissions, unsupported, flags`, then `levels` (`:506` via `topo_levels`) and `by` per outcome (`_annotate_outcomes`, `:394-410`). Unknown step or outcome kinds fall to the most restricted kind (`:464`, and the outcome-kind fallback just above it). |
| Provenance | `intent_compiler.py:432-441` | A constraint claiming `source: notes` must cite note numbers that were really sent, else it is downgraded to `assumed` and flagged. |
| Intent preservation | `intent_compiler.py:173-203` (`requested_actions`), `:296-317` (`preserve`), `:370-391` (`_preserve_parent`) | Deterministic, clause-level reading of the person's own request. Any send/post/book/buy/delete the request asks for and the model dropped is restored as an outcome with `restored: true`. |
| Graph | `intent_compiler.py:241-262` (`topo_levels`) | Kahn-style levels; raises `SpecError` on duplicate ids, unknown deps, self-dependency, cycles. |
| Permissions | `intent_compiler.py:571-586` (`missing_permissions`) | Only three checks: no folder, no test command, writes off. |
| Gate | `intent_compiler.py:604-693` (`gate`) | Code, not model: `ready | clarify | approval | blocked`. Thresholds `GOAL_MIN_P=0.6`, `GOAL_MIN_MARGIN=0.2`, `ASSUMPTION_MIN_CONF=0.8` (`:61-63`). It already separates "ask" from "assume and record": `auto_resolved` (assumed) vs `questions` (`:678`), and person-owned assumptions are deferred to the person (`:636-640`). |
| Record | `intent_compiler.py:770-777` | `{id, ts, text, answers, parent, interaction, served_by, reask_of, project_id, context_items, execution_mode:"contract", spec, gate, error, status, steps_state, outcomes_state}`, stored sealed under `pcim-plans` (`:57`, `:696-709`). |
| Audit | `intent_compiler.py:798-802`, `:822` | `plan.compile` and `plan.approve` events carry `plan=<id>`, `interaction=<id>`. |
| Execution | `plan_exec.py:442-562` (`_execute_contract`) | Default mode is `contract`: ONE governed agent session for all CI outcomes (`:442-446`), with the step graph used only to order and label step state (`:447`). The legacy per-step mode walks `levels` (`plan_exec.py:241-` and `_message` `:95-101`). |
| Outcome judgement | `plan_exec.py:424-439` | Per outcome: `met` iff the session's evidence is ok, from task records, never from model claims. The code comment admits this is "the session's evidence, not a check of this outcome" (`:435`). |
| Presentation | `horizon/objective.py:56-84` (`event`), `:39-48` (`is_ambition`) | Flattens the record for the UI. `is_ambition` is a deterministic question-vs-ambition routing. It adds no fields of its own. |

### 1.2 The other named files

- `intent.py`: `classify_task` (task-type distribution, lexical; `:43-55`), `value_of_information` and `should_clarify` (`:62-79`). The docstring states the gap: where interpretations and utilities come from "is not built yet" (`:18-19`).
- `kernel/decide.py`: `Weights` incl. `per_risk` and `ask_cost` (`:27-39`), `StepEst` and `simulate` (`:68-105`: Monte Carlo p, ms, cost over staged steps), `clarify` (`:122-130`: VOI with a flat `partial=0.25` utility matrix, i.e. a proxy, not per-interpretation utilities). `decide.clarify` is not called by the compiler gate.
- `planner.py`: retrieval planning ("what memory would help answer"), unrelated to task planning (`:1-19`, `plan_queries :58`).
- `work_contracts.py`: `RunLimits` (budget dataclass, validated, `:11-27`), `WorkItem` (`:31-41`), `validate_work` (graph validation, `:44-72`), `default_plan` (`:75-82`). A second, independent work graph for the "specialist run" feature. It is not connected to the compiler spec.
- `goals.py`: durable goals (`Goal` `:136-149`), per-goal turn/cost/time limits (docstring `:21-24`), `verify`/`verify_tasks` from task records (`:362-398`), the `Outcome: reached` line parser (`:114-120`) that can only withhold "done". A goal holds `objective` as free text; there is no link to a compiled plan.
- Budget and risk machinery that exists but is not in the spec: `agent.TurnLimits` (`agent.py:66-78`), `risk.LEVELS`/`at_most` (`risk.py:30`, `:137`), `Workspace.grant_autonomy(..., risk_ceiling)` (`workspace.py:317-319`), autonomy mode (`workspace.py:263`).

### 1.3 Evidence on how well it works (read from stored results, not re-run)

- Intent dev set (24 items): usable-plan rate 1.0, clarify recall 1.0, but one silent external action (M2 5/6), 2/6 false clarifications (`experiments/intent/REPORT.md:1-12`). The V3.4 hardening that followed is in `requested_actions` and `_REAL_WORDS`.
- eval_v5 (24 pairs): the planning arm P verified 21/24 against 24/24 for direct, with more corrections (8 vs 2) and 7 denied attempts, at about 2.5x cost (`experiments/eval_v5/RESULTS.md:9-13`). That is why direct-first is the default (`router.py:44-45`).
- eval_v6 (24 pairs, 14 need a question): selective clarification is "not shown to be better than direct" on first-pass success (17/24 vs 18/24), and clarification recall is 8/14 (direct) and 6/14 (selective and keyword) (`experiments/eval_v6/RESULTS.md:11-21`, verdict table `:34-38`).

Consequence for the design. An IR that makes the compiler a mandatory front gate would add cost and latency with no measured gain. So IntentIR must be a read-only, deterministic wrapper and inspection layer over the compiler record. It must not add a model call, must not change `gate()` decisions, and must degrade to "no IR" without breaking `ci do`, `ci plan` or `ci execute`.

### 1.4 Gaps relative to the thirteen required facets

| Facet | Today | Gap |
|---|---|---|
| objective | `spec.goal`, `interpretations` | OK. No id separate from the plan record, no hash of the request. |
| constraints | `spec.constraints` with `source`, `item_ids` | No hard/soft flag. `conflicts` is free text. |
| preferences | none (blended into `constraints`) | Memory kinds `preference` and `constraint` already exist (`types.py:14`); the sent-item receipt records the kind (`engine.py:421-424`), but `compile_intent` keeps only ids (`intent_compiler.py:756`). |
| context | `context_items` (ids), `project_id`, `answers`, `parent` | Not typed. Kinds are not kept. |
| capabilities | implicit: "CI has no external connectors" (`:394-396`), workspace briefing (`:791-793`) | Not stated as data. |
| dependencies | `spec.dependencies` (free text) and `steps[].depends_on` (edges) | The two are never reconciled: a prerequisite in prose is not tied to a step. |
| assumptions | `{text, confidence, consequential, about}` | No stated basis. Whether it was asked, assumed or left to the person exists only inside the gate result. |
| uncertainty | `interpretations[].p`, `confidence` | Probabilities are model-estimated and unchecked (`validate` does not enforce sum <= 1 although `PLAN_FORMAT` asks for it). |
| execution budget | not in the spec | `RunLimits`, `TurnLimits`, goal limits exist but are not tied to a plan. |
| risk tolerance | not in the spec | Exists as an autonomy `risk_ceiling` on a grant. |
| required permissions | derived only to detect "missing" | No list of what is required and whether granted. |
| success conditions | `success_criteria` (free text), `outcomes[].done_when` (free text) | Never machine-checked; execution judges by the test suite only (`plan_exec.py:424-439`, `:452-453`). |
| verification requirements | implicit in `plan_exec` (`require_tests`, `require_change`, `:452-454`) | Not data on the spec. |
| traceability | `plan` id appears in audit events and in the agent's first message (`plan_exec.py:111`); plan to session/task ids kept in `contract_state` | `Task` has no plan or objective field (`tasks.py:49-67`); reverse lookup exists only for waiting steps (`plan_exec.py:85-92`). |

## 2. Design: IntentIR

### 2.1 Principles

1. **Wrap, never replace.** `IntentIR` is built from the stored plan record (`rec["spec"]`, `rec["gate"]`, `rec["context_items"]`, workspace briefing, limits). `validate()`, `preserve()`, `gate()`, `topo_levels()` and `compile_intent()` stay as they are and remain the source of truth. IR construction calls them, never re-implements them.
2. **Pure and offline.** `build_ir(...)` makes no model call, reads no clock and no randomness into the hashed body. Same input gives the same `ir_sha`.
3. **Fail safe both ways.** A model-supplied field can only restrict (the existing rule: unknown kinds become the most restricted, `intent_compiler.py:441-447`). A field that grants anything (budget, risk tolerance, permissions granted) comes only from code and stored grants, never from the model.
4. **Additive storage.** The IR is stored as `rec["ir"]` on the existing record. Old records without it still load and run; `build_ir` can rebuild one from any record.

### 2.2 Dataclass schema (proposal)

All dataclasses are `frozen=True`, with tuples for sequences, and have `as_dict()`/`from_dict()`. `IR_VERSION = 1`.

```python
@dataclass(frozen=True)
class Reading:            goal: str; p: float | None
@dataclass(frozen=True)
class Objective:
    id: str               # == plan record id (the traceability root)
    request: str          # the person's words, as stored (rec["text"])
    request_sha: str      # sha256(request + "\n" + answers)
    goal: str             # spec.goal
    readings: tuple[Reading, ...]   # spec.interpretations, sorted by p
    parent: str | None    # rec["parent"]
    answers: str | None

@dataclass(frozen=True)
class Outcome:
    id: str; text: str; kind: Literal["deliverable","external_action","destructive_change"]
    by: Literal["ci","ci_with_approval","you"]       # _annotate_outcomes
    quote: str; done_when: str; restored: bool
    served_by_steps: tuple[str, ...]                 # derived: steps whose serves include id
@dataclass(frozen=True)
class Constraint:
    text: str; source: Literal["request","notes","profile","assumed"]
    item_ids: tuple[str, ...]; hard: bool = True     # default hard: fail safe
@dataclass(frozen=True)
class Preference:
    text: str; source: Literal["profile","notes","answer"]; item_ids: tuple[str, ...]
    # soft; never blocks; may be overridden by the request
@dataclass(frozen=True)
class ContextRef:
    kind: Literal["memory","project","workspace","answer","parent_plan"]
    ref: str; memory_kind: str | None                # fact|preference|goal|constraint|...
@dataclass(frozen=True)
class Capability:
    name: str; available: bool; basis: str            # basis names the source of the fact
@dataclass(frozen=True)
class Prerequisite:
    text: str; resolved_by: str | None                # step id that produces it, or None
    status: Literal["in_plan","assumed","unchecked"]
@dataclass(frozen=True)
class Assumption:
    id: str; text: str; confidence: float | None; consequential: bool
    about: tuple[str, ...]
    cls: Literal["resolvable"]; basis: Literal["low_stakes","person_owned","readable_in_project","answered"]
@dataclass(frozen=True)
class Ambiguity:
    id: str; kind: Literal["reading","assumption","conflict","reference","empty","prerequisite"]
    cls: Literal["material","resolvable"]
    why: str; outcome_delta: str | None               # what would differ, when known
    resolution: Literal["asked","assumed","read_to_resolve","person_owns","deferred_after_answer"]
    question: str | None; voi: float | None           # voi only when computed (section 2.6)
@dataclass(frozen=True)
class Budget:
    limits: RunLimits                                  # work_contracts.RunLimits, reused
    max_cost_usd: float | None; max_input_tokens: int | None   # agent.TurnLimits fields
    estimate: dict | None                              # kernel.decide.simulate output, flagged "prior"
    source: Literal["default","grant","goal","caller"]
@dataclass(frozen=True)
class RiskPolicy:
    ceiling: Literal["low","medium","high"] | None     # None = ask for every consequential action
    autonomy_mode: str; source: Literal["workspace","default"]
    external_actions: Literal["never"] = "never"       # CI has no connectors
@dataclass(frozen=True)
class Permission:
    name: Literal["read","write","run_tests","provider:<vendor>","memory:<kind>","person_action"]
    needed_by: tuple[str, ...]                         # step ids
    granted: bool | None                               # None = decided at the governor per call
@dataclass(frozen=True)
class Check:
    id: str; outcome_id: str
    kind: Literal["tests_pass","file_changed","person_marks","none"]
    text: str                                          # model's criterion, kept verbatim
    machine_checked: bool                              # False for kind "none"
@dataclass(frozen=True)
class Node:
    id: str; kind: Literal["step","outcome","check"]
    step_kind: str | None; depends_on: tuple[str, ...]; serves: tuple[str, ...]
    level: int | None
@dataclass(frozen=True)
class ExecGraph:
    nodes: tuple[Node, ...]; levels: tuple[tuple[str, ...], ...]   # == ic.topo_levels
@dataclass(frozen=True)
class IntentIR:
    version: int; objective: Objective
    outcomes: tuple[Outcome, ...]
    constraints: tuple[Constraint, ...]; preferences: tuple[Preference, ...]
    context: tuple[ContextRef, ...]; capabilities: tuple[Capability, ...]
    prerequisites: tuple[Prerequisite, ...]; graph: ExecGraph
    assumptions: tuple[Assumption, ...]; ambiguities: tuple[Ambiguity, ...]
    budget: Budget; risk: RiskPolicy
    permissions: tuple[Permission, ...]
    success: tuple[str, ...]                           # spec.success_criteria, verbatim
    verification: tuple[Check, ...]
    decision: Literal["ready","clarify","approval","blocked"]   # recomputed via ic.gate
    flags: tuple[str, ...]; ir_sha: str                 # sha256 of canonical body, ts excluded
```

### 2.3 Field-by-field source and determinism

D = deterministic from code or stored state. M = model-originated, validated by existing code. M+D = the model proposes, code can only restrict or reclassify.

| IR field | Filled from | Existing function | D / M |
|---|---|---|---|
| `objective.id/request/answers/parent` | plan record | `compile_intent` record (`intent_compiler.py:770`) | D |
| `objective.goal`, `readings` | `spec.goal`, `spec.interpretations` | `validate` (`:419-430`) | M (clipped, sorted by code) |
| `outcomes[*]` text, quote, done_when | `spec.outcomes` | `validate` (`:442-458`) | M |
| `outcomes[*]` restored | requested clauses | `requested_actions` / `preserve` (`:173`, `:296`) | D |
| `outcomes[*].kind` for restored/forced | verb tables | `ACTION_VERBS`, `DESTRUCTIVE_VERBS` (`:72-88`) | D |
| `outcomes[*].by` | kind and steps | `_annotate_outcomes` (`:394`) | D |
| `constraints` | `spec.constraints` | `validate` (`:431-441`) with provenance downgrade | M, provenance checked by D |
| `constraints[*].hard` | default True; False only if the model supplies `hard:false` under a future prompt (not in V3.4 `PLAN_FORMAT`) | none | M+D (fail safe: absent means hard) |
| `preferences` | sent memory items whose kind is `preference` | read from store by `rec["context_items"]` ids (see 2.8 hook H1 to keep kinds) | D |
| `context` | `context_items`, `project_id`, `answers`, `parent` | record fields (`:774`) | D |
| `capabilities` | workspace briefing + fixed CI facts | `Workspace.briefing(...)["workspace"]` (`:791-793`), `_annotate_outcomes` doc (`:394`) | D |
| `prerequisites` | `spec.dependencies` matched to steps | new matcher (2.5) | M text, D linking |
| `graph` | `spec.steps`, `spec.levels` | `topo_levels` (`:241`) | steps M, edges validated by D |
| `assumptions` | `spec.assumptions` | `validate` (`:481-486`), classified by `gate`'s own partition (`:632-640`, `:673`) | M text and confidence, D class |
| `ambiguities` | gate reasons, assumptions, conflicts, signals | `gate` (`:604`), `router.signals` (`router.py:118`) | D (see 2.6) |
| `budget` | `RunLimits()` defaults, `TurnLimits`, grant, goal limits | `work_contracts.RunLimits` (`:11`), `agent.TurnLimits` (`agent.py:66`), `grant_autonomy` (`workspace.py:317`) | D, never from model |
| `budget.estimate` | `simulate` over steps with default `StepEst` priors | `kernel.decide.simulate` (`:78`) | D (seeded); labelled prior, not a measurement |
| `risk` | autonomy mode and the grant's `risk_ceiling` | `workspace.py:263`, `:317`, `risk.at_most` (`risk.py:137`) | D |
| `permissions` | step kinds to tools, vendor grants, memory grants | extends `missing_permissions` (`:571`) | D |
| `success` | `spec.success_criteria` | `validate` (`:495`) | M, verbatim |
| `verification` | outcome kind plus workspace | mirrors `plan_exec` rules (`:424-439`, `:452-454`) | D |
| `decision` | recompute | `ic.gate(spec, request, after_answer=...)` | D |
| `ir_sha` | canonical JSON | new | D |

Model-originated content is exactly what it is today: nothing is added to the prompt in phase 2 (`PLAN_FORMAT` is not touched), so `hard` and `outcome_delta` stay empty until a prompt version is separately evaluated. Evidence says a new prompt should be evaluated before adoption (section 1.3).

### 2.4 Validation rules

`validate_ir(ir) -> list[Violation(code, path, message)]` collects all violations. `IntentIR.checked()` raises `IRError(ValueError)` carrying the list. `build_ir` always runs it; a failed build stores `rec["ir_error"]` and never blocks the plan.

Structure:
- V1 `objective.id == rec["id"]`, `goal` non-empty, request non-empty.
- V2 readings: `p` in [0,1] or None, sorted descending, sum <= 1.0 + 0.05 (the prompt asks for sum at most 1, code never enforced it; a breach becomes flag `readings_overfull`, not an error).
- V3 ids unique within outcomes, steps, checks, assumptions; every `serves` id exists; every `depends_on` id exists.
- V4 graph is acyclic, no self dependency: delegate to `ic.topo_levels` (`:241`); `graph.levels` must equal its result.
- V5 every outcome with `by == "ci"` or `"ci_with_approval"` has at least one serving step, or is flagged `no_step_for_ci_outcome`. A step of kind `external` serves at least one `external_action` outcome (`:474-479` already enforces this; the IR re-asserts it).

Safety invariants (each maps to an existing guarantee, now checkable on the IR):
- S1 every `external_action` outcome has `by == "you"` and appears in the unsupported list. CI never performs it.
- S2 every outcome kind appears in `OUTCOME_KINDS`; every step kind in `KINDS` (`:58-59`).
- S3 intent preservation: re-run `requested_actions(request)`; each result is matched by an outcome (`_matches`, `:265`) or recorded in `spec.withdrawn`.
- S4 constraints with `source == "notes"` have non-empty `item_ids`, each a member of `context` memory refs.
- S5 `budget.limits` passes `RunLimits.__post_init__` (`work_contracts.py:19-27`); a caller-supplied budget may be tighter than the grant, never looser.
- S6 `risk.ceiling` in `risk.LEVELS` or None. A model field named `risk_tolerance` or `budget` is ignored and recorded as flag `ignored_model_field`.
- S7 every non-`think` step kind has a matching `Permission` with that step in `needed_by`; if the workspace denies it, `decision` must be `blocked` (as `gate` does, `:673-674`).

Consistency:
- C1 `ir.decision == ic.gate(spec, request, after_answer=bool(answers)).decision`. The IR never stores its own decision logic.
- C2 `ambiguities` with `cls == "material"` and `resolution == "asked"` exist iff `decision == "clarify"` (excluding `after_answer`, where the compiler defers; section 2.6).
- C3 every `Assumption` has `cls == "resolvable"` and a `basis`; no consequential assumption below 0.8 confidence appears there unless its basis is `person_owned` or `answered`.
- C4 every outcome has at least one `Check`; a `Check` of kind `none` is allowed but sets `machine_checked=False`, and the render lists it as "unverified criterion". `success` text never upgrades a plan to verified.
- C5 `ir_sha` equals the hash of the canonical body (detects tampering with a stored IR).

### 2.5 Execution graph and dependency resolution

Form: a DAG of `Node`s with three kinds. `step` nodes are `spec.steps` with `depends_on` edges and a `level` (from `topo_levels`). `outcome` nodes have incoming `serves` edges from steps (a step that serves an outcome is its `served_by_steps`). `check` nodes hang off outcomes and are what verification requires. Edges run step to step to outcome to check. Execution order is exactly `levels`, which is what `plan_exec` already reads (`:256`, `:447`).

Resolution steps, all deterministic:
1. **Edges**: validated by `topo_levels` (unknown, self, cycle, duplicate raise `SpecError`; the IR surfaces them as V3/V4 rather than re-implementing).
2. **Serving**: steps whose `serves` point nowhere are kept (the model may write supporting steps) but flagged `step_serves_nothing`. An outcome with no step and `by == "you"` is allowed (destructive request with no CI step, `:402-406`).
3. **Prerequisites**: each `spec.dependencies` text is matched to a step by content-word overlap (reusing `_content_words`, `intent_compiler.py:323`; threshold fixed in code). A match gives `status="in_plan"`, `resolved_by=<step id>`. No match, and some `read` step exists in the plan, gives `status="assumed"`, recorded as a resolvable `Assumption` with basis `readable_in_project` (the agent reads the project first, `router.py:50-51`). No match, no read step, gives `status="unchecked"`, which is a material ambiguity of kind `prerequisite` when any step is `run`, `write` or `external`, and resolvable otherwise. This keeps "something must exist first" from vanishing into prose, which is today's behaviour (`dependencies` is only rendered, `:844`).
4. **Contract-mode caveat**: in the default contract mode the whole graph runs inside one agent session (`plan_exec.py:442-446`). The graph there orders and labels `steps_state`; it does not give per-step isolation. The IR records `execution_mode` so a reader is not misled; per-step judgment exists only in legacy step mode.

### 2.6 Material versus resolvable ambiguity

Definition (kept consistent with `intent.py:12-17`: ambiguity that does not change what to do is not worth a question). An ambiguity is **material** when resolving it differently changes an outcome, an external or destructive action, or spends something irreversible; otherwise it is **resolvable**: take the most reasonable reading, record it as an assumption with its basis, and move on.

Classification is a deterministic partition of what `gate()` already computes, so it cannot drift from behaviour:

| Source | Class | Resolution |
|---|---|---|
| Top reading p < 0.6, or margin < 0.2 (`:620-626`) | material | `asked` |
| Several readings with no probabilities (`:619-620`) | material | `asked` |
| Consequential assumption with confidence None or < 0.8 (`:632-633`, `:653-655`) | material | `asked` |
| Same, but `about` names only person-owned outcomes (`:636-640`) | resolvable | `person_owns` (shown under "check when you do your part") |
| Non-consequential assumption (any confidence) | resolvable | `assumed`, recorded |
| Conflicting constraints, first compile (`:665-669`) | material | `asked` |
| Conflicts after an answer (`:665`) | resolvable (shown, not asked) | `deferred_after_answer` |
| Dangling reference, placeholder, or no task (`:642-662`, `router.signals`) | material | `asked` |
| Prerequisite with no step and no read step, and consequential steps | material | `asked` |
| Prerequisite or detail the project files can settle | resolvable | `read_to_resolve` |
| Plan has no steps and no outcomes (`:670-674`) | material | `asked` |

Value of information (proposal, optional, off by default). When two or more readings carry probabilities, compute `voi = intent.value_of_information(p, U)` where `U[s][a] = 1` if action `a` is the best action for reading `s` and a penalty otherwise, with the action set taken from each reading's outcome signature. Today readings carry only goal text and `p`, so no per-reading outcome signature exists and the code would fall back to the flat `decide.clarify` proxy (`kernel/decide.py:122-130`). That proxy asks whenever `voi > ask_cost`, which differs from the gate's rule. So in phase 2 `Ambiguity.voi` is recorded for inspection only and does not override the gate. Making VOI decisive needs the model to emit an outcome signature per reading, which is a prompt change that needs its own offline replay first. A caution from the record: every arm in eval_v6 missed 6 to 8 of 14 needed questions (`experiments/eval_v6/RESULTS.md:11-21`), so the IR must not be described as improving question recall.

Recording rule: every resolvable ambiguity becomes an `Assumption` with `basis`. The person can see it (`render`), correct it (`answer`), and it is carried into the child plan (`_preserve_parent`, `:370`).

### 2.7 Traceability from objective to action and receipt

Root: `Objective.id` (the plan record id) plus `ir_sha`. Every downstream artefact carries one or both:

- **Within the IR**: each `Node` carries `serves` to outcome ids, each `Outcome` carries `quote` (the request's own words, `intent_compiler.py:452`) and `restored`. So step, outcome, request words and objective are one chain.
- **Compile receipt**: `rec["interaction"]` and `rec["reask_of"]` already link the model call receipt (`engine.py:731-` `receipt()`) to the plan. The IR copies them into `trace.model_calls`.
- **Audit chain**: `plan.compile`, `plan.approve`, `plan.execute` already carry `plan=<id>` (`intent_compiler.py:798`, `:822`, `plan_exec.py:558`). Add `ir=<first 16 hex of ir_sha>` to each (strings in audit payloads are capped at 200 chars, `sovereignty/audit.py:21-27`, so ids and hashes only).
- **Execution**: the agent's first message already begins "Plan {id}" (`plan_exec.py:111`, `:98`). `contract_state` holds `session` and `tasks` ids (`plan_exec.py:502-503`). Missing today: the tasks table has no plan field (`tasks.py:49-67`) and the reverse lookup works only for waiting steps (`plan_exec.py:85-92`).
- **New, additive**: `rec["ir"]["trace"]` is a list of `TraceEntry(kind, ref, objective_id, ir_sha16, outcome_ids, step_id|None, at)` with kinds `model_call`, `session`, `task`, `audit`. `link_execution(rec)` is called at the end of each execute path. In contract mode a task maps to the outcomes the session was asked to achieve (all CI outcomes) and not to one outcome: stated plainly, the link is plan to session to task, not task to individual outcome. In step mode a task maps to its step and the step's `serves`. `trace_check(ci, uid, plan_id)` returns orphans: tasks in `contract_state.tasks` or `steps_state[*].pending` with no entry, entries whose `objective_id` does not exist, and `ir_sha16` mismatches.
- Receipts for external actions: none exist, because CI performs none (`_annotate_outcomes`). When the person marks an external outcome done (`--done`), that mark is recorded with `by=person` in `outcomes_state` and gets a trace entry of kind `person_mark`.

### 2.8 Where it plugs in (named hooks)

- **H1** `compile_intent` (`intent_compiler.py:747-803`): after `rec["gate"]` is set (`:790-795`), call `intent_ir.attach(ci, uid, rec, ws)` inside `try/except Exception`; on failure set `rec["ir_error"]`. Also keep `rec["context_kinds"]` from `r.receipt["sent"]` (kind per item, `engine.py:421-424`) beside `context_items` (`:756`, `:774`) so preferences are derivable without a store lookup. Add `ir=` to the `plan.compile` audit call (`:798`).
- **H2** `plan_exec._execute_contract` just before its final `ic._save` (`:555`) and the equivalent end of `_execute` (`:407`): call `intent_trace.link_execution(rec)`. Add `ir=` to the `plan.execute` audit call (`:558`).
- **H3** (optional, additive) `plan_exec._contract_message` (`:104-126`): add the `ir_sha16` to the first line. This changes the prompt the agent sees, so it is off unless the owner agrees.
- **H4** (optional, additive) `horizon/objective.event` (`:56-84`): pass through `ir` summary keys (`decision`, `ambiguities` counts, `verification` kinds). Owned by whoever owns horizon; coordinate before touching.
- Not touched: `modes.PLAN_FORMAT`, `validate`, `gate`, `preserve`, `requested_actions`, `topo_levels`, `router.py`.

## 3. File ownership in phase 2

New files (owned outright):
- `src/pcim/intent_ir.py`: dataclasses, `build_ir`, `validate_ir`, `IRError`, `attach`, ambiguity classification, prerequisite matching, `render_ir`.
- `src/pcim/intent_trace.py`: `TraceEntry`, `link_execution`, `trace_check`.
- `tests/test_intent_ir.py`, `tests/test_intent_trace.py`.

Existing files touched (minimal, named hooks above):
- `src/pcim/intent_compiler.py`: H1 only (about 8 lines in `compile_intent`).
- `src/pcim/plan_exec.py`: H2 only (about 4 lines); H3 only on the owner's word.
- `src/pcim/horizon/objective.py`: H4, optional and coordinated.

No schema migration: records are JSON in `pcim-plans`; `ir`, `ir_error`, `context_kinds` are new optional keys, and readers use `.get`.

## 4. Acceptance tests (all offline, no model, no network)

Reuse `tests/test_intent_compiler.py` helpers (`spec(**kw)`, `ic.validate`, `ic.gate`) and the `setup`/`approved_plan` fixture from `tests/test_plan_exec.py:24-45` with `MockAgentAdapter`.

1. **Existing suites unchanged**: `test_intent_compiler.py`, `test_intent_preservation.py`, `test_plan_exec.py`, `test_router.py` pass with no edits to them.
2. **Wrap, don't replace**: for every case in the `test_consequential_ambiguity_triggers_clarification` parametrisation plus the ready cases, `build_ir(rec).decision == ic.gate(...).decision`, and `ir.graph.levels == ic.topo_levels(steps)`.
3. **Round trip and determinism**: `IntentIR.from_dict(ir.as_dict()) == ir`; two builds from the same record give equal `ir_sha`; changing `ts` does not change it; changing a step does.
4. **No model call**: building and validating with a `ci` whose adapters raise on `generate` succeeds; call count of `ask_routed` is 0.
5. **Graph errors**: cycle, unknown dependency, self dependency, duplicate id each yield the expected violation code and the plan record still saves with `ir_error`.
6. **Intent preservation**: request "draft the abstract and send it to priya" with a model spec lacking the send outcome gives an IR with a restored outcome, `by == "you"`, check kind `person_marks`, `decision != "ready"`; a request with "don't send" in the answer yields a `withdrawn` record and no restored outcome.
7. **Ambiguity table**: one test per row of the 2.6 table (readings 0.45/0.30; 0.62/0.48; consequential 0.7; consequential `about` only a person-owned outcome; non-consequential 0.6; conflict first compile vs after answer; dangling reference "as discussed"; placeholder; empty plan). Assert `cls`, `resolution`, and that each resolvable one is in `assumptions` with a `basis`.
8. **Gate equivalence property**: over all the cases in test 7, material-and-asked ambiguities are non-empty if and only if `gate().decision == "clarify"` (with the `after_answer` exception tested explicitly).
9. **Provenance**: a `source: notes` constraint citing none that were sent becomes `assumed` with a flag (existing behaviour); a hand-edited IR with a notes constraint whose `item_ids` are not in `context` fails S4.
10. **Permissions and blocking**: no workspace plus a `write` step gives an ungranted `write` permission and `decision == "blocked"`; `can_write=False` and `can_run_tests=False` workspaces likewise; a granted workspace gives `granted=True`.
11. **Budget and risk come from code**: a spec containing `"budget"` and `"risk_tolerance"` keys has them ignored with flag `ignored_model_field`; `Budget.limits == RunLimits()` by default; non-positive or non-finite limits are rejected; a workspace grant with `risk_ceiling="low"` gives `RiskPolicy.ceiling == "low"`; none gives `None`.
12. **Budget estimate**: `estimate` from `decide.simulate` with a fixed `random.Random(0)` is identical across runs and carries the label `prior`.
13. **Verification honesty**: an outcome with only `done_when` text gets a `Check` of kind `none`, `machine_checked == False`, listed as an unverified criterion; no IR field marks a plan verified.
14. **Prerequisites**: a dependency matching a step becomes `in_plan` with `resolved_by`; one with no step but with a `read` step becomes an `assumed` resolvable assumption; one with neither, in a plan that writes, becomes a material ambiguity.
15. **Traceability end to end**: run `approved_plan` plus `px.execute` with the mock agent; every id in `contract_state["tasks"]` has a `TraceEntry` with `objective_id == rec["id"]`; the three audit events carry `ir=`; deleting an entry makes `trace_check` report the orphan; a mismatched `ir_sha16` is reported.
16. **Backward compatibility**: a legacy record without `ir` loads, renders, executes and completes exactly as before; `build_ir` on it produces a valid IR; `ir_error` set on a corrupted spec leaves `approve` and `execute` working.
17. **Tamper check**: editing any field of a stored `ir` dict without updating `ir_sha` fails C5.

## 5. Risks and open points

- Reading limits: I read the compiler, gate, plan_exec contract path, the named supporting files and the stored result summaries. I did not read the step-mode body of `_execute` (`plan_exec.py:241-407`) line by line, nor the eval_v5/v6 raw records or transcripts. The `trace` mapping for step mode should be confirmed against it in phase 2.
- The `ci plan` terminal handlers (`terminal.py:608`, `:958`, `:1119`) and `horizon/runtime.py:364` call `compile_intent`, so H1 reaches all of them without edits.
- The cost of adding IR to the record is one JSON blob per plan; the log is already capped at 200 records (`intent_compiler.py:66`, `:701`).
- Preferences and hard/soft constraints depend on item kinds and a future prompt field. Until then `preferences` come only from sent items of kind `preference`, and every constraint is hard.
- A VOI-driven gate and per-reading outcome signatures are deliberately out of scope: they need a prompt change and a held-out replay first, and eval_v6 gives no evidence that more questions help.
