"""The execution receipt: objective, actions, evidence with sha256, checks, cost, uncertainties, limits, decisions."""
import hashlib
import json

from invest_support import FIX, Q, run
from pcim.invest import runreceipt


def test_receipt_has_every_section_and_its_numbers_recompute(tmp_path, monkeypatch):
    r = run(tmp_path, monkeypatch, out=tmp_path / "o")
    rc = json.loads((tmp_path / "o" / "receipt.json").read_text())
    assert rc["format"] == "invest-receipt/1"
    assert rc["objective"]["question"] == Q
    assert [a["name"] for a in rc["actions"]][:2] == ["read the folder", "extract facts with line provenance"]
    for f in rc["evidence"]["files"]:
        assert f["sha256"] == hashlib.sha256((FIX / f["file"]).read_bytes()).hexdigest()
    n = len(r["facts"])
    assert rc["checks"]["quotes_found_word_for_word"] == f"{n} of {n}"
    assert rc["checks"]["calculations_two_evaluations_agree"].startswith(f"{len(r['calcs'])} of {len(r['calcs'])}")
    assert rc["checks"]["contradictions_recorded"] == 5 and rc["checks"]["contradictions_resolved_by_code"] == 0
    assert rc["cost"]["total_usd"] == 0.0 and rc["cost"]["model_calls"] == 0 and rc["cost"]["model"] is None
    assert rc["limits"] == runreceipt.LIMITS and rc["decisions_for_the_person"] == r["decisions"]
    assert any("metric_basis" in u for u in rc["uncertainties"])
    md = (tmp_path / "o" / "receipt.md").read_text()
    for h in ("## 1. Objective", "## 2. Actions", "## 3. Evidence", "## 4. Checks", "## 5. Cost", "## 6. Uncertainties", "## 7. Limits",
              "## 8. Decisions left for the person"):
        assert h in md


def test_every_cited_line_in_memo_json_opens_to_the_quote(tmp_path, monkeypatch):
    run(tmp_path, monkeypatch, out=tmp_path / "o")
    m = json.loads((tmp_path / "o" / "memo.json").read_text())
    for f in m["facts"]:
        sp = f["span"]
        line = (FIX / sp["file"]).read_text().splitlines()[sp["line_start"] - 1]
        assert " ".join(line.split()) == sp["quote"]
