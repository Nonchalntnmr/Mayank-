"""Text from a PDF paper, as passages a researcher's notes can hold.

`pip install "contextual-intelligence[pdf]"` brings the one reader used here (pypdf, pure Python,
pinned in requirements-lock.txt). Without it, `passages` says so instead of failing.

A PDF's text comes out a line at a time with words hyphenated across lines and no blank line between
paragraphs, so a paragraph-per-item split would give one item per page or one per line. Instead the
lines are joined, the reference list at the end is cut (citations are not claims to test against),
and the text is cut into passages of a few sentences each. Scanned PDFs have no text layer: they are
reported as such, never guessed at (no OCR here).
"""
from __future__ import annotations

import re
from pathlib import Path

MAX_PAGES = 300
MAX_CHARS = 600_000         # text kept from one PDF, before cutting into passages
PASSAGE_CHARS = 900         # a passage ends at the first sentence end past this length
MAX_PASSAGES = 120          # passages kept from one PDF

_REFS = re.compile(r"^\s*(?:\d+\.?\s*)?(references|bibliography|literature cited|works cited)\s*:?\s*$",
                   re.IGNORECASE | re.MULTILINE)
_SENTENCE_END = re.compile(r"(?<=[.!?])[\"')\]]?\s+(?=[A-Z0-9(\[\"'])")


def available() -> bool:
    try:
        import pypdf  # noqa: F401
    except ImportError:
        return False
    return True


def _cut_references(text: str) -> str:
    """Drop the reference list: the LAST heading named like one, if it sits in the back half."""
    last = None
    for m in _REFS.finditer(text):
        last = m
    if last and last.start() > len(text) * 0.5:
        return text[:last.start()]
    return text


def _join_lines(page: str) -> str:
    out: list[str] = []
    for line in page.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = " ".join(line.split())
        if not line:
            continue
        if out and out[-1].endswith("-") and line[:1].islower():
            out[-1] = out[-1][:-1] + line          # "contra-" + "diction"
        else:
            out.append(line)
    return " ".join(out)


def _cut(text: str) -> list[str]:
    parts, cur = [], ""
    for s in _SENTENCE_END.split(text):
        s = s.strip()
        if not s:
            continue
        cur = f"{cur} {s}" if cur else s
        if len(cur) >= PASSAGE_CHARS:
            parts.append(cur)
            cur = ""
    if cur:
        if parts and len(cur) < PASSAGE_CHARS // 4:
            parts[-1] = f"{parts[-1]} {cur}"
        else:
            parts.append(cur)
    # one sentence can run past any limit (tables flattened to text): hard-cut what is left over
    out = []
    for p in parts:
        while len(p) > PASSAGE_CHARS * 3:
            out.append(p[:PASSAGE_CHARS * 2])
            p = p[PASSAGE_CHARS * 2:]
        out.append(p)
    return out


def text_of(path: Path) -> str:
    """The text layer of a PDF, line breaks kept (pypdf). Raises ImportError without the reader."""
    from pypdf import PdfReader
    reader = PdfReader(str(path), strict=False)
    if reader.is_encrypted:
        try:
            if not reader.decrypt(""):
                raise ValueError("encrypted")
        except Exception as e:  # noqa: BLE001 — any failure to open an encrypted file is the same answer
            raise ValueError("encrypted") from e
    pages, size = [], 0
    for page in reader.pages[:MAX_PAGES]:
        t = page.extract_text() or ""
        pages.append(t)
        size += len(t)
        if size >= MAX_CHARS:
            break
    return "\n\n".join(pages)[:MAX_CHARS]


def passages(path: Path) -> tuple[list[str], str]:
    """(passages, problem). problem is "" when text came out, else one of: no reader, encrypted,
    no text (a scan, or images only), unreadable."""
    try:
        raw = text_of(path)
    except ImportError:
        return [], "no reader"
    except ValueError as e:
        return [], "encrypted" if str(e) == "encrypted" else "unreadable"
    except Exception:  # noqa: BLE001 — a malformed PDF is the file's problem; report it, never crash
        return [], "unreadable"
    raw = _cut_references(raw)
    text = " ".join(_join_lines(p) for p in raw.split("\n\n"))
    text = " ".join(text.split())
    if len(re.findall(r"[A-Za-z]{3,}", text)) < 20:
        return [], "no text"
    return _cut(text)[:MAX_PASSAGES], ""
