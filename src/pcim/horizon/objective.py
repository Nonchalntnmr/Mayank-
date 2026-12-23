"""Ambition into an objective: what MAYANK does with a sentence that wants something, rather than asks something.

The person says what they want, in their own words. They do not write a prompt, pick a model or plan the steps.
MAYANK hands the sentence to ALTER's intent compiler (intent_compiler.py: one routed model call in plan mode,
validated by code, intent preserved, gated), and the result is an objective the person can read in one look:

    goal          what they want, as the compiler read it
    readings      when the sentence can mean more than one thing: each reading with the model's own rating of it
                  (not a measured probability); the gate
                  asks when the top reading is below 0.6 or within 0.2 of the next (intent divergence)
    outcomes      what they asked to end up with; each says whether MAYANK can do it or it is theirs to do
    done when     the success criteria: the objective is complete only when every outcome is met
    steps         the work, in dependency levels (a level's steps do not depend on each other)
    assumptions   what was assumed without asking (low stakes)
    questions     what MAYANK needs from them before it would act; answered in their words
    status        ready · needs your answer · needs your approval · blocked (a permission the folder lacks)

Nothing runs from here. Approving records the decision; work in a project folder then runs through ALTER's governed
agent (writes and test runs still need approval), as it always has.

`is_ambition` decides which sentences are ambitions. It is plain code, not a model, and it says why, so the routing
is never a mystery: a question (a question mark, or a sentence that opens like one) is answered; a sentence that
says what the person wants, or tells MAYANK to make, build, plan or start something, becomes an objective.
"""
from __future__ import annotations

import re

QUESTION_START = re.compile(
    r"^(what|why|how|when|where|who|whom|whose|which|is|are|was|were|am|do|does|did|can|could|should|would|will|"
    r"shall|may|might|has|have|had|explain|tell me|describe|define|compare|summari[sz]e|list)\b", re.I)
AMBITION_START = re.compile(
    r"^(i\s+(want|wanna|would like|'d like|need|wish|hope|plan|intend|am trying|'m trying|aim)|"
    r"i'd\s+like|help me|let's|lets|we\s+(need|want|should)|my goal|the goal|goal:|"
    r"(please\s+)?(build|make|create|write|draft|design|plan|start|launch|set up|setup|organi[sz]e|prepare|"
    r"develop|ship|grow|get me|find me|research|study for|learn|teach me|turn|migrate|automate|redesign|fix|"
    r"improve|publish|apply|raise|open|run|book|schedule|figure out))\b", re.I)


def is_ambition(text: str) -> tuple[bool, str]:
    """(True, why) when the sentence wants something done; (False, why) when it asks something."""
    t = " ".join(str(text or "").split())
    if not t:
        return False, "nothing was said"
    if t.endswith("?") or QUESTION_START.match(t):
        return False, "a question: answered from your cited memory and notes"
    if AMBITION_START.match(t):
        return True, "an ambition, not a question: MAYANK turns it into an objective first (nothing runs yet)"
    return False, "read as a question (say what you want, or start with /plan, to make it an objective)"


STATUS_WORDS = {"ready": "ready", "needs_answers": "needs your answer", "awaiting_approval": "needs your approval",
                "blocked": "blocked", "approved": "approved", "invalid": "could not be planned"}
BY_WORDS = {"ci": "MAYANK can do it", "ci_with_approval": "MAYANK, with your approval", "you": "yours to do"}


def event(rec: dict) -> dict:
    """The objective as a session event: only what the compiler's record holds."""
    s, g = rec.get("spec") or {}, rec.get("gate") or {}
    steps = []
    level_of = {}
    for n, lvl in enumerate(s.get("levels") or [], 1):
        for sid in lvl:
            level_of[sid] = n
    for st in s.get("steps") or []:
        steps.append({"id": st.get("id"), "text": st.get("action") or "", "kind": st.get("kind"),
                      "after": list(st.get("depends_on") or []), "serves": list(st.get("serves") or []),
                      "level": level_of.get(st.get("id"), 1)})
    return {
        "plan": rec.get("id"), "status": rec.get("status"), "status_words": STATUS_WORDS.get(rec.get("status"), rec.get("status")),
        "error": rec.get("error"), "goal": s.get("goal") or rec.get("text"), "request": rec.get("text"),
        "readings": [{"goal": i.get("goal"), "p": i.get("p")} for i in (s.get("interpretations") or [])],
        "outcomes": [{"id": o.get("id"), "text": o.get("text"), "kind": o.get("kind"), "by": BY_WORDS.get(o.get("by"), o.get("by")),
                      "restored": bool(o.get("restored"))} for o in (s.get("outcomes") or [])],
        "criteria": list(s.get("success_criteria") or []), "steps": steps,
        "assumed": list(g.get("auto_resolved") or []), "questions": list(g.get("questions") or []),
        "reasons": list(g.get("reasons") or []), "yours": list(g.get("yours_to_do") or []),
        "missing": list(s.get("missing_permissions") or []), "unsupported": list(s.get("unsupported") or []),
        "served_by": rec.get("served_by"), "interaction": rec.get("interaction"), "parent": rec.get("parent"),
        # once it runs (plan_exec): each step's observable state, each outcome's, and how far it got
        "state": {k: (v or {}).get("status") for k, v in (rec.get("steps_state") or {}).items()},
        "outcomes_state": {k: (v or {}).get("status") for k, v in (rec.get("outcomes_state") or {}).items()},
        "completion": rec.get("plan_completion"),
        "contract": (rec.get("contract_state") or {}).get("status"),
    }


RUN_WORDS = {"done": "done: every outcome met", "waiting": "waiting for you", "awaiting_you": "your part is left",
             "incomplete": "not finished", "failed": "failed", "halted": "halted (stop-all)", "interrupted": "interrupted",
             "cancelled": "cancelled", "approved": "approved", "running": "working"}


def pending_detail(queue, uid: str, ids) -> list[dict]:
    """Each action the run waits on, as the person needs it to decide: the tool, what it touches, why, and how
    much it would write."""
    out = []
    for tid in ids or []:
        try:
            t = queue.get(uid, tid)
        except KeyError:
            continue
        if t.status != "awaiting_approval":   # it went ahead (autonomy), or was answered: nothing waits on it
            continue
        a = t.args or {}
        content = a.get("content")
        gov = str(t.reason or "")
        level = next((lv for lv in ("high", "medium", "low") if f"{lv} risk:" in gov), None)
        out.append({"id": tid, "tool": t.tool, "target": str(a.get("path") or a.get("command") or a.get("cmd") or "")[:160],
                    "reason": str(a.get("reason") or "")[:240],            # why the agent wants to
                    "asks": gov[:400], "risk": level,                     # why the governor asks, with the risk
                    "lines": (str(content).count("\n") + 1) if isinstance(content, str) else None, "status": t.status})
    return out
