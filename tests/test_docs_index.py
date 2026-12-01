"""docs/README.md lists every file under docs/ exactly once, and nothing that is missing."""

import re
from pathlib import Path

DOCS = Path(__file__).resolve().parent.parent / "docs"
INDEX = DOCS / "README.md"


def _listed():
    # the first backticked docs/ path on each bullet line is the entry
    out = []
    for line in INDEX.read_text().splitlines():
        m = re.match(r"- `(docs/[^`]+)`", line)
        if m:
            out.append(m.group(1))
    return out


def test_every_doc_listed_exactly_once():
    files = sorted(
        p.relative_to(DOCS.parent).as_posix()
        for p in DOCS.rglob("*")
        if p.is_file() and p != INDEX and "__pycache__" not in p.parts
    )
    listed = _listed()
    assert sorted(listed) == files


def test_every_listed_path_exists():
    root = DOCS.parent
    missing = [p for p in _listed() if not (root / p).is_file()]
    assert missing == []
