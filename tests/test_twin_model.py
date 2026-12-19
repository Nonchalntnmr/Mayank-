"""The twin's persistent person model (twin_model.py): what the person set or confirmed changes later requests.

Offline. A recording adapter stands in for every model; assertions are on what was decided and sent (mode, directive
text, receipt ids), never on prose."""

import datetime as dt
import json

import pytest

from pcim import modes, twin_model
from pcim.adapters.base import ModelResponse, Usage
from pcim.engine import PersonalCI
from pcim.types import Trust

Q = "Write a Python function that parses the header row of a CSV file"
W = "Write a short blog post introducing our new product to customers"


class Rec:
    can_plan = False

    def __init__(self, model):
        self.provider, self.model, self.prompts = "claude-cli", model, []

    def generate(self, prompt, max_tokens=None):
        self.prompts.append(prompt)
        return ModelResponse(text="ok", usage=Usage(10, 5), cost_usd=0.0, latency_ms=1.0, stop_reason="end_turn",
                             model=self.model, provider="claude-cli")


@pytest.fixture(autouse=True)
def _a_claude_cli_routing_can_see(tmp_path, monkeypatch):
    """The adapters below are recorders, so nothing runs a CLI; routing still asks whether `claude` is on PATH
    (registry.availability). A stand-in executable answers that the same way on every machine, CI included."""
    b = tmp_path / "claude"
    b.write_text("#!/bin/sh\nexit 0\n")
    b.chmod(0o755)
    monkeypatch.setenv("PCIM_CLAUDE_BIN", str(b))


def make(tmp_path, users=("u",)):
    ci = PersonalCI(tmp_path / "data", seed=0)
    for u in users:
        ci.onboard(u, u.upper(), ("claude-cli",))
    recs = {m: Rec(m) for m in ("haiku", "sonnet", "opus")}
    for m, r in recs.items():
        ci.set_adapter("claude-cli", m, r)
    return ci, recs


def sent_text(recs):
    ps = [p for r in recs.values() for p in r.prompts]
    return ps[-1].system + "\n" + ps[-1].user


def explicit(ci, uid, n, mode="learn", task=Q):
    for _ in range(n):
        ci.ask_routed(uid, task, mode=mode, typed_mode=True)


def test_a_confirmed_default_changes_the_mode_and_what_the_model_is_sent(tmp_path):
    ci, recs = make(tmp_path)
    first = ci.ask_routed("u", Q)
    assert first.receipt["intelligence_mode"]["source"] == "default" and "twin" not in first.receipt
    assert modes.LEARN_DIRECTIVE not in sent_text(recs)
    explicit(ci, "u", 5)
    assert twin_model.propose(ci, "u") is None          # learning is off until the person opts in
    twin_model.learn_on(ci, "u")
    p = next(x for x in twin_model.propose(ci, "u") if x["task_type"] == "code")
    assert (p["status"], p["value"], p["evidence"]) == ("proposed", "learn", (5, 5))
    assert ci.resolve_mode("u", Q).source == "default"   # a proposal changes nothing by itself
    assert "twin" not in ci.ask_routed("u", Q).receipt
    ci.memory.confirm("u", p["item_id"])
    later = ci.ask_routed("u", Q)
    md = later.receipt["intelligence_mode"]
    assert (md["mode"], md["source"]) == ("learn", "twin") and "default you set" in md["why"]
    assert later.receipt["twin"]["applied"][0] == {"id": p["item_id"], "dim": "mode_default"}
    assert modes.LEARN_DIRECTIVE in sent_text(recs)
    assert first.receipt["prompt_sha256"] != later.receipt["prompt_sha256"]
    assert ci.ask_routed("u", Q, mode="execute").receipt["intelligence_mode"]["source"] == "request"  # request wins
    # another task type is untouched
    assert ci.ask_routed("u", W).receipt["intelligence_mode"]["source"] == "default"


def test_a_hypothesis_is_shown_and_never_stored_or_applied(tmp_path):
    ci, _ = make(tmp_path)
    twin_model.learn_on(ci, "u")
    explicit(ci, "u", 3)
    props = twin_model.propose(ci, "u")
    assert [(x["status"], x["evidence"], x["item_id"]) for x in props] == [("hypothesis", (3, 3), None)]
    assert not [i for i in ci.memory.all("u") if "twin" in i.tags]
    explicit(ci, "u", 1, mode="execute")      # 3 of 4 is still no pattern
    assert twin_model.propose(ci, "u")[0]["status"] == "hypothesis"


def test_nothing_is_stored_without_the_opt_in_and_opting_out_stops_proposals(tmp_path):
    ci, _ = make(tmp_path)
    explicit(ci, "u", 5)
    assert twin_model.propose(ci, "u") is None and not [i for i in ci.memory.all("u") if "twin" in i.tags]
    twin_model.learn_on(ci, "u")
    assert [e["event"] for e in ci.audit.entries("u") if e["event"].startswith("twin.")] == ["twin.include"]
    twin_model.learn_off(ci, "u")
    assert twin_model.propose(ci, "u") is None
    assert [e["event"] for e in ci.audit.entries("u") if e["event"].startswith("twin.")][-1] == "twin.exclude"


def test_an_inferred_item_is_held_as_a_fact_and_cannot_apply_before_confirmation(tmp_path):
    ci, _ = make(tmp_path)
    twin_model.learn_on(ci, "u")
    explicit(ci, "u", 5)
    iid = twin_model.propose(ci, "u")[0]["item_id"]
    it = ci.store.get_item(iid)
    assert (it.trust, it.kind, it.source) == (Trust.INFERRED, "fact", "twin")
    assert it.provenance["proposed_kind"] == "preference" and it.provenance["evidence"] == [5, 5]
    assert twin_model.mode_for(ci, "u", "code") is None
    assert twin_model.show(ci, "u")["items"][0]["applies"] is False
    ci.memory.confirm("u", iid)
    assert twin_model.mode_for(ci, "u", "code") == ("learn", iid)


def test_a_stated_answer_style_is_pinned_ahead_of_the_budget_and_scoped_by_task_type(tmp_path):
    ci, recs = make(tmp_path)
    for k in range(40):
        ci.remember("u", f"note {k} about csv parsing header python function row {k}", "fact")
    r0 = ci.ask_routed("u", Q, budget_tokens=20)
    item = twin_model.set_stated(ci, "u", "answer_style", "concise", "code").item
    r1 = ci.ask_routed("u", Q, budget_tokens=20)
    assert item.id not in [s["id"] for s in r0.receipt["sent"]]
    assert {"id": item.id, "kind": "preference", "source": "user", "trust": "user_stated", "where": "profile"} \
        in r1.receipt["sent"]
    assert r1.receipt["twin"]["applied"] == [{"id": item.id, "dim": "answer_style"}]
    assert "concise" in sent_text(recs)
    r2 = ci.ask_routed("u", W, budget_tokens=20)
    assert "twin" not in r2.receipt    # the hook is scoped to its task type (ordinary memory selection is not)
    # a style for all kinds of request applies everywhere, and the specific one is listed first
    twin_model.set_stated(ci, "u", "answer_style", "bulleted")
    assert [i.value for i in twin_model.pinned_for(ci, "u", "code")] == ["concise", "bulleted"]
    assert [i.value for i in twin_model.pinned_for(ci, "u", "writing")] == ["bulleted"]


def test_correction_change_of_mind_retraction_and_deletion_each_remove_the_old_effect(tmp_path):
    ci, _ = make(tmp_path)
    a = twin_model.set_stated(ci, "u", "mode_default", "learn", "code").item
    assert twin_model.mode_for(ci, "u", "code") == ("learn", a.id)
    b = twin_model.set_stated(ci, "u", "mode_default", "amplify", "code")          # the person changed their mind
    assert b.superseded == [a.id] and twin_model.mode_for(ci, "u", "code") == ("amplify", b.item.id)
    assert a.id in [i.id for i in ci.memory.as_of("u", a.recorded_at + dt.timedelta(microseconds=1))]
    c = ci.memory.correct("u", b.item.id, "For code requests, my default mode is challenge.", value="challenge")
    assert twin_model.mode_for(ci, "u", "code") == ("challenge", c.item.id)
    assert ci.resolve_mode("u", Q).mode == "challenge"
    ci.memory.retract("u", c.item.id)
    assert twin_model.mode_for(ci, "u", "code") is None and ci.resolve_mode("u", Q).source == "default"
    d = twin_model.set_stated(ci, "u", "mode_default", "learn", "code").item
    assert twin_model.forget(ci, "u", d.id) == [d.id]
    assert ci.store.get_item(d.id) is None and twin_model.mode_for(ci, "u", "code") is None
    assert "twin" not in ci.ask_routed("u", Q).receipt


def test_a_rejected_proposal_is_not_made_again_until_the_evidence_changes(tmp_path):
    ci, _ = make(tmp_path)
    twin_model.learn_on(ci, "u")
    explicit(ci, "u", 5)
    iid = twin_model.propose(ci, "u")[0]["item_id"]
    twin_model.reject(ci, "u", iid)
    assert twin_model.propose(ci, "u")[0]["status"] == "rejected"
    assert twin_model.mode_for(ci, "u", "code") is None
    explicit(ci, "u", 1)                                   # new evidence: a fresh proposal is allowed
    assert twin_model.propose(ci, "u")[0]["status"] == "proposed"


def test_an_unconfirmed_proposal_loses_confidence_with_the_inferred_half_life(tmp_path):
    from pcim.memory import INFERRED_HALF_LIFE_DAYS, effective_confidence
    ci, _ = make(tmp_path)
    twin_model.learn_on(ci, "u")
    explicit(ci, "u", 5)
    it = ci.store.get_item(twin_model.propose(ci, "u")[0]["item_id"])
    hl = INFERRED_HALF_LIFE_DAYS[it.kind]   # held as a fact until confirmed
    later = it.recorded_at + dt.timedelta(days=hl)
    assert effective_confidence(it, later) == pytest.approx(it.confidence / 2, rel=0.01)
    assert 0 < it.confidence < 1


def test_users_do_not_see_each_others_model(tmp_path):
    ci, recs = make(tmp_path, users=("u", "v"))
    twin_model.learn_on(ci, "u")
    explicit(ci, "u", 5)
    iid = twin_model.propose(ci, "u")[0]["item_id"]
    ci.memory.confirm("u", iid)
    sid = twin_model.set_stated(ci, "u", "answer_style", "concise").item.id
    assert twin_model.mode_for(ci, "v", "code") is None and twin_model.pinned_for(ci, "v", "code") == []
    assert twin_model.show(ci, "v") == {"learning": False, "items": []}
    r = ci.ask_routed("v", Q)
    assert r.receipt["intelligence_mode"]["source"] == "default" and "twin" not in r.receipt
    assert sid not in json.dumps(r.receipt) and iid not in json.dumps(r.receipt)
    assert not [i for i in ci.memory.export("v")["items"] if "twin" in i["tags"]]
    with pytest.raises(KeyError):
        ci.memory.confirm("v", iid)
    with pytest.raises(KeyError):
        twin_model.forget(ci, "v", sid)
    assert twin_model.propose(ci, "v") is None
    twin_model.learn_on(ci, "v")
    assert twin_model.propose(ci, "v") == []               # u's requests are not v's evidence
    assert ci.store.get_item(sid) is not None


def test_the_vocabulary_is_closed_and_holds_nothing_sensitive(tmp_path):
    ci, _ = make(tmp_path)
    for dim in ("health", "religion", "politics", "mood", "finances", "orientation", "diagnosis"):
        with pytest.raises(ValueError):
            twin_model.set_stated(ci, "u", dim, "anything")
    for dim, value, tt in (("answer_style", "I take medication", "code"), ("mode_default", "learn", "religion"),
                           ("mode_default", "plan", "code"), ("mode_default", "learn", "all")):
        with pytest.raises(ValueError):
            twin_model.set_stated(ci, "u", dim, value, tt)
    assert set(twin_model.DIMENSIONS) == {"mode_default", "answer_style"}
    assert set(twin_model.DIMENSIONS["answer_style"]) == {"concise", "detailed", "bulleted"}
    # whatever the person types in a request, a proposal's content is a fixed template of mode and task type
    twin_model.learn_on(ci, "u")
    for _ in range(5):
        ci.ask_routed("u", "Write a function; I was diagnosed with a heart condition and I am a Catholic", mode="learn", typed_mode=True)
    assert twin_model.propose(ci, "u")[0]["status"] == "proposed"
    items = [i for i in ci.memory.all("u") if "twin" in i.tags]
    assert items and all(i.content in {f"For {t} requests, my default mode is learn." for t in
                                       ("code", "writing", "research", "planning", "learning")} for i in items)
    blob = json.dumps([i.provenance for i in items]) + json.dumps(twin_model.show(ci, "u"))
    assert "heart" not in blob and "Catholic" not in blob


def test_egress_still_governs_the_styles_and_nothing_reaches_the_model_without_it(tmp_path):
    ci, recs = make(tmp_path)
    item = twin_model.set_stated(ci, "u", "answer_style", "concise").item
    for g in ci.ledger.grants("u"):
        ci.revoke("u", g.id)
    with pytest.raises(Exception):
        ci.ask_routed("u", Q)
    assert not any(r.prompts for r in recs.values())
    ci.onboard("u2", "U2", ("claude-cli",))
    # a twin-sourced item needs its own egress grant; without one it is withheld and reported
    ci2 = PersonalCI(tmp_path / "d2", seed=0)
    ci2.onboard("w", "W", ("claude-cli",))
    r2 = {m: Rec(m) for m in ("haiku", "sonnet", "opus")}
    for m, r in r2.items():
        ci2.set_adapter("claude-cli", m, r)
    twin_model.learn_on(ci2, "w")
    explicit(ci2, "w", 5)
    iid = twin_model.propose(ci2, "w")[0]["item_id"]
    ci2.memory.confirm("w", iid)
    for g in ci2.ledger.grants("w"):
        if g.source == "twin" and g.purpose == "egress":
            ci2.revoke("w", g.id)
    ci2.memory.remember("w", "For code requests, I prefer concise answers.", "preference", key="twin/answer_style/code",
                        value="concise", source="twin", trust=Trust.USER_CONFIRMED, tags=("twin", "dim:answer_style", "tt:code"),
                        pinned=True)
    r = ci2.ask_routed("w", Q)
    assert r.receipt["twin"]["skipped"] and r.receipt["twin"]["skipped"][0]["reason"].endswith(":twin")
    assert all(s["source"] != "twin" for s in r.receipt["sent"])
    assert item.id not in json.dumps(r.receipt)


def test_receipts_and_audit_hold_ids_and_dimension_names_only(tmp_path):
    ci, _ = make(tmp_path)
    twin_model.set_stated(ci, "u", "answer_style", "concise", "code")
    twin_model.set_stated(ci, "u", "mode_default", "learn", "code")
    r = ci.ask_routed("u", Q)
    assert set(r.receipt["twin"]) == {"applied", "skipped"}
    for a in r.receipt["twin"]["applied"]:
        assert set(a) <= {"id", "dim", "value", "trust"}
    assert "twin_model" not in json.dumps(ci.audit.entries("u")) and "prefer concise" not in json.dumps(ci.audit.entries("u"))


def test_the_terminal_verbs(tmp_path, capsys):
    ci, _ = make(tmp_path)
    assert twin_model.cli(ci, "u", ["learn", "on"]) == 0
    assert twin_model.cli(ci, "u", ["set", "answer_style", "bulleted", "writing"]) == 0
    assert twin_model.cli(ci, "u", ["set", "health", "x"]) == 2
    assert twin_model.cli(ci, "u", ["show"]) == 0
    out = capsys.readouterr().out
    assert "Learning: on" in out and "answer_style writing = bulleted" in out
    assert twin_model.cli(ci, "u", ["include", "do"]) is None


# ---- regressions from the privacy cross-examination (docs/omega/17_twin_review.md)
def test_T1_system_and_untyped_requests_are_not_evidence(tmp_path):
    ci, _ = make(tmp_path)
    twin_model.learn_on(ci, "u")
    for _ in range(5):   # an internal caller passes a mode (as challenge.py, plans and weekly --deep do)
        ci.ask_routed("u", Q, mode="amplify")
    assert twin_model.propose(ci, "u") == []
    for _ in range(5):   # the same, but typed by the person: that is evidence, so the flag is the gate
        ci.ask_routed("u", Q, mode="amplify", typed_mode=True)
    assert twin_model.propose(ci, "u")[0]["status"] == "proposed"
    assert twin_model._explicit_modes(make(tmp_path / "b")[0], "u", twin_model.utcnow()) == {}


def test_T1_a_purpose_on_the_route_excludes_the_row_even_when_typed(tmp_path):
    ci, _ = make(tmp_path)
    twin_model.learn_on(ci, "u")
    explicit(ci, "u", 5)
    assert twin_model.propose(ci, "u")[0]["status"] == "proposed"
    ci2, _ = make(tmp_path / "b")
    twin_model.learn_on(ci2, "u")
    orig = ci2.ask

    def with_purpose(*a, **kw):
        kw["route"] = {**(kw.get("route") or {}), "purpose": "weekly-deep"}
        return orig(*a, **kw)
    ci2.ask = with_purpose
    explicit(ci2, "u", 5)
    assert twin_model.propose(ci2, "u") == []


def test_T2_T6_a_correction_with_free_text_is_never_applied_or_sent(tmp_path):
    ci, recs = make(tmp_path)
    it = twin_model.set_stated(ci, "u", "answer_style", "concise", "code").item
    ci.memory.correct("u", it.id, "I am being treated for depression; keep answers concise", value="concise")
    r = ci.ask_routed("u", Q)
    assert "depression" not in sent_text(recs) and r.receipt["twin"]["applied"] == []
    assert r.receipt["twin"]["skipped"][0]["reason"] == "not-templated"
    assert "depression" not in json.dumps(r.receipt["sent"]) and not any(
        s["id"] == it.id or "depression" in s.get("content", "") for s in r.receipt["sent"])
    m = twin_model.set_stated(ci, "u", "mode_default", "learn", "code").item
    ci.memory.correct("u", m.id, "I prefer detailed answers", value="learn")
    assert twin_model.mode_for(ci, "u", "code") is None
    assert all(not r["applies"] for r in twin_model.show(ci, "u")["items"] if r["task_type"] == "code")


def test_T4_an_unconfirmed_proposal_is_never_sent_to_a_vendor(tmp_path):
    ci, recs = make(tmp_path)
    twin_model.learn_on(ci, "u")
    explicit(ci, "u", 5)
    iid = twin_model.propose(ci, "u")[0]["item_id"]
    r = ci.ask_routed("u", Q)
    assert iid not in [s["id"] for s in r.receipt["sent"]] and "my default mode" not in sent_text(recs)
    ci.memory.confirm("u", iid)
    r = ci.ask_routed("u", Q)       # confirmed: it changes the mode, and still is not sent as a note
    assert r.receipt["intelligence_mode"]["source"] == "twin"
    assert iid not in [s["id"] for s in r.receipt["sent"]]


def test_T5_learn_off_withdraws_grants_and_stops_applying_what_learning_proposed(tmp_path):
    ci, _ = make(tmp_path)
    twin_model.learn_on(ci, "u")
    explicit(ci, "u", 5)
    iid = twin_model.propose(ci, "u")[0]["item_id"]
    ci.memory.confirm("u", iid)
    mine = twin_model.set_stated(ci, "u", "mode_default", "challenge", "writing").item
    assert twin_model.mode_for(ci, "u", "code") == ("learn", iid)
    twin_model.learn_off(ci, "u")
    live = [g for g in ci.ledger.grants("u") if g.source == "twin" and g.active(twin_model.utcnow())]
    assert live == []
    assert twin_model.mode_for(ci, "u", "code") is None                      # learned and confirmed: stops applying
    assert twin_model.mode_for(ci, "u", "writing") == ("challenge", mine.id)  # what the person set stays
    assert ci.resolve_mode("u", Q).source == "default"
    twin_model.learn_on(ci, "u")
    assert twin_model.mode_for(ci, "u", "code") == ("learn", iid)


def test_T3_receipts_keep_ids_and_dimension_names_but_no_values_or_reasons(tmp_path):
    ci, _ = make(tmp_path)
    a = twin_model.set_stated(ci, "u", "answer_style", "bulleted", "code").item
    b = twin_model.set_stated(ci, "u", "mode_default", "learn", "code").item
    r = ci.ask_routed("u", Q)
    twin_model.forget(ci, "u", a.id)
    twin_model.forget(ci, "u", b.id)
    stored = ci.store.get_interaction(r.interaction_id)["receipt"]
    blob = json.dumps(stored["twin"]) + stored["intelligence_mode"]["why"]
    assert "bulleted" not in blob and a.id not in stored["intelligence_mode"]["why"] and b.id not in stored["intelligence_mode"]["why"]
    assert {x["dim"] for x in stored["twin"]["applied"]} == {"answer_style", "mode_default"}
    assert all(set(x) == {"id", "dim"} for x in stored["twin"]["applied"])
