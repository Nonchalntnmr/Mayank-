"""pcim.invest.clarify: a question is asked only when the answer changes which side leads (value of information, via
intent.should_clarify). Fictional fixtures; the variant that makes one side lead everywhere is built by editing a copy."""
import pytest

from invest_support import BMD, NWQ, Q, folder, run
from pcim.invest import clarify, run as R

DOMINANT = {"prices.md": [("Northwind Quillworks share price: 52.40", "Northwind Quillworks share price: 20.00")],
            "bmd_q3_filing_excerpt.md": [("| Gross profit | 125.3 |", "| Gross profit | 100.0 |")]}


def test_the_fixture_asks_one_question_about_the_basis_and_none_about_the_horizon(tmp_path, monkeypatch):
    with pytest.raises(R.NeedsAnswer) as e:
        run(tmp_path, monkeypatch, yes=False)
    assert [q.slot for q in e.value.questions] == ["metric_basis"]
    assert e.value.questions[0].voi > clarify.COST


def test_when_one_side_leads_everywhere_nothing_is_asked_and_the_memo_says_why(tmp_path, monkeypatch):
    r = run(tmp_path, monkeypatch, edits=DOMINANT, yes=False)
    assert r["interp"] and {row[h]["leader"] for row in r["interp"].values() for h in row} == {"a"}
    assert not any(a.changes_outcome for a in r["assumptions"])
    assert all("so it was not asked" in a.why or "only option" in a.why for a in r["assumptions"])


def test_at_most_two_questions_and_yes_records_defaults_first(tmp_path, monkeypatch):
    r = run(tmp_path, monkeypatch)
    assert r["values"]["metric_basis"] == "valuation-led" and r["values"]["horizon"] == 12
    a = next(a for a in r["assumptions"] if a.slot == "metric_basis")
    assert a.source == "default" and a.changes_outcome
    from pcim.invest import memo
    text = memo.render(r)
    assert text.index("Read first") < text.index("## Summary")
    assert len(clarify.MAX_QUESTIONS * [0]) == 2


def test_a_given_slot_is_not_asked_and_an_answer_is_recorded_as_asked(tmp_path, monkeypatch):
    r = run(tmp_path, monkeypatch, yes=False, given={"metric_basis": "growth-led"})
    assert r["leader"] == "a" and next(a for a in r["assumptions"] if a.slot == "metric_basis").source == "user"
    r = run(tmp_path, monkeypatch, yes=False, answer=lambda q: "quality-led")
    assert next(a for a in r["assumptions"] if a.slot == "metric_basis").source == "asked"


def test_the_horizon_is_asked_when_it_flips_the_leader(tmp_path, monkeypatch):
    with pytest.raises(R.NeedsAnswer) as e:
        run(tmp_path, monkeypatch, yes=False, given={"metric_basis": "quality-led"})
    assert [q.slot for q in e.value.questions] == ["horizon"]


def test_a_saved_confirmed_answer_removes_the_question_next_time(tmp_path, monkeypatch):
    monkeypatch.setenv("PCIM_HOME", str(tmp_path / "home"))
    d = folder(tmp_path)
    r = R.run_memo(d, Q, given={"metric_basis": "growth-led"}, yes=True, save=True)
    r2 = R.run_memo(d, Q, yes=False, save=False)            # no flag, no --yes: the saved answer is the prior
    a = next(a for a in r2["assumptions"] if a.slot == "metric_basis")
    assert a.value == "growth-led" and a.source == "saved" and r["id"] == r2["id"]


def test_voi_is_zero_when_every_option_gives_the_same_leader():
    voi, leaders = clarify.voi_for("x", [1, 2, 3], lambda o: "a", {})
    assert voi == 0 and set(leaders) == {"a"}
    voi, _ = clarify.voi_for("x", [1, 2, 3], lambda o: {1: "a", 2: "b", 3: "none"}[o], {})
    assert abs(voi - 2 / 3) < 1e-9


def test_subject_is_found_in_the_question():
    assert clarify.subject_of(Q, [BMD, NWQ]) == NWQ
    assert clarify.subject_of("which is better?", [BMD, NWQ]) is None
