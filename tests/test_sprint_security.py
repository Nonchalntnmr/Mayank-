"""What must not leave, and what an approval covers: regressions found by the 2026-12-24 audit."""
import pytest

from pcim import alter, front, vault
from pcim.engine import PersonalCI
from pcim.mayank import citations
from pcim.types import Sensitivity
from test_alter_goals import CHECK, env  # noqa: F401  (fixture)


@pytest.mark.parametrize("start,nl", [("", "\n"), ("", "\r\n"), ("\ufeff", "\n"), ("\ufeff", "\r\n")])
def test_a_private_note_is_private_however_it_was_saved(tmp_path, start, nl):
    text = start + nl.join(["---", "private: true", "---", "See doi 10.1234/secret.1", ""])
    assert vault.is_private(vault.parse_fm(text)[0])
    (tmp_path / "n.md").write_bytes(text.encode())
    (tmp_path / "open.md").write_text("See doi 10.1234/open.1\n")
    asked = []

    def get(url, *a, **k):
        asked.append(url)
        return {"message": {"items": []}}
    r = alter.research_scan([str(tmp_path)], get=get)
    assert r["private"] == 1 and r["dois"] == 1
    assert asked and not any("secret" in u for u in asked)


def test_a_doi_in_a_sensitive_note_is_not_looked_up(tmp_path):
    ci = PersonalCI(tmp_path / "d", seed=0)
    ci.onboard("u", "U", providers=("mock",))
    ci.remember("u", "Our plan rests on doi 10.1234/open.1")
    ci.remember("u", "My diagnosis is described in doi 10.1234/secret.1", sensitivity=Sensitivity.SENSITIVE)
    assert set(citations(ci, "u")) == {"10.1234/open.1"}


@pytest.mark.parametrize("change", ["root", "command", "nothing"])
def test_autonomy_ends_when_the_folder_or_command_it_was_given_for_changes(env, tmp_path, change):  # noqa: F811
    ci, ws, p, repo, here = env
    ws.grant_autonomy("u", p.id, ["write_file"])
    other = tmp_path / "other"
    other.mkdir()
    ws.authorize_workspace("u", p.id, str(other if change == "root" else repo),
                           run_argv=["pytest"] if change == "command" else CHECK, allow_write=True)
    assert bool(ws.active_auths("u", p.id, "autonomous")) is (change == "nothing")


def test_an_objective_is_planned_and_never_run_and_a_question_is_not_one(tmp_path, monkeypatch):
    from pcim import intent_compiler as ic
    ci = PersonalCI(tmp_path / "d", seed=0)
    ci.onboard("u", "U", providers=("mock",))
    seen = []
    monkeypatch.setattr(ic, "compile_intent", lambda ci, uid, text, **k: seen.append(text) or {
        "id": "i1", "status": "needs_answers", "text": text, "spec": {}, "gate": {}})
    monkeypatch.setattr(ic, "render", lambda rec: "a plan")
    r = front.objective_request("I want to run a 10k in May", {"route": "objective", "why": "w"},
                                front.Out(as_json=True), ci=ci, uid="u")
    assert seen == ["I want to run a 10k in May"]
    assert r["exit"] == front.NEEDS_YOU and not r["done"]
    r = front.objective_request("I want x", {"route": "objective", "why": "w"}, front.Out(as_json=True), dry=True, ci=ci, uid="u")
    assert len(seen) == 1 and r["status"] == "dry run"


def test_help_is_short_and_the_whole_reference_is_one_word_away(capsys):
    assert front.main(["--help"]) == 0
    short = capsys.readouterr().out
    assert len(short.splitlines()) <= 20 and "help --all" in short
    assert front.main(["help", "--all"]) == 0
    assert len(capsys.readouterr().out) > 3 * len(short)
