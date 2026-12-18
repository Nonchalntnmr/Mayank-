"""Evidence that disagrees, recorded and never resolved. Scans, all code:

- value / restatement: two different values for one entity, metric and period (a restatement when a line says restated);
- value (stated vs computed): a margin a document states against the margin its own filing numbers give;
- note: a sentence in a note or transcript that gives a figure different from the filing's or the calculation's;
- direction: a sentence saying revenue or a margin rose or fell, against the sign of the year on year change. Negation is
  read ("did not grow", "has not contracted"). A short word list, so it is heuristic and says so;
- guidance: a stated range for a period against the actual figure for it;
- period: two companies' documents give the same period label but different quarter-end dates (more than 45 days apart).
"""
from __future__ import annotations

import datetime as dt
import re
from decimal import Decimal as D

from ..kernel.solvers import _jdn
from . import notes as N
from .docs import Doc, norm
from .extract import choose
from .types import Calc, Contradiction, Fact, Span

UP = re.compile(r"\b(expand\w*|improv\w*|widen\w*|rose|ris\w+|increas\w*|grow\w*|grew|higher|up|gain\w*)\b", re.I)
DOWN = re.compile(r"\b(contract\w*|declin\w*|fell|fall\w*|narrow\w*|compress\w*|decreas\w*|shrank|shrink\w*|lower|down|dropp?\w*)\b", re.I)
NEG = re.compile(r"\b(not|never|no longer|failed to|without|hasn't|hadn't|haven't|didn't|doesn't|isn't|wasn't|n't)\b|n't\b", re.I)
SUBJECT = re.compile(r"\b(gross margins?|operating margins?|revenues?|sales)\b", re.I)
PP = D("0.05")          # percentage points a stated margin may differ from the computed one (rounding)
QUARTER_END = re.compile(r"quarter ended\s+(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})", re.I)
MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august", "september",
                                      "october", "november", "december"], 1)}
GAP_DAYS = 45


def direction_of(text: str):
    """'up', 'down' or None for the words after the subject, with a negation flipping the direction. None when both
    directions are named (ambiguous) or neither."""
    up, down = UP.search(text), DOWN.search(text)
    if bool(up) == bool(down):
        return None
    w = up or down
    before = text[max(0, w.start() - 30):w.start()]
    flip = bool(NEG.search(before))
    d = "up" if up else "down"
    return {"up": "down", "down": "up"}[d] if flip else d


def _end_dates(docs: list[Doc]):
    """(entity, period) -> (date, span) from a line `Quarter ended 30 September 2031`."""
    out = {}
    for d in docs:
        ent, per = d.front.get("entity"), d.front.get("period")
        if not ent or not per:
            continue
        for i, ln in enumerate(d.lines, 1):
            m = QUARTER_END.search(ln)
            if m and m.group(2).lower() in MONTHS:
                try:
                    date = dt.date(int(m.group(3)), MONTHS[m.group(2).lower()], int(m.group(1)))
                except ValueError:
                    continue
                from .types import find_period
                out.setdefault((ent, find_period(per) or per), (date, Span(d.name, d.sha256, i, i, norm(ln), d.pages[i - 1] if d.pages else None)))
    return out


def period_calcs(docs: list[Doc], a: str, b: str, period: str) -> list[Calc]:
    """The gap in days between the two companies' quarter-end dates for `period`, counted two ways (calendar dates, and
    Julian Day Numbers: genuinely different algorithms), when both documents state one. Empty otherwise."""
    ends = _end_dates(docs)
    if (a, period) not in ends or (b, period) not in ends:
        return []
    da, db = ends[(a, period)][0], ends[(b, period)][0]
    x = abs((db - da).days)
    y = abs(_jdn(db) - _jdn(da))
    return [Calc("", f"{a} vs {b}", "period_end_gap_days", period, "days between the two stated quarter-end dates (Julian Day Numbers in the expression)", [], D(x), "days",
                 D(x), D(y), x == y, f"abs({_jdn(db)} - {_jdn(da)})")]


def scan(facts: list[Fact], calcs: list[Calc], docs: list[Doc]) -> list[Contradiction]:
    out = []

    def add(kind, detail, a=None, b=None, calc=None, fs=()):
        out.append(Contradiction("", kind, detail, a, b, calc, list(fs)))

    by_key = {}
    for f in facts:
        by_key.setdefault((f.entity, f.metric, f.period), []).append(f)
    for (e, m, p), fs in sorted(by_key.items()):
        vals = {f.value for f in fs}
        if len(vals) < 2 or m.startswith("guidance"):
            continue
        top = choose(facts, e, m, p)[0]
        for f in fs:
            if f.value != top.value and f.currency == top.currency:
                kind = "restatement" if f.restated else "value"
                add(kind, f"{e} {m} for {p}: {top.span.file}:{top.span.line_start} says {top.value}, "
                          f"{f.span.file}:{f.span.line_start} says {f.value}", top.span, f.span, fs=[top.id, f.id])
    cmap = {(c.entity, c.metric, c.period): c for c in calcs}
    for f in facts:                              # stated margin vs margin worked out from the filing's own numbers
        name = {"gross_margin": "gross_margin", "operating_margin": "op_margin"}.get(f.metric)
        c = cmap.get((f.entity, name, f.period)) if name else None
        if c and c.agree and abs(f.value - c.value * 100) > PP:
            add("value", f"{f.entity} {f.metric} for {f.period}: {f.span.file}:{f.span.line_start} states {f.value}%, the filing "
                         f"numbers give {(c.value * 100).quantize(D('0.1'))}% ({c.id})", f.span, None, c.id, [f.id])
    entities = sorted({f.entity for f in facts})
    fact_lines = {(f.span.file, f.span.line_start) for f in facts}
    for d in docs:                               # sentences in notes and transcripts
        if d.klass not in ("transcript", "analyst_note", "user_note"):
            continue
        ent0, per0 = d.front.get("entity"), d.front.get("period")
        from .types import find_period
        per0 = find_period(per0 or "")
        for i in range(d.body_from, len(d.lines) + 1):
            line = d.lines[i - 1]
            if (d.name, i) in fact_lines or line.lstrip().startswith(("#", "|")) or len(line.split()) < 4 or N.is_forward(line):
                continue
            sp = Span(d.name, d.sha256, i, i, norm(line), d.pages[i - 1] if d.pages else None)
            r = N.check(line, entities, ent0, per0, facts, calcs)
            if r and r[0] == "differs":
                ref = r[1]
                if isinstance(ref, Fact):
                    add("note", f"{ref.entity}: {d.name}:{i} says {r[2]}, the filing figure for {ref.period} is {ref.value} "
                                f"({ref.span.file}:{ref.span.line_start})", sp, ref.span, fs=[ref.id])
                else:
                    add("note", f"{ref.entity}: {d.name}:{i} says {r[2]}%, the filing numbers give "
                                f"{(ref.value * 100).quantize(D('0.1'))}% ({ref.id})", sp, None, ref.id)
                continue
            m = SUBJECT.search(line)
            if not m:
                continue
            ent = N.entity_in(line, entities, ent0)
            if not ent:
                continue
            word = m.group(1).lower()
            metric = ("gross_margin_change_yoy" if word.startswith("gross") else "op_margin_change_yoy" if word.startswith("operating")
                      else "growth_yoy")
            c = next((x for x in calcs if x.entity == ent and x.metric == metric), None)
            if c is None or not c.agree or c.value == 0:
                continue
            said = direction_of(line[m.end():])
            if said and ((said == "up" and c.value < 0) or (said == "down" and c.value > 0)):
                add("direction", f"{ent}: {d.name}:{i} says {word} moved {said}; the filing numbers give a year on year change of "
                                 f"{(c.value * 100).quantize(D('0.1'))}{'' if metric == 'growth_yoy' else ' percentage points'} ({c.id}). "
                                 "Word-list match with negation, heuristic.", sp, None, c.id)
    for f in facts:                              # guidance range vs actual
        if not f.metric.endswith("_low"):
            continue
        base = f.metric[len("guidance_"):-len("_low")]
        hi = next((g for g in facts if g.entity == f.entity and g.metric == f"guidance_{base}_high" and g.period == f.period), None)
        act, _ = choose(facts, f.entity, base, f.period)
        if hi and act and not (f.value <= act.value <= hi.value):
            add("guidance", f"{f.entity} {base} for {f.period}: guidance {f.value} to {hi.value} ({f.span.file}:{f.span.line_start}), "
                            f"actual {act.value} ({act.span.file}:{act.span.line_start})", f.span, act.span, fs=[f.id, hi.id, act.id])
    ends = _end_dates(docs)
    for c in calcs:
        if c.metric == "period_end_gap_days" and c.agree and c.value > GAP_DAYS:
            a, b = c.entity.split(" vs ")
            (da, sa), (db, sb) = ends[(a, c.period)], ends[(b, c.period)]
            add("period", f"{c.period} ends {da.isoformat()} for {a} ({sa.file}:{sa.line_start}) and {db.isoformat()} for {b} "
                          f"({sb.file}:{sb.line_start}): {c.value} days apart ({c.id})", sa, sb, c.id)
    for n, c in enumerate(out, 1):
        c.id = f"x{n:02d}"
    return out
