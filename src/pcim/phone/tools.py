"""The tools a voice session may call: narrow, typed, and each one through MAYANK's own infrastructure (front.py, the
background queue, ALTER goals, memory). The voice model never gets a shell, a file system or an approval.

**Scopes** come from the call's grant (security.py): `read` (look at tasks, workspaces, this Mac, verified results,
memory), `submit` (start a task: a background kernel job, or an ALTER goal whose writes and test runs still wait for
your approval at the terminal), `cancel`. Nothing a call can do approves anything: `request_approval` records that you
asked, for you to decide at a terminal.

**What goes back to the voice model is sent to its vendor.** A tool's result carries your content (an answer, memory,
a task's words) only when ALTER's consent lets that vendor see it (`alter permissions provider openai on`); otherwise
it carries statuses and ids only, and says why.

**Repeats are harmless.** `submit_task`, `cancel_task`, `resume_task` and `schedule_notification` take an
`idempotency_key`: the same key gives the first answer again, and acts once.

**Done means verified.** `retrieve_verified_result` returns an answer only for a run that ended verified; for anything
else it says what state it is in, so a voice never reports a success nobody checked."""
from __future__ import annotations

import json
import time
import uuid

VENDOR = "openai"   # the voice model's vendor: what a tool hands back goes there


def _fn(name: str, description: str, properties: dict, required: list[str]) -> dict:
    return {"type": "function", "name": name, "description": description,
            "parameters": {"type": "object", "properties": properties, "required": required, "additionalProperties": False}}


IDEM = {"idempotency_key": {"type": "string", "description": "a fresh unique key per distinct request; repeat it to retry"}}
TOOLS = [
    _fn("submit_task", "Start a task after the person has confirmed it. A calculation or one function runs in the "
        "background; work in a project becomes an ALTER goal whose writes wait for approval at the terminal.",
        {"request": {"type": "string"}, "workspace": {"type": "string", "description": "a name from list_workspaces, "
         "for work in a project"}, **IDEM}, ["request", "idempotency_key"]),
    _fn("plan_task", "What MAYANK would do with a request, without doing it (no model asked, nothing changed).",
        {"request": {"type": "string"}, "workspace": {"type": "string"}}, ["request"]),
    _fn("inspect_task", "The state of a task by its id (job_… or goal_…).", {"task_id": {"type": "string"}}, ["task_id"]),
    _fn("cancel_task", "Cancel a task the person asked to cancel.", {"task_id": {"type": "string"}, **IDEM},
        ["task_id", "idempotency_key"]),
    _fn("resume_task", "Resume a paused goal or retry an interrupted job.", {"task_id": {"type": "string"}, **IDEM},
        ["task_id", "idempotency_key"]),
    _fn("list_workspaces", "The project folders MAYANK may work in, by name.", {}, []),
    _fn("inspect_device", "Whether this Mac can work now: online, the background worker, tasks waiting.", {}, []),
    _fn("retrieve_verified_result", "A task's result, only if it ended verified; otherwise its state.",
        {"task_id": {"type": "string"}}, ["task_id"]),
    _fn("search_authorized_memory", "What the person's memory holds about a topic (only what its consent allows).",
        {"query": {"type": "string"}}, ["query"]),
    _fn("request_approval", "Record that the person asks for something only they may approve at a terminal (a write, a "
        "deployment, anything consequential). It approves nothing.", {"what": {"type": "string"}, **IDEM},
        ["what", "idempotency_key"]),
    _fn("schedule_notification", "Call the person back when a task ends (only if callbacks are on).",
        {"task_id": {"type": "string"}, **IDEM}, ["task_id", "idempotency_key"]),
]
NAMES = {t["name"] for t in TOOLS}
NEEDS = {"submit_task": "submit", "cancel_task": "cancel", "resume_task": "submit", "schedule_notification": "submit"}
IDEMPOTENT = {"submit_task", "cancel_task", "resume_task", "request_approval", "schedule_notification"}


class Session:
    """One voice call's authority: its scopes (from the grant), and what its vendor may be shown."""

    def __init__(self, scopes, store, ci=None, uid=None, call_id: str = ""):
        self.scopes, self.store, self.ci, self.uid, self.call_id = set(scopes), store, ci, uid, call_id

    def may_see_content(self) -> bool:
        return bool(self.ci and self.uid and VENDOR in self.ci.authorized_vendors(self.uid))


def call(session: Session, name: str, raw_args: str | dict) -> dict:
    """One tool call from the voice model: checked, done once, answered as JSON-able data. Never raises."""
    try:
        args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args or {})
    except ValueError:
        return {"ok": False, "error": "arguments are not JSON"}
    if name not in NAMES:
        return {"ok": False, "error": f"no tool {name!r}"}
    need = NEEDS.get(name, "read")
    if need not in session.scopes:
        return {"ok": False, "error": f"this call may not {need}: that is done at the terminal"}
    key = None
    if name in IDEMPOTENT:
        k = str(args.get("idempotency_key") or "").strip()
        if not k:
            return {"ok": False, "error": "an idempotency_key is required"}
        key = f"{session.call_id}:{name}:{k}"
        row = session.store.x("SELECT body FROM phone_idem WHERE key=?", (key,))
        if row:
            return {**(session.store.open(row[0][0], f"idem:{key}") or {}), "repeat": True}
    try:
        out = HANDLERS[name](session, args)
    except Exception as e:   # said to the caller as a state, never a crash of the call
        out = {"ok": False, "error": f"{type(e).__name__}: {str(e)[:200]}"}
    if key is not None:
        with session.store.lock:
            session.store.db.execute("INSERT OR IGNORE INTO phone_idem (key, t, body) VALUES (?,?,?)",
                                     (key, time.time(), session.store.seal(out, f"idem:{key}")))
    return out


# ------------------------------------------------------------------ the handlers, each over existing infrastructure
def _here(session: Session, workspace: str | None):
    """The authorized project named `workspace` (as list_workspaces names it), or None."""
    if not workspace or session.ci is None:
        return None
    from .. import terminal as T
    from ..workspace import Workspace
    for a in Workspace(session.ci).active_auths(session.uid, None, "workspace"):
        p = session.ci.store.query("SELECT name FROM projects WHERE id=?", (a["project_id"],))
        if p and p[0]["name"] == workspace:
            from pathlib import Path
            return T._here(session.ci, session.uid, Path(a["spec"]["root"]))
    raise ValueError(f"no workspace named {workspace!r}: list_workspaces names them")


def _submit(session: Session, a: dict) -> dict:
    from .. import front
    here = _here(session, a.get("workspace"))
    r = front.route(a["request"], here)
    if r["route"] == "goal":
        res = front.goal_request(a["request"], r, front.Out(as_json=True), ci=session.ci, uid=session.uid, here=here,
                                 background=True)
    elif r["route"] == "kernel":
        res = front.kernel_request(a["request"], r, front.Out(as_json=True), background=True)
    else:   # a question: answered now, as data for the voice to say
        return _ask(session, a["request"])
    return {"ok": res.get("exit") == 0, "task_id": res.get("id"), "state": "queued" if res.get("exit") == 0 else "failed",
            "route": res["route"], "why": res["why"], "error": (res.get("error") or {}).get("message")}


def _ask(session: Session, q: str) -> dict:
    if not session.may_see_content():
        return {"ok": False, "error": "your consent does not let the voice model's vendor see your notes or memory: "
                                      "alter permissions provider openai on, at the terminal"}
    from .. import alter as A
    out = A.ask_result(session.ci, session.uid, None, q)
    return {"ok": True, "answer": out["answer"], "verified": False, "context": out["context"]}


def _plan(session: Session, a: dict) -> dict:
    from .. import front
    here = _here(session, a.get("workspace"))
    r = front.route(a["request"], here)
    return {"ok": True, "route": r["route"], "why": r["why"], "note": "nothing was done; submit_task does it"}


STATES = {"queued": "queued", "running": "running", "cancelling": "running", "done": "completed", "failed": "failed",
          "cancelled": "cancelled", "interrupted": "awaiting authorization"}


def task_state(session: Session, tid: str) -> dict:
    """A task's durable state, from the queue or the goal store: queued, running, verifying, completed (verified only),
    failed, cancelled, awaiting authorization, waiting for device."""
    from ..kernel import queue
    if tid.startswith("job_"):
        j = queue.job(session.store, tid)
        if j is None:
            return {"ok": False, "error": f"no task {tid}"}
        run = session.store.run(j["run"]) if j.get("run") else None
        verified = bool(run and run.get("verified"))
        state = STATES.get(j["status"], j["status"])
        if j["status"] == "running" and not queue.is_live(session.store.path.parent.parent if session.store.path else None):
            state = "waiting for device"
        if state == "completed" and not verified:
            state = "completed, not verified"
        return {"ok": True, "task_id": tid, "state": state, "verified": verified, "outcome": j.get("outcome")}
    if tid.startswith("goal_") and session.ci is not None:
        from .. import goals as G
        gs = G.GoalStore(session.ci)
        g = gs.get(session.uid, tid)
        v = (g.payload.get("verification") or {}).get("verdict")
        state = {"waiting_approval": "awaiting authorization", "waiting_answer": "awaiting authorization",
                 "done": "completed" if v == "verified" else "completed, not verified", "queued": "queued",
                 "running": "running", "paused": "paused", "unverified": "completed, not verified",
                 "failed": "failed", "stopped": "cancelled", "cancelled": "cancelled"}.get(g.status, g.status)
        return {"ok": True, "task_id": tid, "state": state, "verified": v == "verified", "shown": gs.shown_status(g)}
    return {"ok": False, "error": f"no task {tid}: a task id starts job_ or goal_"}


def _inspect(session: Session, a: dict) -> dict:
    return task_state(session, a["task_id"])


def _cancel(session: Session, a: dict) -> dict:
    from ..kernel import queue
    tid = a["task_id"]
    if tid.startswith("job_"):
        said = queue.cancel(session.store, tid)
        return {"ok": said.startswith(("cancelled", "cancelling")), "said": said}
    if tid.startswith("goal_") and session.ci is not None:
        import contextlib
        import io

        from .. import alter as A
        from .. import goals as G
        g = G.GoalStore(session.ci).get(session.uid, tid)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            rc = A._event(session.ci, session.uid, g, "cancel")   # as `alter cancel GOAL`: a live goal stops at its next step
        return {"ok": rc == 0, "said": "cancelled" if rc == 0 else "it could not be cancelled"}
    return {"ok": False, "error": f"no task {tid}"}


def _resume(session: Session, a: dict) -> dict:
    from ..kernel import queue
    tid = a["task_id"]
    if tid.startswith("job_"):
        said = queue.retry(session.store, tid)
        return {"ok": said == "queued", "said": said}
    return {"ok": False, "error": "a goal is resumed at the terminal (mayank resume GOAL): it may write"}


def _workspaces(session: Session, a: dict) -> dict:
    if session.ci is None:
        return {"ok": True, "workspaces": []}
    from ..workspace import Workspace
    out = []
    for w in Workspace(session.ci).active_auths(session.uid, None, "workspace"):
        p = session.ci.store.query("SELECT name FROM projects WHERE id=?", (w["project_id"],))
        out.append({"name": p[0]["name"] if p else w["project_id"], "can_write": bool(w["spec"].get("allow_write"))})
    return {"ok": True, "workspaces": out}


def _device(session: Session, a: dict) -> dict:
    from ..kernel import queue
    home = session.store.path.parent.parent if session.store.path else None
    c = queue.counts(session.store)
    return {"ok": True, "device": "this Mac", "online": True, "background_worker": bool(home and queue.is_live(home)),
            "queued": c.get("queued", 0), "running": c.get("running", 0) + c.get("cancelling", 0)}


def _result(session: Session, a: dict) -> dict:
    st = task_state(session, a["task_id"])
    if not st.get("ok") or not st.get("verified"):
        return {**st, "answer": None, "note": "not verified, so no result is given as done"}
    if not session.may_see_content():
        return {**st, "answer": None, "note": "verified; its words stay on this Mac (consent): read it at the terminal"}
    from ..kernel import queue
    j = queue.job(session.store, a["task_id"]) if a["task_id"].startswith("job_") else None
    run = session.store.run(j["run"]) if j and j.get("run") else None
    return {**st, "answer": (run or {}).get("answer")}


def _memory(session: Session, a: dict) -> dict:
    if not session.may_see_content():
        return {"ok": False, "error": "your consent does not let the voice model's vendor see your memory"}
    # privacy finding 1: the same guard as every other path to a vendor (SECRET, sensitivity ceiling, source grants,
    # instruction holds, lineage), then the credential tripwire; only what passes goes to the voice model.
    # recall (current records only, with provenance) chooses; the guard decides what may be said.
    from ..recall import recall
    from ..sovereignty.credentials import find_credentials
    hits = recall(session.ci, session.uid, a["query"], k=25)
    by_id = {h.item_id: h for h in hits}
    items = [it for it in (session.ci.store.get_item(h.item_id) for h in hits) if it is not None]
    dec = session.ci.egress.filter(session.uid, items, VENDOR, "realtime", ref=f"phone:{session.call_id}"[:60])
    ok = [i for i in dec.allowed if not find_credentials(i.content)][:5]
    return {"ok": True, "items": [{"text": i.content[:300], "kind": i.kind, "trust": by_id[i.id].trust,
                                   "recorded_at": by_id[i.id].recorded_at[:10], "conflicted": by_id[i.id].conflicted}
                                  for i in ok],
            "withheld": len(hits) - len(ok)}


def _approval(session: Session, a: dict) -> dict:
    nid = "apr_" + uuid.uuid4().hex[:12]
    with session.store.lock:
        session.store.db.execute("INSERT INTO phone_notify (id, t, status, ref, body) VALUES (?,?,?,?,?)",
                                 (nid, time.time(), "approval requested", None,
                                  session.store.seal({"what": a["what"], "call": session.call_id}, f"notify:{nid}")))
    return {"ok": True, "request_id": nid, "note": "recorded; only the person approves it, at the terminal: mayank tasks"}


def _notify(session: Session, a: dict) -> dict:
    from . import config
    if not config.load().get("callbacks"):
        return {"ok": False, "error": "callbacks are off: mayank voice setup turns them on"}
    nid = "ntf_" + uuid.uuid4().hex[:12]
    with session.store.lock:
        session.store.db.execute("INSERT INTO phone_notify (id, t, status, ref, body) VALUES (?,?,?,?,?)",
                                 (nid, time.time(), "callback when done", a["task_id"],
                                  session.store.seal({"call": session.call_id}, f"notify:{nid}")))
    return {"ok": True, "notification_id": nid, "note": "a call back when the task ends, within quiet hours and limits"}


HANDLERS = {"submit_task": _submit, "plan_task": _plan, "inspect_task": _inspect, "cancel_task": _cancel,
            "resume_task": _resume, "list_workspaces": _workspaces, "inspect_device": _device,
            "retrieve_verified_result": _result, "search_authorized_memory": _memory, "request_approval": _approval,
            "schedule_notification": _notify}
