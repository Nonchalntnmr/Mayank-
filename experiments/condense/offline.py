"""Offline check of invalidate.condense on recorded test outputs: no model call, no spend.

Metric, stated before it was computed (see README.md): on the 12 recorded development runs
(experiments/invalidate/results/dev-v3-haiku.json, 6 scenarios x native/400 notes), how many planted threats
a researcher sees in the default view, and how many entries that view has:

- before: every live strong or moderate threat, one entry per note (what `alter research test` printed);
- after: every strong group and the first 5 moderate groups. A planted note counts as seen when it leads a shown
  group ("lead") or is one of a shown group's notes ("member"); both are reported.

Added after the first computation (so not pre-stated): decoys (labelled non-threats and answered objections) shown
as entries in the default view, before and after.

Also run over the live Kroger-Albertsons receipt (PR #209) when its JSON path is given.

    PYTHONPATH=src python experiments/condense/offline.py [--embedder hashing-512|st:...] [--kroger receipt.json]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from pcim import embed as E
from pcim import invalidate as INV

HERE = Path(__file__).resolve().parent
INVDIR = HERE.parent / "invalidate"


def view_before(items):
    return [it for it in items if it["live"] and it["strength"] != "slight"]


def dev(emb) -> dict:
    d = json.loads((INVDIR / "results" / "dev-v3-haiku.json").read_text())
    rows, tot = [], {"planted": 0, "found": 0, "before_seen": 0, "after_lead": 0, "after_member": 0,
                     "before_len": 0, "after_len": 0, "decoys_before": 0, "decoys_after_lead": 0}
    for r in d["rows"]:
        if r["arm"] != "mayank":
            continue
        sc = json.loads((INVDIR / "scenarios" / "dev" / f"{r['scenario']}.json").read_text())
        notes = {n["id"]: n for n in sc["notes"]}
        planted = {p["note"] for p in sc["planted"]}
        decoys = {x["note"] for x in sc["decoys"]}
        items = []
        for k, it in enumerate(r["items"], 1):
            n = notes.get(it["note"], {"text": "", "source": None})
            items.append({**it, "text": n["text"], "source": n.get("source"), "origin": n.get("source"),
                          "live": not it["answered"], "rank": k})
        before = view_before(items)
        rep = INV.condense(items, emb.embed, tuple(emb.relevance_band))
        shown = [g for g in rep["groups"] if g["shown"]]
        lead = {g["lead"] for g in shown}
        member = {n for g in shown for n in g["notes"]}
        row = {"scenario": r["scenario"], "size": r["size"], "planted": len(planted),
               "found": len(planted & {it["note"] for it in items if it["live"]}),
               "before_seen": len(planted & {it["note"] for it in before}),
               "after_lead": len(planted & lead), "after_member": len(planted & member),
               "before_len": len(before), "after_len": len(shown), "groups": len(rep["groups"]),
               "decoys_before": len(decoys & {it["note"] for it in before}), "decoys_after_lead": len(decoys & lead)}
        rows.append(row)
        for k in tot:
            tot[k] += row[k]
    return {"rows": rows, "total": tot}


def kroger(emb, path: str) -> dict:
    d = json.loads(Path(path).read_text())
    items = []
    for k, t in enumerate(d["threats"], 1):
        m = t["model"]
        items.append({"note": t["note"], "text": t["passage"], "origin": t.get("file"), "source": t.get("file"),
                      "strength": m["strength"], "type": m.get("type"), "target": m.get("against"),
                      "assumption": m.get("against"), "why": m.get("why"), "live": bool(t.get("live")),
                      "addressed": t.get("addressed"), "rank": k, "paragraph": t.get("paragraph")})
    before = view_before(items)
    rep = INV.condense(items, emb.embed, tuple(emb.relevance_band))
    shown = [g for g in rep["groups"] if g["shown"]]
    by = {it["note"]: it for it in items}
    view = [{"rank": g["rank"], "strength": g["strength"], "type": g["type"], "against": g["target"],
             "notes": len(g["notes"]), "sources": g["sources"],
             "lead": {"file": by[g["lead"]]["origin"], "paragraph": by[g["lead"]]["paragraph"],
                      "passage": g["text"][:400], "why": g["why"]}} for g in shown]
    return {"live": sum(1 for it in items if it["live"]), "before_len": len(before),
            "groups": len(rep["groups"]), "after_len": len(shown), "rest": rep["rest"], "default_view": view}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--embedder", default=E.HASHING_NAME)
    ap.add_argument("--kroger")
    ap.add_argument("--out")
    a = ap.parse_args()
    emb = E.embedder_from_name(a.embedder)
    out = {"embedder": emb.name, "band": list(emb.relevance_band), "show_moderate": INV.SHOW_MODERATE,
           "same_argument": INV.SAME_ARGUMENT, "dev": dev(emb)}
    if a.kroger:
        out["kroger"] = kroger(emb, a.kroger)
    text = json.dumps(out, indent=1)
    if a.out:
        Path(a.out).write_text(text + "\n")
    print(json.dumps({"embedder": out["embedder"], "dev_total": out["dev"]["total"],
                      **({"kroger": {k: v for k, v in out["kroger"].items() if k != "default_view"}} if a.kroger else {})}))


if __name__ == "__main__":
    main()
