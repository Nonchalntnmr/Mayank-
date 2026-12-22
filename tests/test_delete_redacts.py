"""Deleting a memory item removes what answers said from it, not only the item (engineering review 2026-12-19, P1:
a synthetic fact in an answer outlived its item in the exported interactions). Checked:
- an interaction that was given the item keeps its question and numbers, and loses its response, receipt (but the
  route) and feedback; one that was not given it is untouched;
- MAYANK's session log: the answer that rested on the item, and the claims of the same question, keep only their
  kind, time and numbers; other answers are untouched;
- for the identity MAYANK's kernel runs as: the kernel's saved turn loses its answer and the answer cache is cleared;
- the export after the deletion, and after a restart, holds the fact nowhere; the audit entry counts the redactions."""
import json

import pytest

from pcim import front
from pcim.engine import PersonalCI
from pcim.horizon import bus

MARK = "ZETA-7781 lives at 14 Quarry Lane"


@pytest.fixture
def home(tmp_path):
    h = tmp_path / "home"
    ci = PersonalCI(h, seed=0)
    token = ci.onboard("ana", "", ("mock",))["api_token"]
    (h / "token").write_text(token)
    item = ci.remember("ana", MARK, "fact").item
    other = ci.remember("ana", "Canopy survey flown at noon", "fact").item
    base = {"user_id": "ana", "ts": "2026-12-22T10:00:00+00:00", "provider": "mock", "model": "m", "tokens_in": 9,
            "cost_usd": 0.001}
    ci.store.insert_interaction(base | {"id": "int_used", "selected": [item.id, other.id]}, "where does Zeta live?",
                                f"From your notes: {MARK}.", {"route": {"purpose": "ask", "served_by": "m"}, "quote": MARK})
    ci.store.insert_interaction(base | {"id": "int_clean", "selected": [other.id]}, "when was the survey?",
                                "At noon.", {"route": {"purpose": "ask"}})
    b = bus.Bus(ci, "ana", "terminal")
    b.emit("answer", interaction="int_used", text=f"It is {MARK}", sent=[item.id], served_by="m", cost_usd=0.001)
    b.emit("claims", interaction="int_used", claims=[MARK])
    b.emit("answer", interaction="int_clean", text="At noon.", sent=[other.id], served_by="m")
    from pcim.kernel.core import open_store
    ks = open_store(h)
    front.add_turn(ks, "ses_1", "ask", "int_used", "answered", "where does Zeta live?", f"{MARK}.", {"sent": [item.id]})
    front.add_turn(ks, "ses_1", "ask", "int_clean", "answered", "when?", "At noon.", {"sent": [other.id]})
    ks.cache_put("k1", {"answer": MARK})
    return {"ci": ci, "h": h, "item": item, "other": other, "ks": ks}


def test_deleting_an_item_removes_what_answers_said_from_it(home):
    ci, h, item = home["ci"], home["h"], home["item"]
    assert MARK in json.dumps(ci.export("ana"), default=str)
    ci.memory.delete("ana", item.id)
    used = ci.store.get_interaction("int_used")
    assert used["response"] == "" and used["task"] == "where does Zeta live?" and used["receipt"] == {"route": {"purpose": "ask", "served_by": "m"}}
    assert used["redacted"]["why"].startswith("a memory item") and used["tokens_in"] == 9 and used["cost_usd"] == 0.001
    assert ci.store.get_interaction("int_clean")["response"] == "At noon."
    events = {(e["kind"], e.get("interaction")): e for e in bus.Bus(ci, "ana", "x").since(0)["events"]}
    assert events[("answer", "int_used")].get("redacted") and "text" not in events[("answer", "int_used")]
    assert "claims" not in events[("claims", "int_used")] and events[("answer", "int_clean")]["text"] == "At noon."
    from pcim.kernel.core import open_store
    ks = open_store(h)
    bodies = [ks.open(b, f"turn:{s}:{i}") for i, s, b in ks.x("SELECT id, session, body FROM turns ORDER BY id")]
    assert bodies[0]["answer"] == "" and bodies[0]["redacted"] and bodies[1]["answer"] == "At noon."
    assert ks.x("SELECT COUNT(*) FROM cache")[0][0] == 0
    entry = [e for e in ci.audit.entries("ana") if e["event"] == "memory.delete"][-1]["payload"]
    assert entry["redacted"] == {"answers": 1, "session": 2, "kernel_turns": 1, "kernel_cache": 1}
    assert MARK not in json.dumps(ci.export("ana"), default=str)
    again = PersonalCI(h, seed=0)                                                   # after a restart
    assert MARK not in json.dumps(again.export("ana"), default=str)


def test_an_item_no_answer_was_given_redacts_nothing(home):
    ci = home["ci"]
    lone = ci.remember("ana", "a note nobody asked about", "fact").item
    ci.memory.delete("ana", lone.id)
    entry = [e for e in ci.audit.entries("ana") if e["event"] == "memory.delete"][-1]["payload"]
    assert entry["redacted"]["answers"] == 0 and entry["redacted"]["session"] == 0 and entry["redacted"]["kernel_turns"] == 0
    assert ci.store.get_interaction("int_used")["response"].endswith(f"{MARK}.")
