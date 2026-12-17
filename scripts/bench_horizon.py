"""Frame cost of MAYANK's terminal view (pcim/horizon), measured: draw + diff, per terminal size and store size.

    PYTHONPATH=src python scripts/bench_horizon.py [--json]

Synthetic fields only (random positions, no records): this measures drawing, not data. The idle frame rate is
24/s while anything moves, 12/s at rest, 4/s after 45 s untouched; --lite and reduced motion cap it at 6/s.
"""
import argparse
import json
import platform
import statistics
import time

import numpy as np

from pcim.horizon import tui


def field(n: int, seed: int = 1) -> dict:
    rng = np.random.default_rng(seed)
    xyz = np.clip(rng.normal(0, 0.45, (n, 3)), -1, 1)
    return {"entities": [{"id": f"e{i}", "kind": "memory", "xyz": xyz[i].tolist(), "weight": float(rng.uniform(.2, 1)),
                          "t": None, "meta": {}} for i in range(n)],
            "links": [{"a": f"e{i}", "b": f"e{i + 1}", "rel": "supersedes"} for i in range(0, min(n - 1, 300), 3)]}


def bench(cols: int, rows: int, n: int, frames: int = 60, busy: bool = False) -> dict:
    app = tui.App(cols, rows, depth=24)
    app.on_field(field(n))
    app.home = {"goals": [], "waiting": [], "due": [], "recent": [], "running": [], "unread": [], "halted": False}
    if busy and n:
        app.on_event({"kind": "intent", "text": "q", "seq": 1})
        app.on_event({"kind": "retrieve", "hits": [{"id": f"e{i}", "score": 1 - i / 20, "about": True} for i in range(16)]})
        app.on_event({"kind": "orchestrate", "chosen": "claude-cli:haiku", "fallbacks": ["anthropic:claude-haiku-5-5"]})
        app.on_event({"kind": "claims", "claims": [f"claim {i}" for i in range(8)]})
        for i in range(8):
            app.on_event({"kind": "verify", "i": i, "state": "sourced", "evidence": [f"e{i}", f"e{i + 1}"]})
    for _ in range(40):
        app.nucleus.step(0.05)
    ms, size = [], []
    for _ in range(frames):
        app.nucleus.step(1 / 24)
        t = time.perf_counter()
        app.draw()
        out = app.screen.frame()
        ms.append((time.perf_counter() - t) * 1000)
        size.append(len(out.encode()))
    ms.sort()
    return {"cols": cols, "rows": rows, "records": n, "busy": busy, "p50_ms": round(statistics.median(ms), 2),
            "p95_ms": round(ms[int(len(ms) * .95) - 1], 2), "kb_per_frame": round(statistics.median(size[1:]) / 1024, 1)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    rows = []
    for cols, r in ((80, 24), (120, 36), (200, 60), (320, 90)):
        for n in (0, 200, 1000, 4000):
            rows.append(bench(cols, r, n))
    rows.append(bench(200, 60, 1000, busy=True))
    rows.append(bench(320, 90, 4000, busy=True))
    if a.json:
        print(json.dumps({"machine": platform.platform(), "python": platform.python_version(), "rows": rows}, indent=2))
        return 0
    print(f"{platform.platform()} · Python {platform.python_version()}")
    print(f"{'size':>8} {'records':>8} {'state':>6} {'p50 ms':>8} {'p95 ms':>8} {'KB/frame':>9}")
    for x in rows:
        print(f"{x['cols']}x{x['rows']:<4} {x['records']:>8} {'busy' if x['busy'] else 'idle':>6} {x['p50_ms']:>8} {x['p95_ms']:>8} "
              f"{x['kb_per_frame']:>9}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
