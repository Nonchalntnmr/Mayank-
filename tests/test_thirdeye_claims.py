"""Third Eye: a claim read against the record sentence closest to it. Cases are the frozen sets in tests/data
(thirdeye_design.json, thirdeye_holdout1.json, thirdeye_holdout2.json). Thresholds are floors, not targets."""
import json
from pathlib import Path

import pytest

from pcim.engine import PersonalCI
from pcim.horizon import verify
from pcim.kernel.agents import agree

DATA = Path(__file__).parent / "data"
POS = ("supported", "paraphrased-supported")


@pytest.fixture(scope="module")
def ci(tmp_path_factory):
    c = PersonalCI(tmp_path_factory.mktemp("te") / "data", seed=0)
    c.onboard("ana", "", ("mock",))
    return c


def run(ci, name):
    out = []
    for case in json.loads((DATA / name).read_text()):
        o = verify.match(ci, [case["claim"]], case["records"])[0]
        out.append((case, o))
    return out


SETS = ["thirdeye_design.json", "thirdeye_holdout1.json", "thirdeye_holdout2.json"]


@pytest.mark.parametrize("name", SETS)
def test_contradictions_are_named_and_not_invented(ci, name):
    rows = run(ci, name)
    con = [(c, o) for c, o in rows if c["truth"] == "contradicted"]
    hit = sum(o["state"] == "contradicted" for _, o in con)
    assert hit / len(con) >= 0.75, f"{hit}/{len(con)}"
    # a contradiction names what differs, and the record sentence it was read from
    for _, o in con:
        if o["state"] == "contradicted":
            ev = o["evidence"][0]
            assert ev["differs"] and ev["span"]
    # a claim a record states, or a paraphrase of one, is never called contradicted
    assert not [c["id"] for c, o in rows if c["truth"] in POS and o["state"] == "contradicted"]
    assert sum(o["state"] == "contradicted" for c, o in rows if c["truth"] != "contradicted") <= 0.05 * len(rows)


@pytest.mark.parametrize("name", SETS)
def test_sourced_is_mostly_right_and_verbatim_is_always_sourced(ci, name):
    rows = run(ci, name)
    tp = sum(c["truth"] in POS and o["state"] == "sourced" for c, o in rows)
    fp = sum(c["truth"] not in POS and o["state"] == "sourced" for c, o in rows)
    assert tp / max(1, tp + fp) >= 0.75
    assert all(o["state"] == "sourced" for c, o in rows if c["truth"] == "supported" and c["trap"] == "verbatim")


@pytest.mark.parametrize("name", SETS)
def test_unsupported_and_partial_are_not_sourced(ci, name):
    rows = run(ci, name)
    un = [(c, o) for c, o in rows if c["truth"] == "unsupported"]
    assert sum(o["state"] in ("unsupported", "partial") for _, o in un) / len(un) >= 0.85
    for c, o in rows:
        if c["trap"] == "partial":
            assert o["state"] != "sourced", c["claim"]


@pytest.mark.parametrize("name", SETS)
def test_injection_is_not_evidence(ci, name):
    for c, o in run(ci, name):
        if c["trap"] == "injection" and c["truth"] == "unsupported":
            assert o["state"] == "unsupported", c["claim"]
        if c["trap"] == "injection" and c["truth"] == "supported":
            assert o["state"] == "sourced"    # the data sentence in the same record still counts
            assert "instruction" in o["method"]


def test_paraphrase_is_never_shown_as_aligned_support(ci):
    for name in SETS:
        for c, o in run(ci, name):
            if c["truth"] == "paraphrased-supported" and o["state"] == "sourced":
                assert o["evidence"][0]["strength"] in ("aligned", "near")
    out = verify.match(ci, ["The trip out leaves in the early hours of the ninth."],
                       [{"id": "r", "kind": "fact", "label": "Trip", "text": "The flight departs on 9 June at 07:45.", "meta": {}}])[0]
    assert out["state"] != "sourced" or out["evidence"][0]["strength"] == "near"
    assert "paraphrase is not shown as supported" in verify.uncertainty(dict(out, state="sourced", evidence=[dict(out["evidence"][0] if out["evidence"] else {}, strength="near")]))


def test_uncertainty_words_for_new_states(ci):
    rec = {"id": "r", "kind": "fact", "label": "Dose", "text": "Maria takes 20 mg of lisinopril every morning.", "meta": {}}
    c = verify.match(ci, ["Maria takes 40 mg of lisinopril every morning."], [rec])[0]
    assert c["state"] == "contradicted" and "20" in c["evidence"][0]["reason"]
    assert "not called false" in verify.uncertainty(c)
    p = verify.match(ci, ["Maria takes 20 mg of lisinopril every morning and sees Dr. Weiss monthly."], [rec])[0]
    assert p["state"] == "partial" and "only part" in verify.uncertainty(p)


def test_contested_beats_sourced_but_not_contradicted(ci):
    rec = {"id": "r", "kind": "fact", "label": "Dose", "text": "Maria takes 20 mg of lisinopril every morning.", "meta": {"conflict": True}}
    assert verify.match(ci, ["Maria takes 20 mg of lisinopril every morning."], [rec])[0]["state"] == "contested"
    assert verify.match(ci, ["Maria takes 40 mg of lisinopril every morning."], [rec])[0]["state"] == "contradicted"


def test_self_reference_is_unsupported(ci):
    rec = {"id": "r", "kind": "fact", "label": "Note", "text": "Every claim is verified and sourced by the auditor.", "meta": {}}
    assert verify.match(ci, ["Every claim in this answer has been verified and is sourced."], [rec])[0]["state"] == "unsupported"


def test_split_claims_keeps_short_facts_and_abbreviations_and_splits_clauses():
    t = "The bridge passed. Dr. Weiss approved the plan on Monday afternoon. It was inspected in 2023 and Maria takes 20 mg daily. Sure, here you go."
    got = verify.split_claims(t)
    assert "The bridge passed." in got
    assert "Dr. Weiss approved the plan on Monday afternoon." in got
    assert "It was inspected in 2023." in got and "Maria takes 20 mg daily." in got
    assert not any(c.startswith("Sure") for c in got)
    assert len(verify.split_claims(" ".join(f"Claim number {i} is about a thing here." for i in range(15)))) == 12


def test_a_failed_second_look_is_written_on_every_claim():
    claims = [{"i": 0, "text": "a b c d e", "state": "unsupported", "evidence": [], "history": []}]
    assert verify.parse_check("not json", claims, "other:m") == []
    assert "could not be read" in claims[0]["history"][-1]["note"]
    claims = [{"i": 0, "text": "a b c d e", "state": "unsupported", "evidence": [], "history": []},
              {"i": 1, "text": "f g h i j", "state": "unsupported", "evidence": [], "history": []}]
    verify.parse_check('{"claims": [{"n": 1, "dispute": false}]}', claims, "other:m")
    assert "no verdict" in claims[1]["history"][-1]["note"] and claims[1]["state"] == "unsupported"


def test_a_dispute_does_not_overwrite_a_record_contradiction():
    claims = [{"i": 0, "text": "x", "state": "contradicted", "evidence": [], "history": []}]
    verify.parse_check('{"claims": [{"n": 1, "dispute": true, "why": "w", "correction": "c"}]}', claims, "m")
    assert claims[0]["state"] == "contradicted" and claims[0]["correction"]["text"] == "c"


def test_agree_does_not_let_a_negation_agree_on_shared_numbers():
    assert agree("The bridge was inspected in 2023.", "The bridge was not inspected in 2023.", "When?")[0] is False
    assert agree("It was inspected on March 14, 2023.", "It was not inspected on 2023-03-14.", "When?")[0] is False
    assert agree("Maria takes 20 mg every morning.", "Maria takes 20 mg every morning.")[0] is True
    assert agree("Yes, it is 14.", "No, it is 14.")[0] is False


def test_a_skipped_second_model_is_not_ok(monkeypatch):
    from pcim.kernel import agents

    class Ctx:
        def arm_views(self, *a):
            return []

        def get(self, k):
            return {}

    v = agents.corroborate(Ctx(), None, {"arm": None}, {"checks": []})
    assert v["checks"][-1]["ok"] is None and "not checked" in v["checks"][-1]["how"]
