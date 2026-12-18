"""The egress guard's per-item cache never serves a stale decision: a revoked or expired grant, an edited item,
an item whose ancestor was deleted, and a changed content pattern all change the answer at once. Correctness
only: nothing here asserts a time."""
import copy
import time

import pytest

from pcim.engine import PersonalCI
from pcim.sovereignty import content
from pcim.types import Sensitivity


@pytest.fixture
def ci(tmp_path):
    c = PersonalCI(tmp_path, seed=0)
    c.onboard("u1", "Test User", providers=("mock",))
    return c


def _verdict(ci, item):
    return ci.egress.check("u1", item, "mock")


def _warm(ci, item):
    assert _verdict(ci, item) == (True, "ok")
    assert _verdict(ci, item) == (True, "ok")  # the second answer comes from the cache


def test_a_revoked_grant_is_never_served_from_the_cache(ci):
    ci.ledger.grant("u1", "ingest:notes", "store")
    g = ci.ledger.grant("u1", "ingest:notes", "egress", "mock")
    item = ci.memory.remember("u1", "the garden is in the north", source="ingest:notes").item
    _warm(ci, item)
    ci.ledger.revoke("u1", g.id)
    ok, reason = _verdict(ci, item)
    assert not ok and reason.startswith("no-egress-grant")
    # and filter() agrees, in the same process
    assert item.id in {i for i, _ in ci.egress.filter("u1", [item], "mock", "m", "r").blocked}


def test_an_expired_grant_is_never_served_from_the_cache(ci):
    import datetime as dt
    from pcim.types import utcnow
    ci.ledger.grant("u1", "ingest:notes", "store")
    ci.ledger.grant("u1", "ingest:notes", "egress", "mock", expires_at=utcnow() + dt.timedelta(seconds=0.4))
    item = ci.memory.remember("u1", "a note about trees", source="ingest:notes").item
    _warm(ci, item)
    time.sleep(0.5)
    ok, reason = _verdict(ci, item)
    assert not ok and reason.startswith("no-egress-grant")


def test_an_edit_to_the_item_changes_the_decision(ci):
    item = ci.remember("u1", "I like tea").item
    _warm(ci, item)
    # sensitivity raised in the store (another connection or this one): the next check sees it
    ci.store.update_item_meta(item.id, sensitivity="secret")
    ok, reason = _verdict(ci, ci.store.get_item(item.id))
    assert (ok, reason) == (False, "secret")
    # content edited on the object the caller holds: a credential in the new text is caught at once
    other = ci.remember("u1", "I like coffee").item
    _warm(ci, other)
    edited = copy.copy(other)
    edited.content = "password = hunter2hunter2"
    assert _verdict(ci, edited) == (False, "secret-content")
    # the unedited item is still fine
    assert _verdict(ci, other) == (True, "ok")


def test_a_flag_added_later_withholds_the_item(ci):
    item = ci.remember("u1", "plain fact").item
    _warm(ci, item)
    ci.store.update_item_meta(item.id, flags=["contains_instructions"])
    assert _verdict(ci, ci.store.get_item(item.id)) == (False, "unconfirmed-instructions")


def test_deleting_an_ancestor_withholds_the_derived_item(ci):
    parent = ci.remember("u1", "the source fact").item
    child = ci.memory.remember("u1", "an inference from it", parents=(parent.id,)).item
    _warm(ci, child)
    ci.store.delete_item(parent.id)
    assert _verdict(ci, ci.store.get_item(child.id)) == (False, "ancestor-deleted")


def test_a_write_from_another_connection_invalidates_the_cache(ci, tmp_path):
    parent = ci.remember("u1", "the source fact").item
    child = ci.memory.remember("u1", "an inference from it", parents=(parent.id,)).item
    _warm(ci, child)
    other = PersonalCI(tmp_path, seed=0)   # a second process's connection to the same store
    other.store.delete_item(parent.id)
    assert _verdict(ci, ci.store.get_item(child.id)) == (False, "ancestor-deleted")


def test_the_label_memo_follows_the_patterns(monkeypatch):
    text = "the code word is zebra-quartz-9921"
    assert content.labels(text) == []
    assert content.labels(text) == []            # memoised
    import re
    monkeypatch.setitem(content._PATTERNS, "test-word", re.compile(r"zebra-quartz-\d+"))
    assert content.labels(text) == ["test-word"]
    monkeypatch.delitem(content._PATTERNS, "test-word")
    assert content.labels(text) == []
    # caller markers bypass the memo
    assert content.labels("my private marker value", {"m": "private marker"}) == ["private-marker"]
    assert content.labels("my private marker value") == []


def test_select_context_matches_a_fresh_guard(ci):
    ci.consent("u1", "user", "egress", "mock")
    for t in ("I live near the park", "token sk-abcdefghijklmnopqrstuvwx is mine", "I like green tea"):
        ci.remember("u1", t)
    a = ci.select_context("u1", "where do I live", "mock", "mock", 1200, "r")
    b = ci.select_context("u1", "where do I live", "mock", "mock", 1200, "r")
    assert [i.id for i in a.decision.allowed] == [i.id for i in b.decision.allowed]
    assert any(r == "secret-content" for _, r in a.decision.blocked)
