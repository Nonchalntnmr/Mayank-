"""pcim.invest.audit: the tag is set by code from what a sentence cites. A model can write a sentence and its [ids]; it
cannot choose the tag."""
import pytest

from invest_support import NWQ, calc, run
from pcim.invest import audit


@pytest.fixture
def rec(tmp_path, monkeypatch):
    return run(tmp_path, monkeypatch)


def tag(rec, text, refs=(), origin="model"):
    return audit.tag(text, list(refs), rec["ctx"], origin)


def fid(rec, entity, metric, period="Q3 FY2031", klass="filing"):
    return next(f.id for f in rec["facts"] if (f.entity, f.metric, f.period, f.source_class) == (entity, metric, period, klass))


def test_computed_needs_a_calculation_and_matching_digits(rec):
    c = calc(rec, NWQ, "growth_yoy").id
    assert tag(rec, f"Northwind Quillworks revenue grew 17.8% year on year. [{c}]")[0] == "computed"
    assert tag(rec, f"Northwind Quillworks revenue grew 18.8% year on year. [{c}]")[0] == "unsupported"


def test_a_model_cannot_claim_computed_without_a_number_or_a_calculation(rec):
    c = calc(rec, NWQ, "growth_yoy").id
    assert tag(rec, f"Northwind Quillworks is a great business [{c}]", origin="model")[0] == "unsupported"
    assert tag(rec, "Northwind Quillworks revenue grew 17.8% year on year.")[0] == "unsupported"     # a number, no citation
    assert tag(rec, f"Northwind Quillworks revenue grew 17.8% year on year. [{c}] [c99]")[0] == "unsupported"


def test_direction_words_must_match_the_sign(rec):
    c = calc(rec, NWQ, "gross_margin_change_yoy").id          # -1.4 points
    assert tag(rec, f"Northwind Quillworks gross margin fell 1.4 percentage points. [{c}]")[0] == "computed"
    t, why, _ = tag(rec, f"Northwind Quillworks gross margin rose 1.4 percentage points. [{c}]")
    assert t == "unsupported" and "negative" in why


def test_sourced_needs_a_quote_found_word_for_word(rec):
    f = fid(rec, NWQ, "revenue")
    assert tag(rec, f"Northwind Quillworks revenue is 412.6 USD million. [{f}]")[0] == "sourced"
    assert tag(rec, f"Northwind Quillworks revenue is 413.6 USD million. [{f}]")[0] == "unsupported"
    rec["facts"][0].span.quote = "text that is not in the file"
    bad = rec["facts"][0].id
    assert tag(rec, f"A claim. [{bad}]")[0] == "unsupported"


def test_a_verbatim_quote_of_a_line_is_sourced_and_a_misquote_is_not(rec):
    ref = "[src:nwq_q3_call_transcript.md:11]"
    assert tag(rec, f'The call says "Our gross margin expanded again this quarter on better mix." {ref}')[0] == "sourced"
    assert tag(rec, f'The call says "Our gross margin collapsed this quarter on bad mix." {ref}')[0] == "unsupported"


def test_judgment_on_checked_premises_is_model_inference(rec):
    c = calc(rec, NWQ, "growth_yoy").id
    t, why, _ = tag(rec, f"Faster growth suggests stronger demand. [{c}]")
    assert t == "model-inference" and c in why
    assert tag(rec, "Faster growth suggests stronger demand.")[0] == "unsupported"
    k = rec["claims"][0].id
    assert tag(rec, f"This probably continues. [{k}]")[0] == "model-inference"          # rests on a computed claim


def test_a_note_assertion_alone_is_unsupported(rec):
    t, why, _ = tag(rec, "Northwind Quillworks market share is rising. [src:analyst_note.md:8]")
    assert t == "unsupported" and "note" in why


def test_contested_flag_does_not_change_the_tag(rec):
    c = calc(rec, NWQ, "gross_margin_change_yoy").id
    t, _, flags = tag(rec, f"Northwind Quillworks gross margin fell 1.4 percentage points. [{c}]")
    assert t == "computed" and flags == ["contested"]


def test_every_claim_in_the_memo_was_tagged_by_the_auditor_and_rechecks_the_same(rec):
    assert rec["claims"]
    for k in rec["claims"]:
        again = audit.tag(k.asserts or k.text, k.refs, {**rec["ctx"], "claims": {c.id: c for c in rec["claims"][: rec["claims"].index(k)]}}, k.origin)
        assert (k.tag, k.flags) == (again[0], again[2]), k.text
    assert {k.tag for k in rec["claims"]} == {"computed", "sourced", "model-inference", "unsupported"}
