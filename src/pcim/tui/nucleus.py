"""The cognitive core, drawn in Unicode Braille (each character is 2×4 dots) and truecolor.

It is a projection of the website's particle body into a terminal: points on tilted orbits around a bright centre, in
the site's copper, platinum, cyan and violet. What it shows is the state protocol.py holds, and only that:

  idle         slow orbits
  intent       the points draw in toward the centre
  memory       one cluster per memory item used, brighter by its measured relevance, fainter by its age (the kernel's
               own half-life: relevance halves every 30 days)
  orchestrate  one branch per model asked, each in its own colour
  verify       a pathway from the centre to the claim: a solid bright line for independent evidence, two thin lines
               meeting for two models agreeing (agreement is drawn apart from proof), a moving pulse while the check is
               actually running
  contradict   the field splits in two, in amber, toward two claims
  execute      points flow outward along their radii
  complete     everything eases back to rest

render() is a pure function of (core, time, size): the same inputs draw the same frame.
"""
from __future__ import annotations

import math
import random

from . import design as D
from .protocol import Core

DOTS = ((0x01, 0x08), (0x02, 0x10), (0x04, 0x20), (0x40, 0x80))   # [row][col] bit of a Braille dot
HALF_LIFE_DAYS = 30.0
ARM_COLORS = (D.COPPER, D.CYAN, D.VIOLET)
EASE_S = 0.7


class Field:
    """A fixed, seeded set of points: the same core every time MAYANK opens."""

    def __init__(self, n: int = 900, seed: int = 20261217):
        rng = random.Random(seed)
        self.pts = []
        for i in range(n):
            core = i < n // 7
            r = rng.uniform(0.05, 0.32) if core else 0.45 + 0.55 * rng.random() ** 0.7
            self.pts.append({"r": r, "inc": rng.uniform(0.25, 1.35), "node": rng.uniform(0, math.tau),
                             "ph": rng.uniform(0, math.tau), "w": rng.uniform(0.55, 1.45) * (1.0 if rng.random() < 0.5 else -0.8),
                             "b": rng.uniform(0.45, 1.0), "core": core, "g": i % 8, "s": rng.random()})


FIELD = Field()


def _ease(core: Core, now: float) -> float:
    x = max(0.0, min(1.0, (now - core.since) / EASE_S))
    return x * x * (3 - 2 * x)


def render(core: Core, now: float, cols: int, rows: int, *, motion: bool = True, field: Field = FIELD) -> list[str]:
    """`rows` lines, each `cols` characters wide on screen."""
    cols, rows = max(8, cols), max(4, rows)
    W, H = cols * 2, rows * 4
    bits = [[0] * cols for _ in range(rows)]
    best = [[0.0] * cols for _ in range(rows)]
    tint = [[D.BG] * cols for _ in range(rows)]
    marks: dict = {}
    t = now if motion else 0.0
    w = _ease(core, now) if motion else 1.0
    ph = core.phase
    cx, cy = W * 0.5, H * 0.5
    scale = min(W * 0.5, H * 0.5) * 0.92

    def dot(x: float, y: float, bright: float, rgb: tuple) -> None:
        if not (0 <= x < W and 0 <= y < H) or bright <= 0.12:
            return
        ix, iy = int(x), int(y)
        c, r = ix >> 1, iy >> 2
        bits[r][c] |= DOTS[iy & 3][ix & 1]
        if bright > best[r][c]:
            best[r][c], tint[r][c] = bright, D.mix(D.BG, rgb, min(1.0, bright))

    def line(x0, y0, x1, y1, bright, rgb, dash=0, pulse=None):
        n = int(max(abs(x1 - x0), abs(y1 - y0))) + 1
        for k in range(n):
            u = k / max(1, n - 1)
            if dash and (k // dash) % 2:
                continue
            b = bright
            if pulse is not None:
                b = bright * 0.45 + bright * 1.2 * max(0.0, 1 - abs(u - pulse) * 7)
            dot(x0 + (x1 - x0) * u, y0 + (y1 - y0) * u, b, rgb)

    spin = 0.11 if ph == "idle" else 0.22 if ph in ("verify", "complete") else 0.34
    k_arms = max(1, len(core.arms))
    n_mem = len(core.memory)
    contra = ph == "contradict" or (ph == "complete" and core.claim == "disputed")   # a dispute stays shown as the run ends
    split = 1.0 if contra else 0.0
    ws = w if ph == "contradict" else 1.0
    for p in field.pts:
        a = p["ph"] + p["w"] * t * spin
        r = p["r"]
        if ph == "intent":
            r *= 1 - 0.42 * w                                                     # drawing in to the focal point
        if ph == "execute" and not p["core"]:
            r = 0.3 + ((r - 0.3 + t * 0.35 * abs(p["w"])) % 0.9)                  # outward, along its radius
        x, y, z = r * math.cos(a), r * math.sin(a), 0.0
        ci, si = math.cos(p["inc"]), math.sin(p["inc"])
        y, z = y * ci, y * si
        rot = p["node"] + t * 0.05
        cn, sn = math.cos(rot), math.sin(rot)
        x, z = x * cn + z * sn, -x * sn + z * cn
        bright = p["b"] * (0.62 + 0.38 * (z + 1) / 2)
        rgb = D.PLAT if p["core"] else D.COPPER
        if p["core"]:
            bright *= 1.15
        if ph == "memory" and n_mem and not p["core"]:
            g = p["g"] % 8
            if g < n_mem:                                                         # this point belongs to a memory item
                item = core.memory[g]
                ang = math.tau * g / n_mem - math.pi / 2
                gx, gy = 0.78 * math.cos(ang), 0.78 * math.sin(ang)
                pull = w * (0.86 + 0.1 * p["s"])
                x, y = x + (gx - x) * pull, y + (gy - y) * pull
                score = max(0.0, min(1.0, float(item.get("score") or 0.0)))
                fade = max(0.25, 0.5 ** (float(item.get("age_days") or 0.0) / HALF_LIFE_DAYS))
                bright = (0.35 + 1.1 * score) * fade
                rgb = D.mix(D.COPPER, D.PLAT, score)
            else:
                bright *= 0.28
        elif ph == "orchestrate" and not p["core"]:
            b = int(p["s"] * k_arms) % k_arms                                     # one branch per model asked
            ang = -math.pi / 2 + math.tau * b / k_arms + (0.0 if k_arms > 1 else math.pi / 2)
            off = 0.58 * w if k_arms > 1 else 0.0
            x, y = x * 0.42 + off * math.cos(ang), y * 0.42 + off * math.sin(ang)
            rgb = ARM_COLORS[b % len(ARM_COLORS)]
        elif ph in ("verify", "contradict", "complete") and not p["core"]:
            x *= 0.8
            y *= 0.8
            bright *= 0.7
        if split and not p["core"]:                                               # two hypotheses, pulled apart
            side = -1 if p["s"] < 0.5 else 1
            y = y * 0.6 + side * 0.42 * ws
            x = x * 0.7
            rgb = D.AMBER
        sx = cx + x * scale * (1.0 if ph not in ("verify", "contradict") else 0.85) - (scale * 0.25 if ph in ("verify", "contradict") else 0)
        dot(sx, cy + y * scale, bright, rgb)

    # the claim, and the path from the core to it
    if ph in ("verify", "contradict") or (ph == "complete" and core.claim):
        x0 = cx - scale * 0.25
        nx = min(W - 6, cx + scale * 1.05)
        if contra:
            for side in (-1, 1):
                ny = cy + side * scale * 0.45
                line(x0, cy + side * scale * 0.42 * ws, nx, ny, 1.0, D.AMBER)
                marks[(int(ny) >> 2, int(nx) >> 1)] = ("◆", D.AMBER)
        elif core.claim is None:                                                  # being checked, right now
            line(x0, cy, nx, cy, 0.8, D.INK3, pulse=((now * 0.8) % 1.0) if motion else None, dash=0 if motion else 3)
            marks[(int(cy) >> 2, int(nx) >> 1)] = ("○", D.INK3)
        elif core.evidence:                                                       # independent evidence: solid, bright
            line(x0, cy, nx, cy, 1.25, D.CYAN)
            marks[(int(cy) >> 2, int(nx) >> 1)] = ("●", D.PLAT)
        elif core.claim == "corroborated":                                        # two models agree: two thin lines meet
            for side in (-1, 1):
                line(x0, cy + side * scale * 0.3, nx, cy, 0.7, D.INK2, dash=2)
            marks[(int(cy) >> 2, int(nx) >> 1)] = ("◐", D.INK2)
        else:                                                                     # unchecked, unverified, failed
            line(x0, cy, nx, cy, 0.5, D.INK3, dash=2)
            marks[(int(cy) >> 2, int(nx) >> 1)] = ("○", D.REC if core.claim == "failed" else D.INK3)

    out = []
    for r in range(rows):
        parts, cur = [], None
        for c in range(cols):
            mk = marks.get((r, c))
            if mk:
                ch, rgb = mk
            else:
                ch = chr(0x2800 + bits[r][c]) if bits[r][c] else " "
                rgb = tint[r][c]
            if ch != " " and rgb != cur:
                parts.append(D.fg(rgb))
                cur = rgb
            parts.append(ch)
        out.append("".join(parts) + D.RESET)
    return out
