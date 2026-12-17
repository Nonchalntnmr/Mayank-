"""Capability discovery: what MAYANK can already do for you that you have not used, shown only when your own
store says it would help.

MAYANK should expand what one person can accomplish, and most of what it can do stays invisible until someone
says it exists. So this reads your store and names a capability only on evidence of your own: a count, a date,
an example, from records on this computer. Each suggestion says what MAYANK would do, the exact command, and what
it will not do. Nothing here runs anything, calls a model or sends anything anywhere.

Rules, each held by a test (tests/test_discover.py):
- only capabilities that exist: every command shown is dispatched by `mayank` or handled by its view;
- only on this person's evidence, shown with its numbers;
- never once it is used (the audit chain, the settings, or for /check the session log says so), and never again
  after the person says no;
- read-only: counts from plain columns first; text is decrypted only for the newest RECENT requests (the detectors
  that read what was asked) and, for the retraction check, the notes' DOIs.

Ranking: each detector has a threshold (the least evidence it needs); a suggestion's strength is its evidence
count over that threshold, and the strongest comes first.
"""
from __future__ import annotations

import dataclasses
import datetime as dt
import json

STATE = "mayank.discover"   # sealed with the person's key: what they said no to, and when
RECENT = 150                # newest model requests whose text the calculation and ambition detectors read
WINDOW_DAYS = 30            # hand approvals counted for /autonomy low


@dataclasses.dataclass
class Finding:
    id: str
    name: str
    does: str          # what MAYANK would do for you
    evidence: str      # why it is shown to you: your numbers
    command: str       # exactly what to type
    wont: str          # what it will not do
    strength: float    # evidence count over the detector's threshold (>= 1)
    first: str | None = None   # a step needed before the command works here
    prefill: str | None = None  # a command of the view's own, ready to put in the composer (never sent for you)

    def as_dict(self) -> dict:
        return dataclasses.asdict(self)


def _clip(s: str, n: int = 70) -> str:
    s = " ".join(str(s or "").split())
    return s if len(s) <= n else s[: n - 1] + "…"


def _question(task: str) -> str:
    """The person's words from a stored request: `alter ask` / `mayank ask` store them inside a template."""
    t = str(task or "")
    if t.startswith("Answer the person's question from the context below") and "\nQuestion: " in t:
        return t.rsplit("\nQuestion: ", 1)[1].strip()
    return t.strip()


class _Store:
    """What the detectors read, each read once and only when a detector asks for it."""

    def __init__(self, ci, uid: str, here=None, models: int | None = None, now: dt.datetime | None = None):
        self.ci, self.uid, self.here, self.models = ci, uid, here, models
        self.now = now or dt.datetime.now(dt.timezone.utc)
        self._cache: dict = {}

    def _once(self, key, fn):
        if key not in self._cache:
            self._cache[key] = fn()
        return self._cache[key]

    def q(self, sql: str, args: tuple = ()) -> list:
        return self.ci.store.query(sql, args)

    def events(self) -> dict[str, int]:
        return self._once("events", lambda: {r["event"]: int(r["n"]) for r in self.q(
            "SELECT event, COUNT(*) AS n FROM audit WHERE user_id=? GROUP BY event", (self.uid,))})

    def n(self, event: str) -> int:
        return self.events().get(event, 0)

    def requests(self) -> list[dict]:
        """The newest RECENT model requests, decrypted: the person's words, cost, latency, how it was answered."""
        def read():
            out = []
            for r in self.q("SELECT id FROM interactions WHERE user_id=? ORDER BY ts DESC LIMIT ?", (self.uid, RECENT)):
                try:
                    rec = self.ci.store.get_interaction(r["id"]) or {}
                except Exception:   # an unreadable row is skipped, never guessed at
                    continue
                out.append({"id": r["id"], "text": _question(rec.get("task") or ""),
                            "cost": rec.get("cost_usd"), "ms": rec.get("latency_ms"), "mode": rec.get("assist_mode"),
                            "type": rec.get("task_type")})
            return out
        return self._once("requests", read)

    def notes(self) -> int:
        return self._once("notes", lambda: int(self.q(
            "SELECT COUNT(*) AS n FROM items WHERE user_id=? AND source='notes' AND superseded_at IS NULL",
            (self.uid,))[0]["n"]))

    def settings(self) -> dict:
        def read():
            rows = self.q("SELECT settings FROM users WHERE id=?", (self.uid,))
            try:
                return json.loads(rows[0]["settings"] or "{}") if rows else {}
            except (TypeError, ValueError):
                return {}
        return self._once("settings", read)

    def session(self) -> list[dict]:
        def read():
            from .horizon import bus
            return bus.since(self.ci, self.uid, 0, bus.RING)["events"]
        return self._once("session", read)


# ---------------------------------------------------------------------- the detectors
def _calc(s: _Store) -> Finding | None:
    if s.n("kernel.run"):
        return None
    from .kernel import solvers
    reqs = [r for r in s.requests() if r["mode"] != "plan" and r["text"]]
    hits = [r for r in reqs if solvers.solve(r["text"]) is not None]
    if len(hits) < 2:
        return None
    cost = sum(r["cost"] or 0 for r in hits)
    secs = sum(r["ms"] or 0 for r in hits) / 1000
    paid = f"; they cost ${cost:.4f} and {secs:.0f} s of waiting" if cost or secs else ""
    return Finding(
        "calc", "Calculations, computed here",
        "MAYANK's kernel works out arithmetic, percentages, units, finance, statistics, equations and date sums on "
        "this computer, and checks each answer a second way, with no model and no cost.",
        f"{len(hits)} of your last {len(reqs)} requests to a model were calculations it computes exactly "
        f"(e.g. “{_clip(hits[0]['text'])}”){paid}.",
        "type the calculation in mayank as you would say it; it goes to the kernel by itself",
        "It answers only what its solvers recognise and says so otherwise; nothing leaves this computer.",
        len(hits) / 2)


def _objective(s: _Store) -> Finding | None:
    if s.n("plan.compile"):
        return None
    from .horizon.objective import is_ambition
    reqs = [r for r in s.requests() if r["mode"] != "plan" and r["text"]]
    hits = [r for r in reqs if is_ambition(r["text"])[0]]
    if len(hits) < 2:
        return None
    return Finding(
        "objective", "Ambitions become objectives",
        "MAYANK turns a goal into an objective: what you most likely mean (with how sure it is), what you will "
        "have, how you will know it is done, the steps in order, what it assumed and what it needs from you. In a "
        "project folder it then does the work under your approval.",
        f"{len(hits)} of your last {len(reqs)} requests asked for something to be done (e.g. "
        f"“{_clip(hits[0]['text'])}”), and each was answered as a question.",
        "/plan " + _clip(hits[0]["text"], 60),
        "Nothing runs until you approve it; each write and test run still asks you unless your autonomy covers it.",
        len(hits) / 2, prefill="/plan " + " ".join(hits[0]["text"].split())[:300])


def _autonomy(s: _Store) -> Finding | None:
    if s.here is None or s.n("autonomy.grant") and _risk_grants(s):
        return None
    since = (s.now - dt.timedelta(days=WINDOW_DAYS)).isoformat()
    rows = s.q(
        "SELECT COUNT(*) AS n FROM audit p JOIN audit a ON a.user_id=p.user_id AND a.event='task.approve' "
        "AND json_extract(a.payload,'$.task')=json_extract(p.payload,'$.task') "
        "WHERE p.user_id=? AND p.event='task.propose' AND p.ts>=? "
        "AND json_extract(p.payload,'$.status')='awaiting_approval' AND json_extract(p.payload,'$.risk')='low' "
        "AND json_extract(p.payload,'$.project')=?", (s.uid, since, s.here.project_id))
    n = int(rows[0]["n"]) if rows else 0
    if n < 3:
        return None
    return Finding(
        "autonomy", "Let low-risk work go ahead",
        "In this project, low-risk writes and test runs (a new file, a small edit, tests on unchanged code) go "
        "ahead without asking, for up to 30 actions or 60 minutes.",
        f"You approved {n} low-risk actions in {s.here.name} by hand in the last {WINDOW_DAYS} days.",
        "/autonomy low",
        "High-risk actions (build, CI and dependency files, scripts, removing most of a file) always ask; /undo "
        "puts a write back; /autonomy off ends it.",
        n / 3, prefill="/autonomy low")


def _risk_grants(s: _Store) -> bool:
    for r in s.q("SELECT payload FROM audit WHERE user_id=? AND event='autonomy.grant'", (s.uid,)):
        try:
            if json.loads(r["payload"] or "{}").get("risk_ceiling"):
                return True
        except (TypeError, ValueError):
            continue
    return False


def _undo(s: _Store) -> Finding | None:
    if s.n("task.undo"):
        return None
    here = " AND t.project_id=?" if s.here is not None else ""   # /undo works in the project it is opened in
    rows = s.q("SELECT COUNT(*) AS n FROM tasks t JOIN authorizations a ON a.id=t.authorization_id "
               "WHERE t.user_id=? AND t.tool='write_file' AND t.status='succeeded' AND a.kind='autonomous'" + here,
               (s.uid,) + ((s.here.project_id,) if s.here is not None else ()))
    n = int(rows[0]["n"]) if rows else 0
    if n < 1:
        return None
    return Finding(
        "undo", "Undo any write",
        "MAYANK puts a file back exactly as it was before one of its writes.",
        f"MAYANK made {n} write{'s' if n != 1 else ''} on its own under your autonomy, and you have not undone one.",
        "/undo (the latest write in this project) or /undo TASK",
        "Only when the file is unchanged since that write: it never overwrites your own later edits.",
        n / 1, first=None if s.here is not None else "open mayank in that project's folder", prefill="/undo")


def _halt(s: _Store) -> Finding | None:
    if s.n("autonomy.halt"):
        return None
    now = s.now.isoformat()
    grants = [r for r in s.q("SELECT expires_at FROM authorizations WHERE user_id=? AND kind='autonomous' "
                             "AND revoked_at IS NULL", (s.uid,)) if not r["expires_at"] or r["expires_at"] > now]
    try:
        goals = int(s.q("SELECT COUNT(*) AS n FROM goals WHERE user_id=? AND status='running'", (s.uid,))[0]["n"])
    except Exception:   # a store where no goal was ever started has no goals table
        goals = 0
    if not grants and not goals:
        return None
    what = " and ".join(x for x in (f"{len(grants)} autonomy grant{'s' if len(grants) != 1 else ''} active" if grants else "",
                                    f"{goals} goal{'s' if goals != 1 else ''} running" if goals else "") if x)
    return Finding(
        "halt", "One switch stops everything",
        "MAYANK stops every pending and running action at once, from any window (this one, the page, the CLI).",
        f"You have {what}.",
        "/halt (and /resume)",
        "It stops actions; it deletes nothing, and nothing resumes until you say so.",
        1.0, prefill="/halt")


def _outcomes(s: _Store) -> Finding | None:
    if s.n("feedback"):
        return None
    rows = s.q("SELECT COUNT(*) AS n FROM interactions WHERE user_id=? AND feedback_at IS NULL "
               "AND x_vector IS NOT NULL AND x_vector NOT IN ('null', '')", (s.uid,))
    n = int(rows[0]["n"]) if rows else 0
    if n < 5:
        return None
    return Finding(
        "outcomes", "Teach it what helps you",
        "After an answer, say whether it worked: MAYANK's context policy learns from each verdict which of your "
        "records help it answer you, and the view shows its belief before and after.",
        f"{n} of your answers carried records MAYANK could learn about, and none has a verdict.",
        "/yes, /no or /fixed after an answer",
        "Nothing is learned without your verdict; it changes which records are sent, never what you have stored.",
        n / 5)


def _check(s: _Store) -> Finding | None:
    if (s.models or 0) < 2:
        return None
    ev = s.session()
    if any(e.get("kind") == "orchestrate" and e.get("purpose") for e in ev) or \
            any(str(e.get("method", "")).startswith("second model") for e in ev if e.get("kind") == "verify"):
        return None
    from .horizon.verify import CHECK_PROMPT
    if any(r["text"].startswith(CHECK_PROMPT[:40]) for r in s.requests()):
        return None
    loose = [e for e in ev if e.get("kind") == "verify" and e.get("state") == "unsupported"]
    if len(loose) < 2:
        return None
    return Finding(
        "check", "A second model on every claim",
        "MAYANK puts each claim of an answer to a second, different model; where it disagrees, its correction sits "
        "beside the claim.",
        f"{len(loose)} claims in your recent answers rested on nothing in your records.",
        "/check after an answer",
        "Agreement between two models is shown as agreement, never as evidence.",
        len(loose) / 2)


def _notes(s: _Store) -> Finding | None:
    vault = (s.settings().get("alter_sources") or {}).get("vault")
    if s.n("research.add") or s.notes() or vault:
        return None
    misses = [e for e in s.session() if e.get("kind") == "retrieve" and not e.get("purpose") and not e.get("about")]
    if len(misses) < 3:
        return None
    return Finding(
        "notes", "Answers from your own notes",
        "MAYANK reads a folder of notes, papers and PDFs into your records on this computer, so answers cite them "
        "and their claims are checked against them.",
        f"{len(misses)} of your recent questions found nothing of yours to draw on.",
        "mayank research add ~/path/to/notes   (an Obsidian vault: mayank permissions vault on)",
        "Notes go to a model only for a provider you allow (mayank research allow PROVIDER); a note tagged private "
        "is never read.",
        len(misses) / 3)


def _test(s: _Store) -> Finding | None:
    if s.n("mayank.invalidate"):
        return None
    n = s.notes()
    if n < 10:
        return None
    return Finding(
        "test", "Test a claim against your notes",
        "MAYANK reads the notes that bear on a claim and lists what could break it (confounds, reverse causation, "
        "selection, rival explanations), each with the passage it comes from, and what nobody has checked.",
        f"You keep {n} notes here and have not tested a claim against them.",
        'mayank research "a claim you are relying on"',
        "It never calls a claim true; it reads only notes you added, and sends them only to a provider you allowed.",
        n / 10)


def _watch(s: _Store) -> Finding | None:
    tested = s.n("mayank.invalidate")
    if s.n("mayank.watch") or not tested or not s.notes():
        return None
    return Finding(
        "watch", "Keep watching a claim",
        "MAYANK checks every note you add against a claim and raises an alert when one threatens it; a note that "
        "answers the threat mutes it.",
        f"You tested {tested} claim{'s' if tested != 1 else ''} against your notes and watch none.",
        'mayank research watch "the claim"',
        "One alert per threat; nothing is sent without your consent; `mayank research watches` lists and stops them.",
        float(tested))


def _retractions(s: _Store) -> Finding | None:
    from . import mayank
    if s.n("mayank.retractions") or mayank._retract_doc(s.ci, s.uid).get("on"):
        return None
    if not s.notes() and not s.ci.store.load_policy_state(s.uid, "research_sources"):
        return None   # nothing a paper could be cited from: no need to read every record
    dois = mayank.citations(s.ci, s.uid, ws=None)
    if not dois:
        return None
    return Finding(
        "retractions", "Know if a paper you cite is retracted",
        "MAYANK checks every paper your notes cite against Crossref and its Retraction Watch data, about once a "
        "day, and says which are retracted, under an expression of concern or corrected, and which notes cite them.",
        f"Your notes cite {len(dois)} paper{'s' if len(dois) != 1 else ''} by DOI, and none is being checked.",
        "mayank research retractions on",
        "Only the DOIs leave this computer, to Crossref; no model is called.",
        len(dois) / 1)


DETECTORS = (_calc, _objective, _autonomy, _undo, _halt, _outcomes, _check, _notes, _test, _watch, _retractions)


# ---------------------------------------------------------------------- reading and saying no
def _doc(ci, uid: str) -> dict:
    loaded = ci.store.load_policy_state(uid, STATE)
    try:
        return json.loads(loaded[1]) if loaded else {"format": "discover/1", "dismissed": {}}
    except (TypeError, ValueError):
        return {"format": "discover/1", "dismissed": {}}


def dismissed(ci, uid: str) -> dict[str, str]:
    return dict(_doc(ci, uid).get("dismissed") or {})


def dismiss(ci, uid: str, capability: str) -> None:
    """The person said no to this suggestion: it is never shown again (sealed, and recorded in the audit chain)."""
    if capability not in {d.__name__[1:] for d in DETECTORS}:
        raise ValueError(f"no suggestion called {capability!r}")

    def apply(cur):
        doc = json.loads(cur) if cur else {"format": "discover/1", "dismissed": {}}
        doc.setdefault("dismissed", {})[capability] = dt.datetime.now(dt.timezone.utc).isoformat()
        return json.dumps(doc).encode()
    ci.store.update_policy_state(uid, STATE, apply, note="MAYANK suggestions said no to")
    ci.audit.append(uid, "discover.dismiss", capability=capability)


def run(ci, uid: str, *, here=None, models: int | None = None, now: dt.datetime | None = None) -> dict:
    """What MAYANK can do for this person that they have not used, strongest evidence first. Read-only."""
    import time
    t0 = time.perf_counter()
    s = _Store(ci, uid, here=here, models=models, now=now)
    no = dismissed(ci, uid)
    found, failed = [], []
    for d in DETECTORS:
        if d.__name__[1:] in no:
            continue
        try:
            f = d(s)
        except Exception as e:   # a detector that cannot read its evidence shows nothing, and says so
            failed.append(f"{d.__name__[1:]}: {type(e).__name__}")
            continue
        if f is not None:
            found.append(f)
    order = {d.__name__[1:]: i for i, d in enumerate(DETECTORS)}
    found.sort(key=lambda f: (-f.strength, order[f.id]))
    return {"findings": [f.as_dict() for f in found], "dismissed": sorted(no), "failed": failed,
            "read": {"requests": len(s._cache.get("requests") or []), "recent": RECENT},
            "ms": round((time.perf_counter() - t0) * 1000, 1)}
