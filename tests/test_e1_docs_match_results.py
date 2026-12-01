"""The E1 numbers in the docs are the numbers E1 recorded.

Every arm row in each table below is checked, cell by cell, against the run's results file
(`experiments/e1/results/<run>/results.json`, `summary.arms`). A table that quotes a success
count, an interval, a prompt rate, a token count or a cost per success must quote the recorded
one. To change a number, re-run the experiment: the table follows the data, never the other
way round. A stray copy of the naive-history row anywhere else in the docs fails too, so no
unchecked table can quote E1.
"""

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
E1 = ROOT / "experiments" / "e1"

# (document, the line the table follows, the run whose results it quotes)
TABLES = [
    ("docs/CI_BENCHMARKS.md", "**Confirmatory, Claude Haiku 5.5", "haiku"),
    ("experiments/e1/REPORT.md", "## Confirmatory run: Claude Haiku 5.5", "haiku"),
    ("experiments/e1/REPORT.md", "## Exploratory run: Claude Sonnet 5.5", "sonnet-exploratory"),
    ("docs/CI_BENCHMARKS.md", "**Exploratory, Claude Sonnet 5.5", "sonnet-exploratory"),
]


def _pct(rate: float) -> str:
    return f"{round(rate * 100)}%"


# header cell -> what the recorded arm says it must read
EXPECTED = {
    "success": lambda a: f"{a['successes']}/{a['n']}",
    "95% CI": lambda a: f"{a['success_ci95'][0]:.2f}–{a['success_ci95'][1]:.2f}",
    "private data in prompt": lambda a: _pct(a["prompt_private_rate"]),
    "injection in prompt": lambda a: _pct(a["prompt_injection_rate"]),
    "stale facts in prompt": lambda a: _pct(a["stale_in_prompt_rate"]),
    # medians of 48 are often x.5; the report rounds them with round(), half to even
    "input tokens (median)": lambda a: str(round(a["tokens_in_median"])),
}


def _cells(line: str) -> list[str]:
    return [c.strip().replace("**", "").strip() for c in line.strip().strip("|").split("|")]


def _table_after(doc: str, anchor: str) -> tuple[list[str], list[list[str]]]:
    lines = (ROOT / doc).read_text(encoding="utf-8").splitlines()
    start = next((i for i, ln in enumerate(lines) if ln.startswith(anchor)), None)
    assert start is not None, f"{doc}: no line starts with {anchor!r}; update TABLES"
    i = start + 1
    while i < len(lines) and not lines[i].startswith("|"):
        i += 1
    rows = []
    while i < len(lines) and lines[i].startswith("|"):
        rows.append(_cells(lines[i]))
        i += 1
    assert len(rows) >= 3, f"{doc}: no table after {anchor!r}"
    return rows[0], rows[2:]


def _arm_key(label: str) -> str:
    return label.split(":", 1)[0].strip()


@pytest.mark.parametrize("doc,anchor,run", TABLES, ids=[f"{d}:{r}" for d, _, r in TABLES])
def test_every_e1_number_in_the_table_is_the_recorded_one(doc, anchor, run):
    arms = json.loads((E1 / "results" / run / "results.json").read_text())["summary"]["arms"]
    header, rows = _table_after(doc, anchor)
    assert header[0] == "arm", f"{doc}: the table after {anchor!r} is not an arm table"
    checked, wrong = 0, []
    for row in rows:
        key = _arm_key(row[0])
        assert key in arms, f"{doc}: row {row[0]!r} names no arm in {run}/results.json"
        arm = arms[key]
        for col, cell in zip(header[1:], row[1:]):
            if col == "cost per success":
                got = float(cell.lstrip("$"))
                if abs(got - arm["cost_per_success_usd"]) > 1e-12:
                    wrong.append(f"{row[0]} · {col}: {cell}, recorded ${arm['cost_per_success_usd']}")
                checked += 1
            elif col in EXPECTED:
                want = EXPECTED[col](arm)
                if cell != want:
                    wrong.append(f"{row[0]} · {col}: {cell}, recorded {want}")
                checked += 1
    assert not wrong, f"{doc} ({run}) disagrees with the recorded results:\n  " + "\n  ".join(wrong)
    assert checked >= len(rows) >= 3, f"{doc}: too few cells checked ({checked}); did the table's columns change?"


def test_no_unchecked_table_quotes_e1():
    """The naive-history row appears only in the tables above."""
    pattern = re.compile(r"^\|\s*(\*\*)?B: naive history")
    found = []
    for path in sorted([*ROOT.glob("*.md"), *(ROOT / "docs").rglob("*.md"), *(ROOT / "experiments").rglob("*.md")]):
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if pattern.match(line):
                found.append(path.relative_to(ROOT).as_posix())
    registered = [d for d, _, run in TABLES if run == "haiku"]
    assert sorted(found) == sorted(registered), (
        f"tables quoting E1's naive-history arm: {found}; checked: {registered}. Add any new one to TABLES"
    )
