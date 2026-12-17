"""`mayank` in an interactive terminal: the core above, the conversation below, the composer at the bottom.

The composer is usable at once; the kernel wakes in the background. A question goes to the kernel (with models allowed
and the second-model check on), and the screen shows what the run says as it says it: memory used, models asked, the
answer the moment it exists, how it was checked when the check ends. Nothing moves that the run did not move.

Keys: Enter asks · ↑/↓ recall · PgUp/PgDn scroll · Ctrl-C stops a run (twice, leaves) · Ctrl-D leaves.
Commands: /why the last answer's receipt · /lite stillness on or off · /cockpit the graphical view · /plain the
classic session · /help · /exit.
"""
from __future__ import annotations

import os
import queue as _q
import select
import sys
import threading
import time
import uuid

from . import design as D
from . import nucleus, objects
from .protocol import WORDS, Core, Turn, apply, settle

FPS_ACTIVE, FPS_IDLE = 24, 10
HELP = ["Enter asks; ↑ and ↓ recall earlier questions; PgUp and PgDn scroll.",
        "/why shows the last answer's receipt: memory used, models asked, every check.",
        "/lite turns motion off or on (MAYANK_REDUCED_MOTION=1 starts still).",
        "/cockpit opens the graphical view on the same runs; /plain the classic session, for goals and approvals.",
        "Ctrl-C stops a running question (twice when idle, leaves); Ctrl-D leaves."]


class App:
    def __init__(self, *, open_kernel=None, motion: bool | None = None, sid: str | None = None, home=None):
        self.open_kernel = open_kernel
        self.home = home
        self.k = None
        self.k_error: str | None = None
        self.core = Core()
        self.turns: list[Turn] = []
        self.events: _q.Queue = _q.Queue()
        self.buf = ""
        self.hist: list[str] = []
        self.hist_i: int | None = None
        self.scroll = 0
        self.show_why = False
        self.show_help = False
        self.motion = (os.environ.get("MAYANK_REDUCED_MOTION", "") in ("", "0")) if motion is None else motion
        self.sid = sid or "ses_" + uuid.uuid4().hex[:12]
        self.running: Turn | None = None
        self.stop: threading.Event | None = None
        self.leave: str | None = None            # "exit" or "plain"
        self.home_lines: list[str] = []
        self.dirty = True
        self.field = nucleus.FIELD
        self._frame_ms: list[float] = []
        self._last_ctrl_c = 0.0
        self._pending: list[str] = []

    # ------------------------------------------------------------------ waking up
    def wake(self) -> None:
        def go():
            try:
                self.k = self.open_kernel() if self.open_kernel else None
                self.home_lines = self._home_lines()
            except Exception as e:   # the screen says so; the composer stays usable
                self.k_error = f"{type(e).__name__}: {str(e)[:160]}"
            self.dirty = True
            for text in self._pending:
                self._start(text)
            self._pending = []
        threading.Thread(target=go, daemon=True).start()

    def _home_lines(self) -> list[str]:
        """What has changed since the last session, from the records alone: nothing generic, nothing guessed."""
        if self.k is None:
            return []
        out = []
        try:
            from ..kernel import queue
            c = queue.counts(self.k.store)
            run, wait = c.get("running", 0) + c.get("cancelling", 0), c.get("queued", 0)
            if run or wait:
                out.append(f"{run} running and {wait} waiting in the background · mayank queue")
        except Exception:
            pass
        try:
            recent = self.k.store.runs(20)
            day = [r for r in recent if time.time() - float(r.get("t") or 0) < 86400]
            doubted = [r for r in day if r.get("status") in ("disputed", "unverified", "answered, unchecked")]
            if doubted:
                out.append(f"{len(doubted)} answer{'s' if len(doubted) != 1 else ''} in the last day "
                           f"{'were' if len(doubted) != 1 else 'was'} not vouched for · mayank runs")
            if recent and not day:
                ago = (time.time() - float(recent[0].get("t") or 0)) / 86400
                out.append(f"last question {ago:.0f} day{'s' if round(ago) != 1 else ''} ago")
        except Exception:
            pass
        return out

    # ------------------------------------------------------------------ asking
    def submit(self, text: str) -> None:
        text = text.strip()
        if not text:
            return
        self.hist.append(text)
        self.hist_i = None
        self.scroll = 0
        self.dirty = True
        if text in ("/exit", "/quit", "exit", "quit"):
            self.leave = "exit"
            return
        if text == "/plain":
            self.leave = "plain"
            return
        if text == "/help":
            self.show_help = not self.show_help
            return
        if text == "/why":
            self.show_why = not self.show_why
            return
        if text == "/lite":
            self.motion = not self.motion
            return
        if text == "/cockpit":
            threading.Thread(target=_open_cockpit, daemon=True).start()
            self.turns.append(Turn(text="/cockpit", note="opening the graphical view on these same runs"))
            return
        if self.running is not None:
            self.turns.append(Turn(text=text, note="one question at a time: this one waits for the running one to end"))
            return
        if self.k is None and self.k_error is None:
            self._pending.append(text)
            self.turns.append(Turn(text=text, note="waking the kernel; your question runs the moment it is ready"))
            return
        self._start(text)

    def _start(self, text: str) -> None:
        if self.turns and self.turns[-1].text == text and self.turns[-1].note:
            self.turns.pop()
        turn = Turn(text=text)
        self.turns.append(turn)
        self.show_why = False
        if self.k is None:
            turn.error = f"the kernel could not start ({self.k_error})" if self.k_error else "no kernel"
            return
        k = self.k
        allow = k.models is not None and bool(k.models.arms())
        rid = "run_" + uuid.uuid4().hex[:12]
        self.stop = threading.Event()
        self.running = turn
        unsub = k.bus.subscribe(lambda e: self.events.put((turn, e)) if e.get("run") == rid else None)

        def go():
            try:
                r = k.run(text, allow_models=allow, check=allow, run_id=rid, stop=self.stop)
                self.events.put((turn, {"kind": "_result", "data": r}))
            except Exception as e:
                self.events.put((turn, {"kind": "_error", "data": {"error": f"{type(e).__name__}: {str(e)[:200]}"}}))
            finally:
                unsub()
        threading.Thread(target=go, daemon=True).start()

    def pump(self, now: float | None = None) -> None:
        """Every event that has arrived, applied in order; then the one change time may make (complete → idle)."""
        now = time.monotonic() if now is None else now
        while True:
            try:
                turn, ev = self.events.get_nowait()
            except _q.Empty:
                break
            self.dirty = True
            if ev["kind"] == "_result":
                r = ev["data"]
                if turn.answer is None or (r.get("answer") and r.get("answers")):
                    turn.answer = r.get("answer")   # the run's final text (two disputed answers are shown by verdict)
                turn.status = turn.status or r.get("status")
                self._save(turn)
                self.running, self.stop = None, None
                continue
            if ev["kind"] == "_error":
                turn.error = ev["data"]["error"]
                self.running, self.stop = None, None
                self.core.phase, self.core.since = "idle", now
                continue
            apply(self.core, ev, turn, now)
        before = self.core.phase
        settle(self.core, now)
        if self.core.phase != before:
            self.dirty = True

    def _save(self, turn: Turn) -> None:
        """Kept sealed in kernel.db like every session's turns, so `mayank history` and `mayank resume` see them."""
        try:
            from ..front import add_turn
            add_turn(self.k.store, self.sid, "kernel", turn.run, turn.status, turn.text, turn.answer)
        except Exception:
            pass

    def interrupt(self, now: float) -> None:
        if self.running is not None and self.stop is not None:
            self.stop.set()
            self.running.note = "stopping: what has begun finishes, nothing new begins"
        elif self.buf:
            self.buf = ""
        elif now - self._last_ctrl_c < 1.5:
            self.leave = "exit"
        else:
            self._last_ctrl_c = now
            self.turns.append(Turn(text="", note="Ctrl-C again to leave"))
        self.dirty = True

    # ------------------------------------------------------------------ keys
    def key(self, s: str, now: float | None = None) -> None:
        now = time.monotonic() if now is None else now
        self.dirty = True
        i = 0
        while i < len(s):
            ch = s[i]
            if s.startswith("\x1b[A", i):
                if self.hist:
                    self.hist_i = len(self.hist) - 1 if self.hist_i is None else max(0, self.hist_i - 1)
                    self.buf = self.hist[self.hist_i]
                i += 3
                continue
            if s.startswith("\x1b[B", i):
                if self.hist_i is not None:
                    self.hist_i += 1
                    if self.hist_i >= len(self.hist):
                        self.hist_i, self.buf = None, ""
                    else:
                        self.buf = self.hist[self.hist_i]
                i += 3
                continue
            if s.startswith("\x1b[5~", i):
                self.scroll += 8
                i += 4
                continue
            if s.startswith("\x1b[6~", i):
                self.scroll = max(0, self.scroll - 8)
                i += 4
                continue
            if ch == "\x1b":
                i += 1
                while i < len(s) and not s[i].isalpha() and s[i] != "~":
                    i += 1
                i += 1
                continue
            if ch in ("\r", "\n"):
                line, self.buf = self.buf, ""
                self.submit(line)
            elif ch in ("\x7f", "\b"):
                self.buf = self.buf[:-1]
            elif ch == "\x03":
                self.interrupt(now)
            elif ch == "\x04":
                if not self.buf:
                    self.leave = "exit"
            elif ch == "\x15":
                self.buf = ""
            elif ch == "\x17":
                self.buf = self.buf.rstrip().rsplit(" ", 1)[0] + " " if " " in self.buf.rstrip() else ""
            elif ch >= " ":
                self.buf += ch
            i += 1

    # ------------------------------------------------------------------ the frame
    def animating(self) -> bool:
        return self.motion and (self.core.phase != "idle" or self.running is not None)

    def frame(self, cols: int, rows: int, now: float | None = None) -> list[str]:
        now = time.monotonic() if now is None else now
        t0 = time.perf_counter()
        cols, rows = max(30, cols), max(12, rows)
        out: list[str] = [""]
        word = WORDS.get(self.core.phase, "")
        if self.running is not None and not word:
            word = "working"
        mark = D.fg(D.INK2) + D.WORDMARK + D.RESET
        pad = max(0, (cols - len(D.WORDMARK)) // 2)
        right = (D.fg(D.INK3) + word + D.RESET) if word else ""
        line = " " * pad + mark
        if right:
            line += " " * max(2, cols - pad - len(D.WORDMARK) - len(word) - 2) + right
        out.append(line)
        n_rows = max(5, min(16, rows // 3))
        n_cols = max(20, min(cols - 4, 84))
        left = (cols - n_cols) // 2
        for ln in nucleus.render(self.core, now, n_cols, n_rows, motion=self.motion, field=self.field):
            out.append(" " * left + ln)
        out.append("")
        width = min(cols - 4, 100)
        margin = " " * max(2, (cols - width) // 2)
        body = self._body(width)
        room = rows - len(out) - 3
        if room > 0:
            end = max(0, len(body) - self.scroll)
            shown = body[max(0, end - room):end]
            out += [margin + b for b in shown] + [""] * (room - len(shown))
        cursor = D.fg(D.COPPER) + "▏" + D.RESET if int(now * 2) % 2 == 0 or not self.motion else " "
        text = self.buf[-(cols - 8):]
        out.append(margin + D.fg(D.COPPER) + "›  " + D.RESET + D.fg(D.INK) + text + D.RESET + cursor)
        hint = ("ask anything · /why receipt · /lite stillness · /cockpit · /plain · ctrl-d leaves" if not self.buf else "")
        if self.k is None and self.k_error is None:
            hint = "waking the kernel… you can type now"
        elif self.k_error:
            hint = "the kernel could not start: " + self.k_error[:cols - 40]
        out.append(margin + D.fg(D.INK3) + hint[:cols - 4] + D.RESET)
        self._frame_ms.append((time.perf_counter() - t0) * 1000)
        self._adapt()
        return out[:rows]

    def _body(self, width: int) -> list[str]:
        body: list[str] = []
        if not self.turns:
            body += [D.fg(D.INK3) + h + D.RESET for h in self.home_lines]
        if self.show_help:
            body += [D.fg(D.INK2) + h + D.RESET for h in HELP] + [""]
        for i, t in enumerate(self.turns):
            last = i == len(self.turns) - 1
            if t.text:
                body += objects._wrap(t.text, width, D.INK3, first=D.fg(D.COPPER) + "› " + D.RESET, rest="  ")
            if t.note:
                body.append(D.fg(D.INK3) + "  " + t.note + D.RESET)
            if t.answer:
                ans = t.answer
                if t.label == "disputed" and ans.startswith("Two models disagree"):
                    ans = ans.split("\n", 2)[1][2:] if "\n" in ans else ans   # its own words; the other model's go below
                    ans = ans.split(": ", 1)[1] if ": " in ans else ans
                body += ["  " + x for x in objects.lines(ans, width - 2)]
            pending = t is self.running
            v = objects.verdict(t, width - 2, pending)
            if v:
                body += ["  " + x for x in v]
            r = objects.receipt(t)
            if r and (t.status or t.ms):
                body.append("  " + r)
            if last and self.show_why and (t.answer or t.checks):
                body += [""] + ["  " + x for x in objects.why(t, width - 2)]
            body.append("")
        return body

    def _adapt(self) -> None:
        """A slow computer gets fewer points, not a slow screen: past 25 ms a frame, the core halves."""
        if len(self._frame_ms) >= 30:
            mean = sum(self._frame_ms[-30:]) / 30
            if mean > 25 and len(self.field.pts) > 120:
                self.field = nucleus.Field(n=len(self.field.pts) // 2)
            self._frame_ms = self._frame_ms[-30:]

    # ------------------------------------------------------------------ the terminal
    def loop(self, fd_in: int | None = None, fd_out: int | None = None) -> str:
        import termios
        fd_in = sys.stdin.fileno() if fd_in is None else fd_in
        fd_out = sys.stdout.fileno() if fd_out is None else fd_out
        old = termios.tcgetattr(fd_in)
        new = termios.tcgetattr(fd_in)
        new[3] &= ~(termios.ICANON | termios.ECHO | termios.ISIG | termios.IEXTEN)
        new[0] &= ~(termios.IXON | termios.ICRNL)
        new[6][termios.VMIN], new[6][termios.VTIME] = 0, 0
        os.write(fd_out, b"\x1b[?1049h\x1b[?25l" + D.bg(D.BG).encode() + b"\x1b[2J")
        termios.tcsetattr(fd_in, termios.TCSANOW, new)
        self.wake()
        dec = __import__("codecs").getincrementaldecoder("utf-8")("ignore")
        size = None
        try:
            while self.leave is None:
                now = time.monotonic()
                self.pump(now)
                sz = os.get_terminal_size(fd_out)
                if sz != size:
                    size, self.dirty = sz, True
                    os.write(fd_out, b"\x1b[2J")
                if self.dirty or self.animating():
                    lines = self.frame(sz.columns, sz.lines, now)
                    data = "\x1b[H" + "\r\n".join(D.bg(D.BG) + ln + D.bg(D.BG) + "\x1b[K" for ln in lines)
                    os.write(fd_out, data.encode("utf-8", "replace"))
                    self.dirty = False
                wait = 1 / (FPS_ACTIVE if self.animating() else FPS_IDLE)
                r, _, _ = select.select([fd_in], [], [], wait)
                if r:
                    chunk = os.read(fd_in, 4096)
                    if not chunk:
                        self.leave = "exit"
                    else:
                        self.key(dec.decode(chunk))
        finally:
            if self.stop is not None:
                self.stop.set()
            termios.tcsetattr(fd_in, termios.TCSANOW, old)
            os.write(fd_out, (D.RESET + "\x1b[?25h\x1b[?1049l").encode())
        return self.leave or "exit"


def _open_cockpit() -> None:
    import contextlib
    import io
    try:
        from ..front import cockpit
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            cockpit()
    except Exception:
        pass


def run(home, *, motion: bool | None = None) -> str:
    """The full-screen terminal. Returns "plain" when the person asked for the classic session."""
    from ..kernel.runtime import Kernel
    app = App(open_kernel=lambda: Kernel.open(home), motion=motion, home=home)
    leave = app.loop()
    sys.stdout.write(f"session {app.sid} saved · mayank history shows it\n")
    return leave
