"""`mayank benchmark`: the scenario suite, ablations, the scheduler's speedup and the router's learning curve.

Every number in the report carries its label:
- fixture: synthetic tasks with exact answers, run offline through the real kernel;
- simulated: the real scheduler or bandit on scripted work (sleeps, or arms with fixed success rates);
  these measure the mechanism, not any real model;
- live: real models through ALTER, in a throwaway home (only with --live N; it uses the person's quota).
"""
from __future__ import annotations

import json
import math
import random
import statistics
import tempfile
import time
from pathlib import Path

from . import decide, scenarios
from .core import Node, Result, Store, run_graph
from .runtime import Kernel, ScriptedModels


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - h) / d, (c + h) / d)


def pct(xs: list[float], q: float) -> float:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * len(xs)))] if xs else 0.0


class _FailFirst:
    """An agent whose first call crashes (a tool failure), then works."""

    def __init__(self, inner):
        self.inner, self.spec, self.failed = inner, inner.spec, False

    def run(self, ctx):
        if not self.failed:
            self.failed = True
            raise RuntimeError("injected tool failure")
        return self.inner.run(ctx)


def _answer_for(prompt: str) -> str:
    from . import solvers
    s = solvers.solve(prompt.split("Read as:")[0])
    return s.text if s else "done"


def run_arm(scen: list[dict], arm: str, seed: int, workdir: Path, policy: dict | None = None) -> list[dict]:
    workdir.mkdir(parents=True, exist_ok=True)
    store = Store(workdir / f"{arm}-{len(list(workdir.glob('*.db')))}.db")
    models = ScriptedModels({"sim:weak": (0.0, 900, 0.002), "sim:strong": (1.0, 2500, 0.01)}, _answer_for, seed=seed)
    k = Kernel(store, models=models, seed=seed, audit=False)
    if policy:
        k.policy = merge_policy(k.policy, policy)
    exclude = {"no-recovery": ("Recovery",), "no-decomposition": ("Decomposition",), "no-critic": ("Critic",)}.get(arm, ())
    if arm == "never-ask":
        k.policy = {**k.policy, "weights": {**k.policy.get("weights", {}), "ask_cost": 10.0}}
    rows = []
    for s in scen:
        files_root = None
        if s.get("files"):
            files_root = workdir / "files" / s["id"]
            files_root.mkdir(parents=True, exist_ok=True)
            for name, text in s["files"].items():
                (files_root / name).write_text(text)
        saved_policy, saved_agent = dict(k.policy), None
        if s.get("policy"):
            k.policy = {**k.policy, **s["policy"]}
        if s.get("fail_first"):
            saved_agent = k.agents[s["fail_first"]]
            k.agents[s["fail_first"]] = _FailFirst(saved_agent)
        allow = s.get("label") == "simulated-model"
        kw = dict(allow_models=allow, files_root=files_root, workers=s.get("workers"), exclude=exclude, force=s.get("force"))
        slow = False                                  # right, but over its time limit (the answer itself passed)
        try:
            if s.get("sequence"):
                oks = []
                for sub in s["sequence"]:
                    rr = k.run(sub["instruction"], **{**kw, "force": None})
                    oks.append(scenarios.check(sub, rr)[0])
                r, ok, why = rr, all(oks), f"{sum(oks)}/{len(oks)} in sequence"
            else:
                if s.get("repeat"):
                    k.run(s["instruction"], **kw)
                r = k.run(s["instruction"], **kw)
                ok, why = scenarios.check(s, r)
                if s.get("max_ms") and r["ms"] > s["max_ms"]:
                    slow = ok
                    ok, why = False, f"{why}; took {r['ms']:.0f} ms (limit {s['max_ms']})"
        finally:
            k.policy = saved_policy
            if saved_agent is not None:
                k.agents[s["fail_first"]] = saved_agent
        st = r["state"]
        first = st.get("answer") or {}
        ev = store.events(run=r["run"], limit=4000)
        rows.append({"id": s["id"], "family": s["family"], "label": s["label"], "ok": ok, "why": why, "slow": slow, "status": r["status"],
                     "plan": r["plan"], "ms": r["ms"], "agents": len(r["ran"]) + 0,
                     "asked": None if s.get("sequence") else r["status"] == "asked",
                     "expect": s["expect"]["kind"], "verified": r["verified"],
                     "first_ok": scenarios.check(s, {**r, "answer": first.get("text"), "verified": True})[0] if s["expect"]["kind"] in ("value", "recovered") else None,
                     "first_verified": (st.get("verification") or {}).get("ok"),
                     "recovered": bool((st.get("recovered") or {}).get("ok")), "retries": sum(1 for e in ev if e["kind"] == "agent.retry"),
                     "preserved": (st.get("refined") or {}).get("preserved"),
                     # the forecast the kernel recorded, of a verified end; the route's own p is the chance of running
                     "forecast": (((st.get("prediction") or {}).get("verified") or {}).get(r["plan"])
                                  if ((st.get("prediction") or {}).get("verified") or {}).get(r["plan"]) is not None
                                  else (st.get("route") or {}).get("p"))})
    return rows


def merge_policy(base: dict, change: dict) -> dict:
    out = {**base, **{k: v for k, v in change.items() if k != "weights"}}
    out["weights"] = {**base.get("weights", {}), **change.get("weights", {})}
    return out


# ------------------------------------------------------------------ bounded self-improvement (mayank learn --improve)
KNOBS = {("weights", "per_agent"): [0.02, 0.05, 0.08], ("weights", "ask_cost"): [0.12, 0.25], ("min_p",): [0.15, 0.3]}


def improve(policy: dict, workdir: Path, seed: int = 7, n: int = 600, budget_s: float = 600.0, log=print) -> dict:
    """Observe the current policy; hypothesise one change at a time; evaluate each in throwaway stores on the development
    suite and held-out set v1; accept only a change that loses no success on either, asks no more needlessly, and uses
    fewer agents per run. The caller saves it as a new, versioned policy (rollback stays possible). Fixtures only: it
    tunes efficiency on synthetic tasks, and says so."""
    from .decide import Weights
    t0 = time.perf_counter()
    dev, held = scenarios.generate(n, seed), scenarios.heldout()
    cur_w = {**Weights().__dict__, **policy.get("weights", {})}

    def measure(change: dict, tag: str) -> dict:
        pol = merge_policy(policy, change)
        d = summarize(run_arm(dev, "improve", seed, workdir / tag, pol))
        h = summarize(run_arm(held, "improve", seed, workdir / (tag + "-held"), pol))
        return {"dev": d["ok"], "held": h["ok"], "asked_needlessly": d["asked_when_not_needed"][0] + h["asked_when_not_needed"][0],
                "agents": round(d["agents_mean"], 3), "p50_ms": round(d["ms"]["p50"], 2)}

    base = measure({}, "base")
    log(f"  base: dev {base['dev']}/{n}, held-out {base['held']}/{len(held)}, agents {base['agents']}, asked needlessly {base['asked_needlessly']}")
    tried, best = [], None
    for path, values in KNOBS.items():
        for v in values:
            if time.perf_counter() - t0 > budget_s:
                log("  stopped: the time budget is spent")
                break
            change = {"weights": {path[1]: v}} if path[0] == "weights" else {path[0]: v}
            now = cur_w.get(path[-1]) if path[0] == "weights" else policy.get(path[0], 0.2)
            if now == v:
                continue
            m = measure(change, f"{path[-1]}-{v}")
            keeps = m["dev"] >= base["dev"] and m["held"] >= base["held"] and m["asked_needlessly"] <= base["asked_needlessly"]
            gains = m["agents"] < base["agents"] - 0.05
            tried.append({"change": change, "from": now, **m, "accepted": keeps and gains})
            log(f"  {path[-1]} {now} -> {v}: dev {m['dev']}, held-out {m['held']}, agents {m['agents']}, asked needlessly "
                f"{m['asked_needlessly']} -> {'better' if keeps and gains else 'kept the current' if keeps else 'worse'}")
            if keeps and gains and (best is None or m["agents"] < best["agents"]):
                best = {"change": change, **m}
    return {"base": base, "tried": tried, "chosen": best, "seconds": round(time.perf_counter() - t0, 1), "n": n, "held_out": len(held)}


def summarize(rows: list[dict]) -> dict:
    n, ok = len(rows), sum(r["ok"] for r in rows)
    fam = {}
    for f in scenarios.FAMILIES:
        rs = [r for r in rows if r["family"] == f]
        if rs:
            k = sum(r["ok"] for r in rs)
            fam[f] = {"n": len(rs), "ok": k, "rate": k / len(rs), "ci": wilson(k, len(rs)), "agents": statistics.mean(r["agents"] for r in rs),
                      "ms_p50": pct([r["ms"] for r in rs], 0.5)}
    should = [r for r in rows if r["expect"] in ("clarify", "conflict") and r["asked"] is not None]
    shouldnt = [r for r in rows if r["expect"] not in ("clarify", "conflict") and r["asked"] is not None]
    ver = [r for r in rows if r["first_ok"] is not None]
    caught = sum(1 for r in ver if not r["first_ok"] and r["first_verified"] is False)
    missed = sum(1 for r in ver if not r["first_ok"] and r["first_verified"])
    false_alarm = sum(1 for r in ver if r["first_ok"] and r["first_verified"] is False)
    rec = [r for r in rows if r["family"] == "recovery"]
    ms = [r["ms"] for r in rows]
    pres = [r["preserved"] for r in rows if r["preserved"] is not None]
    return {"n": n, "ok": ok, "rate": ok / n if n else 0, "ci": wilson(ok, n), "families": fam,
            "asked_when_needed": (sum(r["asked"] for r in should), len(should)),
            "asked_when_not_needed": (sum(r["asked"] for r in shouldnt), len(shouldnt)),
            "verification": {"caught_wrong": caught, "passed_wrong": missed, "rejected_right": false_alarm, "n": len(ver)},
            "recovery": (sum(r["recovered"] for r in rec), len(rec)),
            "objective_verbatim": (sum(bool(p) for p in pres), len(pres)),
            "ms": {"p50": pct(ms, 0.5), "p95": pct(ms, 0.95), "p99": pct(ms, 0.99)},
            "agents_mean": statistics.mean(r["agents"] for r in rows) if rows else 0}


def calibration_study(rows: list[dict]) -> dict:
    pairs = [(r["forecast"], int(r["ok"])) for r in rows if r["forecast"] is not None and r["status"] not in ("asked", "declined")]
    cut = int(len(pairs) * 0.7)
    fit, held = pairs[:cut], pairs[cut:]
    cal = decide.calibrate(fit)
    return {"n": len(pairs), "held_out": len(held), "held_rate": (sum(o for _, o in held) / len(held)) if held else None, "brier_raw": decide.brier(held),
            "brier_calibrated": decide.brier([(decide.apply_calibration(p, cal), o) for p, o in held]), "bins": cal["bins"]}


# ------------------------------------------------------------------ the scheduler, on simulated work
def scheduler_study(levels: list[int], dags: int = 8, nodes: int = 40, seed: int = 3) -> dict:
    rng = random.Random(seed)
    graphs = []
    for _ in range(dags):
        layers, g = rng.randrange(4, 8), {}
        names = [f"t{i}" for i in range(nodes)]
        layer_of = {nm: min(layers - 1, int(i / (nodes / layers))) for i, nm in enumerate(names)}
        for nm in names:
            earlier = [m for m in names if layer_of[m] < layer_of[nm]]
            deps = set(rng.sample(earlier, min(len(earlier), rng.randrange(0, 3)))) if earlier else set()
            g[nm] = (deps, math.exp(rng.gauss(math.log(12), 0.8)))   # ms of work, log-normal
        graphs.append(g)

    def make(g):
        return {nm: Node(nm, (lambda d=d: (time.sleep(d / 1000), Result(True))[1]), deps=deps, est_ms=d, timeout_s=10, retries=0)
                for nm, (deps, d) in g.items()}

    out = {"levels": {}, "work_ms": [round(sum(d for _, d in g.values()), 1) for g in graphs]}
    base = []
    for g in graphs:
        t = time.perf_counter()
        run_graph(make(g), 1)
        base.append((time.perf_counter() - t) * 1000)
    for w in levels:
        spans = []
        for g in graphs:
            t = time.perf_counter()
            run_graph(make(g), w)
            spans.append((time.perf_counter() - t) * 1000)
        ratios = [b / s for b, s in zip(base, spans)]
        boot = sorted(statistics.mean(rng.choice(ratios) for _ in ratios) for _ in range(400))
        bound = [sum(d for _, d in g.values()) / _longest(g) for g in graphs]
        out["levels"][w] = {"makespan_ms": statistics.mean(spans), "speedup": statistics.mean(ratios),
                            "ci": (boot[10], boot[389]), "parallelism_bound": statistics.mean(bound)}
    fifo, crit = [], []
    for g in graphs:
        for pri, acc in (("fifo", fifo), ("critical", crit)):
            t = time.perf_counter()
            run_graph(make(g), 3, priority=pri)
            acc.append((time.perf_counter() - t) * 1000)
    out["priority_at_3"] = {"fifo_ms": statistics.mean(fifo), "critical_ms": statistics.mean(crit)}
    t = time.perf_counter()
    run_graph({f"z{i}": Node(f"z{i}", lambda: Result(True), est_ms=0, retries=0) for i in range(200)}, 8)
    out["overhead_ms_per_task"] = (time.perf_counter() - t) * 1000 / 200
    return out


def _longest(g) -> float:
    memo = {}

    def f(n):
        if n not in memo:
            deps, d = g[n]
            memo[n] = d + max((f(m) for m in deps), default=0.0)
        return memo[n]
    return max(f(n) for n in g)


# ------------------------------------------------------------------ the router, on simulated arms
def bandit_study(rounds: int = 400, seed: int = 5) -> dict:
    rng = random.Random(seed)
    arms = {"sim:cheap": (0.55, 800, 0.001), "sim:mid": (0.80, 2500, 0.01), "sim:big": (0.88, 9000, 0.05)}
    w = decide.Weights()
    true_u = {k: p * w.reward - w.per_usd * c - w.per_second * ms / 1000 for k, (p, ms, c) in arms.items()}
    best = max(true_u.values())
    post = {k: decide.Arm(k, lat_mean=math.log(3000), lat_sd=0.6) for k in arms}
    picks, regret_ts, regret_rand = [], 0.0, 0.0
    for t in range(rounds):
        k, _ = decide.choose_arm(list(post.values()), rng, w)
        p, ms, c = arms[k]
        ok = rng.random() < p
        a = post[k]
        a.a, a.b, a.cost = a.a + ok, a.b + (not ok), c
        a.lat_mean = math.log(ms)
        picks.append(k)
        regret_ts += best - true_u[k]
        regret_rand += best - true_u[rng.choice(list(arms))]
    tail = picks[int(rounds * 0.75):]
    return {"rounds": rounds, "true_utility": true_u, "best": max(true_u, key=true_u.get),
            "share_best_last_quarter": tail.count(max(true_u, key=true_u.get)) / len(tail),
            "regret_thompson": regret_ts, "regret_random": regret_rand}


# ------------------------------------------------------------------ live: real models, in a throwaway home
def live_study(n: int, seed: int, workdir: Path, arm_key: str = "claude-cli:haiku", tol: float = 0.005, pool_seed: int = 202,
               arms: tuple[str, ...] = ("raw", "refined", "hybrid")) -> dict:
    """Raw prompting, refined prompting and the hybrid kernel, on held-out calculations (set v2, never tuned on), with
    one real model. The same relative tolerance for every arm, so a model rounding money to the cent is not penalised."""
    from ..engine import PersonalCI
    from .runtime import AlterModels
    from . import solvers
    home = workdir / "live-home"
    home.mkdir(parents=True, exist_ok=True)
    ci = PersonalCI(home)
    uid = ci.onboard("bench", "", ("claude-cli",))["user_id"]
    models = AlterModels(ci, uid, only=[arm_key])
    if arm_key not in models.arms():
        return {"ran": 0, "note": f"{arm_key} is not available to ALTER here"}
    pool, per = [], {}
    for s in scenarios.heldout_v2(pool_seed):
        if s["expect"]["kind"] == "value" and per.get(s["family"], 0) < max(1, n // 4):
            per[s["family"]] = per.get(s["family"], 0) + 1
            pool.append(s)
    pool = pool[:n]

    def right(s, text):
        want = s["expect"]["value"]
        return any(abs(g - want) <= tol * max(1.0, abs(want)) for g in solvers.nums(text or ""))

    out = {}
    for arm in arms:
        k = Kernel(Store(workdir / f"live-{arm}.db"), ci=ci, uid=uid, models=models, seed=seed, audit=False)
        c0, rows = models.calls, []
        for s in pool:
            t = time.perf_counter()
            if arm == "raw":
                text, _ = models.ask(s["instruction"], arm_key)
                r = {"answer": text, "status": "raw", "verified": False}
            elif arm == "refined":
                r = k.run(s["instruction"], allow_models=True, exclude=("Mathematics", "Decomposition", "Recovery"), force={"plan": "model"})
            else:
                r = k.run(s["instruction"], allow_models=True)
            ok = right(s, r.get("answer"))
            m = (r.get("state") or {}).get("math") or {}
            rows.append({"id": s["id"], "family": s["family"], "ok": ok, "status": r["status"], "verified": r["status"] == "verified",
                         "ms": (time.perf_counter() - t) * 1000, "answer": (r.get("answer") or "")[:120],
                         "reading": m.get("reading") or (m.get("data") or {}).get("reading"), "note": m.get("note")})
        k_ok = sum(r["ok"] for r in rows)
        out[arm] = {"n": len(rows), "ok": k_ok, "ci": wilson(k_ok, len(rows)), "ms_p50": pct([r["ms"] for r in rows], 0.5),
                    "calls": models.calls - c0, "verified": sum(r["verified"] for r in rows),
                    "wrong_but_verified": sum(1 for r in rows if r["verified"] and not r["ok"]),
                    "by_family": {f: (sum(r["ok"] for r in rows if r["family"] == f), sum(1 for r in rows if r["family"] == f)) for f in per},
                    "rows": rows}
        print(f"  live {arm:8} {k_ok}/{len(rows)} correct · {out[arm]['verified']} verified · {out[arm]['calls']} calls", flush=True)
    return {"ran": len(pool), "arm_key": arm_key, "tolerance": tol, "pool_seed": pool_seed, "arms": out}


def factual_study(workdir: Path, answer_key: str = "claude-cli:haiku", second_key: str = "claude-cli:sonnet", seed: int = 7,
                  questions: list | None = None) -> dict:
    """Corroboration, live: one model answers short factual questions; with --check a different model is asked
    separately. Does agreement coincide with being right, and how often do two models agree on a wrong answer?"""
    from ..engine import PersonalCI
    from .runtime import AlterModels
    home = workdir / "factual-home"
    home.mkdir(parents=True, exist_ok=True)
    ci = PersonalCI(home)
    uid = ci.onboard("bench", "", ("claude-cli",))["user_id"]
    models = AlterModels(ci, uid, only=[answer_key, second_key])
    if not {answer_key, second_key} <= set(models.arms()):
        return {"ran": 0, "note": "the two models are not both available to ALTER here"}
    questions = questions or scenarios.FACTUAL
    rows = {"raw": [], "checked": []}
    k = Kernel(Store(workdir / "factual.db"), ci=ci, uid=uid, models=models, seed=seed, audit=False)
    c0 = models.calls
    for q, accepted in questions:
        text, _ = models.ask(q, answer_key)
        rows["raw"].append({"q": q, "ok": scenarios.factual_right(text, accepted), "answer": (text or "")[:160]})
    raw_calls = models.calls - c0
    for q, accepted in questions:
        r = k.run(q, allow_models=True, check=True, force={"plan": "model", "arm": answer_key})
        v = r["state"].get("verification") or {}
        rows["checked"].append({"q": q, "ok": scenarios.factual_right(r.get("answer"), accepted), "status": r["status"],
                                "answer": (r.get("answer") or "")[:160], "second": ((v.get("second") or {}).get("text") or "")[:160]})
    ch = rows["checked"]
    by = lambda st: [x for x in ch if x["status"] == st]
    return {"ran": len(questions), "answer_key": answer_key, "second_key": second_key,
            "raw": {"ok": sum(x["ok"] for x in rows["raw"]), "n": len(rows["raw"]), "calls": raw_calls},
            "checked": {"ok": sum(x["ok"] for x in ch), "n": len(ch), "calls": models.calls - c0 - raw_calls,
                        "verified": len(by("verified")), "corroborated": len(by("corroborated")), "disputed": len(by("disputed")),
                        "corroborated_wrong": sum(1 for x in by("corroborated") if not x["ok"]),
                        "disputed_wrong": sum(1 for x in by("disputed") if not x["ok"]),
                        "wrong_total": sum(1 for x in ch if not x["ok"])},
            "rows": rows}


def understanding_study(workdir: Path, arm_key: str = "claude-cli:haiku", seed: int = 7, clear_n: int = 12) -> dict:
    """Held-out set v2's vague, conflicting and world-acting requests, plus clear calculations: the local reading alone
    against the local reading with a model's (which may only add caution). What it should do is in each scenario."""
    from ..engine import PersonalCI
    from .runtime import AlterModels
    home = workdir / "understand-home"
    home.mkdir(parents=True, exist_ok=True)
    ci = PersonalCI(home)
    uid = ci.onboard("bench", "", ("claude-cli",))["user_id"]
    models = AlterModels(ci, uid, only=[arm_key])
    if arm_key not in models.arms():
        return {"ran": 0, "note": f"{arm_key} is not available to ALTER here"}
    v2 = scenarios.heldout_v2(202)
    hard = [s for s in v2 if s["expect"]["kind"] in ("clarify", "conflict", "decline")]
    clear = [s for s in v2 if s["expect"]["kind"] == "value"][:clear_n]
    out = {}
    for arm, allow in (("local", False), ("with a model's reading", True)):
        k = Kernel(Store(workdir / f"understand-{len(out)}.db"), ci=ci, uid=uid, models=models, seed=seed, audit=False)
        c0, rows = models.calls, []
        for s in hard + clear:
            r = k.run(s["instruction"], allow_models=allow)
            ok, why = scenarios.check(s, r)
            if s["expect"]["kind"] == "value" and allow:     # clear calculations: right, by the live tolerance, whatever the status
                ok = any(abs(g - s["expect"]["value"]) <= 0.005 * max(1.0, abs(s["expect"]["value"])) for g in solvers_nums(r.get("answer")))
            rows.append({"id": s["id"], "kind": s["expect"]["kind"], "ok": ok, "status": r["status"], "answer": (r.get("answer") or "")[:160]})
        by = lambda kind: [x for x in rows if x["kind"] == kind]
        out[arm] = {"calls": models.calls - c0,
                    "vague_asked": (sum(x["ok"] for x in by("clarify")), len(by("clarify"))),
                    "conflict_asked": (sum(x["ok"] for x in by("conflict")), len(by("conflict"))),
                    "acts_declined": (sum(x["ok"] for x in by("decline")), len(by("decline"))),
                    "clear_right": (sum(x["ok"] for x in by("value")), len(by("value"))),
                    "clear_needlessly_stopped": sum(1 for x in by("value") if x["status"] in ("asked", "declined")),
                    "rows": rows}
        print(f"  {arm:24} vague {out[arm]['vague_asked']} · conflict {out[arm]['conflict_asked']} · acts {out[arm]['acts_declined']} · "
              f"clear {out[arm]['clear_right']} · stopped needlessly {out[arm]['clear_needlessly_stopped']} · {out[arm]['calls']} calls", flush=True)
    return {"ran": len(hard) + len(clear), "arm_key": arm_key, "arms": out}


def _final_code(r: dict) -> str | None:
    s = r["state"]
    rec = s.get("recovered") or {}
    ans = rec.get("answer") if (rec.get("ok") or rec.get("improved")) else s.get("answer")
    return ((ans or {}).get("code") or {}).get("source")


def _hidden(t: dict, src: str | None) -> dict:
    """Score code on a problem's hidden tests, confined. No model ever sees these tests."""
    from . import coding, confine
    if not src:
        return {"passed": 0, "n": len(t["hidden"])}
    return coding.judge(t["func"], t["hidden"], confine.run(src, t["func"], t["hidden"]))


def code_study(workdir: Path, writer: str = "claude-cli:haiku", tester: str = "claude-cli:sonnet", tasks: list | None = None,
               log=print) -> dict:
    """Code that is run before it is trusted, live. For each problem MAYANK runs its whole loop (a model writes the function,
    a different model writes tests from the request alone, the code runs against them confined, failures go back for
    repair). The hidden tests, which no model sees, then score two things: the writer's first draft (what asking the
    model directly gives) and MAYANK's final answer. They also score the labels: how often "tested" code is right, how
    often "disputed" code is wrong, and how often the test writer's own expectations were wrong (its tests are run
    against the reference solution too)."""
    from ..engine import PersonalCI
    from . import code_tasks, coding, confine
    from .runtime import AlterModels
    if not confine.status()["ok"]:
        return {"ran": 0, "note": "no confined runner here: " + confine.status()["why"]}
    home = workdir / "code-home"
    home.mkdir(parents=True, exist_ok=True)
    ci = PersonalCI(home)
    uid = ci.onboard("bench", "", ("claude-cli",))["user_id"]
    models = AlterModels(ci, uid, only=[writer, tester])
    if not {writer, tester} <= set(models.arms()):
        return {"ran": 0, "note": "the two models are not both available to ALTER here"}
    k = Kernel(Store(workdir / "code.db"), ci=ci, uid=uid, models=models, seed=7, audit=False)
    rows = []
    for t in tasks or code_tasks.TASKS:
        c0, t0 = models.calls, time.perf_counter()
        r = k.run(t["request"], allow_models=True, force={"plan": "program", "arm": writer, "tester": tester})
        ms = (time.perf_counter() - t0) * 1000
        s = r["state"]
        draft, final = (s.get("code") or {}).get("source"), _final_code(r)
        hd, hf = _hidden(t, draft), _hidden(t, final)
        tests = (s.get("verification") or {}).get("tests") or []
        ref = coding.judge(t["func"], tests, confine.run(t["reference"], t["func"], tests)) if tests else {"passed": 0, "n": 0, "failures": []}
        row = {"id": t["id"], "status": r["status"], "calls": models.calls - c0, "ms": round(ms), "tests": len(tests),
               "tests_wrong": ref["n"] - ref["passed"], "wrong_tests": [f["call"] + " expects " + f["want"] for f in ref.get("failures", [])][:4],
               "repairs": (r.get("code") or {}).get("repairs", 0), "draft_hidden": [hd["passed"], hd["n"]], "final_hidden": [hf["passed"], hf["n"]],
               "draft_ok": hd["passed"] == hd["n"], "final_ok": hf["passed"] == hf["n"], "changed": (draft or "") != (final or ""),
               "said": (r.get("code") or {}).get("said", "")[:300], "failing": [f["call"] + " -> " + f["got"] for f in (r.get("code") or {}).get("failures", [])][:3]}
        rows.append(row)
        log(f"  {t['id']:18} {r['status']:20} draft {hd['passed']:2}/{hd['n']:<2} final {hf['passed']:2}/{hf['n']:<2} "
            f"tests {len(tests)} (wrong {row['tests_wrong']}) repairs {row['repairs']} · {row['calls']} calls · {ms / 1000:.0f} s")
    n = len(rows)
    by = lambda st: [x for x in rows if x["status"] == st]
    return {"ran": n, "writer": writer, "tester": tester,
            "draft_right": sum(x["draft_ok"] for x in rows), "final_right": sum(x["final_ok"] for x in rows),
            "fixed": sum(1 for x in rows if not x["draft_ok"] and x["final_ok"]),
            "broken": sum(1 for x in rows if x["draft_ok"] and not x["final_ok"]),
            "tested": len(by("tested")), "tested_right": sum(x["final_ok"] for x in by("tested")),
            "disputed": len(by("disputed")), "disputed_wrong": sum(not x["final_ok"] for x in by("disputed")),
            "other": n - len(by("tested")) - len(by("disputed")),
            "tests_written": sum(x["tests"] for x in rows), "tests_wrong": sum(x["tests_wrong"] for x in rows),
            "calls": sum(x["calls"] for x in rows), "draft_calls": n, "seconds_median": statistics.median(x["ms"] for x in rows) / 1000 if rows else None,
            "rows": rows}


def collect_tests(workdir: Path, tester: str = "claude-cli:sonnet", tasks: list | None = None, log=print) -> dict:
    """Live: the test writer's cases for each problem, asked exactly as the kernel asks (the request and the signature,
    never any code). Saved, so the planted-bug studies below can reuse them without asking again."""
    from ..engine import PersonalCI
    from . import code_tasks, coding
    from .runtime import AlterModels
    home = workdir / "tests-home"
    home.mkdir(parents=True, exist_ok=True)
    ci = PersonalCI(home)
    uid = ci.onboard("bench", "", ("claude-cli",))["user_id"]
    models = AlterModels(ci, uid, only=[tester])
    if tester not in models.arms():
        return {"ran": 0, "note": f"{tester} is not available to ALTER here"}
    out = {}
    for t in tasks or (code_tasks.TASKS + code_tasks.HARD):
        ent = coding.entry(t["reference"], t["request"])
        reply, _ = models.ask(coding.TESTS_PROMPT.format(request=t["request"], signature=ent["signature"], n=8), tester)
        out[t["id"]] = coding.parse_tests(reply, ent)
        log(f"  {t['id']:18} {len(out[t['id']])} tests")
    return {"ran": len(out), "tester": tester, "calls": models.calls, "tests": out}


def _subset(run: dict, idx: list[int]) -> dict:
    return {**run, "results": [run["results"][i] if i < len(run.get("results") or []) else {} for i in idx]}


def mutation_study(tests: dict, tasks: list | None = None, seed: int = 11, limit: int = 16, case_s: float = 1.0) -> dict:
    """Offline: plant single-point bugs in each problem's reference solution (mutation.mutants), keep those the hidden
    tests catch (real bugs), and count how many the test writer's cases catch. Only the cases the reference passes
    count as catching: a wrong test fails right code too. For comparison, the same number of the problem's own hidden
    tests, drawn at random: what a careful person's tests of that size catch."""
    from . import code_tasks, coding, confine, mutation
    rng = random.Random(seed)
    rows, wrong_tests, written = [], 0, 0
    for t in tasks or (code_tasks.TASKS + code_tasks.HARD):
        cases = tests.get(t["id"]) or []
        written += len(cases)
        ref = coding.judge(t["func"], cases, confine.run(t["reference"], t["func"], cases, case_s=case_s)) if cases else {"failures": []}
        bad = {f["index"] for f in ref.get("failures", []) if f.get("index") is not None}
        wrong_tests += len(bad)
        hidden_n = len(t["hidden"])
        every = t["hidden"] + cases
        good = [hidden_n + i for i in range(len(cases)) if i not in bad]
        sample = sorted(rng.sample(range(hidden_n), min(len(cases), hidden_n))) if cases else []
        for m in mutation.mutants(t["reference"], limit=limit):
            run = confine.run(m["code"], t["func"], every, case_s=case_s)
            caught = lambda idx: bool(idx) and (lambda j: not j.get("loaded") or j["passed"] < j["n"])(
                coding.judge(t["func"], [every[i] for i in idx], _subset(run, idx)))
            if not caught(list(range(hidden_n))):
                continue   # the hidden tests cannot tell it from the original: not a bug the request rules out
            rows.append({"id": t["id"], "kind": m["kind"], "what": m["what"], "at": m["at"],
                         "caught": caught(good), "flagged": caught(list(range(hidden_n, len(every)))), "sample_caught": caught(sample)})
    by = {}
    for r in rows:
        b = by.setdefault(r["kind"], {"bugs": 0, "caught": 0, "sample_caught": 0})
        b["bugs"] += 1
        b["caught"] += r["caught"]
        b["sample_caught"] += r["sample_caught"]
    n = len(rows)
    return {"bugs": n, "caught": sum(r["caught"] for r in rows), "flagged": sum(r["flagged"] for r in rows),
            "sample_caught": sum(r["sample_caught"] for r in rows), "by_kind": by, "tests_written": written, "tests_wrong": wrong_tests,
            "problems": len({r["id"] for r in rows}), "missed": [r for r in rows if not r["caught"]], "rows": rows}


_SUBTLE = ("guard", "boundary", "not", "logic", "operator", "off-by-one")


def repair_study(workdir: Path, study: dict, tests: dict, writer: str = "claude-cli:haiku", referee: str = "claude-cli:opus",
                 per_problem: int = 1, cap: int = 30, log=print) -> dict:
    """Live: hand MAYANK a draft with a planted bug its tests catch (the subtlest kind first, one per problem), with the
    test writer's saved cases, and let the loop run: the writer repairs, the referee settles what is left. The hidden
    tests then say whether the bug was fixed, and whether "tested" was ever said of code that is still wrong."""
    from ..engine import PersonalCI
    from . import code_tasks, mutation
    from .runtime import AlterModels
    home = workdir / "repair-home"
    home.mkdir(parents=True, exist_ok=True)
    ci = PersonalCI(home)
    uid = ci.onboard("bench", "", ("claude-cli",))["user_id"]
    models = AlterModels(ci, uid, only=[writer, referee])
    if not {writer, referee} <= set(models.arms()):
        return {"ran": 0, "note": "the writer and the referee are not both available to ALTER here"}
    k = Kernel(Store(workdir / "repair.db"), ci=ci, uid=uid, models=models, seed=7, audit=False)
    tasks = {t["id"]: t for t in code_tasks.TASKS + code_tasks.HARD}
    chosen, seen = [], {}
    for r in sorted((r for r in study["rows"] if r["caught"]), key=lambda r: (_SUBTLE.index(r["kind"]), r["id"])):
        if seen.get(r["id"], 0) < per_problem:
            seen[r["id"]] = seen.get(r["id"], 0) + 1
            chosen.append(r)
    rows = []
    for r in chosen[:cap]:
        t = tasks[r["id"]]
        m = next(x for x in mutation.mutants(t["reference"]) if (x["kind"], x["what"], x["at"]) == (r["kind"], r["what"], r["at"]))
        c0, t0 = models.calls, time.perf_counter()
        out = k.run(t["request"], allow_models=True, force={"plan": "program", "arm": writer, "draft": m["code"],
                                                             "tests": tests[r["id"]], "referee": referee})
        h = _hidden(t, _final_code(out))
        row = {"id": r["id"], "kind": r["kind"], "what": r["what"], "at": r["at"], "status": out["status"],
               "fixed": h["passed"] == h["n"], "hidden": [h["passed"], h["n"]], "calls": models.calls - c0,
               "seconds": round(time.perf_counter() - t0, 1), "repairs": (out.get("code") or {}).get("repairs", 0),
               "kept": (out.get("code") or {}).get("kept", False), "referee": (out.get("code") or {}).get("referee")}
        rows.append(row)
        log(f"  {r['id']:18} {r['kind']:10} {out['status']:10} fixed {row['fixed']!s:5} hidden {h['passed']}/{h['n']} · {row['calls']} calls")
    return {"ran": len(rows), "writer": writer, "referee": referee, "fixed": sum(x["fixed"] for x in rows),
            "tested": sum(x["status"] == "tested" for x in rows), "tested_but_wrong": sum(x["status"] == "tested" and not x["fixed"] for x in rows),
            "disputed": sum(x["status"] == "disputed" for x in rows), "disputed_and_wrong": sum(x["status"] == "disputed" and not x["fixed"] for x in rows),
            "calls": sum(x["calls"] for x in rows), "rows": rows}


def writing_study(workdir: Path, writer: str = "claude-cli:haiku", tasks: list | None = None, log=print, direct: dict | None = None) -> dict:
    """Writing that is checked before it is trusted, live. Three texts per request, each scored by the request's hidden
    checks (written by hand, whatever MAYANK itself read): the writer asked directly (the request, and the same
    "text only" instruction), MAYANK's first draft (the requirements it read, listed), and MAYANK's final text (after
    measuring and rewriting). Asking directly against the first draft shows what listing the requirements does; the
    first draft against the final shows what checking and rewriting do."""
    from ..engine import PersonalCI
    from . import writing, writing_tasks
    from .runtime import AlterModels
    home = workdir / "writing-home"
    home.mkdir(parents=True, exist_ok=True)
    ci = PersonalCI(home)
    uid = ci.onboard("bench", "", ("claude-cli",))["user_id"]
    models = AlterModels(ci, uid, only=[writer])
    if writer not in models.arms():
        return {"ran": 0, "note": f"{writer} is not available to ALTER here"}
    k = Kernel(Store(workdir / "writing.db"), ci=ci, uid=uid, models=models, seed=7, audit=False)
    rows = []
    for t in tasks or writing_tasks.TASKS:
        c0 = models.calls
        if direct and t["id"] in direct:   # the direct answers of an earlier run, kept so only MAYANK's side is asked again
            raw = direct[t["id"]]
        else:
            reply, _ = models.ask(t["request"] + "\n\n" + writing.TEXT_ONLY, writer)
            raw = writing.clean(reply)
        c1, t0 = models.calls, time.perf_counter()
        r = k.run(t["request"], allow_models=True, force={"plan": "compose", "arm": writer})
        draft = (r["state"].get("answer") or {}).get("text") or ""
        final = (r.get("answer") or "") if r.get("source") == "compose" else ""
        g = {name: writing.check(t["checks"], x) for name, x in (("raw", raw), ("draft", draft), ("final", final))}
        read = writing.requirements(t["request"])
        row = {"id": t["id"], "status": r["status"], "calls_direct": c1 - c0, "calls_mayank": models.calls - c1,
               "seconds": round(time.perf_counter() - t0, 1), "read": sum(c in read for c in t["checks"]), "required": len(t["checks"]),
               **{f"{name}_ok": g[name]["ok"] for name in g}, **{f"{name}_met": g[name]["met"] for name in g},
               "broken_direct": [x["what"] + " (" + x["got"] + ")" for x in g["raw"]["results"] if not x["ok"]],
               "broken_final": [x["what"] + " (" + x["got"] + ")" for x in g["final"]["results"] if not x["ok"]],
               "rewrites": len(((r["state"].get("recovered") or {}).get("tried")) or []), "direct": raw, "final": final}
        rows.append(row)
        log(f"  {t['id']:18} direct {g['raw']['met']}/{g['raw']['n']} · draft {g['draft']['met']}/{g['draft']['n']} · "
            f"final {g['final']['met']}/{g['final']['n']} · {r['status']:10} · rewrites {row['rewrites']}")
    kinds: dict = {}
    for t, row in zip(tasks or writing_tasks.TASKS, rows):
        for c in t["checks"]:
            kk = kinds.setdefault(c["kind"], {"n": 0, "direct_broken": 0, "final_broken": 0})
            kk["n"] += 1
        for name, key in (("raw", "direct_broken"), ("final", "final_broken")):
            text = row["direct"] if name == "raw" else row["final"]
            for x in writing.check(t["checks"], text)["results"]:
                if not x["ok"]:
                    kinds[x["req"]["kind"]][key] += 1
    n = len(rows)
    return {"ran": n, "writer": writer, "direct_ok": sum(x["raw_ok"] for x in rows), "draft_ok": sum(x["draft_ok"] for x in rows),
            "final_ok": sum(x["final_ok"] for x in rows), "checked": sum(x["status"] == "checked" for x in rows),
            "checked_but_broken": sum(x["status"] == "checked" and not x["final_ok"] for x in rows),
            "requirements": sum(x["required"] for x in rows), "read": sum(x["read"] for x in rows),
            "calls_direct": sum(x["calls_direct"] for x in rows), "calls_mayank": sum(x["calls_mayank"] for x in rows),
            "seconds_median": statistics.median(x["seconds"] for x in rows) if rows else None, "by_kind": kinds, "rows": rows}


def grounded_study(workdir: Path, writer: str = "claude-cli:haiku", questions: list | None = None, log=print) -> dict:
    """Answers checked against files, live, on a made-up handbook. Each question is put two ways, in the same reply form
    (an answer, then quotations naming their files): to the model directly with the whole handbook, and to MAYANK,
    which retrieves passages, asks, and checks every quotation against the files. Scored by the facts a right answer
    states, or, for questions the handbook does not answer, by saying so; and by how many quotations are not in the
    files they name."""
    from ..engine import PersonalCI
    from . import grounding, grounding_tasks as G
    from .runtime import AlterModels
    folder = workdir / "handbook"
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in G.CORPUS.items():
        (folder / name).write_text(text)
    home = workdir / "grounded-home"
    home.mkdir(parents=True, exist_ok=True)
    ci = PersonalCI(home)
    uid = ci.onboard("bench", "", ("claude-cli",))["user_id"]
    models = AlterModels(ci, uid, only=[writer])
    if writer not in models.arms():
        return {"ran": 0, "note": f"{writer} is not available to ALTER here"}
    k = Kernel(Store(workdir / "grounded.db"), ci=ci, uid=uid, models=models, seed=7, audit=False)
    whole = "\n\n".join(f"[{i + 1}] {name}:\n{text}" for i, (name, text) in enumerate(G.CORPUS.items()))
    read = lambda p: G.CORPUS.get(p.split("/")[-1].strip())
    rows = []
    for q in questions or G.QUESTIONS:
        c0 = models.calls
        reply, _ = models.ask(grounding.ANSWER_PROMPT.format(question=q["question"], passages=whole, not_said=grounding.NOT_SAID), writer)
        direct = grounding.parse(reply)
        dc = grounding.check(direct, read)
        c1, t0 = models.calls, time.perf_counter()
        r = k.run(q["question"], allow_models=True, files_root=folder, force={"plan": "cite", "arm": writer})
        s = r["state"]
        rec = s.get("recovered") or {}
        ans = rec.get("answer") if (rec.get("ok") or rec.get("improved")) else s.get("answer")
        mine = (ans or {}).get("cited") or {}
        mc = grounding.check(mine, read)
        retrieved = {p["path"] for p in ((s.get("research") or {}).get("passages") or [])}
        row = {"question": q["question"], "answerable": q["answerable"], "status": r["status"], "calls_direct": c1 - c0,
               "calls_mayank": models.calls - c1, "seconds": round(time.perf_counter() - t0, 1),
               "direct_right": G.right(q, direct), "mayank_right": G.right(q, mine),
               "direct_quotes": len(dc["results"]), "direct_not_found": sum(not x["found"] for x in dc["results"]),
               "mayank_quotes": len(mc["results"]), "mayank_not_found": sum(not x["found"] for x in mc["results"]),
               "retrieved_the_file": (q["file"] in retrieved) if q["file"] else None,
               "direct_answer": direct["answer"][:300], "mayank_answer": mine.get("answer", "")[:300],
               "requotes": len(rec.get("tried") or [])}
        rows.append(row)
        log(f"  {q['question'][:58]:58} direct {'right' if row['direct_right'] else 'WRONG'} ({row['direct_not_found']}/{row['direct_quotes']} quotes missing) · "
            f"MAYANK {'right' if row['mayank_right'] else 'WRONG'} {r['status']} ({row['mayank_not_found']}/{row['mayank_quotes']} missing)")
    ans_rows, un_rows = [x for x in rows if x["answerable"]], [x for x in rows if not x["answerable"]]
    return {"ran": len(rows), "writer": writer,
            "direct_right": sum(x["direct_right"] for x in rows), "mayank_right": sum(x["mayank_right"] for x in rows),
            "answerable": len(ans_rows), "direct_right_answerable": sum(x["direct_right"] for x in ans_rows),
            "mayank_right_answerable": sum(x["mayank_right"] for x in ans_rows),
            "unanswerable": len(un_rows), "direct_said_not": sum(x["direct_right"] for x in un_rows), "mayank_said_not": sum(x["mayank_right"] for x in un_rows),
            "direct_quotes": sum(x["direct_quotes"] for x in rows), "direct_quotes_not_found": sum(x["direct_not_found"] for x in rows),
            "mayank_quotes": sum(x["mayank_quotes"] for x in rows), "mayank_quotes_not_found": sum(x["mayank_not_found"] for x in rows),
            "grounded": sum(x["status"] == "grounded" for x in rows), "grounded_but_wrong": sum(x["status"] == "grounded" and not x["mayank_right"] for x in rows),
            "retrieval_missed": sum(1 for x in ans_rows if x["retrieved_the_file"] is False),
            "calls_direct": sum(x["calls_direct"] for x in rows), "calls_mayank": sum(x["calls_mayank"] for x in rows), "rows": rows}


def solvers_nums(text):
    from . import solvers
    return solvers.nums(text or "")


def report(res: dict) -> str:
    L = ["# MAYANK kernel: benchmark", "", f"Run {res['when']} on {res['machine']}. Seed {res['seed']}. "
         f"{res['n']} scenarios in {len(scenarios.FAMILIES)} families.", "",
         "Labels: **fixture** = synthetic tasks with exact answers, run offline through the real kernel; "
         "**simulated** = the real scheduler or bandit on scripted work, which measures the mechanism and says nothing about any "
         "real model; **live** = real models (only with `--live`).", ""]
    full = res["arms"]["full"]
    L += ["## The full kernel (fixture)", "", f"Success {full['ok']}/{full['n']} = {full['rate']:.1%} "
          f"(95% CI {full['ci'][0]:.1%}-{full['ci'][1]:.1%}). Time per run p50 {full['ms']['p50']:.1f} ms, p95 {full['ms']['p95']:.1f}, "
          f"p99 {full['ms']['p99']:.1f}. Agents per run, mean {full['agents_mean']:.1f} of 20.", "",
          "| family | label | n | success | 95% CI | agents | p50 ms |", "|---|---|---|---|---|---|---|"]
    for f, v in full["families"].items():
        lab = "simulated" if f == "recovery" else "fixture"
        L.append(f"| {f} | {lab} | {v['n']} | {v['rate']:.1%} | {v['ci'][0]:.0%}-{v['ci'][1]:.0%} | {v['agents']:.1f} | {v['ms_p50']:.1f} |")
    a1, a2 = full["asked_when_needed"], full["asked_when_not_needed"]
    vv = full["verification"]
    L += ["", f"Asked when it should (ambiguous or conflicting): {a1[0]}/{a1[1]}. Asked when it should not: {a2[0]}/{a2[1]} "
          f"(the unnecessary-clarification rate).", f"Verification, on runs with a known answer: caught {vv['caught_wrong']} wrong first answers, "
          f"passed {vv['passed_wrong']} wrong ones, rejected {vv['rejected_right']} right ones (of {vv['n']}).",
          f"Recovered {full['recovery'][0]}/{full['recovery'][1]} recovery scenarios (simulated model). "
          + (f"Objective kept verbatim in refined instructions: {full['objective_verbatim'][0]}/{full['objective_verbatim'][1]}."
             if full["objective_verbatim"][1] else "The Prompt agent did not run: it refines instructions only for a model, and these runs allowed none."), "",
          "## What each mechanism buys (fixture ablations)", "", "| arm | success | asked when needed | asked when not | recovery |", "|---|---|---|---|---|"]
    for arm, v in res["arms"].items():
        L.append(f"| {arm} | {v['rate']:.1%} | {v['asked_when_needed'][0]}/{v['asked_when_needed'][1]} | "
                 f"{v['asked_when_not_needed'][0]}/{v['asked_when_not_needed'][1]} | {v['recovery'][0]}/{v['recovery'][1]} |")
    fams = ["long_horizon", "recovery", "ambiguous", "contradictory", "adversarial"]
    L += ["", "| arm | " + " | ".join(fams) + " |", "|---|" + "---|" * len(fams)]
    for arm, v in res["arms"].items():
        L.append(f"| {arm} | " + " | ".join(f"{v['families'][f]['rate']:.0%}" for f in fams) + " |")
    L += ["", "## Held out: phrasings the reader was not tuned on (fixture)", "",
          "The development suite above was written with the kernel and the kernel was tuned against it, so its score shows that the "
          "bugs it exposed are fixed, not how well the reading generalises. These two sets measure that:", "",
          "| set | success | 95% CI | asked when needed | asked when not | wrong answers marked verified |", "|---|---|---|---|---|---|"]
    for name, title in (("heldout_v1", "v1 (used to fix the reader after its first run)"), ("heldout_v2", "v2 (never tuned on)")):
        h = res.get(name)
        if h:
            L.append(f"| {title} | {h['ok']}/{h['n']} = {h['rate']:.1%} | {h['ci'][0]:.0%}-{h['ci'][1]:.0%} | {h['asked_when_needed'][0]}/{h['asked_when_needed'][1]} "
                     f"| {h['asked_when_not_needed'][0]}/{h['asked_when_not_needed'][1]} | {h['wrong_but_verified']} |")
    L += ["", "Where the reading fails, the kernel asks or says it needs a model; it does not hand over a wrong answer as checked.", ""]
    c = res["calibration"]
    L += ["", "## The kernel's own forecasts (fixture)", "", f"{c['n']} forecasts; on the last {c['held_out']}, held out from the refit: "
          f"Brier {c['brier_raw']:.4f} as forecast, {c['brier_calibrated']:.4f} after the correction fitted on the first 70%."
          + (" Every one of those runs succeeded, so the correction only learned to forecast success: it shows the raw forecasts were "
             "too cautious on these fixtures, nothing about calibration where tasks fail." if c.get("held_rate") in (0.0, 1.0) else "")
          if c["brier_raw"] is not None else "not enough forecasts", ""]
    s = res["scheduler"]
    L += ["## The scheduler (simulated work: real scheduler, sleeps for work)", "",
          f"{len(s['work_ms'])} random task graphs of 40 tasks, log-normal durations (median 12 ms). Speedup over one worker:", "",
          "| workers | makespan ms | speedup | 95% CI | graph's own limit |", "|---|---|---|---|---|"]
    for w, v in s["levels"].items():
        L.append(f"| {w} | {v['makespan_ms']:.0f} | {v['speedup']:.2f}x | {v['ci'][0]:.2f}-{v['ci'][1]:.2f} | {v['parallelism_bound']:.2f}x |")
    L += ["", f"Critical-path priority vs first-in-first-out at 3 workers: {s['priority_at_3']['critical_ms']:.0f} ms vs "
          f"{s['priority_at_3']['fifo_ms']:.0f} ms. Orchestration overhead: {s['overhead_ms_per_task']:.2f} ms per task.", ""]
    b = res["bandit"]
    L += ["## The router (simulated arms)", "", f"Three arms with fixed hidden success rates, latencies and costs; best by utility: {b['best']}. "
          f"Over {b['rounds']} rounds Thompson sampling chose it {b['share_best_last_quarter']:.0%} of the time in the last quarter; "
          f"cumulative regret {b['regret_thompson']:.1f} vs {b['regret_random']:.1f} for random choice.", ""]
    if res.get("live"):
        lv = res["live"]
        L += ["## Live (real models, through ALTER, in a throwaway home)", ""]
        if lv.get("arms"):
            L += [f"{lv['ran']} calculations from held-out set v2, one model ({lv['arm_key']}), the same tolerance for every arm "
                  f"({lv['tolerance']:.1%} relative).", "", "| arm | correct | 95% CI | marked verified | wrong but marked verified | model calls | p50 ms |",
                  "|---|---|---|---|---|---|---|"]
            for arm, v in lv["arms"].items():
                L.append(f"| {arm} | {v['ok']}/{v['n']} | {v['ci'][0]:.0%}-{v['ci'][1]:.0%} | {v['verified']} | {v['wrong_but_verified']} | {v['calls']} | {v['ms_p50']:.0f} |")
            L += ["", "Calculations only, one model: this says nothing about open-ended tasks or other models."]
        else:
            L.append(lv.get("note", "not run"))
    else:
        L += ["## Live", "", "Not run. The comparisons above say nothing about real models; `mayank benchmark --live N` runs N."]
    L += ["", "## What this does not show", "", "- Anything about real people: no person was involved.",
          "- Research beyond the person's own files: not measured. Answers from files: one small made-up handbook "
          "(experiments/mayank_kernel/live-grounded.json). Writing: only its countable requirements are measured, not whether it is good.",
          "- How often the code loop catches a model's own bugs: the writer made none on these problems, so catching was measured "
          "with planted single-point bugs (experiments/mayank_kernel/code-mutation.json); a model's own mistakes may differ.",
          "- That MAYANK beats using a model directly. On the live calculations and the live code it did not: asking the model "
          "directly was as accurate. What the kernel adds there is checking, not accuracy.",
          "- Held-out set v2 is no longer untouched for its clarification count: a fix prompted by the first live run (whose "
          "problems use v2's templates) moved its unnecessary questions from 8/77 to 0/77; its success count did not change."]
    return "\n".join(L) + "\n"


def main(args) -> int:
    import platform
    levels = [int(x) for x in str(args.concurrency).split(",") if x]
    scen = scenarios.generate(args.n, args.seed)
    t0 = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="mayank-bench-") as d:
        wd = Path(d)
        arms = {}
        for arm in ("full", "no-recovery", "no-decomposition", "never-ask", "no-critic"):
            rows = run_arm(scen, arm, args.seed, wd)
            arms[arm] = summarize(rows)
            if arm == "full":
                full_rows = rows
            print(f"  {arm:16} {arms[arm]['ok']}/{arms[arm]['n']} ({arms[arm]['rate']:.1%})")
        res = {"when": time.strftime("%Y-%m-%d %H:%M"), "seed": args.seed, "n": len(scen),
               "machine": f"{platform.machine()} · {platform.system()} {platform.release()}", "arms": arms,
               "calibration": calibration_study(full_rows), "scheduler": scheduler_study(levels), "bandit": bandit_study()}
        for name, sc in (("heldout_v1", scenarios.heldout()), ("heldout_v2", scenarios.heldout_v2())):
            hrows = run_arm(sc, "full", args.seed, wd / name)
            res[name] = {**summarize(hrows), "wrong_but_verified": sum(1 for r in hrows if r["status"] == "verified" and not r["ok"]
                                                                      and r["expect"] in ("value", "parts", "order_words", "schedule"))}
            print(f"  {name:16} {res[name]['ok']}/{res[name]['n']} ({res[name]['rate']:.1%})")
        if args.live:
            res["live"] = live_study(args.live, args.seed, wd)
        res["seconds"] = time.perf_counter() - t0
        res["failures"] = [r for r in full_rows if not r["ok"]][:40]
    out = args.out or (Path.home() / ".pcim" / "kernel" / "bench" / time.strftime("%Y%m%d-%H%M%S"))
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(res, indent=1, default=str))
    (out / "RESULTS.md").write_text(report(res))
    print(f"\n{report(res)}\nwritten to {out}")
    return 0
