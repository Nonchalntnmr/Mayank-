"""Beliefs: how sure the person is of a claim MAYANK shows, how evidence moves that, and how well it went.

A belief is a record MAYANK already draws (a hypothesis, one of its assumptions, a claim, a debate, or
a goal) under that record's own id, plus what the person adds:

    stated      the person's confidence p0, read as "assuming what it rests on holds", with its time;
                every change is kept, so the first one can be scored later
    evidence    items for or against the claim, each slight, moderate or strong, and where it came from:
                  stated    by the person                                             counts
                  observed  from ALTER's own records: a test run ALTER executed, or a    counts
                            finished goal
                  proposed  by a model (a debate turn, a challenger's counterexample),
                            with the model's name: it never counts until the person accepts it
    rests_on    other beliefs this one needs: independent assumptions, necessary unless otherwise says. No cycles.
    otherwise   optional, stated by the person: how likely the claim is even if something it rests on
                fails (other support it has). Absent, it is 0: what it rests on is strictly necessary.
    history     append-only: {ts, own, effective, cause} on every change, propagated ones included
    resolution  held or failed, set by the person. It closes the belief. (A goal's is set by ALTER's own
                goal record, not the person: see "Goal predictions" at the end of this file.)

The arithmetic (docs/BELIEFS.md; tests/fixtures/beliefs_vectors.json holds the reference cases):

    own       = sigmoid(logit(clamp(p0, 0.01, 0.99)) + sum of +-r ln BF), clamped to [0.001, 0.999]
                BF: slight 1.5, moderate 3, strong 10; + for supports, - for contradicts;
                r: how far the person trusts the source, in (0, 1], default 1 (the factor counts as BF^r)
    H         = product of effective(assumption)                (all of it holds: noisy-AND)
    effective = own * H + min(otherwise, own) * (1 - H)         (otherwise = 0 unless stated: own * H)
    Brier     = (p - outcome)^2

A change recomputes every belief that rests on it, transitively and in topological order, and appends
a history entry to each. A resolved belief keeps the numbers it had when it resolved; for what rests
on it, it then counts as 1 if it held and 0 if it failed. Everything is one sealed JSON document in the
person's policy state, written under the store's write lock (Store.update_policy_state), so a change
and its propagation land together or not at all.

Model output reaches a belief only as a proposal. Nothing here calls a model.
"""

from __future__ import annotations

import datetime as dt
import json
import math
import re

from .types import new_id, utcnow

BELIEFS_STATE = "mayank_beliefs"
SELFCHECK_STATE = "mayank_test_confidence"  # how sure the person was in each self-marked check, keyed by attempt
AMPLIFY_STATE = "mayank_amplify"  # Amplify Mode: how sure the person was of their own answer, and whether it held
FORMAT = "mayank-beliefs/1"

BF = {"slight": 1.5, "moderate": 3.0, "strong": 10.0}  # Bayes factor per stated strength
P_MIN, P_MAX = 0.01, 0.99  # a stated confidence is read inside this range
POST_MIN, POST_MAX = 0.001, 0.999  # a posterior never reaches certainty
RELIABILITY_MIN = 0.05  # a source trusted less than this is not evidence: leave it out instead
DIRECTIONS = ("supports", "contradicts")
OUTCOMES = ("held", "failed")
KINDS = ("hypothesis", "assumption", "claim", "debate", "goal")
PROPOSAL_STRENGTH = "moderate"  # a model's proposal; the person can change it when accepting
SELFCHECK_LEVELS = (0.5, 0.6, 0.7, 0.8, 0.9, 0.99)
MIN_FOR_BINS = 10  # the same bar as the challenger's calibration (challenge.MIN_FOR_CALIBRATION)
MAX_BELIEFS, MAX_EVIDENCE, MAX_RESTS_ON, TEXT_MAX, SELFCHECK_MAX = 2000, 200, 16, 300, 5000


class Closed(RuntimeError):
    """The belief is resolved: its numbers are what was believed when it resolved, and they stay so."""


# ---------------------------------------------------------------- the arithmetic (exactly the reference)
def logit(p: float) -> float:
    return math.log(p / (1 - p))


def sigmoid(x: float) -> float:
    if x < -700:  # math.exp would overflow; the posterior clamp makes this POST_MIN either way
        return 0.0
    return 1 / (1 + math.exp(-x))


def log_factor(direction: str, strength: str, reliability: float = 1.0) -> float:
    """One item's weight in log-odds: +-r ln BF. A source trusted with reliability r counts as a factor of BF^r
    (a tempered likelihood): r = 1 is the full factor, smaller r moves the odds less, and odds-form Bayes holds
    with BF^r in place of BF."""
    return (1 if direction == "supports" else -1) * reliability * math.log(BF[strength])


def own(p0: float, evidence) -> float:
    """P(claim | its assumptions hold): the stated prior, then each counted item by Bayes' rule in log-odds.
    Each item is (direction, strength) or (direction, strength, reliability)."""
    x = logit(min(P_MAX, max(P_MIN, p0))) + sum(log_factor(*e) for e in evidence)
    return min(POST_MAX, max(POST_MIN, sigmoid(x)))


def effective(own_p: float, assumption_ps, otherwise: float = 0.0) -> float:
    """P(claim), by total probability over whether everything it rests on holds (H = prod P(assumption), the
    assumptions independent): P(claim | all hold) * H + P(claim | not all hold) * (1 - H). The first factor is
    own. The second is what the person stated as `otherwise` (other support), 0 when they have not: then every
    assumption is strictly necessary (noisy-AND) and a change in one scales the claim by the same ratio. It is
    capped at own, so a belief can only be helped by what it rests on, never hurt by its holding."""
    out, h = own_p, 1.0
    for a in assumption_ps:
        out *= a
        h *= a
    q = min(otherwise or 0.0, own_p)
    return out + q * (1 - h) if q > 0 else out


def _otherwise(b: dict) -> float:
    """The last `otherwise` the person stated, 0 when none."""
    log = b.get("otherwise") or []
    return log[-1]["p"] if log else 0.0


def brier(p: float, outcome: int) -> float:
    return (p - outcome) ** 2


def _mean(xs):
    xs = list(xs)
    return sum(xs) / len(xs) if xs else None


def _clip(s, n: int) -> str:
    s = " ".join(str(s or "").split())
    return s if len(s) <= n else s[: n - 1] + "…"


def _pct(p) -> str:
    return "no number" if p is None else f"{round(p * 100, 1):g}%"


# ---------------------------------------------------------------- what a belief can be about
def target(ci, uid: str, bid: str, ledger=None) -> dict:
    """The record a belief is about, {"kind", "label"}: this person's hypothesis, one of its assumptions,
    a claim, a debate, or a goal. KeyError for anything else."""
    bid = str(bid or "")
    if bid.startswith("ch_"):
        from . import challenge
        cid, sep, k = bid.partition("/a")
        rec = next((r for r in challenge.records(ci, uid) if r["id"] == cid), None)
        if rec is None:
            raise KeyError(bid)
        if not sep:
            return {"kind": "hypothesis", "label": rec.get("claim") or ""}
        assumptions = (rec.get("challenge") or {}).get("assumptions") or []
        if not k.isdigit() or int(k) >= len(assumptions):
            raise KeyError(bid)
        return {"kind": "assumption", "label": assumptions[int(k)].get("text") or ""}
    if bid.startswith("clm_"):
        rows = ci.store.query("SELECT project_id FROM claims WHERE id=? AND user_id=?", (bid, uid))
        if not rows:
            raise KeyError(bid)
        return {"kind": "claim", "label": _ledger(ci, ledger).get(uid, rows[0]["project_id"], bid)["statement"]}
    if bid.startswith("deb_"):
        from . import mayank
        d = next((d for d in mayank.debates(ci, uid) if d["id"] == bid), None)
        if d is None:
            raise KeyError(bid)
        return {"kind": "debate", "label": d.get("claim") or ""}
    if bid.startswith("goal_"):
        return _goal_target(ci, uid, bid)
    raise KeyError(bid)


def _ledger(ci, ledger):
    if ledger is not None:
        return ledger
    from .exchange import ClaimLedger
    from .workspace import Workspace
    return ClaimLedger(Workspace(ci))


P_LINE = re.compile(r"P\(claim holds\)\s*[=:]\s*[0-9.]+", re.I)
SENTENCE_END = re.compile(r"(?<=[.!?])\s")


def first_sentence(text, n: int = 240) -> str:
    t = " ".join(P_LINE.sub("", str(text or "")).split())
    m = SENTENCE_END.search(t)
    return _clip(t[: m.start()] if m else t, n)


def proposals(ci, uid: str, bid: str, kind: str) -> list[dict]:
    """What models have said about this record, as proposals: every turn of a debate about it (for
    supports, against contradicts) and, for a challenged hypothesis, each counterexample and the
    strongest objection. All moderate: a model's own confidence is not a measure of how strong its
    point is, so the person decides that when accepting."""
    from . import mayank
    out = []
    for d in mayank.debates(ci, uid):
        if (d.get("about") or d["id"]) != bid:
            continue
        for k, t in enumerate(d.get("turns") or []):
            out.append(_proposal(f"{d['id']}/t{k}", "supports" if t.get("side") == "for" else "contradicts", t.get("text"),
                                 t.get("served_by"), t.get("ts"), f"debate, turn {k + 1} ({t.get('side')})"))
    if kind == "hypothesis":
        from . import challenge
        rec = next((r for r in challenge.records(ci, uid) if r["id"] == bid), None) or {}
        ch = rec.get("challenge") or {}
        for k, c in enumerate(ch.get("counterexamples") or []):
            out.append(_proposal(f"{bid}/c{k}", "contradicts", c, rec.get("served_by"), rec.get("ts"), "counterexample"))
        if ch.get("strongest_objection"):
            out.append(_proposal(f"{bid}/alt", "contradicts", ch["strongest_objection"], rec.get("served_by"), rec.get("ts"),
                                 "strongest objection"))
    return out


def _proposal(source, direction, text, by, ts, what) -> dict:
    return {"source": source, "direction": direction, "strength": PROPOSAL_STRENGTH, "text": first_sentence(text),
            "by": _clip(by or "a model", 120), "what": what, "ts": ts}


# ---------------------------------------------------------------- the stored document
def _empty() -> dict:
    return {"format": FORMAT, "beliefs": {}}


def _load(ci, uid: str) -> dict:
    loaded = ci.store.load_policy_state(uid, BELIEFS_STATE)
    return json.loads(loaded[1]) if loaded else _empty()


def _mutate(ci, uid: str, fn):
    """fn(doc) under the store's write lock: the change and everything it propagates to, or nothing."""
    out = {}

    def apply(cur):
        doc = json.loads(cur) if cur else _empty()
        out["r"] = fn(doc)
        return json.dumps(doc, separators=(",", ":")).encode()

    ci.store.update_policy_state(uid, BELIEFS_STATE, apply, note="mayank beliefs")
    return out["r"]


def _new(bid: str, tgt: dict, now: str) -> dict:
    return {"id": bid, "kind": tgt["kind"], "label": _clip(tgt["label"], 500), "created_at": now, "stated": [],
            "evidence": [], "rests_on": [], "history": [], "resolution": None}


def _prepare(ci, uid: str, bid: str, ledger=None) -> tuple[dict, list]:
    """Read before the write: what the record is, and what models have proposed about it."""
    b = _load(ci, uid)["beliefs"].get(bid)
    tgt = {"kind": b["kind"], "label": b["label"]} if b else target(ci, uid, bid, ledger)
    return tgt, proposals(ci, uid, bid, tgt["kind"])


def _import(b: dict, props: list, now: str) -> int:
    have = {e.get("source") for e in b["evidence"] if e.get("source")}
    n = 0
    for p in props:
        if p["source"] in have or len(b["evidence"]) >= MAX_EVIDENCE:
            continue
        b["evidence"].append({"id": new_id("bev"), "direction": p["direction"], "strength": p["strength"], "text": p["text"],
                              "provenance": "proposed", "by": p["by"], "what": p["what"], "source": p["source"],
                              "status": "pending", "ts": p["ts"] or now})
        n += 1
    return n


def _get_or_create(doc: dict, bid: str, tgt: dict, props: list, now: str) -> dict:
    B = doc["beliefs"]
    b = B.get(bid)
    if b is None:
        _room(B, tgt["kind"])
        b = B[bid] = _new(bid, tgt, now)
    if not b.get("resolution"):
        n = _import(b, props, now)
        if n:
            o, e = _values(doc)[bid]
            b["history"].append({"ts": now, "own": o, "effective": e,
                                 "cause": f"{n} model proposal{'s' if n > 1 else ''} arrived: pending, not counted"})
    return b


def _open(b: dict) -> None:
    if b.get("resolution"):
        raise Closed(f"this belief is resolved ({b['resolution']['outcome']}); its numbers stay as they were then")


# ---------------------------------------------------------------- values, in topological order
def _order(B: dict) -> list[str]:
    """Every belief after everything it rests on (Kahn). A cycle is never written; if one were read
    anyway, its members are left out of the order and so have no value."""
    indeg, rev = {k: 0 for k in B}, {k: [] for k in B}
    for k, b in B.items():
        for a in b["rests_on"]:
            if a in B:
                indeg[k] += 1
                rev[a].append(k)
    queue, out = [k for k in B if indeg[k] == 0], []
    while queue:
        k = queue.pop(0)
        out.append(k)
        for d in rev[k]:
            indeg[d] -= 1
            if indeg[d] == 0:
                queue.append(d)
    return out


def _counted(b: dict) -> list[tuple[str, str, float]]:
    return [(e["direction"], e["strength"], e.get("reliability", 1.0)) for e in b["evidence"] if e["status"] == "accepted"]


def _joint_holds(B: dict, vals: dict, assumptions: list) -> float | None:
    """P(every assumption holds) when assumptions share ancestors. The product of their effective values counts a
    shared ancestor once per path (a diamond C <- A, B <- D squares C). With no `otherwise` anywhere below, a belief
    holds exactly when its own event and everything it rests on hold, so the joint probability is the product of the
    own value of each distinct unresolved belief in the union of their ancestries, times 1 or 0 for resolved ones.
    None when the product is already exact (no shared ancestor) or an `otherwise` makes this closed form invalid."""
    seen, todo, h, paths = set(), list(assumptions), 1.0, 0
    while todo:
        n = todo.pop()
        paths += 1
        if n in seen:
            continue
        seen.add(n)
        b = B.get(n)
        if b is None:
            return None
        res = b.get("resolution")
        if res:
            h *= 1.0 if res["outcome"] == "held" else 0.0
            continue
        if _otherwise(b) > 0 or vals.get(n, (None, None))[0] is None:
            return None
        h *= vals[n][0]
        todo.extend(b["rests_on"])
    return h if paths > len(seen) else None


def _values(doc: dict) -> dict[str, tuple]:
    """(own, effective) for every belief. A resolved belief keeps its own from when it resolved, and is
    1 (held) or 0 (failed) for what rests on it."""
    B, vals = doc["beliefs"], {}
    for k in _order(B):
        b = B[k]
        res = b.get("resolution")
        if res:
            vals[k] = (res.get("own"), 1.0 if res["outcome"] == "held" else 0.0)
            continue
        o = own(b["stated"][-1]["p"], _counted(b)) if b["stated"] else None
        ps = [vals.get(a, (None, None))[1] for a in b["rests_on"]]
        if o is not None and all(p is not None for p in ps):
            h = _joint_holds(B, vals, b["rests_on"])
            ps = ps if h is None else [h]
        vals[k] = (o, effective(o, ps, _otherwise(b)) if o is not None and all(p is not None for p in ps) else None)
    for k in B:
        vals.setdefault(k, (None, None))
    return vals


def _rev(B: dict) -> dict[str, list]:
    rev = {k: [] for k in B}
    for k, b in B.items():
        for a in b["rests_on"]:
            if a in rev:
                rev[a].append(k)
    return rev


def _propagate(doc: dict, root: str, before: dict, after: dict, now: str, removed_from=()) -> list[dict]:
    """Recompute everything that rests on `root`, transitively, in topological order, with a history
    entry for each. `removed_from`: beliefs that rested on `root` until it was deleted just now.
    A resolved belief is closed: the change stops there."""
    B = doc["beliefs"]
    rev = _rev(B)
    rev.setdefault(root, [])
    rev[root] = rev[root] + [k for k in removed_from if k in B]
    affected, stack = set(), [root]
    while stack:
        x = stack.pop()
        for d in rev.get(x, []):
            if d == root or d in affected or B[d].get("resolution"):
                continue
            affected.add(d)
            stack.append(d)
    done, depth, out = {root}, {root: 0}, []
    for k in _order(B):
        if k not in affected:
            continue
        via = [a for a in B[k]["rests_on"] if a in done] + ([root] if k in removed_from else [])
        depth[k] = 1 + max((depth[a] for a in via), default=0)
        o, e = after[k]
        cause = (f"assumption {root} was deleted" if k in removed_from
                 else f"assumption{'s' if len(via) > 1 else ''} {', '.join(via)} changed")
        B[k]["history"].append({"ts": now, "own": o, "effective": e, "cause": cause, "via": via, "root": root})
        out.append({"id": k, "via": via, "depth": depth[k], "before": before.get(k, (None, None))[1], "after": e})
        done.add(k)
    return out


def _arithmetic(doc: dict, bid: str, vals: dict) -> dict | None:
    """Every step from the stated prior to the effective probability, as numbers the page shows plainly."""
    B = doc["beliefs"]
    b = B[bid]
    if not b["stated"]:
        return None
    p0 = b["stated"][-1]["p"]
    used = min(P_MAX, max(P_MIN, p0))
    steps = []
    for ev in b["evidence"]:
        if ev["status"] != "accepted":
            continue
        sign, bf, r = (1 if ev["direction"] == "supports" else -1), BF[ev["strength"]], ev.get("reliability", 1.0)
        lf = log_factor(ev["direction"], ev["strength"], r)
        steps.append({"id": ev["id"], "direction": ev["direction"], "strength": ev["strength"], "provenance": ev["provenance"],
                      "by": ev.get("by"), "bf": bf, "reliability": r,
                      "factor": (bf if sign > 0 else 1 / bf) if r == 1 else math.exp(lf), "log_bf": lf})
    x = logit(used) + sum(s["log_bf"] for s in steps)
    raw = sigmoid(x)
    o = min(POST_MAX, max(POST_MIN, raw))
    assumptions = []
    for a in b["rests_on"]:
        ab = B.get(a)
        assumptions.append({"id": a, "label": ab["label"] if ab else "(missing)", "p": vals.get(a, (None, None))[1],
                            "resolved": (ab.get("resolution") or {}).get("outcome") if ab else None})
    q = _otherwise(b)
    return {"prior": p0, "prior_used": used, "prior_odds": used / (1 - used), "log_odds_prior": logit(used),
            "steps": steps, "log_odds": x, "posterior": raw, "own": o, "own_clamped": o != raw,
            "assumptions": assumptions, "otherwise": q, "otherwise_used": min(q, o), "effective": vals[bid][1]}


def _public(doc: dict, bid: str, vals: dict, rev: dict | None = None) -> dict:
    B = doc["beliefs"]
    b = B[bid]
    o, e = vals.get(bid, (None, None))
    res = b.get("resolution")
    deps = (rev or _rev(B)).get(bid, [])
    return {"id": bid, "kind": b["kind"], "label": b["label"], "created_at": b["created_at"],
            "stated": b["stated"][-1] if b["stated"] else None, "first_stated": b["stated"][0] if b["stated"] else None,
            "stated_log": b["stated"], "evidence": b["evidence"], "rests_on": b["rests_on"], "dependents": deps,
            "otherwise": _otherwise(b), "own": o, "effective": e,
            "arithmetic": res.get("arithmetic") if res else _arithmetic(doc, bid, vals),
            "history": b["history"], "resolve_by": b.get("resolve_by"), "due": _is_due(b, dt.date.today()),
            "resolution": {k: v for k, v in res.items() if k != "arithmetic"} if res else None,
            "pending": sum(1 for x in b["evidence"] if x["status"] == "pending"),
            "counted": sum(1 for x in b["evidence"] if x["status"] == "accepted")}


def _change(ci, uid: str, bid: str, change) -> dict:
    """Apply `change(doc, now) -> cause` to one belief, record it, and propagate it."""
    def fn(doc):
        now = utcnow().isoformat()
        before = _values(doc)
        cause = change(doc, now)
        after = _values(doc)
        B = doc["beliefs"]
        o, e = after[bid]
        B[bid]["history"].append({"ts": now, "own": o, "effective": e, "cause": cause})
        prop = _propagate(doc, bid, before, after, now)
        rev = _rev(B)
        return {"belief": _public(doc, bid, after, rev), "propagated": prop,
                "dependents": [_public(doc, p["id"], after, rev) for p in prop]}
    return _mutate(ci, uid, fn)


# ---------------------------------------------------------------- what the person does
def state_confidence(ci, uid: str, bid: str, p, *, ledger=None) -> dict:
    """How sure the person is, assuming what the claim rests on holds. Every change is kept."""
    p = float(p)
    if not 0.0 <= p <= 1.0:
        raise ValueError("a confidence is a probability between 0 and 1")
    tgt, props = _prepare(ci, uid, bid, ledger)
    _goal_still_going(ci, uid, bid, tgt)

    def change(doc, now):
        b = _get_or_create(doc, bid, tgt, props, now)
        _open(b)
        prev = b["stated"][-1]["p"] if b["stated"] else None
        b["stated"].append({"p": p, "provenance": "stated", "ts": now})
        return f"you said {_pct(p)}" if prev is None else f"you changed how sure you are: {_pct(prev)} to {_pct(p)}"
    out = _change(ci, uid, bid, change)
    ci.audit.append(uid, "belief.confidence", belief=bid)
    return out


def state_otherwise(ci, uid: str, bid: str, p, *, ledger=None) -> dict:
    """How likely the claim is even if something it rests on fails: the support it has besides what it rests
    on. 0 (the default) reads what it rests on as strictly necessary. Every change is kept."""
    p = float(p)
    if not 0.0 <= p <= 1.0:
        raise ValueError("a probability between 0 and 1")
    tgt, props = _prepare(ci, uid, bid, ledger)
    _goal_still_going(ci, uid, bid, tgt)

    def change(doc, now):
        b = _get_or_create(doc, bid, tgt, props, now)
        _open(b)
        b.setdefault("otherwise", []).append({"p": p, "provenance": "stated", "ts": now})
        return f"you said {_pct(p)} even if what it rests on fails"
    out = _change(ci, uid, bid, change)
    ci.audit.append(uid, "belief.otherwise", belief=bid)
    return out


def add_evidence(ci, uid: str, bid: str, *, direction=None, strength: str = "moderate", text: str = "",
                 provenance: str = "stated", ref: str | None = None, queue=None, ledger=None,
                 reliability: float = 1.0) -> dict:
    """The person's own evidence (stated), or a record ALTER holds (observed: a test run it executed,
    whose result decides the direction: passed supports, failed contradicts; or a finished goal, read as
    its prediction is: done with no correction supports, anything else contradicts). A model's output is
    never posted here: it arrives as a proposal, from the model's own record.
    `reliability` (in [0.05, 1], default 1): how far the person trusts the source; the item counts as BF^r."""
    if strength not in BF:
        raise ValueError(f"strength is one of {tuple(BF)}")
    reliability = float(reliability)
    if not RELIABILITY_MIN <= reliability <= 1.0:
        raise ValueError(f"reliability is between {RELIABILITY_MIN} and 1")
    if provenance == "stated":
        if direction not in DIRECTIONS:
            raise ValueError("say whether it supports or contradicts the claim")
        text = _clip(text, TEXT_MAX)
        if not text:
            raise ValueError("say what the evidence is")
        by = "you"
    elif provenance == "observed":
        direction, text, by = _observed(uid, ref, queue, ci=ci, bid=bid)
    elif provenance == "proposed":
        raise ValueError("a model's proposal comes only from the model's own record (a debate turn, a challenge); "
                         "it cannot be posted")
    else:
        raise ValueError("provenance is stated or observed")
    tgt, props = _prepare(ci, uid, bid, ledger)
    _goal_still_going(ci, uid, bid, tgt)

    def change(doc, now):
        b = _get_or_create(doc, bid, tgt, props, now)
        _open(b)
        if len(b["evidence"]) >= MAX_EVIDENCE:
            raise ValueError(f"at most {MAX_EVIDENCE} evidence items on one belief")
        if ref and any(e.get("ref") == ref and e["status"] != "rejected" for e in b["evidence"]):
            raise ValueError("that record is already evidence here")
        item = {"id": new_id("bev"), "direction": direction, "strength": strength, "text": text, "provenance": provenance,
                "by": by, "status": "accepted", "ts": now}
        if ref:
            item["ref"] = ref
        if reliability != 1.0:
            item["reliability"] = reliability
        b["evidence"].append(item)
        who = "you added" if provenance == "stated" else "observed"
        return f"{who}: {direction}, {strength}" + (f", trusted {_pct(reliability)}" if reliability != 1.0 else "")
    out = _change(ci, uid, bid, change)
    ci.audit.append(uid, "belief.evidence", belief=bid, provenance=provenance)
    return out


def _observed(uid: str, ref, queue, ci=None, bid=None) -> tuple[str, str, str]:
    if not ref:
        raise ValueError("observed evidence names the record it comes from: a test run's task id, or a finished goal")
    if str(ref).startswith("goal_"):
        return _observed_goal(ci, uid, ref, bid)
    if queue is None:
        raise ValueError("observed evidence needs ALTER's task records")
    t = queue.get(uid, ref)  # KeyError: not this person's task
    r = t.result if isinstance(t.result, dict) else {}
    if t.tool != "run_tests" or t.status != "succeeded" or "exit_code" not in r:
        raise ValueError("observed evidence comes from a finished test run (a run_tests task ALTER executed)")
    passed = r.get("exit_code") == 0 and not r.get("timed_out")
    text = f"test run {ref}: exit {r.get('exit_code')}{' (timed out)' if r.get('timed_out') else ''}, " \
           f"{'passed' if passed else 'failed'}"
    return ("supports" if passed else "contradicts"), text, "ALTER's task record"


def decide(ci, uid: str, bid: str, eid: str, accept: bool, strength: str | None = None) -> dict:
    """Accept a model's proposal (it counts from now on, at the strength the person gives it), or set any
    item aside (it stops counting). Neither deletes anything: the ledger keeps every item."""
    if strength is not None and strength not in BF:
        raise ValueError(f"strength is one of {tuple(BF)}")

    def change(doc, now):
        b = doc["beliefs"].get(bid)
        if b is None:
            raise KeyError(bid)
        _open(b)
        ev = next((x for x in b["evidence"] if x["id"] == eid), None)
        if ev is None:
            raise KeyError(eid)
        if accept:
            if ev["provenance"] != "proposed":
                raise ValueError("only a model's proposal waits to be accepted; yours and observed evidence already count")
            if ev["status"] == "accepted" and (strength is None or strength == ev["strength"]):
                raise ValueError("already accepted")
            if strength and strength != ev["strength"]:
                ev.setdefault("strength_proposed", ev["strength"])
                ev["strength"] = strength
            ev["status"], ev["decided_at"] = "accepted", now
            return f"you accepted a proposal by {ev['by']}: {ev['direction']}, {ev['strength']}"
        if ev["status"] == "rejected":
            raise ValueError("already set aside")
        ev["status"], ev["decided_at"] = "rejected", now
        if ev["provenance"] == "proposed":
            return f"you rejected a proposal by {ev['by']}"
        return f"you set aside {'your' if ev['provenance'] == 'stated' else 'observed'} evidence ({ev['direction']})"
    out = _change(ci, uid, bid, change)
    ci.audit.append(uid, "belief.accept" if accept else "belief.reject", belief=bid, evidence=eid)
    return out


def _path(B: dict, start: str, goal: str) -> list[str] | None:
    """A chain of rests_on from start to goal, if there is one."""
    prev, stack = {start: None}, [start]
    while stack:
        x = stack.pop()
        if x == goal:
            path = []
            while x is not None:
                path.append(x)
                x = prev[x]
            return path[::-1]
        for a in (B.get(x) or {}).get("rests_on", []):
            if a not in prev:
                prev[a] = x
                stack.append(a)
    return None


def add_rests_on(ci, uid: str, bid: str, on: str, *, ledger=None) -> dict:
    """This belief needs `on` to hold. `on` must already have a number (a stated confidence, or an
    outcome), and the link may not close a loop."""
    on = str(on or "")
    tgt, props = _prepare(ci, uid, bid, ledger)

    def change(doc, now):
        B = doc["beliefs"]
        if on == bid:
            raise ValueError("a belief cannot rest on itself")
        if on not in B or _values(doc)[on][1] is None:
            raise ValueError(f"{on} has no number yet: say how sure you are of it first")
        b = _get_or_create(doc, bid, tgt, props, now)
        _open(b)
        if on in b["rests_on"]:
            raise ValueError("it already rests on that")
        loop = _path(B, on, bid)
        if loop:
            raise ValueError("that would make a loop: " + " rests on ".join(f"“{_clip(B[x]['label'], 48)}”"
                                                                              for x in [bid] + loop))
        if len(b["rests_on"]) >= MAX_RESTS_ON:
            raise ValueError(f"at most {MAX_RESTS_ON} assumptions under one belief")
        b["rests_on"].append(on)
        return f"now rests on {on}"
    out = _change(ci, uid, bid, change)
    ci.audit.append(uid, "belief.rests_on", belief=bid, on=on)
    return out


def remove_rests_on(ci, uid: str, bid: str, on: str) -> dict:
    def change(doc, now):
        b = doc["beliefs"].get(bid)
        if b is None or on not in b["rests_on"]:
            raise KeyError(on)
        _open(b)
        b["rests_on"].remove(on)
        return f"no longer rests on {on}"
    out = _change(ci, uid, bid, change)
    ci.audit.append(uid, "belief.rests_on_removed", belief=bid, on=on)
    return out


def _record_outcome(ci, uid: str, bid: str, kind: str, ledger) -> str | None:
    """What the underlying record already says happened: a challenge's outcome, a claim's settlement, or
    how a goal ended."""
    if kind == "hypothesis":
        from . import challenge
        rec = next((r for r in challenge.records(ci, uid) if r["id"] == bid), None)
        return rec["status"] if rec and rec["status"] in OUTCOMES else None
    if kind == "claim":
        rows = ci.store.query("SELECT project_id FROM claims WHERE id=? AND user_id=?", (bid, uid))
        if rows:
            res = _ledger(ci, ledger).get(uid, rows[0]["project_id"], bid).get("resolution") or {}
            return {"verified": "held", "refuted": "failed"}.get(res.get("decision"))
    if kind == "goal":
        return _goal_record(ci, uid, bid)
    return None


def resolve(ci, uid: str, bid: str, outcome: str, *, ledger=None, sync_record: bool = True, by: str | None = None) -> dict:
    """What happened, set by the person. The belief keeps the numbers it had at this moment (they are
    what calibration scores), and counts as 1 (held) or 0 (failed) for whatever rests on it.
    One outcome is one fact: a challenged hypothesis's record, or a claim in the ledger, is settled the
    same way, so the challenger and the verifiers are scored against it too."""
    if outcome not in OUTCOMES:
        raise ValueError(f"outcome is one of {OUTCOMES}")
    tgt, props = _prepare(ci, uid, bid, ledger)
    stored = _load(ci, uid)["beliefs"].get(bid) or {}
    was = (stored.get("resolution") or {}).get("outcome")
    record = _record_outcome(ci, uid, bid, tgt["kind"], ledger) if sync_record else None
    if tgt["kind"] == "goal" and (by != BY_GOAL_RECORD or _goal_record(ci, uid, bid) != outcome):
        rec = _goal_record(ci, uid, bid)  # only settle_goal resolves a goal's prediction, from the record
        raise Closed(f"ALTER's goal record says it {rec}: the record settles a goal's prediction, not you" if rec
                     else "the goal is still going: ALTER's goal record settles its prediction when it ends")
    if record and record != outcome and record != was:
        raise Closed(f"its record already says it {record}; settle that record the same way first")

    def change(doc, now):
        b = _get_or_create(doc, bid, tgt, props, now)
        res = b.get("resolution")
        if res:
            if res["outcome"] == outcome:
                raise Closed(f"already resolved: it {outcome}")
            prev, res["outcome"], res["corrected_at"] = res["outcome"], outcome, now
            if by:
                res["by"] = by
            return f"outcome corrected: it {outcome} (not {prev})"
        vals = _values(doc)
        o, e = vals[bid]
        b["resolution"] = {"outcome": outcome, "ts": now, "own": o, "effective": e,
                           "first": b["stated"][0]["p"] if b["stated"] else None,
                           "arithmetic": _arithmetic(doc, bid, vals)}
        if by:
            b["resolution"]["by"] = by
        return f"resolved: it {outcome}"
    out = _change(ci, uid, bid, change)
    ci.audit.append(uid, "belief.resolve", belief=bid, outcome=outcome)
    if sync_record and record != outcome:
        if tgt["kind"] == "hypothesis":
            from . import challenge
            challenge.resolve(ci, uid, bid, outcome, note="resolved with your belief in MAYANK")
        elif tgt["kind"] == "claim":
            rows = ci.store.query("SELECT project_id FROM claims WHERE id=? AND user_id=?", (bid, uid))
            _ledger(ci, ledger).resolve(uid, rows[0]["project_id"], bid, "verified" if outcome == "held" else "refuted",
                                        by="person", note="resolved with your belief in MAYANK")
    return out


def delete(ci, uid: str, bid: str) -> dict:
    """Remove the belief and its whole history. What rested on it stops resting on it (a history entry
    says so, and the change propagates), and its words are scrubbed from the snapshots of resolved ones."""
    def fn(doc):
        B = doc["beliefs"]
        if bid not in B:
            raise KeyError(bid)
        now = utcnow().isoformat()
        before = _values(doc)
        former = [k for k, b in B.items() if bid in b["rests_on"]]
        del B[bid]
        for k in former:
            B[k]["rests_on"].remove(bid)
        for b in B.values():
            for a in ((b.get("resolution") or {}).get("arithmetic") or {}).get("assumptions") or []:
                if a.get("id") == bid:
                    a["label"] = "(a deleted belief)"
        after = _values(doc)
        prop = _propagate(doc, bid, before, after, now, removed_from=[k for k in former if not B[k].get("resolution")])
        rev = _rev(B)
        return {"deleted": bid, "propagated": prop, "dependents": [_public(doc, p["id"], after, rev) for p in prop]}
    out = _mutate(ci, uid, fn)
    ci.store.flush_deleted()  # the WAL must not keep the old ciphertext
    ci.audit.append(uid, "belief.delete", belief=bid)
    return out


def sync_debate(ci, uid: str, d: dict) -> int:
    """After a debate turn: the turn becomes a proposal on the belief the debate is about, if the person
    holds one. Nothing is created for a belief the person never stated."""
    bid = d.get("about") or d["id"]
    if bid not in _load(ci, uid)["beliefs"]:
        return 0
    tgt, props = _prepare(ci, uid, bid)

    def fn(doc):
        b = doc["beliefs"].get(bid)
        if b is None or b.get("resolution"):
            return 0
        n = len(b["evidence"])
        _get_or_create(doc, bid, tgt, props, utcnow().isoformat())
        return len(b["evidence"]) - n
    return _mutate(ci, uid, fn)


# ---------------------------------------------------------------- goal predictions (docs/BELIEFS.md)
# "This goal ends done, with no correction from you." The person may say how sure they are when a goal
# starts; ALTER's own goal record settles it, never the person. Nothing here creates a belief: only
# state_confidence does, and only when the person answers.
GOAL_CLAIM = "Done with no correction from you"
BY_GOAL_RECORD = "ALTER's goal record"
PREDICTIONS_STATE = "alter_goal_predictions"  # the person's switch: {"on": bool}; on until they turn it off
MAX_GOAL_RESULTS = 5000  # resolved goal predictions kept; open ones, and every other kind, count against MAX_BELIEFS


def _goal_target(ci, uid: str, bid: str) -> dict:
    from .goals import GoalStore
    g = GoalStore(ci).get(uid, bid)  # KeyError: not this person's goal
    return {"kind": "goal", "label": f"{GOAL_CLAIM}: {_clip(g.objective, 160)}"}


def _room(B: dict, kind: str) -> None:
    """A prediction on every goal must not crowd out the rest: a resolved goal prediction does not count
    against MAX_BELIEFS (it has its own, larger limit)."""
    done = sum(1 for b in B.values() if b["kind"] == "goal" and b.get("resolution"))
    if len(B) - done >= MAX_BELIEFS:
        raise ValueError(f"at most {MAX_BELIEFS} beliefs; delete some first")
    if done >= MAX_GOAL_RESULTS and kind == "goal":
        raise ValueError(f"at most {MAX_GOAL_RESULTS} resolved goal predictions; delete some first")


def _corrected(ci, uid: str, g) -> bool:
    """Has the person filed a correction of this goal (a follow-up that records it in `corrects`)?"""
    from .goals import GoalStore
    return any(x.payload.get("corrects") == g.id for x in GoalStore(ci).list(uid, g.project_id, limit=500))


def _goal_record(ci, uid: str, bid: str) -> str | None:
    """How ALTER's record says the goal went: held only if it finished done and nobody corrected it;
    failed for any other end (cancelled included) or a correction. None while it is still going."""
    from .goals import FINAL, GoalError, GoalStore
    try:
        g = GoalStore(ci).get(uid, bid)
    except (KeyError, GoalError):
        return None
    if g.status not in FINAL:
        return None
    return "held" if g.status == "done" and not _corrected(ci, uid, g) else "failed"


def _observed_goal(ci, uid: str, ref: str, bid) -> tuple[str, str, str]:
    from .goals import FINAL, GoalStore
    if ci is None:
        raise ValueError("observed evidence needs ALTER's goal records")
    if ref == bid:
        raise ValueError("how a goal ended settles its own prediction: it is not evidence for it")
    g = GoalStore(ci).get(uid, ref)  # KeyError: not this person's goal
    if g.status not in FINAL:
        raise ValueError("observed evidence comes from a finished goal (done, unverified, failed, stopped or cancelled)")
    held = _goal_record(ci, uid, ref) == "held"  # the same reading as its prediction: a correction is a miss
    text = f"goal {ref}: {g.status}" + (", then corrected by you" if g.status == "done" and not held else "")
    return ("supports" if held else "contradicts"), text, BY_GOAL_RECORD


def _goal_still_going(ci, uid: str, bid: str, tgt: dict) -> None:
    """A prediction is made before the outcome is known: nothing is stated about a goal that has ended."""
    if tgt["kind"] == "goal" and _goal_record(ci, uid, bid) is not None:
        raise Closed("that goal has ended: a prediction is made before its outcome is known")


def predictions_on(ci, uid: str) -> bool:
    loaded = ci.store.load_policy_state(uid, PREDICTIONS_STATE)
    return json.loads(loaded[1]).get("on", True) if loaded else True


def set_predictions(ci, uid: str, on: bool) -> None:
    ci.store.update_policy_state(uid, PREDICTIONS_STATE, lambda cur: json.dumps({"on": bool(on)}).encode(),
                                 note="goal predictions switch")


def settle_goal(ci, uid: str, gid: str) -> str | None:
    """Resolve the person's prediction on this goal from ALTER's goal record: held or failed, or None when
    there is none to settle (never stated, goal still going, or already settled that way). A correction
    of a goal that had held changes its outcome to failed."""
    b = _load(ci, uid)["beliefs"].get(gid)
    if not b or b["kind"] != "goal" or not b["stated"]:
        return None
    outcome = _goal_record(ci, uid, gid)
    if outcome is None or (b.get("resolution") or {}).get("outcome") == outcome:
        return None
    resolve(ci, uid, gid, outcome, by=BY_GOAL_RECORD)
    return outcome


def goal_prediction_line(ci, uid: str, gid: str) -> str | None:
    """One line for `alter goals show`: what the person said, and how it went. None if they said nothing."""
    b = _load(ci, uid)["beliefs"].get(gid)
    if not b or b["kind"] != "goal" or not b["stated"]:
        return None
    said = f"you said {_pct(b['stated'][0]['p'])}"
    res = b.get("resolution")
    if not res:
        return f"{said} · not settled yet"
    return f"{said} · it {res['outcome']}" + (" after your correction" if res.get("corrected_at") else "")


# ---------------------------------------------------------------- reading
def export(ci, uid: str) -> dict:
    """Everything stored about the person's beliefs and self-check confidence, with the computed numbers."""
    doc = _load(ci, uid)
    vals, rev = _values(doc), _rev(doc["beliefs"])
    return {"format": FORMAT, "beliefs": [_public(doc, k, vals, rev) for k in doc["beliefs"]],
            "selfchecks": selfchecks(ci, uid),
            "constants": {"bayes_factors": BF, "stated_clamp": [P_MIN, P_MAX], "posterior_clamp": [POST_MIN, POST_MAX]}}


def exists(ci, uid: str, bid: str) -> bool:
    return bid in _load(ci, uid)["beliefs"]


def _bins(rows: list[dict], k: int = 10) -> list[dict]:
    out = []
    for i in range(k):
        cell = {"lo": i / k, "hi": (i + 1) / k}
        for key in ("first", "final"):
            inside = [r for r in rows if min(k - 1, int(r[key] * k)) == i]
            cell[key] = {"n": len(inside), "mean_p": _mean(r[key] for r in inside),
                         "held": _mean(1.0 if r["outcome"] == "held" else 0.0 for r in inside)}
        out.append(cell)
    return out


def calibration(ci, uid: str) -> dict:
    """From resolved beliefs only: the first stated confidence and the final effective probability (when it
    resolved) against what happened. Bins only from MIN_FOR_BINS resolved beliefs; the challenger's own
    calibration (challenge.py) beside it, as challenge.py computes it."""
    from . import challenge
    doc, rows, unscored = _load(ci, uid), [], 0
    for k, b in doc["beliefs"].items():
        res = b.get("resolution")
        if not res:
            continue
        if res.get("first") is None or res.get("effective") is None:
            unscored += 1
            continue
        y = 1 if res["outcome"] == "held" else 0
        rows.append({"id": k, "kind": b["kind"], "label": b["label"], "first": res["first"], "final": res["effective"],
                     "outcome": res["outcome"], "brier_first": brier(res["first"], y),
                     "brier_final": brier(res["effective"], y), "resolved_at": res["ts"]})
    n = len(rows)
    return {"n": n, "unscored": unscored, "min_for_bins": MIN_FOR_BINS, "needed": max(0, MIN_FOR_BINS - n),
            "small_n": n < MIN_FOR_BINS,
            "note": f"{n} resolved; {MIN_FOR_BINS - n} more needed" if n < MIN_FOR_BINS else f"{n} resolved",
            "brier_first": _mean(r["brier_first"] for r in rows), "brier_final": _mean(r["brier_final"] for r in rows),
            "updating_helped": _mean(r["brier_first"] - r["brier_final"] for r in rows),
            "bins": _bins(rows) if n >= MIN_FOR_BINS else None, "rows": rows,
            "selfchecks": selfcheck_calibration(ci, uid), "amplify": amplify_calibration(ci, uid), "learning": learning(ci, uid, rows),
            "challenger": challenge.metrics(challenge.records(ci, uid)),
            "explain": ("Brier is the mean of (probability - outcome)^2, with held = 1 and failed = 0: 0 is perfect, and "
                        "always saying 50% scores 0.25. 'Updating helped' is the mean of (Brier of your first stated "
                        "confidence - Brier of the effective probability when it resolved): above 0, the evidence you "
                        "weighed moved you toward what happened.")}


# ---------------------------------------------------------------- self-marked checks: how sure, beside each attempt
def _level(confidence) -> float:
    c = float(confidence)
    hit = next((x for x in SELFCHECK_LEVELS if abs(x - c) < 1e-9), None)
    if hit is None:
        raise ValueError(f"pick one of {', '.join(f'{round(x * 100)}%' for x in SELFCHECK_LEVELS)}")
    return hit


def selfchecks(ci, uid: str) -> list[dict]:
    return ci._state_json(uid, SELFCHECK_STATE, [])[1]


def record_selfcheck(ci, uid: str, skill: str, correct: bool, confidence) -> dict:
    """An unassisted check MAYANK wrote and marked, recorded exactly as /v1/growth/probe records it (so
    mastery moves as it always did), and how sure the person said they were, kept beside it in a side
    map keyed by the attempt."""
    c = _level(confidence)
    started = utcnow()
    r = ci.probe(uid, skill, bool(correct), assisted=False, source="mayank")
    att = next((a for a in reversed(ci.attempts(uid)) if a["skill"] == r["skill"] and a.get("source") == "mayank"
                and a["correct"] == bool(correct) and not a.get("assisted")
                and dt.datetime.fromisoformat(a["ts"]) >= started), None)
    if att is None:
        raise RuntimeError("the attempt was recorded but could not be found to note how sure you were")
    rec = {"attempt": att["ts"], "skill": r["skill"], "confidence": c, "correct": bool(correct), "ts": utcnow().isoformat()}

    def append(cur):
        log = json.loads(cur) if cur else []
        return json.dumps((log + [rec])[-SELFCHECK_MAX:]).encode()
    ci.store.update_policy_state(uid, SELFCHECK_STATE, append, note="self-check confidence")
    return r | {"confidence": c, "attempt": att["ts"]}


def forget_selfchecks(ci, uid: str, skill: str) -> int:
    """With a forgotten skill go how sure the person was in each check of it."""
    version, log = ci._state_json(uid, SELFCHECK_STATE, [])
    kept = [r for r in log if r["skill"] != skill]
    if version is not None and len(kept) != len(log):
        ci.store.overwrite_policy_state(uid, SELFCHECK_STATE, version, json.dumps(kept).encode())
    return len(log) - len(kept)


def _reading(over) -> str | None:
    if over is None:
        return None
    pts = round(abs(over) * 100)
    if pts <= 5:
        return "about right (within 5 points)"
    return f"{'overconfident' if over > 0 else 'underconfident'} by {pts} points"


def _summary(rs: list[dict]) -> dict:
    acc = _mean(1.0 if r["correct"] else 0.0 for r in rs)
    mc = _mean(r["confidence"] for r in rs)
    over = None if acc is None else mc - acc
    return {"n": len(rs), "accuracy": acc, "mean_confidence": mc,
            "brier": _mean((r["confidence"] - (1.0 if r["correct"] else 0.0)) ** 2 for r in rs),
            "over": over, "reading": _reading(over)}


# ---------------------------------------------------------------- Amplify Mode: the person's answer first
def amplify_log(ci, uid: str) -> list[dict]:
    return ci._state_json(uid, AMPLIFY_STATE, [])[1]


def record_amplify_ask(ci, uid: str, interaction_id: str, confidence) -> dict:
    """An ask in Amplify Mode: the person wrote their own answer before seeing MAYANK's and said how sure they were.
    Kept here are the routed interaction it went out in and that confidence, stated before any answer was seen; not
    the answer itself, which is in the interaction like any question. Whether it held is marked later, once."""
    rec = {"interaction": str(interaction_id), "confidence": _level(confidence), "correct": None, "ts": utcnow().isoformat()}

    def append(cur):
        log = json.loads(cur) if cur else []
        return json.dumps((log + [rec])[-SELFCHECK_MAX:]).encode()
    ci.store.update_policy_state(uid, AMPLIFY_STATE, append, note="amplify: how sure, before the answer")
    return rec


def mark_amplify(ci, uid: str, interaction_id: str, correct: bool) -> dict:
    """The person's verdict on their own first answer, after reading MAYANK's: right or not. Only for an Amplify ask
    of theirs; the confidence they stated first cannot be changed here, and a second verdict replaces the first."""
    found = {}

    def mark(cur):
        log = json.loads(cur) if cur else []
        for r in log:
            if r["interaction"] == interaction_id:
                r["correct"], r["marked_at"] = bool(correct), utcnow().isoformat()
                found["rec"] = dict(r)
        if not found:
            raise KeyError(interaction_id)
        return json.dumps(log).encode()
    ci.store.update_policy_state(uid, AMPLIFY_STATE, mark, note="amplify: marked")
    return found["rec"] | {"calibration": amplify_calibration(ci, uid)}


KEPT_AFTER_DAYS = 7


def learning(ci, uid: str, resolved: list[dict] | None = None) -> dict:
    """The product review's three measures of demonstrated learning, each read from what ALTER already records, nothing
    inferred: explaining it yourself (unassisted checks, and how many were right), finding your own mistakes (Amplify
    answers you marked as not holding), and keeping it (a check at a skill a week or more after you first got it right:
    how often it was still right). Beside them, resolved beliefs the evidence moved toward what happened."""
    tries = sorted((a for a in ci.attempts(uid) if not a.get("assisted")), key=lambda a: a["ts"])
    first_right: dict[str, dt.datetime] = {}
    later = later_right = 0
    for a in tries:
        when = dt.datetime.fromisoformat(a["ts"])
        got = first_right.get(a["skill"])
        if got is not None and when - got >= dt.timedelta(days=KEPT_AFTER_DAYS):
            later += 1
            later_right += bool(a["correct"])
        if a["correct"] and got is None:
            first_right[a["skill"]] = when
    marked = [r for r in amplify_log(ci, uid) if r.get("correct") is not None]
    rows = resolved if resolved is not None else calibration(ci, uid)["rows"]
    return {"explained": {"checks": len(tries), "right": sum(1 for a in tries if a["correct"])},
            "mistakes": {"amplify_marked": len(marked), "amplify_wrong": sum(1 for r in marked if not r["correct"])},
            # apart: a belief the evidence moved toward what happened is updating, not a mistake found
            "updating": {"beliefs_resolved": len(rows), "toward_outcome": sum(1 for r in rows if r["brier_final"] < r["brier_first"])},
            "kept": {"after_days": KEPT_AFTER_DAYS, "checks": later, "right": later_right}}


def amplify_calibration(ci, uid: str) -> dict:
    """How sure the person was of their own answers, against how often they held: overall and per level, from the
    answers they have marked. Asked but not yet marked are counted apart."""
    log = amplify_log(ci, uid)
    marked = [r for r in log if r.get("correct") is not None]
    return {**_summary(marked), "asked": len(log), "unmarked": len(log) - len(marked), "small_n": len(marked) < MIN_FOR_BINS,
            "levels": [{"confidence": c, "n": len(x), "accuracy": _mean(1.0 if r["correct"] else 0.0 for r in x)}
                       for c in SELFCHECK_LEVELS for x in [[r for r in marked if r["confidence"] == c]]]}


def selfcheck_calibration(ci, uid: str) -> dict:
    """How sure against how often right, overall, per skill and per level. Correctness is read from the
    attempt log itself; a check whose attempt is gone (forgotten, or past the log's limit) is left out."""
    attempts = {a["ts"]: a for a in ci.attempts(uid)}
    recs = []
    for r in selfchecks(ci, uid):
        a = attempts.get(r["attempt"])
        if a is not None and a["skill"] == r["skill"]:
            recs.append(r | {"correct": bool(a["correct"])})
    skills = sorted({r["skill"] for r in recs})
    return {**_summary(recs), "small_n": len(recs) < MIN_FOR_BINS,
            "skills": [{"skill": s, **_summary([r for r in recs if r["skill"] == s])} for s in skills],
            "levels": [{"confidence": c, "n": len(x), "accuracy": _mean(1.0 if r["correct"] else 0.0 for r in x)}
                       for c in SELFCHECK_LEVELS for x in [[r for r in recs if r["confidence"] == c]]]}


# ---------------------------------------------------------------- resolve-by dates and what is due
PERSON_RESOLVED = ("hypothesis", "assumption", "claim", "debate")  # kinds the person settles; others settle elsewhere
RESOLVE_BY_YEARS = 5
UNDATED_AFTER_DAYS = 14  # an open belief this old with no date is counted, gently
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def _is_due(b: dict, today: dt.date) -> bool:
    """Open, settled by the person, and its date is today or earlier."""
    d = b.get("resolve_by")
    return bool(d) and not b.get("resolution") and b["kind"] in PERSON_RESOLVED and d <= today.isoformat()


def _parse_date(text) -> dt.date:
    if not isinstance(text, str) or not _DATE.fullmatch(text):
        raise ValueError("a date is YYYY-MM-DD")
    try:
        return dt.date.fromisoformat(text)
    except ValueError:
        raise ValueError("that is not a date") from None


def set_resolve_by(ci, uid: str, bid: str, date: str | None) -> dict:
    """The day the person means to settle an open belief by, today or later and at most five years ahead.
    None removes it. A history entry says what changed."""
    today = dt.date.today()
    if date is not None:
        d = _parse_date(date)
        if d < today:
            raise ValueError("that date has passed; pick today or later")
        try:
            last = today.replace(year=today.year + RESOLVE_BY_YEARS)
        except ValueError:  # 29 February
            last = today.replace(year=today.year + RESOLVE_BY_YEARS, day=28)
        if d > last:
            raise ValueError(f"at most {RESOLVE_BY_YEARS} years ahead")

    def change(doc, now):
        b = doc["beliefs"].get(bid)
        if b is None:
            raise KeyError(bid)
        _open(b)
        if date is None:
            b.pop("resolve_by", None)
            return "you removed the date"
        b["resolve_by"] = date
        return f"you set a date to resolve it: {date}"
    out = _change(ci, uid, bid, change)
    ci.audit.append(uid, "belief.resolve_by", belief=bid)
    return out


def due(ci, uid: str, today: dt.date | str | None = None) -> dict:
    """Open beliefs the person settles whose date has come, oldest date first, and how many open ones of
    that kind have no date and are more than two weeks old. Reads only."""
    today = dt.date.fromisoformat(today) if isinstance(today, str) else (today or dt.date.today())
    doc = _load(ci, uid)
    B = doc["beliefs"]
    vals, rev = _values(doc), _rev(B)
    keys = sorted((k for k, b in B.items() if _is_due(b, today)), key=lambda k: (B[k]["resolve_by"], B[k]["created_at"]))
    cutoff = dt.datetime.combine(today, dt.time.min, tzinfo=dt.timezone.utc) - dt.timedelta(days=UNDATED_AFTER_DAYS)
    undated = sum(1 for b in B.values()
                  if not b.get("resolution") and b["kind"] in PERSON_RESOLVED and not b.get("resolve_by")
                  and dt.datetime.fromisoformat(b["created_at"]) < cutoff)
    return {"today": today.isoformat(), "due": [_public(doc, k, vals, rev) for k in keys], "count": len(keys),
            "undated": undated}


def due_line(ci, uid: str) -> str | None:
    """The one line that reminds the person, or None when nothing is due."""
    n = due(ci, uid)["count"]
    return f"{n} belief{' is' if n == 1 else 's are'} due to resolve: alter beliefs due" if n else None
