"""The records of a memo run. Plain dataclasses; numbers are Decimal and are written to JSON as strings."""
from __future__ import annotations

import dataclasses
import re
from dataclasses import dataclass, field
from decimal import Decimal

TAGS = ("computed", "sourced", "model-inference", "unsupported")
_PERIOD = re.compile(r"\bQ([1-4])\s*FY\s?(\d{4})\b", re.I)


def parse_period(s: str) -> int | None:
    """'Q3 FY2031' as a quarter number, so periods can be ordered and shifted; None if it is not one."""
    m = _PERIOD.search(str(s or ""))
    return int(m.group(2)) * 4 + int(m.group(1)) - 1 if m else None


def period_name(n: int) -> str:
    return f"Q{n % 4 + 1} FY{n // 4}"


def find_period(s: str) -> str | None:
    m = _PERIOD.search(str(s or ""))
    return period_name(int(m.group(2)) * 4 + int(m.group(1)) - 1) if m else None


def plain(x):
    """JSON-ready: Decimal to str, dataclasses to dicts, recursively."""
    if isinstance(x, Decimal):
        return str(x)
    if dataclasses.is_dataclass(x) and not isinstance(x, type):
        return {k: plain(v) for k, v in dataclasses.asdict(x).items()}
    if isinstance(x, dict):
        return {str(k): plain(v) for k, v in x.items()}
    if isinstance(x, (list, tuple, set)):
        return [plain(v) for v in x]
    return x


@dataclass
class Span:
    file: str
    sha256: str
    line_start: int
    line_end: int
    quote: str
    page: int | None = None

    def cite(self) -> str:
        return f"{self.file}:{self.line_start}" + (f" (p.{self.page})" if self.page else "")


@dataclass
class Fact:
    id: str
    entity: str
    metric: str
    period: str
    value: Decimal
    unit: str                      # USD_m, m_shares, USD_per_share, pct (percentage points)
    span: Span
    source_class: str
    extracted_by: str = "rule"     # rule | model-verified
    restated: bool = False
    also: list = field(default_factory=list)   # more spans that state the same value (corroboration)
    currency: str | None = None    # for amounts and per-share prices: EUR, USD ... as the line, header or document says; None = not stated


@dataclass
class Calc:
    id: str
    entity: str
    metric: str
    period: str
    formula: str
    inputs: list                   # fact ids, or calc ids
    value: Decimal
    unit: str                      # ratio, multiple, USD_m, score, days
    decimal_value: Decimal         # the formula evaluated with Decimal arithmetic
    fraction_value: Decimal        # the same formula, as an expression, evaluated in exact fractions
    agree: bool
    expression: str = ""           # the expression evaluated in exact fractions, inputs written as literals
    inputs_contested: bool = False


@dataclass
class Missing:
    entity: str
    metric: str
    period: str
    reason: str


@dataclass
class Assumption:
    id: str
    slot: str
    value: str
    why: str
    source: str                    # user | default | asked | inferred | saved
    changes_outcome: bool = False


@dataclass
class Question:
    slot: str
    text: str
    options: list
    voi: float


@dataclass
class Contradiction:
    id: str
    kind: str                      # value | restatement | direction | guidance | period | note
    detail: str
    a: Span | None = None
    b: Span | None = None
    calc: str | None = None
    facts: list = field(default_factory=list)
    resolved: bool = False


@dataclass
class Claim:
    id: str
    text: str
    tag: str
    refs: list
    why_tag: str
    flags: list = field(default_factory=list)
    section: str = ""
    origin: str = "template"       # template (written by code) | model
    asserts: str = ""              # for a quoted source sentence: the content whose backing is audited


@dataclass
class Hypothesis:
    id: str
    side: str                      # bull | bear
    entity: str
    text: str
    premises: list
    by: str = "rule"
