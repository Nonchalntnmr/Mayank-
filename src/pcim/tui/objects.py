"""Answers drawn as objects, not raw Markdown: headings, paragraphs, lists, code, tables and quotes each have their own
form, and the verification that came with the answer is drawn under it, in words as well as colour.

lines() returns screen lines, each at most `width` characters wide on screen."""
from __future__ import annotations

import re

from . import design as D
from .protocol import Turn, short

ANSI = re.compile(r"\x1b\[[0-9;]*m")


def visible(s: str) -> int:
    return len(ANSI.sub("", s))


def inline(text: str, base: tuple) -> str:
    """**bold**, `code` and *emphasis*, as type, never as asterisks."""
    out, pos = [], 0
    for m in re.finditer(r"\*\*(.+?)\*\*|`([^`]+)`|(?<![\w*])\*([^*\n]+)\*(?![\w*])", text):
        out.append(D.fg(base) + text[pos:m.start()])
        if m.group(1) is not None:
            out.append(D.BOLD + D.fg(D.PLAT) + m.group(1) + D.RESET)
        elif m.group(2) is not None:
            out.append(D.fg(D.CYAN) + m.group(2))
        else:
            out.append(D.ITALIC + D.fg(base) + m.group(3) + D.RESET)
        pos = m.end()
    out.append(D.fg(base) + text[pos:])
    return "".join(out) + D.RESET


def _plain(text: str) -> str:
    return re.sub(r"\*\*(.+?)\*\*|`([^`]+)`", lambda m: m.group(1) or m.group(2), text)


def _wrap(text: str, width: int, base: tuple, first: str = "", rest: str = "") -> list[str]:
    """Wrap by what is seen (markers removed), then style each line: a marker never splits across lines."""
    words, lines_, cur = text.split(), [], ""
    pre = len(ANSI.sub("", first))
    for word in words:
        cand = (cur + " " + word).strip()
        if len(_plain(cand)) + pre > width and cur:
            lines_.append(cur)
            cur, pre = word, len(ANSI.sub("", rest))
        else:
            cur = cand
    if cur:
        lines_.append(cur)
    return [(first if i == 0 else rest) + inline(ln, base) for i, ln in enumerate(lines_)] or [first]


def _table(rows: list[list[str]], width: int) -> list[str]:
    n = max(len(r) for r in rows)
    rows = [r + [""] * (n - len(r)) for r in rows]
    widths = [max(len(_plain(r[i])) for r in rows) for i in range(n)]
    while sum(widths) + 3 * (n - 1) > width and max(widths) > 6:
        widths[widths.index(max(widths))] -= 1
    out = []
    for k, r in enumerate(rows):
        cells = []
        for i, c in enumerate(r):
            c = _plain(c)
            c = c if len(c) <= widths[i] else c[:widths[i] - 1] + "…"
            cells.append((D.BOLD + D.fg(D.INK2) if k == 0 else D.fg(D.INK)) + c.ljust(widths[i]) + D.RESET)
        out.append((D.fg(D.LINE2) + " │ " + D.RESET).join(cells))
        if k == 0:
            out.append(D.fg(D.LINE2) + "─┼─".join("─" * x for x in widths) + D.RESET)
    return out


def lines(text: str, width: int) -> list[str]:
    """An answer's text as objects."""
    width = max(20, width)
    out: list[str] = []
    src = (text or "").replace("\r", "").split("\n")
    i = 0
    while i < len(src):
        ln = src[i]
        s = ln.strip()
        if s.startswith("```"):                                             # code: its own panel, never wrapped
            i += 1
            while i < len(src) and not src[i].strip().startswith("```"):
                code = src[i].replace("\t", "    ")
                code = code if len(code) <= width - 4 else code[:width - 5] + "…"
                out.append(D.bg(D.PANEL) + D.fg(D.CYAN) + "  " + code.ljust(width - 2) + D.RESET)
                i += 1
            i += 1
            continue
        if s.startswith("|") and s.endswith("|"):                           # a table
            rows = []
            while i < len(src) and src[i].strip().startswith("|"):
                cells = [c.strip() for c in src[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                    rows.append(cells)
                i += 1
            if rows:
                out += _table(rows, width)
            continue
        if re.match(r"#{1,6}\s", s):                                         # a heading
            out.append("")
            out += _wrap(s.lstrip("#").strip(), width, D.COPPER, first=D.BOLD)
            i += 1
            continue
        m = re.match(r"([-*•]|\d+[.)])\s+(.*)", s)
        if m:                                                                # a list item
            mark = "·" if not m.group(1)[0].isdigit() else m.group(1)
            indent = "  " * min(3, (len(ln) - len(ln.lstrip())) // 2)
            out += _wrap(m.group(2), width, D.INK, first=indent + D.fg(D.COPPER) + mark + " " + D.RESET,
                         rest=indent + " " * (len(mark) + 1))
            i += 1
            continue
        if s.startswith(">"):                                                # a quotation
            out += _wrap(s.lstrip("> "), width - 2, D.INK2, first=D.fg(D.COPPER) + "▏ " + D.RESET,
                         rest=D.fg(D.COPPER) + "▏ " + D.RESET)
            i += 1
            continue
        if not s:
            if out and out[-1] != "":
                out.append("")
            i += 1
            continue
        out += _wrap(s, width, D.INK)
        i += 1
    while out and out[-1] == "":
        out.pop()
    while out and out[0] == "":
        out.pop(0)
    return out


VERDICT = {  # how the answer was checked, said in words: colour is never the only sign
    "verified": ("✓", "verified", "computed here and checked a second way", "PLAT"),
    "tested": ("✓", "tested", "its own tests ran and passed", "PLAT"),
    "checked": ("✓", "checked", "every stated requirement measured", "PLAT"),
    "grounded": ("✓", "grounded", "every quote found again in its source", "PLAT"),
    "corroborated": ("≈", "two models agree", "agreement, not evidence", "INK2"),
    "disputed": ("⚠", "two models disagree", "neither answer is vouched for", "AMBER"),
    "unchecked": ("○", "not checked", "nothing could check this answer", "INK3"),
    "unverified": ("○", "not verified", "a check did not pass", "INK3"),
    "failed": ("✕", "failed", "a check said no", "REC"),
    "not in the files": ("○", "not in the files", "the files do not say", "INK3"),
}


def verdict(turn: Turn, width: int, pending: bool) -> list[str]:
    if turn.error:
        return [D.paint("✕ " + turn.error[:width - 2], D.REC)]
    if turn.label is None:
        return [D.paint("○ checking…" if pending else "○ no check reported", D.INK3)] if turn.answer else []
    sym, word, how, col = VERDICT.get(turn.label, ("○", turn.label, "", "INK3"))
    rgb = getattr(D, col)
    out = [D.BOLD + D.fg(rgb) + f"{sym} {word}" + D.RESET + D.fg(D.INK3) + (f"  ·  {how}" if how else "") + D.RESET]
    if turn.label == "disputed" and turn.second:
        out.append(D.fg(D.AMBER) + "  the other model: " + D.RESET
                   + inline(" ".join(str(turn.second.get("text") or "").split())[:max(10, width - 20)], D.INK2))
    return out


def receipt(turn: Turn) -> str:
    bits = []
    if turn.memory:
        bits.append(f"{len(turn.memory)} from memory")
    if turn.arms:
        bits.append(" + ".join(short(a) for a in turn.arms))
    elif turn.plan == "local":
        bits.append("no model")
    if turn.ms is not None:
        bits.append(f"{turn.ms / 1000:.1f} s")
    if turn.cost:
        bits.append(f"${turn.cost:.4f}")
    return D.fg(D.INK3) + "   ".join(bits) + D.RESET if bits else ""


def why(turn: Turn, width: int) -> list[str]:
    """The receipt behind an answer: what memory it used, which models, every check and how it was made."""
    out = [D.BOLD + D.fg(D.COPPER) + "Receipt" + D.RESET]
    if turn.memory:
        out.append(D.fg(D.INK2) + "Memory it drew on (relevance · age)" + D.RESET)
        for m in turn.memory:
            out += _wrap(f"{float(m.get('score') or 0):.2f} · {float(m.get('age_days') or 0):.0f} d · {m.get('label') or ''}",
                         width - 2, D.INK3, first="  ", rest="  ")
    if turn.arms:
        out.append(D.fg(D.INK2) + "Models asked: " + D.RESET + D.fg(D.INK) + ", ".join(turn.arms) + D.RESET)
    if turn.checks:
        out.append(D.fg(D.INK2) + "Checks" + D.RESET)
        for c in turn.checks:
            mark = D.paint("✓", D.PLAT) if c.get("ok") else D.paint("✕", D.AMBER)
            out += _wrap(f"{c.get('name')}: {c.get('how') or ''}", width - 4, D.INK3, first="  " + mark + " ", rest="    ")
    if turn.run:
        out.append(D.fg(D.INK3) + f"run {turn.run} · mayank show {turn.run}" + D.RESET)
    return out
