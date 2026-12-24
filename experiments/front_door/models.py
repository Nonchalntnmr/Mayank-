"""The 50 answerable requests in requests.json, two ways, with the same small model:
  direct   the model answers (it may reason; the answer is the last line)
  mayank   worked out here when a solver reads it; otherwise the model only translates it into the calculator's notation,
           the numbers are compared with the request, and the sum is done and checked here. Refused readings are declined.

    PCIM_HOME=$(mktemp -d) PYTHONPATH=src python experiments/front_door/models.py haiku OUT.json

One run, one model: a difference of a few requests is noise. The set was read before the solvers' last change."""
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from pcim.adapters.claude_cli import ClaudeCLIAdapter
from pcim.kernel import solvers
from run import right

MODEL, OUT = sys.argv[1], Path(sys.argv[2])


def call(system: str, user: str) -> tuple[str, float, float, str]:
    t = time.perf_counter()
    a = ClaudeCLIAdapter(model=MODEL)
    d = a._call(system, user)[0]
    return str(d.get("result", "")), float(d.get("total_cost_usd") or 0), time.perf_counter() - t, a._served(d)


def direct(q: dict) -> dict:
    try:
        text, cost, s, served = call("Answer the question. Put the final answer alone on the last line, as a number.", q["text"])
    except Exception as e:
        return {"text": q["text"], "result": "error", "said": type(e).__name__, "cost": 0, "s": 0}
    last = [ln for ln in text.splitlines() if re.search(r"\d", ln)][-1:] or [""]
    return {"text": q["text"], "expected": q["answer"], "said": last[0], "result": "right" if right(last[0], q["answer"]) else "wrong",
            "cost": cost, "s": round(s, 2), "model": served}


def mayank(q: dict) -> dict:
    t = time.perf_counter()
    s, cost, by, note = solvers.solve(q["text"]), 0.0, "here", ""
    if s is None:
        by = "read by the model"
        try:
            text, cost, _, _ = call("You translate requests into a calculator's notation.", solvers.READ_PROMPT + q["text"])
        except Exception as e:
            return {"text": q["text"], "result": "error", "said": type(e).__name__, "cost": 0, "s": 0, "by": by}
        lines = [ln.strip().strip("`") for ln in text.splitlines() if re.match(r"^\s*`?[a-z]+:", ln.strip().lower())][:12]
        ok, note = solvers.faithful(q["text"], lines) if len(lines) == 1 else (False, f"{len(lines)} lines")
        s, note = (solvers.solve_canonical(lines[0]) if ok else None), f"{note}: {lines}"
    done = s is not None and solvers.check(s)[0]
    num = isinstance(getattr(s, "value", None), (int, float))
    res = "declined" if not done else "right" if right(s.text, q["answer"]) or (num and right(repr(s.value), q["answer"])) else "wrong"
    return {"text": q["text"], "expected": q["answer"], "said": s.text if done else None, "result": res, "cost": cost,
            "s": round(time.perf_counter() - t, 2), "by": by, "note": note}


def main() -> None:
    qs = [r for r in json.loads((Path(__file__).parent / "requests.json").read_text())["calc"] if r["answer"] is not None]
    out = {}
    with ThreadPoolExecutor(8) as ex:
        for name, f in (("direct", direct), ("mayank", mayank)):
            rows = list(ex.map(f, qs))
            secs = sorted(r["s"] for r in rows)
            out[name] = {"summary": {**{k: sum(r["result"] == k for r in rows) for k in ("right", "wrong", "declined", "error")},
                                     "cost_usd_list": round(sum(r["cost"] for r in rows), 4), "median_s": secs[len(secs) // 2],
                                     "model_calls": sum(r.get("by") != "here" for r in rows)}, "rows": rows}
            print(name, out[name]["summary"], flush=True)
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
