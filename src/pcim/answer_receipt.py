"""A receipt for one answer: what was asked, what each claim rests on and how that was found, what ran, what left.

`receipt.py` is the receipt of a research test and holds none of this. This one reuses its legend (source, model,
assumption, computed, external) and its masking, and is built only from what a run already produced. It calls no model.

    intent    the person's words, kept verbatim (source), and the constraints read from them (computed)
    claims    each claim, its state, the record sentence it rests on or differs from, and who set each state
    steps     the parts of the request against what ran (intent_monitor), with every refusal
    left      what was sent out (audit egress), as receipt.build reads it
"""
from __future__ import annotations

from . import intent_monitor
from .receipt import _clean

FORMAT = "answer-receipt/1"
KINDS_LEGEND = {"source": "quoted verbatim from a stored record or the person's own words",
                "model": "a model's statement or correction, not evidence",
                "computed": "worked out by ALTER, no model asked", "external": "fetched from an outside service"}


def build(ci, uid: str, *, question: str, claims: list[dict], parts: list | None = None, steps: list[dict] | None = None,
          constraints: list | None = None, served_by: str | None = None, started: str | None = None,
          finished: str | None = None, final_text: str = "") -> dict:
    mon = intent_monitor.monitor(parts or [], steps or [], final_text)
    egress = []
    if started:
        for e in ci.audit.entries(uid):
            if started <= str(e.get("ts", "")) <= (finished or "9999"):
                p = e.get("payload") or {}
                if e.get("event") == "egress":
                    egress.append({"kind": "computed", "to": p.get("provider"), "model": p.get("model"),
                                   "records_sent": p.get("allowed_n"), "records_withheld": p.get("blocked_n"), "at": e.get("ts")})
    ok, bad = ci.audit.verify()
    return {"format": FORMAT, "kinds": KINDS_LEGEND,
            "intent": {"kind": "source", "text": _clean(question, 2000),
                       "constraints": [{"kind": "computed", "text": _clean(c)} for c in constraints or []]},
            "answer": {"kind": "model", "served_by": served_by},
            "claims": [{"kind": "computed", "i": c.get("i"), "text": _clean(c.get("text")), "state": c.get("state"),
                        "method": _clean(c.get("method")),
                        "evidence": [{"kind": "source", "record": e.get("id"), "label": _clean(e.get("label"), 160),
                                      "span": _clean(e.get("span"), 240), "strength": e.get("strength"),
                                      "differs": e.get("differs") or []} for e in c.get("evidence") or []],
                        "second_model": ({"kind": "model", **c["correction"]} if c.get("correction") else None),
                        "history": c.get("history") or []} for c in claims],
            "steps": {"kind": "computed", **mon},
            "left_the_computer": egress,
            "audit": {"kind": "computed", "chain_verified": ok, "first_bad_entry": bad, "head": ci.audit.head()}}
