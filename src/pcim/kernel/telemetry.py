"""What MAYANK's view reads about the kernel: the twenty agents, recent runs and the events since a cursor, straight
from kernel.db (which `mayank` writes). Read-only. Nothing here is made up: no run, no events."""
from __future__ import annotations

import math
import threading
from pathlib import Path

from .agents import AGENT_TYPES
from .core import Store, own_key
from . import decide

_STORES: dict[str, Store] = {}
_LOCK = threading.RLock()   # _store closes a stale view while holding it


def _store(home: Path) -> Store | None:
    db = home / "kernel" / "kernel.db"
    if not db.exists():
        _drop(str(db))
        return None
    key = f"{db}:{db.stat().st_ino}"   # a kernel.db erased and made again is a new file: never read through the old one
    with _LOCK:
        s = _STORES.get(key)
        if s is None:
            _drop(str(db))
            from ..sovereignty.crypto import KeyRing
            ring = KeyRing.load_or_create(home / "master.key", store=home / "pcim.db")
            s = _STORES[key] = Store(db, ring, lambda: own_key(home))
        return s


def _drop(prefix: str) -> None:
    with _LOCK:
        for k in [k for k in _STORES if k.startswith(prefix + ":")]:
            try:
                _STORES.pop(k).db.close()
            except Exception:   # closing a view is best effort; the file is what matters
                pass


def forget(home: Path) -> None:
    """Close this process's view of a home's kernel.db (before it is erased)."""
    _drop(str(home / "kernel" / "kernel.db"))


def redact(home: Path, item_ids: set) -> dict:
    """The kernel's saved turns whose answer rested on a deleted memory item (their `sent`) lose that answer, and
    its answer cache is cleared: it does not record what an answer rested on. Only for the identity the kernel
    belongs to (see `owner`): the caller checks."""
    from cryptography.exceptions import InvalidTag
    s = _store(home)
    if s is None or not item_ids:
        return {}
    n = 0
    with s.lock:
        for i, sid, body in s.x("SELECT id, session, body FROM turns"):
            try:
                b = s.open(body, f"turn:{sid}:{i}")
            except (InvalidTag, ValueError, TypeError):
                continue
            if isinstance(b, dict) and b.get("answer") and set(b.get("sent") or []) & item_ids:
                b = {**b, "answer": "", "redacted": True}
                s.db.execute("UPDATE turns SET body=? WHERE id=?", (s.seal(b, f"turn:{sid}:{i}"), i))
                n += 1
        cached = s.x("SELECT COUNT(*) FROM cache")[0][0]
        s.db.execute("DELETE FROM cache")
    return {"kernel_turns": n, "kernel_cache": cached}


def owner(ci, home: Path | None) -> str | None:
    """The identity the kernel's runs belong to: the one `mayank` runs as, the home's token. None if there is none."""
    if home is None:
        return None
    try:
        tok = (home / "token").read_text().strip()
    except OSError:
        return None
    return ci.user_for_token(tok) if tok else None


def export_runs(home: Path) -> list[dict]:
    """Every MAYANK run in a home's kernel.db, opened: its instruction, answer and status, and the events its agents
    recorded. A damaged run or event is marked "unreadable", never stopping the rest. Only for the identity the runs
    belong to (see `owner`): the caller checks."""
    from cryptography.exceptions import InvalidTag
    s = _store(home)
    if s is None:
        return []
    runs = {}
    for r in s.x("SELECT id, t, status, mode, cls, ms, cost, ok, agents, body FROM runs ORDER BY t"):
        try:
            runs[r[0]] = s._run_row(r) | {"events": []}
        except (InvalidTag, ValueError, TypeError):
            runs[r[0]] = {"id": r[0], "t": r[1], "status": r[2], "unreadable": True, "events": []}
    for e in s.x("SELECT id, run, t, kind, agent, data FROM events ORDER BY id"):
        if e[1] not in runs:
            continue
        item = {"id": e[0], "run": e[1], "t": e[2], "kind": e[3], "agent": e[4]}
        try:
            item["data"] = s.open(e[5], f"ev:{e[1]}:{e[3]}:{e[2]!r}")
        except (InvalidTag, ValueError, TypeError):
            item["data"], item["unreadable"] = None, True
        runs[e[1]]["events"].append(item)
    return list(runs.values())


def export_queue(home: Path) -> list[dict]:
    """Every background job in a home's kernel.db, opened: its instruction, options, status and the run it became. A
    damaged one is marked "unreadable". Only for the identity the runs belong to (see `owner`): the caller checks."""
    from . import queue
    s = _store(home)
    if s is None:
        return []
    return [queue._row(s, r) for r in s.x(f"SELECT {queue.COLUMNS} FROM queue ORDER BY t")]


def snapshot(home: Path | None, since: int = 0) -> dict:
    agents = [t.spec.card() for t in AGENT_TYPES]
    s = _store(home) if home is not None else None
    if s is None:
        return {"available": False, "agents": agents, "runs": [], "events": [], "cursor": 0,
                "note": "no kernel runs on this computer yet: try mayank do \"what is 15% of 80\""}
    for a in agents:
        n, mean, sd = s.duration(a["name"])
        a["runs"], a["median_ms"] = n, (round(math.exp(mean), 2) if n else None)
    top = s.x("SELECT COALESCE(MAX(id), 0) FROM events")[0][0]
    if since <= 0:
        since = max(0, top - 400)          # the first look: the latest few runs' worth
    events = s.events(since=since, limit=600)
    pairs = s.forecasts()
    return {"available": True, "agents": agents, "runs": s.runs(12), "events": events, "cursor": events[-1]["id"] if events else top,
            "arms": s.arms(), "forecasts": len(pairs), "brier": decide.brier(pairs), "policy": s.policy()[0],
            "queue": {st: n for st, n in s.x("SELECT status, COUNT(*) FROM queue GROUP BY status")}, **background(home, s),
            "timings": _timings(s)}


def _timings(s: Store) -> dict:
    """Each plan's time and model calls per verified answer (kernel/timings.py), over the latest 500 runs."""
    from . import timings
    return timings.plan_timings(s)


def background(home: Path, s: Store) -> dict:
    """The background queue as the view shows it: whether the worker is alive, and the latest jobs, each with what it
    asked, how it stands (one recorded as running with no live worker reads as interrupted) and the run it became."""
    from . import queue
    live = queue.is_live(home)
    keep = ("id", "t", "status", "attempts", "run", "started", "finished", "outcome", "text", "mode", "cloud", "yes", "unreadable")
    jobs = [{k: j.get(k) for k in keep} | {"shown": queue.shown_status(j, live),
                                          "interrupted": j["status"] == "running" and not live} for j in queue.jobs(s, 12)]
    return {"worker": live, "jobs": jobs}
