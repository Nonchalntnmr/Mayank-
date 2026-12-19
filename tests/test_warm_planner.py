"""The retrieval planner's CLI started while the person types (claude_cli.prewarm, planner.prewarm, Runtime.prewarm,
the view's first keystroke): its start-up is over when the question comes. A started CLI is used only by a call that
matches it in everything, sends nothing until its prompt is written, and one never used is stopped."""

from __future__ import annotations

import json
import queue
import subprocess
import threading
import time
from pathlib import Path

import pytest

from pcim import planner
from pcim.adapters import claude_cli as cc
from pcim.adapters.base import RenderedPrompt, streaming
from pcim.adapters.claude_cli import ClaudeCLIAdapter, ClaudeCLIError
from pcim.engine import PersonalCI
from pcim.horizon import tui
from pcim.horizon.runtime import Runtime

RESULT = {"type": "result", "subtype": "success", "is_error": False, "result": "Hello there.",
          "total_cost_usd": 0.001, "usage": {"input_tokens": 10, "output_tokens": 4}, "session_id": "s1",
          "modelUsage": {"claude-haiku-5-5": {"costUSD": 0.001}}, "stop_reason": "end_turn"}


@pytest.fixture(autouse=True)
def empty_pool():
    cc.stop_warm()
    yield
    cc.stop_warm()


class _Started:
    """A started CLI waiting on stdin."""

    def __init__(self, argv, kw, timeout_first=False):
        self.args, self.kw = argv, kw
        self.given, self.killed, self.returncode = None, False, None
        self._timeout_first = timeout_first
        system_file = argv[argv.index("--system-prompt-file") + 1]
        self.system_file = Path(system_file)
        self.system_at_start = self.system_file.read_text()

    def communicate(self, input=None, timeout=None):
        if self.killed:
            return "", ""
        if self._timeout_first:
            self._timeout_first = False
            raise subprocess.TimeoutExpired(self.args, timeout)
        self.given, self.returncode = input, 0
        return json.dumps(RESULT), ""

    def poll(self):
        return self.returncode

    def kill(self):
        self.killed, self.returncode = True, -9


def _adapter(started, cold, **kw):
    def popen(argv, **k):
        p = _Started(argv, k)
        started.append(p)
        return p

    def run(argv, **k):
        cold.append((argv, k.get("input")))
        return subprocess.CompletedProcess(argv, 0, stdout=json.dumps(RESULT), stderr="")
    return ClaudeCLIAdapter(model="haiku", runner=run, popen=popen, isolate_identity=False, **kw)


def test_a_started_cli_takes_the_prompt_and_answers_as_a_cold_call_would():
    started, cold = [], []
    a = _adapter(started, cold)
    assert a.prewarm("SYS") is True and a.prewarm("SYS") is True
    assert len(started) == 1                                   # one waits; asking again only checks it
    p = started[0]
    assert p.system_at_start == "SYS" and p.args[p.args.index("--output-format") + 1] == "json"
    assert p.given is None                                     # nothing sent before the prompt exists
    r = a.generate(RenderedPrompt(system="SYS", user="the request"))
    assert r.text == "Hello there." and r.cost_usd == 0.001 and r.model == "claude-haiku-5-5"
    assert p.given == "the request" and cold == [] and not cc._WARM
    assert not p.system_file.exists()                          # its files go as a cold call's do


def test_a_call_it_does_not_match_starts_its_own():
    started, cold = [], []
    a = _adapter(started, cold)
    a.prewarm("SYS")
    a.generate(RenderedPrompt(system="OTHER", user="q"))
    assert len(cold) == 1 and started[0].given is None and len(cc._WARM) == 1
    b = _adapter(started, cold, max_budget_usd=0.5)            # any setting that differs: not the same call
    b.generate(RenderedPrompt(system="SYS", user="q"))
    assert len(cold) == 2 and started[0].given is None


def test_another_adapter_with_the_same_settings_takes_it_even_after_its_first_call():
    started, cold = [], []
    a, b = _adapter(started, cold), _adapter(started, cold)
    a.generate(RenderedPrompt(system="x", user="y"))           # a's working directory now exists
    assert a.workdir is not None and b.workdir is None
    a.prewarm("SYS")
    b.generate(RenderedPrompt(system="SYS", user="q"))
    assert started[0].given == "q" and len(cold) == 1
    a.prewarm("SYS")
    a.generate(RenderedPrompt(system="SYS", user="q2"))
    assert started[1].given == "q2" and len(cold) == 1


def test_an_old_or_dead_one_is_stopped_and_the_call_starts_its_own(monkeypatch):
    started, cold = [], []
    a = _adapter(started, cold)
    a.prewarm("SYS")
    monkeypatch.setattr(cc, "WARM_MAX_AGE", -1.0)
    a.generate(RenderedPrompt(system="SYS", user="q"))
    assert started[0].killed and started[0].given is None and len(cold) == 1
    assert not started[0].system_file.exists()
    monkeypatch.setattr(cc, "WARM_MAX_AGE", 90.0)
    a.prewarm("SYS")
    started[1].returncode = 1                                   # it died while waiting
    a.generate(RenderedPrompt(system="SYS", user="q"))
    assert started[1].given is None and len(cold) == 2


def test_a_streamed_call_never_takes_one(monkeypatch):
    started, cold = [], []
    a = _adapter(started, cold)
    a.prewarm("SYS")
    monkeypatch.setattr(a, "_stream", lambda argv, prompt, wd, env, sink: subprocess.CompletedProcess(
        argv, 0, stdout=json.dumps(RESULT), stderr=""))
    with streaming(lambda t: None):
        a.generate(RenderedPrompt(system="SYS", user="q"))
    assert started[0].given is None and len(cc._WARM) == 1


def test_an_injected_runner_alone_never_starts_one():
    a = ClaudeCLIAdapter(model="haiku", runner=lambda *x, **k: pytest.fail("not called"), isolate_identity=False)
    assert a.prewarm("SYS") is False and not cc._WARM


def test_isolation_it_would_refuse_starts_nothing(monkeypatch):
    started, cold = [], []
    a = _adapter(started, cold)
    a.isolate_identity, a.require_isolation = True, True
    monkeypatch.setattr(cc, "sanitized_profile", lambda env=None: None)
    monkeypatch.setattr(a, "identity_isolation", lambda **k: {"status": "unverified", "why": "not measured"})
    assert a.prewarm("SYS") is False and started == [] and not cc._WARM


def test_stop_warm_stops_every_waiting_cli_and_removes_its_files():
    started, cold = [], []
    a = _adapter(started, cold)
    a.prewarm("ONE")
    a.prewarm("TWO")
    assert cc.stop_warm() == 2
    assert all(p.killed and not p.system_file.exists() for p in started) and not cc._WARM


def test_a_warm_call_that_times_out_is_killed_and_says_so():
    started, cold = [], []
    a = _adapter(started, cold)
    a.timeout = 0.1
    a.prewarm("SYS")
    started[0]._timeout_first = True
    with pytest.raises(ClaudeCLIError) as e:
        a.generate(RenderedPrompt(system="SYS", user="q"))
    assert e.value.kind == "timeout" and started[0].killed and not started[0].system_file.exists()


# ------------------------------------------------------------------ the planner and the runtime
class _Target:
    def __init__(self):
        self.systems = []

    def prewarm(self, system):
        self.systems.append(system)
        return True


def test_the_planner_starts_its_own_model_with_its_own_system_prompt():
    t = _Target()
    adapter = type("A", (), {"planner": lambda self: t})()
    assert planner.prewarm(adapter) is True and t.systems == [planner.PLANNER_SYSTEM]
    assert planner.prewarm(object()) is False                   # an adapter that cannot start early
    broken = type("B", (), {"planner": lambda self: (_ for _ in ()).throw(RuntimeError("x"))})()
    assert planner.prewarm(broken) is False                     # never raises: it is only ever an optimisation


@pytest.fixture
def rt(tmp_path, monkeypatch):
    ci = PersonalCI(tmp_path / "data", seed=0)
    ci.onboard("ana", "", ("claude-cli",))
    monkeypatch.setattr(ci.embedder, "planned_retrieval", True, raising=False)
    return Runtime(ci, "ana")


def test_the_runtime_starts_it_only_where_a_question_would_plan_through_the_claude_cli(rt, monkeypatch):
    seen = []
    monkeypatch.setattr(planner, "prewarm", lambda adapter: seen.append(adapter) or True)
    assert rt.prewarm() is False and seen == []                 # nothing stored: nothing to plan for
    rt.ci.remember("ana", "Eigenvalues of a symmetric matrix are real", "fact")
    assert rt.prewarm() is True and isinstance(seen[0], ClaudeCLIAdapter)
    assert rt.prewarm("claude-cli:opus") is True and seen[1].model == "opus"
    assert rt.prewarm("mock:mock-agent") is False and len(seen) == 2
    monkeypatch.setattr(rt.ci.embedder, "planned_retrieval", False, raising=False)
    assert rt.prewarm() is False and len(seen) == 2             # an embedder that cannot plan never plans


def test_the_runtime_starts_nothing_for_a_vendor_the_person_has_not_authorised(tmp_path, monkeypatch):
    ci = PersonalCI(tmp_path / "data", seed=0)
    ci.onboard("ana", "", ("mock",))
    ci.remember("ana", "a fact", "fact")
    monkeypatch.setattr(ci.embedder, "planned_retrieval", True, raising=False)
    monkeypatch.setattr(planner, "prewarm", lambda adapter: pytest.fail("not authorised"))
    assert Runtime(ci, "ana").prewarm() is False


# ------------------------------------------------------------------ the view
def test_typing_a_question_starts_it_once_and_a_command_never_does(monkeypatch):
    app = tui.App(100, 30, depth=24)
    for k in "hello":
        app.key(k)
    assert list(app.jobs.queue) == [("prewarm", None)]
    for _ in range(5):
        app.key("backspace")
    app.key("h")
    assert len(app.jobs.queue) == 1                             # again within PREWARM_EVERY: the pool has one
    app.jobs.queue.clear()
    app._prewarmed_at = time.monotonic() - tui.PREWARM_EVERY - 1
    app.key("ctrl-u")
    for k in "/model haiku":
        app.key(k)
    assert list(app.jobs.queue) == []
    app.key("ctrl-u")
    app.pinned = "claude-cli:opus"
    app.key("w")
    assert list(app.jobs.queue) == [("prewarm", "claude-cli:opus")]


def test_the_worker_starts_it_without_changing_the_screen(rt, monkeypatch):
    calls = []
    monkeypatch.setattr(rt, "prewarm", lambda pinned=None: calls.append(pinned) or True)
    monkeypatch.setattr(tui, "_open_kernel", lambda: None)
    app = tui.App(100, 30, depth=24)
    events: queue.Queue = queue.Queue()
    threading.Thread(target=tui.worker, args=(app, events, lambda: rt), daemon=True).start()
    app.jobs.put(("prewarm", "claude-cli:opus"))
    t0, kinds = time.monotonic(), []
    while time.monotonic() - t0 < 3 and not calls:
        try:
            kinds.append(events.get(timeout=0.1)[0])
        except queue.Empty:
            pass
    time.sleep(0.2)
    while not events.empty():
        kinds.append(events.get_nowait()[0])
    app.jobs.put(("stop", None))
    assert calls == ["claude-cli:opus"] and "idle" not in kinds
