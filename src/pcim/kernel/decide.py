"""The mathematics the kernel decides with. Each function here is called by an agent at run time; none is
decoration.

- choose_arm: Thompson sampling over models (a contextual bandit; the context is the class of task and
  its difficulty). Each arm keeps a Beta posterior on verified success and a log-normal on latency; the
  arm whose sampled utility p * R - lambda_cost * cost - lambda_time * seconds is highest is chosen.
- simulate: Monte Carlo over a plan. A step succeeds with a probability drawn from its Beta posterior
  (with its retries), takes a log-normal time per attempt, and a stage lasts as long as its slowest step.
- utility / pareto: expected utility, and the plans no other plan beats on every objective at once.
- clarify: ask only when the value of the answer exceeds the cost of asking (ALTER's own
  value_of_information, intent.py, here finally given its inputs).
- relevance: a memory's similarity, halved every half-life of its age.
- brier / calibrate: how good the kernel's own success forecasts are, and their correction.
- coalition: the smallest set of agents worth their cost: a greedy approximation of the best subset
  (there are 2**20 of them), taking each agent's dependencies along with it.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

from ..intent import value_of_information


@dataclass(frozen=True)
class Weights:
    reward: float = 1.0            # R: what a verified success is worth
    per_usd: float = 2.0           # lambda_cost
    per_second: float = 0.01       # lambda_time
    per_risk: float = 0.5          # lambda_risk
    ask_cost: float = 0.18         # what interrupting the person costs, on the same scale
    per_agent: float = 0.03        # what activating one more agent costs (orchestration, attention, failure surface)

    @classmethod
    def of(cls, policy: dict) -> "Weights":
        w = policy.get("weights", {})
        return cls(**{k: float(w[k]) for k in cls.__dataclass_fields__ if k in w})


# ------------------------------------------------------------------ model routing
@dataclass
class Arm:
    key: str
    a: float = 1.0                  # Beta posterior on verified success
    b: float = 1.0
    lat_mean: float = math.log(2000.0)   # log ms
    lat_sd: float = 0.6
    cost: float = 0.0               # usd per call
    available: bool = True
    lat_n: int = 0                  # latencies behind lat_mean


def choose_arm(arms: list[Arm], rng: random.Random, w: Weights) -> tuple[str | None, dict]:
    scores = {}
    for arm in arms:
        if not arm.available:
            continue
        p = rng.betavariate(max(arm.a, 1e-3), max(arm.b, 1e-3))
        # Latency is drawn from the posterior of its mean (sd / sqrt(n)), not from the spread of single runs: that spread is
        # observation noise, not uncertainty about the arm, and it kept a dominated arm in play. The draw still shrinks with
        # evidence, so a bad early timing cannot lock an arm out (a fixed point estimate did, in simulation:
        # experiments/routing/MEAN_LATENCY.md). Exploration is quality uncertainty plus this shrinking term.
        sd_mean = max(arm.lat_sd, 1e-3) / math.sqrt(max(arm.lat_n, 1))
        secs = math.exp(rng.gauss(arm.lat_mean, sd_mean) + max(arm.lat_sd, 1e-3) ** 2 / 2) / 1000
        scores[arm.key] = round(p * w.reward - w.per_usd * arm.cost - w.per_second * secs, 4)
    if not scores:
        return None, {}
    return max(scores, key=scores.get), scores


# ------------------------------------------------------------------ Monte Carlo over a plan
@dataclass(frozen=True)
class StepEst:
    name: str
    a: float = 9.0                  # Beta posterior on this step succeeding
    b: float = 1.0
    lat_mean: float = math.log(50.0)
    lat_sd: float = 0.5
    cost: float = 0.0
    retries: int = 1


def simulate(stages: list[list[StepEst]], rng: random.Random, n: int = 2000, risk: float = 0.0,
             w: Weights = Weights()) -> dict:
    ok_n, times, costs, utils = 0, [], [], []
    for _ in range(n):
        ok, total_ms, cost = True, 0.0, 0.0
        for stage in stages:
            stage_ms = 0.0
            for s in stage:
                p = rng.betavariate(s.a, s.b)
                step_ms, done = 0.0, False
                for _attempt in range(s.retries + 1):
                    step_ms += math.exp(rng.gauss(s.lat_mean, s.lat_sd))
                    cost += s.cost
                    if rng.random() < p:
                        done = True
                        break
                stage_ms = max(stage_ms, step_ms)
                ok = ok and done
            total_ms += stage_ms
        ok_n += ok
        times.append(total_ms)
        costs.append(cost)
        utils.append(w.reward * ok - w.per_usd * cost - w.per_second * total_ms / 1000 - w.per_risk * risk)
    times.sort()
    mean_u = sum(utils) / n
    sd_u = math.sqrt(sum((u - mean_u) ** 2 for u in utils) / max(1, n - 1))
    return {"p": ok_n / n, "ms_p50": times[n // 2], "ms_p95": times[min(n - 1, int(0.95 * n))],
            "cost": sum(costs) / n, "eu": mean_u, "eu_se": sd_u / math.sqrt(n), "n": n}


def utility(p: float, ms: float, cost: float, risk: float, w: Weights) -> float:
    return w.reward * p - w.per_usd * cost - w.per_second * ms / 1000 - w.per_risk * risk


def pareto(options: list[dict], up: tuple[str, ...] = ("p",), down: tuple[str, ...] = ("ms", "cost", "risk")) -> list[dict]:
    """The options no other option beats on every objective (and strictly on one)."""
    def beats(x, y):
        ge = all(x[k] >= y[k] for k in up) and all(x[k] <= y[k] for k in down)
        gt = any(x[k] > y[k] for k in up) or any(x[k] < y[k] for k in down)
        return ge and gt
    return [o for o in options if not any(beats(q, o) for q in options if q is not o)]


# ------------------------------------------------------------------ asking
def clarify(probs: list[float], w: Weights, partial: float = 0.25) -> tuple[bool, float]:
    """Interpretations with these probabilities; acting on interpretation i when j was meant is worth
    `partial` (1 when i == j). Ask when the value of knowing beats the cost of asking."""
    if len(probs) < 2:
        return False, 0.0
    utilities = [[1.0 if i == j else partial for j in range(len(probs))] for i in range(len(probs))]
    voi = value_of_information(probs, utilities)
    return voi > w.ask_cost, voi


# ------------------------------------------------------------------ memory
def relevance(similarity: float, age_days: float, half_life_days: float) -> float:
    return similarity * 0.5 ** (max(age_days, 0.0) / max(half_life_days, 1e-6))


# ------------------------------------------------------------------ calibration
def brier(pairs: list[tuple[float, int]]) -> float | None:
    return sum((p - o) ** 2 for p, o in pairs) / len(pairs) if pairs else None


# A run is scored a success when it ends verified: tested, checked, grounded or computed and checked. Whether a plan can
# end that way is a property of the plan: these answer through a checker by construction, "model" answers unchecked.
CHECKED_PLANS = frozenset({"local", "parts", "program", "compose", "cite", "cached"})


def check_rate(plan: str | None, ok: int, failed: int) -> float:
    """How likely a run of this plan ends verified: the posterior mean of a Beta prior set by whether the plan has a
    checker (4:1 for those, 1:4 for an unchecked model answer, 2:2 otherwise), updated by the plan's own record."""
    a0, b0 = (4, 1) if plan in CHECKED_PLANS else (1, 4) if plan == "model" else (2, 2)
    return (a0 + ok) / (a0 + b0 + ok + failed)


def calibrate(pairs: list[tuple[float, int]], bins: int = 5) -> dict:
    """A shrinkage correction: within each band of forecasts, move toward the observed rate as the
    evidence grows. Returns the bands, so `apply_calibration` can use them."""
    edges = [i / bins for i in range(bins + 1)]
    out = []
    for lo, hi in zip(edges, edges[1:]):
        inside = [(p, o) for p, o in pairs if lo <= p < hi or (hi == 1.0 and p == 1.0)]
        if inside:
            n = len(inside)
            mean_p = sum(p for p, _ in inside) / n
            rate = sum(o for _, o in inside) / n
            out.append({"lo": lo, "hi": hi, "n": n, "mean_p": mean_p, "rate": rate})
    return {"bins": out}


def apply_calibration(p: float, cal: dict | None, k: float = 8.0) -> float:
    if not cal:
        return p
    for b in cal.get("bins", []):
        if b["lo"] <= p < b["hi"] or (b["hi"] == 1.0 and p == 1.0):
            w = b["n"] / (b["n"] + k)
            return min(0.99, max(0.01, p + w * (b["rate"] - b["mean_p"])))
    return p


# ------------------------------------------------------------------ the coalition
@dataclass
class Choice:
    selected: list[str]
    trace: list[dict] = field(default_factory=list)


def coalition(specs: dict, value: dict[str, float], cost: dict[str, float], required: set[str],
              produced: set[str]) -> Choice:
    """Greedy, with dependency closure. Start from the required agents and whatever they need; then add,
    one at a time, the agent whose net value (its value minus the cost of it and of anything it pulls in)
    is largest, while that is positive. `produced`: state the run already has (the instruction)."""
    def closure(names: set[str]) -> set[str]:
        out, todo = set(names), list(names)
        while todo:
            n = todo.pop()
            for key in specs[n].needs:
                if key in produced:
                    continue
                makers = [m for m in specs if key in specs[m].gives]
                if makers and not any(m in out for m in makers):
                    m = min(makers, key=lambda m: cost.get(m, 0.0))
                    out.add(m)
                    todo.append(m)
        return out

    chosen = closure(set(required))
    trace = [{"step": "required", "agents": sorted(chosen)}]
    while True:
        best, best_net, best_add = None, 0.0, set()
        for name in specs:
            if name in chosen:
                continue
            add = closure(chosen | {name}) - chosen
            net = value.get(name, 0.0) - sum(cost.get(m, 0.0) for m in add) + sum(value.get(m, 0.0) for m in add if m != name)
            if net > best_net + 1e-12:
                best, best_net, best_add = name, net, add
        if best is None:
            break
        chosen |= best_add
        trace.append({"step": "add", "agent": best, "with": sorted(best_add - {best}), "net": round(best_net, 4)})
    return Choice(sorted(chosen, key=lambda n: specs[n].number), trace)
