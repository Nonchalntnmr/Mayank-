"""A cancel reaches a test run wherever it runs. The run's own process holds the channel that stops it; a cancel from
another (the terminal, the server, a goal worker) leaves a stop request the run checks every second. Before, that
cancel was audited and the tests ran on to their timeout. Throwaway homes only."""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from pcim.engine import PersonalCI
from pcim.governor import Governor
from pcim.tasks import TaskQueue
from pcim.workspace import Workspace

SRC = Path(__file__).resolve().parents[1] / "src"


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("PCIM_EMBEDDER", "hashing-512")
    home = tmp_path / "home"
    ci = PersonalCI(home, seed=0)
    ci.onboard("u", "", ("mock",))
    repo = tmp_path / "repo"
    repo.mkdir()
    ws = Workspace(ci)
    p = ws.create_project("u", "P")
    ws.authorize_workspace("u", p.id, str(repo), run_argv=[sys.executable, "-c", "import time; time.sleep(60)"])
    return home, ws, TaskQueue(ws, Governor(ws)), p


def test_a_cancel_from_another_process_stops_a_running_test_within_seconds(env):
    home, ws, q, p = env
    t = q.propose("u", p.id, "run_tests", {"reason": "r"})
    assert t.status == "awaiting_approval"
    runner = threading.Thread(target=q.approve, args=("u", t.id), daemon=True)
    started = time.monotonic()
    runner.start()
    while q.get("u", t.id).status != "running":
        assert time.monotonic() - started < 20, "the test run never started"
        time.sleep(0.05)
    other = ("import os, sys; from pathlib import Path; os.environ['PCIM_EMBEDDER'] = 'hashing-512'\n"
             "from pcim.engine import PersonalCI; from pcim.governor import Governor\n"
             "from pcim.tasks import TaskQueue; from pcim.workspace import Workspace\n"
             "w = Workspace(PersonalCI(Path(sys.argv[1]))); TaskQueue(w, Governor(w)).cancel('u', sys.argv[2])\n")
    env_ = {**os.environ, "PYTHONPATH": os.pathsep.join([str(SRC), os.environ.get("PYTHONPATH", "")])}
    subprocess.run([sys.executable, "-c", other, str(home), t.id], env=env_, check=True, timeout=60)
    asked = time.monotonic()
    runner.join(timeout=20)
    assert not runner.is_alive(), "the cancel from the other process did not stop the tests"
    assert time.monotonic() - asked < 10                     # a second's poll, and the group's exit
    got = q.get("u", t.id)
    assert got.status == "cancelled"
    assert not list((home / "test-runs").glob("*.stop"))     # the stop request outlives no run


def test_a_cancel_in_the_same_process_still_stops_at_once(env):
    _, _, q, p = env
    t = q.propose("u", p.id, "run_tests", {"reason": "r"})
    runner = threading.Thread(target=q.approve, args=("u", t.id), daemon=True)
    runner.start()
    started = time.monotonic()
    while q.get("u", t.id).status != "running":
        assert time.monotonic() - started < 20
        time.sleep(0.05)
    q.cancel("u", t.id)
    runner.join(timeout=20)
    assert not runner.is_alive() and q.get("u", t.id).status == "cancelled"
