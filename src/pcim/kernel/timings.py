"""How long each plan takes, and what it costs to get a verified answer from it, read from kernel.db's own runs.

For each plan (local, model, program, cite, ...), over the latest `limit` finished `do` runs:
- **n**: how many runs used it;
- **p50, p95, p99**: their time, by the nearest-rank method (the value at rank ceil(q * n), so every figure is a time
  some run actually took, never an interpolation). With fewer than FEW runs, `few` is set: p95 and p99 are then little
  more than the slowest run, and are shown as such;
- **verified**: how many ended with the status verified (not merely `ok`: a declined run's checks can pass);
- **calls**: model calls the runs made, counted from their `model.call` events, cached and deduplicated ones apart
  (they cost no time or money);
- **calls per verified** and **cost per verified**: model calls and dollars spent per verified answer, all of the
  plan's runs counted, so a failure's calls count against the plan. None when nothing was verified: no ratio is made up.

Runs still running or interrupted have no final time and are left out. `think` runs execute nothing and are left out.
A run whose record does not open is counted under `unreadable`, never guessed. Nothing here is made up: every number
is the runs' own."""
from __future__ import annotations

import math

FEW = 20
FINAL_LEFT_OUT = ("running", "interrupted")


def percentile(values: list[float], q: float) -> float | None:
    """Nearest rank: the smallest value with at least q of the values at or below it. None for no values."""
    if not values:
        return None
    xs = sorted(values)
    rank = max(1, math.ceil(q * len(xs)))
    return xs[min(rank, len(xs)) - 1]


def plan_timings(store, limit: int = 500) -> dict:
    """{"plans": [...], "runs": n, "unreadable": n}; plans by how many runs used them, most first."""
    from cryptography.exceptions import InvalidTag
    rows = store.x("SELECT id, status, ms, ok, cost, body FROM runs WHERE mode='do' AND ms IS NOT NULL "
                   f"AND status NOT IN ({','.join('?' * len(FINAL_LEFT_OUT))}) ORDER BY t DESC LIMIT ?", (*FINAL_LEFT_OUT, int(limit)))
    calls = _paid_calls(store, [r[0] for r in rows])
    by: dict[str, dict] = {}
    unreadable = 0
    for rid, status, ms, ok, cost, body in rows:
        try:
            plan = (store.open(body, f"run:{rid}") or {}).get("plan") or "none"
        except (InvalidTag, ValueError, TypeError):
            unreadable += 1
            continue
        g = by.setdefault(plan, {"plan": plan, "ms": [], "verified": 0, "calls": 0, "cost": 0.0})
        g["ms"].append(float(ms))
        g["verified"] += int(status == "verified")   # the status, not `ok`: a declined run's checks can pass
        g["calls"] += calls.get(rid, 0)
        g["cost"] += float(cost or 0.0)
    plans = []
    for g in by.values():
        n, v = len(g["ms"]), g["verified"]
        plans.append({"plan": g["plan"], "n": n, "p50": percentile(g["ms"], 0.50), "p95": percentile(g["ms"], 0.95),
                      "p99": percentile(g["ms"], 0.99), "verified": v, "calls": g["calls"],
                      "calls_per_verified": round(g["calls"] / v, 2) if v else None,
                      "cost_per_verified": round(g["cost"] / v, 6) if v else None, "few": n < FEW})
    plans.sort(key=lambda p: (-p["n"], p["plan"]))
    return {"plans": plans, "runs": len(rows) - unreadable, "unreadable": unreadable}


def _paid_calls(store, ids: list[str]) -> dict[str, int]:
    """Model calls per run that asked a model: one answered from the cache, or by a call already in flight, is recorded
    but asked nothing, so it is not counted. A call whose record does not open is counted (it may have been paid)."""
    from cryptography.exceptions import InvalidTag
    out: dict[str, int] = {}
    for i in range(0, len(ids), 500):
        chunk = ids[i:i + 500]
        q = f"SELECT run, kind, t, data FROM events WHERE kind='model.call' AND run IN ({','.join('?' * len(chunk))})"
        for run, kind, t, data in store.x(q, tuple(chunk)):
            try:
                d = store.open(data, f"ev:{run}:{kind}:{t!r}") or {}
            except (InvalidTag, ValueError, TypeError):
                d = {}
            if not (d.get("cached") or d.get("deduplicated")):
                out[run] = out.get(run, 0) + 1
    return out


def fmt_ms(ms: float | None) -> str:
    """A time for people: 840 ms, 9.4 s, 2 min 5 s; a dash for none."""
    if ms is None:
        return "–"
    if ms < 1000:
        return f"{ms:.0f} ms"
    if ms < 60_000:
        return f"{ms / 1000:.1f} s"
    m, s = divmod(round(ms / 1000), 60)
    return f"{m} min {s} s"


def lines(t: dict) -> list[str]:
    """`mayank status` and `mayank timings`: one line per plan."""
    out = []
    for p in t["plans"]:
        cpv = p["calls_per_verified"]
        per = f"{cpv:g} model call{'' if cpv == 1 else 's'} per verified" if cpv is not None else "none verified"
        cost = f" · ${p['cost_per_verified']:.4f} per verified" if p["cost_per_verified"] else ""
        few = f" (only {p['n']} run{'s' if p['n'] != 1 else ''}: p95 and p99 are near the slowest)" if p["few"] and p["n"] > 1 else ""
        out.append(f"{p['plan']:9} {p['n']:4d} run{' ' if p['n'] == 1 else 's'} · p50 {fmt_ms(p['p50'])} · p95 {fmt_ms(p['p95'])} · p99 {fmt_ms(p['p99'])}"
                   f" · verified {p['verified']}/{p['n']} · {per}{cost}{few}")
    if t.get("unreadable"):
        out.append(f"{t['unreadable']} run(s) could not be opened and are not counted")
    return out
