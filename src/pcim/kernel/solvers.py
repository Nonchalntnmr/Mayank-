"""Local solvers: what MAYANK can compute on this computer without any model. The Mathematics agent tries
them; the Verification agent checks each answer by a second, independent route (`check`): substituting a
solution back, converting the other way, accumulating period by period instead of the closed form,
recomputing a schedule by simulation. A solver that does not recognise the problem returns None, and the
kernel says so rather than guess.
"""
from __future__ import annotations

import ast
import math
import operator
import datetime as dt
import re
import statistics
from dataclasses import dataclass, field
from fractions import Fraction


@dataclass
class Solution:
    kind: str
    value: object
    text: str
    method: str
    unit: str = ""
    data: dict = field(default_factory=dict)


NUM = r"-?\d+(?:,\d{3})*(?:\.\d+)?"


_WORDS = [(r"\bper\s?cent\b", "%"), (r"\bpercent\b", "%"), (r"\btimes\b", "*"), (r"\bmultiplied by\b", "*"), (r"\bplus\b", "+"),
          (r"\bminus\b", "-"), (r"\bdivided by\b", "/"), (r"\bsquared\b", "**2"), (r"\bcubed\b", "**3")]
_PAIRS = [(r"\bproduct of\s*({n})\s*(?:and|,)\s*({n})\b(?!\s*,)", "{a} * {b}"), (r"\bsum of\s*({n})\s*and\s*({n})\b(?!\s*,)", "{a} + {b}"),
          (r"\bdifference between\s*({n})\s*and\s*({n})\b", "{a} - {b}"), (r"\bquotient of\s*({n})\s*(?:and|by)\s*({n})\b", "{a} / {b}"),
          (r"\bsquare root of\s*({n})\b", "sqrt({a})"),
          (r"\b({n})\s*(?:raised\s+)?to the power (?:of\s*)?({n})\b", "{a} ** {b}"),
          (r"\bhalf of\s*\$?({n})\b", "50% of {a}"), (r"\ba quarter of\s*\$?({n})\b", "25% of {a}")]

_SCALE = {"thousand": 1_000, "million": 1_000_000, "billion": 1_000_000_000, "trillion": 1_000_000_000_000}


def expand_scales(text: str) -> str:
    """ "2.5 million" as 2500000: "5% of 2 million" is not 5% of 2."""
    def one(m):
        v = Fraction(m.group(1).replace(",", "")) * _SCALE[m.group(2).lower()]
        return str(int(v)) if v.denominator == 1 else m.group(0)
    return re.sub(rf"({NUM})\s*({'|'.join(_SCALE)})\b", one, text, flags=re.I)


def normalize(text: str) -> str:
    """Operations written as words, as symbols: "the product of 12 and 7" -> "12 * 7", "15 percent" -> "15 %"."""
    t = text
    for pat, rep in _PAIRS:
        t = re.sub(pat.format(n=NUM), lambda m: rep.format(a=m.group(1), b=m.group(2) if m.lastindex and m.lastindex > 1 else ""), t, flags=re.I)
    for pat, rep in _WORDS:
        t = re.sub(pat, rep, t, flags=re.I)
    return t


# what holds digits but is not a quantity: a code point, a hex literal, a date, a clock time
_IDENT = re.compile(r"\b[Uu]\+[0-9A-Fa-f]{4,6}\b|\b0[xX][0-9A-Fa-f]+\b|\b\d{4}-\d{1,2}-\d{1,2}\b|\b\d{1,2}/\d{1,2}/\d{4}\b"
                    r"|\b\d{4}/\d{1,2}/\d{1,2}\b|\b\d{1,2}\.\d{1,2}\.\d{4}\b|\b\d{1,2}:\d{2}(?::\d{2})?\b")


def mask_identifiers(text: str) -> str:
    """The text with what only looks like numbers blanked: "U+221E" is a character, not plus 221; "2031-11-17" is a day,
    not 2031 minus 11 minus 17; "10:30" is a time and "0x1F" a hex literal. No calculation reads them."""
    return _IDENT.sub(" ", text)


def num(s: str) -> float:
    return float(s.replace(",", ""))


def nums(text: str) -> list[float]:
    return [num(m) for m in re.findall(NUM, text)]


def fmt(x: float, places: int = 6) -> str:
    if isinstance(x, (int,)) or (isinstance(x, float) and x.is_integer() and abs(x) < 1e15):
        return str(int(x))
    return f"{x:.{max(places, 10)}g}" if abs(x) < 1e-4 or abs(x) >= 1e9 else f"{round(x, places):.12g}"


# ------------------------------------------------------------------ arithmetic
_BIN = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.Pow: operator.pow, ast.Mod: operator.mod, ast.FloorDiv: operator.floordiv}
_FUN = {"sqrt": math.sqrt, "log": math.log, "ln": math.log, "log10": math.log10, "log2": math.log2, "exp": math.exp,
        "sin": math.sin, "cos": math.cos, "tan": math.tan, "abs": abs, "round": round, "min": min, "max": max,
        "floor": math.floor, "ceil": math.ceil, "factorial": lambda n: math.factorial(int(n)) if 0 <= n <= 500 else _too_big()}
_CONST = {"pi": math.pi, "e": math.e}


def _too_big():
    raise ValueError("too large to compute here")


def safe_eval(expr: str, exact: bool = False):
    """Arithmetic only: numbers, + - * / ** % //, parentheses, a few functions and pi, e. With `exact`,
    + - * / are done in fractions (an independent route for checking)."""
    tree = ast.parse(expr.strip(), mode="eval")

    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
            return Fraction(str(n.value)) if exact else n.value
        if isinstance(n, ast.BinOp) and type(n.op) in _BIN:
            a, b = ev(n.left), ev(n.right)
            if isinstance(n.op, ast.Pow):
                if abs(float(b)) > 1000 or (abs(float(a)) > 1 and float(b) * math.log10(abs(float(a))) > 300):
                    _too_big()
                if exact and isinstance(b, Fraction) and b.denominator != 1:
                    return float(a) ** float(b)
            return _BIN[type(n.op)](a, b)
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.UAdd, ast.USub)):
            v = ev(n.operand)
            return v if isinstance(n.op, ast.UAdd) else -v
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in _FUN and not n.keywords:
            return _FUN[n.func.id](*[float(ev(a)) for a in n.args])
        if isinstance(n, ast.Name) and n.id in _CONST:
            return _CONST[n.id]
        raise ValueError(f"not arithmetic: {ast.dump(n)[:60]}")
    v = ev(tree)
    return float(v) if isinstance(v, Fraction) else v


_EXPR = re.compile(r"(?:[\d.()]|\s|[-+*/^%×÷]|sqrt|log10|log2|log|ln|exp|sin|cos|tan|abs|pi|factorial)+")


def find_expression(text: str) -> str | None:
    t = text.replace("×", "*").replace("÷", "/").replace("^", "**")
    # thousands separators: "48,833,673" is one number, never "48", "833" and "673" (a list keeps its comma and space)
    t = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", t)
    t = re.sub(r"(?<=\d)\s*[xX]\s*(?=\d)", " * ", t)
    best = None
    for m in _EXPR.finditer(t):
        s = m.group(0).strip().rstrip("?.=").strip()
        if re.match(r"[+]|-\s", s):
            continue   # "x plus 3" leaves "+ 3": half of a calculation, not one
        if re.search(r"\d", s) and re.search(r"[-+*/%]|\*\*|sqrt|log|ln|exp|sin|cos|tan|factorial", s) and len(s) >= 3:
            try:
                safe_eval(s)
            except Exception:
                continue
            if best is None or len(s) > len(best):
                best = s
    return best


def arithmetic(text: str) -> Solution | None:
    e = find_expression(text)
    if e is None:
        return None
    if re.search(r"\b(?:mod|modulo|remainder)\b", text, re.I) and "%" not in e:
        return None   # "7^222 mod 1009": the expression found leaves the modulus out, so it is not the question asked
    v = safe_eval(e)
    return Solution("arithmetic", v, fmt(v), "evaluated the expression", data={"expression": e})


# ------------------------------------------------------------------ percentages
def percent(text: str) -> Solution | None:
    t = text.lower()
    m = re.search(rf"({NUM})\s*%\s*off\s*(?:of\s*)?\$?({NUM})", t)
    if m:
        p, base = num(m.group(1)), num(m.group(2))
        v = base * (1 - p / 100)
        return Solution("percent", v, fmt(v), "x * (1 - p/100)", data={"p": p, "base": base, "op": "down"})
    m = re.search(rf"\$\s?({NUM})\D{{1,20}}\b({NUM})\s*%\s*(?:off|discount)\b", t)
    if m and not re.search(r"\bsav(?:e|es|ed|ing|ings)\b|how much (?:is|was) the discount", t):   # what is paid, not what is saved
        base, p = num(m.group(1)), num(m.group(2))
        v = base * (1 - p / 100)
        return Solution("percent", v, fmt(v), "x * (1 - p/100)", data={"p": p, "base": base, "op": "down"})
    m = re.search(rf"\bfrom\s*\$?({NUM})\s*to\s*\$?({NUM})(?!\s*%)", t)
    if m and num(m.group(1)) > 0 and re.search(r"what\s*%|%\s*(?:increase|decrease|change|rise|drop|fall|growth)", t) and not re.search(rf"{NUM}\s*%", t):
        a, b = num(m.group(1)), num(m.group(2))
        v = (b - a) / a * 100
        word = "increase" if v > 0 else "decrease" if v < 0 else "change"
        return Solution("percent", v, f"{fmt(abs(v))}% {word}", "(b - a) / a * 100", unit="%", data={"a": a, "b": b, "op": "change"})
    m = re.search(rf"\b(?:bill|meal|dinner|lunch)\b\D{{0,15}}({NUM})\D{{1,20}}\btip\D{{0,5}}({NUM})\s*%", t)
    if m and "total" in t:
        base, p = num(m.group(1)), num(m.group(2))
        v = base * (1 + p / 100)
        return Solution("percent", v, fmt(v), "x * (1 + p/100)", data={"p": p, "base": base, "op": "up"})
    m = re.search(rf"what\s*%\s*of\s*\$?({NUM})\s*is\s*\$?({NUM})", t)
    if m and num(m.group(1)):
        a, b = num(m.group(2)), num(m.group(1))
        v = a / b * 100
        return Solution("percent", v, fmt(v) + "%", "a / b * 100", unit="%", data={"a": a, "b": b, "op": "share"})
    m = re.search(rf"({NUM})\s*%\s*(?:of|tip on)\s*\$?({NUM})", t) or re.search(rf"\btip\b\W*({NUM})\s*%\s*on\s*\$?({NUM})", t)
    if m:
        p, base = num(m.group(1)), num(m.group(2))
        v = p / 100 * base
        return Solution("percent", v, fmt(v), "p% of x = p/100 * x", data={"p": p, "base": base, "op": "of"})
    m = re.search(rf"(increase|raise|decrease|reduce|cut|discount)\s+\$?({NUM})\s+by\s+({NUM})\s*%", t)
    if m:
        base, p = num(m.group(2)), num(m.group(3))
        sign = 1 if m.group(1) in ("increase", "raise") else -1
        v = base * (1 + sign * p / 100)
        return Solution("percent", v, fmt(v), "x * (1 +/- p/100)", data={"p": p, "base": base, "op": "up" if sign > 0 else "down"})
    m = re.search(rf"({NUM})\s+is\s+what\s+percent(?:age)?\s+of\s+({NUM})", t)
    if m:
        a, b = num(m.group(1)), num(m.group(2))
        v = a / b * 100
        return Solution("percent", v, fmt(v) + "%", "a / b * 100", unit="%", data={"a": a, "b": b, "op": "share"})
    return None


# ------------------------------------------------------------------ units
_UNITS = {   # name -> (dimension, factor to the base unit)
    "km": ("len", 1000), "kilometer": ("len", 1000), "kilometers": ("len", 1000), "m": ("len", 1), "meter": ("len", 1),
    "meters": ("len", 1), "cm": ("len", 0.01), "mm": ("len", 0.001), "mile": ("len", 1609.344), "miles": ("len", 1609.344),
    "mi": ("len", 1609.344), "ft": ("len", 0.3048), "feet": ("len", 0.3048), "foot": ("len", 0.3048), "inch": ("len", 0.0254),
    "inches": ("len", 0.0254), "yard": ("len", 0.9144), "yards": ("len", 0.9144),
    "kg": ("mass", 1), "kilogram": ("mass", 1), "kilograms": ("mass", 1), "g": ("mass", 0.001), "gram": ("mass", 0.001),
    "grams": ("mass", 0.001), "lb": ("mass", 0.45359237), "lbs": ("mass", 0.45359237), "pound": ("mass", 0.45359237),
    "pounds": ("mass", 0.45359237), "oz": ("mass", 0.028349523125), "ounce": ("mass", 0.028349523125), "ounces": ("mass", 0.028349523125),
    "l": ("vol", 1), "liter": ("vol", 1), "liters": ("vol", 1), "litre": ("vol", 1), "litres": ("vol", 1), "ml": ("vol", 0.001),
    "gallon": ("vol", 3.785411784), "gallons": ("vol", 3.785411784), "gal": ("vol", 3.785411784),
    "s": ("time", 1), "sec": ("time", 1), "second": ("time", 1), "seconds": ("time", 1), "min": ("time", 60),
    "minute": ("time", 60), "minutes": ("time", 60), "h": ("time", 3600), "hr": ("time", 3600), "hour": ("time", 3600),
    "hours": ("time", 3600), "day": ("time", 86400), "days": ("time", 86400), "week": ("time", 604800), "weeks": ("time", 604800),
    "kph": ("speed", 1 / 3.6), "mph": ("speed", 0.44704), "mps": ("speed", 1),
}
_SPELLED = [(r"\bkilomet(?:er|re)s?\s+(?:per|an)\s+hour\b|\bkm/h(?:r)?\b|\bkmh\b", "kph"), (r"\bmiles?\s+(?:per|an)\s+hour\b|\bmi/h\b", "mph"),
            (r"\bmet(?:er|re)s?\s+(?:per|a)\s+second\b|\bm/s\b(?!\s*(?:\^|\*\*|²|2\b))", "mps"), (r"metre(s?)\b", r"meter\1")]
_SHOWN = {"kph": "km/h", "mps": "m/s"}
_TEMPS = {"c": "C", "celsius": "C", "f": "F", "fahrenheit": "F", "k": "K", "kelvin": "K"}


def _temp(v: float, a: str, b: str) -> float:
    c = v if a == "C" else (v - 32) * 5 / 9 if a == "F" else v - 273.15
    return c if b == "C" else c * 9 / 5 + 32 if b == "F" else c + 273.15


def units(text: str) -> Solution | None:
    t = text.lower().replace("°", " ")
    for pat, rep in _SPELLED:
        t = re.sub(pat, rep, t)
    m = re.search(rf"({NUM})\s*([a-z]+)\s+(?:to|in|into|as)\s+([a-z]+)", t)
    if m:
        v, a, b = num(m.group(1)), m.group(2), m.group(3)
    else:
        m = re.search(rf"how many\s+([a-z]+)\s+(?:is|are|in|make|equals?)\s+({NUM})\s*([a-z]+)", t)
        if not m:
            return None
        v, a, b = num(m.group(2)), m.group(3), m.group(1)
    if re.match(r"\s*(?:per\b|/|\^|\*\*|²|³|squared\b|cubed\b)", t[m.end():]):
        return None   # a rate or an area: "to miles per gallon" is not "to miles"
    if a in _TEMPS and b in _TEMPS:
        r = _temp(v, _TEMPS[a], _TEMPS[b])
        return Solution("units", r, f"{fmt(r, 4)} {_TEMPS[b]}", "temperature scales", unit=_TEMPS[b], data={"v": v, "a": _TEMPS[a], "b": _TEMPS[b], "temp": True})
    if a in _UNITS and b in _UNITS and _UNITS[a][0] == _UNITS[b][0]:
        r = v * _UNITS[a][1] / _UNITS[b][1]
        return Solution("units", r, f"{fmt(r, 6)} {_SHOWN.get(b, b)}", f"x * ({a} in base) / ({b} in base)", unit=_SHOWN.get(b, b), data={"v": v, "a": a, "b": b})
    return None


# ------------------------------------------------------------------ finance
_EVERY = {"week": (52, "weekly"), "month": (12, "monthly"), "quarter": (4, "quarterly"), "year": (1, "yearly")}


def _contribution(t: str, start: int, end: int, rate: int) -> tuple[str, int, str] | None:
    """(period, times a year, adverb) when the amount is put in again and again ("400 a month", "every month I invest
    400"), not once. Read as a single deposit, 400 a month for ten years came to 658.80."""
    after, before = t[end:rate], t[:start]
    for unit, (n, adverb) in _EVERY.items():
        if re.search(rf"\b(?:a|per|each|every)\s+{unit}\b|/\s*{unit}\b", after) or \
                re.search(rf"^\s*(?:\w+\s+)?{adverb}\b", after) or re.search(rf"\b(?:each|every)\s+{unit}\b", before):
            return unit, n, adverb
    return None


def finance(text: str) -> Solution | None:
    t = text.lower().replace("$", "")
    per = {"annually": 1, "yearly": 1, "semiannually": 2, "quarterly": 4, "monthly": 12, "weekly": 52, "daily": 365}
    m = re.search(rf"({NUM})[^%\d]{{0,60}}?\b(?:at|paying|earning|returning|yielding|with|of)\s*(?:an?\s*)?({NUM})\s*%.*?(?:for|over)\s*({NUM})\s*years?", t)
    if m and ("interest" in t or "compound" in t or "grow" in t or "worth" in t or "invest" in t):
        P, r, yrs = num(m.group(1)), num(m.group(2)) / 100, num(m.group(3))
        if re.search(r"%\s*(?:a|per|each|every)\s*(?:month|week|day|quarter)\b|%\s*(?:monthly|weekly|daily|quarterly)\b", t):
            return None   # a rate per month is not a rate per year
        every = _contribution(t, m.start(1), m.end(1), m.start(2))
        if every:
            k = int(round(every[1] * yrs))
            i = r / every[1]
            A = P * ((1 + i) ** k - 1) / i if i else P * k
            return Solution("finance", A, f"{A:,.2f} ({fmt(P)} put in at the end of each {every[0]}, {fmt(r * 100)}% a year "
                            f"compounded {every[2]}; {P * k:,.2f} of it is what you put in)",
                            "A = c ((1 + i)^k - 1) / i", data={"c": P, "r": r, "n": every[1], "k": k, "t": yrs, "op": "contribute"})
        n = next((v for k, v in per.items() if k in t), 1)
        A = P * (1 + r / n) ** (n * yrs)
        return Solution("finance", A, f"{A:,.2f}", "A = P (1 + r/n)^(n t)", data={"P": P, "r": r, "n": n, "t": yrs, "op": "compound"})
    m = re.search(rf"(?:payment|repayment|installment).*?({NUM})\s*(?:dollars?|car|home|student|personal|auto)?\s*(?:loan|mortgage).*?at\s*({NUM})\s*%.*?(?:over|for)\s*({NUM})\s*years?", t)
    if m:
        L, r, yrs = num(m.group(1)), num(m.group(2)) / 100 / 12, num(m.group(3))
        k = int(round(yrs * 12))
        pay = L * r / (1 - (1 + r) ** -k) if r else L / k
        return Solution("finance", pay, f"{pay:,.2f}", "payment = L r / (1 - (1 + r)^-n), monthly", data={"L": L, "r": r, "k": k, "op": "loan"})
    m = re.search(r"npv", t)
    if m:
        rate = re.search(rf"at\s*({NUM})\s*%", t)
        flows_m = re.search(rf"flows?\s*(?:of\s*)?((?:{NUM}\s*,?\s*)+)", t)
        if rate and flows_m:
            r = num(rate.group(1)) / 100
            flows = nums(flows_m.group(1))
            v = sum(cf / (1 + r) ** i for i, cf in enumerate(flows))
            return Solution("finance", v, f"{v:,.2f}", "NPV = sum CF_t / (1 + r)^t, t from 0", data={"r": r, "flows": flows, "op": "npv"})
    m = re.search(r"sharpe", t)
    if m:
        rets_m = re.search(rf"returns?\s*(?:of\s*)?((?:{NUM}\s*,?\s*)+)", t)
        rf_m = re.search(rf"risk[- ]free(?:\s*rate)?\s*(?:of\s*)?({NUM})", t)
        if rets_m:
            rets = nums(rets_m.group(1))
            rf = num(rf_m.group(1)) if rf_m else 0.0
            if len(rets) >= 2 and statistics.stdev(rets) > 0:
                v = (statistics.mean(rets) - rf) / statistics.stdev(rets)
                return Solution("finance", v, fmt(v, 4), "(mean - rf) / sample sd, per period, not annualised",
                                data={"rets": rets, "rf": rf, "op": "sharpe"})
    return None


# ------------------------------------------------------------------ statistics
_STATS = {"mean": statistics.mean, "average": statistics.mean, "median": statistics.median,
          "standard deviation": statistics.stdev, "std": statistics.stdev, "variance": statistics.variance,
          "sum": sum, "total": sum, "minimum": min, "min": min, "maximum": max, "max": max, "range": lambda xs: max(xs) - min(xs)}


def stats(text: str) -> Solution | None:
    t = text.lower()
    which = next((k for k in sorted(_STATS, key=len, reverse=True) if re.search(rf"\b{k}\b", t)), None)
    if which is None:
        return None
    m = re.search(rf"(?:of|for|:)\s*((?:{NUM}\s*(?:,|and)?\s*){{2,}})", t)
    if not m:
        return None
    xs = nums(m.group(1))
    if len(xs) < 2:
        return None
    if len(nums(t)) > len(xs) + max(2, len(xs) // 2):
        return None   # most of the numbers given are not in the list: it is not the data (a ledger's first few numbers)
    v = _STATS[which](xs)
    note = " (sample, n - 1)" if which in ("standard deviation", "std", "variance") else ""
    return Solution("stats", v, fmt(v, 6), f"{which}{note} of {len(xs)} numbers", data={"which": which, "xs": xs})


# ------------------------------------------------------------------ equations
def equation(text: str) -> Solution | None:
    m = re.search(r"solve\s*(?:for\s*([a-z])\s*:?)?\s*([^?]*=[^?]*)", text.lower())
    if not m:
        return None
    eq = m.group(2).strip().rstrip(".")
    var = m.group(1) or (re.findall(r"\b([a-z])\b", eq) or ["x"])[0]
    left, right = eq.split("=", 1)
    try:
        import sympy as sp
        s = sp.Symbol(var)
        tr = (sp.parsing.sympy_parser.standard_transformations + (sp.parsing.sympy_parser.implicit_multiplication_application,))
        expr = sp.parsing.sympy_parser.parse_expr(left, transformations=tr, local_dict={var: s}) - \
            sp.parsing.sympy_parser.parse_expr(right, transformations=tr, local_dict={var: s})
        roots = [r for r in sp.solve(expr, s) if r.is_real]
        vals = sorted(float(r) for r in roots)
        if not vals:
            return None
        return Solution("equation", vals[0] if len(vals) == 1 else vals, ", ".join(f"{var} = {fmt(v)}" for v in vals),
                        "solved symbolically (sympy)", data={"var": var, "left": left, "right": right, "roots": vals})
    except ImportError:
        return _linear(left, right, var)
    except Exception:
        return None


def _linear(left: str, right: str, var: str) -> Solution | None:
    """Without sympy: a linear equation a*x + b = c*x + d, by evaluating each side at two points."""
    def side(s, x):
        return safe_eval(re.sub(rf"(?<=\d)\s*{var}\b", f"*({x})", s).replace(var, f"({x})"))
    try:
        f0 = side(left, 0) - side(right, 0)
        f1 = side(left, 1) - side(right, 1)
    except Exception:
        return None
    if f1 == f0:
        return None
    v = -f0 / (f1 - f0)
    return Solution("equation", v, f"{var} = {fmt(v)}", "linear, by two evaluations", data={"var": var, "left": left, "right": right, "roots": [v]})


# ------------------------------------------------------------------ physics
def physics(text: str) -> Solution | None:
    t = text.lower()
    m = re.search(rf"kinetic energy.*?({NUM})\s*kg.*?({NUM})\s*m/s", t)
    if m:
        mass, v = num(m.group(1)), num(m.group(2))
        e = 0.5 * mass * v * v
        return Solution("physics", e, f"{fmt(e)} J", "E = m v^2 / 2", unit="J", data={"m": mass, "v": v, "op": "ke"})
    m = re.search(rf"potential energy.*?({NUM})\s*kg.*?({NUM})\s*m\b", t)
    if m:
        mass, h = num(m.group(1)), num(m.group(2))
        e = mass * 9.81 * h
        return Solution("physics", e, f"{fmt(e)} J", "E = m g h, g = 9.81 m/s^2", unit="J", data={"m": mass, "h": h, "op": "pe"})
    m = re.search(rf"(?:average speed|speed).*?({NUM})\s*(km|miles|m)\b.*?({NUM})\s*(hours?|h|minutes?|s|seconds?)", t)
    if not m and re.search(r"\bspeed\b", t):   # "drove 270 miles in 4.5 hours, what was my speed"
        m = re.search(rf"({NUM})\s*(km|miles)\s+in\s+({NUM})\s*(hours?|h|minutes?)\b", t)
        if m and not re.search({"km": r"km/h|kph|speed\W*$", "miles": r"mph|speed\W*$"}[m.group(2)], t):
            m = None   # asked for in some other unit
    if m:
        d, du, tt, tu = num(m.group(1)), m.group(2), num(m.group(3)), m.group(4)
        hours = tt if tu.startswith("h") else tt / 60 if tu.startswith("min") else tt / 3600
        v = d / hours
        unit = {"km": "km/h", "miles": "mph", "m": "m/h"}[du]
        return Solution("physics", v, f"{fmt(v)} {unit}", "v = d / t", unit=unit, data={"d": d, "hours": hours, "op": "speed"})
    m = re.search(rf"(?:voltage|ohm).*?({NUM})\s*(?:a|amps?)\b.*?({NUM})\s*(?:ohms?|Ω)", t)
    if m:
        i, r = num(m.group(1)), num(m.group(2))
        return Solution("physics", i * r, f"{fmt(i * r)} V", "V = I R", unit="V", data={"i": i, "r": r, "op": "ohm"})
    return None


# ------------------------------------------------------------------ scheduling
def schedule(text: str) -> Solution | None:
    """Tasks written like `A (2h, due 4h)`: earliest deadline first, which minimises the maximum lateness
    on one worker; the answer says whether every deadline is met."""
    tasks = [(" ".join(m.group(1).split()[-3:]), num(m.group(2)), num(m.group(3))) for m in
             re.finditer(rf"([A-Za-z][\w-]*(?:\s+[a-z][\w-]*){{0,3}}?)\s*\(\s*(?:takes\s*|lasting\s*)?({NUM})\s*h(?:ours?|rs?)?\s*,\s*"
                         rf"(?:due|deadline)\s*(?:at|in|by|within)?\s*({NUM})\s*h?(?:ours?|rs?)?\s*\)", text)]
    tasks = [(re.sub(r"^(?:to|and|then|i need to|need to)\s+", "", n, flags=re.I) or n, d, due) for n, d, due in tasks]
    if len(tasks) < 2:
        return None
    order = sorted(tasks, key=lambda x: (x[2], x[1], x[0]))
    t, rows = 0.0, []
    for name, dur, due in order:
        t += dur
        rows.append({"task": name, "end": t, "due": due, "late": max(0.0, t - due)})
    feasible = all(r["late"] == 0 for r in rows)
    text_out = " -> ".join(r["task"] for r in rows) + (" (every deadline met)" if feasible else
                                                        f" (max lateness {fmt(max(r['late'] for r in rows))} h)")
    return Solution("schedule", [r["task"] for r in rows], text_out, "earliest deadline first",
                    data={"rows": rows, "feasible": feasible, "tasks": tasks})


# ------------------------------------------------------------------ the calendar
_MONTHS = {}
for _i, _m in enumerate(("january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
                         "november", "december"), 1):
    _MONTHS[_m] = _MONTHS[_m[:3]] = _i
_MONTHS["sept"] = 9
_MONTH_RE = "|".join(sorted(_MONTHS, key=len, reverse=True))
_DATE_RE = re.compile(
    rf"\b(?P<iso>(?P<y1>\d{{4}})-(?P<m1>\d{{1,2}})-(?P<d1>\d{{1,2}}))\b"
    rf"|\b(?P<d2>\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?(?P<mn2>{_MONTH_RE})\.?,?\s+(?P<y2>\d{{4}})\b"
    rf"|\b(?P<mn3>{_MONTH_RE})\.?\s+(?P<d3>\d{{1,2}})(?:st|nd|rd|th)?,?\s+(?P<y3>\d{{4}})\b", re.I)


def dates_in(text: str) -> list[dt.date] | None:
    """The dates written in `text`, in order: 1964-03-09, 9 March 1964, March 9, 1964. None if one of them is not a real
    date (30 February). Slashed dates are never read: 03/09/1964 is March or September depending on who wrote it."""
    out = []
    for m in _DATE_RE.finditer(text):
        g = m.groupdict()
        try:
            if g["iso"]:
                out.append(dt.date(int(g["y1"]), int(g["m1"]), int(g["d1"])))
            elif g["d2"]:
                out.append(dt.date(int(g["y2"]), _MONTHS[g["mn2"].lower()], int(g["d2"])))
            else:
                out.append(dt.date(int(g["y3"]), _MONTHS[g["mn3"].lower()], int(g["d3"])))
        except ValueError:
            return None
    return out


def counts_both(t: str) -> bool:
    """Whether a question counts both end days. Only an explicit word makes it so ("inclusive", "counting both", "both
    included"); any negation ("not including", "excluding", "not counting") keeps the first day out. Unsaid: out."""
    t = t.lower()
    if re.search(r"\b(not|without|excluding|exclusive)\b[^.?!]{0,20}\b(first|both|start|ends?)\b|\bexclusive\b", t):
        return False
    return bool(re.search(r"\binclusive(ly)?\b|\b(including|counting|count) both\b|\bboth (days |dates |ends )?(are )?"
                          r"(included|counted)\b|\bincluding the (first|start) and (the )?(last|end)\b", t))


def calendar(text: str) -> Solution | None:
    """Days between two dates, the weekday of a date, and a date some days or weeks after or before another, on the
    proleptic Gregorian calendar. Between two dates the first is not counted ("from 1 March to 3 March" is 2 days)
    unless the question says inclusive or counting both."""
    ds = dates_in(text)
    if not ds:
        return None
    t = text.lower()
    if len(ds) == 2 and re.search(r"\bdays?\b", t) and re.search(r"\b(how many|number of|count)\b", t) \
            and re.search(r"\b(from|between|since)\b", t) and not re.search(r"\b(weeks?|months?|years?|hours?|business|working|week ?days)\b", t):
        a, b = ds[0], ds[1]
        n = abs((b - a).days) + (1 if (inclusive := counts_both(t)) else 0)
        said = "both days counted" if inclusive else "the first day not counted"
        # the reading of which days count is said in the answer: the check recounts the days, it cannot re-read the words
        return Solution("calendar", n, f"{n} ({said})", f"counted the days between the dates, {said}",
                        unit="days", data={"op": "between", "a": a.isoformat(), "b": b.isoformat(), "inclusive": inclusive})
    if len(ds) == 1 and re.search(r"\b(day of the week|weekday|what day (?:was|is|will be|did|does)|which day (?:was|is))\b", t):
        d = ds[0]
        return Solution("calendar", d.strftime("%A"), d.strftime("%A"), "the weekday on the calendar",
                        data={"op": "weekday", "a": d.isoformat()})
    m = re.search(r"(\d[\d,]*)\s+(days?|weeks?)\s+(after|before|from|later than|earlier than|past)\b", t)
    if len(ds) == 1 and m and re.search(r"\b(what|which) (date|day)\b", t):
        n = int(m.group(1).replace(",", "")) * (7 if m.group(2).startswith("week") else 1)
        sign = -1 if m.group(3) in ("before", "earlier than") else 1
        try:
            r = ds[0] + dt.timedelta(days=sign * n)
        except OverflowError:
            return None
        return Solution("calendar", r.isoformat(), f"{r.isoformat()} ({r.strftime('%A')} {r.day} {r.strftime('%B')} {r.year})",
                        "moved along the calendar", data={"op": "shift", "a": ds[0].isoformat(), "n": sign * n})
    return None


def _jdn(d: dt.date) -> int:
    """The Julian Day Number by integer arithmetic alone (Fliegel and Van Flandern): a second route, not datetime's."""
    a = (14 - d.month) // 12
    y, m = d.year + 4800 - a, d.month + 12 * a - 3
    return d.day + (153 * m + 2) // 5 + 365 * y + y // 4 - y // 100 + y // 400 - 32045


def _weekday_sakamoto(d: dt.date) -> str:
    t = (0, 3, 2, 5, 0, 3, 5, 1, 4, 6, 2, 4)
    y = d.year - (d.month < 3)
    return ("Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday")[
        (y + y // 4 - y // 100 + y // 400 + t[d.month - 1] + d.day) % 7]


SOLVERS = (calendar, schedule, finance, percent, physics, units, stats, equation, arithmetic)


_STRAY = re.compile(r"\b(?:two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|twenty|thirty|forty|fifty|sixty|seventy|"
                    r"eighty|ninety|hundred|thousand|million|billion|trillion|dozen|half|halve|thirds?|quarters?|double|twice|"
                    r"triple)\b|\bone\s*[-+*/]|[-+*/]\s*one\b|\bby one\b|\$\s?[\d.,]+\s?(?:k|m|bn)\b", re.I)


def _used(s: Solution) -> list[tuple[float, ...]]:
    """The quantities an answer rests on, each with the forms it may be written in (5% is 0.05 inside)."""
    d, op = s.data, s.data.get("op")
    if s.kind == "arithmetic":
        return [(x,) for x in nums(d["expression"])]
    if s.kind == "percent":
        return [(d[k],) for k in ("p", "base", "a", "b") if k in d]
    if s.kind == "units":
        return [(d["v"],)]
    if s.kind == "finance":
        return {"compound": lambda: [(d["P"],), (d["r"] * 100,), (d["t"],)],
                "contribute": lambda: [(d["c"],), (d["r"] * 100,), (d["t"],)],
                "loan": lambda: [(d["L"],), (d["r"] * 1200,), (d["k"] / 12,)],
                "npv": lambda: [(d["r"] * 100,), *((x,) for x in d["flows"])],
                "sharpe": lambda: [(d["rf"],), *((x,) for x in d["rets"])]}[op]()
    if s.kind == "physics":
        if op == "speed":
            return [(d["d"],), (d["hours"], d["hours"] * 60, d["hours"] * 3600)]
        return [(d[k],) for k in ("m", "v", "h", "i", "r") if k in d] + ([(9.81,), (9.8,)] if op == "pe" else [])
    return []


def leaves_out(s: Solution, given: list[float]) -> list[float]:
    """The numbers in the request that the answer does not use. The check below recomputes the reading; it cannot tell
    that the reading was wrong, so "10% of 50% of 200" came back as 5, checked."""
    left = _used(s)
    out = []
    for g in given:
        hit = next((u for u in left if any(abs(abs(x) - abs(g)) <= 1e-9 * max(1.0, abs(g)) for x in u)), None)
        if hit is None:
            out.append(g)
        else:
            left.remove(hit)
    return out


# the kinds that read a fixed form from anywhere in the text; the others (calendar, schedule, a list's statistics,
# an equation) read the whole request in their own way
_STRICT = {"arithmetic", "percent", "units", "finance", "physics"}


def solve(text: str) -> Solution | None:
    """The answer, or None when no solver reads the whole request: a quantity it would leave out ("15% of 240 and 20% of
    80") or one written as a word ("divided by two") means it was not understood, and that is said, not guessed."""
    plain = expand_scales(mask_identifiers(text))
    given = nums(plain)
    full, text = normalize(text), normalize(plain)
    for f in SOLVERS:
        if len(given) > 60 and f is not stats:
            continue   # sixty numbers are a document, not a calculation: only a list's own statistics are read from one
        try:
            s = f(full if f is calendar else text)
        except Exception:
            s = None
        if s is not None:
            if s.kind in _STRICT and (_STRAY.search(text) or leaves_out(s, given)):
                continue
            s.data["given"] = given
            return s
    return None


# ------------------------------------------------------------------ independent checks
def check(s: Solution, tol: float = 1e-6) -> tuple[bool, str]:
    """A second route to the same answer. True when it agrees."""
    d = s.data
    close = lambda a, b: abs(a - b) <= tol * max(1.0, abs(a), abs(b))
    try:
        if s.kind == "calendar":   # by Julian Day Numbers and Sakamoto's weekday formula, never datetime again
            if d["op"] == "between":
                a, b = dt.date.fromisoformat(d["a"]), dt.date.fromisoformat(d["b"])
                return abs(_jdn(b) - _jdn(a)) + (1 if d["inclusive"] else 0) == s.value, "counted again by Julian Day Numbers"
            if d["op"] == "weekday":
                return _weekday_sakamoto(dt.date.fromisoformat(d["a"])) == s.value, "worked out again by Sakamoto's method"
            if d["op"] == "shift":
                return _jdn(dt.date.fromisoformat(s.value)) - _jdn(dt.date.fromisoformat(d["a"])) == d["n"], \
                    "counted back by Julian Day Numbers"
        if s.kind == "arithmetic":
            exact = safe_eval(d["expression"], exact=True)
            used, given = nums(d["expression"]), d.get("given", [])
            missing = [g for g in given if not any(abs(g - u) < 1e-9 for u in used)]
            if given and len(missing) > len(given) // 3:
                return False, f"the expression leaves out {len(missing)} of the {len(given)} numbers given"
            return close(float(exact), float(s.value)), "recomputed with exact fractions, and every number given is used"
        if s.kind == "percent":
            if d["op"] == "of":
                return close(d["base"] * d["p"] / 100, s.value) and close(s.value / d["base"] * 100 if d["base"] else 0, d["p"]), "inverted: value / base = p%"
            if d["op"] in ("up", "down"):
                back = s.value / (1 + (1 if d["op"] == "up" else -1) * d["p"] / 100)
                return close(back, d["base"]), "inverted the change"
            if d["op"] == "change":
                return close(d["a"] * (1 + s.value / 100), d["b"]), "applied the change to the first number again"
            return close(s.value / 100 * d["b"], d["a"]), "inverted: share * b = a"
        if s.kind == "units":
            if d.get("temp"):
                return close(_temp(s.value, d["b"], d["a"]), d["v"]), "converted back"
            back = s.value * _UNITS[d["b"]][1] / _UNITS[d["a"]][1]
            return close(back, d["v"]), "converted back"
        if s.kind == "finance":
            if d["op"] == "compound":
                bal = d["P"]
                for _ in range(int(round(d["n"] * d["t"]))):
                    bal *= 1 + d["r"] / d["n"]
                return close(bal, s.value), "accumulated period by period"
            if d["op"] == "contribute":
                bal = 0.0
                for _ in range(d["k"]):
                    bal = bal * (1 + d["r"] / d["n"]) + d["c"]
                return close(bal, s.value), "accumulated deposit by deposit"
            if d["op"] == "loan":
                bal = d["L"]
                for _ in range(d["k"]):
                    bal = bal * (1 + d["r"]) - s.value
                return abs(bal) < 0.01 * max(1.0, d["L"]) ** 0.5, "amortised to a zero balance"
            if d["op"] == "npv":
                v, disc = 0.0, 1.0
                for cf in d["flows"]:
                    v += cf * disc
                    disc /= 1 + d["r"]
                return close(v, s.value), "discounted step by step"
            if d["op"] == "sharpe":
                xs, n = d["rets"], len(d["rets"])
                mu = sum(xs) / n
                sd = math.sqrt(sum((x - mu) ** 2 for x in xs) / (n - 1))
                return close((mu - d["rf"]) / sd, s.value), "recomputed by hand"
        if s.kind == "stats":
            import numpy as np
            xs = np.array(d["xs"], dtype=float)
            ref = {"mean": xs.mean(), "average": xs.mean(), "median": float(np.median(xs)), "standard deviation": xs.std(ddof=1),
                   "std": xs.std(ddof=1), "variance": xs.var(ddof=1), "sum": xs.sum(), "total": xs.sum(), "minimum": xs.min(),
                   "min": xs.min(), "maximum": xs.max(), "max": xs.max(), "range": xs.max() - xs.min()}[d["which"]]
            return close(float(ref), float(s.value)), "recomputed with numpy"
        if s.kind == "equation":
            def side(expr, x):
                return safe_eval(re.sub(rf"(?<=[\d)])\s*{d['var']}\b", f"*({x})", expr).replace(d["var"], f"({x})"))
            ok = all(abs(side(d["left"], r) - side(d["right"], r)) < 1e-6 * max(1, abs(side(d["left"], r))) for r in d["roots"])
            return ok, "substituted each root back"
        if s.kind == "physics":
            op = d["op"]
            ref = {"ke": lambda: d["m"] * d["v"] ** 2 / 2, "pe": lambda: d["m"] * d["h"] * 9.81,
                   "speed": lambda: d["d"] / d["hours"], "ohm": lambda: d["i"] * d["r"]}[op]()
            return close(ref, s.value), "recomputed from the formula"
        if s.kind == "schedule":
            t, ok = 0.0, True
            byname = {n: (du, de) for n, du, de in d["tasks"]}
            for name in s.value:
                t += byname[name][0]
                ok = ok and t <= byname[name][1]
            # earliest-deadline-first is optimal for maximum lateness: no order can meet every deadline if it does not
            return ok == d["feasible"] and sorted(s.value) == sorted(byname), "replayed the schedule"
    except Exception as e:
        return False, f"the check failed: {type(e).__name__}"
    return False, "no independent check for this kind"


# ------------------------------------------------------------------ read by a model, computed here, checked here
# The hybrid: when the local reading does not recognise a calculation and the run allows a model, the model only
# translates the request into this notation; the solvers above compute it; `faithful` checks that the model used the
# person's own numbers (and no others), and `check` verifies the computation. A model that misreads is caught here,
# not believed.
READ_PROMPT = """Translate the request below into the calculator's notation. Reply with the notation line(s) only: one line per
calculation, nothing else. Use only numbers that appear in the request; do not compute anything yourself.
expr: an arithmetic expression (+ - * / ** % parentheses sqrt log exp), e.g. expr: (480 / 8) * 3
percent: P% of X | percent: increase X by P% | percent: decrease X by P% | percent: A is what percent of B
convert: V UNIT to UNIT (km m cm mm miles ft inch yard kg g lb oz l ml gallon seconds minutes hours days weeks celsius fahrenheit kelvin)
compound: P at R% for T years compounded annually|quarterly|monthly|daily
loan: L at R% over Y years
npv: R% on cash flows C0, C1, C2, ...
sharpe: returns X1, X2, X3, ... risk-free RF
stats: mean|median|standard deviation|variance|sum|min|max|range of X1, X2, X3, ...
solve: an equation in one variable
physics: kinetic energy M kg V m/s | potential energy M kg H m | speed D km T hours | voltage I amps R ohms
schedule: NAME (Dh, due Th), NAME (Dh, due Th), ...
none (if the request is not a calculation)

Request: """

_WORD_NUM = {w: float(i) for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
                                               "fifteen sixteen seventeen eighteen nineteen twenty".split())}
_WORD_NUM.update({"thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90, "hundred": 100,
                  "thousand": 1000, "dozen": 12, "half": 0.5, "quarter": 0.25, "double": 2, "twice": 2, "triple": 3})


def numbers_said(text: str) -> list[float]:
    """The numbers in a short answer, written as digits or as a word ("Seven." is 7). Words count only in a short answer,
    where "one" is not "one of the..."."""
    out, t = nums(text), text.lower()
    vague = {"one", "half", "quarter", "double", "twice", "triple", "dozen"}   # "one of", "half the" are not answers
    short = len(text.split()) <= 6
    out += [v for w, v in _WORD_NUM.items() if (short or w not in vague) and re.search(rf"\b{w}\b", t)]
    return out


def from_canonical(line: str) -> str | None:
    """One line of the notation, as text the solvers above read."""
    kind, _, rest = line.partition(":")
    kind, rest = kind.strip().lower(), rest.strip().rstrip(".")
    if not rest or kind == "none":
        return None
    n = rf"({NUM})"
    if kind == "expr":
        return rest
    if kind == "percent":
        return rest
    if kind == "convert":
        return "convert " + rest
    if kind in ("compound", "loan"):   # the parts by what they are, in any order: the rate has %, the term says years
        rate = re.search(rf"{n}\s*%", rest)
        term = re.search(rf"{n}\s*(?:years?|yrs?)\b", rest, re.I)
        amount = next((m.group(1) for m in re.finditer(n, rest.replace("$", ""))
                       if (not rate or m.group(1) != rate.group(1)) and (not term or m.group(1) != term.group(1))), None)
        if not (rate and term and amount):
            return None
        if kind == "loan":
            return f"monthly payment on a {amount} loan at {rate.group(1)}% over {term.group(1)} years"
        freq = next((w for w in ("annually", "yearly", "semiannually", "quarterly", "monthly", "weekly", "daily") if w in rest.lower()), "annually")
        return f"invest {amount} at {rate.group(1)}% for {term.group(1)} years compounded {freq}"
    if kind == "npv":
        rate = re.search(rf"{n}\s*%", rest)
        flows = re.search(rf"flows?\s*:?\s*((?:{NUM}\s*,?\s*)+)", rest, re.I)
        return f"npv of cash flows {flows.group(1).strip(' ,')} at {rate.group(1)}%" if rate and flows else None
    if kind == "sharpe":
        rf = re.search(rf"risk[- ]free(?:\s*rate)?\s*(?:of|=|:)?\s*{n}", rest, re.I)
        rets = re.search(rf"returns?\s*:?\s*((?:{NUM}\s*,?\s*)+)", rest, re.I)
        return f"sharpe ratio of returns {rets.group(1).strip(' ,')} risk-free {rf.group(1) if rf else 0}" if rets else None
    if kind == "stats":
        return rest
    if kind == "solve":
        return "solve " + rest
    if kind == "physics":
        t = rest.lower()
        for pat, out in ((rf"kinetic energy\s*{n}\s*kg\s*{n}\s*m/s", "kinetic energy of a {} kg mass at {} m/s"),
                         (rf"potential energy\s*{n}\s*kg\s*{n}\s*m\b", "potential energy of a {} kg mass at {} m"),
                         (rf"speed\s*{n}\s*km\s*{n}\s*hours?", "average speed {} km in {} hours"),
                         (rf"voltage\s*{n}\s*amps?\s*{n}\s*ohms?", "voltage {} amps {} ohms")):
            m = re.search(pat, t)
            if m:
                return out.format(m.group(1), m.group(2))
        return None
    if kind == "schedule":
        return rest
    return None


def solve_canonical(line: str) -> Solution | None:
    text = from_canonical(line)
    return solve(text) if text else None


def faithful(original: str, lines: list[str]) -> tuple[bool, str]:
    """Did the model use the person's numbers, and only those? Every number in its notation must appear in the
    request (as digits or as a word), apart from 0 and 1; and most of the request's numbers must be used."""
    t = original.lower()
    given = nums(original) + [v for w, v in _WORD_NUM.items() if re.search(rf"\b{w}\b", t)]
    used = [x for ln in lines for x in nums(ln.partition(":")[2])]
    if not used:
        return False, "the reading has no numbers"
    foreign = [x for x in used if x not in (0.0, 1.0) and not any(abs(x - g) <= 1e-9 * max(1.0, abs(g)) for g in given)]
    if foreign:
        return False, f"the model's reading uses {', '.join(fmt(x) for x in foreign[:3])}, which the request does not contain"
    digits = nums(original)
    missing = [g for g in digits if not any(abs(g - u) <= 1e-9 * max(1.0, abs(g)) for u in used)]
    if len(digits) >= 2 and len(missing) > len(digits) // 3:
        return False, f"the model's reading leaves out {len(missing)} of the {len(digits)} numbers given"
    return True, "the model's reading uses the request's own numbers, and only those"
