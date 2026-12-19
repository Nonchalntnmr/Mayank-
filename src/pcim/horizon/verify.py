"""Third Eye for an answer: each claim, what it rests on, and how that was found.

A claim's state says how it was checked, and the words are kept apart on purpose:

    contradicted  the closest record sentence is about the same thing and differs in a number, date, name, negation or
                  an opposite word (claimcheck.py). Not called false: your records say something else, and the
                  difference is named.
    partial       part of the claim is in a record; the rest is not, and what is missing is named.
    sourced       it rests on a record of yours: one of the records sent with the question is close to the claim
                  in meaning (the store's embedder, its calibrated relevance band) or shares two or more of the
                  words that carry its subject. Close in meaning is not the same as saying it: the record is named
                  so it can be opened and read. Shown as "near your records".
    unsupported   no record of yours supports it. It is the model's own statement. Not wrong: unchecked.
    agreed        a second, different model was asked and did not dispute it. Agreement is not evidence:
                  two models can share a mistake, so this never reads as "verified".
    disputed      the second model disputed it, and said why; its words are kept as a correction beside
                  the claim, never written over it.
    contested     a record that supports it is itself contested: ALTER detected a contradiction between it
                  and another memory. Both sides are shown.
    computed      MAYANK's kernel computed it here and checked it a second, independent way (for example, recomputed
                  with exact fractions); no model was asked. This is the one state backed by an independent method.

No claim is called true. `sourced` means "your records say so", with the record named.
"""
from __future__ import annotations

import json
import re

import numpy as np

STATES = ("pending", "sourced", "unsupported", "agreed", "disputed", "contested", "computed", "contradicted", "partial")
MAX_CLAIMS = 12
MIN_WORDS = 5
SUPPORT = 0.5   # half way up the embedder's relevance band: the same bar as "about" in MAYANK's search

_SENT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(\[])")
_MD = re.compile(r"(\*\*|__|`|\*|_|~~)")


def _plain(s: str) -> str:
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
    return " ".join(_MD.sub("", s).split())


_ABBR = re.compile(r"\b(?:Dr|Mr|Mrs|Ms|Prof|St|No|vs|etc|e\.g|i\.e|Jr|Sr|Inc|Ltd|approx|Fig|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec|Mt|Co|Corp|Gen|Sen|Rep|Gov|Capt|Lt|Col|Sgt|Rev|Hon|[A-Z])\.$")
_JOIN = re.compile(r";\s+|,\s+(?:but|and|while|whereas)\s+|\s+and\s+(?=(?:the|it|he|she|they|we|this|that|[A-Z][a-z]+\s+[a-z]+s?\b))")
_FILLER = re.compile(r"^(?:sure|ok|okay|yes|no|thanks|thank you|hope|i hope|let me|here|great|certainly|of course)\b", re.I)
_STOPS = set("the a an and or of to in on for with by at from is are be was were it this that these those".split())


def _sentences(line: str) -> list[str]:
    out, cur = [], ""
    for part in _SENT.split(line):
        cur = f"{cur} {part}".strip() if cur else part
        if _ABBR.search(cur):   # "Dr. Weiss" is not two sentences
            continue
        out.append(cur)
        cur = ""
    return out + ([cur] if cur else [])


def _worth(s: str) -> bool:
    """Five words, or three or four that carry a figure, a name or two content words: "The bridge passed." is a claim."""
    n = len(s.split())
    if n >= MIN_WORDS:
        return True
    if n < 3 or _FILLER.match(s):
        return False
    body = s.split()
    return bool(re.search(r"\d", s) or any(w[:1].isupper() for w in body[1:])
                or sum(1 for w in body if w.lower().strip(".,") not in _STOPS) >= 2)


def split_claims(text: str) -> list[str]:
    """Declarative sentences of an answer that say something checkable, a sentence of two clauses split into its
    two claims. Code, tables, headings and questions are not claims. At most MAX_CLAIMS, in the answer's order."""
    out, fence = [], False
    for raw in str(text or "").splitlines():
        line = raw.strip()
        if line.startswith("```"):
            fence = not fence
            continue
        if fence or not line or line.startswith(("#", "|", ">", "$$")):
            continue
        line = re.sub(r"^([-*+]|\d+[.)])\s+", "", line)
        line = re.sub(r"^\[\d+\]\s*", "", line)
        for s in _sentences(line):
            s = _plain(s).strip()
            pieces, last = [], 0
            for m in _JOIN.finditer(s):   # only where both sides are whole statements of four words or more
                left, right = s[last:m.start()], s[m.end():]
                if len(left.split()) >= 4 and len(right.rstrip(".!?").split()) >= 4:
                    pieces.append(left)
                    last = m.end()
            pieces.append(s[last:])
            for p in pieces:
                p = p.strip()
                if len(pieces) > 1 and p:   # a clause cut from its sentence stands as one
                    p = p[0].upper() + p[1:]
                    p += "" if p[-1] in ".!?" else "."
                if not _worth(p) or p.endswith("?") or p.endswith(":"):
                    continue
                if p not in out:
                    out.append(p)
                    if len(out) >= MAX_CLAIMS:   # the cap is reached: the rest of a long text is never read
                        return out
    return out


def _words(text: str, stems: set) -> list[str]:
    """The record's own words behind shared stems ("canopy", "during"), in its order, once each."""
    from ..mayank import _stem
    out = []
    for w in re.findall(r"[^\W_]+", str(text).lower()):
        if _stem(w) in stems and w not in out:
            out.append(w)
    return out


def _band(ci) -> tuple[float, float]:
    return tuple(getattr(ci.embedder, "relevance_band", (0.2, 0.8)))  # type: ignore[return-value]


def match(ci, claims: list[str], records: list[dict]) -> list[dict]:
    """Each claim against the records that were sent with the question, read the way claimcheck reads them: the
    closest record sentence, and whether it says the claim, says part of it, or says something different (a number,
    date, name, negation or opposite that differs). A record close in meaning that does not differ is `sourced` with
    strength `near`: close, not saying it. A claim about its own verification, or a record sentence that gives an
    instruction, is never evidence."""
    from ..mayank import _text_of, _vectors_for
    from . import claimcheck
    if not claims:
        return []
    lo, hi = _band(ci)
    rv = None
    if records:
        rv = _vectors_for(ci, [_text_of(r) for r in records])   # once per record text per process
    cv = np.asarray(ci.embedder.embed(claims), dtype=np.float32)
    ename = getattr(ci.embedder, "name", type(ci.embedder).__name__)
    by_id = {r["id"]: k for k, r in enumerate(records)}
    prepared = claimcheck.prepare(records, _text_of)
    out = []
    for i, c in enumerate(claims):
        sims = rv @ cv[i] if rv is not None else []
        rel = {r["id"]: max(0.0, min(1.0, (float(s) - lo) / (hi - lo) if hi > lo else 0.0)) for r, s in zip(records, sims)}
        v = claimcheck.judge(c, records, _text_of, rel, prepared)
        state, support = v["state"], []
        if v["record"] is not None and state != "unsupported":
            r = records[by_id[v["record"]]]
            s = float(sims[by_id[v["record"]]])
            support.append({"id": r["id"], "kind": r.get("kind"), "label": r.get("label", "")[:160],
                            "similarity": round(s, 3), "band": [round(lo, 3), round(hi, 3)],
                            "relevance": round(rel[r["id"]], 3), "shared": claimcheck.shared_words(c, v["span"]),
                            "conflict": bool((r.get("meta") or {}).get("conflict")),
                            "span": v["span"], "strength": v["strength"], "reason": v["why"], "differs": v["atoms"]})
        if state in ("sourced", "partial") and any(e["conflict"] for e in support):
            state = "contested"
        method = ("your records, read sentence by sentence: " + v["why"] + f" (store's embedder {ename})") if support \
            else ("nothing of the claim is in your records: " + v["why"] if v["record"] else
                  (v["why"] if "own verification" in v["why"] else "no record of yours was close to it"))
        if v["untrusted"]:
            method += f"; {len(v['untrusted'])} record(s) held instructions, which are not evidence"
        out.append({"i": i, "text": c, "state": state, "evidence": support, "method": method,
                    "history": [{"state": state, "by": "records"}]})
    return out


CHECK_PROMPT = """You are checking another model's answer, claim by claim. For each numbered claim, say whether you
dispute it. Dispute only what you have a specific reason to think is wrong, and give the reason and the corrected
statement. Answer with JSON only: {{"claims": [{{"n": 1, "dispute": false}}, {{"n": 2, "dispute": true,
"why": "...", "correction": "..."}}]}}

Question: {question}

Claims:
{claims}"""


def check_prompt(question: str, claims: list[dict]) -> str:
    return CHECK_PROMPT.format(question=question[:1500],
                               claims="\n".join(f"{c['i'] + 1}. {c['text']}" for c in claims))


def parse_check(text: str, claims: list[dict], served_by: str) -> list[dict]:
    """Apply a second model's verdicts. Unparseable output changes nothing (and says so)."""
    m = re.search(r"\{.*\}", str(text or ""), re.S)
    try:
        verdicts = json.loads(m.group(0))["claims"] if m else None
    except (ValueError, KeyError, TypeError):
        verdicts = None
    if not isinstance(verdicts, list):   # said on every claim, so a failed check is never mistaken for a quiet one
        for c in claims:
            c["history"].append({"state": c["state"], "by": served_by, "note": "the second model's reply could not be read: unchecked"})
        return []
    changed = []
    by_n = {int(v.get("n", 0)): v for v in verdicts if isinstance(v, dict) and str(v.get("n", "")).isdigit()}
    for c in claims:
        v = by_n.get(c["i"] + 1)
        if v is None:
            c["history"].append({"state": c["state"], "by": served_by, "note": "the second model gave no verdict on this claim"})
            continue
        if v.get("dispute") and c["state"] == "contradicted":   # your records already differ; the second view sits beside it
            c["correction"] = {"by": served_by, "why": str(v.get("why") or "")[:600], "text": str(v.get("correction") or "")[:600]}
        elif v.get("dispute"):
            c["state"] = "disputed"
            c["correction"] = {"by": served_by, "why": str(v.get("why") or "")[:600],
                               "text": str(v.get("correction") or "")[:600]}
        elif c["state"] in ("unsupported", "pending"):
            c["state"] = "agreed"
        c["history"].append({"state": c["state"], "by": served_by})
        c["checked_by"] = served_by
        changed.append(c)
    return changed


def uncertainty(c: dict) -> str:
    """What is known about how sure to be, in words: no number is invented for a claim."""
    s = c["state"]
    if s == "contradicted":
        ev = c["evidence"][0] if c["evidence"] else {}
        return ("a record of yours says something different: " + str(ev.get("reason") or "see the record")
                + ". Open it and read; the claim is not called false, only different from your records")
    if s == "partial":
        ev = c["evidence"][0] if c["evidence"] else {}
        return ("only part of it is in your records (" + str(ev.get("reason") or "the rest is the model's own")
                + "); the part not found is unchecked")
    if s == "sourced" and c["evidence"] and c["evidence"][0].get("strength") == "near":
        return ("close in meaning to a record of yours, which may not say it; read the record. "
                "A paraphrase is not shown as supported")
    if s == "sourced":
        ev = c["evidence"][0] if c["evidence"] else {}
        lo, hi = ev.get("band") or (None, None)
        sim = ev.get("similarity")
        near = f"; the closest at similarity {sim:.2f} (this embedder calls {hi:.2f} and above relevant)" if sim is not None and hi else ""
        return (f"close in meaning to {len(c['evidence'])} record(s) of yours{near}. Close is not the same as saying "
                "it: open a record to read what it says")
    if s == "contested":
        return "a record it rests on contradicts another of your memories; which holds is not settled"
    if s == "agreed":
        return "a second model did not dispute it; that is agreement between models, not evidence"
    if s == "disputed":
        return "a second model disputed it; see its reason and correction"
    if s == "computed":
        return "computed here and checked a second, independent way; no model was asked"
    if s == "unsupported":
        return "nothing of yours supports or contradicts it; it is the model's statement alone"
    return "not checked yet"
