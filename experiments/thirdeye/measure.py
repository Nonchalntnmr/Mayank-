"""Run horizon/verify.match on a labelled set and print the confusion matrix and the rates.

    PYTHONPATH=src PCIM_EMBEDDER=hashing-512 PCIM_HOME=/private/tmp/claude-501/omega/a13/home \
      python experiments/thirdeye/measure.py tests/fixtures/thirdeye/design.json [--json out.json]
"""
import collections
import json
import shutil
import sys
import tempfile

from pcim.engine import PersonalCI
from pcim.horizon import verify

POS = ("supported", "paraphrased-supported")
COLS = ["sourced", "contradicted", "partial", "contested", "unsupported"]


def run(path):
    cases = json.load(open(path))
    home = tempfile.mkdtemp(prefix="thirdeye-", dir="/private/tmp/claude-501/omega/a13")
    try:
        ci = PersonalCI(home + "/data", seed=0)
        ci.onboard("ana", "", ("mock",))
        rows = []
        for c in cases:
            o = verify.match(ci, [c["claim"]], c["records"])[0]
            ev = o["evidence"][0] if o["evidence"] else {}
            rows.append({**{k: c[k] for k in ("id", "truth", "trap", "claim")}, "state": o["state"], "strength": ev.get("strength")})
        return rows
    finally:
        shutil.rmtree(home, ignore_errors=True)


def report(rows):
    rows = [r for r in rows if r["truth"] != "ambiguous"]   # ambiguous cases carry no label to score
    n = len(rows)
    cm = collections.Counter((r["truth"], r["state"]) for r in rows)
    lines = [f"n = {n}", "truth \\ state: " + " ".join(COLS)]
    for t in ("supported", "paraphrased-supported", "contradicted", "unsupported"):
        lines.append(f"  {t:23} " + " ".join(f"{cm[(t, s)]:3d}" for s in COLS) + f"   (of {sum(cm[(t, s)] for s in COLS)})")
    tp = sum(r["truth"] in POS and r["state"] == "sourced" for r in rows)
    fp = sum(r["truth"] not in POS and r["state"] == "sourced" for r in rows)
    fn = sum(r["truth"] in POS and r["state"] != "sourced" for r in rows)
    aligned = sum(r["state"] == "sourced" and r["strength"] == "aligned" for r in rows)
    ca = sum(r["truth"] in POS and r["state"] == "sourced" and r["strength"] == "aligned" for r in rows)
    nc = sum(r["truth"] == "contradicted" for r in rows)
    cr = sum(r["truth"] == "contradicted" and r["state"] == "contradicted" for r in rows)
    caught = sum(r["truth"] == "contradicted" and r["state"] in ("contradicted", "partial") for r in rows)
    fc = sum(r["truth"] != "contradicted" and r["state"] == "contradicted" for r in rows)
    other = sum(r["truth"] != "contradicted" for r in rows)
    nu = sum(r["truth"] == "unsupported" for r in rows)
    uc = sum(r["truth"] == "unsupported" and r["state"] in ("unsupported", "partial") for r in rows)
    pa = sum(r["truth"] in POS and r["state"] == "contradicted" for r in rows)
    lines += [f"sourced as 'supported': precision {tp / max(1, tp + fp):.2f} recall {tp / max(1, tp + fn):.2f} (tp {tp} fp {fp} fn {fn})",
              f"  of which strength aligned: {aligned} sourced, {ca} right; the rest are 'near'",
              f"contradicted: recall {cr}/{nc}; flagged contradicted or partial {caught}/{nc}; false contradicted {fc}/{other}"
              f" (of which on supported or paraphrased claims: {pa})",
              f"unsupported claims called unsupported or partial: {uc}/{nu}"]
    return "\n".join(lines)


if __name__ == "__main__":
    rows = run(sys.argv[1])
    print(report(rows))
    if "--json" in sys.argv:
        json.dump(rows, open(sys.argv[sys.argv.index("--json") + 1], "w"), indent=1)
    if "--misses" in sys.argv:
        for r in rows:
            if r["truth"] == "ambiguous":
                continue
            ok = {"supported": "sourced", "paraphrased-supported": "sourced", "contradicted": "contradicted"}.get(r["truth"])
            bad = (ok and r["state"] != ok) or (not ok and r["state"] in ("sourced", "contradicted"))
            if bad:
                print("X", r["id"], r["truth"], r["trap"], r["state"], r["strength"], "|", r["claim"][:70])
