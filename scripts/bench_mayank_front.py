"""Measure `mayank` as a person runs it: wall time and peak memory of each command, from a folder outside the repository,
the first run and then the median of the rest. Model calls go to ALTER's test double only (nothing is sent anywhere).

    PYTHONPATH=src python scripts/bench_mayank_front.py [--runs 6] [--json]

It makes a throwaway home with an identity whose only model is the test double, and deletes it afterwards."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CASES = [
    ("mayank --version", ["pcim.front", "--version"]),
    ("mayank --help", ["pcim.front", "--help"]),
    ('mayank "what is 15% of 80"  (kernel, local)', ["pcim.front", "what is 15% of 80"]),
    ('mayank --json "what is 15% of 80"', ["pcim.front", "--json", "what is 15% of 80"]),
    ('mayank "what is 15% of 80" --dry-run', ["pcim.front", "what is 15% of 80", "--dry-run"]),
    ('mayank ask "…"  (ALTER, test-double model)', ["pcim.front", "ask", "what did I decide about canopy?"]),
    ("mayank history", ["pcim.front", "history"]),
    ('before: mayank do "what is 15% of 80"', ["pcim.kernel.cli", "do", "what is 15% of 80"]),
    ('before: alter ask "…"  (test-double model)', ["pcim.alter", "ask", "what did I decide about canopy?"]),
]


def peak_rss_mb(cmd: list[str], env: dict, cwd: str) -> tuple[float, float]:
    """(seconds, peak resident MB) of one run, from /usr/bin/time (-l on macOS, -v on Linux)."""
    flag = "-l" if sys.platform == "darwin" else "-v"
    t0 = time.perf_counter()
    r = subprocess.run(["/usr/bin/time", flag, *cmd], capture_output=True, text=True, env=env, cwd=cwd,
                       stdin=subprocess.DEVNULL)
    dt = time.perf_counter() - t0
    mb = 0.0
    for line in r.stderr.splitlines():
        if "maximum resident set size" in line.lower():
            n = float(line.split()[0] if sys.platform == "darwin" else line.split()[-1])
            mb = n / 1048576 if sys.platform == "darwin" else n / 1024
    return dt, mb


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=6)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    tmp = Path(tempfile.mkdtemp(prefix="mayank-bench-"))
    home = tmp / "home"
    env = {**os.environ, "PCIM_HOME": str(home), "PCIM_EMBEDDER": "hashing-512", "MAYANK_NOTIFY": "0", "MAYANK_LINGER_S": "0",
           "PYTHONPATH": str(REPO / "src")}
    env.pop("PCIM_MASTER_KEY", None)
    subprocess.run([sys.executable, "-c", "import sys; from pathlib import Path; from pcim.engine import PersonalCI; "
                    "h = Path(sys.argv[1]); ci = PersonalCI(h, seed=0); "
                    "(h / 'token').write_text(ci.onboard('me', '', ('mock',))['api_token'])", str(home)], env=env, check=True)
    rows = []
    try:
        for label, args in CASES:
            runs = [peak_rss_mb([sys.executable, "-m", *args], env, str(tmp)) for _ in range(a.runs)]
            rest = [r[0] * 1000 for r in runs[1:]]
            rows.append({"command": label, "first_ms": round(runs[0][0] * 1000), "median_ms": round(statistics.median(rest)),
                         "min_ms": round(min(rest)), "max_ms": round(max(rest)), "peak_rss_mb": round(max(r[1] for r in runs), 1)})
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    sys.path.insert(0, str(REPO / "src"))
    from pcim import front
    route_us = {}
    for text in ("what is 15% of 80", "what did I decide about tree canopy last month?",
                 "write a python function that reverses a string"):
        front.route(text, None)
        t = time.perf_counter()
        for _ in range(2000):
            front.route(text, None)
        route_us[text] = round((time.perf_counter() - t) / 2000 * 1e6, 1)
    out = {"python": sys.version.split()[0], "platform": sys.platform, "runs": a.runs, "commands": rows,
           "route_us_per_call": route_us}
    if a.json:
        print(json.dumps(out, indent=1))
        return 0
    print(f"Python {out['python']} on {out['platform']} · {a.runs} runs each, from a folder outside the repository\n")
    print(f"{'command':48} {'first':>7} {'median':>7} {'min':>6} {'max':>6} {'peak RSS':>9}")
    for r in rows:
        print(f"{r['command']:48} {r['first_ms']:5d}ms {r['median_ms']:5d}ms {r['min_ms']:4d}ms {r['max_ms']:4d}ms {r['peak_rss_mb']:6.1f} MB")
    print("\nrouting (no model): " + " · ".join(f"{t[:30]!r} {us} µs" for t, us in route_us.items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
