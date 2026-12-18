"""Before/after retrieval and context numbers on tests/fixtures/recall_set.py (docs/omega/04_memory.md).

    PYTHONPATH=src PCIM_EMBEDDER=hashing-512 python experiments/recall/run_eval.py --embedder hashing-512 --out results-hashing-512.json
    PYTHONPATH=src HF_HUB_OFFLINE=1 python experiments/recall/run_eval.py --embedder st:sentence-transformers/all-MiniLM-L6-v2 ...

Offline, no model call, a fresh temp home. "before" is the code on origin/main (`memory.search`, `mayank.search` with
include_history=True, which is what main returned, and select_context with compaction switched off); "after" is
`recall`, `mayank.search` as it now is, and select_context with `compact`.
All numbers on the 20 dev queries are in-sample; the 8 held queries were written before the new code was scored.
"""
import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--embedder", default="hashing-512")
ap.add_argument("--out")
a = ap.parse_args()
os.environ["PCIM_EMBEDDER"] = a.embedder
home = tempfile.mkdtemp(dir="/private/tmp/claude-501/omega/a04/", prefix="recall_")
os.environ["PCIM_HOME"] = home
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests" / "fixtures"))
import recall_set as S  # noqa: E402

from pcim import engine as engine_mod  # noqa: E402
from pcim import mayank  # noqa: E402
from pcim.embed import embedder_from_name  # noqa: E402
from pcim.engine import PersonalCI  # noqa: E402
from pcim.exchange import ClaimLedger  # noqa: E402
from pcim.governor import Governor  # noqa: E402
from pcim.recall import recall  # noqa: E402
from pcim.tasks import TaskQueue  # noqa: E402
from pcim.workspace import Workspace  # noqa: E402


def open_ci(dups: bool):
    h = tempfile.mkdtemp(dir=home)
    ci = PersonalCI(h, seed=0, embedder=embedder_from_name(a.embedder), plan_context=False)
    ci.onboard("u1", "Test User", providers=("mock",))
    return ci, S.build(ci, "u1", with_duplicates=dups)


ci, ids = open_ci(False)
ws = Workspace(ci)
led = ClaimLedger(ws)
kw = {"ws": ws, "queue": TaskQueue(ws, Governor(ws), claims=led), "ledger": led}
Q = [q[0] for q in S.QUERIES]
paths = {
    "before: memory.search": {q: [ids[i.id] for i, _ in ci.memory.search("u1", q, k=10)] for q in Q},
    "before: mayank.search (history included, as on main)": {
        q: [ids.get(r["id"], "?") for r in mayank.search(ci, "u1", q, k=10, include_history=True, **kw)["results"]] for q in Q},
    "after: mayank.search (current only)": {
        q: [ids.get(r["id"], "?") for r in mayank.search(ci, "u1", q, k=10, **kw)["results"]] for q in Q},
    "after: recall": {q: [ids[r.item_id] for r in recall(ci, "u1", q, k=10)] for q in Q},
    "after: recall, lexical fusion off": {q: [ids[r.item_id] for r in recall(ci, "u1", q, k=10, lexical=False)] for q in Q},
}
out = {"embedder": a.embedder, "retrieval": {}}
for name, rk in paths.items():
    out["retrieval"][name] = {"dev": S.metrics(rk, "dev"), "held": S.metrics(rk, "held"), "all": S.metrics(rk),
                              "changed_fact_mrr": S.changed_fact_mrr(rk), "stale_in_top5": S.stale_in_top5(rk)}

# context compaction: select_context with and without compact, duplicates added
def context(compact_on: bool, drop: bool = False):
    os.environ.pop("PCIM_COMPACT_DROP", None)
    if drop:
        os.environ["PCIM_COMPACT_DROP"] = "1"
    cj, jd = open_ci(True)
    orig = engine_mod.compact_context
    if not compact_on:
        engine_mod.compact_context = lambda chosen, *_a, **_k: (chosen, {})
    try:
        rel_share, toks, items, dups = [], [], [], []
        for q, rel, _s, _sp in S.QUERIES:
            cx = cj.select_context("u1", q, "mock", "mock", 1200, ref="x")
            labs = ["diet" if jd[i.id] == "dup_diet" else jd[i.id] for i in cx.chosen]   # a paraphrase of diet carries diet
            rel_share.append(len(set(labs) & set(rel)) / len(rel))
            toks.append(sum(i.tokens for i in cx.chosen))
            items.append(len(labs))
            if q.startswith("any dietary") or q.startswith("do I have any food"):
                dups.append(sum(1 for lab in labs if lab in ("diet", "dup_diet")))
            if rel == ("diet", "peanut") or rel == ("diet", "peanut"):
                pass
        peanut = [("peanut" in [jd[i.id] for i in cj.select_context("u1", q, "mock", "mock", 1200, ref="x").chosen])
                  for q in ("do I have any food restrictions", "any dietary rules I follow when ordering lunch")]
        n = len(S.QUERIES)
        return {"relevant_present": round(sum(rel_share) / n, 3), "avg_tokens": round(sum(toks) / n, 1),
                "avg_items": round(sum(items) / n, 1), "diet_notes_sent_on_food_queries": dups, "peanut_present": peanut}
    finally:
        os.environ.pop("PCIM_COMPACT_DROP", None)
        engine_mod.compact_context = orig


out["context"] = {"before: no compaction": context(False), "after, default (fold duplicates only)": context(True),
                  "after, opt-in drop (PCIM_COMPACT_DROP=1)": context(True, drop=True)}
print(json.dumps(out, indent=1))
if a.out:
    Path(__file__).with_name(a.out).write_text(json.dumps(out, indent=1) + "\n")
