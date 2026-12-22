"""Two runs of the same set side by side, paired case by case (exact two-sided McNemar).

    python experiments/claims/report.py BASE.json CHANGE.json

Refuses to pair runs of different sets (sha256) or of different embedders.
"""
from __future__ import annotations

import json
import sys
from math import comb
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run import NOT_BACKED, NOT_CONTRA, correct, false_reassurance, false_warning, missed_support  # noqa: E402

MEASURES = (
    ("false reassurance", lambda r: r["truth"] in NOT_BACKED, false_reassurance, "lower"),
    ("false warning", lambda r: r["truth"] in NOT_CONTRA, false_warning, "lower"),
    ("missed support", lambda r: r["truth"] == "supported", missed_support, "lower"),
    ("exact", lambda r: True, correct, "higher"),
)


def mcnemar(b: int, c: int) -> float:
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    return min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n)


def pair(base: dict, change: dict) -> list[dict]:
    if base["set_sha256"] != change["set_sha256"]:
        raise SystemExit("different sets: refusing to pair")
    if base["embedder"] != change["embedder"]:
        raise SystemExit("different embedders: refusing to pair")
    a = {r["id"]: r for r in base["rows"]}
    b = {r["id"]: r for r in change["rows"]}
    if a.keys() != b.keys():
        raise SystemExit("different cases: refusing to pair")
    out = []
    for name, denom, event, better in MEASURES:
        ids = [i for i in a if denom(a[i])]
        ka = sum(1 for i in ids if event(a[i]))
        kb = sum(1 for i in ids if event(b[i]))
        only_base = sum(1 for i in ids if event(a[i]) and not event(b[i]))
        only_change = sum(1 for i in ids if event(b[i]) and not event(a[i]))
        out.append({"measure": name, "n": len(ids), "base": ka, "change": kb, "only_base": only_base,
                    "only_change": only_change, "p": round(mcnemar(only_base, only_change), 4), "better": better})
    return out


def main() -> int:
    base, change = (json.loads(Path(p).read_text()) for p in sys.argv[1:3])
    print(f"{base['split']} · {base['embedder']} · base {base['code']['head'][:7]} vs change {change['code']['head'][:7]}"
          f"{' (checker edited, uncommitted)' if change['code'].get('checker_dirty') else ''}\n")
    print("| measure | n | base | change | base only | change only | McNemar p |")
    print("|---|---|---|---|---|---|---|")
    for r in pair(base, change):
        print(f"| {r['measure']} ({r['better']} is better) | {r['n']} | {r['base']} | {r['change']} | {r['only_base']} | "
              f"{r['only_change']} | {r['p']} |")
    return 0


if __name__ == "__main__":
    sys.exit(main())
