"""Text from a PDF paper, as passages a researcher's notes can hold.

`pip install "contextual-intelligence[pdf]"` brings the one reader used here (pypdf, pure Python,
pinned in requirements-lock.txt). Without it, `passages` says so instead of failing.

A PDF's text comes out a line at a time with words hyphenated across lines and no blank line between
paragraphs, so a paragraph-per-item split would give one item per page or one per line. Instead:
- the text is normalized (NFKC: the "ﬁ" ligature becomes "fi"), page numbers and lines repeated on many
  pages (running headers, footers) are dropped;
- lines are joined; a word broken across lines is rejoined, but a real hyphen ("self-attention") is kept
  when the paper itself writes the word that way or both halves are words of the paper;
- the reference list is cut (citations are not claims to test against), but an appendix or supplement that
  follows it is kept;
- the text is cut into passages of a few sentences each; a figure or table caption starts a passage of its own.
Scanned PDFs have no text layer: they are reported as such, never guessed at (no OCR here).
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter
from pathlib import Path

MAX_PAGES = 300
MAX_CHARS = 600_000         # text kept from one PDF, before cutting into passages
PASSAGE_CHARS = 900         # a passage ends at the first sentence end past this length
MAX_PASSAGES = 120          # passages kept from one PDF

_REFS = re.compile(r"^\s*(?:\d+\.?\s*)?(references|bibliography|literature cited|works cited|refer[eê]ncias"
                   r"|referencias|bibliograf[ií]a|r[ée]f[ée]rences|bibliographie|literatur(?:verzeichnis)?)\s*:?\s*$",
                   re.IGNORECASE | re.MULTILINE)
_APPENDIX = re.compile(r"^\s*(?:[A-Z]\.?\s+)?(appendix|appendices|supplementary (?:material|information|methods)"
                       r"|supplemental (?:material|information)|supporting information|ap[eê]ndice|anexo)\b"
                       r"|(?-i:^A\.?[ \t]+[A-Z][a-z]+(?:[ \t]+[A-Za-z]+){0,6}[ \t]*$)",     # "A Additional Details"
                       re.IGNORECASE | re.MULTILINE)
_SENT_END = re.compile(r"[.!?][\"')\]»”]?\s+")
_STARTERS = "0123456789([\"'«¿¡“"
_CAPTION = re.compile(r"\s(?=(?:Figure|Fig\.|Table|Tabela|Tabla|Figura)\s+[A-Z]?\d+[.:])")
_WORD = re.compile(r"[^\W\d_]+")


def available() -> bool:
    try:
        import pypdf  # noqa: F401
    except ImportError:
        return False
    return True


def _cut_references(text: str) -> str:
    """Drop the reference list: from the LAST heading named like one, if it sits in the back half, up to an
    appendix or supplement heading after it (kept), else to the end."""
    last = None
    for m in _REFS.finditer(text):
        last = m
    if not last or last.start() <= len(text) * 0.5:
        return text
    app = _APPENDIX.search(text, last.end())
    return text[:last.start()] + ("\n\n" + text[app.start():] if app else "")


def _clean_pages(pages: list[str]) -> list[list[str]]:
    """Each page as its lines: normalized, without page numbers or lines repeated on at least three pages and on
    a third of them (running headers and footers)."""
    split = [[x for x in (" ".join(unicodedata.normalize("NFKC", ln).split()) for ln in p.replace("\r", "\n").split("\n"))
              if x] for p in pages]
    edge = lambda lines: set(lines[:2] + lines[-2:])                     # noqa: E731 — headers and footers only
    counts = Counter(ln for lines in split for ln in edge(lines) if len(ln) < 120)
    repeated = {ln for ln, n in counts.items() if n >= 3 and n >= len(split) / 3}
    return [[ln for i, ln in enumerate(lines)
             if not ((i < 2 or i >= len(lines) - 2) and ln in repeated) and not re.fullmatch(r"\d{1,4}", ln)]
            for lines in split]


def _join(lines: list[str], vocab: set[str], text_lower: str) -> str:
    out: list[str] = []
    for line in lines:
        if out and out[-1].endswith("-") and line[:1].islower():
            head = _WORD.findall(out[-1][:-1])
            tail = _WORD.findall(line)
            a, b = (head[-1] if head else ""), (tail[0] if tail else "")
            keep = (f"{a}-{b}".lower() in text_lower) if a and b else False
            if not keep and (a + b).lower() not in vocab:
                keep = a.lower() in vocab and b.lower() in vocab and len(a) > 2
            out[-1] = out[-1] + line if keep else out[-1][:-1] + line     # "self-" + "attention" / "contra-" + "diction"
        else:
            out.append(line)
    return " ".join(out)


def _sentences(text: str) -> list[str]:
    """Split after . ! ? when the next character starts a sentence in any script (an uppercase letter, a digit,
    an opening quote or bracket, ¿ ¡); a caption starts one too."""
    out, start = [], 0
    for m in _SENT_END.finditer(text):
        nxt = text[m.end():m.end() + 1]
        if nxt and (nxt.isupper() or nxt in _STARTERS):
            out.append(text[start:m.end()].strip())
            start = m.end()
    out.append(text[start:].strip())
    return [piece for s in out for piece in _CAPTION.split(s) if piece.strip()]


def _cut(text: str) -> list[str]:
    parts, cur = [], ""
    for s in _sentences(text):
        if _CAPTION.match(" " + s) and cur:          # a caption closes the passage before it
            parts.append(cur)
            cur = ""
        cur = f"{cur} {s}" if cur else s
        if len(cur) >= PASSAGE_CHARS:
            parts.append(cur)
            cur = ""
    if cur:
        if parts and len(cur) < PASSAGE_CHARS // 4 and not _CAPTION.match(" " + cur):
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


def page_texts(path: Path) -> list[str]:
    """The text layer of a PDF, page by page (pypdf). Raises ImportError without the reader."""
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
    return pages


def read(path: Path) -> dict:
    """{"passages", "problem", "cut", "dois"}: problem is "" when text came out, else one of: no reader, encrypted,
    no text (a scan, or images only), unreadable. cut: passages past MAX_PASSAGES that were left out."""
    try:
        pages = page_texts(path)
    except ImportError:
        return {"passages": [], "problem": "no reader", "cut": 0}
    except ValueError as e:
        return {"passages": [], "problem": "encrypted" if str(e) == "encrypted" else "unreadable", "cut": 0}
    except Exception:  # noqa: BLE001 — a malformed PDF is the file's problem; report it, never crash
        return {"passages": [], "problem": "unreadable", "cut": 0}
    from .retractions import extract_dois
    dois = sorted(extract_dois("\n".join(pages)))[:2000]       # the paper's own and its reference list's
    lines = _clean_pages(pages)
    raw = _cut_references("\n\n".join("\n".join(p) for p in lines))[:MAX_CHARS]
    low = raw.lower()
    vocab = set(_WORD.findall(re.sub(r"\S*-\n\S*", " ", low)))      # the paper's words, not the broken halves
    text = " ".join(_join(block.split("\n"), vocab, low) for block in raw.split("\n\n"))
    text = " ".join(text.split())
    if len(re.findall(r"[^\W\d_]{3,}", text)) < 20:
        return {"passages": [], "problem": "no text", "cut": 0, "dois": dois}
    parts = _cut(text)
    return {"passages": parts[:MAX_PASSAGES], "problem": "", "cut": max(0, len(parts) - MAX_PASSAGES), "dois": dois}


def passages(path: Path) -> tuple[list[str], str]:
    """(passages, problem): see read."""
    r = read(path)
    return r["passages"], r["problem"]
