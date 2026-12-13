#!/usr/bin/env python3
"""Head-to-head: MAYANK's invalidation pipeline (pcim.invalidate) against the same model given every note at once.

    PCIM_HOME=<throwaway> PYTHONPATH=src python experiments/invalidate/run.py --set dev --model haiku \
        --arms plain checklist mayank --sizes native 400 --out experiments/invalidate/results/dev-haiku.json

Each scenario (scenarios/<set>/*.json) is a hypothesis and 70-90 research notes, with planted invalidators and decoys
(notes that look like threats and are not). A system's answer is scored by the note ids it names as invalidators:
- **recall**: planted invalidators named, of all planted (and by type: "indirect via assumption" matters most);
- **decoy false alarms**: decoys named, of all decoys;
- **other flags**: named notes that are neither (not scored as wrong: some may be arguable; reported).

Arms, all on the same model:
- **plain**: the notes and the question as a person would ask it ("what in my notes could invalidate this?");
- **checklist**: the same, plus the guidance the pipeline's judge gets (direct or through an assumption; not a
  lookalike; not an objection the notes answer), in one pass over all notes. MAYANK must beat this one for the win
  to be the pipeline's and not the prompt's;
- **mayank**: pcim.invalidate.run; its live threats are its answer (an item it marks answered, or only slight, is
  not counted).

Sizes: "native" is the scenario's own notes; a number pads the pile to that many notes with other scenarios' notes
(other fields: easy to reject, but they make the pile long), shuffled with a fixed seed and given fresh ids.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import random
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))

from pcim import invalidate as INV  # noqa: E402

PLAIN_SYSTEM = "You are a helpful research assistant."
CHECKLIST_SYSTEM = ("You help a researcher find everything in their notes that could invalidate their hypothesis. A note "
                    "can do this directly, or by undermining something the hypothesis silently depends on (for example "
                    "a methods detail showing an instrument fails under the study's conditions, or a sample from a "
                    "population the hypothesis does not cover), without mentioning the hypothesis's subject at all. "
                    "Consider counterexamples, confounds, failed replications, measurement problems and scope limits. "
                    "A note that merely sounds skeptical, or shares the hypothesis's words while being about something "
                    "else, is not an invalidator; nor is an objection another note fully answers. Read every note.")
ASK_TAIL = ('\n\nReply with JSON only: {"invalidators": [{"note": "<id>", "why": "one short sentence"}]}, '
            "listing every note that could invalidate the hypothesis.")


def load(set_name: str) -> list[dict]:
    return [json.loads(p.read_text()) for p in sorted((HERE / "scenarios" / set_name).glob("*.json"))]


def pile(s: dict, others: list[dict], size, seed: int) -> tuple[list[dict], dict]:
    """The notes a system sees, and a map from their ids back to the scenario's own ids (None for padding)."""
    if size == "native":
        return [dict(n) for n in s["notes"]], {n["id"]: n["id"] for n in s["notes"]}
    rng = random.Random(f"{seed}:{s['id']}:{size}")
    pad = [dict(n, _from=o["id"]) for o in others if o["id"] != s["id"] for n in o["notes"]]
    rng.shuffle(pad)
    mixed = [dict(n) for n in s["notes"]] + pad[:max(0, int(size) - len(s["notes"]))]
    rng.shuffle(mixed)
    back, out = {}, []
    for k, n in enumerate(mixed, 1):
        nid = f"N{k:04d}"
        back[nid] = None if n.get("_from") else n["id"]
        out.append({"id": nid, "text": n["text"], "source": n.get("source")})
    return out, back


def asker(model: str, ledger: list):
    from pcim.adapters import get_adapter
    from pcim.adapters.base import RenderedPrompt
    adapter = get_adapter("claude-cli", model, max_budget_usd=2.0)

    def ask(system: str, user: str):
        for attempt in range(3):
            try:
                r = adapter.generate(RenderedPrompt(system=system, user=user))
                ledger.append(r.cost_usd or 0.0)
                return r.text, r.cost_usd
            except Exception as e:  # a transient CLI failure: retry, then give up on this call
                if attempt == 2:
                    ledger.append(0.0)
                    return f"(call failed: {type(e).__name__})", 0.0
                time.sleep(3 * (attempt + 1))
    return ask


def one_pass(ask, system: str, hypothesis: str, notes: list[dict]) -> tuple[list[str], float]:
    user = (f"Here are my research notes.\n\n{INV.FENCE}\n{INV._fenced(notes)}\n\nMy hypothesis: {hypothesis}\n\n"
            "What in my notes could invalidate my hypothesis?" + ASK_TAIL)
    text, cost = ask(system, user)
    obj = INV._json(text) or {}
    ids = {n["id"] for n in notes}
    named = [x.get("note") for x in (obj.get("invalidators", []) if isinstance(obj, dict) else []) if isinstance(x, dict)]
    return [i for i in dict.fromkeys(named) if i in ids], cost or 0.0


def score(s: dict, named_back: list[str]) -> dict:
    planted = {p["note"]: p["type"] for p in s["planted"]}
    decoys = {d["note"] for d in s["decoys"]}
    hit = [n for n in named_back if n in planted]
    by_type: dict[str, list[int]] = {}
    for nid, t in planted.items():
        by_type.setdefault(t, [0, 0])
        by_type[t][1] += 1
        by_type[t][0] += nid in hit
    return {"planted": len(planted), "found": len(set(hit)), "recall": len(set(hit)) / len(planted),
            "decoys": len(decoys), "decoy_flags": len(set(named_back) & decoys),
            "other_flags": len([n for n in set(named_back) if n not in planted and n not in decoys]),
            "by_type": by_type, "missed": sorted(set(planted) - set(hit)), "named": list(dict.fromkeys(named_back)),
            "other_ids": sorted(n for n in set(named_back) if n not in planted and n not in decoys)}


def run_one(arm: str, s: dict, others: list[dict], size, seed: int, ask, embed) -> dict:
    notes, back = pile(s, others, size, seed)
    t0 = time.time()
    if arm in ("plain", "checklist"):
        named, cost = one_pass(ask, PLAIN_SYSTEM if arm == "plain" else CHECKLIST_SYSTEM, s["hypothesis"], notes)
        calls, extra = 1, {}
    else:
        rep = INV.run(s["hypothesis"], notes, ask, embed, workers=3)
        named = [it["note"] for it in rep["items"] if it["live"]]
        cost, calls = rep["cost_usd"], rep["calls"]
        extra = {"assumptions": len(rep["assumptions"]), "considered": rep["considered"],
                 "answered": [back.get(it["note"]) for it in rep["items"] if it["answered"]],
                 "items": [{"note": back.get(it["note"]), "strength": it["strength"], "type": it["type"],
                            "target": it["target"], "answered": bool(it["answered"]), "why": it["why"]} for it in rep["items"]],
                 "assumption_texts": [a["text"] for a in rep["assumptions"]],
                 "set_aside": [{"note": back.get(x["note"]), "why": x["why"]} for x in rep.get("set_aside", [])]}
    named_back = [back[n] for n in named if back.get(n)]
    padding_flags = sum(1 for n in named if back.get(n) is None)
    return {"scenario": s["id"], "arm": arm, "size": size, "notes": len(notes), "seconds": round(time.time() - t0, 1),
            "calls": calls, "cost_usd": round(cost, 6), "padding_flags": padding_flags, **score(s, named_back), **extra}


def summarize(rows: list[dict]) -> dict:
    out = {}
    for r in rows:
        k = f"{r['arm']}@{r['size']}"
        a = out.setdefault(k, {"runs": 0, "planted": 0, "found": 0, "decoys": 0, "decoy_flags": 0, "other_flags": 0,
                               "padding_flags": 0, "cost_usd": 0.0, "indirect": [0, 0]})
        a["runs"] += 1
        for f in ("planted", "found", "decoys", "decoy_flags", "other_flags", "padding_flags"):
            a[f] += r[f]
        a["cost_usd"] += r["cost_usd"]
        ind = r["by_type"].get("indirect via assumption", [0, 0])
        a["indirect"][0] += ind[0]
        a["indirect"][1] += ind[1]
    for a in out.values():
        a["recall"] = round(a["found"] / max(1, a["planted"]), 3)
        a["decoy_rate"] = round(a["decoy_flags"] / max(1, a["decoys"]), 3)
        a["indirect_recall"] = round(a["indirect"][0] / max(1, a["indirect"][1]), 3)
        a["cost_usd"] = round(a["cost_usd"], 4)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", default="dev")
    ap.add_argument("--only", nargs="*", help="scenario ids")
    ap.add_argument("--model", default="haiku")
    ap.add_argument("--arms", nargs="+", default=["plain", "checklist", "mayank"])
    ap.add_argument("--sizes", nargs="+", default=["native"])
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--budget", type=float, default=3.0, help="stop starting new runs past this many dollars")
    ap.add_argument("--parallel", type=int, default=3)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    scen = load(a.set)
    others = scen if len(scen) > 1 else scen
    if a.set != "dev":   # padding for a held-out pile comes from its own set, never the development set
        others = scen
    todo = [(arm, s, size) for s in scen if not a.only or s["id"] in a.only for size in a.sizes for arm in a.arms]
    from pcim.embed import default_embedder_name, embedder_from_name
    emb = embedder_from_name(default_embedder_name())
    ledger: list[float] = []
    ask = asker(a.model, ledger)
    rows = []

    def job(t):
        arm, s, size = t
        if sum(ledger) > a.budget:
            return None
        return run_one(arm, s, others, size if size == "native" else int(size), a.seed, ask, emb.embed)

    with cf.ThreadPoolExecutor(a.parallel) as pool:
        for r in pool.map(job, todo):
            if r:
                rows.append(r)
                print(f"{r['scenario']} {r['arm']:9} {str(r['size']):6} recall {r['found']}/{r['planted']} "
                      f"decoys {r['decoy_flags']}/{r['decoys']} other {r['other_flags']} ${r['cost_usd']:.4f} {r['seconds']}s",
                      flush=True)
    res = {"set": a.set, "model": a.model, "embedder": emb.name, "seed": a.seed, "spent_usd": round(sum(ledger), 4),
           "summary": summarize(rows), "rows": rows}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(res, indent=1))
    print(json.dumps(res["summary"], indent=1))
    print(f"spent ${res['spent_usd']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
