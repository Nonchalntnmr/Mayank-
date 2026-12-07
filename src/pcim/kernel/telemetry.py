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


def owner(ci, home: Path | None) -> str | None:
    """The identity the kernel's runs belong to: the one `mayank` runs as, the home's token. None if there is none."""
    if home is None:
        return None
    try:
        tok = (home / "token").read_text().strip()
    except OSError:
        return None
    return ci.user_for_token(tok) if tok else None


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
            "arms": s.arms(), "forecasts": len(pairs), "brier": decide.brier(pairs), "policy": s.policy()[0]}
