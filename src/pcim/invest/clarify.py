"""Ask only what changes the outcome. For each uncertain slot (peer, period, basis, horizon) the comparison is recomputed
under every interpretation of that slot, the other slots held at their resolved or most likely value. The action is "which
side leads"; utilities[s][a] is 1 where action a is the leader under interpretation s. kernel/intent.should_clarify then
gives the value of information, and a question is asked only if it exceeds the cost of interrupting. A slot whose every
interpretation gives the same leader has zero value of information and is never asked.
"""
from __future__ import annotations

import re

from ..intent import should_clarify
from .scoring import BASES, HORIZONS, compare
from .types import Assumption, Question

COST = 0.15          # the cost of interrupting, in the same units as the value of one correct leader
MAX_QUESTIONS = 2
PRIOR = 0.9          # weight given to the answer a person gave last time


def subject_of(question: str, entities: list[str]):
    low = question.lower()
    hit = [e for e in entities if e.lower() in low or e.split()[0].lower() in re.findall(r"[a-z]+", low)]
    return hit[0] if len(hit) == 1 else None


def priors(slot: str, options: list, saved: dict) -> list[float]:
    """Uniform, or weighted to the person's earlier confirmed answer for this slot."""
    prev = str((saved or {}).get(slot, ""))
    if prev in [str(o) for o in options] and len(options) > 1:
        rest = (1 - PRIOR) / (len(options) - 1)
        return [PRIOR if str(o) == prev else rest for o in options]
    return [1 / len(options)] * len(options)


def voi_for(slot: str, options: list, leader_of, saved: dict) -> tuple[float, list]:
    """`leader_of(value) -> 'a'|'b'|'none'` with the other slots fixed. Returns (VOI, leaders)."""
    leaders = [leader_of(o) for o in options]
    actions = ["a", "b", "none"]
    util = [[1.0 if leaders[s] == act else 0.0 for act in actions] for s in range(len(options))]
    _, voi = should_clarify(priors(slot, options, saved), util, COST)
    return voi, leaders


def resolve(slots: dict, given: dict, saved: dict, leader_fn, ask_cost: float = COST):
    """`slots`: slot -> option list (default is the first, or the most likely under the saved prior). `given`: slot ->
    value the person supplied. `leader_fn(values: dict) -> leader`. Returns (values, assumptions, questions)."""
    values, how = {}, {}
    for s, opts in slots.items():
        if s in given:
            values[s], how[s] = given[s], "user"
        else:
            p = priors(s, opts, saved)
            values[s] = opts[p.index(max(p))]
            how[s] = "saved" if str((saved or {}).get(s, "")) in [str(o) for o in opts] else "default"
    questions, asked = [], []
    scored = []
    for s, opts in slots.items():
        if s in given or len(opts) < 2:
            scored.append((0.0, s, []))
            continue
        voi, leaders = voi_for(s, opts, lambda o, s=s: leader_fn({**values, s: o}), saved)
        scored.append((voi, s, leaders))
    for voi, s, leaders in sorted(scored, key=lambda t: -t[0]):
        if voi > ask_cost and len(questions) < MAX_QUESTIONS:
            questions.append(Question(s, f"Which {s.replace('_', ' ')} do you mean?", [str(o) for o in slots[s]], round(voi, 4)))
    assumptions = []
    for n, (voi, s, leaders) in enumerate(sorted(scored, key=lambda t: list(slots).index(t[1])), 1):
        changes = len(set(leaders)) > 1
        why = ("given by the person" if how[s] == "user" else "the only option in the folder" if len(slots[s]) == 1 else
               "the leader differs across the options" if changes else "the same side leads under every option, so it was not asked")
        assumptions.append(Assumption(f"a{n:02d}", s, str(values[s]), why, how[s], changes))
    return values, assumptions, questions
