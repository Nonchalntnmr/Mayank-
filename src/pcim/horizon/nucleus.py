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

Two forms, as on the page. At rest the records stand in the page's own body (the same 26,000 points it ships,
dashboard/mayank-body-26000.bin.gz): each record in its region (memories in the head, projects in the torso,
runs and agents in the arms, claims and evidence in the legs: mayank.REGIONS). When a question arrives the
records flow out of the body to their places by meaning, each with its own small delay, and flow back once the
work is complete. The body's points carry no record: membrane, nerve fibre, brain and atmosphere, coloured as
the page's shader colours them; a travelling band of light down the body is a real event in flight.

An ambition keeps the person at the centre: the body stays, and the objective the intent compiler made of it unfolds
around the figure. Its steps stand on rings outward from the chest, one ring per dependency level, joined where one
step waits on another; the outcomes stand outermost; when the sentence can be read more than one way, each reading
is a branch from the head, as long as its probability, amber while MAYANK must ask which was meant.

States follow the session events (bus.py): idle, intent, retrieve, orchestrate, answer, verify,
contradiction, execute, complete, objective. A state with no event never shows.
"""
from __future__ import annotations

import datetime as dt
import math
import os

import numpy as np

from .braille import Canvas
from .design import P

HALF_LIFE_DAYS = 30.0
IDLE_SPIN = 0.07            # radians per second at rest
STATE_LABEL = {
    "idle": "", "loading": "reading your records", "intent": "intent", "retrieve": "retrieving",
    "orchestrate": "routing", "answer": "answering", "verify": "verifying", "contradiction": "contradiction",
    "execute": "executing", "complete": "", "halted": "halted", "error": "", "objective": "objective",
}
CLAIM_COLOUR = {"pending": P.ink3, "sourced": P.plat, "unsupported": P.ink3, "agreed": P.cyan,
                "disputed": P.amber, "contested": P.amber, "computed": P.ink,
                "contradicted": P.amber, "partial": P.ink3}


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


BODY_REGIONS = ("torso", "head", "legs", "arms")   # the page's region codes (mayank-forms.js, packBody)
# how a step of a running objective looks in each of its recorded states (plan_exec.STEP_STATES)
STEP_LOOK = {"done": (P.ink, 1.0, 2), "yours_done": (P.copper, 1.0, 2), "in_progress": (P.fibre, 1.0, 1),
             "waiting": (P.amber, 1.0, 2), "incomplete": (P.amber, 0.7, 1), "failed": (P.amber, 0.8, 1),
             "halted": (P.amber, 0.8, 1), "interrupted": (P.amber, 0.7, 1), "yours": (P.copper, 0.9, 1),
             "blocked": (P.ink3, 0.5, 1), "cancelled": (P.ink3, 0.4, 1), "not_started": (P.plat, 0.75, 1)}
_BODY = None


def body_points():
    """The page's body: positions, normals, layer (0 membrane, 1 neural, 2 field, 3 atmosphere, 4 brain), region
    code, brain depth. None when the file is missing or unreadable (the nucleus then keeps its shells)."""
    global _BODY
    if _BODY is not None:
        return _BODY or None
    try:
        import gzip
        from importlib import resources
        raw = gzip.decompress((resources.files("pcim") / "dashboard" / "mayank-body-26000.bin.gz").read_bytes())
        head = np.frombuffer(raw, dtype=np.uint32, count=2)
        n = int(head[1])
        if int(head[0]) != 0x3144424D or len(raw) != 8 + n * 58:
            raise ValueError("not a MAYANK body file")
        o = 8
        pos = np.frombuffer(raw, np.float32, n * 3, o).reshape(n, 3).astype(np.float64)
        o += n * 12
        normal = np.frombuffer(raw, np.float32, n * 3, o).reshape(n, 3).astype(np.float64)
        o += n * 12
        info = np.frombuffer(raw, np.float32, n * 4, o).reshape(n, 4)
        o += n * 16 + n * 16
        layer = np.frombuffer(raw, np.uint8, n, o).copy()
        region = np.frombuffer(raw, np.uint8, n, o + n).copy()
        order = np.random.default_rng(11).permutation(n)   # a fixed order, so a smaller canvas takes a fair sample
        _BODY = {"pos": pos, "normal": normal, "layer": layer, "region": region, "depth": info[:, 1].astype(np.float64),
                 "order": order}
    except Exception:
        _BODY = False
        return None
    return _BODY


def _hash01(s: str) -> float:
    import hashlib
    return int(hashlib.sha1(s.encode()).hexdigest()[:8], 16) / 0xFFFFFFFF


class Nucleus:
    def __init__(self, structure_n: int = 320, reduced: bool = False, body: bool = True):
        self.reduced = reduced
        self.ambient = os.environ.get("MAYANK_AMBIENT", "") not in ("", "0")   # drift at rest: off unless asked for
        self.ta = 0.0   # the clock of ambient motion: it runs only while something real is happening (or ambient is on)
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
        self.body = body_points() if body else None
        self.form = 0.0               # 0 the body, 1 the records by meaning
        self.form_target = 0.0
        self.pin_meaning = False      # a window showing records by meaning (search, a claim) holds that form
        self.projected = True         # False until the records' places in meaning space are real (mayank.build)
        self.delay = np.zeros(0)
        self.anchor = np.zeros((0, 3))
        self.waves: list[list] = []   # [start time, strength]: real events in flight, as a band down the body
        self.spin = 0.0
        self.objective: dict | None = None   # the compiled objective drawn around the body
        self.grow = 0.0                      # how far it has unfolded (0..1), driven from its event

    def set_structure(self, n: int) -> None:
        self.struct = structure(n)
        self.struct_seed = np.random.default_rng(3).uniform(0, 2 * math.pi, len(self.struct))

    # ------------------------------------------------------------------ data
    def load(self, field: dict) -> None:
        now = dt.datetime.now(dt.timezone.utc)
        ents = [e for e in field.get("entities", []) if e.get("xyz")]
        self.projected = bool(field.get("projected", True))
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
        self.delay = np.array([0.35 * _hash01(i) for i in self.ids])
        self.anchor = self._anchors(ents)
        if not old:
            self.arrive = 0.0
        if self.state == "loading":
            self.set_state("idle")

    def _anchors(self, ents: list[dict]) -> np.ndarray:
        """Each record's place in the body: a point of its region (the page's mayank.REGIONS), a little inside."""
        b = self.body
        if b is None or not ents:
            return self.home.copy()
        inner = b["layer"] <= 1
        out = np.zeros((len(ents), 3))
        for k, e in enumerate(ents):
            code = BODY_REGIONS.index(e.get("region")) if e.get("region") in BODY_REGIONS else 0
            pool = np.nonzero(inner & (b["region"] == code))[0]
            j = pool[int(_hash01(e["id"]) * (len(pool) - 1))] if len(pool) else 0
            out[k] = b["pos"][j] - b["normal"][j] * 0.03
        return out

    def set_state(self, s: str) -> None:
        if s != self.state:
            self.state, self.state_since = s, self.t

    # ------------------------------------------------------------------ events
    def apply(self, ev: dict) -> None:
        k = ev.get("kind")
        if k in ("intent", "answer", "verify", "contradiction", "execute", "halt"):
            self.waves = (self.waves + [[self.t, 1.0 if k in ("answer", "contradiction") else 0.6]])[-6:]
        if k == "intent":
            self.form_target = 0.0 if ev.get("ambition") else 1.0   # an ambition keeps the person at the centre
            self.objective = None
            self.set_state("intent")
            self.lit_target[:] = 0
            self.branches, self.claims, self.selected_claim = [], [], None
            self.focus_target = 0.55
        elif k == "retrieve":
            self.form_target = 1.0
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
        elif k == "objective":
            self.objective = ev
            self.grow = 0.0 if not self.reduced else 1.0
            self.form_target = 0.0
            self.set_state("objective")
        elif k == "execute":
            for r in ev.get("refs", []):
                if r in self.index:
                    j = self.index[r]
                    self.pulse[j] = 1.0
                    self.paths.append([j, 1.0])
            if self.objective is not None and str(ev.get("event", "")).startswith(("task.", "plan.")):
                self.paths.append([-1, 1.0])   # an action of the running objective: drawn out to its step
                self.waves = (self.waves + [[self.t, 0.5]])[-6:]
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
        moving = self.ambient or self.state not in ("idle", "halted")   # at rest, with no event, nothing drifts
        if moving:
            self.ta += dt_s
        spin = 0.0 if (self.reduced or not moving) else IDLE_SPIN * (0.55 if self.state in ("verify", "contradiction") else 1.0)
        self.spin = (self.spin + spin * dt_s + math.pi) % (2 * math.pi) - math.pi
        sway = 0.0 if self.reduced else 0.22 * math.sin(self.ta * 0.11)
        if self.pin_meaning:
            self.form_target = 1.0
        elif self.state in ("idle", "error", "halted") and self.t - self.state_since > 6.0:
            self.form_target = 0.0
        if self.body is None:
            self.form_target = 1.0
        # records by meaning only once their places are real: until then the body holds them (in their regions)
        target = self.form_target if (self.projected or self.body is None) else 0.0
        self.form = target if self.reduced else _ease(self.form, target, dt_s, 2.2)
        self.angle = sway * (1 - self.form) + self.spin * self.form
        self.waves = [w for w in self.waves if self.t - w[0] < 2.2]
        if self.objective is not None:
            self.grow = min(1.0, self.grow + dt_s / (0.01 if self.reduced else 1.8))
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
            want = 1.0 if c["state"] in ("disputed", "contested", "contradicted") else 0.0
            c["split"] = _ease(c["split"], want, dt_s, 3.0)
        for p in self.paths:
            p[1] -= dt_s / 1.4
        self.paths = [p for p in self.paths if p[1] > 0]
        if self.state in ("complete", "execute", "error") and self.t - self.state_since > 2.5:
            self.set_state("idle")
        if self.objective is not None and not self.pin_meaning:
            self.form_target = 0.0

    # ------------------------------------------------------------------ drawing
    def _rot(self, v: np.ndarray):
        a = self.angle
        ca, sa = math.cos(a), math.sin(a)
        tilt = 0.06 + 0.26 * self.form          # the body is seen from the front; the field from a little above
        ct, st = math.cos(tilt), math.sin(tilt)
        x = v[:, 0] * ca + v[:, 2] * sa
        z = -v[:, 0] * sa + v[:, 2] * ca
        y = v[:, 1] * ct - z * st
        z = v[:, 1] * st + z * ct
        return x, y, z

    def _project(self, pts: np.ndarray, w: int, h: int, aspect: float):
        x, y, z = self._rot(pts)
        persp = 3.6 / (3.6 + z)
        scale = min(w / 2.0, h / 2.0 * aspect) * (0.92 - 0.30 * self.form)
        return w / 2 + x * persp * scale, h / 2 - y * persp * scale / aspect, z, persp

    def _draw_body(self, cv: Canvas, w: int, h: int, aspect: float, breathe: float) -> None:
        b = self.body
        budget = int(max(500, min(7000, w * h * 0.30)))   # a fair sample sized to the canvas
        idx = b["order"][:budget]
        nor = b["normal"][idx]
        _, _, nz = self._rot(nor)
        rim = np.clip(1.0 - np.abs(nz), 0.0, 1.0)
        # the page's luminous outline: the membrane is drawn where it turns away from the eye, and only thinly
        # where it faces it, so the inside of the body stays dark and the records read first
        thin = (idx * 2654435761) % 1000
        L = b["layer"][idx]
        keep = ((L == 0) & ((rim > 0.62) | (thin < 90))) | ((L == 4) & (thin < 300)) | ((L != 0) & (L != 4))
        idx, rim = idx[keep], rim[keep]
        pos, lay = b["pos"][idx], b["layer"][idx]
        pos = pos * (1.0 + breathe * 1.4)
        x, y, z, persp = self._project(pos, w, h, aspect)
        fade = 1.0 - self.form
        wave = np.zeros(len(idx))
        for t0, strength in self.waves:   # a real event in flight: a band of light from the head down
            age = self.t - t0
            if self.reduced:
                wave += strength * (1 - age / 2.2) * 0.5
            else:
                wave += strength * (1 - age / 2.2) * np.exp(-((pos[:, 1] - (0.95 - age * 0.9)) / 0.09) ** 2)
        col = np.empty((len(idx), 3), dtype=np.float32)
        inten = np.empty(len(idx), dtype=np.float32)
        copper, plat = np.array(P.copper, np.float32), np.array(P.plat, np.float32)
        m = lay == 0
        col[m] = copper + (plat - copper) * np.clip(rim[m] * 0.40 + 0.02, 0, 0.45)[:, None]
        inten[m] = (0.08 + 0.70 * rim[m] ** 3)
        m = lay == 1
        col[m] = P.fibre
        inten[m] = 0.30
        m = lay == 2
        col[m] = copper * 0.8
        inten[m] = 0.14
        m = lay == 3
        col[m] = P.violet
        inten[m] = 0.16
        m = lay == 4
        core = np.clip(b["depth"][idx][m], 0, 1)
        col[m] = np.array((242, 168, 102), np.float32) + (plat - np.array((242, 168, 102), np.float32)) * (0.25 + 0.5 * core)[:, None]
        inten[m] = 0.32 + 0.30 * core
        col = col + (plat - col) * np.clip(wave, 0, 1)[:, None] * 0.8
        inten = np.clip((inten + wave * 0.55) * (0.6 + 0.4 * persp) * fade, 0, 1)
        if self.lit.max(initial=0) > 0.05:
            inten *= 0.7
        cv.points(x, y, col, inten)

    def _draw_objective(self, cv: Canvas, w: int, h: int, aspect: float) -> list:
        """The objective around the person: steps on rings by dependency level, outcomes outermost, readings
        from the head. Positions are layout, not data; what is drawn (each step, each dependency, each reading
        and its probability) is the compiler's record."""
        o = self.objective
        labels: list = []
        g = self.grow * self.grow * (3 - 2 * self.grow)
        cx_, cy_, _, _ = self._project(np.array([[0.0, 0.42, 0.0]]), w, h, aspect)   # the chest
        hx_, hy_, _, _ = self._project(np.array([[0.0, 0.86, 0.0]]), w, h, aspect)   # the head
        cx, cy, hx, hy = float(cx_[0]), float(cy_[0]), float(hx_[0]), float(hy_[0])
        steps = o.get("steps") or []
        levels = max([s.get("level") or 1 for s in steps] or [1])
        ring0, ring = min(w, h) * 0.20, min(w, h) * 0.30 / max(1, levels)
        pos: dict = {}
        by_level: dict = {}
        for s in steps:
            by_level.setdefault(s.get("level") or 1, []).append(s)
        for L, row in by_level.items():
            r = (ring0 + ring * L) * g
            for i, s in enumerate(row):
                side = 1 if i % 2 == 0 else -1                     # alternate sides: the person stays in the middle
                k = i // 2
                n_side = (len(row) + (1 if side == 1 else 0)) // 2 or 1
                ang = -0.9 + 1.8 * ((k + 0.5) / n_side)            # spread over ±0.9 rad on each side
                px = cx + side * math.cos(ang) * r * 1.25
                py = cy + math.sin(ang) * r
                pos[s.get("id")] = (px, py)
        for s in steps:   # each step waits on the ones before it; a first step starts from the person
            a = pos.get(s.get("id"))
            if not a:
                continue
            deps = [pos[d] for d in s.get("after") or [] if d in pos]
            for b in deps or [(cx, cy)]:
                crosses = (b[0] - cx) * (a[0] - cx) < 0   # a dependency across the body stays quiet behind the person
                cv.line(b[0], b[1], a[0], a[1], P.copper if deps else P.fibre, (0.22 if crosses else 0.5) * g,
                        dash=3 if crosses else (0 if deps else 2))
        state = o.get("state") or {}
        running = bool(o.get("running"))
        for s in steps:
            a = pos.get(s.get("id"))
            if a:
                st = state.get(s.get("id")) or ("in_progress" if running else "not_started")
                col, inten, size = STEP_LOOK.get(st, (P.plat, 0.7, 1))
                if st in ("in_progress", "waiting") and not self.reduced:
                    inten *= 0.75 + 0.25 * math.sin(self.t * 3.0)   # a step being worked on, or waiting on the person
                rng_ = range(-size, size + 1)
                cv.points([a[0] + dx for dx in rng_ for _ in rng_], [a[1] + dy for _ in rng_ for dy in rng_], col, inten * g)
                if self.grow >= 1.0:
                    labels.append((int(a[1] // 4), int(a[0] // 2) + 2, str(s.get("id") or ""),
                                   P.ink if st == "done" else P.amber if st == "waiting" else P.ink3))
        if running or any(v in ("waiting",) for v in state.values()):   # the action in flight goes out to its step
            nxt = next((pos[s["id"]] for s in steps if s.get("id") in pos and state.get(s["id"]) not in ("done", "yours_done")), None)
            for _, life in self.paths[-3:]:
                if nxt:
                    t_ = 1 - life
                    cv.line(cx, cy, cx + (nxt[0] - cx) * min(1, t_ * 1.6), cy + (nxt[1] - cy) * min(1, t_ * 1.6), P.fibre,
                            0.4 + 0.5 * life)
        outs = o.get("outcomes") or []
        R = (ring0 + ring * (levels + 1)) * g
        for i, x in enumerate(outs):   # what the person will have: the outermost ring, over the head
            ang = -math.pi / 2 + (i - (len(outs) - 1) / 2) * 0.35
            px, py = cx + math.cos(ang) * R * 1.25, cy + math.sin(ang) * R
            for s in steps:
                if x.get("id") in (s.get("serves") or []) and s.get("id") in pos:
                    q = pos[s["id"]]
                    cv.line(q[0], q[1], px, py, P.plat, 0.35 * g, dash=3)
            yours = "yours" in str(x.get("by") or "")
            ring_pts = np.linspace(0, 2 * math.pi, 18)
            cv.points(px + np.cos(ring_pts) * 2.2, py + np.sin(ring_pts) * 2.0, P.ink if not yours else P.copper, 0.9 * g)
        rd = [r for r in o.get("readings") or [] if isinstance(r.get("p"), (int, float))]
        if len(rd) > 1:   # intent divergence: one branch per reading, as long as the model rates it
            asks = o.get("status") == "needs_answers"
            for i, r in enumerate(rd):
                ang = -math.pi / 2 + (i - (len(rd) - 1) / 2) * 0.5
                ln_ = min(w, h) * 0.22 * float(r["p"]) * g
                cv.line(hx, hy, hx + math.cos(ang) * ln_ * 1.25, hy + math.sin(ang) * ln_,
                        P.amber if asks else P.violet, 0.8, dash=0 if i == 0 else 2)
        if o.get("status") == "needs_answers":   # MAYANK is waiting on the person: a quiet ring at the head
            ring_pts = np.linspace(0, 2 * math.pi, 26)
            cv.points(hx + np.cos(ring_pts) * 6, hy + np.sin(ring_pts) * 5, P.amber, 0.85)
        return labels

    def draw(self, cv: Canvas) -> list[tuple[int, int, str, tuple]]:
        """Draw onto the canvas; return text labels (row, col, text, rgb) to place over it."""
        cv.clear()
        w, h = cv.w, cv.h
        aspect = 1.0   # braille dots are near square (2 wide x 4 tall in a 1:2 cell)
        labels = []
        breathe = 0.0 if self.reduced else 0.012 * math.sin(self.ta * 0.9)
        # the body: the page's points, coloured as its shader colours them, fading as the records leave it
        if self.body is not None and self.form < 0.98:
            self._draw_body(cv, w, h, aspect, breathe)
        # structure: the shells of the field, fading in as the records arrive by meaning
        if len(self.struct) and self.form > 0.02:
            step = max(1, int(math.ceil(len(self.struct) / max(40, w * h / 30))))   # keep the shells sparse on a small canvas
            seed = self.struct_seed[::step]
            s = self.struct[::step] * (1.0 + breathe)
            wob = 0.0 if self.reduced else 0.015
            s = s + wob * np.stack([np.sin(self.ta * 0.4 + seed), np.cos(self.ta * 0.31 + seed), np.zeros(len(s))], 1)
            sx, sy, sz, _ = self._project(s, w, h, aspect)
            depth = np.clip(0.55 - sz * 0.25, 0.15, 0.8)
            dim = 0.20 if self.state in ("intent", "retrieve", "verify", "contradiction") else 0.30
            cv.points(sx, sy, P.violet, depth * dim * self.form)
        if not len(self.ids):
            return labels
        # entities
        f = np.clip((self.form - self.delay) / 0.65, 0.0, 1.0)
        f = f * f * (3 - 2 * f)                      # each record leaves (and returns) on its own small delay
        pts = self.anchor + (self.home - self.anchor) * f[:, None]
        if self.arrive < 1.0 and len(self.struct):
            src = self.struct[np.arange(len(pts)) % len(self.struct)] if self.body is None else self.anchor * 1.6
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
            if j < 0:
                continue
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
        if self.objective is not None:
            labels += self._draw_objective(cv, w, h, aspect)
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
