"""An answer as intelligence objects, not Markdown.

`parse` turns a model's Markdown into blocks (heading, paragraph, list, code, table, quote, equation, rule);
`render` lays them out at a width as styled lines. No `#`, `*`, backtick or pipe reaches the screen:

    heading     spaced capitals for level 1-2 (the page's .caps), ink for level 3+
    paragraph   wrapped prose; **strong** bold, `code` in cyan, links become numbered citations
    list        hanging indent, a quiet bullet
    code        a gutter and its language; text kept exactly (never wrapped mid-token without a mark)
    table       aligned columns on hairlines; a table whose last column is numbers also gets bars
                drawn from those numbers (and only those numbers)
    equation    LaTeX turned into Unicode where it can be (α, ∑, √, x², a⁄b); otherwise kept verbatim
    quote       an indented rule
    citations   [n] markers collected under the answer with their targets
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from .design import P

Style = tuple  # (fg rgb | None, bold, underline, dim)
PLAIN: Style = (P.ink2, False, False)
STRONG: Style = (P.ink, True, False)
CODE: Style = (P.cyan, False, False)
QUIET: Style = (P.ink3, False, False)
CITE: Style = (P.copper, False, False)
LINK: Style = (P.ink, False, True)


@dataclass
class Block:
    kind: str
    text: str = ""
    level: int = 0
    items: list = field(default_factory=list)
    lang: str = ""
    rows: list = field(default_factory=list)
    ordered: bool = False


def width(s: str) -> int:
    return sum(2 if unicodedata.east_asian_width(ch) in "WF" else 0 if unicodedata.combining(ch) else 1 for ch in s)


# ------------------------------------------------------------------ LaTeX → Unicode
_GREEK = {"alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ε", "varepsilon": "ε", "zeta": "ζ",
          "eta": "η", "theta": "θ", "iota": "ι", "kappa": "κ", "lambda": "λ", "mu": "μ", "nu": "ν", "xi": "ξ",
          "pi": "π", "rho": "ρ", "sigma": "σ", "tau": "τ", "phi": "φ", "varphi": "φ", "chi": "χ", "psi": "ψ",
          "omega": "ω", "Gamma": "Γ", "Delta": "Δ", "Theta": "Θ", "Lambda": "Λ", "Pi": "Π", "Sigma": "Σ",
          "Phi": "Φ", "Psi": "Ψ", "Omega": "Ω"}
_SYM = {"sum": "∑", "prod": "∏", "int": "∫", "infty": "∞", "partial": "∂", "nabla": "∇", "cdot": "·", "times": "×",
        "le": "≤", "leq": "≤", "ge": "≥", "geq": "≥", "neq": "≠", "ne": "≠", "approx": "≈", "sim": "∼", "pm": "±",
        "to": "→", "rightarrow": "→", "leftarrow": "←", "Rightarrow": "⇒", "iff": "⇔", "in": "∈", "notin": "∉",
        "subset": "⊂", "subseteq": "⊆", "cup": "∪", "cap": "∩", "forall": "∀", "exists": "∃", "propto": "∝",
        "ldots": "…", "cdots": "⋯", "mid": "|", "lvert": "|", "rvert": "|", "langle": "⟨", "rangle": "⟩",
        "|": "‖", "quad": "  ", "qquad": "    ", ",": " ", ";": " ", "!": "", "left": "", "right": "", "mathbb": "", "mathrm": "",
        "text": "", "operatorname": "", "mathbf": "", "boldsymbol": "", "hat": "", "bar": "", "tilde": "",
        "log": "log", "ln": "ln", "exp": "exp", "sin": "sin", "cos": "cos", "max": "max", "min": "min",
        "Pr": "Pr", "E": "E", "lim": "lim"}
_SUP = str.maketrans("0123456789+-=()nijkTt", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱʲᵏᵀᵗ")
_SUB = str.maketrans("0123456789+-=()aeijknotx", "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑᵢⱼₖₙₒₜₓ")
_BB = {"R": "ℝ", "N": "ℕ", "Z": "ℤ", "Q": "ℚ", "C": "ℂ", "E": "𝔼", "P": "ℙ"}


def tex(s: str) -> str:
    s = s.strip().strip("$").strip()
    s = re.sub(r"\\mathbb\{(\w)\}", lambda m: _BB.get(m.group(1), m.group(1)), s)
    for _ in range(4):
        s = re.sub(r"\\frac\{([^{}]*)\}\{([^{}]*)\}", lambda m: f"({m.group(1)})⁄({m.group(2)})"
                   if len(m.group(1)) > 1 or len(m.group(2)) > 1 else f"{m.group(1)}⁄{m.group(2)}", s)
        s = re.sub(r"\\sqrt\{([^{}]*)\}", lambda m: f"√{m.group(1)}" if len(m.group(1)) == 1 else f"√({m.group(1)})", s)
    s = re.sub(r"\\([A-Za-z]+|[,;!|])", lambda m: _GREEK.get(m.group(1), _SYM.get(m.group(1), m.group(0))), s)

    def sup(m):
        v = m.group(1) or m.group(2)
        t = v.translate(_SUP)
        return t if all(c not in "abcdfghlmopqrsuvwxyzABCDEFGHIJKLMNOPQRSUVWXYZ" for c in t) else "^" + (f"({v})" if len(v) > 1 else v)

    def sub(m):
        v = m.group(1) or m.group(2)
        t = v.translate(_SUB)
        return t if all(c not in "bcdfghlmpqrsuvwyzABCDEFGHIJKLMNOPQRSTUVWXYZ" for c in t) else "_" + (f"({v})" if len(v) > 1 else v)

    s = re.sub(r"\^\{([^{}]*)\}|\^(\w)", sup, s)
    s = re.sub(r"_\{([^{}]*)\}|_(\w)", sub, s)
    return " ".join(s.replace("{", "").replace("}", "").split())


# ------------------------------------------------------------------ parse
_TABLE_SEP = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")


def parse(md: str) -> list[Block]:
    lines = str(md or "").replace("\r", "").split("\n")
    out: list[Block] = []
    para: list[str] = []
    i = 0

    def flush():
        if para:
            out.append(Block("para", " ".join(x.strip() for x in para)))
            para.clear()

    while i < len(lines):
        ln = lines[i]
        s = ln.strip()
        if s.startswith("```"):
            flush()
            lang, body = s[3:].strip(), []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                body.append(lines[i].rstrip("\n"))
                i += 1
            out.append(Block("code", "\n".join(body), lang=lang))
            i += 1
            continue
        if s.startswith("$$"):
            flush()
            body = [s[2:]]
            if not (s.endswith("$$") and len(s) > 3):
                i += 1
                while i < len(lines) and "$$" not in lines[i]:
                    body.append(lines[i])
                    i += 1
                if i < len(lines):
                    body.append(lines[i].split("$$")[0])
            else:
                body = [s[2:-2]]
            out.append(Block("math", tex(" ".join(body))))
            i += 1
            continue
        m = re.match(r"^(#{1,6})\s+(.*)$", s)
        if m:
            flush()
            out.append(Block("heading", m.group(2).strip().rstrip("#").strip(), level=len(m.group(1))))
            i += 1
            continue
        if re.match(r"^(-{3,}|\*{3,}|_{3,})$", s):
            flush()
            out.append(Block("rule"))
            i += 1
            continue
        if "|" in s and i + 1 < len(lines) and _TABLE_SEP.match(lines[i + 1]):
            flush()
            rows = [_cells(s)]
            i += 2
            while i < len(lines) and "|" in lines[i] and lines[i].strip():
                rows.append(_cells(lines[i]))
                i += 1
            out.append(Block("table", rows=rows))
            continue
        lm = re.match(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$", ln)
        if lm:
            flush()
            ordered = lm.group(2)[0].isdigit()
            items = []
            while i < len(lines):
                lm = re.match(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$", lines[i])
                if lm:
                    items.append([len(lm.group(1).expandtabs(4)) // 2, lm.group(3).strip(), lm.group(2)])
                elif lines[i].strip() and lines[i].startswith((" ", "\t")) and items:
                    items[-1][1] += " " + lines[i].strip()
                else:
                    break
                i += 1
            out.append(Block("list", items=items, ordered=ordered))
            continue
        if s.startswith(">"):
            flush()
            body = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                body.append(lines[i].strip()[1:].strip())
                i += 1
            out.append(Block("quote", " ".join(body)))
            continue
        if not s:
            flush()
        else:
            para.append(s)
        i += 1
    flush()
    return out


def _cells(row: str) -> list[str]:
    row = row.strip()
    if row.startswith("|"):
        row = row[1:]
    if row.endswith("|"):
        row = row[:-1]
    return [c.strip() for c in row.split("|")]


# ------------------------------------------------------------------ inline
_INLINE = re.compile(r"(\*\*[^*]+\*\*|__[^_]+__|`[^`]+`|\[[^\]]+\]\([^)]+\)|\$[^$]+\$|\*[^*\s][^*]*\*|\[\d+\])")


def inline(text: str, cites: list[str], base: Style = PLAIN) -> list[tuple[str, Style]]:
    out = []
    pos = 0
    for m in _INLINE.finditer(text):
        if m.start() > pos:
            out.append((text[pos:m.start()], base))
        t = m.group(0)
        if t.startswith(("**", "__")):
            out.append((t[2:-2], (P.ink, True, False)))
        elif t.startswith("`"):
            out.append((t[1:-1], CODE))
        elif t.startswith("$"):
            out.append((tex(t[1:-1]), (P.ink, False, False)))
        elif t.startswith("[") and "](" in t:
            label, url = re.match(r"\[([^\]]+)\]\(([^)]+)\)", t).groups()
            if url not in cites:
                cites.append(url)
            out.append((label, LINK))
            out.append((f"[{cites.index(url) + 1}]", CITE))
        elif re.fullmatch(r"\[\d+\]", t):
            out.append((t, CITE))
        else:
            out.append((t[1:-1], (base[0], False, True)))
        pos = m.end()
    if pos < len(text):
        out.append((text[pos:], base))
    return out


def wrap(spans: list[tuple[str, Style]], w: int, indent: str = "", first: str | None = None) -> list[list]:
    """Word-wrap styled spans to width w. Returns lines, each a list of (text, style). A word longer than a
    line is cut with a ↩ mark, never silently."""
    w = max(8, w)
    toks: list[tuple[str, Style, bool]] = []   # (word, style, a space before it)
    gap = False
    for text, st in spans:
        for p in re.split(r"(\s+)", text):
            if not p:
                continue
            if p.isspace():
                gap = True
                continue
            toks.append((p, st, gap))
            gap = False
    lead = indent if first is None else first
    lines: list[list] = []
    cur: list = [(lead, QUIET)] if lead else []
    cw = width(lead)
    start = cw
    for word, st, sp in toks:
        ww = width(word)
        sep = 1 if (sp and cw > start) else 0
        if cw + sep + ww > w and cw > start:
            lines.append(cur)
            cur, cw = ([(indent, QUIET)] if indent else []), width(indent)
            start, sep = cw, 0
        while ww > w - cw:
            room = max(1, w - cw - 1)
            cur.append(((" " if sep else "") + word[:room] + "↩", st))
            lines.append(cur)
            word, ww = word[room:], width(word[room:])
            cur, cw = ([(indent, QUIET)] if indent else []), width(indent)
            start, sep = cw, 0
        cur.append(((" " if sep else "") + word, st))
        cw += sep + ww
    lines.append(cur)
    return lines


def _num(s: str) -> float | None:
    t = re.sub(r"[,$€£%\s]", "", s)
    t = t.replace("−", "-")
    try:
        return float(t)
    except ValueError:
        return None


def render(blocks: list[Block], w: int) -> list[list]:
    """Blocks as styled lines at width w."""
    out: list[list] = []
    cites: list[str] = []

    def gap():
        if out and out[-1] != []:
            out.append([])

    for b in blocks:
        if b.kind == "heading":
            gap()
            if b.level <= 2:
                caps = "   ".join(" ".join(word) for word in b.text.upper().split())
                if width(caps) <= w:
                    out.append([(caps, (P.ink3, False, False))])
                else:
                    out += wrap([(b.text.upper(), (P.ink3, False, False))], w)
            else:
                out += wrap(inline(b.text, cites, STRONG), w)
        elif b.kind == "para":
            gap()
            out += wrap(inline(b.text, cites), w)
        elif b.kind == "list":
            gap()
            for n, (depth, text, mark) in enumerate(b.items):
                pad = "  " * min(depth, 4)
                bullet = f"{mark.rstrip('.)')}." if b.ordered else "·"
                first = f"{pad}{bullet} "
                out += wrap(inline(text, cites), w, indent=" " * width(first), first=first)
        elif b.kind == "code":
            gap()
            if b.lang:
                out.append([("  " + b.lang, QUIET)])
            for ln in b.text.split("\n") or [""]:
                ln = ln.expandtabs(4)
                while True:
                    room = w - 4
                    piece, ln = ln[:room], ln[room:]
                    out.append([("│ ", (P.line, False, False)), (piece + ("↩" if ln else ""), CODE)])
                    if not ln:
                        break
        elif b.kind == "math":
            gap()
            out += wrap([(b.text, (P.ink, False, False))], w, indent="    ", first="    ")
        elif b.kind == "quote":
            gap()
            out += [[("┃ ", (P.copper, False, False))] + ln for ln in wrap(inline(b.text, cites, QUIET), w - 2, indent="")]
        elif b.kind == "rule":
            gap()
            out.append([("─" * min(w, 24), (P.line, False, False))])
        elif b.kind == "table":
            gap()
            out += _table(b.rows, w, cites)
    if cites:
        gap()
        for n, u in enumerate(cites, 1):
            out += wrap([(f"[{n}] ", CITE), (u, QUIET)], w, indent="    ")
    while out and out[-1] == []:
        out.pop()
    return out


def _table(rows: list[list[str]], w: int, cites: list) -> list[list]:
    if not rows:
        return []
    ncol = max(len(r) for r in rows)
    rows = [[tex(c) if c.startswith("$") else re.sub(r"(\*\*|__|`)", "", c) for c in r] + [""] * (ncol - len(r)) for r in rows]
    widths = [max(width(r[c]) for r in rows) for c in range(ncol)]
    nums = [_num(r[-1]) for r in rows[1:]]
    chart = len(rows) > 2 and all(v is not None for v in nums) and ncol >= 2
    bar_w = 0
    total = sum(widths) + 3 * (ncol - 1)
    if chart:
        bar_w = max(0, min(24, w - total - 3))
    while total + (bar_w + 3 if bar_w else 0) > w and max(widths) > 6:
        k = widths.index(max(widths))
        widths[k] -= 1
        total -= 1
    out = []
    for ri, r in enumerate(rows):
        line = []
        for c in range(ncol):
            cell = r[c]
            if width(cell) > widths[c]:
                cell = cell[: max(1, widths[c] - 1)] + "…"
            num = _num(cell) is not None
            padded = cell.rjust(widths[c]) if num and ri else cell.ljust(widths[c])
            st = (P.ink3, False, False) if ri == 0 else ((P.ink, False, False) if num else PLAIN)
            line.append((padded, st))
            if c < ncol - 1:
                line.append(("   ", PLAIN))
        if chart and bar_w and ri:
            v = nums[ri - 1]
            hi = max(abs(x) for x in nums) or 1.0
            n = v / hi * bar_w
            full = int(abs(n))
            frac = abs(n) - full
            part = " ▏▎▍▌▋▊▉"[int(frac * 8)] if full < bar_w else ""
            line.append(("   " + "█" * full + part.strip(), (P.amber if v < 0 else P.copper, False, False)))
        out.append(line)
        if ri == 0:
            out.append([("─" * min(w, total + (bar_w + 3 if chart and bar_w else 0)), (P.line, False, False))])
    return out
