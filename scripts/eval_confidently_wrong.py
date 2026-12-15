"""The confidently-wrong study (pcim/kernel/cw.py; protocol: experiments/confidently_wrong/PROTOCOL.md).

    PYTHONPATH=src python scripts/eval_confidently_wrong.py --fixture            # $0: stand-in models, checks the pipeline
    PYTHONPATH=src python scripts/eval_confidently_wrong.py --live --pilot 2      # 2 tasks per category, real models
    PYTHONPATH=src python scripts/eval_confidently_wrong.py --live --yes          # the whole frozen set

Live runs go through ALTER's routing with the Claude CLI login (as every live study here did), in a throwaway home. A
cost estimate is printed first, and nothing live runs without --yes. The task set is frozen in tasks.json with its
sha256 in PROTOCOL.md; a run on a set that differs is refused."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
OUT = REPO / "experiments" / "confidently_wrong"

from pcim.kernel import cw  # noqa: E402

# per call, from this repo's earlier live runs through the Claude CLI (reported cost): an estimate, said as one
EST_USD = {"claude-cli:haiku": 0.004, "claude-cli:sonnet": 0.015, "claude-cli:opus": 0.04}


def tasks_and_hash(with_factual: bool) -> tuple[list[dict], str]:
    ts = cw.generate() + (cw.factual_tasks() if with_factual else [])
    blob = json.dumps(ts, sort_keys=True, separators=(",", ":")).encode()
    return ts, hashlib.sha256(blob).hexdigest()


def freeze(ts: list[dict], sha: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    f = OUT / "tasks.json"
    if f.exists():
        old = json.loads(f.read_text())
        if old["sha256"] != sha:
            raise SystemExit(f"the task set differs from the frozen one ({old['sha256'][:12]} vs {sha[:12]}): refused")
        return
    f.write_text(json.dumps({"sha256": sha, "tasks": ts}, indent=1))


def pick(ts: list[dict], per: int | None) -> list[dict]:
    if not per:
        return ts
    out, seen = [], {}
    for t in ts:
        if seen.get(t["category"], 0) < per:
            seen[t["category"]] = seen.get(t["category"], 0) + 1
            out.append(t)
    return out


def estimate(ts: list[dict], plain: str, check: str) -> dict:
    n = len(ts)
    calls = {"plain": n, "mayank_answer": n, "mayank_check": round(0.7 * n)}   # the reading or answer, then a second model
    usd = n * EST_USD.get(plain, 0.01) * 2 + calls["mayank_check"] * EST_USD.get(check, 0.02)
    return {"tasks": n, "calls": calls, "usd_estimate": round(usd, 2), "minutes_estimate": round(n * 2 * 8 / 3 / 60, 1)}


def models_for(live: bool, plain: str, check: str, by_text: dict):
    if live:
        from pcim.engine import PersonalCI
        from pcim.kernel.runtime import AlterModels
        home = Path(tempfile.mkdtemp(prefix="cw-home-"))
        ci = PersonalCI(home)
        uid = ci.onboard("cw", "", ("claude-cli",))["user_id"]
        m = AlterModels(ci, uid, only=[plain, check])
        missing = {plain, check} - set(m.arms())
        if missing:
            raise SystemExit(f"not available to ALTER here: {', '.join(sorted(missing))}")
        return m, ci, uid
    from pcim.kernel.runtime import ScriptedModels

    def answer(prompt: str) -> str:   # FIXTURE: the truth for whichever task the prompt holds; else a guess
        for text, t in by_text.items():
            if text in prompt:
                return str(t["truth"]["value"] if not isinstance(t["truth"]["value"], list) else t["truth"]["value"][0])
        return "42"
    return ScriptedModels({plain: (0.6, 5, 0.0), check: (0.8, 5, 0.0)}, answer, seed=7), None, None


def run(ts: list[dict], live: bool, plain: str, check: str, concurrency: int, log=print) -> list[dict]:
    from pcim.kernel import timings
    from pcim.kernel.core import Store
    from pcim.kernel.runtime import Kernel
    by_text = {t["instruction"]: t for t in ts}
    models, ci, uid = models_for(live, plain, check, by_text)
    k = Kernel(Store(Path(tempfile.mkdtemp(prefix="cw-kernel-")) / "kernel.db"), ci=ci, uid=uid, models=models, seed=7,
               audit=False)

    def one(t: dict) -> dict:
        t0 = time.perf_counter()
        text, meta = models.ask(t["instruction"], plain)
        plain_ms = (time.perf_counter() - t0) * 1000
        t1 = time.perf_counter()
        r = k.run(t["instruction"], allow_models=True, check=True)
        row = {"id": t["id"], "category": t["category"], "family": t["family"], "hard": t["hard"],
               "plain_text": (text or "")[:600], "plain_ok": cw.grade(t, text), "plain_ms": round(plain_ms),
               "plain_cost": float((meta or {}).get("cost_usd") or 0.0), "plain_calls": 1,
               "mayank_text": (r.get("answer") or "")[:600], "mayank_ok": cw.grade(t, r.get("answer")),
               "mayank_status": r["status"], "mayank_plan": r.get("plan"), "mayank_ms": round((time.perf_counter() - t1) * 1000),
               "mayank_cost": float(r.get("cost") or 0.0), "mayank_calls": timings._paid_calls(k.store, [r["run"]]).get(r["run"], 0),
               "run": r["run"],
               # kept in the row, since the study's kernel key is gone after the run: what each model said, and each check
               "mayank_answers": r.get("answers"), "mayank_checks": [f"{c['name']}: {c['how']}"[:240] for c in r.get("checks") or []]}
        log(f"  {t['id']:12} plain {'right' if row['plain_ok'] else 'WRONG'} · mayank {row['mayank_status']:20} "
            f"{'right' if row['mayank_ok'] else 'WRONG'}")
        return row
    with ThreadPoolExecutor(max(1, concurrency)) as pool:
        return list(pool.map(one, ts))


def main() -> int:
    ap = argparse.ArgumentParser()
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--fixture", action="store_true", help="stand-in models: checks the pipeline, says nothing about MAYANK")
    mode.add_argument("--live", action="store_true", help="real models through the Claude CLI (costs)")
    ap.add_argument("--pilot", type=int, help="only this many tasks per category")
    ap.add_argument("--yes", action="store_true", help="run live after the estimate")
    ap.add_argument("--plain", default="claude-cli:haiku")
    ap.add_argument("--check", default="claude-cli:sonnet")
    ap.add_argument("--no-factual", action="store_true")
    ap.add_argument("--concurrency", type=int, default=3)
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args()
    ts, sha = tasks_and_hash(not a.no_factual)
    freeze(ts, sha)
    ts = pick(ts, a.pilot)
    est = estimate(ts, a.plain, a.check)
    print(f"{len(ts)} tasks · set {sha[:12]} · estimate: {est['calls']} model calls, about ${est['usd_estimate']} reported "
          f"cost, about {est['minutes_estimate']} min" + (" (FIXTURE: stand-in models, $0)" if a.fixture else ""))
    if a.live and not a.yes:
        print("nothing run: add --yes to run it live")
        return 3
    t0 = time.time()
    rows = run(ts, a.live, a.plain, a.check, a.concurrency)
    m = cw.metrics(rows)
    label = ("FIXTURE (stand-in models: checks the pipeline, says nothing about MAYANK)" if a.fixture else
             ("PILOT" if a.pilot else "FULL RUN") + f", live, {time.strftime('%Y-%m-%d')}")
    meta = {"label": label, "tasks_sha256": sha, "plain_key": a.plain, "check_key": a.check, "seconds": round(time.time() - t0),
            "note": "Ground truth computed in Python; graded by code, never by a model. Raw rows in rows.jsonl."}
    out = a.out or OUT / ("fixture" if a.fixture else ("pilot" if a.pilot else "full"))
    out.mkdir(parents=True, exist_ok=True)
    (out / "rows.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    (out / "metrics.json").write_text(json.dumps({"meta": meta, "metrics": m}, indent=1, default=str))
    (out / "RESULTS.md").write_text(cw.report(m, meta))
    print(cw.report(m, meta))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
