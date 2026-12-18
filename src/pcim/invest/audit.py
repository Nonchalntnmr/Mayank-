"""Claim tags are set here, by code, from what a claim cites and what the cited records actually contain. A model (or a
template) may write the sentence and its [ids]; it cannot choose the tag.

    computed         cites a calculation whose two evaluations (Decimal and exact fraction) agree, and every number in the sentence is that calculation's
                     value (or one of its inputs' values), to the digits shown. Direction words must match the sign.
    sourced          cites facts whose quotes are, word for word, in the files they name (kernel.grounding.found), whose
                     values are written in those quotes, and every number in the sentence is in a cited quote; or the
                     sentence quotes a line verbatim and that quote is in the cited file.
    model-inference  a judgment (suggests, likely, could ...) whose numbers are all accounted for and which rests on at
                     least one computed or sourced premise. The premises are listed.
    unsupported      anything else: a number nothing supports, a citation to an id that does not exist, a failed quote
                     check, a calculation whose two evaluations disagree, a sentence resting only on a note's assertion, or only on
                     other inferences.

A sentence touching a recorded contradiction or a contested input keeps its tag and gains the flag `contested`.
"""
from __future__ import annotations

import re
from decimal import Decimal as D
from decimal import InvalidOperation

from ..kernel import grounding as G
from .scoring import HORIZONS
from .types import Claim, Contradiction

_REF = re.compile(r"\[((?:f|c|x|k)\d+|src:[^\]\s]+)\]")
_STRIP = re.compile(r"\[[^\]]*\]|\bQ[1-4]\s*FY\s?\d{4}\b|\bFY\s?\d{4}\b", re.I)
_QUOTED = re.compile(r"[\"“]([^\"”]{6,})[\"”]")
_TOKEN = re.compile(r"(?<![\w.])([-+]?)(\d[\d,]*(?:\.\d+)?)x?(?![\w]|\.\d)")
_HORIZON = re.compile(r"\b(\d+)\s*(?:month|months|m)\b(?!\w)", re.I)
JUDGMENT = re.compile(r"\b(suggests?|implies|imply|likely|may|might|could|points? to|consistent with|indicates?|appears?|"
                      r"probably|seems?|would)\b", re.I)
UPW = re.compile(r"\b(grew|rose|expanded|improved|increased|widened|higher|up)\b", re.I)
DOWNW = re.compile(r"\b(fell|contracted|declined|narrowed|compressed|decreased|lower|down|shrank)\b", re.I)
CHANGE_METRICS = ("growth_yoy", "growth_qoq", "gross_margin_change_yoy", "op_margin_change_yoy")


def refs_in(text: str) -> list[str]:
    return list(dict.fromkeys(_REF.findall(text)))


def numbers_in(text: str) -> list[tuple[str, str]]:
    """(sign, digits) of every number the sentence says, outside ids, period labels, quoted text and horizon months."""
    t = _QUOTED.sub(" ", _STRIP.sub(" ", text))
    t = _HORIZON.sub(lambda m: " " if int(m.group(1)) in HORIZONS else m.group(0), t)
    return _TOKEN.findall(t)


def _q(v: D, digits: str) -> D:
    d = len(digits.split(".")[1]) if "." in digits else 0
    return v.quantize(D(1).scaleb(-d))


def _matches(sign: str, digits: str, candidates: list[D]) -> bool:
    try:
        tv = D(digits.replace(",", ""))
    except InvalidOperation:
        return False
    for c in candidates:
        cc = _q(c, digits)
        if (cc == -tv) if sign == "-" else (abs(cc) == tv):   # unsigned in the text: direction is checked by words
            return True
    return False


def value_in_quote(f) -> bool:
    """The fact's value is written in its quote (allowing the billion/thousand scale it was converted from)."""
    for n in G._numbers(f.span.quote):
        try:
            if any(D(n) * s == abs(f.value) for s in (D(1), D(1000), D("0.001"))):
                return True
        except InvalidOperation:
            pass
    return False


def tag(text: str, refs: list, ctx: dict, origin: str = "template") -> tuple[str, str, list]:
    """(tag, why, flags). ctx: facts, calcs, claims (id -> record), contradictions (list), read (file -> text)."""
    facts, calcs, claims, read = ctx["facts"], ctx["calcs"], ctx.get("claims", {}), ctx["read"]
    refs = list(dict.fromkeys([*refs, *refs_in(text)]))
    flags, why = [], ""
    cited_f = [facts[r] for r in refs if r in facts]
    cited_c = [calcs[r] for r in refs if r in calcs]
    cited_k = [claims[r] for r in refs if r in claims]
    cited_x = [r for r in refs if r.startswith("x")]
    src = [r for r in refs if r.startswith("src:")]
    unknown = [r for r in refs if r not in facts and r not in calcs and r not in claims and not r.startswith("src:")
               and r not in {x.id for x in ctx.get("contradictions", [])}]
    if unknown:
        return "unsupported", f"cites {', '.join(unknown)}, which do not exist", flags
    # inputs of cited calculations are traceable too
    def inputs(c, seen=()):
        for i in c.inputs:
            if i in facts:
                yield facts[i]
            elif i in calcs and i not in seen:
                yield from inputs(calcs[i], (*seen, i))
    in_f = list({f.id: f for f in [*cited_f, *[f for c in cited_c for f in inputs(c)]]}.values())
    bad = [f for f in cited_f if not (read(f.span.file) is not None and G.found(f.span.quote, read(f.span.file)) and value_in_quote(f))]
    if bad:
        return "unsupported", "the quote of " + ", ".join(f.id for f in bad) + " is not in its file", flags
    if any(not c.agree for c in cited_c):
        return "unsupported", "a cited calculation's two evaluations disagree", flags
    quoted = _QUOTED.findall(text)
    if quoted and cited_c:
        return "unsupported", "mixes a quotation with a calculation; a quoted source line is its own claim", flags
    for qt in quoted:
        spans = [f.span for f in cited_f] + [s for f in cited_f for s in f.also]
        if not any(read(sp.file) and G.found(qt, read(sp.file)) for sp in spans) and not _src_found(qt, src, read):
            return "unsupported", "a quotation in the sentence is not in a cited file", flags
    nums = numbers_in(text)
    cand_c = [v for c in cited_c for v in ([c.value * 100] if c.unit == "ratio" else [c.value])]
    cand_f = [f.value for f in in_f] + [D(n) for f in in_f for n in G._numbers(f.span.quote) if n]
    unmatched = [sg + dg for sg, dg in nums if not (_matches(sg, dg, cand_c + cand_f))]
    cmatched = [sg + dg for sg, dg in nums if _matches(sg, dg, cand_c)]
    xs = ctx.get("contradictions", [])
    contested = (any(c.inputs_contested for c in cited_c) or bool(cited_x)
                 or any(f.id in x.facts and (x.kind != "guidance" or f.metric.startswith("guidance")) for x in xs for f in in_f) or any(c.id == x.calc for x in xs for c in cited_c))
    if contested:
        flags.append("contested")
    if unmatched:
        return "unsupported", "no cited record supports the number(s) " + ", ".join(unmatched), flags
    if cited_c:                                                # direction words against the sign
        ch = [c for c in cited_c if c.metric in CHANGE_METRICS]
        if ch and UPW.search(text) and not DOWNW.search(text) and all(c.value < 0 for c in ch):
            return "unsupported", "the sentence says up; the cited calculation is negative", flags
        if ch and DOWNW.search(text) and not UPW.search(text) and all(c.value > 0 for c in ch):
            return "unsupported", "the sentence says down; the cited calculation is positive", flags
    judg = bool(JUDGMENT.search(text))
    premises = [r for r in refs if r in facts or r in calcs]
    if judg:
        if premises:
            return "model-inference", "a judgment resting on " + ", ".join(premises) + "; the premises are checked, the inference is not", flags
        if any(k.tag in ("computed", "sourced") for k in cited_k):
            return "model-inference", "a judgment resting on claim(s) " + ", ".join(k.id for k in cited_k if k.tag in ("computed", "sourced")), flags
        return "unsupported", "a judgment with no computed or sourced premise", flags
    if cited_c and (cmatched or origin == "template"):
        return "computed", "every number is a cited calculation's value (both evaluations agree)" if cmatched else "states a cited calculation's result (both evaluations agree)", flags
    if cited_f and (nums or quoted):
        return "sourced", "every number or quotation is in a cited quote, found word for word in its file", flags
    if cited_f and origin == "template":
        return "sourced", "restates cited, verified quotes", flags
    if quoted and src and _src_found(quoted[0], src, read):
        return "sourced", "quotes a line verbatim; the quotation is in the cited file", flags
    if src:
        return "unsupported", "the only mention is a note's assertion (" + ", ".join(s[4:] for s in src) + "); no document supplies a figure or calculation for it", flags
    return "unsupported", "cites no fact or calculation that supports it", flags


def _src_found(quote: str, src: list, read) -> bool:
    for s in src:
        name = s[4:].rsplit(":", 1)[0]
        if read(name) and G.found(quote, read(name)):
            return True
    return False


def make(cid: str, text: str, refs: list, ctx: dict, section: str = "", origin: str = "template", asserts: str = "") -> Claim:
    """`asserts`: for a quoted source sentence, the content whose backing is audited (the displayed text only quotes it)."""
    allrefs = list(dict.fromkeys([*refs, *refs_in(text)]))
    t, why, flags = tag(asserts or text, allrefs, ctx, origin)
    return Claim(cid, text, t, allrefs, why, flags, section, origin, asserts)
