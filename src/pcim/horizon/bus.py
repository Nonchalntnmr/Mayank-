"""The session: one log of what MAYANK is doing, shared by every window onto it.

The terminal (`mayank`) and the page (`mayank cockpit`, /mayank) are two windows onto one runtime. Each
writes what it does here, and each reads what the other wrote, so a question asked in one lights the
other. The log lives in the person's store as a policy state, sealed with their key like every other
record (store.update_policy_state: a read-modify-write under a database write lock, so the CLI and the
server appending at the same moment cannot lose an event). It keeps the newest RING events.

An event is a fact about the runtime, never an animation cue invented for the screen:

    intent        a question was submitted (its subject words; the text stays in the exchange record)
    retrieve      records the store's embedder and word match found for it, with their scores
    orchestrate   the routing plan: the chosen model and its fallbacks (no model called yet)
    answer        a model answered: which one, what it cost, which records were sent with it
    claims        the answer split into claims
    verify        one claim's verification state changed (sourced, unsupported, agreed, disputed)
    contradiction a claim's support is itself contested (a conflicting memory, or a model disputes it)
    correction    a correction to a claim was recorded, beside the original (never over it)
    execute       an action ALTER took (from the audit chain: a tool call, a goal step)
    objective     an ambition compiled into an objective: goal, readings, outcomes, criteria, steps, questions
    learned       the person said whether an answer worked; what MAYANK's belief was before and after
    complete      the work for one question is finished
    halt, resume  the stop-all switch, from either window
    error         a step failed; what failed and why, in one line

One event is local (Bus.local): it reaches this process's windows and is never written to the log.

    partial       the answer so far, while the model is still writing it (dozens a second; the `answer` event
                  that follows carries the whole of it)

`forget` removes the whole log (the person controls what is retained; `mayank forget session`).
"""
from __future__ import annotations

import datetime as dt
import json
import threading

STATE = "mayank.session"
RING = 400
KINDS = ("intent", "retrieve", "orchestrate", "answer", "claims", "verify", "contradiction", "correction",
         "execute", "complete", "halt", "resume", "error", "objective", "learned")
LOCAL = ("partial",)
TEXT_MAX = 1200
_local = threading.Lock()


def _clip(v):
    if isinstance(v, str):
        return v if len(v) <= TEXT_MAX else v[: TEXT_MAX - 1] + "…"
    if isinstance(v, dict):
        return {str(k): _clip(x) for k, x in list(v.items())[:60]}
    if isinstance(v, (list, tuple)):
        return [_clip(x) for x in list(v)[:80]]
    if v is None or isinstance(v, (bool, int, float)):
        return v
    return str(v)[:TEXT_MAX]


def _load(raw) -> dict:
    if not raw:
        return {"format": "mayank-session/1", "seq": 0, "events": []}
    try:
        doc = json.loads(raw)
    except (TypeError, ValueError):
        return {"format": "mayank-session/1", "seq": 0, "events": []}
    doc.setdefault("seq", 0)
    doc.setdefault("events", [])
    return doc


KEEP_REDACTED = ("kind", "origin", "ts", "seq", "interaction", "served_by", "cost_usd", "seconds", "test_double",
                 "withheld", "follows")


def redact(ci, uid: str, item_ids: set) -> int:
    """The session log without what deleted memory items said: the answer that rested on one (its `sent`) and every
    other event of the same question keep only their kind, time and numbers. Returns how many events changed."""
    if not item_ids:
        return 0
    loaded = ci.store.load_policy_state(uid, STATE)
    if not loaded or not any(e.get("kind") == "answer" and set(e.get("sent") or []) & item_ids
                             for e in _load(loaded[1])["events"]):
        return 0
    box = {"n": 0}

    def apply(cur):
        doc = _load(cur)
        hit = {e.get("interaction") for e in doc["events"]
               if e.get("kind") == "answer" and set(e.get("sent") or []) & item_ids and e.get("interaction")}
        for i, e in enumerate(doc["events"]):
            if e.get("interaction") in hit and not e.get("redacted"):
                doc["events"][i] = {k: v for k, v in e.items() if k in KEEP_REDACTED} | {"redacted": True}
                box["n"] += 1
        return json.dumps(doc, separators=(",", ":")).encode()

    with _local:
        ci.store.update_policy_state(uid, STATE, apply, note="MAYANK session: a memory item was deleted")
    return box["n"]


class Bus:
    """The session log of one person. In-process listeners hear each event at once; other processes
    read it with `since` (the page polls /v1/mayank/session, the terminal polls the store)."""

    def __init__(self, ci, uid: str, origin: str):
        self.ci, self.uid, self.origin = ci, uid, origin
        self._listeners: list = []

    def listen(self, fn) -> None:
        self._listeners.append(fn)

    def emit(self, kind: str, **data) -> dict:
        if kind not in KINDS:
            raise ValueError(f"unknown session event {kind!r}")
        ev = {"kind": kind, "origin": self.origin, "ts": dt.datetime.now(dt.timezone.utc).isoformat(),
              **{k: _clip(v) for k, v in data.items()}}

        def apply(cur):
            doc = _load(cur)
            doc["seq"] = int(doc["seq"]) + 1
            ev["seq"] = doc["seq"]
            doc["events"] = (doc["events"] + [ev])[-RING:]
            return json.dumps(doc, separators=(",", ":")).encode()

        with _local:
            self.ci.store.update_policy_state(self.uid, STATE, apply, note="MAYANK session")
        for fn in list(self._listeners):
            try:
                fn(ev)
            except Exception:   # a window that fails to draw must not stop the runtime
                pass
        return ev

    def local(self, kind: str, **data) -> dict:
        """An event for this process's windows only (LOCAL), never stored: it carries no seq."""
        if kind not in LOCAL:
            raise ValueError(f"unknown local event {kind!r}")
        ev = {"kind": kind, "origin": self.origin, "local": True, **data}
        for fn in list(self._listeners):
            try:
                fn(ev)
            except Exception:   # a window that fails to draw must not stop the runtime
                pass
        return ev

    def since(self, after: int = 0, limit: int = 200) -> dict:
        return since(self.ci, self.uid, after, limit)


def since(ci, uid: str, after: int = 0, limit: int = 200) -> dict:
    loaded = ci.store.load_policy_state(uid, STATE)
    doc = _load(loaded[1] if loaded else None)
    evs = [e for e in doc["events"] if int(e.get("seq", 0)) > int(after)][: max(1, min(limit, RING))]
    return {"events": evs, "cursor": int(doc["seq"]), "kept": len(doc["events"]), "ring": RING}


def wait_since(ci, uid: str, after: int = 0, wait: float = 0.0, poll: float = 0.35, limit: int = 200) -> dict:
    """`since`, waiting up to `wait` seconds (at most 25) for the first new event (a long poll)."""
    import time
    deadline = time.monotonic() + max(0.0, min(float(wait), 25.0))
    while True:
        got = since(ci, uid, after, limit)
        if got["events"] or time.monotonic() >= deadline:
            return got
        time.sleep(poll)


def forget(ci, uid: str) -> int:
    """Remove the session log. Returns how many stored versions were deleted."""
    n = ci.store.delete_policy_states(uid, STATE)
    ci.audit.append(uid, "mayank.session.forget", versions=n)
    return n
