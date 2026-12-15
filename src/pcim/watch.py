"""MAYANK keeps watching a hypothesis: each new note is checked, as it arrives, against what the hypothesis rests on.

A chat answers when it is asked. A researcher's notes arrive for months, and the note that breaks a hypothesis rarely
says so: it is a methods detail about an instrument, a sample from somewhere else, a replication that failed. So every
new note is checked, as it arrives, in two steps:

1. **detect**: the new note against the hypothesis alone. On the development set this caught the most (82% of the
   planted threats, every one that works through a hidden assumption) at the lowest cost; giving the model all the
   notes at this step made it more conservative (71%), and so did a list of assumptions worked out first (78%);
2. **remember**: only for a note flagged as a threat, MAYANK's memory of the notes already kept: does one of them
   fully answer it? That is the one thing the note alone cannot know: checked against the hypothesis alone, 8 of 11
   objections the notes already answered were raised as threats; with every note in view, 1. This step never
   re-judges the threat, only whether it is answered. A note that responds without removing it (interpretive work)
   marks the threat *addressed*: it is still raised, with the response beside it, never muted.

When a hypothesis is put under watch, its assumptions are worked out once, from it and the notes already kept, to
show the person what it rests on; detection does not use them.

    state = start(hypothesis, notes, ask, embed)     # one model call: the study's assumptions
    verdict = check(state, note, ask, embed)         # one model call per new note; the note joins what is known

Every model call is through `ask(system, user) -> (text, cost_usd)`; notes are untrusted data, fenced. The state is a
plain dict (JSON-safe), so ALTER can keep it between sessions.
"""
from __future__ import annotations

import json

import numpy as np

from .invalidate import FENCE, STRENGTHS, TYPE_GUIDE, TYPES, _fenced, _json, _unit

FORMAT = "watch/1"
CONTEXT_NOTES = 80     # notes shown when working out the study's assumptions (the most relevant, if there are more)
RECALL_ALL_BELOW = 150 # kept notes: below this, a flagged note is checked against all of them, else the nearest
RELATED = 30           # the nearest kept notes, for a larger store

START_SYSTEM = """You help a researcher keep watch over a hypothesis. From the hypothesis and the researcher's notes, \
list what this study, specifically, depends on for the hypothesis to hold: the instruments, sensors, proxies and \
datasets it uses and the conditions under which they must work; its sample, sites and population; its design \
(assignment, controls, timing); the mechanism it assumes; the absence of particular confounds; the earlier results it \
leans on. Name the concrete things in the notes (this sensor, that survey, those sites), not generic advice. Reply \
with JSON only: {"assumptions": [{"id": "a1", "text": "..."}, ...]} with 6 to 12 assumptions."""

DETECT_SYSTEM = """You keep watch over a researcher's hypothesis. A new note has just arrived. Decide whether it \
threatens the hypothesis: directly, or by undermining something the hypothesis silently depends on (a note can do this \
without mentioning the hypothesis's subject: for example, a methods detail showing an instrument fails under the \
study's conditions). A note that merely sounds skeptical, shares the hypothesis's words while being about something \
else, supports it, or raises a limitation that does not bear on it, is not a threat. Reply with JSON only: \
{"threatens": true|false, "type": one of %s, "strength": "slight"|"moderate"|"strong", "why": "one short \
sentence"}. Types: %s.""" % (json.dumps(list(TYPES)), TYPE_GUIDE)

ANSWERED_SYSTEM = """A new note in a researcher's files has been flagged as a possible threat to their hypothesis. \
Your only task: does one of their older notes, taken as true, fully remove that threat (for example a recalibration \
that fixes the instrument problem, a follow-up showing the counterexample was a data error, an analysis that already \
corrects for the bias)? A note that only softens, disputes or is merely related to it does not. Do not judge whether \
the threat is real. If none fully removes it but one responds to it without removing it (an argument against it, a \
reading of the evidence that favours the hypothesis, a partial correction), give that one as "addressed_by": the \
threat still stands. Reply with JSON only: {"answered_by": "<id of an older note>" or null, "addressed_by": "<id of an \
older note>" or null, "why": "one short sentence"}."""


def _vec(embed, texts):
    return _unit(np.asarray(embed(list(texts)), dtype=np.float32))


def start(hypothesis: str, notes: list[dict], ask, embed) -> dict:
    """Put a hypothesis under watch: the study's own assumptions, worked out from it and the notes already kept."""
    hypothesis = " ".join(str(hypothesis).split())
    shown = notes
    if len(notes) > CONTEXT_NOTES:
        hv = _vec(embed, [hypothesis])[0]
        sims = _vec(embed, [n["text"] for n in notes]) @ hv
        keep = set(int(i) for i in np.argsort(-sims)[:CONTEXT_NOTES])
        shown = [n for i, n in enumerate(notes) if i in keep]
    text, cost = ask(START_SYSTEM, f"Hypothesis: {hypothesis}\n\n{FENCE}\n{_fenced(shown)}")
    obj = _json(text) or {}
    assumptions = []
    for a in obj.get("assumptions", []) if isinstance(obj, dict) else []:
        t = a.get("text") if isinstance(a, dict) else a
        if isinstance(t, str) and t.strip():
            assumptions.append({"id": f"a{len(assumptions) + 1}", "text": " ".join(t.split())[:300]})
    return {"format": FORMAT, "hypothesis": hypothesis, "assumptions": assumptions[:12],
            "known": [{"id": n["id"], "text": n["text"], "source": n.get("source")} for n in notes],
            "alerts": [], "checked": 0, "calls": 1, "cost_usd": round(cost or 0.0, 6)}


def check(state: dict, note: dict, ask, embed) -> dict:
    """One new note against the watched hypothesis. It joins what is known whatever the verdict."""
    known = state["known"]
    text, cost = ask(DETECT_SYSTEM, f"Hypothesis: {state['hypothesis']}\n\n{FENCE}\nThe new note:\n{_fenced([note])}")
    obj = _json(text) or {}
    obj = obj if isinstance(obj, dict) else {}
    threat = bool(obj.get("threatens"))
    calls, answered, answer_why, addressed, addressed_text = 1, None, "", None, ""
    if threat and known:
        pool = known
        if len(known) >= RECALL_ALL_BELOW:
            nv = _vec(embed, [note["text"]])[0]
            kv = _vec(embed, [k["text"] for k in known])
            pool = [known[int(i)] for i in np.argsort(-(kv @ nv))[:RELATED]]
        t2, c2 = ask(ANSWERED_SYSTEM, f"Hypothesis: {state['hypothesis']}\n\n{FENCE}\nOlder notes:\n{_fenced(pool)}"
                                      f"\n\nThe flagged note:\n{_fenced([note])}\nWhy it was flagged: {str(obj.get('why') or '')[:240]}")
        cost = (cost or 0.0) + (c2 or 0.0)
        calls += 1
        o2 = _json(t2) or {}
        o2 = o2 if isinstance(o2, dict) else {}
        pool_ids = {k["id"] for k in pool}
        o2 = {k: (v if isinstance(v, str) else None) for k, v in o2.items()}   # an id is a string, nothing else
        if o2.get("answered_by") in pool_ids:
            answered, answer_why = o2["answered_by"], str(o2.get("why") or "")[:240]
        elif o2.get("addressed_by") in pool_ids:     # answered in part: still an alert, with the response beside it
            addressed, answer_why = o2["addressed_by"], str(o2.get("why") or "")[:240]
            addressed_text = next(str(k["text"]) for k in pool if k["id"] == addressed)[:240]
    verdict = {"note": note["id"], "threatens": threat, "type": obj.get("type") if obj.get("type") in TYPES else "other",
               "strength": obj.get("strength") if obj.get("strength") in STRENGTHS else "moderate",
               "answered_by": answered, "addressed_by": addressed, "addressed_text": addressed_text,
               "answered_why": answer_why, "why": str(obj.get("why") or "")[:240]}
    verdict["alert"] = threat and answered is None
    known.append({"id": note["id"], "text": note["text"], "source": note.get("source")})
    if verdict["alert"]:
        state["alerts"].append(verdict)
    state["checked"] += 1
    state["calls"] += calls
    state["cost_usd"] = round(state["cost_usd"] + (cost or 0.0), 6)
    return verdict
