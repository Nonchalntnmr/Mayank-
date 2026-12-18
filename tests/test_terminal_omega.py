"""The full-screen view's defects from the terminal audit (docs/omega/19_terminal.md), each held by a test: the screen
restored on SIGTERM/SIGHUP, the answer on screen at small sizes, an honest composer with no store, a mistyped command
that is not a search, no "executing" for a plain ask, a model call you can stop waiting for, a halted label that says
what halt does, nothing written at rest, and the status line."""
from __future__ import annotations

import codecs
import fcntl
import os
import pty
import selectors
import signal
import struct
import subprocess
import sys
import termios
import time
import unicodedata
from pathlib import Path

import pytest

from pcim.horizon import tui
from pcim.horizon.nucleus import Nucleus

SRC = str(Path(__file__).resolve().parents[1] / "src")
pytestmark = pytest.mark.skipif(os.name != "posix", reason="a pseudo-terminal")


# ---------------------------------------------------------------- a pseudo-terminal and a minimal VT screen
class VT:
    def __init__(self, cols, rows):
        self.c, self.r, self.x, self.y = cols, rows, 0, 0
        self.g = [[" "] * cols for _ in range(rows)]
        self.carry = ""

    def feed(self, data):
        data = self.carry + data
        self.carry = ""
        i, n = 0, len(data)
        while i < n:
            ch = data[i]
            if ch == "\x1b":
                if i + 1 >= n:
                    self.carry = data[i:]
                    break
                if data[i + 1] == "[":
                    j = i + 2
                    while j < n and not ("@" <= data[j] <= "~"):
                        j += 1
                    if j >= n:
                        self.carry = data[i:]
                        break
                    self.csi(data[i + 2:j], data[j])
                    i = j + 1
                    continue
                i += 2
                continue
            if ch == "\r":
                self.x = 0
            elif ch == "\n":
                self.y = min(self.r - 1, self.y + 1)
            elif ch >= " ":
                if 0 <= self.y < self.r and 0 <= self.x < self.c:
                    self.g[self.y][self.x] = ch
                self.x += 2 if unicodedata.east_asian_width(ch) in "WF" else 1
            i += 1

    def csi(self, p, f):
        if f == "H":
            a = [int(v) if v else 1 for v in p.split(";")] if p else [1, 1]
            self.y, self.x = a[0] - 1, (a[1] if len(a) > 1 else 1) - 1
        elif f == "J" and p in ("2", "3"):
            self.g = [[" "] * self.c for _ in range(self.r)]

    def text(self):
        return "\n".join("".join(r).rstrip() for r in self.g)


class Term:
    def __init__(self, home, cols=80, rows=24, env=None):
        e = dict(os.environ)
        e.update({"PCIM_HOME": str(home), "PYTHONPATH": SRC, "PCIM_EMBEDDER": "hashing-512", "HOME": str(home),
                  "TERM": "xterm-256color", "COLORTERM": "truecolor"})
        for k in ("NO_COLOR", "MAYANK_REDUCED_MOTION", "MAYANK_LITE", "MAYANK_AMBIENT"):
            e.pop(k, None)
        e.update(env or {})
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            os.execve(sys.executable, [sys.executable, "-c", "import sys;from pcim.front import main;sys.exit(main([]))"], e)
        fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
        self.vt, self.dec, self.raw = VT(cols, rows), codecs.getincrementaldecoder("utf-8")("replace"), b""

    def pump(self, secs):
        end = time.monotonic() + secs
        while time.monotonic() < end:
            # selectors, not select(): in a full test run this process may hold fds past FD_SETSIZE (1024)
            if not hasattr(self, "_sel"):
                self._sel = selectors.DefaultSelector()
                self._sel.register(self.fd, selectors.EVENT_READ)
            if self._sel.select(0.02):
                try:
                    d = os.read(self.fd, 65536)
                except OSError:
                    return False
                if not d:
                    return False
                self.raw += d
                self.vt.feed(self.dec.decode(d))
        return True

    def wait_for(self, needle, secs=8.0):
        end = time.monotonic() + secs
        while time.monotonic() < end:
            if needle in self.vt.text():
                return True
            if not self.pump(0.05):
                break
        return needle in self.vt.text()

    def send(self, s):
        os.write(self.fd, s.encode())

    def close(self):
        try:
            os.kill(self.pid, signal.SIGKILL)
        except OSError:
            pass
        try:
            os.waitpid(self.pid, 0)
        except OSError:
            pass


@pytest.fixture(scope="module")
def home(tmp_path_factory):
    h = tmp_path_factory.mktemp("mayank_home")
    env = dict(os.environ, PCIM_HOME=str(h), PYTHONPATH=SRC, PCIM_EMBEDDER="hashing-512", HOME=str(h))
    subprocess.run([sys.executable, "-m", "pcim.cli", "init", "--user", "me", "--providers", "mock"], env=env,
                   check=True, capture_output=True)
    return h


@pytest.fixture
def term(home):
    made = []

    def make(**kw):
        t = Term(kw.pop("home", home), **kw)
        made.append(t)
        return t
    yield make
    for t in made:
        t.close()


# ---------------------------------------------------------------- D9: the terminal is given back
@pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGHUP])
def test_a_fatal_signal_restores_the_terminal(term, sig):
    t = term()
    assert t.wait_for("ask anything")
    os.kill(t.pid, sig)
    t.pump(2.0)
    assert b"\x1b[?1049l" in t.raw and b"\x1b[?25h" in t.raw   # the alternate screen left, the cursor back
    _, st = os.waitpid(t.pid, 0)
    assert os.waitstatus_to_exitcode(st) == 0


# ---------------------------------------------------------------- D1: the answer is on screen
@pytest.mark.parametrize("cols,rows", [(60, 20), (80, 24), (120, 40)])
def test_a_calculation_and_its_verdict_are_on_screen_at_every_size(term, cols, rows):
    t = term(cols=cols, rows=rows)
    assert t.wait_for("ask anything")
    t.send("what is 17 * 23\r")
    assert t.wait_for("391"), t.vt.text()
    t.pump(0.4)
    screen = t.vt.text()
    assert "answered by kernel" in screen and "independent recomputation" in screen, screen


def test_a_follow_up_calculation_reads_as_one_conversation(term):
    t = term(cols=80, rows=24)
    assert t.wait_for("ask anything")
    t.send("what is 17 * 23\r")
    assert t.wait_for("391")
    t.send("times 3\r")
    assert t.wait_for("1173"), t.vt.text()
    assert "read as" in t.vt.text()


def test_the_nucleus_gives_way_when_the_words_need_the_room():
    assert tui.App(60, 20).layout()[0] is None and tui.App(80, 24).layout()[0] is None
    assert tui.App(100, 44).layout()[0] is not None and tui.App(120, 40).layout()[0] is not None
    for cols, rows in ((60, 20), (80, 24), (100, 30), (120, 40)):
        _, (x, y, w, h) = tui.App(cols, rows).layout()
        assert h >= 14 or rows < 24, (cols, rows, h)


# ---------------------------------------------------------------- D3: no identity
def test_without_an_identity_the_composer_says_so_and_a_job_is_answered(term, tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    t = term(home=empty)
    assert t.wait_for("no identity here")
    assert "ask anything" not in t.vt.text()
    t.send("/m foo\r")
    assert t.wait_for("not available"), t.vt.text()


# ---------------------------------------------------------------- the App, without a terminal
def _app(cols=100, rows=30):
    app = tui.App(cols, rows)
    app.nucleus.set_state("idle")
    app.draw()
    return app


def test_a_mistyped_command_is_not_a_search():
    app = _app()
    app.submit("/hault")
    assert app.jobs.empty()
    assert app.notice and "no command /hault" in app.notice[0] and "/halt" in app.notice[0]
    app.submit("/m eigenvalues")
    assert app.jobs.get_nowait() == ("search", "eigenvalues")   # bare /m TEXT still searches


def test_an_audit_entry_for_a_model_call_is_not_executing():
    app = _app()
    for e in ("model.call", "route.plan", "egress", "mayank.session.forget"):
        app.on_event({"kind": "execute", "event": e, "refs": []})
        assert app.nucleus.state == "idle", e
    app.on_event({"kind": "execute", "event": "task.propose", "refs": []})
    assert app.nucleus.state == "execute"


def test_halted_says_what_halt_does():
    app = _app(120, 30)
    app.runtime = object()
    app.home = {"goals": [], "waiting": [], "due": [], "recent": [], "running": [], "unread": [], "halted": True}
    app.draw()
    top = tui.plain(app.screen).split("\n")[1]
    assert "A C T I O N S   H A L T E D" in top and "questions still answered" in top


def _waiting(app, q="what next?"):
    app.on_event({"kind": "intent", "text": q, "origin": "terminal"})
    app.busy = True
    app.mode = "answer"


def test_esc_drops_queued_questions_first_then_stops_waiting_for_a_model_call():
    app = _app()
    _waiting(app)
    app.pending = ["one", "two"]
    app.key("esc")
    assert app.pending == [] and app.busy and not app.discarding
    app.key("esc")
    assert app.discarding and not app.busy
    assert any("stopped waiting" in e for e in app.session.turn["errors"])
    app.on_event({"kind": "answer", "text": "late", "model": "x", "cost_usd": 0.5, "origin": "terminal"})
    assert app.session.turn["answer"] is None and app.spent == 0.0   # dropped, and not counted as spent in this window
    app.on_event({"kind": "complete", "origin": "terminal"})
    assert not app.discarding


def test_ctrl_c_stops_waiting_before_it_quits():
    app = _app()
    _waiting(app)
    app.key("ctrl-c")
    assert app.discarding and not app.quit
    app.key("ctrl-c")
    assert app.quit


def test_queued_questions_are_visible():
    app = _app()
    _waiting(app)
    app.submit("second")
    assert app.pending == ["second"] and "1 question waiting" in app.hint()


# ---------------------------------------------------------------- stillness
def test_the_nucleus_does_not_drift_at_rest_and_does_when_asked():
    def frames(ambient):
        n = Nucleus(120)
        n.set_state("idle")
        n.ambient = ambient
        out = []
        for _ in range(2):
            for _ in range(240):
                n.step(1 / 24)
            from pcim.horizon.braille import Canvas
            cv = Canvas(40, 12)
            n.draw(cv)
            out.append(list(cv.cells((0, 0, 0))))
        return out
    still = frames(False)
    assert still[0] == still[1]
    drift = frames(True)
    assert drift[0] != drift[1]


def test_nothing_is_written_at_rest(term):
    t = term(cols=120, rows=40)
    assert t.wait_for("ask anything")
    t.pump(9.0)   # the arrival and the body settle, then the loop is quiet
    before = len(t.raw)
    t.pump(4.0)
    assert len(t.raw) - before < 1500, len(t.raw) - before   # ages tick ("5s ago"); the picture does not


# ---------------------------------------------------------------- the status line
def test_the_status_line_names_the_model_and_the_spend():
    app = _app(100, 30)
    assert "model: routing chooses" in tui.plain(app.screen).split("\n")[2]
    app.pinned = "claude-cli:haiku"
    app.spent = 0.0123
    app.draw()
    line = tui.plain(app.screen).split("\n")[2]
    assert "haiku (pinned)" in line and "$0.0123" in line


# ---------------------------------------------------------------- the selection is always in view; evidence can be opened
def _answered(app, n=10):
    app.on_event({"kind": "intent", "text": "q", "origin": "terminal"})
    app.on_event({"kind": "answer", "text": "an answer that is a few words long", "model": "m", "served_by": "m",
                  "cost_usd": 0.01, "seconds": 1.0, "sent": [], "test_double": False, "origin": "terminal"})
    app.on_event({"kind": "claims", "claims": [f"claim number {i} says something fairly long about a record" for i in range(n)]})
    for i in range(n):
        app.on_event({"kind": "verify", "i": i, "state": "sourced", "method": "records",
                      "evidence_detail": [{"id": f"e{i}", "kind": "memory", "label": f"record {i}", "similarity": 0.9, "shared": ["x"]}]})
    app.on_event({"kind": "complete", "origin": "terminal"})
    app.draw()


def test_the_selected_claim_stays_on_screen():
    app = _app(80, 24)
    _answered(app)
    app.key("tab")
    for _ in range(8):
        app.key("down")
        app.draw()
    rows = [r for r in tui.plain(app.screen).split("\n") if "▸" in r]
    assert rows and "claim number 8" in rows[0], tui.plain(app.screen)


def test_enter_on_a_claim_then_enter_again_opens_the_record_it_rests_on():
    app = _app(100, 30)
    _answered(app, 3)
    app.key("tab")
    app.key("enter")
    assert app.mode == "claim"
    app.draw()
    assert "choose evidence" in tui.plain(app.screen)
    app.key("enter")
    assert app.jobs.get_nowait() == ("open_record", {"id": "e0", "kind": "memory", "label": "record 0", "similarity": 0.9, "shared": ["x"]})


def test_a_claim_state_nobody_recognises_is_shown_as_it_is():
    app = _app(100, 30)
    _answered(app, 2)
    app.on_event({"kind": "verify", "i": 0, "state": "quarantined-by-someone", "method": "x", "evidence_detail": []})
    app.draw()
    assert "quarantined-by-someone" in tui.plain(app.screen)
    app.key("tab")
    app.key("enter")
    app.draw()
    assert "quarantined-by-someone" in tui.plain(app.screen)
