#!/usr/bin/env python3
"""The ordinary-RAG addendum's results, computed from a results file (no model call), as a Markdown section to add to
RESULTS.md:
    python experiments/watch/report_rag.py experiments/watch/results/heldout-rag-haiku.json >> experiments/watch/RESULTS.md
Totals per arm over every run; per scenario, MAYANK against `rag` on the two measures the addendum's criterion is
defined by, with a two-sided sign test over scenarios; and the verdict against PROTOCOL.md's addendum, as written.
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from report import pct, sign_test  # noqa: E402

COLS = (("planted", "threats caught"), ("indirect", "through a hidden assumption"), ("decoy", "decoys alerted"),
        ("answered_objection", "already-answered objections alerted"), ("own", "own unlabelled notes alerted"),
        ("other field", "other fields' notes alerted"))


def main(path: str) -> int:
    d = json.loads(Path(path).read_text())
    rows = d["rows"]
    tot = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    cost = defaultdict(float)
    per = defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: [0, 0])))
    for r in rows:
        for k, _ in COLS:
            tot[r["arm"]][k][0] += r[k][0]
            tot[r["arm"]][k][1] += r[k][1]
            per[r["scenario"]][r["arm"]][k][0] += r[k][0]
            per[r["scenario"]][r["arm"]][k][1] += r[k][1]
        cost[r["arm"]] += r["cost_usd"]
    runs = max((r.get("repeat", 0) for r in rows), default=0) + 1
    out = [f"## Addendum (2026-12-22): against ordinary RAG ({d['set']}, {d['model']})", "",
           f"Protocol: PROTOCOL.md's addendum (committed before this run). {len({r['scenario'] for r in rows})} "
           f"scenarios, {runs} run(s) of each arm; embedder {d['embedder']}; seed {d['seed']}; spent "
           f"${d['spent_usd']} as reported by the provider. `rag` is one call with the 8 kept notes nearest the new "
           "note; `mayank` is the watch as it is now.", "",
           "| arm | " + " | ".join(label for _, label in COLS) + " | cost |",
           "|---|" + "---|" * (len(COLS) + 1)]
    for arm in ("rag", "mayank"):
        if arm in tot:
            out.append(f"| {arm} | " + " | ".join(pct(tot[arm][k]) for k, _ in COLS) + f" | ${cost[arm]:.4f} |")
    out += ["", "Per scenario, MAYANK against rag (totals over the runs):", "",
            "| scenario | caught: rag / mayank | already-answered alerted: rag / mayank |", "|---|---|---|"]
    wins_a = losses_a = wins_r = losses_r = 0
    for sid in sorted(per):
        g, m = per[sid]["rag"], per[sid]["mayank"]
        out.append(f"| {sid} | {g['planted'][0]}/{g['planted'][1]} / {m['planted'][0]}/{m['planted'][1]} | "
                   f"{g['answered_objection'][0]}/{g['answered_objection'][1]} / "
                   f"{m['answered_objection'][0]}/{m['answered_objection'][1]} |")
        wins_a += m["answered_objection"][0] < g["answered_objection"][0]
        losses_a += m["answered_objection"][0] > g["answered_objection"][0]
        wins_r += m["planted"][0] > g["planted"][0]
        losses_r += m["planted"][0] < g["planted"][0]
    out += ["", f"Sign test over scenarios. Fewer already-answered alerts: MAYANK better in {wins_a}, worse in "
            f"{losses_a} (two-sided p = {sign_test(wins_a, losses_a):.3f}). Threats caught: MAYANK more in {wins_r}, "
            f"fewer in {losses_r} (p = {sign_test(wins_r, losses_r):.3f}).", ""]
    ga, ma = tot["rag"]["answered_objection"], tot["mayank"]["answered_objection"]
    gr, mr = tot["rag"]["planted"], tot["mayank"]["planted"]
    d_ans = 100 * (ga[0] / max(1, ga[1]) - ma[0] / max(1, ma[1]))     # points fewer already-answered alerts
    d_rec = 100 * (gr[0] / max(1, gr[1]) - mr[0] / max(1, mr[1]))     # points lower recall
    met = d_ans >= 10 and d_rec <= 5
    out += ["### Verdict against the addendum", "",
            "The criterion: against rag, at least 10 points fewer already-answered objections alerted, with recall no "
            f"more than 5 points lower. Measured: MAYANK raised {d_ans:+.0f} points fewer already-answered alerts "
            f"(negative: more), with recall {d_rec:+.0f} points lower (negative: higher). "
            f"**{'Met' if met else 'Not met'}.**", ""]
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
