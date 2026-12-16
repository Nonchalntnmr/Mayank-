#!/usr/bin/env python3
"""Grade a sample of the watch's OTHER alerts (not the case's contradicting paper) with a second model.

    PYTHONPATH=src python experiments/papers/adjudicate.py experiments/papers/results/haiku.json --model sonnet

Up to 40 alerts, drawn with seed 7 from every `mayank` alert on a work other than the case's paper. Each is graded:
does the paper report evidence against the hypothesis or against something it depends on? The grade is a model's
(Claude Sonnet 5.5), reported as such; the texts are the titles and abstracts OpenAlex gave the watch.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "experiments" / "invalidate"))

from pcim import invalidate as INV  # noqa: E402
from pcim import papers as P  # noqa: E402

SAMPLE, SEED = 40, 7
GRADE = ("You grade an alert from a literature watch. Given a hypothesis and a paper (title and abstract), decide: "
         "does the paper report evidence against the hypothesis, or against something the hypothesis depends on? "
         "Only sharing its subject, supporting it, being about something else, or merely discussing it does not "
         'count. Reply with JSON only: {"against": true|false, "why": "one short sentence"}.')


def works_in_cache() -> dict[str, dict]:
    cache = json.loads((HERE / "results" / "openalex-cache.json").read_text())
    out = {}
    for page in cache.values():
        for w in page.get("results", []) if "results" in page else [page]:
            if w.get("title"):
                out["paper:" + str(w["id"]).rsplit("/", 1)[-1]] = {
                    "title": " ".join(w["title"].split()),
                    "abstract": P.abstract(w.get("abstract_inverted_index"))[:P.ABSTRACT_CHARS]}
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("results")
    ap.add_argument("--model", default="sonnet")
    a = ap.parse_args()
    res = json.loads(Path(a.results).read_text())
    hyp = {c["id"]: c["hypothesis"] for c in json.loads((HERE / "cases.json").read_text())["cases"]}
    pool = sorted({(r["case"], p) for r in res["rows"] for p in r["mayank"]["other_alerts"]})
    random.Random(SEED).shuffle(pool)
    sample = pool[:SAMPLE]
    works = works_in_cache()
    from run import asker  # noqa: E402  (the invalidation experiment's)
    ledger: list[float] = []
    ask = asker(a.model, ledger)
    graded = []
    for case, pid in sample:
        w = works[pid]
        text = w["title"] + (f". {w['abstract']}" if w["abstract"] else "")
        out, _ = ask(GRADE, f"Hypothesis: {hyp[case]}\n\n{INV.FENCE}\nThe paper:\n{INV._fenced([{'id': pid, 'text': text}])}")
        obj = INV._json(out) or {}
        obj = obj if isinstance(obj, dict) else {}
        graded.append({"case": case, "paper": pid, "title": w["title"][:160], "against": bool(obj.get("against")),
                       "why": str(obj.get("why") or "")[:240]})
        print(f"{int(graded[-1]['against'])} {case:22} {w['title'][:80]}", flush=True)
    n = len(graded)
    k = sum(g["against"] for g in graded)
    out = {"model": a.model, "pool": len(pool), "sample": n, "against": k, "cost_usd": round(sum(ledger), 4),
           "graded": graded}
    Path(a.results).with_name(Path(a.results).stem + "-adjudicated.json").write_text(json.dumps(out, indent=1))
    print(f"{k}/{n} of the sampled other alerts report evidence against (graded by {a.model}); pool {len(pool)}; "
          f"${out['cost_usd']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
