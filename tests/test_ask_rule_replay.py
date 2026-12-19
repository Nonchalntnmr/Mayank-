"""Regression guard: the CURRENT intent gate, replayed on the recorded held-out compile replies (no model call).

experiments/intent_heldout/raw_new.jsonl holds the compiler's raw replies; heldout_set_v1.json the labels. With the
current gate, every request labelled must_clarify is asked about (21/21) and at most 2 of the 13 labelled clear are.
A change to the gate must not lose recall. (The set was used to develop V3.3/V3.4, so it is a guard, not evidence.)
"""
import json
from pathlib import Path

from pcim import intent_compiler as ic

EXP = Path(__file__).resolve().parents[1] / "experiments" / "intent_heldout"


def _replay():
    items = {i["id"]: i for i in json.loads((EXP / "heldout_set_v1.json").read_text())["items"]}
    out = []
    for line in (EXP / "raw_new.jsonl").read_text().splitlines():
        r = json.loads(line)
        it = items[r["id"]]
        if it["must_clarify"] is None:
            continue
        spec = ic.validate(ic.parse(r["raw"]), r["context_items"], it["text"])
        out.append((bool(it["must_clarify"]), ic.gate(spec, it["text"]).decision == "clarify"))
    return out


def test_current_gate_keeps_recall_and_false_asks_on_the_replay():
    rows = _replay()
    pos = [asked for must, asked in rows if must]
    neg = [asked for must, asked in rows if not must]
    assert (len(pos), len(neg)) == (21, 13)
    assert sum(pos) == 21, "the gate lost recall on a request that must be asked about"
    assert sum(neg) <= 2, "the gate asks about more clear requests than it did"
