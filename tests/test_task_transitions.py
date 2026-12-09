"""A task's status changes only from the status it was seen in. A deny or cancel that lands between an approval and the
start of the run means the task never runs, and two approvals at once run it once. Each race is forced
deterministically, at the moment it can happen. Throwaway homes only."""
from __future__ import annotations

import sys
import threading

import pytest

from pcim.engine import PersonalCI
from pcim.governor import Governor
from pcim.tasks import TaskQueue, TaskStateError
from pcim.workspace import Workspace


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("PCIM_EMBEDDER", "hashing-512")
    ci = PersonalCI(tmp_path / "home", seed=0)
    ci.onboard("u", "", ("mock",))
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "notes.txt").write_text("hello\n")
    ws = Workspace(ci)
    q = TaskQueue(ws, Governor(ws))
    p = ws.create_project("u", "P")
    ws.authorize_workspace("u", p.id, str(repo), run_argv=[sys.executable, "-c", "pass"], allow_write=True)
    runs = []
    real = q.executor.run
    q.executor.run = lambda task_id, *a, **k: (runs.append(task_id), real(task_id, *a, **k))[1]
    return q, p, repo, runs


def _write(q, p):
    t = q.propose("u", p.id, "write_file", {"path": "notes.txt", "content": "changed\n", "reason": "test"})
    assert t.status == "awaiting_approval"
    return t


@pytest.mark.parametrize("stop", ["deny", "cancel"])
def test_a_deny_or_cancel_between_approval_and_the_run_means_it_never_runs(env, stop):
    q, p, repo, runs = env
    t = _write(q, p)
    recheck = q.gov.recheck

    def the_person_stops_it_now(*a, **k):                  # the governor's last look, right before the run starts
        getattr(q, stop)("u", t.id)
        return recheck(*a, **k)
    q.gov.recheck = the_person_stops_it_now
    q.approve("u", t.id)
    assert runs == [] and (repo / "notes.txt").read_text() == "hello\n"
    assert q.get("u", t.id).status == {"deny": "denied", "cancel": "cancelled"}[stop]


def test_two_approvals_at_the_same_moment_run_the_task_once(env):
    q, p, repo, runs = env
    t = _write(q, p)
    both_looked = threading.Barrier(2, timeout=10)
    get = q.get

    def get_then_wait(user_id, task_id):                    # both approvals see "awaiting approval" before either acts
        seen = get(user_id, task_id)
        if seen.status == "awaiting_approval" and threading.current_thread().name.startswith("approve"):
            try:
                both_looked.wait()
            except threading.BrokenBarrierError:
                pass
        return seen
    q.get = get_then_wait
    errors = []

    def approve():
        try:
            q.approve("u", t.id)
        except TaskStateError as e:
            errors.append(e)
    threads = [threading.Thread(target=approve, name=f"approve-{i}") for i in range(2)]
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    q.get = get
    assert runs == [t.id] and len(errors) == 1             # one run; the second approval is told the task moved on
    assert q.get("u", t.id).status == "succeeded"


def test_a_denied_task_cannot_be_approved_or_denied_again(env):
    q, p, _, runs = env
    t = _write(q, p)
    q.deny("u", t.id)
    with pytest.raises(TaskStateError):
        q.approve("u", t.id)
    with pytest.raises(TaskStateError):
        q.deny("u", t.id)
    assert runs == [] and q.get("u", t.id).status == "denied"


def test_an_approved_task_still_runs_and_succeeds(env):
    q, p, repo, runs = env
    t = q.approve("u", _write(q, p).id)
    assert t.status == "succeeded" and runs == [t.id] and (repo / "notes.txt").read_text() == "changed\n"


def _used(q, aid):
    return q.store.query("SELECT used_actions FROM authorizations WHERE id=?", (aid,))[0]["used_actions"]


def test_a_one_use_grant_runs_one_task_even_when_two_passed_the_check(env):
    """Both tasks passed the governor's look before either spent the use: only one may run."""
    from pcim.governor import Decision
    q, p, repo, runs = env
    q.ws.set_mode("u", "autonomous")
    aid = q.ws.grant_autonomy("u", p.id, ["write_file"], max_actions=1)
    first = q.propose("u", p.id, "write_file", {"path": "a.txt", "content": "1\n", "reason": "r"})
    assert first.status == "succeeded" and _used(q, aid) == 1
    second = q.propose("u", p.id, "write_file", {"path": "b.txt", "content": "2\n", "reason": "r"})
    q.store.execute("UPDATE tasks SET status='approved', authorization_id=? WHERE id=?", (aid, second.id))
    q.gov.recheck = lambda *a, **k: Decision(action="execute", reason="checked before the other spent the use",
                                             authorization_id=aid)
    q._execute("u", second.id)
    assert runs == [first.id] and not (repo / "b.txt").exists() and _used(q, aid) == 1
    t = q.get("u", second.id)
    assert t.status == "denied" and "no uses left" in t.reason


def test_a_use_counted_for_a_run_that_never_starts_is_given_back(env):
    q, p, _, runs = env
    q.ws.set_mode("u", "autonomous")
    aid = q.ws.grant_autonomy("u", p.id, ["write_file"], max_actions=2)
    consume = q.ws.consume
    stopped = {}

    def count_then_the_person_stops_it(auth_id):            # the deny lands just after the use was counted
        ok = consume(auth_id)
        tid = q.store.query("SELECT id FROM tasks WHERE authorization_id=? AND status='approved'", (auth_id,))[0]["id"]
        stopped["id"] = tid
        q.deny("u", tid)
        return ok
    q.ws.consume = count_then_the_person_stops_it
    q.propose("u", p.id, "write_file", {"path": "a.txt", "content": "1\n", "reason": "r"})
    assert runs == [] and q.get("u", stopped["id"]).status == "denied" and _used(q, aid) == 0


def test_a_check_that_fails_leaves_no_task_stuck_waiting(env):
    q, p, _, runs = env
    t = _write(q, p)

    def broken(*a, **k):
        raise RuntimeError("the governor's store is unreachable")
    q.gov.recheck = broken
    t = q.approve("u", t.id)
    assert runs == [] and t.status == "failed" and "internal error" in t.reason


def test_a_restart_elsewhere_marking_a_live_run_interrupted_does_not_lose_its_outcome(env):
    """Another process starting up marks every running task interrupted. This run was alive and finished: its
    outcome, and the backup that makes it undoable, are recorded."""
    q, p, repo, _ = env
    t = _write(q, p)
    real = q.executor.run

    def run_while_another_process_restarts(task_id, *a, **k):
        q.recover()
        return real(task_id, *a, **k)
    q.executor.run = run_while_another_process_restarts
    t = q.approve("u", t.id)
    assert t.status == "succeeded" and (repo / "notes.txt").read_text() == "changed\n"
    q.undo("u", t.id)                                       # the backup was kept
    assert (repo / "notes.txt").read_text() == "hello\n"


def test_the_same_model_call_proposed_twice_at_once_is_one_task(env):
    q, p, _, _ = env
    both = threading.Barrier(2, timeout=1)
    decide = q.gov.decide

    def decide_after_both_checked(*a, **k):                 # on main both pass the duplicate check before either inserts
        try:
            both.wait()
        except threading.BrokenBarrierError:
            pass
        return decide(*a, **k)
    q.gov.decide = decide_after_both_checked
    got = []
    threads = [threading.Thread(target=lambda: got.append(q.propose(
        "u", p.id, "write_file", {"path": "x.txt", "content": "x\n", "reason": "r"}, session_id="s1", tool_use_id="tu1").id))
        for _ in range(2)]
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    assert len(set(got)) == 1
    assert q.store.query("SELECT COUNT(*) AS n FROM tasks WHERE tool_use_id='tu1'")[0]["n"] == 1
