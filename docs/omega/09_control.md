# 09 Control theory review: every closed loop in MAYANK

Scope: branch `omega/integrate` (10b6d73). All paths are under `src/pcim/` unless stated. Claims carry file:line.
Reproducers (offline, test doubles, no model, fresh `PCIM_HOME`) are in `/private/tmp/claude-501/omega/a09/`:
`repro_goals.py`, `repro_loops.py`, `repro_kernel_code.py`. Run:

    cd /private/tmp/claude-501/omega/a09
    PCIM_HOME=/private/tmp/claude-501/omega/a09/home PYTHONPATH=~/projects/alter-omega/src \
    PCIM_EMBEDDER=hashing-512 ~/projects/contextual-intelligence/.venv/bin/python \
    -m pytest -p no:cacheprovider -s -q repro_goals.py repro_loops.py repro_kernel_code.py

All 12 reproducer tests pass; a passing test here means the suspected behaviour was observed (assertions are written
to confirm the defect), except where marked "bound holds".

## 1. Summary

Most loops are well bounded: every retry loop reads a hard integer or wall-clock cap, and the two loops that act on
the world (plan execution, run service) never retry on their own. The weaknesses are in the **sensors**, not the
actuator caps. Nine findings, ordered by severity:

| # | Loop | Finding | Severity | Repro |
|---|---|---|---|---|
| P1 | goal | A reply that claims "fixed / done" with no file change ends the goal `done`; the unverified claim is computed and ignored | High (reward hacking) | R1 |
| P2 | plan_exec | A plan step is `done` with zero tool evidence, or after a write that no test ever ran | Medium | R2 |
| P3 | kernel bandit | An answer nothing could check (`unchecked`) is recorded as a failure, so the arm posterior learns cost and latency, not quality | Medium (proxy optimisation) | R5 |
| P4 | personalisation | `PersonalCI.feedback` is replayable: the same interaction can update the policy any number of times | Medium (manipulable) | R6 |
| P5 | run service | The run's wall-clock ceiling includes time spent waiting for the person; a late approval raises instead of resolving | Medium (liveness) | R7 |
| P6 | kernel budget | A per-agent dollar budget is compared with the whole run's spend | Low | K2 |
| P7 | goal | Turns that stop with no model step never count against `max_turns`; only the 30-minute window bounds them, and `checkpoints` grows every turn | Low (hardening) | R3 |
| P8 | goal | When any step is unpriced the dollar cap cannot fire; only `max_turns` stops the goal | Low | R4 |
| P9 | kernel | A transient model error is not retried by the scheduler and ends as `unverified` with an empty answer, not as a failure | Low | K4 |

Bounds that held under test: kernel repair loop (K3: 5 model calls for max_repairs=2), kernel recovery (K1), queue
crash loop (R8a: queued then failed after 2 attempts), queue starvation (R8b: bounded by AGE_S).

## 2. Loop by loop

Format per loop: state / sensor (trust) / actuator / setpoint / delay / failure modes / bounds in code.

### 2.1 Goal execution and replanning (goals.py, agent.py)

- **State**: `Goal.payload` (turns, nudges, session_costs, checkpoints, verification, status), saved every turn
  (goals.py:572-675, `_checkpoint` 706-720).
- **Sensor**: task records, via `verify_tasks` (goals.py:352-396): verified means a `run_tests` that started after the
  last `write_file` finished and passed. Trust: high for "tests passed after last write"; it does not check that the
  tests are meaningful (the agent may have written them), and an exit-0 run counts. Secondary sensor: the agent's own
  `Outcome:` line, which can only withhold done (goals.py:114-120, used 735-745). The reply text is also scanned for
  done-claims (`_CLAIMS_DONE`, terminal.py:906-907) but only for display (terminal.py:932, twin_do.py:102).
- **Actuator**: next message to the same agent (nudge "Run the tests...", goals.py:772-776), a steer, a new session, or
  stop (`_finish`/`_park`).
- **Setpoint**: `verdict == "verified"`, or `unchanged` plus no open question (goals.py:757-770).
- **Delay**: one model turn (up to 8 rounds, 900 s: agent.py:59, 76) plus human approval time (goal parks at
  `waiting_approval`, goals.py:722-724).
- **Failure modes**:
  - Reward hacking: P1. `unchanged` + done-claim is `done` (goals.py:770); `claim_unverified` is true in that case
    (goals.py:396) and nothing reads it. Also an agent-authored test that asserts nothing passes the sensor (not
    reproduced; the sensor has no test-quality check).
  - Oscillation: none found. Nudges are consumed monotonically (`nudges` never reset, goals.py:772).
  - Unbounded retry: P7. A turn with `usage.steps == 0` does not increment `turns` (goals.py:656-657), and
    `_after` returns None for "a per-turn limit: continue in the same session" (goals.py:737-738).
  - Blind cost cap: P8.
  - Starvation: none.
- **Bounds**: `max_turns=6`, `max_cost_usd=5.0`, `window_s=1800` (goals.py:95); nudges `MAX_NUDGES=2` (goals.py:96,
  772); `_send` retries a provider error once with a 3 s sleep (goals.py:676-704); per-turn limits 8 rounds, 40 tool
  calls, 900 s, $2, 1M input tokens (agent.py:66-78, checked each round at 616-632); a turn may not outlive the window
  (goals.py:649); pause and cancel are polled before every model step (agent.py:622, 567) and at every loop top
  (goals.py:603-612); one worker per goal by file lock (goals.py:317-330, `worker_lock`; taken at 488).
  Worst-case spend: the dollar cap is read between turns (goals.py:626), so a goal can overshoot by one turn's cap ($2).

### 2.2 Plan execution (plan_exec.py, horizon/objective.py)

- **State**: per-step status in the plan record (`steps_state`), with a documented state machine (plan_exec.py:8-27).
- **Sensor**: `_analyze_tasks` over the step's task records (plan_exec.py:138-175). Trust: medium. The step verdict is
  `_task_verdict`, which returns only `achieved = not problems` (plan_exec.py:178-181) and ignores `evidence_ok` and
  `tests_after_write`. P2. The contract-mode path does use `evidence_ok` (plan_exec.py:424-439, 537), so the two modes
  hold different standards.
- **Actuator**: one `agent.send` per step (plan_exec.py:362); nothing else. No automatic retry: `--retry STEP` is the
  person's act (plan_exec.py:24-25, 273-275).
- **Setpoint**: every outcome met (plan_exec.py:207-225, 395-403).
- **Delay**: a full agent turn per step; human approvals park the plan (plan_exec.py:375-378).
- **Failure modes**: P2 (false done: no tasks at all, or a write with no test); oscillation and retry: none, because
  retry is manual; `in_progress` found at next run becomes `interrupted` and is never replayed (plan_exec.py:312-315).
- **Bounds**: single run lock per plan (plan_exec.py:67-83, `plan_lock`), halt check before each step (plan_exec.py:348), steps run
  sequentially, a non-done step stops the plan (plan_exec.py:316-318).
- `horizon/objective.py` is not a loop: `is_ambition` is a pure classifier (objective.py:38-47) and `event` renders a
  record (objective.py:61-90). `planner.py` is a one-shot call whose failure returns None and falls back to
  unplanned retrieval (planner.py:57-73); no loop.

### 2.3 Run service and run state (run_service.py, run_state.py, orchestration.py)

The best-bounded loop in the repository.

- **State**: a run snapshot with `revision`, `attempts`, `usage` (run_service.py:41-56; run_state.py:116-151 compare and
  swap on `revision`, immutable terminal attempts, idempotent action keys).
- **Sensor**: `Coordinator.evidence` (orchestration.py:87-117): artifact sha256 equals the file on disk, a confined test
  receipt after the last write, and the passing files equal the current files. Trust: high; it is the strongest
  sensor in the code base.
- **Actuator**: `advance` runs at most one attempt (run_service.py:2-3, orchestration.py:194-261); `retry` re-queues one
  incomplete work item by deliberate call.
- **Setpoint**: every work item `succeeded` with receipts.
- **Delay**: one attempt; approvals park the run (`awaiting_approval`).
- **Failure modes**: P5 (clock includes human latency). Replay after a crash is refused: running attempts become
  `interrupted` (orchestration.py:197-205). There is no dollar ceiling in `RunLimits` (work_contracts.py:12-18); cost
  is bounded only through `agent.limits.max_cost_usd=2.0` per turn times at most `max_attempts=6`.
- **Bounds**: `max_attempts=6`, `max_attempts_per_work=2`, `max_model_steps=48`, `max_tool_calls=120`,
  `max_seconds=900` (work_contracts.py:13-17), enforced by `remaining`/`limits` (orchestration.py:19-24, 122-129),
  attempt ceiling in `retry` (run_service.py:134-136) and `advance` (orchestration.py:206-209); one project lock
  (run_state.py:171-192). `steer` appends to `run['steers']` without a length cap (run_service.py:85-89; minor).

### 2.4 Kernel recovery (kernel/runtime.py, kernel/agents.py, kernel/core.py)

- **State**: `RunContext.state`, `calls`, `spent` (runtime.py:110-130).
- **Sensor**: `verify()` (agents.py:1348-1398). `ok` means an independent check; an answer nothing could check is
  `unchecked`, deliberately not `ok` (agents.py:1397). Trust: high for solved math, tested code, cited quotes
  (agents.py:1203-1223, 1122-1153); low and honestly labelled for free text. The done-claim check lives in the
  `ci do`/goal layer, see 2.1; the kernel's equivalent is the `status` ladder in `_finish` (runtime.py:487-540), which
  says "Not done" for failure (runtime.py:511-512) and demotes a stopped run (runtime.py:524-531).
- **Actuator**: Recovery agent (agents.py:866-905): another model arm, local solver, parts; code repair (agents.py:906-949),
  rewrite (951-981), requote (984-1011), referee.
- **Setpoint**: re-verification passes (`ok`, `tested`, `checked`, `grounded`).
- **Delay**: serial model calls inside one agent, each up to its node timeout.
- **Failure modes**: oscillation, none: a repair that restates the same code stops the loop (agents.py:917-920).
  Reward hacking: a revised answer replaces the original when `improved` even though not `ok` (runtime.py:489-492);
  its status is derived from its own verification (runtime.py:520-534), so it cannot read as verified. P6 and P9.
  Scheduler retry is the node-level retry (core.py:533-551): it fires only on an exception, a timeout or
  `Result(False)`; model agents return `Result(True)` with an empty answer, so P9.
- **Bounds**: `max_recoveries=2`, `max_repairs=2`, `rewrite_versions=3` (runtime.py:32-34); Recovery budget
  `seconds=480, model_calls=3, usd=2.0, retries=0` (agents.py:874); per-agent call count and dollars checked before each
  call (runtime.py:197-203, 209-214); cache hits are free (runtime.py:188-192); timeout per node via the scheduler
  (core.py:533-551, 554-566); stop event checked before each model call (runtime.py:179-181) and each agent
  (runtime.py:471-474); an abandoned attempt cannot write, emit or ask (runtime.py:140, 173, 185). K3 showed 5 model calls
  (write, tests, 2 repairs, referee) for a writer that never converges.

### 2.5 Routing feedback (kernel/core.py, kernel/decide.py, Learning agent)

- **State**: Beta(a, b) per (class, arm), Welford latency, mean cost (core.py:233-253).
- **Sensor**: `ver["ok"]` of the first answer (agents.py:1448, plus 1453-1475 for cite/compose/program). Trust: depends
  on class. Fine where `verify` can check; P3 where it cannot.
- **Actuator**: Thompson sampling `choose_arm` (decide.py:53-62): score = p*reward - cost - time, with sampled p.
- **Setpoint**: expected verified success net of dollars and seconds (decide.py:20-30).
- **Delay**: one run; posterior is read at the next run's Routing.
- **Failure modes**:
  - P3 proxy optimisation. `verify` returns `ok=False, unchecked=True` for any model answer without a numeric or
    constraint check (agents.py:1370-1398), and Learning passes `bool(ver["ok"])` as the success bit
    (agents.py:1448), so `b += 1` for every free-text answer. R5: with a good expensive arm (true quality 0.95) and a bad
    cheap arm (0.30), after 300 runs both posteriors sit below 0.03 and the cheap arm took 266 of 300 picks.
  - No forgetting: counts only grow (core.py:241-253), so exploration decays toward lock-in and a model update at the
    vendor is learned slowly. Design weakness, not reproduced.
  - Backup arms are never credited: a recovery arm that succeeds gets no update (only `route["arm"]` is credited,
    agents.py:1448).
  - Calibration refit is guarded by a held-out Brier test (agents.py:1498-1519): the one self-modifying step with a
    proper gate.
- **Bounds**: no explicit exploration floor or cap; `optimize` runs only after 20 forecasts (agents.py:1498).
- The tier router (routing.py, routing_learned.py) is an offline-trained classifier, not an online loop: no feedback.

### 2.6 Personalisation and twin (engine.py, learning.py, assist.py, twin.py, twin_do.py)

- **State**: Bayesian linear policy `P, b` per user, plus an assist-mode Beta bandit and `growth_tasks`.
- **Sensor**: `reward_from_signals` (feedback.py:25-56): `task_success` overrides; otherwise rating or thumbs minus
  correction penalties. Trust: low to medium; explicit approval is the signal the module itself calls the weakest
  (twin.py:25-26).
- **Actuator**: `ContinualLearner.update` (learning.py:92-106) changes which memory items are packed
  (engine.py:337); `AssistPolicy.update` changes the mode bandit (assist.py:82-85); the twin proposes growth goals, which
  take effect only with `--apply` (twin.py:394-401, 495-507).
- **Setpoint**: higher reward on selected context, and the person's stated goals.
- **Delay**: next ask (policy) and next weekly review (twin); the twin loop is open until the person applies.
- **Failure modes**: P4, `feedback` calls `learner.update` on every call and `set_feedback` merely overwrites the stored
  reward (engine.py:465-467; store.py:721-730): R6, 50 identical calls give `n_updates == 50`. Selection is greedy
  (`greedy=True`, learning.py:64) so the policy learns only from items it chose (exposure bias), and `forgetting=1.0`
  means no drift tracking by default; both are documented trade-offs (learning.py:20-24) and not reproduced. The growth
  ratchet: `apply` only adds growth tasks (twin.py:499-507), so a task type stays in LEARN mode until the person edits
  it; human-gated, low risk.
- **Bounds**: versioned snapshots with rollback (learning.py:92-125), influence caps and a non-inferiority gate for
  shared priors (learning.py:12-25, 52-60); twin never applies without consent (twin.py:495-507); `twin_do` is opt-in and
  counts only (twin_do.py:1-30).

### 2.7 Background queue (kernel/queue.py, tasks.py)

- **State**: a `queue` row: status, attempts, run id (queue.py:54-56).
- **Sensor**: the worker's file lock for liveness (queue.py:252-290), no timestamps; the run's own status as outcome
  (queue.py:379-395).
- **Actuator**: claim, run, end, notify (queue.py:212-233, 423-475); `recover` re-queues once (queue.py:145-168).
- **Setpoint**: the queue is empty.
- **Delay**: shortest-expected-first among model jobs; a job that waited 120 s goes first (queue.py:202-209).
- **Failure modes**: crash loop: bounded (R8a: `queued` then `failed` after 2 attempts); acting jobs (`--yes`) are never
  replayed (queue.py:155-157); starvation: bounded by `AGE_S` (R8b: young long job lost three picks to short jobs, an
  aged one won); only a manual `retry` resets attempts (queue.py:135-142). Worker outer loop exits when `pending()` is 0
  (queue.py:473). A job's own run is bounded by the kernel's node timeouts (2.4), though a running job cannot be
  killed mid model call, as documented (queue.py:35-36, 119-132).
- **tasks.py** (the governed-action queue): approval expires at `approval_ttl_s=3600` (tasks.py:9, 78-81, 182);
  `recover` marks `running` as `interrupted` and never reruns (tasks.py:228-245); `cancel`/`halt` stop work
  (tasks.py:198-226). No automatic retry anywhere.

## 3. Confirmed problems, fixes and acceptance tests

### P1. Goal ends `done` on a done-claim with no change (goals.py:757-770)
Evidence R1: calc.py untouched, reply "Fixed it. All tests pass. Done.", result `status=done`,
`reason='answered; no file was changed'`, `claims_done=True`, `claim_unverified=True`.
Fix: in `_after`, in the `verdict == "unchanged"` branch, before `_finish(g, "done", ...)`, if
`v["claim_unverified"]` and `outcome_said != "reached"`, call `_park(g, "waiting_answer", "the reply says the work is
done, but no file changed")`. Keep a pure answer (no claim words) as `done`. Tighten `_CLAIMS_DONE` false positives
by requiring the goal text to be change-shaped or the claim to be in the last paragraph.
Acceptance (extend `tests/test_goal_honest_done.py`): script `[{"text": "Fixed it. All tests pass. Done."}]` ends
`waiting_answer`; script `[{"text": "The function adds two numbers."}]` still ends `done`; `[W(), RUN(), {"text":
"Done.\nOutcome: reached"}]` still ends `done`.

### P2. Plan step `done` without evidence (plan_exec.py:178-181, 340, 383)
Evidence R2: `_task_verdict([])` and `_task_verdict([write_file])` both return `(True, [])`; `evidence_ok` is False for the
write case.
Fix: `_task_verdict` returns `info["achieved"] and (info["evidence_ok"] or not wrote)`, and for steps whose `kind`
changes files passes `require_change=True`. Align docstring (plan_exec.py:11-12) with the rule.
Acceptance (`tests/test_plan_exec.py`): a step whose session ran no tool is `incomplete` with the problem "no file was
changed, though the plan changes files"; a step with a write and no later passing test is `incomplete`; write plus later
pass is `done`; a read-only research step with no writes stays `done`.

### P3. Bandit reward treats `unchecked` as failure (agents.py:1448-1475, verify 1397, core.py:241-253)
Evidence R5 (numbers above).
Fix: in Learning, skip `update_arm` when `ver.get("unchecked") and not ver.get("failed")` (record latency and cost
only, leave a, b alone); add optional discount `a = 1 + g*(a-1)`, `b = 1 + g*(b-1)` on each update with `g = 0.98`.
Acceptance: R5 variant, 300 unchecked runs leave every arm at `a == b == 1`; a verifiable class (`ok` true 90 percent)
still moves `p_mean` above 0.8 within 50 runs; after a regime flip (success 0.9 to 0.2) the posterior mean crosses
0.5 within 60 runs.

### P4. Feedback replay (engine.py:460-470, store.py:721-730)
Evidence R6 (50 calls, 50 updates).
Fix: read `rec["reward"]` first; if feedback already exists, either reject (`ValueError("feedback already recorded")`)
or apply only the reward difference by subtracting the old contribution; same for `ap.update`.
Acceptance: calling `feedback` twice with the same interaction leaves `n_updates == 1`; a changed second call is
rejected or yields exactly one net update; the audit log has one `feedback` event per interaction.

### P5. Run clock counts approval wait (orchestration.py:19-24, 122-125; run_service.py:180)
Evidence R7: after 16 idle minutes `remaining().seconds == -60.0` and `Coordinator.limits` raises `RuntimeError("run
resource ceiling reached")`. In `RunService.resolve` that call (run_service.py:180) sits before the `try`, so the
exception escapes with the task still `awaiting_approval`; the person can then only cancel, and the task expires at
3600 s (tasks.py:182). Inferred from reading plus R7; the full `resolve` path was not driven end to end.
Fix: compute `seconds` as the sum of attempt active durations (attempt `started_at` to `finished_at`, excluding the
`awaiting_approval` interval), and make `resolve` catch the ceiling and move the run to `exhausted` with an event.
Acceptance: a run created 16 minutes ago whose only attempt ran 30 s has `remaining.seconds > 800`; resolving an
approval after a long wait either proceeds or returns an `exhausted` run, never an unhandled exception.

### P6. Per-agent dollar budget compares run-wide spend (runtime.py:200, 212, 233)
Evidence K2: with 0 calls by the agent and `ctx.spent = 0.60`, an agent with `usd=0.30` is refused ("has used its
budget (0 calls, $0.60)") and the model is never called.
Fix: keep `self.spent_by[name]` and compare that; keep `self.spent` as the run total for reporting and an optional
run-level cap.
Acceptance: K2 returns text; an agent that itself spends past its `usd` is refused on its next call.

### P7. Zero-step turns escape `max_turns`, and checkpoints grow (goals.py:654-660, 706-720)
Evidence R3 (stub agent returning `stopped`, `steps=0`): 128 sends in 3 s, `turns=0`, 128 checkpoints saved, stopped
only by the window. Real triggers are narrow (context change, pause), so this is hardening.
Fix: add `payload["idle_turns"]`, increment on a stopped turn with no steps, stop with "no progress" after 5
consecutive; cap `checkpoints` at the last 50.
Acceptance: R3 ends with at most 6 sends and a `stopped` or `paused` reason naming no progress; `len(checkpoints) <= 50`.

### P8. Dollar cap blind when a step is unpriced (goals.py:564-570; agent.py:642-646)
Evidence R4: `max_cost_usd=0.01`, `cost_unknown=True`, the goal ran all 6 turns and ended on "turn limit (6)".
Fix: when `cost_unknown`, use a stricter turn cap (say half of `max_turns`) or require an explicit
`--allow-unpriced`, and say so in the stop reason.
Acceptance: R4 stops after at most 3 turns with a reason containing "cost unknown".

### P9. Transient model error leaves an empty "unverified" answer (agents.py model agents; runtime.py:487-540)
Evidence K4: first call returns an error, one model call total, no `agent.retry` event, `status=unverified`,
`answer=''`.
Fix: in `_finish`, treat an empty answer from a model source as `failed` ("Not done: the model returned an error: ...")
and let Recovery retry the same arm when it is the only one.
Acceptance: K4 ends `failed` with the error text in the answer, or succeeds on a second call.

## 4. Open observations (no reproducer, not scored)

- Cache key is the instruction only (agents.py:1426, `cache_days=7`): a verified answer is replayed for a week even if
  the files or memory it depended on changed. A sensor-staleness risk.
- Test-quality gap in goals (2.1): a self-written vacuous test satisfies `verify_tasks`.
- `RunLimits` has no dollar field (2.3).
- Backup arms are never credited (2.5).
