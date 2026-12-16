"""Time by plan (kernel/timings.py, `mayank timings`, `mayank status`, the agents panel): each plan's p50, p95 and p99 by
nearest rank, and the model calls and dollars it spends per verified answer, read from kernel.db's own runs."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

import pytest

from pcim.kernel import telemetry, timings
from pcim.kernel.core import Store
from pcim.kernel.runtime import Kernel

REPO = Path(__file__).resolve().parents[1]
APP = (REPO / "src" / "pcim" / "dashboard" / "mayank-app.js").read_text()
HTML = (REPO / "src" / "pcim" / "dashboard" / "mayank.html").read_text()


def add(store, plan, ms, *, status="verified", mode="do", cost=0.0, calls=0, free=0, t=None):
    """One finished run as the kernel records it: its row, its sealed body with the plan, its model.call events."""
    rid = "run_" + uuid.uuid4().hex[:12]
    store.x("INSERT INTO runs (id, t, status, mode, cls, ms, cost, ok, agents, body) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (rid, t or time.time(), status, mode, "chat", ms, cost, int(status == "verified"), 10,
             store.seal({"plan": plan, "instruction": "x"}, f"run:{rid}")))
    for i in range(calls + free):
        store.add_event(rid, "model.call", "Automation", {"arm": "a", "cached": i >= calls, "ms": 5})
        time.sleep(0.0005)   # events are told apart by their time
    return rid


@pytest.fixture
def store():
    return Store(None)


# ------------------------------------------------------------------ the arithmetic
def test_percentiles_are_nearest_rank_on_a_hundred_values():
    xs = [float(i) for i in range(1, 101)]
    assert [timings.percentile(xs, q) for q in (0.5, 0.95, 0.99)] == [50.0, 95.0, 99.0]


def test_every_percentile_is_a_time_some_run_took_never_an_interpolation():
    xs = [10.0, 20.0, 1000.0]
    for q in (0.5, 0.95, 0.99):
        assert timings.percentile(xs, q) in xs
    assert timings.percentile(xs, 0.5) == 20.0 and timings.percentile(xs, 0.95) == 1000.0


def test_one_run_is_its_own_p50_p95_and_p99_and_no_runs_are_none():
    assert [timings.percentile([42.0], q) for q in (0.5, 0.95, 0.99)] == [42.0] * 3
    assert timings.percentile([], 0.5) is None


def test_order_of_the_values_does_not_matter():
    assert timings.percentile([5.0, 1.0, 3.0, 2.0, 4.0], 0.5) == timings.percentile([1.0, 2.0, 3.0, 4.0, 5.0], 0.5) == 3.0


# ------------------------------------------------------------------ what is counted
def test_runs_are_grouped_by_the_plan_in_their_sealed_record_most_used_first(store):
    for ms in (10, 20, 30):
        add(store, "local", ms)
    add(store, "model", 9000, status="answered, unchecked")
    t = timings.plan_timings(store)
    assert [(p["plan"], p["n"]) for p in t["plans"]] == [("local", 3), ("model", 1)]
    assert t["plans"][0]["p50"] == 20.0 and t["runs"] == 4


def test_think_runs_and_runs_without_a_final_time_are_left_out(store):
    add(store, "local", 10)
    add(store, "local", 99999, mode="think")
    add(store, "local", 50000, status="interrupted")
    rid = "run_" + uuid.uuid4().hex[:12]
    store.add_run(rid, "still going", "do")                                  # running: no time yet
    t = timings.plan_timings(store)
    assert t["runs"] == 1 and t["plans"][0]["p99"] == 10.0


def test_a_failed_run_counts_its_time_and_against_the_plan(store):
    add(store, "model", 3000, calls=1)
    add(store, "model", 20000, status="failed", calls=2)
    p = timings.plan_timings(store)["plans"][0]
    assert (p["n"], p["verified"], p["calls"], p["p95"]) == (2, 1, 3, 20000.0)
    assert p["calls_per_verified"] == 3.0                                   # the failure's calls count too


def test_verified_means_the_status_not_merely_passing_checks(store):
    add(store, "decline", 100, status="declined")
    store.x("UPDATE runs SET ok=1")                                         # a declined run's checks can pass
    p = timings.plan_timings(store)["plans"][0]
    assert p["verified"] == 0 and p["calls_per_verified"] is None


def test_calls_per_verified_and_cost_per_verified(store):
    add(store, "program", 8000, calls=2, cost=0.004)
    add(store, "program", 12000, calls=2, cost=0.006)
    add(store, "program", 15000, status="disputed", calls=3, cost=0.002)
    p = timings.plan_timings(store)["plans"][0]
    assert (p["calls"], p["verified"], p["calls_per_verified"], p["cost_per_verified"]) == (7, 2, 3.5, 0.006)


def test_cached_and_deduplicated_calls_asked_no_model_and_are_not_counted(store):
    add(store, "model", 4000, calls=1, free=2)
    assert timings.plan_timings(store)["plans"][0]["calls"] == 1


def test_nothing_verified_gives_no_ratio_rather_than_a_made_up_one(store):
    add(store, "model", 9000, status="answered, unchecked", calls=1)
    p = timings.plan_timings(store)["plans"][0]
    assert p["calls_per_verified"] is None and p["cost_per_verified"] is None
    assert "none verified" in timings.lines(timings.plan_timings(store))[0]


def test_a_run_whose_record_does_not_open_is_named_not_guessed(store):
    add(store, "local", 10)
    bad = add(store, "local", 20)
    store.x("UPDATE runs SET body=? WHERE id=?", (b"\x00" * 40, bad))
    t = timings.plan_timings(store)
    assert t["unreadable"] == 1 and t["runs"] == 1 and t["plans"][0]["n"] == 1
    assert timings.lines(t)[-1] == "1 run(s) could not be opened and are not counted"


def test_only_the_latest_runs_are_read(store):
    now = time.time()
    for i in range(5):
        add(store, "local", 1000 * (i + 1), t=now - 100 + i)                 # the newest are the slowest
    t = timings.plan_timings(store, limit=2)
    assert t["runs"] == 2 and t["plans"][0]["p99"] == 5000.0 and t["plans"][0]["p50"] == 4000.0


def test_few_runs_are_flagged_and_said_so(store):
    for ms in range(5):
        add(store, "model", 1000 + ms)
    t = timings.plan_timings(store)
    assert t["plans"][0]["few"] is True and "only 5 runs: p95 and p99 are near the slowest" in timings.lines(t)[0]
    for ms in range(timings.FEW):
        add(store, "model", 2000 + ms)
    assert timings.plan_timings(store)["plans"][0]["few"] is False


def test_an_empty_store_has_no_plans(store):
    assert timings.plan_timings(store) == {"plans": [], "runs": 0, "unreadable": 0} and timings.lines(timings.plan_timings(store)) == []


def test_times_read_as_people_say_them():
    assert [timings.fmt_ms(x) for x in (None, 8, 840, 9400, 125000)] == ["–", "8 ms", "840 ms", "9.4 s", "2 min 5 s"]


# ------------------------------------------------------------------ real runs, `mayank`, the view
def test_real_local_runs_are_timed_with_no_model_calls(tmp_path, monkeypatch):
    monkeypatch.setenv("PCIM_EMBEDDER", "hashing-512")
    k = Kernel.open(tmp_path / "home")
    rs = [k.run(q) for q in ("what is 15% of 80", "what is 2 + 2", "what is 7 * 6")]
    p = {x["plan"]: x for x in timings.plan_timings(k.store)["plans"]}["local"]
    assert p["n"] == 3 and p["verified"] == 3 and p["calls"] == 0 and p["calls_per_verified"] == 0.0
    assert sorted(k.store.run(r["run"])["ms"] for r in rs)[1] == p["p50"]     # the runs' own recorded times
    telemetry.forget(tmp_path / "home")


def _mayank(home, *a):
    env = {**os.environ, "PCIM_HOME": str(home), "PCIM_EMBEDDER": "hashing-512", "MAYANK_NOTIFY": "0", "MAYANK_LINGER_S": "0",
           "PYTHONPATH": str(REPO / "src")}
    return subprocess.run([sys.executable, "-m", "pcim.kernel.cli", *a], capture_output=True, text=True, env=env, timeout=120)


def test_mayank_timings_and_status_show_each_plan(tmp_path):
    h = tmp_path / "home"
    assert "no finished runs yet" in _mayank(h, "timings").stdout
    _mayank(h, "do", "what is 15% of 80")
    _mayank(h, "do", "what is 2 + 2")
    out = _mayank(h, "timings").stdout
    assert "time by plan, over your latest 2 finished run(s)" in out and "local        2 runs · p50" in out and "verified 2/2" in out
    data = json.loads(_mayank(h, "timings", "--json").stdout)
    assert data["plans"][0]["plan"] == "local" and data["plans"][0]["n"] == 2
    assert "by plan    local        2 runs" in _mayank(h, "status").stdout


def test_the_view_gets_timings_only_for_the_owner_of_the_runs(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from pcim.api import create_app
    from pcim.engine import PersonalCI
    monkeypatch.setenv("PCIM_EMBEDDER", "hashing-512")
    monkeypatch.delenv("PCIM_MASTER_KEY", raising=False)
    h = tmp_path / "home"
    ci = PersonalCI(h, seed=0)
    ana = ci.onboard("ana", "", ("mock",))["api_token"]
    ben = ci.onboard("ben", "", ("mock",))["api_token"]
    (h / "token").write_text(ana)
    Kernel.open(h).run("what is 15% of 80")
    c = TestClient(create_app(ci))
    mine = c.get("/v1/mayank/kernel", headers={"Authorization": "Bearer " + ana}).json()
    assert mine["timings"]["plans"][0]["plan"] == "local" and mine["timings"]["runs"] == 1
    assert "timings" not in c.get("/v1/mayank/kernel", headers={"Authorization": "Bearer " + ben}).json()
    telemetry.forget(h)


def test_the_panel_shows_the_table_at_the_architects_depth_escaped_and_marks_few_runs():
    start = APP.index("function kernelTimings(")
    fn = APP[start:APP.index("\nasync function queueAct(", start)]
    assert "<td>${esc(p.plan)}</td>" in fn and 'if (!plans.length) return "";' in fn
    assert 'p.few ? \' class="few" title="few runs: p95 and p99 are near the slowest"\'' in fn
    assert 'p.calls_per_verified == null ? "none verified"' in fn
    render = APP[APP.index("function renderKernel("):APP.index("async function toggleCalibration(")]
    assert "h += kernelTimings(r);" in render and "(r.timings || {}).runs" in render
    assert "#kernel .timings tr.few td { color: var(--ink3); }" in HTML
