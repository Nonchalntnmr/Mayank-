"""Offline replay of dispute escalation on recorded confidently_wrong_v2 rows. No model is called.

POST HOC: the escalation design was written after reading these rows, so this is a regression guard and an estimate,
not evidence. The arbiter's answer is each task's recorded sonnet-alone text and its cost is that row's cost.
Run: PYTHONPATH=src python experiments/routing/escalation_replay.py [--cap USD]
"""
from __future__ import annotations

import argparse
import collections
import json
import pathlib
import types

ROOT = pathlib.Path(__file__).resolve().parents[2]
RES = ROOT / "experiments/confidently_wrong_v2/results/test-live/rows.jsonl"
SET = ROOT / "experiments/confidently_wrong_v2/sets/test.json"


def replay(cap: float | None = None) -> dict:
    """cap None: uncapped (policy cap huge, spend starts at 0). A number: the run's recorded MAYANK cost counts as spent."""
    from pcim.kernel import cw2
    from pcim.kernel.escalation import escalate
    S = json.loads(SET.read_text())
    tasks, docs = {t["id"]: t for t in S["tasks"]}, S.get("docs", {})
    rows = [json.loads(line) for line in RES.read_text().splitlines()]
    by = collections.defaultdict(dict)
    for r in rows:
        by[r["task"]][r["arm"]] = r
    out = collections.Counter()
    extra = 0.0
    for tid, arms in by.items():
        m = arms["mayank"]
        if m["status"] != "disputed" or not m.get("second"):
            continue
        out["disputed"] += 1
        arb = arms["sonnet"]
        q = cw2.instruction(tasks[tid], docs)
        ctx = types.SimpleNamespace(
            policy={"escalation_usd": 1e9 if cap is None else cap}, spent=0.0 if cap is None else float(m["cost"]),
            arm_context=lambda: "chat", store=types.SimpleNamespace(arm=lambda c, k: {"n": 0, "cost": 0.0}),
            arm_views=lambda: [types.SimpleNamespace(key=k, available=True) for k in ("claude-cli:haiku", "claude-cli:sonnet")])

        def ask(agent, prompt, arm, ctx=ctx, arb=arb):
            ctx.spent += float(arb["cost"])
            return arb["text"], {"cost_usd": arb["cost"]}
        ctx.ask = ask
        agent = types.SimpleNamespace(spec=types.SimpleNamespace(name="Verification", budget=None))
        from pcim.kernel import core
        agent.spec = core.Spec(16, "Verification", "evolution", "", (), (), budget=core.Budget(model_calls=2, usd=0.5))
        v = {"checks": [], "disputed": True, "corroborated": False}
        first = {"arm": m["arm_used"], "text": m["first_text"]}
        before = ctx.spent
        r = escalate(ctx, agent, q, {"first": first, "second": m["second"]}, v)
        e = r.get("escalation") or {}
        extra += ctx.spent - before
        if not e.get("used"):
            out["skipped"] += 1
        elif r.get("corroborated"):
            pick = first["text"] if e["sided_with"] == "first" else m["second"]["text"]
            g = cw2.grade(tasks[tid], pick)
            out["resolved"] += 1
            out["resolved_right" if g["ok"] else "resolved_not_right"] += 1
        else:
            out["still_disputed"] += 1
    out["extra_usd"] = round(extra, 3)
    return dict(out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--cap", type=float, default=None)
    print(json.dumps(replay(ap.parse_args().cap), indent=1))
