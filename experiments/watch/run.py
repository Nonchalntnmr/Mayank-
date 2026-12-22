#!/usr/bin/env python3
"""Keeps watching: MAYANK (pcim.watch) against the same model checking each new note as it arrives.

    PCIM_HOME=<throwaway> PYTHONPATH=src python experiments/watch/run.py --set dev --model haiku \
        --arms plain context mayank --out experiments/watch/results/dev-haiku.json

Scenarios are the invalidation experiment's (experiments/invalidate/scenarios). Each becomes a stream:
- **already kept**: the scenario's ordinary notes (neither planted nor decoys), except a fifth of them held back,
  and every note an "answered objection" decoy names as its answer (so the objection arrives already answered);
- **arriving, one at a time, shuffled with a fixed seed**: the planted invalidators, the decoys, the held-back
  ordinary notes, and a few notes from other scenarios (other fields).

Arms, all on the same model, each judging every arriving note at once:
- **plain**: the hypothesis and the new note (what pasting each new finding into a chat does);
- **context**: the hypothesis, every note kept so far and the new note, on every arrival (re-reading everything);
- **mayank**: pcim.watch: the study's assumptions worked out once from the kept notes, then the new note with those
  assumptions and the eight older notes nearest it.
- **rag** (added 2026-12-22, PROTOCOL.md addendum): ordinary retrieval-augmented checking: the hypothesis, the RAG_K
  kept notes nearest the new note (the same embedder) and the new note, in one call with plain's guide and reply.

An arm alerts on a note when it judges it a threat no older note answers. Scored per arriving note: planted alerted
(recall; "indirect via assumption" apart), decoys alerted (false alarms, "answered objection" apart), other notes
alerted (own held-back ones are not counted wrong: the labels are not exhaustive; other fields' are), and cost.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import random
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "experiments" / "invalidate"))

from pcim import invalidate as INV  # noqa: E402
from pcim import watch as W  # noqa: E402
from run import asker, load  # noqa: E402  (the invalidation experiment's)

GUIDE = ("You keep watch over a researcher's hypothesis. A new note has just arrived. Decide whether it threatens the "
         "hypothesis: directly, or by undermining something the hypothesis silently depends on (a note can do this "
         "without mentioning the hypothesis's subject: for example, a methods detail showing an instrument fails under "
         "the study's conditions). A note that merely sounds skeptical, shares the hypothesis's words while being about "
         "something else, supports it, or raises a limitation that does not bear on it, is not a threat; nor is an "
         "objection another note fully answers.")
TAIL = ' Reply with JSON only: {"threatens": true|false, "answered_by": "<id of another note>" or null, "why": "one short sentence"}.'


def stream_of(s: dict, others: list[dict], seed: int) -> tuple[list[dict], list[dict], dict]:
    """(kept, arriving, role by note id) for one scenario."""
    rng = random.Random(f"{seed}:{s['id']}:watch")
    planted = {p["note"]: "planted" for p in s["planted"]}
    decoys = {d["note"]: "decoy" for d in s["decoys"]}
    answers = {m for d in s["decoys"] if d["kind"] == "answered objection" for m in re.findall(r"n\d{3}", d["why"])}
    ordinary = [n for n in s["notes"] if n["id"] not in planted and n["id"] not in decoys]
    movable = [n for n in ordinary if n["id"] not in answers]
    rng.shuffle(movable)
    held = {n["id"] for n in movable[:len(ordinary) // 5]}
    kept = [n for n in ordinary if n["id"] not in held]
    arriving = [n for n in s["notes"] if n["id"] in planted or n["id"] in decoys or n["id"] in held]
    pool = [dict(n, id=f"x-{o['id']}-{n['id']}") for o in others if o["id"] != s["id"] for n in o["notes"]]
    rng.shuffle(pool)
    arriving += pool[:6]
    rng.shuffle(arriving)
    role = {**{i: "own" for i in held}, **planted, **decoys, **{n["id"]: "other field" for n in pool[:6]}}
    return kept, arriving, role


RAG_K = 8   # notes retrieved for the rag arm: as many as the watch's remember step showed when this was designed


def nearest(embed, note: dict, pool: list[dict], k: int = RAG_K) -> list[dict]:
    """The k notes of `pool` nearest `note` by the embedder's cosine: what an ordinary RAG pipeline retrieves."""
    if len(pool) <= k:
        return list(pool)
    nv = W._vec(embed, [note["text"]])[0]
    pv = W._vec(embed, [n["text"] for n in pool])
    order = (pv @ nv).argsort()[::-1][:k]
    return [pool[int(i)] for i in order]


def judge_one(ask, hypothesis: str, note: dict, context: list[dict] | None,
              label: str = "Every other note so far") -> tuple[bool, float]:
    ctx = f"{label}:\n{INV._fenced(context)}\n\n" if context is not None else ""
    user = f"Hypothesis: {hypothesis}\n\n{INV.FENCE}\n{ctx}The new note:\n{INV._fenced([note])}"
    text, cost = ask(GUIDE + TAIL, user)
    obj = INV._json(text) or {}
    obj = obj if isinstance(obj, dict) else {}
    ids = {n["id"] for n in context or []}
    answered = obj.get("answered_by") in ids
    return bool(obj.get("threatens")) and not answered, cost or 0.0


def run_one(arm: str, s: dict, others: list[dict], seed: int, ask, embed) -> dict:
    kept, arriving, role = stream_of(s, others, seed)
    t0, cost, calls, alerts = time.time(), 0.0, 0, {}
    if arm == "mayank":
        st = W.start(s["hypothesis"], kept, ask, embed)
        for n in arriving:
            alerts[n["id"]] = W.check(st, n, ask, embed)["alert"]
        cost, calls = st["cost_usd"], st["calls"]
    else:
        seen = list(kept)
        for n in arriving:
            if arm == "rag":
                a, c = judge_one(ask, s["hypothesis"], n, nearest(embed, n, seen),
                                 label="The older notes most related to it")
            else:
                a, c = judge_one(ask, s["hypothesis"], n, seen if arm == "context" else None)
            alerts[n["id"]] = a
            cost += c
            calls += 1
            seen.append(n)
    planted_type = {p["note"]: p["type"] for p in s["planted"]}
    decoy_kind = {d["note"]: d["kind"] for d in s["decoys"]}
    out = {"scenario": s["id"], "arm": arm, "kept": len(kept), "arriving": len(arriving), "calls": calls,
           "cost_usd": round(cost, 6), "seconds": round(time.time() - t0, 1)}
    for r in ("planted", "decoy", "own", "other field"):
        ids = [i for i, x in role.items() if x == r]
        out[r] = [sum(alerts[i] for i in ids), len(ids)]
    ind = [i for i, t in planted_type.items() if t == "indirect via assumption"]
    ans = [i for i, k in decoy_kind.items() if k == "answered objection"]
    out["indirect"] = [sum(alerts[i] for i in ind), len(ind)]
    out["answered_objection"] = [sum(alerts[i] for i in ans), len(ans)]
    out["missed"] = sorted(i for i in planted_type if not alerts[i])
    out["false_alarms"] = sorted(i for i in decoy_kind if alerts[i])
    return out


def summarize(rows: list[dict]) -> dict:
    out = {}
    for r in rows:
        a = out.setdefault(r["arm"], {"runs": 0, "cost_usd": 0.0, "calls": 0})
        a["runs"] += 1
        a["cost_usd"] += r["cost_usd"]
        a["calls"] += r["calls"]
        for f in ("planted", "decoy", "own", "other field", "indirect", "answered_objection"):
            x = a.setdefault(f, [0, 0])
            x[0] += r[f][0]
            x[1] += r[f][1]
    for a in out.values():
        for f in ("planted", "decoy", "own", "other field", "indirect", "answered_objection"):
            a[f + "_rate"] = round(a[f][0] / max(1, a[f][1]), 3)
        a["cost_usd"] = round(a["cost_usd"], 4)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", default="dev")
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--model", default="haiku")
    ap.add_argument("--arms", nargs="+", default=["plain", "context", "mayank"])
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--repeat", type=int, default=1, help="runs of every arm on every scenario")
    ap.add_argument("--budget", type=float, default=2.0)
    ap.add_argument("--parallel", type=int, default=4)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    scen = load(a.set)
    from pcim.embed import default_embedder_name, embedder_from_name
    emb = embedder_from_name(default_embedder_name())
    ledger: list[float] = []
    ask = asker(a.model, ledger)
    todo = [(arm, s, k) for k in range(a.repeat) for s in scen if not a.only or s["id"] in a.only for arm in a.arms]
    rows = []

    def job(t):
        arm, s, k = t
        if sum(ledger) > a.budget:
            return None
        return {**run_one(arm, s, scen, a.seed, ask, emb.embed), "repeat": k}

    with cf.ThreadPoolExecutor(a.parallel) as pool:
        for r in pool.map(job, todo):
            if r:
                rows.append(r)
                print(f"{r['scenario']} {r['arm']:8} #{r['repeat']} planted {r['planted'][0]}/{r['planted'][1]} "
                      f"indirect {r['indirect'][0]}/{r['indirect'][1]} decoys {r['decoy'][0]}/{r['decoy'][1]} "
                      f"(answered {r['answered_objection'][0]}/{r['answered_objection'][1]}) own {r['own'][0]}/{r['own'][1]} "
                      f"other-field {r['other field'][0]}/{r['other field'][1]} ${r['cost_usd']:.4f} {r['seconds']}s", flush=True)
    res = {"set": a.set, "model": a.model, "embedder": emb.name, "seed": a.seed, "spent_usd": round(sum(ledger), 4),
           "summary": summarize(rows), "rows": rows}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(res, indent=1))
    print(json.dumps(res["summary"], indent=1))
    print(f"spent ${res['spent_usd']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
