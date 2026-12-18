"""The weighted comparison of two entities, as exact arithmetic on the calculations. It is a count of which side leads
on each metric, weighted by the stated interpretation. It is a convention shown to the reader, not a finding and not a
forecast; the weights are printed in the memo.
"""
from __future__ import annotations

from fractions import Fraction as Fr

from ..kernel.solvers import safe_eval
from .types import Calc

POLARITY = {"ev_sales_ann": -1, "ev_ebit_ann": -1, "growth_yoy": 1, "growth_qoq": 1, "gross_margin": 1, "op_margin": 1,
            "fcf_margin": 1, "net_debt_to_ebit_ann": -1}
GROUP = {"ev_sales_ann": "valuation", "ev_ebit_ann": "valuation", "growth_yoy": "growth", "growth_qoq": "growth",
         "gross_margin": "quality", "op_margin": "quality", "fcf_margin": "quality", "net_debt_to_ebit_ann": "quality"}
BASES = ("valuation-led", "growth-led", "quality-led")
HORIZONS = (6, 12, 36)
BASIS_W = {"valuation-led": {"valuation": Fr(3), "growth": Fr(1), "quality": Fr(1)},
           "growth-led": {"valuation": Fr(1), "growth": Fr(3), "quality": Fr(1)},
           "quality-led": {"valuation": Fr(1), "growth": Fr(1), "quality": Fr(3)}}
HORIZON_F = {6: {"valuation": Fr(1), "growth": Fr(3, 2), "quality": Fr(1, 2)},
             12: {"valuation": Fr(1), "growth": Fr(1), "quality": Fr(1)},
             36: {"valuation": Fr(1), "growth": Fr(1, 2), "quality": Fr(3, 2)}}


def weight(metric: str, basis: str, horizon: int) -> Fr:
    g = GROUP[metric]
    return BASIS_W[basis][g] * HORIZON_F[horizon][g]


def compare(a: dict, b: dict, basis: str, horizon: int) -> dict:
    """`a`, `b`: metric -> Calc for the two entities. For each metric in both: +1 if a leads, -1 if b, 0 a tie. The
    score is the weighted sum (positive favours a). Returns the rows, the score and the leader ('a', 'b', 'none')."""
    rows, total = [], Fr(0)
    for m, pol in POLARITY.items():
        if m not in a or m not in b or not (a[m].agree and b[m].agree):
            continue
        va, vb = Fr(a[m].value), Fr(b[m].value)
        sign = 0 if va == vb else (1 if (va > vb) == (pol > 0) else -1)
        w = weight(m, basis, horizon)
        rows.append({"metric": m, "group": GROUP[m], "sign": sign, "weight": w, "a": a[m].id, "b": b[m].id})
        total += w * sign
    return {"rows": rows, "score": total, "leader": "a" if total > 0 else ("b" if total < 0 else "none")}


def score_expression(rows: list) -> str:
    return "+".join(f"({r['weight'].numerator}/{r['weight'].denominator})*({r['sign']})" for r in rows) or "0"


def score_calc(entity_a: str, entity_b: str, period: str, basis: str, horizon: int, result: dict) -> Calc:
    """The score as a Calc, evaluated two ways (Fraction sum and the expression in exact fractions), so a claim can cite it."""
    from decimal import Decimal
    expr = score_expression(result["rows"])
    b = Decimal(repr(safe_eval(expr, exact=True)))
    a = Decimal(result["score"].numerator) / Decimal(result["score"].denominator)
    ids = [x for r in result["rows"] for x in (r["a"], r["b"])]
    return Calc("", f"{entity_a} vs {entity_b}", f"score[{basis},{horizon}m]", period,
                "sum of weight x (+1 if the first leads, -1 if the second, 0 tie)", ids, a, "score", a, b,
                abs(float(a) - float(b)) < 1e-9, expr)
