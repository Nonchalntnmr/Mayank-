"""MAYANK answers sooner: measured first, then fixed.

Measured on 2026-12-17 (throwaway demo stores, the installed build):
- opening the view drew at 0.2 s but showed the records only at 4.1 s: every start re-embedded every record
  (1,500 records: 2.4 s) after importing the embedder (3.3 s), and the worker took no question until then;
- every question made two model calls in a row, both on the answering model: a retrieval planner (E2 measured
  planning with Haiku) and the answer, and nothing appeared until the whole answer had arrived (8-16 s).

Now the records come from the vectors the store already holds, meaning space follows in the background, the
planner runs on Haiku (and not at all when there is nothing to find), and the answer is shown as it is written.
These tests pin each of those without a network or a model call.
"""
from __future__ import annotations

import io
import json
import subprocess
import time

import numpy as np
import pytest

from pcim import mayank, planner
from pcim.adapters import claude_cli
from pcim.adapters.base import ModelResponse, RenderedPrompt, Usage, stream_sink, streaming
from pcim.adapters.claude_cli import ClaudeCLIAdapter, ClaudeCLIError
from pcim.engine import PersonalCI
from pcim.horizon import bus, tui
from pcim.horizon.nucleus import Nucleus
from pcim.horizon.runtime import Runtime
from pcim.horizon.session import Session

RESULT = {"type": "result", "subtype": "success", "is_error": False, "result": "Hello there.",
          "total_cost_usd": 0.0123, "usage": {"input_tokens": 10, "output_tokens": 4}, "session_id": "s1",
          "modelUsage": {"claude-opus-5-5": {"costUSD": 0.0123}}, "stop_reason": "end_turn"}


@pytest.fixture
def store(tmp_path):
    ci = PersonalCI(tmp_path / "data", seed=0)
    ci.onboard("ana", "", ("mock",))
    for t in ("Eigenvalues of a symmetric matrix are real", "Canopy cover cools streets at night",
              "Heat study uses monthly Landsat data", "The spectral theorem diagonalizes symmetric matrices"):
        ci.remember("ana", t, "fact")
    return ci


def _kw(ci):
    rt = Runtime(ci, "ana")
    return rt, rt.field_kw()


# ------------------------------------------------------------------ the records at once
def test_the_records_come_without_meaning_space_and_without_the_embedder(store, monkeypatch):
    calls = []
    monkeypatch.setattr(store.embedder, "embed", lambda texts: calls.append(len(texts)) or np.zeros((len(texts), 512)))
    rt, kw = _kw(store)
    mayank._fields.clear()
    f = mayank.field(store, "ana", project=False, **kw)
    assert f["projected"] is False and f["embedder"] is None
    assert len([e for e in f["entities"] if e["kind"] == "memory"]) == 4
    assert all(len(e["xyz"]) == 3 for e in f["entities"])
    assert calls == []                      # no embedder: nothing to import, nothing to wait for
    assert "ana" not in mayank._fields      # only a projected field is cached


def test_meaning_space_uses_the_vectors_the_store_already_holds(store, monkeypatch):
    texts = []
    real = store.embedder.embed
    monkeypatch.setattr(store.embedder, "embed", lambda t: texts.extend(t) or real(t))
    mayank._fields.clear()
    mayank._vectors.clear()
    rt, kw = _kw(store)
    f = mayank.field(store, "ana", **kw)
    assert f["projected"] is True
    memory_text = {e["text"] for e in f["entities"] if e["kind"] == "memory"}
    assert not any(any(m in t for m in memory_text) for t in texts)   # no record was embedded again
    ids, mat = store.memory.embeddings("ana")
    stored = dict(zip(ids, mat))
    got = mayank._entity_vectors(store, "ana", [e for e in f["entities"] if e["kind"] == "memory"])
    for e, v in zip([e for e in f["entities"] if e["kind"] == "memory"], got):
        assert np.allclose(v, stored[e["id"]])


def test_search_still_finds_records_by_meaning_and_by_word(store):
    mayank._fields.clear()
    rt, kw = _kw(store)
    res = mayank.search(store, "ana", "symmetric matrix eigenvalues", **kw)
    label = {e["id"]: e["label"] for e in mayank.field(store, "ana", **kw)["entities"]}
    top = [label[r["id"]] for r in res["results"][:2]]
    assert any("Eigenvalues" in t for t in top) and res["results"][0]["about"]


def test_the_view_holds_the_body_until_meaning_space_is_real(store):
    rt, kw = _kw(store)
    n = Nucleus(120)
    n.load(mayank.build(store, "ana", project=False, **kw))
    n.apply({"kind": "intent", "text": "q"})
    n.apply({"kind": "retrieve", "hits": []})
    for _ in range(40):
        n.step(0.05)
    assert n.form < 0.05                    # provisional points are never shown as meaning
    n.load(mayank.build(store, "ana", **kw))
    for _ in range(60):
        n.step(0.05)
    assert n.form > 0.9                     # the question still morphs once the places are real


def test_the_worker_shows_records_first_and_takes_questions_before_meaning_space(store, monkeypatch):
    import queue
    import threading
    mayank._fields.clear()   # the field cache is per process and per person: start from none
    rt = Runtime(store, "ana")
    gate = threading.Event()
    real = rt.field

    def slow_field(project=True):
        if project:
            gate.wait(5)                    # meaning space is slow; the worker must not wait for it
        return real(project=project)
    monkeypatch.setattr(rt, "field", slow_field)
    monkeypatch.setattr(tui, "_open_kernel", lambda: None)
    app = tui.App(100, 30, depth=24)
    events: queue.Queue = queue.Queue()
    threading.Thread(target=tui.worker, args=(app, events, lambda: rt), daemon=True).start()
    app.jobs.put(("home", None))
    seen, t0 = [], time.monotonic()
    while time.monotonic() - t0 < 4 and seen.count("home") < 2:
        try:
            kind, val = events.get(timeout=0.2)
        except queue.Empty:
            continue
        seen.append(kind)
        if kind == "field":
            assert val["projected"] is False
    assert seen.count("home") >= 2          # the job ran while meaning space was still being built
    gate.set()
    while time.monotonic() - t0 < 8:
        kind, val = events.get(timeout=5)
        if kind == "field":
            assert val["projected"] is True
            break
    app.jobs.put(("stop", None))


# ------------------------------------------------------------------ the planner
class _Fake:
    def __init__(self, model):
        self.model, self.seen = model, []

    def generate(self, prompt, max_tokens=None):
        self.seen.append((prompt.system[:20], stream_sink()))
        return ModelResponse(text='{"queries": ["the person\'s car"]}', usage=Usage(), cost_usd=0.001, latency_ms=1.0,
                             stop_reason="end_turn", model=self.model, provider="claude-cli")


def test_planning_runs_on_the_planner_model_and_is_never_streamed():
    answer, small = _Fake("claude-opus-5-5"), _Fake("claude-haiku-5-5")
    answer.planner = lambda: small
    with streaming(lambda text: None):
        qs, resp = planner.plan_queries(answer, "can I drive five kids to the game")
    assert qs == ["the person's car"] and resp.model == "claude-haiku-5-5"
    assert answer.seen == [] and small.seen[0][1] is None


def test_the_cli_planner_is_haiku_on_the_same_login_unless_told_otherwise(monkeypatch):
    monkeypatch.delenv("PCIM_PLANNER_MODEL", raising=False)
    a = ClaudeCLIAdapter(model="opus", effort="high", runner=lambda *a, **k: None)
    p = a.planner()
    assert p is not a and p.model == "haiku" and p.effort is None and p._run is a._run and p is a.planner()
    assert ClaudeCLIAdapter(model="haiku").planner().model == "haiku"
    monkeypatch.setenv("PCIM_PLANNER_MODEL", "same")
    assert a.planner() is a
    monkeypatch.setenv("PCIM_PLANNER_MODEL", "gpt-9; rm -rf /")   # only a known model name is ever passed on
    assert a.planner() is a


class _Answering(_Fake):
    can_plan = True

    def generate(self, prompt, max_tokens=None):
        super().generate(prompt)
        return ModelResponse(text="an answer", usage=Usage(), cost_usd=0.0, latency_ms=1.0, stop_reason="end_turn",
                             model=self.model, provider="mock")


def test_a_store_with_nothing_to_find_plans_no_searches(tmp_path):
    ci = PersonalCI(tmp_path / "d", seed=0)
    ci.onboard("bo", "", ("mock",))
    ci.embedder.planned_retrieval = True    # as the semantic embedder: planning on
    ci.set_adapter("mock", None, _Answering("a-model"))   # the offline double cannot plan; this one can
    calls = []
    real = planner.plan_queries
    import pcim.engine as engine
    orig = engine.plan_queries
    engine.plan_queries = lambda ad, task: calls.append(task) or real(ad, task)
    try:
        ci.ask("bo", "what is 2 + 2")
        assert calls == []                  # nothing stored: no planning call
        ci.remember("bo", "I drive a minivan with seven seats", "fact")
        ci.ask("bo", "can I take five kids to the game")
        assert calls == ["can I take five kids to the game"]
    finally:
        engine.plan_queries = orig


# ------------------------------------------------------------------ the answer as it is written
class _Proc:
    """A claude CLI started with Popen that prints stream-json."""

    def __init__(self, lines, rc=0, hang=False):
        self.stdin = io.StringIO()
        self._lines, self.returncode, self._hang = lines, None, hang
        self.stderr = io.StringIO("")
        self.killed = False
        self._rc = rc

    @property
    def stdout(self):
        for line in self._lines:
            if self.killed:
                return
            yield line + "\n"
        while self._hang and not self.killed:
            time.sleep(0.01)

    def wait(self, timeout=None):
        self.returncode = -9 if self.killed else self._rc
        return self.returncode

    def poll(self):
        return self.returncode

    def kill(self):
        self.killed = True


def _delta(text):
    return json.dumps({"type": "stream_event", "event": {"type": "content_block_delta",
                                                         "delta": {"type": "text_delta", "text": text}}})


def _adapter(proc, seen):
    def popen(argv, **kw):
        seen["argv"] = argv
        seen["env"] = kw["env"]
        return proc
    return ClaudeCLIAdapter(model="opus", runner=lambda *a, **k: pytest.fail("a stream must not use the runner"),
                            popen=popen, isolate_identity=False)


def test_the_answer_is_shown_as_it_is_written_and_the_result_is_unchanged():
    lines = [json.dumps({"type": "system", "subtype": "init"}), _delta("Hel"), _delta("lo "), _delta("there."),
             json.dumps({"type": "assistant"}), json.dumps(RESULT)]
    seen, shown = {}, []
    a = _adapter(_Proc(lines), seen)
    with streaming(shown.append):
        r = a.generate(RenderedPrompt(system="s", user="u"))
    assert shown == ["", "Hel", "Hello ", "Hello there."]
    assert r.text == "Hello there." and r.cost_usd == 0.0123 and r.model == "claude-opus-5-5"
    assert r.usage.input_tokens == 10 and r.usage.output_tokens == 4
    argv = seen["argv"]
    assert argv[argv.index("--output-format") + 1] == "stream-json"
    assert "--verbose" in argv and "--include-partial-messages" in argv
    for flag in ("--tools", "--strict-mcp-config", "--setting-sources", "--no-session-persistence"):
        assert flag in argv                 # streaming changes how the CLI prints, never what it may do


def test_without_a_window_or_with_an_injected_runner_nothing_streams():
    calls = []

    def run(argv, **kw):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 0, stdout=json.dumps(RESULT), stderr="")
    a = ClaudeCLIAdapter(model="opus", runner=run, isolate_identity=False)
    with streaming(lambda t: pytest.fail("an injected runner sees every call")):
        assert a.generate(RenderedPrompt(system="s", user="u")).text == "Hello there."
    assert calls and calls[0][calls[0].index("--output-format") + 1] == "json"
    seen = {}
    b = _adapter(_Proc([json.dumps(RESULT)]), seen)
    b._popen = None
    b._run = run
    assert b.generate(RenderedPrompt(system="s", user="u")).text == "Hello there."   # no sink: no stream


def test_a_stream_that_errs_or_hangs_fails_like_the_plain_call():
    bad = dict(RESULT, is_error=True, subtype="error_during_execution", result="API Error: 529 overloaded")
    with streaming(lambda t: None), pytest.raises(ClaudeCLIError):
        _adapter(_Proc([_delta("partial"), json.dumps(bad)]), {}).generate(RenderedPrompt(system="s", user="u"))
    with streaming(lambda t: None), pytest.raises(ClaudeCLIError) as e:
        _adapter(_Proc(["not json"], rc=1), {}).generate(RenderedPrompt(system="s", user="u"))
    assert e.value.kind in ("malformed", "unknown") or "without JSON" in str(e.value)
    hung = _Proc([_delta("still")], hang=True)
    a = _adapter(hung, {})
    a.timeout = 0.3
    with streaming(lambda t: None), pytest.raises(ClaudeCLIError) as e:
        a.generate(RenderedPrompt(system="s", user="u"))
    assert e.value.kind == "timeout" and hung.killed


def test_a_stream_without_a_result_reports_only_what_the_cli_said_in_words():
    init = json.dumps({"type": "system", "subtype": "init", "cwd": "/tmp/x", "model": "opus", "session_id": "s"})
    with streaming(lambda t: None), pytest.raises(ClaudeCLIError) as e:
        _adapter(_Proc([init, _delta("half an ans"), "Error: credit balance is too low"], rc=1), {}).generate(
            RenderedPrompt(system="s", user="u"))
    assert "credit balance is too low" in str(e.value) and "session_id" not in str(e.value)


def test_agent_steps_never_stream():
    calls = []

    def run(argv, **kw):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 0, stdout=json.dumps(dict(RESULT, result='{"text": "ok", "tool_calls": []}')),
                                           stderr="")
    a = ClaudeCLIAdapter(model="opus", runner=run, popen=lambda *a, **k: pytest.fail("agent steps do not stream"),
                         isolate_identity=False)
    with streaming(lambda t: None):
        assert a.agent_step("s", [{"role": "user", "content": "x"}], []).text == "ok"


# ------------------------------------------------------------------ the view
def test_partial_text_reaches_this_window_and_is_never_stored(store):
    rt = Runtime(store, "ana")
    got = []
    rt.bus.listen(got.append)
    rt.bus.local("partial", text="Hel", seconds=0.5)
    assert got[-1]["kind"] == "partial" and "seq" not in got[-1]
    assert not [e for e in bus.since(store, "ana", 0)["events"] if e["kind"] == "partial"]
    with pytest.raises(ValueError):
        rt.bus.local("answer", text="x")    # only local kinds may skip the log
    with pytest.raises(ValueError):
        rt.bus.emit("partial", text="x")    # and a local kind is never written


def test_the_runtime_streams_through_the_adapter_and_throttles(store, monkeypatch):
    rt = Runtime(store, "ana")
    shown = []
    rt.bus.listen(lambda e: e["kind"] == "partial" and shown.append(e["text"]))

    def fake_ask(ci, uid, q, first=None, **kw):
        sink = stream_sink()
        for i in range(30):
            sink("word " * (i + 1))
        sink("word " * 40)
        return {"interaction_id": "int_x", "text": "word " * 40, "served_by": "claude-cli:opus", "cost_usd": 0.01,
                "sent": [], "test_double": False, "withheld": []}
    monkeypatch.setattr(mayank, "ask", fake_ask)
    t = rt.ask("tell me words")
    assert shown and len(shown) < 31        # at most about 16 a second
    assert t.first_text_s is not None and t.answer["text"].startswith("word")


def test_the_reducer_shows_partial_then_the_answer_and_a_draft_then_the_objective():
    s = Session()
    s.apply({"kind": "intent", "text": "q", "seq": 1})
    s.apply({"kind": "partial", "text": "Hello", "local": True})
    assert s.turn["partial"] == "Hello"
    s.apply({"kind": "answer", "text": "Hello there.", "served_by": "m", "seq": 2})
    assert "partial" not in s.turn and s.turn["answer"]["text"] == "Hello there."
    s.apply({"kind": "partial", "text": "late", "local": True})
    assert "partial" not in s.turn          # a stray piece never covers the answer
    s.apply({"kind": "intent", "text": "I want a slugify function", "ambition": True, "seq": 3})
    s.apply({"kind": "partial", "objective": True, "readings": ["a slug helper"], "steps": ["write it"], "chars": 90})
    assert s.turn["draft"]["steps"] == ["write it"]
    s.apply({"kind": "objective", "goal": "a slug helper", "status": "ready", "seq": 4})
    assert "draft" not in s.turn


def test_the_view_draws_the_answer_as_it_is_written():
    app = tui.App(100, 32, depth=24)
    app.on_event({"kind": "intent", "text": "what is a slug", "seq": 1})
    app.on_event({"kind": "orchestrate", "chosen": "claude-cli:opus", "fallbacks": [], "seq": 2})
    app.on_event({"kind": "partial", "text": "A slug is the part of a URL", "local": True})
    text = tui.plain(app.draw())
    assert "A slug is the part of a URL" in text and "opus is writing" in text
    app.on_event({"kind": "intent", "text": "I want a slugify function", "ambition": True, "seq": 3})
    app.on_event({"kind": "partial", "objective": True, "readings": ["a slugify helper in textutil.py"],
                  "steps": ["write slugify", "test it"], "chars": 200, "local": True})
    text = tui.plain(app.draw())
    assert "D R A F T" in text and "write slugify" in text and "checks it before it becomes your objective" in text


def test_the_objective_draft_is_read_from_the_unfinished_reply(store, monkeypatch):
    rt = Runtime(store, "ana")
    got = []
    rt.bus.listen(lambda e: e["kind"] == "partial" and got.append(e))
    sink = rt._drafting(rt.turns[-1] if rt.turns else __import__("pcim.horizon.runtime", fromlist=["Turn"]).Turn("x"))
    sink('{"interpretations": [{"goal": "a slug helper", "p": 0.8}, {"goal": "a URL router\\u2019s', )
    time.sleep(0.16)
    sink('{"interpretations": [{"goal": "a slug helper", "p": 0.8}], "steps": [{"id": "s1", "action": "write slugify()"}, '
         '{"id": "s2", "action": "add a te')
    assert got[-1]["readings"] == ["a slug helper"] and got[-1]["steps"] == ["write slugify()"]
