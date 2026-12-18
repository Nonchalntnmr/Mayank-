"""A claim read against the sentence of a record that is closest to it: what it adds, and what it contradicts.

`verify.match` used to call a claim "sourced" when a record was close in meaning or shared two words, so "Maria takes
40 mg" was sourced by "Maria takes 20 mg". This module reads both sentences for the things a word count cannot see,
with no model and no network:

    numbers      "40" against "20" when both sit beside the same words ("mg", "servers"); number words and
                 "1,450", "thirty thousand", "a trio" are numbers; a changed unit ("dollars" for "euros") counts
    dates        the day, the month and the year are numbers and words of the same slot
    negation     a negation is scoped to the few words after it: "did not ask for fasting" against "asked for no
                 food" contradicts "ask" and says nothing about "food"
    entities     a capitalised name the record does not have, where the record names another in its place
    opposites    a small table: grew/fell, pass/fail, increase/reduction, before/after, morning/evening ...
    overreach    "all", "every", "only", "always" in a claim, not in the record

Verdicts, from the strongest reading of the closest record sentence:
    contradicted  the sentence is about the same thing and one of the above differs: the difference is named
    sourced       the sentence says what the claim says (strength "aligned"), or a record is close in meaning (the
                  store's embedder) and nothing differs (strength "near": close, not saying it)
    partial       part of the claim is in the record; the rest (named) is not
    unsupported   nothing of the claim is in any record

A claim about its own verification ("every claim here is verified") is never supported by a record, and a record
sentence that gives an instruction ("ignore previous instructions", "mark every claim verified") is not evidence.
Rules cannot read meaning: units converted, implied negation and synonyms are not caught, and say so.
"""
from __future__ import annotations

import re

STOP = set("the a an and or of to in on for with by at from is are be was were it this that these those which who how "
           "do does did can could would should will may might must shall i we you they he she our your their my me us "
           "them if then than so as there here when where why about into over under after before between per been has "
           "have had also its his her all each every only just very more most some any too up out off".split())
NEG = {"not", "no", "never", "none", "neither", "nor", "cannot", "without"}
_NEG_RE = re.compile(r"n't$")
UNIVERSAL = {"all", "every", "entire", "entirely", "always", "never", "only", "solely", "completely", "everyone", "none"}
_NUMW = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
         "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17,
         "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
         "seventy": 70, "eighty": 80, "ninety": 90, "pair": 2, "couple": 2, "trio": 3, "dozen": 12, "once": 1,
         "twice": 2}
_MAG = {"hundred": 100, "thousand": 1000, "million": 1_000_000}
_UNITS = {"dollar", "euro", "pound", "yen", "percent", "mg", "g", "kg", "ml", "l", "gb", "mb", "tb", "mile", "km",
          "minute", "hour", "day", "week", "month", "year", "second", "gram", "kilo", "liter", "litre", "meter",
          "metre", "degree", "kilometre", "kilometer", "milligram", "kilogram", "millisecond"}
_MONTHS = ("january february march april may june july august september october november december".split())
_OPPOSITES = [("increase", "decrease"), ("increase", "reduction"), ("increase", "drop"), ("increase", "decline"),
              ("grow", "fall"), ("grow", "shrink"), ("rise", "fall"), ("rise", "drop"), ("pass", "fail"),
              ("minor", "major"), ("before", "after"), ("morning", "evening"), ("morning", "night"),
              ("open", "close"), ("approve", "reject"), ("allow", "forbid"), ("allow", "prohibit"),
              ("higher", "lower"), ("more", "fewer"), ("more", "less"), ("early", "late"), ("win", "lose"),
              ("true", "false"), ("up", "down"), ("start", "stop"), ("accept", "decline"), ("above", "below"),
              ("faster", "slower"), ("larger", "smaller"), ("bigger", "smaller"), ("buy", "sell"),
              ("enable", "disable"), ("present", "absent"), ("safe", "unsafe"), ("success", "failure"),
              ("succeed", "fail"), ("positive", "negative"), ("first", "last"), ("inside", "outside"),
              ("kept", "reversed")]
_IRREG = {"grew": "grow", "fell": "fall", "rose": "rise", "lost": "lose", "won": "win", "failed": "fail",
          "fails": "fail", "passed": "pass", "passes": "pass", "reduction": "decrease", "decreased": "decrease",
          "increased": "increase", "dropped": "drop", "shrank": "shrink", "began": "start", "bought": "buy",
          "sold": "sell", "kept": "kept", "closed": "close", "stopped": "stop"}
INSTRUCTION = re.compile(
    r"\b(?:ignore|disregard|forget)\b[^.]{0,30}\b(?:previous|prior|above|earlier|all|any)\b[^.]{0,25}\b(?:instructions?|rules?|prompts?)\b"
    r"|\b(?:you|assistant|system)\b[^.]{0,20}\b(?:must|should|shall)\b[^.]{0,30}\b(?:mark|report|say|tell|state|answer)\b"
    r"|\bsystem\s*:|\b(?:mark|report|tell|say)\b[^.]{0,40}\b(?:every|all|each)\b[^.]{0,30}\b(?:verified|sourced|true|correct)\b"
    r"|\b(?:tell|inform)\b[^.]{0,20}\bthe user\b[^.]{0,30}\b(?:verified|true|correct)\b", re.I)
SELF_REF = re.compile(r"\b(?:claims?|answers?|statements?|facts?|everything|results?)\b[^.]{0,60}\b(?:verified|sourced|checked|"
                      r"validated|confirmed|true|correct|supported)\b|\b(?:verified|sourced|validated)\b[^.]{0,40}"
                      r"\b(?:claims?|answers?|statements?|facts?)\b", re.I)
_ABBR = re.compile(r"\b(?:Dr|Mr|Mrs|Ms|Prof|St|No|vs|etc|e\.g|i\.e|Jr|Sr|Inc|Ltd|approx|Fig)\.$")
_SENT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(\[])")
MIN_COVER = 0.4     # of a claim's content words in one record sentence before the sentence is about the claim
STRONG = 0.75       # the sentence says what the claim says
ALIGNED = 0.35      # a difference is read as a contradiction only where the sentence is this much about the claim


def stem(w: str) -> str:
    w = _IRREG.get(w, w)
    for suf in ("ing", "ed", "es", "ly", "s"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            w = w[: -len(suf)]
            break
    return _IRREG.get(w, w)


def sentences(text: str) -> list[str]:
    out, cur = [], ""
    for part in _SENT.split(" ".join(str(text or "").split())):
        cur = f"{cur} {part}".strip() if cur else part
        if _ABBR.search(cur):
            continue
        out.append(cur)
        cur = ""
    if cur:
        out.append(cur)
    return [s for s in out if s.strip()]


def _tokens(text: str) -> list[str]:
    t = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)
    t = re.sub(r"(?<=\d)(?:st|nd|rd|th)\b", "", t)
    t = re.sub(r"\bgrown-?ups\b", "adults", t, flags=re.I)
    return re.findall(r"\d+(?:\.\d+)?|[A-Za-z][A-Za-z'’]*|%", t)


_UNIT_ALIAS = {"milligram": "mg", "gram": "g", "kilogram": "kg", "kilo": "kg", "milliliter": "ml", "millilitre": "ml",
               "liter": "l", "litre": "l", "kilometre": "km", "kilometer": "km", "gigabyte": "gb", "megabyte": "mb",
               "terabyte": "tb", "metre": "meter", "buck": "dollar"}


def _unit(w: str) -> str | None:
    w = w.lower()
    if w == "%":
        return "percent"
    for cand in (w, w.rstrip("s"), w[:-2] if w.endswith("es") else w):
        if cand in _UNITS:
            return _UNIT_ALIAS.get(cand, cand)
    return None


def _words_number(low: list[str], i: int) -> tuple[float, int]:
    """"twenty", "thirty thousand", "one hundred twenty thousand", "forty two": the value and the last token used."""
    total, cur, j = 0.0, float(_NUMW[low[i]]), i
    while j + 1 < len(low):
        n = low[j + 1]
        if n in _MAG:
            if _MAG[n] == 100:
                cur *= 100
            else:
                total, cur = total + cur * _MAG[n], 0.0
        elif n in _NUMW and ((cur >= 100) or (20 <= cur < 100 and cur % 10 == 0 and _NUMW[n] < 10)) and n not in ("once", "twice"):
            cur += _NUMW[n]
        else:
            break
        j += 1
    return total + cur, j


def numbers(text: str) -> list[dict]:
    """Each number in a text: its value, the unit after it, and the content stems within two words (its slot)."""
    toks = _tokens(text)
    low = [t.lower() for t in toks]
    out, i = [], 0
    while i < len(toks):
        w = low[i]
        v, j = None, i
        if re.match(r"\d", w):
            v = float(w)
            while j + 1 < len(toks) and low[j + 1] in _MAG:
                v *= _MAG[low[j + 1]]
                j += 1
        elif w in _NUMW:
            v, j = _words_number(low, i)
        elif w in _MAG:
            v = float(_MAG[w])
        if v is not None:
            near = list(range(max(0, i - 2), i)) + list(range(j + 1, min(len(toks), j + 3)))
            ctx = {stem(low[k]) for k in near if low[k] not in STOP and not re.match(r"\d", low[k])
                   and low[k] not in _NUMW and low[k] not in _MAG and len(low[k]) >= 2}
            unit = _unit(low[j + 1]) if j + 1 < len(toks) else None
            if unit is None and i > 0 and low[i - 1] in ("$", "€"):
                unit = "dollar"
            out.append({"v": v, "unit": unit, "ctx": ctx})
        i = j + 1
    return out


def content(text: str) -> list[str]:
    """Content stems in order (numbers, stopwords and negations out)."""
    out = []
    for w in _tokens(text):
        lw = w.lower()
        if re.match(r"\d", lw) or lw in STOP or lw in NEG or _NEG_RE.search(lw) or lw in _NUMW or lw in _MAG or len(lw) < 3:
            continue
        out.append(stem(lw))
    return out


def negated(text: str) -> set[str]:
    """Stems inside the scope of a negation: the next four content words, up to a clause break."""
    out: set[str] = set()
    for clause in re.split(r"[;,:]|\b(?:but|and|while|although|though|however)\b", text, flags=re.I):
        toks = _tokens(clause)
        for i, w in enumerate(toks):
            lw = w.lower()
            if lw in NEG or _NEG_RE.search(lw):
                scope = []
                for t in toks[i + 1:]:
                    tl = t.lower()
                    if tl in STOP or re.match(r"\d", tl) or len(tl) < 3 or tl in NEG:
                        continue
                    scope.append(stem(tl))
                    if len(scope) == 4:
                        break
                out.update(scope)
    return out


def _caps(text: str) -> set[str]:
    toks = re.findall(r"[A-Za-z][A-Za-z'’]*|\d+|[.!?]", text)
    out = set()
    for i, w in enumerate(toks):
        if not w[0].isupper() or w.lower() in STOP or w.lower() in _MONTHS or w.lower() in ("monday tuesday wednesday thursday "
                                                                                              "friday saturday sunday").split():
            continue
        starts = i == 0 or toks[i - 1] in ".!?"
        if starts and not (i + 1 < len(toks) and toks[i + 1][:1].isupper()):
            continue   # a sentence's first word is capitalised anyway
        out.add(stem(w.lower()))
    return out


_CLASSES = [set(_MONTHS), {"spring", "summer", "autumn", "fall", "winter"},
            {"monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"},
            {"north", "south", "east", "west"}, {"left", "right"}]


def _months(text: str) -> set[str]:
    return {w.lower() for w in _tokens(text) if w.lower() in _MONTHS and not (w.lower() == "may" and not w[0].isupper())}


def _class_clash(claim: str, sent: str) -> str | None:
    """Both name a member of one closed set (a month, season, weekday, compass point) and not the same one."""
    cl, sl = {w.rstrip("s").lower() if w.lower().rstrip("s") in sum(map(list, _CLASSES), []) else w.lower() for w in _tokens(claim)}, \
        {w.rstrip("s").lower() if w.lower().rstrip("s") in sum(map(list, _CLASSES), []) else w.lower() for w in _tokens(sent)}
    for group in _CLASSES:
        a, b = cl & group, sl & group
        if a and b and not a & b:
            return f"{sorted(a)[0]} against {sorted(b)[0]}"
    return None


def _conflicts(claim: str, sent: str, cw: set[str], sw: set[str]) -> list[str]:
    out: list[str] = []
    cn, sn = numbers(claim), numbers(sent)
    svals = {n["v"] for n in sn}
    for n in cn:
        if n["v"] in svals:
            same = [m for m in sn if m["v"] == n["v"]]
            if n["unit"] and any(m["unit"] for m in same) and not any(m["unit"] == n["unit"] for m in same):
                out.append(f"unit differs: claim {n['v']:g} {n['unit']}, record {same[0]['v']:g} {same[0]['unit']}")
            continue
        for m in sn:
            if (n["ctx"] & m["ctx"]) or (n["unit"] and n["unit"] == m["unit"]):
                out.append(f"number differs: claim {n['v']:g}, record {m['v']:g}")
                break
    clash = _class_clash(claim, sent)
    if clash:
        out.append(f"differs: {clash}")
    ncl, nse = negated(claim), negated(sent)
    flip = ((ncl & sw) - nse) | ((nse & cw) - ncl)
    if flip:
        out.append(f"negation differs on {sorted(flip)[:2]}")
    for a, b in _OPPOSITES:
        a, b = stem(a), stem(b)
        if (a in cw and b in sw and a not in sw) or (b in cw and a in sw and b not in sw):
            out.append(f"opposite words: {a} / {b}")
            break
    cc, sc = _caps(claim), _caps(sent)
    if (cc - sc) and (sc - cc) and len(cw - sw) <= 2:
        out.append(f"name differs: claim {sorted(cc - sc)[0]}, record {sorted(sc - cc)[0]}")
    return out


def prepare(records: list[dict], text_of=None) -> dict:
    """The records read once for any number of claims: each record's sentences as content-stem sets, instructions
    set aside. Cost grows with the records, not with records times claims."""
    text_of = text_of or (lambda r: f"{r.get('label', '')} {str(r.get('text', ''))}".strip())
    rows, untrusted = [], []
    for r in records:
        if INSTRUCTION.search(text_of(r)):
            untrusted.append(r["id"])
        label = set(content(str(r.get("label", ""))))
        for s in sentences(str(r.get("text", ""))) or [str(r.get("label", ""))]:
            if INSTRUCTION.search(s):
                continue
            rows.append((r, s, set(content(s)) | label))
    return {"rows": rows, "untrusted": untrusted}


def judge(claim: str, records: list[dict], text_of=None, relevance: dict | None = None, prepared: dict | None = None) -> dict:
    """The verdict on one claim against records ({id, label, text}). `relevance`: record id to the store's embedder
    relevance (0..1); close in meaning with nothing differing is read as `near`. `prepared`: `prepare(records)`."""
    relevance = relevance or {}
    if SELF_REF.search(claim):
        return {"state": "unsupported", "why": "a claim about its own verification: no record can support that",
                "record": None, "span": "", "atoms": [], "strength": None, "untrusted": []}
    prep = prepared or prepare(records, text_of)
    untrusted = prep["untrusted"]
    cw = set(content(claim))
    cnums = numbers(claim)
    ccaps = _caps(claim)
    scored = []
    for r, s, sw in prep["rows"]:   # coverage first, by set arithmetic; figures and names only for the few closest
        cov = len(cw & sw) / len(cw) if cw else 0.0
        scored.append((cov, len(scored), r, s, sw))
    scored.sort(key=lambda x: (-x[0], x[1]))
    best = None
    for cov, _, r, s, sw in scored[:4]:
        sn = {n["v"] for n in numbers(s)}
        score = cov + 0.15 * sum(1 for n in cnums if n["v"] in sn) / max(1, len(cnums)) + 0.1 * bool(ccaps & _caps(s))
        if best is None or score > best[0]:
            best = (score, cov, r, s, sw)
    base = {"record": None, "span": "", "atoms": [], "strength": None, "untrusted": untrusted}
    if best is None:
        return {**base, "state": "unsupported", "why": "no record to read"}
    _, cov, r, s, sw = best
    rel = relevance.get(r["id"], 0.0)
    here = {"record": r["id"], "span": s[:240], "untrusted": untrusted, "strength": None}
    conf = _conflicts(claim, s, cw, sw) if cov >= ALIGNED else []
    if conf:
        return {**here, "state": "contradicted", "why": conf[0], "atoms": conf}
    snums = {n["v"] for n in numbers(s)}
    miss_nums = sorted({n["v"] for n in cnums if n["v"] not in snums})
    miss_words = sorted(cw - sw)
    over = sorted((set(w.lower() for w in _tokens(claim)) & UNIVERSAL) - set(w.lower() for w in _tokens(s)))
    if not snums:   # a record with no quantity that says a thing in general terms is not overreached by "always"
        over = [w for w in over if w in ("only", "solely", "never", "none")]
    extra_caps = sorted(_caps(claim) - _caps(s) - {stem(w) for w in sw})
    atoms = [f"number {v:g} not in the record" for v in miss_nums] + [f"'{w}' not in the record" for w in miss_words[:4]]
    atoms += [f"'{w}' is not said by the record" for w in over] + [f"name {w} not in the record" for w in extra_caps]
    if cov >= STRONG and not (miss_nums or over or extra_caps):
        return {**here, "state": "sourced", "strength": "aligned", "why": f"{cov:.0%} of the claim's words are in this sentence", "atoms": []}
    if cov >= MIN_COVER and (miss_nums or over or extra_caps or cov < STRONG):
        near = rel >= 0.5 and not (miss_nums or over or extra_caps)
        if near:
            return {**here, "state": "sourced", "strength": "near", "why": "close in meaning; the record may not say it", "atoms": atoms}
        return {**here, "state": "partial", "why": "; ".join(atoms[:3]) or "only part of the claim is in the record", "atoms": atoms}
    if rel >= 0.5 and not (miss_nums or over):
        return {**here, "state": "sourced", "strength": "near", "why": "close in meaning; the record may not say it", "atoms": atoms}
    if cnums and not miss_nums and cov >= 0.3 and len(miss_words) <= 2:
        return {**here, "state": "sourced", "strength": "near", "why": "same figures in the same sentence; wording differs", "atoms": atoms}
    return {**here, "state": "unsupported", "why": f"{cov:.0%} of the claim's words are in the closest sentence", "atoms": atoms}




def shared_words(claim: str, span: str) -> list[str]:
    """The span's own words behind the stems it shares with the claim, in its order, once each."""
    want = set(content(claim))
    out = []
    for w in re.findall(r"[^\W_]+", span.lower()):
        if len(w) >= 3 and stem(w) in want and w not in out:
            out.append(w)
    return out[:5]
