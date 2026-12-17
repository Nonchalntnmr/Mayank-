"""Third Eye for an answer: each claim, what it rests on, and how that was found.

A claim's state says how it was checked, and the words are kept apart on purpose:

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

STATES = ("pending", "sourced", "unsupported", "agreed", "disputed", "contested", "computed")
MAX_CLAIMS = 12
MIN_WORDS = 5
SUPPORT = 0.5   # half way up the embedder's relevance band: the same bar as "about" in MAYANK's search

_SENT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(\[])")
_MD = re.compile(r"(\*\*|__|`|\*|_|~~)")


def _plain(s: str) -> str:
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
    return " ".join(_MD.sub("", s).split())


def split_claims(text: str) -> list[str]:
    """Declarative sentences of an answer that say something checkable. Code, tables, headings and
    questions are not claims. At most MAX_CLAIMS, in the answer's order."""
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
        for s in _SENT.split(line):
            s = _plain(s).strip()
            if len(s.split()) < MIN_WORDS or s.endswith("?") or s.endswith(":"):
                continue
            if s not in out:
                out.append(s)
    return out[:MAX_CLAIMS]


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
    """Each claim against the records that were sent with the question. A record supports a claim when
    it is close in meaning (relevance at or above SUPPORT) or shares two or more subject words with it."""
    from ..mayank import content_words, _text_of
    if not claims:
        return []
    lo, hi = _band(ci)
    rv = None
    if records:
        rv = np.asarray(ci.embedder.embed([_text_of(r) for r in records]), dtype=np.float32)
    cv = np.asarray(ci.embedder.embed(claims), dtype=np.float32)
    out = []
    for i, c in enumerate(claims):
        cw = content_words(c)
        support = []
        if rv is not None:
            sims = rv @ cv[i]
            for r, s in zip(records, sims):
                rel = (float(s) - lo) / (hi - lo) if hi > lo else 0.0
                shared = cw & content_words(_text_of(r))
                if rel >= SUPPORT or len(shared) >= 2:
                    support.append({"id": r["id"], "kind": r.get("kind"), "label": r.get("label", "")[:160],
                                    "similarity": round(float(s), 3), "band": [round(lo, 3), round(hi, 3)],
                                    "relevance": round(max(0.0, min(1.0, rel)), 3),
                                    "shared": _words(_text_of(r), shared)[:5],
                                    "conflict": bool((r.get("meta") or {}).get("conflict"))})
        support.sort(key=lambda x: -x["similarity"])
        state = "sourced" if support else "unsupported"
        if any(s["conflict"] for s in support):
            state = "contested"
        out.append({"i": i, "text": c, "state": state, "evidence": support[:4],
                    "method": ("your records, by the store's embedder "
                               f"({getattr(ci.embedder, 'name', type(ci.embedder).__name__)}) and shared subject words")
                    if support else "no record of yours was close to it",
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
    if not isinstance(verdicts, list):
        return []
    changed = []
    by_n = {int(v.get("n", 0)): v for v in verdicts if isinstance(v, dict) and str(v.get("n", "")).isdigit()}
    for c in claims:
        v = by_n.get(c["i"] + 1)
        if v is None:
            continue
        if v.get("dispute"):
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
