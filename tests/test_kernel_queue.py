"""Background runs (`mayank do "..." --background`, kernel/queue.py): a durable queue in kernel.db, one worker whose
liveness is an OS lock, resume after an interruption, and a notification that carries no instruction or answer."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from pcim.kernel import queue, telemetry
from pcim.kernel.runtime import Kernel

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture
def home(tmp_path, monkeypatch):
    h = tmp_path / "home"
    monkeypatch.setenv("PCIM_HOME", str(h))
    monkeypatch.setenv("PCIM_EMBEDDER", "hashing-512")
    monkeypatch.setenv("MAYANK_NOTIFY", "0")
    yield h
    telemetry.forget(h)


def work(home, told=None):
    """The worker, in this process: the kernel it opens is the real one; what it would tell the person is kept."""
    told = [] if told is None else told
    return queue.work(home, tell=lambda title, text: told.append((title, text))), told


def test_a_queued_job_runs_once_in_order_its_run_has_the_jobs_id_and_the_notice_carries_no_text(home):
    k = Kernel.open(home)
    a = queue.enqueue(k.store, "what is 15% of 80")
    b = queue.enqueue(k.store, "what is 2 + 2")
    assert queue.ahead(k.store, b) == 1 and queue.counts(k.store) == {"queued": 2}
    ran, told = work(home)
    assert ran == 2
    ja, jb = queue.job(k.store, a), queue.job(k.store, b)
    assert (ja["status"], ja["outcome"], ja["attempts"]) == ("done", "verified", 1)
    assert ja["started"] <= jb["started"]                                   # first in, first run
    r = k.store.run(ja["run"])
    assert r["answer"].strip() == "12" and r["instruction"] == "what is 15% of 80"
    assert [t for _, t in told] == [f"verified · {a} · mayank queue show {a}", f"verified · {b} · mayank queue show {b}"]
    assert work(home)[0] == 0                                               # nothing runs twice


def test_the_instruction_is_sealed_at_rest_and_the_status_is_not(home):
    import sqlite3
    k = Kernel.open(home)
    queue.enqueue(k.store, "the secret canopy plan")
    raw = sqlite3.connect(home / "kernel" / "kernel.db").execute("SELECT status, body FROM queue").fetchall()
    assert raw[0][0] == "queued" and b"canopy" not in raw[0][1]
    assert queue.pending(home) == 1                                         # counted without the key


def test_a_job_left_running_with_no_worker_is_put_back_once_then_failed(home):
    k = Kernel.open(home)
    j = queue.enqueue(k.store, "what is 2 + 2")
    queue._claim(k.store)                                                   # a worker took it, then died: no lock is held
    assert queue.shown_status(queue.job(k.store, j), queue.is_live(home)).startswith("interrupted")
    run1 = queue.job(k.store, j)["run"]
    k.store.add_run(run1, "what is 2 + 2", "do")                            # its run had begun
    assert queue.recover(k.store) == [(j, "queued")]
    assert k.store.run(run1)["status"] == "interrupted"
    queue._claim(k.store)                                                   # the second attempt dies too
    assert queue.recover(k.store) == [(j, "failed")]
    assert queue.job(k.store, j)["outcome"] == "interrupted 2 times"
    assert work(home)[0] == 0                                               # a failed job is not run
    assert queue.retry(k.store, j) == "queued" and work(home)[0] == 1       # the person can ask again
    assert queue.job(k.store, j)["outcome"] == "verified"


def test_a_job_authorised_to_act_is_never_run_again_by_itself(home):
    k = Kernel.open(home)
    j = queue.enqueue(k.store, "what is 2 + 2", yes=True)
    queue._claim(k.store)
    ran, _ = work(home)                                                     # the next worker recovers it, and runs nothing
    assert ran == 0 and queue.job(k.store, j)["status"] == "interrupted"
    assert "may have acted" in queue.job(k.store, j)["outcome"]
    assert queue.pending(home) == 0                                         # nothing starts a worker for it
    assert queue.retry(k.store, j) == "queued" and work(home)[0] == 1


def test_a_live_worker_is_seen_through_its_lock_and_a_second_worker_does_nothing(home):
    k = Kernel.open(home)
    j = queue.enqueue(k.store, "what is 2 + 2")
    holder = subprocess.Popen([sys.executable, "-c", "import fcntl,sys,time\nf=open(sys.argv[1],'a')\n"
                               "fcntl.flock(f,fcntl.LOCK_EX)\nprint('held',flush=True)\ntime.sleep(60)",
                               str(queue._lock_path(home))], stdout=subprocess.PIPE, text=True)
    try:
        assert holder.stdout.readline().strip() == "held"
        assert queue.is_live(home)
        queue._claim(k.store)
        assert queue.shown_status(queue.job(k.store, j), True) == "running"
        assert work(home)[0] == 0 and queue.job(k.store, j)["status"] == "running"   # not taken from the live worker
        assert queue.ensure_worker(home) is None
    finally:
        holder.kill()
        holder.wait()
    assert not queue.is_live(home)                                          # the OS let go when the holder died


def test_cancel_stops_a_queued_job_and_says_plainly_it_cannot_stop_a_running_one(home):
    k = Kernel.open(home)
    a = queue.enqueue(k.store, "what is 2 + 2")
    b = queue.enqueue(k.store, "what is 3 + 3")
    assert queue.cancel(k.store, a) == "cancelled"
    queue._claim(k.store)
    assert queue.cancel(k.store, b).startswith("running: a run in progress cannot be stopped")
    assert queue.cancel(k.store, "job_nope") == "no such job"
    assert queue.cancel(k.store, a) == "already cancelled"
    queue.recover(k.store)
    assert work(home)[0] == 1 and queue.job(k.store, a)["status"] == "cancelled" and queue.job(k.store, a)["run"] is None


def test_a_job_queued_while_the_worker_finishes_is_not_stranded(home):
    """A job queued while the worker is ending another finds the lock held, so it starts no new worker: the worker
    that holds the lock runs it (and looks once more after letting go, for one queued in that last moment)."""
    k = Kernel.open(home)
    queue.enqueue(k.store, "what is 2 + 2")
    late = []

    def tell(title, text):                                                   # during the first job's end, a second is queued
        if not late:
            late.append(queue.enqueue(k.store, "what is 3 + 3"))
            assert queue.ensure_worker(home) is None                       # the lock is held: no worker is started
    assert queue.work(home, tell=tell) == 2
    assert queue.job(k.store, late[0])["outcome"] == "verified"


def test_a_job_that_raises_fails_alone_and_the_queue_goes_on(home):
    k = Kernel.open(home)
    bad = queue.enqueue(k.store, "what is 2 + 2", files="/nonexistent/folder/for/this/test")
    good = queue.enqueue(k.store, "what is 3 + 3")

    def open_kernel():
        kk = Kernel.open(home)
        real = kk.run

        def run(text, **kw):
            if kw.get("files_root"):                                       # it had begun, then raised
                kk.store.add_run(kw["run_id"], text, "do")
                raise RuntimeError("boom")
            return real(text, **kw)
        kk.run = run
        return kk
    assert queue.work(home, open_kernel=open_kernel, tell=lambda *a: None) == 2
    jb = queue.job(k.store, bad)
    assert (jb["status"], jb["outcome"]) == ("failed", "RuntimeError")
    assert k.store.run(jb["run"])["status"] == "failed"                     # its run is not left "running"
    assert queue.job(k.store, good)["outcome"] == "verified"


def test_a_worker_stops_once_kernel_db_is_erased_under_it(home):
    """Erasing the person deletes kernel.db. A worker that opened it runs nothing more from it, and tells no one."""
    k = Kernel.open(home)
    queue.enqueue(k.store, "what is 2 + 2")
    second = queue.enqueue(k.store, "what is 3 + 3")
    told = []

    def open_kernel():
        kk = Kernel.open(home)
        real = kk.run

        def run(text, **kw):
            out = real(text, **kw)
            for name in ("kernel.db", "kernel.db-wal", "kernel.db-shm"):   # erased while the first job ran
                (home / "kernel" / name).unlink(missing_ok=True)
            return out
        kk.run = run
        return kk
    assert queue.work(home, open_kernel=open_kernel, tell=lambda *a: told.append(a)) == 1
    assert told == [] and not (home / "kernel" / "kernel.db").exists()
    assert queue.pending(home) == 0 and second                              # the second job went with the file, unrun


def test_the_notification_passes_its_words_as_arguments_never_as_script(monkeypatch):
    calls = []
    monkeypatch.setenv("MAYANK_NOTIFY", "1")
    monkeypatch.setattr(queue.sys, "platform", "darwin")
    monkeypatch.setattr(queue.shutil, "which", lambda name: "/usr/bin/osascript")
    monkeypatch.setattr(queue.subprocess, "run", lambda argv, **kw: calls.append(argv) or subprocess.CompletedProcess(argv, 0))
    evil = '"; do shell script "touch /tmp/x" --'
    assert queue.notify("MAYANK", evil)
    assert calls == [["osascript", "-e", queue.NOTIFY_SCRIPT, "MAYANK", evil]] and evil not in queue.NOTIFY_SCRIPT
    monkeypatch.setenv("MAYANK_NOTIFY", "0")
    assert not queue.notify("MAYANK", "x") and len(calls) == 1


def test_only_do_and_think_are_queued(home):
    k = Kernel.open(home)
    with pytest.raises(ValueError):
        queue.enqueue(k.store, "x", mode="simulate")


# ------------------------------------------------------------------ the person's data: export and erase
def test_queued_instructions_are_in_the_export_and_erase_takes_the_queue_and_its_files(tmp_path, monkeypatch):
    from pcim.engine import PersonalCI
    monkeypatch.setenv("PCIM_EMBEDDER", "hashing-512")
    monkeypatch.delenv("PCIM_MASTER_KEY", raising=False)
    h = tmp_path / "home"
    ci = PersonalCI(h, seed=0)
    (h / "token").write_text(ci.onboard("ana", "", ("mock",))["api_token"])   # ana is the identity `mayank` runs as
    ci.onboard("ben", "", ("mock",))
    k = Kernel.open(h)
    assert k.uid == "ana"
    j = queue.enqueue(k.store, "the queued canopy question")
    with queue._owner_only(h / "kernel" / "queue.log") as f:
        f.write('{"job": "x"}\n')
    assert ci.export("ben")["mayank"]["queue"] is None                     # not ben's
    exported = ci.export("ana")["mayank"]["queue"]
    assert [(x["id"], x["text"], x["status"]) for x in exported] == [(j, "the queued canopy question", "queued")]
    counts = ci.erase("ana")
    assert counts["kernel_db"] == 1
    assert not (h / "kernel" / "kernel.db").exists() and not (h / "kernel" / "queue.log").exists()
    assert queue.pending(h) == 0


def _holder(home, argv_tag: str):
    """A process holding the worker's lock, its pid in the file as a worker writes it; `argv_tag` is in its command."""
    code = ("import fcntl,os,sys,time\nf=open(sys.argv[1],'r+')\nfcntl.flock(f,fcntl.LOCK_EX)\nf.seek(0);f.truncate();"
            "f.write(str(os.getpid()));f.flush()\nprint('held',flush=True)\ntime.sleep(60)")
    queue._lock_path(home).touch()
    # the tag comes after a long -c program, as the module name comes after a long path to Python: past 80 columns
    p = subprocess.Popen([sys.executable, "-c", code, str(queue._lock_path(home)), argv_tag], stdout=subprocess.PIPE, text=True)
    assert p.stdout.readline().strip() == "held"
    return p


def test_erase_kills_a_running_worker_so_its_run_does_not_finish(tmp_path, monkeypatch):
    from pcim.engine import PersonalCI
    monkeypatch.setenv("PCIM_EMBEDDER", "hashing-512")
    monkeypatch.delenv("PCIM_MASTER_KEY", raising=False)
    h = tmp_path / "home"
    ci = PersonalCI(h, seed=0)
    (h / "token").write_text(ci.onboard("ana", "", ("mock",))["api_token"])
    queue.enqueue(Kernel.open(h).store, "what is 2 + 2")
    worker = _holder(h, "pcim.kernel.queue")                                 # a worker in the middle of ana's run
    try:
        counts = ci.erase("ana")
        assert counts["kernel_worker"] == 1 and worker.wait(timeout=5) == -9   # killed, not left to finish
        assert not queue.is_live(h) and not (h / "kernel" / "kernel.db").exists()
    finally:
        worker.kill()


def test_only_the_queue_worker_is_ever_killed(home):
    other = _holder(home, "something-else")                                  # holds the lock, but is not the worker
    try:
        assert not queue.stop_worker(home) and other.poll() is None
    finally:
        other.kill()
        other.wait()
    assert not queue.stop_worker(home)                                      # nothing is running: nothing to stop


def test_a_worker_starting_while_its_liveness_is_checked_still_takes_the_lock(home):
    import fcntl
    path = queue._lock_path(home)
    with open(path, "a") as probe:
        fcntl.flock(probe, fcntl.LOCK_SH)                                   # is_live's shared look, held a moment
        t = __import__("threading").Timer(0.3, lambda: fcntl.flock(probe, fcntl.LOCK_UN))
        t.start()
        with queue.worker_lock(home) as held:
            assert held
        t.join()


# ------------------------------------------------------------------ `mayank`, as a person types it
def test_mayank_do_background_returns_at_once_and_a_detached_worker_runs_it(tmp_path):
    env = {**os.environ, "PCIM_HOME": str(tmp_path / "home"), "PCIM_EMBEDDER": "hashing-512", "MAYANK_NOTIFY": "0",
           "PYTHONPATH": str(REPO / "src")}
    run = lambda *a: subprocess.run([sys.executable, "-m", "pcim.kernel.cli", *a], capture_output=True, text=True,
                                    env=env, timeout=120, cwd=tmp_path)
    out = run("do", "what is 15% of 80", "--background", "--json")
    assert out.returncode == 0, out.stderr
    jid = json.loads(out.stdout)["job"]
    for _ in range(120):
        if "done" in run("queue").stdout:
            break
        time.sleep(0.25)
    shown = run("queue", "show", jid).stdout
    assert "done: verified" in shown and "\n12\n" in shown, shown
    assert "worker not running" in run("queue").stdout or queue.is_live(tmp_path / "home")
    log = [json.loads(x) for x in (tmp_path / "home" / "kernel" / "queue.log").read_text().splitlines()]
    assert [x["status"] for x in log] == ["running", "done"] and "15%" not in json.dumps(log)   # ids and statuses only
    assert oct((tmp_path / "home" / "kernel" / "queue.log").stat().st_mode & 0o777) == "0o600"
    assert "background 0 queued · 0 running · 1 done" in run("status").stdout
    refused = run("do", "fix it", "--goal", "--background")
    assert refused.returncode == 2 and "alter goal" in refused.stderr
    refused = run("--no-alter", "do", "what is 2 + 2", "--background")
    assert refused.returncode == 2 and "foreground" in refused.stderr


def test_a_queue_a_reboot_interrupted_carries_on_the_next_time_mayank_is_used(tmp_path):
    h = tmp_path / "home"
    env = {**os.environ, "PCIM_HOME": str(h), "PCIM_EMBEDDER": "hashing-512", "MAYANK_NOTIFY": "0", "PYTHONPATH": str(REPO / "src")}
    k = Kernel.open(h)
    j = queue.enqueue(k.store, "what is 2 + 2")
    queue._claim(k.store)                                                   # running when the computer went down
    k.store.db.close()
    run = lambda *a: subprocess.run([sys.executable, "-m", "pcim.kernel.cli", *a], capture_output=True, text=True,
                                    env=env, timeout=120, cwd=tmp_path)
    assert "interrupted (it resumes" in run("queue").stdout
    run("agents")                                                          # any command starts the worker
    for _ in range(120):
        if "done" in run("queue", "show", j).stdout:
            break
        time.sleep(0.25)
    shown = run("queue", "show", j).stdout
    assert "done: verified · attempt 2" in shown, shown
