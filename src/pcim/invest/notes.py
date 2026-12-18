"""A sentence in a note or transcript that states a figure, checked against the documents' own facts and calculations.

`check(sentence, entities, default_entity, default_period, facts, calcs)` returns None when the sentence states no figure
this tool can place (no recognised metric, entity or number), else ("agrees" | "differs", fact-or-calc, number text).
Agreement is to the digits the sentence gives. The sentence is a note's assertion: when it agrees, the filing figure backs
it; when it differs, a contradiction is recorded (never resolved).
"""
from __future__ import annotations

import re
from decimal import Decimal as D
from decimal import InvalidOperation

from .extract import choose
from .types import find_period

# phrase -> ("calc", name) a ratio shown in percent, or ("fact", metric) an amount in USD millions
PHRASES = [("operating margin", ("calc", "op_margin")), ("gross margin", ("calc", "gross_margin")),
           ("operating income", ("fact", "operating_income")), ("gross profit", ("fact", "gross_profit")),
           ("revenue", ("fact", "revenue")), ("sales", ("fact", "revenue"))]
_NUM = re.compile(r"(?<![\w.])(\d[\d,]*(?:\.\d+)?)\s*(%|billion|million|thousand|bn|m)?(?![\w])", re.I)
_PER = re.compile(r"\bQ[1-4]\s*FY\s?\d{4}\b", re.I)
SCALE = {"billion": D(1000), "bn": D(1000), "million": D(1), "m": D(1), "thousand": D("0.001")}


FWD = re.compile(r"\b(expects?|expected|expecting|guidance|outlook|will|anticipat\w+|forecasts?|projects?|projected|plans? to|aims? to|"
                 r"intends? to|going to|target for|next (?:year|quarter|fiscal)|by the end of next)\b", re.I)


def is_forward(line: str) -> bool:
    """A guidance or forward-looking sentence: never compared as a fact with a reported figure."""
    return bool(FWD.search(line))


def entity_in(sentence: str, entities: list[str], default: str | None):
    low = sentence.lower()
    hit = [e for e in entities if e.lower() in low]
    return hit[0] if len(hit) == 1 else (default if not hit else None)


def check(sentence: str, entities, default_entity, default_period, facts, calcs):
    ent = entity_in(sentence, entities, default_entity)
    low = sentence.lower()
    phrase = next((v for p, v in PHRASES if p in low), None)
    if not ent or phrase is None:
        return None
    per = find_period(sentence) or default_period
    body = _PER.sub(" ", sentence)
    m = _NUM.search(body)
    if not m or not per:
        return None
    digits, unit = m.group(1), (m.group(2) or "").lower()
    try:
        said = D(digits.replace(",", ""))
    except InvalidOperation:
        return None
    dec = len(digits.split(".")[1]) if "." in digits else 0
    q = D(1).scaleb(-dec)
    kind, name = phrase
    if kind == "calc":
        if unit != "%":
            return None
        c = next((c for c in calcs if c.entity == ent and c.metric == name and c.period == per and c.agree), None)
        if c is None:
            return None
        return ("agrees" if (c.value * 100).quantize(q) == said else "differs"), c, digits
    if unit not in SCALE:
        return None
    f, _ = choose(facts, ent, name, per)
    if f is None:
        return None
    return ("agrees" if (f.value / SCALE[unit]).quantize(q) == said else "differs"), f, digits
