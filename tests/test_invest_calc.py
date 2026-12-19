"""pcim.invest.calc: calculations by code, evaluated two ways (Decimal and exact fractions). Expected values are worked out by hand from the fictional fixtures."""
from decimal import Decimal as D

from invest_support import BMD, NWQ, calc, run
from pcim.invest import calc as K


def test_hand_computed_values(tmp_path, monkeypatch):
    r = run(tmp_path, monkeypatch)
    exact = {(NWQ, "fcf"): "48.3", (NWQ, "net_debt"): "60.0", (NWQ, "market_cap"): "4978.0", (NWQ, "ev"): "5038.0",
             (BMD, "fcf"): "21.5", (BMD, "net_debt"): "-35.0", (BMD, "market_cap"): "2170.0", (BMD, "ev"): "2135.0"}
    for (e, m), v in exact.items():
        assert calc(r, e, m).value == D(v)
    shown = {(NWQ, "growth_yoy"): "17.8%", (NWQ, "growth_qoq"): "11.2%", (NWQ, "gross_margin"): "38.1%", (NWQ, "op_margin"): "15.0%",
             (NWQ, "fcf_margin"): "11.7%", (NWQ, "ev_sales_ann"): "3.05x", (NWQ, "ev_ebit_ann"): "20.35x",
             (NWQ, "net_debt_to_ebit_ann"): "0.24x", (BMD, "growth_yoy"): "6.0%", (BMD, "gross_margin"): "42.0%",
             (BMD, "ev_sales_ann"): "1.79x", (BMD, "ev_ebit_ann"): "12.77x", (BMD, "net_debt_to_ebit_ann"): "-0.21x",
             (NWQ, "gross_margin_change_yoy"): "-1.4%", (NWQ, "op_margin_change_yoy"): "-2.7%"}
    for (e, m), v in shown.items():
        assert K.display(calc(r, e, m)) == v, (e, m)


def test_both_evaluations_agree_and_every_input_is_a_fact_with_a_span(tmp_path, monkeypatch):
    r = run(tmp_path, monkeypatch)
    facts = {f.id: f for f in r["facts"]}
    assert r["calcs"] and all(c.agree for c in r["calcs"])
    for c in r["calcs"]:
        assert abs(float(c.decimal_value) - float(c.fraction_value)) <= 1e-9 * max(1.0, abs(float(c.decimal_value)))
        if not c.metric.startswith("score"):
            assert c.inputs and all(i in facts and facts[i].span.line_start >= 1 for i in c.inputs)


def test_a_disagreement_is_marked_and_cannot_support_a_claim(tmp_path, monkeypatch):
    from pcim.invest import audit
    r = run(tmp_path, monkeypatch)
    c = calc(r, NWQ, "growth_yoy")
    c.fraction_value = c.decimal_value + D("0.5")
    c.agree = False
    ctx = r["ctx"]
    tag, why, _ = audit.tag(f"Revenue growth is 17.8%. [{c.id}]", [], ctx)
    assert tag == "unsupported" and "disagree" in why


def test_missing_input_or_bad_denominator_is_missing_not_a_number(tmp_path, monkeypatch):
    r = run(tmp_path, monkeypatch, edits={"bmd_q3_filing_excerpt.md": [("Total debt: 60.0 (Q3 FY2031)\n", "")]})
    names = {(m.entity, m.metric) for m in r["missing"]}
    assert (BMD, "ev") in names and (BMD, "net_debt") in names
    assert not any(c.entity == BMD and c.metric in ("ev", "net_debt") for c in r["calcs"])
    r2 = run(tmp_path, monkeypatch, edits={"bmd_q3_filing_excerpt.md": [("| Operating income | 41.8 |", "| Operating income | 0.0 |")]})
    assert (BMD, "ev_ebit_ann") in {(m.entity, m.metric) for m in r2["missing"]}
