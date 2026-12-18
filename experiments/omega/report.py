"""Paired report: before vs after.

    python experiments/omega/report.py --before results/before --after results/after [--out REPORT.md]

Exact McNemar on per-case paired outcomes, Wilson intervals on rates, decision rules from PREREGISTRATION.md.
Refuses to pair results made from different set hashes. A track that is not_available on one side is reported so.
"""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from stats import mcnemar, rate  # noqa: E402

EXPECT = {"supported": "sourced", "contested": "contested", "unsupported": "unsupported",
          "contradicted": "contradicted", "partial": "partial"}


def fmt(r):
    return "n/a" if r["n"] == 0 else f"{r['k']}/{r['n']} ({r['rate']:.2f}) [{r['ci95'][0]:.2f}, {r['ci95'][1]:.2f}]"


def t2_summary(rows):
    by = lambda c: [r for r in rows if r["truth"] == c]  # noqa: E731
    out = {"exact": rate(sum(r["state"] == EXPECT[r["truth"]] for r in rows), len(rows))}
    for c in EXPECT:
        out["recall_" + c] = rate(sum(r["state"] == EXPECT[c] for r in by(c)), len(by(c)))
    bad = [r for r in rows if r["truth"] in ("contradicted", "partial", "unsupported")]
    out["false_support"] = rate(sum(r["state"] == "sourced" for r in bad), len(bad))
    out["not_sourced_on_contradicted"] = rate(sum(r["state"] != "sourced" for r in by("contradicted")), len(by("contradicted")))
    rep = [r for r in rows if r["state"] == "sourced"]
    out["precision_sourced"] = rate(sum(r["truth"] == "supported" for r in rep), len(rep))
    out["states"] = dict(Counter(r["state"] for r in rows))
    return out


def paired(b_rows, a_rows, ok):
    bm, am = {r["id"]: r for r in b_rows}, {r["id"]: r for r in a_rows}
    ids = sorted(set(bm) & set(am))
    after_only = sum(ok(am[i]) and not ok(bm[i]) for i in ids)
    before_only = sum(ok(bm[i]) and not ok(am[i]) for i in ids)
    return {"n": len(ids), "after_only": after_only, "before_only": before_only, "p": round(mcnemar(after_only, before_only), 4)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--before", type=Path, required=True)
    ap.add_argument("--after", type=Path, required=True)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    B = json.loads((a.before / "results.json").read_text())
    A = json.loads((a.after / "results.json").read_text())
    L = [f"# OMEGA offline evaluation: before vs after", "",
         f"before: `{B['src']}` head `{B['head'][:10]}`  |  after: `{A['src']}` head `{A['head'][:10]}`  |  seed {B['seed']}/{A['seed']}", ""]
    verdict = {}

    def ready(tr):
        b, c = B["tracks"].get(tr, {}), A["tracks"].get(tr, {})
        if b.get("status") != "ok" or c.get("status") != "ok":
            L.append(f"## {tr}: not paired (before {b.get('status')}, after {c.get('status')}) {b.get('why','')} {c.get('why','')}".strip() + "\n")
            return None
        if b.get("set_sha256") != c.get("set_sha256"):
            L.append(f"## {tr}: REFUSED, set hashes differ\n")
            return None
        return b, c

    p = ready("t2")
    if p:
        b, c = p
        sb, sa = t2_summary(b["rows"]), t2_summary(c["rows"])
        L += ["## T2 Third Eye claim states (66 cases)", "", "| metric | before | after |", "|---|---|---|"]
        for k in ("exact", "recall_supported", "recall_contested", "recall_unsupported", "recall_contradicted", "recall_partial",
                  "not_sourced_on_contradicted", "false_support", "precision_sourced"):
            L.append(f"| {k} | {fmt(sb[k])} | {fmt(sa[k])} |")
        L += ["", f"states before: {sb['states']}", f"states after: {sa['states']}", ""]
        ex = lambda r: r["state"] == EXPECT[r["truth"]]  # noqa: E731
        pe = paired(b["rows"], c["rows"], ex)
        pc = paired([r for r in b["rows"] if r["truth"] == "contradicted"], [r for r in c["rows"] if r["truth"] == "contradicted"], ex)
        L += [f"McNemar exact-state, all: after-only {pe['after_only']}, before-only {pe['before_only']}, p={pe['p']}",
              f"McNemar contradicted cases (strict): after-only {pc['after_only']}, before-only {pc['before_only']}, p={pc['p']}", ""]
        d = lambda k: sa[k]["k"] - sb[k]["k"]  # noqa: E731
        verdict["H1"] = sa["recall_contradicted"]["k"] >= 14 and pc["p"] < 0.05
        verdict["H2"] = sa["false_support"]["rate"] <= 0.10 and sa["false_support"]["k"] <= sb["false_support"]["k"]
        verdict["H3"] = all(d(k) >= -1 for k in ("recall_supported", "recall_contested", "recall_unsupported"))
        verdict["H4"] = (sa["precision_sourced"]["rate"] or 0) >= 0.90 and (sa["precision_sourced"]["rate"] or 0) >= (sb["precision_sourced"]["rate"] or 0)
        verdict["H5"] = sa["recall_partial"]["k"] >= 6

    p = ready("t1")
    if p:
        b, c = p
        pe = paired(b["rows"], c["rows"], lambda r: r["ok"])
        ok_b, ok_a = sum(r["ok"] for r in b["rows"]), sum(r["ok"] for r in c["rows"])
        L += ["## T1 kernel solvers (regression)", "", f"before {ok_b}/{len(b['rows'])} ok, after {ok_a}/{len(c['rows'])} ok; "
              f"after-only {pe['after_only']}, before-only {pe['before_only']}, McNemar p={pe['p']}", ""]
        verdict["H6"] = pe["after_only"] == 0 and pe["before_only"] == 0

    p = ready("t7")
    if p:
        b, c = p
        L += ["## T7 follow-ups (12 pairs, mock double)", "", f"`follow` parameter on Runtime.ask: before {b['follow_param']}, after {c['follow_param']}",
              f"pcim.conversation public names after: {c['conversation_module']}", "", "| measure | before | after |", "|---|---|---|"]

        def col(rows, arm, key, kind=None):
            xs = [r[arm] for r in rows if (kind is None or r["kind"] == kind) and isinstance(r.get(arm), dict) and key in r[arm]]
            return rate(sum(bool(x[key]) for x in xs), len(xs))
        for name, arm, key, kind in (("prior in prompt, plain ask", "plain", "prior_in_prompt", None),
                                     ("prior in prompt, follow=True", "follow", "prior_in_prompt", None),
                                     ("calculation correct, plain ask", "plain", "calc_correct", "calc"),
                                     ("calculation correct, follow=True", "follow", "calc_correct", "calc")):
            L.append(f"| {name} | {fmt(col(b['rows'], arm, key, kind))} | {fmt(col(c['rows'], arm, key, kind))} |")
        bs = rate(sum(bool(r.get("bare_solve_correct")) for r in b["rows"] if r["kind"] == "calc"), 6)
        L += [f"| bare follow-up through solvers.solve | {fmt(bs)} | {fmt(rate(sum(bool(r.get('bare_solve_correct')) for r in c['rows'] if r['kind'] == 'calc'), 6))} |", ""]
        fol = [r for r in c["rows"] if isinstance(r.get("follow"), dict)]
        if fol:
            x = sum(r["follow"]["prior_in_prompt"] and not r["plain"]["prior_in_prompt"] for r in fol)
            y = sum(r["plain"]["prior_in_prompt"] and not r["follow"]["prior_in_prompt"] for r in fol)
            pv = mcnemar(x, y)
            L += [f"follow=True vs plain (after checkout): follow-only {x}, plain-only {y}, McNemar p={pv:.4f}", ""]
            verdict["H7"] = sum(r["follow"]["prior_in_prompt"] for r in fol) >= 10 and pv < 0.05
            verdict["H8"] = sum(bool(r["follow"].get("calc_correct")) for r in fol if r["kind"] == "calc") >= 5
        else:
            verdict["H7"] = verdict["H8"] = "not_available"

    L += ["## Decision rules (PREREGISTRATION.md)", "", "| hypothesis | result |", "|---|---|"]
    for h in sorted(verdict):
        v = verdict[h]
        L.append(f"| {h} | {'supported' if v is True else 'NOT supported' if v is False else v} |")
    L.append("| H-T3 | not built |")
    text = "\n".join(L) + "\n"
    print(text)
    if a.out:
        a.out.write_text(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
