"""Third Eye's operations (thirdeye_ops.py) on a freshly seeded demonstration home. Every number is checked against the
data: the stated confidences and evidence the seeder recorded, put through beliefs.py's own functions here, and each
what-if against the real change made afterwards. Reading saves nothing; execute runs only with its plan's token, never
while Stop-all is on, and its states come from the kernel's run records."""
import sqlite3
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from pcim import beliefs, challenge, mayank
from pcim import thirdeye_ops as T
from pcim.api import create_app
from pcim.engine import PersonalCI
from pcim.exchange import ClaimLedger
from pcim.governor import Governor
from pcim.kernel.agents import AGENT_TYPES
from pcim.tasks import TaskQueue
from pcim.workspace import Workspace

REPO = Path(__file__).resolve().parents[1]
own, BF = beliefs.own, beliefs.BF


def _seed(path):
    sys.path.insert(0, str(REPO / "scripts"))
    from mayank_demo import open_home, seed
    mayank._fields.clear()
    home, ci = open_home(path, fresh=True)
    info = seed(home, ci)
    ws = Workspace(ci)
    ledger = ClaimLedger(ws)
    kw = {"ws": ws, "queue": TaskQueue(ws, Governor(ws), claims=ledger), "ledger": ledger}
    recs = challenge.records(ci, info["uid"])
    by = lambda words: next(r["id"] for r in recs if words in r["claim"])  # noqa: E731
    ids = {"H0": recs[0]["id"], "rev": next(r["id"] for r in recs if r.get("revises")),
           "web0": by("New trees will cool a block"), "web1": by("4 C afternoon gap"), "web3": by("Each 10 points"),
           "web6": by("Doubling canopy"), "web10": by("My thesis chapter"), "policy": by("200 street trees"),
           "pca": by("Eigen-decomposition"), "debate": mayank.debates(ci, info["uid"])[0]["id"]}
    ids["a0"], ids["a1"], ids["a2"] = (f"{ids['H0']}/a{k}" for k in range(3))
    return {"home": home, "ci": ci, "uid": info["uid"], "kw": kw, "ws": ws, "ids": ids, "research": info["research"]}


@pytest.fixture(autouse=True)
def _one_home_at_a_time():
    """Every seeded home's user is "demo", and mayank caches a field per user id: never read one home's field for
    another's."""
    mayank._fields.clear()
    yield
    mayank._fields.clear()


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    """One seeded home for the operations that only read."""
    return _seed(tmp_path_factory.mktemp("thirdeye") / "home")


@pytest.fixture
def fresh(tmp_path):
    """A seeded home of its own, for tests that change something."""
    return _seed(tmp_path / "home")


def _p(d, bid):
    return beliefs._values(beliefs._load(d["ci"], d["uid"]))[bid][1]


# the demo's numbers, from what mayank_demo.py states (seed_beliefs), by beliefs.py's own rule
P_A0 = own(0.6, [("supports", "slight")])                                     # canopy is the cause: 60%, slight support
P_A1 = 0.35                                                                   # shade and night cooling alike: 35%, nothing
OWN_H0 = own(0.75, [("contradicts", "moderate"), ("supports", "moderate")])  # accepted counterexample, your support
P_H0 = OWN_H0 * P_A0 * P_A1


def test_the_demo_numbers_are_what_the_seeder_stated(demo):
    i = demo["ids"]
    assert _p(demo, i["a0"]) == pytest.approx(P_A0) and P_A0 == pytest.approx(0.692308, abs=1e-6)
    assert _p(demo, i["H0"]) == pytest.approx(P_H0) and P_H0 == pytest.approx(0.181731, abs=1e-6)


def test_invalidators_of_a_hypothesis_are_ranked_by_what_each_would_take(demo):
    i = demo["ids"]
    r = T.invalidators(demo["ci"], demo["uid"], i["H0"], **demo["kw"])
    assert r["saved"] is False and r["resolution"] == {"by": "id", "id": i["H0"], "about": True, "matched": i["H0"]}
    assert r["subject"]["p"] == pytest.approx(P_H0, abs=1e-6) and r["subject"]["own"] == pytest.approx(0.75)
    items = {it["key"]: it for it in r["items"]}
    # a weak link: the assumption at 35% with no evidence costs H0 P(H0 | it held) - P(H0)
    weak = items[f"weak link:{i['a1']}"]
    assert weak["flags"] == {"low": True, "no_evidence": True, "unrated": False, "in_arithmetic": True}
    assert weak["strength"] == pytest.approx(OWN_H0 * P_A0 - P_H0, abs=1e-6)
    assert weak["path"] == [i["H0"], i["a1"]] and weak["rels"] == ["rests_on"]
    # the challenger's third assumption has no number: listed, unweighable
    assert items[f"weak link:{i['a2']}"]["strength"] is None and items[f"weak link:{i['a2']}"]["flags"]["unrated"]
    # counterexamples: the accepted one by what it already took, the pending one by what it would take
    c0, c1, c2 = (items[f"counterexample:{i['H0']}/c{k}"] for k in range(3))
    assert c0["status"] == "counted" and c0["strength"] == pytest.approx(
        own(0.75, [("supports", "moderate")]) * P_A0 * P_A1 - P_H0, abs=1e-6)
    pending = P_H0 - own(0.75, [("contradicts", "moderate")] * 2 + [("supports", "moderate")]) * P_A0 * P_A1
    assert c1["status"] == "pending" and c1["strength"] == pytest.approx(pending, abs=1e-6)
    assert c2["status"] == "set aside" and c2["rank"] == len(r["items"])        # weighed and set aside by you: last
    # the revision's identical counterexample is folded into the original's, not counted twice
    assert f"{i['rev']}/c0" in c0["also"]
    obj = items[f"contradiction:{i['H0']}/alt"]
    assert obj["form"] == "objection" and obj["status"] == "pending" and obj["strength"] == pytest.approx(pending, abs=1e-6)
    # ranked: strongest first, set-aside last
    s = [it["strength"] for it in r["items"] if it["status"] != "set aside" and it["strength"] is not None]
    assert s == sorted(s, reverse=True) and r["items"][0]["key"] == f"weak link:{i['a1']}"
    groups = {g["name"]: g["ids"] for g in r["groups"]}
    assert groups["subject"] == [i["H0"]] and set(groups["foundations"]) == {i["a0"], i["a1"], i["a2"]}
    assert groups["sensitivity"] == [i["a1"]] and f"{i['H0']}/c1" in groups["counterexamples"]
    assert set(r["involved"]) >= {i["H0"], i["a0"], i["a1"], f"{i['H0']}/c0"}


def test_sensitivity_is_the_existing_what_if_and_matches_the_real_change(fresh):
    i, ci, uid = fresh["ids"], fresh["ci"], fresh["uid"]
    r = T.invalidators(ci, uid, i["H0"], **fresh["kw"])
    rows = {c["id"]: c for c in r["sensitivity"]["candidates"]}
    strong = [("contradicts", "strong")]
    expect = {i["H0"]: own(0.75, [("contradicts", "moderate"), ("supports", "moderate")] + strong) * P_A0 * P_A1,
              i["a0"]: OWN_H0 * own(0.6, [("supports", "slight")] + strong) * P_A1,
              i["a1"]: OWN_H0 * P_A0 * own(0.35, strong)}
    assert set(rows) == set(expect)
    for bid, after in expect.items():
        assert rows[bid]["p_after"] == pytest.approx(after, abs=1e-6) and rows[bid]["drop"] == pytest.approx(P_H0 - after, abs=1e-6)
    top = r["sensitivity"]["top"]
    assert top["id"] == i["a1"] and top["p_after"] == pytest.approx(0.02653, abs=1e-5)
    # nothing was saved by asking; making the change for real gives the same number
    assert _p(fresh, i["H0"]) == pytest.approx(P_H0)
    beliefs.add_evidence(ci, uid, i["a1"], direction="contradicts", strength="strong", text="a strong contradiction")
    assert _p(fresh, i["H0"]) == pytest.approx(top["p_after"], abs=1e-6)


def test_contradictions_of_what_it_rests_on_carry_their_path(demo):
    i = demo["ids"]
    r = T.invalidators(demo["ci"], demo["uid"], i["web10"], **demo["kw"])
    items = {it["key"]: it for it in r["items"]}
    deep = items[f"foundation contradiction:{i['web3']}/c0"]
    assert deep["path"] == [i["web10"], i["web6"], i["web3"], f"{i['web3']}/c0"]
    assert deep["rels"] == ["rests_on", "rests_on", "contradicts"] and deep["status"] == "pending"
    vals = beliefs._values(beliefs._load(demo["ci"], demo["uid"]))
    o = {k: vals[i[k]][0] for k in ("web10", "web6", "web3", "web0")}
    p_now = o["web10"] * o["web6"] * o["web3"] * o["web0"] * P_A0
    assert r["subject"]["p"] == pytest.approx(p_now, abs=1e-6)
    web3_if = beliefs.own(0.95, [("contradicts", "moderate")])          # its counterexample, counted at moderate
    assert deep["strength"] == pytest.approx(p_now - o["web10"] * o["web6"] * web3_if * o["web0"] * P_A0, abs=1e-6)
    # one strong fact against the canopy assumption, four steps down, moves the thesis chapter most
    top = r["sensitivity"]["top"]
    after = o["web10"] * o["web6"] * o["web3"] * o["web0"] * own(0.6, [("supports", "slight"), ("contradicts", "strong")])
    assert top["id"] == i["a0"] and top["p_after"] == pytest.approx(after, abs=1e-6)
    assert top["path"] == [i["web10"], i["web6"], i["web3"], i["web0"], i["a0"]]


def test_a_query_resolves_to_the_best_matching_hypothesis_and_says_which(demo):
    i = demo["ids"]
    r = T.invalidators(demo["ci"], demo["uid"], "tree canopy cools streets day and night", **demo["kw"])
    res = r["resolution"]
    assert res["by"] == "query" and res["about"] and res["matched"] == i["H0"] == r["subject"]["id"]
    assert {"canopy", "street"} <= set(res["shared"])


def test_a_query_nothing_is_about_says_no_hypothesis_is_about_it(demo):
    q = "zebra purple submarine quartet"
    hits = mayank.search(demo["ci"], demo["uid"], q, k=200, **demo["kw"])["results"]
    assert hits and not any(x["about"] for x in hits)                   # the search's own flag
    for op in (T.invalidators, T.fracture):
        r = op(demo["ci"], demo["uid"], q, **demo["kw"])
        assert r["subject"] is None and r["resolution"]["about"] is False
        assert r["resolution"]["note"] == f"No hypothesis of yours is about “{q}”."
    c = T.converge(demo["ci"], demo["uid"], demo["ids"]["H0"], q, **demo["kw"])
    assert c["math"] is None and "No hypothesis of yours is about" in c["note"]
    with pytest.raises(ValueError, match="No hypothesis of yours"):
        T.plan(demo["ci"], demo["uid"], [q], **demo["kw"])


def test_unknown_ids_and_records_that_are_not_hypotheses(demo):
    ci, uid, kw = demo["ci"], demo["uid"], demo["kw"]
    for op in (T.invalidators, T.fracture):
        with pytest.raises(KeyError):
            op(ci, uid, "ch_00000000000000000000", **kw)
    with pytest.raises(KeyError):
        T.converge(ci, uid, demo["ids"]["H0"], "ch_00000000000000000000/a0", **kw)
    mem = next(e["id"] for e in mayank.field(ci, uid, **kw)["entities"] if e["kind"] == "memory")
    with pytest.raises(ValueError, match="is a memory"):
        T.invalidators(ci, uid, mem, **kw)
    with pytest.raises(ValueError, match="two different"):
        T.converge(ci, uid, demo["ids"]["H0"], demo["ids"]["H0"], **kw)


def test_an_empty_home_has_nothing_to_invalidate_and_nothing_to_plan(tmp_path):
    mayank._fields.clear()
    ci = PersonalCI(tmp_path / "empty", seed=0)
    ci.onboard("ana", "", ("mock",))
    ws = Workspace(ci)
    ledger = ClaimLedger(ws)
    kw = {"ws": ws, "queue": TaskQueue(ws, Governor(ws), claims=ledger), "ledger": ledger}
    r = T.invalidators(ci, "ana", "tree canopy", **kw)
    assert r["subject"] is None and r["items"] == [] and r["resolution"]["about"] is False
    assert all(g["ids"] == [] for g in r["groups"])
    assert T.fracture(ci, "ana", "tree canopy", **kw)["components"] == []
    assert T.converge(ci, "ana", "tree canopy", "street heat", **kw)["agreements"] == []
    with pytest.raises(ValueError):
        T.plan(ci, "ana", ["tree canopy"], **kw)
    with pytest.raises(KeyError):
        T.invalidators(ci, "ana", "ch_0123456789abcdef0123", **kw)
    assert T.assignments(ci, "ana") == {"assignments": []}


def test_fracture_splits_a_hypothesis_into_independent_components(demo):
    i = demo["ids"]
    f = T.fracture(demo["ci"], demo["uid"], i["H0"], **demo["kw"])
    comps = {tuple(c["members"]): c for c in f["components"]}
    assert set(comps) == {(i["a0"],), (i["a1"],), (i["a2"],)}                # three things that can be settled apart
    assert comps[(i["a0"],)]["factor"] == pytest.approx(P_A0, abs=1e-6)
    assert comps[(i["a1"],)]["factor"] == pytest.approx(P_A1)
    assert comps[(i["a2"],)]["factor"] is None and not comps[(i["a2"],)]["in_arithmetic"]
    st = f["structure"]
    assert st["shape"] == "noisy-AND" and st["matches"] is True
    assert st["product"] == pytest.approx(P_H0, abs=1e-6) and st["effective"] == pytest.approx(P_H0, abs=1e-6)
    assert {x["id"]: x["own"] for x in st["factors"]} == pytest.approx({i["H0"]: 0.75, i["a0"]: round(P_A0, 6), i["a1"]: 0.35})
    assert st["weakest"]["id"] == i["a1"] and [x["id"] for x in st["not_in_arithmetic"]] == [i["a2"]]
    assert [s["factor"] for s in st["tree"]["steps"]] == pytest.approx([1 / 3, 3.0], abs=1e-6)   # its two counted items
    ev = {e["on"]: e for e in f["evidence"]}
    assert [x["direction"] for x in ev[i["a0"]]["items"]] == ["supports"] and ev[i["a1"]]["items"] == []
    assert any(x["rel"] == "tests" and x["kind"] == "experiment" for x in ev[i["H0"]]["links"])
    qs = {(q["kind"], q["about"], q["source"]): q for q in f["questions"]}
    assert set(qs) == {("missing evidence", i["a1"], None), ("missing evidence", i["a2"], None),
                       ("contradiction", i["H0"], f"{i['H0']}/c1"), ("contradiction", i["H0"], f"{i['H0']}/alt")}
    a1 = qs[("missing evidence", i["a1"], None)]
    swing = OWN_H0 * P_A0 * (own(0.35, [("supports", "strong")]) - own(0.35, [("contradicts", "strong")]))
    assert a1["weight"] == pytest.approx(swing, abs=1e-6) and a1["numbers"]["p"] == pytest.approx(0.35)
    assert a1["task"] == "Research the evidence for and against the claim: Daytime shade and night-time cooling work the same way"
    assert "stands at 35%" in a1["why"] and f"{i['H0']}/c1" in qs[("contradiction", i["H0"], f"{i['H0']}/c1")]["entities"]
    # a chain: the thesis chapter rests on one line of claims down to the canopy assumption
    chain = T.fracture(demo["ci"], demo["uid"], i["web10"], **demo["kw"])["structure"]
    assert chain["shape"] == "chain" and chain["matches"] and len(chain["factors"]) == 5


def test_converge_finds_the_shared_foundation_and_the_bound_it_puts_on_both(demo):
    i = demo["ids"]
    c = T.converge(demo["ci"], demo["uid"], i["web0"], i["web1"], **demo["kw"])
    pa, pb = _p(demo, i["web0"]), _p(demo, i["web1"])
    assert [a["id"] for a in c["agreements"] if a["kind"] == "shared foundation"] == [i["a0"]]
    assert c["contradictions"] == []
    m = c["math"]
    assert m["p"]["a"] == pytest.approx(pa, abs=1e-6) and m["sum"] == pytest.approx(pa + pb, abs=1e-6)
    (bound,) = m["shared_bounds"]
    assert bound["id"] == i["a0"] and bound["a_within"] and bound["b_within"]
    assert bound["overlap_at_least"] == pytest.approx(pa + pb - P_A0, abs=1e-6)
    assert m["exclusive"]["basis"] is None and m["incoherent"] is None         # nothing in the data says they compete
    assert m["if_exclusive"]["coherent"] is False and m["if_exclusive"]["excess"] == pytest.approx(pa + pb - P_A0, abs=1e-6)
    assert all(x["holds"] for x in m["chain_checks"]) and m["violations"] == []
    assert {x["id"] for x in c["missing_evidence"]} == {f"{i['web0']}/a0", f"{i['web1']}/a0"}
    assert {x["id"] for x in c["uncertainty"]["unweighed"]} == {i["web0"], i["web1"]}
    assert [d["id"] for d in c["uncertainty"]["open_debates"]] == [i["debate"]]  # it rests on the same assumption
    said = T.converge(demo["ci"], demo["uid"], i["web0"], i["web1"], exclusive=True, **demo["kw"])
    assert said["math"]["incoherent"] is True and said["math"]["exclusive"]["basis"] == "you said they exclude each other"
    q = said["questions"][0]
    assert q["kind"] == "incoherence" and q["weight"] == pytest.approx(pa + pb - P_A0, abs=1e-6)


def test_converge_reports_a_contradicts_link_between_them_as_data_marked_exclusive(demo):
    i = demo["ids"]
    c = T.converge(demo["ci"], demo["uid"], i["H0"], f"{i['H0']}/alt", **demo["kw"])   # its strongest objection
    assert c["contradictions"][0]["kind"] == "direct"
    m = c["math"]
    assert m["exclusive"]["data_marks_exclusive"] and m["exclusive"]["basis"] == "a contradicts link joins them"
    assert m["p"]["b"] is None and m["incoherent"] is None                   # the objection holds no number to check


def test_near_even_beliefs_are_unresolved_uncertainty(demo):
    i = demo["ids"]
    c = T.converge(demo["ci"], demo["uid"], i["web10"], i["web6"], **demo["kw"])
    near = {x["id"]: x["p"] for x in c["uncertainty"]["near_even"]}
    vals = beliefs._values(beliefs._load(demo["ci"], demo["uid"]))
    expect = {b for b in {i["web10"], i["web6"], i["web3"], i["web0"], i["a0"]} if abs(vals[b][1] - 0.5) <= T.NEAR_EVEN}
    assert set(near) == expect == {i["web10"], i["web6"]}
    assert ("near even", i["web10"]) in {(q["kind"], q["about"]) for q in c["questions"]}


def test_reading_saves_nothing(demo):
    ci, uid, i = demo["ci"], demo["uid"], demo["ids"]
    seq, doc = mayank.audit_seq(ci, uid), beliefs._load(ci, uid)
    states = ci.store.query("SELECT name, MAX(version) AS v FROM policy_states WHERE user_id=? GROUP BY name", (uid,))
    T.invalidators(ci, uid, i["web10"], **demo["kw"])
    T.converge(ci, uid, i["web0"], i["web1"], exclusive=True, **demo["kw"])
    T.fracture(ci, uid, i["H0"], **demo["kw"])
    T.plan(ci, uid, [i["H0"]], **demo["kw"])
    assert mayank.audit_seq(ci, uid) == seq and beliefs._load(ci, uid) == doc
    assert ci.store.query("SELECT name, MAX(version) AS v FROM policy_states WHERE user_id=? GROUP BY name", (uid,)) == states
    assert not (demo["home"] / "kernel" / "kernel.db").exists()              # the plan's kernel read an in-memory copy


def test_plan_has_one_workstream_per_question_with_the_kernels_agents(demo):
    i = demo["ids"]
    f = T.fracture(demo["ci"], demo["uid"], i["H0"], **demo["kw"])
    p = T.plan(demo["ci"], demo["uid"], [i["H0"]], **demo["kw"])
    assert p["executes"] is False and len(p["workstreams"]) == len(f["questions"]) == 4
    assert [w["question"]["id"] for w in p["workstreams"]] == [q["id"] for q in f["questions"]]
    by_q = {w["question"]["about"] + "|" + str(w["question"]["source"]): w for w in p["workstreams"]}
    # dependencies from the graph: a check on H0 waits for the evidence on what H0 rests on
    check = by_q[f"{i['H0']}|{i['H0']}/c1"]
    assert set(check["depends_on"]) == {by_q[f"{i['a1']}|None"]["id"], by_q[f"{i['a2']}|None"]["id"]}
    assert by_q[f"{i['a1']}|None"]["depends_on"] == []
    order = p["order"]
    assert all(order.index(d) < order.index(w["id"]) for w in p["workstreams"] for d in w["depends_on"])
    names = {t.spec.name for t in AGENT_TYPES}
    for w in p["workstreams"]:
        agents = [a["name"] for a in w["agents"]]
        assert set(agents) <= names and agents[:3] == ["Security", "Intent", "Memory"] and "Context" in agents
        assert w["kernel"]["reads_as"] == "research" and not w["kernel"]["security"]["blocked"]
        assert w["estimate"]["usd"] == 0.0 and w["estimate"]["usd_cap"] == 0.0 and w["estimate"]["model_calls_cap"] == 0
        assert not any(a["uses_model"] for a in w["agents"]) and w["estimate"]["ms_critical_path"] > 0
    tok = p["confirm"]
    assert tok["single_use"] and tok["ttl_s"] == T.TOKEN_TTL_S and len(tok["token"]) >= 40
    one = T.plan(demo["ci"], demo["uid"], [i["H0"]], [check["question"]["id"]], **demo["kw"])
    assert [w["question"]["id"] for w in one["workstreams"]] == [check["question"]["id"]] and one["workstreams"][0]["depends_on"] == []
    with pytest.raises(KeyError):
        T.plan(demo["ci"], demo["uid"], [i["H0"]], ["q_000000000000"], **demo["kw"])


def test_a_plan_may_name_an_authorised_folder_and_no_other(demo):
    i = demo["ids"]
    p = T.plan(demo["ci"], demo["uid"], [i["H0"]], files=demo["research"], **demo["kw"])
    assert p["files"] == {"project": demo["research"], "folder": "workspace"}
    assert all(w["kernel"]["files"] and "Research" in [a["name"] for a in w["agents"]] for w in p["workstreams"])
    other = next(x.id for x in demo["ws"].list_projects(demo["uid"]) if x.id != demo["research"])   # no folder authorised
    with pytest.raises(ValueError, match="no authorised folder"):
        T.plan(demo["ci"], demo["uid"], [i["H0"]], files=other, **demo["kw"])


def test_execute_needs_the_plans_token_once_and_in_time(fresh, monkeypatch):
    ci, uid, ws, i = fresh["ci"], fresh["uid"], fresh["ws"], fresh["ids"]
    for bad in (None, "", "not-a-token"):
        with pytest.raises(T.Refused):
            T.execute(ci, uid, bad, ws=ws, background=False)
    p = T.plan(ci, uid, [i["H0"]], ttl_s=5, **fresh["kw"])
    now = time.time()
    monkeypatch.setattr(T, "_clock", lambda: now + 6)
    with pytest.raises(T.Refused, match="expired"):
        T.execute(ci, uid, p["confirm"]["token"], ws=ws, background=False)
    monkeypatch.setattr(T, "_clock", time.time)
    p = T.plan(ci, uid, [i["H0"]], **fresh["kw"])
    a = T.execute(ci, uid, p["confirm"]["token"], ws=ws, background=False)
    with pytest.raises(T.Refused, match="already used"):
        T.execute(ci, uid, p["confirm"]["token"], ws=ws, background=False)
    assert len(T.assignments(ci, uid)["assignments"]) == 1 and a["plan_hash"] == p["confirm"]["plan_hash"]


def test_executed_workstreams_report_states_from_the_kernels_run_records(fresh):
    ci, uid, ws, i = fresh["ci"], fresh["uid"], fresh["ws"], fresh["ids"]
    p = T.plan(ci, uid, [i["H0"]], files=fresh["research"], **fresh["kw"])
    seq = mayank.audit_seq(ci, uid)
    a = T.execute(ci, uid, p["confirm"]["token"], ws=ws, background=False)
    assert a["live"] is False and [w["id"] for w in a["workstreams"]] == [w["id"] for w in p["workstreams"]]
    db = sqlite3.connect(fresh["home"] / "kernel" / "kernel.db")
    rows = dict(db.execute("SELECT id, status FROM runs").fetchall())
    assert len(rows) == len(p["workstreams"])
    for w in a["workstreams"]:
        assert rows[w["kernel_run"]] == w["kernel_status"]                     # the state is the run record's
        # no model was allowed: the kernel answers what it can from the folder alone, or stops; the page's state is
        # the run record's status read through one table
        st = w["kernel_status"]
        assert w["state"] == ("done" if st in T.DONE else "waiting for approval" if st in T.WAITING else "failed"), st
        if st in T.WAITING:
            assert w["needs"] == T.WAITING[st]
        agents = {x["name"]: x["state"] for x in w["agents"]}
        expected = dict(db.execute("SELECT agent, kind FROM events WHERE run=? AND agent IS NOT NULL ORDER BY id",
                                   (w["kernel_run"],)).fetchall())
        assert agents == {n: T.AGENT_STATE[k] for n, k in expected.items() if k in T.AGENT_STATE}
        assert set(w["coalition"]) <= set(w["agents_proposed"]) | {"Optimization"} and "Research" in w["coalition"]
    events = [e["event"] for e in mayank.history(ci, uid)["events"] if e["seq"] > seq]
    assert events.count("thirdeye.execute") == 1 and events.count("kernel.run") == len(p["workstreams"])
    counts = T.assignment(ci, uid, a["id"])["counts"]
    assert sum(counts.values()) == len(p["workstreams"]) and set(counts) <= {"done", "waiting for approval", "failed"}
    with pytest.raises(KeyError):
        T.assignment(ci, uid, "tea_missing")


def test_stop_all_blocks_execution_before_and_between_runs(fresh, monkeypatch):
    ci, uid, ws, i = fresh["ci"], fresh["uid"], fresh["ws"], fresh["ids"]
    ws.set_halted(uid, True)
    p = T.plan(ci, uid, [i["H0"]], **fresh["kw"])
    with pytest.raises(T.Halted):
        T.execute(ci, uid, p["confirm"]["token"], ws=ws, background=False)
    assert T.assignments(ci, uid) == {"assignments": []} and not (fresh["home"] / "kernel" / "kernel.db").exists()
    with pytest.raises(T.Refused):                                           # the refused attempt spent the token
        T.execute(ci, uid, p["confirm"]["token"], ws=ws, background=False)
    ws.set_halted(uid, False)
    real = T._run_one

    def first_then_stop(*a, **k):
        r = real(*a, **k)
        ws.set_halted(uid, True)                                              # Stop-all pressed while the first ran
        return r
    monkeypatch.setattr(T, "_run_one", first_then_stop)
    p = T.plan(ci, uid, [i["H0"]], **fresh["kw"])
    a = T.execute(ci, uid, p["confirm"]["token"], ws=ws, background=False)
    states = [w["state"] for w in a["workstreams"]]
    assert sum(w["kernel_run"] is not None for w in a["workstreams"]) == 1
    assert states.count("waiting for approval") == 1 and states.count("failed") == len(states) - 1
    assert all("Stop-all" in w["why"] for w in a["workstreams"] if w["state"] == "failed")
    db = sqlite3.connect(fresh["home"] / "kernel" / "kernel.db")
    assert db.execute("SELECT COUNT(*) FROM runs").fetchone()[0] == 1
    assert "thirdeye.stopped" in [e["event"] for e in mayank.history(ci, uid)["events"]]


def test_stop_all_covers_the_agents_model_calls(fresh):
    ws, uid = fresh["ws"], fresh["uid"]

    class Models:
        calls = 0

        def arms(self):
            return ["x"]

        def ask(self, prompt, arm):
            Models.calls += 1
            return "an answer", {}
    m = T._HaltAware(Models(), ws, uid)
    assert m.ask("q", None)[0] == "an answer"
    ws.set_halted(uid, True)
    text, meta = m.ask("q", None)
    assert text is None and "Stop-all" in meta["error"] and Models.calls == 1


def test_the_routes_need_the_token_and_run_the_same_operations(fresh):
    home, i = fresh["home"], fresh["ids"]
    mayank._fields.clear()
    c = TestClient(create_app(PersonalCI(home)))
    h = {"Authorization": "Bearer " + (home / "token").read_text().strip()}
    paths = [f"/v1/mayank/thirdeye/invalidators?h={i['H0']}", f"/v1/mayank/thirdeye/fracture?h={i['H0']}",
             f"/v1/mayank/thirdeye/converge?a={i['web0']}&b={i['web1']}", "/v1/mayank/thirdeye/assignments"]
    for path in paths:
        assert c.get(path).status_code == 401
    assert c.post("/v1/mayank/thirdeye/plan", json={"about": [i["H0"]]}).status_code == 401
    r = c.get("/v1/mayank/thirdeye/invalidators", params={"h": i["H0"]}, headers=h).json()
    assert r["subject"]["p"] == pytest.approx(P_H0, abs=1e-6) and r["sensitivity"]["top"]["id"] == i["a1"]
    assert c.get("/v1/mayank/thirdeye/invalidators", params={"h": "ch_00000000000000000000"}, headers=h).status_code == 404
    assert c.get("/v1/mayank/thirdeye/invalidators", params={"h": "zebra purple submarine quartet"},
                 headers=h).json()["subject"] is None
    m = c.get("/v1/mayank/thirdeye/converge", params={"a": i["web0"], "b": i["web1"], "exclusive": True}, headers=h).json()
    assert m["math"]["incoherent"] is True
    assert c.post("/v1/mayank/thirdeye/execute", json={}, headers=h).status_code == 403
    assert c.post("/v1/mayank/thirdeye/execute", json={"token": "nope"}, headers=h).status_code == 403
    assert c.post("/v1/mayank/thirdeye/plan", json={"about": [i["H0"]], "questions": ["q_000000000000"]},
                  headers=h).status_code == 404
    assert c.post("/v1/autonomy/halt", headers=h).status_code == 200
    tok = c.post("/v1/mayank/thirdeye/plan", json={"about": [i["H0"]]}, headers=h).json()["confirm"]["token"]
    assert c.post("/v1/mayank/thirdeye/execute", json={"token": tok}, headers=h).status_code == 423
    assert c.post("/v1/autonomy/resume", headers=h).status_code == 200
    plan = c.post("/v1/mayank/thirdeye/plan", json={"about": [i["H0"]]}, headers=h).json()
    started = c.post("/v1/mayank/thirdeye/execute", json={"token": plan["confirm"]["token"]}, headers=h)
    assert started.status_code == 200
    aid = started.json()["id"]
    assert c.post("/v1/mayank/thirdeye/execute", json={"token": plan["confirm"]["token"]}, headers=h).status_code == 403
    deadline = time.monotonic() + 60
    while True:
        a = c.get(f"/v1/mayank/thirdeye/assignments/{aid}", headers=h).json()
        if not a["live"] or time.monotonic() > deadline:      # the worker has finished: every state is final
            break
        time.sleep(0.1)
    assert a["counts"] == {"waiting for approval": len(plan["workstreams"])} and a["live"] is False
    assert [x["id"] for x in c.get("/v1/mayank/thirdeye/assignments", headers=h).json()["assignments"]] == [aid]
    assert c.get("/v1/mayank/thirdeye/assignments/tea_missing", headers=h).status_code == 404
