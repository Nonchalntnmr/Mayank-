"""Approved plans get the identity check goals already had (identity_guard; the whole-system audit of 2026-12-23
found it ran for goals only). Checked: an identifier in a file the plan wrote is reported by label and file, never by
value, with a warning that render shows; a clean file gives none; a check that fails keeps the outcome and says so; a
cancel request is left alone; execute() runs the check on what it returns."""
import contextlib
import json

import pytest

from pcim import plan_exec
from pcim.engine import PersonalCI
from pcim.workspace import Workspace

SECRET = "Zebulon Quux"


@pytest.fixture
def env(tmp_path, monkeypatch):
    marks = tmp_path / "marks.json"
    marks.write_text(json.dumps({"name": SECRET}))
    monkeypatch.setenv("PCIM_IDENTITY_MARKERS", str(marks))
    proj = tmp_path / "proj"
    proj.mkdir()
    monkeypatch.setattr(Workspace, "workspace_auth", lambda self, uid, pid: {"spec": {"root": str(proj)}})
    monkeypatch.setattr(plan_exec, "_plan_tasks", lambda q, uid, pid, rec: [
        {"tool": "write_file", "status": "succeeded", "args": {"path": "test_users.py"}},
        {"tool": "write_file", "status": "denied", "args": {"path": "never.py"}}])
    ci = PersonalCI(tmp_path / "home", seed=0)
    return {"ci": ci, "proj": proj}


def res():
    return {"plan": {"id": "pln_1", "status": "done", "spec": {"levels": [], "steps": []}, "steps_state": {}}, "outcome": "done"}


def test_an_identifier_in_a_written_file_is_reported_by_label_never_by_value(env):
    (env["proj"] / "test_users.py").write_text(f'USER = "{SECRET}"\n')
    out = plan_exec._identity_check(env["ci"], "ana", "prj_1", res())
    assert out["identifiers"] == [{"file": "test_users.py", "labels": ["name"]}]
    assert "1 file(s) this run wrote hold your personal identifiers (name)" in out["identifiers_warning"]
    assert SECRET not in json.dumps(out)
    assert out["identifiers_warning"] in plan_exec.render(out)


def test_a_clean_file_gives_no_warning(env):
    (env["proj"] / "test_users.py").write_text('USER = "test-user"\n')
    out = plan_exec._identity_check(env["ci"], "ana", "prj_1", res())
    assert out["identifiers"] == [] and "identifiers_warning" not in out


def test_a_failed_check_keeps_the_outcome_and_says_so(env, monkeypatch):
    import pcim.identity_guard as ig

    def boom(*a, **kw):
        raise OSError("unreadable")
    monkeypatch.setattr(ig, "scan", boom)
    out = plan_exec._identity_check(env["ci"], "ana", "prj_1", res())
    assert out["outcome"] == "done" and out["identifiers"] == [{"file": "(check failed)", "labels": ["OSError"]}]


def test_a_cancel_request_is_left_alone(env):
    r = {"plan": {"id": "pln_1"}, "outcome": "cancel_requested"}
    assert plan_exec._identity_check(env["ci"], "ana", "prj_1", dict(r)) == r


def test_execute_runs_the_check_on_what_it_returns(env, monkeypatch):
    (env["proj"] / "test_users.py").write_text(f'USER = "{SECRET}"\n')
    monkeypatch.setattr(plan_exec, "plan_lock", lambda ci, pid: contextlib.nullcontext())
    monkeypatch.setattr(plan_exec, "_stop_marker", lambda ci, pid: None)
    monkeypatch.setattr(plan_exec, "_execute_stoppable", lambda *a, **kw: res())
    out = plan_exec.execute(env["ci"], "ana", "pln_1", "prj_1", {"anthropic"})
    assert out["identifiers"] and out["identifiers"][0]["labels"] == ["name"]
