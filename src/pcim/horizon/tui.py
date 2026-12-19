"""`mayank`: entering MAYANK from a terminal.

A request goes where the front door sends it (front.route): a calculation MAYANK's solvers recognise, or one function
to write, to the kernel (computed here and checked a second way; no model for a calculation); anything else is a
question answered from your cited memory and notes, its claims checked against your records. Every turn is kept sealed
in kernel.db, so `mayank history` and `mayank resume` see it.

The screen is the website's room: the near-black field, the spaced wordmark, the nucleus of your records,
and one line to write in. The composer takes keys from the first frame; the nucleus fills in when your
records have been read; a question's steps appear as the runtime completes them (runtime.py), never on a
timer. Everything shown is a record or an event, and says which.

Keys
    enter          ask (or run a /command)            tab        move between the composer and the list
    ↑ ↓            history in the composer; selection in a list           enter on a list: open it
    esc            back                                pgup pgdn  scroll
    ctrl-c         stop a running calculation; quit when idle (twice while a question runs)   ctrl-l repaint

Commands
    /m TEXT        search your records (also: /memory)          /claims    the claims of the last answer
    /check         put the claims to a second model (one model call)
    /home          what needs you now                 /cockpit   open the spatial view, signed in
    /why           the last answer's receipt: route and why, model, cost, records sent, checks, how the model was chosen
    /plan TEXT     make TEXT an objective (an ambition, said plainly, becomes one without it) · /ask TEXT: a question
    /answer TEXT   answer the objective's questions, in your words
    /approve       approve the objective; in a project folder it starts working on it at once (each write and test run
                   still waits for you)
    /allow [all]   let the action it waits on go ahead · /deny [why] refuse it · /show  what it would write
    /done ID       you did your part (a step or outcome only you can do) · /retry [STEP] · /stop  cancel the run
    /autonomy low  in this project, low-risk writes and test runs go ahead without asking (medium: those too); high
                   risk always asks · /autonomy off · /autonomy: what is granted   /undo [TASK]: undo a write
    /yes /no       did that answer work? (/fixed: it did, after you corrected it) MAYANK learns from it
    /discover      what MAYANK can do for you that you have not used, each on evidence from your own store, with
                   the exact command · enter on one puts it in the composer · /discover no N: never show it again
    /you           what you know, what you think you know, what you have yet to discover, and whether you are
                   getting better on your own: from what you did without help, never from the AI's success
    /try [skill]   one check on your own: how sure you are first, then a question with no help, then the reference
                   answer, and /right or /wrong is your mark (no skill named: the one nearest 85% predicted)
    /plain         the classic session (goals in a project folder, approvals, steering)
    /halt /resume  the stop-all switch (the same one the page uses)
    /new           a new conversation: what you ask next is not read as following on from what came before
    /forget        delete this session's log          /lite      motion off or on
    /model NAME    answer with this model from now on (e.g. /model haiku: faster, cheaper)
    /model auto    let routing choose again           /model     the models you may use
    /quit
"""
from __future__ import annotations

import os
import queue
import select
import signal
import sys
import threading
import time

from . import blocks
from .braille import Canvas
from .design import P, WORDMARK
from .nucleus import Nucleus, STATE_LABEL, CLAIM_COLOUR
from .screen import Screen, color_depth
from .session import Session

GLYPH = {"pending": "·", "sourced": "●", "unsupported": "○", "agreed": "◐", "disputed": "✕", "contested": "◆", "computed": "✓",
         "contradicted": "≠", "partial": "◔"}
WORD = {"pending": "checking", "sourced": "near your records", "unsupported": "unsupported", "agreed": "models agree",
        "disputed": "disputed", "contested": "contested", "computed": "computed and checked",
        "contradicted": "a record may say otherwise", "partial": "partly in your records"}
KIND_WORD = {"memory": "memory", "project": "project", "goal": "goal", "task": "action", "run": "run", "agent": "agent",
             "claim": "claim", "hypothesis": "hypothesis", "skill": "skill", "plan": "plan", "exchange": "request",
             "decision": "decision", "note": "note", "model": "model", "knowledge": "knowledge", "commit": "commit"}


def caps(s: str) -> str:
    return " ".join(s.upper())


def ago(seconds: float) -> str:
    s = int(seconds)
    if s < 90:
        return f"{s}s ago"
    if s < 5400:
        return f"{s // 60}m ago"
    if s < 172800:
        return f"{s // 3600}h ago"
    return f"{s // 86400}d ago"


class App:
    """All state and drawing; no I/O. `run` (below) feeds it keys, events and time."""

    def __init__(self, cols: int = 100, rows: int = 32, *, depth: int = 24, lite: bool = False, reduced: bool = False,
                 paint_bg: bool = True, structure_n: int | None = None):
        self.screen = Screen(cols, rows, depth=depth, paint_bg=paint_bg)
        self.lite, self.reduced = lite, reduced
        self.nucleus = Nucleus(structure_n if structure_n is not None else (200 if lite else 320), reduced=reduced or lite)
        self.session = Session()
        self.runtime = None
        self.boot_error: str | None = None
        self.field_info: dict | None = None
        self.home: dict | None = None
        self.mode = "home"
        self.back: list[str] = []
        self.focus = "composer"
        self.buf, self.cur = "", 0
        self.hist: list[str] = []
        self.hist_i: int | None = None
        self.sel = 0
        self.scroll = 0
        self.content_h = 0
        self.notice: tuple[str, tuple, float] | None = None
        self.search: dict | None = None
        self.entity: dict | None = None
        self.busy = False
        self.pending: list[str] = []
        self.quit = False
        self.ctrl_c_at = 0.0
        self.jobs: "queue.Queue" = queue.Queue()   # work for the worker thread
        self.frame_ms: list[float] = []
        self.started = time.monotonic()
        self.pinned: str | None = None
        self._prewarmed_at = float("-inf")
        import uuid
        self.sid = "ses_" + uuid.uuid4().hex[:12]   # this sitting, as `mayank history` and `mayank resume` know it
        self.stop_event: threading.Event | None = None
        self.leave: str | None = None               # "plain": hand over to the classic session
        self.extra_home: list[str] = []
        self.activity: list[tuple[float, str]] = []   # what the run is doing now, from the audit chain
        self.run_started: float | None = None
        self.first_frame_s: float | None = None
        self.composer_ready_s: float | None = None
        self.discovered: dict | None = None         # discover.run: what MAYANK can do for you that you have not used
        self.you: dict | None = None                # you.model: what you know, measured on what you did alone
        self.trying: dict | None = None             # a check on your own in progress (/try)
        self.ev_sel = 0                             # which evidence row of a claim ←/→ has chosen
        self._sel_line: int | None = None           # where the selected row is in the text pane, so the pane can follow it
        self._follow = False
        self._more = 0
        self.discarding = False                     # stopped waiting for a model call that cannot be interrupted
        self.spent = 0.0                            # what this window's answers cost, from their own receipts

    # ------------------------------------------------------------------ inputs from the runtime
    def on_event(self, ev: dict) -> None:
        k0 = ev.get("kind")
        if self.discarding and ev.get("origin") in (None, "terminal") and k0 not in ("halt", "resume"):
            if k0 in ("complete", "error"):   # the call you stopped waiting for has finished: its answer is dropped
                self.discarding = False
                self.toast("the call you stopped waiting for finished; its answer was dropped", P.ink3)
            return
        if k0 == "answer" and isinstance(ev.get("cost_usd"), (int, float)):
            self.spent += float(ev["cost_usd"])
        if ev.get("kind") in ("execute",):
            if str(ev.get("event", "")).startswith(ACTION_EVENTS):   # an audit entry for a model call or a route is not an action
                self.nucleus.apply(ev)
            if self.run_started is not None:
                line = activity_line(ev)
                if line:
                    self.activity = (self.activity + [(time.monotonic(), line)])[-6:]
            return
        self.session.apply(ev)
        self.nucleus.apply(ev)
        k = ev.get("kind")
        if k == "intent" and self.mode not in ("answer",):
            self._go("answer")
            self.sel, self.scroll = 0, 0
        if k == "complete" and ev.get("origin") == "terminal" and ev.get("purpose") != "check":
            self.busy = False
        if k == "learned":
            self.scroll = 10 ** 6   # the lesson is the newest thing: show it (draw clamps to the end)
        if k == "objective":
            if ev.get("running"):
                self.run_started = self.run_started or time.monotonic()
                self.activity = []
            elif "running" in ev:
                self.run_started = None
            else:
                self.scroll = 0
        if k == "halt":
            self.toast("execution halted (from the " + str(ev.get("origin")) + ")", P.amber)
        if k == "resume":
            self.toast("execution resumed (from the " + str(ev.get("origin")) + ")", P.cyan)

    def on_field(self, f: dict) -> None:
        self.nucleus.load(f)
        self.field_info = {"n": len(f.get("entities", [])), "links": len(f.get("links", [])), "embedder": f.get("embedder"),
                           "demo": f.get("demo", 0), "errors": [s["name"] for s in f.get("sources", []) if s.get("error")]}

    def toast(self, text: str, colour=None, secs: float = 4.0) -> None:
        self.notice = (text, colour or P.ink2, time.monotonic() + secs)

    # ------------------------------------------------------------------ keys
    def _go(self, mode: str) -> None:
        if mode != self.mode:
            self.back.append(self.mode)
            self.back = self.back[-12:]
            self.mode = mode
        self.scroll = 0

    def _back(self) -> None:
        if self.focus == "list":
            self.focus = "composer"
            self.nucleus.selected_claim = None
            return
        if self.back:
            self.mode = self.back.pop()
        else:
            self.mode = "home"
        self.scroll = 0
        self.nucleus.selected_entity = None

    def _cancel(self) -> bool:
        """Esc / ctrl-c while something runs. Queued questions go first; then a run the kernel can stop; then, for a model
        call that cannot be interrupted, the window stops waiting (the call finishes on its own and its answer is
        dropped). False when there is nothing to cancel."""
        if self.pending:
            n = len(self.pending)
            self.pending = []
            self.toast(f"dropped {n} queued question{'s' if n != 1 else ''}", P.amber)
            return True
        if self.stop_event is not None and not self.stop_event.is_set():
            self.stop_event.set()
            self.toast("stopping the run at its next step", P.amber)
            return True
        if self.mode == "answer" and not self.discarding and not self.session.turn.get("done"):
            self.discarding = True
            self.busy = False
            self.session.turn["errors"].append("stopped waiting; the model call finishes on its own and its answer is dropped")
            self.toast("stopped waiting (the call cannot be interrupted; its answer will be dropped)", P.amber, 6.0)
            return True
        return False

    def list_len(self) -> int:
        if self.mode in ("answer", "claim"):
            return len(self.session.turn["claims"])
        if self.mode in ("memory", "entity") and self.search:
            return len(self.search["rows"])
        if self.mode == "discover" and self.discovered:
            return len(self.discovered["findings"])
        return 0

    def key(self, k: str) -> None:
        if k == "ctrl-c":
            now = time.monotonic()
            if self.busy and self.stop_event is not None and not self.stop_event.is_set():
                self.stop_event.set()
                self.ctrl_c_at = now
                self.toast("stopping the run at its next step", P.amber)
                return
            if self.busy and self._cancel():
                return
            self.quit = True
            return
        if k == "ctrl-d" and not self.buf:
            self.quit = True
            return
        if k == "ctrl-l":
            self.screen.prev = None
            return
        if k == "esc":
            if self.busy and self.mode == "answer" and self.focus == "composer" and self._cancel():
                return
            if self.mode == "try":
                self.trying = None   # abandoned: nothing is recorded until it is marked
            self._back()
            return
        if k == "tab":
            if self.focus == "composer" and self.list_len():
                self.focus = "list"
                self.sel = min(self.sel, self.list_len() - 1)
                self._select()
            else:
                self.focus = "composer"
                self.nucleus.selected_claim = None
            return
        if k in ("pgup", "pgdn"):
            step = max(1, self.content_h - 2)
            self.scroll = max(0, self.scroll + (step if k == "pgdn" else -step))
            return
        if self.focus == "list":
            n = self.list_len()
            if k in ("up", "down") and n:
                self.sel = (self.sel + (1 if k == "down" else -1)) % n
                self._select()
                return
            if k == "enter" and n:
                self._open_selected()
                return
            if k in ("left", "right") and self.mode == "claim":   # choose among the claim's evidence
                c = self._claim()
                if c and c.get("evidence"):
                    self.ev_sel = (self.ev_sel + (1 if k == "right" else -1)) % len(c["evidence"])
                return
            if k not in ("left", "right", "home", "end", "backspace") and len(k) == 1:
                self.focus = "composer"   # typing goes back to the composer
            else:
                return
        self._edit(k)

    def _edit(self, k: str) -> None:
        b, c = self.buf, self.cur
        if k == "enter":
            text = b.strip()
            self.buf, self.cur, self.hist_i = "", 0, None
            if text:
                if not self.hist or self.hist[-1] != text:
                    self.hist.append(text)
                self.submit(text)
            return
        if k == "backspace":
            if c:
                self.buf, self.cur = b[: c - 1] + b[c:], c - 1
        elif k == "delete":
            self.buf = b[:c] + b[c + 1:]
        elif k == "left":
            self.cur = max(0, c - 1)
        elif k == "right":
            self.cur = min(len(b), c + 1)
        elif k in ("home", "ctrl-a"):
            self.cur = 0
        elif k in ("end", "ctrl-e"):
            self.cur = len(b)
        elif k == "ctrl-u":
            self.buf, self.cur = b[c:], 0
        elif k == "ctrl-w":
            j = c
            while j and b[j - 1] == " ":
                j -= 1
            while j and b[j - 1] != " ":
                j -= 1
            self.buf, self.cur = b[:j] + b[c:], j
        elif k in ("up", "down"):
            if not self.hist:
                return
            if self.hist_i is None:
                self.hist_i = len(self.hist)
            self.hist_i = max(0, min(len(self.hist), self.hist_i + (-1 if k == "up" else 1)))
            self.buf = self.hist[self.hist_i] if self.hist_i < len(self.hist) else ""
            self.cur = len(self.buf)
        elif k.startswith("paste:"):
            t = " ".join(k[6:].split())
            self.buf, self.cur = b[:c] + t + b[c:], c + len(t)
        elif len(k) == 1 and k.isprintable():
            self.buf, self.cur = b[:c] + k + b[c:], c + 1
        if not b.strip() and self.buf.strip() and not self.buf.lstrip().startswith("/"):
            self._prewarm()

    def _prewarm(self) -> None:
        """A question is being typed: the worker starts the retrieval planner's CLI now, so its start-up is over
        when Enter comes (Runtime.prewarm). The process sends nothing until the question is asked."""
        now = time.monotonic()
        if now - self._prewarmed_at >= PREWARM_EVERY:
            self._prewarmed_at = now
            self.jobs.put(("prewarm", self.pinned))

    def _try_text(self, text: str) -> None:
        t = self.trying
        if t["step"] == "sure":
            n = text.strip().rstrip("%").strip()
            if not n.isdigit() or int(n) not in SURE:
                self.toast("how sure, as one of " + " ".join(map(str, SURE)) + " (percent)", P.ink3)
                return
            t["confidence"] = int(n) / 100
            # the question has been written since /try began (worker: try_start); it is shown only now, after
            # how sure you are has been said
            t["step"] = "self" if t.get("error") else "answer" if t.get("question") else "writing"
        elif t["step"] == "answer":
            t["mine"], t["step"] = text, "mark"   # kept on this screen only: never sent to any model

    def _select(self) -> None:
        self._follow = True
        self.ev_sel = 0
        if self.mode in ("answer", "claim"):
            self.nucleus.selected_claim = self.sel
        elif self.mode in ("memory", "entity") and self.search and self.search["rows"]:
            self.nucleus.selected_entity = self.search["rows"][self.sel]["id"]

    def _claim(self) -> dict | None:
        cl = self.session.turn["claims"]
        return cl[min(self.sel, len(cl) - 1)] if cl else None

    def _open_selected(self) -> None:
        if self.mode == "claim":   # enter on a claim already open: read the record it rests on
            c = self._claim()
            ev = (c or {}).get("evidence") or []
            if ev:
                self.jobs.put(("open_record", ev[min(self.ev_sel, len(ev) - 1)]))
            else:
                self.toast("this claim rests on none of your records", P.ink3)
            return
        if self.mode == "discover" and self.discovered and self.discovered["findings"]:
            f = self.discovered["findings"][min(self.sel, len(self.discovered["findings"]) - 1)]
            self.focus = "composer"
            if f.get("prefill"):   # one of this view's commands: in the composer, for you to edit and send
                self.buf, self.cur = f["prefill"], len(f["prefill"])
            elif f["command"].startswith("/"):
                self.toast(f"{f['command']}", P.copper, 10.0)
            else:
                self.toast(f"in your shell: {f['command']}", P.copper, 10.0)
            return
        if self.mode in ("answer", "claim"):
            self._go("claim")
        elif self.mode in ("memory", "entity") and self.search and self.search["rows"]:
            row = self.search["rows"][self.sel]
            self.entity = row
            self._go("entity")

    # ------------------------------------------------------------------ commands
    def submit(self, text: str) -> None:
        if self.trying and not text.startswith("/") and self.trying.get("step") in ("sure", "answer"):
            self._try_text(text)
            return
        if text in ("?", "/help", "/keys"):
            self._go("help")
            return
        if text.startswith("/"):
            cmd, _, arg = text[1:].partition(" ")
            cmd, arg = cmd.lower(), arg.strip()
            if cmd in ("q", "quit", "exit"):
                self.quit = True
            elif cmd == "plain":
                self.leave, self.quit = "plain", True
            elif cmd == "new":   # a fresh conversation: what follows is not read as a follow-up
                if self.busy:
                    self.toast("still working on the last one", P.ink3)
                else:
                    self.jobs.put(("new", None))
            elif cmd in ("plan", "ask"):
                if not arg:
                    self.toast(f"/{cmd} and what you want", P.ink3)
                elif self.busy:
                    self.toast("still working on the last one", P.ink3)
                else:
                    self.busy = True
                    self.jobs.put(("objective" if cmd == "plan" else "question", arg))
            elif cmd == "answer":
                o = self.session.turn.get("objective")
                if not o or not o.get("plan"):
                    self.toast("no objective is waiting for an answer", P.ink3)
                elif not arg:
                    self.toast("/answer and your answer, in your words", P.ink3)
                else:
                    self.busy = True
                    self.jobs.put(("answer_objective", (o["plan"], o.get("request") or self.session.turn["question"], arg)))
            elif cmd == "approve":
                o = self.session.turn.get("objective")
                if not o or not o.get("plan"):
                    self.toast("no objective to approve", P.ink3)
                elif self.busy:
                    self.toast("still working", P.ink3)
                else:
                    self.busy = True
                    self.jobs.put(("approve", o["plan"]))
            elif cmd in ("run", "allow", "deny", "done", "retry", "stop", "show"):
                self._run_command(cmd, arg)
            elif cmd == "autonomy":
                a_ = arg.split()
                if a_ and a_[0] not in ("low", "medium", "off"):
                    self.toast("/autonomy low · /autonomy medium · /autonomy off · /autonomy (what is granted)", P.ink3)
                else:
                    self.jobs.put(("autonomy", a_))
            elif cmd == "undo":
                self.jobs.put(("undo", arg.strip() or None))
            elif cmd == "discover":
                a_ = arg.split()
                if a_[:1] == ["no"]:
                    fs = (self.discovered or {}).get("findings") or []
                    i = int(a_[1]) - 1 if len(a_) > 1 and a_[1].isdigit() else (self.sel if self.mode == "discover" else -1)
                    if not 0 <= i < len(fs):
                        self.toast("/discover no N, where N is the suggestion's number", P.ink3)
                    else:
                        self.jobs.put(("dismiss", fs[i]["id"]))
                else:
                    self._go("discover")
                    self.sel = 0
                    self.jobs.put(("discover", None))
            elif cmd == "you":
                self._go("you")
                self.jobs.put(("you", None))
            elif cmd == "try":
                self.trying = {"skill": arg or None, "step": "picking"}
                self._go("try")
                self.jobs.put(("try_start", (arg or None, self.pinned)))
            elif cmd in ("right", "wrong"):
                t = self.trying
                if not t or t.get("step") not in ("mark", "self"):
                    self.toast("nothing to mark: /try gives you a check first", P.ink3)
                else:
                    t["step"] = "marking"
                    self.jobs.put(("try_mark", (t["skill"], cmd == "right", t["confidence"])))
            elif cmd in ("yes", "no", "fixed"):
                a = self.session.turn.get("answer")
                if not a or not a.get("interaction") or str(a.get("served_by", "")).startswith("kernel"):
                    self.toast("nothing to say that about yet: an answer from a model first", P.ink3)
                else:
                    self.jobs.put(("learn", (a["interaction"], cmd != "no", cmd == "fixed")))
            elif cmd == "why":
                if self.session.turn["answer"]:
                    self._go("why")
                else:
                    self.toast("no answer yet: ask something first", P.ink3)
            elif cmd in ("m", "memory", "search", "s"):
                q = arg
                if not q:
                    self.toast("/m and what to look for, e.g. /m eigenvalues", P.ink3)
                    return
                self.jobs.put(("search", q))
                self.toast(f"searching your records for “{q}”", P.ink3, 2.0)
            elif cmd == "home":
                self._go("home")
                self.jobs.put(("home", None))
            elif cmd == "claims":
                if self.session.turn["claims"]:
                    self._go("answer")
                    self.focus = "list"
                    self._select()
                else:
                    self.toast("no claims yet: ask something first", P.ink3)
            elif cmd == "check":
                if self.session.turn_for_check() is None:
                    self.toast("nothing to check yet", P.ink3)
                else:
                    self.jobs.put(("check", None))
                    self.toast("asking a second, different model about each claim (one model call)", P.cyan)
            elif cmd == "cockpit":
                self.jobs.put(("cockpit", None))
                self.toast("opening the spatial view in your browser, signed in", P.ink3)
            elif cmd == "halt":
                self.jobs.put(("halt", None))
            elif cmd == "resume":
                self.jobs.put(("resume", None))
            elif cmd == "forget":
                self.jobs.put(("forget", None))
            elif cmd == "model":
                self.jobs.put(("model", arg))
            elif cmd == "lite":
                self.lite = not self.lite
                self.nucleus.reduced = self.lite or self.reduced
                self.toast("motion off" if self.lite else "motion on", P.ink3)
            else:
                from .commands import unknown
                self.toast(unknown(cmd, COMMANDS), P.ink3, 6.0)
            return
        if self.runtime is None and self.boot_error:
            self.toast(self.boot_error, P.amber, 8.0)
            return
        if self.busy:
            self.pending.append(text)
            self.toast(f"still answering; {len(self.pending)} waiting (esc drops them)", P.ink3)
            return
        self.busy = True
        self.jobs.put(("ask", text))

    def _run_command(self, cmd: str, arg: str) -> None:
        """The run of an approved objective: start it, answer what it waits on, mark your part, retry, stop."""
        o = self.session.turn.get("objective") or {}
        plan = o.get("plan")
        if not plan:
            self.toast("no objective here: say what you want first", P.ink3)
            return
        pending = o.get("pending") or []
        if cmd == "show":
            if not pending:
                self.toast("nothing is waiting on you", P.ink3)
            else:
                self.jobs.put(("show", pending[0]["id"]))
            return
        if self.busy:
            self.toast("it is working; this waits until it stops or asks you", P.ink3)
            return
        if cmd in ("allow", "deny"):
            if not pending:
                self.toast("nothing is waiting on you", P.ink3)
                return
            ids = [p_["id"] for p_ in pending] if (cmd == "allow" and arg.strip().lower() == "all") else [pending[0]["id"]]
            self.busy = True
            self.jobs.put(("resolve", (plan, ids, cmd == "allow", "" if cmd == "allow" else arg)))
            return
        if cmd == "done" and not arg:
            self.toast("/done and the id of the step or outcome you did (e.g. /done s4)", P.ink3)
            return
        self.busy = True
        self.jobs.put(("run", (plan, {"done": [arg]} if cmd == "done" else {"retry": [arg] if arg else []} if cmd == "retry"
                               else {"cancel": True} if cmd == "stop" else {})))

    # ------------------------------------------------------------------ drawing
    def layout(self):
        W, H = self.screen.cols, self.screen.rows
        top, bottom = 3, H - 3
        if W < 46 or H < 14:
            return None, (2, top, W - 4, bottom - top)
        if W >= 104:
            nw = int(W * 0.46)
            return (1, top, nw, bottom - top), (nw + 3, top, W - nw - 6, bottom - top)
        nh = min(max(7, int((bottom - top) * 0.42)), (bottom - top) - MIN_TEXT_ROWS - 1)   # the words come first
        if nh < 5:
            return None, (2, top, W - 4, bottom - top)
        return (1, top, W - 2, nh), (3, top + nh + 1, W - 6, bottom - top - nh - 1)

    def draw(self) -> Screen:
        t0 = time.perf_counter()
        s = self.screen
        s.clear()
        W = s.cols
        s.put(1, 3, WORDMARK, P.ink)
        label = STATE_LABEL.get(self.nucleus.state, "")
        halted = bool(self.runtime and self.runtime_halted())
        if halted:   # halt stops actions (writes, test runs); a question is still answered
            label = "actions halted"
        if self.busy and not label:
            label = "working"
        if label:
            text = caps(label)
            if halted and len(text) + 30 <= W - 20:   # what halt does, in plain words after the label
                text += "  ·  questions still answered"
            if len(text) > W - 20:
                text = label[: W - 20]
            s.put(1, W - 3 - len(text), text, P.amber if halted or label == "contradiction" else P.ink3)
        from .status import status_line
        if not (self.boot_error and self.runtime is None):
            s.put(2, 3, status_line(self, W - 6), P.ink3)
        self.nucleus.pin_meaning = self.mode in ("memory", "entity", "claim") or (self.focus == "list" and self.mode == "answer")
        nuc, content = self.layout()
        if nuc:
            x, y, w, h = nuc
            cv = Canvas(w, h)
            labels = self.nucleus.draw(cv)
            for r, c, ch, rgb in cv.cells(P.bg):
                s.put(y + r, x + c, ch, rgb)
            for r, c, text, rgb in labels:
                if 0 <= r < h:
                    s.put(y + r, max(x, min(x + w - len(text), x + c - len(text) // 2)), text, rgb)
            if self.nucleus.state == "loading" or not self.nucleus.ids:
                msg = "reading your records" if self.runtime is None and not self.boot_error else (
                    "no records yet" if self.field_info is not None else "")
                if msg:
                    s.put(y + h // 2, x + max(0, (w - len(msg)) // 2), msg, P.ink3)
        cx, cy, cw_, ch_ = content
        self._sel_line = None
        lines = self.content(max(20, cw_))
        self.content_h = ch_
        if self._follow and self._sel_line is not None:   # the selected row stays in view
            if self._sel_line < self.scroll:
                self.scroll = self._sel_line
            elif self._sel_line >= self.scroll + ch_:
                self.scroll = self._sel_line - ch_ + 3
        self._follow = False
        self._more = max(0, len(lines) - ch_ - self.scroll)   # lines below the pane: said in the hint row
        self.scroll = max(0, min(self.scroll, max(0, len(lines) - ch_)))
        for i, ln in enumerate(lines[self.scroll: self.scroll + ch_]):
            s.spans(cy + i, cx, ln, limit=cx + cw_)
        if len(lines) > ch_:
            frac = self.scroll / max(1, len(lines) - ch_)
            s.put(cy + int(frac * (ch_ - 1)), cx + cw_ + 1, "│", P.line)
        self.draw_composer()
        if self.first_frame_s is None:
            self.first_frame_s = time.monotonic() - self.started
        self.frame_ms.append((time.perf_counter() - t0) * 1000)
        self.frame_ms = self.frame_ms[-120:]
        return s

    def runtime_halted(self) -> bool:
        return bool(self.home and self.home.get("halted")) or bool(self.session.turn.get("halted"))

    def draw_composer(self) -> None:
        s = self.screen
        W, H = s.cols, s.rows
        row = H - 2
        prompt = "›"
        col = s.put(row, 3, prompt, P.copper if self.focus == "composer" else P.ink3)
        col += 1
        room = W - col - 3
        b, c = self.buf, self.cur
        start = max(0, c - room + 1)
        view = b[start:start + room]
        if not b and self.focus == "composer":
            ph = "ask anything  ·  /m searches your records  ·  ? keys"
            if self.boot_error and self.runtime is None:   # nothing will answer: say so where the person is looking
                ph = ("no identity here: run `alter setup`, then `mayank` again" if "identity" in self.boot_error.lower()
                      else "your store could not be opened: see above")
            s.put(row, col, ph[:room], P.ink3)
            s.put(row, col, ph[:1], P.ink3, ul=True)
        else:
            s.put(row, col, view, P.ink)
            if self.focus == "composer":
                cc = col + (c - start)
                ch = b[c] if c < len(b) else " "
                s.put(row, cc, ch, P.bg if s.depth == 24 else None, ul=True)
                s.cells[row][cc] = (ch, P.ink, True, True)
        now = time.monotonic()
        if self.notice and self.notice[2] > now:
            s.put(H - 1, 5, self.notice[0][: W - 8], self.notice[1])
        else:
            self.notice = None
            hint = self.hint()
            if self._more > 0:
                hint = (hint + "  ·  " if hint else "") + f"pgdn: {self._more} more line{'s' if self._more != 1 else ''}"
            if hint:
                s.put(H - 1, 5, hint[: W - 8], P.ink3)
        if self.composer_ready_s is None:
            self.composer_ready_s = time.monotonic() - self.started

    def hint(self) -> str:
        if self.boot_error and self.runtime is None:
            return "nothing can be asked until this is fixed  ·  /quit"
        if self.pending:
            return f"{len(self.pending)} question{'s' if len(self.pending) != 1 else ''} waiting  ·  esc drops {'it' if len(self.pending) == 1 else 'them'}"
        if self.busy and self.mode == "answer" and not self.session.turn.get("done"):
            return "esc stops waiting  ·  ctrl-c stops waiting, again quits"
        o = self.session.turn.get("objective") or {}
        if o.get("pending") and not o.get("running"):
            return "/allow  ·  /allow all  ·  /deny why  ·  /show what it would write  ·  /stop"
        if o.get("running"):
            return "working in " + str(o.get("project") or "the project") + "  ·  each write and test run waits for you  ·  /halt stops everything"
        if self.focus == "list" and self.mode != "claim":
            return "↑↓ select  ·  enter open  ·  esc back"
        if self.mode == "answer" and self.session.turn["claims"]:
            return "tab claims  ·  /check asks a second model (one call)  ·  esc home"
        if self.mode in ("memory",):
            return "tab results  ·  esc back"
        if self.mode == "discover":
            return "tab suggestions  ·  enter: its command in the composer  ·  /discover no N  ·  esc back"
        if self.mode == "you":
            return "/try one on your own  ·  esc back"
        if self.mode == "try":
            step = (self.trying or {}).get("step")
            return {"sure": "how sure, before the question: " + " ".join(map(str, SURE)) + "  ·  esc cancels",
                    "answer": "your answer, then enter (it stays on this computer)  ·  esc cancels",
                    "mark": "/right  ·  /wrong  (your own mark)  ·  esc cancels",
                    "self": "/right  ·  /wrong  (your own mark)  ·  esc cancels"}.get(step, "esc back")
        if self.mode == "claim":
            return "←→ choose evidence  ·  enter opens that record  ·  ↑↓ other claims  ·  esc back"
        if self.mode in ("entity", "help", "why", "show"):
            return "esc back"
        return ""

    # ------------------------------------------------------------------ content
    def content(self, w: int) -> list[list]:
        fn = getattr(self, "view_" + self.mode, self.view_home)
        return fn(w)

    def _label(self, text: str) -> list:
        return [(caps(text), (P.ink3, False, False))]

    def view_help(self, w: int) -> list[list]:
        out = [self._label("keys"), []]
        doc = __doc__.split("Keys", 1)[1]
        for ln in doc.strip("\n").split("\n"):
            if ln.strip() == "Commands":
                out += [[], self._label("commands"), []]
                continue
            out.append([(ln.strip()[: w], (P.ink2, False, False))])
        out += [[], self._label("what you see"), []]
        out += blocks.wrap([("Each point is one of your records, placed by the meaning of its text (the store's embedder, "
                             "projected to three dimensions): near means similar. Brightness at rest is the record's weight, "
                             f"faded by age with a {int(self.nucleus_half_life())}-day half-life; during a question it is "
                             "the record's measured relevance. Violet shells carry no record: they are structure. Amber "
                             "marks a possible conflict: a record may say otherwise, or two models disagree. It is a "
                             "flag to look at, not a verdict. Branches above are the models routing chose; nodes below are the "
                             "answer's claims, joined to the records they rest on.", (P.ink2, False, False))], w)
        return out

    @staticmethod
    def nucleus_half_life() -> float:
        from .nucleus import HALF_LIFE_DAYS
        return HALF_LIFE_DAYS

    def view_home(self, w: int) -> list[list]:
        out: list[list] = []
        if self.boot_error:
            out += blocks.wrap([(self.boot_error, (P.amber, False, False))], w)
            return out
        h = self.home
        if h is None:
            return [[("reading what needs you…", (P.ink3, False, False))]] if self.runtime else []

        def section(title, rows, colour=P.ink2):
            if not rows:
                return
            out.append(self._label(title))
            for text in rows:
                out.extend(blocks.wrap([(text, (colour, False, False))], w, indent="  ", first="  "))
            out.append([])

        if h.get("halted"):
            section("halted", ["Execution is stopped. /resume to continue."], P.amber)
        section("objectives", [f"{g['text']}  · {g['status'].replace('_', ' ')}" for g in h["goals"]])
        section("waiting for you", [x["text"] for x in h["waiting"]])
        section("due to resolve", [f"{b['text']}  · by {b['by']}" for b in h["due"]])
        wv = h.get("watches")
        if wv and (wv.get("alerts") or wv.get("unrated")):
            section("watches", [wv.get("headline") or f"{wv['alerts']} new alert(s)"])
        section("running", [f"{x['text']}  · {x['status']}" for x in h["running"]])
        section("new this week", [f"{KIND_WORD.get(x['kind'], x['kind'])} · {x['text']}  · {ago(x['age_s'])}" for x in h["recent"]])
        since = h.get("since")
        if since and since.get("events"):
            by = ", ".join(f"{n} {ev}" for ev, n in since["by"][:4])
            section("since you were last here", [f"{since['events']} recorded actions: {by}"], P.ink3)
        section("the kernel", self.extra_home, P.ink2)
        fs = (self.discovered or {}).get("findings") or []
        if fs:
            section("you could also", [f"{f['name']}: {f['evidence']}" for f in fs[:2]]
                    + ([f"{len(fs) - 2} more · /discover"] if len(fs) > 2 else ["/discover shows how"]), P.ink2)
        if not out:
            out += [[("Nothing is waiting on you.", (P.ink2, False, False))], []]
        if self.field_info:
            fi = self.field_info
            emb = str(fi["embedder"] or "").split("/")[-1]
            line = f"{fi['n']} records · {fi['links']} relations · " + (f"placed by {emb}" if emb else "placing them by meaning…")
            if fi.get("demo"):
                line += f" · {fi['demo']} marked demo"
            out.append([(line, (P.ink3, False, False))])
            if fi.get("errors"):
                out.append([("could not read: " + ", ".join(fi["errors"]), (P.ink3, False, False))])
        if h.get("unread"):
            out.append([("not shown (unreadable): " + ", ".join(h["unread"]), (P.ink3, False, False))])
        return out

    def view_answer(self, w: int) -> list[list]:
        t = self.session.turn
        out: list[list] = []
        if not t["question"]:
            return self.view_home(w)
        origin = "" if t["origin"] in (None, "terminal") else f"  · asked in the {t['origin']}"
        out += blocks.wrap([(t["question"], (P.ink3, False, False)), (origin, (P.ink3, False, False))], w, indent="  ", first="› ")
        out.append([])
        steps = []
        fy = (t["plan"] or {}).get("for_you") or {}
        if fy.get("mode") or fy.get("preference"):
            bits = []
            if fy.get("mode") and fy.get("mode") != "plan":
                bits.append(f"{fy['mode']} mode" + (f" ({fy['why']})" if fy.get("why") and fy.get("source") != "default" else ""))
            if fy.get("preference"):
                bits.append(f"{fy['preference']} routing")
            if bits:
                steps.append("for you: " + " · ".join(bits))
        if t["hits"] or t["plan"] or t["answer"]:
            about = t["about"]
            steps.append(f"{about} of your records are about this" if about else "none of your records is about this")
        if t["plan"] and t["plan"].get("mode") == "kernel" and t["plan"].get("chosen") == "kernel":
            steps.append(t["plan"].get("why") or "sent to the kernel")
        elif t["plan"] and t["plan"].get("mode") == "plan":
            steps.append(t["plan"].get("why") or "compiled into an objective")
        elif t["plan"]:
            p = t["plan"]
            if p.get("refused"):
                steps.append(f"routing refused: {p['refused']}")
            else:
                fb = f" (then {', '.join(x.split(':')[-1] for x in p['fallbacks'][:2])})" if p.get("fallbacks") else ""
                steps.append(f"pinned to {p['chosen']} (/model auto undoes it)" if p.get("pinned") else f"routed to {p['chosen']}{fb}")
        a = t["answer"]
        answer_first = bool(a) and not t.get("objective")   # the answer, then how it was reached: the words come first
        verdict = None
        if a:
            cost = a.get("cost_usd")
            bits = [f"answered by {a['served_by']}", f"in {a['seconds']:.1f} s" if a.get("seconds") is not None else None,
                    f"${cost:.4f}" if isinstance(cost, (int, float)) and cost else None,
                    f"{len(a.get('sent') or [])} record(s) sent"]
            fo = a.get("follows") or {}
            if fo.get("turns"):   # the earlier exchanges that went with it (conversation.py); /new starts afresh
                bits.append(f"following on from {fo['turns']} earlier exchange{'s' if fo['turns'] != 1 else ''}")
            if a.get("test_double"):
                bits.append("a test double, not a model")
            if a.get("status"):
                bits.append(a["status"])
            steps = [s for s in steps if not s.startswith("routed to")]
            if answer_first:
                verdict = " · ".join(b for b in bits if b)
            else:
                steps.append(" · ".join(b for b in bits if b))
            steps += list(fo.get("left_out") or [])
        if t.get("read_as"):
            steps.append(f"read as {t['read_as']}: it continues the last calculation")
        if not t["done"] and not a and not t.get("objective"):
            waited = time.monotonic() - t.get("_t0", time.monotonic())
            who = (t["plan"] or {}).get("chosen")
            name = who.split(':')[-1] if who else 'the model'
            if t.get("partial"):
                steps.append(f"{name} is writing · {waited:.0f} s")
            elif t.get("draft"):
                steps.append(f"{name} is writing the objective · {waited:.0f} s")
            else:
                steps.append(f"waiting for {name} · {waited:.0f} s" if t["plan"] else f"reading your records · {waited:.1f} s")
        def lines_steps():
            o2: list = []
            for s_ in steps:
                o2 += blocks.wrap([(s_, (P.ink3, False, False))], w, indent="  ", first="  ")
            for e in t["errors"]:
                o2 += blocks.wrap([(e, (P.amber, False, False))], w, indent="  ", first="  ")
            return o2

        def lines_checks():
            o2: list = []
            for c in (a or {}).get("checks") or []:
                mark = "✓" if c.get("ok") else "✕"
                o2 += blocks.wrap([(f"{mark} {c.get('name')}: {c.get('how')}", (P.ink2 if c.get("ok") else P.amber, False, False))],
                                  w, indent="    ", first="  ")
            return o2
        if answer_first:
            out += blocks.render(blocks.parse(a.get("text") or ""), w)
            out.append([])
            out += blocks.wrap([(verdict, (P.ink3, False, False))], w, indent="  ", first="  ")
            out += lines_checks()
            out += lines_steps()
        else:
            out += lines_steps()
            if t.get("objective"):
                out += self._objective(t["objective"], w)
            out += lines_checks()
        if a and not answer_first:
            out.append([])
            out += blocks.render(blocks.parse(a.get("text") or ""), w)
        elif a:
            pass
        elif t.get("partial"):   # the answer as it is written; claims and checks wait for the whole of it
            out.append([])
            out += blocks.render(blocks.parse(t["partial"] + " ▍"), w)
        if t.get("draft") and not t.get("objective"):   # an objective being written: a draft, not yet checked
            d = t["draft"]
            out += [[], [("D R A F T", (P.ink3, False, False)),
                         (f"   being written · code checks it before it becomes your objective", (P.ink3, False, False))]]
            if d.get("readings"):
                out += blocks.wrap([("most likely reading: ", (P.ink3, False, False)), (d["readings"][0], (P.ink2, False, False))],
                                   w, indent="    ", first="  ")
            for i, st in enumerate(d.get("steps") or []):
                out += blocks.wrap([(f"{i + 1}. ", (P.ink3, False, False)), (st, (P.ink2, False, False))], w,
                                   indent="     ", first="  ")
        if t["claims"]:
            out += [[], self._label("claims")]
            counts = {}
            for c in t["claims"]:
                counts[c["state"]] = counts.get(c["state"], 0) + 1
            out.append([("  " + "  ·  ".join(f"{n} {WORD.get(k, k)}" for k, n in counts.items()), (P.ink3, False, False))])
            for c in t["claims"]:
                sel = self.focus == "list" and self.sel == c["i"] and self.mode == "answer"
                g = GLYPH.get(c["state"], "·")
                col = CLAIM_COLOUR.get(c["state"], P.ink3)
                tcol = P.ink if sel else P.ink2
                first = ("▸ " if sel else "  ") + g + " "
                if sel:
                    self._sel_line = len(out)
                lines = blocks.wrap([(c["text"], (tcol, False, False))], w, indent="    ", first=first)
                lines[0][0] = (first[:2], (P.copper, False, False))
                lines[0].insert(1, (g + " ", (col, False, False)))
                agreed_by = [h["by"] for h in c.get("history", []) if str(h.get("by", "")).startswith("second model")]
                if agreed_by and c["state"] not in ("disputed",):
                    lines[-1].append(("  ◐ not disputed by a second model", (P.cyan, False, False)))
                out += lines
                if c.get("correction"):
                    out += blocks.wrap([(f"correction ({c['correction']['by']}): ", (P.amber, False, False)),
                                        (c["correction"].get("text") or c["correction"].get("why") or "", (P.ink2, False, False))],
                                       w, indent="      ", first="      ")
            for ch in t["checks"]:
                out.append([(f"  second model {ch['by']}: {'done' if ch['done'] else 'checking…'}", (P.ink3, False, False))])
        if t.get("learned"):
            out += [[]] + self._learned(t["learned"], w)
        elif a and t["done"] and not str(a.get("served_by", "")).startswith("kernel"):
            out += [[], [("  did it work?  /yes  ·  /no  ·  /fixed   (MAYANK learns from it)", (P.ink3, False, False))]]
        return out

    def _objective(self, o: dict, w: int) -> list[list]:
        """An ambition as an objective: the compiler's record, in the order a person reads it."""
        out: list[list] = [[]]
        if o.get("error"):
            return out + blocks.wrap([(o["error"], (P.amber, False, False))], w)
        st = o.get("status")
        colour = P.amber if st in ("needs_answers", "blocked") else (P.cyan if st == "approved" else P.ink3)
        out.append([("O B J E C T I V E", (P.ink3, False, False)), ("   " + (o.get("status_words") or ""), (colour, False, False))])
        out += blocks.wrap([(o.get("goal") or "", (P.ink, True, False))], w)
        rd = [r for r in o.get("readings") or [] if r.get("goal")]
        if len(rd) > 1:
            out += [[], self._label("readings")]
            for r in rd:
                p = r.get("p")
                bar = "█" * int(round((p or 0) * 20)) if isinstance(p, (int, float)) else ""
                out += blocks.wrap([(f"{bar:<20} ", (P.copper, False, False)),
                                    (f"{p:.2f}  " if isinstance(p, (int, float)) else "?     ", (P.ink3, False, False)),
                                    (r["goal"], (P.ink2, False, False))], w, indent=" " * 28, first="  ")
        if o.get("outcomes"):
            out += [[], self._label("you will have")]
            for x in o["outcomes"]:
                tag = (x.get("by") or "") + ("  · restored from your words" if x.get("restored") else "")
                out += blocks.wrap([(x.get("text") or "", (P.ink, False, False)), (f"   {tag}", (P.ink3, False, False))], w,
                                   indent="    ", first="  ◇ ")
        if o.get("criteria"):
            out += [[], self._label("done when")]
            for c in o["criteria"]:
                out += blocks.wrap([(c, (P.ink2, False, False))], w, indent="    ", first="  · ")
        if o.get("steps"):
            out += [[], self._label("the way there")]
            for st_ in sorted(o["steps"], key=lambda z: (z.get("level") or 1)):
                after = f"  after {', '.join(st_['after'])}" if st_.get("after") else ""
                out += blocks.wrap([(f"{st_.get('id')} ", (P.copper, False, False)), (st_.get("text") or "", (P.ink2, False, False)),
                                    (after, (P.ink3, False, False))], w, indent="      ", first=f"  {st_.get('level') or 1}  ")
        if o.get("assumed"):
            out += [[], self._label("assumed, not asked")]
            for a_ in o["assumed"]:
                out += blocks.wrap([(a_, (P.ink3, False, False))], w, indent="    ", first="  · ")
        for title, key, col in (("needs from you", "questions", P.amber), ("yours to do", "yours", P.ink2),
                                ("the folder does not allow", "missing", P.amber), ("MAYANK cannot", "unsupported", P.ink3)):
            if o.get(key):
                out += [[], self._label(title)]
                for q in o[key]:
                    out += blocks.wrap([(q, (col, False, False))], w, indent="    ", first="  ? " if key == "questions" else "  · ")
        out += self._run_section(o, w)
        cost = o.get("cost_usd")
        foot = " · ".join(x for x in (f"compiled by {o['served_by']}" if o.get("served_by") else None,
                                       f"{o['seconds']:.1f} s" if isinstance(o.get("seconds"), (int, float)) else None,
                                       f"${cost:.4f}" if isinstance(cost, (int, float)) else None, o.get("plan")) if x)
        out += [[], [("  " + foot, (P.ink3, False, False))]]
        rs = o.get("run_status")
        nxt = ("/answer and your answer" if st == "needs_answers" else "/approve when it reads right: in a project folder it "
               "starts working at once, and each write and test run waits for you" if st in ("ready", "awaiting_approval")
               else "" if o.get("running") or o.get("pending")
               else "/run to start it here (inside a project folder)" if st == "approved" and not rs
               else "your part: /done and the id when you have done it" if rs == "awaiting_you"
               else "/retry to try the stopped part again, or /stop" if rs in ("incomplete", "failed", "halted", "interrupted")
               else "")
        if nxt:
            out.append([("  " + nxt, (P.copper, False, False))])
        return out

    def _run_section(self, o: dict, w: int) -> list[list]:
        """How the run stands, from the plan's own record: each step's state, what waits on the person, what is
        happening now (the audit chain), and which outcomes are met. Nothing here is the model's word."""
        if not (o.get("running") or o.get("run_status") or o.get("state")):
            return []
        out: list[list] = [[]]
        rs = "running" if o.get("running") else o.get("run_status")
        col = P.cyan if rs == "running" else P.amber if rs in ("waiting", "incomplete", "failed", "halted", "interrupted") else (
            P.plat if rs == "done" else P.ink2)
        elapsed = f" · {time.monotonic() - self.run_started:.0f} s" if o.get("running") and self.run_started else (
            f" · {o['seconds']:.0f} s" if isinstance(o.get("seconds"), (int, float)) and not o.get("running") else "")
        comp = o.get("completion") or {}
        prog = f" · {comp.get('steps_done', 0)} of {comp.get('steps_total', 0)} steps" if comp else ""
        out.append([("R U N", (P.ink3, False, False)), (f"   {o.get('run_words') or rs}{prog}{elapsed}", (col, False, False))])
        if o.get("project"):
            out.append([(f"  in project {o['project']}", (P.ink3, False, False))])
        state = o.get("state") or {}
        for st_ in sorted(o.get("steps") or [], key=lambda z: (z.get("level") or 1)):
            s_ = state.get(st_.get("id"), "not_started")
            g, c = STEP_GLYPH.get(s_, ("·", P.ink3))
            out += blocks.wrap([(f"{g} ", (c, False, False)), (f"{st_.get('id')} ", (P.copper, False, False)),
                                (st_.get("text") or "", (P.ink2, False, False)), (f"  {s_.replace('_', ' ')}", (P.ink3, False, False))],
                               w, indent="      ", first="  ")
        if o.get("running") and self.activity:
            out += [[], self._label("now")]
            for t0, line in self.activity[-4:]:
                out += blocks.wrap([(line, (P.ink2, False, False))], w, indent="    ", first="  · ")
        if o.get("pending"):
            out += [[], [("W A I T S   F O R   Y O U", (P.amber, False, False))]]
            for p_ in o["pending"]:
                size = f" · {p_['lines']} lines" if p_.get("lines") else ""
                lv = p_.get("risk")
                tag = f"  {lv} risk" if lv else ""
                out += blocks.wrap([(f"{p_.get('tool')} ", (P.ink, True, False)), (p_.get("target") or "", (P.ink, False, False)),
                                    (size, (P.ink3, False, False)),
                                    (tag, (P.amber if lv == "high" else P.copper if lv == "medium" else P.cyan, False, False))],
                                   w, indent="      ", first="  ◌ ")
                if p_.get("reason"):
                    out += blocks.wrap([("wants to: " + p_["reason"], (P.ink3, False, False))], w, indent="      ", first="      ")
                if p_.get("asks"):
                    out += blocks.wrap([("asks because: " + p_["asks"], (P.ink3, False, False))], w, indent="      ", first="      ")
            out.append([("  /allow  ·  /allow all  ·  /deny why  ·  /show", (P.copper, False, False))])
        os_ = o.get("outcomes_state") or {}
        if os_ and not o.get("running"):
            met = sum(1 for v in os_.values() if v in ("met", "yours_done"))
            out.append([(f"  outcomes met: {met} of {len(os_)}", (P.plat if met == len(os_) else P.ink3, False, False))])
        return out

    def _learned(self, ln: dict, w: int) -> list[list]:
        """The person's verdict, and MAYANK's belief about it before and after: the posterior predictive of
        ALTER's Bayesian linear policy for this answer's context (policy/learned.py), drawn as two curves."""
        out = [self._label("learned from you")]
        verdict = "it worked" + (", after your correction" if ln.get("corrected") else "") if ln.get("worked") else "it did not work"
        out += blocks.wrap([(f"you said {verdict}", (P.ink, False, False)),
                            (f" · reward {ln['reward']:.2f}" if isinstance(ln.get("reward"), (int, float)) else "", (P.ink3, False, False))], w)
        b, a = ln.get("before"), ln.get("after")
        if not (b and a):
            return out + blocks.wrap([("this answer carried no context to learn about, so no belief moved", (P.ink3, False, False))], w)
        out += blocks.wrap([(f"belief in {ln.get('what')}", (P.ink3, False, False))], w)
        out.append([(f"  before {b['mean']:.2f} ± {b['sd']:.2f}", (P.violet, False, False)),
                    ("   →   ", (P.ink3, False, False)), (f"after {a['mean']:.2f} ± {a['sd']:.2f}", (P.plat, True, False)),
                    (f"   ({a['n']} lesson{'s' if a['n'] != 1 else ''} from you so far)", (P.ink3, False, False))])
        out += belief_plot(b, a, min(w, 64), 5)
        return out

    def view_discover(self, w: int) -> list[list]:
        """What MAYANK can do for you that you have not used: only on evidence from your own store (discover.py)."""
        out = [self._label("what mayank can do for you"), []]
        d = self.discovered
        if d is None:
            return out + [[("reading your store…", (P.ink3, False, False))]]
        fs = d["findings"]
        if not fs:
            out += blocks.wrap([("Nothing to suggest: either you already use what your store shows would help, or "
                                 "there is not enough of your own evidence yet. Suggestions appear only on evidence.",
                                 (P.ink2, False, False))], w)
        for i, f in enumerate(fs):
            sel = self.focus == "list" and self.sel == i
            out.append([(("▸ " if sel else "  ") + f"{i + 1}. ", (P.copper, False, False)),
                        (f["name"], (P.ink, True, False))])
            out += blocks.wrap([(f["does"], (P.ink2, False, False))], w, indent="     ", first="     ")
            out += blocks.wrap([("why you: ", (P.ink3, False, False)), (f["evidence"], (P.cyan, False, False))], w,
                               indent="     ", first="     ")
            if f.get("first"):
                out += blocks.wrap([("first: ", (P.ink3, False, False)), (f["first"], (P.amber, False, False))], w,
                                   indent="     ", first="     ")
            out += blocks.wrap([("try: ", (P.ink3, False, False)), (f["command"], (P.copper, False, False))], w,
                               indent="     ", first="     ")
            out += blocks.wrap([("it will not: ", (P.ink3, False, False)), (f["wont"], (P.ink3, False, False))], w,
                               indent="     ", first="     ")
            out.append([])
        foot = (f"Read from your store on this computer in {d['ms']:.0f} ms (the newest {d['read']['recent']} requests' "
                "text, counts for the rest); nothing was sent anywhere. Strongest evidence first.")
        if d.get("dismissed"):
            foot += f" You said no to {len(d['dismissed'])}."
        if d.get("failed"):
            foot += " Could not read: " + ", ".join(d["failed"]) + "."
        out += blocks.wrap([(foot, (P.ink3, False, False))], w)
        return out

    def view_you(self, w: int) -> list[list]:
        """What you know, measured on what you did without help (you.py)."""
        from ..you import headline
        out = [self._label("what you know"), []]
        m = self.you
        if m is None:
            return out + [[("reading what you did on your own…", (P.ink3, False, False))]]
        out += blocks.wrap([(headline(m), (P.ink, True, False))], w)
        out.append([])
        for title, key, empty, colour in (("know", "know", "nothing yet with enough evidence", P.cyan),
                                          ("think you know", "think", "nothing the evidence disputes", P.amber),
                                          ("yet to discover", "discover", "nothing you have only done with help", P.copper),
                                          ("check again", "review", "nothing due", P.ink2)):
            out.append(self._label(title))
            if not m[key]:
                out.append([("  " + empty, (P.ink3, False, False))])
            for r in m[key]:
                out += blocks.wrap([(r["skill"] + "  ", (P.ink, True, False)), (r["evidence"], (colour, False, False))], w,
                                   indent="    ", first="  ")
            out.append([])
        if m["goals"]:
            out += blocks.wrap([("you said you want to get better at: ", (P.ink3, False, False)),
                                (", ".join(m["goals"]), (P.ink2, False, False))], w)
        nxt = m["next"]
        out += blocks.wrap([("/try ", (P.copper, True, False)),
                            ((f"checks {nxt['skill']} on your own (predicted {nxt['p_correct']:.0%} right)") if nxt else
                             "SKILL checks one on your own: how sure you are first, then a question, with no help",
                             (P.ink2, False, False))], w)
        out.append([])
        return out + blocks.wrap([(m["basis"], (P.ink3, False, False))], w)

    def view_try(self, w: int) -> list[list]:
        """One check on your own: how sure first, then the question, your answer, the reference, your mark."""
        out = [self._label("on your own"), []]
        t = self.trying
        if not t:
            return out + [[("/try SKILL starts a check on your own", (P.ink3, False, False))]]
        step = t.get("step")
        if step == "picking":
            return out + [[("finding the skill whose predicted success alone is nearest 85%…", (P.ink3, False, False))]]
        if step == "none":
            return out + blocks.wrap([("No skills yet. /try SKILL names one: anything you want to be able to do yourself.",
                                       (P.ink2, False, False))], w)
        out += [[("skill  ", (P.ink3, False, False)), (t["skill"], (P.ink, True, False))], []]
        if step == "sure":
            return out + blocks.wrap([("How sure are you that you can do this alone? Type " + " ".join(map(str, SURE)) +
                                       " (percent), before you see the question.", (P.ink2, False, False))], w)
        out += [[("you said  ", (P.ink3, False, False)), (f"{t['confidence']:.0%} sure", (P.amber, False, False))], []]
        if step == "writing":
            return out + blocks.wrap([("a question is being written; the model is sent the skill's name only…",
                                       (P.ink3, False, False))], w)
        if step == "self" or t.get("error"):
            out += blocks.wrap([("No question could be written (" + str(t.get("error") or "") + "). Do one of your own "
                                 "from your notes or a book, without help, then mark it /right or /wrong.",
                                 (P.ink2, False, False))], w)
        if t.get("question"):
            out.append(self._label("question" + (f" · written by {t['model']}" if t.get("model") else "")))
            out += blocks.wrap([(t["question"], (P.ink, False, False))], w)
            out.append([])
        if step == "answer":
            return out + blocks.wrap([("Answer in the composer without help, then enter. Your answer stays on this "
                                       "computer; nothing is sent.", (P.ink2, False, False))], w)
        if t.get("mine") is not None:
            out.append(self._label("your answer"))
            out += blocks.wrap([(t["mine"], (P.ink, False, False))], w)
            out.append([])
        if t.get("reference"):
            out.append(self._label("reference answer"))
            out += blocks.wrap([(t["reference"], (P.cyan, False, False))], w)
            out.append([])
        if step in ("mark", "self"):
            out += blocks.wrap([("Mark it yourself: /right or /wrong. Only your mark is recorded.", (P.copper, False, False))], w)
        elif step == "marking":
            out.append([("recording…", (P.ink3, False, False))])
        elif step == "done":
            r = t.get("result") or {}
            right = "right" if r.get("correct") else "wrong"
            before = r.get("mastery_before")
            moved = (f"mastery {before:.2f} → {r['mastery_after']:.2f}" if before is not None else
                     f"mastery {r.get('mastery_after', 0):.2f} (first check of it)")
            out += blocks.wrap([(f"recorded: {right}, you said {t['confidence']:.0%} sure · {moved}",
                                 (P.ink, True, False))], w)
            out += blocks.wrap([("/you shows where you stand  ·  /try again", (P.ink3, False, False))], w)
        return out

    def view_claim(self, w: int) -> list[list]:
        t = self.session.turn
        if not t["claims"]:
            return self.view_answer(w)
        c = t["claims"][min(self.sel, len(t["claims"]) - 1)]
        from .verify import uncertainty
        col = CLAIM_COLOUR.get(c["state"], P.ink3)
        out = [self._label(f"claim {c['i'] + 1} of {len(t['claims'])}"), []]
        out += blocks.wrap([(c["text"], (P.ink, False, False))], w)
        out += [[], [(GLYPH.get(c["state"], "·") + " " + WORD.get(c["state"], c["state"]), (col, True, False))]]
        out += blocks.wrap([(uncertainty(c), (P.ink2, False, False))], w)
        out += [[], self._label("method")]
        out += blocks.wrap([(c.get("method") or "not checked yet", (P.ink2, False, False))], w)
        ev = c.get("evidence") or []
        out += [[], self._label("evidence")]
        if not ev:
            out.append([("none of your records", (P.ink3, False, False))])
        for j, e in enumerate(ev):
            mark = "  ◆ contested  " if e.get("conflict") else ""
            chosen = self.focus == "list" and j == min(self.ev_sel, len(ev) - 1)
            out += blocks.wrap([(f"{KIND_WORD.get(e.get('kind'), e.get('kind'))} · ", (P.ink3, False, False)),
                                (e.get("label", ""), (P.ink, False, False)), (mark, (P.amber, False, False))], w,
                               indent="    ", first="▸ " if chosen else "  ")
            sim = e.get("similarity")
            why = (f"similarity {sim:.2f}" if sim is not None else f"relevance {e.get('relevance', 0):.2f}") + \
                  (f" · shares {', '.join(e['shared'])}" if e.get("shared") else "")
            out.append([("    " + why, (P.ink3, False, False))])
        if c.get("correction"):
            k = c["correction"]
            out += [[], self._label("correction")]
            out += blocks.wrap([(f"from {k['by']}: ", (P.amber, False, False)), (k.get("text") or "", (P.ink, False, False))], w)
            if k.get("why"):
                out += blocks.wrap([("why: " + k["why"], (P.ink2, False, False))], w)
            out += blocks.wrap([("The original claim is kept above; nothing was overwritten.", (P.ink3, False, False))], w)
        if c.get("history"):
            out += [[], self._label("history")]
            for hh in c["history"]:
                out += blocks.wrap([(f"{WORD.get(hh['state'], hh['state'])} · {hh.get('by', '')}", (P.ink3, False, False))], w,
                                   indent="    ", first="  ")
        a = t["answer"] or {}
        out += [[], self._label("receipt")]
        for line in (f"interaction {a.get('interaction')}", f"answered by {a.get('served_by')}",
                     f"cost ${a.get('cost_usd') or 0:.4f}", f"records sent with the question: {len(a.get('sent') or [])}",
                     f"withheld by egress rules: {a.get('withheld') or 0}"):
            out.append([("  " + line, (P.ink3, False, False))])
        return out

    def view_why(self, w: int) -> list[list]:
        """The last answer's receipt, from the session's own events."""
        t = self.session.turn
        a, p = t["answer"] or {}, t["plan"] or {}
        out = [self._label("receipt"), []]
        out += blocks.wrap([(t["question"], (P.ink, False, False))], w)
        rows = [("route", p.get("why") or (f"pinned to {p.get('chosen')}" if p.get("pinned") else f"routed to {p.get('chosen')}")),
                ("answered by", a.get("served_by")), ("status", a.get("status")),
                ("time", f"{a['seconds']:.2f} s" if a.get("seconds") is not None else None),
                ("cost", f"${a.get('cost_usd') or 0:.4f}"), ("records sent", str(len(a.get("sent") or []))),
                ("withheld by egress rules", str(a.get("withheld") or 0)), ("id", a.get("interaction")),
                ("records about it", str(t["about"]))]
        for k, v in rows:
            if v:
                out += blocks.wrap([(f"{k}: ", (P.ink3, False, False)), (str(v), (P.ink2, False, False))], w, indent="    ")
        if a.get("checks"):
            out += [[], self._label("checks")]
            for c in a["checks"]:
                out += blocks.wrap([(("✓ " if c.get("ok") else "✕ ") + f"{c.get('name')}: {c.get('how')}",
                                     (P.ink2 if c.get("ok") else P.amber, False, False))], w, indent="    ", first="  ")
        if t["claims"]:
            counts: dict = {}
            for c in t["claims"]:
                counts[c["state"]] = counts.get(c["state"], 0) + 1
            out += [[], self._label("claims"), [("  " + " · ".join(f"{n} {WORD.get(k, k)}" for k, n in counts.items()), (P.ink2, False, False))]]
        sp = p.get("space") or {}
        if sp.get("considered"):
            out += [[], self._label("how the model was chosen")]
            out += blocks.wrap([(f"the request needed a {sp.get('requirement')} model; each model was kept or ruled out by "
                                 "your grants, its size and availability, then ranked by your routing preference",
                                 (P.ink3, False, False))], w)
            for c in sp["considered"]:
                oc = c.get("outcome") or ""
                col = P.plat if oc.startswith("chosen") else (P.ink2 if oc.startswith(("fallback", "kept", "ranked")) else P.ink3)
                out += blocks.wrap([(f"{c.get('model')}", (col, oc.startswith("chosen"), False)), (f"  {oc}", (P.ink3, False, False))],
                                   w, indent="      ", first="  · ")
        return out

    def view_show(self, w: int) -> list[list]:
        """What the action waiting on you would write or run, in full, before you decide."""
        sh = getattr(self, "shown", None) or {}
        out = [self._label("what it would do"), []]
        out += blocks.wrap([(f"{sh.get('tool')} ", (P.ink, True, False)), (sh.get("target") or "", (P.ink, False, False))], w)
        out.append([])
        out += blocks.render([blocks.Block("code", sh.get("body") or "", lang="")], w)
        out += [[], [("  /allow  ·  /deny why  ·  esc back", (P.copper, False, False))]]
        return out

    def view_memory(self, w: int) -> list[list]:
        sr = self.search
        if not sr:
            return [[("searching…", (P.ink3, False, False))]]
        out = [self._label("your records"), []]
        out += blocks.wrap([(f"“{sr['query']}”", (P.ink, False, False)),
                            (f"  · {sum(r['about'] for r in sr['rows'])} about it · nearest by {sr.get('embedder')}",
                             (P.ink3, False, False))], w)
        out.append([])
        if not sr["rows"]:
            out.append([("nothing found", (P.ink3, False, False))])
        for i, r in enumerate(sr["rows"]):
            sel = self.focus == "list" and self.sel == i
            if sel:
                self._sel_line = len(out)
            mark = "▸ " if sel else "  "
            colour = P.ink if r["about"] else P.ink3
            line = [(mark, (P.copper, False, False)), (f"{KIND_WORD.get(r['kind'], r['kind']):<9}", (P.ink3, False, False)),
                    (r["label"][: max(10, w - 20)], (colour, sel, False))]
            out.append(line)
        return out

    def view_entity(self, w: int) -> list[list]:
        e = self.entity
        if not e:
            return self.view_memory(w)
        out = [self._label(KIND_WORD.get(e["kind"], e["kind"])), []]
        out += blocks.wrap([(e["label"], (P.ink, False, False))], w)
        meta = " · ".join(x for x in (e.get("status"), e.get("t", "")[:10] if e.get("t") else None,
                                      f"source {e['source']}" if e.get("source") else None,
                                      "demo" if e.get("demo") else None) if x)
        if meta:
            out.append([(meta, (P.ink3, False, False))])
        if e.get("text") and e["text"] != e["label"]:
            out.append([])
            out += blocks.wrap([(e["text"], (P.ink2, False, False))], w)
        if e.get("links"):
            out += [[], self._label("relations")]
            for rel, other in e["links"][:12]:
                out += blocks.wrap([(rel.replace("_", " ") + " ", (P.ink3, False, False)), (other, (P.ink2, False, False))], w,
                                   indent="    ", first="  ")
        if e.get("score") is not None:
            out += [[], [(f"relevance to “{self.search['query']}”: {e['score']:.3f}"
                          + (f" · shares {', '.join(e['shared'])}" if e.get("shared") else ""), (P.ink3, False, False))]]
        return out


STEP_GLYPH = {"done": ("✓", P.plat), "yours_done": ("✓", P.copper), "in_progress": ("●", P.cyan), "waiting": ("◌", P.amber),
              "incomplete": ("✕", P.amber), "failed": ("✕", P.amber), "halted": ("■", P.amber), "interrupted": ("✕", P.amber),
              "yours": ("◇", P.copper), "blocked": ("·", P.ink3), "cancelled": ("·", P.ink3), "not_started": ("·", P.ink3)}
TOOL_WORDS = {"write_file": "writing", "edit_file": "editing", "run_tests": "running the tests", "read_file": "reading",
              "list_files": "looking through the files", "run_command": "running a command", "record_note": "noting"}


def activity_line(ev: dict) -> str | None:
    """One audit entry as a line a person reads: what the run just did. None for entries that say nothing to them."""
    e, p = ev.get("event") or "", ev.get("payload") or {}
    tool = TOOL_WORDS.get(str(p.get("tool") or ""), str(p.get("tool") or "").replace("_", " "))
    if e == "task.propose":
        lv = f", {p['risk']} risk" if p.get("risk") else ""
        if p.get("status") == "approved":
            return f"went ahead on its own: {tool}{lv} (within your autonomy; /undo reverses a write)"
        if p.get("status") == "denied":
            return f"refused by the governor: {tool}"
        return f"wants to: {tool}" + (f" (waits for you{lv})" if p.get("status") == "awaiting_approval" else "")
    if e == "task.approve":
        return "you allowed it"
    if e == "task.deny":
        return "you refused it"
    if e == "task.finish":
        ms = p.get("ms")
        return f"{tool}: {p.get('status')}" + (f" in {float(ms) / 1000:.1f} s" if isinstance(ms, (int, float)) and ms else "")
    if e.startswith("plan.execute"):
        return f"run recorded: {p.get('status')}"
    if e.startswith("model.call"):
        return "the agent is thinking"
    return None


def belief_plot(before: dict, after: dict, w: int, h: int) -> list[list]:
    """Two normal curves on one axis (reward 0..1, the policy's scale): before in violet, after in platinum. Each
    is the posterior predictive the policy holds; nothing is drawn that it does not."""
    import math as _m
    cv = Canvas(max(10, w - 4), h)
    W, H = cv.w, cv.h

    def curve(d, rgb, inten):
        mu, sd = float(d["mean"]), max(float(d.get("sd_mean", d["sd"])), 1e-3)   # how sure of the mean
        xs = [i / (W - 1) for i in range(W)]
        ys = [_m.exp(-0.5 * ((x - mu) / sd) ** 2) for x in xs]
        top = max(ys) or 1.0
        for i, y in enumerate(ys):
            py = (H - 1) - (y / top) * (H - 2)
            cv.points([i], [py], rgb, inten)
    curve(before, P.violet, 0.7)
    curve(after, P.plat, 1.0)
    for i in range(W):
        cv.points([i], [H - 1], P.line, 0.6)
    rows: list[list] = [[] for _ in range(h)]
    grid = [[(" ", None)] * cv.cols for _ in range(h)]
    for r, c, ch, rgb in cv.cells(P.bg):
        grid[r][c] = (ch, rgb)
    for r in range(h):
        rows[r] = [("  ", (P.ink3, False, False))] + [(ch, (rgb or P.bg, False, False)) for ch, rgb in grid[r]]
    rows.append([("  0", (P.ink3, False, False)), (" " * max(1, cv.cols - 4), (P.ink3, False, False)), ("1", (P.ink3, False, False))])
    return rows


MIN_TEXT_ROWS = 14
ACTION_EVENTS = ("task.", "plan.", "code.", "part.", "tool.", "goal.", "run.")
COMMANDS = {"q", "quit", "exit", "m", "memory", "search", "s", "home", "claims", "check", "cockpit", "halt", "resume",
            "forget", "new", "lite", "help", "keys", "model", "plain", "why", "plan", "ask", "answer", "approve", "yes", "no",
            "fixed", "run", "allow", "deny", "done", "retry", "stop", "show", "autonomy", "undo", "discover", "you", "try",
            "right", "wrong"}
SURE = (50, 60, 70, 80, 90, 99)   # how sure, in percent: beliefs.SELFCHECK_LEVELS (a test holds them together)


# ---------------------------------------------------------------------- the worker: everything slow lives here
def _refuse_jobs(app: App, events: "queue.Queue") -> None:
    """With no store there is no runtime: a job that reaches the queue (a search, /plan, /halt) is answered, never left
    waiting, and the composer is freed."""
    while True:
        job, _ = app.jobs.get()
        if job == "stop":
            return
        events.put(("toast", "not available: there is no store to do that in (see the message above)"))
        events.put(("idle", None))


def worker(app: App, events: "queue.Queue", open_runtime) -> None:
    """Opens the runtime, then runs jobs (questions, searches, checks) one at a time. Each result comes back
    as an event on `events`; nothing here touches the screen."""
    try:
        rt = open_runtime()
    except SystemExit as e:
        msg = (str(e) if str(e) not in ("2", "1") else
               "No ALTER identity here. Run `alter setup` first (it creates one), then `mayank` again.")
        events.put(("boot_error", msg))
        return _refuse_jobs(app, events)
    except Exception as e:
        events.put(("boot_error", f"MAYANK could not open your store: {type(e).__name__}: {e}"[:300]))
        return _refuse_jobs(app, events)
    events.put(("runtime", rt))
    rt.bus.listen(lambda ev: events.put(("event", ev)))
    try:   # the records at once, from what the store holds (no embedder needed)
        events.put(("field", rt.field(project=False)))
    except Exception as e:
        events.put(("toast", f"your records could not be read: {type(e).__name__}"))
    try:
        events.put(("home", rt.home()))
    except Exception as e:
        events.put(("toast", f"home could not be read: {type(e).__name__}"))
    kernel_box: dict = {}
    try:   # the kernel wakes in the background; a calculation typed before it is ready waits for it
        kernel_box["k"] = _open_kernel()
        events.put(("home_extra", kernel_home(kernel_box["k"])))
    except Exception:
        kernel_box["k"] = None
    threading.Thread(target=_warm, args=(rt, events), daemon=True, name="mayank-warm").start()
    try:
        events.put(("discover", rt.discover(here=_here_of(rt))))
    except Exception:
        pass
    while True:
        job, arg = app.jobs.get()
        if job == "stop":
            return
        if job == "prewarm":   # no event and no idle: typing changes nothing on screen
            try:
                rt.prewarm(arg)
            except Exception:
                pass
            continue
        try:
            if job == "ask":
                from .. import front
                here = None
                try:
                    from ..terminal import _here
                    here = _here(rt.ci, rt.uid)
                except Exception:
                    here = None
                read_as = None if app.pinned else rt.conversation.resolve(arg)   # "times 3" after a calculation
                if read_as:
                    arg = read_as
                    events.put(("toast", f"read as: {read_as}  (it continues the last calculation)"))
                r = {"route": "ask", "why": f"you pinned {app.pinned}"} if app.pinned else front.route(arg, here)
                if r["route"] != "kernel":
                    from .objective import is_ambition
                    amb, why = is_ambition(arg)
                    if amb:
                        r = {"route": "objective", "why": why}
                k = kernel_box.get("k") if r["route"] == "kernel" else None
                if r["route"] == "kernel" and k is None:
                    k = kernel_box["k"] = _open_kernel()
                if r["route"] == "objective":
                    rt.objective(arg, pinned=app.pinned, here=here)
                elif r["route"] == "kernel" and k is not None:
                    app.stop_event = threading.Event()
                    rt.kernel_run(arg, k, why=r["why"], stop=app.stop_event, sid=app.sid, follow=True, read_as=read_as)
                    app.stop_event = None
                else:
                    if r["route"] == "goal":
                        events.put(("toast", f"{r['why']}. Here it is answered as a question; to have MAYANK work on "
                                    "it: /plain, or mayank execute \"…\""))
                    t = rt.ask(arg, pinned=app.pinned, follow=True)
                    _save_turn(kernel_box, app.sid, "ask", t)
                events.put(("field", rt.field()))
            elif job == "new":
                import uuid
                n = rt.conversation.clear()
                app.sid = "ses_" + uuid.uuid4().hex[:12]
                events.put(("toast", f"a new conversation: the {n} earlier exchange{'s' if n != 1 else ''} will not go "
                                     "with what you ask next" if n else "a new conversation"))
                events.put(("idle", None))
            elif job == "objective":
                rt.objective(arg, pinned=app.pinned, here=_here_of(rt))
            elif job == "question":
                t = rt.ask(arg, pinned=app.pinned, follow=True)
                _save_turn(kernel_box, app.sid, "ask", t)
            elif job == "answer_objective":
                plan_id, request, answers = arg
                rt.objective(request, answers_to=plan_id, answers=answers, pinned=app.pinned, here=_here_of(rt))
            elif job == "approve":
                rec = rt.approve_objective(arg)
                here = _here_of(rt)
                if here is None:
                    events.put(("toast", "approved. It runs inside a folder MAYANK may work in: open mayank there, "
                                "or `alter init` makes this folder one; then /run"))
                    events.put(("idle", None))
                else:
                    rt.run_objective(rec["id"], here)
            elif job == "run":
                plan_id, opts = arg
                here = _here_of(rt)
                if here is None:
                    events.put(("toast", "an objective runs inside a folder MAYANK may work in (`alter init` makes this "
                                "folder one); nothing ran"))
                    events.put(("idle", None))
                else:
                    rt.run_objective(plan_id, here, **opts)
            elif job == "resolve":
                plan_id, ids, approve, why = arg
                here = _here_of(rt)
                for tid in ids[:-1]:   # several at once: each answered under the plan's lock, the run resumed after the last
                    from .. import plan_exec as px
                    with px.plan_lock(rt.ci, plan_id):
                        rt._agent().resolve(rt.uid, tid, approve, why)
                rt.resolve_action(plan_id, ids[-1], approve, why, here)
            elif job == "autonomy":
                events.put(("toast", autonomy(rt, arg)))
                events.put(("home", rt.home()))
            elif job == "undo":
                events.put(("toast", undo_write(rt, arg)))
            elif job == "discover":
                events.put(("discover", rt.discover(here=_here_of(rt))))
            elif job == "dismiss":
                from .. import discover as dsc
                dsc.dismiss(rt.ci, rt.uid, arg)
                events.put(("toast", "not shown again (/discover lists the rest)"))
                events.put(("discover", rt.discover(here=_here_of(rt))))
            elif job == "you":
                events.put(("you", rt.you()))
            elif job == "try_start":   # the question is written while the person says how sure they are
                named, pinned = arg
                skill = named or rt.ci.next_challenge(rt.uid)
                events.put(("try", {"skill": skill, "step": "sure"} if skill else {"skill": None, "step": "none"}))
                if skill:
                    try:
                        events.put(("try_q", rt.write_check(skill, pinned)))
                    except Exception as e:   # no usable question: the person can still check themselves and mark it
                        events.put(("try_q", {"error": f"{type(e).__name__}: {e}"[:200]}))
            elif job == "try_mark":
                skill, correct, confidence = arg
                events.put(("try_done", rt.mark_check(skill, correct, confidence)))
                events.put(("you", rt.you()))
            elif job == "show":
                try:
                    t = rt.queue.get(rt.uid, arg)
                    a = t.args or {}
                    body = a.get("content") or a.get("command") or a.get("cmd") or ""
                    events.put(("show", {"tool": t.tool, "target": a.get("path") or "", "body": str(body)[:20000]}))
                except KeyError:
                    events.put(("toast", "that action is gone"))
            elif job == "learn":
                inter, worked, fixed = arg
                ev = rt.learn(inter, worked, corrected=fixed)
                if ev.get("before") is None:
                    events.put(("toast", "recorded. This answer carried no context to learn about, so no belief moved"))
            elif job == "model":
                if not arg:
                    ms = [m["key"] for m in rt.models()]
                    events.put(("toast", (f"pinned: {app.pinned} · " if app.pinned else "routing chooses · ")
                                + ("you may use: " + ", ".join(ms) if ms else "no model is authorized and available")))
                elif arg.lower() in ("auto", "off", "route", "routing"):
                    app.pinned = None
                    events.put(("toast", "routing chooses the model again"))
                else:
                    key = rt.resolve_model(arg)
                    if key:
                        app.pinned = key
                        events.put(("toast", f"answering with {key} from now on (/model auto undoes it)"))
                    else:
                        events.put(("toast", f"no model you may use is called {arg}; /model lists them"))
            elif job == "open_record":
                ents = rt.entities()
                e = ents.get(arg.get("id"))
                if not e:
                    events.put(("toast", "that record is gone"))
                else:
                    links = [(ln["rel"], ents[ln["b"]]["label"] if ln["a"] == e["id"] else ents[ln["a"]]["label"])
                             for ln in (rt._field or {}).get("links", [])
                             if e["id"] in (ln["a"], ln["b"]) and ln["a"] in ents and ln["b"] in ents]
                    events.put(("entity", {**e, "score": None, "about": True, "shared": arg.get("shared", []), "links": links}))
            elif job == "search":
                res = rt.search(arg, k=24)
                ents = rt.entities()
                rows = []
                for r in res["results"]:
                    e = ents.get(r["id"])
                    if e:
                        links = [(ln["rel"], ents[ln["b"]]["label"] if ln["a"] == e["id"] else ents[ln["a"]]["label"])
                                 for ln in (rt._field or {}).get("links", [])
                                 if e["id"] in (ln["a"], ln["b"]) and ln["a"] in ents and ln["b"] in ents]
                        rows.append({**e, "score": r["score"], "about": r["about"], "shared": r.get("shared", []), "links": links})
                events.put(("search", {"query": arg, "rows": rows, "embedder": res.get("embedder")}))
                rt.bus.emit("retrieve", hits=[{"id": r["id"], "score": r["score"], "about": r["about"], "kind": r["kind"],
                                               "label": r["label"][:120]} for r in rows[:16]],
                            about=sum(r["about"] for r in rows), embedder=res.get("embedder"), purpose="search")
            elif job == "check":
                turn = app.session.turn_for_check()
                if turn:
                    r = rt.check(turn)
                    if not r.get("ok"):
                        events.put(("toast", r.get("why") or "the check did not run"))
                    else:
                        events.put(("toast", f"{r['by']} disputed {r['disputed']} of {r['changed']} claims"
                                    if r.get("disputed") else f"{r['by']} disputed none of the claims (agreement, not evidence)"))
            elif job == "home":
                events.put(("home", rt.home()))
            elif job == "halt":
                rt.halt()
                events.put(("home", rt.home()))
            elif job == "resume":
                rt.resume()
                events.put(("home", rt.home()))
            elif job == "forget":
                from . import bus
                n = bus.forget(rt.ci, rt.uid)
                rt.conversation.clear()   # what it held goes with the log: the next question starts fresh
                events.put(("toast", f"session log deleted ({n} stored version{'s' if n != 1 else ''}); the "
                                     "conversation starts again"))
            elif job == "cockpit":
                events.put(("toast", cockpit(open_browser=True)))
        except Exception as e:
            events.put(("toast", f"{job} failed: {e}"[:220] if isinstance(e, ValueError) else f"{job} failed: {type(e).__name__}: {e}"[:220]))
            events.put(("idle", None))   # whatever failed, the composer is free again
        if job in REDISCOVER:   # what you just did may be what a suggestion offered: read them again (milliseconds)
            try:
                events.put(("discover", rt.discover(here=_here_of(rt))))
            except Exception:
                pass


PREWARM_EVERY = 20.0  # seconds: the pool keeps one started CLI; asking again sooner only re-checks it
REDISCOVER = ("autonomy", "undo", "halt", "resume", "learn", "check", "objective", "approve", "ask")


def _warm(rt, events: "queue.Queue") -> None:
    """The embedder, then meaning space, off the worker. With its model cached the embedder runs in numpy and loads
    in about a quarter of a second (minilm.py); loading it first means the first question's search finds it ready.
    Placing the records by meaning then uses it too."""
    try:
        rt.ci.embedder.embed(["warm-up"])
    except Exception:  # an embedder that cannot load says why on the question that needs it
        pass
    try:
        events.put(("field", rt.field()))
    except Exception as e:
        events.put(("toast", f"meaning space could not be built: {type(e).__name__}"))


def autonomy(rt, args: list[str]) -> str:
    """Risk-calibrated autonomy for the project this folder belongs to (governor.py, risk.py): show it, grant it with
    a risk ceiling, or revoke it. The same grant `alter permissions autonomy grant --risk` makes."""
    here = _here_of(rt)
    if here is None:
        return "autonomy is granted per project: open mayank inside a project folder (alter init makes one)"
    ws = rt.ws
    grants = ws.active_auths(rt.uid, here.project_id, "autonomous")
    if not args:
        if not grants or ws.get_mode(rt.uid) != "autonomous":
            return f"{here.name}: every write and test run asks you (no autonomy). /autonomy low lets low-risk ones go ahead"
        g = grants[0]
        sp = g["spec"]
        return (f"{here.name}: {sp.get('risk_ceiling') or 'any'}-risk actions go ahead (high always asks); "
                f"{g['used_actions']}/{sp['max_actions']} actions used; /autonomy off ends it")
    if args[0] == "off":
        n = sum(ws.revoke(rt.uid, g["id"]) for g in grants)
        ws.set_mode(rt.uid, "collaborative")
        return f"autonomy off in {here.name} ({n} grant{'s' if n != 1 else ''} revoked): every write and test run asks you"
    ceiling = args[0]
    actions = int(args[1]) if len(args) > 1 and args[1].isdigit() else 30
    minutes = int(args[2]) if len(args) > 2 and args[2].isdigit() else 60
    for g in grants:   # one calibrated grant at a time: the new ceiling replaces the old
        ws.revoke(rt.uid, g["id"])
    aid = ws.grant_autonomy(rt.uid, here.project_id, ["write_file", "run_tests"], max_actions=actions,
                            max_seconds=minutes * 60, ttl_minutes=minutes, risk_ceiling=ceiling)
    ws.set_mode(rt.uid, "autonomous")
    return (f"{here.name}: {ceiling}-risk{' and lower' if ceiling == 'medium' else ''} writes and test runs go ahead "
            f"without asking, up to {actions} actions in {minutes} minutes; high risk always asks; /undo reverses a "
            f"write; /autonomy off ends it ({aid})")


def undo_write(rt, task_id: str | None) -> str:
    """Undo one of MAYANK's writes in this project: the one named, or the latest that can be undone."""
    here = _here_of(rt)
    if here is None:
        return "open mayank inside the project folder to undo its writes"
    q = rt.queue
    try:
        if task_id is None:
            t = next((t for t in q.list(rt.uid, here.project_id, status="succeeded", limit=100)
                      if t.tool == "write_file" and t.result and not t.result.get("undone")), None)
            if t is None:
                return "no write here to undo"
            task_id = t.id
        r = q.undo(rt.uid, task_id)
        return f"undone: {r['path']} is as it was before that write ({task_id})"
    except Exception as e:
        return f"not undone: {e}"[:220]


def _here_of(rt):
    """The project whose authorized folder holds the current directory, or None."""
    try:
        from ..terminal import _here
        return _here(rt.ci, rt.uid)
    except Exception:
        return None


def _open_kernel():
    """MAYANK's kernel on this person's home, with ALTER's identity, memory and models (None when it cannot open)."""
    try:
        from .. import front
        from ..kernel.runtime import Kernel
        return Kernel.open(front.home())
    except Exception:
        return None


def _save_turn(kernel_box: dict, sid: str, route_: str, t) -> None:
    """Every turn sealed in kernel.db (front.add_turn), so `mayank history` and `mayank resume` see it."""
    k = kernel_box.get("k")
    if k is None or not t.answer:
        return
    try:
        from ..front import add_turn
        add_turn(k.store, sid, route_, t.answer.get("interaction_id"), "error" if t.error else "answered", t.question,
                 t.answer.get("text"), {"sent": list(t.answer.get("sent") or [])})
    except Exception:
        pass


def kernel_home(k) -> list[str]:
    """What the kernel holds that matters now: background jobs, and answers in the last day it did not vouch for."""
    out = []
    if k is None:
        return out
    try:
        from ..kernel import queue as kq
        c = kq.counts(k.store)
        run, wait = c.get("running", 0) + c.get("cancelling", 0), c.get("queued", 0)
        if run or wait:
            out.append(f"{run} running and {wait} waiting in the background · mayank queue")
    except Exception:
        pass
    try:
        recent = k.store.runs(20)
        day = [r for r in recent if time.time() - float(r.get("t") or 0) < 86400]
        doubted = [r for r in day if r.get("status") in ("disputed", "unverified", "answered, unchecked")]
        if doubted:
            out.append(f"{len(doubted)} answer{'s' if len(doubted) != 1 else ''} in the last day "
                       f"{'were' if len(doubted) != 1 else 'was'} not vouched for · mayank runs")
    except Exception:
        pass
    return out


def poller(rt_box: dict, events: "queue.Queue", stop: threading.Event) -> None:
    """Reads what other windows wrote to the session, and the audit chain, so the nucleus moves with real
    activity anywhere in ALTER (a goal running in the background, a question asked in the cockpit)."""
    from . import bus
    sess_cursor = audit_cursor = None
    while not stop.wait(0.7):
        rt = rt_box.get("rt")
        if rt is None:
            continue
        try:
            if sess_cursor is None:
                sess_cursor = bus.since(rt.ci, rt.uid, 0, 1)["cursor"]
            got = bus.since(rt.ci, rt.uid, sess_cursor)
            for ev in got["events"]:
                if ev.get("origin") != rt.bus.origin:
                    events.put(("event", ev))
            sess_cursor = got["cursor"]
            from .. import mayank
            if audit_cursor is None:
                audit_cursor = mayank.audit_seq(rt.ci, rt.uid)
            a = rt.audit_since(audit_cursor)
            for e in a["events"]:
                events.put(("event", {"kind": "execute", "event": e["event"], "refs": e["refs"],
                                      "payload": {k: v for k, v in (e.get("payload") or {}).items()
                                                  if k in ("tool", "status", "ms", "project", "plan", "risk")}}))
            audit_cursor = a["cursor"]
        except Exception:
            continue


def cockpit(open_browser: bool = True, port: int | None = None) -> str:
    """`mayank cockpit` from inside the terminal view: its output becomes one line on the screen."""
    import io
    from contextlib import redirect_stderr, redirect_stdout
    from types import SimpleNamespace
    from ..kernel import cli as kcli
    buf = io.StringIO()
    with redirect_stdout(buf), redirect_stderr(buf):
        rc = kcli.cmd_cockpit(SimpleNamespace(port=port or kcli.PORT, show=not open_browser))
    lines = [ln for ln in buf.getvalue().splitlines() if ln.strip() and "#code=" not in ln]
    return (lines[-1] if lines else ("opened" if rc == 0 else "the cockpit did not open"))[:200]


# ---------------------------------------------------------------------- the terminal
_KEYS = {"\x1b[A": "up", "\x1b[B": "down", "\x1b[C": "right", "\x1b[D": "left", "\x1bOA": "up", "\x1bOB": "down",
         "\x1bOC": "right", "\x1bOD": "left", "\x1b[H": "home", "\x1b[F": "end", "\x1b[1~": "home", "\x1b[4~": "end",
         "\x1b[3~": "delete", "\x1b[5~": "pgup", "\x1b[6~": "pgdn", "\x1b[Z": "tab"}
_CTRL = {"\r": "enter", "\n": "enter", "\t": "tab", "\x7f": "backspace", "\x08": "backspace", "\x03": "ctrl-c",
         "\x04": "ctrl-d", "\x01": "ctrl-a", "\x05": "ctrl-e", "\x15": "ctrl-u", "\x17": "ctrl-w", "\x0c": "ctrl-l"}


def html(screen: Screen, font_px: int = 15) -> str:
    """The screen as a standalone HTML page in the page's colours (for captures and side-by-side checks)."""
    import html as h
    rows = []
    for row in screen.cells:
        parts, cur, buf = [], None, []
        for ch, fg, bold, ul in row:
            if ch == "":
                continue
            st = (fg, bold, ul)
            if st != cur and buf:
                parts.append((cur, "".join(buf)))
                buf = []
            cur = st
            buf.append(ch)
        if buf:
            parts.append((cur, "".join(buf)))
        out = []
        for (fg, bold, ul), text in parts:
            css = f"color:rgb{tuple(fg)};" if fg else ""
            css += "font-weight:600;" if bold else ""
            css += "text-decoration:underline;" if ul else ""
            esc = "".join(f'<i style="display:inline-block;width:1ch;font-style:normal">{c}</i>' if "\u2800" <= c <= "\u28ff"
                          else h.escape(c) for c in text)
            out.append(f'<span style="{css}">{esc}</span>' if css else esc)
        rows.append("".join(out))
    bg = "rgb%s" % (P.bg,)
    return (f'<!doctype html><meta charset="utf-8"><body style="margin:0;background:{bg}">'
            f'<pre style="margin:0;padding:18px 22px;font:{font_px}px/1.25 \'SF Mono\',Menlo,monospace;color:rgb{P.ink2};'
            f'background:{bg}">' + "\n".join(rows) + "</pre></body>")


def plain(screen: Screen) -> str:
    """The screen as text (for captures and tests)."""
    return "\n".join("".join(c[0] for c in row).rstrip() for row in screen.cells)


def parse_keys(data: str) -> list[str]:
    out, i = [], 0
    while i < len(data):
        if data.startswith("\x1b[200~", i):
            j = data.find("\x1b[201~", i)
            j = len(data) if j < 0 else j
            out.append("paste:" + data[i + 6:j])
            i = j + 6
            continue
        if data[i] == "\x1b":
            for seq, name in _KEYS.items():
                if data.startswith(seq, i):
                    out.append(name)
                    i += len(seq)
                    break
            else:
                if i + 1 < len(data) and data[i + 1] == "[":   # an unknown CSI: skip it whole
                    j = i + 2
                    while j < len(data) and not ("@" <= data[j] <= "~"):
                        j += 1
                    i = j + 1
                else:
                    out.append("esc")
                    i += 1
            continue
        ch = data[i]
        out.append(_CTRL.get(ch, ch))
        i += 1
    return out


def open_runtime():
    from ..terminal import _open
    from .runtime import Runtime
    import contextlib
    import io
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        try:
            ci, uid = _open()
        except SystemExit:
            msg = " ".join(err.getvalue().split())
            raise SystemExit(msg or "No ALTER identity here. Run `alter setup` first.") from None
    return Runtime(ci, uid, origin="terminal")


def run(lite: bool | None = None, fps: float | None = None, open_rt=open_runtime) -> int | str:
    """The terminal view. Returns 0, or "plain" when the person asked for the classic session (/plain)."""
    import termios
    import tty
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        print("mayank: the terminal view needs an interactive terminal (try `mayank status`).", file=sys.stderr)
        return 2
    env = os.environ
    reduced = env.get("MAYANK_REDUCED_MOTION", "") not in ("", "0") or env.get("REDUCE_MOTION", "") not in ("", "0")
    lite = bool(lite) or env.get("MAYANK_LITE", "") not in ("", "0")
    size = os.get_terminal_size()
    depth = color_depth()
    app = App(size.columns, size.lines, depth=depth, lite=lite, reduced=reduced,
              paint_bg=env.get("MAYANK_BG", "1") != "0")
    target = fps or (6.0 if lite else 24.0)
    events: "queue.Queue" = queue.Queue()
    stop = threading.Event()
    rt_box: dict = {}
    threading.Thread(target=worker, args=(app, events, open_rt), daemon=True, name="mayank-worker").start()
    threading.Thread(target=poller, args=(rt_box, events, stop), daemon=True, name="mayank-poller").start()
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    out = sys.stdout
    resized = {"v": False}

    def on_winch(*_):
        resized["v"] = True

    def on_term(*_):   # closing the window (SIGHUP) or `kill` (SIGTERM): leave through the `finally` below, which restores it
        app.quit = True

    prev_winch = signal.signal(signal.SIGWINCH, on_winch)
    prev_term = signal.signal(signal.SIGTERM, on_term)
    prev_hup = signal.signal(signal.SIGHUP, on_term)
    try:
        tty.setraw(fd, termios.TCSANOW)   # keys typed while it started are kept, not flushed
        out.write("\x1b[?1049h\x1b[?25l\x1b[?2004h")
        out.flush()
        last = time.monotonic()
        idle_since = time.monotonic()
        while not app.quit:
            if resized["v"]:
                resized["v"] = False
                sz = os.get_terminal_size()
                app.screen.resize(sz.columns, sz.lines)
            busy = app.busy or app.nucleus.state not in ("idle", "halted") or app.nucleus.arrive < 1.0
            quiet = time.monotonic() - idle_since > (45 if app.nucleus.ambient else 8) and not busy
            rate = target if busy else (target / 2 if not quiet else 4.0)
            if app.lite or app.reduced:
                rate = min(rate, 6.0)
            r, _, _ = select.select([fd], [], [], 1.0 / rate)
            if r:
                data = os.read(fd, 4096).decode("utf-8", "replace")
                if data == "\x1b":   # a lone escape may be the start of a sequence: wait a moment
                    r2, _, _ = select.select([fd], [], [], 0.03)
                    if r2:
                        data += os.read(fd, 4096).decode("utf-8", "replace")
                for k in parse_keys(data):
                    app.key(k)
                idle_since = time.monotonic()
            while True:
                try:
                    kind, val = events.get_nowait()
                except queue.Empty:
                    break
                idle_since = time.monotonic()
                if kind == "runtime":
                    app.runtime = val
                    rt_box["rt"] = val
                elif kind == "boot_error":
                    app.boot_error = val
                    app.nucleus.set_state("idle")
                elif kind == "field":
                    app.on_field(val)
                elif kind == "home":
                    app.home = val
                elif kind == "home_extra":
                    app.extra_home = val
                elif kind == "discover":
                    app.discovered = val
                    app.sel = min(app.sel, max(0, len(val["findings"]) - 1))
                elif kind == "you":
                    app.you = val
                elif kind == "try":
                    if app.trying is not None:   # None: the person left the check before it was ready
                        app.trying = val
                elif kind == "try_q":
                    t = app.trying
                    if t is not None:   # kept until how sure has been said; shown after (App._try_text)
                        if val.get("error"):
                            t["error"] = val["error"]
                        else:
                            t.update(question=val["question"], reference=val["answer"], model=val.get("model"))
                        if t.get("step") == "writing":
                            t["step"] = "self" if val.get("error") else "answer"
                elif kind == "try_done":
                    if app.trying is not None:
                        app.trying.update(step="done", result=val)
                elif kind == "search":
                    app.search = val
                    app.sel = 0
                    app._go("memory")
                elif kind == "entity":
                    app.entity = val
                    app.search = app.search or {"query": "", "rows": [], "embedder": None}
                    app.focus = "composer"
                    app._go("entity")
                elif kind == "event":
                    app.on_event(val)
                elif kind == "toast":
                    app.toast(val, P.ink2, 6.0)
                elif kind == "idle":
                    app.busy = False
                elif kind == "show":
                    app.shown = val
                    app._go("show")
            if not app.busy and app.pending:
                app.busy = True
                app.jobs.put(("ask", app.pending.pop(0)))
            now = time.monotonic()
            app.nucleus.step(now - last)
            last = now
            app.draw()
            frame = app.screen.frame()
            if frame:
                out.write(frame)
                out.flush()
            if len(app.frame_ms) >= 30 and not app.lite:   # adapt: a slow machine gets fewer structure points
                avg = sum(app.frame_ms[-30:]) / 30
                if avg > 1000.0 / target * 0.6 and len(app.nucleus.struct) > 120:
                    app.nucleus.set_structure(int(len(app.nucleus.struct) * 0.7))
                    app.frame_ms.clear()
    finally:
        stop.set()
        app.jobs.put(("stop", None))
        signal.signal(signal.SIGWINCH, prev_winch)
        signal.signal(signal.SIGTERM, prev_term)
        signal.signal(signal.SIGHUP, prev_hup)
        try:   # the order matters: the screen sequence first (the terminal may already be going away)
            out.write("\x1b[0m\x1b[?2004l\x1b[?25h\x1b[?1049l")
            out.flush()
        except OSError:
            pass
        try:
            termios.tcsetattr(fd, termios.TCSADRAIN, old)
        except (OSError, termios.error):
            pass
        if app.runtime is not None:
            try:
                app.runtime.mark_seen()
            except Exception:
                pass
    return "plain" if app.leave == "plain" else 0
