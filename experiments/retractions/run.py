#!/usr/bin/env python3
"""Does the retraction watch catch retracted papers that a researcher's notes cite, and only those?

    PYTHONPATH=src python experiments/retractions/run.py sample --n 100 --out experiments/retractions/sample.json
    PCIM_HOME=<throwaway> PYTHONPATH=src:<pypdf> python experiments/retractions/run.py measure \
        --sample experiments/retractions/sample.json --out experiments/retractions/results.json

`sample` draws, from Crossref, n random retraction notices (each names the paper it retracts) and n random journal
articles as controls. A control's truth comes from the notice side (`filter=updates:<doi>`): a control that some
notice retracts is moved to the retracted set. The watch looks the other way (each cited paper's `updated-by`), so
the truth is not read through the code being measured. The sample is frozen to a file before measuring.

`measure` builds a notebook in a throwaway home: every DOI written into a note in one of seven ways people write
DOIs (a doi.org link, "doi:", bare, upper case, with a trailing period, in parentheses, broken across a line), half of
them in notes and half in the reference list of a PDF added with `alter research add` (written here byte by byte,
read by pdftext). It turns the check on, runs it once against the live Crossref, and scores:
- recall: retracted papers alerted as retracted;
- false alerts: controls alerted as retracted;
- extraction: cited DOIs the citation index recovered.
No model is called.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import time
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

from pcim import retractions as R  # noqa: E402

FORMATS = [lambda d: f"https://doi.org/{d}", lambda d: f"doi:{d}", lambda d: d, lambda d: d.upper(),
           lambda d: f"{d}.", lambda d: f"({d})", lambda d: (d[:len(d) // 2] + "-\n" + d[len(d) // 2:]) if "-" not in d else d]


def q(params: dict) -> dict:
    time.sleep(1.1)                       # Crossref's public pool: one request a second, one at a time
    return R._get(f"{R.API}?{urllib.parse.urlencode(params)}")


def retracted_by_notice(doi: str) -> bool:
    d = q({"filter": f"updates:{doi}", "select": "DOI,update-to", "rows": "20"})
    for m in d["message"]["items"]:
        for u in m.get("update-to") or []:
            if R.normalize(u.get("DOI", "")) == doi and str(u.get("type", "")).lower() in ("retraction", "withdrawal", "removal"):
                return True
    return False


def sample(n: int, out: Path) -> None:
    pos, ctl = set(), []
    while len(pos) < n:
        d = q({"filter": "update-type:retraction", "sample": "100", "select": "DOI,update-to"})
        for m in d["message"]["items"]:
            for u in m.get("update-to") or []:
                if str(u.get("type", "")).lower() == "retraction":
                    pos.add(R.normalize(u["DOI"]))
    pos = sorted(pos)[:n] if len(pos) > n else sorted(pos)
    rng = random.Random(7)
    rng.shuffle(pos)
    pos = sorted(pos[:n])
    moved = []
    while len(ctl) < n:
        d = q({"filter": "type:journal-article", "sample": "100", "select": "DOI"})
        for m in d["message"]["items"]:
            doi = R.normalize(m["DOI"])
            if doi in pos or doi in ctl or any(c in doi for c in ", \t"):
                continue
            if retracted_by_notice(doi):
                moved.append(doi)
                continue
            ctl.append(doi)
            if len(ctl) >= n:
                break
    out.write_text(json.dumps({"drawn": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "retracted": pos,
                               "controls": sorted(ctl), "controls_moved_to_retracted": moved}, indent=1))
    print(f"{len(pos)} retracted, {len(ctl)} controls ({len(moved)} drawn as controls were retracted) -> {out}")


def measure(sample_path: Path, out: Path) -> None:
    import os

    from test_research_pdf import make_pdf    # the byte-by-byte PDF writer the PDF tests use

    from pcim import alter, mayank
    from pcim.engine import PersonalCI
    from pcim.workspace import Workspace
    s = json.loads(sample_path.read_text())
    home = Path(os.environ["PCIM_HOME"])
    ci = PersonalCI(home, seed=0)
    ci.onboard("r", "", ("mock",))
    cited = [(d, "retracted") for d in s["retracted"]] + [(d, "control") for d in s["controls"]]
    random.Random(11).shuffle(cited)
    in_notes, in_pdf = cited[::2], cited[1::2]
    for k, (d, _) in enumerate(in_notes):
        ci.remember("r", f"Note {k}: a result we build on, see {FORMATS[k % len(FORMATS)](d)} for the methods.", "fact")
    lines = ["A review of the field", "Body text that cites earlier work in several places, as reviews do."] * 12
    lines += ["References"] + [f"[{k + 1}] Author A, Author B. A title of a paper. Journal {k}. {FORMATS[k % 6](d)}"
                               for k, (d, _) in enumerate(in_pdf)]
    pages = [lines[i:i + 45] for i in range(0, len(lines), 45)]
    pdf = home / "review.pdf"
    pdf.write_bytes(make_pdf(pages))
    added = alter.research_add(ci, "r", [str(pdf)])
    ws = Workspace(ci)
    found_index = set(mayank.citations(ci, "r", ws))
    mayank.retractions_on(ci, "r")
    t0 = time.time()
    r = mayank.retractions_check(ci, "r", ws=ws, force=True)
    secs = round(time.time() - t0, 1)
    status = {a["doi"]: a["status"] for a in r["alerts"]}
    truth = dict(cited)
    rows = [{"doi": d, "truth": t, "where": "note" if (d, t) in in_notes else "pdf", "indexed": d in found_index,
             "alert": status.get(d)} for d, t in cited]
    pos = [x for x in rows if x["truth"] == "retracted"]
    neg = [x for x in rows if x["truth"] == "control"]
    res = {"sample": str(sample_path.name), "drawn": s["drawn"], "pdf_added": added, "seconds": secs,
           "problem": r.get("problem", ""), "checked": r.get("checked"),
           "recall": [sum(x["alert"] == "retracted" for x in pos), len(pos)],
           "recall_any_notice": [sum(x["alert"] is not None for x in pos), len(pos)],
           "false_retracted_alerts": [sum(x["alert"] == "retracted" for x in neg), len(neg)],
           "controls_with_other_notices": [sum(x["alert"] in ("concern", "corrected") for x in neg), len(neg)],
           "indexed": [sum(x["indexed"] for x in rows), len(rows)],
           "indexed_by_where": {w: [sum(x["indexed"] for x in rows if x["where"] == w), sum(x["where"] == w for x in rows)]
                                for w in ("note", "pdf")},
           "missed": [x for x in pos if x["alert"] != "retracted"],
           "false": [x for x in neg if x["alert"] == "retracted"], "rows": rows}
    out.write_text(json.dumps(res, indent=1))
    print(f"recall {res['recall']}  false retracted alerts {res['false_retracted_alerts']}  indexed {res['indexed']} "
          f"{res['indexed_by_where']}  {secs}s  problem={res['problem']!r}")
    assert all(truth[x["doi"]] for x in rows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["sample", "measure"])
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--sample", type=Path, default=HERE / "sample.json")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    sample(a.n, a.out) if a.step == "sample" else measure(a.sample, a.out)
