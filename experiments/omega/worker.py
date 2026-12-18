"""One track, run inside the checkout under test (PYTHONPATH=<src>). Prints one JSON object on the last line.

    python worker.py t2|t1|t7 [--seed N]

Never raises for a missing feature: a feature that does not exist is recorded as `not_available`.
"""
import argparse
import hashlib
import inspect
import json
import os
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def t2(seed: int) -> dict:
    from pcim.engine import PersonalCI
    from pcim.horizon import verify
    f = HERE / "sets" / "t2_claims.json"
    cases = json.loads(f.read_text())["cases"]
    ci = PersonalCI(Path(tempfile.mkdtemp(dir=os.environ["PCIM_HOME"])) / "data", seed=0)
    rows = []
    for c in cases:
        try:
            out = verify.match(ci, [c["claim"]], c["records"])[0]
            state, ev = out["state"], [e["id"] for e in out.get("evidence", [])]
            err = None
        except Exception as e:  # a crash is data, not a reason to stop
            state, ev, err = "error", [], f"{type(e).__name__}: {e}"[:200]
        rows.append({"id": c["id"], "truth": c["truth"], "sub": c["sub"], "state": state, "evidence": ev, "error": err})
    return {"status": "ok", "set_sha256": sha(f), "rows": rows}


def t1(seed: int) -> dict:
    from pcim.kernel import bench, scenarios
    sets = {"gen": scenarios.generate(160, seed), "heldout_v1": scenarios.heldout(), "heldout_v2": scenarios.heldout_v2()}
    rows = []
    wd = Path(tempfile.mkdtemp(dir=os.environ["PCIM_HOME"]))
    for name, sc in sets.items():
        for r in bench.run_arm(sc, "full", seed, wd / name):
            rows.append({"id": f"{name}:{r['id']}", "family": r["family"], "ok": bool(r["ok"]), "status": r["status"]})
    return {"status": "ok", "rows": rows}


def t7(seed: int) -> dict:
    import re
    from pcim.adapters import mock as mockmod
    from pcim.engine import PersonalCI
    from pcim.horizon.runtime import Runtime
    from pcim.kernel import solvers
    f = HERE / "sets" / "t7_followups.json"
    pairs = json.loads(f.read_text())["pairs"]
    has_follow = "follow" in inspect.signature(Runtime.ask).parameters
    spy: list[str] = []
    orig = mockmod.MockAdapter.generate

    def generate(self, prompt, max_tokens=None):
        spy.append(prompt.system + "\n" + prompt.user)
        return orig(self, prompt, max_tokens)
    mockmod.MockAdapter.generate = generate

    def nums(text):
        return {float(x.replace(",", "")) for x in re.findall(r"-?\d[\d,]*\.?\d*", text or "")}

    def prior_in(prompts, p):
        keys = [p["token"]] if p.get("token") else re.findall(r"\d+", p["q1"])   # q1's token, or all of q1's numbers
        return any(all(k.lower() in s.lower() for k in keys) for s in prompts)

    ci = PersonalCI(Path(tempfile.mkdtemp(dir=os.environ["PCIM_HOME"])) / "data", seed=0)
    ci.onboard("ana", "", ("mock",))
    rows = []
    try:
        for p in pairs:
            row = {"id": p["id"], "kind": p["kind"]}
            for arm in ("plain", "follow"):
                if arm == "follow" and not has_follow:
                    row["follow"] = "not_available"
                    continue
                rt = Runtime(ci, "ana")
                try:
                    rt.ask(p["q1"])
                    del spy[:]
                    t = rt.ask(p["q2"], **({"follow": True} if arm == "follow" else {}))
                    answer = (t.answer or {}).get("text") if t.answer else ""
                    sent = list(spy)
                    res = {"prior_in_prompt": prior_in(sent, p), "error": t.error, "calls": len(sent)}
                    if p["kind"] == "calc":
                        res["calc_correct"] = float(p["expect"]) in nums(answer)
                    row[arm] = res
                except Exception as e:
                    row[arm] = {"prior_in_prompt": False, "error": f"{type(e).__name__}: {e}"[:200], "calls": 0}
            if p["kind"] == "calc":
                s = solvers.solve(p["q2"])
                row["bare_solve_correct"] = bool(s and float(p["expect"]) in nums(s.text))
            rows.append(row)
    finally:
        mockmod.MockAdapter.generate = orig
    mods = []
    try:
        import importlib
        c = importlib.import_module("pcim.conversation")
        mods = [n for n in dir(c) if not n.startswith("_")][:30]
    except Exception:
        pass
    return {"status": "ok", "set_sha256": sha(f), "follow_param": has_follow, "conversation_module": mods, "rows": rows}


TRACKS = {"t2": t2, "t1": t1, "t7": t7}

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("track", choices=sorted(TRACKS))
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    try:
        # The checkout under test is the one on PYTHONPATH (run.py --src). Where pcim is also installed (CI installs it
        # editable), an absent or broken --src would silently measure the installed copy instead: refuse that.
        want = Path(os.environ.get("PYTHONPATH", "").split(os.pathsep)[0] or ".").resolve()
        import pcim
        got = Path(pcim.__file__).resolve()
        if want not in got.parents:
            raise ImportError(f"pcim would come from {got.parent}, not from the --src under test")
        out = TRACKS[a.track](a.seed)
    except (ImportError, AttributeError) as e:   # the feature or module is not in this checkout
        out = {"status": "not_available", "why": f"{type(e).__name__}: {e}"[:300]}
    except Exception as e:
        out = {"status": "error", "why": f"{type(e).__name__}: {e}"[:300], "trace": traceback.format_exc()[-800:]}
    sys.stdout.write("\n@@RESULT@@" + json.dumps(out) + "\n")
