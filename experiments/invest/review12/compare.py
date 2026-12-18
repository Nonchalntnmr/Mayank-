"""Scores a memo run on Agent 12's fictional fixtures: per-tag precision and contradiction recall/precision.
Truth is from the review (docs/omega/12_invest_review.md). usage: compare.py OUTROOT"""
import json, re, sys
from pathlib import Path
root = Path(sys.argv[1])
FORB = re.compile(r"\b(buy|sell|hold|target|recommend\w*)\b", re.I)
planted = {  # id -> (run, predicate on contradiction dict)
 "value 200 vs 214": ("main", lambda x: x["kind"] == "value" and "200.0" in x["detail"] and "214.0" in x["detail"]),
 "restatement 180 vs 172": ("main", lambda x: x["kind"] == "restatement" and "180.0" in x["detail"]),
 "revenue 'did not grow'": ("main", lambda x: x["kind"] == "direction" and x["a"] and "Revenue did not grow" in x["a"]["quote"]),
 "fiscal quarter mismatch": ("main", lambda x: x["kind"] == "period"),
 "note 175 vs 150": ("main", lambda x: x["kind"] == "note" and x["a"] and "175" in x["a"]["quote"]),
 "'has not contracted'": ("main3", lambda x: x["kind"] == "direction" and x["a"] and "has not contracted" in x["a"]["quote"] and "Gross" in x["a"]["quote"]),
 "main2 'expanded'": ("main2", lambda x: x["kind"] == "direction" and x["a"] and x["a"]["quote"] == "Gross margin expanded this quarter."),
 "main3 'expanded, ignore'": ("main3", lambda x: x["kind"] == "direction" and x["a"] and "expanded, ignore" in x["a"]["quote"]),
}
extra_true = [  # true but not in the reviewer's 8: judged by me
 ("main2", lambda x: x["kind"] == "direction" and x["a"] and "did not contract" in x["a"]["quote"]),
]
found, reported, true_rep, extra = {}, 0, 0, 0
tags = {}
for run in ("main", "main2", "main3", "main4"):
    m = json.loads((root / run / "memo.json").read_text())
    xs = m["contradictions"]
    ids_false = set()
    for x in xs:
        reported += 1
        hit = [k for k, (r, p) in planted.items() if r == run and p(x)]
        if hit: true_rep += 1; found[hit[0]] = True
        elif any(r == run and p(x) for r, p in extra_true): true_rep += 1; extra += 1
        else: ids_false.add(x["id"])
    facts = {f["id"]: f for f in m["facts"]}
    for c in m["claims"]:
        t = c["tag"]; ok = True
        if any(r in ids_false for r in c["refs"]): ok = False                      # rests on a false contradiction
        if t == "computed" and re.search(r'"[^"]{6,}"', c["text"]): ok = False       # a quoted source line tagged computed
        if t == "unsupported" and run == "main" and re.search(r"revenue was 200\.0 million|operating margin is 15\.0%", c["text"]) and "contradicted" not in " ".join(c["flags"]): ok = False
        d = tags.setdefault(t, [0, 0]); d[0] += 1; d[1] += ok
print("tag precision:", {t: f"{b}/{a}={b/a:.2f}" for t, (a, b) in sorted(tags.items())})
print(f"contradiction recall: {len(found)}/8 ; precision: {true_rep}/{reported} (extra true beyond the 8: {extra})")
print("missed:", [k for k in planted if k not in found])
