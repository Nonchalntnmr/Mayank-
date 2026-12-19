"""Calculations done by code, evaluated two ways. Never by a model.

The formula is written twice: once as a Python function on Decimals, once as an expression with the inputs as literals,
evaluated in exact fractions (kernel.solvers.safe_eval, exact=True). The two evaluations must agree to 1e-9; a calculation
whose evaluations disagree is marked `agree=False` and no claim may rest on it.

What this does NOT show: both evaluations use the same formula and the same chosen input facts, so they catch an arithmetic
or transcription slip, not a wrong input, a wrong formula, or periods that do not line up. They are not independent
checks. The independent checks are separate and few: a date gap counted by two different algorithms (contradict.period_calcs)
and a margin worked out from the filing compared with a margin a document states (run.cross_checks). A missing input, a zero
divisor or a non-positive denominator gives a Missing, never a number.
"""
from __future__ import annotations

from decimal import Decimal, localcontext

from ..kernel.solvers import safe_eval
from .extract import choose
from .types import Calc, Fact, Missing, parse_period, period_name

D = Decimal
# name -> (formula text, [(metric, period shift)], expression with {0},{1}.. as the inputs, the Decimal evaluation, unit, denominators>0)
REGISTRY = {
    "growth_yoy": ("revenue now / revenue a year earlier - 1", [("revenue", 0), ("revenue", -4)],
                   "{0}/{1}-1", lambda a, b: a / b - 1, "ratio", [1]),
    "growth_qoq": ("revenue now / revenue a quarter earlier - 1", [("revenue", 0), ("revenue", -1)],
                   "{0}/{1}-1", lambda a, b: a / b - 1, "ratio", [1]),
    "gross_margin": ("gross profit / revenue", [("gross_profit", 0), ("revenue", 0)],
                     "{0}/{1}", lambda a, b: a / b, "ratio", [1]),
    "gross_margin_change_yoy": ("gross margin now - gross margin a year earlier",
                                [("gross_profit", 0), ("revenue", 0), ("gross_profit", -4), ("revenue", -4)],
                                "{0}/{1}-{2}/{3}", lambda a, b, c, d: a / b - c / d, "ratio", [1, 3]),
    "op_margin": ("operating income / revenue", [("operating_income", 0), ("revenue", 0)],
                  "{0}/{1}", lambda a, b: a / b, "ratio", [1]),
    "op_margin_change_yoy": ("operating margin now - operating margin a year earlier",
                             [("operating_income", 0), ("revenue", 0), ("operating_income", -4), ("revenue", -4)],
                             "{0}/{1}-{2}/{3}", lambda a, b, c, d: a / b - c / d, "ratio", [1, 3]),
    "fcf": ("operating cash flow - capital expenditures", [("cfo", 0), ("capex", 0)],
            "{0}-{1}", lambda a, b: a - b, "USD_m", []),
    "fcf_margin": ("(operating cash flow - capital expenditures) / revenue", [("cfo", 0), ("capex", 0), ("revenue", 0)],
                   "({0}-{1})/{2}", lambda a, b, c: (a - b) / c, "ratio", [2]),
    "net_debt": ("total debt - cash", [("debt", 0), ("cash", 0)], "{0}-{1}", lambda a, b: a - b, "USD_m", []),
    "market_cap": ("share price x shares outstanding", [("price", 0), ("shares", 0)],
                   "{0}*{1}", lambda a, b: a * b, "USD_m", []),
    "ev": ("share price x shares + debt - cash", [("price", 0), ("shares", 0), ("debt", 0), ("cash", 0)],
           "{0}*{1}+{2}-{3}", lambda a, b, c, d: a * b + c - d, "USD_m", []),
    "ev_sales_ann": ("enterprise value / (4 x quarterly revenue)", [("price", 0), ("shares", 0), ("debt", 0), ("cash", 0), ("revenue", 0)],
                     "({0}*{1}+{2}-{3})/(4*{4})", lambda a, b, c, d, e: (a * b + c - d) / (4 * e), "multiple", [4]),
    "ev_ebit_ann": ("enterprise value / (4 x quarterly operating income)",
                    [("price", 0), ("shares", 0), ("debt", 0), ("cash", 0), ("operating_income", 0)],
                    "({0}*{1}+{2}-{3})/(4*{4})", lambda a, b, c, d, e: (a * b + c - d) / (4 * e), "multiple", [4]),
    "net_debt_to_ebit_ann": ("(debt - cash) / (4 x quarterly operating income)",
                             [("debt", 0), ("cash", 0), ("operating_income", 0)],
                             "({0}-{1})/(4*{2})", lambda a, b, c: (a - b) / (4 * c), "multiple", [2]),
}
TOL = 1e-9


def lit(v: Decimal) -> str:
    return f"({v})" if v < 0 else str(v)


def compute(facts: list[Fact], entity: str, period: str, names=None) -> tuple[list[Calc], list[Missing]]:
    """Every registry calculation for `entity` at `period`, in registry order."""
    p0 = parse_period(period)
    calcs, missing = [], []
    for name in names or REGISTRY:
        formula, needs, expr_t, fn, unit, dens = REGISTRY[name]
        got, why = [], None
        for metric, shift in needs:
            per = period_name(p0 + shift) if p0 is not None else period
            f, contested = choose(facts, entity, metric, per)
            if f is None:
                why = f"no {metric} for {per}"
                break
            got.append((f, contested))
        if why:
            missing.append(Missing(entity, name, period, why))
            continue
        cur = {g[0].currency if g[0].unit in ("USD_m", "USD_per_share") else "n/a" for g in got} - {"n/a"}
        if len(cur) > 1:
            shown = ", ".join(sorted(c or "currency not stated" for c in cur))
            missing.append(Missing(entity, name, period, f"not compared: different currencies ({shown}); no conversion is done"))
            continue
        vals = [g[0].value for g in got]
        if any(vals[i] <= 0 for i in dens):
            missing.append(Missing(entity, name, period, "a denominator is zero or not positive"))
            continue
        with localcontext() as ctx:
            ctx.prec = 40
            a = fn(*vals)
        expr = expr_t.format(*[lit(v) for v in vals])
        b = D(repr(safe_eval(expr, exact=True)))
        agree = abs(float(a) - float(b)) <= TOL * max(1.0, abs(float(a)))
        calcs.append(Calc("", entity, name, period, formula, [g[0].id for g in got], a, unit, a, b, agree, expr,
                          any(g[1] for g in got)))
    return calcs, missing


def number_calcs(calcs_in: list[Calc]) -> list[Calc]:
    for n, c in enumerate(calcs_in, 1):
        c.id = f"c{n:02d}"
    return calcs_in


def display(c: Calc) -> str:
    """How a calculation is written in the memo: ratio as percent (1 decimal), multiple as x (2), amounts (1), score (1)."""
    v = c.value
    if c.unit == "ratio":
        return f"{(v * 100).quantize(D('0.1'))}%"
    if c.unit == "days":
        return str(int(v))
    if c.unit == "multiple":
        return f"{v.quantize(D('0.01'))}x"
    return f"{v.quantize(D('0.1'))}"
