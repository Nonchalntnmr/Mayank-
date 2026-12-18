"""The memo: built from structured parts, so a sentence cannot be printed without the tag the auditor gave it."""
from __future__ import annotations

import re
from decimal import Decimal as D

from . import audit
from .calc import display
from .scoring import GROUP, POLARITY
from .types import Claim, Hypothesis

LABEL = {"revenue": "revenue", "gross_profit": "gross profit", "operating_income": "operating income",
         "cfo": "operating cash flow", "capex": "capital expenditures", "cash": "cash", "debt": "total debt",
         "shares": "shares outstanding", "price": "share price", "gross_margin": "gross margin", "operating_margin": "operating margin"}
UNIT = {"USD_m": "USD million", "m_shares": "million", "USD_per_share": "USD per share", "pct": "%"}
CMP = {"growth_yoy": "revenue growth on the same quarter a year earlier", "growth_qoq": "revenue growth on the prior quarter",
       "gross_margin": "gross margin", "op_margin": "operating margin", "fcf_margin": "free cash flow as a share of revenue",
       "ev_sales_ann": "enterprise value over annualised quarterly revenue",
       "ev_ebit_ann": "enterprise value over annualised quarterly operating income",
       "net_debt_to_ebit_ann": "net debt over annualised quarterly operating income"}
KEY_FACTS = ("revenue", "gross_profit", "operating_income", "cfo", "capex", "cash", "debt", "shares", "price")
SECTIONS = ("Summary", "Comparison", "Facts from your documents", "Evidence that disagrees", "Hypotheses: bull and bear")
FORBID = re.compile(r"\b(buy|sell|hold|target|recommend\w*)\b", re.I)


def build(R: dict, ctx: dict) -> list[Claim]:
    A, B = R["pair"]
    calcs = R["calcs"]
    by = {(c.entity, c.metric): c for c in calcs if c.period == R["period"] and c.entity in (A, B)}
    claims: list[Claim] = []

    def add(text, refs, section, origin="template"):
        c = audit.make(f"k{len(claims) + 1:02d}", text, refs, {**ctx, "claims": {k.id: k for k in claims}}, section, origin)
        claims.append(c)
        return c

    # summary: the weighted score under the chosen interpretation
    sc = R["chosen_score"]
    if sc is not None:
        lead = {"a": A, "b": B, "none": None}[R["leader"]]
        who = f"in favour of {lead}" if lead else "with no side ahead"
        add(f"Under the {R['values']['metric_basis']} weighting at a {R['values']['horizon']} month horizon the weighted score "
            f"difference is {abs(sc.value).quantize(D('0.1'))} {who}; it counts metrics on which a side leads and is not a forecast. [{sc.id}]", [], "Summary")
    # comparison: one computed claim per metric, both entities
    for m in POLARITY:
        a, b = by.get((A, m)), by.get((B, m))
        if a is None or b is None:
            continue
        pol = POLARITY[m]
        lead = A if (a.value > b.value) == (pol > 0) and a.value != b.value else (B if a.value != b.value else None)
        tail = f"{lead} leads" if lead else "they are equal"
        add(f"{CMP[m].capitalize()}: {A} {display(a)}, {B} {display(b)}; {tail}. [{a.id}] [{b.id}]", [], "Comparison")
    for m, name in (("gross_margin_change_yoy", "gross margin"), ("op_margin_change_yoy", "operating margin")):
        for e in (A, B):
            c = by.get((e, m))
            if c:
                verb = "rose" if c.value > 0 else "fell"
                add(f"{e} {name} {verb} {abs((c.value * 100).quantize(D('0.1')))} percentage points on the same quarter a year earlier. [{c.id}]", [], "Comparison")
    # sourced facts
    for e in (A, B):
        for m in KEY_FACTS:
            f = next((x for x in R["chosen_facts"] if x.entity == e and x.metric == m), None)
            if f:
                add(f"{e} {LABEL[m]} for {f.period} is {f.value} {UNIT[f.unit]}, as the {f.source_class.replace('_', ' ')} states it. [{f.id}]",
                    [], "Facts from your documents")
    # contradictions
    for x in R["contradictions"]:
        t = {"value": "two documents give different figures", "restatement": "a later line restates a figure",
             "direction": "a statement points the opposite way to the numbers", "guidance": "the actual falls outside the stated guidance"}[x.kind]
        refs = [x.id, *x.facts] + ([x.calc] if x.calc else [])
        srcs = " ".join(f"[src:{s.file}:{s.line_start}]" for s in (x.a, x.b) if s)
        if x.kind == "direction":
            c = next(c for c in calcs if c.id == x.calc)
            quote = x.a.quote.split(":", 1)[-1].strip() if x.a else ""
            q = f' The line reads "{x.a.quote}".' if x.a and len(x.a.quote) > 6 else ""
            verb = "rose" if c.value > 0 else "fell"
            add(f"{c.entity}: a statement about {c.metric.split('_')[0].replace('op', 'operating')} margin points the opposite way to the numbers, "
                f"which {verb} {abs((c.value * 100).quantize(D('0.1')))} percentage points year on year.{q} {srcs} [{x.id}] [{c.id}]", [], "Evidence that disagrees")
        elif x.kind == "guidance":
            lo, hi, act = (next(f for f in R["facts"] if f.id == i) for i in x.facts)
            add(f"{lo.entity}: {LABEL.get(lo.metric[9:-4], lo.metric)} for {lo.period} was guided at {lo.value} to {hi.value} {UNIT[lo.unit]} but the document gives {act.value}. "
                f"{srcs} [{lo.id}] [{hi.id}] [{act.id}] [{x.id}]", [], "Evidence that disagrees")
        elif x.kind in ("value", "restatement") and len(x.facts) == 2:
            fa, fb = (next(f for f in R["facts"] if f.id == i) for i in x.facts)
            add(f"{fa.entity}: {LABEL.get(fa.metric, fa.metric)} for {fa.period} is {fa.value} in one document and {fb.value} in another ({t}). "
                f"{srcs} [{fa.id}] [{fb.id}] [{x.id}]", [], "Evidence that disagrees")
        else:                                         # stated margin against the margin the filing numbers give
            c = next(c for c in calcs if c.id == x.calc)
            f = next(f for f in R["facts"] if f.id == x.facts[0])
            add(f"{f.entity}: a document states {LABEL[f.metric]} of {f.value}% for {f.period}; the filing numbers give {display(c)}. {srcs} [{f.id}] [{c.id}] [{x.id}]",
                [], "Evidence that disagrees")
    # hypotheses: bull and bear, from the comparison
    hyps: list[Hypothesis] = []
    for e, other in ((A, B), (B, A)):
        for m in POLARITY:
            a, b = by.get((e, m)), by.get((other, m))
            if a is None or b is None or a.value == b.value:
                continue
            leads = (a.value > b.value) == (POLARITY[m] > 0)
            c = add(f"{'Bull' if leads else 'Bear'} for {e}: it {'leads' if leads else 'trails'} {other} on {CMP[m]}: {display(a)} against {display(b)}. [{a.id}] [{b.id}]", [],
                    "Hypotheses: bull and bear")
            hyps.append(Hypothesis(f"h{len(hyps) + 1:02d}", "bull" if leads else "bear", e, c.text, [a.id, b.id]))
    reads = {("growth", True): "faster growth than the peer suggests stronger demand, though one quarter does not show a trend",
             ("growth", False): "slower growth than the peer may point to weaker demand, though one quarter does not show a trend",
             ("valuation", True): "a lower multiple suggests less is paid per unit of sales or earnings, which may also reflect lower expected growth",
             ("valuation", False): "a higher multiple suggests the price already assumes faster growth or higher quality",
             ("quality", True): "stronger margins and cash conversion could indicate pricing power or cost control",
             ("quality", False): "weaker margins or cash conversion could indicate cost pressure"}
    for e, other in ((A, B), (B, A)):
        for g in ("growth", "valuation", "quality"):
            ms = [m for m in POLARITY if GROUP[m] == g and (e, m) in by and (other, m) in by and by[(e, m)].value != by[(other, m)].value]
            net = sum(1 if (by[(e, m)].value > by[(other, m)].value) == (POLARITY[m] > 0) else -1 for m in ms)
            if not ms or net == 0:
                continue
            refs = " ".join(f"[{by[(e, m)].id}] [{by[(other, m)].id}]" for m in ms)
            c = add(f"{'Bull' if net > 0 else 'Bear'} for {e}: {reads[(g, net > 0)]}. {refs}", [], "Hypotheses: bull and bear")
            hyps.append(Hypothesis(f"h{len(hyps) + 1:02d}", "bull" if net > 0 else "bear", e, c.text,
                                   [x for m in ms for x in (by[(e, m)].id, by[(other, m)].id)]))
    # transcript/notes: what they say, quoted, and what no document supports
    for d in R["docs"]:
        if d.klass not in ("transcript", "analyst_note", "user_note"):
            continue
        for i in range(d.body_from, len(d.lines) + 1):
            ln = d.lines[i - 1].strip()
            if len(ln.split()) < 5 or ln.startswith(("|", "#")):
                continue
            if any(f.span.file == d.name and f.span.line_start == i for f in R["facts"]) or ln.startswith(("FICTIONAL", "---")):
                continue
            if any(x.a and x.a.file == d.name and x.a.line_start == i for x in R["contradictions"]):
                continue
            sent = ln.lstrip("-* ").strip()
            if d.klass == "transcript":
                continue                    # what a transcript says is checked where it contradicts the numbers
            add(f"{sent} [src:{d.name}:{i}]", [], "Not supported by your documents")
    R["hypotheses"] = hyps
    return claims


def human_decisions(R: dict) -> list[str]:
    out = []
    for a in R["assumptions"]:
        if a.source in ("default", "saved") and a.changes_outcome:
            alts = R["alternatives"].get(a.slot, "")
            out.append(f"Confirm or override the assumed {a.slot.replace('_', ' ')} ({a.value}). It changes which side leads. {alts}")
    for x in R["contradictions"]:
        out.append(f"Settle {x.id} ({x.kind}): {x.detail.split('. Word')[0]}. The folder does not say which is right; a primary document would.")
    if R["missing"]:
        out.append("Decide whether the " + str(len(R["missing"])) + " calculation(s) that could not be done matter; each needed an input the folder lacks (listed in the receipt).")
    out.append("Decide how to weigh valuation against growth and quality. The weights here are a stated convention; the table of interpretations shows what each choice gives.")
    out.append("Position size, timing, risk tolerance and whether to act at all are yours. Nothing here computes or suggests them, and this is not investment advice.")
    return out


def render(R: dict) -> str:
    A, B = R["pair"]
    L = [f"# Research memo: {A} and {B}", "", f"> Question: {R['question']}", ""]
    if R["fictional"]:
        L += ["> Every input document is labelled as synthetic data about fictional companies.", ""]
    L += ["This memo checks documents you supplied. It makes no call on what to do. Each line below starts with how it is known: "
          "**computed** (code, two routes), **sourced** (a quote found word for word in a named file and line), "
          "**model-inference** (a judgment on checked premises), **unsupported** (nothing in the folder backs it).", ""]
    changed = [a for a in R["assumptions"] if a.source in ("default", "saved") and a.changes_outcome]
    L += ["## Assumptions", ""]
    if changed:
        L += [f"**Read first: {len(changed)} assumption(s) below were not given and change which side leads.**", ""]
    for a in R["assumptions"]:
        L.append(f"- {a.slot.replace('_', ' ')}: **{a.value}** ({a.source}); {a.why}.")
    L.append("")
    byname = {}
    for c in R["claims"]:
        byname.setdefault(c.section, []).append(c)
    shown = [c for c in R["claims"] if c.tag != "unsupported" and c.section != "Not supported by your documents"]

    def block(title, cs):
        out = [f"## {title}", ""]
        out += [line(c) for c in cs] or ["(none)"]
        return out + [""]

    def line(c):
        fl = f" · {', '.join(c.flags)}" if c.flags else ""
        return f"- **{c.tag}** · {c.text}{fl}"

    for s in SECTIONS:
        L += block(s, [c for c in byname.get(s, []) if c.tag != "unsupported"])
    L += ["## Interpretations: who leads under each choice", "", "| basis | 6 months | 12 months | 36 months |", "|---|---|---|---|"]
    for b, row in R["interp"].items():
        L.append(f"| {b} | " + " | ".join(f"{row[h]['leader_name']} ({row[h]['calc']})" for h in sorted(row)) + " |")
    from .scoring import BASES, GROUP, HORIZONS, weight
    b, h = R["values"]["metric_basis"], R["values"]["horizon"]
    L += ["", f"Weights per metric under the chosen interpretation ({b}, {h} months), a stated convention and not a finding: "
          + "; ".join(f"{g} {weight(next(m for m in GROUP if GROUP[m] == g), b, h)}" for g in ("valuation", "growth", "quality"))
          + ". A metric adds its weight when a side leads on it, subtracts it when the other leads, and adds nothing on a tie "
          f"(options: {', '.join(BASES)}; {', '.join(map(str, HORIZONS))} months)."]
    L += ["", "## Not supported by your documents", ""]
    un = [c for c in R["claims"] if c.tag == "unsupported"]
    L += [line(c) + f" ({c.why_tag})" for c in un] or ["(none)"]
    L += ["", "## Orphan and unmapped numbers (listed, never used)", ""]
    L += [f"- {o['file']}:{o['line']}: {o['why']}: {o['quote']}" for o in R["orphans"]]
    L += [f"- {o['file']}:{o['line']}: unmapped label `{o['label']}`: {o['quote']}" for o in R["unmapped"]]
    if not R["orphans"] and not R["unmapped"]:
        L.append("(none)")
    L += ["", "## Calculations not possible", ""] + ([f"- {m.entity} {m.metric} for {m.period}: {m.reason}" for m in R["missing"]] or ["(none)"])
    L += ["", "## Decisions left for you", ""] + [f"{i}. {d}" for i, d in enumerate(R["decisions"], 1)]
    L += ["", f"Run {R['id']}. The receipt (receipt.md) lists the files read, their sha256, every check and the cost.", ""]
    return "\n".join(L)
