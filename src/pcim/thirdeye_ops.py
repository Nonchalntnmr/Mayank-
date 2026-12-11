"""Third Eye's cognitive operations: graph and probability computations over the person's own beliefs and links.

MAYANK's spatial interface ("Third Eye") reorganises the field around a question about a hypothesis. Every number
here is computed from what ALTER holds: the beliefs document (beliefs.py: stated confidences, evidence, rests_on and
the noisy-AND arithmetic) and the field's links (mayank.py: `contradicts`, `supports`, `rests_on`, `revises`,
`interrogates`, `debates`). Nothing calls a model. Reading saves nothing: what-ifs run on a copy of the numbers,
exactly as beliefs.py computes them (the same rule as the page's what-if, mayank-forms.js `whatIf`, and the kernel's
`RunContext.belief_whatif`). The one write is an explicit execute, with the token its plan gave.

    invalidators(h)    everything that could invalidate a hypothesis, ranked, with layout groups
    converge(a, b)     two hypotheses together: agreements, contradictions, missing evidence, unresolved
                       uncertainty and their mathematical compatibility
    fracture(h)        a hypothesis as independent components: foundations, evidence by what it bears on, the
                       noisy-AND with each factor, and the open questions, each with a research task
    plan(about, qs)    one workstream per open question: dependencies from the graph, the agents MAYANK's kernel
                       (pcim/kernel) would assign and its own estimate of cost and time; returns the plan and a
                       single-use, short-lived confirmation token; nothing runs
    execute(token)     the plan's workstreams as kernel runs, one after another in dependency order, refused
                       while Stop-all is on, re-checking Stop-all before every run and every model call
    assignment(id)     each workstream's state, read from the kernel's own run records (kernel.db)

Units. A "strength" or "weight" is in probability points of P(subject), the subject's effective probability
(0..1). A counted item's strength is how far it already pulls P(subject) down (P without it - P now); a pending or
unweighed one's is how far it would (P now - P if counted, at its stated strength, or `moderate`, the strength
beliefs.py gives a model's proposal); a weak link's is P(subject | it held) - P(subject): the probability the
subject loses to that foundation's uncertainty. Thresholds: a foundation below 50% is low; a belief within 10
points of 50% is near even.

JSON contract (format "thirdeye-ops/1"). Routes need the bearer token, like every /v1 route. Ids are the field's
entity ids (GET /v1/mayank/field), so the page can light and move the points; `null` means "no number".

GET /v1/mayank/thirdeye/invalidators?h=<id or words>
  {"format", "op": "invalidators", "saved": false, "unit",
   "resolution": {"by": "id"|"query", "id"?, "query"?, "about": bool, "matched": id|null, "label"?, "score"?,
                  "shared"?: [word], "others"?: [id], "note"?, "nearest"?: id|null},
   "subject": null | {"id", "kind", "label", "p", "own", "resolved": null|"held"|"failed", "has_belief"},
   "items": [{"rank", "key", "kind": "contradiction"|"counterexample"|"foundation contradiction"|"weak link"|
              "sensitivity", "form", "id", "entity": id|null, "also": [id], "on": id, "path": [id], "rels": [str],
              "text", "how", "by", "status": "counted"|"pending"|"set aside"|"not weighed"|"weak"|"what-if",
              "strength": number|null, "numbers": {...}, "flags"?: {"low", "no_evidence", "unrated",
              "in_arithmetic"}, "group"}],
   "sensitivity": {"rule", "candidates": [{"id", "label", "path", "p_now", "p_after", "drop"}], "top": {...}|null,
                   "note"?},
   "groups": [{"name", "label", "ids": [id]}],   # subject, contradictions, counterexamples, foundations,
                                                 # foundation contradictions, weak links, sensitivity
   "involved": [id], "counts": {kind: n}}
GET /v1/mayank/thirdeye/converge?a=<id or words>&b=<id or words>[&exclusive=true]
  {"format", "op": "converge", "saved": false, "resolution": {"a", "b"}, "subjects": {"a", "b"} (as "subject"),
   "agreements": [{"kind": "shared foundation"|"rests on"|"shared evidence"|"shared support", "id"|"ids",
                   "label"?, "p"?, "path_a"?, "path_b"?}],
   "contradictions": [{"kind": "direct"|"between supports"|"opposite evidence", "from", "to", "how"?, "ids"?}],
   "missing_evidence": [{"id", "label", "p", "unrated", "of": ["a"|"b"], "path_a"?, "path_b"?}],
   "uncertainty": {"near_even": [{"id", "label", "p", "distance"}], "unweighed": [{"id", "pending",
                   "contradicting", "supporting"}], "open_debates": [{"id", "label", "p", "judge_p", "turns",
                   "pending", "why"}]},
   "math": {"p": {"a", "b"}, "sum", "exclusive": {"basis": str|null, "data_marks_exclusive": bool, "note"},
            "if_exclusive": {"bound", "bound_by": id|null, "coherent": bool|null, "excess"},
            "incoherent": bool|null, "shared_bounds": [{"id", "label", "p", "a_within", "b_within",
            "overlap_at_least", "path_a", "path_b"}], "overlap_at_least", "chain_checks": [{"child", "parent",
            "p_child", "p_parent", "holds"}], "violations": [...]},
   "questions": [question]}
GET /v1/mayank/thirdeye/fracture?h=<id or words>
  {"format", "op": "fracture", "saved": false, "resolution", "subject",
   "components": [{"id", "members": [id], "roots": [id], "factor": number|null, "in_arithmetic": bool,
                   "paths": {id: [id]}}],
   "evidence": [{"on", "label", "p", "items": [{"id", "entity", "direction", "strength", "status", "provenance",
                 "by", "text"}], "links": [{"id", "rel", "kind", "how"}]}],
   "structure": {"rule", "shape": "single"|"chain"|"noisy-AND", "tree", "factors": [{"id", "own", "times"}],
                 "product", "effective", "matches", "not_in_arithmetic": [{"id", "why"}], "weakest": {...}|null},
   "questions": [question]}
  question = {"id", "kind": "missing evidence"|"near even"|"contradiction"|"incoherence", "about", "subject",
              "source", "path", "rels", "text", "why", "task", "weight", "numbers", "entities": [id]}
POST /v1/mayank/thirdeye/plan  {"about": [1 or 2 ids or words], "questions": [question id]|null, "models": bool,
                                "files": project id|null, "ttl_s"?: 1..600}
  {"format", "op": "plan", "saved": false, "executes": false, "about": [id], "resolution": [...],
   "workstreams": [{"id", "question", "task", "depends_on": [id], "agents": [{"number", "name", "group", "does",
                    "uses_model", "measured_runs"}], "kernel": {"reads_as", "asks_first", "security":
                    {"risk", "blocked", "acts"}, "files"}, "estimate": {"usd", "usd_cap", "model_calls_cap",
                    "usd_per_call_measured", "ms_critical_path", "measured", "basis"}}],
   "order": [id], "models": {"asked", "allowed", "arms"}, "files": {"project", "folder"}|null,
   "estimate": {"usd_cap", "ms_critical_path", "workstreams"},
   "confirm": {"token", "expires_at", "ttl_s", "single_use": true, "plan_hash"}}
POST /v1/mayank/thirdeye/execute  {"token"}   403 no/unknown/used/expired token or not the kernel's owner;
                                              423 Stop-all is on; 409 no home on disk
  -> the assignment, as below (workstreams start "queued")
GET /v1/mayank/thirdeye/assignments            {"assignments": [{"id", "created_at", "about", "counts"}]}
GET /v1/mayank/thirdeye/assignments/{id}
  {"id", "created_at", "plan_hash", "about", "models", "files", "live": bool, "counts": {state: n},
   "workstreams": [{"id", "question", "task", "depends_on", "agents_proposed", "state": "queued"|"running"|
                    "waiting for approval"|"done"|"failed", "kernel_run": id|null, "kernel_status": str|null,
                    "needs"?: str, "why"?: str, "trusted"?: bool, "agents": [{"name", "state"}], "coalition",
                    "answer", "found": [{"path", "score", "snippet"}], "context": [{"id", "kind",
                    "similarity"}], "cost", "ms", "started_at", "finished_at"}]}
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import secrets
import sqlite3
import threading
import time
from collections import deque
from pathlib import Path

from . import beliefs, mayank
from .types import new_id, utcnow

FORMAT = "thirdeye-ops/1"
BELIEF_KINDS = ("hypothesis", "assumption", "claim", "debate")
CLAIM_KINDS = BELIEF_KINDS + ("alternative",)   # and the strongest objection: a competing claim, with no belief
NEAR_EVEN = 0.10                 # within 10 points of 50%
LOW = 0.5                        # a foundation less likely than not is a weak link
EPS = 1e-9
TOKEN_TTL_S, TOKEN_TTL_MAX = 300, 600
MAX_WORKSTREAMS = 24
ASSIGNMENTS_STATE, ASSIGNMENTS_MAX = "thirdeye_assignments", 50
UNIT = "probability points of P(subject), the subject's effective probability (0..1)"
_ID = re.compile(r"^[a-z]+_[0-9a-f]{6,}(?:/[a-z]+\d*)?$")
FORM = {"counter": "counterexample", "alternative": "objection", "argument": "argument", "memory": "conflict"}
GROUP_OF = {"contradiction": "contradictions", "counterexample": "counterexamples",
            "foundation contradiction": "foundation contradictions", "weak link": "weak links", "sensitivity": "sensitivity"}
KIND_ORDER = {"contradiction": 0, "counterexample": 1, "foundation contradiction": 2, "weak link": 3, "sensitivity": 4}


class Refused(PermissionError):
    """An execute that may not go ahead: no token, a spent, unknown or expired one, or not the kernel's owner."""


class Halted(RuntimeError):
    """Stop-all is on."""


def _clean(s) -> str:
    return " ".join(str(s or "").replace(mayank.DEMO_MARK, "").split())


def _pct(p) -> str:
    return "no number" if p is None else f"{round(p * 100, 1):g}%"


def _r(x, n=6):
    return None if x is None else round(float(x), n)


# ---------------------------------------------------------------- the graph and the numbers, read once per call
class _Graph:
    def __init__(self, ci, uid: str, kw: dict):
        self.ci, self.uid, self.kw = ci, uid, kw
        f = mayank.field(ci, uid, **kw)
        self.E = {e["id"]: e for e in f["entities"]}
        self.into: dict[str, list] = {}
        self.out: dict[str, list] = {}
        for ln in f["links"]:
            self.into.setdefault(ln["b"], []).append((ln["a"], ln["rel"], ln.get("how")))
            self.out.setdefault(ln["a"], []).append((ln["b"], ln["rel"], ln.get("how")))
        doc = beliefs._load(ci, uid)
        self.B = doc["beliefs"]
        self.vals = beliefs._values(doc)
        # what beliefs._values reads, and nothing else: a what-if copies only the belief it changes
        self.skel = {k: {"kind": b["kind"], "stated": b["stated"][-1:], "rests_on": list(b["rests_on"]),
                         "evidence": [{x: e.get(x) for x in ("id", "direction", "strength", "status")} for e in b["evidence"]],
                         "resolution": ({"outcome": b["resolution"]["outcome"], "own": b["resolution"].get("own")}
                                        if b.get("resolution") else None)}
                     for k, b in self.B.items()}

    def kind(self, x):
        e = self.E.get(x)
        return e["kind"] if e else (self.B.get(x) or {}).get("kind")

    def label(self, x) -> str:
        e = self.E.get(x)
        if e:
            return _clean(e["label"])
        return _clean((self.B.get(x) or {}).get("label")) or x

    def p(self, x):
        return self.vals.get(x, (None, None))[1]

    def own(self, x):
        return self.vals.get(x, (None, None))[0]

    def resolved(self, x):
        return ((self.B.get(x) or {}).get("resolution") or {}).get("outcome")

    def evidence(self, x) -> list[dict]:
        return (self.B.get(x) or {}).get("evidence") or []

    def counted(self, x) -> list[dict]:
        return [e for e in self.evidence(x) if e["status"] == "accepted"]

    def links_in(self, x, rel):
        return [(a, how) for a, r, how in self.into.get(x, []) if r == rel]

    def links_out(self, x, rel):
        return [(b, how) for b, r, how in self.out.get(x, []) if r == rel]

    def under(self, x, rests_only=False):
        """What x rests on, one step: the beliefs the person linked (rests_on), then the assumptions the challenger
        named for it (an assumption entity that `supports` it: inferred)."""
        out = [(a, "rests_on") for a in (self.B.get(x) or {}).get("rests_on", [])]
        if not rests_only:
            out += [(a, "assumption") for a, _ in self.links_in(x, "supports") if self.kind(a) == "assumption"]
        return out

    def foundations(self, s, rests_only=False) -> dict:
        """Every node s rests on, transitively: node -> (path from s, the relation of each step), shortest first."""
        out, seen, queue = {}, {s}, deque([(s, [s], [])])
        while queue:
            x, path, rels = queue.popleft()
            for y, rel in self.under(x, rests_only):
                if y in seen:
                    continue
                seen.add(y)
                out[y] = (path + [y], rels + [rel])
                queue.append((y, path + [y], rels + [rel]))
        return out

    def what_if(self, bid, *, add=None, status=None, held=False) -> dict:
        """beliefs._values on a copy with one change: one more accepted item (direction, strength); one item's status
        changed (id, status); or the belief held (it then counts as 1 for what rests on it). Nothing is saved."""
        B = dict(self.skel)
        b = dict(B[bid])
        if add:
            b["evidence"] = b["evidence"] + [{"id": "what-if", "direction": add[0], "strength": add[1], "status": "accepted"}]
        if status:
            b["evidence"] = [dict(e, status=status[1]) if e["id"] == status[0] else e for e in b["evidence"]]
        if held:
            b["resolution"] = {"outcome": "held", "own": self.vals.get(bid, (None, None))[0]}
        B[bid] = b
        return beliefs._values({"beliefs": B})

    def against(self, x) -> list[dict]:
        """What argues against x, each record once: links that contradict it (counterexamples, the strongest objection,
        a detected conflict), the arguments against it in a debate about it, what contradicts a revision of it or a
        challenge that interrogates it (the same claim; a duplicate of its own is folded in), and contradicting
        evidence on its belief that no field record stands for."""
        evs = {e.get("source"): e for e in self.evidence(x) if e.get("source")}
        out, seen, by_text = [], set(), {}

        def add(ent, tail, rels, how):
            if ent in seen or ent == x:
                return
            seen.add(ent)
            text = self.label(ent)
            key = text.lower()
            if key in by_text:
                by_text[key]["also"].append(ent)
                return
            item = {"entity": ent, "id": ent, "form": FORM.get(self.kind(ent), self.kind(ent) or "record"), "tail": tail,
                    "rels": rels, "how": how, "text": text, "ev": evs.get(ent), "also": []}
            by_text[key] = item
            out.append(item)

        for a, how in self.links_in(x, "contradicts"):
            add(a, [a], ["contradicts"], how)
        for b, how in self.links_out(x, "contradicts"):
            add(b, [b], ["contradicts"], how)
        for via, rel in ((d, "debated in") for d, _ in self.links_in(x, "debates")):
            for a, how in self.links_in(via, "contradicts"):
                add(a, [via, a], [rel, "contradicts"], how)
        for name, rel in (("revises", "revised by"), ("interrogates", "interrogated by")):
            for via, _ in self.links_in(x, name):
                for a, how in self.links_in(via, "contradicts"):
                    add(a, [via, a], [rel, "contradicts"], how)
        for e in self.evidence(x):
            if e["direction"] == "contradicts" and e.get("source") not in self.E:
                out.append({"entity": None, "id": e["id"], "form": {"stated": "yours", "observed": "observed"}.get(
                    e["provenance"], "proposal"), "tail": [e["id"]], "rels": ["evidence"], "how": e["provenance"],
                    "text": _clean(e.get("text")), "ev": e, "also": []})
        return out


def _status(item) -> str:
    ev = item["ev"]
    if ev is None:
        return "not weighed"
    return {"accepted": "counted", "pending": "pending", "rejected": "set aside"}.get(ev["status"], ev["status"])


def _delta(g: _Graph, s, x, item):
    """How far this item pulls P(s): counted, what it already took (P without it - P now); otherwise what it would
    take if counted at its own strength (a model's proposal, or a record not yet weighed: moderate)."""
    ps = g.p(s)
    if ps is None or g.resolved(s) or x not in g.B or g.resolved(x):
        return None, {"p_now": ps}
    ev = item["ev"]
    if ev is not None and ev["status"] == "accepted":
        without = g.what_if(x, status=(ev["id"], "rejected"))[s][1]
        return (None if without is None else without - ps), {"p_now": ps, "p_without": without}
    if ev is not None:
        w = g.what_if(x, status=(ev["id"], "accepted"))[s][1]
        strength = ev["strength"]
    else:
        strength = beliefs.PROPOSAL_STRENGTH
        w = g.what_if(x, add=("contradicts", strength))[s][1]
    return (None if w is None else ps - w), {"p_now": ps, "p_if_counted": w, "at_strength": strength,
                                             "bayes_factor": 1 / beliefs.BF[strength]}


def _swing(g: _Graph, s, n):
    """What an answer about n is worth to s: P(s) after one strong fact for n, minus after one strong fact against."""
    if g.p(s) is None or n not in g.B or g.resolved(n) or g.resolved(s) or g.own(n) is None:
        return None
    up, down = (g.what_if(n, add=(d, "strong"))[s][1] for d in ("supports", "contradicts"))
    return None if up is None or down is None else up - down


# ---------------------------------------------------------------- which hypothesis
def _resolve(g: _Graph, h):
    h = " ".join(str(h or "").split())[:300]
    if not h:
        raise ValueError("name a hypothesis: its id, or words it is about")
    if h in g.E or h in g.B:
        k = g.kind(h)
        if k not in CLAIM_KINDS:
            raise ValueError(f"{h} is a {k}: name a hypothesis, assumption, claim, debate or objection")
        return h, {"by": "id", "id": h, "about": True, "matched": h}
    if _ID.fullmatch(h):
        raise KeyError(h)
    r = mayank.search(g.ci, g.uid, h, k=200, **g.kw)
    hyps = [x for x in r["results"] if g.kind(x["id"]) == "hypothesis"]
    about = [x for x in hyps if x["about"]]
    if not about:
        return None, {"by": "query", "query": r["query"], "about": False, "matched": None,
                      "note": f"No hypothesis of yours is about “{r['query']}”.", "nearest": hyps[0]["id"] if hyps else None}
    top = about[0]["score"]
    tied = [x for x in about if abs(x["score"] - top) < EPS]
    best = next((x for x in tied if x["id"] in g.B), tied[0])   # a revision with the same words: the one you hold a belief on
    return best["id"], {"by": "query", "query": r["query"], "about": True, "matched": best["id"], "label": g.label(best["id"]),
                        "score": best["score"], "shared": best["shared"],
                        "others": [x["id"] for x in about if x["id"] != best["id"]][:3]}


def _subject(g: _Graph, s):
    return {"id": s, "kind": g.kind(s), "label": g.label(s), "p": _r(g.p(s)), "own": _r(g.own(s)),
            "resolved": g.resolved(s), "has_belief": s in g.B}


# ---------------------------------------------------------------- invalidators
def invalidators(ci, uid: str, hypothesis: str, **kw) -> dict:
    g = _Graph(ci, uid, kw)
    s, res = _resolve(g, hypothesis)
    out = {"format": FORMAT, "op": "invalidators", "saved": False, "unit": UNIT, "resolution": res}
    if s is None:
        return out | {"subject": None, "items": [], "sensitivity": None, "groups": _groups(None, [], {}), "involved": [],
                      "counts": {}}
    return out | _invalidators(g, s)


def _item(g, s, on, path, rels, it, kind):
    strength, numbers = _delta(g, s, on, it)
    ev = it["ev"] or {}
    return {"key": f"{kind}:{it['id']}", "kind": kind, "form": it["form"], "id": it["id"], "entity": it["entity"],
            "also": it["also"], "on": on, "path": path + it["tail"], "rels": rels + it["rels"], "text": it["text"],
            "how": it["how"], "by": ev.get("by"), "status": _status(it), "strength": _r(strength),
            "numbers": {k: _r(v) if isinstance(v, float) else v for k, v in numbers.items()}}


def _invalidators(g: _Graph, s) -> dict:
    F = g.foundations(s)
    in_arith = set(g.foundations(s, rests_only=True))
    ps = g.p(s)
    items = []
    for it in g.against(s):
        items.append(_item(g, s, s, [s], [], it, "counterexample" if it["form"] == "counterexample" else "contradiction"))
    for n, (path, rels) in F.items():
        for it in g.against(n):
            items.append(_item(g, s, n, path, rels, it, "foundation contradiction"))
    for n, (path, rels) in F.items():
        p, counted = g.p(n), len(g.counted(n))
        flags = {"low": p is not None and p < LOW, "no_evidence": counted == 0, "unrated": p is None,
                 "in_arithmetic": n in in_arith}
        if not (flags["low"] or flags["no_evidence"] or flags["unrated"]):
            continue
        strength, numbers = None, {"p": _r(p), "counted": counted, "p_subject": _r(ps)}
        if ps is not None and p is not None and n in g.B and not g.resolved(n) and not g.resolved(s):
            held = g.what_if(n, held=True)[s][1]
            if held is not None:
                strength, numbers["p_subject_if_it_held"] = held - ps, _r(held)
        items.append({"key": f"weak link:{n}", "kind": "weak link", "form": "assumption" if rels[-1] == "assumption"
                      else g.kind(n), "id": n, "entity": n if n in g.E else None, "also": [], "on": n, "path": path,
                      "rels": rels, "text": g.label(n), "how": "inferred" if rels[-1] == "assumption" else "yours",
                      "by": None, "status": "weak", "strength": _r(strength), "numbers": numbers, "flags": flags})
    sens = _sensitivity(g, s, F)
    if sens["top"] is not None:
        t = sens["top"]
        items.append({"key": f"sensitivity:{t['id']}", "kind": "sensitivity", "form": "one strong contradicting fact",
                      "id": t["id"], "entity": t["id"] if t["id"] in g.E else None, "also": [], "on": t["id"],
                      "path": t["path"], "rels": t["rels"], "text": t["label"], "how": "what-if", "by": None,
                      "status": "what-if", "strength": t["drop"], "numbers": {"p_now": t["p_now"], "p_after": t["p_after"]}})
    items.sort(key=lambda i: (i["status"] == "set aside", i["strength"] is None, -(i["strength"] or 0.0),
                              KIND_ORDER[i["kind"]], i["key"]))
    for k, i in enumerate(items, 1):
        i["rank"] = k
        i["group"] = GROUP_OF[i["kind"]]
    involved = {s, *F}
    for i in items:
        involved.update(x for x in i["path"] if x in g.E)
        involved.update(x for x in i["also"] if x in g.E)
    counts = {}
    for i in items:
        counts[i["kind"]] = counts.get(i["kind"], 0) + 1
    return {"subject": _subject(g, s), "items": items, "sensitivity": sens, "groups": _groups(s, items, F),
            "involved": sorted(x for x in involved if x in g.E), "counts": counts}


def _sensitivity(g: _Graph, s, F) -> dict:
    rule = ("one more accepted piece of evidence, contradicts at strong (Bayes factor 1/10), on one belief at a time; "
            "P(subject) recomputed by beliefs.py's arithmetic (own, then the noisy-AND up through rests_on); nothing saved")
    ps = g.p(s)
    if ps is None or g.resolved(s):
        why = (f"it is resolved ({g.resolved(s)}): its numbers stay as they were" if g.resolved(s)
               else "no number yet: say how sure you are of it (and of what it rests on)")
        return {"rule": rule, "candidates": [], "top": None, "note": why}
    rows = []
    for n in [s] + [n for n in F if n in g.B]:
        if g.resolved(n) or g.own(n) is None:
            continue
        after = g.what_if(n, add=("contradicts", "strong"))[s][1]
        if after is None:
            continue
        path, rels = ([s], []) if n == s else F[n]
        rows.append({"id": n, "label": g.label(n), "path": path, "rels": rels, "p_now": _r(ps), "p_after": _r(after),
                     "drop": _r(ps - after)})
    rows.sort(key=lambda r: (-r["drop"], r["id"]))
    return {"rule": rule, "candidates": rows, "top": rows[0] if rows and rows[0]["drop"] > EPS else None}


GROUPS = (("subject", "The hypothesis"), ("contradictions", "What contradicts it directly"),
          ("counterexamples", "Counterexamples"), ("foundations", "What it rests on"),
          ("foundation contradictions", "What contradicts what it rests on"), ("weak links", "Weak links"),
          ("sensitivity", "Where one strong contradiction moves it most"))


def _groups(s, items, F) -> list[dict]:
    ids = {name: [] for name, _ in GROUPS}
    if s is not None:
        ids["subject"] = [s]
    ids["foundations"] = list(F)
    for i in items:
        for x in [i["entity"], *i["also"]]:
            if x and x not in ids[i["group"]]:
                ids[i["group"]].append(x)
    return [{"name": n, "label": label, "ids": ids[n]} for n, label in GROUPS]


# ---------------------------------------------------------------- converge
def converge(ci, uid: str, a: str, b: str, *, exclusive: bool = False, **kw) -> dict:
    g = _Graph(ci, uid, kw)
    return _converge(g, a, b, exclusive)


def _support_keys(g: _Graph, nodes) -> dict:
    """Evidence on these beliefs by the record it comes from (an observed record, a proposal's source, else its
    words): key -> [(node, item)]. Set-aside items are left out: they count for nothing."""
    out = {}
    for n in nodes:
        for e in g.evidence(n):
            if e["status"] == "rejected":
                continue
            key = ("ref", e["ref"]) if e.get("ref") else ("source", e["source"]) if e.get("source") else ("text", _clean(e.get("text")).lower())
            out.setdefault(key, []).append((n, e))
    return out


def _supporters(g: _Graph, nodes) -> dict:
    out = {}
    for n in nodes:
        for rel in ("supports", "evidence"):
            for x, _ in g.links_in(n, rel):
                if g.kind(x) != "assumption":
                    out.setdefault(x, set()).add(n)
    return out


def _converge(g: _Graph, a, b, exclusive) -> dict:
    sa, ra = _resolve(g, a)
    sb, rb = _resolve(g, b)
    out = {"format": FORMAT, "op": "converge", "saved": False, "resolution": {"a": ra, "b": rb}}
    if sa is None or sb is None:
        return out | {"subjects": {"a": sa and _subject(g, sa), "b": sb and _subject(g, sb)}, "agreements": [],
                      "contradictions": [], "missing_evidence": [], "uncertainty": None, "math": None, "questions": [],
                      "note": " ".join(r["note"] for r in (ra, rb) if r.get("note"))}
    if sa == sb:
        raise ValueError("bring together two different hypotheses")
    Fa, Fb = g.foundations(sa), g.foundations(sb)
    side_a, side_b = {sa, *Fa}, {sb, *Fb}
    agreements = []
    for n in sorted(set(Fa) & set(Fb), key=lambda n: (len(Fa[n][0]) + len(Fb[n][0]), n)):
        agreements.append({"kind": "shared foundation", "id": n, "label": g.label(n), "p": _r(g.p(n)),
                           "path_a": Fa[n][0], "path_b": Fb[n][0]})
    for x, y, F, tag in ((sa, sb, Fb, "b"), (sb, sa, Fa, "a")):
        if x in F:
            agreements.append({"kind": "rests on", "id": x, "label": g.label(x), "p": _r(g.p(x)),
                               "note": f"{tag} rests on it", "path": F[x][0]})
    shared = (set(Fa) & set(Fb)) | ({sa} & set(Fb)) | ({sb} & set(Fa))
    ka, kb = _support_keys(g, side_a), _support_keys(g, side_b)
    contradictions = []
    for key in sorted(set(ka) & set(kb), key=str):
        for na, ea in ka[key]:
            for nb, eb in kb[key]:
                if na == nb or na in shared or nb in shared:
                    continue
                if ea["direction"] == eb["direction"] == "supports":
                    agreements.append({"kind": "shared evidence", "ids": [ea["id"], eb["id"]], "on": [na, nb],
                                       "text": _clean(ea.get("text"))})
                elif ea["direction"] != eb["direction"]:
                    contradictions.append({"kind": "opposite evidence", "ids": [ea["id"], eb["id"]], "from": na, "to": nb,
                                           "text": _clean(ea.get("text")),
                                           "directions": [ea["direction"], eb["direction"]]})
    sup_a, sup_b = _supporters(g, side_a), _supporters(g, side_b)
    for x in sorted(set(sup_a) & set(sup_b)):
        agreements.append({"kind": "shared support", "id": x, "label": g.label(x), "on": sorted(sup_a[x] | sup_b[x])})
    near_a, near_b = side_a | set(sup_a), side_b | set(sup_b)
    for x in sorted(near_a | near_b):
        for y, how in g.links_out(x, "contradicts"):
            if (x in near_a and y in near_b) or (x in near_b and y in near_a):
                direct = {x, y} == {sa, sb}
                contradictions.append({"kind": "direct" if direct else "between supports", "from": x, "to": y, "how": how,
                                       "labels": [g.label(x), g.label(y)]})
    missing = []
    for n in sorted(set(Fa) | set(Fb)):
        if g.counted(n):
            continue
        missing.append({"id": n, "label": g.label(n), "p": _r(g.p(n)), "unrated": g.p(n) is None,
                        "of": [t for t, F in (("a", Fa), ("b", Fb)) if n in F],
                        **({"path_a": Fa[n][0]} if n in Fa else {}), **({"path_b": Fb[n][0]} if n in Fb else {})})
    nodes = side_a | side_b
    near, unweighed = [], []
    for n in sorted(nodes):
        p = g.p(n)
        if p is not None and abs(p - 0.5) <= NEAR_EVEN + EPS:
            near.append({"id": n, "label": g.label(n), "p": _r(p), "distance": _r(abs(p - 0.5))})
        pend = [e for e in g.evidence(n) if e["status"] == "pending"]
        if pend:
            unweighed.append({"id": n, "label": g.label(n), "pending": len(pend),
                              "contradicting": sum(e["direction"] == "contradicts" for e in pend),
                              "supporting": sum(e["direction"] == "supports" for e in pend)})
    debates = []
    for d, e in g.E.items():
        if e["kind"] != "debate" or g.resolved(d):
            continue
        why = ("it is one of the two" if d in (sa, sb) else "one of them rests on it" if d in nodes
               else f"it is about {next(x for x, _ in g.links_out(d, 'debates') if x in nodes)}"
               if any(x in nodes for x, _ in g.links_out(d, "debates"))
               else f"it rests on {next(x for x in (g.B.get(d) or {}).get('rests_on', []) if x in nodes)}, as they do"
               if any(x in nodes for x in (g.B.get(d) or {}).get("rests_on", [])) else None)
        if why:
            debates.append({"id": d, "label": g.label(d), "p": _r(g.p(d)), "judge_p": e["meta"].get("p_claim_holds"),
                            "turns": e["meta"].get("turns"), "pending": sum(x["status"] == "pending" for x in g.evidence(d)),
                            "why": why})
    math_ = _math(g, sa, sb, exclusive)
    questions = _questions(g, [sa, sb])
    if math_["incoherent"]:
        questions.insert(0, _incoherence_question(g, sa, sb, math_))
    return out | {"subjects": {"a": _subject(g, sa), "b": _subject(g, sb)}, "agreements": agreements,
                  "contradictions": contradictions, "missing_evidence": missing,
                  "uncertainty": {"near_even": near, "unweighed": unweighed, "open_debates": debates,
                                  "near_even_band": [0.5 - NEAR_EVEN, 0.5 + NEAR_EVEN]},
                  "math": math_, "questions": questions}


def _math(g: _Graph, sa, sb, exclusive) -> dict:
    pa, pb = g.p(sa), g.p(sb)
    joined = any(y == sb for y, _ in g.links_out(sa, "contradicts")) or any(y == sa for y, _ in g.links_out(sb, "contradicts"))
    basis = "a contradicts link joins them" if joined else "you said they exclude each other" if exclusive else None
    Ra, Rb = g.foundations(sa, rests_only=True), g.foundations(sb, rests_only=True)
    bounds = []
    for n in sorted(set(Ra) & set(Rb)):
        p = g.p(n)
        if p is None:
            continue
        bounds.append({"id": n, "label": g.label(n), "p": _r(p), "path_a": Ra[n][0], "path_b": Rb[n][0],
                       "a_within": None if pa is None else pa <= p + EPS, "b_within": None if pb is None else pb <= p + EPS,
                       "overlap_at_least": None if None in (pa, pb) else _r(max(0.0, pa + pb - p))})
    checks = []
    for child in sorted({sa, *Ra} | {sb, *Rb}):
        for parent in (g.B.get(child) or {}).get("rests_on", []):
            pc, pp = g.p(child), g.p(parent)
            if pc is not None and pp is not None:
                checks.append({"child": child, "parent": parent, "p_child": _r(pc), "p_parent": _r(pp), "holds": pc <= pp + EPS})
    tight = min(bounds, key=lambda x: (x["p"], x["id"])) if bounds else None
    bound = min(1.0, tight["p"]) if tight else 1.0
    total = None if None in (pa, pb) else pa + pb
    coherent = None if total is None else total <= bound + EPS
    return {"p": {"a": _r(pa), "b": _r(pb)}, "sum": _r(total),
            "exclusive": {"basis": basis, "data_marks_exclusive": joined,
                          "note": "ALTER's data has no mutual-exclusion field; a contradicts link joining the two is the "
                                  "only mark it can carry. exclusive=true is your statement, used here and not saved."},
            "if_exclusive": {"bound": _r(bound), "bound_by": tight["id"] if tight else None, "coherent": coherent,
                             "excess": None if total is None else _r(max(0.0, total - bound)),
                             "rule": "if at most one can hold, P(a) + P(b) <= 1; if both also rest on N, P(a) + P(b) <= P(N)"},
            "incoherent": None if basis is None or coherent is None else not coherent,
            "shared_bounds": bounds,
            "overlap_at_least": None if total is None else _r(max(0.0, total - bound)),
            "overlap_rule": "both lie inside N (noisy-AND: P(child) <= P(parent)), so P(a and b) >= P(a) + P(b) - P(N)",
            "chain_checks": checks, "violations": [c for c in checks if not c["holds"]]}


def _incoherence_question(g, sa, sb, m) -> dict:
    by = m["if_exclusive"]["bound_by"]
    limit = f"“{g.label(by)}”, which both rest on, allows {_pct(m['if_exclusive']['bound'])}" if by else "probability allows 100%"
    return {"id": _qid("incoherence", sa, sb), "kind": "incoherence", "about": sa, "subject": sa, "source": sb,
            "path": [sa, sb], "rels": ["excludes"], "text": f"Which of “{g.label(sa)}” and “{g.label(sb)}” is overstated?",
            "why": f"{m['exclusive']['basis'][0].upper()}{m['exclusive']['basis'][1:]}, yet you hold them at {_pct(m['p']['a'])} "
                   f"and {_pct(m['p']['b'])}: together {_pct(m['sum'])}, while {limit}.",
            "task": f"Research the evidence that tells apart the claim: {g.label(sa).rstrip('.')}, and the claim: "
                    f"{g.label(sb).rstrip('.')}",
            "weight": m["if_exclusive"]["excess"], "numbers": {"p_a": m["p"]["a"], "p_b": m["p"]["b"], "sum": m["sum"],
                                                              "bound": m["if_exclusive"]["bound"]},
            "entities": [x for x in (sa, sb, by) if x in g.E]}


# ---------------------------------------------------------------- fracture
def fracture(ci, uid: str, hypothesis: str, **kw) -> dict:
    g = _Graph(ci, uid, kw)
    return _fracture(g, hypothesis)


def _fracture(g: _Graph, h) -> dict:
    s, res = _resolve(g, h)
    out = {"format": FORMAT, "op": "fracture", "saved": False, "resolution": res}
    if s is None:
        return out | {"subject": None, "components": [], "evidence": [], "structure": None, "questions": []}
    F = g.foundations(s)
    direct = [y for y, _ in g.under(s)]
    in_arith = set((g.B.get(s) or {}).get("rests_on", []))
    # connected components of the foundations, s taken away: what can be settled independently
    adj = {n: set() for n in F}
    for n in F:
        for y, _ in g.under(n):
            if y in adj:
                adj[n].add(y)
                adj[y].add(n)
    comps, seen = [], set()
    for n in sorted(F, key=lambda n: (len(F[n][0]), n)):
        if n in seen:
            continue
        members, stack = [], [n]
        seen.add(n)
        while stack:
            x = stack.pop()
            members.append(x)
            for y in sorted(adj[x]):
                if y not in seen:
                    seen.add(y)
                    stack.append(y)
        members.sort(key=lambda m: (len(F[m][0]), m))
        roots = [m for m in members if m in direct]
        factors = [g.p(m) for m in roots if m in in_arith]
        factor = None
        if factors and all(f is not None for f in factors):
            factor = 1.0
            for f in factors:
                factor *= f
        comps.append({"id": f"c{len(comps) + 1}", "members": members, "roots": roots, "factor": _r(factor),
                      "in_arithmetic": any(m in in_arith for m in roots), "paths": {m: F[m][0] for m in members}})
    evidence = []
    for n in [s, *F]:
        links = [{"id": x, "rel": rel, "kind": g.kind(x), "how": how} for x, rel, how in g.into.get(n, [])
                 if rel in ("supports", "contradicts", "tests", "evidence", "debates") and g.kind(x) != "assumption"]
        evidence.append({"on": n, "label": g.label(n), "p": _r(g.p(n)),
                         "items": [{"id": e["id"], "entity": e.get("source") if e.get("source") in g.E else None,
                                    "direction": e["direction"], "strength": e["strength"], "status": e["status"],
                                    "provenance": e["provenance"], "by": e.get("by"), "text": _clean(e.get("text"))}
                                   for e in g.evidence(n)], "links": links})
    return out | {"subject": _subject(g, s), "components": comps, "evidence": evidence, "structure": _structure(g, s, F),
                  "questions": _questions(g, [s])}


def _structure(g: _Graph, s, F) -> dict:
    rule = "effective = own × Π effective(what it rests on): a noisy-AND of necessary, independent assumptions (beliefs.py)"
    times: dict[str, int] = {}

    def tree(x, depth=0):
        b = g.B.get(x)
        node = {"id": x, "label": g.label(x), "own": _r(g.own(x)), "effective": _r(g.p(x)), "resolved": g.resolved(x)}
        if b is None:
            return node | {"why": "no belief: no number"}
        if g.resolved(x):
            times[x] = times.get(x, 0) + 1
            return node | {"factor": 1.0 if g.resolved(x) == "held" else 0.0, "rests_on": []}
        times[x] = times.get(x, 0) + 1
        arith = beliefs._arithmetic({"beliefs": g.B}, x, g.vals) if depth < 32 else None
        steps = [{"id": st["id"], "direction": st["direction"], "strength": st["strength"], "factor": _r(st["factor"]),
                  "provenance": st["provenance"]} for st in (arith or {}).get("steps", [])]
        return node | {"prior": arith and arith["prior"], "steps": steps,
                       "rests_on": [tree(a, depth + 1) for a in b["rests_on"]] if depth < 32 else []}

    t = tree(s)
    product = None
    if all(g.own(x) is not None or g.resolved(x) for x in times):
        product = 1.0
        for x, k in times.items():
            f = (1.0 if g.resolved(x) == "held" else 0.0) if g.resolved(x) else g.own(x)
            product *= f ** k
    if g.resolved(s):
        product = g.p(s)
    eff = g.p(s)
    open_factors = [(x, g.own(x)) for x in times if not g.resolved(x) and g.own(x) is not None]
    weakest = min(open_factors, key=lambda xo: (xo[1], xo[0])) if open_factors else None
    linear = all(len((g.B.get(x) or {}).get("rests_on", [])) <= 1 for x in times)
    shape = "single" if not (g.B.get(s) or {}).get("rests_on") else "chain" if linear else "noisy-AND"
    return {"rule": rule, "shape": shape, "tree": t,
            "factors": [{"id": x, "label": g.label(x), "own": _r(g.own(x)), "times": k, "resolved": g.resolved(x)}
                        for x, k in times.items()],
            "product": _r(product), "effective": _r(eff),
            "matches": None if product is None or eff is None else abs(product - eff) < 1e-9,
            "not_in_arithmetic": [{"id": n, "label": g.label(n), "why": "no number: say how sure you are of it"
                                   if n not in g.B or g.p(n) is None else "nothing in your numbers rests on it"}
                                  for n in F if n not in times],
            "weakest": None if weakest is None else {"id": weakest[0], "label": g.label(weakest[0]), "own": _r(weakest[1])},
            "model_estimate": (g.E.get(s) or {}).get("meta", {}).get("p_claim_holds"),
            "model_estimate_note": "the challenger's own estimate: shown beside, never part of the arithmetic"}


# ---------------------------------------------------------------- open questions
def _qid(kind, about, source="") -> str:
    return "q_" + hashlib.sha1(f"{kind}|{about}|{source}".encode()).hexdigest()[:12]


def _questions(g: _Graph, subjects) -> list[dict]:
    reach = {}
    for s in subjects:
        reach.setdefault(s, (s, [s], []))
        for n, (path, rels) in g.foundations(s).items():
            reach.setdefault(n, (s, path, rels))
    qs = []
    for n, (s, path, rels) in reach.items():
        lab, ls, p, ps = g.label(n), g.label(s), g.p(n), g.p(s)
        claim = lab.rstrip(".")
        rests = f"; “{ls}” rests on it" if n != s else ""
        ents = [x for x in path if x in g.E]
        swing = _swing(g, s, n)
        nums = {"p": _r(p), "p_subject": _r(ps), "counted": len(g.counted(n)),
                "pending": sum(e["status"] == "pending" for e in g.evidence(n)), "swing": _r(swing)}
        if not g.counted(n):
            qs.append({"id": _qid("missing evidence", n), "kind": "missing evidence", "about": n, "subject": s, "source": None,
                       "path": path, "rels": rels, "text": f"What evidence bears on “{lab}”?",
                       "why": "Nothing counted bears on it yet" + (f"; it stands at {_pct(p)}" if p is not None
                                                                     else "; it has no number yet") + rests + ".",
                       "task": f"Research the evidence for and against the claim: {claim}", "weight": _r(swing),
                       "numbers": nums, "entities": ents})
        if p is not None and abs(p - 0.5) <= NEAR_EVEN + EPS:
            qs.append({"id": _qid("near even", n), "kind": "near even", "about": n, "subject": s, "source": None,
                       "path": path, "rels": rels, "text": f"Does “{lab}” hold?",
                       "why": f"It stands at {_pct(p)}, near even odds" + rests + ".",
                       "task": f"Research the evidence for and against the claim: {claim}", "weight": _r(swing),
                       "numbers": nums, "entities": ents})
        for it in g.against(n):
            if _status(it) in ("counted", "set aside"):
                continue
            d, numbers = _delta(g, s, n, it)
            moved = (f"; counted, it would move “{ls}” from {_pct(numbers.get('p_now'))} to "
                     f"{_pct(numbers.get('p_if_counted'))}" if d is not None else "")
            qs.append({"id": _qid("contradiction", n, it["id"]), "kind": "contradiction", "about": n, "subject": s,
                       "source": it["id"], "path": path + it["tail"], "rels": rels + it["rels"],
                       "text": f"Does this hold: “{it['text']}”?",
                       "why": f"It argues against “{lab}” ({it['form']}, {_status(it)})" + moved + ".",
                       "task": f"Research the evidence for and against the objection: {it['text'].rstrip('.')}",
                       "weight": _r(d), "numbers": {k: _r(v) if isinstance(v, float) else v for k, v in numbers.items()},
                       "entities": [x for x in path + it["tail"] + it["also"] if x in g.E]})
    seen, out = set(), []
    for q in qs:
        if q["id"] not in seen:
            seen.add(q["id"])
            out.append(q)
    out.sort(key=lambda q: (q["weight"] is None, -(q["weight"] or 0.0), q["kind"], q["id"]))
    return out


# ---------------------------------------------------------------- plan
_TOKENS: dict[str, dict] = {}
_SPENT: dict[str, float] = {}
_TLOCK = threading.Lock()
_clock = time.time


def _store_key(ci) -> str:
    path = getattr(ci.store, "path", None)
    return f"mem:{id(ci.store)}" if path in (None, ":memory:") else str(Path(path).resolve())


def _home(ci) -> Path | None:
    path = getattr(ci.store, "path", None)
    return None if path in (None, ":memory:") else Path(path).parent


def _purge(now) -> None:
    for h in [h for h, e in _TOKENS.items() if e["expires"] < now - 3600]:
        del _TOKENS[h]
    for h in [h for h, t in _SPENT.items() if t < now - 3600]:
        del _SPENT[h]


def _owner(ci, home):
    from .kernel import telemetry
    return telemetry.owner(ci, home)


def plan(ci, uid: str, about, questions=None, *, models: bool = False, files: str | None = None,
         ttl_s: int = TOKEN_TTL_S, **kw) -> dict:
    """One workstream per open question. Nothing runs: the kernel only reads each task (perception) on a throwaway
    in-memory copy of its state, to say which agents it would assign and what it expects them to cost."""
    about = [str(x) for x in (about or [])]
    if len(about) not in (1, 2):
        raise ValueError("plan for one hypothesis (its fracture) or two (their convergence)")
    g = _Graph(ci, uid, kw)
    src = _fracture(g, about[0]) if len(about) == 1 else _converge(g, about[0], about[1], False)
    res = [src["resolution"]] if len(about) == 1 else [src["resolution"]["a"], src["resolution"]["b"]]
    subjects = [src["subject"]] if len(about) == 1 else [src["subjects"]["a"], src["subjects"]["b"]]
    if any(x is None for x in subjects):
        raise ValueError(" ".join(r.get("note", "") for r in res if not r.get("about")) or "no hypothesis")
    qs = src["questions"]
    if questions:
        by = {q["id"]: q for q in qs}
        missing = [q for q in questions if q not in by]
        if missing:
            raise KeyError(missing[0])
        qs = [by[q] for q in dict.fromkeys(questions)]
    if not qs:
        raise ValueError("there are no open questions to plan for")
    if len(qs) > MAX_WORKSTREAMS:
        raise ValueError(f"{len(qs)} questions: pick at most {MAX_WORKSTREAMS} for one plan")
    root, files_out = None, None
    if files:
        ws = kw["ws"]
        ws.get_project(uid, files)                       # KeyError: not this person's project
        auth = ws.workspace_auth(uid, files)
        if not auth:
            raise ValueError("that project has no authorised folder for the agents to read")
        root = Path(auth["spec"]["root"])
        files_out = {"project": files, "folder": root.name}
    ws_items = []
    closure = {}
    for q in qs:
        closure.setdefault(q["about"], set(g.foundations(q["about"])))
    ids = {q["id"]: "w_" + q["id"][2:] for q in qs}
    for q in qs:
        deps = [ids[o["id"]] for o in qs if o is not q and o["about"] in closure[q["about"]]
                and q["about"] not in closure[o["about"]]]
        ws_items.append({"id": ids[q["id"]], "question": q, "task": q["task"], "depends_on": deps})
    order = _topo(ws_items)
    proposals, model_info = _kernel_proposals(ci, uid, [w["task"] for w in ws_items], models, root)
    for w, prop in zip(ws_items, proposals):
        w.update(prop)
    plan_hash = hashlib.sha256(json.dumps({"w": [(w["id"], w["task"], w["depends_on"]) for w in ws_items],
                                           "models": model_info["allowed"], "files": files}, sort_keys=True).encode()).hexdigest()[:16]
    ttl = max(1, min(int(ttl_s), TOKEN_TTL_MAX))
    token = secrets.token_urlsafe(32)
    now = _clock()
    entry = {"uid": uid, "store": _store_key(ci), "expires": now + ttl, "plan_hash": plan_hash, "about": [s["id"] for s in subjects],
             "models": model_info["allowed"], "files": files, "root": str(root) if root else None, "order": order,
             "workstreams": [{"id": w["id"], "task": w["task"], "depends_on": w["depends_on"],
                              "agents_proposed": [a["name"] for a in w["agents"]],
                              "question": {k: w["question"][k] for k in ("id", "kind", "about", "subject", "source", "text", "why")}}
                             for w in ws_items]}
    with _TLOCK:
        _purge(now)
        _TOKENS[hashlib.sha256(token.encode()).hexdigest()] = entry
    total_usd = sum(w["estimate"]["usd_cap"] for w in ws_items)
    return {"format": FORMAT, "op": "plan", "saved": False, "executes": False, "about": entry["about"], "resolution": res,
            "workstreams": ws_items, "order": order, "models": model_info, "files": files_out,
            "estimate": {"usd_cap": _r(total_usd), "ms_critical_path": _r(sum(w["estimate"]["ms_critical_path"] for w in ws_items), 2),
                         "workstreams": len(ws_items),
                         "note": "one after another, in this order: the time is the sum of each run's critical path"},
            "confirm": {"token": token, "expires_at": dt.datetime.fromtimestamp(now + ttl, dt.timezone.utc).isoformat(),
                        "ttl_s": ttl, "single_use": True, "plan_hash": plan_hash}}


def _topo(ws_items) -> list[str]:
    left = {w["id"]: set(w["depends_on"]) for w in ws_items}
    order = []
    while left:
        ready = sorted((k for k, d in left.items() if not d), key=[w["id"] for w in ws_items].index)
        if not ready:   # cannot happen: a dependency points from a node to one strictly under it
            raise ValueError("the workstreams depend on each other in a loop")
        for k in ready:
            order.append(k)
            del left[k]
        for d in left.values():
            d.difference_update(ready)
    return order


class _NoCall:
    """The models a plan may name, never called: a plan makes no model call."""

    def __init__(self, arms):
        self._arms, self.calls = list(arms), 0

    def arms(self):
        return list(self._arms)

    def ask(self, prompt, arm):
        return None, {"error": "a plan makes no model call"}


def _kernel_copy(ci, uid, home):
    """The kernel's store for a plan: an in-memory copy of this home's kernel.db (its measured durations, model arms
    and policy), read through a read-only connection; a blank one when there is none or it is not this person's.
    Whatever the plan's perception writes lands in the copy and is discarded."""
    from .kernel.core import Store, own_key
    store = Store(None, ci.store.keyring)
    db = home / "kernel" / "kernel.db" if home else None
    if db is None or not db.is_file() or _owner(ci, home) != uid:
        return store, False
    try:
        src = sqlite3.connect(f"{db.resolve().as_uri()}?mode=ro", uri=True)
        try:
            with store.lock:
                src.backup(store.db)
        finally:
            src.close()
        store.dek = store._dek(lambda: own_key(home))
        return store, True
    except Exception:   # an unreadable copy: estimate from the kernel's priors, and say so
        store.db.close()
        return Store(None, ci.store.keyring), False


def _kernel_proposals(ci, uid, tasks, models, root):
    from .kernel.core import critical_path, run_graph
    from .kernel.runtime import PERCEPTION, AlterModels, Kernel, RunContext
    home = _home(ci)
    arms = []
    if models:
        try:
            arms = AlterModels(ci, uid).arms()
        except Exception:
            arms = []
    store, measured = _kernel_copy(ci, uid, home)
    try:
        k = Kernel(store, ci=ci, uid=uid, models=_NoCall(arms) if arms else None, seed=0, audit=False,
                   runner=lambda *a, **kw: {"ran": False, "why": "a plan runs nothing"}, can_run=lambda: False)
        workers = int(k.policy.get("workers", 8))
        allowed = bool(arms)
        per_call = {a["arm"]: _r(a["cost"]) for a in store.arms() if a["arm"] in arms and a["n"]}
        out = []
        for t in tasks:
            ctx = RunContext(k, "plan", t, allow_models=allowed, allow_goals=False, authorized=False, files_root=root,
                             here=None, workers=workers)
            percept = k._nodes(ctx, PERCEPTION, set())
            cp0 = max(critical_path(percept).values())
            run_graph(percept, workers, None)
            ctx.cls = ctx.get("intent", {}).get("cls", "chat")
            Kernel._caution(ctx)
            if "intent" not in ctx.state or "security" not in ctx.state:
                out.append({"agents": [], "kernel": {"reads_as": None, "note": "the kernel could not read this task"},
                            "estimate": {"usd": 0.0, "usd_cap": 0.0, "model_calls_cap": 0, "ms_critical_path": _r(cp0, 2),
                                         "measured": measured, "basis": "the kernel's perception only"}})
                continue
            choice = k.coalition(ctx.state, mode="do", allow_models=allowed, allow_goals=False, files_root=root)
            nodes = k._nodes(ctx, choice.selected, set(PERCEPTION))
            cp = max(critical_path(nodes).values()) if nodes else 0.0
            names = list(PERCEPTION) + list(choice.selected)
            specs = {n: k.agents[n].spec for n in names}
            callers = [n for n in names if allowed and "call_model" in specs[n].permissions]
            sec, amb = ctx.state["security"], ctx.state["ambiguity"]
            out.append({
                "agents": [{"number": specs[n].number, "name": n, "group": specs[n].group, "does": specs[n].does,
                            "uses_model": n in callers, "measured_runs": store.duration(n)[0]} for n in names],
                "kernel": {"reads_as": ctx.cls, "asks_first": bool(amb.get("clarify")),
                           "security": {"risk": sec.get("risk"), "blocked": bool(sec.get("blocked")),
                                        "acts": list(sec.get("consequential") or [])},
                           "files": root is not None},
                "estimate": {"usd": 0.0 if not callers else None,
                             "usd_cap": _r(sum(specs[n].budget.usd for n in callers)),
                             "model_calls_cap": sum(specs[n].budget.model_calls for n in callers),
                             "usd_per_call_measured": per_call,
                             "ms_critical_path": _r(cp0 + cp, 2), "measured": measured,
                             "basis": ("no agent may call a model, so nothing is charged; time from the kernel's "
                                       + ("measured durations (kernel.db)" if measured else "priors: no kernel run here yet"))
                             if not callers else ("the declared budgets of the agents that may call a model (a ceiling, "
                                                  "not a price), with each model's measured cost per call where the "
                                                  "kernel has one")}})
        return out, {"asked": bool(models), "allowed": allowed, "arms": arms,
                     **({"note": "no model you allow is available here: the agents work locally"} if models and not arms else {})}
    finally:
        store.db.close()


# ---------------------------------------------------------------- execute
_LIVE: dict[str, threading.Thread] = {}
_LLOCK = threading.Lock()


def _take(ci, uid, token) -> dict:
    if not token:
        raise Refused("execute needs the confirmation token its plan gave: nothing runs without it")
    h = hashlib.sha256(str(token).encode()).hexdigest()
    now = _clock()
    with _TLOCK:
        _purge(now)
        if h in _SPENT:
            raise Refused("that confirmation was already used: each plan runs once; plan again")
        e = _TOKENS.get(h)
        if e is None or e["uid"] != uid or e["store"] != _store_key(ci):
            raise Refused("that confirmation is unknown here: plan again")
        if now > e["expires"]:
            raise Refused("that confirmation has expired: plan again")
        del _TOKENS[h]
        _SPENT[h] = now
        return e


def _patch(ci, uid, aid, fn) -> None:
    def apply(cur):
        log = json.loads(cur) if cur else []
        for a in log:
            if a["id"] == aid:
                fn(a)
        return json.dumps(log).encode()
    ci.store.update_policy_state(uid, ASSIGNMENTS_STATE, apply, note="third eye assignment")


def _patch_w(ci, uid, aid, wid, **fields) -> None:
    def fn(a):
        for w in a["workstreams"]:
            if w["id"] == wid:
                w.update(fields)
    _patch(ci, uid, aid, fn)


def execute(ci, uid: str, token, *, ws, background: bool = True) -> dict:
    """Run a confirmed plan: its workstreams as kernel runs (mayank do, local unless the plan allowed a model), one at a
    time in dependency order. Refused without the plan's token (single use, short-lived) or while Stop-all is on;
    Stop-all is checked again before every run and every model call. The runs act on nothing: no project change
    (allow_goals off), no action on the world (Security declines it, authorised off), a model only through ALTER's
    routing, consent and egress, and only the folder the plan named."""
    entry = _take(ci, uid, token)
    if ws.is_halted(uid):
        raise Halted("Stop-all is on: nothing was started. Resume it, then plan again.")
    home = _home(ci)
    if home is None:
        raise RuntimeError("the kernel needs a home on disk")
    if _owner(ci, home) != uid:
        raise Refused("the kernel's runs belong to this computer's owner: only that identity can start them")
    root = None
    if entry["files"]:
        auth = ws.workspace_auth(uid, entry["files"])
        if not auth or str(Path(auth["spec"]["root"])) != entry["root"]:
            raise Refused("the folder the plan named is no longer authorised: plan again")
        root = Path(entry["root"])
    now = utcnow().isoformat()
    rec = {"id": new_id("tea"), "created_at": now, "plan_hash": entry["plan_hash"], "about": entry["about"],
           "models": entry["models"], "files": {"project": entry["files"], "folder": root.name} if root else None,
           "order": entry["order"],
           "workstreams": [w | {"kernel_run": None, "kernel_status": None, "started_at": None, "finished_at": None,
                                "stopped": False, "error": None} for w in entry["workstreams"]]}

    def add(cur):
        log = json.loads(cur) if cur else []
        return json.dumps((log + [rec])[-ASSIGNMENTS_MAX:]).encode()
    ci.store.update_policy_state(uid, ASSIGNMENTS_STATE, add, note="third eye assignment")
    ci.audit.append(uid, "thirdeye.execute", assignment=rec["id"], plan=entry["plan_hash"], workstreams=len(rec["workstreams"]),
                    models=bool(entry["models"]))
    t = threading.Thread(target=_work, args=(ci, uid, ws, rec, root), name=f"thirdeye-{rec['id']}", daemon=True)
    with _LLOCK:
        _LIVE[rec["id"]] = t
    if background:
        t.start()
    else:
        t.run()
    return assignment(ci, uid, rec["id"])


class _HaltAware:
    """ALTER's models, with Stop-all checked before every call: the emergency stop covers model calls too."""

    def __init__(self, inner, ws, uid):
        self.inner, self.ws, self.uid = inner, ws, uid

    @property
    def calls(self):
        return self.inner.calls

    def arms(self):
        return self.inner.arms()

    def ask(self, prompt, arm):
        if self.ws.is_halted(self.uid):
            return None, {"error": "Stop-all is on: no model was called"}
        return self.inner.ask(prompt, arm)


def _found(state: dict) -> tuple[list, list]:
    from .governor import is_secret
    research = (state or {}).get("research") or {}
    found = [{"path": s["path"], "score": s.get("score"), "snippet": _clean(s.get("snippet"))[:240]}
             for s in research.get("sources") or [] if not is_secret(Path(s["path"]))][:6]
    context = [{"id": i.get("id"), "kind": i.get("kind"), "similarity": i.get("similarity")}
               for i in ((state or {}).get("context") or {}).get("items") or []][:8]
    return found, context


def _run_one(k, w, models, root):
    return k.run(w["task"], mode="do", allow_models=models, allow_goals=False, authorized=False, files_root=root)


def _work(ci, uid, ws, rec, root) -> None:
    from .kernel.core import Store, own_key
    from .kernel.runtime import AlterModels, Kernel
    aid, home = rec["id"], _home(ci)
    store = None
    try:
        store = Store(home / "kernel" / "kernel.db", ci.store.keyring, lambda: own_key(home))
        k = Kernel(store, ci=ci, uid=uid, models=_HaltAware(AlterModels(ci, uid), ws, uid) if rec["models"] else None)
        by = {w["id"]: w for w in rec["workstreams"]}
        for i, wid in enumerate(rec["order"]):
            if ws.is_halted(uid):
                left = rec["order"][i:]
                _patch(ci, uid, aid, lambda a: [w.update(stopped=True, finished_at=utcnow().isoformat())
                                                for w in a["workstreams"] if w["id"] in left])
                ci.audit.append(uid, "thirdeye.stopped", assignment=aid, workstreams=len(left))
                return
            started = {}

            def on(e, wid=wid, started=started):
                if e["kind"] == "run.start" and "run" not in started:
                    started["run"] = e["run"]
                    _patch_w(ci, uid, aid, wid, kernel_run=e["run"], started_at=utcnow().isoformat())
            unsub = k.bus.subscribe(on)
            try:
                r = _run_one(k, by[wid], rec["models"], root)
            except Exception as e:   # one workstream's crash is its own failure, never the rest's
                _patch_w(ci, uid, aid, wid, error=type(e).__name__, finished_at=utcnow().isoformat())
                continue
            finally:
                unsub()
            found, context = _found(r.get("state"))
            _patch_w(ci, uid, aid, wid, kernel_run=r["run"], kernel_status=r["status"], finished_at=utcnow().isoformat(),
                     coalition=r.get("coalition"), answer=_clean(r.get("answer"))[:600], found=found, context=context,
                     cost=r.get("cost"), ms=r.get("ms"))
    except Exception as e:   # the kernel could not be opened: every workstream not started says so
        name = type(e).__name__
        _patch(ci, uid, aid, lambda a: [w.update(error=w.get("error") or name) for w in a["workstreams"]
                                        if not w.get("kernel_status")])
    finally:
        if store is not None:
            store.db.close()
        with _LLOCK:
            _LIVE.pop(aid, None)


# ---------------------------------------------------------------- reading what the agents did
DONE = ("verified", "tested", "checked", "grounded", "corroborated", "not in the files", "answered, unchecked", "disputed",
        "thought")
TRUSTED = ("verified", "tested", "checked", "grounded", "corroborated", "not in the files")
WAITING = {"needs a model": "a model, which this plan did not allow (plan again with models)",
           "declined": "your authorisation for an action it was asked to take",
           "asked": "your answer to the question it asks first"}
AGENT_STATE = {"agent.start": "running", "agent.retry": "running", "agent.done": "done", "agent.fail": "failed",
               "agent.skip": "skipped"}


def _kernel_rows(home, runs):
    """Each run's status and its agents' last events, straight from kernel.db's plaintext columns (no key needed)."""
    db = home / "kernel" / "kernel.db" if home else None
    if not runs or db is None or not db.is_file():
        return {}
    con = sqlite3.connect(f"{db.resolve().as_uri()}?mode=ro", uri=True)
    try:
        out = {}
        for rid in runs:
            row = con.execute("SELECT status, ms, cost FROM runs WHERE id=?", (rid,)).fetchone()
            if row is None:
                continue
            agents = {}
            for agent, kind in con.execute("SELECT agent, kind FROM events WHERE run=? AND agent IS NOT NULL ORDER BY id", (rid,)):
                if kind in AGENT_STATE:
                    agents[agent] = AGENT_STATE[kind]
            out[rid] = {"status": row[0], "ms": row[1], "cost": row[2], "agents": agents}
        return out
    finally:
        con.close()


def _view(w, row, live) -> dict:
    v = {k: w.get(k) for k in ("id", "question", "task", "depends_on", "agents_proposed", "kernel_run", "kernel_status",
                               "coalition", "answer", "found", "context", "cost", "ms", "started_at", "finished_at")}
    v["agents"] = [{"name": n, "state": s} for n, s in (row or {}).get("agents", {}).items()]
    if w.get("stopped"):
        return v | {"state": "failed", "why": "Stop-all was on before it started: it never ran"}
    if w.get("error"):
        return v | {"state": "failed", "why": f"it stopped with an error ({w['error']})"}
    if w.get("kernel_run") is None:
        return v | ({"state": "queued"} if live else {"state": "failed", "why": "the server stopped before it started; nothing is re-run"})
    if row is None:
        return v | {"state": "failed", "why": "its run record is not in kernel.db"}
    st = row["status"]
    v["kernel_status"] = st
    if st == "running":
        return v | ({"state": "running"} if live else
                    {"state": "failed", "why": "the server stopped while it ran; nothing is re-run"})
    if st in DONE:
        return v | {"state": "done", "trusted": st in TRUSTED}
    if st in WAITING:
        return v | {"state": "waiting for approval", "needs": WAITING[st], "why": w.get("answer")}
    return v | {"state": "failed", "why": w.get("answer") or st}


def _live(aid) -> bool:
    """Its worker is in this process and has not finished (it leaves _LIVE as it ends)."""
    with _LLOCK:
        return aid in _LIVE


def assignment(ci, uid: str, aid: str) -> dict:
    log = ci._state_json(uid, ASSIGNMENTS_STATE, [])[1]
    rec = next((a for a in log if a["id"] == aid), None)
    if rec is None:
        raise KeyError(aid)
    live = _live(aid)
    rows = _kernel_rows(_home(ci), [w["kernel_run"] for w in rec["workstreams"] if w.get("kernel_run")])
    views = [_view(w, rows.get(w.get("kernel_run")), live) for w in rec["workstreams"]]
    counts = {}
    for v in views:
        counts[v["state"]] = counts.get(v["state"], 0) + 1
    return {k: rec.get(k) for k in ("id", "created_at", "plan_hash", "about", "models", "files", "order")} | {
        "live": live, "counts": counts, "workstreams": views}


def assignments(ci, uid: str) -> dict:
    log = ci._state_json(uid, ASSIGNMENTS_STATE, [])[1]
    out = []
    for rec in reversed(log):
        a = assignment(ci, uid, rec["id"])
        out.append({k: a[k] for k in ("id", "created_at", "about", "counts", "live")})
    return {"assignments": out}
