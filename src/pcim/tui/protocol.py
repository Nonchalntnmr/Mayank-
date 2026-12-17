"""How the kernel's events move what the screen shows. apply() is the only way the core's state changes, so nothing on
screen moves for a reason the run did not give: time passing animates a state, it never changes one.

The phases, and the events that start them:
  idle         nothing running (and after a run settles)
  intent       run.start: the request is being read
  memory       memory.used with items: what the person's own memory contributed, each with its measured relevance
  orchestrate  model.start: a model is being asked (one branch per model); model.call: it answered
  verify       answer.ready: an answer exists and is being checked
  contradict   verify.result "disputed": two models disagree
  execute      code.run, part.done: work is being carried out
  complete     run.done: the run ended; the core settles back to idle
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

PHASES = ("idle", "intent", "memory", "orchestrate", "verify", "contradict", "execute", "complete")
WORDS = {"idle": "", "intent": "reading the request", "memory": "drawing on memory", "orchestrate": "asking a model",
         "verify": "checking", "contradict": "two models disagree", "execute": "carrying it out", "complete": "settled"}
SETTLE_S = 1.6   # how long "complete" shows before the core is idle again: the run's own end, then rest


@dataclass
class Core:
    phase: str = "idle"
    since: float = 0.0
    arms: list = field(default_factory=list)       # each model asked in this run, in order: one branch each
    memory: list = field(default_factory=list)     # each memory item used: {"score", "age_days", "kind", "label"}
    claim: str | None = None                       # how the answer was checked: a verify.result label
    evidence: bool = False                         # that label is an independent check, not two models agreeing
    calls: int = 0


@dataclass
class Turn:
    """One exchange: what was asked, and everything the run said about it, as it said it."""
    text: str
    run: str | None = None
    answer: str | None = None
    revised: bool = False
    label: str | None = None
    evidence: bool = False
    checks: list = field(default_factory=list)
    second: dict | None = None
    status: str | None = None
    cost: float | None = None
    ms: float | None = None
    arms: list = field(default_factory=list)
    memory: list = field(default_factory=list)
    plan: str | None = None
    error: str | None = None
    note: str | None = None


def short(arm: str | None) -> str:
    return (arm or "").split(":")[-1] or "model"


def apply(core: Core, ev: dict, turn: Turn | None = None, now: float | None = None) -> Core:
    """One event in, the core (and the turn it belongs to) updated. Unknown events change nothing."""
    now = time.monotonic() if now is None else now
    kind, data = ev.get("kind"), ev.get("data") or {}

    def to(phase: str) -> None:
        if core.phase != phase:
            core.phase, core.since = phase, now
    if kind == "run.start":
        core.arms, core.memory, core.claim, core.evidence, core.calls = [], [], None, False, 0
        to("intent")
        if turn is not None:
            turn.run = ev.get("run")
    elif kind == "memory.used":
        items = [i for i in data.get("items") or [] if isinstance(i, dict)]
        core.memory = items
        if turn is not None:
            turn.memory = items
        if items:
            to("memory")
    elif kind in ("model.start", "model.call"):   # start: a model is being asked now; call: it answered
        arm = data.get("arm")
        if arm and arm not in core.arms:
            core.arms.append(arm)
        core.calls += kind == "model.call"
        if turn is not None:
            turn.arms = list(core.arms)
        if core.phase not in ("verify", "contradict"):
            to("orchestrate")
    elif kind == "answer.ready":
        if turn is not None:
            turn.answer, turn.revised = data.get("text"), bool(data.get("revised"))
        to("verify")
    elif kind == "verify.result":
        core.claim, core.evidence = data.get("label"), bool(data.get("evidence"))
        if turn is not None:
            turn.label, turn.evidence = core.claim, core.evidence
            turn.checks, turn.second = data.get("checks") or [], data.get("second")
        to("contradict" if core.claim == "disputed" else "verify")
    elif kind in ("code.run", "part.done"):
        to("execute")
    elif kind == "run.done":
        if turn is not None:
            turn.status, turn.cost, turn.ms, turn.plan = data.get("status"), data.get("cost"), data.get("ms"), data.get("plan")
        to("complete")
    return core


def settle(core: Core, now: float | None = None) -> Core:
    """After a run ends, the core rests: "complete" becomes "idle" once it has shown. The only change time makes."""
    now = time.monotonic() if now is None else now
    if core.phase == "complete" and now - core.since >= SETTLE_S:
        core.phase, core.since = "idle", now
    return core
