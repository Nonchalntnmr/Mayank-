"""`docs/CI_BENCHMARKS.md` says every number in it comes from a run recorded in the repository.

This holds the doc to that. Each table is read cell by cell and compared with the record it cites:
- the overhead tables with `experiments/bench/*.json`;
- the live run with `experiments/milestone1/live-run3-2026-10-24.json`;
- E1's comparisons and ablations with `experiments/e1/results/haiku/results.json`.

E1's arm tables are checked in `test_e1_docs_match_results.py`.

A shown figure matches when the recorded value rounds to it at the precision shown, so "0.9" matches
0.885. The two figures from an intermediate run whose record was not kept are named in the doc and
listed here as `UNRECORDED`. Anything else has to be in a record.
"""

import json
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs" / "CI_BENCHMARKS.md"
REPORT = ROOT / "experiments" / "e1" / "REPORT.md"
NUM = re.compile(r"[−-]?\d+(?:\.\d+)?")
UNRECORDED = "unrecorded"   # a figure the doc says comes from a run whose record was not kept
LITERAL = "literal"         # a number that is part of the wording (N=100), not a measurement


def _load(rel):
    return json.loads((ROOT / rel).read_text())


BASE = _load("experiments/bench/baseline-2026-10-26.json")
CACHE = _load("experiments/bench/after-cache-2026-10-26.json")
AFTER = _load("experiments/bench/after-2026-10-26.json")
LIVE = _load("experiments/milestone1/live-run3-2026-10-24.json")
E1 = _load("experiments/e1/results/haiku/results.json")["summary"]


def _num(s: str) -> float:
    return float(s.replace("−", "-"))


def _close(shown: str, value: float) -> bool:
    d = len(shown.split(".")[1]) if "." in shown else 0
    return abs(abs(_num(shown)) - abs(value)) <= 0.5 * 10 ** -d + 1e-9


def _cells(line):
    return [c.strip().replace("**", "").strip() for c in line.strip().strip("|").split("|")]


def _table(path: Path, header_starts: str):
    lines = path.read_text(encoding="utf-8").splitlines()
    i = next((k for k, ln in enumerate(lines) if ln.startswith(header_starts)), None)
    assert i is not None, f"{path.name}: no table whose header starts {header_starts!r}"
    rows = []
    for ln in lines[i + 2:]:
        if not ln.startswith("|"):
            break
        rows.append(_cells(ln))
    return rows


def _check(where, cell, expected, wrong):
    shown = NUM.findall(cell)
    assert len(shown) == len(expected), f"{where}: {cell!r} shows {len(shown)} numbers, expected {len(expected)}"
    for s, v in zip(shown, expected):
        if v in (UNRECORDED, LITERAL):
            continue
        if not _close(s, v):
            wrong.append(f"{where}: shows {s}, recorded {v}")


# ---- §1: CI's own overhead -------------------------------------------------------------

def _size(rec, n):
    return rec["sizes"]["3000" if n == "any" else n]


def _overhead_expected(rec, n, metric):
    if metric.startswith("8 threads"):
        return [rec["concurrency"]["turns_per_second"]], [rec["concurrency"]["threads"], rec["concurrency"]["turns_each"]]
    s = _size(rec, n)
    if metric == "select_context (p95)":
        return [s["select_context"]["median_ms"], s["select_context"]["p95_ms"]], []
    simple = {
        "select_context": s["select_context"]["median_ms"],
        "follow-up agent turn": s["agent_followup_turn"]["median_ms"],
        "first turn (new session, briefing)": s["agent_first_turn"]["median_ms"],
        "first turn": s["agent_first_turn"]["median_ms"],
        "SQL statements per follow-up turn": s["per_followup_turn"]["sql_statements"],
        "record decryptions per follow-up turn": s["per_followup_turn"]["record_decryptions"],
        "select_context peak Python memory": s["select_context_peak_kib"] / 1024,
        "one read_file tool call (governor + executor + audit)": s["tool_read_file"]["median_ms"],
        "briefing build and render (30 notes)": s["briefing_build_and_render"]["median_ms"],
    }
    assert metric in simple, f"overhead table: no record mapping for metric {metric!r}; add one"
    return [simple[metric]], [LITERAL] * len(NUM.findall(metric))


def test_the_overhead_table_is_the_bench_records():
    rows = _table(DOC, "| N | metric | before | after |")
    assert len(rows) >= 15
    wrong = []
    for n, metric, before, after in rows:
        b, _ = _overhead_expected(BASE, n, metric)
        a, _ = _overhead_expected(AFTER, n, metric)
        if "errors" in after:
            a = a + [AFTER["concurrency"]["n_errors"]]
        _check(f"N={n} {metric} · before", before, b, wrong)
        _check(f"N={n} {metric} · after", after, a, wrong)
    assert not wrong, "the overhead table disagrees with experiments/bench:\n  " + "\n  ".join(wrong)


def test_which_change_bought_what_is_the_bench_records():
    s = lambda rec, n="3000": rec["sizes"][n]  # noqa: E731
    expected = [
        # egress stage 18.4 → 4.7 ms; SQL 3019 → 25
        [s(BASE)["select_context_stages"]["egress_filter"]["median_ms"],
         s(CACHE)["select_context_stages"]["egress_filter"]["median_ms"],
         s(BASE)["per_followup_turn"]["sql_statements"], s(CACHE)["per_followup_turn"]["sql_statements"]],
        # memory stage 32.3 → 3.2 ms; decryptions 3002 → 5
        [s(BASE)["select_context_stages"]["memory_current"]["median_ms"],
         s(CACHE)["select_context_stages"]["memory_current"]["median_ms"],
         s(BASE)["per_followup_turn"]["record_decryptions"], s(CACHE)["per_followup_turn"]["record_decryptions"]],
        # select 32.2 → 17.4 ms (17.4 is the intermediate run)
        [s(CACHE)["select_context"]["median_ms"], UNRECORDED],
        # the constant ~10 ms ... (select 17.4 → 7.9 ms; N=100: 10.2 → 0.9 ms); "~10" is checked below
        [LITERAL, UNRECORDED, s(AFTER)["select_context"]["median_ms"], LITERAL, UNRECORDED,
         s(AFTER, "100")["select_context"]["median_ms"]],
    ]
    # "the constant ~10 ms": the policy stage the change removed, at every size before it
    policy = [CACHE["sizes"][n]["select_context_stages"]["policy_select"]["median_ms"] for n in ("100", "1000", "3000")]
    after_policy = [AFTER["sizes"][n]["select_context_stages"]["policy_select"]["median_ms"] for n in ("100", "1000", "3000")]
    assert all(8 <= v <= 12 for v in policy) and all(v < 1 for v in after_policy), (policy, after_policy)
    rows = _table(DOC, "| change | cause, found by profiling stages | effect at N=3000 |")
    assert len(rows) == len(expected), "the change table gained or lost a row; update this test"
    wrong = []
    for row, exp in zip(rows, expected):
        _check(row[0], row[2], exp, wrong)
    assert not wrong, "the change table disagrees with experiments/bench:\n  " + "\n  ".join(wrong)
    text = DOC.read_text(encoding="utf-8")
    assert "record was not kept" in text and "17.4" in text and "10.2" in text, "the unrecorded figures must stay named in the doc"


# ---- §2: the live run -------------------------------------------------------------------

def _step(n):
    return next(s for s in LIVE["steps"] if s.get("step") == n)


LIVE_ROWS = {  # label prefix -> (step, model, recorded cost or None)
    "first request": (4, "Opus 5.5", _step(4).get("cost_usd")),
    "resume from the briefing": (8, "Haiku 5.5", _step(8).get("cost_usd")),
    "one delegated verification": (10, "Sonnet 5.5", _step(10).get("assessment", {}).get("cost_usd")),
    "write, approve, test, approve": (14, "Haiku 5.5", _step(14).get("cost_usd")),
}


def test_the_live_table_is_the_recorded_run():
    text = DOC.read_text(encoding="utf-8")
    assert "experiments/milestone1/live-run3-2026-10-24.json" in text
    assert LIVE["passed"] == LIVE["of"] == 16
    rows = _table(DOC, "| step | model | wall time | cost |")
    wrong, seen = [], set()
    for label, model, wall, cost in rows:
        if label.startswith("the whole demonstration"):
            _check(label, wall, [LIVE["seconds"]], wrong)
            seen.add("total")
            continue
        key = next((k for k in LIVE_ROWS if label.startswith(k)), None)
        assert key, f"live table: row {label!r} maps to no recorded step"
        step, want_model, want_cost = LIVE_ROWS[key]
        seen.add(key)
        if model != want_model:
            wrong.append(f"{label}: model {model}, recorded {want_model}")
        _check(label, wall, [_step(step)["seconds"]], wrong)
        if want_cost is None:
            if cost != "—":
                wrong.append(f"{label}: cost {cost}, but the record has none")
        else:
            _check(label, cost, [want_cost], wrong)
    assert seen == set(LIVE_ROWS) | {"total"}, f"live table rows: {sorted(seen)}"
    secs = [_step(LIVE_ROWS[k][0])["seconds"] for k in LIVE_ROWS]
    ranges = list(re.finditer(r"[Mm]odel steps? took\s+(\d+)–(\d+)\s+s(?:econds)?\b", text))
    assert len(ranges) == 2, f"expected the model-step range in §1 and §2, found {len(ranges)}"
    for m in ranges:
        if (int(m[1]), int(m[2])) != (round(min(secs)), round(max(secs))):
            wrong.append(f"'{m[0]}', recorded {round(min(secs))}–{round(max(secs))}")
    assert not wrong, "the live table disagrees with the recorded run:\n  " + "\n  ".join(wrong)


# ---- §3: E1's comparisons and ablations ----------------------------------------------------

ARM_BY_WORD = [("all filtering", "C_all"), ("temporal", "C_no_temporal"), ("egress", "C_no_egress"),
               ("scoping", "C_no_scope"), ("budget", "C_unlimited")]


def _pair(arm):
    p = E1["paired"]
    rec = p.get(f"{arm} vs C") or p.get(f"C vs {arm}")
    return rec[f"{arm} only"], rec["C only"], rec["p_exact"]


def _check_ablations(path, header):
    rows = _table(path, header)
    assert len(rows) >= 4
    wrong = []
    for label, change, p in rows:
        arm = next(a for w, a in ARM_BY_WORD if w in label)
        arm_only, c_only, p_exact = _pair(arm)
        shown = NUM.findall(change)
        if not shown:
            wrong.append(f"{label}: {change!r} gives no change figure; recorded {arm_only - c_only:+d}")
        elif _num(shown[0]) != arm_only - c_only:
            wrong.append(f"{label}: change {_num(shown[0]):+g}, recorded {arm_only - c_only:+d}")
        m = re.search(r"\((\d+)–(\d+) discordant\)", change)
        if m and (int(m[1]), int(m[2])) != (arm_only, c_only):
            wrong.append(f"{label}: {m[0]}, recorded ({arm_only}–{c_only})")
        if not NUM.fullmatch(p) or not _close(p, p_exact):
            wrong.append(f"{label}: p {p!r}, recorded {p_exact}")
    assert not wrong, f"{path.name} ablations disagree with results.json:\n  " + "\n  ".join(wrong)


def test_the_ablations_are_the_recorded_pairs():
    _check_ablations(DOC, "| component removed | change vs C | p |")
    _check_ablations(REPORT, "| removed | change vs C | p |")


def _sign_test_p(a, b):
    n, k = a + b, min(a, b)
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n)


SUP = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻", "0123456789-")


def test_the_comparisons_are_the_recorded_pairs():
    rows = _table(DOC, "| comparison | result |")
    wrong = []
    for label, result in rows:
        other = label.split(" vs ")[1].strip()
        rec = E1["paired"][f"C vs {other}"]
        c_only, o_only = rec["C only"], rec[f"{other} only"]
        m = re.match(r"(\d+)–(\d+)", result)
        if (int(m[1]), int(m[2])) != (c_only, o_only):
            wrong.append(f"{label}: {m[0]}, recorded {c_only}–{o_only}")
        p = _sign_test_p(c_only, o_only)
        if (sci := re.search(r"p ≈ (\d)×10([⁰¹²³⁴⁵⁶⁷⁸⁹⁻]+)", result)):
            shown = int(sci[1]) * 10 ** int(sci[2].translate(SUP))
            if abs(p - shown) > 0.5 * 10 ** int(sci[2].translate(SUP)):
                wrong.append(f"{label}: p ≈ {shown:.0e}, exact sign test {p:.2e}")
        elif (plain := re.search(r"p = (\d\.\d+)", result)):
            if not _close(plain[1], rec["p_exact"]):
                wrong.append(f"{label}: p {plain[1]}, recorded {rec['p_exact']}")
        else:
            wrong.append(f"{label}: no p value found")
    assert not wrong, "the comparisons disagree with results.json:\n  " + "\n  ".join(wrong)


def test_every_record_the_doc_cites_exists():
    cited = sorted(set(re.findall(r"`(experiments/[^`\s]+\.(?:json|md))`", DOC.read_text(encoding="utf-8"))))
    assert cited, "the doc cites no records"
    missing = [c for c in cited if not (ROOT / c).exists()]
    assert not missing, f"the doc cites records that are not in the repository: {missing}"
