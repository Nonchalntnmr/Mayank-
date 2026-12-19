"""MAYANK forecasts what it is scored on. A run counts as a success when it ends verified (tested, checked, grounded,
or computed and checked), so the forecast is the chance of that: the plan's own record of ending verified, a Beta
posterior whose prior is set by whether the plan has a checker. It was the chance that the plan's steps would run,
about 0.88 for an unchecked model answer that, unverified, was then scored a failure. Routing still weighs the chance
of running, unchanged. Throwaway homes only."""
from __future__ import annotations

import sqlite3

from pcim.kernel import decide
from pcim.kernel.core import Store
from pcim.kernel.runtime import Kernel
from pcim.sovereignty.crypto import KeyRing


def test_a_plan_with_a_checker_starts_trusted_and_an_unchecked_answer_does_not():
    assert decide.check_rate("local", 0, 0) == 0.8 and decide.check_rate("program", 0, 0) == 0.8
    assert decide.check_rate("model", 0, 0) == 0.2 and decide.check_rate("whatif", 0, 0) == 0.5
    assert decide.check_rate("model", 0, 5) == 0.1                  # its record moves it
    assert decide.check_rate("model", 9, 1) > decide.check_rate("model", 0, 0)
    assert decide.check_rate("local", 0, 6) < 0.4                   # a checked plan that keeps failing is not trusted


def test_the_forecast_follows_each_plans_record_in_a_real_kernel(tmp_path, monkeypatch):
    monkeypatch.setenv("PCIM_EMBEDDER", "hashing-512")
    k = Kernel.open(tmp_path / "home", use_alter=False)              # no models: an open question cannot be answered
    for q in ("explain why the sky is blue", "summarize the history of Rome", "describe a sunset",
              "what is 15% of 80", "what is 2 + 2", "what is 7 * 6"):
        k.run(q)
    rows = k.store.x("SELECT plan, p, outcome FROM forecasts ORDER BY t")
    model = [p for plan, p, _ in rows if plan == "model"]
    local = [p for plan, p, _ in rows if plan == "local"]
    assert len(model) == 3 and len(local) == 3
    assert model[0] <= 0.2 and model == sorted(model, reverse=True)  # each unverified end lowers the next forecast
    assert local[0] >= 0.8 and local == sorted(local)                # each verified end raises it
    assert k.store.plan_records() == {"model": (0, 3), "local": (3, 0)}


def test_routing_still_weighs_the_chance_of_running(tmp_path, monkeypatch):
    """A record of failures changes what is forecast, never which plan is chosen."""
    monkeypatch.setenv("PCIM_EMBEDDER", "hashing-512")
    k = Kernel.open(tmp_path / "home", use_alter=False)
    for i in range(6):                                               # the local plan's record, made to look bad
        k.store.add_forecast(f"old{i}", "math", 0.9, plan="local")
        k.store.settle_forecast(f"old{i}", False)
    r = k.run("what is 15% of 80")
    assert r["plan"] == "local" and r["status"] == "verified"
    assert k.store.x("SELECT p FROM forecasts WHERE plan='local' ORDER BY t DESC LIMIT 1")[0][0] < 0.4


def test_replaying_the_failure_it_had_shows_the_difference():
    """Mirrors what was seen: unchecked model answers forecast at about 0.88 and scored failures, with two that
    verified. Forecast from each plan's record so far, the same sequence scores far better."""
    seq = [("local", 0.5, 1), ("model", 0.88, 0), ("model", 0.88, 0), ("cite", 0.94, 1),
           ("model", 0.88, 0), ("model", 0.88, 0), ("model", 0.86, 0), ("model", 0.89, 0)]
    rec, old, new = {}, [], []
    for plan, p, o in seq:
        ok, no = rec.get(plan, (0, 0))
        new.append((decide.check_rate(plan, ok, no), o))
        old.append((p, o))
        rec[plan] = (ok + o, no + 1 - o)
    assert decide.brier(old) > 0.55 and decide.brier(new) < 0.05


def test_a_kernel_db_from_before_gains_the_plan_column_and_its_plans(tmp_path):
    db = tmp_path / "kernel.db"
    ring = KeyRing.ephemeral()
    old = Store(db, ring)                                            # the current schema, then made old
    old.add_run("run_a", "what is 2 + 2", "auto")
    old.finish_run("run_a", status="verified", ok=True, cls="math", ms=5, cost=0, agents=9, body={"plan": "local"})
    old.db.execute("DROP TABLE forecasts")
    old.db.execute("CREATE TABLE forecasts (run TEXT PRIMARY KEY, t REAL, cls TEXT, p REAL, outcome INTEGER)")
    old.db.execute("INSERT INTO forecasts VALUES ('run_a', 1, 'math', 0.5, 1), ('run_gone', 2, 'math', 0.5, 0)")
    old.db.close()
    s = Store(db, ring)
    assert {r[1] for r in s.db.execute("PRAGMA table_info(forecasts)")} >= {"plan"}
    assert dict(s.x("SELECT run, plan FROM forecasts")) == {"run_a": "local", "run_gone": ""}   # "": looked for once
    assert s.plan_records() == {"local": (1, 0)}
    s.db.close()
    con = sqlite3.connect(db)
    assert con.execute("SELECT COUNT(*) FROM forecasts").fetchone()[0] == 2
    con.close()


# ---------------------------------------------------------------- the refit is fitted to the raw forecast (08_bayes.md P3)
class _Store:
    def __init__(self):
        self.pairs, self.pol = [], None

    def raw_forecasts(self):
        return list(self.pairs)

    def save_policy(self, pol, note, activate=True):
        self.pol = pol
        return 1


def _brier_after_refits(seed, bias, store_raw=True, T=600):
    import numpy as np

    from pcim.kernel.agents import optimize
    rng, st, policy, cal, b = np.random.default_rng(seed), _Store(), {}, None, []
    for t in range(T):
        raw = float(rng.choice([0.35, 0.5, 0.65, 0.8, 0.9]))
        p = decide.apply_calibration(raw, cal)
        y = int(rng.random() < max(0.02, min(0.98, raw - bias)))
        b.append((p - y) ** 2)
        st.pairs.append((raw, y))
        if (t + 1) % 20 == 0 and optimize(st, policy).get("applied"):
            policy = st.pol
            cal = policy["calibration"]
    return float(np.mean(b[-300:]))


def test_refit_on_raw_forecasts_gets_within_005_of_the_floor():
    """Simulation (seeds 0-39): raw forecasts overconfident by 0.30. Floor = Brier of the true probability, 0.1849."""
    import numpy as np
    got = float(np.mean([_brier_after_refits(s, 0.30) for s in range(40)]))
    assert got <= 0.1849 + 0.005, got


def test_the_store_keeps_the_raw_forecast_beside_the_published_one(tmp_path):
    k = Kernel.open(tmp_path / "home", use_alter=False)
    k.store.add_forecast("r1", "math", 0.7, plan="local", raw=0.9)
    k.store.add_forecast("r2", "math", 0.6, plan="local")
    k.store.settle_forecast("r1", True)
    k.store.settle_forecast("r2", False)
    assert k.store.raw_forecasts() == [(0.9, 1), (0.6, 0)] and k.store.forecasts() == [(0.7, 1), (0.6, 0)]
