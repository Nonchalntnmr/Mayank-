"""The cognitive runtime behind both windows: one question, from intent to verified claims, as events.

Nothing here draws. It reads and acts through the objects the rest of ALTER uses (the field, search,
routing, ask, the audit chain), so the terminal and the page see the same records, the same routing and
the same governance. Each step emits one session event (bus.py) the moment it is true; a window draws
from those events, so the screen shows what the runtime did, not an animation of it.

The steps of a question, in order:

    intent      the subject words of the question (content_words, as MAYANK's search uses)
    retrieve    mayank.search: the store's embedder plus word match; which records are about it
    orchestrate ci.route: the model that will answer and its fallbacks; no model called yet
    answer      mayank.ask: the routed call, with the records that were sent
    claims      the answer's checkable sentences
    verify      each claim against your records (verify.match)
    complete

`check` is separate and costs one model call: the claims go to a second, different model.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import threading
import time
from dataclasses import dataclass, field as dc_field

from ..adapters.base import streaming
from . import verify
from .bus import Bus


_DRAFT_GOAL = re.compile(r'"goal"\s*:\s*"((?:[^"\\]|\\.)*)"')
_DRAFT_ACTION = re.compile(r'"action"\s*:\s*"((?:[^"\\]|\\.)*)"')


def _unjson(s: str) -> str:
    try:
        return json.loads(f'"{s}"')[:200]
    except ValueError:
        return s[:200]


def space(plan) -> dict:
    """The routing decision as the constrained choice it is: every model considered, what ruled each out
    (vendor not granted, too small, unavailable, a test double), and for the feasible ones their tier and
    estimated cost, the chosen one first. From the plan routing made; nothing estimated here."""
    try:
        feas = [{"model": c.key, "tier": c.as_dict().get("tier"), "cost": c.est_cost_usd, "meets": c.meets}
                for c in plan.candidates]
        return {"feasible": feas[:8], "considered": [{"model": c.get("model"), "outcome": str(c.get("outcome"))[:120]}
                                                     for c in (plan.considered or [])][:14],
                "requirement": plan.requirement.tier_name}
    except Exception:
        return {}


@dataclass
class Turn:
    """One question and what happened to it."""
    question: str
    started: float = dc_field(default_factory=time.monotonic)
    words: list = dc_field(default_factory=list)
    hits: list = dc_field(default_factory=list)
    plan: dict | None = None
    answer: dict | None = None
    claims: list = dc_field(default_factory=list)
    error: str | None = None
    done: bool = False
    first_answer_s: float | None = None
    first_text_s: float | None = None   # when the first words of the answer appeared (streaming)
    check: dict | None = None
    raised: BaseException | None = None
    follows: dict | None = None   # the earlier exchanges sent with it (conversation.py): turns, what was left out
    read_as: str | None = None    # a calculation that continued the last one, as it was computed


class Runtime:
    def __init__(self, ci, uid: str, origin: str = "terminal", *, ws=None, queue=None, ledger=None, runs=None):
        """`ws`, `queue`, `ledger`, `runs`: the server passes its own, so the page and the API share one set."""
        self.ci, self.uid = ci, uid
        self.bus = Bus(ci, uid, origin)
        from ..exchange import ClaimLedger
        from ..governor import Governor
        from ..tasks import TaskQueue
        from ..workspace import Workspace
        self.ws = ws or Workspace(ci)
        self.ledger = ledger or ClaimLedger(self.ws)
        self.queue = queue or TaskQueue(self.ws, Governor(self.ws), claims=self.ledger)
        self._runs = runs
        self._field = None
        self._field_lock = threading.Lock()
        self.turns: list[Turn] = []
        from ..conversation import Conversation
        self.conversation = Conversation()   # this sitting's exchanges, for follow-ups (the terminal asks with follow=True)

    # ------------------------------------------------------------------ the field
    def field_kw(self) -> dict:
        if self._runs is None:
            try:
                from ..run_service import RunService
                self._runs = RunService(self.ci)
            except Exception:
                self._runs = False
        return {"ws": self.ws, "queue": self.queue, "ledger": self.ledger, "runs": self._runs or None}

    def field(self, project: bool = True) -> dict:
        """The person's records as a field. `project=False` returns them at once without meaning space
        (mayank.build), for the first frame; the projected field follows."""
        from .. import mayank
        with self._field_lock:
            f = mayank.field(self.ci, self.uid, project=project, **self.field_kw())
            if project or self._field is None or not self._field.get("projected"):
                self._field = f
            return f

    def entities(self) -> dict[str, dict]:
        f = self._field or self.field()
        return {e["id"]: e for e in f["entities"]}

    def search(self, q: str, k: int = 24) -> dict:
        from .. import mayank
        return mayank.search(self.ci, self.uid, q, k=k, **self.field_kw())

    # ------------------------------------------------------------------ a question
    def prewarm(self, pinned: str | None = None) -> bool:
        """While the person types: start the retrieval planner's CLI so its start-up is over when the question comes
        (planner.prewarm; about 0.4 s off the first words). Only where a question would plan through the claude CLI:
        Anthropic authorised, a store with records, an embedder that plans, nothing pinned elsewhere. The process
        waits for its prompt and sends nothing until the question is asked; one never used is stopped."""
        from .. import planner
        ci = self.ci
        if pinned and not pinned.startswith("claude-cli"):
            return False
        if not (ci.plan_context and ci.embedder.planned_retrieval) or not ci.store.count_items():
            return False
        if "anthropic" not in ci.authorized_vendors(self.uid):
            return False
        model = pinned.partition(":")[2] if pinned else ""
        return planner.prewarm(ci._adapter("claude-cli", model or None))

    def ask(self, question: str, first: dict | None = None, raise_errors: bool = False, pinned: str | None = None,
            follow: bool = False) -> Turn:
        """Run one question through every step, emitting as each becomes true. Blocking: a window runs it
        on a worker thread so drawing and typing never wait for it. `first` is Amplify Mode's own answer
        (mayank.ask). `raise_errors`: the API wants the failure itself (to answer 409/502), after the
        session has recorded it. `follow`: the question continues this sitting's conversation, so the earlier
        exchanges go with it as fenced data (conversation.py decides which may), and retrieval reads the
        question with the one before it; the exchange is then added to the conversation."""
        from .. import mayank
        from ..engine import RoutingError
        t = Turn(question=" ".join(str(question or "").split())[:4000])
        if not t.question:
            raise ValueError("the question is empty")
        self.turns.append(t)
        try:
            t.words = sorted(mayank.content_words(t.question))[:12]
            self.bus.emit("intent", text=t.question, words=t.words)

            request, query = t.question, t.question
            if follow and first is None and len(self.conversation):
                request, t.follows = self.conversation.prompt(t.question, self.ci, self.uid)
                if t.follows["turns"]:
                    query = self.conversation.query(t.question)
            res = self.search(query, k=24)
            ents = self.entities()
            t.hits = [r for r in res["results"] if r["id"] in ents]
            self.bus.emit("retrieve", hits=[{"id": r["id"], "score": r["score"], "about": r["about"],
                                             "kind": ents[r["id"]]["kind"], "label": ents[r["id"]]["label"][:120]}
                                            for r in t.hits[:16]],
                          about=sum(1 for r in t.hits if r["about"]), embedder=res.get("embedder"))

            md = self.ci.resolve_mode(self.uid, t.question)   # classified and routed on what was asked (classify_as)
            plan = self.ci.route(self.uid, t.question, mode=md.mode, pinned=pinned)
            t.plan = {"chosen": plan.chosen.key if plan.chosen else None,
                      "fallbacks": [c.key for c in plan.candidates[1:]], "mode": md.mode,
                      "tier": plan.requirement.tier_name, "refused": plan.refused,
                      "for_you": self.for_you(md), "space": space(plan)}
            if pinned:
                t.plan["pinned"] = pinned
            if t.follows is not None:
                t.plan["follows"] = t.follows
            self.bus.emit("orchestrate", **t.plan)

            try:
                with streaming(self._shown(t)):
                    a = mayank.ask(self.ci, self.uid, request, first=first, **({"pinned": pinned} if pinned else {}),
                                   **({"classify_as": t.question} if request != t.question else {}))
            except RoutingError as e:
                t.raised = e
                raise
            t.answer = a
            t.first_answer_s = round(time.monotonic() - t.started, 3)
            self.bus.emit("answer", interaction=a["interaction_id"], text=a["text"], served_by=a["served_by"],
                          cost_usd=a.get("cost_usd"), sent=a["sent"], test_double=a["test_double"],
                          withheld=a["withheld"], seconds=t.first_answer_s, follows=t.follows)
            if follow:
                self.conversation.add(t.question, a["text"], route="ask", sent=a["sent"], served_by=a["served_by"])

            texts = verify.split_claims(a["text"])
            t.claims = [{"i": i, "text": c, "state": "pending", "evidence": [], "history": []}
                        for i, c in enumerate(texts)]
            self.bus.emit("claims", interaction=a["interaction_id"], claims=[c["text"] for c in t.claims])
            if texts:
                ids = list(dict.fromkeys(list(a["sent"]) + [r["id"] for r in t.hits if r["about"]]))
                ents = self.entities() if any(i not in ents for i in ids) else ents
                records = [ents[i] for i in ids if i in ents]
                t.claims = verify.match(self.ci, texts, records)
                for c in t.claims:
                    self.bus.emit("verify", interaction=a["interaction_id"], i=c["i"], state=c["state"],
                                  evidence=[e["id"] for e in c["evidence"]], evidence_detail=c["evidence"],
                                  method=c["method"])
                    if c["state"] in ("contested", "contradicted"):   # a record says otherwise (verify.match)
                        self.bus.emit("contradiction", interaction=a["interaction_id"], i=c["i"],
                                      evidence=[e["id"] for e in c["evidence"]
                                                if e.get("conflict") or c["state"] == "contradicted"])
        except Exception as e:   # one failed step ends the turn with its reason, never the window
            t.error = f"{type(e).__name__}: {e}"[:300]
            t.raised = e
            self.bus.emit("error", text=t.error)
        finally:
            t.done = True
            self.bus.emit("complete", seconds=round(time.monotonic() - t.started, 3), ok=t.error is None)
        if raise_errors and t.raised is not None:
            raise t.raised
        return t

    def _shown(self, t: Turn):
        """The answer as the model writes it, to this process's windows (bus.local "partial"), at most about 16
        times a second; the `answer` event that follows carries all of it."""
        last = {"at": 0.0}

        def sink(text: str) -> None:
            now = time.monotonic()
            if text and now - last["at"] < 0.06:
                return
            last["at"] = now
            if text and t.first_text_s is None:
                t.first_text_s = round(now - t.started, 3)
            self.bus.local("partial", text=text, seconds=round(now - t.started, 2))
        return sink

    def _drafting(self, t: Turn):
        """While an objective is being written: the readings and steps the model has written so far, read from
        its unfinished reply. A draft only: code checks the finished reply before it becomes the objective."""
        last = {"at": 0.0}

        def sink(text: str) -> None:
            now = time.monotonic()
            if text and now - last["at"] < 0.15:
                return
            last["at"] = now
            readings = [_unjson(m) for m in _DRAFT_GOAL.findall(text)][:5]
            steps = [_unjson(m) for m in _DRAFT_ACTION.findall(text)][:12]
            self.bus.local("partial", text="", objective=True, readings=readings, steps=steps,
                           chars=len(text), seconds=round(now - t.started, 2))
        return sink

    def kernel_run(self, question: str, kernel, *, why: str = "", stop=None, sid: str | None = None,
                   follow: bool = False, read_as: str | None = None) -> Turn:
        """A request the front door routes to the kernel (a calculation its solvers recognise, or one function to
        write): the kernel's twenty agents run it, computing here and checking a second way where they can. Its own
        events become session events, so the core moves with the run; `stop` ends the run at its next step."""
        import uuid
        t = Turn(question=" ".join(str(question or "").split())[:4000])
        if not t.question:
            raise ValueError("the request is empty")
        t.read_as = read_as
        self.turns.append(t)
        rid = "run_" + uuid.uuid4().hex[:12]
        seen = {"label": None, "evidence": False, "checks": [], "second": None, "arms": []}

        def on(e):
            if e.get("run") != rid:
                return
            kind, data = e.get("kind"), e.get("data") or {}
            if kind in ("model.start",) and data.get("arm") and data["arm"] not in seen["arms"]:
                seen["arms"].append(data["arm"])
                self.bus.emit("orchestrate", chosen=data["arm"], fallbacks=[], mode="kernel", tier=None, refused=None,
                              purpose="a model in the kernel's run")
            elif kind == "verify.result":
                seen.update(label=data.get("label"), evidence=bool(data.get("evidence")),
                            checks=data.get("checks") or [], second=data.get("second"))
            elif kind in ("code.run", "part.done"):
                self.bus.emit("execute", event=kind, refs=[])
        unsub = kernel.bus.subscribe(on)
        try:
            from .. import mayank
            t.words = sorted(mayank.content_words(t.question))[:12]
            self.bus.emit("intent", text=t.question, words=t.words, **({"read_as": read_as} if read_as else {}))
            try:
                res = self.search(t.question, k=24)
                ents = self.entities()
                t.hits = [r for r in res["results"] if r["id"] in ents]
                self.bus.emit("retrieve", hits=[{"id": r["id"], "score": r["score"], "about": r["about"],
                                                 "kind": ents[r["id"]]["kind"], "label": ents[r["id"]]["label"][:120]}
                                                for r in t.hits[:16]], about=sum(1 for r in t.hits if r["about"]),
                              embedder=res.get("embedder"))
            except Exception:   # the field is unreadable: the kernel still runs
                t.hits = []
            allow = kernel.models is not None and bool(kernel.models.arms())
            t.plan = {"chosen": "kernel", "fallbacks": [], "mode": "kernel", "tier": None, "refused": None, "why": why}
            self.bus.emit("orchestrate", **t.plan)
            x = kernel.run(t.question, allow_models=allow, check=allow, run_id=rid, stop=stop)
            served = x.get("arm") or "kernel, no model"
            t.answer = {"interaction_id": x["run"], "text": x.get("answer") or "", "served_by": served, "test_double": False,
                        "cost_usd": x.get("cost"), "sent": [], "withheld": 0}
            t.first_answer_s = round(time.monotonic() - t.started, 3)
            self.bus.emit("answer", interaction=x["run"], text=t.answer["text"], served_by=served, cost_usd=x.get("cost"),
                          sent=[], test_double=False, withheld=0, seconds=t.first_answer_s, status=x.get("status"),
                          checks=x.get("checks") or [], answers=x.get("answers"))
            text = t.answer["text"]
            claims = verify.split_claims(text) or ([" ".join(text.split())[:300]] if text.strip() else [])
            t.claims = [{"i": i, "text": c, "state": "pending", "evidence": [], "history": []} for i, c in enumerate(claims)]
            self.bus.emit("claims", interaction=x["run"], claims=[c["text"] for c in t.claims])
            computed = bool(x.get("verified")) and seen["evidence"] and not x.get("arm")
            checks = "; ".join(f"{c.get('name')}: {c.get('how')}" for c in (x.get("checks") or []) if c.get("ok"))
            if computed:
                for c in t.claims:
                    c.update(state="computed", method=f"computed by the kernel and checked a second way ({checks})",
                             history=[{"state": "computed", "by": "kernel"}])
            else:
                ids = [r["id"] for r in t.hits if r["about"]]
                ents = self.entities()
                t.claims = verify.match(self.ci, [c["text"] for c in t.claims], [ents[i] for i in ids if i in ents])
                if seen["label"] == "disputed":
                    for c in t.claims:
                        c["state"] = "disputed"
                        c["history"].append({"state": "disputed", "by": "two models in the kernel's run"})
            for c in t.claims:
                self.bus.emit("verify", interaction=x["run"], i=c["i"], state=c["state"],
                              evidence=[e["id"] for e in c.get("evidence") or []], evidence_detail=c.get("evidence") or [],
                              method=c.get("method") or "")
                if c["state"] == "disputed":
                    alt = x.get("answers") or []
                    self.bus.emit("correction", interaction=x["run"], i=c["i"], by="the other model in the run",
                                  why="two models gave different answers", text=" / ".join(str(a)[:200] for a in alt[:2]))
                    self.bus.emit("contradiction", interaction=x["run"], i=c["i"], evidence=[])
            if follow:
                from ..conversation import value_of
                from ..kernel import solvers
                value = value_of(solvers.solve(t.question)) if computed else None
                self.conversation.add(t.question, text, route="kernel", sent=[], served_by=served, value=value)
            if sid:
                try:
                    from ..front import add_turn
                    add_turn(kernel.store, sid, "kernel", x["run"], x.get("status"), t.question, text, {"sent": []})
                except Exception as e:   # the answer stands; the person is told it is not in their history
                    self.bus.emit("error", text=f"The answer is shown, but it was not saved to your history ({type(e).__name__}).")
        except Exception as e:
            t.error = f"{type(e).__name__}: {e}"[:300]
            self.bus.emit("error", text=t.error)
        finally:
            unsub()
            t.done = True
            self.bus.emit("complete", seconds=round(time.monotonic() - t.started, 3), ok=t.error is None)
        return t

    # ------------------------------------------------------------------ the person first
    def for_you(self, md=None) -> dict:
        """What MAYANK knows about the person that shapes this request, before it is interpreted: the mode the
        request is taken in and why (a skill they are growing is taught, not done for them), and how they asked
        models to be chosen. Read from their settings and growth record; nothing inferred here."""
        out = {}
        if md is not None:
            out.update(mode=getattr(md, "mode", None), why=getattr(md, "why", None), source=getattr(md, "source", None))
        try:
            out["preference"] = self.ci.get_routing_preference(self.uid)
        except Exception:
            pass
        return out

    # ------------------------------------------------------------------ an ambition
    def objective(self, text: str, *, answers_to: str | None = None, answers: str | None = None,
                  pinned: str | None = None, here=None) -> dict:
        """An ambition compiled into an objective (intent_compiler: one routed model call in plan mode, then code
        checks it). `answers_to` + `answers`: the person answered the objective's questions; it is compiled again
        with their answers, as a revision of the first."""
        from .. import intent_compiler as ic
        from .. import mayank
        from . import objective as ob
        started = time.monotonic()
        t = Turn(question=" ".join(str(text or "").split())[:4000])
        if not t.question:
            raise ValueError("nothing to plan")
        self.turns.append(t)
        rec = None
        try:
            t.words = sorted(mayank.content_words(t.question))[:12]
            self.bus.emit("intent", text=t.question if not answers else f"{t.question} — {answers}", words=t.words,
                          ambition=True)
            md = self.ci.resolve_mode(self.uid, t.question, "plan")
            proj = {"project_id": here.project_id, "project_vendors": set(here.vendors)} if here is not None else {}
            plan = self.ci.route(self.uid, t.question, mode="plan", pinned=pinned,
                                 project_vendors=proj.get("project_vendors"))
            t.plan = {"chosen": plan.chosen.key if plan.chosen else None, "fallbacks": [c.key for c in plan.candidates[1:]],
                      "mode": "plan", "tier": plan.requirement.tier_name, "refused": plan.refused,
                      "why": "an ambition, not a question: compiled into an objective first; nothing runs yet",
                      "for_you": self.for_you(md), "space": space(plan)}
            self.bus.emit("orchestrate", **t.plan)
            kw = {**({"pinned": pinned} if pinned else {}), **proj}   # in a project folder: compiled for that project,
            with streaming(self._drafting(t)):
                rec = (ic.answer(self.ci, self.uid, answers_to, answers, **kw)   # its permissions and vendors
                       if answers_to else ic.compile_intent(self.ci, self.uid, t.question, **kw))
            ev = ob.event(rec)
            ev["seconds"] = round(time.monotonic() - started, 3)
            try:   # the compile call's cost lives on its interaction
                inter = self.ci.store.get_interaction(rec["interaction"], with_payload=False) or {}
                ev["cost_usd"] = inter.get("cost_usd")
            except Exception:
                ev["cost_usd"] = None
            self.bus.emit("objective", **ev)
        except Exception as e:
            t.error = f"{type(e).__name__}: {e}"[:300]
            self.bus.emit("error", text=t.error)
        finally:
            t.done = True
            self.bus.emit("complete", seconds=round(time.monotonic() - started, 3), ok=t.error is None)
        return rec or {}

    def approve_objective(self, plan_id: str) -> dict:
        from .. import intent_compiler as ic
        from . import objective as ob
        rec = ic.approve(self.ci, self.uid, plan_id)
        self.bus.emit("objective", **ob.event(rec))
        return rec

    # ------------------------------------------------------------------ running an approved objective
    def _agent(self):
        from ..terminal import _workspace_agent
        return _workspace_agent(self.ci)

    def run_objective(self, plan_id: str, here, *, done=None, retry=None, cancel: bool = False) -> dict:
        """Run an approved objective in the project folder `here`, exactly as `ci execute` does (plan_exec: one
        governed agent session; every tool call passes the governor; writes and test runs need the person's approval
        unless they granted autonomy). Returns when the run finishes or waits on them; the actions it waits on come
        back with the event, for /allow and /deny. Approving the objective authorized no tool."""
        from .. import intent_compiler as ic
        from .. import plan_exec as px
        from . import objective as ob
        started = time.monotonic()
        if here is None:
            raise ValueError("an objective runs inside a folder MAYANK may work in; `alter init` there makes it one "
                             "(nothing ran)")
        rec = ic.get(self.ci, self.uid, plan_id)
        self.bus.emit("objective", **ob.event(rec), running=True, run_status="running",
                      run_words=ob.RUN_WORDS["running"], project=here.name)
        try:
            agent = self._agent()
            res = px.execute(self.ci, self.uid, plan_id, here.project_id, here.vendors, agent=agent,
                             done=list(done or []), retry=list(retry or []), cancel=cancel)
            rec = res["plan"]
            pend = (rec.get("contract_state") or {}).get("pending") or []
            if not pend and res.get("outcome") == "failed":   # the project's agent session still waits on an earlier
                pend = [t.id for t in agent.queue.list(self.uid, here.project_id, status="awaiting_approval", limit=10)]
            ev = ob.event(rec)
            ev.update(running=False, run_status=res.get("outcome"), run_words=ob.RUN_WORDS.get(res.get("outcome"), res.get("outcome")),
                      pending=ob.pending_detail(agent.queue, self.uid, pend), project=here.name,
                      seconds=round(time.monotonic() - started, 1))
            self.bus.emit("objective", **ev)
            return res
        except Exception as e:
            why = f"{type(e).__name__}: {e}"[:300]
            self.bus.emit("error", text=why)
            rec = ic.get(self.ci, self.uid, plan_id)
            self.bus.emit("objective", **ob.event(rec), running=False, run_status=rec.get("status"),
                          run_words=ob.RUN_WORDS.get(rec.get("status"), rec.get("status")), project=here.name)
            return {"outcome": "error", "error": why}
        finally:
            self.bus.emit("complete", seconds=round(time.monotonic() - started, 3), ok=True, purpose="run")

    def resolve_action(self, plan_id: str, task_id: str, approve: bool, reason: str, here) -> dict:
        """The person's answer to one action the run waits on, then the run carries on: resolved under the plan's
        lock (as `ci approve` does), so the step is never judged while the turn it resumes is still running."""
        from .. import plan_exec as px
        owner = px.plan_for_task(self.ci, self.uid, task_id) or plan_id   # an action an earlier run left waiting is
        with px.plan_lock(self.ci, owner):                                 # answered under that run's lock
            self._agent().resolve(self.uid, task_id, bool(approve), reason or "")
        if owner != plan_id:
            self.run_objective(owner, here)   # let the earlier run record what happened, then carry on with this one
        return self.run_objective(plan_id, here)

    # ------------------------------------------------------------------ learning from the person
    def predictive(self, x) -> dict | None:
        """MAYANK's current belief about how well context like `x` serves this person: the Bayesian linear
        policy's posterior predictive (mean and standard deviation, reward in [0, 1]). policy/learned.py."""
        import numpy as np
        try:
            pol = self.ci.learner.policy_for(self.uid)
            x = np.asarray(x, dtype=float)
            mu = pol.mean()
            cov = np.linalg.inv(pol.P)
            m = float(x @ mu)
            sm2 = float(x @ cov @ x)                       # variance of the mean: what more evidence shrinks
            v = sm2 + float(pol.prior.noise_var)           # plus one outcome's own noise
            # sd: spread of a single outcome; sd_mean: how sure MAYANK is of the mean, which is what a belief plot shows
            # (Agent 08: the predictive sd floors near the noise, so it never showed learning)
            return {"mean": round(m, 4), "sd": round(max(v, 0.0) ** 0.5, 4), "sd_mean": round(max(sm2, 0.0) ** 0.5, 4),
                    "n": int(pol.n_updates)}
        except Exception:
            return None

    def learn(self, interaction: str, worked: bool, corrected: bool = False) -> dict:
        """The person says whether an answer worked. It goes through ALTER's own outcome path (record_outcome:
        the strongest feedback signal), which updates the posterior in closed form; this reports the belief before
        and after, so the update is seen, not asserted."""
        rec = self.ci.store.get_interaction(interaction, with_payload=False) or {}
        x = rec.get("x_vector")
        before = self.predictive(x) if x is not None else None
        out = self.ci.record_outcome(self.uid, interaction, bool(worked), corrected=bool(corrected))
        after = self.predictive(x) if x is not None else None
        ev = {"interaction": interaction, "worked": bool(worked), "corrected": bool(corrected),
              "reward": out.get("reward"), "before": before, "after": after,
              "what": "how well the context MAYANK chose for you serves answers like this one"}
        self.bus.emit("learned", **ev)
        return ev

    def check(self, turn: dict) -> dict:
        """Put a turn's claims to a second, different model (one model call). `turn` is the session's turn
        (session.Session.turn), so a question asked in either window can be checked from either. Agreement
        is recorded as agreement, a dispute as a correction beside the claim."""
        from ..engine import RoutingError
        answer, claims = turn.get("answer"), [dict(c, history=list(c.get("history") or [])) for c in turn.get("claims") or []]
        if not answer or not claims:
            return {"ok": False, "why": "no claims to check"}
        first = answer.get("served_by")
        prompt = verify.check_prompt(turn.get("question") or "", claims)
        plan = self.ci.route(self.uid, prompt)
        second = next((c.key for c in plan.candidates if c.key != first), None)
        if second is None:
            why = f"no second model is available besides {first}; nothing was sent"
            self.bus.emit("error", text=why)
            return {"ok": False, "why": why}
        self.bus.emit("orchestrate", chosen=second, fallbacks=[], mode="check", tier=plan.requirement.tier_name,
                      refused=None, purpose="second model for the claims")
        try:
            r = self.ci.ask_routed(self.uid, prompt, pinned=second)
        except (RoutingError, Exception) as e:
            why = f"{type(e).__name__}: {e}"[:300]
            self.bus.emit("error", text=why)
            self.bus.emit("complete", seconds=0, ok=False, purpose="check")
            return {"ok": False, "why": why}
        changed = verify.parse_check(r.text, claims, second)
        for c in changed:
            self.bus.emit("verify", interaction=answer.get("interaction"), i=c["i"], state=c["state"],
                          evidence=[e["id"] for e in c.get("evidence") or []], evidence_detail=c.get("evidence") or [],
                          method=f"second model {second}")
            if c["state"] == "disputed":
                self.bus.emit("correction", interaction=answer.get("interaction"), i=c["i"], **c["correction"])
                self.bus.emit("contradiction", interaction=answer.get("interaction"), i=c["i"], evidence=[], by=second)
        out = {"ok": bool(changed), "by": second, "interaction": r.interaction_id, "changed": len(changed),
               "disputed": sum(c["state"] == "disputed" for c in changed),
               "why": None if changed else "the second model's reply could not be read as verdicts; nothing changed"}
        if not changed:
            self.bus.emit("error", text=out["why"])
        self.bus.emit("complete", seconds=0, ok=bool(changed), purpose="check")
        return out

    def you(self) -> dict:
        """What the person knows, measured on what they did without help (you.py)."""
        from .. import you
        return you.model(self.ci, self.uid)

    def write_check(self, skill: str, pinned: str | None = None) -> dict:
        """One practice question for a skill and its reference answer; the model is sent the skill's name only."""
        from .. import you
        return you.write_check(self.ci, self.uid, skill, pinned=pinned)

    def mark_check(self, skill: str, correct: bool, confidence) -> dict:
        """The person's own mark of a check done alone, with how sure they said they were before it."""
        from .. import you
        return you.mark(self.ci, self.uid, skill, correct, confidence)

    def discover(self, here=None) -> dict:
        """What MAYANK can do for this person that they have not used, on evidence from their store (discover.py)."""
        from .. import discover as dsc
        try:
            n = len(self.models())
        except Exception:
            n = None
        return dsc.run(self.ci, self.uid, here=here, models=n)

    def models(self) -> list[dict]:
        """The chat models this person may use now: authorized vendor and available (registry.entries)."""
        from ..registry import availability, entries
        allowed = self.ci.authorized_vendors(self.uid)
        out = []
        for e in entries():
            if not ({"chat", "ask"} & set(e.capabilities)) or not e.model:
                continue
            ok, why = availability(e)
            if e.vendor in allowed and ok:
                out.append({"key": e.key, "model": e.model, "label": e.label})
        return out

    def resolve_model(self, name: str) -> str | None:
        """A model the person named (`haiku`, `claude-cli:haiku`) as a key they may use, or None."""
        name = name.strip().lower()
        ms = self.models()
        for m in ms:
            if m["key"].lower() == name:
                return m["key"]
        hits = [m["key"] for m in ms if m["key"].lower().endswith(":" + name) or m["model"].lower() == name
                or name in m["model"].lower()]
        return hits[0] if hits else None

    # ------------------------------------------------------------------ controls shared with the page
    def halt(self) -> dict:
        r = self.queue.halt(self.uid)
        self.bus.emit("halt")
        return r

    def resume(self) -> dict:
        self.ws.set_halted(self.uid, False)
        self.bus.emit("resume")
        return {"halted": False}

    def halted(self) -> bool:
        return self.ws.is_halted(self.uid)

    # ------------------------------------------------------------------ what matters now
    def home(self) -> dict:
        """What the person has authorised ALTER to hold that needs them now. Every line is a record; a source
        that cannot be read is skipped and named, never filled in."""
        out: dict = {"goals": [], "waiting": [], "due": [], "watches": None, "recent": [], "running": [],
                     "unread": [], "halted": False}

        def guard(name, fn):
            try:
                fn()
            except Exception as e:
                out["unread"].append(f"{name} ({type(e).__name__})")

        def goals():
            from ..goals import ACTIVE, GoalStore
            for g in GoalStore(self.ci).list(self.uid, limit=30):
                if g.status in ACTIVE:
                    out["goals"].append({"id": g.id, "status": g.status, "text": g.objective[:140]})

        def waiting():
            for task in self.queue.list(self.uid, status="awaiting_approval", limit=20):
                out["waiting"].append({"id": task.id, "text": f"{task.tool} · {task.reason or ''}"[:140]})

        def due():
            from .. import beliefs
            for b in beliefs.due(self.ci, self.uid)["due"][:5]:
                out["due"].append({"id": b.get("id"), "text": str(b.get("text") or b.get("claim") or "")[:140],
                                   "by": b.get("resolve_by")})

        def watches():
            from .. import mayank
            d = mayank.digest(self.ci, self.uid, ws=self.ws, mark=False)
            out["watches"] = {"headline": d.get("headline"), "alerts": len(d.get("alerts") or []),
                              "unrated": d.get("unrated", 0)}

        def recent():
            f = self.field(project=False)   # kinds, labels and times only: never waits for meaning space
            now = dt.datetime.now(dt.timezone.utc)
            fresh = []
            for e in f["entities"]:
                if e["kind"] in ("memory", "note", "decision", "knowledge") and e["t"]:
                    try:
                        age = (now - dt.datetime.fromisoformat(e["t"])).total_seconds()
                    except ValueError:
                        continue
                    if age < 7 * 86400:
                        fresh.append((age, e))
            out["recent"] = [{"id": e["id"], "kind": e["kind"], "text": e["label"][:140], "age_s": int(a)}
                             for a, e in sorted(fresh, key=lambda x: x[0])[:4]]
            out["running"] = [{"id": e["id"], "kind": e["kind"], "text": e["label"][:140], "status": e["status"]}
                              for e in f["entities"] if e["kind"] in ("run",) and e["status"] in ("running", "active")][:4]

        guard("goals", goals)
        guard("approvals", waiting)
        guard("beliefs", due)
        guard("watches", watches)
        guard("records", recent)
        guard("halt", lambda: out.update(halted=self.halted()))
        guard("since", lambda: out.update(since=self.since_last()))
        return out

    SEEN = "mayank.terminal"

    def since_last(self) -> dict | None:
        """What the audit chain recorded since this window last closed, counted by event (no text)."""
        import json
        from .. import mayank
        loaded = self.ci.store.load_policy_state(self.uid, self.SEEN)
        if not loaded:
            return None
        doc = json.loads(loaded[1])
        last = int(doc.get("audit_seq", 0))
        rows = self.ci.store.query("SELECT event, COUNT(*) AS n FROM audit WHERE user_id=? AND seq>? GROUP BY event "
                                   "ORDER BY n DESC", (self.uid, last))
        now = mayank.audit_seq(self.ci, self.uid)
        return {"at": doc.get("at"), "events": now - last, "by": [(r["event"], r["n"]) for r in rows[:6]]}

    def mark_seen(self) -> None:
        import json
        from .. import mayank
        doc = {"audit_seq": mayank.audit_seq(self.ci, self.uid), "at": dt.datetime.now(dt.timezone.utc).isoformat()}
        self.ci.store.update_policy_state(self.uid, self.SEEN, lambda cur: json.dumps(doc).encode(), note="MAYANK last seen")

    def audit_since(self, cursor: int) -> dict:
        from .. import mayank
        return mayank.events(self.ci, self.uid, cursor, wait=0)
