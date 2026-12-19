# 18. Reliability review of omega/planning crash safety

Reviewer: Agent 18. Target: branch omega/planning (99f3f56..e55b70b on 10b6d73), worktree read-only.
Method: my own harness, real child processes, real SIGKILL and SIGINT, fault injection by monkeypatch in the child.
No model calls (mock adapter). Fresh PCIM_HOME per scenario. Nothing in the worktree or ~/.pcim was touched.
All files are in /private/tmp/claude-501/omega/a18/: `lib.py`, `child.py` (scenarios), and drivers `a1.py` to `a9.py`.
Run any driver with `~/projects/contextual-intelligence/.venv/bin/python aN.py` from that directory.
Output blocks below are copied from those runs.

Property under test: an approved write is never repeated or lost, and the record never claims what the disk contradicts.

## Verdict table

| # | Attack | Verdict |
|---|--------|---------|
| 1 | SIGKILL before the write-ahead record | HOLDS |
| 2 | SIGKILL after the record, before the write | HOLDS (leaves an orphan temp file) |
| 3 | SIGKILL mid-write (400 KB, half written and fsynced) | HOLDS for the record, BROKEN for disk (orphan temp) |
| 4 | SIGKILL after write, before task update | HOLDS |
| 5 | SIGKILL during reconcile (before and after the row move) | HOLDS |
| 6 | Reconcile twice | HOLDS |
| 7 | Two processes resuming the same run | HOLDS |
| 8 | Stop request during reconcile | HOLDS with a caveat (request is invisible and applies only at the next advance) |
| 9 | Person edits the target between crash and resume | HOLDS |
| 10 | Read-only directory, disk full (ENOSPC) | HOLDS |
| 11 | Undo after reconcile | HOLDS |
| 12 | Stop request timestamped in the future | HOLDS (requests carry no timestamp) |
| 13 | recover() in a second process while a worker is live, then the worker dies | BROKEN |
| 14 | SIGINT inside a write | BROKEN (partial) |
| 15 | Interactive chat session crash (no run, no goal) | BROKEN |
| 16 | Run clock after a crash and under clock skew | BROKEN |

## BROKEN findings

### B1. A server start can erase a live write's intent, so a landed write is recorded as "not changed" and cannot be undone (attack 13)
Reproducer: `/private/tmp/claude-501/omega/a18/a4.py`.
Cause: `TaskQueue.recover()` (called by api.py at startup, with no worker lock) calls `reconcile_running` for every user. A live worker in another process owns a `running` write. If the file has not been replaced yet, reconcile sees the old hash and moves the row to `interrupted`, and `_move` writes `result_ct=None`, which destroys the intent. The worker's own finish can still repair this if it survives (`_move` accepts `interrupted`, and I saw it heal in `a3.py`). If the worker dies between the replace and its finish, the repair never happens.
Output:
```
 C recover(): TASKS [('write_file', 'interrupted', 'a.txt')]
 A rc: -9
 disk: [('a.txt', 'v1\n')]
 advance: ADV interrupted interrupted | TASKS [('write_file', 'interrupted', 'a.txt')]
 reconcile: EXC ValueError the evidence has problems or unknown outcomes; use decision=retry
 undo: UNDO_EXC TaskStateError only a successful, not-yet-undone write can be undone
```
Result: the file is on disk, the record says `interrupted` with the reason "process stopped before the file was changed", there is no backup, and undo is refused. This is the original failure (a write survives a kill with no undo backup) reached through a different door, and `retry` would repeat the write. The docstring says the caller must hold the worker lock, and `recover()` does not.
Fix direction: in `recover()`, skip projects whose worker lock is held (`RunStateStore.is_live` exists), and never null out the intent when moving to `interrupted` ("before change" cases may drop it, "unknown" cases should keep it).

### B2. Ctrl-C inside a write leaves the task `running` (attempt 14)
Reproducer: `/private/tmp/claude-501/omega/a18/a6.py` and `a6b.py`.
`KeyboardInterrupt` is not an `Exception`, so `_execute` never records an outcome. The run is correctly `interrupted`, but the task stays `running`, even with the write landed on disk. `advance` on the interrupted run does not reconcile (it only does so when an attempt is `running`).
```
### A6 SIGINT in sleep_after_write
  disk: ['a.txt']
   RUN interrupted interrupted ['interrupted'] ['interrupted']
    TASKS [('write_file', 'running', 'a.txt')]
 advance: ADV interrupted interrupted | TASKS [('write_file', 'running', 'a.txt')]
```
The explicit `RunService.reconcile` does settle it (`a6b.py`: task becomes `succeeded`), so nothing is lost, but until the person runs it the task list says `running` for a landed write with no undo. Severity: low to medium.

### B3. Interactive chat path never reconciles (attempt 15)
Reproducer: `/private/tmp/claude-501/omega/a18/a7.py`.
Only the run layer, goal resume, cancel and the API server's startup call reconcile. A crash in a plain `Agent.send` session (terminal chat) leaves the write `running` for good. Two resumes later it is still so:
```
RESULTS [... 'interrupted: the process stopped while this action was running; its outcome is not confirmed ...']
TASKS [('write_file', 'running', 'a.txt')]   (file is on disk)
```
The model is told the outcome is unconfirmed, which prevents blind repetition, but the record never settles unless someone starts `ci serve`. No undo is available meanwhile.

### B4. Orphan temp files after a kill mid-write (attacks 2 and 3)
Reproducer: `/private/tmp/claude-501/omega/a18/a1.py` (kill modes `mid_write`, `before_replace`).
```
== mid_write big=400000 rc=-9
 disk after kill: ['.a.txt.cbba6e17e9d7.ci-tmp:200000']
 disk after advance: ['.a.txt.cbba6e17e9d7.ci-tmp:200000']
```
The record is honest (`interrupted`, target absent), but a hidden partial or full copy of the intended content stays in the workspace, is never cleaned by reconcile (the intent knows the directory and name pattern), and is not mentioned in the evidence. `git add -A` would pick it up. Severity: low.

### B5. The run clock keeps ticking while nobody is working, and is unclamped under clock skew (attack 16)
Reproducers: `/private/tmp/claude-501/omega/a18/a9.py` and `a8.py`.
- After SIGKILL the attempt keeps an open `segment_start`; `Coordinator.advance` marks it `interrupted` without `close_segment`, and `RunService.reconcile` does not close it either. `active_seconds` then adds `now - segment_start` forever:
```
ATTEMPT interrupted segment_start ...  active_seconds() 0.2
(3 s later)                            active_seconds() 3.3
REC incomplete
(3 s later)                            active_seconds() 6.6     <- attempt is incomplete, still counting
```
A crash overnight can therefore exhaust the run's time budget before the person's retry.
- A `segment_start` in the future (clock stepped back) gives a negative term in `active_seconds` (open segment is not clamped, only `close_segment` is): `active_seconds -3595.0, remaining 4195.0` against a 600 s limit. The budget is inflated instead of bounded.
This contradicts the claimed fix ("a clock that excludes time spent waiting"): it excludes approval waits but includes crash downtime.

## HOLDS, with evidence

Attacks 1 to 4 (`a1.py`, big=0 and 400 KB). Kill before intent, after intent, and before replace: file absent, task becomes `interrupted` on the next advance, nothing written, nothing repeated. Kill after write: task becomes `succeeded` (`reconciled`) with the right hash, file correct, no second write issued:
```
== after_write big=400000 rc=-9
 disk after kill: ['a.txt:400001']   TASKS [('write_file', 'running', 'a.txt')]
 advance: TASKS [('write_file', 'succeeded', 'a.txt')]   disk after advance: ['a.txt:400001']
```
Mid-write left no half-written target (os.replace is atomic), only the temp file (B4).

Attack 5 (`a5.py`, part a). Killed inside reconcile before the row move: the next reconcile settles it (`succeeded: 1`). Killed after the row move: next reconcile is a no-op. Third run is a no-op. Final: `succeeded`, file `v1`.

Attack 6. `RECON {'succeeded': 1} | RECON {'succeeded': 0}` and `RunService.reconcile` twice: the second is refused ("only an interrupted run needs reconciliation").

Attack 7 (`a3.py`, part a). A second process advancing a live run gets `LeaseConflict project worker already active`, no side effect.

Attack 8 (`a3.py`, part c). A cancel arriving while reconcile holds the lock returns `cancel_requested: True`, is durable, and applied at the next `advance` (`cancelled`). Caveat: between the two the run shows `incomplete` with nothing visible about the pending cancel, and nothing applies it unless someone advances. A cancel during a live worker (`a3.py` part b) applied correctly when the worker finished.

Attack 9 (`a2c.py`). Person edits `a.txt` after a landed write and before the first resume: the task becomes `interrupted` ("neither the old nor the intended version"), the person's text is untouched, `accept_receipts` is refused, the write is not claimed. Case A2e (the person restores the old content) yields `interrupted` "before the file was changed", which cannot be told from a true non-write; acceptable.
A write whose intended content equals the file's existing content (killed before replace) is reconciled as `succeeded` (`a2c.py` A2f). Harmless (bytes identical), but the record claims a write that did not occur.

Attack 10 (`a5.py`, d and e). Read-only repo directory and injected ENOSPC: task `failed`, run `incomplete`, no temp left, intent cleared, nothing repeated on advance.

Attack 11 (`a5.py`, b and c). After reconcile, undo restores the old content (existing file) or removes the created file. Undo after the person edited the file is refused ("has changed since this write"). A second undo is refused.

Attack 12. Control requests are idempotency-keyed events counted against applied markers; no timestamp is read, so a future-dated request cannot affect ordering. (The clock problem is the run clock, B5.)

## Observations outside the table

- `RunService.reconcile` checks the stored status, while the person sees `shown_status` `interrupted`. A run killed mid-attempt is stored `running`, so reconcile answers "only an interrupted run needs reconciliation" until an `advance` has run (`a2.py` first output). A person told "interrupted" who tries reconcile gets a refusal; the required `advance` step is undocumented in the message.
- After `accept_receipts` on a landed write in my scenario the run ended `incomplete` (verification step), not `succeeded`; I did not investigate whether that is the test-evidence rule.
- I did not attack the plan-step evidence or graph validation (`plan_exec`, `work_contracts`) or the goal-resume SIGKILL path beyond what their own tests cover.

## Priority

Fix B1 first (it recreates the original lost-write-with-no-undo bug through `recover()`); then B3 and B2 (settle on every entry path, including `KeyboardInterrupt`); then B5 and B4.
