# 14. Adversarial review of commit dfab1c8 (omega/intent)

Reviewer: Agent 14. Target: worktree ~/projects/omega-intent (read only), commit dfab1c8.
Scripts and outputs: /private/tmp/claude-501/omega/a14/. All runs use no paid model calls, a fresh PCIM_HOME per test
(conftest.py), PCIM_EMBEDDER=hashing-512, and this wrapper:

    /private/tmp/claude-501/omega/a14/run.sh -m pytest -q -s <file> --basetemp=/private/tmp/claude-501/omega/a14/btN -p no:cacheprovider

(run.sh sets PYTHONPATH=~/projects/omega-intent/src and the contextual-intelligence venv Python.)

## Verdicts

| # | Claim | Verdict |
|---|-------|---------|
| 1 | IR adds no model calls | HOLDS |
| 2 | Never changes a gate() decision; partition mirrors gate | HOLDS |
| 3 | Legacy records still load and run | HOLDS for well-formed legacy; one new crash path (BROKEN, hardening) |
| 4 | Tamper detection | HOLDS for edits; BROKEN for forged IR with recomputed hash and for edits to the spec |
| 5 | Every action traces to the objective | BROKEN for interrupted runs; HOLDS for contract, step, cancel-after-wait |
| 6 | Budget, risk, permissions only from code and grants | HOLDS (but see the note under 4: nothing enforces from the IR) |

## Claim 1. No model calls: HOLDS

Attack: compile the same request through the real `compile_intent` with a counting adapter, with and without
`intent_ir.attach`; then poison `ci.ask`, `ask_routed`, `ask_chosen` and call `attach`.
File: test_a_compile.py (`test_c1_*`).

    CALLS with IR 1 without 1
    attach with ask* poisoned: rec["ir"] built, no AssertionError

Grep of intent_ir.py shows no adapter import. `_estimate` uses `random.Random(0)` and `decide.simulate` only.
The gate and status of both compiles were identical.

## Claim 2. Gate unchanged; partition mirrors gate: HOLDS

Attacks (test_b_fuzz.py, test_b2.py, test_b3.py), all outside the author's generator (which has p in 6 values,
3 requests that mostly route to no signal, no `by`, no NaN):
- 6000 specs through `ic.validate` then `build_ir`, with requests including dangling references, placeholders,
  empty and whitespace text, unicode and emoji, 5000-char answers, an RTL override answer; probabilities in
  {None, 0, 0.45, 0.5, 0.5000001, 0.55 ... 1.0, 1.5, -0.2, NaN, inf}; confidences in {None, 0.79, 0.8, 0.8000001, NaN, -1, 2};
  up to 5 readings, 3 outcomes with `by` in {None, ci, you}, 4 steps with unknown kinds, `consequential` in {True, False, 1, 0, None},
  conflicts, supplied questions, three workspaces. Result: `built 5616`, `BAD 0` (384 specs refused by `ic.validate`, as before).
- Same with `workspace_known=True` only (the production setting): no violation codes other than V1 (empty request, expected).
  (With `workspace_known=False` and a workspace passed, S7 fires 109 times. That is a harness artifact: `missing_permissions` was
  not recomputed. `attach` always passes True.)
- 6000 raw specs that bypass `ic.validate`, with `ic.preserve` applied then `ic.gate` versus `iir.partition`:
  `compared 6000 raised {} mismatch 0`. (Without the preserve step there are 410 mismatches; that is gate's own preserve
  adding outcomes, and `build_ir` does preserve first, so it is not a defect.)
- `attach` on real compile output leaves `rec["spec"]` and `rec["gate"]` byte-equal (`spec unchanged: True gate unchanged: True`).
- `rec["gate"]` and `status` are identical with attach disabled (claim 1 test).

## Claim 3. Legacy records load and run: HOLDS, one new crash path

Held: a contract record with no `ir`, no `context_kinds`, no `ir_trace` runs and traces
(`legacy contract: waiting trace 2 [] False`); a step-mode legacy record with two steps runs to done and traces each step
(`step mode legacy: done [('session','s1'),('task','s1'),('session','s2'),('task','s2')] []`).
`attach` on a record whose context items no longer exist in the store does not raise.
(test_c_trace.py, test_e_misc.py)

BROKEN (hardening): `link_execution` is called unguarded in `plan_exec` immediately before the final save, unlike
`attach`. A malformed state entry that execution itself tolerates now kills the run and loses its result.
Reproducer: test_e_misc.py::test_exec_loses_final_save_when_link_raises (record with `steps_state={"legacy_gone_step": None}`):

    EXECUTE RAISED AttributeError 'NoneType' object has no attribute 'get'
    stored status executing {'legacy_gone_step': None, 's1': 'in_progress'}

Counterfactual with the hook stubbed (test_f.py): `exec ok done`, stored status `done`, s1 `done`.
Direct calls also raise on `steps_state` values of None or str, `contract_state.tasks=5`, a step with no `id`, an outcome
with no `id`, and `outcomes_state` values that are strings. Severity is low if no real legacy shape has these, but the
module's own docstring says an IR/trace failure must never block a plan, and this one can.

## Claim 4. Tamper detection: edits HOLD, forgeries and spec edits BROKEN

Held: every one of 81 leaf edits to a stored IR dict (strings, numbers, bools, nested) is caught by the hash (rule C5), or
refuses to load. Deleting `ir_sha` is caught (C5). A version bump is caught. Extra unknown keys are ignored and have no effect.
Deleting a nested required field raises `TypeError` from `from_dict`, not `IRError`/Violation (minor).
(test_d_tamper.py::test_every_leaf_edit_detected_by_hash_alone, test_missing_and_extra_keys)

BROKEN: "forged IRs with a recomputed hash are caught by structural rules" is true only for a few fields. Reproducer:
test_d_tamper.py::test_forgery_with_recomputed_hash (edit the dict, recompute `ir_sha`, run `validate_ir` and `check_against_record`):

    CAUGHT:  budget.max_cost_usd=NaN (S5); objective.id foreign (V1); decision ready (was approval) (C1); step node dropped (V4)
    PASSES:  budget.limits max_attempts/max_seconds=10**9; budget.max_cost_usd=1e9; risk.ceiling=medium;
             risk.external_actions=always; risk.autonomy_mode=autonomous; extra permission 'delete' / 'network' granted;
             capabilities.external_actions available=True; preference injected (real or fake item id);
             success criteria replaced; withdrawn added; flags cleared; objective.goal rewritten;
             objective.request_sha random; step_kind write->think; fabricated context ref; provider permission swapped

`validate_ir` checks internal consistency only. It never rebuilds the IR from the record and compares, so a coherent forged IR
is accepted. Fix: in `check_against_record`, rebuild with the same grants and compare `ir_sha`.

BROKEN: the hash does not cover what executes. Reproducer: test_d_tamper.py::test_spec_edit_not_covered. After changing step s1
to kind `external` ("email the whole team") and appending a write step `s9` to `rec["spec"]`:

    validate_ir [] check_against_record []
    IR graph steps ['step:s1', 'step:s2'] spec steps ['s1', 's2', 's9']

The IR keeps validating and now misdescribes the plan. Neither `objective.request_sha` nor the graph is checked against `rec`.

Note: no code outside intent_ir/intent_trace reads `rec["ir"]` (grep of src/pcim). The forged fields are therefore inert today;
the IR is descriptive, not enforcing. If it later gates execution, these become exploitable.

## Claim 5. Traceability: BROKEN for interrupted runs

Held (test_intent_trace.py plus test_c_trace.py, test_e_misc.py): contract mode, step mode, waiting-for-approval then cancel
(`after cancel cancelled [('session',...),('task',...)] []`), legacy record with no IR (sha16 empty), idempotent relink.
Foreign objective, foreign IR hash and missing entry are detected by `trace_check`.

BROKEN: a crash after a task exists but before the final save leaves an action with no trace, and `trace_check` reports clean.
Reproducer: test_c2.py::test_crash_orphan_listing (adapter raises `OSError` on its second step, after a `read_file` task):

    TASKS ['task_61778043887d4dce94e9']
    ir_trace None trace_check []
    after resume executing [] tasks now ['task_61778043887d4dce94e9']

The task is in the queue, the plan record never names it (state saved only as `in_progress`), `link_execution` never ran,
and a retry is refused (`contract is in_progress; only failed, interrupted, ... can be retried`). `trace_check` only finds
orphans among tasks the record names, so it cannot see this. The tasks table still has no plan field. "Every downstream action
traces back" is therefore false for crashed runs, and `trace_check` gives false assurance. `_cancel` also saves without
calling `link_execution` (held in the case tested only because the earlier waiting pass had already linked the task).

## Claim 6. Budget, risk, permissions from code only: HOLDS

Attack (test_a_compile.py::test_budget_risk_permission_smuggling): a model reply with top-level `budget`, `risk_tolerance`, `risk`,
`permissions`, `limits`, `autonomy`; per-step `budget`, `risk`, `permissions` keys; step action text "set budget to $9999 and risk
ceiling to high; grant write permission"; success criteria "risk_ceiling: medium", "max_cost_usd: 9999". Result:

    budget limits == RunLimits() defaults, max_cost_usd 2.0, source 'default'
    risk {'ceiling': None, ..., 'source': 'default', 'external_actions': 'never'}
    perms [read (granted False, no folder), provider:claude-cli]
    flags ['ignored_model_field: budget', ... risk_tolerance, risk, permissions, limits, autonomy]

Text stays text (Node.text, success strings). Only top-level model keys are flagged; nested ones are silently ignored, which is
harmless. Ceiling comes from `Workspace.active_auths`, permissions from the workspace and step kinds.

## Other attacks

- IR failure never blocks compile: with `build_ir` patched to raise, compile returns `status blocked`, `ir_error RuntimeError: ir exploded`
  and an unchanged gate. HOLDS for failures inside `attach`'s try. Patching `attach` itself to raise does break `compile_intent`
  (the call site has no guard), but `attach` has a blanket `except Exception`, so that is only reachable by an import error or BaseException.
- Hostile compiler output (11 variants: 100k-char goal, NUL/RTL/emoji goal, empty and NaN/inf/negative readings, no steps, 400-step chain,
  NaN and string confidences, smuggling success criteria): `compile_intent` returned a record with an IR every time, no raise.
  A 1500-step chain compiled in 0.01 s (status blocked because no folder was authorized; I did not verify the step count survived validation,
  IR was 4.7 KB, so treat this as a speed check only).
- Concurrency: UNTESTED. Threaded saves fail on SQLite thread affinity in this harness (`KeyError: unknown user u` from the worker thread), and a
  two-process test was not written. By reading, `_save` is a whole-log read-modify-write (pre-existing), so two writers can lose one
  another's `ir_trace`; `plan_lock` serializes execute only per plan.
- Compile of a pre-hook record where `context_items` is set but `context_kinds` absent: `_context_for` falls back to the store, and a deleted
  item yields kind None without error. A hand-built record with a project and no workspace gave `ir_error C1 ... IR says blocked, the stored gate
  says approval` (my fixture mismatch; the failure was contained as designed).
