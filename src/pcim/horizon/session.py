"""The current turn, rebuilt from session events. Both windows use this one reducer (the page has the same
rules in mayank-session.js), so a question asked in the cockpit reads the same in the terminal."""
from __future__ import annotations


OBJ_KEYS = ("plan", "status", "status_words", "error", "goal", "request", "readings", "outcomes", "criteria", "steps",
            "assumed", "questions", "reasons", "yours", "missing", "unsupported", "served_by", "interaction", "parent",
            "seconds", "cost_usd", "state", "outcomes_state", "completion", "contract", "running", "run_status",
            "run_words", "pending", "project")


def blank() -> dict:
    return {"origin": None, "question": "", "words": [], "hits": [], "about": 0, "plan": None, "checks": [],
            "answer": None, "claims": [], "errors": [], "done": False, "seq": 0, "halted": None, "ambition": False,
            "objective": None, "learned": None}


class Session:
    def __init__(self):
        self.turn = blank()
        self.cursor = 0
        self.history: list[dict] = []   # finished turns of this sitting, newest last (memory only)

    def apply(self, ev: dict) -> None:
        k = ev.get("kind")
        self.cursor = max(self.cursor, int(ev.get("seq") or 0))
        t = self.turn
        if k == "intent":
            if t["question"]:
                self.history = (self.history + [t])[-20:]
            self.turn = t = blank()
            t.update(origin=ev.get("origin"), question=ev.get("text", ""), words=ev.get("words", []), seq=ev.get("seq", 0))
            import time
            t["_t0"] = time.monotonic()   # this window's clock, for "waiting · 4 s"; not part of the shared turn
            t["ambition"] = bool(ev.get("ambition"))
            t["read_as"] = ev.get("read_as")   # a calculation that continued the last one, as computed
        elif k == "retrieve":
            t["hits"] = ev.get("hits", [])
            t["about"] = ev.get("about", 0)
        elif k == "orchestrate":
            if ev.get("purpose"):
                t["checks"].append({"by": ev.get("chosen"), "purpose": ev.get("purpose"), "done": False})
            else:
                t["plan"] = {x: ev.get(x) for x in ("chosen", "fallbacks", "mode", "tier", "refused", "why", "for_you", "space")}
                if ev.get("pinned"):
                    t["plan"]["pinned"] = ev["pinned"]
        elif k == "partial":   # local only (bus.LOCAL): the answer as it is written, until `answer` arrives
            if ev.get("objective"):
                if not t["objective"]:
                    t["draft"] = {x: ev.get(x) for x in ("readings", "steps", "chars", "seconds")}
            elif not t["answer"]:
                t["partial"] = ev.get("text") or ""
        elif k == "answer":
            t.pop("partial", None)
            t["answer"] = {x: ev.get(x) for x in ("interaction", "text", "served_by", "cost_usd", "sent", "test_double",
                                                   "withheld", "seconds", "status", "checks", "follows")}
        elif k == "claims":
            t["claims"] = [{"i": i, "text": c, "state": "pending", "evidence": [], "method": "", "history": []}
                           for i, c in enumerate(ev.get("claims", []))]
        elif k == "verify":
            i = ev.get("i")
            if isinstance(i, int) and 0 <= i < len(t["claims"]):
                c = t["claims"][i]
                c["state"] = ev.get("state", c["state"])
                if ev.get("evidence_detail") is not None:
                    c["evidence"] = ev.get("evidence_detail") or []
                c["method"] = ev.get("method", c["method"])
                c["history"].append({"state": c["state"], "by": ev.get("method", "")})
        elif k == "correction":
            i = ev.get("i")
            if isinstance(i, int) and 0 <= i < len(t["claims"]):
                t["claims"][i]["correction"] = {x: ev.get(x) for x in ("by", "why", "text")}
        elif k == "objective":
            t.pop("draft", None)
            t["objective"] = {x: ev.get(x) for x in OBJ_KEYS}
        elif k == "learned":
            t["learned"] = {x: ev.get(x) for x in ("interaction", "worked", "corrected", "reward", "before", "after", "what")}
        elif k == "error":
            t["errors"].append(ev.get("text", ""))
        elif k == "complete":
            if ev.get("purpose") == "check":
                for c in t["checks"]:
                    c["done"] = True
            else:
                t["done"] = True
        elif k == "halt":
            t["halted"] = True
        elif k == "resume":
            t["halted"] = False

    def turn_for_check(self) -> dict | None:
        t = self.turn
        if not t["answer"] or not t["claims"]:
            return None
        return t
