import json

from pcim import answer_receipt
from pcim.engine import PersonalCI
from pcim.horizon import verify


def test_receipt_holds_intent_claims_steps_and_no_model(tmp_path):
    ci = PersonalCI(tmp_path / "data", seed=0)
    ci.onboard("ana", "", ("mock",))
    rec = {"id": "r1", "kind": "fact", "label": "Dose", "text": "Maria takes 20 mg of lisinopril every morning.", "meta": {}}
    claims = verify.match(ci, ["Maria takes 40 mg of lisinopril every morning."], [rec])
    r = answer_receipt.build(ci, "ana", question="How much lisinopril does Maria take? Use my notes.", claims=claims,
                             parts=["check the dose in the notes"], steps=[{"id": "t1", "tool": "read_file", "status": "denied", "args": {"path": "notes.md"}}],
                             constraints=["at most 40 words"], served_by="mock", final_text="Done.")
    assert r["format"] == "answer-receipt/1" and set(r["kinds"]) >= {"source", "model", "computed"}
    assert r["intent"]["text"].startswith("How much") and r["intent"]["constraints"][0]["text"] == "at most 40 words"
    c = r["claims"][0]
    assert c["state"] == "contradicted" and c["evidence"][0]["span"] and c["evidence"][0]["differs"]
    assert r["steps"]["refused"] and r["steps"]["claim_ahead_of_work"]
    assert r["audit"]["chain_verified"] in (True, False)
    json.dumps(r)
