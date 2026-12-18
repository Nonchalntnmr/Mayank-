"""The user's folder as line-numbered documents. Only the folder named is read; nothing else, no network.

A line's number is its 1-based position in the file as written, so a citation `file:line` can be opened and checked by
eye. A PDF is read page by page (pdftext), and its lines are numbered within the page.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

TEXT_EXT = (".md", ".txt", ".csv")
MAX_BYTES = 2_000_000
SKIP_DIRS = {".mayank-memo"}
CLASSES = ("filing", "transcript", "analyst_note", "user_note", "price_note")
CLASS_RANK = {"filing": 3, "price_note": 3, "transcript": 2, "analyst_note": 1, "user_note": 1}


@dataclass
class Doc:
    name: str
    sha256: str
    lines: list
    pages: list = field(default_factory=list)       # page of each line, for a PDF
    front: dict = field(default_factory=dict)
    body_from: int = 1                              # first line number after the front matter
    problem: str | None = None

    @property
    def text(self) -> str:
        return "\n".join(self.lines)

    @property
    def klass(self) -> str:
        c = str(self.front.get("class", "")).strip().lower().replace("-", "_").replace(" ", "_")
        return c if c in CLASSES else "user_note"


def _front(lines: list[str]) -> tuple[dict, int]:
    """A block of `key: value` lines between two lines of `---` near the top."""
    for i, ln in enumerate(lines[:6]):
        if ln.strip() == "---":
            out = {}
            for j in range(i + 1, min(len(lines), i + 14)):
                s = lines[j].strip()
                if s == "---":
                    return out, j + 2
                k, _, v = s.partition(":")
                if v:
                    out[k.strip().lower()] = v.strip()
            break
    return {}, 1


def load_folder(path) -> tuple[list[Doc], dict]:
    """Every readable document under `path`, in name order, and what was left out and why."""
    root = Path(path).expanduser()
    docs, left_out = [], {}
    for f in sorted(root.rglob("*")):
        rel = f.relative_to(root)
        if not f.is_file() or f.is_symlink() or any(p.startswith(".") or p in SKIP_DIRS for p in rel.parts):
            continue
        ext = f.suffix.lower()
        if ext not in TEXT_EXT + (".pdf",):
            left_out["other kind"] = left_out.get("other kind", 0) + 1
            continue
        if f.stat().st_size > MAX_BYTES:
            left_out["too big"] = left_out.get("too big", 0) + 1
            continue
        data = f.read_bytes()
        sha = hashlib.sha256(data).hexdigest()
        if ext == ".pdf":
            from .. import pdftext
            if not pdftext.available():
                left_out["pdf: no reader"] = left_out.get("pdf: no reader", 0) + 1
                continue
            lines, pages = [], []
            for n, pg in enumerate(pdftext.page_texts(f), 1):
                for ln in pg.splitlines():
                    lines.append(ln)
                    pages.append(n)
            if not any(x.strip() for x in lines):
                left_out["pdf: no text"] = left_out.get("pdf: no text", 0) + 1
                continue
            docs.append(Doc(rel.as_posix(), sha, lines, pages))
            continue
        lines = data.decode("utf-8", errors="replace").replace("\r\n", "\n").split("\n")
        if lines and lines[-1] == "":
            lines.pop()
        front, body = _front(lines)
        docs.append(Doc(rel.as_posix(), sha, lines, [], front, body))
    return docs, left_out


def reader(docs: list[Doc]):
    """`read(name)` for grounding.check: the text of a file in the folder, or None."""
    by = {d.name: d.text for d in docs}
    return by.get


_WS = re.compile(r"\s+")


def norm(s: str) -> str:
    return _WS.sub(" ", str(s)).strip()
