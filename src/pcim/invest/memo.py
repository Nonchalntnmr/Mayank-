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
SECTIONS = ("Summary", "Comparison", "Facts from your documents", "Evidence that disagrees", "Hypotheses: bull and bear",
            "Guidance and forward-looking statements")
ATTRIB = "(source text, not this memo's view)"
FWD_SECTION = "Guidance and forward-looking statements"
CURRENCY_REASON = "not compared: different currencies"


def unit_text(f) -> str:
    """The unit of a fact in words, with the currency the line, header or document gave (or that none was stated)."""
    base = UNIT[f.unit]
    if f.unit in ("USD_m", "USD_per_share"):
        return base.replace("USD", f.currency or "(currency not stated)")
    return base


def echo(file: str, line: int, quote: str, why: str = "") -> str:
    """A raw source line shown in the memo: always attributed, never in the memo's own voice."""
    return f'- Quoted from {file}:{line} {ATTRIB}: "{quote}"' + (f" ({why})" if why else "")
FORBID = re.compile(r"\b(buy|sell|hold|target|recommend\w*)\b", re.I)


def build(R: dict, ctx: dict) -> list[Claim]:
    from . import notes as N
    A, B = R["pair"]
    calcs = R["calcs"]
    by = {(c.entity, c.metric): c for c in calcs if c.period == R["period"] and c.entity in (A, B)}
    claims: list[Claim] = []

    def add(text, refs, section, origin="template", asserts=""):
        c = audit.make(f"k{len(claims) + 1:02d}", text, refs, {**ctx, "claims": {k.id: k for k in claims}}, section, origin, asserts)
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
                add(f"{e} {LABEL[m]} for {f.period} is {f.value} {unit_text(f)}, as the {f.source_class.replace('_', ' ')} states it. [{f.id}]",
                    [], "Facts from your documents")
    # contradictions: each is a code-found statement; a quoted source line is a separate, sourced claim
    def quote_claim(sp, section="Evidence that disagrees"):
        add(f'Quoted from {sp.file} (source text, not this memo\'s view): "{sp.quote}" [src:{sp.file}:{sp.line_start}]', [], section)

    for x in R["contradictions"]:
        t = {"value": "two documents give different figures", "restatement": "a later line restates a figure",
             "direction": "a statement points the opposite way to the numbers", "guidance": "the actual falls outside the stated guidance",
             "note": "a note gives a different figure from the filing", "period": "the same period label covers different quarters"}[x.kind]
        srcs = " ".join(f"[src:{s.file}:{s.line_start}]" for s in (x.a, x.b) if s)
        sec = "Evidence that disagrees"
        if x.kind == "direction":
            c = next(c for c in calcs if c.id == x.calc)
            subj = {"gross_margin_change_yoy": "gross margin", "op_margin_change_yoy": "operating margin", "growth_yoy": "revenue"}[c.metric]
            unit = "percent" if c.metric == "growth_yoy" else "percentage points"
            verb = "rose" if c.value > 0 else "fell"
            add(f"{c.entity}: a statement about {subj} points the opposite way to the numbers, which {verb} "
                f"{abs((c.value * 100).quantize(D('0.1')))} {unit} year on year. [src:{x.a.file}:{x.a.line_start}] [{x.id}] [{c.id}]", [], sec)
            quote_claim(x.a)
        elif x.kind == "note":
            ent = x.detail.split(":")[0]
            if x.calc:
                c = next(c for c in calcs if c.id == x.calc)
                add(f"{ent}: a note gives a different figure from the filing numbers, which give {display(c)}. {srcs} [{c.id}] [{x.id}]", [], sec)
            else:
                f = next(f for f in R["facts"] if f.id == x.facts[0])
                add(f"{ent}: a note gives a different figure from the filing, which states {f.value} for {f.period}. {srcs} [{f.id}] [{x.id}]", [], sec)
            quote_claim(x.a)
        elif x.kind == "period":
            c = next(c for c in calcs if c.id == x.calc)
            add(f"The period labelled {c.period} ends {display(c)} days apart in the two companies' documents, so the label covers "
                f"different calendar quarters. {srcs} [{c.id}] [{x.id}]", [], sec)
            quote_claim(x.a)
            quote_claim(x.b)
        elif x.kind == "guidance":
            lo, hi, act = (next(f for f in R["facts"] if f.id == i) for i in x.facts)
            add(f"{lo.entity}: {LABEL.get(lo.metric[9:-4], lo.metric)} for {lo.period} was guided at {lo.value} to {hi.value} {unit_text(lo)} but the document gives {act.value}. "
                f"{srcs} [{lo.id}] [{hi.id}] [{act.id}] [{x.id}]", [], sec)
        elif x.kind in ("value", "restatement") and len(x.facts) == 2:
            fa, fb = (next(f for f in R["facts"] if f.id == i) for i in x.facts)
            add(f"{fa.entity}: {LABEL.get(fa.metric, fa.metric)} for {fa.period} is {fa.value} in one document and {fb.value} in another ({t}). "
                f"{srcs} [{fa.id}] [{fb.id}] [{x.id}]", [], sec)
        else:                                         # stated margin against the margin the filing numbers give
            c = next(c for c in calcs if c.id == x.calc)
            f = next(f for f in R["facts"] if f.id == x.facts[0])
            add(f"{f.entity}: a document states {LABEL[f.metric]} of {f.value}% for {f.period}; the filing numbers give {display(c)}. {srcs} [{f.id}] [{c.id}] [{x.id}]",
                [], sec)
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
    # guidance and forward-looking sentences: shown as quoted text, never compared with reported figures
    fl = {(f.span.file, f.span.line_start) for f in R["facts"]}
    fwd = set()
    for d in R["docs"]:
        for i in range(d.body_from, len(d.lines) + 1):
            ln = d.lines[i - 1].strip()
            if len(ln.split()) < 4 or ln.startswith(("|", "#", "FICTIONAL", "---")) or (d.name, i) in fl or not N.is_forward(ln):
                continue
            fwd.add((d.name, i))
            add(f'Quoted from {d.name} (source text, not this memo\'s view): "{ln}" [src:{d.name}:{i}]', [], FWD_SECTION)
    # notes: each sentence is shown as quoted source text, attributed; its content is audited against the documents
    ents = sorted({f.entity for f in R["facts"]})
    xa = {(x.a.file, x.a.line_start): x for x in R["contradictions"] if x.a and x.kind in ("note", "direction")}
    for d in R["docs"]:
        if d.klass not in ("analyst_note", "user_note"):
            continue
        from .types import find_period
        for i in range(d.body_from, len(d.lines) + 1):
            ln = d.lines[i - 1].strip()
            if len(ln.split()) < 5 or ln.startswith(("|", "#")) or (d.name, i) in fl or ln.startswith(("FICTIONAL", "---")):
                continue
            if (d.name, i) in fwd:
                continue                                  # shown under guidance and forward-looking statements
            if (d.name, i) in xa and xa[(d.name, i)].kind == "direction":
                continue                                  # already shown with the contradiction
            sent = ln.lstrip("-* ").strip()
            refs = [f"src:{d.name}:{i}"]
            r = N.check(sent, ents, d.front.get("entity"), find_period(d.front.get("period", "")), R["facts"], calcs)
            if r and r[0] == "agrees":                  # the note's figure is the filing's: said in the memo's words, not quoted
                ref = r[1]
                what = f"{LABEL[ref.metric]} figure for {ref.period} agrees with the filing's {ref.value} {unit_text(ref)}" if hasattr(ref, "span") \
                    else f"{ref.metric.replace('op_margin', 'operating margin').replace('_', ' ')} figure for {ref.period} agrees with the calculated {display(ref)}"
                add(f"{ref.entity}: a note's {what}. [src:{d.name}:{i}] [{ref.id}]", [], "Facts from your documents")
                continue
            c = add(f'Quoted from {d.name} (source text, not this memo\'s view): "{sent}" ' + " ".join(f"[{x}]" for x in refs), refs,
                    "Not supported by your documents", asserts=sent)
            if (d.name, i) in xa:
                c.flags.append(f"contradicted by {xa[(d.name, i)].id}")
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
    cm = [m for m in R["missing"] if m.reason.startswith(CURRENCY_REASON)]
    if cm:
        out.append(f"{len(cm)} calculation(s) were not compared because their inputs are in different currencies (or one is not stated). "
                   "State the currency in the document or give figures in one currency; no conversion is done here.")
    if R["missing"]:
        out.append("Decide whether the " + str(len(R["missing"])) + " calculation(s) that could not be done matter; each needed an input the folder lacks (listed in the receipt).")
    if R["ambiguous"]:
        out.append(f"Clarify the {len(R['ambiguous'])} ambiguous line(s) (listed in the memo): each gives a figure whose company, scope or period is not clear, so none was used.")
    out.append("Decide how to weigh valuation against growth and quality. The weights here are a stated convention; the table of interpretations shows what each choice gives.")
    out.append("Position size, timing, risk tolerance and whether to act at all are yours. Nothing here computes or suggests them, and this is not investment advice.")
    return out


def render(R: dict) -> str:
    A, B = R["pair"]
    L = [f"# Research memo: {A} and {B}", "", f"> Question: {R['question']}", ""]
    if R["fictional"]:
        L += ["> Every input document is labelled as synthetic data about fictional companies.", ""]
    L += ["This memo checks documents you supplied. It makes no call on what to do. Each line below starts with how it is known: "
          "**computed** (code, the formula evaluated two ways: Decimal and exact fractions), **sourced** (a quote found word for word in a named file and line), "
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
        blk = block(s, [c for c in byname.get(s, []) if c.tag != "unsupported"])
        if s == FWD_SECTION:
            blk[2:2] = ["Statements about the future are shown as quoted text. They are never compared with reported figures.", ""]
        L += blk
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
    L += [echo(o["file"], o["line"], o["quote"], o["why"]) for o in R["orphans"]]
    L += [echo(o["file"], o["line"], o["quote"], f"unmapped label `{o['label']}`") for o in R["unmapped"]]
    if not R["orphans"] and not R["unmapped"]:
        L.append("(none)")
    L += ["", "## Ambiguous lines (listed, never used)", ""]
    L += [echo(o["file"], o["line"], o["quote"], o["why"]) for o in R["ambiguous"]] or ["(none)"]
    cm = [m for m in R["missing"] if m.reason.startswith(CURRENCY_REASON)]
    L += ["", "## Not compared: different currencies", "",
          "Amounts in different currencies (or one unstated) are never combined; no conversion is done.", ""]
    L += [f"- {m.entity} {m.metric} for {m.period}: {m.reason}" for m in cm] or ["(none)"]
    L += ["", "## Calculations not possible", ""] + ([f"- {m.entity} {m.metric} for {m.period}: {m.reason}" for m in R["missing"] if m not in cm] or ["(none)"])
    L += ["", "## Decisions left for you", ""] + [f"{i}. {d}" for i, d in enumerate(R["decisions"], 1)]
    L += ["", f"Run {R['id']}. The receipt (receipt.md) lists the files read, their sha256, every check and the cost.", ""]
    return "\n".join(L)


def recommendation_check(text: str, claims: list) -> dict:
    """A real check, not tied to quotation marks (a source author could add or remove them). Every memo line that shows
    source text carries the attribution marker; those lines are searched apart and listed as quoted source passages. Every
    other line (the memo's own words, except the person's question) is searched for the words a recommendation uses."""
    own, quoted = [], []
    lines = [ln for ln in text.splitlines() if not ln.startswith("> Question:")]
    for ln in lines:
        if ATTRIB in ln:
            words = sorted({m.group(0).lower() for m in FORBID.finditer(ln.split(ATTRIB, 1)[1])})
            if words:
                m = re.search(r"\[src:([^\]]+)\]", ln) or re.search(r"Quoted from ([^ ]+) ", ln)
                quoted.append({"words": words, "source": m.group(1) if m else None, "line": ln[:140]})
            continue
        for m in FORBID.finditer(ln):
            own.append({"word": m.group(0), "line": ln[:140]})
    return {"checked_lines": len(lines), "own_hits": own, "quoted_source_hits": quoted, "passed": not own}
