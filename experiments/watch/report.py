#!/usr/bin/env python3
"""RESULTS.md for the keeps-watching experiment, computed from its results files (no model call).

    python experiments/watch/report.py experiments/watch/results/heldout-haiku.json > experiments/watch/RESULTS.md

Totals per arm over every run; per scenario, MAYANK against `plain` on the two measures the protocol's win is defined
by, with a two-sided sign test over scenarios; and the verdict against PROTOCOL.md's criterion, as written there.
"""
from __future__ import annotations

import json
import math
import sys
from collections import defaultdict


def sign_test(wins: int, losses: int) -> float:
    n = wins + losses
    if n == 0:
        return 1.0
    k = min(wins, losses)
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n)


def pct(x):
    return f"{100 * x[0] / max(1, x[1]):.0f}% ({x[0]}/{x[1]})"


def main(path: str) -> int:
    res = json.load(open(path))
    s = res["summary"]
    reps = max(r["repeat"] for r in res["rows"]) + 1
    print(f"# Keeps watching: results ({res['set']}, {res['model']})\n")
    print(f"Protocol: PROTOCOL.md (committed before this run). {len({r['scenario'] for r in res['rows']})} scenarios, "
          f"{reps} runs of every arm on each; model {res['model']} through the claude CLI; embedder {res['embedder']}; "
          f"seed {res['seed']}; spent ${res['spent_usd']} as reported by the provider.\n")
    print("| arm | threats caught | through a hidden assumption | decoys alerted | already-answered objections alerted | "
          "own unlabelled notes alerted | other fields' notes alerted | cost |")
    print("|---|---|---|---|---|---|---|---|")
    for arm in ("plain", "context", "mayank"):
        a = s.get(arm)
        if a:
            print(f"| {arm} | {pct(a['planted'])} | {pct(a['indirect'])} | {pct(a['decoy'])} | {pct(a['answered_objection'])} | "
                  f"{pct(a['own'])} | {pct(a['other field'])} | ${a['cost_usd']} |")
    per = defaultdict(lambda: defaultdict(lambda: [0, 0, 0, 0]))   # scenario -> arm -> [caught, planted, ans_alerts, ans]
    for r in res["rows"]:
        x = per[r["scenario"]][r["arm"]]
        x[0] += r["planted"][0]
        x[1] += r["planted"][1]
        x[2] += r["answered_objection"][0]
        x[3] += r["answered_objection"][1]
    print("\n## Per scenario: MAYANK against plain (totals over the runs)\n")
    print("| scenario | caught: plain / mayank | already-answered alerted: plain / mayank |")
    print("|---|---|---|")
    rec_w = rec_l = ans_w = ans_l = 0
    for sid in sorted(per):
        p, m = per[sid].get("plain"), per[sid].get("mayank")
        if not p or not m:
            continue
        print(f"| {sid} | {p[0]}/{p[1]} / {m[0]}/{m[1]} | {p[2]}/{p[3]} / {m[2]}/{m[3]} |")
        rec_w += m[0] > p[0]
        rec_l += m[0] < p[0]
        ans_w += m[2] < p[2]
        ans_l += m[2] > p[2]
    print(f"\nSign test over scenarios. Fewer already-answered alerts: MAYANK better in {ans_w}, worse in {ans_l} "
          f"(two-sided p = {sign_test(ans_w, ans_l):.3f}). Threats caught: MAYANK more in {rec_w}, fewer in {rec_l} "
          f"(p = {sign_test(rec_w, rec_l):.3f}).\n")
    p, m = s["plain"], s["mayank"]
    d_ans = 100 * (p["answered_objection"][0] / max(1, p["answered_objection"][1]) - m["answered_objection"][0] / max(1, m["answered_objection"][1]))
    d_rec = 100 * (p["planted"][0] / max(1, p["planted"][1]) - m["planted"][0] / max(1, m["planted"][1]))
    win = d_ans >= 25 and d_rec <= 5
    print("## Verdict against the protocol\n")
    print(f"The criterion: against plain, at least 25 points fewer already-answered objections alerted, with recall no more "
          f"than 5 points lower. Measured: {d_ans:.0f} points fewer already-answered alerts; MAYANK's recall "
          f"{abs(d_rec):.0f} points {'lower' if d_rec > 0 else 'higher' if d_rec < 0 else 'the same'}. "
          f"**{'Met' if win else 'Not met'}.**")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
