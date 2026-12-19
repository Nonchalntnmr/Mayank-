#!/usr/bin/env python3
"""Offline timing of the retrieval and field paths at synthetic sizes, through the public API.

    PYTHONPATH=src PCIM_EMBEDDER=hashing-512 python scripts/bench_omega_perf.py --root /private/tmp/.../perf 1000 10000 50000

Builds (or reuses) a home per size under --root, then reports median, min and max of --reps repeats for:
select_context (the `ask` path), mayank.build(project=False), mayank.field cold, and memory.search warm.
Never touches ~/.pcim. No model calls. Not a test: it asserts nothing about time.
"""
from __future__ import annotations

import argparse
import random
import statistics as st
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.append(str(REPO / "src"))  # PYTHONPATH wins when set, so the same script can time another checkout

from pcim import mayank  # noqa: E402
from pcim.embed import HashingEmbedder  # noqa: E402
from pcim.engine import PersonalCI  # noqa: E402
from pcim.exchange import ClaimLedger  # noqa: E402
from pcim.governor import Governor  # noqa: E402
from pcim.tasks import TaskQueue  # noqa: E402
from pcim.workspace import Workspace  # noqa: E402

VOCAB = [f"{a}{b}" for a in ("gar", "hos", "ele", "riv", "stu", "can", "tre", "hea", "dat", "pla") for b in
         ("den", "pital", "phant", "er", "dent", "opy", "e", "t", "a", "n", "ning", "ts", "ck", "lo", "ma", "ra")] * 20


def home_for(root: Path, n: int) -> PersonalCI:
    home = root / f"home{n}"
    fresh = not (home / "pcim.db").exists()
    ci = PersonalCI(home, embedder=HashingEmbedder(512))
    if fresh:
        ci.onboard("u", "u")
        rng = random.Random(1)
        for _ in range(n):
            ci.remember("u", " ".join(rng.choice(VOCAB) for _ in range(rng.randint(8, 20))),
                        kind=rng.choice(["fact", "preference", "episode", "constraint"]))
    return ci


def timed(fn, reps: int) -> str:
    xs = []
    for _ in range(reps):
        t = time.perf_counter()
        fn()
        xs.append((time.perf_counter() - t) * 1000)
    return f"median {st.median(xs):8.1f} ms  min {min(xs):8.1f}  max {max(xs):8.1f}  (n={reps})"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("sizes", nargs="*", type=int, default=[1000, 10000])
    ap.add_argument("--root", required=True, help="a scratch directory; homes are made under it")
    ap.add_argument("--reps", type=int, default=5)
    a = ap.parse_args()
    root = Path(a.root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    q = "what should I do about the hospital elephant garden"
    for n in a.sizes:
        ci = home_for(root, n)
        uid = "u"
        ws = Workspace(ci)
        ledger = ClaimLedger(ws)
        kw = {"ws": ws, "queue": TaskQueue(ws, Governor(ws), claims=ledger), "ledger": ledger}
        ci.select_context(uid, q, "mock", "mock", 1200, "ref")  # warm the per-process indexes
        ci.memory.search(uid, q, k=10)
        print(f"N={n}")
        print("  select_context warm     ", timed(lambda: ci.select_context(uid, q, "mock", "mock", 1200, "ref"), a.reps))
        print("  memory.search warm      ", timed(lambda: ci.memory.search(uid, q, k=10), a.reps))
        print("  mayank.build(project=F) ", timed(lambda: mayank.build(ci, uid, project=False, **kw), a.reps))
        f = mayank.build(ci, uid, project=False, **kw)
        print(f"  field: entities={len(f['entities'])} omitted={f['omitted']} sources="
              f"{ {s['name']: s['entities'] for s in f['sources'] if s['entities']} }")


if __name__ == "__main__":
    main()
