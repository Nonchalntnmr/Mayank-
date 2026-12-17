"""How fast the full-screen MAYANK draws (pcim/tui). No model is called.

    PYTHONPATH=src python scripts/bench_tui.py
"""
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from pcim.tui import nucleus  # noqa: E402
from pcim.tui.app import App  # noqa: E402
from pcim.tui.protocol import Core, Turn  # noqa: E402


def ms(fn, n=60):
    out = []
    for i in range(n):
        t = time.perf_counter()
        fn(i)
        out.append((time.perf_counter() - t) * 1000)
    return statistics.median(out), max(out)


app = App(open_kernel=None, motion=True)
app.turns = [Turn(text=f"question {i}", answer="**Answer** with a list:\n- one\n- two\n\n| a | b |\n|---|---|\n| 1 | 2 |",
                  label="corroborated", arms=["claude-cli:haiku", "claude-cli:sonnet"], ms=2100, cost=0.003, status="corroborated")
             for i in range(12)]
print(f"points in the core: {len(nucleus.FIELD.pts)}")
for cols, rows in ((80, 24), (120, 40), (200, 60), (320, 90)):
    med, worst = ms(lambda i: app.frame(cols, rows, now=10 + i / 24))
    print(f"full frame {cols}×{rows}: median {med:.2f} ms, worst {worst:.2f} ms")
for phase in ("idle", "memory", "orchestrate", "verify", "contradict", "execute"):
    core = Core(phase=phase, since=0, arms=["a", "b"], memory=[{"score": .8, "age_days": 3}] * 4,
                claim="disputed" if phase == "contradict" else None)
    med, worst = ms(lambda i: nucleus.render(core, 10 + i / 24, 84, 16))
    print(f"core alone, {phase:11}: median {med:.2f} ms")
