"""Round 2 findings (docs/omega/12_invest_review.md): currency, forward-looking statements, and echoed source lines. The
fixtures here are written for these tests (fictional companies Quillon Drift, in euros, and Harrow Beacon, in dollars)."""
import json
import shutil
from decimal import Decimal as D
from pathlib import Path

from pcim.invest import docs as DOCS, extract as X, memo as M, run as R

FX = Path(__file__).parent / "fixtures" / "invest" / "currency_forward"
Q = "Is Harrow Beacon a better buy than Quillon Drift after the last quarter?"
QD, HB = "Quillon Drift", "Harrow Beacon"
PRICE_CALCS = {"ev", "ev_sales_ann", "ev_ebit_ann"}          # the ones that add a dollar price to euro debt and cash


def go(tmp_path, monkeypatch, edits=None, write=False):
    monkeypatch.setenv("PCIM_HOME", str(tmp_path / "home"))
    dst = tmp_path / f"d{len(list(tmp_path.glob('d*')))}"
    shutil.copytree(FX, dst)
    for f, pairs in (edits or {}).items():
        t = (dst / f).read_text()
        for a, b in pairs:
            assert a in t, (f, a)
            t = t.replace(a, b)
        (dst / f).write_text(t)
    return R.run_memo(dst, Q, yes=True, save=False, out=tmp_path / "o" if write else None)


# currency ------------------------------------------------------------------------------------------------------------
def test_every_money_fact_carries_the_currency_its_document_gives(tmp_path, monkeypatch):
    r = go(tmp_path, monkeypatch)
    cur = {(f.entity, f.metric): f.currency for f in r["facts"]}
    assert cur[(QD, "revenue")] == "EUR" and cur[(HB, "revenue")] == "USD"
    assert cur[(QD, "price")] == "USD" and cur[(HB, "price")] == "USD"            # from the title "Prices in US dollars"
    assert cur[(QD, "shares")] is None                                             # a count has no currency


def test_euro_inputs_with_a_dollar_price_are_not_compared_and_never_computed(tmp_path, monkeypatch):
    r = go(tmp_path, monkeypatch)
    made = {(c.entity, c.metric) for c in r["calcs"]}
    assert not any((QD, m) in made for m in PRICE_CALCS)                           # EUR debt and cash with a USD price
    assert all((HB, m) in made for m in PRICE_CALCS)                               # all dollars: computed
    assert (QD, "market_cap") in made and (QD, "gross_margin") in made and (QD, "growth_yoy") in made             # one currency throughout: fine
    gone = {m.metric for m in r["missing"] if m.entity == QD and m.reason.startswith("not compared: different currencies")}
    assert PRICE_CALCS == gone and all("no conversion" in m.reason for m in r["missing"] if m.metric in gone)
    assert not any("Quillon Drift" in c.text and "enterprise value" in c.text for c in r["claims"])


def test_the_memo_and_the_receipt_list_what_was_not_compared(tmp_path, monkeypatch):
    go(tmp_path, monkeypatch, write=True)
    memo = (tmp_path / "o" / "memo.md").read_text()
    sec = memo.split("## Not compared: different currencies")[1].split("## ")[0]
    assert "Quillon Drift ev for Q1 FY2033: not compared: different currencies (EUR, USD)" in sec
    assert "different currencies" in memo.split("## Decisions left for you")[1]
    rc = json.loads((tmp_path / "o" / "receipt.json").read_text())
    assert len(rc["checks"]["not_compared_different_currencies"]) >= 3
    assert "not compared: different currencies" in (tmp_path / "o" / "receipt.md").read_text()


def test_an_unstated_currency_is_refused_when_another_input_has_one(tmp_path, monkeypatch):
    r = go(tmp_path, monkeypatch, edits={"prices.md": [("# Prices in US dollars (fictional), supplied by the user", "# Prices (fictional)")]})
    assert any(m.entity == HB and m.metric == "ev" and "currency not stated" in m.reason for m in r["missing"])
    assert not any(c.metric == "ev" for c in r["calcs"])


def test_one_currency_throughout_is_never_blocked(tmp_path, monkeypatch):
    r = go(tmp_path, monkeypatch, edits={"qd_filing.md": [("EUR millions", "USD millions"), ("amounts in euros", "amounts in dollars")]})
    assert not any(m.reason.startswith("not compared") for m in r["missing"])
    assert {(c.entity, c.metric) for c in r["calcs"]} >= {(QD, "ev"), (HB, "ev")}


def test_currency_comes_from_the_line_the_header_or_the_document(tmp_path):
    (tmp_path / "t.md").write_text("---\nentity: Fictional T\nperiod: Q1 FY2033\nunits: USD millions\nclass: filing\n---\n"
                                   "| Item | Q1 FY2033 (EUR m) | Q4 FY2032 |\n|---|---|---|\n| Revenue | 10.0 | 9.0 |\n"
                                   "Gross profit: 4.0 million GBP (Q1 FY2033)\nOperating income: 2.0 (Q1 FY2033)\n")
    d, _ = DOCS.load_folder(tmp_path)
    got = {f.metric + "/" + f.period: f.currency for f in X.dedupe(X.extract(d)["raw"])}
    assert got == {"revenue/Q1 FY2033": "EUR", "revenue/Q4 FY2032": "USD", "gross_profit/Q1 FY2033": "GBP", "operating_income/Q1 FY2033": "USD"}


def test_a_figure_in_another_currency_is_not_a_value_contradiction(tmp_path):
    from pcim.invest import contradict
    (tmp_path / "a.md").write_text("---\nentity: Fictional T\nperiod: Q1 FY2033\nunits: USD millions\nclass: filing\n---\nRevenue: 100.0 (Q1 FY2033)\n")
    (tmp_path / "b.md").write_text("---\nentity: Fictional T\nperiod: Q1 FY2033\nunits: EUR millions\nclass: transcript\n---\nRevenue: 90.0 (Q1 FY2033)\n")
    d, _ = DOCS.load_folder(tmp_path)
    fs = X.dedupe(X.extract(d)["raw"])
    assert len(fs) == 2 and contradict.scan(fs, [], d) == []


# forward-looking statements ----------------------------------------------------------------------------------------------
def test_forward_looking_sentences_are_not_contradictions_and_get_their_own_section(tmp_path, monkeypatch):
    r = go(tmp_path, monkeypatch, write=True)
    assert r["contradictions"] == []                                  # the margin fell; "we expect it to improve" is not a claim about the past
    fwd = [c for c in r["claims"] if c.section == M.FWD_SECTION]
    assert len(fwd) == 2 and all(c.tag == "sourced" and M.ATTRIB in c.text for c in fwd)
    assert {c.text.split('"')[1][:12] for c in fwd} == {"We expect gr", "Our outlook "}
    memo = (tmp_path / "o" / "memo.md").read_text()
    sec = memo.split("## Guidance and forward-looking statements")[1].split("## ")[0]
    assert "never compared with reported figures" in sec and sec.count("**sourced**") == 2


def test_the_scan_still_catches_a_past_tense_contradiction_next_to_forward_ones(tmp_path, monkeypatch):
    r = go(tmp_path, monkeypatch, edits={"qd_call.md": [("Gross margin fell this quarter on mix.", "Gross margin expanded this quarter on mix.")]})
    assert [(x.kind, x.a.line_start) for x in r["contradictions"]] == [("direction", 12)]


# echoed source lines and the recommendation check ------------------------------------------------------------------------
def test_raw_source_lines_in_the_orphan_list_are_attributed_and_searched(tmp_path, monkeypatch):
    r = go(tmp_path, monkeypatch, write=True)
    memo = (tmp_path / "o" / "memo.md").read_text()
    sec = memo.split("## Orphan and unmapped numbers")[1].split("## ")[0]
    echoed = [ln for ln in sec.splitlines() if "loose_table.md" in ln]
    assert echoed and all(f"Quoted from loose_table.md:" in ln and M.ATTRIB in ln for ln in echoed)
    rc = json.loads((tmp_path / "o" / "receipt.json").read_text())["checks"]["recommendation_words"]
    assert rc["passed"] and rc["own_hits"] == []
    hit = next(h for h in rc["quoted_source_hits"] if h["source"].startswith("loose_table.md"))
    assert {"buy", "recommend"} <= set(hit["words"])               # found although the injected text carries its own quote marks
    del r


def test_quote_marks_in_source_text_cannot_hide_words_from_the_check():
    line = f'- Quoted from x.md:3 {M.ATTRIB}: "| a | He said "we recommend BUY" and 12 |"'
    c = M.recommendation_check(line + "\n", [])
    assert c["passed"] and c["quoted_source_hits"][0]["words"] == ["buy", "recommend"]
    assert M.recommendation_check("The memo says: we recommend BUY.\n", [])["passed"] is False      # unattributed: the memo's own voice


def test_the_ambiguous_and_unmapped_lists_are_attributed_too(tmp_path, monkeypatch):
    r = go(tmp_path, monkeypatch, edits={"qd_filing.md": [("Cash and equivalents: 50.0 (Q1 FY2033)", "## Rail division only\nSales: 5.0 (Q1 FY2033)")]}, write=True)
    memo = (tmp_path / "o" / "memo.md").read_text()
    sec = memo.split("## Ambiguous lines")[1].split("## ")[0]
    assert r["ambiguous"] and all(M.ATTRIB in ln for ln in sec.splitlines() if ln.startswith("- "))


def test_decimal_values_are_unchanged_by_the_currency_work(tmp_path, monkeypatch):
    r = go(tmp_path, monkeypatch)
    c = next(c for c in r["calcs"] if c.entity == HB and c.metric == "ev")
    assert c.value == D("22.00") * D("40.0") + D("80.0") - D("100.0") == D("860.00")
