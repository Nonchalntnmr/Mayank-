"""Fix B: recovery of runs and plans after SIGKILL and Ctrl-C. Real signals to child processes; test doubles only."""
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

from test_crash_effects import child, open_world

SRC = Path(__file__).resolve().parents[1] / "src"


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setenv("PCIM_EMBEDDER", "hashing-512")
    monkeypatch.setenv("PCIM_HOME", str(tmp_path / "home"))
    rc, out = child("setup_auto", tmp_path)
    assert rc == 0, out
    return tmp_path


def service(world, script=()):
    from pcim.run_service import RunService
    cc, (ci, ws, pid, q, agent, repo) = open_world(world, list(script))
    return RunService(ci, agent=agent), ws, pid, q, repo


def wait_for(path, timeout=20):
    end = time.monotonic() + timeout
    while not path.exists() and time.monotonic() < end:
        time.sleep(0.05)
    assert path.exists()


def test_sigkill_after_write_run_is_recoverable_without_replay(world):
    rc, out = child("run_crash", world, {"KILL_AFTER_WRITE": "1"})
    assert rc == -9, out
    svc, ws, pid, q, repo = service(world)
    rid = (world / "rid").read_text()
    assert svc.get("u", pid, rid)["shown_status"] == "interrupted"  # status says running; no worker holds the lock
    assert svc.get("u", pid, rid)["status"] == "running"
    run = svc.advance("u", pid, rid)
    assert run["status"] == "interrupted"
    [t] = q.list("u", pid)
    assert t.status == "succeeded" and t.result["reconciled"]  # settled from the disk, not re-run
    for action in (svc.pause, svc.resume):
        with pytest.raises(ValueError, match="reconcile"):
            action("u", pid, rid)
    done = svc.reconcile("u", pid, rid, "accept_receipts")
    assert done["work"][0]["status"] == "succeeded" and done["attempts"][0]["status"] == "succeeded"
    assert done["attempts"][0]["evidence"]["artifacts"][0]["path"] == "a.txt"
    assert len([t for t in q.list("u", pid) if t.tool == "write_file"]) == 1 and (repo / "a.txt").read_text() == "v1\n"


def test_reconcile_retry_closes_the_attempt_and_allows_one_new_attempt(world):
    child("run_crash", world, {"KILL_AFTER_WRITE": "1"})
    svc, ws, pid, q, repo = service(world)
    rid = (world / "rid").read_text()
    svc.advance("u", pid, rid)
    run = svc.reconcile("u", pid, rid, "retry")
    assert run["status"] == "incomplete" and run["attempts"][0]["status"] == "incomplete"
    assert run["attempts"][0]["evidence"]["artifacts"], "the write that landed stays on record"
    assert svc.retry("u", pid, rid, "w1")["status"] == "queued"
    with pytest.raises(ValueError):
        svc.reconcile("u", pid, rid, "retry")  # not interrupted any more


def test_a_killed_run_can_be_cancelled_and_still_lists_its_write(world):
    child("run_crash", world, {"KILL_AFTER_WRITE": "1"})
    svc, ws, pid, q, repo = service(world)
    rid = (world / "rid").read_text()
    run = svc.cancel("u", pid, rid)
    assert run["status"] == "cancelled" and run["attempts"][0]["artifacts_left_on_disk"] == ["a.txt"]
    assert (repo / "a.txt").exists()


def test_a_blocked_run_unblocks_when_the_cause_is_fixed(world):
    svc, ws, pid, q, repo = service(world, [{"text": "done"}])
    run = svc.start("u", pid, "g", {"claude"}, provider="mock", work=[{"id": "w1", "role": "builder", "objective": "o"}])
    assert svc.advance("u", pid, run["id"])["status"] == "blocked"
    run = svc.state.get("u", pid, run["id"])
    run["vendors"] = ["mock"]  # the person grants the vendor
    svc.state.save("u", pid, run["id"], run, run["revision"])
    after = svc.advance("u", pid, run["id"])
    assert after["status"] != "blocked" and after["attempts"]


def test_sigint_during_advance_records_interrupted_not_running(world):
    p = child("run_slow", world, wait=False)
    wait_for(world / "in_model_call")
    p.send_signal(signal.SIGINT)
    out, _ = p.communicate(timeout=30)
    assert p.returncode != 0 and "ADVANCE_RETURNED" not in out
    svc, ws, pid, q, repo = service(world)
    run = svc.get("u", pid, (world / "rid").read_text())
    assert run["status"] == "interrupted" and run["attempts"][0]["status"] == "interrupted"
    assert run["shown_status"] == "interrupted"


def test_sigint_during_a_plan_step_records_the_step_interrupted(world):
    assert child("plan_make", world)[0] == 0
    p = child("plan_slow", world, wait=False)
    wait_for(world / "in_model_call")
    p.send_signal(signal.SIGINT)
    p.communicate(timeout=30)
    from pcim import intent_compiler as ic
    cc, (ci, ws, pid, q, agent, repo) = open_world(world, [])
    rec = ic.get(ci, "u", (world / "plan").read_text())
    assert rec["status"] == "interrupted" and rec["steps_state"]["s1"]["status"] == "interrupted"


# ---- Fix C: a cancel from another process reaches the running worker

def test_run_cancel_from_another_process_stops_the_worker_before_its_next_step(world):
    p = child("run_slow", world, {"SLOW_S": "4"}, wait=False)
    wait_for(world / "in_model_call")
    svc, ws, pid, q, repo = service(world)
    rid = (world / "rid").read_text()
    got = svc.cancel("u", pid, rid)  # the worker holds the project lock: this used to raise LeaseConflict
    assert got.get("cancel_requested") is True
    assert svc.cancel("u", pid, rid).get("cancel_requested") is True
    out, _ = p.communicate(timeout=30)
    assert "ADVANCE_RETURNED" in out
    run = svc.get("u", pid, rid)
    assert run["status"] == "cancelled" and run["work"][0]["status"] == "cancelled"
    assert not [t for t in q.list("u", pid) if t.tool == "write_file"], "no action ran after the cancel"
    assert not (world / "repo" / "a.txt").exists()
    assert svc.state.control_requested("u", pid, rid) is None


def test_a_cancel_requested_while_nothing_is_alive_applies_on_the_next_advance(world):
    svc, ws, pid, q, repo = service(world)
    run = svc.start("u", pid, "g", {"mock"}, provider="mock", work=[{"id": "w1", "role": "builder", "objective": "o"}])
    svc.state.request_control("u", pid, run["id"], "cancel")
    assert svc.advance("u", pid, run["id"])["status"] == "cancelled"


def test_plan_cancel_from_another_process_stops_the_executor(world):
    assert child("plan_make", world)[0] == 0
    p = child("plan_slow", world, {"SLOW_S": "4"}, wait=False)
    wait_for(world / "in_model_call")
    from pcim import intent_compiler as ic
    from pcim import plan_exec as px
    cc, (ci, ws, pid, q, agent, repo) = open_world(world, [])
    plan = (world / "plan").read_text()
    res = px.execute(ci, "u", plan, pid, {"mock"}, provider="mock", agent=agent, cancel=True)
    assert res["outcome"] == "cancel_requested"
    out, _ = p.communicate(timeout=30)
    assert "EXECUTE_RETURNED" in out
    rec = ic.get(ci, "u", plan)
    assert rec["status"] == "cancelled" and rec["steps_state"]["s2"]["status"] == "cancelled"
    assert not px._stop_marker(ci, plan).exists()


# ---- P5: the run clock does not count the wait for the person

@pytest.fixture
def approval_world(tmp_path, monkeypatch):
    monkeypatch.setenv("PCIM_EMBEDDER", "hashing-512")
    monkeypatch.setenv("PCIM_HOME", str(tmp_path / "home"))
    rc, out = child("setup_noauto", tmp_path)
    assert rc == 0, out
    return tmp_path


def _advance_to_approval(world):
    cc, (ci, ws, pid, q, agent, repo) = open_world(world, [
        {"text": "w", "tool_uses": [{"id": "w1", "name": "write_file",
                                      "input": {"path": "a.txt", "content": "v1\n", "reason": "r"}}]}, {"text": "done"}])
    from pcim.run_service import RunService
    svc = RunService(ci, agent=agent)
    run = svc.start("u", pid, "g", {"mock"}, provider="mock", work=[{"id": "w1", "role": "builder", "objective": "o"}])
    run = svc.advance("u", pid, run["id"])
    assert run["status"] == "awaiting_approval"
    return svc, pid, run, repo


def _age(svc, pid, run, minutes):
    import datetime as dt
    shift = dt.timedelta(minutes=minutes)
    stored = svc.state.get("u", pid, run["id"])
    stored["created_at"] = (dt.datetime.fromisoformat(stored["created_at"]) - shift).isoformat()
    for a in stored["attempts"]:
        a["started_at"] = (dt.datetime.fromisoformat(a["started_at"]) - shift).isoformat()
        if a.get("segment_start"):
            a["segment_start"] = (dt.datetime.fromisoformat(a["segment_start"]) - shift).isoformat()
    svc.state.save("u", pid, run["id"], stored, stored["revision"])


def test_waiting_16_minutes_for_an_approval_does_not_exhaust_the_run(approval_world):
    from pcim.orchestration import remaining
    svc, pid, run, repo = _advance_to_approval(approval_world)
    _age(svc, pid, run, 16)  # created and started 16 minutes ago; the attempt itself ran for a moment
    stored = svc.state.get("u", pid, run["id"])
    assert remaining(stored)["seconds"] > 800  # used to be -60: the wait counted
    tid = stored["attempts"][-1]["pending"][0]
    out = svc.resolve("u", pid, run["id"], tid, approve=True)
    assert out["status"] != "exhausted" and out["attempts"][-1]["status"] in ("incomplete", "succeeded")
    assert (repo / "a.txt").read_text() == "v1\n"


def test_approving_after_the_budget_is_spent_returns_an_exhausted_run_never_an_exception(approval_world):
    svc, pid, run, repo = _advance_to_approval(approval_world)
    stored = svc.state.get("u", pid, run["id"])
    stored["usage"]["steps"] = stored["limits"]["max_model_steps"]
    svc.state.save("u", pid, run["id"], stored, stored["revision"])
    tid = stored["attempts"][-1]["pending"][0]
    out = svc.resolve("u", pid, run["id"], tid, approve=True)
    assert out["status"] == "exhausted"
    assert svc.queue.get("u", tid).status == "cancelled" and not (repo / "a.txt").exists()
