"""mayank.build reads only as many records as the field can keep, and still reports what it left out."""
from pcim import mayank
from pcim.engine import PersonalCI
from pcim.exchange import ClaimLedger
from pcim.governor import Governor
from pcim.tasks import TaskQueue
from pcim.workspace import Workspace


def test_the_field_keeps_the_newest_and_counts_the_rest(tmp_path, monkeypatch):
    monkeypatch.setattr(mayank, "MAX_ENTITIES", 50)
    ci = PersonalCI(tmp_path, seed=0)
    ci.onboard("u", "u")
    ids = [ci.remember("u", f"fact number {i} about gardens").item.id for i in range(80)]
    ws = Workspace(ci)
    ledger = ClaimLedger(ws)
    kw = {"ws": ws, "queue": TaskQueue(ws, Governor(ws), claims=ledger), "ledger": ledger}
    f = mayank.build(ci, "u", project=False, **kw)
    got = {e["id"] for e in f["entities"] if e["kind"] == "memory"}
    assert got == set(ids[-50:])
    assert f["omitted"] == 30
    assert {s["name"]: s["entities"] for s in f["sources"]}["memory"] == 80
    # the limited read does not disturb the full list
    assert len(ci.memory.all("u")) == 80
    assert [i.id for i in ci.memory.all("u", limit=3)] == ids[-3:]


def test_newest_interactions_are_the_last_ones(tmp_path):
    ci = PersonalCI(tmp_path, seed=0)
    ci.onboard("u", "u")
    for i in range(6):
        ci.ask("u", f"say {i}", provider="mock")
    full = [r["id"] for r in ci.store.list_interactions("u", with_payload=True)]
    assert [r["id"] for r in ci.store.list_interactions("u", with_payload=True, newest=4)] == full[-4:]
