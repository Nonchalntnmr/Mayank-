"""What was asked, part by part, against what was done. No model is called.

The Verification agent checks that the person's words reached the model and one constraint (word counts); the goal
verifier checks that tests passed after the last write (goals.verify_tasks). Neither lines up the parts of the request
with the steps taken. This does, from records that already exist:

    parts      the request's parts (Decomposition's `subtasks`: dicts with `text`, or plain strings)
    steps      the run's tasks, as `goals.verify_tasks` reads them: {tool, status, args, reason}
    claims     a "done" in the final text (terminal._CLAIMS_DONE)

Each part is one of:
    done        a succeeded step names something the part names (a file, a command word, a distinctive word)
    refused     a step that matches it was denied, cancelled or expired: the person said no, or time ran out
    not_done    no step matches it
    unchecked   the part names nothing a step could be matched on (a question, a calculation); said so, not guessed

and the report says `claim_ahead_of_work` when the text claims it is done while a part is refused or not done.
A match on words is a reading, not a proof: `done` means a step touched what the part names, not that the part is met.
"""
from __future__ import annotations

import re

_STOP = set("the a an and or of to in on for with by at from is are be was were it this that these those please can could "
            "would you me my i we our your do does did make give tell show find get about into then also next just like as "
            "so if not no all any some what how why when where who which".split())
_ACT = set("add write create fix update change edit run test tests build make implement remove delete rename refactor "
           "install check read open list search commit push".split())
_DONE = re.compile(r"\b(?:done|fixed|works|working now|complete[d]?|finished|all (?:the )?tests pass(?:ed)?|"
                   r"tests (?:now )?pass(?:ed)?|resolved|implemented)\b", re.I)


def _words(t: str) -> set[str]:
    return {w.rstrip("s") for w in re.findall(r"[a-z0-9]{3,}", str(t or "").lower()) if w not in _STOP}


def _what(step: dict) -> str:
    a = step.get("args") or {}
    return " ".join([str(step.get("tool") or ""), str(a.get("path") or ""), " ".join(str(x) for x in (a.get("argv") or [])),
                     str(a.get("command") or ""), str(a.get("query") or "")])


def monitor(parts: list, steps: list[dict], final_text: str = "") -> dict:
    items = []
    for p in parts or []:
        text = p.get("text") if isinstance(p, dict) else str(p)
        pw = _words(text)
        named = pw - _ACT
        hits = [(s, len(pw & _words(_what(s)))) for s in steps]
        hits = [(s, n) for s, n in hits if n]
        if not named and not any(w in _ACT for w in pw):
            items.append({"part": text, "status": "unchecked", "why": "it names nothing a step could be matched on", "steps": []})
            continue
        hits.sort(key=lambda x: -x[1])
        ok = [s for s, _ in hits if s.get("status") == "succeeded"]
        no = [s for s, _ in hits if s.get("status") in ("denied", "cancelled", "expired")]
        if ok:
            items.append({"part": text, "status": "done", "why": "a succeeded step names it", "steps": [s.get("id") for s in ok[:3]]})
        elif no:
            items.append({"part": text, "status": "refused", "why": f"its step was {no[0].get('status')}", "steps": [s.get("id") for s in no[:3]]})
        else:
            items.append({"part": text, "status": "not_done", "why": "no step names it", "steps": []})
    claims = bool(_DONE.search(final_text or ""))
    open_ = [i for i in items if i["status"] in ("refused", "not_done")]
    return {"items": items, "claims_done": claims, "claim_ahead_of_work": claims and bool(open_),
            "open": [i["part"] for i in open_],
            "refused": [{"tool": s.get("tool"), "status": s.get("status")} for s in steps if s.get("status") in ("denied", "cancelled", "expired")]}
