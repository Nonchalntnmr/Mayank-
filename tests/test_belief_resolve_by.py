"""Resolve-by dates on beliefs (beliefs.set_resolve_by, beliefs.due), the two API routes, `alter beliefs`, and the
one-line reminder on `alter status`. Reads only; no model is called."""
import datetime as dt

import pytest
from fastapi.testclient import TestClient

from pcim import alter, beliefs, challenge, cli, mayank
from pcim.api import create_app
from pcim.engine import PersonalCI
from pcim.types import new_id, utcnow

TODAY = dt.date.today()


def day(n: int) -> str:
    return (TODAY + dt.timedelta(days=n)).isoformat()


def _challenge(ci, claim, assumptions=("It can be measured",)):
    version, log = challenge._log(ci, "ana")
    rec = {"id": new_id("ch"), "ts": utcnow().isoformat(), "interaction": None, "claim": claim, "parsed": True,
           "served_by": "model-x", "status": "open", "resolved_at": None, "note": None,
           "challenge": {"claim": claim, "assumptions": [{"text": a, "load_bearing": "high", "evidence_given": "none"}
                                                         for a in assumptions],
                         "counterexamples": [], "strongest_objection": "",
                         "uncertainty": {"p_claim_holds": 0.4, "drivers": [], "label": "the model's estimate, not a measurement"},
                         "falsification": {"experiment": "test it", "if_true": "", "if_false": "", "cost": ""},
                         "what_would_change_my_mind": "", "verdict": "", "complete": True}}
    challenge._write(ci, "ana", version, log + [rec])
    return rec["id"]


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setenv("PCIM_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("PCIM_EMBEDDER", "hashing-512")
    ci = PersonalCI(tmp_path / "data", seed=0)
    token = ci.onboard("ana", "", ("mock",))["api_token"]
    (tmp_path / "data" / "token").write_text(token)
    ids = [_challenge(ci, f"Claim number {k}") for k in range(3)]
    for i in ids:
        beliefs.state_confidence(ci, "ana", i, 0.6)
    mayank._fields.clear()
    c = TestClient(create_app(PersonalCI(tmp_path / "data", seed=0)))
    return {"ci": ci, "c": c, "h": {"Authorization": "Bearer " + token}, "ids": ids, "tmp": tmp_path}


def raw(w, bid):
    return beliefs._load(w["ci"], "ana")["beliefs"][bid]


def edit(w, fn):
    beliefs._mutate(w["ci"], "ana", fn)


# ---------------------------------------------------------------- set and clear
def test_set_and_clear_a_date_with_a_history_entry(world):
    ci, b = world["ci"], world["ids"][0]
    assert beliefs.export(ci, "ana")["beliefs"][0]["resolve_by"] is None
    out = beliefs.set_resolve_by(ci, "ana", b, day(10))
    assert out["belief"]["resolve_by"] == day(10) and out["belief"]["due"] is False
    assert out["belief"]["history"][-1]["cause"] == f"you set a date to resolve it: {day(10)}"
    assert raw(world, b)["resolve_by"] == day(10)
    out = beliefs.set_resolve_by(ci, "ana", b, None)
    assert out["belief"]["resolve_by"] is None and out["belief"]["history"][-1]["cause"] == "you removed the date"
    assert "resolve_by" not in raw(world, b)


def test_a_date_does_not_move_the_numbers(world):
    ci, b = world["ci"], world["ids"][0]
    before = beliefs.export(ci, "ana")["beliefs"][0]
    after = beliefs.set_resolve_by(ci, "ana", b, day(3))["belief"]
    assert (after["own"], after["effective"]) == (before["own"], before["effective"])


def test_today_and_five_years_are_allowed(world):
    ci, b = world["ci"], world["ids"][0]
    assert beliefs.set_resolve_by(ci, "ana", b, day(0))["belief"]["due"] is True
    last = TODAY.replace(year=TODAY.year + 5) if (TODAY.month, TODAY.day) != (2, 29) else TODAY.replace(year=TODAY.year + 5, day=28)
    assert beliefs.set_resolve_by(ci, "ana", b, last.isoformat())["belief"]["resolve_by"] == last.isoformat()


# ---------------------------------------------------------------- validation
@pytest.mark.parametrize("bad", [day(-1), "2020-01-01", "12/15/2030", "2030-1-5", "20301215", "2030-02-30", "soon", "", 5])
def test_bad_dates_are_refused_and_change_nothing(world, bad):
    ci, b = world["ci"], world["ids"][0]
    n = len(raw(world, b)["history"])
    with pytest.raises(ValueError):
        beliefs.set_resolve_by(ci, "ana", b, bad)
    assert "resolve_by" not in raw(world, b) and len(raw(world, b)["history"]) == n


def test_too_far_ahead_is_refused(world):
    with pytest.raises(ValueError, match="5 years"):
        beliefs.set_resolve_by(world["ci"], "ana", world["ids"][0], day(366 * 5 + 2))


def test_a_missing_belief_is_a_key_error_and_a_resolved_one_is_closed(world):
    ci, b = world["ci"], world["ids"][0]
    with pytest.raises(KeyError):
        beliefs.set_resolve_by(ci, "ana", "ch_nope", day(5))
    beliefs.set_resolve_by(ci, "ana", b, day(5))
    beliefs.resolve(ci, "ana", b, "held", sync_record=False)
    with pytest.raises(beliefs.Closed):
        beliefs.set_resolve_by(ci, "ana", b, day(6))
    with pytest.raises(beliefs.Closed):
        beliefs.set_resolve_by(ci, "ana", b, None)
    assert beliefs.due(ci, "ana", day(30))["count"] == 0  # resolved: never due


def test_documents_without_the_field_still_load(world):
    ci = world["ci"]
    assert all("resolve_by" not in b for b in beliefs._load(ci, "ana")["beliefs"].values())
    exported = beliefs.export(ci, "ana")["beliefs"]
    assert all(b["resolve_by"] is None and b["due"] is False for b in exported)
    assert beliefs.due(ci, "ana") == {"today": TODAY.isoformat(), "due": [], "count": 0, "undated": 0}


# ---------------------------------------------------------------- due
def test_due_is_oldest_date_first_and_today_is_the_boundary(world):
    ci, a, b, c = world["ci"], *world["ids"]
    for bid, d in ((a, day(5)), (b, day(2)), (c, day(9))):
        beliefs.set_resolve_by(ci, "ana", bid, d)
    assert beliefs.due(ci, "ana")["count"] == 0
    assert [x["id"] for x in beliefs.due(ci, "ana", day(2))["due"]] == [b]  # the date itself is due
    assert beliefs.due(ci, "ana", day(1))["count"] == 0
    r = beliefs.due(ci, "ana", day(9))
    assert [x["id"] for x in r["due"]] == [b, a, c] and r["count"] == 3
    assert [x["resolve_by"] for x in r["due"]] == [day(2), day(5), day(9)]
    assert beliefs.due(ci, "ana", TODAY + dt.timedelta(days=9))["count"] == 3  # a date works too
    assert all(x["due"] for x in r["due"]) is False  # `due` on each is as of the real today, not the asked one
    beliefs.set_resolve_by(ci, "ana", b, day(0))
    assert [x["id"] for x in beliefs.due(ci, "ana")["due"]] == [b]
    assert beliefs.export(ci, "ana")["beliefs"][1]["due"] is True


def test_kinds_outside_person_resolved_are_never_due(world):
    ci, a, b, _ = world["ci"], *world["ids"]
    assert beliefs.PERSON_RESOLVED == ("hypothesis", "assumption", "claim", "debate")
    for bid in (a, b):
        beliefs.set_resolve_by(ci, "ana", bid, day(0))

    def other_kind(doc):
        doc["beliefs"][a]["kind"] = "goal"
    edit(world, other_kind)
    assert [x["id"] for x in beliefs.due(ci, "ana")["due"]] == [b]
    assert beliefs._is_due({"kind": "goal", "resolve_by": day(-3)}, TODAY) is False
    assert beliefs._is_due({"kind": "claim", "resolve_by": day(-3)}, TODAY) is True
    assert beliefs._is_due({"kind": "claim", "resolve_by": day(-3), "resolution": {"outcome": "held"}}, TODAY) is False
    assert beliefs._is_due({"kind": "claim"}, TODAY) is False


def test_the_undated_count_is_open_person_resolved_beliefs_older_than_two_weeks(world):
    ci, a, b, c = world["ci"], *world["ids"]
    assert beliefs.due(ci, "ana")["undated"] == 0  # all new

    def age(doc):
        old = (utcnow() - dt.timedelta(days=20)).isoformat()
        young = (utcnow() - dt.timedelta(days=13)).isoformat()
        doc["beliefs"][a]["created_at"], doc["beliefs"][b]["created_at"], doc["beliefs"][c]["created_at"] = old, old, young
    edit(world, age)
    assert beliefs.due(ci, "ana")["undated"] == 2
    beliefs.set_resolve_by(ci, "ana", a, day(30))
    assert beliefs.due(ci, "ana")["undated"] == 1  # dated: no longer counted
    edit(world, lambda doc: doc["beliefs"][b].__setitem__("kind", "goal"))
    assert beliefs.due(ci, "ana")["undated"] == 0  # not the person's to resolve
    assert beliefs.due_line(ci, "ana") is None


def test_due_line_is_singular_or_plural_or_nothing(world):
    ci, a, b, _ = world["ci"], *world["ids"]
    assert beliefs.due_line(ci, "ana") is None
    beliefs.set_resolve_by(ci, "ana", a, day(0))
    assert beliefs.due_line(ci, "ana") == "1 belief is due to resolve: alter beliefs due"
    beliefs.set_resolve_by(ci, "ana", b, day(0))
    assert beliefs.due_line(ci, "ana") == "2 beliefs are due to resolve: alter beliefs due"


# ---------------------------------------------------------------- the API
def test_the_api_sets_clears_lists_and_refuses(world):
    c, h, a = world["c"], world["h"], world["ids"][0]
    url = f"/v1/mayank/beliefs/{a}/resolve_by"
    r = c.put(url, json={"date": day(0)}, headers=h)
    assert r.status_code == 200 and r.json()["belief"]["resolve_by"] == day(0) and r.json()["belief"]["due"] is True
    due = c.get("/v1/mayank/beliefs/due", headers=h).json()
    assert due["count"] == 1 and due["due"][0]["id"] == a and due["today"] == TODAY.isoformat()
    assert c.put(url, json={"date": day(-2)}, headers=h).status_code == 422
    assert c.put(url, json={"date": "tomorrow"}, headers=h).status_code == 422
    assert c.put(url, json={}, headers=h).status_code == 422
    assert c.put("/v1/mayank/beliefs/ch_nope/resolve_by", json={"date": day(4)}, headers=h).status_code == 404
    assert c.put(url, json={"date": None}, headers=h).json()["belief"]["resolve_by"] is None
    assert c.get("/v1/mayank/beliefs/due", headers=h).json()["count"] == 0
    assert c.put(url, json={"date": day(1)}).status_code == 401 and c.get("/v1/mayank/beliefs/due").status_code == 401
    c.put(url, json={"date": day(1)}, headers=h)
    assert c.post(f"/v1/mayank/beliefs/{a}/resolve", json={"outcome": "failed"}, headers=h).status_code == 200
    assert c.put(url, json={"date": day(2)}, headers=h).status_code == 409  # resolved: Closed
    assert c.get("/v1/mayank/beliefs", headers=h).json()["beliefs"][0]["resolve_by"] == day(1)


def test_the_assumption_id_with_a_slash_takes_a_date_too(world):
    c, h, a = world["c"], world["h"], world["ids"][0]
    assert c.post(f"/v1/mayank/beliefs/{a}/a0/confidence", json={"p": 0.7}, headers=h).status_code == 200
    r = c.put(f"/v1/mayank/beliefs/{a}/a0/resolve_by", json={"date": day(0)}, headers=h)
    assert r.status_code == 200 and r.json()["belief"]["id"] == f"{a}/a0"
    assert c.get("/v1/mayank/beliefs/due", headers=h).json()["due"][0]["kind"] == "assumption"


# ---------------------------------------------------------------- the terminal
@pytest.fixture
def term(world, monkeypatch):
    monkeypatch.chdir(world["tmp"])
    return world


def run(args, capsys):
    rc = alter.main(args)
    cap = capsys.readouterr()
    return rc, cap.out, cap.err


def test_alter_beliefs_lists_open_ones_with_their_date_and_number(term, capsys):
    a, b, _ = term["ids"]
    assert alter.main(["beliefs", "date", a, day(7)]) == 0
    capsys.readouterr()
    rc, out, _ = run(["beliefs"], capsys)
    assert rc == 0 and "3 open beliefs" in out
    lines = [x for x in out.splitlines() if x.startswith("  ch_")]
    assert lines[0].split()[0] == a and day(7) in lines[0] and "60%" in lines[0]  # dated first
    assert "no date" in lines[1] and "Claim number" in out


def test_alter_beliefs_prints_model_text_through_terminal_safe(term, capsys):
    edit(term, lambda doc: doc["beliefs"][term["ids"][0]].__setitem__("label", "bad \x1b[31mred\x1b[0m text"))
    rc, out, _ = run(["beliefs"], capsys)
    assert rc == 0 and "\x1b" not in out and "bad" in out


def test_alter_beliefs_date_sets_clears_and_refuses(term, capsys):
    a = term["ids"][0]
    rc, out, _ = run(["beliefs", "date", a, day(4)], capsys)
    assert rc == 0 and day(4) in out and raw(term, a)["resolve_by"] == day(4)
    rc, out, _ = run(["beliefs", "date", a, "none"], capsys)
    assert rc == 0 and "Removed" in out and "resolve_by" not in raw(term, a)
    rc, _, err = run(["beliefs", "date", a, day(-1)], capsys)
    assert rc == 1 and "passed" in err
    rc, _, err = run(["beliefs", "date", "ch_nope", day(2)], capsys)
    assert rc == 1 and "no belief" in err
    rc, _, err = run(["beliefs", "date", a], capsys)
    assert rc == 2 and "usage" in err


def test_alter_beliefs_due_and_resolve(term, capsys):
    a, b, _ = term["ids"]
    rc, out, _ = run(["beliefs", "due"], capsys)
    assert rc == 0 and "Nothing is due" in out
    alter.main(["beliefs", "date", a, day(0)])
    alter.main(["beliefs", "date", b, day(0)])
    capsys.readouterr()
    rc, out, _ = run(["beliefs", "due"], capsys)
    assert rc == 0 and "2 due to resolve" in out and a in out and b in out and "DUE" in out
    rc, out, _ = run(["beliefs", "resolve", a, "held"], capsys)
    assert rc == 0 and "it held" in out
    assert raw(term, a)["resolution"]["outcome"] == "held"
    assert next(r for r in challenge.records(term["ci"], "ana") if r["id"] == a)["status"] == "held"  # the record is settled too
    rc, out, _ = run(["beliefs", "due"], capsys)
    assert "1 due to resolve" in out and a not in out
    rc, _, err = run(["beliefs", "resolve", a, "held"], capsys)  # the same outcome again: Closed
    assert rc == 1 and "already resolved" in err
    rc, _, err = run(["beliefs", "resolve", b, "maybe"], capsys)
    assert rc == 2 and "usage" in err
    rc, out, _ = run(["beliefs"], capsys)
    assert "2 open beliefs" in out and a not in out


def test_alter_beliefs_due_mentions_the_undated_ones(term, capsys):
    def age(doc):
        for k in term["ids"][:2]:
            doc["beliefs"][k]["created_at"] = (utcnow() - dt.timedelta(days=30)).isoformat()
    edit(term, age)
    rc, out, _ = run(["beliefs", "due"], capsys)
    assert "Nothing is due" in out and "2 open beliefs have no date to resolve" in out


def test_status_says_so_only_when_something_is_due(term, capsys):
    rc, out, _ = run(["status"], capsys)
    assert rc == 0 and "due to resolve" not in out
    alter.main(["beliefs", "date", term["ids"][0], day(0)])
    capsys.readouterr()
    rc, out, _ = run(["status"], capsys)
    assert rc == 0 and "  1 belief is due to resolve: alter beliefs due" in out


def test_the_conversation_prints_the_line_once_at_the_start(term, capsys):
    from pcim import terminal as T
    ci, uid = T._open()
    said = []
    conv = alter.Conversation(ci, uid, None, out=said.append, poll_s=60)
    conv.run(inp=lambda _: (_ for _ in ()).throw(EOFError))
    assert not any("due to resolve" in s for s in said)
    alter.main(["beliefs", "date", term["ids"][0], day(0)])
    said.clear()
    conv = alter.Conversation(ci, uid, None, out=said.append, poll_s=60)
    conv.run(inp=lambda _: (_ for _ in ()).throw(EOFError))
    assert sum("1 belief is due to resolve: alter beliefs due" in s for s in said) == 1


def test_weekly_carries_the_due_line_and_the_undated_count(term, capsys):
    rc, out, _ = run(["weekly"], capsys)
    assert rc == 0 and "due to resolve" not in out and "no date to resolve" not in out
    alter.main(["beliefs", "date", term["ids"][0], day(0)])

    def age(doc):
        doc["beliefs"][term["ids"][1]]["created_at"] = (utcnow() - dt.timedelta(days=30)).isoformat()
    edit(term, age)
    capsys.readouterr()
    rc, out, _ = run(["weekly"], capsys)
    assert "1 belief is due to resolve: alter beliefs due" in out and "1 open belief has no date to resolve" in out


def test_alter_help_lists_the_command():
    assert "alter beliefs" in alter.__doc__ and cli  # the command is in the usage text
