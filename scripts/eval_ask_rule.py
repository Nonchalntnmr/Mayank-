"""Offline measurement of src/pcim/ask_rule.py (not wired anywhere). No model call.

  python scripts/eval_ask_rule.py v6        # fire / no-fire on eval_v6's released pool, with a persona split, and replay valuation
  python scripts/eval_ask_rule.py context   # what `ask` sends today, on the E2 development set (hashing embedder)

Run with PYTHONPATH=src PCIM_EMBEDDER=hashing-512.
"""
from __future__ import annotations

import json
import statistics as st
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from pcim import ask_rule as ar  # noqa: E402

V6 = ROOT / "experiments" / "eval_v6"


def _jl(p):
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()]


def fires(req, files, use_settle, k):
    cls = ar.open_classes(req, files) if use_settle else ar.classes_in(req)
    return len(cls) >= k


def v6():
    reqs = _jl(V6 / "requests.jsonl")
    tasks = {t["id"]: t for t in _jl(V6 / "TASKS.jsonl")}
    raw = {(x["pair"], x["arm"]): x for x in _jl(V6 / "raw.jsonl") if "needs_question" in x}
    rows = []
    for r in reqs:
        rows.append({"pair": r["pair"], "persona": r["persona"], "need": r["needs_question"], "req": r["request"],
                     "files": tasks[r["task"]]["files"], "cat": tasks[r["task"]]["category"]})
    tune = [r for r in rows if int(r["persona"][1:]) <= 6]
    test = [r for r in rows if int(r["persona"][1:]) > 6]

    def score(rs, settle, k):
        tp = sum(1 for r in rs if r["need"] and fires(r["req"], r["files"], settle, k))
        fp = sum(1 for r in rs if not r["need"] and fires(r["req"], r["files"], settle, k))
        return tp, sum(r["need"] for r in rs), fp, sum(not r["need"] for r in rs)

    out = ["## eval_v6 fire / no-fire", ""]
    configs = [(s, k) for s in (False, True) for k in (1, 2)]
    best = max(configs, key=lambda c: (lambda t: t[0] / max(t[1], 1) - t[2] / max(t[3], 1))(score(tune, *c)))
    out += ["| config (settle check, min open classes) | tune (P01-P06) recall / false fires | test (P07-P12) | all 24, in-sample |", "|---|---|---|---|"]
    for c in configs:
        a, b, d = score(tune, *c), score(test, *c), score(rows, *c)
        f = lambda t: f"{t[0]}/{t[1]} , {t[2]}/{t[3]}"  # noqa: E731
        out.append(f"| settle={c[0]}, k={c[1]}{' (chosen on tune)' if c == best else ''} | {f(a)} | {f(b)} | {f(d)} |")
    out += ["", "The lexicon and the settle patterns were written after reading all 14 needed requests (including the test half), so the split",
            "is not independent: every number here is in-sample in effect. The split only guards the choice between the four configs.", ""]
    s, k = best
    out += [f"Chosen config: settle={s}, k={k}. Per-pair decisions:", "", "| pair | category | needed | fires |", "|---|---|---|---|"]
    for r in rows:
        out.append(f"| {r['pair']} | {r['cat']} | {r['need']} | {fires(r['req'], r['files'], s, k)} |")
    # replay valuation
    out += ["", "## Replay valuation with logged cells (arms A and S)", ""]
    tot = {"people": 0, "fp": 0}
    unc = 0
    for r in rows:
        ask = fires(r["req"], r["files"], s, k)
        cells = [raw[(r["pair"], a)] for a in "AS"]
        match = [c for c in cells if bool(c["asked"]) == ask]
        if not match:
            unc += 1
            continue
        tot["people"] += st.mean(c["person_seconds"] for c in match)
        tot["fp"] += st.mean(int(c["first_pass"]) for c in match)
    cov = len(rows) - unc
    out += [f"- Decisions with a logged cell: {cov}/24; uncovered (rule's action never taken by either arm): {unc}.",
            f"- Over covered pairs under the rule: person-seconds {tot['people']:.0f}, first-pass {tot['fp']:.1f}/{cov}.",
            f"- Same covered pairs, arm A: person-seconds {sum(raw[(r['pair'], 'A')]['person_seconds'] for r in rows if any(bool(raw[(r['pair'], a)]['asked']) == fires(r['req'], r['files'], s, k) for a in 'AS')):.0f}; "
            f"arm S: {sum(raw[(r['pair'], 'S')]['person_seconds'] for r in rows if any(bool(raw[(r['pair'], a)]['asked']) == fires(r['req'], r['files'], s, k) for a in 'AS')):.0f}.",
            f"- tau (c_a=45 s, L=69 s): {ar.tau():.2f}; with unnoticed-error loss 2x / 5x L: {ar.tau(loss=138):.2f} / {ar.tau(loss=345):.2f}."]
    print("\n".join(out))


def context():
    import os
    os.environ.setdefault("PCIM_EMBEDDER", "hashing-512")
    from pcim.observatory import e2
    ds = e2.load_dataset(e2.EXP / "dev_set.json")
    work = Path(tempfile.mkdtemp(prefix="ask_rule_ctx_"))
    out = e2.build_prompts(ds, work, "claude-cli", arms=("C_noplan",), semantic="hashing-512")
    mems = {m["id"]: m for m in ds["memories"]}
    stale = e2.stale_ids(ds)
    items, content, prompt, prec, sysl = [], [], [], [], []
    for (arm, tid), e in out.items():
        t = next(x for x in ds["tasks"] if x["id"] == tid)
        m = e2.prompt_metrics(ds, t, e, stale)
        items.append(m["n_included"])
        content.append(sum((len(mems[i]["content"]) + 3) // 4 for i in e["included"]))
        prompt.append(m["prompt_tokens_est"])
        sysl.append((len(e["prompt"].system) + 3) // 4)
        if m["precision"] is not None:
            prec.append(m["precision"])
    budget = e2.BUDGET
    print("## context (E2 dev set, 36 tasks, hashing embedder, unplanned: the engine's selection)")
    print(f"- median items sent: {st.median(items)}")
    print(f"- mean precision (needed or acceptable among sent): {st.mean(prec):.3f}")
    print(f"- median item-text tokens: {st.median(content)}; budget: {budget}")
    print(f"- median rendered prompt tokens (system+user): {st.median(prompt)}")
    print(f"- median rendered prompt over the item budget: {100 * (st.median(prompt) / budget - 1):.0f}%")
    print(f"- mean rendered minus item text minus system, per item: {(st.mean(prompt) - st.mean(content) - st.mean(sysl)) / st.mean(items):.1f} tokens")
    print(f"- tasks whose rendered prompt exceeds the budget: {sum(p > budget for p in prompt)}/{len(prompt)}")


if __name__ == "__main__":
    {"v6": v6, "context": context}[sys.argv[1] if len(sys.argv) > 1 else "v6"]()
