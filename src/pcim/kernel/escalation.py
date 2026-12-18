"""Dispute escalation: when two models disagree, ask one arbiter, under a cost cap, instead of only flagging.

`corroborate` (agents.py) asks a second model and compares. On a disagreement this module may make one more call:
to the strongest available arm that has not answered (else the strongest that has, asked again, an independent sample).
The arbiter sees only the question. If it agrees with exactly one of the two answers, that answer is *corroborated by
2 of 3 models* (weaker than verified, and never called verified); otherwise the dispute stands, with the arbiter's
reply kept. Nothing here is evidence of correctness.

Bounds, all checked before the call:
- policy `escalate_disputes` (default True; it only ever runs under --check) and `escalation_usd` (default 0.25, the
  most the run may have spent, arbiter included, when the arbiter is asked; 0 turns escalation off);
- both answers being non-answers ("I can't tell without running a computation") skips it: a third opinion adds nothing;
- an arm with no cost history is allowed only when the cap is at least UNKNOWN_COST_USD (fail closed);
- the Verification agent's call budget is raised by one for this call only, through a copy of its spec.
A single call can still overshoot the cap, as any call can (ctx.ask checks before the call).
"""
from __future__ import annotations

import dataclasses
import re
from types import SimpleNamespace

UNKNOWN_COST_USD = 0.25
DEFAULT_CAP_USD = 0.25
_NONANSWER = re.compile(r"\b(?:can(?:'|’)?t|cannot|can not|unable to|couldn(?:'|’)?t|don(?:'|’)?t know|do not know|"
                        r"not sure|unsure|no way to|without running|won(?:'|’)?t guess)\b", re.I)


def is_non_answer(text: str) -> bool:
    """Says it cannot be told (or says nothing). Two of these agreeing is an abstention, not a claim."""
    t = " ".join((text or "").split())
    return not t or bool(_NONANSWER.search(t))


def strength(key: str) -> int:
    """Tier of an arm by its model name: opus 3, sonnet 2, haiku 1, unknown 0 (routing.PROFILES uses the same order)."""
    k = key.lower()
    return 3 if "opus" in k else 2 if "sonnet" in k else 1 if "haiku" in k else 0


def pick_arbiter(arms: list[str], used: list[str]) -> str | None:
    """The strongest available arm not yet asked; if none, the strongest of those already asked."""
    fresh = [a for a in arms if a not in used]
    pool = fresh or [a for a in arms if a in used]
    return max(pool, key=lambda a: (strength(a), a)) if pool else None


def _estimate(ctx, arm: str) -> float | None:
    s = ctx.store.arm(ctx.arm_context(), arm)
    return float(s["cost"]) if s.get("n") else None


def _stand_in(agent):
    """The agent, with one more model call allowed (only this call goes through it)."""
    b = agent.spec.budget
    return SimpleNamespace(spec=dataclasses.replace(agent.spec, budget=dataclasses.replace(b, model_calls=b.model_calls + 1)))


def _skip(v: dict, why: str) -> dict:
    return {**v, "checks": v["checks"] + [{"name": "escalation skipped", "ok": False, "how": why}],
            "escalation": {"used": False, "why": why}}


def escalate(ctx, agent, question: str, answers: dict, v: dict) -> dict:
    """`answers`: {"first": {"arm", "text"}, "second": {"arm", "text"}}. `v`: the disputed verification. Returns v, with an
    escalation record and, if the arbiter sides with one answer, corroborated instead of disputed."""
    from .agents import agree
    cap = float(ctx.policy.get("escalation_usd", DEFAULT_CAP_USD))
    if not ctx.policy.get("escalate_disputes", True) or cap <= 0:
        return v
    f, s = answers["first"], answers["second"]
    if is_non_answer(f["text"]) and is_non_answer(s["text"]):
        return _skip(v, "both answers say they cannot tell: a third opinion would add nothing")
    arm = pick_arbiter([a.key for a in ctx.arm_views() if a.available], [x for x in (f.get("arm"), s.get("arm")) if x])
    if arm is None:
        return _skip(v, "no model is available to arbitrate")
    est = _estimate(ctx, arm)
    if est is None and cap < UNKNOWN_COST_USD:
        return _skip(v, f"{arm} has no cost history and the cap ${cap:.2f} is below ${UNKNOWN_COST_USD:.2f}")
    if ctx.spent + (est or 0.0) > cap:
        return _skip(v, f"cost cap ${cap:.2f}: ${ctx.spent:.3f} spent, ~${est or 0.0:.3f} more for {arm}")
    before = ctx.spent
    try:
        text, _ = ctx.ask(_stand_in(agent), question + "\n\nAnswer as briefly as you can. Work it out yourself; no earlier answer is shown.", arm)
    except Exception:   # noqa: BLE001 - an arbiter that fails leaves the dispute as it was
        text = None
    cost = round(ctx.spent - before, 6)
    if not text:
        return {**v, "checks": v["checks"] + [{"name": "an arbiter", "ok": False, "how": f"{arm} could not be asked"}],
                "escalation": {"used": True, "arbiter": arm, "sided_with": None, "cost": cost}}
    a1, h1 = agree(f["text"], text, question)
    a2, h2 = agree(s["text"], text, question)
    side = "first" if (a1 and not a2) else "second" if (a2 and not a1) else None
    if side and is_non_answer(f["text"] if side == "first" else s["text"]):
        side = None   # agreeing that nobody can tell is not corroboration of an answer
    gist = " ".join(text.split())[:120]
    rec = {"used": True, "arbiter": arm, "sided_with": side, "cost": cost}
    opinions = [{"arm": arm, "text": text[:400]}]
    if side is None:
        check = {"name": "an arbiter, asked separately, agrees with neither answer", "ok": False,
                 "how": f"{arm}: {gist} ({h1}; {h2})"}
        return {**v, "checks": v["checks"] + [check], "escalation": rec, "second_opinions": opinions}
    check = {"name": f"2 of 3 models agree after escalation ({side} answer)", "ok": True, "how": f"{arm}: {gist}"}
    return {**v, "checks": v["checks"] + [check], "corroborated": True, "disputed": False, "escalation": rec,
            "second_opinions": opinions}
