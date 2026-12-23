#!/usr/bin/env python3
"""MAYANK tests its own claims against the repository's evidence, through the real pipeline: `alter research start`
(add the notes, test the hypothesis, keep the test on a watch), then the record (contract mayank/1).

    PCIM_HOME=<throwaway folder> PYTHONPATH=src python scripts/dogfood/mayank_on_itself.py --out experiments/dogfood

Live model calls (claude-cli, Haiku by default): a few cents per hypothesis. Nothing is staged or tuned: the
hypotheses are the founder's claims as written, the notes are the repository's own result and protocol files, and
whatever the pipeline finds is written out as it is. A throwaway PCIM_HOME is required; ~/.pcim is refused.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HYPOTHESES = {
    "watch-beats-rag": "MAYANK's hypothesis watch catches threats to a researcher's hypothesis better than ordinary "
                       "retrieval-augmented checking does.",
    "beats-chatbot": "A researcher gets more from MAYANK's hypothesis test than from asking a general-purpose chatbot "
                     "to critique the same notes.",
}
EVIDENCE = ["experiments/watch/RESULTS.md", "experiments/watch/PROTOCOL.md",
            "experiments/invalidate/RESULTS.md", "experiments/invalidate/PROTOCOL.md"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--provider", default="claude-cli")
    ap.add_argument("--model", default="haiku")
    a = ap.parse_args()
    home = os.environ.get("PCIM_HOME", "")
    if not home or Path(home).expanduser().resolve() == (Path.home() / ".pcim").resolve():
        print("set PCIM_HOME to a throwaway folder", file=sys.stderr)
        return 2
    sys.path.insert(0, str(ROOT / "src"))
    from pcim import alter, mayank

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    with contextlib.redirect_stdout(io.StringIO()):
        alter.main(["setup", "--user", "dogfood", "--providers", a.provider])
    files = [str(ROOT / f) for f in EVIDENCE]
    summary = {"provider": a.provider, "model": a.model, "evidence": EVIDENCE, "runs": {}}
    for slug, hypothesis in HYPOTHESES.items():
        log = io.StringIO()
        with contextlib.redirect_stdout(log):
            code = alter.main(["research", "start", *files, "--hypothesis", hypothesis, "--yes",
                               "--provider", a.provider, "--model", a.model])
        ci, uid = alter.T._open()
        w = [x for x in mayank.watches(ci, uid)["watches"] if x["hypothesis"] == " ".join(hypothesis.split())]
        if code or not w:
            print(log.getvalue(), file=sys.stderr)
            print(f"{slug}: research start exited {code}", file=sys.stderr)
            return 1
        rec = mayank.watch_show(ci, uid, w[-1]["id"])
        (out / f"{slug}.json").write_text(json.dumps(rec, indent=1, sort_keys=True) + "\n")
        (out / f"{slug}.txt").write_text(log.getvalue())
        top = rec["objections"][0] if rec["objections"] else None
        summary["runs"][slug] = {
            "hypothesis": hypothesis, "calls": rec["calls"] + (rec["test"] or {}).get("calls", 0),
            "cost_usd": round(rec["cost_usd"] + (rec["test"] or {}).get("cost_usd", 0.0), 6),
            "notes": (rec["test"] or {}).get("notes"), "assumptions": len(rec["assumptions"]),
            "objections": rec["counts"]["open"], "support": rec["counts"]["support"],
            "undecided": {k: (rec["test"] or {}).get(k) for k in ("unread", "unjudged", "unverified")},
            "strongest": None if top is None else {k: top.get(k) for k in ("strength", "file", "sha256", "why", "text")},
        }
        print(f"{slug}: {rec['counts']['open']} objection(s), {rec['counts']['support']} supporting note(s), "
              f"${summary['runs'][slug]['cost_usd']:.4f}")
    (out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    print(f"total ${sum(r['cost_usd'] for r in summary['runs'].values()):.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
