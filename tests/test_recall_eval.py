"""Long-term memory retrieval on a labelled set (tests/fixtures/recall_set.py; design: docs/omega/04_memory.md).

Everything runs with the offline hashing embedder, so CI can. The 20 "dev" queries are in-sample for the
choices made while building recall(); the 8 "held" queries were written before the new code was scored. The
MiniLM check at the end runs only where the model is already cached (no download)."""
import datetime as dt
import random
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent / "fixtures"))
import recall_set as S  # noqa: E402

from pcim import mayank  # noqa: E402
from pcim.engine import PersonalCI  # noqa: E402
from pcim.exchange import ClaimLedger  # noqa: E402
from pcim.governor import Governor  # noqa: E402
from pcim.memory import decay_factor, is_standing  # noqa: E402
from pcim.recall import compact, recall  # noqa: E402
from pcim.tasks import TaskQueue  # noqa: E402
from pcim.types import Trust, utcnow  # noqa: E402
from pcim.workspace import Workspace  # noqa: E402

Q = [q[0] for q in S.QUERIES]


@pytest.fixture
def world(tmp_path):
    mayank._fields.clear()     # the field cache is per process and keyed by uid, and every test here is "u1"
    ci = PersonalCI(tmp_path, seed=0, plan_context=False)
    ci.onboard("u1", "Test User", providers=("mock",))
    ids = S.build(ci)
    ws = Workspace(ci)
    led = ClaimLedger(ws)
    kw = {"ws": ws, "queue": TaskQueue(ws, Governor(ws), claims=led), "ledger": led}
    return ci, ids, kw


def _field_rank(ci, ids, kw, **extra):
    return {q: [ids.get(r["id"], "?") for r in mayank.search(ci, "u1", q, k=10, **extra, **kw)["results"]] for q in Q}


# ------------------------------------------------------------------ D1
def test_search_hides_superseded_rows_by_default(world):
    ci, ids, kw = world
    before = S.stale_in_top5(_field_rank(ci, ids, kw, include_history=True))   # what main returned
    after = S.stale_in_top5(_field_rank(ci, ids, kw))
    assert before >= 5, "the baseline must show the defect, or this test proves nothing"
    assert after == 0


def test_history_is_still_there_when_asked(world):
    ci, ids, kw = world
    rows = mayank.search(ci, "u1", "I live in Lisbon", k=30, include_history=True, **kw)["results"]
    labs = [ids.get(r["id"]) for r in rows]
    assert "city_old" in labs and "city_new" in labs
    now = [ids.get(r["id"]) for r in mayank.search(ci, "u1", "I live in Lisbon", k=30, **kw)["results"]]
    assert "city_old" not in now and "city_new" in now


def test_changed_fact_ranks_the_current_row_first_with_history_included(world):
    ci, ids, _ = world
    got = recall(ci, "u1", "where do I live", k=40, include_history=True)
    labs = [ids[r.item_id] for r in got]
    old = next(r for r in got if ids[r.item_id] == "city_old")
    assert old.superseded_by and not old.current
    assert recall(ci, "u1", "where do I live", k=40)[0].current
    assert "city_old" not in [ids[r.item_id] for r in recall(ci, "u1", "where do I live", k=40)]
    assert "city_old" in labs


def test_recall_does_not_regress_and_lexical_fusion_helps_hashing(world):
    ci, ids, _ = world
    raw = {q: [ids[i.id] for i, _ in ci.memory.search("u1", q, k=10)] for q in Q}
    new = {q: [ids[r.item_id] for r in recall(ci, "u1", q, k=10)] for q in Q}
    off = {q: [ids[r.item_id] for r in recall(ci, "u1", q, k=10, lexical=False)] for q in Q}
    for split in ("dev", "held"):
        assert S.metrics(new, split)["recall@5"] >= S.metrics(raw, split)["recall@5"]
        assert S.metrics(new, split)["mrr"] >= S.metrics(raw, split)["mrr"]
        assert S.metrics(off, split) == S.metrics(raw, split)      # without fusion recall() is the raw ranking
    assert S.metrics(new, "dev")["recall@5"] >= 0.59              # measured 0.592 (in-sample)
    assert S.metrics(new, "held")["recall@5"] >= 0.43             # measured 0.438


def test_every_result_carries_provenance(world):
    ci, ids, _ = world
    for q in Q:
        for r in recall(ci, "u1", q, k=5):
            assert r.trust and r.source and r.recorded_at and r.valid_from
            assert set(r.provenance()) >= {"trust", "source", "recorded_at", "conflicted", "superseded_by", "current"}


def test_a_conflict_is_visible_in_the_result_and_names_the_other_side(tmp_path):
    ci = PersonalCI(tmp_path, seed=0, plan_context=False)
    ci.onboard("u1", "Test User", providers=("mock",))
    a = ci.remember("u1", "I take my coffee black", "preference", key="coffee", value="black",
                    trust=Trust.USER_CONFIRMED).item
    b = ci.remember("u1", "I take my coffee with milk", "preference", key="coffee", value="milk",
                    trust=Trust.INFERRED, source="user").item
    got = {r.item_id: r for r in recall(ci, "u1", "how do I take my coffee", k=5)}
    assert got[a.id].conflicted and b.id in got[a.id].conflicts_with
    assert got[b.id].conflicted and a.id in got[b.id].conflicts_with


def test_mayank_search_rows_say_where_a_memory_came_from(world):
    ci, ids, kw = world
    rows = mayank.search(ci, "u1", "which text editor do I use", k=5, **kw)["results"]
    assert rows and all(r["trust"] == "user_stated" and r["conflicted"] is False and r["source"] for r in rows)


def test_phone_memory_tool_passes_trust_through(tmp_path):
    """What passes the egress guard (privacy finding 1) reaches the voice model with its provenance."""
    from pcim.phone import tools as T
    ci = PersonalCI(tmp_path, seed=0, plan_context=False)
    u = ci.onboard("u2", "", ("openai",))["user_id"]
    ci.remember(u, "my cat is called Biscuit", "fact")
    out = T.call(T.Session({"read"}, ci.store, ci=ci, uid=u, call_id="c1"), "search_authorized_memory",
                 {"query": "tell me about my cat"})
    assert out["ok"] and out["items"][0]["trust"] == "user_stated" and "conflicted" in out["items"][0]


# ------------------------------------------------------------------ D2
def _item(ci, **kw):
    r = ci.remember("u1", kw.pop("text"), kw.pop("kind"), **kw)
    return r.item


def test_constraints_pinned_and_stated_facts_never_decay_but_episodes_do(tmp_path):
    ci = PersonalCI(tmp_path, seed=0, plan_context=False)
    ci.onboard("u1", "Test User", providers=("mock",))
    old = utcnow() - dt.timedelta(days=400)
    con = _item(ci, text="never plan anything with peanuts", kind="constraint", valid_from=old)
    pin = _item(ci, text="always answer in british english", kind="preference", valid_from=old, pinned=True)
    fact = _item(ci, text="the office is on the third floor", kind="fact", valid_from=old)
    epi = _item(ci, text="the tax estimate is due in january", kind="episode", valid_from=old)
    inf = _item(ci, text="seems to prefer window seats", kind="preference", valid_from=old, trust=Trust.INFERRED, source="user")
    now = utcnow()
    assert [decay_factor(i, now) for i in (con, pin, fact)] == [1.0, 1.0, 1.0] and is_standing(con)
    assert 0.0 < decay_factor(epi, now) < 0.85 and decay_factor(epi, now) < decay_factor(
        _item(ci, text="a fresh episode", kind="episode"), now)
    assert decay_factor(inf, now) < 1.0


def test_age_orders_two_identical_episodes_but_never_hides_the_old_one(tmp_path):
    ci = PersonalCI(tmp_path, seed=0, plan_context=False)
    ci.onboard("u1", "Test User", providers=("mock",))
    old = _item(ci, text="dentist appointment second week of november", kind="episode",
                valid_from=utcnow() - dt.timedelta(days=400))
    new = _item(ci, text="dentist appointment second week of november", kind="episode")
    got = recall(ci, "u1", "dentist appointment", k=5)
    assert [r.item_id for r in got] == [new.id, old.id] and got[1].score > 0.5 * got[0].score


def test_backdating_every_record_leaves_standing_items_where_they_were(tmp_path):
    def scores(backdate: bool):
        ci = PersonalCI(tmp_path / ("b" if backdate else "a"), seed=0, plan_context=False)
        ci.onboard("u1", "Test User", providers=("mock",))
        rng = random.Random(7)
        ids = {}
        for label, text, kind, key, value in S.RECORDS:
            kw = {"key": key, "value": value} if key else {}
            if backdate and kind != "goal" and not key:   # an old goal has expired by design; a keyed pair must stay ordered
                kw["valid_from"] = utcnow() - dt.timedelta(days=rng.randint(0, 400))
            ids[ci.remember("u1", text, kind, **kw).item.id] = label
        return {q: {ids[r.item_id]: r.score for r in recall(ci, "u1", q, k=60)} for q in Q}
    plain, dated = scores(False), scores(True)
    standing = {lab for lab, _t, kind, *_ in S.RECORDS if kind == "constraint"} | {"diet", "lang", "editor", "city_new"}
    for q in Q:
        for lab in standing & plain[q].keys():
            assert dated[q][lab] == pytest.approx(plain[q][lab])   # constraints and stated preferences: no age effect
    assert any(dated[q][lab] < plain[q][lab] - 1e-6 for q in Q for lab in ("book", "tax", "doc") if lab in plain[q])


# ------------------------------------------------------------------ D4
def _unit(*rows):
    v = np.array(rows, dtype=np.float32)
    return v / np.linalg.norm(v, axis=1, keepdims=True)


def test_compact_folds_duplicates_and_keeps_pinned_and_constraints(tmp_path):
    ci = PersonalCI(tmp_path, seed=0, plan_context=False)
    ci.onboard("u1", "Test User", providers=("mock",))
    a = _item(ci, text="vegetarian", kind="preference")
    dup = _item(ci, text="vegetarian, no fish", kind="preference")
    con = _item(ci, text="peanut allergy", kind="constraint")
    pin = _item(ci, text="reply briefly", kind="preference", pinned=True)
    far = _item(ci, text="my cat is nine", kind="fact")
    emb = {a.id: _unit([1, 0, 0])[0], dup.id: _unit([1, .1, 0])[0], con.id: _unit([0, 0, 1])[0],
           pin.id: _unit([0, 0, 1])[0], far.id: _unit([0, 1, 0])[0]}
    anchors = _unit([1, 0, 0])
    kept, rep = compact([a, dup, con, pin, far], emb, anchors, band=(0.2, 0.8), keep_top=1, drop=True)
    ids = {i.id for i in kept}
    assert ids == {dup.id, con.id, pin.id}                     # the older duplicate folded into the newer, far dropped, standing kept
    assert rep["folded"] == {dup.id: [a.id]} and rep["dropped"] == [far.id]
    kept2, rep2 = compact([a, dup, con, pin, far], emb, anchors, keep_top=1)
    assert {i.id for i in kept2} == {dup.id, con.id, pin.id, far.id} and rep2["dropped"] == []
    assert compact([], emb, anchors)[0] == []


def _minilm():
    from pcim.embed import DEFAULT_SEMANTIC_MODEL, _model_cached, semantic_available
    return semantic_available() and _model_cached(DEFAULT_SEMANTIC_MODEL)


def _context_run(ci, ids, monkeypatch=None, off=False):
    """Per query: the labels sent (a paraphrase of `diet` counts as `diet`), and the tokens."""
    from pcim import engine as engine_mod
    if off:
        monkeypatch.setattr(engine_mod, "compact_context", lambda chosen, *a, **k: (chosen, {}))
    sent, toks = {}, []
    for q, _want, _s, _sp in S.QUERIES:
        cx = ci.select_context("u1", q, "mock", "mock", 1200, ref="x")
        sent[q] = {"diet" if ids[i.id] == "dup_diet" else ids[i.id] for i in cx.chosen}
        toks.append(sum(i.tokens for i in cx.chosen))
    return sent, sum(toks) / len(toks)


def _check_default_drops_nothing(ci, ids, monkeypatch):
    monkeypatch.delenv("PCIM_COMPACT_DROP", raising=False)
    after, t_after = _context_run(ci, ids)
    before, t_before = _context_run(ci, ids, monkeypatch, off=True)
    for q in Q:   # by default nothing is dropped except a folded duplicate, which a surviving paraphrase stands for
        assert before[q] <= after[q], (q, before[q] - after[q])
    assert t_after <= t_before
    return t_before, t_after


def test_by_default_compaction_drops_no_relevant_record_hashing(tmp_path, monkeypatch):
    ci = PersonalCI(tmp_path, seed=0, plan_context=False)
    ci.onboard("u1", "Test User", providers=("mock",))
    _check_default_drops_nothing(ci, S.build(ci, with_duplicates=True), monkeypatch)


@pytest.mark.skipif(not _minilm(), reason="MiniLM not cached locally")
def test_semantic_default_folds_duplicates_and_drops_nothing_else(tmp_path, monkeypatch):
    from pcim.embed import embedder_from_name
    ci = PersonalCI(tmp_path, seed=0, embedder=embedder_from_name("st:sentence-transformers/all-MiniLM-L6-v2"),
                    plan_context=False)
    ci.onboard("u1", "Test User", providers=("mock",))
    ids = S.build(ci, with_duplicates=True)
    t_before, t_after = _check_default_drops_nothing(ci, ids, monkeypatch)
    assert t_after < t_before                                  # the duplicate diet notes were folded (measured 492 -> 483)


@pytest.mark.skipif(not _minilm(), reason="MiniLM not cached locally")
def test_semantic_opt_in_drop_is_much_shorter_and_keeps_most_relevant_records(tmp_path, monkeypatch):
    from pcim.embed import embedder_from_name
    ci = PersonalCI(tmp_path, seed=0, embedder=embedder_from_name("st:sentence-transformers/all-MiniLM-L6-v2"),
                    plan_context=False)
    ci.onboard("u1", "Test User", providers=("mock",))
    ids = S.build(ci, with_duplicates=True)
    monkeypatch.setenv("PCIM_COMPACT_DROP", "1")
    sent, tokens = _context_run(ci, ids)
    present = sum(len(sent[q[0]] & set(q[1])) / len(q[1]) for q in S.QUERIES) / len(S.QUERIES)
    assert tokens <= 250 and present >= 0.95                   # measured 168.8 tokens and 0.982 (in-sample)
    assert "peanut" in sent["do I have any food restrictions"]


def test_compact_drop_is_off_unless_asked(monkeypatch):
    monkeypatch.delenv("PCIM_COMPACT_DROP", raising=False)
    far = SimpleNamespace(id="x", kind="fact", pinned=False, trust=Trust.USER_STATED, valid_from=utcnow())
    emb = {"x": _unit([0, 1, 0])[0]}
    anchors = _unit([1, 0, 0])
    assert compact([far], emb, anchors, keep_top=0)[0] == [far]
    assert compact([far], emb, anchors, keep_top=0, drop=True)[0] == []
    monkeypatch.setenv("PCIM_COMPACT_DROP", "1")
    assert compact([far], emb, anchors, keep_top=0)[0] == []


# ------------------------------------------------------------------ a capped field must not hide an exact match
def test_the_oldest_of_ten_thousand_records_is_found_by_its_own_words(tmp_path, monkeypatch):
    """mayank.search reads a field capped at the newest MAX_ENTITIES; with 10k records the oldest was not found
    by its exact text while memory.search found it (docs/omega/10_complexity.md, F2)."""
    mayank._fields.clear()
    ci = PersonalCI(tmp_path, seed=0, plan_context=False)
    ci.onboard("u1", "Test User", providers=("mock",))
    oldest = ci.remember("u1", "the oldest note mentions a zeppelin hangar in Reykjavik", "fact").item.id
    for i in range(10_000):
        ci.remember("u1", f"routine note {i} about topic {i % 97} and errand {i % 13}", "episode")
    ws = Workspace(ci)
    led = ClaimLedger(ws)
    kw = {"ws": ws, "queue": TaskQueue(ws, Governor(ws), claims=led), "ledger": led}
    q = "the oldest note mentions a zeppelin hangar in Reykjavik"
    import pcim.recall as R
    with monkeypatch.context() as m:   # the field alone, as before the merge: the defect this test must be able to see
        m.setattr(R, "recall", lambda *a, **k: [])
        assert oldest not in [r["id"] for r in mayank.search(ci, "u1", q, k=5, **kw)["results"]]
    res = mayank.search(ci, "u1", q, k=5, **kw)
    assert res["omitted"] > 0
    assert res["results"][0]["id"] == oldest
