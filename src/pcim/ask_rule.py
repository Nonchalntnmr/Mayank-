"""An ask rule, derived as expected value of information. NOT WIRED: nothing in production calls this module.

    ask iff  S > tau,   S = m * [ (1 - p_top) + sum_i pi_i ],   tau = c_a / (rho * L)

p_top is the model's stated p for the top interpretation (the rule treats it as a probability; nothing has calibrated
it, ledger item 6); pi_i is the chance consequential assumption i is wrong; m is a
stakes multiplier. An assumption that nothing settles, in a known silent-default class, is held at least at a
class prior instead of at the model's own confidence. See docs/omega/11_information.md and experiments/ask_rule.
Status: derived, measured only in-sample (experiments/ask_rule/RESULTS.md). It does not replace intent_compiler.gate.
"""

from __future__ import annotations

import re

# Silent-default classes: decisions a model fills in without doubt (eval_v6: all five hard misses).
SILENT_DEFAULT_CLASSES: dict[str, re.Pattern] = {
    "empty_input": re.compile(r"\b(empty|blank|missing|null|zero|no value)\b", re.I),
    "removal": re.compile(r"\b(clear|clean[- ]?(out|up)|delete|remove|drop|prune|purge|reset|restart|discontinued|"
                          r"old entries|duplicates?|dedupe)\b", re.I),
    "rounding": re.compile(r"\b(round\w*|in boxes|per box|scale|servings?|split|share|convert)\b", re.I),
    "format": re.compile(r"\b(readable|format|display\w*|look like|raw)\b", re.I),
    "date_unit": re.compile(r"\b(slashes?|dates?|time ?zones?|currency|percent)\b", re.I),
    "aggregate": re.compile(r"\b(add a (total|column|summary|count)|total at the bottom)\b", re.I),
    "threshold": re.compile(r"\b(overdue|too (long|old)|older than|over \d+ days|counts? as)\b", re.I),
}
# What in a repository's tests counts as fixing the parameter for that class.
_SETTLES: dict[str, re.Pattern] = {
    "empty_input": re.compile(r"""(\(\s*(""|'')|=\s*(""|'')|empty|blank|None)""", re.I),
    "removal": re.compile(r"(keep|kept|stays?|preserve|retain|not_removed|survive)", re.I),
    "rounding": re.compile(r"(ceil|floor|round|remainder|%\s*\d|not_exact|odd)", re.I),
    "format": re.compile(r"(==\s*['\"][^'\"]*\d[^'\"]*['\"])", re.I),
    "date_unit": re.compile(r"(\d{1,4}[-/]\d{1,2}[-/]\d{1,4})", re.I),
    "aggregate": re.compile(r"(total)", re.I),
    "threshold": re.compile(r"(\b\d+\s*(days?|weeks?)\b|>=|<=)", re.I),
}
CLASS_PRIOR = 0.5   # initial; to be re-estimated from logged outcomes, never from the model's confidence


def classes_in(text: str) -> list[str]:
    return [k for k, p in SILENT_DEFAULT_CLASSES.items() if p.search(text or "")]


def settled(cls: str, files: dict[str, str] | None) -> bool:
    """True when a test file in the repository already fixes the parameter of this class."""
    pat = _SETTLES[cls]
    return any(pat.search(body) for path, body in (files or {}).items()
               if "test" in path.lower() and path.endswith(".py"))


def open_classes(request: str, files: dict[str, str] | None = None) -> list[str]:
    """Classes the request touches that the repository's tests do not settle. No model call."""
    return [c for c in classes_in(request) if not settled(c, files)]


def stakes(destructive_or_external: bool) -> float:
    return 2.0 if destructive_or_external else 1.0


def assumption_pi(confidence: float | None, text: str = "", settled_by: str | None = None) -> float:
    """Probability an assumption is wrong. Unsettled and in a silent-default class: at least CLASS_PRIOR."""
    base = 1.0 - (0.5 if confidence is None else float(confidence))
    if settled_by or not classes_in(text):
        return base
    return max(base, CLASS_PRIOR)


def ask_score(p_top: float | None, pis: list[float], m: float = 1.0) -> float:
    return m * ((1.0 - (1.0 if p_top is None else p_top)) + sum(pis))


def tau(c_ask: float = 45.0, loss: float = 69.0, rho: float = 1.0) -> float:
    """Break-even bar c_a / (rho L). Defaults are eval_v6's protocol weights (seconds); 0.65. The legacy gate
    corresponds to a score bar of 0.5 on the compile replay (experiments/ask_rule/RESULTS.md)."""
    return c_ask / (rho * loss)


def should_ask(score: float, bar: float) -> bool:
    return score > bar
