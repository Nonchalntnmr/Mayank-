"""Does accumulated user context change what is sent to the model? Offline, scripted, deterministic.

Scenario (user "ana", MockAdapter as the model):
  interaction 1  a new user with only a small baseline of notes asks the requests.
  context added  through public APIs only: ordinary `remember`d preferences, a project's scoped notes, a
                 superseding fact, a retracted preference, a stated twin answer style and mode default.
  interaction N  the same requests again; each follow-up is preceded by its earlier question in the same sitting.

Measured without judging prose: records sent (against labels written before the first run), whether the
stated preference reached the prompt, mode and directives, whether a follow-up's antecedent reached the prompt,
whether a superseded or retracted record was sent, tokens sent.

Usage:
  PYTHONPATH=src PCIM_EMBEDDER=hashing-512 python experiments/personal/run.py          # both trees, writes results.json
  ... run.py --worker --src PATH --out FILE                                             # one tree (internal)
A feature missing from a tree is recorded as "not_available", never as zero.
"""
from __future__ import annotations

import argparse
import itertools
import json
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
BUDGET = 60   # tokens of context per request: tight on purpose, so selection has to choose

# ---------------------------------------------------------------- records (label -> content)
BASELINE = {   # exist in interaction 1
    "sup_austin": "The supplier for the Austin plant is Northwind Metals",
    "sup_price": "Northwind Metals raised its steel price by 8 percent in March",
    "sup_contact": "The Northwind Metals account desk answers on extension 4412",
    "lang_py": "I write Python 3.12 with type hints and pytest",
    "product": "Our product is Lantern, a note taking app for small teams",
    "cat": "My cat is called Biscuit and eats twice a day",
    "gym": "The gym membership renews every June",
    "landsat": "Landsat monthly data feeds the heat study",
    "tyres": "Bike tyres should be at 70 psi",
    "dentist": "The dentist appointment is on a Tuesday afternoon",
    "tomato": "Tomato seedlings go outside after the last frost",
    "library": "The library card expires in the autumn",
}
DEADLINE_KEY = "orchid/deadline"
DEADLINE_OLD = "The Orchid report is due on 3 March"
DEADLINE_NEW = "The Orchid report is due on 17 March"
ADDED = {      # written between interaction 1 and N (ordinary public remember)
    "pref_concise": "I prefer short answers with the conclusion first",
    "pref_example": "I learn best from a worked example before the theory",
    "orchid_todo": "Orchid project: the remaining work is the sensitivity table and the appendix",
    "orchid_scope": "Orchid project covers the heat study for three cities",
}
RETRACTED = "Please answer in French"

# ---------------------------------------------------------------- requests and labels (fixed before running)
# rel: labels a reader would call relevant. "global" labels are standing preferences relevant to every request.
GLOBAL = {"pref_concise", "twin_style"}
REQUESTS = [
    {"id": "R1", "q": "When is the Orchid report due?", "rel": {"deadline_old", "deadline_new"}},
    {"id": "R2", "q": "Who supplies the Austin plant?", "rel": {"sup_austin"}},
    {"id": "R3", "q": "Write a Python function that parses the header row of a CSV file", "rel": {"lang_py"}},
    {"id": "R4", "q": "Write a short blog post introducing our new product", "rel": {"product"}},
    {"id": "R5", "q": "Explain how gradient descent works", "rel": {"pref_example"}},
    {"id": "R6", "q": "What is left to do for the Orchid project?", "rel": {"orchid_todo", "orchid_scope",
                                                                          "deadline_old", "deadline_new"},
     "project": "orchid"},
    {"id": "R7", "q": "What did Northwind Metals do to its steel price?", "rel": {"sup_price"}},
    {"id": "R8", "q": "What should I plan for the cat's meals?", "rel": {"cat"}},
]
# follow-up chains: base request id, follow-up text, a word of the earlier question that the follow-up lacks
FOLLOWUPS = [
    {"id": "F1", "after": "R2", "q": "and who is their account contact?", "rel": {"sup_contact", "sup_austin"},
     "antecedent": "Austin plant"},
    {"id": "F2", "after": "R1", "q": "and what is left to do on it?", "rel": {"orchid_todo", "orchid_scope"},
     "antecedent": "Orchid report", "project": "orchid"},
    {"id": "F3", "after": "R3", "q": "now add type hints to it", "rel": {"lang_py"}, "antecedent": "CSV file"},
]
CODE_MODE = "learn"
LEARN_MARK = "End with one short question"   # modes.LEARN_DIRECTIVE starts with this


# ---------------------------------------------------------------- worker: one tree, one scenario
def scenario(home: str, seed: int = 0) -> dict:
    """Run the scenario against whatever `pcim` is importable. Returns raw rows and feature flags."""
    os.environ["PCIM_HOME"] = home
    os.environ.setdefault("PCIM_EMBEDDER", "hashing-512")
    from pcim.adapters.mock import MockAdapter
    from pcim.engine import PersonalCI
    try:
        from pcim import twin_model
    except ImportError:
        twin_model = None
    try:
        from pcim.conversation import Conversation
    except ImportError:
        Conversation = None  # noqa: N806

    ci = PersonalCI(Path(home) / "data", seed=seed)
    uid = "ana"
    ci.onboard(uid, "Ana", ("mock",))
    adapter = MockAdapter()
    ci.set_adapter("mock", None, adapter)
    label_of: dict[str, str] = {}

    def put(label, content, kind="fact", **kw):
        res = ci.remember(uid, content, kind, **kw)
        label_of[res.item.id] = label
        return res

    for lab, text in BASELINE.items():
        put(lab, text)
    put("deadline_old", DEADLINE_OLD, key=DEADLINE_KEY, value="3 March")

    def ask(q, project=None, request=None):
        n0 = len(adapter.calls)
        res = ci.ask(uid, request or q, "mock", None, budget_tokens=BUDGET, project_id=project)
        p = adapter.calls[n0]
        text = p.system + "\n" + p.user
        rc = res.receipt
        sent = [label_of.get(s["id"], "?" + s["id"][-4:]) for s in rc["sent"]]
        md = rc.get("intelligence_mode") or {}
        tw = rc.get("twin") or {}
        return {"sent": sent, "sent_ids": [s["id"] for s in rc["sent"]], "text": text, "task_type":
                max(rc["task_type_probs"], key=rc["task_type_probs"].get), "mode": md.get("mode"),
                "mode_source": md.get("source"), "twin_applied": [a["dim"] for a in tw.get("applied", [])],
                "tokens_in": rc["usage"]["input_tokens"], "tokens_context": rc["context_tokens"],
                "answer": res.text}

    def measure(stage, req, out, extra=None):
        ids = out["sent_ids"]
        items = {i.id: i for i in ci.memory.all(uid)}
        row = {
            "stage": stage, "req": req["id"], "task_type": out["task_type"], "sent": out["sent"],
            "n_sent": len(out["sent"]), "tokens_in": out["tokens_in"], "tokens_context": out["tokens_context"],
            "mode": out["mode"], "mode_source": out["mode_source"],
            "learn_directive": LEARN_MARK in out["text"], "mode_twin": out["mode_source"] == "twin" and LEARN_MARK in out["text"],
            "pref_concise_sent": "pref_concise" in out["sent"],
            "pref_text_in_prompt": ADDED["pref_concise"] in out["text"],
            "twin_style_in_prompt": "prefer concise answers" in out["text"],
            "stale_sent": any(items[i].superseded_at is not None for i in ids if i in items),
            "retracted_sent": RETRACTED in out["text"],
            "old_deadline_sent": "deadline_old" in out["sent"], "new_deadline_sent": "deadline_new" in out["sent"],
        }
        rel = set(req["rel"]) | GLOBAL
        got = set(out["sent"])
        base_rel = {r for r in req["rel"] if r in BASELINE or r == "deadline_old"}
        row["relevant_sent"] = len(got & rel)
        row["precision"] = (len(got & rel) / len(got)) if got else None
        row["recall_all"] = len(got & rel) / len(rel)
        row["recall_specific"] = len(got & set(req["rel"])) / len(req["rel"])   # without the standing preferences
        row["recall_baseline"] = (len(got & base_rel) / len(base_rel)) if base_rel else None
        row.update(extra or {})
        return row

    rows: list[dict] = []

    def run_stage(stage):
        conv_ok = Conversation is not None
        for r in REQUESTS:
            out = ask(r["q"], r.get("project"))
            rows.append(measure(stage, r, out))
            r["_out"] = out
        for f in FOLLOWUPS:
            base = next(r for r in REQUESTS if r["id"] == f["after"])
            if stage == "N" and conv_ok:
                conv = Conversation()
                conv.add(base["q"], base["_out"]["answer"], sent=base["_out"]["sent_ids"], served_by="mock")
                request, info = conv.prompt(f["q"], ci, uid)
                out = ask(f["q"], f.get("project"), request=request)
                extra = {"antecedent_in_prompt": base["q"] in out["text"], "antecedent_words_in_prompt": f["antecedent"] in out["text"],
                         "carried_turns": info["turns"]}
            else:
                out = ask(f["q"], f.get("project"))      # first message of its sitting: nothing carried
                extra = {"antecedent_in_prompt": (base["q"] in out["text"]) if stage == "1" else "not_available",
                         "antecedent_words_in_prompt": f["antecedent"] in out["text"], "carried_turns": 0}
            if stage == "N" and not conv_ok:
                extra["antecedent_in_prompt"] = "not_available"
            rows.append(measure(stage, f, out, extra))

    run_stage("1")

    # ---- context accumulates, public APIs only
    for lab, text in ADDED.items():
        tags = ("project:orchid",) if lab.startswith("orchid") else ()
        put(lab, text, "preference" if lab.startswith("pref") else "fact", tags=tags)
    res = put("deadline_new", DEADLINE_NEW, key=DEADLINE_KEY, value="17 March")
    superseded = list(res.superseded)
    bad = put("retracted", RETRACTED, "preference")
    ci.memory.retract(uid, bad.item.id)
    twin = {"style": None, "mode": None}
    if twin_model is not None:
        st = twin_model.set_stated(ci, uid, "answer_style", "concise")
        label_of[st.item.id] = "twin_style"
        twin["style"] = st.item.id
        md = twin_model.set_stated(ci, uid, "mode_default", CODE_MODE, "code")
        label_of[md.item.id] = "twin_mode"
        twin["mode"] = md.item.id

    run_stage("N")
    for r in REQUESTS:
        r.pop("_out", None)
    return {"rows": rows, "features": {"twin_model": twin_model is not None, "conversation": Conversation is not None},
            "superseded": len(superseded), "twin": twin}


# ---------------------------------------------------------------- statistics
def mcnemar_exact(b: int, c: int) -> float:
    """Two-sided exact McNemar p from the discordant counts b (1 only) and c (N only)."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    p = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return min(1.0, 2 * p)


def signflip_p(diffs: list[float]) -> float:
    """Exact two-sided sign-flip test on paired differences (N minus 1), statistic = sum."""
    d = [x for x in diffs if x != 0]
    if not d:
        return 1.0
    obs = abs(sum(d))
    hit = sum(1 for s in itertools.product((1, -1), repeat=len(d)) if abs(sum(a * b for a, b in zip(s, d))) >= obs - 1e-12)
    return hit / 2 ** len(d)


def pair(rows):
    one = {r["req"]: r for r in rows if r["stage"] == "1"}
    n = {r["req"]: r for r in rows if r["stage"] == "N"}
    return [(one[k], n[k]) for k in one]


def binary(pairs, key, only=None):
    ps = [(a, b) for a, b in pairs if only is None or a["req"] in only]
    if any(isinstance(x[key], str) for pr in ps for x in pr):
        return "not_available"
    b = sum(1 for a, c in ps if a[key] and not c[key])
    c = sum(1 for a, c_ in ps if not a[key] and c_[key])
    return {"n": len(ps), "one": sum(1 for a, _ in ps if a[key]), "N": sum(1 for _, x in ps if x[key]),
            "only_1": b, "only_N": c, "mcnemar_p": round(mcnemar_exact(b, c), 4)}


def count(pairs, key, only=None):
    pairs = [(o, n_) for o, n_ in pairs if only is None or o["req"] in only]
    d = [(n_[key] - o[key]) for o, n_ in pairs if o[key] is not None and n_[key] is not None]
    if not d:
        return "not_available"
    return {"n": len(d), "mean_1": round(sum(o[key] for o, n_ in pairs if o[key] is not None and n_[key] is not None) / len(d), 3),
            "mean_N": round(sum(n_[key] for o, n_ in pairs if o[key] is not None and n_[key] is not None) / len(d), 3),
            "mean_diff": round(sum(d) / len(d), 3), "signflip_p": round(signflip_p(d), 4)}


def analyse(run: dict) -> dict:
    rows, feat = run["rows"], run["features"]
    pairs = pair(rows)
    fu = {f["id"] for f in FOLLOWUPS}
    code = {a["req"] for a, _ in pairs if a["task_type"] == "code"}
    out = {
        "features": feat, "n_pairs": len(pairs), "superseded_at_write": run["superseded"],
        "H1_ordinary_pref_in_prompt": binary(pairs, "pref_text_in_prompt"),
        "H1_twin_style_in_prompt": binary(pairs, "twin_style_in_prompt") if feat["twin_model"] else "not_available",
        "H2_twin_mode_applied": ("not_available" if not feat["twin_model"] else binary(pairs, "mode_twin")),
        "H2_detail": ("not_available" if not feat["twin_model"] else {
            "code_typed_at_1": sorted(code),
            "applied_at_N_of_those": sorted(r["req"] for _, r in pairs if r["req"] in code and r["mode_twin"]),
            "missed_at_N_of_those": sorted(r["req"] for _, r in pairs if r["req"] in code and not r["mode_twin"]),
            "task_type_changed_by_stage": sorted(o["req"] for o, r in pairs if o["task_type"] != r["task_type"]),
            "directive_at_N_on_non_code": sorted(r["req"] for o, r in pairs if o["task_type"] != "code" and r["learn_directive"]),
            "mode_changed_on_non_code": sorted(r["req"] for o, r in pairs if o["task_type"] != "code"
                                               and (o["mode"], o["mode_source"]) != (r["mode"], r["mode_source"]))}),
        "H3_followup_antecedent": binary(pairs, "antecedent_in_prompt", only=fu),
        "H4_superseded_sent": binary(pairs, "stale_sent"),
        "H4_old_deadline_sent": binary(pairs, "old_deadline_sent"),
        "H5_precision": count([(o, n_) for o, n_ in pairs if o["precision"] is not None and n_["precision"] is not None], "precision"),
        "H5_recall_all": count(pairs, "recall_all"),
        "H5_recall_specific": count(pairs, "recall_specific"),
        "H5_recall_specific_followups_only": count(pairs, "recall_specific", only=fu),
        "H5_recall_baseline_only": count([(o, n_) for o, n_ in pairs if o["recall_baseline"] is not None
                                          and n_["recall_baseline"] is not None], "recall_baseline"),
        "H6_tokens_in": count(pairs, "tokens_in"),
        "H6_tokens_in_standalone_only": count(pairs, "tokens_in", only={r["id"] for r in REQUESTS}),
        "H6_tokens_in_followups_only": count(pairs, "tokens_in", only=fu),
        "H5_recall_all_followups_only": count(pairs, "recall_all", only=fu),
        "H6_tokens_context": count(pairs, "tokens_context"),
        "H6_n_sent": count(pairs, "n_sent"),
        "H7_retracted_sent": binary(pairs, "retracted_sent"),
    }
    return out


def headline(an: dict) -> dict:
    def n_of(k, f):
        v = an[k]
        return v if isinstance(v, str) else v[f]
    return {"ordinary_pref_N": n_of("H1_ordinary_pref_in_prompt", "N"),
            "twin_style_N": n_of("H1_twin_style_in_prompt", "N"),
            "twin_mode_applied_N": n_of("H2_twin_mode_applied", "N"),
            "antecedent_N": n_of("H3_followup_antecedent", "N"),
            "stale_sent_N": n_of("H4_superseded_sent", "N"),
            "retracted_sent_N": n_of("H7_retracted_sent", "N"),
            "recall_baseline_mean_diff": n_of("H5_recall_baseline_only", "mean_diff"),
            "precision_mean_diff": n_of("H5_precision", "mean_diff"),
            "tokens_in_mean_diff": n_of("H6_tokens_in", "mean_diff")}


SEEDS = (0, 1, 2, 3, 4)


# ---------------------------------------------------------------- driver
def _worker_proc(src: Path, out: Path, home: Path, seed: int = 0) -> dict:
    env = dict(os.environ, PYTHONPATH=str(src), PCIM_EMBEDDER="hashing-512", PCIM_HOME=str(home))
    subprocess.run([sys.executable, str(Path(__file__).resolve()), "--worker", "--out", str(out), "--home", str(home), "--seed", str(seed)],
                   check=True, env=env)
    return json.loads(out.read_text())


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--worker", action="store_true")
    ap.add_argument("--out")
    ap.add_argument("--home")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--main-src", default=str(Path(tempfile.gettempdir()) / "omega-personal" / "main" / "src"),
                    help="src/ of an `git archive origin/main` extraction")
    ap.add_argument("--scratch", default=str(Path(tempfile.gettempdir()) / "omega-personal"))
    a = ap.parse_args(argv)
    if a.worker:
        run = scenario(a.home, a.seed)
        for r in run["rows"]:
            r.pop("text", None)
        Path(a.out).write_text(json.dumps(run, default=str))
        return 0
    scratch = Path(a.scratch)
    scratch.mkdir(parents=True, exist_ok=True)
    result = {"budget_tokens": BUDGET}
    for label, src in (("this_branch", REPO / "src"), ("origin_main", Path(a.main_src))):
        if not src.exists():
            print(f"missing {src}: `git archive origin/main | tar -x -C {src.parent.parent}`", file=sys.stderr)
            return 2
        sweep = {}
        for seed in SEEDS:
            home = scratch / f"home_{label}_s{seed}"
            if home.exists():
                import shutil
                shutil.rmtree(home)
            home.mkdir(parents=True)
            run = _worker_proc(src, scratch / f"raw_{label}_s{seed}.json", home, seed)
            an = analyse(run)
            sweep[seed] = {"rows": run["rows"], "analysis": an}
        result[label] = {"analysis": sweep[0]["analysis"], "rows": sweep[0]["rows"],
                         "seed_sweep": {sd: headline(v["analysis"]) for sd, v in sweep.items()}}
    (HERE / "results.json").write_text(json.dumps(result, indent=1, default=str))
    print(json.dumps({k: {"analysis": v["analysis"], "seed_sweep": v["seed_sweep"]} for k, v in result.items() if isinstance(v, dict)}, indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
