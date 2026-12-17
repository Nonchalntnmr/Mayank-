"""A cell buffer that writes only what changed since the last frame.

Colour depth follows the terminal: 24-bit when it says so (COLORTERM=truecolor|24bit, or a terminal known to
support it), else the xterm 256-colour cube, else none (NO_COLOR, TERM=dumb). The page's background is painted
only in 24-bit mode, where it can be exact; elsewhere the terminal's own background stays.
"""
from __future__ import annotations

import os
import unicodedata

from .design import P

TRUECOLOR_TERMS = ("iTerm.app", "WezTerm", "vscode", "ghostty", "Hyper", "kitty", "Tabby", "rio", "WarpTerminal")


def color_depth(env=None) -> int:
    env = os.environ if env is None else env
    if env.get("NO_COLOR") or env.get("TERM") == "dumb":
        return 0
    if env.get("MAYANK_COLOR") in ("24", "256", "0"):
        return int(env["MAYANK_COLOR"])
    if env.get("COLORTERM", "").lower() in ("truecolor", "24bit"):
        return 24
    if env.get("TERM_PROGRAM") in TRUECOLOR_TERMS or "kitty" in env.get("TERM", "") or env.get("WT_SESSION"):
        return 24
    return 256


def _cube(v: int) -> int:
    return 0 if v < 48 else 1 if v < 115 else (v - 35) // 40


def rgb256(r: int, g: int, b: int) -> int:
    cr, cg, cb = _cube(r), _cube(g), _cube(b)
    cube = 16 + 36 * cr + 6 * cg + cb
    lv = [0, 95, 135, 175, 215, 255]
    dc = (lv[cr] - r) ** 2 + (lv[cg] - g) ** 2 + (lv[cb] - b) ** 2
    grey = max(0, min(23, round((r + g + b) / 3 - 8) // 10))
    gv = 8 + grey * 10
    dg = (gv - r) ** 2 + (gv - g) ** 2 + (gv - b) ** 2
    return 232 + grey if dg < dc else cube


def cw(ch: str) -> int:
    if unicodedata.combining(ch):
        return 0
    return 2 if unicodedata.east_asian_width(ch) in "WF" else 1


class Screen:
    def __init__(self, cols: int, rows: int, depth: int = 24, paint_bg: bool = True):
        self.depth = depth
        self.paint_bg = paint_bg and depth == 24
        self.resize(cols, rows)

    def resize(self, cols: int, rows: int) -> None:
        self.cols, self.rows = max(1, cols), max(1, rows)
        self.cells = [[(" ", None, False, False)] * self.cols for _ in range(self.rows)]
        self.prev = None   # force a full paint

    def clear(self) -> None:
        blank = (" ", None, False, False)
        for r in range(self.rows):
            self.cells[r] = [blank] * self.cols

    def put(self, row: int, col: int, text: str, fg=None, bold: bool = False, ul: bool = False, limit: int | None = None) -> int:
        """Write text at (row, col); returns the column after it. Clipped at the edge (or `limit`)."""
        if row < 0 or row >= self.rows:
            return col
        end = self.cols if limit is None else min(self.cols, limit)
        line = self.cells[row]
        for ch in text:
            w = cw(ch)
            if w == 0:
                continue
            if col + w > end:
                break
            if col >= 0:
                line[col] = (ch, fg, bold, ul)
                if w == 2 and col + 1 < self.cols:
                    line[col + 1] = ("", fg, bold, ul)
            col += w
        return col

    def spans(self, row: int, col: int, spans, limit: int | None = None) -> int:
        for text, st in spans:
            fg, bold, ul = (st + (False, False))[:3] if isinstance(st, tuple) else (st, False, False)
            col = self.put(row, col, text, fg, bold, ul, limit)
        return col

    def _sgr(self, fg, bold, ul) -> str:
        parts = ["0"]
        if bold:
            parts.append("1")
        if ul:
            parts.append("4")
        if self.depth == 24:
            if fg:
                parts.append("38;2;%d;%d;%d" % fg)
            if self.paint_bg:
                parts.append("48;2;%d;%d;%d" % P.bg)
        elif self.depth == 256 and fg:
            parts.append("38;5;%d" % rgb256(*fg))
        return "\x1b[" + ";".join(parts) + "m"

    def frame(self) -> str:
        """The escape codes that bring the terminal from the last frame to this one."""
        out = []
        full = self.prev is None
        if full:
            out.append(self._sgr(None, False, False) + "\x1b[2J")
        cur_style = None
        for r in range(self.rows):
            row = self.cells[r]
            old = None if full else self.prev[r]
            c = 0
            pos = None
            while c < self.cols:
                cell = row[c]
                if old is not None and old[c] == cell:
                    c += 1
                    continue
                if cell[0] == "":   # second half of a wide character
                    c += 1
                    continue
                if pos != (r, c):
                    out.append("\x1b[%d;%dH" % (r + 1, c + 1))
                style = (cell[1], cell[2], cell[3])
                if style != cur_style:
                    out.append(self._sgr(*style))
                    cur_style = style
                out.append(cell[0])
                w = cw(cell[0]) or 1
                c += w
                pos = (r, c)
        self.prev = [list(row) for row in self.cells]
        return "".join(out)
