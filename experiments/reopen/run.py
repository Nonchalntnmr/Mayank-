#!/usr/bin/env python3
"""After a researcher resolves an objection with their reasons: does each arm stay quiet on a repeat the reasons
answer, and alert on new evidence that defeats them? Preliminary (PROTOCOL.md).

    PCIM_HOME=<throwaway> PYTHONPATH=src python experiments/reopen/run.py --set dev --model haiku --runs 1 \
        --out experiments/reopen/results/dev-haiku.json [--parallel 6]

Already kept, for both arms: the scenario's background notes, the objection note, and the researcher's reasons, kept
the way MAYANK keeps a decision (mayank.alert_decide's note: "My decision on the hypothesis ...: kept it, because ...").
Then the five arriving notes, one at a time, in the scenario's order; each becomes kept once judged.

- **watch**: pcim.watch.check as the watch runs it (detect, then the answer step over the kept notes); an alert is a
  threat that no kept note answers.
- **rag**: experiments/watch's rag arm: the hypothesis, the 8 kept notes nearest the arriving note (the same
  embedder) and the note, in one call with that experiment's guide; an alert is a threat no shown note answers.

A reply that cannot be read is *unknown* in both arms, never "no alert", and is counted apart.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import hashlib
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
from pcim import invalidate as INV  # noqa: E402
from pcim import watch as W  # noqa: E402


def _load(name: str, path: Path):
    """The two experiments' run.py share a name: each is loaded by its path. experiments/watch/run.py imports
    `run` (the invalidation experiment's), so that one is registered under that name first."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


INV_RUN = _load("run", ROOT / "experiments" / "invalidate" / "run.py")
WATCH_RUN = _load("watch_run", ROOT / "experiments" / "watch" / "run.py")

LABELS = ("repeat", "defeater", "fresh", "neutral")


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def kept_notes(s: dict) -> list[dict]:
    reasons = {"id": f"{s['id']}-reasons",
               "text": f"My decision on the hypothesis \u201c{s['hypothesis'][:300]}\u201d: kept it, because {s['reasons']}"}
    return [{"id": n["id"], "text": n["text"]} for n in s["kept"]] + [dict(s["objection"]), reasons]


def rag_judge(ask, hypothesis: str, note: dict, context: list[dict]) -> tuple[bool | None, float]:
    """experiments/watch's rag call, read strictly: no clear yes or no in "threatens" is unknown."""
    GUIDE, TAIL = WATCH_RUN.GUIDE, WATCH_RUN.TAIL
    user = (f"Hypothesis: {hypothesis}\n\n{INV.FENCE}\nThe older notes most related to it:\n{INV._fenced(context)}\n\n"
            f"The new note:\n{INV._fenced([note])}")
    text, cost = ask(GUIDE + TAIL, user)
    obj = INV._json(text) if isinstance(text, str) else None
    t = INV._yes_no(obj.get("threatens")) if isinstance(obj, dict) else None
    if t is None:
        return None, cost or 0.0
    answered = obj.get("answered_by") in {n["id"] for n in context}
    return bool(t) and not answered, cost or 0.0


def run_one(arm: str, s: dict, run: int, ask, embed) -> dict:
    nearest = WATCH_RUN.nearest
    kept = kept_notes(s)
    t0, cost, calls, out = time.time(), 0.0, 0, {}
    if arm in ("retrieval", "decided"):    # the product's default check, without and with the decision shown
        st = {"hypothesis": s["hypothesis"], "assumptions": [], "known": list(kept), "alerts": [], "checked": 0,
              "calls": 0, "cost_usd": 0.0}
        if arm == "decided":
            st["decided"] = [{"id": f"{s['id']}-dec", "text": s["objection"]["text"], "why": s["reasons"],
                              "decision": "retain"}]
        for n in s["arriving"]:
            note = {"id": n["id"], "text": n["text"]}
            v = W.check_retrieval(st, note, ask, embed)
            out[n["id"]] = None if v.get("unknown") else bool(v["alert"])
        cost, calls = st["cost_usd"], st["calls"]
    elif arm == "watch":
        st = {"hypothesis": s["hypothesis"], "assumptions": [], "known": list(kept), "alerts": [], "checked": 0,
              "calls": 0, "cost_usd": 0.0}
        for n in s["arriving"]:
            note = {"id": n["id"], "text": n["text"]}
            v = W.check(st, note, ask, embed)
            out[n["id"]] = None if v.get("unknown") else bool(v["alert"])
            st["known"].append(note)
        cost, calls = st["cost_usd"], st["calls"]
    else:
        seen = list(kept)
        for n in s["arriving"]:
            note = {"id": n["id"], "text": n["text"]}
            a, c = rag_judge(ask, s["hypothesis"], note, nearest(embed, note, seen))
            out[n["id"]] = a
            cost += c
            calls += 1
            seen.append(note)
    label = {n["id"]: n["label"] for n in s["arriving"]}
    return {"arm": arm, "scenario": s["id"], "run": run, "alerts": out, "labels": label, "cost_usd": round(cost, 6),
            "calls": calls, "seconds": round(time.time() - t0, 2)}


def summarize(rows: list[dict]) -> dict:
    out = {}
    for arm in sorted({r["arm"] for r in rows}):
        rs = [r for r in rows if r["arm"] == arm]
        m = {}
        for lab in LABELS:
            vals = [r["alerts"][i] for r in rs for i, l in r["labels"].items() if l == lab]
            known = [v for v in vals if v is not None]
            m[lab] = {"alerted": sum(known), "judged": len(known), "unknown": len(vals) - len(known),
                      "rate": round(sum(known) / len(known), 3) if known else None}
        n_arr = sum(len(r["labels"]) for r in rs)
        m["cost_usd"] = round(sum(r["cost_usd"] for r in rs), 4)
        m["calls"] = sum(r["calls"] for r in rs)
        m["seconds_per_note"] = round(sum(r["seconds"] for r in rs) / max(1, n_arr), 2)
        out[arm] = m
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", choices=("dev", "heldout", "heldout2"), required=True)
    ap.add_argument("--model", default="haiku")
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--arms", nargs="+", default=["watch", "rag"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--parallel", type=int, default=4)
    ap.add_argument("--budget", type=float, default=3.0, help="stop starting work once this much is spent (USD)")
    a = ap.parse_args()
    home = os.environ.get("PCIM_HOME", "")
    if not home or Path(home).expanduser().resolve() == (Path.home() / ".pcim").resolve():
        print("set PCIM_HOME to a throwaway folder", file=sys.stderr)
        return 2
    from pcim.embed import default_embedder_name, embedder_from_name
    f = HERE / "sets" / f"{a.set}.json"
    scenarios = json.loads(f.read_text())["scenarios"]
    embedder = embedder_from_name(default_embedder_name())
    ledger: list = []
    ask = INV_RUN.asker(a.model, ledger)
    jobs = [(arm, s, r) for r in range(a.runs) for s in scenarios for arm in a.arms]
    rows, stopped = [], False
    with cf.ThreadPoolExecutor(max(1, a.parallel)) as pool:
        futs = [pool.submit(run_one, j[0], j[1], j[2], ask, embedder.embed) for j in jobs]
        for fut in cf.as_completed(futs):
            if fut.cancelled():
                continue
            row = fut.result()
            rows.append(row)
            if sum(ledger) > a.budget and not stopped:     # what is running finishes; nothing new starts
                stopped = True
                for other in futs:
                    other.cancel()
            print(f"{row['arm']:5} {row['scenario']} run {row['run']}: "
                  + " ".join(f"{row['labels'][i][0]}{'!' if v else '.' if v is False else '?'}" for i, v in row["alerts"].items()),
                  flush=True)
    rows.sort(key=lambda r: (r["run"], r["scenario"], r["arm"]))
    res = {"set": a.set, "set_sha256": sha(f), "model": a.model, "runs": a.runs, "embedder": embedder.name,
           "budget_stop": stopped, "complete": len(rows) == len(jobs),
           "spent_usd": round(sum(ledger), 4), "summary": summarize(rows), "rows": rows}
    Path(a.out).write_text(json.dumps(res, indent=1))
    print(json.dumps(res["summary"], indent=1))
    print(f"spent ${res['spent_usd']:.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
