"""pcim.invest.contradict: the planted contradictions in the fictional fixtures are all found, with both sides quoted, and
none is resolved. A clean copy yields none."""
from invest_support import NWQ, run


def kinds(r):
    return sorted(x.kind for x in r["contradictions"])


def test_the_five_planted_contradictions(tmp_path, monkeypatch):
    r = run(tmp_path, monkeypatch)
    assert kinds(r) == ["direction", "direction", "guidance", "restatement", "value"]
    by = {x.kind: x for x in r["contradictions"] if x.kind != "direction"}
    assert (by["restatement"].a.file, by["restatement"].a.line_start) == ("nwq_q3_filing_excerpt.md", 12)
    assert (by["restatement"].b.file, by["restatement"].b.line_start) == ("nwq_q3_call_transcript.md", 14)
    assert "371.0" in by["restatement"].detail and "365.0" in by["restatement"].detail
    assert (by["guidance"].a.line_start, by["guidance"].b.line_start) == (15, 11)
    assert "41.0" in by["value"].detail and "38.1" in by["value"].detail
    d = [x for x in r["contradictions"] if x.kind == "direction"]
    assert {x.a.line_start for x in d} == {11, 12} and all("expanded" in x.a.quote or "improved" in x.a.quote for x in d)
    assert not any(x.resolved for x in r["contradictions"])


def test_no_contradiction_in_a_clean_copy(tmp_path, monkeypatch):
    clean = {"nwq_q3_call_transcript.md": [("expanded again this quarter on better mix", "was lower this quarter on mix"),
                                            ("Operating margin improved as", "Operating margin declined as"),
                                            ("Gross margin: 41.0% (Q3 FY2031)", "Gross margin: 38.1% (Q3 FY2031)"),
                                            ("Revenue: 365.0 (Q2 FY2031), restated after", "Revenue: 371.0 (Q2 FY2031), as in"),
                                            ("420 to 430", "410 to 420")]}
    r = run(tmp_path, monkeypatch, edits=clean)
    assert r["contradictions"] == []


def test_claims_resting_on_a_contradicted_input_are_flagged_contested(tmp_path, monkeypatch):
    r = run(tmp_path, monkeypatch)
    qoq = next(c for c in r["claims"] if "prior quarter: " in c.text and c.section == "Comparison")
    assert "contested" in qoq.flags                      # Q2 revenue is restated in one document
    yoy_margin = next(c for c in r["claims"] if f"{NWQ} operating margin fell" in c.text)
    assert "contested" in yoy_margin.flags
    clean = next(c for c in r["claims"] if "Operating cash flow" in c.text or "operating cash flow for" in c.text)
    assert "contested" not in clean.flags
