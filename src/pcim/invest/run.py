"""The memo pipeline. Every stage up to the receipt is deterministic code; `ask` (a model) is optional and, in this build,
unused: `--no-model` is the whole workflow. Stage records say which stages were code and what each cost."""
from __future__ import annotations

import hashlib
import json
import time
from decimal import Decimal
from pathlib import Path

from . import FORMAT, calc as K, clarify, context, contradict, docs as DOCS, extract as X, memo as M, runreceipt, scoring as S
from .types import parse_period, plain


class NeedsAnswer(Exception):
    def __init__(self, questions, partial=None):
        super().__init__("; ".join(f"{q.slot}: {q.options}" for q in questions))
        self.questions, self.partial = questions, partial


class NotComparable(Exception):
    pass


def _stage(R, name, t0, outcome, deterministic=True, calls=0, cost=0.0):
    R["stages"].append({"name": name, "deterministic": deterministic, "model_calls": calls, "cost_usd": cost,
                        "ms": round((time.perf_counter() - t0) * 1000, 1), "outcome": outcome})


def make_plan(entities, period, facts):
    items = []
    need = [("revenue", 0), ("gross_profit", 0), ("operating_income", 0), ("cfo", 0), ("capex", 0), ("cash", 0), ("debt", 0),
            ("shares", 0), ("price", 0), ("revenue", -4), ("revenue", -1), ("gross_profit", -4), ("operating_income", -4)]
    from .types import period_name
    p0 = parse_period(period)
    for e in entities:
        for m, sh in need:
            per = period_name(p0 + sh)
            f, _ = X.choose(facts, e, m, per)
            items.append({"need": "metric", "entity": e, "metric": m, "period": per, "status": "met" if f else "missing",
                          "fact": f.id if f else None})
    for what in ("scan for contradictions", "bull and bear hypotheses", "audit every claim", "memo", "receipt"):
        items.append({"need": what, "status": "planned"})
    return items


def run_memo(folder, question: str, *, given: dict | None = None, answer=None, yes: bool = False, save: bool = True,
             out=None, ask=None) -> dict:
    """Run the workflow. `given`: slot values the person supplied (peer, period, metric_basis, horizon). `answer(question)`
    returns a chosen option (an interactive person); without it an open consequential question raises NeedsAnswer unless
    `yes` takes the defaults. Returns the run record R (also written to `out` when given)."""
    started = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    R = {"format": FORMAT, "question": " ".join(question.split()), "stages": [], "started": started, "model": None}
    t = time.perf_counter()
    docs, left_out = DOCS.load_folder(folder)
    if not docs:
        raise NotComparable("no readable documents (.md .txt .csv .pdf) in the folder")
    R.update(docs=docs, left_out=left_out, folder=str(Path(folder).resolve()),
             fictional=any(d.lines and d.lines[0].upper().startswith("FICTIONAL") for d in docs))
    R["id"] = "memo-" + hashlib.sha256((R["question"] + "".join(sorted(d.sha256 for d in docs))).encode()).hexdigest()[:10]
    _stage(R, "read the folder", t, f"{len(docs)} document(s)")
    t = time.perf_counter()
    ex = X.extract(docs)
    facts = X.dedupe(ex["raw"])
    R.update(facts=facts, orphans=ex["orphans"], unmapped=ex["unmapped"], ambiguous=ex["ambiguous"])
    _stage(R, "extract facts with line provenance", t, f"{len(facts)} fact(s), {len(ex['orphans'])} orphan(s), {len(ex['unmapped'])} unmapped, {len(ex['ambiguous'])} ambiguous")
    entities = sorted({f.entity for f in facts if f.metric == "revenue"})
    if len(entities) < 2:
        raise NotComparable("the folder needs revenue figures for two companies; found " + (", ".join(entities) or "none"))
    subject = clarify.subject_of(R["question"], entities)
    prev = context.load(folder)
    saved = prev.get("slots", {})
    given = dict(given or {})
    cache = {}

    def calcs_for(e, p):
        if (e, p) not in cache:
            cache[(e, p)] = K.compute(facts, e, p)
        return cache[(e, p)]

    def periods_for(a, b):
        ps = {f.period for f in facts if f.metric == "revenue" and f.entity in (a, b)}
        ok = [p for p in ps if all("growth_yoy" in {c.metric for c in calcs_for(e, p)[0]} for e in (a, b))]
        return sorted(ok, key=lambda p: -(parse_period(p) or 0))[:2]

    # slots
    slots = {}
    if len(entities) > 2:
        if subject is None:
            raise NotComparable("more than two companies in the folder: name the one you mean in the question")
        slots["peer"] = [e for e in entities if e != subject]
    else:
        slots["peer"] = [e for e in entities if e != (subject or entities[0])]
    pairs = {p: (subject or entities[0], p) for p in slots["peer"]}

    def leader_fn(v):
        a, b = pairs[v["peer"]]
        ps = periods_for(a, b)
        per = v.get("period") or (ps[0] if ps else None)
        if per is None:
            return "none"
        ca = {c.metric: c for c in calcs_for(a, per)[0]}
        cb = {c.metric: c for c in calcs_for(b, per)[0]}
        return S.compare(ca, cb, v["metric_basis"], int(v["horizon"]))["leader"]

    base_peer = given.get("peer") or slots["peer"][0]
    cand_periods = periods_for(pairs[base_peer][0], pairs[base_peer][1])
    if not cand_periods:
        raise NotComparable("no period has revenue for both companies with a year earlier to compare")
    slots["period"] = cand_periods
    slots["metric_basis"] = list(S.BASES)
    slots["horizon"] = [12, 6, 36]       # the first is the default when nothing says otherwise
    if "peer" in given and given["peer"] not in slots["peer"]:
        raise NotComparable(f"peer {given['peer']!r} is not one of: {', '.join(slots['peer'])}")
    t = time.perf_counter()
    values, assumptions, questions = clarify.resolve(slots, given, saved, leader_fn)
    asked = {}
    if questions and not yes:
        if answer is None:
            raise NeedsAnswer(questions)
        for q in questions:
            ans = answer(q)
            if ans not in q.options:
                raise NeedsAnswer([q])
            asked[q.slot] = type(slots[q.slot][0])(ans)
        given2 = {**given, **asked}
        values, assumptions, questions = clarify.resolve(slots, given2, saved, leader_fn)
        for a in assumptions:
            if a.slot in asked:
                a.source = "asked"
                a.why = "answered by the person when asked"
    for a in assumptions:
        a.changes_outcome = a.changes_outcome and a.source in ("default", "saved")
    values["horizon"] = int(values["horizon"])
    R.update(values=values, assumptions=assumptions, questions_open=[q for q in questions] if yes else [])
    R["alternatives"] = {}
    A, B = pairs[values["peer"]]
    for a in assumptions:
        if a.changes_outcome:
            opts = slots[a.slot]
            R["alternatives"][a.slot] = "Leader under each option: " + ", ".join(
                f"{o}: {dict(a=A, b=B, none='neither').get(leader_fn({**values, a.slot: o}))}" for o in opts) + "."
    _stage(R, "resolve consequential uncertainty (value of information)", t, f"{len(questions)} question(s), "
           f"{sum(1 for a in assumptions if a.changes_outcome)} outcome-changing assumption(s) defaulted")
    A, B = pairs[values["peer"]]
    period = values["period"]
    R.update(pair=(A, B), period=period)
    # calculations
    t = time.perf_counter()
    ca, ma = calcs_for(A, period)
    cb, mb = calcs_for(B, period)
    calcs = list(ca) + list(cb) + contradict.period_calcs(docs, A, B, period)
    by_a = {c.metric: c for c in ca}
    by_b = {c.metric: c for c in cb}
    interp = {}
    for b in S.BASES:
        for h in S.HORIZONS:
            res = S.compare(by_a, by_b, b, h)
            sc = S.score_calc(A, B, period, b, h, res)
            calcs.append(sc)
            interp.setdefault(b, {})[h] = {"calc": sc, "leader": res["leader"]}
    K.number_calcs(calcs)
    chosen = interp[values["metric_basis"]][values["horizon"]]
    for b in interp.values():
        for h, row in b.items():
            row["calc"], row["leader_name"] = row["calc"].id, {"a": A, "b": B, "none": "neither"}[row["leader"]]
    R.update(calcs=calcs, missing=ma + mb, interp=interp,
             chosen_score=next(c for c in calcs if c.id == chosen["calc"]), leader=chosen["leader"])
    _stage(R, "calculate (each evaluated two ways)", t, f"{len(calcs)} calculation(s), {sum(1 for c in calcs if c.agree)} agree, {len(R['missing'])} missing")
    R["chosen_facts"] = [X.choose(facts, e, m, period)[0] for e in (A, B) for m in M.KEY_FACTS if X.choose(facts, e, m, period)[0]]
    # contradictions
    t = time.perf_counter()
    R["contradictions"] = contradict.scan(facts, calcs, docs)
    _stage(R, "scan for contradictions", t, f"{len(R['contradictions'])} recorded, none resolved")
    R["plan"] = make_plan([A, B], period, facts)
    # claims, tagged by the auditor
    t = time.perf_counter()
    ctx = {"facts": {f.id: f for f in facts}, "calcs": {c.id: c for c in calcs}, "contradictions": R["contradictions"],
           "read": DOCS.reader(docs)}
    R["claims"] = M.build(R, ctx)
    ctx["claims"] = {c.id: c for c in R["claims"]}
    R["ctx"] = ctx
    counts = {}
    for c in R["claims"]:
        counts[c.tag] = counts.get(c.tag, 0) + 1
    R["tag_counts"] = counts
    _stage(R, "write and tag claims (code sets every tag)", t, ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    R["cross_checks"] = cross_checks(facts, calcs)
    R["decisions"] = M.human_decisions(R)
    R["diff"] = context.diff(prev, R)
    R["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    R["cost_usd"] = 0.0
    if save:
        R["saved_to"] = str(context.save(folder, R))
    if out is not None:
        write(R, Path(folder) / ".mayank-memo" / R["id"] if out == "auto" else out)
    return R


def cross_checks(facts, calcs) -> list[dict]:
    """The few independent checks: a margin the filing's numbers give, against the margin a document states."""
    out = []
    for f in facts:
        name = {"gross_margin": "gross_margin", "operating_margin": "op_margin"}.get(f.metric)
        c = next((c for c in calcs if name and c.entity == f.entity and c.metric == name and c.period == f.period), None)
        if c is not None:
            out.append({"calc": c.id, "against_fact": f.id, "stated": str(f.value), "computed": str((c.value * 100).quantize(Decimal("0.1"))),
                        "agree": abs(f.value - c.value * 100) <= contradict.PP})
    for c in calcs:
        if c.metric == "period_end_gap_days":
            out.append({"calc": c.id, "against_fact": None, "stated": "two date algorithms", "computed": str(c.value), "agree": c.agree})
    return out


def write(R: dict, out) -> Path:
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    text = M.render(R)
    R["recommendation_check"] = M.recommendation_check(text, R["claims"])
    (out / "memo.md").write_text(text)
    (out / "memo.json").write_text(json.dumps(memo_json(R), indent=1, sort_keys=True))
    rc = runreceipt.build(R)
    (out / "receipt.json").write_text(json.dumps(plain(rc), indent=1, sort_keys=True))
    (out / "receipt.md").write_text(runreceipt.markdown(rc))
    R["out"] = str(out)
    return out


def memo_json(R: dict) -> dict:
    keys = ("format", "id", "question", "values", "assumptions", "pair", "period", "facts", "calcs", "missing", "orphans",
            "unmapped", "ambiguous", "cross_checks", "contradictions", "hypotheses", "claims", "decisions", "plan", "tag_counts")
    d = {k: plain(R[k]) for k in keys if k in R}
    d["interpretations"] = {b: {str(h): {"calc": r["calc"], "leader": r["leader_name"]} for h, r in row.items()} for b, row in R["interp"].items()}
    return d
