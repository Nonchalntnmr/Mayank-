"""MAYANK's look, read from the website itself so the terminal and the site are one thing.

From src/pcim/dashboard/mayank.html (the site's CSS variables) and mayank-gl.js (the particle shader's constants):
- a warm obsidian ground (--bg #050403), warm ink (--ink #efe8db) at three strengths;
- copper (--copper #d6935f) is the main light, as in the shader ("Copper is the main read");
- cyan (--cyan #86c9cf) and violet (VIOLET in the shader) are accents, violet a faint atmosphere;
- amber (the shader's AMBER) for what disagrees; --rec #ec8a74 for what failed;
- platinum (the shader's PLAT) for the brightest points;
- the wordmark: light weight, letters spaced wide (.56em).
"""
from __future__ import annotations

import os

BG = (5, 4, 3)
INK = (239, 232, 219)
COPPER = (214, 147, 95)
ROSE = (219, 168, 87)
CYAN = (134, 201, 207)
REC = (236, 138, 116)
PLAT = (250, 230, 204)        # vec3(0.98, 0.90, 0.80)
VIOLET = (133, 107, 204)      # vec3(0.52, 0.42, 0.80)
AMBER = (237, 171, 77)        # vec3(0.93, 0.67, 0.30)


def mix(a: tuple, b: tuple, t: float) -> tuple:
    t = max(0.0, min(1.0, t))
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


INK2 = mix(BG, INK, 0.80)     # --ink2
INK3 = mix(BG, INK, 0.62)     # --ink3
LINE = mix(BG, INK, 0.12)     # --line
LINE2 = mix(BG, INK, 0.26)    # --line2
PANEL = (15, 13, 12)          # --panel, opaque

WORDMARK = "M  A  Y  A  N  K"


def color_mode() -> str:
    """'truecolor', '256' or 'none' (NO_COLOR, a dumb terminal)."""
    if os.environ.get("NO_COLOR") or os.environ.get("TERM") == "dumb":
        return "none"
    if os.environ.get("COLORTERM", "").lower() in ("truecolor", "24bit") or os.environ.get("TERM_PROGRAM") in (
            "iTerm.app", "WezTerm", "vscode", "ghostty", "Apple_Terminal") or "kitty" in os.environ.get("TERM", ""):
        return "truecolor"
    return "256"


MODE = color_mode()


def _cube(rgb: tuple) -> int:
    r, g, b = (round(c / 255 * 5) for c in rgb)
    return 16 + 36 * r + 6 * g + b


def fg(rgb: tuple) -> str:
    if MODE == "none":
        return ""
    if MODE == "256":
        return f"\x1b[38;5;{_cube(rgb)}m"
    return f"\x1b[38;2;{rgb[0]};{rgb[1]};{rgb[2]}m"


def bg(rgb: tuple) -> str:
    if MODE == "none":
        return ""
    if MODE == "256":
        return f"\x1b[48;5;{_cube(rgb)}m"
    return f"\x1b[48;2;{rgb[0]};{rgb[1]};{rgb[2]}m"


RESET = "" if MODE == "none" else "\x1b[0m"
BOLD = "" if MODE == "none" else "\x1b[1m"
DIM = "" if MODE == "none" else "\x1b[2m"
ITALIC = "" if MODE == "none" else "\x1b[3m"


def paint(text: str, rgb: tuple, *, bold: bool = False) -> str:
    return f"{BOLD if bold else ''}{fg(rgb)}{text}{RESET}" if MODE != "none" else text
