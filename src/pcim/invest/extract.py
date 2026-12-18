"""Numbers with provenance. A Fact exists only if its value is written in the quoted line of the named file.

Rules read three shapes: `Label: value (period)` lines, markdown table rows and CSV rows under a header of periods.
A model may only PROPOSE a fact (file, line, quote, value text); `verify_proposal` accepts it only if the quote is the
text of that line (kernel.grounding.found) and every number in the value text is in the quote (grounding._numbers).
A number with no entity, period or unit is an orphan: listed, never used. A labelled number the registry does not know
is `unmapped`: listed, never used.
"""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from ..kernel import grounding as G
from .docs import CLASS_RANK, Doc, norm
from .types import Fact, Span, find_period

LABELS = {
    "revenue": ("revenue", "total revenue", "net sales", "net revenue", "sales"),
    "gross_profit": ("gross profit",),
    "operating_income": ("operating income", "operating profit", "ebit"),
    "cfo": ("operating cash flow", "cash from operations", "cash flow from operations"),
    "capex": ("capital expenditures", "capital expenditure", "capex"),
    "cash": ("cash and equivalents", "cash and cash equivalents", "cash"),
    "debt": ("total debt", "debt", "borrowings"),
    "shares": ("shares outstanding", "diluted shares", "shares"),
    "price": ("share price", "closing price", "price"),
    "gross_margin": ("gross margin",),
    "operating_margin": ("operating margin",),
    "guidance": ("guidance",),
}
LABEL_TO_METRIC = {a: m for m, al in LABELS.items() for a in al}
UNIT_OF = {"gross_margin": "pct", "operating_margin": "pct", "price": "USD_per_share", "shares": "m_shares"}
_KV = re.compile(r"^\s*(?:[-*]\s*)?(?P<label>[A-Za-z][A-Za-z &/\-]{1,48}?)\s*:\s*(?P<rest>\S.*)$")
_NUM = re.compile(r"(?P<open>\()?(?P<neg>-)?\s*\$?\s*(?P<n>\d[\d,]*(?:\.\d+)?)\s*(?P<close>\))?\s*(?P<unit>%|billion|million|thousand|bn|m|k)?(?![A-Za-z0-9])", re.I)
_PERIOD_TXT = re.compile(r"\bQ[1-4]\s*FY\s?\d{4}\b", re.I)
WEAK = {"sales", "price", "shares"}      # bare labels that may mean something else than the company's own figure
SCOPED = re.compile(r"segment|division|region|geograph|subsidiar|business unit|product line|\bonly\b|excluding", re.I)
QUAL = re.compile(r"\b(prior|previous|last|year[- ]ago|ytd|year[- ]to[- ]date|ttm|trailing|full[- ]year|annual|half|h1|h2|"
                  r"six months|nine months|twelve months|pro forma|adjusted|FY\s?\d{4})\b", re.I)
_FOOT = re.compile(r"\[\d+\]")
_SCALE = {"billion": Decimal(1000), "bn": Decimal(1000), "million": Decimal(1), "m": Decimal(1),
          "thousand": Decimal("0.001"), "k": Decimal("0.001")}


_CUR = [(re.compile(r"€|\beuros?\b|\beur\b", re.I), "EUR"), (re.compile(r"£|\bpounds?\b|\bgbp\b", re.I), "GBP"),
        (re.compile(r"¥|\byen\b|\bjpy\b", re.I), "JPY"), (re.compile(r"\bchf\b|swiss francs?", re.I), "CHF"),
        (re.compile(r"\bcad\b|canadian dollars?", re.I), "CAD"), (re.compile(r"\baud\b|australian dollars?", re.I), "AUD"),
        (re.compile(r"\$|\busd\b|\bus dollars?\b|\bdollars?\b", re.I), "USD")]
MONEY_UNITS = ("USD_m", "USD_per_share")        # the unit names say USD for historical reasons; `currency` says which


def currency_of(text: str) -> str | None:
    """The one currency a piece of text names, or None when it names none or more than one."""
    found = {code for rx, code in _CUR if rx.search(str(text or ""))}
    return found.pop() if len(found) == 1 else None


def doc_currency(doc) -> str | None:
    """From `currency:` or `units:` in the front matter, else from the title line (`# Prices in US dollars`)."""
    c = currency_of(doc.front.get("currency", "")) or currency_of(doc.front.get("units", ""))
    if c:
        return c
    title = next((ln for ln in doc.lines[doc.body_from - 1:] if ln.lstrip().startswith("#")), "")
    return currency_of(title)


def front_scale(front: dict) -> Decimal | None:
    u = str(front.get("units", "")).lower()
    if "billion" in u:
        return Decimal(1000)
    if "million" in u:
        return Decimal(1)
    if "thousand" in u:
        return Decimal("0.001")
    return None


def metric_of(label: str) -> str | None:
    return LABEL_TO_METRIC.get(" ".join(label.lower().split()))


def parse_value(text: str, metric: str, default_scale: Decimal | None):
    """(value, unit) from the first number in `text`, or (None, reason)."""
    t = _PERIOD_TXT.sub(" ", text)
    m = _NUM.search(t)
    if not m:
        return None, "no number"
    try:
        v = Decimal(m.group("n").replace(",", ""))
    except InvalidOperation:
        return None, "unreadable number"
    if m.group("neg") or (m.group("open") and m.group("close")):
        v = -v
    u = (m.group("unit") or "").lower()
    if u == "%":
        return (v, "pct") if metric in ("gross_margin", "operating_margin") else (None, "a percentage where an amount was expected")
    if metric in ("gross_margin", "operating_margin"):
        return None, "a margin needs a percent sign"
    if metric == "price":
        return v, "USD_per_share"
    scale = _SCALE.get(u) if u else default_scale
    if scale is None:
        return None, "no unit (say million or billion, or give units: in the front matter)"
    return v * scale, UNIT_OF.get(metric, "USD_m")


def _span(doc: Doc, i: int) -> Span:
    return Span(doc.name, doc.sha256, i, i, norm(doc.lines[i - 1]), doc.pages[i - 1] if doc.pages else None)


def _entity_in(label: str, entities: list[str]):
    low = label.lower()
    for e in sorted(entities, key=len, reverse=True):
        if low.startswith(e.lower() + " "):
            return e, label[len(e):].strip()
    return None, label


def _cells(line: str, sep: str) -> list[str]:
    s = line.strip()
    if sep == "|":
        s = s.strip("|")
    return [c.strip() for c in s.split(sep)]


def extract(docs: list[Doc]) -> dict:
    """All raw facts (before dedup), orphans and unmapped lines, in file and line order."""
    entities = sorted({d.front["entity"] for d in docs if d.front.get("entity")})
    raw, orphans, unmapped, ambiguous = [], [], [], []

    def amb(doc, i, metric, why):
        ambiguous.append({"file": doc.name, "line": i, "quote": norm(doc.lines[i - 1]), "metric": metric, "why": why})

    def add(doc, i, entity, metric, period, value, unit, restated=False, cur=None):
        raw.append(Fact("", entity, metric, period, value, unit, _span(doc, i), doc.klass, "rule", restated,
                        currency=(cur or doc_currency(doc)) if unit in MONEY_UNITS else None))

    for doc in docs:
        if doc.problem:
            continue
        scale = front_scale(doc.front)
        ent0 = doc.front.get("entity")
        per0 = find_period(doc.front.get("period", ""))
        header = None   # (separator, [period per column])
        section = ""
        for i in range(doc.body_from, len(doc.lines) + 1):
            line = doc.lines[i - 1]
            h = re.match(r"\s*(#+)\s*(.*)", line)
            if h:
                section = h.group(2) if len(h.group(1)) >= 2 else ""
                continue
            if not line.strip() or set(line.strip()) <= set("|-: "):
                continue
            sep = "|" if line.lstrip().startswith("|") else ("," if doc.name.lower().endswith(".csv") and "," in line else None)
            if sep:
                cells = _cells(line, sep)
                if any(find_period(c) for c in cells[1:]):
                    header = (sep, [find_period(c) for c in cells], [currency_of(c) for c in cells])
                    continue
                metric = metric_of(cells[0])
                if metric is None and header is None and not ent0:
                    continue
                if metric is None or metric == "guidance":
                    if metric is None and len(cells) > 1 and cells[0] and any(_NUM.search(c) for c in cells[1:]):
                        unmapped.append({"file": doc.name, "line": i, "quote": norm(line), "label": cells[0]})
                    continue
                if SCOPED.search(section):
                    amb(doc, i, metric, f"under the heading '{section}', which names a part of the company, not the whole")
                    continue
                for k, c in enumerate(cells[1:], 1):
                    if not c or not _NUM.search(c):
                        continue
                    per = header[1][k] if header and k < len(header[1]) and header[1][k] else (None if header else per0)
                    if not header and sep == ",":
                        per = None
                    why = None
                    v, unit = parse_value(c, metric, scale)
                    if v is None:
                        why = unit
                    elif not ent0:
                        why = "no entity (front matter `entity:`)"
                    elif not per:
                        why = "no period"
                    if why:
                        orphans.append({"file": doc.name, "line": i, "quote": norm(line), "metric": metric, "why": why})
                    else:
                        hc = header[2][k] if header and k < len(header[2]) else None
                        add(doc, i, ent0, metric, per, v, unit, "restated" in line.lower() or "revised" in line.lower(),
                            currency_of(c) or hc)
                continue
            m = _KV.match(line)
            if not m:
                continue
            ent, label = _entity_in(m.group("label").strip(), entities)
            ent = ent or ent0
            rest = m.group("rest")
            metric = metric_of(label)
            if metric is None:
                if _NUM.search(_PERIOD_TXT.sub(" ", rest)) and len(label.split()) <= 6:
                    unmapped.append({"file": doc.name, "line": i, "quote": norm(line), "label": label})
                continue
            if SCOPED.search(section):
                amb(doc, i, metric, f"under the heading '{section}', which names a part of the company, not the whole")
                continue
            if label.lower() in WEAK and ent == ent0 and not _entity_in(m.group("label").strip(), entities)[0]:
                amb(doc, i, metric, f"the bare label `{label}` may not mean the company's own {metric}; name the company in the label")
                continue
            body = _FOOT.sub(" ", _PERIOD_TXT.sub(" ", rest))
            if metric != "guidance":
                if any(QUAL.search(g) for g in re.findall(r"\(([^)]*)\)", body)):
                    amb(doc, i, metric, "the period is qualified (prior year, year to date, annual or similar), not a quarter this tool can place")
                    continue
                if len(list(_NUM.finditer(body))) > 1:
                    amb(doc, i, metric, "two figures on one line; which one is meant is not clear")
                    continue
            per = find_period(rest) or per0
            restated = bool(re.search(r"restated|revised", rest, re.I))
            if metric == "guidance":
                g = re.search(r"(?P<m>[A-Za-z ]+?)\s+(?P<lo>[\d,.]+)\s*(?:to|-|–)\s*(?P<hi>[\d,.]+)\s*(?P<u>million|billion|m|bn)?", _PERIOD_TXT.sub(" ", rest), re.I)
                gm = metric_of(g.group("m").strip()) if g else None
                if not (g and gm and ent and per):
                    orphans.append({"file": doc.name, "line": i, "quote": norm(line), "metric": "guidance", "why": "guidance not readable as `metric low to high (period)`"})
                    continue
                sc = _SCALE.get((g.group("u") or "").lower(), scale)
                if sc is None:
                    orphans.append({"file": doc.name, "line": i, "quote": norm(line), "metric": "guidance", "why": "no unit"})
                    continue
                add(doc, i, ent, f"guidance_{gm}_low", per, Decimal(g.group("lo").replace(",", "")) * sc, "USD_m")
                add(doc, i, ent, f"guidance_{gm}_high", per, Decimal(g.group("hi").replace(",", "")) * sc, "USD_m")
                continue
            v, unit = parse_value(rest, metric, scale)
            why = unit if v is None else ("no entity (front matter `entity:`)" if not ent else ("no period" if not per else None))
            if why:
                orphans.append({"file": doc.name, "line": i, "quote": norm(line), "metric": metric, "why": why})
            else:
                add(doc, i, ent, metric, per, v, unit, restated, currency_of(_PERIOD_TXT.sub(" ", rest)))
    return {"raw": raw, "orphans": orphans, "unmapped": unmapped, "ambiguous": ambiguous}


def dedupe(raw: list[Fact]) -> list[Fact]:
    """Same entity, metric, period, value and unit from several lines is one fact with the other spans in `also`."""
    out, seen = [], {}
    for f in sorted(raw, key=lambda f: (f.span.file, f.span.line_start, f.metric)):
        k = (f.entity, f.metric, f.period, f.value, f.unit, f.currency)
        if k in seen:
            if f.span not in seen[k].also and f.span != seen[k].span:
                seen[k].also.append(f.span)
            seen[k].restated = seen[k].restated or f.restated
            continue
        seen[k] = f
        out.append(f)
    for n, f in enumerate(out, 1):
        f.id = f"f{n:02d}"
    return out


def choose(facts: list[Fact], entity: str, metric: str, period: str):
    """The fact a calculation uses: the highest-ranked source class (filing over transcript over note). Returns
    (fact or None, contested) where contested means two different values at the top rank."""
    c = [f for f in facts if f.entity == entity and f.metric == metric and f.period == period]
    if not c:
        return None, False
    top = max(CLASS_RANK.get(f.source_class, 0) for f in c)
    best = [f for f in c if CLASS_RANK.get(f.source_class, 0) == top]
    return best[0], len({f.value for f in best}) > 1


def verify_proposal(p: dict, docs: list[Doc]):
    """A model's proposed fact, checked by code: (Fact, None) or (None, reason). The model supplies where the number is;
    it is accepted only if the quote is that line and the value is written in it."""
    d = next((x for x in docs if x.name == p.get("file")), None)
    if d is None:
        return None, "no such file in the folder"
    try:
        ln = int(p.get("line"))
    except (TypeError, ValueError):
        return None, "no line number"
    if not 1 <= ln <= len(d.lines):
        return None, "line out of range"
    quote, line = norm(p.get("quote", "")), norm(d.lines[ln - 1])
    if not quote or not G.found(quote, line) or len(quote) < 0.6 * len(line):
        return None, "the quote is not the text of that line"
    if not G._numbers(str(p.get("value_text", ""))) or not G._numbers(str(p["value_text"])) <= G._numbers(quote):
        return None, "the value is not written in the quote"
    metric, ent, per = p.get("metric"), p.get("entity") or d.front.get("entity"), find_period(str(p.get("period", ""))) or find_period(d.front.get("period", ""))
    if metric not in LABELS or metric == "guidance" or not ent or not per:
        return None, "metric, entity or period missing or unknown"
    v, unit = parse_value(str(p["value_text"]), metric, front_scale(d.front))
    if v is None:
        return None, unit
    return Fact("", ent, metric, per, v, unit, _span(d, ln), d.klass, "model-verified",
                currency=(currency_of(quote) or doc_currency(d)) if unit in MONEY_UNITS else None), None
