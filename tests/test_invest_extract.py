"""pcim.invest.extract: every Fact has a file, a line and a verbatim quote, and its value is written in that quote. The
fixtures are synthetic documents about fictional companies; expected values are typed here, not imported from the code."""
from decimal import Decimal as D

from invest_support import BMD, FIX, NWQ
from pcim.invest import docs as DOCS, extract as X


def facts():
    docs, _ = DOCS.load_folder(FIX)
    ex = X.extract(docs)
    return docs, X.dedupe(ex["raw"]), ex


def test_every_fact_quotes_its_line_and_the_value_is_in_the_quote():
    docs, fs, _ = facts()
    by = {d.name: d for d in docs}
    assert len(fs) == 32
    for f in fs:
        line = by[f.span.file].lines[f.span.line_start - 1]
        assert f.span.quote == " ".join(line.split())
        assert f.span.sha256 == by[f.span.file].sha256
        assert any(D(n) * s == abs(f.value) for n in __import__("pcim.kernel.grounding", fromlist=["x"])._numbers(f.span.quote)
                   for s in (D(1), D(1000), D("0.001")))


def test_known_values_and_lines():
    _, fs, _ = facts()
    g = {(f.entity, f.metric, f.period, f.source_class): f for f in fs}
    rev = g[(NWQ, "revenue", "Q3 FY2031", "filing")]
    assert (rev.value, rev.unit, rev.span.file, rev.span.line_start) == (D("412.6"), "USD_m", "nwq_q3_filing_excerpt.md", 11)
    t = g[(BMD, "revenue", "Q3 FY2031", "filing")]                    # a markdown table cell
    assert (t.value, t.span.file, t.span.line_start) == (D("298.4"), "bmd_q3_filing_excerpt.md", 12)
    p = g[(NWQ, "price", "Q3 FY2031", "price_note")]
    assert (p.value, p.unit) == (D("52.40"), "USD_per_share")
    assert g[(NWQ, "gross_margin", "Q3 FY2031", "transcript")].value == D("41.0")


def test_orphans_and_unmapped_are_listed_never_used():
    _, fs, ex = facts()
    assert {o["file"] for o in ex["orphans"]} == {"orphans.csv"} and len(ex["orphans"]) == 2
    assert not any(f.span.file == "orphans.csv" for f in fs)
    assert [u["label"] for u in ex["unmapped"]] == ["Estimated market share"]


def test_duplicates_merge_into_one_fact_with_both_spans(tmp_path):
    (tmp_path / "a.md").write_text("---\nentity: Fictional A\nperiod: Q1 FY2031\nunits: USD millions\nclass: filing\n---\nRevenue: 10.0\n")
    (tmp_path / "b.md").write_text("---\nentity: Fictional A\nperiod: Q1 FY2031\nunits: USD millions\nclass: transcript\n---\nRevenue: 10.0 (Q1 FY2031)\n")
    docs, _ = DOCS.load_folder(tmp_path)
    fs = X.dedupe(X.extract(docs)["raw"])
    assert len(fs) == 1 and len(fs[0].also) == 1


def test_a_model_proposal_is_accepted_only_if_code_verifies_it():
    docs, _ = DOCS.load_folder(FIX)
    good = {"file": "nwq_q3_filing_excerpt.md", "line": 11, "quote": "Revenue: 412.6 (Q3 FY2031)", "metric": "revenue",
            "entity": NWQ, "period": "Q3 FY2031", "value_text": "412.6"}
    f, why = X.verify_proposal(good, docs)
    assert why is None and f.value == D("412.6") and f.extracted_by == "model-verified"
    for bad, reason in (({**good, "value_text": "999.9"}, "value"), ({**good, "line": 12}, "quote"), ({**good, "file": "nope.md"}, "file"),
                        ({**good, "quote": "Revenue went up a lot"}, "quote"), ({**good, "line": 999}, "range")):
        f, why = X.verify_proposal(bad, docs)
        assert f is None and why, reason
