"""`mayank memo FOLDER "question" [--no-model] ...`: a verified research memo over the documents in FOLDER."""
from __future__ import annotations

import json
import sys
from pathlib import Path

OK, NOT_DONE, USAGE, NEEDS_YOU = 0, 1, 2, 3
USAGE_TEXT = ('usage: mayank memo FOLDER "question" [--no-model] [--yes] [--peer NAME] [--period "Q3 FY2031"] '
              "[--basis valuation-led|growth-led|quality-led] [--horizon 6|12|36] [--out DIR] [--json] [--no-save]")


def main(argv: list[str]) -> int:
    from . import run as R
    flags = {"--no-model", "--yes", "--json", "--no-save"}
    values = {"--peer", "--period", "--basis", "--horizon", "--out"}
    f, words, it = {}, [], iter(argv)
    for w in it:
        k, eq, v = w.partition("=")
        if k in flags:
            f[k] = True
        elif k in values:
            val = v if eq else next(it, None)
            if val is None or val.startswith("--"):
                print(f"mayank memo: {k} needs a value\n{USAGE_TEXT}", file=sys.stderr)
                return USAGE
            f[k] = val
        elif w.startswith("--"):
            print(f"mayank memo: unknown option {w}\n{USAGE_TEXT}", file=sys.stderr)
            return USAGE
        else:
            words.append(w)
    if len(words) < 2:
        print(USAGE_TEXT, file=sys.stderr)
        return USAGE
    folder, question = Path(words[0]).expanduser(), " ".join(words[1:])
    if not folder.is_dir():
        print(f"mayank memo: no such folder: {folder}", file=sys.stderr)
        return USAGE
    if "--no-model" not in f:
        print("mayank memo: this build runs without a model (the whole workflow is code); using --no-model.", file=sys.stderr)
    given = {}
    for flag, slot in (("--peer", "peer"), ("--period", "period"), ("--basis", "metric_basis"), ("--horizon", "horizon")):
        if flag in f:
            given[slot] = f[flag] if slot != "horizon" else int(f[flag]) if f[flag].isdigit() else f[flag]
    from . import scoring as S
    if given.get("metric_basis", S.BASES[0]) not in S.BASES or given.get("horizon", 12) not in S.HORIZONS:
        print(f"mayank memo: --basis is one of {', '.join(S.BASES)}; --horizon one of {', '.join(map(str, S.HORIZONS))}", file=sys.stderr)
        return USAGE
    tty = sys.stdin.isatty() and sys.stdout.isatty() and not f.get("--json")

    def answer(q):
        print(f"{q.text} (it changes which side leads; value of information {q.voi})")
        for i, o in enumerate(q.options, 1):
            print(f"  {i}. {o}")
        raw = input("choice: ").strip()
        return q.options[int(raw) - 1] if raw.isdigit() and 1 <= int(raw) <= len(q.options) else raw

    try:
        rec = R.run_memo(folder, question, given=given, answer=answer if tty else None, yes="--yes" in f,
                         save="--no-save" not in f, out=f.get("--out") or "auto")
    except R.NeedsAnswer as e:
        print("mayank memo: a question changes the outcome, so it needs you (or --yes to take the defaults and say so):", file=sys.stderr)
        for q in e.questions:
            print(f"  {q.slot}: {', '.join(q.options)}   (--{ {'metric_basis': 'basis'}.get(q.slot, q.slot) } VALUE)", file=sys.stderr)
        return NEEDS_YOU
    except R.NotComparable as e:
        print(f"mayank memo: {e}", file=sys.stderr)
        return NOT_DONE
    out = Path(rec["out"])
    if f.get("--json"):
        print(json.dumps({"schema": "mayank/1", "ok": True, "memo": str(out / "memo.md"), "receipt": str(out / "receipt.md"),
                          "claims_by_tag": rec["tag_counts"], "contradictions": len(rec["contradictions"])}))
        return OK
    A, B = rec["pair"]
    print(f"Compared {A} and {B} for {rec['period']} ({rec['values']['metric_basis']}, {rec['values']['horizon']} months). No model was used.")
    for a in rec["assumptions"]:
        if a.changes_outcome:
            print(f"  assumed {a.slot}: {a.value} ({a.source}); it changes which side leads: --{ {'metric_basis': 'basis'}.get(a.slot, a.slot) } overrides")
    print("  claims: " + ", ".join(f"{k} {v}" for k, v in sorted(rec["tag_counts"].items())) +
          f"; contradictions recorded: {len(rec['contradictions'])}; calculations: {len(rec['calcs'])} (each evaluated two ways)")
    print(f"  decisions left to you: {len(rec['decisions'])}")
    print(f"  memo: {out / 'memo.md'}\n  receipt: {out / 'receipt.md'}")
    return OK
