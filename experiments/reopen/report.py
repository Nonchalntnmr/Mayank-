"""Paired comparison of the two arms in one result file (PROTOCOL.md): per label, pairs by scenario and run.

    python experiments/reopen/report.py experiments/reopen/results/heldout-haiku.json
"""
import json
import sys
from math import comb


def sign_p(b: int, c: int) -> float:
    n = b + c
    return 1.0 if n == 0 else min(1.0, 2 * sum(comb(n, i) for i in range(min(b, c) + 1)) / 2 ** n)


def main() -> int:
    d = json.load(open(sys.argv[1]))
    A, B = (sys.argv[2], sys.argv[3]) if len(sys.argv) > 3 else ("watch", "rag")
    by = {(r["arm"], r["scenario"], r["run"]): r for r in d["rows"]}
    keys = sorted({(s, r) for _, s, r in by})
    print(f"{d['set']} · {d['model']} · {d['runs']} run(s) · spent ${d['spent_usd']:.4f}"
          + ("" if d.get("complete", True) else " · INCOMPLETE (budget stop)") + "\n")
    print(f"| label | {A} alerted | {B} alerted | {A}-only | {B}-only | sign p |")
    print("|---|---|---|---|---|---|")
    for lab in ("repeat", "defeater", "fresh", "neutral"):
        w = r = wo = ro = n = 0
        for s, run in keys:
            a, b = by.get((A, s, run)), by.get((B, s, run))
            if not a or not b:
                continue
            for i, l in a["labels"].items():
                if l != lab or a["alerts"].get(i) is None or b["alerts"].get(i) is None:
                    continue
                x, y = a["alerts"][i], b["alerts"][i]
                n += 1
                w += x
                r += y
                wo += x and not y
                ro += y and not x
        print(f"| {lab} | {w}/{n} | {r}/{n} | {wo} | {ro} | {sign_p(wo, ro):.4f} |")
    for arm, m in d["summary"].items():
        unk = sum(m[l]["unknown"] for l in ("repeat", "defeater", "fresh", "neutral"))
        print(f"\n{arm}: ${m['cost_usd']} · {m['calls']} calls · {m['seconds_per_note']} s per note · {unk} unknown")
    return 0


if __name__ == "__main__":
    sys.exit(main())
