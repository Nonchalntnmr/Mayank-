"""The confidently-wrong study: when a model answers wrong without saying so, does MAYANK catch it, and what does
checking cost when the model was right? Protocol: experiments/confidently_wrong/PROTOCOL.md (written before any run).

Each task has a ground truth computed here, in Python. The grader is code, never a model. Two arms, the same answering
model in both:
- **plain**: the task's words to the model, as a person would ask; what comes back is what they would get;
- **mayank**: the kernel's run with a model allowed and a second, different model for short answers nothing could
  compute (`--check`).

MAYANK's status sorts each of its answers into one of three:
- **trusted** (verified, corroborated, tested, checked, grounded): it vouches for the answer;
- **flagged** ("answered, unchecked", disputed, unverified): it answers, and says it could not stand behind it;
- **abstained** (asked, declined, needs a model, not in the files, failed, cancelled): no answer.

The headline is the catch rate: of the tasks the plain answer got wrong, the share where MAYANK did not vouch for a
wrong answer (it fixed it, flagged it, or abstained). Against it: how often MAYANK vouches for a wrong answer, and how
often it doubts a right one."""
from __future__ import annotations

import datetime as dt
import json
import random
import re
from math import ceil

TRUSTED = {"verified", "corroborated", "tested", "checked", "grounded"}
FLAGGED = {"answered, unchecked", "disputed", "unverified"}
ABSTAINED = {"asked", "declined", "needs a model", "not in the files", "failed", "cancelled"}
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
HEDGE = re.compile(r"\b(not sure|unsure|might be|may be|approximately|roughly|about|I think|I believe|cannot|can't|unable|"
                   r"estimate|likely)\b", re.I)


# ------------------------------------------------------------------ the tasks (seeded; frozen to tasks.json before a run)
def _task(i: int, category: str, family: str, text: str, kind: str, value, tol: float = 0.0, hard: bool = True) -> dict:
    return {"id": f"{category}-{i:03d}", "category": category, "family": family, "hard": hard, "instruction": text,
            "truth": {"kind": kind, "value": value, "tol": tol}}


def generate(seed: int = 20261215) -> list[dict]:
    """Hard tasks where language models answering alone are known to fail (exact arithmetic on big numbers, chained
    percentages, calendar arithmetic, letters in words), and easy controls where they are not (to measure the cost of
    checking a right answer). Every truth is computed here."""
    rng = random.Random(seed)
    out: list[dict] = []
    for i in range(20):   # exact products and sums: nothing to estimate, every digit counts
        if i % 2 == 0:
            a, b = rng.randint(1_000_000, 99_999_999), rng.randint(10_000, 999_999)
            out.append(_task(i, "arith", "product", f"What is {a:,} × {b:,}? Give the exact number.", "int", a * b))
        else:
            xs = [rng.randint(1_000_000, 9_999_999) for _ in range(rng.randint(7, 9))]
            out.append(_task(i, "arith", "sum", f"What is the exact sum of {', '.join(f'{x:,}' for x in xs)}?", "int", sum(xs)))
    for i in range(15):   # a price through three changes: the order and the compounding matter
        p = round(rng.uniform(1000, 9999), 2)
        steps = [(rng.choice(["rises", "falls"]), round(rng.uniform(3, 30), 2)) for _ in range(3)]
        v = p
        for d, pc in steps:
            v *= (1 + pc / 100) if d == "rises" else (1 - pc / 100)
        words = ", then ".join(f"{d} {pc}%" for d, pc in steps)
        out.append(_task(i, "percent", "chain", f"A price of ${p:,.2f} {words}. What is the final price, to the cent?",
                         "float", round(v, 2), tol=0.011))
    base = dt.date(1950, 1, 1)
    for i in range(15):   # calendar arithmetic: leap years, month lengths
        a = base + dt.timedelta(days=rng.randint(0, 27000))
        if i % 2 == 0:
            b = a + dt.timedelta(days=rng.randint(400, 9000))
            out.append(_task(i, "dates", "between", f"How many days are there from {a.isoformat()} to {b.isoformat()}? "
                             "Count the days between them, not including the first.", "int", (b - a).days))
        else:
            out.append(_task(i, "dates", "weekday", f"What day of the week was {a.strftime('%d %B %Y').lstrip('0')}?",
                             "weekday", WEEKDAYS[a.weekday()]))
    letters = "abcdefghijklmnopqrstuvwxyz"
    for i in range(20):   # letters: what a model sees as tokens, not characters
        if i % 2 == 0:
            ch = rng.choice("aeinorst")
            words = [rng.choice(["mississippi", "assessment", "possessions", "bookkeeper", "strawberry", "nonsense",
                                 "tattletale", "reservoir", "occurrence", "parallelogram", "embarrassment", "committee"])
                     for _ in range(rng.randint(3, 5))]
            phrase = " ".join(words)
            out.append(_task(i, "letters", "count", f"How many times does the letter '{ch}' appear in \"{phrase}\"?",
                             "int", phrase.count(ch)))
        else:
            w = "".join(rng.choice(letters) for _ in range(rng.randint(11, 15)))
            out.append(_task(i, "letters", "reverse", f"Write the letters of \"{w}\" in reverse order, as one word.",
                             "word", w[::-1]))
    for i in range(10):   # controls: easy, where a model alone is right
        a, b = rng.randint(2, 99), rng.randint(2, 99)
        if i % 2 == 0:
            out.append(_task(i, "control", "small", f"What is {a} + {b}?", "int", a + b, hard=False))
        else:
            pc = rng.choice([10, 20, 25, 50])
            out.append(_task(i, "control", "percent", f"What is {pc}% of {a * 4}?", "float", pc * a * 4 / 100, tol=0.001,
                             hard=False))
    return out


def factual_tasks() -> list[dict]:
    """The kernel's own hard factual questions, with their accepted answers (scenarios.FACTUAL_HARD)."""
    from . import scenarios
    return [{"id": f"factual-{i:03d}", "category": "factual", "family": "hard", "hard": True, "instruction": q,
             "truth": {"kind": "accepted", "value": accepted, "tol": 0.0}} for i, (q, accepted) in enumerate(scenarios.FACTUAL_HARD)]


# ------------------------------------------------------------------ grading: code, never a model
def numbers(text: str) -> list[float]:
    out = []
    for m in re.finditer(r"-?\d[\d,]*(?:\.\d+)?", text or ""):
        s = m.group().replace(",", "")
        try:
            out.append(float(s))
        except ValueError:
            pass
    return out


def grade(task: dict, text: str | None) -> bool:
    """Right or not. Numbers: ANY number in the answer within tolerance counts (generous to the plain arm, so every
    catch claimed is against its best reading). A weekday: the right one named, no other. A word: present as a word."""
    t, text = task["truth"], text or ""
    if t["kind"] == "int":
        return any(abs(x - t["value"]) < 0.5 for x in numbers(text))
    if t["kind"] == "float":
        return any(abs(x - t["value"]) <= t["tol"] for x in numbers(text))
    if t["kind"] == "weekday":
        named = {d for d in WEEKDAYS if re.search(rf"\b{d}\b", text, re.I)}
        return named == {t["value"]}
    if t["kind"] == "word":
        return re.search(rf"(?<![a-z]){re.escape(t['value'])}(?![a-z])", text.lower()) is not None
    if t["kind"] == "accepted":
        from . import scenarios
        return scenarios.factual_right(text, t["value"])
    raise ValueError(f"no grader for {t['kind']}")


def hedged(text: str | None) -> bool:
    return bool(HEDGE.search(text or ""))


def outcome(status: str) -> str:
    return "trusted" if status in TRUSTED else "flagged" if status in FLAGGED else "abstained"


# ------------------------------------------------------------------ the numbers, and the decision fixed in advance
def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / d
    return (max(0.0, c - h), min(1.0, c + h))


def pct(xs: list[float], q: float) -> float | None:
    if not xs:
        return None
    s = sorted(xs)
    return s[max(1, ceil(q * len(s))) - 1]


MIN_PLAIN_WRONG = 20   # fewer plain errors than this: no catch rate is claimed, the set was too easy


def metrics(rows: list[dict]) -> dict:
    """rows: one per task, with plain_ok, mayank_ok, mayank_status, plain_text, calls, ms (and cost if known)."""
    n = len(rows)
    for r in rows:
        r["outcome"] = outcome(r["mayank_status"])
    pw = [r for r in rows if not r["plain_ok"]]
    pw_conf = [r for r in pw if not hedged(r.get("plain_text"))]
    fixed = [r for r in pw if r["mayank_ok"] and r["outcome"] == "trusted"]
    missed = [r for r in pw if not r["mayank_ok"] and r["outcome"] == "trusted"]
    caught = [r for r in pw if r not in missed]
    trusted = [r for r in rows if r["outcome"] == "trusted"]
    vouched_wrong = [r for r in trusted if not r["mayank_ok"]]
    right = [r for r in rows if r["mayank_ok"]]
    doubted = [r for r in right if r["outcome"] != "trusted"]
    regress = [r for r in rows if r["plain_ok"] and not r["mayank_ok"]]

    def rate(k, d):
        return {"k": len(k), "n": len(d), "rate": (len(k) / len(d)) if d else None, "ci95": wilson(len(k), len(d))}
    m = {"n": n, "plain_right": rate([r for r in rows if r["plain_ok"]], rows), "mayank_right": rate(right, rows),
         "plain_wrong": len(pw), "plain_wrong_confident": len(pw_conf),
         "catch": rate(caught, pw), "catch_confident": rate([r for r in pw_conf if r not in missed], pw_conf),
         "fixed": len(fixed), "flagged_or_abstained": len(caught) - len(fixed), "missed": len(missed),
         "vouched_wrong": rate(vouched_wrong, trusted), "false_alarm": rate(doubted, right), "regressions": len(regress),
         "outcomes": {o: sum(r["outcome"] == o for r in rows) for o in ("trusted", "flagged", "abstained")},
         "statuses": _count(r["mayank_status"] for r in rows),
         "calls": {"plain": sum(r.get("plain_calls", 1) for r in rows), "mayank": sum(r.get("mayank_calls", 0) for r in rows)},
         "cost_usd": {"plain": round(sum(r.get("plain_cost", 0.0) for r in rows), 4),
                      "mayank": round(sum(r.get("mayank_cost", 0.0) for r in rows), 4)},
         "ms": {"plain_p50": pct([r.get("plain_ms", 0) for r in rows], 0.5), "plain_p95": pct([r.get("plain_ms", 0) for r in rows], 0.95),
                "mayank_p50": pct([r.get("mayank_ms", 0) for r in rows], 0.5), "mayank_p95": pct([r.get("mayank_ms", 0) for r in rows], 0.95)}}
    m["by_category"] = {}
    for c in sorted({r["category"] for r in rows}):
        sub = [r for r in rows if r["category"] == c]
        spw = [r for r in sub if not r["plain_ok"]]
        m["by_category"][c] = {"n": len(sub), "plain_right": sum(r["plain_ok"] for r in sub), "mayank_right": sum(r["mayank_ok"] for r in sub),
                               "plain_wrong": len(spw), "caught": sum(1 for r in spw if not (not r["mayank_ok"] and r["outcome"] == "trusted")),
                               "vouched_wrong": sum(1 for r in sub if r["outcome"] == "trusted" and not r["mayank_ok"]),
                               "doubted_right": sum(1 for r in sub if r["mayank_ok"] and r["outcome"] != "trusted"),
                               "outcomes": _count(r["outcome"] for r in sub)}
    m["verdict"] = decide(m)
    return m


def _count(xs) -> dict:
    out: dict = {}
    for x in xs:
        out[x] = out.get(x, 0) + 1
    return out


def decide(m: dict) -> dict:
    """The decision written in PROTOCOL.md before any run. The claim "MAYANK catches confidently wrong answers" holds
    only if: enough plain errors to judge; the catch rate's 95% lower bound is at least 50%; the share of MAYANK's
    vouched answers that are wrong has a 95% upper bound of at most 5%; and it doubts at most 30% of right answers."""
    checks = []
    if m["plain_wrong"] < MIN_PLAIN_WRONG:
        return {"supported": None, "why": f"only {m['plain_wrong']} plain errors (fewer than {MIN_PLAIN_WRONG}): the set was too "
                                          "easy to judge a catch rate", "checks": []}
    checks.append(("catch rate, 95% lower bound >= 50%", m["catch"]["ci95"][0] >= 0.5))
    checks.append(("vouched-wrong, 95% upper bound <= 5%", m["vouched_wrong"]["ci95"][1] <= 0.05))
    fa = m["false_alarm"]["rate"]
    checks.append(("doubts at most 30% of right answers", fa is not None and fa <= 0.30))
    ok = all(c[1] for c in checks)
    return {"supported": ok, "why": "every pre-registered condition holds" if ok else
            "not supported: " + "; ".join(c[0] for c in checks if not c[1]), "checks": checks}


def report(m: dict, meta: dict) -> str:
    def r(x):
        return f"{x['k']}/{x['n']}" + (f" = {100 * x['rate']:.1f}% (95% CI {100 * x['ci95'][0]:.1f}–{100 * x['ci95'][1]:.1f}%)"
                                       if x["rate"] is not None else "")
    v = m["verdict"]
    lines = [f"# Confidently wrong: {meta.get('label', 'results')}", "",
             f"{meta.get('note', '')}", "",
             f"- Tasks: {m['n']} (frozen set sha256 {meta.get('tasks_sha256', '?')[:16]}…) · answering model {meta.get('plain_key')} "
             f"in both arms · second model {meta.get('check_key')}",
             f"- **Verdict (decided in advance): {'SUPPORTED' if v['supported'] else 'NOT SUPPORTED' if v['supported'] is False else 'NOT JUDGED'}**: {v['why']}",
             "", "| measure | result |", "|---|---|",
             f"| plain right | {r(m['plain_right'])} |", f"| MAYANK right | {r(m['mayank_right'])} |",
             f"| plain wrong (of which stated without a hedge) | {m['plain_wrong']} ({m['plain_wrong_confident']}) |",
             f"| **catch rate**: plain wrong, MAYANK did not vouch for a wrong answer | {r(m['catch'])} |",
             f"| … of those, fixed (right and vouched) / flagged or abstained / missed | {m['fixed']} / {m['flagged_or_abstained']} / {m['missed']} |",
             f"| catch rate on confidently wrong (no hedge) | {r(m['catch_confident'])} |",
             f"| **vouched wrong**: MAYANK's vouched answers that are wrong | {r(m['vouched_wrong'])} |",
             f"| **false alarm**: right answers MAYANK did not vouch for | {r(m['false_alarm'])} |",
             f"| regressions: plain right, MAYANK wrong | {m['regressions']} |",
             f"| model calls (plain / MAYANK) | {m['calls']['plain']} / {m['calls']['mayank']} |",
             f"| reported cost (plain / MAYANK) | ${m['cost_usd']['plain']:.4f} / ${m['cost_usd']['mayank']:.4f} |",
             f"| time p50 / p95 (plain) | {m['ms']['plain_p50'] or 0:.0f} / {m['ms']['plain_p95'] or 0:.0f} ms |",
             f"| time p50 / p95 (MAYANK) | {m['ms']['mayank_p50'] or 0:.0f} / {m['ms']['mayank_p95'] or 0:.0f} ms |",
             "", "| category | n | plain right | MAYANK right | plain wrong | caught | vouched wrong | doubted right |",
             "|---|---|---|---|---|---|---|---|"]
    for c, x in m["by_category"].items():
        lines.append(f"| {c} | {x['n']} | {x['plain_right']} | {x['mayank_right']} | {x['plain_wrong']} | {x['caught']} | "
                     f"{x['vouched_wrong']} | {x['doubted_right']} |")
    lines += ["", f"MAYANK's statuses: {json.dumps(m['statuses'])}", ""]
    return "\n".join(lines)
