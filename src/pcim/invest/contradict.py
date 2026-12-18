"""Evidence that disagrees, recorded and never resolved. Four scans, all code:

- value / restatement: two different values for one entity, metric and period (a restatement when a line says restated);
- value (stated vs computed): a margin a document states against the margin its own filing numbers give;
- direction: a sentence in a transcript or note that says a margin expanded or contracted, against the sign of the
  calculated year on year change (a small word list, so it is heuristic and says so);
- guidance: a stated range for a period against the actual figure for it.
"""
from __future__ import annotations

import re
from decimal import Decimal as D

from .docs import Doc, norm
from .extract import choose
from .types import Calc, Contradiction, Fact, Span

UP = re.compile(r"\b(expanded|expanding|improved|improving|widened|rose|increased|higher|up)\b", re.I)
DOWN = re.compile(r"\b(contracted|contracting|declined|fell|narrowed|compressed|decreased|lower|down)\b", re.I)
MARGIN = re.compile(r"\b(gross|operating)\s+margins?\b", re.I)
PP = D("0.05")          # percentage points a stated margin may differ from the computed one (rounding)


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
            if f.value != top.value:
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
    for d in docs:                               # direction words against the sign of the change
        ent = d.front.get("entity")
        if d.klass not in ("transcript", "analyst_note", "user_note") or not ent:
            continue
        for i in range(d.body_from, len(d.lines) + 1):
            line = d.lines[i - 1]
            m = MARGIN.search(line)
            if not m:
                continue
            c = next((x for x in calcs if x.entity == ent and x.metric == ("gross_margin_change_yoy" if m.group(1).lower() == "gross" else "op_margin_change_yoy")), None)
            if c is None or not c.agree or c.value == 0:
                continue
            up, down = bool(UP.search(line)), bool(DOWN.search(line))
            if (up and not down and c.value < 0) or (down and not up and c.value > 0):
                sp = Span(d.name, d.sha256, i, i, norm(line), d.pages[i - 1] if d.pages else None)
                add("direction", f"{ent}: {d.name}:{i} says the {m.group(1).lower()} margin moved "
                                 f"{'up' if up else 'down'}; the filing numbers give a year on year change of "
                                 f"{(c.value * 100).quantize(D('0.1'))} percentage points ({c.id}). Word-list match, heuristic.", sp, None, c.id)
    for f in facts:                              # guidance range vs actual
        if not f.metric.endswith("_low"):
            continue
        base = f.metric[len("guidance_"):-len("_low")]
        hi = next((g for g in facts if g.entity == f.entity and g.metric == f"guidance_{base}_high" and g.period == f.period), None)
        act, _ = choose(facts, f.entity, base, f.period)
        if hi and act and not (f.value <= act.value <= hi.value):
            add("guidance", f"{f.entity} {base} for {f.period}: guidance {f.value} to {hi.value} ({f.span.file}:{f.span.line_start}), "
                            f"actual {act.value} ({act.span.file}:{act.span.line_start})", f.span, act.span, fs=[f.id, hi.id, act.id])
    for n, c in enumerate(out, 1):
        c.id = f"x{n:02d}"
    return out
