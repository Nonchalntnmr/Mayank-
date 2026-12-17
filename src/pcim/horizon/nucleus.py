"""The cognitive nucleus: the person's records as points in the space of their meaning, moved only by what
the runtime does.

What each visual property means (and nothing else):

    position     an entity's place in the field: its text embedded by the store's embedder, projected to
                 three dimensions (mayank.build, the same coordinates the page uses). Near means similar.
    brightness   at rest, the entity's weight in the field (a memory's confidence, lowered once superseded),
                 faded by age with a half-life of HALF_LIFE_DAYS (an explicit model of recency, stated here);
                 during a question, its measured relevance to the question (mayank.search score)
    links        recorded relations between records (supersedes, contradicts, depends on, evidence of)
    pulse        a real event naming the record: retrieval, an audit entry, a claim resting on it
    violet       the structure: orbital shells that carry no record. They give the nucleus its form, as
                 the page's dim violet structure does, and are never read as data.

States follow the session events (bus.py): idle, intent, retrieve, orchestrate, answer, verify,
contradiction, execute, complete. A state with no event never shows.
"""
from __future__ import annotations

import datetime as dt
import math

import numpy as np

from .braille import Canvas
from .design import P

HALF_LIFE_DAYS = 30.0
IDLE_SPIN = 0.07            # radians per second at rest
STATE_LABEL = {
    "idle": "", "loading": "reading your records", "intent": "intent", "retrieve": "retrieving",
    "orchestrate": "routing", "answer": "answering", "verify": "verifying", "contradiction": "contradiction",
    "execute": "executing", "complete": "", "halted": "halted", "error": "",
}
CLAIM_COLOUR = {"pending": P.ink3, "sourced": P.plat, "unsupported": P.ink3, "agreed": P.cyan,
                "disputed": P.amber, "contested": P.amber}


def _ease(cur: float, target: float, dt_s: float, rate: float) -> float:
    return target + (cur - target) * math.exp(-rate * dt_s)


def _age_days(t: str | None, now: dt.datetime) -> float:
    if not t:
        return 0.0
    try:
        v = dt.datetime.fromisoformat(t)
        if v.tzinfo is None:
            v = v.replace(tzinfo=dt.timezone.utc)
        return max(0.0, (now - v).total_seconds() / 86400.0)
    except ValueError:
        return 0.0


def structure(n: int, seed: int = 7) -> np.ndarray:
    """Orbital shells: a Fibonacci sphere and three tilted rings. Deterministic."""
    n = max(0, n)
    k = int(n * 0.55)
    i = np.arange(k, dtype=np.float64) + 0.5
    phi = np.arccos(1 - 2 * i / max(k, 1))
    th = math.pi * (1 + 5 ** 0.5) * i
    shell = np.stack([np.cos(th) * np.sin(phi), np.cos(phi), np.sin(th) * np.sin(phi)], 1) * 1.18
    rings = []
    m = n - k
    for j, (tilt, rad) in enumerate(((0.35, 1.42), (-0.9, 1.30), (1.3, 1.55))):
        c = m // 3 + (1 if j < m % 3 else 0)
        a = np.linspace(0, 2 * math.pi, c, endpoint=False)
        ring = np.stack([np.cos(a) * rad, np.zeros(c), np.sin(a) * rad], 1)
        ct, st = math.cos(tilt), math.sin(tilt)
        rings.append(ring @ np.array([[1, 0, 0], [0, ct, -st], [0, st, ct]]).T)
    return np.concatenate([shell] + rings, 0) if n else np.zeros((0, 3))


class Nucleus:
    def __init__(self, structure_n: int = 320, reduced: bool = False):
        self.reduced = reduced
        self.set_structure(structure_n)
        self.ids: list[str] = []
        self.index: dict[str, int] = {}
        self.home = np.zeros((0, 3))
        self.base = np.zeros(0)
        self.kind: list[str] = []
        self.conflict = np.zeros(0, dtype=bool)
        self.lit = np.zeros(0)
        self.lit_target = np.zeros(0)
        self.pulse = np.zeros(0)
        self.links: list[tuple[int, int, str]] = []
        self.arrive = 1.0            # entities flow in from the structure when the field first loads
        self.angle = 0.0
        self.focus = 0.0
        self.focus_target = 0.0
        self.focal = np.zeros(3)
        self.state = "loading"
        self.state_since = 0.0
        self.branches: list[dict] = []
        self.claims: list[dict] = []
        self.selected_claim: int | None = None
        self.selected_entity: str | None = None
        self.paths: list[list] = []   # [entity index, life 0..1] for execute pulses
        self.t = 0.0

    def set_structure(self, n: int) -> None:
        self.struct = structure(n)
        self.struct_seed = np.random.default_rng(3).uniform(0, 2 * math.pi, len(self.struct))

    # ------------------------------------------------------------------ data
    def load(self, field: dict) -> None:
        now = dt.datetime.now(dt.timezone.utc)
        ents = [e for e in field.get("entities", []) if e.get("xyz")]
        old = dict(zip(self.ids, self.home)) if self.ids else {}
        self.ids = [e["id"] for e in ents]
        self.index = {i: k for k, i in enumerate(self.ids)}
        self.home = np.array([e["xyz"] for e in ents], dtype=np.float64).reshape(-1, 3) * 0.95
        decay = np.array([0.5 ** (_age_days(e.get("t"), now) / HALF_LIFE_DAYS) for e in ents])
        weight = np.array([float(e.get("weight", 0.5)) for e in ents])
        self.base = np.clip(0.22 + 0.78 * weight * (0.35 + 0.65 * decay), 0.12, 1.0) if ents else np.zeros(0)
        self.kind = [e["kind"] for e in ents]
        self.conflict = np.array([bool((e.get("meta") or {}).get("conflict")) for e in ents], dtype=bool)
        n = len(ents)
        self.lit = np.zeros(n)
        self.lit_target = np.zeros(n)
        self.pulse = np.zeros(n)
        self.links = [(self.index[ln["a"]], self.index[ln["b"]], ln["rel"]) for ln in field.get("links", [])
                      if ln["a"] in self.index and ln["b"] in self.index][:600]
        if not old:
            self.arrive = 0.0
        if self.state == "loading":
            self.set_state("idle")

    def set_state(self, s: str) -> None:
        if s != self.state:
            self.state, self.state_since = s, self.t

    # ------------------------------------------------------------------ events
    def apply(self, ev: dict) -> None:
        k = ev.get("kind")
        if k == "intent":
            self.set_state("intent")
            self.lit_target[:] = 0
            self.branches, self.claims, self.selected_claim = [], [], None
            self.focus_target = 0.55
        elif k == "retrieve":
            self.set_state("retrieve")
            hits = [h for h in ev.get("hits", []) if h["id"] in self.index]
            top = max((h["score"] for h in hits), default=1.0) or 1.0
            pts = []
            for h in hits:
                i = self.index[h["id"]]
                self.lit_target[i] = max(0.25, min(1.0, h["score"] / top)) * (1.0 if h.get("about") else 0.45)
                self.pulse[i] = 1.0
                if h.get("about"):
                    pts.append(self.home[i])
            self.focal = np.mean(pts, 0) if pts else np.zeros(3)
            self.focus_target = 0.35 if pts else 0.15
        elif k == "orchestrate":
            self.set_state("orchestrate")
            names = [ev.get("chosen")] + list(ev.get("fallbacks") or [])
            names = [x for x in names if x][:5]
            if ev.get("purpose"):
                self.branches = [b for b in self.branches if b["name"] != names[0]] if names else self.branches
                self.branches += [{"name": n, "chosen": True, "served": False, "check": True, "grow": 0.0} for n in names]
            else:
                self.branches = [{"name": n, "chosen": j == 0, "served": False, "check": False, "grow": 0.0}
                                 for j, n in enumerate(names)]
        elif k == "answer":
            self.set_state("answer")
            for b in self.branches:
                b["served"] = b["name"] == ev.get("served_by")
            for sid in ev.get("sent", []):
                if sid in self.index:
                    i = self.index[sid]
                    self.lit_target[i] = max(self.lit_target[i], 0.9)
                    self.pulse[i] = 1.0
        elif k == "claims":
            self.claims = [{"text": t, "state": "pending", "evidence": [], "split": 0.0} for t in ev.get("claims", [])]
            if self.claims:
                self.set_state("verify")
        elif k == "verify":
            i = ev.get("i")
            if isinstance(i, int) and 0 <= i < len(self.claims):
                c = self.claims[i]
                c["state"] = ev.get("state", c["state"])
                c["evidence"] = [self.index[x] for x in ev.get("evidence", []) if x in self.index]
                for j in c["evidence"]:
                    self.pulse[j] = 1.0
                if self.state not in ("contradiction",):
                    self.set_state("verify")
        elif k == "contradiction":
            self.set_state("contradiction")
        elif k == "execute":
            for r in ev.get("refs", []):
                if r in self.index:
                    j = self.index[r]
                    self.pulse[j] = 1.0
                    self.paths.append([j, 1.0])
            self.paths = self.paths[-12:]
            if self.state in ("idle", "complete"):
                self.set_state("execute")
        elif k == "complete":
            self.set_state("complete")
            self.focus_target = 0.0
        elif k == "halt":
            self.set_state("halted")
        elif k == "resume":
            self.set_state("idle")
        elif k == "error":
            self.set_state("error")
            self.focus_target = 0.0

    # ------------------------------------------------------------------ motion
    def step(self, dt_s: float) -> None:
        dt_s = min(dt_s, 0.25)
        self.t += dt_s
        spin = 0.0 if self.reduced else IDLE_SPIN * (0.55 if self.state in ("verify", "contradiction") else 1.0)
        self.angle += spin * dt_s
        self.focus = _ease(self.focus, self.focus_target, dt_s, 3.0)
        self.arrive = min(1.0, self.arrive + dt_s / (0.01 if self.reduced else 1.6))
        if len(self.lit):
            self.lit += (self.lit_target - self.lit) * (1 - math.exp(-dt_s * 4.0))
            self.pulse *= math.exp(-dt_s * 1.6)
            if self.state in ("complete", "idle", "error") and self.t - self.state_since > 6.0 and not self.claims:
                self.lit_target *= math.exp(-dt_s * 0.6)
        for b in self.branches:
            b["grow"] = min(1.0, b["grow"] + dt_s / (0.01 if self.reduced else 0.5))
        for c in self.claims:
            want = 1.0 if c["state"] in ("disputed", "contested") else 0.0
            c["split"] = _ease(c["split"], want, dt_s, 3.0)
        for p in self.paths:
            p[1] -= dt_s / 1.4
        self.paths = [p for p in self.paths if p[1] > 0]
        if self.state in ("complete", "execute", "error") and self.t - self.state_since > 2.5:
            self.set_state("idle")

    # ------------------------------------------------------------------ drawing
    def _project(self, pts: np.ndarray, w: int, h: int, aspect: float):
        a = self.angle
        ca, sa = math.cos(a), math.sin(a)
        tilt = 0.32
        ct, st = math.cos(tilt), math.sin(tilt)
        x = pts[:, 0] * ca + pts[:, 2] * sa
        z = -pts[:, 0] * sa + pts[:, 2] * ca
        y = pts[:, 1] * ct - z * st
        z = pts[:, 1] * st + z * ct
        persp = 3.6 / (3.6 + z)
        scale = min(w / 2.0, h / 2.0 * aspect) * 0.62
        return w / 2 + x * persp * scale, h / 2 - y * persp * scale / aspect, z, persp

    def draw(self, cv: Canvas) -> list[tuple[int, int, str, tuple]]:
        """Draw onto the canvas; return text labels (row, col, text, rgb) to place over it."""
        cv.clear()
        w, h = cv.w, cv.h
        aspect = 1.0   # braille dots are near square (2 wide x 4 tall in a 1:2 cell)
        labels = []
        breathe = 0.0 if self.reduced else 0.012 * math.sin(self.t * 0.9)
        # structure
        if len(self.struct):
            step = max(1, int(math.ceil(len(self.struct) / max(40, w * h / 30))))   # keep the shells sparse on a small canvas
            seed = self.struct_seed[::step]
            s = self.struct[::step] * (1.0 + breathe)
            wob = 0.0 if self.reduced else 0.015
            s = s + wob * np.stack([np.sin(self.t * 0.4 + seed), np.cos(self.t * 0.31 + seed), np.zeros(len(s))], 1)
            sx, sy, sz, _ = self._project(s, w, h, aspect)
            depth = np.clip(0.55 - sz * 0.25, 0.15, 0.8)
            dim = 0.20 if self.state in ("intent", "retrieve", "verify", "contradiction") else 0.30
            cv.points(sx, sy, P.violet, depth * dim)
        if not len(self.ids):
            return labels
        # entities
        pts = self.home.copy()
        if self.arrive < 1.0 and len(self.struct):
            src = self.struct[np.arange(len(pts)) % len(self.struct)]
            e = 1 - (1 - self.arrive) ** 3
            pts = src + (pts - src) * e
        if self.focus > 0.001:
            pts = pts + (self.focal - pts) * (self.focus * 0.45) * (1 - self.lit[:, None] * 0.6)
        ex, ey, ez, persp = self._project(pts, w, h, aspect)
        inten = np.clip(self.base * (0.5 if self.lit.max(initial=0) > 0.05 else 1.0) * (0.55 + 0.45 * persp)
                        + self.lit * 0.85 + self.pulse * 0.5, 0, 1)
        col = np.tile(np.array(P.copper, dtype=np.float32), (len(pts), 1))
        col = col + (np.array(P.plat, dtype=np.float32) - col) * np.clip(self.base * 0.6 + self.lit, 0, 1)[:, None]
        col = col + (np.array(P.fibre, dtype=np.float32) - col) * np.clip(self.pulse * 0.7, 0, 0.7)[:, None]
        if self.conflict.any():
            col[self.conflict] = col[self.conflict] * 0.4 + np.array(P.amber, dtype=np.float32) * 0.6
        # links: recorded relations, quiet; contradictions amber
        for a, b, rel in self.links:
            lv = max(self.lit[a], self.lit[b], self.pulse[a], self.pulse[b])
            c = P.amber if rel == "contradicts" else P.line
            cv.line(ex[a], ey[a], ex[b], ey[b], c, 0.22 + 0.5 * lv, dash=2)
        cv.points(ex, ey, col, inten)
        # big records: a lit entity is drawn as a 2x2 cluster so it reads at terminal resolution
        roomy = len(pts) <= min(400, w * h / 60)
        big = np.arange(len(pts)) if roomy else np.nonzero((self.lit > 0.35) | (self.pulse > 0.5))[0]
        for dx, dy in ((1, 0), (0, 1), (1, 1)):
            cv.points(ex[big] + dx, ey[big] + dy, col[big], inten[big] * 0.9)
        cx, cy = w / 2, h / 2
        # execute: a path from the centre to the record the audit named
        for j, life in self.paths:
            t = 1 - life
            cv.line(cx, cy, cx + (ex[j] - cx) * min(1, t * 1.8), cy + (ey[j] - cy) * min(1, t * 1.8), P.fibre, 0.35 + 0.6 * life)
        # orchestration: one branch per routed candidate, out of the top of the nucleus
        nb = len(self.branches)
        for k, b in enumerate(self.branches):
            ang = math.pi / 2 + (k - (nb - 1) / 2) * 0.42
            r = min(w, h) * 0.47 * b["grow"]
            bx, by = cx + math.cos(ang) * r * 1.35, cy - math.sin(ang) * r
            c = P.plat if b["served"] else (P.fibre if b["chosen"] else P.violet)
            cv.line(cx, cy, bx, by, c, 0.85 if (b["served"] or b["chosen"]) else 0.35, dash=0 if b["served"] else 2)
            cv.points([bx, bx + 1, bx, bx + 1], [by, by, by + 1, by + 1], c, 1.0)
            if b["grow"] >= 1.0:
                labels.append((int(by // 4) - 1, int(bx // 2), b["name"].split(":")[-1][:18], c))
        # claims: nodes on an arc below; evidence pathways to the records they rest on
        nc = len(self.claims)
        for k, c in enumerate(self.claims):
            spread = (k - (nc - 1) / 2) * min(0.32, 2.4 / max(nc, 1))
            ang = -math.pi / 2 + spread
            r = min(w, h) * 0.46 * (1 + 0.18 * c["split"])
            px = cx + math.cos(ang) * r * 1.35 + (np.sign(spread) or 1) * c["split"] * w * 0.08
            py = cy - math.sin(ang) * r
            colr = CLAIM_COLOUR.get(c["state"], P.ink3)
            sel = self.selected_claim == k
            focus = sel or (self.selected_claim is None and nc <= 3)
            for j in c["evidence"][: 4 if focus else 1]:
                cv.line(px, py, ex[j], ey[j], P.plat if c["state"] in ("sourced", "agreed") else P.amber,
                        0.8 if focus else 0.16, dash=0 if focus else 3)
            size = 2 if sel else 1
            xs = [px + dx for dx in range(-size, size + 1) for _ in range(-size, size + 1)]
            ys = [py + dy for _ in range(-size, size + 1) for dy in range(-size, size + 1)]
            cv.points(xs, ys, colr, 1.0 if c["state"] != "unsupported" else 0.55)
        if self.selected_entity and self.selected_entity in self.index:
            j = self.index[self.selected_entity]
            r = 4
            a = np.linspace(0, 2 * math.pi, 28)
            cv.points(ex[j] + np.cos(a) * r * 1.2, ey[j] + np.sin(a) * r, P.ink, 0.9)
        return labels
