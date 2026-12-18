"""Traceability: every session, task and model call of a plan links back to the objective that started it.

The plan record id is the objective's id (intent_ir.Objective.id). Before this module the links ran only forward
(a plan record names its session and task ids in `contract_state` / `steps_state`) and the tasks table has no plan
field, so "which objective did this action serve?" had no answer except for a task that was waiting on approval
(plan_exec.plan_for_task). `link_execution` writes the reverse index as `rec["ir_trace"]`, a list of
TraceEntry dicts, kept beside the IR and outside its hash so executing never invalidates the IR.

What a link means, said plainly:
- contract mode runs every CI outcome in ONE session, so a task links to the plan and to the CI outcomes that
  session was asked to achieve (all of them), never to one outcome;
- step mode runs one session per step, so a task links to its step and to what that step serves;
- an external outcome has no action receipt, because CI performs none; the person's own mark is the entry
  (`person_mark`).

Pure over the record except for one audit event. Idempotent: re-linking after a resume adds nothing twice.
"""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass

log = logging.getLogger(__name__)

KINDS = ("model_call", "session", "task", "person_mark")


@dataclass(frozen=True)
class TraceEntry:
    kind: str
    ref: str                     # interaction id, session id, task id, or outcome id
    objective_id: str            # the plan record id
    ir_sha16: str                # first 16 hex of ir_sha, "" for a legacy record with no IR
    outcome_ids: tuple[str, ...]
    step_id: str | None
    at: str


def _sha16(rec: dict) -> str:
    return str((rec.get("ir") or {}).get("ir_sha") or "")[:16]


def _d(x) -> dict:
    return x if isinstance(x, dict) else {}


def _tasks(entry: dict) -> list[str]:
    entry = _d(entry)
    ids = [t for k in ("tasks", "pending") for t in (entry.get(k) if isinstance(entry.get(k), (list, tuple)) else [])]
    return list(dict.fromkeys(t for t in ids if isinstance(t, str)))


def link_execution(rec: dict, *, ci=None, uid: str | None = None, at: str | None = None) -> dict:
    """Add the trace entries this record now supports. With `ci` and `uid`, append one `plan.trace` audit event
    carrying the plan id and the IR hash (ids and hashes only: audit strings are capped)."""
    spec = rec.get("spec") or {}
    steps = {s["id"]: s for s in spec.get("steps") or []}
    ci_out = tuple(o["id"] for o in spec.get("outcomes") or [] if o.get("by") != "you")
    oid, sha = rec["id"], _sha16(rec)
    now = at or ""
    trace = [dict(e) for e in rec.get("ir_trace") or []]
    have = {(e["kind"], e["ref"], e.get("step_id")) for e in trace}

    def add(kind, ref, outcomes=(), step=None):
        if ref and (kind, ref, step) not in have:
            have.add((kind, ref, step))
            trace.append(asdict(TraceEntry(kind, ref, oid, sha, tuple(outcomes), step, now)))

    for ref in (rec.get("interaction"), rec.get("reask_of")):
        add("model_call", ref)
    if rec.get("execution_mode") == "contract":
        cs = _d(rec.get("contract_state"))
        add("session", cs.get("session"), ci_out)
        for t in _tasks(cs):
            add("task", t, ci_out)
    else:
        for sid, st in _d(rec.get("steps_state")).items():
            st = _d(st)
            serves = tuple((steps.get(sid) or {}).get("serves") or ())
            add("session", st.get("session"), serves, sid)
            for t in _tasks(st):
                add("task", t, serves, sid)
    for o, st in _d(rec.get("outcomes_state")).items():
        if _d(st).get("status") == "yours_done":
            add("person_mark", o, (o,))
    rec["ir_trace"] = trace
    if ci is not None and uid is not None:
        ci.audit.append(uid, "plan.trace", plan=oid, ir=sha, entries=len(trace))
    return rec


def link_execution_safe(rec: dict, *, ci=None, uid: str | None = None, at: str | None = None) -> dict:
    """`link_execution`, but nothing it does can affect the run: any failure is logged and flagged on the record
    (`ir_trace_error`), the record's earlier trace is kept, and the caller goes on to save the run's result."""
    before = rec.get("ir_trace")
    try:
        link_execution(rec, ci=ci, uid=uid, at=at)
        rec.pop("ir_trace_error", None)
    except Exception as e:     # a malformed state the executor tolerated must not cost it the result
        log.warning("intent_trace: could not link plan %s: %s: %s", rec.get("id"), type(e).__name__, e)
        if before is None:
            rec.pop("ir_trace", None)
        else:
            rec["ir_trace"] = before
        rec["ir_trace_error"] = f"{type(e).__name__}: {str(e)[:200]}"
    return rec


def trace_check(rec: dict, tasks: list[dict] | None = None) -> list[str]:
    """What is wrong with the trace: a task the record names that has no entry, an entry that points at another
    objective or another IR, or at a step or outcome the plan does not have. Empty means consistent.

    `tasks` (the project's task records: id, created_at) lets it also find a task created by a run that died
    before the plan recorded it: a state entry still `in_progress` or `interrupted` names no tasks, so any task
    created since it started and not linked is listed. That window can include another plan's task in the same
    project, so it is listed as unlinked, not claimed."""
    spec = rec.get("spec") or {}
    steps = {s["id"] for s in spec.get("steps") or []}
    outs = {o["id"] for o in spec.get("outcomes") or []}
    trace = rec.get("ir_trace") or []
    refs = {(e["kind"], e["ref"]) for e in trace}
    out = []
    named = []
    cs = _d(rec.get("contract_state"))
    named += [("task", t) for t in _tasks(cs)]
    for st in _d(rec.get("steps_state")).values():
        named += [("task", t) for t in _tasks(st)]
    for k, ref in dict.fromkeys(named):
        if (k, ref) not in refs:
            out.append(f"orphan {k} {ref}: the plan ran it but the trace has no entry")
    if tasks:
        linked = {r for k, r in refs if k == "task"} | {t for k, t in named}
        starts = [st["started"] for st in [_d(rec.get("contract_state"))] + [_d(v) for v in _d(rec.get("steps_state")).values()]
                  if st.get("status") in ("in_progress", "interrupted") and st.get("started")]
        if starts:
            since = min(starts)
            for t in tasks:
                if t["id"] not in linked and str(t.get("created_at", "")) >= since:
                    out.append(f"orphan task {t['id']}: created at {t['created_at']}, after a run started at {since} "
                               "that never recorded it (the process died mid-run?)")
    sha = _sha16(rec)
    for e in trace:
        if e.get("objective_id") != rec.get("id"):
            out.append(f"{e['kind']} {e['ref']} points at objective {e.get('objective_id')}, not {rec.get('id')}")
        if sha and e.get("ir_sha16") and e["ir_sha16"] != sha:
            out.append(f"{e['kind']} {e['ref']} was linked to a different IR ({e['ir_sha16']} != {sha})")
        if e.get("step_id") and e["step_id"] not in steps:
            out.append(f"{e['kind']} {e['ref']} names step {e['step_id']}, which the plan does not have")
        for o in e.get("outcome_ids") or ():
            if o not in outs:
                out.append(f"{e['kind']} {e['ref']} names outcome {o}, which the plan does not have")
    return out


def trace_check_plan(ci, uid: str, plan_id: str) -> list[str]:
    from . import intent_compiler as ic
    rec = ic.get(ci, uid, plan_id)
    tasks = []
    if rec.get("project_id"):
        from .governor import Governor
        from .tasks import TaskQueue
        from .workspace import Workspace
        ws = Workspace(ci)
        tasks = [t.public() for t in TaskQueue(ws, Governor(ws)).list(uid, rec["project_id"], limit=10_000)]
    return trace_check(rec, tasks)
