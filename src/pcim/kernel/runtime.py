"""The kernel at run time: an instruction in, a verified result (or an honest refusal, or a question) out.

1. Perception. Security, Intent and Memory run first, side by side.
2. Coalition. From what Intent found, the kernel picks the agents worth their cost for this instruction
   (decide.coalition): a sum asked of a calculator needs few; a vague request with files needs more.
3. The graph. Each chosen agent's inputs come from the agents that produce them, so the graph builds
   itself; the scheduler runs it longest-path-first on a bounded pool (core.schedule).
4. The record. Every transition is an event in kernel.db; a run's outcome updates the model bandit, the
   forecast score, each agent's credited value and the cache, and is written to ALTER's audit chain.

Models are used only when a run allows them (mayank do --cloud), and then only through ALTER's own routing,
consent and egress rules (PersonalCI.ask_routed). Without them the kernel does what it can locally and says
plainly what it could not do.
"""
from __future__ import annotations

import copy
import datetime as dt
import math
import os
import random
import re
import threading
import time
import uuid
from pathlib import Path

from . import coding, confine, core, decide
from .agents import all_agents, content_words
from .core import Bus, Node, Store, key_of, open_store, run_graph

import logging

log = logging.getLogger(__name__)

DEFAULT_POLICY = {"weights": {}, "half_life_days": 30, "simulations": 800, "min_p": 0.2, "max_recoveries": 2,
                  "cache_days": 7, "optimize_every": 25, "workers": 8, "model_concurrency": 3,
                  "run_code": True, "tests": 8, "max_repairs": 2, "case_seconds": 2.0, "code_memory_mb": 512, "rewrite_versions": 3,
                  "overlap_tests": True, "background_parallel": 3,
                  "escalate_disputes": True, "escalation_usd": 0.25}
PERCEPTION = ("Security", "Intent", "Memory")
EXECUTION = ("Coding", "Tools", "Automation", "Recovery", "Verification", "Learning", "Optimization")
# what each kind of step is believed to do before the kernel has measured it: Beta(a, b) on success,
# a log-normal on milliseconds, and a cost per call
_STEP_PRIOR = {"solve": (40, 1, 5, 0.4, 0.0), "combine": (60, 1, 1, 0.3, 0.0), "recall": (6, 2, 25, 0.5, 0.0),
               "whatif": (30, 1, 40, 0.5, 0.0), "goal": (5, 5, 600_000, 0.8, 0.5), "ask": (60, 1, 1, 0.2, 0.0),
               "explain": (60, 1, 1, 0.2, 0.0), "cache": (80, 1, 1, 0.3, 0.0), "model": (7, 3, 6000, 0.6, 0.01),
               "program": (8, 3, 25000, 0.6, 0.03), "compose": (8, 2, 8000, 0.6, 0.01), "cite": (8, 2, 9000, 0.6, 0.01)}


class AlterModels:
    """Models through ALTER: routing, consent, egress and the receipt all stay ALTER's."""

    def __init__(self, ci, uid: str, only: list[str] | None = None):
        self.ci, self.uid, self.only = ci, uid, only
        self.calls = 0

    def arms(self) -> list[str]:
        from .. import registry
        vendors = self.ci.authorized_vendors(self.uid)
        keys = [e.key for e in registry.entries() if not e.test_double and e.vendor in vendors and registry.availability(e)[0]]
        return [k for k in keys if self.only is None or k in self.only]

    def ask(self, prompt: str, arm: str | None) -> tuple[str | None, dict]:
        self.calls += 1
        try:
            r = self.ci.ask_routed(self.uid, prompt, pinned=arm)
        except Exception as e:
            return None, {"error": f"{type(e).__name__}: {str(e)[:200]}"}
        rc = r.receipt or {}
        return r.text, {"model": rc.get("model"), "cost_usd": float(rc.get("cost_usd") or 0.0), "latency_ms": rc.get("latency_ms")}


class ScriptedModels:
    """For tests and simulations only, and labelled as such wherever its numbers appear: each arm answers
    correctly with a fixed probability, after a fixed delay."""

    def __init__(self, arms: dict[str, tuple[float, float, float]], answer, seed: int = 0, sleep: bool = False):
        self._arms, self.answer, self.rng, self.sleep = arms, answer, random.Random(seed), sleep
        self.calls = 0
        self._lock = threading.Lock()

    def arms(self) -> list[str]:
        return list(self._arms)

    def ask(self, prompt: str, arm: str | None) -> tuple[str | None, dict]:
        p, ms, cost = self._arms[arm or next(iter(self._arms))]
        with self._lock:
            self.calls += 1
            good = self.rng.random() < p
        if self.sleep:
            time.sleep(ms / 1000)
        text = self.answer(prompt) if good else "I am not sure; it might be 42."
        return text, {"model": arm, "cost_usd": cost, "latency_ms": ms}


EVIDENCE = ("verified", "grounded", "checked", "tested")   # an independent check of the thing itself


def verification_summary(ver: dict) -> dict:
    """A verification, as a screen needs it: one word for how far it was checked, in the order _finish decides the run's
    status, and each check. "corroborated" (two models agree) is kept apart from evidence (a computation, a source, a
    test): agreement is not proof, and a screen must never draw it as if it were."""
    label = ("verified" if ver.get("ok") else "tested" if ver.get("tested") else "checked" if ver.get("checked") else
             "grounded" if ver.get("grounded") else "corroborated" if ver.get("corroborated") else
             "disputed" if ver.get("disputed") else "unchecked" if ver.get("unchecked") else
             "not in the files" if ver.get("abstained") else "failed" if ver.get("failed") else "unverified")
    second = ver.get("second") if isinstance(ver.get("second"), dict) else None
    return {"label": label, "evidence": label in EVIDENCE,
            "checks": [{"name": str(c.get("name"))[:120], "ok": bool(c.get("ok")), "how": str(c.get("how") or "")[:240]}
                       for c in (ver.get("checks") or [])[:12]],
            "second": {"arm": second.get("arm"), "text": str(second.get("text") or "")[:600]} if second else None,
            "escalation": ver.get("escalation") if isinstance(ver.get("escalation"), dict) else None}


class RunContext:
    """One run's shared state and the gates every agent goes through."""

    def __init__(self, kernel: "Kernel", run_id: str, instruction: str, *, allow_models: bool, allow_goals: bool,
                 authorized: bool, files_root: Path | None, here, workers: int, stop: threading.Event | None = None):
        self.kernel, self.run_id = kernel, run_id
        # set to stop the run: no agent that has not begun begins, and no model call that has not begun is made; an agent
        # or a model call already under way finishes (a thread cannot be stopped), and the run ends "cancelled"
        self.stop = stop or threading.Event()
        self.replies, self.model_error = 0, None   # real calls that came back with text; the last failure otherwise
        self.halted = False   # set when the stop actually kept an agent or a model call from beginning
        self.state: dict = {"instruction": instruction}
        self.lock = threading.Lock()
        self.store, self.bus, self.ci, self.uid = kernel.store, kernel.bus, kernel.ci, kernel.uid
        self.policy, self.rng = kernel.policy, random.Random(kernel.rng.random())
        self.allow_models = allow_models and kernel.models is not None
        self.allow_goals, self.authorized, self.files_root, self.here, self.workers = allow_goals, authorized, files_root, here, workers
        self.gains: dict[str, float] = {}
        self.calls: dict[str, int] = {}
        self.spent = 0.0
        self.spent_by: dict[str, float] = {}   # per agent: its own budget is read against its own spend
        self.cls = "chat"
        self._inflight: dict[str, threading.Event] = {}
        self.force: dict | None = None
        self.corroborate = False
        self.memo: dict = {}   # choices made once per run and shared by the agents that need them (the test writer, say)

    def get(self, key: str, default=None):
        with self.lock:
            return self.state.get(key, default)

    def put(self, agent, out: dict) -> None:
        if core.abandoned():   # the scheduler gave up on this attempt: its late result changes nothing
            return
        extra = set(out) - set(agent.spec.gives)
        if extra:
            raise PermissionError(f"{agent.spec.name} may not write {sorted(extra)}")
        with self.lock:
            self.state.update(out)
        try:
            self._cognitive_events(agent.spec.name, out)
        except Exception:   # telling a screen what happened never changes what happened
            pass

    def _cognitive_events(self, name: str, out: dict) -> None:
        """What the run now knows, as it comes to know it: what memory was used, the answer the moment it exists (before
        it is checked), and how it was checked. A screen draws only these; nothing it shows is invented."""
        if "context" in out:
            c = out["context"] or {}
            self.emit("memory.used", name, source=c.get("source"),
                      items=[{"id": i.get("id"), "kind": i.get("kind"), "score": i.get("score"), "age_days": i.get("age_days"),
                              "label": " ".join(str(i.get("text") or "").split())[:80]} for i in (c.get("items") or [])[:8]])
        if "answer" in out and out["answer"]:
            a = out["answer"]
            self.emit("answer.ready", name, text=str(a.get("text") or "")[:6000], source=a.get("source"), arm=a.get("arm"))
        if "verification" in out and out["verification"]:
            self.emit("verify.result", name, **verification_summary(out["verification"]))
        if "recovered" in out and (out["recovered"] or {}).get("answer"):
            r = out["recovered"]
            self.emit("answer.ready", name, text=str(r["answer"].get("text") or "")[:6000], source=r["answer"].get("source"),
                      arm=r["answer"].get("arm"), revised=True)
            if r.get("verification"):
                self.emit("verify.result", name, revised=True, **verification_summary(r["verification"]))

    def emit(self, kind: str, agent: str | None = None, **data) -> None:
        if core.abandoned():
            return
        self.bus.emit(self.run_id, kind, agent, **data)

    # models: permission, the run's allowance, the agent's budget, then ALTER
    def ask(self, agent, prompt: str, arm: str | None) -> tuple[str | None, dict]:
        if self.stop.is_set():
            self.halted = True
            return None, {"error": "cancelled: no model call is made once the run is stopped"}
        name = agent.spec.name
        if "call_model" not in agent.spec.permissions or not self.allow_models:
            return None, {"error": "this run allows no model"}
        if core.abandoned():   # never a model call for an attempt the scheduler has given up on
            return None, {"error": "abandoned: the scheduler gave up on this attempt"}
        key = key_of("ask", arm, " ".join(prompt.split()))
        cached = self.store.cache_get(key, max_age_s=3600)
        if cached:   # a reply already in hand is not a new call: no budget is charged for it
            self.emit("model.call", name, arm=arm, cached=True, ms=0, cost=0)
            return cached["text"], {**cached["meta"], "cached": True}
        with self.lock:   # the same request in flight (asked early, or by another agent): wait for it instead of asking twice
            ev = self._inflight.get(key)
            mine = ev is None
            if mine and (hit := self.store.cache_get(key, max_age_s=3600)):   # answered between the look above and this lock
                self.emit("model.call", name, arm=arm, cached=True, ms=0, cost=0)
                return hit["text"], {**hit["meta"], "cached": True}
            if mine:
                used = self.calls.get(name, 0)
                if used >= agent.spec.budget.model_calls or self.spent_by.get(name, 0.0) >= agent.spec.budget.usd:
                    return None, {"error": f"{name} has used its budget ({used} calls, ${self.spent_by.get(name, 0.0):.2f})"}
                self.calls[name] = used + 1
                ev = self._inflight[key] = threading.Event()
        if not mine:
            ev.wait(timeout=agent.spec.budget.seconds)
            hit = self.store.cache_get(key, max_age_s=3600)
            if hit:
                self.emit("model.call", name, arm=arm, deduplicated=True, ms=0, cost=0)
                return hit["text"], {**hit["meta"], "cached": True}
            with self.lock:   # the other ask came back empty: this one is a call of its own, within the budget
                used = self.calls.get(name, 0)
                if used >= agent.spec.budget.model_calls or self.spent_by.get(name, 0.0) >= agent.spec.budget.usd:
                    return None, {"error": f"{name} has used its budget ({used} calls, ${self.spent_by.get(name, 0.0):.2f})"}
                self.calls[name] = used + 1
        self.emit("model.start", name, arm=arm)   # a real call begins now (a cached or shared answer never says this)
        t0 = time.perf_counter()
        waited = time.perf_counter()
        self.kernel.model_slots.acquire()
        waited = (time.perf_counter() - waited) * 1000
        try:
            text, meta = self.kernel.models.ask(prompt, arm)
            if text:   # kept before anyone waiting is woken, so that they find it instead of asking again
                self.store.cache_put(key, {"text": text, "meta": meta})
        finally:
            self.kernel.model_slots.release()
            ms = (time.perf_counter() - t0) * 1000
            if mine:
                with self.lock:
                    self._inflight.pop(key, None)
                ev.set()
        meta.setdefault("latency_ms", ms)
        with self.lock:
            self.replies, self.model_error = self.replies + bool(text), meta.get("error") or self.model_error
            self.spent += float(meta.get("cost_usd") or 0.0)
            self.spent_by[name] = self.spent_by.get(name, 0.0) + float(meta.get("cost_usd") or 0.0)
        self.emit("model.call", name, arm=arm, model=meta.get("model"), ms=round(float(meta.get("latency_ms") or ms), 1),
                  cost=meta.get("cost_usd", 0.0), ok=bool(text), error=meta.get("error"), queued_ms=round(waited, 1))
        return text, meta

    def can_run_code(self) -> bool:
        return bool(self.policy.get("run_code", True)) and bool(self.kernel.can_run())

    # code: permission, the policy, then the confined runner (never the host)
    def run_confined(self, agent, code: str, func: str, cases: list[dict]) -> dict:
        name = agent.spec.name
        if "run_confined" not in agent.spec.permissions:
            return {"ran": False, "why": f"{name} may not run code", "results": []}
        if not self.policy.get("run_code", True):
            return {"ran": False, "why": "this policy does not run code", "results": []}
        r = self.kernel.runner(code, func, cases, case_s=float(self.policy.get("case_seconds", 2.0)),
                               mem_mb=int(self.policy.get("code_memory_mb", 512)))
        j = coding.judge(func, cases, r)
        self.emit("code.run", name, ran=bool(r.get("ran")), backend=r.get("backend"), loaded=r.get("loaded"), passed=j.get("passed"),
                  n=j.get("n"), ms=r.get("ms"), why=r.get("why") or r.get("error") or r.get("stopped"))
        return r

    def arm_context(self) -> str:
        return self.cls

    def arm_views(self, context: str | None = None) -> list[decide.Arm]:
        if self.kernel.models is None or not self.allow_models:
            return []
        out = []
        for key in self.kernel.models.arms():
            s = self.store.arm(context or self.arm_context(), key)
            sd = math.sqrt(s["lat_m2"] / (s["lat_n"] - 1)) if s["lat_n"] > 1 else 0.6
            out.append(decide.Arm(key, s["a"], s["b"], s["lat_mean"] if s["lat_n"] else math.log(_tier_ms(key)), sd, s["cost"], True, s["lat_n"]))
        return out

    def step_estimate(self, kind: str, cls: str, ok: bool | None = None) -> decide.StepEst:
        a, b, ms, sd, cost = _STEP_PRIOR[kind]
        if kind == "solve" and ok is False:
            a, b = 2, 8
        if kind == "model":
            views = self.arm_views()
            if views:
                best = max(views, key=lambda v: v.a / (v.a + v.b))
                a, b, ms, sd, cost = best.a + 6, best.b + 2, math.exp(best.lat_mean), best.lat_sd, best.cost
        return decide.StepEst(kind, float(a), float(b), math.log(max(ms, 0.1)), float(sd), float(cost), 1)

    # beliefs: read, never written
    def beliefs_like(self, text: str, k: int = 5) -> list[dict]:
        if self.ci is None:
            return []
        try:
            from .. import beliefs as B
            doc = B._load(self.ci, self.uid)
            vals = B._values(doc)
        except Exception:
            return []
        q = set(content_words(text))
        out = []
        for bid, b in doc.get("beliefs", {}).items():
            words = set(content_words(b.get("label", "")))
            if not words or not q:
                continue
            sim = len(q & words) / len(q | words)
            if sim > 0 and vals.get(bid, (None, None))[1] is not None:
                out.append({"id": bid, "text": b.get("label", "")[:300], "kind": "belief", "similarity": round(sim, 4),
                            "effective": vals[bid][1], "age_days": 0.0})
        return sorted(out, key=lambda x: -x["similarity"])[:k]

    def belief_whatif(self) -> dict:
        items = [x for x in (self.get("context") or {}).get("items", []) if x.get("kind") == "belief"]
        if not items or self.ci is None:
            return {"ok": False, "source": "whatif", "text": "", "note": "no belief of yours matches this"}
        from .. import beliefs as B
        t = self.get("instruction").lower()
        direction = "contradicts" if re.search(r"\b(not|wrong|false|isn't|wasn't|no longer|disproved|fails?)\b", t) else "supports"
        strength = "slight" if "slight" in t else "moderate" if "moderate" in t else "strong"
        bid = items[0]["id"]
        doc = B._load(self.ci, self.uid)
        before = B._values(doc)
        d = copy.deepcopy(doc)
        now = dt.datetime.now(dt.timezone.utc).isoformat()
        d["beliefs"][bid]["evidence"].append({"id": "bev_whatif", "direction": direction, "strength": strength, "text": "a what-if",
                                              "provenance": "stated", "by": "you", "status": "accepted", "ts": now})
        after = B._values(d)
        prop = B._propagate(d, bid, before, after, now)
        flips = [p for p in prop if p["before"] is not None and p["after"] is not None and (p["before"] >= 0.5) != (p["after"] >= 0.5)]
        label = doc["beliefs"][bid].get("label", bid)
        text = (f"If \"{label[:120]}\" took {strength} evidence {'against' if direction == 'contradicts' else 'for'} it: "
                f"{before[bid][1]:.1%} -> {after[bid][1]:.1%}. {len(prop)} belief(s) resting on it would move"
                + (f", {len(flips)} across even odds" if flips else "") + ". A what-if: nothing was saved.")
        return {"ok": True, "source": "whatif", "text": text, "belief": bid, "moved": len(prop) + 1, "crossed": len(flips)}


def _tier_ms(key: str) -> float:
    return 12000.0 if "opus" in key else 7000.0 if "sonnet" in key else 3500.0 if "haiku" in key else 5000.0


class Kernel:
    def __init__(self, store: Store, *, ci=None, uid: str | None = None, models=None, seed: int | None = None,
                 audit: bool = True, runner=None, can_run=None):
        self.store, self.bus, self.ci, self.uid, self.models = store, Bus(store), ci, uid, models
        self.runner = runner or confine.run   # code runs only confined; tests may give a runner that runs nothing
        self.can_run = can_run or ((lambda: True) if runner else (lambda: confine.status()["ok"]))
        self.agents = all_agents()
        self.rng = random.Random(seed)
        self.audit = audit and ci is not None
        self.version, saved = store.policy()
        self.policy = {**DEFAULT_POLICY, **saved}
        # backpressure: model calls share a small pool, whatever the graph's width (a twelve-part instruction does not start
        # twelve model processes at once); the rest wait their turn
        self.model_slots = threading.BoundedSemaphore(max(1, int(self.policy.get("model_concurrency", 3))))

    @classmethod
    def open(cls, home: Path | None = None, *, use_alter: bool = True, seed: int | None = None) -> "Kernel":
        """The kernel for this computer: ALTER's identity, memory and models when they are set up; the kernel's
        own store and key otherwise."""
        home = Path(home or os.environ.get("PCIM_HOME", Path.home() / ".pcim")).expanduser()
        ci = uid = None
        tok, db = home / "token", home / "pcim.db"
        if use_alter and tok.exists() and db.exists():
            from ..engine import PersonalCI
            ci = PersonalCI(home)
            uid = ci.user_for_token(tok.read_text().strip())
        store = open_store(home, use_alter=use_alter)
        return cls(store, ci=ci if uid else None, uid=uid, models=AlterModels(ci, uid) if (ci and uid) else None, seed=seed)

    # ------------------------------------------------------------------ choosing the coalition
    def coalition(self, state: dict, *, mode: str, allow_models: bool, allow_goals: bool, files_root, only=None, exclude=()) -> decide.Choice:
        specs = {n: a.spec for n, a in self.agents.items()}
        it, amb = state["intent"], state["ambiguity"]
        cls, text = it["cls"], state["instruction"]
        local_kind = cls in ("math", "data", "finance", "science", "schedule")
        fn = cls == "code" and coding.wants_function(text)   # one function to write: no recall, refinement, parts or calculation
        # writing with requirements a program can check: one text to write, measured afterwards, not parts or a calculation
        wr = bool(state["constraints"].get("checks")) and not fn and cls not in ("math", "data", "finance", "science", "schedule", "code", "recall", "whatif")
        compound = len(re.findall(r"\?", text)) > 1 or bool(re.search(r";|\bthen\b|\balso\b|\bfinally\b|\blastly\b|^\s*(\d+[.)]|[-*•])", text, re.M | re.I))
        runs_since = self.store.x("SELECT COUNT(*) FROM runs WHERE t > COALESCE((SELECT MAX(t) FROM policies), 0)")[0][0]
        # what each optional agent is believed to add here, before it has been measured. Deliberation (simulation,
        # prediction, critique) is worth something only when there is a real choice to make: a calculation the local
        # solvers recognise, with no ambiguity, no conflict and no model allowed, has one plan.
        choice_open = (not local_kind) or allow_models or amb["clarify"] or bool(state["constraints"]["conflicts"]) or bool(files_root)
        prior = {
            "Context": 0.3 if not local_kind and not fn else 0.0, "Prompt": 0.3 if allow_models and not local_kind and not fn and not wr else 0.0,
            "Decomposition": 0.4 if compound and not fn and not wr else 0.0, "Research": 0.35 if files_root and not local_kind else 0.0,
            # with a model allowed, numbers the local reading misses can still be read, computed here and checked: that is
            # what turns an unchecked answer into a verified one, so it is worth a model call's time
            "Mathematics": 0.6 if local_kind else 0.0 if (fn or wr) else (0.45 if allow_models and re.search(r"\d", text) else 0.05),
            "Simulation": (0.15 + (0.2 if allow_models or amb["clarify"] else 0.0)) if choice_open else 0.0,
            "Prediction": 0.12 if choice_open else 0.0,
            "Critic": (0.25 + (0.3 if (state["constraints"]["conflicts"] or files_root or amb["clarify"]) else 0.0)) if choice_open else 0.0,
            "Coding": 0.6 if cls == "code" and (allow_goals or (allow_models and coding.wants_function(text))) else 0.0,
            "Tools": 0.3 if files_root and re.search(r"\.\w{2,4}\b|\blist\b", text) else 0.0,
            "Recovery": 0.25 if allow_models else (0.08 if not local_kind else 0.0),
            "Optimization": 0.5 if runs_since >= int(self.policy["optimize_every"]) else 0.0,
        }
        w = decide.Weights.of(self.policy)
        value, cost = {}, {}
        for n, s in specs.items():
            k, g = self.store.value(n, cls)
            value[n] = prior.get(n, 0.0) + (0.5 * g if k else 0.0)
            ms = self.store.expected_ms(n, 3.0 if not s.uses_model else 2.0)
            cost[n] = w.per_agent + w.per_second * ms / 1000
        required = {n for n, s in specs.items() if s.core} - set(PERCEPTION)
        if mode == "think":
            required -= set(EXECUTION)
            specs = {n: s for n, s in specs.items() if n not in EXECUTION}
        if only is not None:
            specs = {n: s for n, s in specs.items() if n in only or n in PERCEPTION}
            required &= set(specs)
            value = {n: (1.0 if n in only else 0.0) for n in specs}
        for n in exclude:
            specs.pop(n, None)
            required.discard(n)
        specs = {n: s for n, s in specs.items() if n not in PERCEPTION}
        return decide.coalition(specs, value, cost, required, produced=set(state))

    # ------------------------------------------------------------------ one run
    def run(self, instruction: str, *, mode: str = "do", allow_models: bool = False, allow_goals: bool = False,
            authorized: bool = False, files_root: Path | None = None, here=None, workers: int | None = None,
            only=None, exclude=(), priority: str = "critical", force: dict | None = None, check: bool = False,
            run_id: str | None = None, stop: threading.Event | None = None) -> dict:
        t0 = time.perf_counter()
        run_id = run_id or "run_" + uuid.uuid4().hex[:12]   # a background job names its run before it starts (kernel/queue.py)
        workers = int(workers or self.policy["workers"])
        self.store.add_run(run_id, instruction, mode)
        ctx = RunContext(self, run_id, instruction, allow_models=allow_models, allow_goals=allow_goals, authorized=authorized,
                         files_root=Path(files_root).resolve() if files_root else None, here=here, workers=workers, stop=stop)
        ctx.force = force or None   # experiments only: a first route chosen in advance (Recovery is then measured on it)
        ctx.corroborate = bool(check)   # --check: a second, different model for short answers nothing could compute
        ctx.emit("run.start", None, mode=mode, instruction=instruction, models=ctx.allow_models, workers=workers)

        def hook(name, kind, data):
            ctx.emit(f"agent.{kind}", name, **data)
            if kind in ("done", "fail") and data.get("ms"):
                self.store.record_duration(name, data["ms"])

        results = run_graph(self._nodes(ctx, PERCEPTION, set()), workers, hook, priority)
        ctx.cls = ctx.get("intent", {}).get("cls", "chat")
        self._caution(ctx)                                           # a model's reading may add caution, never remove it
        if "intent" not in ctx.state or "security" not in ctx.state:   # it could not read the instruction: stop, run nothing
            choice = decide.Choice([], [{"step": "stopped", "why": "perception failed: " + "; ".join(f"{n}: {r.note}" for n, r in results.items() if not r.ok)}])
            ctx.emit("coalition", None, agents=[], trace=choice.trace, cls=ctx.cls)
            return self._finish(ctx, choice, results, mode, (time.perf_counter() - t0) * 1000)
        choice = self.coalition(ctx.state, mode=mode, allow_models=ctx.allow_models, allow_goals=allow_goals,
                                files_root=ctx.files_root, only=only, exclude=exclude)
        ctx.emit("coalition", None, agents=choice.selected, trace=choice.trace, cls=ctx.cls)
        results.update(run_graph(self._nodes(ctx, choice.selected, set(PERCEPTION)), workers, hook, priority))
        out = self._finish(ctx, choice, results, mode, (time.perf_counter() - t0) * 1000)
        return out

    @staticmethod
    def _caution(ctx: RunContext) -> None:
        """Security ran beside Intent, so it has not seen a model's reading. Fold the reading's requested actions in now:
        they can make the run need authorising; nothing a model says can clear what Security found."""
        reader = (ctx.state.get("intent") or {}).get("reader") or {}
        sec = ctx.state.get("security")
        if not reader.get("acts") or sec is None:
            return
        acts = sorted(set(sec["consequential"]) | {f"{a} (as a model reads it)" for a in reader["acts"]})
        blocked = sec["blocked"] or not ctx.authorized
        ctx.state["security"] = {**sec, "consequential": acts, "blocked": blocked, "risk": "high" if blocked else sec["risk"], "model_read": True}
        ctx.emit("caution", "Security", acts=acts, blocked=blocked)

    def _nodes(self, ctx: RunContext, names, done: set[str]) -> dict[str, Node]:
        chosen = [n for n in names if n not in done]
        makers = {k: n for n in list(chosen) + list(done) for k in self.agents[n].spec.gives}
        nodes = {}
        for n in chosen:
            agent = self.agents[n]
            deps = {makers[k] for k in agent.spec.needs if k in makers and makers[k] in chosen}
            after = {makers[k] for k in agent.spec.optional if k in makers and makers[k] in chosen} - deps
            missing = [k for k in agent.spec.needs if k not in makers and k not in ctx.state]
            nodes[n] = Node(n, self._call(ctx, agent, missing), deps, after,
                            est_ms=self.store.expected_ms(n, 3.0), timeout_s=agent.spec.budget.seconds, retries=agent.spec.budget.retries)
        return nodes

    def _call(self, ctx: RunContext, agent, missing: list[str]):
        from .core import Result

        def fn():
            if ctx.stop.is_set():
                ctx.halted = True
                return Result(False, note="stopped: the run was cancelled before it began")
            if missing:
                return Result(False, note=f"has no {', '.join(missing)}")
            r = agent.run(ctx)
            if r.ok:
                ctx.put(agent, r.out)
            if r.gain and not core.abandoned():
                with ctx.lock:
                    ctx.gains[agent.spec.name] = ctx.gains.get(agent.spec.name, 0.0) + r.gain
            return r
        return fn

    def _finish(self, ctx: RunContext, choice, results: dict, mode: str, ms: float) -> dict:
        s = ctx.state
        rec = s.get("recovered") or {}
        better = rec.get("ok") or rec.get("improved")   # a repair that did not pass everything may still be the best attempt
        ans = rec.get("answer") if better else s.get("answer")
        ver = rec.get("verification") if better else s.get("verification")
        verified = bool(ver and ver.get("ok"))
        no_model = bool(ctx.model_error) and not ctx.replies
        if (ans or {}).get("source") == "model" and not str(ans.get("text") or "").strip():   # the model gave nothing: a failure, not an empty answer
            ans = {"text": ("Not done: no model answered" if no_model else "Not done: the model returned no answer")
                   + (f" ({str(ans.get('note'))[:120]})" if ans.get("note") else "") + ".",
                   "source": "failed"}
            verified = False
        if no_model and not verified and (ans or {}).get("source") not in ("clarify", "declined", "none", "failed") \
                and not str((ans or {}).get("text") or "").strip():
            # every model call failed (logged out, offline, over a limit): that is an outage, not an unverified answer
            ans = {"text": f"Not done: no model answered ({str(ctx.model_error)[:200]}).", "source": "failed"}
        answers = None
        second = (ver or {}).get("second")
        if (ver or {}).get("escalation", {}).get("sided_with") == "second" and isinstance(second, dict) and ans:
            ans = {**ans, "text": second["text"], "arm": second.get("arm")}   # 2 of 3 models back the second answer
        if (ver or {}).get("disputed") and isinstance(second, dict) and second.get("text") and (ans or {}).get("text"):
            # two models disagree: the person sees both, each by name, and that neither is checked, never one of them alone
            first_by = (s.get("route") or {}).get("arm") or (ans or {}).get("arm") or "the first model"
            answers = [{"by": first_by, "text": ans["text"]}, {"by": second.get("arm") or "a second model", "text": second["text"]}]
            ans = {**ans, "text": "Two models disagree, and neither answer is checked:\n"
                   + "\n".join(f"- {a['by']}: {' '.join(str(a['text']).split())[:400]}" for a in answers)}
        ran = [n for n, r in results.items() if r.attempts > 0]
        failed = {n: r.note for n, r in results.items() if not r.ok and r.attempts > 0}
        skipped = [n for n, r in results.items() if r.attempts == 0]
        cost = round(ctx.spent, 6)
        route = s.get("route") or {}
        body = {"instruction": s["instruction"], "answer": (ans or {}).get("text"), "source": (ans or {}).get("source"),
                "plan": route.get("plan"), "arm": route.get("arm"), "verified": verified,
                "checks": (ver or {}).get("checks", []), "coalition": choice.selected, "failed": failed, "answers": answers}
        src = (ans or {}).get("source")
        if ans is None and failed:
            ans = {"text": "Not done: the run failed before it could act (" + "; ".join(f"{n}: {w}" for n, w in failed.items())[:300] + ").", "source": "failed"}
            src = "failed"
        code = None
        if src == "program":   # what the tests found, the repairs tried, and what the writer said about any test it disputes
            j = (ver or {}).get("judged") or {}
            tried = rec.get("tried") or []
            code = {"tests": j.get("n", 0), "passed": j.get("passed", 0), "tester": (ver or {}).get("tester"),
                    "failures": [{k: f.get(k) for k in ("call", "want", "got")} for f in (j.get("failures") or [])[:8]],
                    "repairs": sum(1 for t in tried if not t.get("kept")), "kept": any(t.get("kept") for t in tried),
                    "tried": [{k: v for k, v in t.items() if k != "said"} for t in tried], "referee": (ver or {}).get("referee"),
                    "said": ((ans or {}).get("code") or {}).get("said") or rec.get("said", ""), "backend": (ver or {}).get("backend")}
            body["code"] = code
        # cancelled only if stopping it left something undone: a stop that came after every agent had finished changes nothing
        stopped = ctx.stop.is_set() and ctx.halted   # an agent skipped for another reason (a failed input) is not a cancel
        if stopped:
            verified = body["verified"] = False
            if ans is None or src == "failed":
                ans = {"text": "Not done: cancelled before it finished.", "source": "cancelled"}
                body["answer"], body["source"], src = ans["text"], "cancelled", "cancelled"
        status = "cancelled" if stopped else "failed" if src == "failed" else ("thought" if mode == "think" else "verified" if verified and src not in ("clarify", "declined") else
                  "asked" if src == "clarify" else "declined" if src == "declined" else "needs a model" if src == "none" else
                  "not in the files" if (src == "cite" and (ver or {}).get("abstained")) else
                  "tested" if (ver or {}).get("tested") else "checked" if (ver or {}).get("checked") else
                  "grounded" if (ver or {}).get("grounded") else
                  "corroborated" if (ver or {}).get("corroborated") else "disputed" if (ver or {}).get("disputed") else
                  "answered, unchecked" if (ver or {}).get("unchecked") else "unverified")
        self.store.finish_run(ctx.run_id, status=status, ok=None if mode == "think" else verified, cls=ctx.cls, ms=round(ms, 2),
                              cost=cost, agents=len(ran), body=body)
        ctx.emit("run.done", None, status=status, verified=verified, ms=round(ms, 1), cost=cost, plan=route.get("plan"))
        audited = None                       # None: this kernel keeps no audit chain; False: the write failed
        if self.audit:
            try:
                self.ci.audit.append(self.uid, "kernel.run", run=ctx.run_id, cls=ctx.cls, status=status, agents=len(ran))
                audited = True
            except Exception as e:   # a gap in the chain is said, never silent
                audited = False
                log.warning("kernel.run %s was not written to the audit chain: %s", ctx.run_id, type(e).__name__)
                ctx.emit("run.unaudited", None, reason=type(e).__name__)
        return {"run": ctx.run_id, "mode": mode, "status": status, "no_model": no_model, "audited": audited, "cls": ctx.cls, "plan": route.get("plan"), "arm": route.get("arm"),
                "answer": (ans or {}).get("text"), "source": (ans or {}).get("source"), "verified": verified, "answers": answers,
                "checks": (ver or {}).get("checks", []), "code": code, "coalition": choice.selected, "trace": choice.trace, "ran": ran,
                "failed": failed, "skipped": skipped, "ms": round(ms, 1), "cost": cost, "state": s}
