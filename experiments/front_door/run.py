"""The front door on requests written by an author who had not seen the code: what is answered on this computer without
a model, how often that is wrong, and whether something wanted is told from something asked. No model, no network.

    PYTHONPATH=<checkout>/src python experiments/front_door/run.py [--json OUT]

An answer is right when its value, or the first or last number it shows, is within 0.01, or 0.01%, of the expected one. A request with no
expected number must be left to a model."""
import json
import math
import re
import sys
from pathlib import Path

from pcim.horizon.objective import is_ambition
from pcim.kernel import solvers


def right(said: str, want: float) -> bool:
    ns = [float(x.replace(",", "")) for x in re.findall(r"-?\d[\d,]*(?:\.\d+)?", said)]
    return any(math.isclose(n, want, rel_tol=1e-4, abs_tol=0.01) for n in (ns[:1] + ns[-1:]))


def main() -> None:
    d = json.loads((Path(__file__).parent / "requests.json").read_text())
    out = {"calc": {"right": [], "wrong": [], "declined": [], "left_alone": [], "answered_unanswerable": []}, "intent": {}}
    for r in d["calc"]:
        s = solvers.solve(r["text"])
        ok = s is not None and solvers.check(s)[0]
        said = s.text if ok else None
        num = isinstance(s.value, (int, float)) and not isinstance(s.value, bool) if ok else False
        k = (("left_alone" if said is None else "answered_unanswerable") if r["answer"] is None
             else "declined" if said is None else "right" if right(repr(s.value) if num else said, r["answer"]) or right(said, r["answer"]) else "wrong")
        out["calc"][k].append({"text": r["text"], "expected": r["answer"], "said": said})
    miss, false = [], []
    for r in d["intent"]:
        got = bool(is_ambition(r["text"])[0])
        if got != r["wants_done"]:
            (miss if r["wants_done"] else false).append(r["text"])
    out["intent"] = {"n": len(d["intent"]), "right": len(d["intent"]) - len(miss) - len(false),
                     "wanted_but_read_as_a_question": miss, "a_question_or_remark_read_as_wanted": false}
    print({k: len(v) for k, v in out["calc"].items()}, {k: v if isinstance(v, int) else len(v) for k, v in out["intent"].items()})
    if "--json" in sys.argv:
        Path(sys.argv[sys.argv.index("--json") + 1]).write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
