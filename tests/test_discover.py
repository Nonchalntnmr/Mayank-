"""Capability discovery (pcim.discover): what MAYANK can do for you that you have not used, only on your evidence.

Each detector is tested three ways: silent without evidence, shown with its numbers when the store holds them,
and silent again once the capability is used. Then the rules that hold for all of them: read-only, never after a
no, strongest evidence first, and every command it names is one `mayank` or its view really handles.
No network, no model call (the mock provider is ALTER's offline test double)."""
from __future__ import annotations

import datetime as dt
import json
import types

import pytest

from pcim import discover, front
from pcim.engine import PersonalCI
from pcim.horizon import bus, tui
from pcim.horizon.runtime import Runtime


@pytest.fixture
def ci(tmp_path):
    c = PersonalCI(tmp_path / "data", seed=0)
    c.onboard("ana", "", ("mock",))
    c.consent("ana", "notes", "store", note="test: notes may be kept, as `mayank research add` asks")
    return c


def ids(ci, **kw) -> list[str]:
    return [f["id"] for f in discover.run(ci, "ana", **kw)["findings"]]


def find(ci, cap: str, **kw) -> dict:
    return next(f for f in discover.run(ci, "ana", **kw)["findings"] if f["id"] == cap)


HERE = types.SimpleNamespace(project_id="prj_demo", name="demo-project")


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


# ------------------------------------------------------------------ nothing without evidence, and nothing written
def test_a_new_store_gets_no_suggestions_and_nothing_is_written(ci):
    before = ci.store.query("SELECT COUNT(*) AS n FROM audit")[0]["n"]
    r = discover.run(ci, "ana", here=HERE, models=3)
    assert r["findings"] == [] and r["failed"] == []
    assert ci.store.query("SELECT COUNT(*) AS n FROM audit")[0]["n"] == before
    assert ci.store.load_policy_state("ana", discover.STATE) is None


# ------------------------------------------------------------------ each detector
def test_calculations_sent_to_a_model_point_to_the_kernel(ci):
    for q in ("what is 15% of 80", "convert 5 km to miles", "Who wrote Middlemarch?"):
        ci.ask("ana", q)
    f = find(ci, "calc")
    assert f["evidence"].startswith("2 of your last 3 requests") and "convert 5 km to miles" in f["evidence"]
    ci.audit.append("ana", "kernel.run", cls="math")
    assert "calc" not in ids(ci)


def test_ambitions_asked_as_questions_point_to_objectives(ci):
    for q in ("I want a script that renames my photos by date", "help me build a budget tracker for my lab",
              "What is a budget?"):
        ci.ask("ana", q)
    f = find(ci, "objective")
    assert f["evidence"].startswith("2 of your last 3 requests asked for something to be done")
    assert f["prefill"].startswith("/plan ") and f["command"].startswith("/plan ")
    ci.audit.append("ana", "plan.compile", plan="plan_x", status="ready")
    assert "objective" not in ids(ci)


def _hand_approved(ci, n: int, risk: str = "low", project: str = "prj_demo") -> None:
    for i in range(n):
        tid = f"tsk_{risk}{i}{project}"
        ci.audit.append("ana", "task.propose", task=tid, project=project, tool="write_file", status="awaiting_approval",
                        requested_by="agent", authorization=None, risk=risk)
        ci.audit.append("ana", "task.approve", task=tid)


def test_low_risk_work_approved_by_hand_points_to_autonomy(ci):
    _hand_approved(ci, 2)
    _hand_approved(ci, 5, risk="medium")
    _hand_approved(ci, 4, project="prj_other")
    assert "autonomy" not in ids(ci, here=HERE)   # two low-risk approvals here; the rest were elsewhere or not low
    for i in range(2, 4):
        ci.audit.append("ana", "task.propose", task=f"tsk_more{i}", project="prj_demo", tool="run_tests",
                        status="awaiting_approval", requested_by="agent", authorization=None, risk="low")
        ci.audit.append("ana", "task.approve", task=f"tsk_more{i}")
    f = find(ci, "autonomy", here=HERE)
    assert "approved 4 low-risk actions in demo-project by hand" in f["evidence"] and f["prefill"] == "/autonomy low"
    assert "autonomy" not in ids(ci)              # outside a project folder it is not offered
    ci.audit.append("ana", "autonomy.grant", project="prj_demo", auth="aut_1", tools=["write_file"], risk_ceiling="low")
    assert "autonomy" not in ids(ci, here=HERE)


def _autonomous_write(ci, status: str = "succeeded") -> None:
    db = ci.store._db
    with ci.store._lock:
        db.execute("INSERT OR IGNORE INTO authorizations(id, user_id, project_id, kind, spec, created_at) "
                   "VALUES ('aut_1','ana','prj_demo','autonomous','{}',?)", (_now(),))
        db.execute("INSERT INTO tasks(id, user_id, project_id, tool, risk, status, requested_by, authorization_id, "
                   "created_at, updated_at, args_ct) VALUES (?, 'ana', 'prj_demo', 'write_file', 'write', ?, 'agent', "
                   "'aut_1', ?, ?, x'00')", (f"tsk_w{status}", status, _now(), _now()))
        db.commit()


def test_writes_made_on_its_own_point_to_undo_and_running_autonomy_to_halt(ci):
    _autonomous_write(ci, "failed")
    assert "undo" not in ids(ci, here=HERE)        # a failed write changed nothing
    _autonomous_write(ci)
    f = find(ci, "undo", here=HERE)
    assert f["evidence"].startswith("MAYANK made 1 write on its own") and f["prefill"] == "/undo"
    assert find(ci, "undo")["first"] == "open mayank in that project's folder"
    h = find(ci, "halt")
    assert h["evidence"] == "You have 1 autonomy grant active." and h["prefill"] == "/halt"
    ci.audit.append("ana", "task.undo", task="tsk_wsucceeded")
    ci.audit.append("ana", "autonomy.halt")
    assert not {"undo", "halt"} & set(ids(ci, here=HERE))


def test_a_revoked_or_expired_grant_needs_no_halt(ci):
    with ci.store._lock:
        ci.store._db.execute("INSERT INTO authorizations(id, user_id, project_id, kind, spec, created_at, expires_at) "
                             "VALUES ('aut_old','ana','prj_demo','autonomous','{}',?, '2001-01-01T00:00:00+00:00')",
                             (_now(),))
        ci.store._db.commit()
    assert "halt" not in ids(ci)


def test_answers_with_records_and_no_verdict_point_to_yes_and_no(ci):
    for t in ("I study heat islands in Austin", "My lab uses Landsat data", "I prefer short answers"):
        ci.remember("ana", t, "fact")
    asked = [ci.ask("ana", q).interaction_id for q in
             ("heat islands Austin data", "Landsat heat study", "short answer on heat", "Austin canopy", "lab Landsat")]
    rows = ci.store.query("SELECT COUNT(*) AS n FROM interactions WHERE user_id='ana' AND x_vector IS NOT NULL "
                          "AND x_vector NOT IN ('null','')")
    if rows[0]["n"] < 5:
        pytest.skip("the offline double carried no context vector here")
    f = find(ci, "outcomes")
    assert "none has a verdict" in f["evidence"] and f["prefill"] is None
    ci.feedback("ana", asked[0], task_success=True)
    assert "outcomes" not in ids(ci)


def _session(ci, *events) -> None:
    b = bus.Bus(ci, "ana", "terminal")
    for kind, data in events:
        b.emit(kind, **data)


def test_unsupported_claims_point_to_a_second_model_only_when_there_is_one(ci):
    _session(ci, ("verify", {"i": 0, "state": "unsupported"}), ("verify", {"i": 1, "state": "unsupported"}),
             ("verify", {"i": 2, "state": "sourced"}))
    assert "check" not in ids(ci, models=1)
    f = find(ci, "check", models=2)
    assert f["evidence"].startswith("2 claims in your recent answers rested on nothing")
    _session(ci, ("orchestrate", {"chosen": "claude-cli:sonnet", "purpose": "second model for the claims"}))
    assert "check" not in ids(ci, models=2)


def test_questions_that_found_nothing_point_to_notes(ci):
    _session(ci, *[("retrieve", {"hits": [], "about": 0}) for _ in range(3)],
             ("retrieve", {"hits": [], "about": 0, "purpose": "search"}))
    f = find(ci, "notes")
    assert f["evidence"] == "3 of your recent questions found nothing of yours to draw on."
    ci.remember("ana", "Canopy cools streets at night", "fact", source="notes")
    assert "notes" not in ids(ci)


def test_notes_never_tested_then_tested_never_watched(ci):
    for i in range(9):
        ci.remember("ana", f"Field note {i}: canopy and heat", "fact", source="notes")
    assert "test" not in ids(ci)
    ci.remember("ana", "Field note 9: canopy and heat", "fact", source="notes")
    f = find(ci, "test")
    assert f["evidence"] == "You keep 10 notes here and have not tested a claim against them."
    ci.audit.append("ana", "mayank.invalidate", n=1)
    assert "test" not in ids(ci)
    w = find(ci, "watch")
    assert w["evidence"] == "You tested 1 claim against your notes and watch none."
    ci.audit.append("ana", "mayank.watch", watch="w1")
    assert "watch" not in ids(ci)


def test_cited_papers_point_to_the_retraction_check(ci):
    ci.remember("ana", "Smith 2020 measured canopy cooling, doi:10.1000/xyz123", "fact", source="notes")
    ci.remember("ana", "See https://doi.org/10.5555/abc.456 for the method", "fact", source="notes")
    f = find(ci, "retractions")
    assert f["evidence"].startswith("Your notes cite 2 papers by DOI") and "Only the DOIs leave" in f["wont"]
    from pcim import mayank
    mayank.retractions_on(ci, "ana")
    assert "retractions" not in ids(ci)


# ------------------------------------------------------------------ the rules for all of them
def test_saying_no_hides_it_for_good_and_is_recorded(ci):
    _session(ci, *[("retrieve", {"hits": [], "about": 0}) for _ in range(3)])
    assert "notes" in ids(ci)
    discover.dismiss(ci, "ana", "notes")
    r = discover.run(ci, "ana")
    assert "notes" not in [f["id"] for f in r["findings"]] and r["dismissed"] == ["notes"]
    assert ci.store.query("SELECT COUNT(*) AS n FROM audit WHERE event='discover.dismiss'")[0]["n"] == 1
    with pytest.raises(ValueError):
        discover.dismiss(ci, "ana", "launch-missiles")


def test_strongest_evidence_comes_first(ci):
    _session(ci, *[("retrieve", {"hits": [], "about": 0}) for _ in range(9)])   # 9 / 3 = 3.0
    for q in ("what is 15% of 80", "convert 5 km to miles"):                      # 2 / 2 = 1.0
        ci.ask("ana", q)
    got = discover.run(ci, "ana")["findings"]
    assert [f["id"] for f in got][:2] == ["notes", "calc"]
    assert got[0]["strength"] == 3.0 and got[1]["strength"] == 1.0


def test_a_detector_that_cannot_read_says_so_and_the_rest_still_run(ci, monkeypatch):
    def broken(s):
        raise RuntimeError("unreadable")
    broken.__name__ = "_calc"
    monkeypatch.setattr(discover, "DETECTORS", (broken,) + discover.DETECTORS[1:])
    _session(ci, *[("retrieve", {"hits": [], "about": 0}) for _ in range(3)])
    r = discover.run(ci, "ana")
    assert r["failed"] == ["calc: RuntimeError"] and "notes" in [f["id"] for f in r["findings"]]


def test_every_command_it_names_is_one_mayank_handles(ci, monkeypatch):
    """Shell commands reach the handler they name; view commands are the view's own."""
    every = []
    for t in ("what is 15% of 80", "convert 5 km to miles", "I want a script that renames my photos by date",
              "help me build a budget tracker for my lab"):
        ci.ask("ana", t)
    for i in range(10):
        ci.remember("ana", f"Field note {i}, doi:10.1000/n{i}", "fact", source="notes")
    _hand_approved(ci, 3)
    _autonomous_write(ci)
    _session(ci, ("verify", {"i": 0, "state": "unsupported"}), ("verify", {"i": 1, "state": "unsupported"}))
    every += discover.run(ci, "ana", here=HERE, models=2)["findings"]
    ci.audit.append("ana", "mayank.invalidate", n=1)
    every += discover.run(ci, "ana", here=HERE, models=2)["findings"]
    seen = {f["id"] for f in every}
    assert {"calc", "objective", "autonomy", "undo", "halt", "check", "test", "watch", "retractions"} <= seen
    calls = []
    from pcim import alter as A
    monkeypatch.setattr(A, "main", lambda argv: calls.append(list(argv)) or 0)
    for f in every + [discover.Finding("notes", "", "", "", "mayank research add ~/path/to/notes", "", 1.0)]:
        cmd = f["command"] if isinstance(f, dict) else f.command
        if cmd.startswith("/"):
            word = cmd[1:].split()[0].rstrip(",")
            assert word in tui.COMMANDS, cmd
            for extra in [w[1:].strip("(),.") for w in cmd.replace("(", " ").split() if w.startswith("/")]:
                assert extra in tui.COMMANDS, cmd
            continue
        if not cmd.startswith("mayank "):
            assert cmd.startswith("type the calculation"), cmd
            continue
        import shlex
        argv = shlex.split(cmd.split("   (")[0].replace("~/path/to/notes", "notes-folder"))[1:]
        calls.clear()
        assert front.main(argv) == 0, cmd
        assert calls and calls[-1][0] == "research", (cmd, calls)
        assert calls[-1][1] in front.RESEARCH | {"test"}, (cmd, calls)
    assert front.main(["permissions", "vault", "on"]) == 0 and calls[-1][:3] == ["permissions", "vault", "on"]


def test_the_front_door_lists_them_and_says_no(ci, monkeypatch, capsys):
    from pcim import terminal as T
    monkeypatch.setattr(T, "_open", lambda: (ci, "ana"))
    _session(ci, *[("retrieve", {"hits": [], "about": 0}) for _ in range(3)])
    assert front.main(["discover"]) == 0
    out = capsys.readouterr().out
    assert "Answers from your own notes  [notes]" in out and "why you: 3 of your recent questions" in out
    assert front.main(["discover", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["findings"][0]["id"] == "notes"
    assert front.main(["discover", "no", "notes"]) == 0
    assert front.main(["discover", "no", "nonsense"]) == 2
    capsys.readouterr()
    assert front.main(["discover"]) == 0 and "Nothing to suggest" in capsys.readouterr().out


# ------------------------------------------------------------------ the view
def test_the_view_shows_them_and_puts_a_command_in_the_composer_without_sending_it(ci):
    _hand_approved(ci, 3)
    app = tui.App(170, 48, depth=24)
    app.discovered = discover.run(ci, "ana", here=HERE)
    assert [f["id"] for f in app.discovered["findings"]] == ["autonomy"]
    app.home = {"goals": [], "waiting": [], "due": [], "recent": [], "running": [], "unread": [], "halted": False}
    home = tui.plain(app.draw())
    assert "Y O U   C O U L D   A L S O" in home and "Let low-risk work go ahead" in home
    app.submit("/discover")
    assert app.mode == "discover" and app.jobs.get_nowait() == ("discover", None)
    text = tui.plain(app.draw())
    assert "why you: You approved 3 low-risk actions" in text and "try: /autonomy low" in text
    assert "it will not: High-risk actions" in text and "nothing was sent" in text
    app.key("tab")
    app.key("enter")
    assert app.buf == "/autonomy low" and app.focus == "composer" and app.jobs.empty()   # put there, never sent
    app.buf, app.cur = "", 0
    app.submit("/discover no 1")
    assert app.jobs.get_nowait() == ("dismiss", "autonomy")
    app.submit("/discover no 7")
    assert app.jobs.empty()


def test_the_runtime_offers_it_with_the_models_it_may_use(ci):
    rt = Runtime(ci, "ana")
    r = rt.discover()
    assert r["findings"] == [] and "ms" in r and r["read"]["recent"] == discover.RECENT
