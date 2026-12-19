"""MAYANK's kernel, the core: the agent contract, the store, the event bus and the scheduler.

An instruction becomes a graph of agent tasks. Each agent declares what it reads from the run's shared
state and what it writes; the graph's edges follow from that, so agents that do not depend on each
other run side by side. The scheduler runs the graph on a bounded pool, longest remaining path first
(critical-path priority), with a time limit and a bounded number of retries per task. A task may carry
speculative copies: the first good answer wins and the others are cancelled. What depended on a task
that failed for good is skipped, not run on missing input (failure isolation).

Every transition is an event in kernel.db (SQLite in WAL mode). The dashboard and `mayank status` read
those events, so what they show is what happened. Text that came from the person (the instruction,
answers, context) is sealed with a data key wrapped by ALTER's own master key; names, counts and
timings are kept plain so they can be measured.
"""
from __future__ import annotations

import asyncio
import base64
import concurrent.futures
import hashlib
import json
import math
import sqlite3
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable

from cryptography.exceptions import InvalidTag

from ..sovereignty.crypto import KeyRing, seal, unseal

if TYPE_CHECKING:   # for the annotation only: runtime imports core, not the other way round
    from .runtime import RunContext

GROUPS = ("cognition", "research", "execution", "evolution")
PERMISSIONS = frozenset({"read_memory", "write_memory", "read_files", "read_beliefs", "call_model", "run_goal"})


@dataclass(frozen=True)
class Budget:
    """What one call of an agent may use. A deterministic agent makes no model calls."""
    seconds: float = 20.0
    model_calls: int = 0
    usd: float = 0.0
    retries: int = 1


@dataclass(frozen=True)
class Spec:
    number: int
    name: str
    group: str
    does: str
    needs: tuple[str, ...]            # keys of the run's state it must have
    gives: tuple[str, ...]            # keys it writes (it may write no others)
    optional: tuple[str, ...] = ()    # keys it reads when an agent in the coalition gives them
    permissions: frozenset[str] = frozenset()
    budget: Budget = Budget()
    uses_model: bool = False          # it can use a model; without one it does what it can, and says so
    core: bool = False                # in every coalition: the run cannot go without it

    def card(self) -> dict:
        return {"number": self.number, "name": self.name, "group": self.group, "does": self.does,
                "needs": list(self.needs), "optional": list(self.optional), "gives": list(self.gives),
                "permissions": sorted(self.permissions), "uses_model": self.uses_model, "core": self.core,
                "budget": {"seconds": self.budget.seconds, "model_calls": self.budget.model_calls,
                           "usd": self.budget.usd, "retries": self.budget.retries}}


@dataclass
class Result:
    ok: bool
    out: dict = field(default_factory=dict)
    note: str = ""
    model: str | None = None
    cost_usd: float = 0.0
    gain: float = 0.0                 # the agent's measured effect on this run, credited to its value
    ms: float = 0.0
    attempts: int = 1


class Agent:
    spec: Spec

    def run(self, ctx: "RunContext") -> Result:   # pragma: no cover - each of the twenty implements it
        raise NotImplementedError


# ------------------------------------------------------------------ the store
SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v BLOB);
CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, t REAL, status TEXT, mode TEXT, cls TEXT,
    ms REAL, cost REAL, ok INTEGER, agents INTEGER, body BLOB);
CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, run TEXT, t REAL, kind TEXT,
    agent TEXT, data BLOB);
CREATE INDEX IF NOT EXISTS events_run ON events(run);
CREATE TABLE IF NOT EXISTS arms (ctx TEXT, arm TEXT, a REAL, b REAL, n INTEGER, lat_n INTEGER,
    lat_mean REAL, lat_m2 REAL, cost REAL, PRIMARY KEY (ctx, arm));
CREATE TABLE IF NOT EXISTS durations (agent TEXT PRIMARY KEY, n INTEGER, mean REAL, m2 REAL);
CREATE TABLE IF NOT EXISTS forecasts (run TEXT PRIMARY KEY, t REAL, cls TEXT, p REAL, outcome INTEGER, plan TEXT, p_raw REAL);
CREATE TABLE IF NOT EXISTS value (agent TEXT, cls TEXT, n INTEGER, gain REAL, PRIMARY KEY (agent, cls));
CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, t REAL, data BLOB);
CREATE TABLE IF NOT EXISTS policies (version INTEGER PRIMARY KEY, t REAL, data TEXT, active INTEGER, note TEXT);
CREATE TABLE IF NOT EXISTS queue (id TEXT PRIMARY KEY, t REAL, status TEXT, attempts INTEGER, run TEXT,
    started REAL, finished REAL, outcome TEXT, body BLOB);
CREATE TABLE IF NOT EXISTS turns (id INTEGER PRIMARY KEY AUTOINCREMENT, session TEXT, t REAL, route TEXT, ref TEXT,
    status TEXT, body BLOB);
CREATE INDEX IF NOT EXISTS turns_session ON turns(session);
CREATE TABLE IF NOT EXISTS phone_seen (id TEXT PRIMARY KEY, t REAL);
CREATE TABLE IF NOT EXISTS phone_grants (id TEXT PRIMARY KEY, call TEXT, t REAL, expires REAL, used REAL, rt_call TEXT, body BLOB);
CREATE TABLE IF NOT EXISTS phone_pin (caller TEXT PRIMARY KEY, fails INTEGER, locked_until REAL);
CREATE TABLE IF NOT EXISTS phone_idem (key TEXT PRIMARY KEY, t REAL, body BLOB);
CREATE TABLE IF NOT EXISTS phone_notify (id TEXT PRIMARY KEY, t REAL, status TEXT, ref TEXT, body BLOB);
"""


def own_key(home: Path) -> KeyRing | None:
    """The kernel's own key (kernel/master.key), made only when it ran before ALTER was set up; None otherwise. Read
    from the file itself: PCIM_MASTER_KEY stands for ALTER's key, never for this one."""
    path = home / "kernel" / "master.key"
    if not path.is_file():
        return None
    if path.stat().st_mode & 0o077:
        raise PermissionError(f"{path} is readable by other users; run chmod 600")
    return KeyRing(base64.urlsafe_b64decode(path.read_bytes().strip()))


def open_store(home: Path, *, use_alter: bool = True) -> "Store":
    """kernel.db under the key `Kernel.open` uses, without ALTER itself: ALTER's key when it is set up (a token and its
    store), the kernel's own otherwise. Queueing a job needs only this (core's import, not the engine's)."""
    tok, db = home / "token", home / "pcim.db"
    if use_alter and tok.exists() and db.exists():
        ring, former = KeyRing.load_or_create(home / "master.key", store=db), (lambda: own_key(home))
    else:
        ring, former = KeyRing.load_or_create(home / "kernel" / "master.key"), None
    return Store(home / "kernel" / "kernel.db", ring, former)


ARM_DISCOUNT = 0.98   # per checked outcome: evidence older than ~50 outcomes counts for little


class Store:
    """kernel.db. One connection shared by the scheduler's threads, guarded by a lock."""

    def __init__(self, path: Path | None, keyring: KeyRing | None = None,
                 former: Callable[[], KeyRing | None] | None = None):
        self.path = path
        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path) if path else ":memory:", check_same_thread=False, isolation_level=None)
        self.lock = threading.RLock()
        with self.lock:
            if path is not None:
                self.db.execute("PRAGMA journal_mode=WAL")
                self.db.execute("PRAGMA synchronous=NORMAL")
            self.db.executescript(SCHEMA)
        self.ring = keyring or KeyRing.ephemeral()
        self.dek = self._dek(former)
        with self.lock:
            self._forecast_plans()

    def _dek(self, former: Callable[[], KeyRing | None] | None = None) -> bytes:
        """kernel.db's data key. `former` gives the kernel's own key, which wraps it when the kernel ran before ALTER was
        set up; it is asked for only when the current key fails. The data key is then wrapped again under the current
        key, once, so ALTER's master key opens kernel.db as it opens pcim.db (and a backup restores with that one key).
        A read-only view may be the one that does it. The former key file is left where it is."""
        with self.lock:
            row = self.db.execute("SELECT v FROM meta WHERE k='dek'").fetchone()
            if row:
                try:
                    return self.ring.unwrap(row[0])
                except InvalidTag:
                    ring = former() if former else None
                    if ring is None:
                        raise
                    dek = ring.unwrap(row[0])
                    self.db.execute("UPDATE meta SET v=? WHERE k='dek'", (self.ring.wrap(dek),))
                    return dek
            dek, wrapped = self.ring.new_dek()
            self.db.execute("INSERT INTO meta (k, v) VALUES ('dek', ?)", (wrapped,))
            return dek

    def x(self, sql: str, args: tuple = ()) -> list[tuple]:
        with self.lock:
            return self.db.execute(sql, args).fetchall()

    def seal(self, obj: Any, rid: str) -> bytes:
        return seal(self.dek, json.dumps(obj, separators=(",", ":"), default=str).encode(), rid)

    def open(self, blob: bytes | None, rid: str) -> Any:
        return None if blob is None else json.loads(unseal(self.dek, blob, rid))

    # runs
    def add_run(self, run: str, instruction: str, mode: str) -> None:
        t = time.time()
        self.x("INSERT INTO runs (id, t, status, mode, cls, ms, cost, ok, agents, body) VALUES (?,?,?,?,?,?,?,?,?,?)",
               (run, t, "running", mode, None, None, 0.0, None, 0, self.seal({"instruction": instruction}, f"run:{run}")))

    def finish_run(self, run: str, *, status: str, ok: bool | None, cls: str | None, ms: float, cost: float,
                   agents: int, body: dict) -> None:
        self.x("UPDATE runs SET status=?, ok=?, cls=?, ms=?, cost=?, agents=?, body=? WHERE id=?",
               (status, None if ok is None else int(ok), cls, ms, cost, agents, self.seal(body, f"run:{run}"), run))

    def run(self, run: str) -> dict | None:
        rows = self.x("SELECT id, t, status, mode, cls, ms, cost, ok, agents, body FROM runs WHERE id=?", (run,))
        return self._run_row(rows[0]) if rows else None

    def runs(self, limit: int = 20) -> list[dict]:
        rows = self.x("SELECT id, t, status, mode, cls, ms, cost, ok, agents, body FROM runs ORDER BY t DESC LIMIT ?", (limit,))
        return [self._run_row(r) for r in rows]

    def _run_row(self, r: tuple) -> dict:
        body = self.open(r[9], f"run:{r[0]}") or {}
        return {"id": r[0], "t": r[1], "status": r[2], "mode": r[3], "cls": r[4], "ms": r[5], "cost": r[6],
                "ok": None if r[7] is None else bool(r[7]), "agents": r[8], **body}

    # events
    def add_event(self, run: str, kind: str, agent: str | None, data: dict) -> int:
        t = time.time()
        with self.lock:
            cur = self.db.execute("INSERT INTO events (run, t, kind, agent, data) VALUES (?,?,?,?,?)",
                                  (run, t, kind, agent, self.seal(data, f"ev:{run}:{kind}:{t!r}")))
            return int(cur.lastrowid)

    def events(self, since: int = 0, run: str | None = None, limit: int = 500) -> list[dict]:
        q, args = "SELECT id, run, t, kind, agent, data FROM events WHERE id > ?", [since]
        if run is not None:
            q += " AND run = ?"
            args.append(run)
        rows = self.x(q + " ORDER BY id LIMIT ?", (*args, limit))
        return [{"id": r[0], "run": r[1], "t": r[2], "kind": r[3], "agent": r[4],
                 "data": self.open(r[5], f"ev:{r[1]}:{r[3]}:{r[2]!r}")} for r in rows]

    # model arms: Beta(a, b) on verified success, and log-normal latency (Welford on log ms)
    def arm(self, ctx: str, arm: str) -> dict:
        rows = self.x("SELECT a, b, n, lat_n, lat_mean, lat_m2, cost FROM arms WHERE ctx=? AND arm=?", (ctx, arm))
        if not rows:
            return {"a": 1.0, "b": 1.0, "n": 0, "lat_n": 0, "lat_mean": 0.0, "lat_m2": 0.0, "cost": 0.0}
        a, b, n, ln, lm, l2, c = rows[0]
        return {"a": a, "b": b, "n": n, "lat_n": ln, "lat_mean": lm, "lat_m2": l2, "cost": c}

    def update_arm(self, ctx: str, arm: str, ok: bool | None, ms: float | None, cost: float) -> dict:
        """`ok` is True or False for a checked outcome. None means nothing could check it: no observation of success,
        so a and b stay as they were (latency and cost are still measured). A checked outcome first discounts the
        evidence already held toward the prior (ARM_DISCOUNT), so a model that changed is learned again."""
        with self.lock:
            s = self.arm(ctx, arm)
            if ok is not None:
                s["a"] = 1.0 + ARM_DISCOUNT * (s["a"] - 1.0) + (1.0 if ok else 0.0)
                s["b"] = 1.0 + ARM_DISCOUNT * (s["b"] - 1.0) + (0.0 if ok else 1.0)
            s["n"] += 1
            s["cost"] += (cost - s["cost"]) / s["n"]
            if ms is not None and ms > 0:
                s["lat_n"], s["lat_mean"], s["lat_m2"] = welford(s["lat_n"], s["lat_mean"], s["lat_m2"], math.log(ms))
            self.x("INSERT OR REPLACE INTO arms (ctx, arm, a, b, n, lat_n, lat_mean, lat_m2, cost) VALUES (?,?,?,?,?,?,?,?,?)",
                   (ctx, arm, s["a"], s["b"], s["n"], s["lat_n"], s["lat_mean"], s["lat_m2"], s["cost"]))
            return s

    def arms(self) -> list[dict]:
        rows = self.x("SELECT ctx, arm, a, b, n, lat_n, lat_mean, lat_m2, cost FROM arms ORDER BY ctx, arm")
        return [{"ctx": r[0], "arm": r[1], "a": r[2], "b": r[3], "n": r[4], "p_mean": r[2] / (r[2] + r[3]),
                 "ms_median": math.exp(r[6]) if r[5] else None, "cost": r[8]} for r in rows]

    # how long each agent takes (log-normal)
    def duration(self, agent: str) -> tuple[int, float, float]:
        rows = self.x("SELECT n, mean, m2 FROM durations WHERE agent=?", (agent,))
        if not rows or rows[0][0] == 0:
            return 0, 0.0, 0.0
        n, mean, m2 = rows[0]
        return n, mean, math.sqrt(m2 / (n - 1)) if n > 1 else 0.0

    def record_duration(self, agent: str, ms: float) -> None:
        with self.lock:
            rows = self.x("SELECT n, mean, m2 FROM durations WHERE agent=?", (agent,))
            n, mean, m2 = rows[0] if rows else (0, 0.0, 0.0)
            n, mean, m2 = welford(n, mean, m2, math.log(max(ms, 0.01)))
            self.x("INSERT OR REPLACE INTO durations (agent, n, mean, m2) VALUES (?,?,?,?)", (agent, n, mean, m2))

    def expected_ms(self, agent: str, prior_ms: float) -> float:
        """The expected time, robustly. Durations can be bimodal (a local solve in 0.1 ms, a model reading in 2 s): the
        log-normal mean exp(mu + sd^2 / 2) then explodes with sd, so the spread counted is capped at one log unit and the
        result at ten minutes."""
        n, mean, sd = self.duration(agent)
        if n == 0:
            return prior_ms
        w = n / (n + 3.0)   # shrink toward the prior while there is little data
        est = math.exp(mean + min(sd, 1.0) ** 2 / 2)
        return min(600_000.0, w * est + (1 - w) * prior_ms)

    # forecasts: the kernel's own probability of success, scored once the outcome is known
    def add_forecast(self, run: str, cls: str, p: float, plan: str | None = None, raw: float | None = None) -> None:
        """`p` is the forecast as published (after any calibration); `raw` is what the correction is fitted to and applied to."""
        self.x("INSERT OR REPLACE INTO forecasts (run, t, cls, p, outcome, plan, p_raw) VALUES (?,?,?,?,NULL,?,?)",
               (run, time.time(), cls, p, plan, p if raw is None else raw))

    def plan_record(self, plan: str) -> tuple[int, int]:
        """How the settled runs of this plan ended: (verified, not)."""
        r = self.x("SELECT COALESCE(SUM(outcome), 0), COUNT(*) FROM forecasts WHERE plan=? AND outcome IS NOT NULL", (plan,))[0]
        return int(r[0]), int(r[1]) - int(r[0])

    def plan_records(self) -> dict[str, tuple[int, int]]:
        rows = self.x("SELECT plan, COALESCE(SUM(outcome), 0), COUNT(*) FROM forecasts WHERE outcome IS NOT NULL AND plan IS NOT NULL "
                      "AND plan <> '' GROUP BY plan ORDER BY COUNT(*) DESC")
        return {p: (int(s), int(n) - int(s)) for p, s, n in rows}

    def _forecast_plans(self) -> None:
        """Forecasts made before they recorded their plan: the column is added, and each one's plan is read back from its
        run, where the run can still be opened."""
        cols = {r[1] for r in self.db.execute("PRAGMA table_info(forecasts)")}
        if "plan" not in cols:
            self.db.execute("ALTER TABLE forecasts ADD COLUMN plan TEXT")
        if "p_raw" not in cols:
            self.db.execute("ALTER TABLE forecasts ADD COLUMN p_raw REAL")   # older rows: NULL, read back as the published p
        for (run,) in self.db.execute("SELECT run FROM forecasts WHERE plan IS NULL").fetchall():
            try:
                plan = (self.run(run) or {}).get("plan")
            except Exception:                    # a run that cannot be opened keeps its forecast, plan unknown
                plan = None
            self.db.execute("UPDATE forecasts SET plan=? WHERE run=?", (plan or "", run))   # "": looked for, not found

    def settle_forecast(self, run: str, outcome: bool) -> None:
        self.x("UPDATE forecasts SET outcome=? WHERE run=?", (int(outcome), run))

    def forecasts(self, cls: str | None = None) -> list[tuple[float, int]]:
        q = "SELECT p, outcome FROM forecasts WHERE outcome IS NOT NULL" + (" AND cls=?" if cls else "") + " ORDER BY t, rowid"
        return [(r[0], r[1]) for r in self.x(q, (cls,) if cls else ())]

    def raw_forecasts(self) -> list[tuple[float, int]]:
        """(raw forecast, outcome) in time order: what `decide.calibrate` must be fitted to, because the correction is applied to raw values."""
        return [(r[0], r[1]) for r in self.x("SELECT COALESCE(p_raw, p), outcome FROM forecasts WHERE outcome IS NOT NULL ORDER BY t, rowid")]

    # each agent's measured value, per class of task
    def credit(self, agent: str, cls: str, gain: float) -> None:
        with self.lock:
            rows = self.x("SELECT n, gain FROM value WHERE agent=? AND cls=?", (agent, cls))
            n, g = rows[0] if rows else (0, 0.0)
            self.x("INSERT OR REPLACE INTO value (agent, cls, n, gain) VALUES (?,?,?,?)", (agent, cls, n + 1, g + gain))

    def value(self, agent: str, cls: str) -> tuple[int, float]:
        rows = self.x("SELECT n, gain FROM value WHERE agent=? AND cls=?", (agent, cls))
        return (rows[0][0], rows[0][1] / rows[0][0]) if rows and rows[0][0] else (0, 0.0)

    # the semantic cache: results keyed by what produced them
    def cache_get(self, key: str, max_age_s: float = 7 * 86400) -> Any:
        rows = self.x("SELECT t, data FROM cache WHERE key=?", (key,))
        if not rows or time.time() - rows[0][0] > max_age_s:
            return None
        return self.open(rows[0][1], f"cache:{key}")

    def cache_put(self, key: str, obj: Any) -> None:
        self.x("INSERT OR REPLACE INTO cache (key, t, data) VALUES (?,?,?)", (key, time.time(), self.seal(obj, f"cache:{key}")))

    # versioned policies, with rollback
    def policy(self) -> tuple[int, dict]:
        rows = self.x("SELECT version, data FROM policies WHERE active=1 ORDER BY version DESC LIMIT 1")
        return (rows[0][0], json.loads(rows[0][1])) if rows else (0, {})

    def save_policy(self, data: dict, note: str, activate: bool) -> int:
        with self.lock:
            v = (self.x("SELECT COALESCE(MAX(version), 0) FROM policies")[0][0] or 0) + 1
            if activate:
                self.x("UPDATE policies SET active=0")
            self.x("INSERT INTO policies (version, t, data, active, note) VALUES (?,?,?,?,?)",
                   (v, time.time(), json.dumps(data, sort_keys=True), int(activate), note))
            return v

    def activate_policy(self, version: int) -> None:
        """Make `version` the active policy; version 0 is the built-in defaults (no stored row)."""
        with self.lock:
            if version == 0:
                self.x("UPDATE policies SET active=0")
                return
            if not self.x("SELECT 1 FROM policies WHERE version=?", (version,)):
                raise KeyError(f"no policy version {version}")
            self.x("UPDATE policies SET active=0")
            self.x("UPDATE policies SET active=1 WHERE version=?", (version,))

    def policies(self) -> list[dict]:
        return [{"version": r[0], "t": r[1], "active": bool(r[2]), "note": r[3]}
                for r in self.x("SELECT version, t, active, note FROM policies ORDER BY version")]


def welford(n: int, mean: float, m2: float, x: float) -> tuple[int, float, float]:
    n += 1
    d = x - mean
    mean += d / n
    m2 += d * (x - mean)
    return n, mean, m2


def key_of(*parts: Any) -> str:
    return hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()[:32]


# ------------------------------------------------------------------ the event bus
class Bus:
    """Events go to the store first (so nothing shown is lost), then to whoever listens in this process."""

    def __init__(self, store: Store):
        self.store = store
        self._subs: list[Callable[[dict], None]] = []
        self._lock = threading.Lock()

    def emit(self, run: str, kind: str, agent: str | None = None, **data: Any) -> int:
        eid = self.store.add_event(run, kind, agent, data)
        with self._lock:
            subs = list(self._subs)
        for fn in subs:
            try:
                fn({"id": eid, "run": run, "kind": kind, "agent": agent, "data": data, "t": time.time()})
            except Exception:   # a listener's failure never stops the run
                pass
        return eid

    def subscribe(self, fn: Callable[[dict], None]) -> Callable[[], None]:
        with self._lock:
            self._subs.append(fn)
        return lambda: self._subs.remove(fn) if fn in self._subs else None


# ------------------------------------------------------------------ the scheduler
@dataclass
class Node:
    name: str
    fn: Callable[[], Result]
    deps: set[str] = field(default_factory=set)            # must succeed first
    after: set[str] = field(default_factory=set)           # must finish first (any outcome): optional inputs
    est_ms: float = 10.0
    timeout_s: float = 20.0
    retries: int = 1
    speculative: list[Callable[[], Result]] = field(default_factory=list)   # copies raced against fn


def topo(nodes: dict[str, Node]) -> list[str]:
    indeg = {n: 0 for n in nodes}
    kids: dict[str, list[str]] = {n: [] for n in nodes}
    for n in nodes.values():
        for d in (n.deps | n.after):
            if d in nodes:
                indeg[n.name] += 1
                kids[d].append(n.name)
    order, ready = [], sorted(n for n, k in indeg.items() if k == 0)
    while ready:
        x = ready.pop(0)
        order.append(x)
        for k in kids[x]:
            indeg[k] -= 1
            if indeg[k] == 0:
                ready.append(k)
    if len(order) != len(nodes):
        raise ValueError(f"the task graph has a cycle among {sorted(set(nodes) - set(order))}")
    return order


def critical_path(nodes: dict[str, Node]) -> dict[str, float]:
    """For each task, the longest expected time from its start to the end of the graph."""
    kids: dict[str, list[str]] = {n: [] for n in nodes}
    for n in nodes.values():
        for d in (n.deps | n.after):
            if d in nodes:
                kids[d].append(n.name)
    cp: dict[str, float] = {}
    for name in reversed(topo(nodes)):
        cp[name] = nodes[name].est_ms + max((cp[k] for k in kids[name]), default=0.0)
    return cp


async def schedule(nodes: dict[str, Node], workers: int,
                   on: Callable[[str, str, dict], None] | None = None,
                   priority: str = "critical") -> dict[str, Result]:
    """Run the graph. `priority`: "critical" (longest remaining path first) or "fifo" (in graph order),
    so the two can be compared on the same work."""
    on = on or (lambda *a: None)
    cp = critical_path(nodes)
    order = {n: i for i, n in enumerate(topo(nodes))}
    rank = (lambda n: -cp[n]) if priority == "critical" else (lambda n: order[n])
    state = {n: "waiting" for n in nodes}
    results: dict[str, Result] = {}
    running: dict[asyncio.Task, str] = {}
    workers = max(1, workers)
    while True:
        changed = True
        while changed:                        # what can never run: something it needs failed or was skipped
            changed = False
            for name, st in state.items():
                if st == "waiting" and any(state.get(d) in ("failed", "skipped") for d in nodes[name].deps if d in nodes):
                    state[name] = "skipped"
                    results[name] = Result(False, note="skipped: a task it needs did not succeed", attempts=0)
                    on(name, "skip", {})
                    changed = True
        ready = [n for n, st in state.items() if st == "waiting"
                 and all(state.get(d) == "done" for d in nodes[n].deps if d in nodes)
                 and all(state.get(d) in ("done", "failed", "skipped") for d in nodes[n].after if d in nodes)]
        ready.sort(key=rank)
        while ready and len(running) < workers:
            name = ready.pop(0)
            state[name] = "running"
            on(name, "start", {"critical_ms": round(cp[name], 1)})
            running[asyncio.create_task(_attempts(nodes[name], on))] = name
        if not running:
            break
        done, _ = await asyncio.wait(running, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            name = running.pop(task)
            r = task.result()
            results[name] = r
            state[name] = "done" if r.ok else "failed"
            on(name, "done" if r.ok else "fail", {"ms": round(r.ms, 2), "attempts": r.attempts, "note": r.note[:200]})
    return results


class Attempt:
    """One run of a node's function, in its own thread. A thread cannot be stopped, so when the scheduler gives up on an
    attempt (it timed out, or a faster copy won) the attempt is marked abandoned, and the kernel drops whatever it still
    writes, asks or emits: a retry never overlaps a live attempt's effects, and nothing lands after the run is over."""
    __slots__ = ("abandoned",)

    def __init__(self):
        self.abandoned = False


_current = threading.local()


def current_attempt() -> Attempt | None:
    return getattr(_current, "attempt", None)


def abandoned() -> bool:
    a = current_attempt()
    return bool(a is not None and a.abandoned)


def in_attempt(fn, attempt: Attempt | None):
    """fn, run with `attempt` as its thread's attempt (a thread an attempt starts carries it on)."""
    def run(*args, **kwargs):
        _current.attempt = attempt
        try:
            return fn(*args, **kwargs)
        finally:
            _current.attempt = None
    return run


async def _attempts(node: Node, on) -> Result:
    last = Result(False, note="never ran", attempts=0)
    for k in range(node.retries + 1):
        t0 = time.perf_counter()
        try:
            r = await _race(node)
        except asyncio.TimeoutError:
            r = Result(False, note=f"timed out after {node.timeout_s:g} s")
        except Exception as e:   # an agent's crash is a failed attempt, never the kernel's
            r = Result(False, note=f"{type(e).__name__}: {e}"[:300])
        r.ms = (time.perf_counter() - t0) * 1000
        r.attempts = k + 1
        if r.ok:
            return r
        last = r
        if k < node.retries:
            on(node.name, "retry", {"attempt": k + 1, "note": r.note[:200]})
            await asyncio.sleep(min(0.4, 0.02 * 2 ** k))
    return last


async def _race(node: Node) -> Result:
    """The task, raced against its speculative copies: the first good result wins and the rest are
    cancelled (a copy already inside a model call finishes in its thread, and is ignored)."""
    fns = [node.fn, *node.speculative]
    atts = [Attempt() for _ in fns]
    if len(fns) == 1:
        try:
            return await asyncio.wait_for(asyncio.to_thread(in_attempt(node.fn, atts[0])), node.timeout_s)
        except BaseException:
            atts[0].abandoned = True   # timed out (or cancelled): whatever its thread still does is dropped
            raise
    tasks = [asyncio.create_task(asyncio.wait_for(asyncio.to_thread(in_attempt(f, a)), node.timeout_s)) for f, a in zip(fns, atts)]
    last: Result | None = None
    winner = None
    try:
        for fut in asyncio.as_completed(tasks):
            try:
                r = await fut
            except Exception as e:
                last = Result(False, note=f"{type(e).__name__}: {e}"[:300])
                continue
            if r.ok:
                winner = tasks.index(next(t for t in tasks if t.done() and not t.cancelled() and t.exception() is None and t.result() is r))
                r.out = {**r.out, "_won": winner}
                return r
            last = r
        return last or Result(False, note="every copy failed")
    finally:
        for i, (t, a) in enumerate(zip(tasks, atts)):
            if i != winner:
                a.abandoned = True   # the losers: a copy still inside a model call finishes in its thread, and changes nothing
            if not t.done():
                t.cancel()


def run_graph(nodes: dict[str, Node], workers: int, on=None, priority: str = "critical") -> dict[str, Result]:
    """schedule(), on a fresh event loop whose thread pool is as wide as the graph may need."""
    width = max(4, workers * (1 + max((len(n.speculative) for n in nodes.values()), default=0)))
    loop = asyncio.new_event_loop()
    pool = concurrent.futures.ThreadPoolExecutor(max_workers=width, thread_name_prefix="mayank")
    loop.set_default_executor(pool)
    try:
        return loop.run_until_complete(schedule(nodes, workers, on, priority))
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
        loop.close()
