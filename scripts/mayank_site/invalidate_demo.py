#!/usr/bin/env python3
"""Record the public demonstration's hypothesis tests: MAYANK's invalidation pipeline, run once with a real model on
the demonstration's made-up notebook (a fresh throwaway home seeded by scripts/mayank_demo.py), and a watch on the
same hypothesis with a few made-up notes arriving one at a time, kept in scripts/mayank_site/demo-invalidate.json. The static site shows these, labelled as recorded: it cannot call a model.

    PYTHONPATH=src python scripts/mayank_site/invalidate_demo.py [--model haiku]

Only made-up records go to the model (the throwaway home holds nothing else). Each report keeps note text, not ids:
ids change with every seed, and the page finds each note's point by its words.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "scripts"))

from mayank_demo import open_home, seed  # noqa: E402
from pcim import mayank  # noqa: E402

HYPOTHESES = [
    "Street trees cool city blocks: each 10 points of canopy cover lowers a block's 3 pm street temperature by about 0.5 C.",
]
ARRIVING = [   # made-up notes that arrive after the watch starts, in this order
    "Ordered 200 more zip ties and two spare radiation shields",
    "Pendant maker's technical note: white shields under-ventilate in still air; readings run high whenever wind is below 1 m/s",
    "A reviewer asks whether the Harbour Street logger is a counterexample to canopy cooling",
    "Priya re-ran the regression on the 31 loggers with 2023 data: the canopy slope drops from -0.054 to -0.011 C per point",
    "Council meeting moved to 14 March",
]
OUT = Path(__file__).with_name("demo-invalidate.json")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="haiku")
    ap.add_argument("--coverage-only", action="store_true",
                    help="add the coverage pass to the recorded tests (same notebook, same assumptions), nothing else")
    a = ap.parse_args(argv)
    with tempfile.TemporaryDirectory(prefix="mayank-inv-demo-") as tmp:
        home, ci = open_home(Path(tmp) / "home", fresh=True)
        uid = seed(home, ci)["uid"]
        ci.consent(uid, "user", "egress", provider="anthropic", note="the demonstration's recorded hypothesis test: made-up records only")
        if a.coverage_only:
            return add_coverage(ci, uid, a.model)
        reports = []
        for h in HYPOTHESES:
            rep = mayank.invalidate(ci, uid, h, provider="claude-cli", model=a.model)
            assert all(it["text"].startswith("[demo]") for it in rep["items"]), "a record that is not demonstration data"
            for it in rep["items"]:
                it.pop("note", None)
                if it.get("answered"):
                    by = next((r for r in ci.memory.current(uid, dt.datetime.now(dt.timezone.utc)) if r.id == it["answered"]["by"]), None)
                    it["answered"] = {"text": by.content if by else None, "why": it["answered"]["why"]}
            reports.append({k: rep[k] for k in ("hypothesis", "assumptions", "items", "set_aside", "considered", "notes",
                                                "calls", "cost_usd", "model")})
        # then the watch: the first hypothesis under watch, and notes arriving one at a time
        w = mayank.watch_start(ci, uid, HYPOTHESES[0], provider="claude-cli", model=a.model)
        arrivals = []
        current = lambda: {r.id: r.content for r in ci.memory.current(uid, dt.datetime.now(dt.timezone.utc))}
        for text in ARRIVING:
            ci.remember(uid, "[demo] " + text, "fact")
            mayank.watch_check(ci, uid, w["id"])
            doc = next(x for x in mayank.watches(ci, uid)["watches"] if x["id"] == w["id"])
            alert = next((x for x in doc["alerts"] if x["text"] == "[demo] " + text), None)
            answered = next((x for x in doc["answered"] if x["text"] == "[demo] " + text), None)
            v = alert or answered
            arrivals.append({"text": "[demo] " + text, "verdict": "alert" if alert else "answered" if answered else "quiet",
                             "type": v["type"] if v else None, "strength": v["strength"] if v else None,
                             "why": v["why"] if v else None,
                             "answered_by": current().get(answered["answered_by"]) if answered else None})
        watch = {"hypothesis": HYPOTHESES[0], "assumptions": w["assumptions"], "arrivals": arrivals,
                 "cost_usd": next(x for x in mayank.watches(ci, uid)["watches"] if x["id"] == w["id"])["cost_usd"]}
    OUT.write_text(json.dumps({"model": reports[0]["model"], "recorded": dt.date.today().isoformat(), "reports": reports,
                               "watch": watch}, indent=1) + "\n")
    print(f"wrote {OUT.relative_to(REPO)}: " + "; ".join(f"{len(r['items'])} items, ${r['cost_usd']:.3f}" for r in reports)
          + "; watch: " + ", ".join(x["verdict"] for x in watch["arrivals"]) + f" (${watch['cost_usd']:.3f})")
    return 0


def add_coverage(ci, uid: str, model: str) -> int:
    """The coverage pass (pcim.invalidate.coverage) for each recorded test, with a real model, on the same made-up
    notebook and the assumptions already recorded; evidence kept as note text (ids change with every seed)."""
    from pcim import invalidate as INV
    doc = json.loads(OUT.read_text())
    notes, _withheld, ask, model_name = mayank._governed(ci, uid, "claude-cli", model)
    assert all(n["text"].startswith("[demo]") for n in notes), "a record that is not demonstration data"
    text = {n["id"]: n["text"] for n in notes}
    cost = 0.0
    for rep in doc["reports"]:
        cov, c = INV.coverage(ask, ci.embedder.embed, rep["hypothesis"], rep["assumptions"], notes)
        cost += c
        if cov is None:
            raise SystemExit("the coverage reply could not be read; nothing written")
        rep["coverage"] = [{**x, "evidence": [text[i] for i in x["evidence"]] if x["evidence"] is not None else None}
                           for x in cov]
        rep["coverage_recorded"] = {"model": model_name, "date": dt.date.today().isoformat(), "cost_usd": round(c, 6)}
    OUT.write_text(json.dumps(doc, indent=1) + "\n")
    for rep in doc["reports"]:
        un = [x["assumption"] for x in rep["coverage"] if x["checked"] is False]
        print(f"coverage: {len(rep['coverage'])} assumptions, unchecked {un} (${cost:.4f}, {model_name})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
