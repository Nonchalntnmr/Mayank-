# 05 Planning, interruption and recovery (Agent 05)

Base: `omega/integrate` = origin/main 10b6d73. Phase 1 (recon and design). Nothing in the repo was changed except this file.
Reproducers (offline, test doubles only, no model, fresh `PCIM_HOME` per world) live in `/private/tmp/claude-501/omega/a05/`:
`common.py`, `scen.py` (child-process scenarios), `run_all.py` (driver). Re-run with
`PYTHONPATH=src PCIM_EMBEDDER=hashing-512 python /private/tmp/claude-501/omega/a05/run_all.py R1 ... R9`.
Process death is a real `SIGKILL` (executor or adapter test double kills its own process); Ctrl-C is a real `SIGINT` sent by the driver.

## 1. What exists (three separate execution engines)

| Engine | Entry | Durable state | Liveness / stop |
|---|---|---|---|
| Specialist runs | `run_service.py` (`start/advance/pause/resume/cancel/retry/resolve`), `orchestration.py` Coordinator | `run_state.py` encrypted snapshot, CAS revision, events, attempts ledger | non-blocking `flock` per project (`run_state.py:177-189`); no liveness probe; no cross-process stop |
| Plans | `plan_exec.py` (`ci execute`), spec from `intent_compiler` | plan record `steps_state` | `flock` per plan (`plan_exec.py:67-83`); `--cancel` needs the same lock |
| Goals | `goals.py` GoalRunner + `agent.py` | goal row, events table, checkpoints | worker `flock` + durable event table; `Agent.pause_check/cancel_check` before every model step (`agent.py:616-627`, `goals.py:589-590`) |
| Background kernel jobs | `kernel/queue.py`, `kernel/runtime.py` | `queue` table | worker `flock`; `cancel` -> `cancelling`; stop `Event` per job (`queue.py:119-132, 434-451`); `recover()` requeues once, `--yes` jobs go to `interrupted` (`queue.py:145-169`) |

`planner.py` is NOT task planning: it is retrieval planning (the model names searches; CI runs them). `horizon/objective.py` only renders a compiled plan (`event()`, `pending_detail()`); it holds no state and no execution logic. Neither needs changes for this mission.

Goals and kernel/queue are the well-built paths (cross-process pause/cancel by durable event; Ctrl-C parks the goal: R9 confirmed). The specialist-run layer and plan executor are where the failures are.

## 2. Check matrix

| Check | Result | Evidence |
|---|---|---|
| Hierarchical decomposition | ABSENT. Flat list, max 32 items (`work_contracts.py:45-46`); `default_plan` is three fixed items regardless of goal (`work_contracts.py:75-82`). Plans carry `levels` (parallel-ready) but no parent/child. | code |
| Dependency resolution: cycles, missing deps | OK for cycle, self-dep, missing, duplicate ids (Kahn loop `work_contracts.py:64-71`). Defects: F8 below. | R4 |
| Adaptive replan on step failure | ABSENT. Failed/incomplete step halts the plan; dependents sit in `not_started`/`blocked`; run layer has only a manual bounded `retry` (`run_service.py:127-139`). | R7, code |
| Ctrl-C | goals: OK (R9). plan_exec: raw traceback, step left `in_progress` (becomes `interrupted` next run, safe) (R6b). run layer: raw traceback, run stays `running` with no worker (R3b). | R3b R6b R9 |
| Stop events / cancel across processes | goals and kernel: OK. run layer and plan: cancel is REFUSED while a worker runs (F4). | R3 R6 |
| Resume after SIGKILL | run layer: dead end (F3). plan: safe, step `interrupted`, `--retry` explicit (OK). goals: resumes, but repeats a write (F1/F2). | R1 R5 R8 |
| Idempotency of side effects | Approved write is NOT repeated in run layer and plan layer (R1, R5: one task, one write, second approve refused with `TaskStateError`). Autonomous write whose receipt was lost IS repeated by the resumed model (F2), and its effect is unrecorded (F1). | R1 R5 R8 |
| Approval gates survive restart | OK. Awaiting-approval task stays in the DB, plan step `waiting` keeps `pending`, approving in a fresh process works exactly once (R5), approval TTL still enforced (`tasks.py:178-188`). | R5 |

## 3. Confirmed failures

Each says what the reproducer did and what happened.

### F1. A write that landed before a crash has no receipt, and its undo backup is lost (HIGH)
`TaskQueue._execute_task` marks the task `running` (`tasks.py:391`), runs the executor, and only afterwards seals the result (`tasks.py:433`). A SIGKILL in between leaves the file changed and the task `running` forever with `result=None` (no `sha256_after`, no `backup`, so `undo` is impossible, and `Coordinator.evidence` cannot attribute the artifact). `TaskQueue.recover()` is only called from `api.py:457`; the CLI, `RunService`, `plan_exec` and `GoalRunner` never call it for non-test tasks (`grep recover`: goals only calls `recover_project_tests`, `goals.py:587`).
- R1: `KillAfterWrite` executor, autonomy grant, run advance, rc=-9. After restart: file `a.txt` contains `v1`, task `write_file` status `running`, attempt `running`. It stays `running` after the run is cancelled (`tasks_final` in R1).
- R8: same crash through a goal. Before resume: task `running`, file present.

### F2. A resumed goal repeats the write the model never saw (HIGH for non-idempotent edits)
R8: resume ran a second `write_file` (new `tool_use_id`, so `_record_proposal` dedupe at `tasks.py:~137` does not fire). Final task list: `write_file running` (the crashed one, never reconciled) plus `write_file succeeded`. `_resume_message` reports only `verify()` output, which counts `succeeded` writes only (`goals.py:371-397, 542-548`), so the model is told "files changed: none". For `old/new` edits or appends the second write changes the file again or fails; for full-content writes it only happens to be idempotent. Same hole exists in `Agent._run`: the assistant tool_use message is appended in memory (`agent.py:570`) but the session is saved only after the round's tool results (`agent.py:612-613`), so a crash mid-round loses the round's identity.

### F3. Run layer has terminal-looking dead ends; recovery code exists but is never wired (HIGH)
- R1 after restart: `advance` flips `running` to `interrupted` (`orchestration.py:197-205`). Then `resume` -> "only a paused run can resume", `retry` -> "only an incomplete work item can be retried", `advance` is a no-op (`orchestration.py:195-196`), `start` is refused ("project already has an unfinished run", `run_service.py:56-59`). Only `cancel` works, and cancel rewrites the attempt and work to `cancelled` with `evidence_of_write_kept: false` although `a.txt` is on disk (R1 `cancel`).
- `RunStateStore.reconcile` (`run_state.py:296-308`) and `record_attempt` are never called by any product code (`grep reconcile`: tests only). So `escalated` status is unreachable and the "reconcile tool receipts" the error message promises does not exist.
- R2: a run set `blocked` (no authorised model, `orchestration.py:221-224`, or no ready item, `:210-214`) can never be unblocked: `advance` ignores any status except queued/running, `resume` needs `paused`, `retry` needs `incomplete`. Even after the person fixes the permission, only cancel remains.
- `pause` then `resume` on an `interrupted` run succeeds and restores `interrupted` (R1 `pause_resume: ok`): a no-op loop that looks like progress.

### F4. Cancel and pause cannot reach a running worker in another process (HIGH)
- R3: `RunService.cancel` from a second process while `advance` holds the project lock: `LeaseConflict: project worker already active` (`run_state.py:187-189`). The cancel is lost, not queued.
- R6: `px.execute(..., cancel=True)` from a second process: `ExecError: this plan is being run or resolved in another process` (`plan_exec.py:78-79`).
- Neither worker polls any stop signal: `Coordinator.advance` never sets `agent.pause_check/cancel_check`, and `plan_exec` never does either. Only `ci halt` (global Stop-all) works across processes. Goals have the right design (`goals.py:253-300, 589-590`).

### F5. Ctrl-C leaves a lying status (MEDIUM)
- R3b: SIGINT during `advance` is a `KeyboardInterrupt` (BaseException), skips `except Exception` (`orchestration.py:254`). Process dies with a traceback. State: run `running`, attempt `running`, work `running`, project lock free: the status claims a live worker that does not exist. Goals avoid this with `shown_status` (`goals.py:345-347`); runs have no equivalent. (No data loss: next `advance` converts to `interrupted`, i.e. into F3.)
- R6b: SIGINT during `ci execute`: traceback; step `in_progress`, plan `executing`; next run reports `interrupted` correctly (safe) but the plan shows `executing` meanwhile.

### F6. A plan step is `done` having done nothing (MEDIUM, correctness of "done")
R5 (rerun leg): step `s2` ("write b.txt", kind `write`) ended `done` after the model replied with plain text and made no tool call; `b.txt` does not exist; the plan outcome was `done`. Step-mode verdict `_task_verdict` calls `_analyze_tasks(tasks)` with `require_change=False` (`plan_exec.py:178-181`; callers at the `turn.tasks` verdict and the waiting-resume verdict). Contract mode does require a change (`plan_exec.py:453`), so the two modes disagree.

### F7. No adaptive replanning (MEDIUM, capability gap)
R7: a write outside the jail is denied, step `s1` -> `incomplete`, plan `incomplete`, `s2` never starts, nothing proposes a repair. Run layer: after `max_attempts_per_work` (2) the item is permanently stuck (`run_service.py:135-136`) and dependents stay `queued` forever.

### F8. Work-graph validation gaps (LOW)
R4: `depends_on=None`, `artifacts=None` raise `TypeError` (`work_contracts.py:49,56`), an unknown key raises `TypeError` from `WorkItem(**...)`: not `ValueError`, so API callers get 500 not 422 (`api.py:460-472` maps only ValueError). `depends_on=["a","a"]` is accepted. Self-dependency, cycle and missing share one message ("unknown dependency or dependency cycle") with no id or path. Cycles, missing, duplicate id and >32 items are correctly rejected.

### Not reproduced, recorded as risks
- `TaskQueue.recover()` marks every `running` row `interrupted` regardless of whether its process is alive (`tasks.py:233-235`). `_execute_task` tolerates it (`tasks.py:431-433` overwrites `interrupted`), but a run's own evidence meanwhile reads "interrupted".
- A task `approved` whose process dies before `running` is never executed and only expires at the TTL (`tasks.py:243-246`): safe (no replay), but the run waits silently.
- Kernel queue: a worker killed after the run ended but before `_end` re-runs a non-`--yes` job (documented, `queue.py:~38-41`); acceptable only because such jobs cannot act on the world.

## 4. Fix design, acceptance tests, file ownership

Ownership principle: one agent edits each file. Files marked SHARED are likely touched by other omega agents; coordinate through the integrator before editing.

### Fix A (F1, F2): write-ahead intent plus reconciliation of running write tasks
1. `tools.py` (Executor write path): compute `sha256_before`, `sha256_intended`, `created`, `backup` BEFORE replacing the file and hand them to an `on_intent` callback; replace the file atomically.
2. `tasks.py`: `_execute_task` passes `on_intent` that seals an `{"intent": ...}` into `result_ct` of the `running` row. New `TaskQueue.reconcile_running(uid, project_id)`: for each `running` row with intent and tool `write_file`: disk sha == `sha256_intended` -> `succeeded`, reason `reconciled after crash`, result rebuilt (`sha256_after`, `created`, `backup`); disk sha == `sha256_before` -> `interrupted` (effect did not land); anything else -> `interrupted`, reason `file changed by something else; outcome unknown`. Never re-executes. Must only be called while holding the project lock (RunService) or worker lock (GoalRunner) so a live worker is not mislabelled; `recover()` keeps its API-startup role and calls the same function.
3. `goals.py`: call `reconcile_running` at the top of `_run_locked` when `incoming == "running"` (next to `goals.py:586-591`), and add an "actions that were interrupted" line to `_resume_message` and the same-session continue text, listing tool and path for `interrupted` tasks.
4. `agent.py` (SHARED, small): in `_run`, persist the assistant message and the set of `tool_use` ids with `st["inflight"]` BEFORE the first `propose` of a round (`agent.py:570-597`); on `send`/resume, if `inflight` is set, fill missing results from `queue` rows keyed by `(session_id, tool_use_id)` (dedupe already exists, `tasks.py` `_record_proposal`) instead of asking the model again.
5. `orchestration.py`: call `reconcile_running` before `advance` converts `running` attempts (see Fix B).

Acceptance (new `tests/test_crash_effects.py`, real SIGKILL via subprocess like `tests/test_alter_review.py:87`):
- test_killed_after_write_is_reconciled_not_repeated (proposed name): R1/R8 setup; after restart the write task is `succeeded` with `sha256_after` matching disk and an undo that restores the original; exactly one `write_file` task exists after goal resume with a model script that would re-write; resume text names the file.
- test_killed_before_write_is_interrupted (proposed name): kill inside `on_intent`; task becomes `interrupted`, file unchanged.
- test_file_changed_by_other_is_unknown (proposed name): foreign edit after crash -> `interrupted`, reason mentions unknown.
- test_live_worker_not_mislabelled (proposed name): `reconcile_running` refuses without the lock / does nothing for a lock-held project.
- Tests for `inflight`: crash after propose, before session save; resumed session contains the real tool result and the adapter is not asked to repeat it.
Files: `src/pcim/tools.py`, `src/pcim/tasks.py` (SHARED with executor/sandbox owners), `src/pcim/goals.py`, `src/pcim/agent.py` (SHARED), `tests/test_crash_effects.py`.

### Fix B (F3, F5): wire recovery into the run layer, honest status, no dead ends
1. `run_state.py`: add `is_live(uid, pid)` (LOCK_SH probe, like `goals.py:334-343`); make `reconcile` take a decision and be callable by the service; keep CAS and immutability.
2. `run_service.py`: `get/list` add `shown_status` (`interrupted` when `running` and not live). New `reconcile(uid, pid, rid, decision)` where decision is `accept_receipts` or `retry`: runs `reconcile_running` on the attempt's session tasks, rebuilds `attempt['evidence']` via `Coordinator.evidence`, then sets work item to `succeeded` (evidence ok), `incomplete` (retryable through the existing `retry`, new attempt id, same `action_key` semantic preserved by `record_attempt`) or `escalated`. `retry` accepts work items in `interrupted/escalated` only through `reconcile`. `cancel` computes evidence for any attempt that wrote before relabelling, so cancelled runs still list the writes (`artifacts_left_on_disk`). `pause`/`resume` refuse `interrupted/escalated/blocked`.
3. `orchestration.py`: `advance` accepts `blocked` (re-evaluate readiness and route; becomes `queued`/`blocked` with a fresh reason event); catch `KeyboardInterrupt` around the turn: mark attempt and work `interrupted`, run `paused` with reason "interrupted by you (Ctrl-C)", save, re-raise.
4. `plan_exec.py` (`_execute`, `_execute_contract`): catch `KeyboardInterrupt` around `agent.send`; record the step (or contract) `interrupted`, plan status `interrupted`, `_save`, then re-raise.
5. CLI/API surface for `reconcile`: `alter.py` `runs` subcommand and `api.py` route, handled by the owners of those files (SHARED); service contract is the deliverable.

Acceptance (new `tests/test_run_recovery.py`):
- test_sigkill_midattempt_run_recovers_without_replay (proposed name) (R1): after restart `reconcile` yields work `succeeded` or `incomplete` per evidence, project can `start` a new run after completion, adapter request count unchanged by recovery itself.
- test_blocked_run_unblocks_after_permission_restored (proposed name) (R2).
- test_pause_resume_refused_on_interrupted (proposed name).
- test_cancel_keeps_write_evidence (proposed name).
- test_sigint_during_advance_marks_run_interrupted_and_status_not_running (proposed name) (R3b), test_sigint_during_plan_step_records_interrupted (proposed name) (R6b), `shown_status` equals `interrupted` when the lock is free.
Files: `src/pcim/run_service.py`, `src/pcim/run_state.py`, `src/pcim/orchestration.py`, `src/pcim/plan_exec.py` (KeyboardInterrupt part), `tests/test_run_recovery.py`.

### Fix C (F4): durable stop requests for runs and plans
- Runs: `RunService.cancel/pause` first try the project lock; on `LeaseConflict` append a control event with a stable idempotency key (`run_state.append_event`, event kind `control.cancel|pause`, no lock needed) and return the run with `cancel_requested: true`. `Coordinator.advance` sets `agent.cancel_check/pause_check` to a cheap indexed query for unconsumed control events (same pattern as `goals.GoalStore.has_pending_event`, `goals.py:296-298`) and applies them at the safe points the agent already has (`agent.py:560-566, 616-627`). When no worker is alive, the next `advance/get` applies the pending request.
- Plans: `px.execute(cancel=True)` when `plan_lock` is busy writes `.plan-<id>.stop` beside the lock (same idea as `tasks.py:_stop_path`); the running executor sets `agent.cancel_check` to `Path.exists` of it and, after the turn stops, runs `_cancel` itself and removes the marker. Pending approvals are cancelled directly through `queue.cancel` (already cross-process safe).
Acceptance (extend `tests/test_run_recovery.py`, `tests/test_plan_exec.py`): R3 and R6 become: cancel returns without error, the slow model call finishes, no further model step runs (adapter request count stays 1), final status `cancelled`, pending tasks `cancelled`, session closed. Also a pause request is honoured and `resume` continues. Idempotent: two cancel requests produce one event.
Files: `src/pcim/run_service.py`, `src/pcim/run_state.py`, `src/pcim/orchestration.py`, `src/pcim/plan_exec.py`.

### Fix D (F6): a step is done only with step-appropriate evidence
`_task_verdict(tasks, step)` (`plan_exec.py:178`): kind `write` requires a succeeded `write_file` task (`require_change=True`); kind `run` requires a succeeded `run_tests` without reason; `read` requires no failures only. Pass the step at both call sites. Existing tests that script a read-only "done" for a write step must declare the right kind.
Acceptance (`tests/test_plan_exec.py`): test_write_step_with_no_write_is_incomplete (proposed name) (R5 rerun leg turns `s2` into `incomplete`, plan not `done`), test_run_step_requires_passing_tests (proposed name), test_read_step_unchanged (proposed name).
Files: `src/pcim/plan_exec.py`, `tests/test_plan_exec.py`.

### Fix E (F8): validation hardening
`validate_work`: wrap construction, coerce `TypeError` into `ValueError("work item N: ...")`; require `depends_on` and `artifacts` to be list/tuple of non-empty str (reject `None`, dict, duplicates); reject unknown keys with the key name; distinct messages for self-dependency, missing dependency (name it) and cycle (list the ids left after Kahn). Keep the 32-item bound and artifact path rules.
Acceptance (`tests/test_work_contracts.py`, new): one test per R4 row; error messages contain the offending id; API `POST` with such a payload yields 422.
Files: `src/pcim/work_contracts.py`, `tests/test_work_contracts.py`.

### Fix F (F7 and decomposition): bounded plan amendment, optional hierarchy
Design, no model call required in the core:
- `WorkItem.parent: str | None`; an item with children is a `group` (done when all children done, never dispatched itself). Depth <= 3, total items still <= 32, parent must exist, children inherit unmet `depends_on` of the parent.
- `RunService.amend(uid, pid, rid, ops)` with ops `add`, `replace` (only items with status `queued/incomplete/escalated`), `skip` (explicit waive; dependents then need `waive_dependency` consent recorded as an event). The merged graph goes through `validate_work`; completed items are immutable; each amendment is an event `run.amended` carrying the op list and the new graph hash; limits (`max_attempts`) are not reset. Amendment never grants permissions (`work_contracts.py:1` rule stays).
- Deterministic repair suggestions from evidence problems, `Coordinator.suggest_repair(run, work_id)`: "no successful tests after last write" -> add verifier item; "required artifacts missing" -> replace objective with the missing paths; "failed/denied task evidence" -> propose skip or approval request. A model-written repair (later, optional) must pass the same `amend` gate and the same approval as a person edit.
- `plan_exec`: on `incomplete/failed` expose `ci execute <plan> --amend` that recompiles only the failed step's subgraph through `intent_compiler.validate` (existing validator), marks the old step `superseded`, never re-runs `done` steps.
Acceptance (tests/test_run_amend.py (proposed name)): amend after failure continues with new item and dependents; done items immutable; cycle introduced by amend rejected; skip requires explicit waive; amendment survives SIGKILL/restart (event replayed); hierarchy: group done only when children done; depth 4 rejected.
Files: `src/pcim/work_contracts.py` (after Fix E, same owner), `src/pcim/run_service.py`, `src/pcim/orchestration.py`, `src/pcim/plan_exec.py`, tests/test_run_amend.py (proposed name).

### File ownership summary (proposed for the phase-2 worktree of Agent 05)
Own (edit): `run_service.py`, `run_state.py`, `orchestration.py`, `work_contracts.py`, `plan_exec.py`, `goals.py` (resume text and reconcile call only), `tasks.py` (`reconcile_running`, intent persistence), `tools.py` (write intent only), new tests `tests/test_crash_effects.py`, `tests/test_run_recovery.py`, tests/test_run_amend.py (proposed name), `tests/test_work_contracts.py`, additions to `tests/test_plan_exec.py`.
Coordinate (SHARED, minimal diff by me, merge via integrator): `agent.py` (inflight round), `api.py` (reconcile/amend routes, 422 mapping), `alter.py` (`runs reconcile`, `ci execute --amend`).
Do not touch: `kernel/queue.py`, `kernel/runtime.py` (reviewed, behaves as documented), `planner.py`, `horizon/objective.py`.

### Order and risk
1. Fix E and Fix D (small, independent). 2. Fix A (largest blast radius: executor and task state machine; guard with the existing `tests/test_task_transitions.py`, `tests/test_workspace.py`, `tests/test_project_writes_atomic.py`). 3. Fix B then C (depend on A's `reconcile_running`). 4. Fix F last.
Run only targeted tests: `tests/test_run_state.py tests/test_run_integration.py tests/test_plan_exec.py tests/test_task_transitions.py tests/test_alter_goals.py tests/test_kernel_queue.py` plus the new files.

## 5. Reproducer outcomes (summary)

| Id | Scenario | Result |
|---|---|---|
| R1 | run layer, SIGKILL after autonomous write | CONFIRMED F1, F3: task stuck `running`, no receipt, run dead-ends at `interrupted`, cancel drops write evidence; no duplicate write |
| R2 | run `blocked` then permission fixed | CONFIRMED F3: no way out except cancel |
| R3 | cancel from second process during advance | CONFIRMED F4 (`LeaseConflict`) |
| R3b | SIGINT during advance | CONFIRMED F5: status `running` with no worker |
| R4 | work-graph validation | cycle/self/missing/dup/33 items rejected; CONFIRMED F8 (`TypeError` x3, duplicate deps accepted) |
| R5 | plan: approve in new process then SIGKILL on model resume, restart | NOT a failure: write executed once, second approve refused, gate survived restart; CONFIRMED F6 on the rerun leg (`s2` done without a write) |
| R6 | plan `--cancel` from second process | CONFIRMED F4 (`ExecError`) |
| R6b | SIGINT during plan step | CONFIRMED F5 (traceback, safe `interrupted` next run) |
| R7 | step failure | CONFIRMED F7: halts, no replan |
| R8 | goal, SIGKILL after autonomous write, resume | CONFIRMED F1, F2: second write issued, first task still `running` |
| R9 | goal, Ctrl-C mid model call | NOT a failure: goal `paused`, resumable |
