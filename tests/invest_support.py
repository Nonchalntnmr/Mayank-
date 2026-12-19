"""Shared helpers for the investment-memo tests: the fictional fixture folder and a runner with a temp home."""
from __future__ import annotations

import shutil
from pathlib import Path

FIX = Path(__file__).parent / "fixtures" / "invest" / "fictional_pair"
Q = "Is Northwind Quillworks a better buy than its peer after the last quarter?"
NWQ, BMD = "Northwind Quillworks", "Brightmere Dynamics"


def folder(tmp_path, edits=None, name="docs") -> Path:
    """A copy of the fixture folder with optional edits: {file: [(old, new), ...]}."""
    dst = tmp_path / f"{name}{len(list(tmp_path.glob(name + '*')))}"
    shutil.copytree(FIX, dst)
    for f, pairs in (edits or {}).items():
        t = (dst / f).read_text()
        for old, new in pairs:
            assert old in t, (f, old)
            t = t.replace(old, new)
        (dst / f).write_text(t)
    return dst


def run(tmp_path, monkeypatch, edits=None, question=Q, **kw):
    from pcim.invest import run as R
    monkeypatch.setenv("PCIM_HOME", str(tmp_path / "home"))
    kw.setdefault("yes", True)
    kw.setdefault("save", False)
    return R.run_memo(folder(tmp_path, edits), question, **kw)


def calc(rec, entity, metric, period="Q3 FY2031"):
    return next(c for c in rec["calcs"] if c.entity == entity and c.metric == metric and c.period == period)
