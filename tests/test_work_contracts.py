"""Fix E: the work graph is validated with named, ValueError-only messages (an API caller gets 422, never 500)."""
import pytest

from pcim.work_contracts import validate_work


def item(**k):
    return {"id": "a", "role": "r", "objective": "o", **k}


@pytest.mark.parametrize("work,match", [
    ([item(id="a", depends_on=["b"]), item(id="b", depends_on=["a"])], "cycle among: a, b"),
    ([item(depends_on=["a"])], "depends on itself"),
    ([item(depends_on=["zzz"])], "unknown item.*zzz"),
    ([item(), item()], "duplicate work ids: a"),
    ([item(depends_on=None)], "depends_on must be a list"),
    ([item(artifacts=None)], "artifacts must be a list"),
    ([item(priority=1)], "unknown field.*priority"),
    ([item(depends_on=[1])], "depends_on must be a list"),
    ([item(id="a"), item(id="b", depends_on=["a", "a"])], "same entry twice"),
    ([item(depends_on={"a": 1})], "depends_on must be a list"),
    ([item(id=str(i)) for i in range(33)], "1–32"),
    (["not a dict"], "must be an object"),
    ([{"id": "a", "role": "r"}], "missing objective"),
    ([item(artifacts=["../x"])], "workspace relative"),
    ([], "1–32"),
])
def test_rejected_with_a_value_error_naming_the_problem(work, match):
    with pytest.raises(ValueError, match=match):
        validate_work(work)


def test_a_valid_graph_passes_and_keeps_order():
    out = validate_work([item(id="a"), item(id="b", depends_on=["a"], artifacts=["x.py"]), item(id="c", depends_on=("a", "b"))])
    assert [w["id"] for w in out] == ["a", "b", "c"] and out[0]["status"] == "queued"


def test_status_field_from_a_stored_item_is_accepted():
    assert validate_work([item(status="succeeded")])[0]["status"] == "queued"
