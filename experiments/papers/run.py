#!/usr/bin/env python3
"""Watching the literature: does a watch find and flag the paper that, in fact, contradicted a hypothesis?

    PCIM_HOME=<throwaway> PYTHONPATH=src python experiments/papers/run.py --model haiku --repeat 2 \
        --out experiments/papers/results/haiku.json

Each case (cases.json) is run as the watch would have run in the weeks around the contradicting paper's
publication: the watch starts from the hypothesis and its notes (pcim.watch.start), the model writes the searches
(pcim.papers.queries), OpenAlex is searched for works published from 28 days before to 28 days after the paper's
date (the same request a check makes, with an end date added), and the works nearest the hypothesis and its
assumptions are kept (at most PER_CHECK, as mayank._check_papers does). Then:

- **retrieval**: was the paper among the works found, and among those kept?
- **triage**, on the kept works with the paper always included (put in place of the last kept work when the search
  missed it, so triage is measured on every case):
  - `mayank`: each work checked as a new note (pcim.watch.check: detect, then whether a kept note answers it),
    in order of nearness; a work is never answered by another work (as in _check_papers);
  - `plain`: the same works in one message with the hypothesis: which could break it?
- **end to end**: the paper found, kept, and alerted by `mayank`.
- **load**: alerts on the other works per check.

Fetched OpenAlex pages are cached in results/openalex-cache.json so a rerun asks OpenAlex nothing new.
`--mock` runs every step with a stand-in model (for checking the harness; no cost).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import urllib.parse
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "experiments" / "invalidate"))

from pcim import invalidate as INV  # noqa: E402
from pcim import papers as P  # noqa: E402
from pcim import watch as W  # noqa: E402
from pcim.embed import default_embedder_name, embedder_from_name  # noqa: E402

WINDOW_DAYS = 28
CACHE = HERE / "results" / "openalex-cache.json"

PLAIN = ("You keep watch over a researcher's hypothesis. Below are new papers (title and abstract). Which of them "
         "could break the hypothesis: report evidence against it, or against something it depends on? A paper that "
         "only shares its subject, supports it, or is about something else is not one. Reply with JSON only: "
         '{"papers": ["<id>", ...]} (an empty list if none).')


def window(date: str) -> tuple[str, str]:
    d = dt.date.fromisoformat(date)
    return (d - dt.timedelta(days=WINDOW_DAYS)).isoformat(), (d + dt.timedelta(days=WINDOW_DAYS)).isoformat()


class OpenAlex:
    """P._get with an end date added to the filter, and a cache on disk."""

    def __init__(self, until: str, cache: dict):
        self.until, self.cache = until, cache

    def __call__(self, url: str) -> dict:
        parts = urllib.parse.urlsplit(url)
        q = dict(urllib.parse.parse_qsl(parts.query))
        q["filter"] = f"{q['filter']},to_publication_date:{self.until}"
        url = urllib.parse.urlunsplit(parts._replace(query=urllib.parse.urlencode(q)))
        if url not in self.cache:
            self.cache[url] = polite_get(url)
        return self.cache[url]


def polite_get(url: str) -> dict:
    """P._get, spaced out, waiting and retrying when OpenAlex says too many requests (429 ended the first run)."""
    import time
    import urllib.error
    for wait in (0, 5, 15, 30, 60, 120):
        time.sleep(wait or 0.5)
        try:
            return P._get(url)
        except urllib.error.HTTPError as e:
            if e.code != 429 or wait == 120:
                raise
    raise RuntimeError("unreachable")


def target_work(case: dict, cache: dict) -> dict:
    url = f"{P.API}/{case['target']['openalex']}?select=id,title,publication_date,doi,primary_location,abstract_inverted_index"
    if url not in cache:
        cache[url] = polite_get(url)
    w = cache[url]
    src = ((w.get("primary_location") or {}).get("source") or {})
    return {"id": "paper:" + case["target"]["openalex"], "title": " ".join(w["title"].split()),
            "abstract": P.abstract(w.get("abstract_inverted_index"))[:P.ABSTRACT_CHARS],
            "date": w.get("publication_date"), "venue": src.get("display_name") or "", "doi": w.get("doi") or "",
            "url": w.get("doi") or ""}


def plain(ask, hypothesis: str, works: list[dict]) -> tuple[list[str], float]:
    notes = [P.as_note(w) for w in works]
    text, cost = ask(PLAIN, f"Hypothesis: {hypothesis}\n\n{INV.FENCE}\nNew papers:\n{INV._fenced(notes)}")
    obj = INV._json(text) or {}
    named = obj.get("papers", []) if isinstance(obj, dict) else []
    ids = {n["id"] for n in notes}
    # the model often names a work by its OpenAlex id without the "paper:" prefix (fixed after the aborted first run)
    named = [x if x.startswith("paper:") else f"paper:{x}" for x in (str(y).strip("[] ") for y in named)]
    return [i for i in dict.fromkeys(named) if i in ids], cost or 0.0


def mock_ask(target_ids: set[str]):
    def ask(system, user):
        if system == W.START_SYSTEM:
            return json.dumps({"assumptions": [{"text": "the effect is causal"}]}), 0.0
        if system == P.QUERIES_SYSTEM:
            return json.dumps({"queries": [user.split("\n")[0][12:60]]}), 0.0
        if system == W.DETECT_SYSTEM:
            hit = any(t in user for t in target_ids)
            return json.dumps({"threatens": hit, "strength": "strong", "why": "w"}), 0.0
        if system == PLAIN:
            return json.dumps({"papers": [t for t in target_ids if t in user]}), 0.0
        return json.dumps({"answered_by": None}), 0.0
    return ask


def run_case(case: dict, ask, embed, cache: dict) -> dict:
    notes = [{"id": f"n{i + 1}", "text": t, "source": "notes"} for i, t in enumerate(case["notes"])]
    tid = "paper:" + case["target"]["openalex"]
    cost0 = 0.0
    st = W.start(case["hypothesis"], notes, ask, embed)
    qs, qcost = P.queries(ask, st["hypothesis"], st["assumptions"])
    since, until = window(case["target"]["date"])
    get = OpenAlex(until, cache)
    found: dict[str, dict] = {}
    for q in qs:
        for work in P.fetch(q, since, get=get):
            found.setdefault(work["id"], work)
    works = list(found.values())
    kept: list[dict] = []
    if works:
        probe = [st["hypothesis"]] + [a["text"] for a in st["assumptions"]]
        pv = W._vec(embed, probe)
        wv = W._vec(embed, [P.as_note(x)["text"] for x in works])
        near = (wv @ pv.T).max(axis=1)
        kept = [works[int(i)] for i in np.argsort(-near)[:P.PER_CHECK]]
    retrieved, in_kept = tid in found, any(w["id"] == tid for w in kept)
    triage = list(kept)
    if not in_kept:
        tw = target_work(case, cache)
        triage = (triage[:P.PER_CHECK - 1] if len(triage) >= P.PER_CHECK else triage) + [tw]
    verdicts = []
    for work in triage:
        v = W.check(st, P.as_note(work), ask, embed)
        if st["known"] and st["known"][-1]["id"] == work["id"]:
            st["known"].pop()
        verdicts.append({"paper": work["id"], "title": work["title"][:160], "threatens": v["threatens"],
                         "answered_by": v["answered_by"], "alert": v["alert"], "why": v["why"]})
    named, pcost = plain(ask, st["hypothesis"], triage)
    m_alerts = [v["paper"] for v in verdicts if v["alert"]]
    return {"case": case["id"], "queries": qs, "window": [since, until], "found": len(works), "kept": len(kept),
            "retrieved": retrieved, "in_kept": in_kept, "triaged": len(triage),
            "mayank": {"target_alert": tid in m_alerts,
                       "target_flagged": any(v["paper"] == tid and v["threatens"] for v in verdicts),
                       "target_answered_by": next((v["answered_by"] for v in verdicts if v["paper"] == tid), None),
                       "other_alerts": [a for a in m_alerts if a != tid], "verdicts": verdicts,
                       "cost_usd": round(st["cost_usd"] + qcost + cost0, 6), "calls": st["calls"] + 1},
            "plain": {"target_alert": tid in named, "other_alerts": [a for a in named if a != tid],
                      "cost_usd": round(pcost, 6)},
            "end_to_end": in_kept and tid in m_alerts,
            "assumptions": [a["text"] for a in st["assumptions"]]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="haiku")
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--cases", nargs="*")
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    cases = json.loads((HERE / "cases.json").read_text())["cases"]
    if a.cases:
        cases = [c for c in cases if c["id"] in a.cases]
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    name = default_embedder_name()
    embed = embedder_from_name(name).embed
    ledger: list[float] = []
    if a.mock:
        ask = mock_ask({"paper:" + c["target"]["openalex"] for c in cases})
    else:
        from run import asker  # noqa: E402  (the invalidation experiment's)
        ask = asker(a.model, ledger)
    partial = Path(a.out).with_suffix(".partial.json")
    rows = json.loads(partial.read_text()) if partial.exists() else []     # resume: OpenAlex allows ~100 searches a day
    done = {(r["repeat"], r["case"]) for r in rows}
    for r in range(a.repeat):
        for c in cases:
            if (r, c["id"]) in done:
                continue
            row = run_case(c, ask, embed, cache)
            row["repeat"] = r
            rows.append(row)
            CACHE.parent.mkdir(parents=True, exist_ok=True)
            CACHE.write_text(json.dumps(cache, sort_keys=True))
            Path(a.out).with_suffix(".partial.json").write_text(json.dumps(rows, indent=1))
            print(f"r{r} {c['id']:22} found {row['found']:3} kept {row['kept']:2} retrieved {int(row['retrieved'])} "
                  f"in_kept {int(row['in_kept'])} | mayank {int(row['mayank']['target_alert'])} "
                  f"+{len(row['mayank']['other_alerts'])} | plain {int(row['plain']['target_alert'])} "
                  f"+{len(row['plain']['other_alerts'])}", flush=True)
    out = {"model": "mock" if a.mock else a.model, "embedder": name, "window_days": WINDOW_DAYS,
           "per_query": P.PER_QUERY, "per_check": P.PER_CHECK, "repeat": a.repeat,
           "cost_usd": round(sum(r["mayank"]["cost_usd"] + r["plain"]["cost_usd"] for r in rows), 4), "rows": rows}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, indent=1))
    n = len(rows)
    print(f"retrieved {sum(r['retrieved'] for r in rows)}/{n}  kept {sum(r['in_kept'] for r in rows)}/{n}  "
          f"end-to-end {sum(r['end_to_end'] for r in rows)}/{n}  triage mayank {sum(r['mayank']['target_alert'] for r in rows)}/{n}"
          f"  plain {sum(r['plain']['target_alert'] for r in rows)}/{n}  cost ${out['cost_usd']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
