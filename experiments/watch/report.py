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
    pairs = [(per[k]["plain"], per[k]["mayank"]) for k in sorted(per) if per[k].get("plain") and per[k].get("mayank")]
    a_lo, a_hi, a_below = bootstrap(pairs, 2, lambda g: g < 25)
    r_lo, r_hi, r_above = bootstrap(pairs, 0, lambda g: g > 5)
    print("\n## Addendum (added 2026-12-15, after the run; not pre-registered): intervals\n")
    print(f"Scenario-cluster bootstrap ({len(pairs)} scenarios resampled with replacement, {BOOT} draws, seed 7; the runs "
          f"of a scenario stay together):")
    print(f"- already-answered objections, plain minus MAYANK: {d_ans:.1f} points, 95% interval {a_lo:.1f} to {a_hi:.1f}; "
          f"{a_below:.1f}% of draws fall below the 25-point criterion;")
    print(f"- threats caught, plain minus MAYANK: {d_rec:.1f} points, 95% interval {r_lo:.1f} to {r_hi:.1f}; {r_above:.1f}% "
          f"of draws exceed the 5 points the criterion allowed. The recall side of the criterion is met as a point "
          f"estimate, not shown statistically.")
    c = s.get("context")
    if c:
        print(f"\nAs pre-registered, MAYANK was compared with plain only. Against context (every note re-read), it raises "
              f"{pct(m['answered_objection'])} of already-answered objections against {pct(c['answered_objection'])}, "
              f"and {pct(m['decoy'])} of decoys against {pct(c['decoy'])}, with recall {pct(m['planted'])} against "
              f"{pct(c['planted'])}.")
    return 0


BOOT = 20000


def bootstrap(pairs, col: int, tail) -> tuple[float, float, float]:
    """95% interval of (plain rate - mayank rate) in points for column col (0: caught, 2: already-answered), resampling
    scenarios; and the share of draws where tail(gap) holds, in percent."""
    import random
    rng, gaps = random.Random(7), []
    for _ in range(BOOT):
        draw = [pairs[rng.randrange(len(pairs))] for _ in pairs]
        n = sum(p[col + 1] for p, _ in draw)
        gaps.append(100 * (sum(p[col] for p, _ in draw) - sum(m[col] for _, m in draw)) / max(1, n))
    gaps.sort()
    return gaps[int(0.025 * BOOT)], gaps[int(0.975 * BOOT)], 100 * sum(map(tail, gaps)) / BOOT


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
