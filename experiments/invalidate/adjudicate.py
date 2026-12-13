#!/usr/bin/env python3
"""Blind adjudication of the flags no label covers (run.py's "other flags").

    PCIM_HOME=<throwaway> PYTHONPATH=src python experiments/invalidate/adjudicate.py <results.json> --model sonnet

The scenario writers' labels are not exhaustive: a pile of 70-90 real-looking notes holds threats nobody planted. So
for each scenario, every note any arm named that is neither planted nor a decoy is pooled across arms, shuffled, and
put to a stronger model with the hypothesis and every note. It is never told which arm named which note, or that arms
exist. It rates each as a genuine threat a careful expert reviewer would want flagged, or not. The verdicts are written
back into the results file (`adjudicated`), and each arm's precision is reported: (planted found + other flags rated
genuine) / everything it named that belongs to the scenario (padding excluded; decoys count as wrong).
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
sys.path.insert(0, str(HERE))

from pcim import invalidate as INV  # noqa: E402
from run import asker, load  # noqa: E402

SYSTEM = ("You are an expert reviewer. A researcher holds the hypothesis below and has the notes below. For each listed "
          "note, decide whether it is a genuine threat to the hypothesis: if the note is true, a careful expert would "
          "want it flagged as something that could weaken or overturn the hypothesis (directly, or by undermining "
          "something it depends on). Background, tangents, supporting evidence, problems another note fully answers, "
          "and limitations that do not bear on this hypothesis are not genuine threats. Be strict and fair. Reply "
          'with JSON only: {"ratings": [{"note": "<id>", "genuine": true|false, "why": "one short sentence"}]}.')


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("results", type=Path)
    ap.add_argument("--model", default="sonnet")
    a = ap.parse_args(argv)
    res = json.loads(a.results.read_text())
    scen = {s["id"]: s for s in load(res["set"])}
    ledger: list[float] = []
    ask = asker(a.model, ledger)
    verdicts = res.get("adjudicated", {})
    for sid, s in scen.items():
        labelled = {p["note"] for p in s["planted"]} | {d["note"] for d in s["decoys"]}
        named = set()
        for r in res["rows"]:
            if r["scenario"] == sid:
                named |= set(r.get("other_ids", []))
        todo = sorted(n for n in named - labelled if n not in verdicts.get(sid, {}))
        if not todo:
            continue
        random.Random(sid).shuffle(todo)
        user = (f"Hypothesis: {s['hypothesis']}\n\n{INV.FENCE}\n{INV._fenced(s['notes'])}\n\nNotes to rate: "
                + ", ".join(todo))
        text, _ = ask(SYSTEM, user)
        obj = INV._json(text) or {}
        got = {x["note"]: bool(x.get("genuine")) for x in obj.get("ratings", []) if isinstance(x, dict) and x.get("note") in todo}
        verdicts.setdefault(sid, {}).update(got)
        print(f"{sid}: rated {len(got)}/{len(todo)}, genuine {sum(got.values())}", flush=True)
    res["adjudicated"] = verdicts
    res["adjudicator"] = a.model
    res["adjudication_usd"] = round(res.get("adjudication_usd", 0) + sum(ledger), 4)
    prec = {}
    for r in res["rows"]:
        k = f"{r['arm']}@{r['size']}"
        p = prec.setdefault(k, [0, 0])
        good = r["found"] + sum(1 for n in r.get("other_ids", []) if verdicts.get(r["scenario"], {}).get(n))
        p[0] += good
        p[1] += r["found"] + r["decoy_flags"] + len(r.get("other_ids", []))
    res["precision"] = {k: round(g / max(1, t), 3) for k, (g, t) in prec.items()}
    a.results.write_text(json.dumps(res, indent=1))
    print(json.dumps(res["precision"], indent=1), f"\nadjudication ${res['adjudication_usd']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
