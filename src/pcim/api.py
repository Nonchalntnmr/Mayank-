"""HTTP API and dashboard for Personal CI.

Local-first: `pcim serve` binds 127.0.0.1. Every route except onboarding requires the
bearer token issued at onboarding (stored hashed). Every route goes through PersonalCI,
so there is no HTTP path around consent, egress, or the audit log.

Onboarding over HTTP is allowed only while the store has no users, or when
PCIM_ALLOW_ONBOARD=1 — otherwise anyone who can reach the port could mint an account.
"""

from __future__ import annotations

import dataclasses
import hmac
import os
import secrets
from importlib import resources
from pathlib import Path
from typing import Literal

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.responses import HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .adapters.base import ProviderError
from .engine import SCOPE_PREFIX, PersonalCI
from .memory import ConsentRequired
from .types import KINDS, Sensitivity


class OnboardIn(BaseModel):
    user_id: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_.-]+$")
    display_name: str = Field(default="", max_length=200)
    providers: list[str] = ["mock"]


class MemoryIn(BaseModel):
    content: str = Field(min_length=1, max_length=20000)
    kind: str = "fact"
    key: str | None = None
    value: str | int | float | bool | None = None
    sensitivity: Sensitivity = Sensitivity.PERSONAL
    pinned: bool = False
    project_id: str | None = None  # scope to one project; None = user-wide


class CorrectIn(BaseModel):
    content: str = Field(min_length=1, max_length=20000)  # as MemoryIn (S7)
    value: str | int | float | bool | None = None


class IngestIn(BaseModel):
    text: str = Field(min_length=1, max_length=500_000)
    source: str = Field(pattern=r"^ingest:[A-Za-z0-9_./-]+$")
    title: str | None = Field(default=None, max_length=300)
    sensitivity: Sensitivity = Sensitivity.PERSONAL
    project_id: str | None = None


class ConsentIn(BaseModel):
    source: str = Field(max_length=200)
    purpose: str = Field(max_length=40)
    provider: str = Field(default="*", max_length=40)
    max_sensitivity: Sensitivity = Sensitivity.PERSONAL
    note: str = Field(default="", max_length=1000)


class AskIn(BaseModel):
    task: str = Field(min_length=1, max_length=50_000)
    provider: str = "mock"
    model: str | None = None
    budget_tokens: int | None = Field(default=None, ge=0, le=200_000)
    assist_mode: str | None = None


class FeedbackIn(BaseModel):
    task_success: bool | None = None
    rating: int | None = Field(default=None, ge=1, le=5)
    thumbs: int | None = Field(default=None, ge=-1, le=1)
    corrected: bool | None = None
    reasked: bool | None = None
    edit_ratio: float | None = Field(default=None, ge=0, le=1)
    comment: str | None = Field(default=None, max_length=2000)


class GoalsIn(BaseModel):
    task_types: list[str]


class ProbeIn(BaseModel):
    skill: str = Field(min_length=1, max_length=200)
    correct: bool
    assisted: bool = False


class ProjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    objective: str = Field(default="", max_length=4000)
    success_criteria: str = Field(default="", max_length=4000)
    constraints: list[str] = Field(default_factory=list, max_length=30)
    providers: list[str] | None = None  # vendors allowed to receive project content; None = onboarding choice

class ProjectPatch(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    objective: str | None = Field(default=None, max_length=5000)
    success_criteria: str | None = Field(default=None, max_length=5000)
    constraints: list[str] | None = None

class ProviderIn(BaseModel):
    vendor: str

class ClaimIn(BaseModel):
    statement: str = Field(min_length=1, max_length=2000)
    evidence_refs: list[str] = Field(default_factory=list, max_length=50)
    uncertainty: str = Field(default="", max_length=1000)

class VerifyIn(BaseModel):
    provider: str | None = None  # None: route deterministically
    model: str | None = None
    include_test_doubles: bool = False

class ResolveIn(BaseModel):
    decision: Literal["verified", "refuted"] | None = None
    note: str = Field(default="", max_length=1000)
    test_task_id: str | None = None  # settle by a run_tests task instead of by decision

class NoteIn(BaseModel):
    kind: str
    text: str = Field(min_length=1, max_length=2000)

class WorkspaceIn(BaseModel):
    root: str
    run_argv: list[str] | None = None
    allow_write: bool = False
    run_timeout_s: int = Field(default=300, ge=1, le=3600)
    test_confinement: Literal["none", "required"] = "none"

class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=50_000)
    provider: str = "mock"
    model: str | None = None
    new_session: bool = False

class RunStartIn(BaseModel):
    objective: str = Field(min_length=1, max_length=50_000)


class RunSteerIn(BaseModel):
    message: str = Field(min_length=1, max_length=50_000)


class RunApprovalIn(BaseModel):
    approve: bool


class ReasonIn(BaseModel):
    reason: str = Field(default="", max_length=1000)

class ModeIn(BaseModel):
    mode: str

class GrantIn(BaseModel):
    project_id: str
    tools: list[str]
    max_actions: int = 10
    max_seconds: int = 900
    ttl_minutes: int = 60

class PrefIn(BaseModel):
    topic: str = Field(min_length=1, max_length=60)
    value: str = Field(min_length=1, max_length=300)


class DebateIn(BaseModel):
    claim: str = Field(min_length=3, max_length=500)
    models: list[str | None] | None = Field(default=None, max_length=3)
    about: str | None = Field(default=None, max_length=200)  # the record (and so the belief) it is about


class MayankFirstIn(BaseModel):
    answer: str = Field(min_length=1, max_length=2000)
    confidence: float = Field(ge=0.5, le=0.99)  # one of 0.5, 0.6, 0.7, 0.8, 0.9, 0.99


class MayankAskIn(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    first: MayankFirstIn | None = None  # Amplify Mode: the person's own answer, written before MAYANK's


class MayankInvalidateIn(BaseModel):
    hypothesis: str = Field(min_length=1, max_length=1000)
    provider: str = Field(default="claude-cli", max_length=40)
    model: str | None = Field(default="haiku", max_length=80)


class AmplifyMarkIn(BaseModel):
    correct: bool


class HypothesisIn(BaseModel):
    claim: str = Field(min_length=3, max_length=2000)
    project_id: str | None = None


class HypothesisOutcomeIn(BaseModel):
    outcome: Literal["held", "failed", "inconclusive"]
    note: str | None = Field(default=None, max_length=500)


class HypothesisEvidenceIn(BaseModel):
    evidence: str = Field(min_length=3, max_length=1500)


class BeliefConfidenceIn(BaseModel):
    p: float = Field(ge=0.0, le=1.0)  # how sure, assuming what it rests on holds


class BeliefEvidenceIn(BaseModel):
    # "proposed" is not accepted here: a model's output arrives only from the model's own record
    provenance: Literal["stated", "observed"] = "stated"
    direction: Literal["supports", "contradicts"] | None = None  # observed: decided by the record itself
    strength: Literal["slight", "moderate", "strong"] = "moderate"
    text: str = Field(default="", max_length=300)
    ref: str | None = Field(default=None, max_length=64)  # observed: the run_tests task, or a finished goal
    reliability: float = Field(default=1.0, ge=0.05, le=1.0)  # how far you trust the source: it counts as BF^r


class BeliefOtherwiseIn(BaseModel):
    p: float = Field(ge=0.0, le=1.0)  # how likely even if something it rests on fails; 0: what it rests on is necessary


class BeliefDecisionIn(BaseModel):
    strength: Literal["slight", "moderate", "strong"] | None = None  # accept at another strength


class BeliefRestsOnIn(BaseModel):
    on: str = Field(min_length=3, max_length=200)


class BeliefOutcomeIn(BaseModel):
    outcome: Literal["held", "failed"]


class BeliefResolveByIn(BaseModel):
    date: str | None  # YYYY-MM-DD, or null to remove it


class HandoffIn(BaseModel):
    code: str = Field(min_length=1, max_length=200)


class VoiceIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    voice: str | None = Field(default=None, max_length=40)
    speed: float = 1.0


class SelfCheckAnswerIn(BaseModel):
    skill: str = Field(min_length=1, max_length=200)
    correct: bool
    confidence: float = Field(ge=0.5, le=0.99)  # one of 0.5, 0.6, 0.7, 0.8, 0.9, 0.99


MAX_BODY = 3 * 1024 * 1024


def _item_out(i) -> dict:
    d = dataclasses.asdict(i)
    for k in ("valid_from", "valid_to", "recorded_at", "superseded_at"):
        d[k] = d[k].isoformat() if d[k] else None
    d["trust"], d["sensitivity"], d["current"] = i.trust.value, i.sensitivity.value, i.is_current()
    return d


def page_csp(html: str) -> str:
    """The Content-Security-Policy for a page of the local server. Scripts come from this origin only, plus the page's
    own inline scripts by their SHA-256 (no 'unsafe-inline' for scripts); WebAssembly may compile (camera hands);
    nothing may be fetched, framed or posted elsewhere."""
    import base64
    import hashlib
    import re as _re
    hashes = " ".join("'sha256-" + base64.b64encode(hashlib.sha256(m.encode()).digest()).decode() + "'"
                      for m in _re.findall(r"<script>(.*?)</script>", html, _re.S))
    return ("default-src 'self'; script-src 'self' 'wasm-unsafe-eval'" + (" " + hashes if hashes else "")
            + "; worker-src 'self' blob:; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
            "media-src 'self' blob: mediastream:; connect-src 'self'; font-src 'self' data:; object-src 'none'; "
            "base-uri 'none'; frame-ancestors 'none'; form-action 'self'")


def create_app(ci: PersonalCI, *, run_service=None) -> FastAPI:
    app = FastAPI(title="Personal CI", version="0.1.0",
                  description="Local API for Personal CI. Every call is consent-checked and audited.")

    # S7: no request body is read past this size (the largest legitimate one is an ingest of 500,000 characters).
    @app.middleware("http")
    async def _bounded_body(request, call_next):
        size = request.headers.get("content-length", "")
        if "chunked" in request.headers.get("transfer-encoding", "").lower() or (size and not size.isdigit()):
            return Response("send a Content-Length", status_code=411)
        if size and int(size) > MAX_BODY:
            return Response("request body too large", status_code=413)
        return await call_next(request)

    # S1: what approves, grants and resumes. A secret held only in this process's memory, handed to the page that
    # `alter mayank` signs in (handoff), never written to disk: code that runs on this computer (a test process) can
    # read the token file but cannot obtain this, so it cannot approve its own work or widen its own grants.
    approver_secret = secrets.token_urlsafe(32)
    app.state.approver = approver_secret

    def approver(x_mayank_approver: str = Header(default="")) -> None:
        if not hmac.compare_digest(x_mayank_approver.encode(), approver_secret.encode()):
            raise HTTPException(403, "approving, granting and resuming need the approver secret this server gave the "
                                     "page `alter mayank` opened (or the terminal); the token alone is not enough")

    def user(authorization: str = Header(default="")) -> str:
        if not authorization.lower().startswith("bearer "):
            raise HTTPException(401, "missing bearer token")
        uid = ci.user_for_token(authorization.split(" ", 1)[1].strip())
        if uid is None:
            raise HTTPException(401, "unknown token")
        return uid

    def owned(fn, *a, **k):
        try:
            return fn(*a, **k)
        except KeyError:
            raise HTTPException(404, "not found")

    @app.post("/v1/onboard")
    def onboard(body: OnboardIn):
        if ci.store.list_user_ids() and os.environ.get("PCIM_ALLOW_ONBOARD") != "1":
            raise HTTPException(403, "onboarding is closed once a user exists (set PCIM_ALLOW_ONBOARD=1)")
        if "*" in body.providers:   # privacy finding 9: egress to every vendor is never granted by an open endpoint
            raise HTTPException(422, "name the providers; '*' is set at the terminal")
        if ci.store.get_user(body.user_id):
            raise HTTPException(409, "user exists")
        return ci.onboard(body.user_id, body.display_name, tuple(body.providers))

    @app.get("/v1/me")
    def me(uid: str = Depends(user)):
        return ci.store.get_user(uid)

    @app.delete("/v1/me")
    def erase(uid: str = Depends(user)):
        return ci.erase(uid)

    @app.get("/v1/memory")
    def memory(uid: str = Depends(user), history: bool = False):
        items = ci.memory.all(uid) if history else ci.memory.current(uid)
        return [_item_out(i) for i in items]

    def scope_tags(uid: str, project_id: str | None) -> tuple[str, ...]:
        if project_id is None:
            return ()
        owned(ws.get_project, uid, project_id)  # 404 for a project that is not this user's
        return (f"{SCOPE_PREFIX}{project_id}",)

    @app.post("/v1/memory")
    def remember(body: MemoryIn, uid: str = Depends(user)):
        if body.kind not in KINDS:
            raise HTTPException(422, f"kind must be one of {KINDS}")
        r = ci.remember(uid, body.content, body.kind, key=body.key, value=body.value,
                        sensitivity=body.sensitivity, pinned=body.pinned, tags=scope_tags(uid, body.project_id))
        return {"item": _item_out(r.item), "superseded": r.superseded, "conflicts": r.conflicts,
                "gated_from": r.gated_from, "reaffirmed": r.reaffirmed}

    @app.post("/v1/memory/{item_id}/correct")
    def correct(item_id: str, body: CorrectIn, uid: str = Depends(user)):
        r = owned(ci.memory.correct, uid, item_id, body.content, value=body.value)
        return {"item": _item_out(r.item), "superseded": r.superseded}

    @app.post("/v1/memory/{item_id}/confirm")
    def confirm(item_id: str, promote: bool = True, uid: str = Depends(user)):
        return _item_out(owned(ci.memory.confirm, uid, item_id, promote=promote))

    @app.post("/v1/memory/{item_id}/retract")
    def retract(item_id: str, uid: str = Depends(user)):
        owned(ci.memory.retract, uid, item_id)
        return {"ok": True}

    @app.post("/v1/memory/{item_id}/restore")
    def restore(item_id: str, uid: str = Depends(user)):
        owned(ci.memory.restore, uid, item_id)
        return {"ok": True}

    @app.post("/v1/memory/{item_id}/pin")
    def pin(item_id: str, pinned: bool = True, uid: str = Depends(user)):
        owned(ci.memory.pin, uid, item_id, pinned)
        return {"ok": True}

    @app.delete("/v1/memory/{item_id}")
    def delete(item_id: str, cascade: bool = True, uid: str = Depends(user)):
        return {"deleted": owned(ci.memory.delete, uid, item_id, cascade=cascade)}

    @app.get("/v1/conflicts")
    def conflicts(uid: str = Depends(user)):
        return ci.store.list_conflicts(uid)

    @app.post("/v1/ingest")
    def ingest(body: IngestIn, uid: str = Depends(user)):
        try:
            rs = ci.ingest_text(uid, body.text, body.source, body.title, body.sensitivity,
                                tags=scope_tags(uid, body.project_id))
        except ConsentRequired as e:
            raise HTTPException(403, str(e))
        return {"items": [_item_out(r.item) for r in rs],
                "flagged": [r.item.id for r in rs if "contains_instructions" in r.item.flags]}

    @app.get("/v1/consent")
    def consent(uid: str = Depends(user)):
        return [dataclasses.asdict(g) | {"max_sensitivity": g.max_sensitivity.value,
                                         "active": g.revoked_at is None} for g in ci.ledger.grants(uid)]

    @app.post("/v1/consent")
    def grant(body: ConsentIn, uid: str = Depends(user)):
        try:
            g = ci.consent(uid, body.source, body.purpose, body.provider, body.max_sensitivity, body.note)
        except ValueError as e:
            raise HTTPException(422, str(e))
        return dataclasses.asdict(g) | {"max_sensitivity": g.max_sensitivity.value}

    @app.delete("/v1/consent/{grant_id}")
    def revoke(grant_id: str, delete_stored: bool = False, uid: str = Depends(user)):
        return owned(ci.revoke, uid, grant_id, delete_stored)

    @app.post("/v1/ask")
    def ask(body: AskIn, uid: str = Depends(user)):
        try:
            r = ci.ask(uid, body.task, body.provider, body.model, body.budget_tokens, body.assist_mode)
        except ProviderError as e:   # the model's side failed, not the request: a client may try again
            if e.kind in ("no_credentials", "config", "request"):
                raise HTTPException(422, str(e))
            raise HTTPException(429 if e.kind == "rate_limit" else 504 if e.kind == "timeout" else 503, str(e))
        except (ValueError, RuntimeError) as e:
            raise HTTPException(422, str(e))
        return {"interaction_id": r.interaction_id, "text": r.text, "receipt": r.receipt}

    @app.post("/v1/feedback/{interaction_id}")
    def feedback(interaction_id: str, body: FeedbackIn, uid: str = Depends(user)):
        signals = {k: v for k, v in body.model_dump().items() if v is not None}
        return {"reward": owned(ci.feedback, uid, interaction_id, **signals)}

    @app.get("/v1/interactions")
    def interactions(uid: str = Depends(user)):
        return ci.store.list_interactions(uid)

    @app.get("/v1/interactions/{interaction_id}")
    def receipt(interaction_id: str, uid: str = Depends(user)):
        return owned(ci.receipt, uid, interaction_id)

    @app.get("/v1/dna")
    def dna(uid: str = Depends(user)):
        return ci.dna(uid)

    @app.get("/v1/metrics")
    def metrics(uid: str = Depends(user)):
        return ci.metrics(uid)

    @app.get("/v1/audit")
    def audit(uid: str = Depends(user), limit: int = 500):
        ok, bad = ci.audit.verify()
        return {"chain_ok": ok, "first_bad_seq": bad, "head": ci.audit.head(),
                "entries": ci.audit.entries(uid)[-limit:]}

    @app.get("/v1/export")
    def export(uid: str = Depends(user)):
        out = ci.export(uid)
        for entry in out["projects"]:                 # what only the server knows: who may see it, and what each was sent
            pid = entry["project"]["id"]
            try:
                entry["providers"], entry["disclosures"] = ws.provider_vendors(uid, pid), agent.disclosures(uid, pid)
            except (KeyError, ValueError, TypeError) as e:   # a project that cannot be opened is already named in it
                entry["providers"], entry["disclosures"] = [], []
                entry["unreadable"].append({"table": "projects", "id": pid, "error": type(e).__name__, "part": "providers"})
        return out

    @app.post("/v1/growth/goals")
    def goals(body: GoalsIn, uid: str = Depends(user)):
        try:
            ci.set_growth_goals(uid, body.task_types)
        except ValueError as e:
            raise HTTPException(422, str(e))
        return {"ok": True}

    @app.post("/v1/growth/probe")
    def probe(body: ProbeIn, uid: str = Depends(user)):
        return ci.probe(uid, body.skill, body.correct, body.assisted)

    # ------------------------------------------------------------------ workspace slice
    from . import registry
    from .agent import Agent
    from .exchange import ClaimLedger, Gateway
    from .governor import Governor
    from .tasks import TaskQueue, TaskStateError
    from .workspace import Workspace, WorkspaceError, render_briefing

    ws = Workspace(ci)
    ledger = ClaimLedger(ws)
    queue = TaskQueue(ws, Governor(ws), claims=ledger)
    agent = Agent(ci, ws, queue, ledger)
    gateway = Gateway(ci, ws, queue, ledger, agent.adapter)
    queue.recover()  # nothing that was running when the server stopped is re-run
    app.state.workspace, app.state.queue, app.state.agent, app.state.gateway = ws, queue, agent, gateway

    def guard(fn, *a, **k):
        try:
            return fn(*a, **k)
        except KeyError:
            raise HTTPException(404, "not found")
        except PermissionError as e:  # provider access revoked or never granted
            raise HTTPException(403, str(e))
        except (WorkspaceError, ValueError) as e:
            raise HTTPException(422, str(e))
        except (ProviderError, httpx.HTTPError) as e:
            raise HTTPException(502, f"model provider error: {e}")
        except (TaskStateError, RuntimeError) as e:
            raise HTTPException(409, str(e))

    app.state.run_service = run_service

    def runs():
        if app.state.run_service is None:
            try:
                from .run_service import RunService
            except ImportError:
                raise HTTPException(503, "Execution service unavailable; install the integrated ALTER build.") from None
            app.state.run_service = RunService(ci)
        return app.state.run_service

    @app.get("/v1/projects/{pid}/runs")
    def run_list(pid: str, uid: str = Depends(user)):
        guard(ws.get_project, uid, pid)
        return guard(runs().list, uid, pid)

    @app.post("/v1/projects/{pid}/runs")
    def run_start(pid: str, body: RunStartIn, uid: str = Depends(user)):
        guard(ws.get_project, uid, pid)
        if not body.objective.strip():
            raise HTTPException(422, "objective must contain text")
        return guard(runs().start, uid, pid, body.objective, set(guard(ws.provider_vendors, uid, pid)))

    @app.get("/v1/projects/{pid}/runs/{rid}")
    def run_get(pid: str, rid: str, uid: str = Depends(user)):
        return guard(runs().get, uid, pid, rid)

    @app.get("/v1/projects/{pid}/runs/{rid}/events")
    def run_events(pid: str, rid: str, uid: str = Depends(user)):
        return guard(runs().get, uid, pid, rid)["events"]

    @app.post("/v1/projects/{pid}/runs/{rid}/advance")
    def run_advance(pid: str, rid: str, uid: str = Depends(user)):
        guard(ws.get_project, uid, pid)
        return guard(runs().advance, uid, pid, rid)

    @app.post("/v1/projects/{pid}/runs/{rid}/pause")
    def run_pause(pid: str, rid: str, uid: str = Depends(user)):
        guard(ws.get_project, uid, pid)
        return guard(runs().pause, uid, pid, rid)

    @app.post("/v1/projects/{pid}/runs/{rid}/resume")
    def run_resume(pid: str, rid: str, uid: str = Depends(user)):
        guard(ws.get_project, uid, pid)
        return guard(runs().resume, uid, pid, rid)

    @app.post("/v1/projects/{pid}/runs/{rid}/cancel")
    def run_cancel(pid: str, rid: str, uid: str = Depends(user)):
        guard(ws.get_project, uid, pid)
        return guard(runs().cancel, uid, pid, rid)

    @app.post("/v1/projects/{pid}/runs/{rid}/steer")
    def run_steer(pid: str, rid: str, body: RunSteerIn, uid: str = Depends(user)):
        guard(ws.get_project, uid, pid)
        if not body.message.strip():
            raise HTTPException(422, "message must contain text")
        return guard(runs().steer, uid, pid, rid, body.message)

    @app.post("/v1/projects/{pid}/runs/{rid}/approvals/{tid}")
    def run_approval(pid: str, rid: str, tid: str, body: RunApprovalIn, uid: str = Depends(user),
                     x_mayank_approver: str = Header(default="")):
        guard(ws.get_project, uid, pid)
        if body.approve:
            approver(x_mayank_approver)
        return guard(runs().resolve, uid, pid, rid, tid, approve=body.approve)

    def turn_out(t):
        return t.as_dict() if hasattr(t, "as_dict") else t

    def project_out(p):
        return dataclasses.asdict(p)

    @app.get("/v1/projects")
    def projects(uid: str = Depends(user)):
        return [project_out(p) for p in ws.list_projects(uid)]

    @app.post("/v1/projects")
    def create_project(body: ProjectIn, uid: str = Depends(user)):
        return project_out(guard(ws.create_project, uid, body.name, body.objective, body.success_criteria,
                                 body.constraints, body.providers))

    @app.get("/v1/projects/{pid}")
    def project(pid: str, uid: str = Depends(user)):
        return {"project": project_out(guard(ws.get_project, uid, pid)), "briefing": guard(agent.briefing, uid, pid),
                "providers": guard(ws.provider_vendors, uid, pid)}

    @app.get("/v1/projects/{pid}/providers")
    def providers(pid: str, uid: str = Depends(user)):
        return {"vendors": guard(ws.provider_vendors, uid, pid), "known": list(registry.VENDORS)}

    @app.post("/v1/projects/{pid}/providers")
    def grant_provider(pid: str, body: ProviderIn, uid: str = Depends(user)):
        guard(ws.grant_provider, uid, pid, body.vendor, "granted by you")
        return {"vendors": ws.provider_vendors(uid, pid)}

    @app.delete("/v1/projects/{pid}/providers/{vendor}")
    def revoke_provider(pid: str, vendor: str, uid: str = Depends(user)):
        n = guard(ws.revoke_provider, uid, pid, vendor)
        return {"revoked": n, "vendors": ws.provider_vendors(uid, pid)}

    @app.get("/v1/projects/{pid}/disclosures")
    def disclosures(pid: str, uid: str = Depends(user)):
        return guard(agent.disclosures, uid, pid)

    @app.get("/v1/projects/{pid}/briefing")
    def briefing_preview(pid: str, vendor: str, uid: str = Depends(user)):
        """What a new session with `vendor` would be given, and what would be withheld and why."""
        if vendor not in registry.VENDORS:
            raise HTTPException(422, f"vendor must be one of {registry.VENDORS}")
        b = guard(agent.briefing, uid, pid, vendor)
        return {"vendor": vendor, "allowed": vendor in ws.provider_vendors(uid, pid), "text": render_briefing(b),
                "withheld": b["withheld"]}

    @app.post("/v1/projects/{pid}/notes/{nid}/release")
    def release_note(pid: str, nid: str, uid: str = Depends(user)):
        return guard(ws.release_note, uid, pid, nid)

    @app.post("/v1/projects/{pid}/claims/{cid}/release")
    def release_claim(pid: str, cid: str, uid: str = Depends(user)):
        return guard(ledger.release, uid, pid, cid)

    @app.get("/v1/projects/{pid}/claims")
    def claims(pid: str, uid: str = Depends(user)):
        return guard(ledger.list, uid, pid)

    @app.post("/v1/projects/{pid}/claims")
    def add_claim(pid: str, body: ClaimIn, uid: str = Depends(user)):
        return guard(ledger.add, uid, pid, body.statement, body.evidence_refs, body.uncertainty, {"kind": "person"})

    @app.get("/v1/projects/{pid}/route")
    def route(pid: str, role: str = "verify", claim_id: str | None = None, include_test_doubles: bool = False,
              uid: str = Depends(user)):
        author = guard(ledger.get, uid, pid, claim_id)["author"] if claim_id else None
        return guard(registry.route, role, set(guard(ws.provider_vendors, uid, pid)), author,
                     include_test_doubles).as_dict()

    @app.post("/v1/projects/{pid}/claims/{cid}/verify")
    def verify(pid: str, cid: str, body: VerifyIn, uid: str = Depends(user)):
        chosen = None
        provider, model = body.provider, body.model
        if provider is None:
            r = registry.route("verify", set(guard(ws.provider_vendors, uid, pid)), guard(ledger.get, uid, pid, cid)["author"],
                               body.include_test_doubles)
            if r.entry is None:
                raise HTTPException(409, r.reason)
            provider, model, chosen = r.entry.provider, r.entry.model, r.as_dict()
        out = guard(gateway.verify_claim, uid, pid, cid, provider, model)
        return out | {"route": chosen}

    @app.post("/v1/projects/{pid}/claims/{cid}/resolve")
    def resolve_claim(pid: str, cid: str, body: ResolveIn, uid: str = Depends(user)):
        if body.test_task_id:
            return guard(gateway.resolve_with_test, uid, pid, cid, body.test_task_id, body.note)
        if body.decision is None:
            raise HTTPException(422, "give a decision or a test_task_id")
        return guard(ledger.resolve, uid, pid, cid, body.decision, "person", body.note)

    @app.get("/v1/projects/{pid}/exchange")
    def exchange(pid: str, uid: str = Depends(user)):
        return guard(gateway.messages, uid, pid)

    @app.get("/v1/models")
    def models(uid: str = Depends(user)):
        return registry.describe(ledger.track_record(uid))

    @app.patch("/v1/projects/{pid}")
    def patch_project(pid: str, body: ProjectPatch, uid: str = Depends(user)):
        return project_out(guard(ws.update_project, uid, pid, **body.model_dump()))

    @app.delete("/v1/projects/{pid}")
    def delete_project(pid: str, uid: str = Depends(user)):
        return guard(ws.delete_project, uid, pid)

    @app.post("/v1/projects/{pid}/notes")
    def add_note(pid: str, body: NoteIn, uid: str = Depends(user)):
        return guard(ws.add_note, uid, pid, body.kind, body.text, "user")

    @app.post("/v1/projects/{pid}/notes/{nid}/resolve")
    def resolve_note(pid: str, nid: str, uid: str = Depends(user)):
        guard(ws.resolve_note, uid, pid, nid)
        return {"ok": True}

    @app.post("/v1/projects/{pid}/workspace")
    def authorize(pid: str, body: WorkspaceIn, uid: str = Depends(user)):
        aid = guard(ws.authorize_workspace, uid, pid, body.root, body.run_argv, body.allow_write, body.run_timeout_s,
                    body.test_confinement)
        return {"authorization_id": aid}

    @app.post("/v1/projects/{pid}/chat")
    def chat(pid: str, body: ChatIn, uid: str = Depends(user)):
        guard(ws.get_project, uid, pid)
        return turn_out(guard(agent.send, uid, pid, body.message, body.provider, body.model, body.new_session))

    @app.get("/v1/projects/{pid}/session")
    def session(pid: str, uid: str = Depends(user)):
        guard(ws.get_project, uid, pid)
        return guard(agent.transcript, uid, pid)

    @app.post("/v1/projects/{pid}/session/close")
    def close_session(pid: str, uid: str = Depends(user)):
        guard(ws.get_project, uid, pid)
        return {"reflection": guard(agent.close_session, uid, pid)}

    @app.get("/v1/tasks")
    def tasks(uid: str = Depends(user), project_id: str | None = None, status: str | None = None):
        return [t.public() for t in queue.list(uid, project_id, status)]

    @app.get("/v1/tasks/{tid}")
    def task(tid: str, uid: str = Depends(user)):
        return guard(queue.get, uid, tid).public()

    @app.post("/v1/tasks/{tid}/approve")
    def approve(tid: str, uid: str = Depends(user), _a: None = Depends(approver)):
        return turn_out(guard(agent.resolve, uid, tid, True))

    @app.post("/v1/tasks/{tid}/deny")
    def deny(tid: str, body: ReasonIn, uid: str = Depends(user)):
        return turn_out(guard(agent.resolve, uid, tid, False, body.reason))

    @app.post("/v1/tasks/{tid}/cancel")
    def cancel(tid: str, uid: str = Depends(user)):
        return turn_out(guard(agent.cancel, uid, tid))

    @app.post("/v1/tasks/{tid}/undo")
    def undo(tid: str, uid: str = Depends(user)):
        return guard(queue.undo, uid, tid)

    @app.get("/v1/autonomy")
    def autonomy(uid: str = Depends(user)):
        return {"mode": ws.get_mode(uid), "halted": ws.is_halted(uid), "grants": ws.all_auths(uid)}

    @app.put("/v1/autonomy")
    def set_mode(body: ModeIn, uid: str = Depends(user), _a: None = Depends(approver)):
        guard(ws.set_mode, uid, body.mode)
        return {"mode": body.mode}

    @app.post("/v1/autonomy/grants")
    def grant_autonomy(body: GrantIn, uid: str = Depends(user), _a: None = Depends(approver)):
        return {"authorization_id": guard(ws.grant_autonomy, uid, body.project_id, body.tools, body.max_actions,
                                          body.max_seconds, body.ttl_minutes)}

    @app.delete("/v1/autonomy/grants/{aid}")
    def revoke_grant(aid: str, uid: str = Depends(user)):
        return {"revoked": ws.revoke(uid, aid)}

    @app.post("/v1/autonomy/halt")
    def halt(uid: str = Depends(user)):
        return queue.halt(uid)

    @app.post("/v1/autonomy/resume")
    def resume(uid: str = Depends(user), _a: None = Depends(approver)):
        ws.set_halted(uid, False)
        return {"halted": False}

    @app.post("/v1/preferences")
    def preference(body: PrefIn, uid: str = Depends(user)):
        return guard(agent.set_collaboration_preference, uid, body.topic, body.value)

    # ------------------------------------------------------------------ MAYANK (/mayank)
    # The field the page draws, its search, and the audit chain as a live feed. Every action the
    # page takes goes through the routes above (approve, deny, pause, steer, halt, probe), so
    # MAYANK has no authority of its own.
    from . import beliefs
    from . import challenge as challenge_mod
    from . import mayank

    def runs_or_none():
        try:
            return runs()
        except HTTPException:
            return None

    def field_kw():
        return {"ws": ws, "queue": queue, "ledger": ledger, "runs": runs_or_none()}

    @app.get("/v1/mayank/field")
    def mayank_field(uid: str = Depends(user)):
        return mayank.field(ci, uid, **field_kw())

    @app.get("/v1/mayank/search")
    def mayank_search(q: str = Query(..., max_length=300), k: int = 24, uid: str = Depends(user)):
        return mayank.search(ci, uid, q, k=k, **field_kw())

    @app.get("/v1/mayank/events")
    def mayank_events(after: int = 0, wait: float = 20.0, run_after: int | None = None, uid: str = Depends(user)):
        return mayank.events(ci, uid, after, wait, run_after=run_after)

    @app.post("/v1/mayank/hypotheses")
    def mayank_challenge(body: HypothesisIn, uid: str = Depends(user)):
        return guard(challenge_mod.challenge, ci, uid, body.claim, project_id=body.project_id)  # 409: routing refused

    @app.post("/v1/mayank/hypotheses/{cid}/resolve")
    def mayank_resolve(cid: str, body: HypothesisOutcomeIn, uid: str = Depends(user)):
        rec = guard(challenge_mod.resolve, ci, uid, cid, body.outcome, body.note)
        if body.outcome in beliefs.OUTCOMES and beliefs.exists(ci, uid, cid):  # one outcome, one fact
            try:
                beliefs.resolve(ci, uid, cid, body.outcome, ledger=ledger, sync_record=False)
            except beliefs.Closed:
                pass  # already resolved that way
        return rec

    def session_runtime(uid: str):
        from .horizon.runtime import Runtime
        return Runtime(ci, uid, origin="cockpit", ws=ws, queue=queue, ledger=ledger, runs=runs_or_none())

    @app.post("/v1/mayank/ask")
    def mayank_ask(body: MayankAskIn, uid: str = Depends(user)):
        # Through the session runtime the terminal uses (horizon/runtime.py): the same answer as mayank.ask, plus its
        # claims checked against the person's records, and every step on the shared session log, so the terminal shows
        # a question asked here as it happens.
        first = body.first.model_dump() if body.first else None

        def run():
            t = session_runtime(uid).ask(body.question, first=first, raise_errors=True)
            return {**(t.answer or {}), "claims": t.claims}
        return guard(run)  # 409 when routing refuses, with its reason

    @app.get("/v1/mayank/session")
    def mayank_session(after: int = 0, wait: float = 0.0, uid: str = Depends(user)):
        from .horizon import bus
        return bus.wait_since(ci, uid, after, wait)

    @app.post("/v1/mayank/session/check")
    def mayank_session_check(uid: str = Depends(user)):
        """The current turn's claims to a second, different model (one model call), from either window."""
        from .horizon import bus
        from .horizon.session import Session
        sess = Session()
        for ev in bus.since(ci, uid, 0, bus.RING)["events"]:
            sess.apply(ev)
        turn = sess.turn_for_check()
        if turn is None:
            raise HTTPException(409, "nothing to check: the session has no answered question with claims")
        return guard(session_runtime(uid).check, turn)

    @app.delete("/v1/mayank/session")
    def mayank_session_forget(uid: str = Depends(user)):
        from .horizon import bus
        return {"deleted_versions": bus.forget(ci, uid)}

    @app.post("/v1/mayank/invalidate")
    def mayank_invalidate(body: MayankInvalidateIn, uid: str = Depends(user)):
        """Everything in the person's records that could invalidate a hypothesis: model calls, governed like any."""
        return guard(mayank.invalidate, ci, uid, body.hypothesis, provider=body.provider, model=body.model, ws=ws)

    @app.post("/v1/mayank/watches")
    def mayank_watch_start(body: MayankInvalidateIn, uid: str = Depends(user)):
        """Put a hypothesis under watch: every record added from now on is checked against it (model calls)."""
        return guard(mayank.watch_start, ci, uid, body.hypothesis, provider=body.provider, model=body.model, ws=ws)

    @app.get("/v1/mayank/watches")
    def mayank_watches(uid: str = Depends(user)):
        return mayank.watches(ci, uid)

    @app.post("/v1/mayank/watches/check")
    def mayank_watch_check(uid: str = Depends(user)):
        """Check the records added since each watch last looked (model calls, only for new records)."""
        return guard(mayank.watch_check, ci, uid, ws=ws)

    @app.post("/v1/mayank/watches/{wid}/papers")
    def mayank_watch_papers(wid: str, body: dict, uid: str = Depends(user)):
        """Also watch new papers (OpenAlex) for this hypothesis: the model writes the search queries once."""
        on = body.get("on", True)
        if not isinstance(on, bool):     # bool("false") is True: only a JSON boolean turns egress on
            raise HTTPException(422, "on must be true or false")
        return guard(mayank.watch_papers, ci, uid, wid, on=on, ws=ws)

    @app.post("/v1/mayank/watches/{wid}/alerts/{note}/feedback")
    def mayank_alert_feedback(wid: str, note: str, body: dict, uid: str = Depends(user)):
        """Rate one alert: useful, knew, noise (or clear). Stays on this computer."""
        verdict = body.get("verdict")
        if not isinstance(verdict, str):
            raise HTTPException(422, "verdict must be one of useful, knew, noise, clear")
        return guard(mayank.alert_feedback, ci, uid, wid, note, verdict)

    @app.post("/v1/mayank/watches/{wid}/alerts/{note}/decision")
    def mayank_alert_decision(wid: str, note: str, body: dict, uid: str = Depends(user)):
        """Keep the hypothesis or revise its wording, after this alert, with the reasons. Stays on this computer."""
        decision, why, to, keep = body.get("decision"), body.get("why"), body.get("to"), body.get("note", True)
        unless = body.get("unless")
        if decision not in mayank.DECISIONS or not isinstance(why, str) or not isinstance(keep, bool) \
                or (to is not None and not isinstance(to, str)) or (unless is not None and not isinstance(unless, str)):
            raise HTTPException(422, "decision is retain or revise, why is text, to is text, unless is text, note is true or false")
        return guard(mayank.alert_decide, ci, uid, wid, note, decision, why, to=to, keep_note=keep, unless=unless)

    @app.get("/v1/mayank/watches/{wid}/history")
    def mayank_watch_history(wid: str, uid: str = Depends(user)):
        """How the watched hypothesis changed: its first wording, every decision with its reasons, the wording now."""
        return guard(mayank.watch_history, ci, uid, wid)

    @app.get("/v1/mayank/retractions")
    def mayank_retractions(uid: str = Depends(user)):
        """Cited papers with a retraction, expression of concern or correction, as last checked (no network call)."""
        return mayank.retractions(ci, uid)

    @app.post("/v1/mayank/retractions")
    def mayank_retractions_on(body: dict, uid: str = Depends(user)):
        on = body.get("on", True)
        if not isinstance(on, bool):
            raise HTTPException(422, "on must be true or false")
        return mayank.retractions_on(ci, uid, on)

    @app.post("/v1/mayank/retractions/check")
    def mayank_retractions_check(force: bool = False, uid: str = Depends(user)):
        """Check every DOI the notes cite with Crossref (only the DOIs go), at most about once a day unless force."""
        return mayank.retractions_check(ci, uid, ws=ws, force=force)

    @app.get("/v1/mayank/digest")
    def mayank_digest(since: str | None = None, mark: bool = False, uid: str = Depends(user)):
        """What the watches did since the last digest (or since). A look does not move the last-digest time unless mark."""
        return guard(mayank.digest, ci, uid, ws=ws, since=since, mark=mark)

    @app.get("/v1/mayank/watches/report")
    def mayank_watch_report(uid: str = Depends(user)):
        """Counts only, no text: what each watch checked and raised, and how its alerts were rated."""
        return mayank.watch_report(ci, uid)

    @app.post("/v1/mayank/watches/{wid}/stop")
    def mayank_watch_stop(wid: str, body: dict | None = None, uid: str = Depends(user)):
        outcome = (body or {}).get("outcome")
        if outcome is not None and outcome not in ("held", "failed"):
            raise HTTPException(422, "outcome is held or failed")
        return guard(mayank.watch_stop, ci, uid, wid, outcome)

    @app.post("/v1/mayank/watches/{wid}/prediction")
    def mayank_watch_prediction(wid: str, body: dict, uid: str = Depends(user)):
        """What the person expects: how sure (0-100) and the threat they expect most. Marked as after results."""
        conf, exp = body.get("confidence"), body.get("expected")
        if (conf is not None and (not isinstance(conf, int) or isinstance(conf, bool))) or (exp is not None and not isinstance(exp, str)):
            raise HTTPException(422, "confidence is a whole number 0-100, expected is text")
        return guard(mayank.prediction_set, ci, uid, wid, conf, exp)

    @app.get("/v1/mayank/watches/{wid}")
    def mayank_watch_show(wid: str, uid: str = Depends(user)):
        """One hypothesis, all of it (contract mayank/1, docs/MAYANK_API_V1.md): its wordings, the assumptions with the
        person's word on each, the objections with their state, provenance and decisions, the supporting notes, and
        what the last test could not decide. No model call."""
        return guard(mayank.watch_show, ci, uid, wid)

    @app.post("/v1/mayank/watches/{wid}/assumptions/{aid}")
    def mayank_watch_assumption(wid: str, aid: str, body: dict, uid: str = Depends(user)):
        """Confirm, correct (with text), drop or restore one assumption ("all" confirms every one still proposed)."""
        action, text = body.get("action"), body.get("text")
        if action not in ("confirm", "correct", "drop", "restore") or (text is not None and not isinstance(text, str)):
            raise HTTPException(422, "action is confirm, correct, drop or restore; text is text")
        return guard(mayank.assumption_set, ci, uid, wid, aid, action, text)

    @app.post("/v1/mayank/watches/{wid}/assumptions")
    def mayank_watch_assumption_add(wid: str, body: dict, uid: str = Depends(user)):
        """Add an assumption of the person's own."""
        text = body.get("text")
        if not isinstance(text, str):
            raise HTTPException(422, "text is the assumption's words")
        return guard(mayank.assumption_set, ci, uid, wid, "-", "add", text)

    @app.post("/v1/mayank/watches/{wid}/alerts/{ref}/reopen")
    def mayank_objection_reopen(wid: str, ref: str, body: dict, uid: str = Depends(user)):
        """Reopen an objection the person resolved, or a threat a note of theirs answered, with their reason."""
        why = body.get("why")
        if not isinstance(why, str):
            raise HTTPException(422, "why is text: what makes it open again")
        return guard(mayank.objection_reopen, ci, uid, wid, ref, why)

    @app.post("/v1/mayank/watches/{wid}/method")
    def mayank_watch_method(wid: str, body: dict, uid: str = Depends(user)):
        """How the watch checks each new note: retrieval (the default) or two-step."""
        method = body.get("method")
        if method not in ("retrieval", "two-step"):
            raise HTTPException(422, "method is retrieval or two-step")
        return guard(mayank.watch_method, ci, uid, wid, method)

    @app.post("/v1/mayank/watches/{wid}/retest")
    def mayank_watch_retest(wid: str, uid: str = Depends(user)):
        """Test the hypothesis again, as worded now, with the assumptions as the person left them (routed model calls)."""
        return guard(mayank.watch_retest, ci, uid, wid, ws=ws)


    @app.post("/v1/mayank/amplify/{iid}/mark")
    def mayank_amplify_mark(iid: str, body: AmplifyMarkIn, uid: str = Depends(user)):
        """The person's verdict on their own first answer, once they have read MAYANK's. No model is called."""
        return guard(beliefs.mark_amplify, ci, uid, iid, body.correct)

    @app.post("/v1/mayank/hypotheses/{cid}/assumptions/{k}/challenge")
    def mayank_interrogate(cid: str, k: int, uid: str = Depends(user)):
        return guard(mayank.challenge_assumption, ci, uid, cid, k)

    @app.get("/v1/mayank/history")
    def mayank_history(limit: int = 4000, uid: str = Depends(user)):
        return mayank.history(ci, uid, limit)

    @app.post("/v1/mayank/debates")
    def mayank_debate(body: DebateIn, uid: str = Depends(user)):
        return guard(mayank.debate_start, ci, uid, body.claim, tuple(body.models or ()), body.about)

    @app.post("/v1/mayank/debates/{did}/turn")
    def mayank_debate_turn(did: str, uid: str = Depends(user)):
        return guard(mayank.debate_turn, ci, uid, did)  # a routed model call

    @app.post("/v1/mayank/debates/{did}/judge")
    def mayank_debate_judge(did: str, uid: str = Depends(user)):
        return guard(mayank.debate_judge, ci, uid, did)  # a routed model call

    @app.post("/v1/mayank/hypotheses/{cid}/evidence")
    def mayank_rebut(cid: str, body: HypothesisEvidenceIn, uid: str = Depends(user)):
        return guard(mayank.challenge_with_evidence, ci, uid, cid, body.evidence)

    # Beliefs (beliefs.py): the person's confidence on a hypothesis, assumption, claim or debate, by
    # its own id (an assumption's id has a slash, hence :path). No route here calls a model.
    @app.get("/v1/mayank/beliefs")
    def mayank_beliefs(uid: str = Depends(user)):
        return beliefs.export(ci, uid)  # everything stored, with the computed numbers

    @app.get("/v1/mayank/calibration")
    def mayank_calibration(uid: str = Depends(user)):
        return beliefs.calibration(ci, uid)

    # MAYANK's kernel (`mayank`): the twenty agents, recent runs and the events since a cursor, read from kernel.db
    @app.get("/v1/mayank/kernel")
    def mayank_kernel(since: int = 0, uid: str = Depends(user)):
        from pathlib import Path as _P

        from .kernel import telemetry
        home = None if ci.store.path == ":memory:" else _P(ci.store.path).parent
        # kernel.db holds the runs of this home's owner (the identity `mayank` runs as, the home's token): their
        # instructions and answers, decrypted here. Another identity on the same home sees none of it.
        owner = telemetry.owner(ci, home)
        if owner is None or uid != owner:
            return telemetry.snapshot(None, since=since) | {"note": "the kernel's runs belong to this computer's owner"}
        return telemetry.snapshot(home, since=since)

    # MAYANK's background queue (kernel/queue.py): cancel a waiting job, or queue again one that was interrupted or
    # failed. The owner's only, as their runs are; neither calls a model here (a retried job runs in the worker).
    @app.post("/v1/mayank/queue/{job}/{action}")
    def mayank_queue(job: str, action: str, uid: str = Depends(user)):
        import re as _re
        from pathlib import Path as _P

        from .kernel import queue, telemetry
        if action not in ("cancel", "retry") or not _re.fullmatch(r"job_[0-9a-f]{12}", job):
            raise HTTPException(404, "no such action")
        home = None if ci.store.path == ":memory:" else _P(ci.store.path).parent
        owner = telemetry.owner(ci, home)
        if owner is None or uid != owner:
            raise HTTPException(403, "the kernel's runs belong to this computer's owner")
        s = telemetry._store(home)
        if s is None or queue.job(s, job) is None:
            raise HTTPException(404, "no such job")
        said = queue.cancel(s, job) if action == "cancel" else queue.retry(s, job)
        if said == "queued":
            queue.ensure_worker(home)
        return {"job": job, "said": said, "ok": said in ("cancelled", "queued")}

    @app.post("/v1/mayank/beliefs/{bid:path}/confidence")
    def belief_confidence(bid: str, body: BeliefConfidenceIn, uid: str = Depends(user)):
        return guard(beliefs.state_confidence, ci, uid, bid, body.p, ledger=ledger)

    @app.post("/v1/mayank/beliefs/{bid:path}/evidence/{eid}/accept")
    def belief_accept(bid: str, eid: str, body: BeliefDecisionIn | None = None, uid: str = Depends(user)):
        return guard(beliefs.decide, ci, uid, bid, eid, True, body.strength if body else None)

    @app.post("/v1/mayank/beliefs/{bid:path}/evidence/{eid}/reject")
    def belief_reject(bid: str, eid: str, uid: str = Depends(user)):
        return guard(beliefs.decide, ci, uid, bid, eid, False)

    @app.post("/v1/mayank/beliefs/{bid:path}/evidence")
    def belief_evidence(bid: str, body: BeliefEvidenceIn, uid: str = Depends(user)):
        return guard(beliefs.add_evidence, ci, uid, bid, direction=body.direction, strength=body.strength,
                     text=body.text, provenance=body.provenance, ref=body.ref, queue=queue, ledger=ledger,
                     reliability=body.reliability)

    @app.post("/v1/mayank/beliefs/{bid:path}/otherwise")
    def belief_otherwise(bid: str, body: BeliefOtherwiseIn, uid: str = Depends(user)):
        return guard(beliefs.state_otherwise, ci, uid, bid, body.p, ledger=ledger)

    @app.post("/v1/mayank/beliefs/{bid:path}/rests_on")
    def belief_rests_on(bid: str, body: BeliefRestsOnIn, uid: str = Depends(user)):
        return guard(beliefs.add_rests_on, ci, uid, bid, body.on, ledger=ledger)

    @app.delete("/v1/mayank/beliefs/{bid:path}/rests_on/{on:path}")
    def belief_rests_on_remove(bid: str, on: str, uid: str = Depends(user)):
        return guard(beliefs.remove_rests_on, ci, uid, bid, on)

    # `alter mayank`: a one-time code from this home becomes the token, once, so no URL carries it (handoff.py).
    @app.post("/v1/mayank/handoff")
    def mayank_handoff(body: HandoffIn):
        from pathlib import Path as _P

        from . import handoff
        if ci.store.path == ":memory:":
            raise HTTPException(404, "not found")
        home = _P(ci.store.path).parent
        if not handoff.redeem(home, body.code):
            raise HTTPException(401, "that code is spent, expired or unknown: run alter mayank again")
        tok = home / "token"
        if not tok.is_file():
            raise HTTPException(404, "this home has no token file")
        return {"token": tok.read_text().strip(), "approver": approver_secret}

    # The natural voice (voice.py): runs on this computer; no reply text leaves it.
    @app.get("/v1/mayank/voice")
    def mayank_voice_status(uid: str = Depends(user)):
        from . import voice
        st = voice.status()
        return st | {"voices": voice.voices() if st["installed"] else []}

    @app.post("/v1/mayank/voice")
    def mayank_voice(body: VoiceIn, uid: str = Depends(user)):
        from . import voice
        try:
            samples, rate = voice.synthesize(body.text, body.voice or voice.DEFAULT_VOICE, body.speed)
        except voice.VoiceUnavailable as e:
            raise HTTPException(503, str(e)) from None
        except ValueError as e:
            raise HTTPException(422, str(e)) from None
        return Response(voice.wav(samples, rate), media_type="audio/wav", headers={"Cache-Control": "no-store"})

    @app.get("/v1/mayank/beliefs/due")
    def mayank_beliefs_due(uid: str = Depends(user)):
        return beliefs.due(ci, uid)  # open beliefs whose resolve-by date has come; reads only

    @app.put("/v1/mayank/beliefs/{bid:path}/resolve_by")
    def belief_resolve_by(bid: str, body: BeliefResolveByIn, uid: str = Depends(user)):
        return guard(beliefs.set_resolve_by, ci, uid, bid, body.date)

    @app.post("/v1/mayank/beliefs/{bid:path}/resolve")
    def belief_resolve(bid: str, body: BeliefOutcomeIn, uid: str = Depends(user)):
        return guard(beliefs.resolve, ci, uid, bid, body.outcome, ledger=ledger)

    @app.delete("/v1/mayank/beliefs/{bid:path}")
    def belief_delete(bid: str, uid: str = Depends(user)):
        return guard(beliefs.delete, ci, uid, bid)

    @app.post("/v1/mayank/tests/answer")
    def mayank_selfcheck(body: SelfCheckAnswerIn, uid: str = Depends(user)):
        """A self-marked check: recorded exactly as /v1/growth/probe (unassisted), plus how sure you were."""
        return guard(beliefs.record_selfcheck, ci, uid, body.skill, body.correct, body.confidence)

    dash = Path(str(resources.files("pcim") / "dashboard"))
    if dash.exists():
        app.mount("/static", StaticFiles(directory=dash), name="static")

        def _page(name: str) -> HTMLResponse:
            """A page of this origin, which holds the person's token: scripts from itself alone (inline ones by hash)."""
            html = (dash / name).read_text()
            return HTMLResponse(html, headers={"Content-Security-Policy": page_csp(html),
                                               "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer"})

        @app.get("/mayank", response_class=HTMLResponse)
        def mayank_page():
            return _page("mayank.html")

        @app.get("/", response_class=HTMLResponse)
        def index():
            return _page("index.html")

        @app.get("/vendor/mediapipe/{name:path}")
        def mediapipe_file(name: str):
            """Camera hands' files, from this computer only (hands.py: pinned, SHA-256 checked at install)."""
            from fastapi.responses import FileResponse
            from . import hands
            path = hands.path_of(name)
            if path is None:
                raise HTTPException(404, "camera hands' files are not on this computer: alter hands install")
            return FileResponse(path, media_type=hands.TYPES.get(Path(name).suffix, "application/octet-stream"),
                                headers={"X-Content-Type-Options": "nosniff"})

    return app
