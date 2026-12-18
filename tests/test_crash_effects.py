"""Fix A: a write that landed before a crash is reconciled from its recorded intent, never lost and never repeated.
Real SIGKILL in a child process (tests/crash_child.py); test doubles only, no model."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src"
CHILD = Path(__file__).with_name("crash_child.py")


def child(name, d, env=None, wait=True):
    e = dict(os.environ, PYTHONPATH=str(SRC), PCIM_EMBEDDER="hashing-512", PCIM_HOME=str(d / "home"), **(env or {}))
    p = subprocess.Popen([sys.executable, str(CHILD), name, str(d)], env=e, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, text=True)
    if not wait:
        return p
    out, _ = p.communicate(timeout=60)
    return p.returncode, out


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setenv("PCIM_EMBEDDER", "hashing-512")
    monkeypatch.setenv("PCIM_HOME", str(tmp_path / "home"))
    rc, out = child("setup_auto", tmp_path)
    assert rc == 0, out
    return tmp_path


def open_world(d, script):
    sys.path.insert(0, str(Path(__file__).parent))
    try:
        import crash_child as cc
    finally:
        sys.path.pop(0)
    cc.D = d
    return cc, cc.world(script)


def test_killed_after_write_is_reconciled_not_lost(world):
    rc, out = child("run_crash", world, {"KILL_AFTER_WRITE": "1"})
    assert rc == -9, out
    cc, (ci, ws, pid, q, agent, repo) = open_world(world, [])
    [t] = q.list("u", pid)
    assert t.status == "running" and (repo / "a.txt").read_text() == "v1\n"
    assert q.reconcile_running("u", pid) == {"succeeded": 1, "interrupted": 0}
    t = q.get("u", t.id)
    import hashlib
    assert t.status == "succeeded" and t.result["sha256_after"] == hashlib.sha256(b"v1\n").hexdigest()
    assert t.result["created"] is True and "intent" not in t.public()["result"]
    assert q.undo("u", t.id) == {"undone": True, "path": "a.txt"} and not (repo / "a.txt").exists()
    assert q.reconcile_running("u", pid) == {"succeeded": 0, "interrupted": 0}  # idempotent


def test_killed_before_the_file_changed_is_interrupted(world):
    rc, out = child("run_crash", world, {"KILL_BEFORE_WRITE": "1"})
    assert rc == -9, out
    cc, (ci, ws, pid, q, agent, repo) = open_world(world, [])
    assert not (repo / "a.txt").exists()
    assert q.reconcile_running("u", pid) == {"succeeded": 0, "interrupted": 1}
    [t] = q.list("u", pid)
    assert t.status == "interrupted" and "before the file was changed" in t.reason


def test_file_changed_by_someone_else_is_unknown_not_success(world):
    child("run_crash", world, {"KILL_AFTER_WRITE": "1"})
    (world / "repo" / "a.txt").write_text("someone else\n")
    cc, (ci, ws, pid, q, agent, repo) = open_world(world, [])
    assert q.reconcile_running("u", pid) == {"succeeded": 0, "interrupted": 1}
    assert "outcome unknown" in q.list("u", pid)[0].reason


def test_goal_resume_reconciles_and_does_not_repeat_the_write(world):
    rc, out = child("goal_crash", world, {"KILL_AFTER_WRITE": "1"})
    assert rc == -9, out
    from pcim import goals as G
    cc, (ci, ws, pid, q, agent, repo) = open_world(world, [cc_w(2), {"text": "Changed a.txt. Outcome: reached"}])
    gid = (world / "gid").read_text()
    r = G.GoalRunner(ci, "u", G.here_for(ci, "u", pid), agent=agent, out=lambda s: None)
    g = r.run(gid, resume=True)
    writes = [t for t in q.list("u", pid) if t.tool == "write_file"]
    statuses = sorted(t.status for t in writes)
    assert statuses[0] == "succeeded" and "running" not in statuses  # the crashed write is settled from disk
    first = agent.adapter("mock", None).requests[0]["messages"]
    # the model was handed the real result of the round it never saw, or the resume text names the file
    blob = str(first)
    assert "reconciled" in blob or "a.txt" in blob
    assert g.status != "failed"


def cc_w(i):
    return {"text": "write", "tool_uses": [{"id": f"w{i}", "name": "write_file",
            "input": {"path": "a.txt", "content": "v1\n", "reason": "r"}}]}


def test_crash_inside_a_tool_round_answers_the_saved_round_instead_of_asking_again(world):
    """The assistant's tool_use is saved before any action runs (inflight); the next send answers it from the task."""
    child("goal_crash", world, {"KILL_AFTER_WRITE": "1"})
    cc, (ci, ws, pid, q, agent, repo) = open_world(world, [{"text": "ok"}])
    q.reconcile_running("u", pid)
    sid = agent.open_session("u", pid)
    st = agent._load("u", pid, sid)
    assert st["inflight"] == ["w30"]
    agent.send("u", pid, "continue", "mock", None, session_id=sid)
    msgs = agent.adapter("mock", None).requests[0]["messages"]
    results = [b for m in msgs if isinstance(m["content"], list) for b in m["content"] if b.get("type") == "tool_result"]
    assert len(results) == 1 and results[0]["tool_use_id"] == "w30" and not results[0].get("is_error")
    assert agent._load("u", pid, sid)["inflight"] is None
