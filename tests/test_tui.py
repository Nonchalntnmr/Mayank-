"""The full-screen MAYANK (pcim/tui): the kernel's events that drive it, the protocol that is the only way its state
changes, the core it draws, the answers as objects, and the app end to end on stand-in models."""
import re
import tempfile
import time
from pathlib import Path

import pytest

from pcim.kernel.core import Store
from pcim.kernel.runtime import Kernel, ScriptedModels, verification_summary
from pcim.tui import design as D
from pcim.tui import nucleus, objects
from pcim.tui.app import App
from pcim.tui.protocol import PHASES, SETTLE_S, Core, Turn, apply, settle

ANSI = re.compile(r"\x1b\[[0-9;]*m")


def plain(lines):
    return [ANSI.sub("", ln) for ln in lines]


def kernel(answer, sleep=False, ms=1):
    m = ScriptedModels({"claude-cli:haiku": (1.0, ms, 0.0), "claude-cli:sonnet": (1.0, ms, 0.0)}, answer, seed=3, sleep=sleep)
    return Kernel(Store(Path(tempfile.mkdtemp()) / "kernel.db"), models=m, seed=7, audit=False)


# ------------------------------------------------------------------ the kernel's events
def events_of(k, q):
    seen = []
    unsub = k.bus.subscribe(lambda e: seen.append(e))
    r = k.run(q, allow_models=True, check=True)
    unsub()
    return r, [e for e in seen if e["run"] == r["run"]]


def test_the_answer_is_announced_before_it_is_checked():
    r, ev = events_of(kernel(lambda p: "Canberra"), "What is the capital of Australia?")
    kinds = [e["kind"] for e in ev]
    a, v = kinds.index("answer.ready"), kinds.index("verify.result")
    assert a < v and "model.start" in kinds[a:v]          # the second model is asked only after the answer exists
    assert kinds.index("model.start") < kinds.index("model.call")
    vr = ev[v]["data"]
    assert vr["label"] == "corroborated" and vr["evidence"] is False and vr["second"]["arm"]
    assert ev[a]["data"]["text"] == "Canberra" and r["status"] == "corroborated"


def test_a_computed_answer_is_evidence_and_asks_no_model():
    r, ev = events_of(kernel(lambda p: "x"), "What is 17 × 23?")
    kinds = [e["kind"] for e in ev]
    assert "model.start" not in kinds and "model.call" not in kinds
    vr = next(e["data"] for e in ev if e["kind"] == "verify.result")
    assert vr["label"] == "verified" and vr["evidence"] is True


def test_memory_used_reports_what_was_retrieved_and_how_relevant():
    r, ev = events_of(kernel(lambda p: "Canberra"), "What is the capital of Australia?")
    mem = next(e for e in ev if e["kind"] == "memory.used")
    assert mem["agent"] == "Context" and mem["data"]["items"] == []   # no identity here, so no memory: said, not invented


def test_verification_summary_keeps_agreement_apart_from_evidence():
    assert verification_summary({"ok": True})["evidence"] is True
    assert verification_summary({"corroborated": True})["label"] == "corroborated"
    assert verification_summary({"corroborated": True})["evidence"] is False
    assert verification_summary({"disputed": True, "second": {"arm": "x", "text": "9"}})["second"]["text"] == "9"
    assert verification_summary({"grounded": True})["evidence"] is True


# ------------------------------------------------------------------ the protocol
def test_state_changes_only_by_events():
    c = Core()
    for later in (0.5, 5.0, 500.0):
        settle(c, now=later)
        assert c.phase == "idle"
    t = Turn(text="q")
    seq = [("run.start", {}), ("memory.used", {"items": [{"score": 0.8, "age_days": 3}]}), ("model.start", {"arm": "claude-cli:haiku"}),
           ("model.call", {"arm": "claude-cli:haiku"}), ("answer.ready", {"text": "A"}), ("model.start", {"arm": "claude-cli:sonnet"}),
           ("verify.result", {"label": "disputed", "evidence": False, "second": {"arm": "claude-cli:sonnet", "text": "B"}}),
           ("run.done", {"status": "disputed", "cost": 0.01, "ms": 900})]
    phases = []
    for i, (k, d) in enumerate(seq):
        apply(c, {"kind": k, "data": d, "run": "r1"}, t, now=float(i))
        phases.append(c.phase)
    assert phases == ["intent", "memory", "orchestrate", "orchestrate", "verify", "verify", "contradict", "complete"]
    assert c.arms == ["claude-cli:haiku", "claude-cli:sonnet"] and c.calls == 1
    assert (t.answer, t.label, t.status, t.second["text"], t.run) == ("A", "disputed", "disputed", "B", "r1")
    settle(c, now=7.0 + SETTLE_S - 0.01)
    assert c.phase == "complete"
    settle(c, now=7.0 + SETTLE_S + 0.01)
    assert c.phase == "idle"


def test_no_memory_means_no_memory_phase_and_unknown_events_change_nothing():
    c = Core()
    apply(c, {"kind": "run.start"}, now=0)
    apply(c, {"kind": "memory.used", "data": {"items": []}}, now=1)
    assert c.phase == "intent"
    apply(c, {"kind": "agent.done", "data": {}}, now=2)
    assert c.phase == "intent"
    assert set(PHASES) >= {"idle", "intent", "memory", "orchestrate", "verify", "contradict", "execute", "complete"}


# ------------------------------------------------------------------ the core
@pytest.mark.parametrize("core", [Core(), Core(phase="intent"), Core(phase="memory", memory=[{"score": 0.9, "age_days": 1}]),
                                  Core(phase="orchestrate", arms=["a", "b"]), Core(phase="verify"),
                                  Core(phase="verify", claim="verified", evidence=True), Core(phase="verify", claim="corroborated"),
                                  Core(phase="contradict", claim="disputed"), Core(phase="execute"), Core(phase="complete")])
def test_every_state_draws_exactly_its_size(core):
    out = plain(nucleus.render(core, 3.0, 50, 12))
    assert len(out) == 12 and all(len(ln) == 50 for ln in out)


def test_the_same_state_and_time_draw_the_same_frame_and_states_differ():
    a = nucleus.render(Core(), 2.0, 40, 10)
    assert a == nucleus.render(Core(), 2.0, 40, 10)
    frames = {"\n".join(plain(nucleus.render(Core(phase=p, claim=c, evidence=e, arms=["a", "b"]), 2.0, 40, 10)))
              for p, c, e in (("idle", None, False), ("orchestrate", None, False), ("verify", "verified", True),
                              ("verify", "corroborated", False), ("contradict", "disputed", False))}
    assert len(frames) == 5


def test_evidence_agreement_and_dispute_have_their_own_marks():
    mark = lambda core: "".join(plain(nucleus.render(core, 1.0, 46, 10)))
    assert "●" in mark(Core(phase="verify", claim="verified", evidence=True))
    assert "◐" in mark(Core(phase="verify", claim="corroborated")) and "●" not in mark(Core(phase="verify", claim="corroborated"))
    assert mark(Core(phase="contradict", claim="disputed")).count("◆") == 2
    assert mark(Core(phase="complete", claim="disputed")).count("◆") == 2   # a dispute stays shown as the run ends


def test_stillness_freezes_motion():
    assert nucleus.render(Core(), 1.0, 40, 10, motion=False) == nucleus.render(Core(), 9.0, 40, 10, motion=False)
    assert nucleus.render(Core(), 1.0, 40, 10) != nucleus.render(Core(), 9.0, 40, 10)


# ------------------------------------------------------------------ answers as objects
def test_markdown_becomes_objects_with_no_markers_left():
    text = ("# Result\n\nThe answer is **391**, computed with `17*23`.\n\n- first point\n- second point that is long enough "
            "to wrap across the width of a narrow column\n\n| a | b |\n|---|---|\n| 1 | 22 |\n\n```\nprint(1)\n```\n> a quote")
    out = plain(objects.lines(text, 40))
    joined = "\n".join(out)
    assert "**" not in joined and "`" not in joined and "#" not in joined and "|---" not in joined
    assert "Result" in out[0] and any(ln.startswith("· first point") for ln in out)
    assert any("│" in ln for ln in out) and any("print(1)" in ln for ln in out) and any(ln.startswith("▏") for ln in out)
    assert all(len(ln) <= 40 for ln in out)


def test_the_verdict_is_said_in_words():
    for label, word in (("verified", "verified"), ("corroborated", "two models agree"), ("disputed", "two models disagree"),
                        ("unchecked", "not checked")):
        line = plain(objects.verdict(Turn(text="q", answer="a", label=label), 80, False))[0]
        assert word in line
    assert "agreement, not evidence" in plain(objects.verdict(Turn(text="q", answer="a", label="corroborated"), 80, False))[0]
    t = Turn(text="q", answer="a", label="disputed", second={"arm": "s", "text": "**9**"})
    assert "the other model: 9" in plain(objects.verdict(t, 80, False))[1]
    assert "checking" in plain(objects.verdict(Turn(text="q", answer="a"), 80, True))[0]


def test_the_receipt_shows_memory_models_and_every_check():
    t = Turn(text="q", answer="a", label="corroborated", arms=["claude-cli:haiku", "claude-cli:sonnet"], run="run_1",
             memory=[{"score": 0.81, "age_days": 3, "label": "prefers sourced memos"}],
             checks=[{"name": "a second model, asked separately, agrees", "ok": True, "how": "sonnet: a"}])
    out = "\n".join(plain(objects.why(t, 80)))
    assert "0.81 · 3 d · prefers sourced memos" in out and "claude-cli:sonnet" in out and "✓ a second model" in out
    assert "mayank show run_1" in out


# ------------------------------------------------------------------ the app, end to end
def drive(app, q, limit=8.0):
    app.key(q + "\r")
    seen, t0 = [], time.monotonic()
    while time.monotonic() - t0 < limit:
        app.pump()
        if not seen or seen[-1] != app.core.phase:
            seen.append(app.core.phase)
        if app.running is None and app.turns[-1].status and app.core.phase == "idle":
            break
        time.sleep(0.01)
    return seen


def test_a_question_runs_and_the_screen_says_what_happened():
    app = App(open_kernel=lambda: kernel(lambda p: "**Canberra** is the capital.", sleep=True, ms=150), motion=True)
    app.wake()
    phases = drive(app, "What is the capital of Australia?")
    assert "orchestrate" in phases and "verify" in phases and phases[-1] == "idle"
    t = app.turns[-1]
    assert t.label == "corroborated" and t.status == "corroborated" and t.arms
    screen = "\n".join(plain(app.frame(100, 40)))
    assert "Canberra is the capital." in screen and "two models agree" in screen and "M  A  Y  A  N  K" in screen
    app.key("/why\r")
    assert "Receipt" in "\n".join(plain(app.frame(100, 60)))


def test_typing_before_the_kernel_wakes_runs_the_question_once_it_does():
    import threading
    gate = threading.Event()

    def slow():
        gate.wait(5)
        return kernel(lambda p: "x")
    app = App(open_kernel=slow, motion=False)
    app.wake()
    app.key("What is 17 × 23?\r")
    assert "waking the kernel" in "\n".join(plain(app.frame(100, 30)))
    gate.set()
    drive(app, "", limit=6)
    assert any(t.answer and "391" in t.answer and t.label == "verified" for t in app.turns)


def test_keys_history_commands_and_leaving():
    app = App(open_kernel=None, motion=False)
    app.key("hello")
    assert app.buf == "hello"
    app.key("\x7f\x7f")
    assert app.buf == "hel"
    app.key("\x15")
    assert app.buf == ""
    app.key("/lite\r")
    assert app.motion is True
    app.key("/help\r")
    assert app.show_help
    app.key("\x1b[A")
    assert app.buf == "/help"
    app.key("\x15/plain\r")
    assert app.leave == "plain"
    app2 = App(open_kernel=None)
    app2.key("\x04")
    assert app2.leave == "exit"


def test_every_frame_fits_the_terminal():
    app = App(open_kernel=lambda: kernel(lambda p: "x"), motion=True)
    for cols, rows in ((40, 14), (80, 24), (120, 40), (240, 70)):
        out = plain(app.frame(cols, rows, now=1.0))
        assert len(out) <= rows and all(len(ln) <= cols for ln in out), (cols, rows)


def test_colour_can_be_off():
    assert D.mix((0, 0, 0), (100, 200, 50), 0.5) == (50, 100, 25)
    assert D.INK2 != D.INK and D.WORDMARK.replace(" ", "") == "MAYANK"


def test_cockpit_starts_the_server_and_opens_the_runs_view(monkeypatch):
    from pcim import alter, front
    from pcim.kernel import cli as kcli
    calls = []
    monkeypatch.setattr(kcli, "cmd_start", lambda a: calls.append(("start", a.port)) or 0)
    monkeypatch.setattr(alter, "main", lambda argv: calls.append(("open", tuple(argv))) or 0)
    assert front.cockpit() == 0
    assert calls == [("start", 8765), ("open", ("mayank", "--view", "agents", "--port", "8765"))]
    monkeypatch.setattr(kcli, "cmd_start", lambda a: 1)
    assert front.cockpit() != 0


def test_the_cockpit_reads_the_new_events():
    js = (Path(__file__).resolve().parents[1] / "src/pcim/dashboard/mayank-app.js").read_text()
    for kind in ("model.start", "memory.used", "answer.ready", "verify.result"):
        assert f'e.kind === "{kind}"' in js
    assert "agreement, not evidence" in js and 'params.get("view") === "agents"' in js


def test_plain_and_a_dumb_terminal_keep_the_classic_session(monkeypatch):
    from pcim import front
    monkeypatch.setattr(front.sys.stdin, "isatty", lambda: True, raising=False)
    monkeypatch.setattr(front.sys.stdout, "isatty", lambda: True, raising=False)
    monkeypatch.setenv("TERM", "xterm-256color")
    monkeypatch.setenv("MAYANK_UI", "plain")
    assert front.wants_tui() is False
    monkeypatch.delenv("MAYANK_UI")
    monkeypatch.setenv("TERM", "dumb")
    assert front.wants_tui() is False
    monkeypatch.setenv("TERM", "xterm-256color")
    assert front.wants_tui() is True
