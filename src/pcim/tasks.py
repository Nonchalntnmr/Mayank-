"""Durable task queue: every proposed tool call becomes a row before anything runs.

States:
    awaiting_approval → approved → running → succeeded | failed | cancelled
    awaiting_approval → denied | cancelled | expired
    running (process died) → interrupted        — never silently re-run

Arguments and results are sealed with the project's key. An approval is good for
`approval_ttl_s` (default one hour); after that the task expires and has to be proposed
again, so a stale click cannot fire an action whose context has changed. Autonomous
actions count against their grant when they start, not when they succeed, so a failing
action cannot loop past its limit.
"""

from __future__ import annotations

import contextlib
import dataclasses
import datetime as dt
import hashlib
import json
import logging
import re
import subprocess
import time
from pathlib import Path

from .governor import RISK, Governor, jail
from .registry import vendor_of
from .tools import Cancelled, Executor, ToolError, validate_args
from .types import new_id, utcnow
from .workspace import Workspace

log = logging.getLogger(__name__)

LIVE = ("awaiting_approval", "approved", "running")
TERMINAL = ("succeeded", "failed", "cancelled", "denied", "interrupted", "expired")
MODEL_HIDDEN = ("backup", "lineage", "abs_path")  # CI's bookkeeping in a task result, never sent to a model


class TaskStateError(RuntimeError):
    pass


class _TestRunBusy(RuntimeError):
    pass


@dataclasses.dataclass
class Task:
    id: str
    project_id: str
    session_id: str | None
    tool: str
    risk: str
    status: str
    requested_by: str
    tool_use_id: str | None
    authorization_id: str | None
    reason: str | None
    created_at: str
    updated_at: str
    approved_at: str | None
    started_at: str | None
    finished_at: str | None
    duration_ms: float | None
    args: dict
    result: dict | None
    scope: dict | None = None      # the approved plan's scope it was proposed under (None: not part of a plan run)

    def public(self, include_backup: bool = False) -> dict:
        d = dataclasses.asdict(self)
        if d["result"] and not include_backup:
            d["result"] = {k: v for k, v in d["result"].items() if k not in ("backup", "intent")}
        return d


class TaskQueue:
    def __init__(self, ws: Workspace, governor: Governor, executor: Executor | None = None,
                 approval_ttl_s: int = 3600, claims=None):
        self.ws, self.gov = ws, governor
        self.executor = executor or Executor()
        self.ttl = approval_ttl_s
        self.claims = claims  # exchange.ClaimLedger; record_claim fails without one
        self.store, self.audit = ws.store, ws.audit

    # ------------------------------------------------------------------ persistence
    def _key(self, user_id: str, project_id: str) -> str:
        return self.ws.project_key(user_id, project_id)

    def _set(self, task_id: str, **cols) -> None:
        cols["updated_at"] = utcnow().isoformat()
        sets = ", ".join(f"{k}=?" for k in cols)
        self.store.execute(f"UPDATE tasks SET {sets} WHERE id=?", (*cols.values(), task_id))

    def _move(self, task_id: str, frm: tuple[str, ...], **cols) -> bool:
        """Change a task's status only if it is still one of `frm`, in one statement: a deny, a cancel or a second
        approval that got there first wins, and this one changes nothing. True when it moved."""
        cols["updated_at"] = utcnow().isoformat()
        sets = ", ".join(f"{k}=?" for k in cols)
        marks = ", ".join("?" for _ in frm)
        cur = self.store.execute(f"UPDATE tasks SET {sets} WHERE id=? AND status IN ({marks})",
                                 (*cols.values(), task_id, *frm))
        return cur.rowcount == 1

    def _moved_on(self, user_id: str, task_id: str, what: str) -> TaskStateError:
        return TaskStateError(f"task is {self.get(user_id, task_id).status}, {what}")

    def _seal(self, user_id: str, project_id: str, obj, task_id: str, part: str) -> bytes:
        return self.store.seal_json(self._key(user_id, project_id), obj, f"{task_id}/{part}")

    def get(self, user_id: str, task_id: str) -> Task:
        rows = self.store.query("SELECT * FROM tasks WHERE id=? AND user_id=?", (task_id, user_id))
        if not rows:
            raise KeyError(task_id)
        r = rows[0]
        key = self._key(user_id, r["project_id"])
        return Task(
            id=r["id"], project_id=r["project_id"], session_id=r["session_id"], tool=r["tool"], risk=r["risk"],
            status=r["status"], requested_by=r["requested_by"], tool_use_id=r["tool_use_id"],
            authorization_id=r["authorization_id"], reason=r["reason"], created_at=r["created_at"],
            updated_at=r["updated_at"], approved_at=r["approved_at"], started_at=r["started_at"],
            finished_at=r["finished_at"], duration_ms=r["duration_ms"],
            args=self.store.open_json(key, r["args_ct"], f"{r['id']}/args"),
            result=self.store.open_json(key, r["result_ct"], f"{r['id']}/result"),
            scope=self.store.open_json(key, r["scope_ct"], f"{r['id']}/scope") if "scope_ct" in r.keys() else None,
        )

    def list(self, user_id: str, project_id: str | None = None, status: str | None = None, limit: int = 200) -> list[Task]:
        q, a = "SELECT id FROM tasks WHERE user_id=?", [user_id]
        if project_id:
            q += " AND project_id=?"
            a.append(project_id)
        if status:
            q += " AND status=?"
            a.append(status)
        q += f" ORDER BY created_at DESC LIMIT {int(limit)}"
        return [self.get(user_id, r["id"]) for r in self.store.query(q, tuple(a))]

    # ------------------------------------------------------------------ lifecycle
    def propose(self, user_id: str, project_id: str, tool: str, args: dict, requested_by: str = "model",
                session_id: str | None = None, tool_use_id: str | None = None, scope: dict | None = None) -> Task:
        """`scope`: the approved plan's scope this proposal is made under (intent_trace.scope_of). The governor
        refuses what it does not allow, now and again at execution; it is sealed with the task."""
        # The duplicate check and the insert as one unit, so the same model call proposed twice at once is still one
        # task. Only those: the run itself happens after, never while holding the database's write lock.
        with self.store.write_transaction():
            tid, status, new = self._record_proposal(user_id, project_id, tool, args, requested_by, session_id,
                                                     tool_use_id, scope)
        if new and status == "approved":
            self._execute(user_id, tid)
        return self.get(user_id, tid)

    def _record_proposal(self, user_id, project_id, tool, args, requested_by, session_id, tool_use_id,
                         scope=None) -> tuple[str, str, bool]:
        if session_id and tool_use_id:  # the same model call proposed twice is one task, never a second side effect
            dup = self.store.query("SELECT id FROM tasks WHERE session_id=? AND tool_use_id=? AND user_id=?",
                                   (session_id, tool_use_id, user_id))
            if dup:
                self.audit.append(user_id, "task.duplicate", task=dup[0]["id"], project=project_id)
                return dup[0]["id"], "", False
        tid, now = new_id("task"), utcnow().isoformat()
        d = None
        try:
            validate_args(tool, args)
            d = self.gov.decide(user_id, project_id, tool, args, scope=scope)
            status, reason, aid = {"execute": "approved", "approve": "awaiting_approval", "deny": "denied"}[d.action], \
                d.reason, d.authorization_id
        except ToolError as e:
            status, reason, aid = "denied", str(e), None
            args = args if isinstance(args, dict) else {"raw": str(args)[:2000]}
        self.store.execute(
            "INSERT INTO tasks(id, user_id, project_id, session_id, tool, risk, status, requested_by, tool_use_id, "
            "authorization_id, reason, created_at, updated_at, approved_at, args_ct, scope_ct) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (tid, user_id, project_id, session_id, tool, RISK.get(tool, "unknown"), status, requested_by, tool_use_id,
             aid, reason, now, now, now if status == "approved" else None,
             self._seal(user_id, project_id, args, tid, "args"),
             self._seal(user_id, project_id, scope, tid, "scope") if scope else None),
        )
        self.audit.append(user_id, "task.propose", task=tid, project=project_id, tool=tool[:40], status=status,
                          requested_by=requested_by[:40], authorization=aid,
                          risk=((getattr(d, "risk", None) or {}).get("level")))
        return tid, status, True

    def approve(self, user_id: str, task_id: str) -> Task:
        t = self.get(user_id, task_id)
        if t.status != "awaiting_approval":
            raise TaskStateError(f"task is {t.status}, not awaiting approval")
        age = (utcnow() - dt.datetime.fromisoformat(t.created_at)).total_seconds()
        if age > self.ttl:
            if self._move(task_id, ("awaiting_approval",), status="expired",
                          reason=f"approval window of {self.ttl}s passed; propose it again"):
                self.audit.append(user_id, "task.expired", task=task_id)
            return self.get(user_id, task_id)
        if not self._move(task_id, ("awaiting_approval",), status="approved", approved_at=utcnow().isoformat()):
            raise self._moved_on(user_id, task_id, "not awaiting approval")   # a deny, cancel or other approval came first
        self.audit.append(user_id, "task.approve", task=task_id)
        self._execute(user_id, task_id)
        return self.get(user_id, task_id)

    def deny(self, user_id: str, task_id: str, reason: str = "") -> Task:
        t = self.get(user_id, task_id)
        if t.status not in ("awaiting_approval", "approved"):
            raise TaskStateError(f"task is {t.status}")
        if not self._move(task_id, ("awaiting_approval", "approved"), status="denied", reason=(reason or "denied by you")[:500]):
            raise self._moved_on(user_id, task_id, "too late to deny")         # it started running, or was settled
        self.audit.append(user_id, "task.deny", task=task_id)
        return self.get(user_id, task_id)

    def cancel(self, user_id: str, task_id: str) -> Task:
        t = self.get(user_id, task_id)
        if t.status in ("awaiting_approval", "approved") and self._move(
                task_id, ("awaiting_approval", "approved"), status="cancelled", reason="cancelled before it ran"):
            pass
        elif self.get(user_id, task_id).status == "running":
            stop = self._stop_path(task_id)
            if not self.executor.cancel(task_id) and t.tool == "run_tests" and stop is not None:
                stop.parent.mkdir(mode=0o700, exist_ok=True)   # running in another process: ask it to stop
                stop.touch(mode=0o600)
            # _execute records the outcome, wherever the run is
        else:
            raise TaskStateError(f"task is already {self.get(user_id, task_id).status}")
        self.audit.append(user_id, "task.cancel", task=task_id)
        return self.get(user_id, task_id)

    def halt(self, user_id: str) -> dict:
        """Stop everything: block new execution, cancel queued work, kill running processes."""
        self.ws.set_halted(user_id, True)
        n = 0
        for t in self.list(user_id, limit=10_000):
            if t.status in LIVE:
                try:
                    self.cancel(user_id, t.id)
                    n += 1
                except TaskStateError:
                    pass
        return {"halted": True, "cancelled": n}

    @contextlib.contextmanager
    def worker_lock(self, user_id: str, project_id: str):
        """The project's worker lock, without waiting. Yields True when this process now owns it (nothing live can be
        writing for the project) and False when a live worker in another process holds it."""
        from .run_state import LeaseConflict, RunStateStore

        try:
            with RunStateStore(self.store).lock(user_id, project_id):
                yield True
        except LeaseConflict:
            yield False

    def reconcile_if_orphaned(self, user_id: str, project_id: str) -> dict | None:
        """Settle the project's crashed writes unless a live worker owns the lock; None when one does."""
        with self.worker_lock(user_id, project_id) as mine:
            return self.reconcile_running(user_id, project_id) if mine else None

    _TEMP_PATTERN = re.compile(r"^\.(?P<name>.+)\.[0-9a-f]{6,32}\.ci-tmp$")

    def _sweep_temp(self, intent: dict) -> list[str]:
        """Remove the half-written copies a killed write left beside its target: `.NAME.<hex>.ci-tmp` in the
        intent's directory. Only that exact pattern, only regular files, never anything else."""
        try:
            target = Path(intent["abs_path"])
            removed = []
            for f in target.parent.iterdir():
                m = self._TEMP_PATTERN.match(f.name)
                if m and m.group("name") == target.name and f.is_file() and not f.is_symlink():
                    f.unlink()
                    removed.append(f.name)
            return removed
        except (OSError, KeyError, TypeError):
            return []

    def reconcile_running(self, user_id: str, project_id: str | None = None) -> dict:
        """Settle `running` write_file rows whose worker is gone, from the intent they recorded before touching the
        file. The caller must hold the project's or goal's worker lock (nothing live owns these rows). Never re-runs
        anything: the file on disk decides. Landed -> succeeded (receipt rebuilt, undo backup kept); not landed or
        unknown -> interrupted, and the intent is kept so a later look can still prove a write that lands afterwards.
        Half-written temp files beside the target are removed and named in the reason."""
        out = {"succeeded": 0, "interrupted": 0}
        q, a = ("SELECT id FROM tasks WHERE user_id=? AND tool='write_file' AND "
                "(status='running' OR (status='interrupted' AND reason LIKE 'process stopped%'))"), [user_id]
        if project_id:
            q += " AND project_id=?"
            a.append(project_id)
        for r in self.store.query(q, tuple(a)):
            t = self.get(user_id, r["id"])
            intent = (t.result or {}).get("intent")
            if t.status == "interrupted" and not intent:
                continue
            now = utcnow().isoformat()
            status, reason, result = "interrupted", "process stopped while running", None
            swept: list[str] = []
            if intent:
                try:
                    cur = Path(intent["abs_path"]).read_bytes() if Path(intent["abs_path"]).is_file() else None
                except OSError:
                    cur = None
                sha = hashlib.sha256(cur).hexdigest() if cur is not None else None
                if sha == intent["sha256_intended"]:
                    status, reason = "succeeded", None
                    result = {"path": intent["path"], "abs_path": intent["abs_path"], "created": intent["created"],
                              "bytes": intent["bytes"], "sha256_before": intent["sha256_before"],
                              "sha256_after": sha, "backup": intent["backup"], "reconciled": True}
                    lineage = self.exposure(user_id, t)
                    if lineage:
                        result["lineage"] = lineage
                elif sha == intent["sha256_before"]:
                    reason = "process stopped before the file was changed"
                    result = {"intent": intent}
                else:
                    reason = "process stopped; the file is neither the old nor the intended version, outcome unknown"
                    result = {"intent": intent}
                swept = self._sweep_temp(intent)
                if swept:
                    reason += f"; removed {len(swept)} leftover temp file(s): {', '.join(swept)}"
            if t.status == "interrupted":
                if status != "succeeded" or self._later_write_exists(user_id, t):
                    continue                     # nothing new to say; never rewrite an interrupted row on a guess
            if self._move(t.id, ("running", "interrupted"), status=status, reason=reason, finished_at=now,
                          result_ct=self._seal(user_id, t.project_id, result, t.id, "result") if result else None):
                self.audit.append(user_id, "task.reconciled", task=t.id, status=status)
                out[status] += 1
        return out

    def _later_write_exists(self, user_id: str, t: Task) -> bool:
        """A write created after `t` that is running or succeeded: the file's bytes may be that one's, not t's."""
        return bool(self.store.query(
            "SELECT 1 FROM tasks WHERE user_id=? AND project_id=? AND tool='write_file' AND id!=? AND created_at>? "
            "AND status IN ('running','succeeded') LIMIT 1", (user_id, t.project_id, t.id, t.created_at)))

    def recover(self) -> dict:
        """Call at startup. Nothing that was mid-flight when the process died is re-run. A project whose worker lock is
        held belongs to a live worker in another process: its `running` rows are left alone."""
        now = utcnow().isoformat()
        a = 0
        for row in self.store.query("SELECT DISTINCT user_id, project_id FROM tasks "
                                    "WHERE status='running' AND tool!='run_tests'"):
            with self.worker_lock(row["user_id"], row["project_id"]) as mine:
                if not mine:
                    continue
                self.reconcile_running(row["user_id"], row["project_id"])
                a += self.store.execute(
                    "UPDATE tasks SET status='interrupted', reason='process stopped while running', updated_at=? "
                    "WHERE status='running' AND tool!='run_tests' AND user_id=? AND project_id=?",
                    (now, row["user_id"], row["project_id"])).rowcount
        for row in self.store.query("SELECT DISTINCT user_id, project_id FROM tasks "
                                    "WHERE status='running' AND tool='run_tests'"):
            a += self.recover_project_tests(row["user_id"], row["project_id"]) or 0
        cutoff = (utcnow() - dt.timedelta(seconds=self.ttl)).isoformat()
        b = self.store.execute("UPDATE tasks SET status='expired', reason='approval window passed before restart', "
                               "updated_at=? WHERE status IN ('approved','awaiting_approval') AND COALESCE(approved_at, created_at) < ?",
                               (now, cutoff)).rowcount
        return {"interrupted": a, "expired": b}

    @contextlib.contextmanager
    def _test_lock(self, project_id: str, wait_s: float = 0.0):
        """The worker and its test supervisor share this lock until both have exited."""
        if self.store.path == ":memory:":
            yield None
            return
        import fcntl

        path = self._test_lock_path(project_id)
        path.parent.mkdir(mode=0o700, exist_ok=True)
        with path.open("a") as lock:
            deadline = time.monotonic() + wait_s
            while True:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError as e:
                    if time.monotonic() >= deadline:
                        raise _TestRunBusy("a test command is still running in this project") from e
                    time.sleep(0.05)
            yield lock.fileno()

    def _stop_path(self, task_id: str) -> Path | None:
        """A cancel's request to a test run in another process, beside the projects' test locks (none in memory)."""
        if self.store.path == ":memory:":
            return None
        return Path(self.store.path).parent / "test-runs" / f"{task_id}.stop"

    def _stop_requested(self, task_id: str) -> bool:
        p = self._stop_path(task_id)
        return p is not None and p.exists()

    def _test_lock_path(self, project_id: str) -> Path:
        return Path(self.store.path).parent / "test-runs" / f"{project_id}.lock"

    def unreconciled_test_count(self, user_id: str) -> int:
        """Count running records whose project has no test supervisor holding its lock."""
        import fcntl

        rows = self.store.query(
            "SELECT project_id, COUNT(*) AS n FROM tasks WHERE user_id=? AND status='running' "
            "AND tool='run_tests' GROUP BY project_id",
            (user_id,),
        )
        count = 0
        for row in rows:
            if self.store.path == ":memory:":
                count += row["n"]
                continue
            try:
                with self._test_lock_path(row["project_id"]).open("rb") as lock:
                    fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
            except BlockingIOError:
                continue
            except FileNotFoundError:
                pass
            count += row["n"]
        return count

    def _check_legacy_test_runs(self, user_id: str, project_id: str) -> None:
        """Older installs recorded numeric process groups. Wait for a live group to exit."""
        directory = Path(self.store.path).parent / "run"
        if self.store.path == ":memory:" or not directory.is_dir():
            return
        groups = set()
        for row in self.store.query(
            "SELECT id FROM tasks WHERE user_id=? AND project_id=? AND status='running' AND tool='run_tests'",
            (user_id, project_id),
        ):
            try:
                record = json.loads((directory / f"{row['id']}.json").read_text())
                group = int(record["pgid"])
                if group < 2:
                    raise ValueError("invalid test process group")
                groups.add(group)
            except FileNotFoundError:
                continue
            except (OSError, ValueError, KeyError, TypeError) as error:
                raise _TestRunBusy("an older test run could not be checked") from error
        if not groups:
            return
        try:
            processes = subprocess.check_output(["ps", "-axo", "pgid=,stat="], text=True, timeout=2)
        except (OSError, subprocess.SubprocessError) as error:
            raise _TestRunBusy("an older test run could not be checked") from error
        for entry in processes.splitlines():
            group, status = entry.split()
            if int(group) in groups and not status.startswith("Z"):
                raise _TestRunBusy("an older test command is still running in this project")

    def _interrupt_tests(self, user_id: str, project_id: str) -> int:
        self._check_legacy_test_runs(user_id, project_id)
        now = utcnow().isoformat()
        count = self.store.execute(
            "UPDATE tasks SET status='interrupted', reason='worker stopped during the test command', "
            "updated_at=?, finished_at=? WHERE user_id=? AND project_id=? AND status='running' AND tool='run_tests'",
            (now, now, user_id, project_id),
        ).rowcount
        if count:
            self.audit.append(user_id, "task.tests_interrupted", project=project_id, count=count)
        return count

    def recover_project_tests(self, user_id: str, project_id: str, wait_s: float = 0.0) -> int | None:
        """Count interrupted tests, or return None while a command still holds the project lock."""
        try:
            with self._test_lock(project_id, wait_s):
                return self._interrupt_tests(user_id, project_id)
        except _TestRunBusy:
            return None

    def _execute(self, user_id: str, task_id: str) -> None:
        t = self.get(user_id, task_id)
        if t.tool != "run_tests":
            self._execute_task(user_id, t)
            return
        try:
            with self._test_lock(t.project_id) as lock_fd:
                self._interrupt_tests(user_id, t.project_id)
                self._execute_task(user_id, t, test_lock_fd=lock_fd)
        except (OSError, _TestRunBusy) as error:
            now = utcnow().isoformat()
            changed = self.store.execute(
                "UPDATE tasks SET status='failed', reason=?, updated_at=?, finished_at=? "
                "WHERE id=? AND status='approved'",
                (str(error)[:500], now, now, task_id),
            ).rowcount
            if changed:
                self.audit.append(user_id, "task.finish", task=task_id, tool=t.tool, status="failed", ms=0)

    def _execute_task(self, user_id: str, t: Task, test_lock_fd: int | None = None) -> None:
        task_id = t.id
        try:
            d = self.gov.recheck(user_id, t.project_id, t.tool, t.args, t.authorization_id, scope=t.scope)
            counted = d.action == "execute" and t.authorization_id and self.ws.consume(t.authorization_id)
        except Exception as e:                       # never left "approved" with nothing to move it on
            log.exception("task %s could not start", task_id)
            if self._move(task_id, ("approved",), status="failed", reason=f"at execution: internal error ({type(e).__name__})"):
                self.audit.append(user_id, "task.finish", task=task_id, tool=t.tool, status="failed", ms=0)
            return
        if d.action == "execute" and t.authorization_id and not counted:
            d = dataclasses.replace(d, action="deny", reason="its authorization has no uses left")
        if d.action != "execute":
            if self._move(task_id, ("approved",), status="denied", reason=f"at execution: {d.reason}"[:500]):
                self.audit.append(user_id, "task.blocked_at_execution", task=task_id)
            return
        # Counted first, so no run ever starts uncounted, even after a crash; given back if it does not start.
        if not self._move(task_id, ("approved",), status="running", started_at=utcnow().isoformat()):
            if t.authorization_id:
                self.ws.refund(t.authorization_id)
            self.audit.append(user_id, "task.not_started", task=task_id, status=self.get(user_id, task_id).status)
            return                                   # denied, cancelled or already started meanwhile: it never runs here
        t0 = time.perf_counter()
        try:
            if t.tool == "record_note":
                note = self.ws.add_note(user_id, t.project_id, t.args["kind"], t.args["text"], source="model",
                                        by=self._author(t), lineage=self.exposure(user_id, t))
                result = {"note_id": note["id"]}
            elif t.tool == "record_claim":
                if self.claims is None:
                    raise ToolError("the claim ledger is not enabled here")
                c = self.claims.add(user_id, t.project_id, t.args["statement"], t.args["evidence"],
                                    t.args["uncertainty"], author={"kind": "model", **self._author(t)},
                                    lineage=self.exposure(user_id, t))
                result = {"claim_id": c["id"], "status": c["status"], "evidence_refs": c["evidence_refs"]}
            elif t.tool in ("read_file", "search_code"):
                result = self._read(user_id, t, self.ws.workspace_auth(user_id, t.project_id)["spec"])
            else:
                spec = self.ws.workspace_auth(user_id, t.project_id)["spec"]
                if t.tool == "run_tests":
                    result = self.executor.run(task_id, t.tool, t.args, spec, test_lock_fd=test_lock_fd,
                                               stop_requested=lambda: self._stop_requested(task_id))
                elif t.tool == "write_file":
                    def note_intent(intent, _t=t):  # durable BEFORE the file changes: a crash can be reconciled
                        self._set(task_id, result_ct=self._seal(user_id, _t.project_id, {"intent": intent}, task_id, "result"))
                    result = self.executor.run(task_id, t.tool, t.args, spec, on_intent=note_intent)
                else:
                    result = self.executor.run(task_id, t.tool, t.args, spec)
                if t.tool == "write_file" and (lineage := self.exposure(user_id, t)):
                    result["lineage"] = lineage  # the file now carries what its writer was shown (file_lineage)
                if t.tool == "write_file":
                    result.update(self._identity_check(user_id, t, spec))
            status, reason = "succeeded", None
            if t.tool == "run_tests" and (result.get("exit_code") != 0 or result.get("timed_out")):
                reason = "tests timed out" if result.get("timed_out") else f"tests exited {result.get('exit_code')}"
        except Cancelled as e:
            status, reason, result = "cancelled", str(e), None
        except (ToolError, OSError, ValueError) as e:
            status, reason, result = "failed", str(e)[:500], None
        except Exception as e:  # a bug, not a tool outcome: logged, and the task fails visibly instead of hanging in "running"
            log.exception("task %s (%s) raised", task_id, t.tool)
            status, reason, result = "failed", f"internal error ({type(e).__name__})", None
        ms = (time.perf_counter() - t0) * 1000
        # Over "running", or over the "interrupted" a restart in another process wrote while this run was alive: the
        # run's own outcome (and its undo backup) is the truth. Never over anything else.
        if self._move(task_id, ("running", "interrupted"), status=status, reason=reason, finished_at=utcnow().isoformat(),
                      duration_ms=ms,
                      result_ct=self._seal(user_id, t.project_id, result, task_id, "result") if result is not None else None):
            self.audit.append(user_id, "task.finish", task=task_id, tool=t.tool, status=status, ms=round(ms, 1))
        if t.tool == "run_tests" and (stop := self._stop_path(task_id)) is not None:
            stop.unlink(missing_ok=True)                 # a stop request outlives no run

    def _identity_check(self, user_id: str, t: Task, spec: dict) -> dict:
        """This machine's personal identifiers in the file a write just changed (identity_guard: a model once copied
        the owner's name into a test). The one check every write goes through, whichever path proposed it: agent
        sessions in the terminal, on the page or through the API, goals and plans. By label, never by value, and
        advisory: the write stands. {"identifiers": [labels]} on a hit, {"identifiers_unchecked": why} when the check
        could not run (said, never passed quietly), {} for a clean file. Hits and failed checks are audited. It never
        raises: the file has already changed, so nothing here may turn the write into a failure and lose its undo."""
        try:
            from .identity_guard import scan
            hits = scan(spec["root"], [t.args.get("path") or ""])
        except Exception as e:  # noqa: BLE001 - said, never silent, and the write's outcome stands
            out, event, said = {"identifiers_unchecked": type(e).__name__}, "task.identity_unchecked", {"error": type(e).__name__}
        else:
            if not hits:
                return {}
            out, event, said = {"identifiers": hits[0]["labels"]}, "task.identifiers", {"labels": hits[0]["labels"]}
        try:
            self.audit.append(user_id, event, task=t.id, **said)
        except Exception:  # noqa: BLE001 - the result still says it; the log says the audit entry is missing
            log.exception("task %s: %s could not be written to the audit chain", t.id, event)
            out["identity_unaudited"] = True
        return out

    def _author(self, t: Task) -> dict:
        """Which provider and model proposed this task, from its session."""
        if not t.session_id:
            return {}
        rows = self.store.query("SELECT provider, model FROM sessions WHERE id=?", (t.session_id,))
        return {"provider": rows[0]["provider"], "model": rows[0]["model"], "session": t.session_id} if rows else {}

    def exposure(self, user_id: str, t: Task) -> list[str]:
        """Memory items the model behind this task had been shown in its session so far:
        what anything it writes may be derived from."""
        if not t.session_id:
            return []
        rows = self.store.query("SELECT state_ct FROM sessions WHERE id=? AND user_id=?", (t.session_id, user_id))
        if not rows:
            return []
        st = self.store.open_json(self._key(user_id, t.project_id), rows[0]["state_ct"], t.session_id)
        return self.ws.session_exposure(user_id, t.project_id, t.session_id, st)

    def file_lineage(self, user_id: str, project_id: str) -> dict[str, list[str]]:
        """Per file (absolute path), the memory items the models that wrote it had been shown.
        A write that was undone no longer counts."""
        out: dict[str, list[str]] = {}
        for r in self.store.query("SELECT id FROM tasks WHERE user_id=? AND project_id=? AND tool='write_file' "
                                  "AND status='succeeded'", (user_id, project_id)):
            res = self.get(user_id, r["id"]).result or {}
            if res.get("lineage") and not res.get("undone"):
                out.setdefault(res["abs_path"], []).extend(res["lineage"])
        return out

    def _read(self, user_id: str, t: Task, spec: dict) -> dict:
        """read_file or search_code, where a file a model wrote carries that model's lineage
        (file_lineage). A session whose vendor may not see it is refused the file (search_code
        skips it); a read that returned it records the lineage on its result, where the
        session's exposure and the evidence check (exchange.Gateway) find it."""
        written = self.file_lineage(user_id, t.project_id)
        provider = self._author(t).get("provider")
        blocked = {}  # path -> why, for this session's vendor; a task outside a session goes to no model
        if provider:
            for path, lineage in written.items():
                why = self.ws.derived_blocked(user_id, lineage, vendor_of(provider))
                if why:
                    blocked[path] = why
        if t.tool == "read_file":
            path = str(jail(spec["root"], t.args["path"]))
            if path in blocked:
                raise ToolError(f"{t.args['path']} was written by a model and is {blocked[path]}")
            result, read = self.executor.run(t.id, t.tool, t.args, spec), [path]
        else:
            result = self.executor.run(t.id, t.tool, t.args, spec, exclude=blocked)
            read = result.pop("files", [])
        lineage = list(dict.fromkeys(i for f in read for i in written.get(f, [])))
        if lineage:
            result["lineage"] = lineage
        return result

    def undo(self, user_id: str, task_id: str) -> dict:
        """Restore the file a write_file task replaced (or remove the one it created)."""
        from .governor import jail
        t = self.get(user_id, task_id)
        if t.tool != "write_file" or t.status != "succeeded" or not t.result or t.result.get("undone"):
            raise TaskStateError("only a successful, not-yet-undone write can be undone")
        if self.ws.is_halted(user_id):
            raise TaskStateError("halted")
        spec = self.ws.workspace_auth(user_id, t.project_id)["spec"]
        p = jail(spec["root"], t.args["path"], for_write=True)
        # Only the version this write left may be replaced: anything since (the person's own edit, a later
        # write) would be lost without a trace. A file that is gone has nothing to lose.
        now = p.read_bytes() if p.is_file() else None
        if now is not None and hashlib.sha256(now).hexdigest() != t.result.get("sha256_after"):
            raise TaskStateError(f"{t.args['path']} has changed since this write; undoing it would overwrite those "
                                 "changes, so nothing was done (undo any later write to it first)")
        if t.result["created"]:
            p.unlink(missing_ok=True)
        else:
            p.write_bytes(t.result["backup"].encode("utf-8"))  # the bytes it had, whatever the locale
        res = dict(t.result, undone=True, undone_at=utcnow().isoformat())
        self._set(task_id, result_ct=self._seal(user_id, t.project_id, res, task_id, "result"))
        self.audit.append(user_id, "task.undo", task=task_id)
        return {"undone": True, "path": t.args["path"]}
