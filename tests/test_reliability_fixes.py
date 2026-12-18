"""Fixes after the independent reliability review. Real child processes and real signals; test doubles only.

B1 a server start must not erase a live write's intent; B2 Ctrl-C inside a write settles; B3 the chat path settles;
B4 a killed write's temp files are removed; B5 the run clock stops when the worker dies and is never negative."""
import datetime as dt
import hashlib
import os
import signal
import subprocess
import sys
import time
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


def wait_for(path, timeout=30):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if path.exists():
            return True
        time.sleep(0.05)
    return False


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


def svc_for(agent, ci):
    from pcim.run_service import RunService
    return RunService(ci, agent=agent)


def test_b1_server_start_leaves_a_live_workers_write_alone_and_undo_survives(world):
    worker = child("run_fault", world, {"FAULT_AT": "sleep_after_intent", "SLEEP": "4", "DIE_AFTER": "1"}, wait=False)
    try:
        assert wait_for(world / "intent_done")
        cc, (ci, ws, pid, q, agent, repo) = open_world(world, [])
        assert q.recover()["interrupted"] == 0               # the live worker holds the project lock
        [t] = q.list("u", pid)
        assert t.status == "running" and "intent" in t.result  # untouched, intent intact
        worker.communicate(timeout=60)
        assert worker.returncode == -9
    finally:
        worker.kill()
    assert (repo / "a.txt").read_text() == "v1\n"
    # the worker died after the replace: the next look settles it from the intent, and undo works
    assert q.reconcile_running("u", pid) == {"succeeded": 1, "interrupted": 0}
    t = q.get("u", t.id)
    assert t.status == "succeeded" and t.result["sha256_after"] == hashlib.sha256(b"v1\n").hexdigest()
    assert q.undo("u", t.id)["undone"] and not (repo / "a.txt").exists()


def test_b1_interrupted_unknown_keeps_the_intent_and_a_later_landing_is_proved(world):
    """Even when a reconcile did see the old file (a racing worker not holding the lock), the intent stays."""
    child("run_fault", world, {"FAULT_AT": "before_replace"})
    cc, (ci, ws, pid, q, agent, repo) = open_world(world, [])
    assert q.reconcile_running("u", pid) == {"succeeded": 0, "interrupted": 1}
    [t] = q.list("u", pid)
    assert t.status == "interrupted" and "intent" in t.result
    (repo / "a.txt").write_text("v1\n")                      # the racing worker's replace lands afterwards
    assert q.reconcile_running("u", pid) == {"succeeded": 1, "interrupted": 0}
    assert q.get("u", t.id).status == "succeeded"


def test_b1_recover_still_settles_when_nobody_is_live(world):
    child("run_fault", world, {"FAULT_AT": "after_write"})
    cc, (ci, ws, pid, q, agent, repo) = open_world(world, [])
    q.recover()
    [t] = q.list("u", pid)
    assert t.status == "succeeded" and (repo / "a.txt").read_text() == "v1\n"


def test_b2_ctrl_c_inside_a_write_settles_the_task_and_the_clock(world):
    p = child("run_fault", world, {"FAULT_AT": "sleep_after_write", "SLEEP": "30"}, wait=False)
    try:
        assert wait_for(world / "written")
        p.send_signal(signal.SIGINT)
        p.communicate(timeout=60)
    finally:
        p.kill()
    cc, (ci, ws, pid, q, agent, repo) = open_world(world, [])
    [t] = q.list("u", pid)
    assert t.status == "succeeded" and (repo / "a.txt").exists()   # settled by the interrupt handler, no `running`
    svc = svc_for(agent, ci)
    run = svc.get("u", pid, (world / "rid").read_text())
    assert run["status"] == "interrupted" and not any(a.get("segment_start") for a in run["attempts"])


def test_b2_advance_on_an_interrupted_run_settles_a_task_left_running(world):
    child("run_fault", world, {"FAULT_AT": "after_write"})
    cc, (ci, ws, pid, q, agent, repo) = open_world(world, [])
    svc = svc_for(agent, ci)
    rid = (world / "rid").read_text()
    assert svc.advance("u", pid, rid)["status"] == "interrupted"
    [t] = q.list("u", pid)
    assert t.status == "succeeded"
    # a second look on the already interrupted run is safe and changes nothing further
    assert svc.advance("u", pid, rid)["status"] == "interrupted"


def test_b3_chat_path_settles_a_crashed_write_on_the_next_send(world):
    rc, out = child("chat_fault", world, {"FAULT_AT": "after_write"})
    assert rc == -9, out
    cc, (ci, ws, pid, q, agent, repo) = open_world(world, [{"text": "ok"}])
    assert [t.status for t in q.list("u", pid)] == ["running"]
    sid = agent.open_session("u", pid)
    agent.send("u", pid, "continue", "mock", None, session_id=sid)
    [t] = q.list("u", pid)
    assert t.status == "succeeded" and t.result["reconciled"] is True
    assert q.undo("u", t.id)["undone"]                       # and the person can take it back


def test_b4_temp_files_of_a_killed_write_are_removed_and_named(world):
    rc, out = child("run_fault", world, {"FAULT_AT": "before_replace"})
    assert rc == -9, out
    repo = world / "repo"
    assert [p.name for p in repo.iterdir() if p.name.endswith(".ci-tmp")]
    (repo / ".other.txt.abcdef123456.ci-tmp").write_text("not ours")   # another file's pattern: left alone
    cc, (ci, ws, pid, q, agent, repo) = open_world(world, [])
    svc = svc_for(agent, ci)
    svc.advance("u", pid, (world / "rid").read_text())
    left = sorted(p.name for p in repo.iterdir())
    assert left == [".other.txt.abcdef123456.ci-tmp"]
    [t] = q.list("u", pid)
    assert t.status == "interrupted" and "removed 1 leftover temp file" in t.reason


def test_b5_killed_attempt_stops_the_clock(world):
    child("run_fault", world, {"FAULT_AT": "after_write"})
    cc, (ci, ws, pid, q, agent, repo) = open_world(world, [])
    from pcim.orchestration import active_seconds
    svc = svc_for(agent, ci)
    rid = (world / "rid").read_text()
    svc.advance("u", pid, rid)
    a = svc.get("u", pid, rid)
    first = active_seconds(a)
    assert a["attempts"][-1]["segment_start"] is None
    time.sleep(1.2)
    assert active_seconds(svc.get("u", pid, rid)) == first    # no growth while nobody is working
    svc.reconcile("u", pid, rid, "retry")
    assert active_seconds(svc.get("u", pid, rid)) == first


def test_b5_reconcile_closes_a_segment_the_crash_left_open_and_never_charges_downtime():
    from pcim.orchestration import active_seconds, close_crashed_segments, event, remaining
    now = dt.datetime.now(dt.timezone.utc)
    start = (now - dt.timedelta(hours=9)).isoformat()
    run = {"attempts": [{"status": "interrupted", "started_at": start, "segment_start": start, "active_s": 2.0}],
           "events": [], "limits": {"max_model_steps": 10, "max_tool_calls": 10, "max_seconds": 600},
           "usage": {"steps": 0, "tool_calls": 0}}
    run["events"].append({"at": (now - dt.timedelta(hours=9) + dt.timedelta(seconds=7)).isoformat(), "kind": "x"})
    close_crashed_segments(run)
    assert run["attempts"][0]["segment_start"] is None
    assert round(active_seconds(run)) == 9 and remaining(run)["seconds"] > 500


def test_b5_a_segment_start_in_the_future_never_inflates_the_budget():
    from pcim.orchestration import active_seconds, close_segment
    now = dt.datetime.now(dt.timezone.utc)
    future = (now + dt.timedelta(hours=1)).isoformat()
    a = {"status": "running", "started_at": future, "segment_start": future, "active_s": 5.0}
    assert active_seconds({"attempts": [a]}) == 5.0
    close_segment(a)
    assert a["active_s"] == 5.0


def test_reconcile_message_says_what_to_do_and_settles_a_run_shown_as_interrupted(world):
    child("run_fault", world, {"FAULT_AT": "after_write"})
    cc, (ci, ws, pid, q, agent, repo) = open_world(world, [])
    svc = svc_for(agent, ci)
    rid = (world / "rid").read_text()
    shown = svc.get("u", pid, rid)
    assert shown["status"] == "running" and shown["shown_status"] == "interrupted"
    out = svc.reconcile("u", pid, rid, "accept_receipts")      # the implicit advance settles it first
    assert out["status"] in ("queued", "succeeded", "incomplete")
    with pytest.raises(ValueError, match="only an interrupted run needs reconciliation; this run is"):
        svc.reconcile("u", pid, rid, "accept_receipts")
