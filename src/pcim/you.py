"""The living model of you, measured on you: what you know, what you think you know, what you have yet to discover,
and whether you are getting better on your own.

MAYANK's bet is a question about the person, not the AI: does working with it raise the rate at which you can do
things yourself? This module answers it only from what the store already records, never from the AI's own success:

    attempts      growth.py's log, each assisted or not; BKT mastery moves on unassisted attempts only
    self-checks   beliefs.py: how sure you said you were before an unassisted check, kept beside its result
    review        spacing.py (FSRS-4.5's published defaults): when a skill is due for another unassisted check
    goals         assist.py: the kinds of task you said you want to get better at

Three groups, each a statement about recorded attempts with its counts, never a judgement of intelligence:

    know            mastery of at least KNOW_MASTERY (BKT) on at least MIN unassisted attempts, the last one right
    think you know  you do better with help than alone (growth's dependency gap: 0.25 or more on 3 or more each), or
                    you said you were surer than you turned out to be (self-checks: confidence minus accuracy of
                    OVERSURE or more, on MIN or more)
    yet to discover skills you have only ever done with help

and the question itself: are you getting better on your own? Your unassisted attempts, the first half against the
second half (growth's trend rule, a change of 0.2 either way), each with its Wilson interval; until there are
enough, it says how many more. `write_check` asks a routed model for one practice question and its reference answer;
it is sent the skill's name and nothing else of yours, and the person marks their own answer.
"""

from __future__ import annotations

import json
import re

from . import beliefs, growth
from .adapters.base import RenderedPrompt

KNOW_MASTERY = 0.85
MIN = 3            # unassisted attempts (or self-checks) before a skill is placed in a group
OVERSURE = 0.2     # mean stated confidence minus accuracy that counts as surer than the results
MIXED_BELOW = 0.5  # under this share of the attempts on skills both halves practised, the halves did different work

CHECK_SYSTEM = ("You write one practice question that tests a single skill, for a person checking whether they can "
                "do it on their own, without help. The question must be answerable in a few lines without tools and "
                "must not contain hints. Then write a short reference answer. Reply with a JSON object only: "
                '{"question": "...", "answer": "..."}')
_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$")


def _rate(k: int, n: int) -> dict:
    return {"n": n, "correct": k, "rate": round(k / n, 3) if n else None, "ci95": growth.wilson(k, n)}


def _trend(unassisted: list[dict]) -> dict:
    """First half against second half of the unassisted attempts, as growth.independence_report reads one skill."""
    n = len(unassisted)
    need = 2 * growth.MIN_EVIDENCE
    if n < need:
        return {"direction": "not enough evidence", "n": n, "needs": need}
    half = n // 2
    a, b = unassisted[:half], unassisted[half:]
    early = _rate(sum(x["correct"] for x in a), len(a))
    late = _rate(sum(x["correct"] for x in b), len(b))
    direction = growth.trend_direction(early["correct"], early["n"], late["correct"], late["n"])
    return {"direction": direction, "n": n, "early": early, "late": late, "mix": _mix(a, b)}


def _mix(a: list[dict], b: list[dict]) -> dict:
    """What each half practised, and the share of all the attempts that were on skills both halves practised: a
    change in what was practised can move the overall share right without any one skill getting better."""
    from collections import Counter
    ea, la = Counter(x["skill"] for x in a), Counter(x["skill"] for x in b)
    both = set(ea) & set(la)
    same = (sum(ea[s] for s in both) + sum(la[s] for s in both)) / ((len(a) + len(b)) or 1)
    return {"early": dict(ea.most_common()), "late": dict(la.most_common()), "same_skills": round(same, 3)}


def model(ci, uid: str, now=None) -> dict:
    """The model of you, from recorded attempts and self-checks only. Read-only."""
    import datetime as dt
    now = now or dt.datetime.now(dt.timezone.utc)
    skills = ci.store.list_skills(uid)
    attempts = ci.attempts(uid)
    rep = growth.independence_report(skills, attempts, now)
    cal = beliefs.selfcheck_calibration(ci, uid)
    sure = {s["skill"]: s for s in cal.get("skills", [])}
    know, think, discover, review = [], [], [], []
    for name, r in rep["skills"].items():
        u, h, m = r["unassisted"], r["assisted"], r["mastery"]
        un = sorted((a for a in attempts if a["skill"] == name and not a["assisted"]), key=lambda a: a["ts"])
        if m and m["p_mastery"] >= KNOW_MASTERY and u["n"] >= MIN and un and un[-1]["correct"]:
            know.append({"skill": name, "mastery": m["p_mastery"], "alone": u,
                         "evidence": f"alone {u['correct']}/{u['n']}, mastery {m['p_mastery']:.2f}"})
        if "dependency_gap" in r["flags"]:
            think.append({"skill": name, "why": "help", "evidence": r["evidence"]["dependency_gap"]})
        s = sure.get(name)
        if s and s["n"] >= MIN and s["over"] is not None and s["over"] >= OVERSURE:
            think.append({"skill": name, "why": "sure",
                          "evidence": (f"you said {s['mean_confidence']:.0%} sure on average, right "
                                       f"{s['accuracy']:.0%} of {s['n']} checks")})
        if u["n"] == 0 and h["n"] > 0:
            discover.append({"skill": name, "evidence": f"{h['n']} with help, never alone"})
        if "due_for_review" in r["flags"]:
            review.append({"skill": name, "evidence": r["evidence"]["due_for_review"]})
    alone = sorted((a for a in attempts if not a["assisted"]), key=lambda a: a["ts"])
    nxt = ci.next_challenge(uid)
    goals = sorted(ci._assist(uid).growth_tasks)
    return {"know": sorted(know, key=lambda x: -x["mastery"]), "think": think, "discover": discover, "review": review,
            "trend": _trend(alone), "alone": _rate(sum(a["correct"] for a in alone), len(alone)),
            "with_help": rep["overall"]["assisted"], "skills": len(rep["skills"]), "goals": goals,
            "next": ({"skill": nxt, "p_correct": round(growth.BKT(**skills[nxt]).p_correct(), 2)}
                     if nxt and nxt in skills else None),
            "calibration": {k: cal.get(k) for k in ("n", "accuracy", "mean_confidence", "over", "reading")},
            "basis": ("Only what you did without help moves these: attempts marked unassisted, and self-checks you "
                      "marked yourself. It describes these skills, not intelligence or ability in general.")}


def headline(m: dict) -> str:
    """One line answering the question: are you getting better on your own?"""
    t = m["trend"]
    if t["direction"] == "not enough evidence":
        more = t["needs"] - t["n"]
        return (f"Not enough evidence yet: {t['n']} attempt{'s' if t['n'] != 1 else ''} on your own, "
                f"{more} more before MAYANK compares your first half with your second.")
    e, late = t["early"], t["late"]
    verb = {"improving": "getting better on your own", "declining": "doing worse on your own",
            "flat": "about the same on your own"}[t["direction"]]
    line = (f"You are {verb}: right {late['correct']}/{late['n']} alone lately, against "
            f"{e['correct']}/{e['n']} at first ({t['n']} attempts without help).")
    mix = t.get("mix") or {}
    if mix and mix["same_skills"] < MIXED_BELOW:
        first, last = next(iter(mix["early"]), "?"), next(iter(mix["late"]), "?")
        line += (f" Mostly different skills in each half (at first mostly {first}, lately mostly {last}), so this "
                 "compares different work, not one skill over time.")
    return line


def render(m: dict) -> str:
    """The model of you as plain text (`mayank you`)."""
    out = ["W H A T   Y O U   K N O W", "", headline(m), ""]
    groups = (("Know", m["know"], "nothing yet with enough evidence"),
              ("Think you know", m["think"], "nothing the evidence disputes"),
              ("Yet to discover", m["discover"], "nothing you have only done with help"),
              ("Check again", m["review"], "nothing due"))
    for title, rows, empty in groups:
        out.append(f"{title}:")
        out += [f"  {r['skill']}: {r['evidence']}" for r in rows] or [f"  {empty}"]
        out.append("")
    if m["goals"]:
        out.append("You said you want to get better at: " + ", ".join(m["goals"]))
    if m["next"]:
        out.append(f"Next on your own: {m['next']['skill']} (predicted {m['next']['p_correct']:.0%} right): /try in mayank")
    else:
        out.append("No skills yet: /try SKILL in mayank checks one on your own, or ci practice SKILL right|wrong")
    out += ["", m["basis"]]
    return "\n".join(out)


def write_check(ci, uid: str, skill: str, pinned: str | None = None) -> dict:
    """One practice question for `skill` and its reference answer, from a routed model (a pinned one too goes through
    routing, so consent is checked when the question is written). The model is sent the skill's name only: no record,
    no note, no profile. {"question", "answer", "model"}; raises ValueError when no usable
    question came back (the person can still check themselves on something of their own and mark it)."""
    from .sovereignty.content import assert_safe_payload
    skill = " ".join(str(skill).split())[:120]
    if not skill:
        raise ValueError("name a skill")
    # a pin is resolved through routing here, at the moment of use, like any request: a grant revoked or expired
    # since the pin was set, or a pinned model now unavailable, stops it before any call, with no other model instead
    plan = ci.route(uid, f"Write one practice question with a short reference answer for: {skill}", pinned=pinned)
    if plan.chosen is None:
        raise ValueError(plan.refused or "no model you have authorised can write a question")
    provider, model = plan.chosen.entry.provider, plan.chosen.entry.model
    prompt = RenderedPrompt(CHECK_SYSTEM, f"Skill: {skill}")
    assert_safe_payload(prompt)
    resp = ci._adapter(provider, model or None).generate(prompt)
    ci.audit.append(uid, "growth.check_written", skill_tag=ci._tag(uid, skill), provider=provider,
                    cost_usd=resp.cost_usd)
    try:
        d = json.loads(_FENCE.sub("", (resp.text or "").strip()))
    except (json.JSONDecodeError, TypeError):
        d = None
    if not isinstance(d, dict) or not str(d.get("question") or "").strip() or not str(d.get("answer") or "").strip():
        raise ValueError("the model did not write a usable question")
    return {"question": str(d["question"]).strip()[:1500], "answer": str(d["answer"]).strip()[:2000],
            "model": resp.model or f"{provider}:{model}", "cost_usd": resp.cost_usd}


def mark(ci, uid: str, skill: str, correct: bool, confidence) -> dict:
    """The person's own mark of a check done alone, with how sure they said they were before it: recorded as
    beliefs.record_selfcheck records it (an unassisted attempt, so mastery and review dates move). Returns the
    record with mastery before and after."""
    skill = " ".join(str(skill).split())
    before = ci.store.list_skills(uid).get(skill)
    r = beliefs.record_selfcheck(ci, uid, skill, bool(correct), confidence)
    return r | {"mastery_before": round(before["p_mastery"], 3) if before else None,
                "mastery_after": round(r["p_mastery"], 3)}
