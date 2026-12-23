"""The claim check (`horizon/verify.match`) on the fresh frozen sets: one claim at a time, no model, no network.

    PCIM_HOME=<throwaway> PYTHONPATH=src python experiments/claims/run.py --split dev|heldout \
        --embedder semantic|hashing --out FILE [--quiet]

Prints the measures PROTOCOL.md fixes and writes every case's result to --out. With --quiet nothing about a single
case is printed: the held-out set is read through its totals until the final comparison.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import subprocess
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
EMBEDDERS = {"semantic": "st:sentence-transformers/all-MiniLM-L6-v2", "hashing": "hashing-512"}
EXPECT = {"supported": "sourced", "partial": "partial", "contradicted": "contradicted",
          "unsupported": "unsupported", "contested": "contested"}
NOT_BACKED = ("contradicted", "partial", "unsupported")    # truth classes a "near your records" would falsely reassure
NOT_CONTRA = ("supported", "partial", "unsupported")       # truth classes a "may say otherwise" would falsely warn


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def wilson(k: int, n: int, z: float = 1.959964) -> list:
    if n == 0:
        return [None, None]
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(c - h, 3), round(c + h, 3)]


def rate(rows: list, denom, event) -> dict:
    sel = [r for r in rows if denom(r)]
    k = sum(1 for r in sel if event(r))
    return {"k": k, "n": len(sel), "rate": round(k / len(sel), 3) if sel else None, "ci95": wilson(k, len(sel))}


def false_reassurance(r) -> bool:
    return r["state"] == "sourced"


def false_warning(r) -> bool:
    return r["state"] == "contradicted"


def missed_support(r) -> bool:
    return r["state"] != "sourced"


def correct(r) -> bool:
    return r["state"] == EXPECT[r["truth"]]


def metrics(rows: list) -> dict:
    """Every measure PROTOCOL.md names, from the per-case rows."""
    m = {
        "false_reassurance": rate(rows, lambda r: r["truth"] in NOT_BACKED, false_reassurance),
        "false_warning": rate(rows, lambda r: r["truth"] in NOT_CONTRA, false_warning),
        "missed_support": rate(rows, lambda r: r["truth"] == "supported", missed_support),
        "exact": rate(rows, lambda r: True, correct),
        "recall": {t: rate(rows, lambda r, t=t: r["truth"] == t, correct) for t in EXPECT},
        "false_reassurance_by_truth": {t: rate(rows, lambda r, t=t: r["truth"] == t, false_reassurance) for t in NOT_BACKED},
        "false_reassurance_aligned": rate(rows, lambda r: r["truth"] in NOT_BACKED,
                                          lambda r: r["state"] == "sourced" and r["strength"] == "aligned"),
        "false_warning_by_truth": {t: rate(rows, lambda r, t=t: r["truth"] == t, false_warning) for t in NOT_CONTRA},
        "errors": sum(1 for r in rows if r["state"] == "error"),
    }
    conf = Counter((r["truth"], r["state"] if r["state"] != "sourced" else f"sourced/{r['strength']}") for r in rows)
    m["confusion"] = {f"{t} -> {s}": n for (t, s), n in sorted(conf.items())}
    by_sub = Counter((r["truth"], r["sub"], correct(r)) for r in rows)
    m["by_sub"] = {f"{t}/{s}": {"right": by_sub[(t, s, True)], "n": by_sub[(t, s, True)] + by_sub[(t, s, False)]}
                   for (t, s) in sorted({(t, s) for t, s, _ in by_sub})}
    return m


def commit(root: Path) -> dict:
    def git(*a):
        try:
            return subprocess.run(["git", *a], cwd=root, capture_output=True, text=True, timeout=20).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return ""
    return {"head": git("rev-parse", "HEAD"), "checker_dirty": bool(git("status", "--porcelain", "--", "src/pcim/horizon"))}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=("dev", "heldout"), required=True)
    ap.add_argument("--embedder", choices=tuple(EMBEDDERS), required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--quiet", action="store_true", help="print totals only, never a single case")
    a = ap.parse_args()
    home = os.environ.get("PCIM_HOME", "")
    if not home or Path(home).expanduser().resolve() == (Path.home() / ".pcim").resolve():
        print("set PCIM_HOME to a throwaway folder", file=sys.stderr)
        return 2
    os.environ["PCIM_EMBEDDER"] = EMBEDDERS[a.embedder]
    os.environ["HF_HUB_OFFLINE"] = "1"    # the model must already be on this machine; nothing is fetched
    from pcim.engine import PersonalCI
    from pcim.horizon import verify

    f = HERE / "sets" / f"{a.split}.json"
    cases = json.loads(f.read_text())["cases"]
    ci = PersonalCI(Path(home) / f"claims-{a.split}-{a.embedder}", seed=0)
    rows = []
    for c in cases:
        try:
            out = verify.match(ci, [c["claim"]], c["records"])[0]
            ev = out.get("evidence") or []
            state, strength, err = out["state"], (ev[0].get("strength") if ev else None), None
            ids = [e["id"] for e in ev]
        except Exception as e:  # a crash is a result, not a reason to stop
            state, strength, ids, err = "error", None, [], f"{type(e).__name__}: {e}"[:200]
        rows.append({"id": c["id"], "notebook": c["notebook"], "truth": c["truth"], "sub": c["sub"], "state": state,
                     "strength": strength, "evidence": ids, "error": err})
    root = HERE.parents[1]
    res = {"split": a.split, "embedder": ci.embedder.name, "band": list(getattr(ci.embedder, "relevance_band", [])),
           "set_sha256": sha(f), "code": commit(root), "n": len(rows), "metrics": metrics(rows), "rows": rows}
    Path(a.out).write_text(json.dumps(res, indent=1, sort_keys=True))
    m = res["metrics"]
    show = {k: m[k] for k in ("false_reassurance", "false_warning", "missed_support", "exact", "errors")}
    show["recall"] = {t: f"{v['k']}/{v['n']}" for t, v in m["recall"].items()}
    show["false_reassurance_by_truth"] = {t: f"{v['k']}/{v['n']}" for t, v in m["false_reassurance_by_truth"].items()}
    show["false_reassurance_aligned"] = m["false_reassurance_aligned"]
    print(json.dumps({"split": a.split, "embedder": res["embedder"], "code": res["code"], **show}, indent=1))
    if not a.quiet:
        print(json.dumps(m["confusion"], indent=1))
        for r, c in zip(rows, cases):
            if not correct(r):
                print(f"{r['id']} {r['truth']}/{r['sub']} -> {r['state']}/{r['strength']}: {c['claim']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
