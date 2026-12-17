"""MAYANK's design system, shared by the terminal and the page.

Every value here is read off the website, not chosen for the terminal: the CSS custom properties of
dashboard/mayank.html and the named colours of the renderer's shader (dashboard/mayank-gl.js). A test
(tests/test_horizon_design.py) holds the two together, so a change on the page that is not made here fails.

What each colour means is the page's meaning too:

    bg        the near-black room the organism stands in (--bg)
    ink       text and the brightest records (--ink); ink2/ink3 its quieter steps
    plat      platinum: a record that is lit (shader PLAT)
    cyan      the nervous fibre, and anything pending or in flight (shader CYAN, --cyan)
    violet    the dim structure that carries no record (shader VIOLET); it never means anything on its own
    amber     a contradiction: it does not rest (shader AMBER)
    copper    the warm body light and the brand accent (--copper)
    rose      the page's warm highlight (--rose)
    rec       the record/alert accent (--rec)
"""
from __future__ import annotations

# CSS custom properties of mayank.html (:root)
CSS = {
    "bg": "#050403",
    "ink": "#efe8db",
    "copper": "#d6935f",
    "rose": "#dba857",
    "cyan": "#86c9cf",
    "rec": "#ec8a74",
}
INK2_ALPHA = 0.80   # --ink2: rgba(239, 232, 219, 0.80)
INK3_ALPHA = 0.62   # --ink3
LINE_ALPHA = 0.12   # --line

# Named colours of the renderer (mayank-gl.js), linear 0..1 as the shader writes them
GL = {
    "plat": (0.98, 0.90, 0.80),
    "cyan_gl": (0.30, 0.74, 0.86),
    "violet": (0.52, 0.42, 0.80),
    "amber": (0.93, 0.67, 0.30),
}

# The wordmark: weight 300, letter-spacing 0.56em, upper case (#brand h1). In a terminal a cell is one em
# wide, so 0.56em rounds to one space between letters.
WORDMARK = "M A Y A N K"
CAPS_SPACING = 0.18   # .caps letter-spacing: labels are spaced capitals, quiet (ink3)

RGB = tuple[int, int, int]


def hex_rgb(h: str) -> RGB:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def gl_rgb(c: tuple[float, float, float]) -> RGB:
    return tuple(max(0, min(255, round(v * 255))) for v in c)  # type: ignore[return-value]


def mix(a: RGB, b: RGB, t: float) -> RGB:
    t = max(0.0, min(1.0, t))
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))  # type: ignore[return-value]


def over_bg(c: RGB, alpha: float) -> RGB:
    """A translucent colour as it shows on the page's background (how the page's rgba inks look)."""
    return mix(hex_rgb(CSS["bg"]), c, alpha)


class Palette:
    """The tokens as terminal colours."""
    bg: RGB = hex_rgb(CSS["bg"])
    ink: RGB = hex_rgb(CSS["ink"])
    ink2: RGB = over_bg(hex_rgb(CSS["ink"]), INK2_ALPHA)
    ink3: RGB = over_bg(hex_rgb(CSS["ink"]), INK3_ALPHA)
    line: RGB = over_bg(hex_rgb(CSS["ink"]), LINE_ALPHA * 2.2)   # a hairline must survive a terminal's gamma
    copper: RGB = hex_rgb(CSS["copper"])
    rose: RGB = hex_rgb(CSS["rose"])
    cyan: RGB = hex_rgb(CSS["cyan"])
    rec: RGB = hex_rgb(CSS["rec"])
    plat: RGB = gl_rgb(GL["plat"])
    fibre: RGB = gl_rgb(GL["cyan_gl"])
    violet: RGB = gl_rgb(GL["violet"])
    amber: RGB = gl_rgb(GL["amber"])


P = Palette


def tokens() -> dict:
    """Everything above as JSON, for the page or a theme file."""
    return {"css": CSS, "gl": GL, "wordmark": WORDMARK,
            "terminal": {k: "#%02x%02x%02x" % getattr(P, k) for k in
                         ("bg", "ink", "ink2", "ink3", "line", "copper", "rose", "cyan", "rec", "plat", "fibre", "violet", "amber")}}
