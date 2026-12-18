"""Run the scoped OMEGA offline evaluation against one checkout.

    python experiments/omega/run.py --src /path/to/checkout/src --label before|after [--tracks t2,t1,t7] [--seed 7]

Each track runs in a subprocess with PYTHONPATH=<src>, PCIM_EMBEDDER=hashing-512 and a fresh PCIM_HOME under
the system temp folder (OMEGA_SCRATCH overrides it). A missing feature is recorded as not_available; a crash as error.
Results: experiments/omega/results/<label>/results.json
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
TMP = Path(os.environ.get("OMEGA_SCRATCH") or tempfile.gettempdir()) / "omega-eval"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True, type=Path)
    ap.add_argument("--label", required=True)
    ap.add_argument("--tracks", default="t2,t1,t7")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--python", default=sys.executable)
    ap.add_argument("--timeout", type=int, default=600)
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args()
    src = a.src.resolve()
    out = a.out or HERE / "results" / a.label
    out.mkdir(parents=True, exist_ok=True)
    head = subprocess.run(["git", "-C", str(src.parent), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    res = {"label": a.label, "src": str(src), "head": head, "seed": a.seed, "embedder": "hashing-512",
           "started": time.strftime("%Y-%m-%dT%H:%M:%S"), "tracks": {}}
    for tr in a.tracks.split(","):
        home = TMP / f"{a.label}-{tr}-{os.getpid()}"
        home.mkdir(parents=True, exist_ok=True)
        env = {**os.environ, "PYTHONPATH": str(src), "PCIM_EMBEDDER": "hashing-512", "PCIM_HOME": str(home), "PYTHONDONTWRITEBYTECODE": "1"}
        t0 = time.time()
        try:
            p = subprocess.run([a.python, str(HERE / "worker.py"), tr, "--seed", str(a.seed)], env=env, capture_output=True,
                               text=True, timeout=a.timeout, cwd=str(home))
            line = p.stdout.rsplit("@@RESULT@@", 1)
            r = json.loads(line[1]) if len(line) == 2 else {"status": "error", "why": (p.stderr or p.stdout)[-400:]}
        except subprocess.TimeoutExpired:
            r = {"status": "error", "why": "timeout"}
        r["seconds"] = round(time.time() - t0, 2)
        res["tracks"][tr] = r
        print(f"{tr}: {r['status']} ({r['seconds']} s)" + (f" {r.get('why','')[:120]}" if r["status"] != "ok" else ""))
    (out / "results.json").write_text(json.dumps(res, indent=1) + "\n")
    print("wrote", out / "results.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
