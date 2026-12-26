"""`mayank`: MAYANK from any terminal, any folder. One front door over what already works: the kernel's twenty agents
(kernel/), ALTER's goals, questions, memory and permissions (alter.py), and the `ci` commands (terminal.py).

    mayank                          the full-screen MAYANK: your records stand in the website's own body and move only
                                    on real events; a request goes where the routing below sends it; answers arrive as
                                    structured objects, each claim checked against your records or computed and checked
                                    (--lite: still; --plain or MAYANK_UI=plain: the classic session; /plain inside)
    mayank cockpit [--agents]       the same session on the website's particle universe, signed in (--agents: straight
                                    onto the kernel's runs)
    mayank session [forget]         what the shared session log holds (the terminal and the cockpit both write it)
    mayank "what you want"          one request, routed (below), then the answer and how it was reached
    mayank ask "question"           answered from your cited memory and notes (one model call); piped input joins it
    mayank run "task"               the same as a bare request, said explicitly
    mayank plan "objective"         the intent compiler: goal, steps, assumptions, the questions that matter; nothing runs
    mayank execute "objective"      an ALTER goal in this project folder: durable, resumable, writes need your approval
    mayank analyze [PATH] ["focus"] a read-only goal: what is weak in the project at PATH, nothing changed
    mayank research ...             your notes against a hypothesis: test, watch, papers, retractions (alter research)
    mayank demo [--live]            what it does, on made-up notes: a recorded run, or a real one with your Claude login
    mayank memo FOLDER "question"   a verified research memo over your own documents: every number traced to a line,
                                    every calculation done twice by code, every claim tagged, no recommendation
    mayank amplify "idea"           amplify mode: your own thinking first, then where it holds and where it does not
    mayank learn "subject"          learn mode (`mayank learn` alone refits the kernel's policy, as before)
    mayank models use-local [MODEL] use a model server already running on this computer (Ollama, LM Studio, llama.cpp)
    mayank status · doctor · models · memory · history · config · weekly · timings
    mayank resume [ID] · cancel ID  a goal (goal_…) or a background job (job_…); `resume` alone reopens your last session
    mayank start · stop · restart · logs     ALTER's local server (the dashboard) and the background worker's log
    mayank update [--check]         install the latest main from the checkout this was installed from
    mayank voice setup|status|doctor|test|start|stop|logs · call me · tasks · devices    the phone line (docs/MAYANK_PHONE.md)
    mayank --version · --help

**Routing** (no model is asked to route; the reason is always printed):
- a calculation MAYANK's solvers recognise goes to the kernel: computed here and checked a second way, no model;
- inside a project folder ALTER may work in, a request is a goal: the governed agent the evaluations measured, with
  writes and test runs needing your approval;
- elsewhere, a request for one function goes to the kernel (a model writes it, a different model writes tests from
  your words alone, the code runs confined); anything else is a question answered from your cited memory and notes.
`--route kernel|goal|ask` overrides it.

**For scripts and other agents:** `--json` prints one object (schema "mayank/1"; NDJSON events first with `--stream`);
piped input is read as data, never instructions, its credentials redacted; `--timeout S`; `--dry-run` calls no model and
changes nothing; `--local` allows no model; `--on-device` lets only a model on this computer answer; exit codes: 0 done, 1 not done, 2 usage, 3 needs you (an approval, an
answer, a permission), 4 not set up (no identity, no model allowed), 70 internal error, 124 timed out, 130 cancelled.

A word that is not a command is never sent anywhere: a request is quoted (`mayank "fix the tests"`), so a mistyped
command cannot become a paid model call with your notes in it.
"""
from __future__ import annotations

import contextlib
import difflib
import json
import os
import select
import stat
import sys
import threading
import time
from pathlib import Path

SCHEMA = "mayank/1"
OK, NOT_DONE, USAGE, NEEDS_YOU, NOT_SET_UP, SOFTWARE, TIMEOUT, CANCELLED = 0, 1, 2, 3, 4, 70, 124, 130
STDIN_MAX = 1_000_000          # bytes of piped input taken; more is refused, not cut silently
STDIN_WAIT_S = float(os.environ.get("MAYANK_STDIN_WAIT_S", "3"))   # how long a pipe may stay silent before it is empty
STDIN_STALL_S = float(os.environ.get("MAYANK_STDIN_STALL_S", "30"))   # once begun, how long input may pause

KERNEL = {"start", "stop", "status", "agents", "think", "do", "simulate", "runs", "show", "queue", "timings", "dashboard",
          "benchmark", "session"}
ALTER = {"init", "setup", "goals", "goal", "say", "pause", "approve", "deny", "undo", "beliefs", "permissions",
         "vault", "backup", "restore", "context", "report", "pilot", "memory", "research"}
CI = {"models", "weekly", "skills", "scorecard", "challenge", "route", "twin", "mesh", "audit", "halt", "outcome",
      "practice", "mode", "prefer"}
FRONT = {"ask", "run", "plan", "execute", "analyze", "amplify", "learn", "doctor", "history", "resume", "cancel", "config",
         "update", "restart", "logs", "help", "version", "voice", "call", "tasks", "devices", "cockpit", "discover", "you", "memo", "demo"}
COMMANDS = KERNEL | ALTER | CI | FRONT
RESEARCH = {"add", "allow", "rate", "report", "retractions", "digest", "test", "watch", "check", "watches", "papers"}
KERNEL_GOOD = {"verified", "corroborated", "tested", "checked", "grounded", "thought", "answered, unchecked"}
KERNEL_NEEDS_YOU = {"asked", "declined"}


def home() -> Path:
    return Path(os.environ.get("PCIM_HOME", Path.home() / ".pcim")).expanduser()


def usage(short: bool = False) -> str:
    """The help, under the credit line `mayank` has always opened with."""
    from .kernel.cli import credit
    return f"MAYANK · created by {credit()}\n\n{SHORT_HELP if short else __doc__}"


SHORT_HELP = """Say what you want, in quotes.

  mayank demo                                 see it work on made-up notes: no setup, nothing sent
  mayank "what is 18% tip on $84.50"          worked out on this computer, checked, free
  mayank "I want to run a 10k in May"         a plan you can read first; nothing runs
  mayank ask "what did I decide about X?"     answered from your own notes and memory
  mayank research start ~/notes --hypothesis "…"    what in your notes could break an idea, and keep watching
  mayank discover                             what it could do for you that you have not used
  mayank models                               which AI models it may use (use-local: one on this computer)
  mayank doctor                               what is set up, and what is not

  mayank                                      the full screen
  mayank help --all                           every command, option and exit code"""


def version() -> str:
    from . import __version__
    rec = install_record()
    return f"mayank {__version__}" + (f" (commit {rec['commit'][:10]})" if rec.get("commit") else "")


def install_record() -> dict:
    """What `install_alter.sh` recorded: the checkout it installed from and its commit. {} when it recorded none."""
    path = Path(os.environ.get("ALTER_HOME", Path.home() / ".alter")) / "install.json"
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


# ------------------------------------------------------------------ output
class Out:
    """Human output (the answer on stdout, how it was reached on stderr) or one JSON object; NDJSON events with
    --stream. Everything shown to a terminal goes through terminal_safe: a model's text may carry escape sequences."""

    def __init__(self, as_json: bool = False, stream: bool = False):
        self.json, self.stream = as_json, stream

    def note(self, text: str) -> None:
        if not self.json:
            from .textsafe import terminal_safe
            print(terminal_safe(text), file=sys.stderr)

    def event(self, kind: str, **data) -> None:
        if self.stream:
            print(json.dumps({"schema": SCHEMA, "type": "event", "kind": kind, **data}, default=str), flush=True)

    def result(self, r: dict) -> int:
        if self.json:
            print(json.dumps({"schema": SCHEMA, "type": "result", **r}, default=str, indent=None if self.stream else 1))
        else:
            from .textsafe import terminal_safe
            if r.get("answer"):
                print(terminal_safe(str(r["answer"]).rstrip()))
            if r.get("error"):
                print(terminal_safe(f"mayank: {r['error']['message']}"), file=sys.stderr)
        return int(r.get("exit", OK))


def envelope(route: str, why: str, **kw) -> dict:
    base = {"id": None, "route": route, "why": why, "status": None, "done": False, "verified": None, "answer": None,
            "checks": [], "cost_usd": 0.0, "ms": None, "error": None, "exit": OK}
    base.update(kw)
    return base


def failure(code: int, message: str, route: str = "none", **kw) -> dict:
    return envelope(route, "", status="error", error={"code": code, "message": message}, exit=code, **kw)


# ------------------------------------------------------------------ piped input
def read_stdin(wait_s: float = STDIN_WAIT_S) -> str | None:
    """Text piped in (`git diff | mayank ask "review this"`), or None. Only a pipe or a file is read, never a terminal or
    /dev/null; a pipe that stays silent for `wait_s` is taken as empty, so a script that leaves stdin open never hangs."""
    try:
        if sys.stdin is None or sys.stdin.isatty():
            return None
        mode = os.fstat(sys.stdin.fileno()).st_mode
    except (OSError, ValueError):
        return None
    if not (stat.S_ISFIFO(mode) or stat.S_ISREG(mode) or stat.S_ISSOCK(mode)):
        return None
    fd = sys.stdin.fileno()
    pipe = stat.S_ISFIFO(mode) or stat.S_ISSOCK(mode)
    if pipe:
        ready, _, _ = select.select([fd], [], [], wait_s)
        if not ready:
            print(f"mayank: no piped input arrived within {wait_s:g} s; going on without it "
                  "(MAYANK_STDIN_WAIT_S waits longer)", file=sys.stderr)
            return None
    chunks, size = [], 0
    while True:
        if pipe and not select.select([fd], [], [], STDIN_STALL_S)[0]:
            raise ValueError(f"piped input stopped for {STDIN_STALL_S:g} s before it ended; nothing was sent")
        b = os.read(fd, 65536)
        if not b:
            break
        size += len(b)
        if size > STDIN_MAX:
            raise ValueError(f"piped input is over {STDIN_MAX // 1_000_000} MB; pass a file or a folder instead")
        chunks.append(b)
    text = b"".join(chunks).decode("utf-8", errors="replace")
    return text if text.strip() else None


# ------------------------------------------------------------------ routing
def where(path: Path | None = None):
    """(ci, uid, here): ALTER's identity and the project whose authorized folder holds `path` (None: not in one). A
    computer with no identity gives (None, None, None)."""
    tok, db = home() / "token", home() / "pcim.db"
    if not (tok.exists() and db.exists()):
        return None, None, None
    from . import terminal as T
    ci, uid = T._open()
    try:
        here = T._here(ci, uid, (path or Path.cwd()).resolve())
    except Exception:   # an ambiguous folder (two projects as deep): the caller says so when it needs a project
        here = None
    return ci, uid, here


def route(text: str, here, *, force: str | None = None) -> dict:
    """Where a request goes, and why, from its words and where you are; no model call, nothing recorded."""
    if force:
        why = {"kernel": "you chose the kernel (--route kernel)", "goal": "you chose a goal (--route goal)",
               "ask": "you chose a question (--route ask)"}.get(force)
        if why is None:
            raise ValueError("--route is kernel, goal or ask")
        return {"route": force, "why": why}
    from .kernel import solvers
    if solvers.solve(text) is not None:
        return {"route": "kernel", "why": "a calculation MAYANK's solvers recognise: computed here and checked a second way, "
                                          "no model"}
    if here is not None:
        return {"route": "goal", "why": f"you are in project {here.name}: ALTER works on it as a goal (writes and test runs "
                                        "need your approval)"}
    from .kernel import coding
    if coding.wants_function(text):
        return {"route": "kernel", "why": "one function to write: a model writes it, a different model writes tests from "
                                          "your words alone, and the code runs confined"}
    return {"route": "ask", "why": "a question, with no project here: answered from your cited memory and notes "
                                   "(one model call)"}


# ------------------------------------------------------------------ the three ways a request is carried out
def _wait(th: threading.Thread, stop: threading.Event, timeout: float | None, grace_s: float = 60.0) -> str | None:
    """Wait for a run's thread. Ctrl-C or the deadline sets its stop (it ends at its next step); returns why it was
    stopped, or None."""
    deadline = time.monotonic() + timeout if timeout else None
    why = None
    try:
        while th.is_alive():
            th.join(0.1)
            if why is None and deadline and time.monotonic() > deadline:
                stop.set()
                why = "timeout"
                deadline = time.monotonic() + grace_s
            elif why and deadline and time.monotonic() > deadline:
                break   # a model call under way has not returned: stop waiting for it
    except KeyboardInterrupt:
        stop.set()
        why = "cancelled"
        with contextlib.suppress(KeyboardInterrupt):
            th.join(grace_s)
    return why


def kernel_request(text: str, r: dict, out: Out, *, local: bool = False, attach: str | None = None, dry: bool = False,
                   timeout: float | None = None, yes: bool = False, check: bool = False, background: bool = False) -> dict:
    """The kernel's twenty agents: a run, a dry run (think: read, plan, simulate, critique, execute nothing), or a job
    for the background worker."""
    import shutil
    import tempfile
    import uuid

    from .kernel import queue
    from .kernel.core import open_store
    if background:
        if dry:
            return failure(USAGE, "--dry-run runs nothing, so it cannot run in the background")
        if attach:
            return failure(USAGE, "piped input is not queued: pass a folder with `mayank do ... --files DIR --background`")
        store = open_store(home())
        jid = queue.enqueue(store, text, cloud=not local, yes=yes, check=check)
        queue.ensure_worker(home())
        out.note(f"queued {jid}: it runs in the background; a notification says how it ended. mayank queue show {jid}")
        return envelope("kernel", r["why"], id=jid, status="queued", exit=OK)
    from .kernel.runtime import Kernel
    k = Kernel.open(home())
    allow = not local and not dry and k.models is not None and bool(k.models.arms())
    tmp = None
    files = None
    if attach:   # the kernel reads files, not prompts: the input is a file in a folder only it may read, cited by name
        tmp = Path(tempfile.mkdtemp(prefix="mayank-in-"))
        os.chmod(tmp, 0o700)
        from .sovereignty.credentials import redact
        (tmp / "input.txt").write_text(redact(attach)[0])   # credentials out before any agent reads it
        files = tmp
    rid = "run_" + uuid.uuid4().hex[:12]
    stop = threading.Event()
    box: dict = {}
    unsub = k.bus.subscribe(lambda e: out.event(e["kind"], agent=e.get("agent"), run=e["run"])) if out.stream else None

    def go():
        try:
            box["r"] = k.run(text, mode="think" if dry else "do", allow_models=allow, authorized=yes and not dry,
                             files_root=files, check=check and allow, run_id=rid, stop=stop)
        except Exception as e:   # said to the person below, never swallowed
            box["e"] = e
    th = threading.Thread(target=go, daemon=True)
    th.start()
    why = _wait(th, stop, timeout)
    if unsub:
        unsub()
    if tmp is not None:
        shutil.rmtree(tmp, ignore_errors=True)
    if "e" in box:
        return failure(SOFTWARE, f"{type(box['e']).__name__}: {box['e']}", route="kernel", id=rid)
    if "r" not in box:   # a model call under way outlived the grace period: its run records how it ends (mayank show)
        return envelope("kernel", r["why"], id=rid, status="cancelled", exit=TIMEOUT if why == "timeout" else CANCELLED,
                        error={"code": TIMEOUT if why == "timeout" else CANCELLED,
                               "message": f"stopped waiting; a model call under way had not returned (mayank show {rid})"})
    x = box["r"]
    st = x["status"]
    code = (TIMEOUT if why == "timeout" else CANCELLED) if st == "cancelled" else OK if st in KERNEL_GOOD else \
        NEEDS_YOU if st in KERNEL_NEEDS_YOU else (NOT_SET_UP if st == "needs a model" and not local and not allow and not dry
                                                 else NOT_DONE)
    res = envelope("kernel", r["why"], id=x["run"], status=st, done=st in KERNEL_GOOD, verified=x["verified"],
                   answer=x["answer"], checks=x["checks"], cost_usd=x["cost"], ms=x["ms"], exit=code,
                   plan=x.get("plan"), model=x.get("arm"), agents=len(x["ran"]), models_allowed=allow,
                   **({"answers": x["answers"]} if x.get("answers") else {}))
    if dry:
        s = x["state"]
        res["dry_run"] = {"plans": [p.get("name") for p in s.get("plans", [])], "chosen": (s.get("route") or {}).get("plan"),
                          "coalition": x["coalition"], "note": "nothing was executed and no model was asked"}
        res["answer"], res["done"] = None, False
    if st == "needs a model" and not allow and not dry:
        res["error"] = {"code": code, "message": "this needs a model, and none is allowed here"
                        + (" (--local)" if local else ": allow one with `alter permissions provider claude-cli on`")}
    if not out.json:
        line = f"{st} · {x['cls']} · plan {x.get('plan')}" + (f" ({x['arm']})" if x.get("arm") else "") + \
            f" · {len(x['ran'])} agents · {x['ms']:.0f} ms" + (f" · ${x['cost']:.4f}" if x["cost"] else "")
        out.note(line)
        for c in x["checks"]:
            out.note(f"  {'ok ' if c['ok'] else 'NO '} {c['name']}: {c['how']}")
        out.note(f"  inspect: mayank show {x['run']}")
    return res


def ask_request(text: str, r: dict, out: Out, *, attach: str | None = None, dry: bool = False, ci=None, uid=None,
                here=None, session: list[dict] | None = None, timeout: float | None = None,
                on_device: bool = False) -> dict:
    """A question answered from cited context: one model call through ALTER's routing, consent and egress rules."""
    from . import alter as A
    if ci is None:
        return failure(NOT_SET_UP, "no ALTER identity on this computer: run `alter setup` first", route="ask")
    if session:   # the conversation so far, as data: a follow-up ("and what about X?") reads as one
        from .conversation import Conversation
        conv = Conversation()
        for t in session[-3:]:   # an earlier answer goes only where its records may (conversation.carry)
            conv.add(t.get("text") or "", t.get("answer") or "", sent=t.get("sent"), only=t.get("only"))
        carried, left_out = conv.carry(ci, uid)
        if carried:
            prior = "\n\n".join(f"Q: {c['q']}\nA: {c['a'] or '(not included)'}" for c in carried)
            attach = (attach + "\n\n" if attach else "") + "Earlier in this session:\n" + prior
        for n in left_out:
            out.note(n)
    if dry:   # what would go, from the settings alone: nothing is gathered, read or sent
        return envelope("ask", r["why"], status="dry run", exit=OK,
                        dry_run={"would_send": "the question" + (", piped input (redacted)" if attach else "")
                                 + (f", context from project {here.name} (its records, git and notes)" if here
                                    else ", sections of your vault, if it is on"),
                                 "vendors": sorted(ci.authorized_vendors(uid) & ({"local", "mock"} if on_device else
                                                                                 ci.authorized_vendors(uid))),
                                 "note": "no model was asked and nothing was read"},
                        workspace=str(here.root if here else Path.cwd()))
    t0 = time.perf_counter()
    box: dict = {}

    def go():
        try:
            box["a"] = A.ask_result(ci, uid, here, text, attach=attach, attach_label="input",
                                    **({"on_device": True} if on_device else {}))
        except Exception as e:   # every failure becomes the result object below, never a traceback
            box["e"] = e
    th = threading.Thread(target=go, daemon=True)
    th.start()
    th.join(timeout)
    if th.is_alive():
        return failure(TIMEOUT, f"no answer within {timeout:g} s (the model call may still finish; nothing more is done "
                                "with it)", route="ask")
    e = box.get("e")
    if isinstance(e, A.AskError):
        return failure(e.code if e.code in (NOT_SET_UP, USAGE) else NOT_SET_UP, str(e), route="ask")
    if e is not None and type(e).__name__ == "ContentBlocked":
        return failure(USAGE, "not sent: the request itself holds credential-shaped text; take it out (piped input is "
                              "redacted, a request is not rewritten)", route="ask")
    if e is not None:
        return failure(SOFTWARE, f"{type(e).__name__}: {str(e)[:300]}", route="ask")
    a = box["a"]
    res = envelope("ask", r["why"], id=a.get("interaction"), status="answered", done=True, verified=False,
                   answer=a["answer"], cost_usd=a["cost_usd"], ms=round((time.perf_counter() - t0) * 1000, 1),
                   model=a.get("model"), context=a["context"], exit=OK)
    c = a["context"]
    out.note(f"answered · {a.get('model') or 'model'} · context {c['remembered']} remembered, {c['sourced']} sourced"
             + (f" · not included: {'; '.join(c['withheld'])}" if c["withheld"] else "")
             + (f" · ${a['cost_usd']:.4f}" if a["cost_usd"] else ""))
    return res


def objective_request(text: str, r: dict, out: Out, *, dry: bool = False, ci=None, uid=None) -> dict:
    """Something the person wants, made into an objective (`mayank plan`): one model call, and nothing runs."""
    if dry:
        return envelope("objective", r["why"], status="dry run", exit=OK,
                        dry_run={"would_send": "the request, and memory the chosen model may see",
                                 "vendors": sorted(ci.authorized_vendors(uid)), "note": "no model was asked and nothing was read"})
    from . import intent_compiler as ic
    from .engine import RoutingError
    from .horizon.objective import event
    t0 = time.perf_counter()
    try:
        rec = ic.compile_intent(ci, uid, text)
    except RoutingError as e:
        return failure(NOT_SET_UP, f"Not planned: {e}", route="objective")
    except (RuntimeError, ValueError) as e:
        return failure(NOT_DONE, f"Not planned: {type(e).__name__}: {str(e)[:200]}", route="objective")
    st = rec["status"]
    if st == "invalid":
        return failure(NOT_DONE, "the model's plan could not be read, so nothing was planned. Try again, or "
                                 'mayank ask "…" for a plain answer', route="objective", id=rec["id"])
    return envelope("objective", r["why"], id=rec["id"], status=st, done=st == "ready", answer=ic.render(rec),
                    objective=event(rec), ms=round((time.perf_counter() - t0) * 1000, 1), model=rec.get("served_by"),
                    exit=NEEDS_YOU if st in ("needs_answers", "awaiting_approval") else OK)


def goal_request(text: str, r: dict, out: Out, *, attach: str | None = None, dry: bool = False, ci=None, uid=None,
                 here=None, timeout: float | None = None, background: bool = False, read_only: bool = False) -> dict:
    """An ALTER goal in the project folder: durable, resumable; writes and test runs need your approval."""
    from . import alter as A
    from . import goals as G
    from .workspace import Workspace
    if here is None:
        return failure(NEEDS_YOU, "not in a project ALTER may work in: `alter init` here makes this folder one "
                                  "(`alter init --no-write` lets it read only)", route="goal")
    ws = Workspace(ci)
    info = (ws.briefing(uid, here.project_id).get("workspace") or {})
    objective = text
    if attach:   # a goal keeps its words in its record, on one line: piped text has no place there
        return failure(USAGE, "piped input goes with a question (mayank ask) or a calculation; for a goal, put it in a file "
                              "in the project and name the file", route="goal")
    if dry:
        return envelope("goal", r["why"], status="dry run", exit=OK,
                        dry_run={"project": here.name, "folder": here.root, "can_write": bool(info.get("can_write")),
                                 "can_run_tests": bool(info.get("can_run_tests")), "read_only": read_only,
                                 "autonomy_grants": len(ws.active_auths(uid, here.project_id, "autonomous")),
                                 "note": "no goal was started and no model was asked"})
    limits = {"window_s": max(1, round(timeout))} if timeout else {}
    try:   # as `alter "…"` starts one (alter.start_goal), with its refusals kept as reasons and exit codes
        g = G.GoalRunner(ci, uid, here, out=lambda s: None).start(objective, **limits)
    except G.GoalError as e:
        msg = str(e)
        return failure(NOT_SET_UP if ("model" in msg or "provider" in msg) else NEEDS_YOU, msg, route="goal")
    A.ask_prediction(ci, uid, g, quiet=out.json)
    if background:
        pid = G.spawn_worker(ci, g.id, here.root, g.payload["window_s"])
        out.note(f"goal {g.id} runs in the background (pid {pid}): mayank history · alter goals show {g.id}")
        return envelope("goal", r["why"], id=g.id, status="running in the background", exit=OK, project=here.name)
    out.note(f"goal {g.id}: Ctrl-C pauses it; alter goals resume {g.id} picks it up")
    sink = sys.stderr if out.json else sys.stdout
    try:
        with contextlib.redirect_stdout(sink):
            A._run_foreground(ci, uid, here, g)
    except KeyboardInterrupt:
        return failure(CANCELLED, f"paused: mayank resume {g.id} picks it up", route="goal", id=g.id)
    gs = G.GoalStore(ci)
    g = gs.get(uid, g.id)
    v = (g.payload.get("verification") or {})
    code = OK if g.status == "done" else NEEDS_YOU if g.status in ("waiting_approval", "waiting_answer") else NOT_DONE
    return envelope("goal", r["why"], id=g.id, status=gs.shown_status(g), done=g.status == "done",
                    verified=v.get("verdict") == "verified" if v else None, answer=(G.report(ci, uid, g) if out.json else None),
                    cost_usd=float(g.payload.get("cost_usd") or 0.0), exit=code, project=here.name)


def request(text: str, *, force: str | None = None, out: Out | None = None, attach: str | None = None, local: bool = False,
            dry: bool = False, timeout: float | None = None, background: bool = False, yes: bool = False,
            check: bool = False, session: list[dict] | None = None, path: Path | None = None,
            on_device: bool = False) -> dict:
    """One request, routed and carried out; the same for the command line, the session and any other caller."""
    out = out or Out(as_json=True)
    from .kernel import solvers
    if force in (None, "kernel") and solvers.solve(text) is not None:
        ci = uid = here = None   # a calculation never becomes a goal: no need to open ALTER to see where you are
    else:
        ci, uid, here = where(path)
    try:
        r = route(text, here, force=force)
    except ValueError as e:
        return failure(USAGE, str(e))
    if r["route"] == "ask" and force is None and ci is not None and not attach and not on_device:
        from .horizon.objective import is_ambition   # as the full-screen MAYANK does: something wanted, not asked
        amb, why = is_ambition(text)
        if amb:
            r = {"route": "objective", "why": why + "; mayank ask \"…\" for a plain answer"}
    out.event("route", route=r["route"], why=r["why"])
    out.note(f"→ {r['route']}: {r['why']}")
    if r["route"] == "kernel":   # kept here: the solvers only, since its models are not placed one by one
        return kernel_request(text, r, out, local=local or on_device, attach=attach, dry=dry, timeout=timeout, yes=yes, check=check,
                              background=background)
    if background and r["route"] == "ask":
        return failure(USAGE, "a question is answered now; --background is for calculations, functions and goals",
                       route="ask")
    if local:
        kind = "a goal" if r["route"] == "goal" else "a question"
        return failure(NOT_DONE, f"--local allows no model, and this is {kind}, which needs one", route=r["route"])
    if on_device and r["route"] == "goal":
        return failure(USAGE, "a goal needs a model with tools, and a local model has none here yet; for a question, "
                              'mayank ask --on-device "…"', route="goal")
    if r["route"] == "goal":
        return goal_request(text, r, out, attach=attach, dry=dry, ci=ci, uid=uid, here=here, timeout=timeout,
                            background=background)
    if r["route"] == "objective":
        return objective_request(text, r, out, dry=dry, ci=ci, uid=uid)
    return ask_request(text, r, out, attach=attach, dry=dry, ci=ci, uid=uid, here=here, session=session, timeout=timeout,
                       on_device=on_device)


# ------------------------------------------------------------------ commands of the front door
def _flags(argv: list[str], *names: str, values: tuple[str, ...] = ()) -> tuple[dict, list[str]]:
    """The front door's own options, wherever they stand; everything else stays, in order."""
    got: dict = {}
    rest: list[str] = []
    it = iter(range(len(argv)))
    skip = False
    for i in it:
        a = argv[i]
        if skip:
            skip = False
            continue
        key = a.split("=", 1)[0]
        if key in values:
            if "=" in a:
                got[key] = a.split("=", 1)[1]
            elif i + 1 < len(argv):
                got[key] = argv[i + 1]
                skip = True
            else:
                raise ValueError(f"{key} needs a value")
        elif a in names:
            got[a] = True
        else:
            rest.append(a)
    return got, rest


REQUEST_FLAGS = ("--json", "--stream", "--dry-run", "--local", "--background", "--yes", "--check", "--no-stdin", "--on-device")
REQUEST_VALUES = ("--timeout", "--route")


def cmd_request(argv: list[str], *, force: str | None = None) -> int:
    try:
        f, words = _flags(argv, *REQUEST_FLAGS, values=REQUEST_VALUES)
        timeout = float(f["--timeout"]) if "--timeout" in f else None
        if timeout is not None and not timeout > 0:
            raise ValueError("--timeout is a number of seconds above 0")
    except ValueError as e:
        return Out(as_json="--json" in argv).result(failure(USAGE, str(e)))
    out = Out(as_json=bool(f.get("--json") or f.get("--stream")), stream=bool(f.get("--stream")))
    bad = [w for w in words if w.startswith("-")]
    if bad:
        return out.result(failure(USAGE, f"unknown option {bad[0]}; mayank --help lists them"))
    try:
        attach = None if f.get("--no-stdin") else read_stdin()
    except ValueError as e:
        return out.result(failure(USAGE, str(e)))
    text = " ".join(words).strip()
    if not text:
        if attach and force != "goal":   # `echo "what is 2+2" | mayank run`: the request is the input itself
            text, attach = attach.strip(), None
        else:
            return out.result(failure(USAGE, 'say what you want: mayank "…" (in quotes)'))
    t0 = time.perf_counter()
    res = request(text, force=f.get("--route") or force, out=out, attach=attach, local=bool(f.get("--local")),
                  dry=bool(f.get("--dry-run")), timeout=timeout, background=bool(f.get("--background")),
                  yes=bool(f.get("--yes")), check=bool(f.get("--check")), on_device=bool(f.get("--on-device")))
    if res.get("ms") is None:
        res["ms"] = round((time.perf_counter() - t0) * 1000, 1)
    return out.result(res)


def cmd_analyze(argv: list[str]) -> int:
    """A read-only goal on the project at PATH. Refused where an autonomy grant could let a write through unasked."""
    try:
        f, words = _flags(argv, *REQUEST_FLAGS, values=REQUEST_VALUES)
    except ValueError as e:
        return Out().result(failure(USAGE, str(e)))
    out = Out(as_json=bool(f.get("--json")))
    if f.get("--local"):
        return out.result(failure(NOT_DONE, "--local allows no model, and an analysis needs one", route="goal"))
    if f.get("--yes"):
        return out.result(failure(USAGE, "--yes authorises nothing in a read-only analysis", route="goal"))
    path = Path(words[0]).expanduser() if words and Path(words[0]).expanduser().exists() else Path.cwd()
    focus = " ".join(words[1:] if words and Path(words[0]).expanduser().exists() else words).strip()
    ci, uid, here = where(path)
    if ci is None:
        return out.result(failure(NOT_SET_UP, "no ALTER identity on this computer: run `alter setup` first", route="goal"))
    if here is None:
        return out.result(failure(NEEDS_YOU, f"{path.resolve()} is not in a project ALTER may read: `alter init --no-write` "
                                             "there lets it read, never write", route="goal"))
    from .workspace import Workspace
    grants = [g for g in Workspace(ci).active_auths(uid, here.project_id, "autonomous")
              if {"write_file", "run_tests"} & set(g["spec"].get("tools", []))]
    if grants:
        return out.result(failure(NEEDS_YOU, "an autonomy grant on this project lets writes or test runs through without "
                                             "asking, so a read-only analysis cannot be promised: `alter permissions autonomy "
                                             "revoke` first", route="goal"))
    rel = os.path.relpath(path.resolve(), here.root)
    objective = (f"Analyze {'the project' if rel == '.' else rel} and report its architectural weaknesses"
                 + (f", focusing on: {focus}" if focus else "")
                 + ". This is read-only: do not write, change, create or delete any file, and do not run the tests; read, "
                   "reason and report, citing the files you rely on, and end with the three changes most worth making.")
    timeout = float(f["--timeout"]) if "--timeout" in f else None
    r = {"route": "goal", "why": f"a read-only goal on project {here.name}: every write would need your approval, and none "
                                 "is asked for"}
    out.note(f"→ goal: {r['why']}")
    return out.result(goal_request(objective, r, out, ci=ci, uid=uid, here=here, timeout=timeout,
                                   background=bool(f.get("--background")), dry=bool(f.get("--dry-run")), read_only=True))


def cmd_you(argv: list[str]) -> int:
    """What you know, what you think you know, what you have yet to discover, and whether you are getting better on
    your own (pcim.you): from what you did without help only. `--json` for scripts. Reads only; nothing is sent."""
    from . import terminal as T
    from . import you
    import contextlib
    import io
    err = io.StringIO()
    try:
        with contextlib.redirect_stderr(err):
            ci, uid = T._open()
    except SystemExit:
        print("mayank you: no ALTER identity here (alter setup creates one)", file=sys.stderr)
        return USAGE
    m = you.model(ci, uid)
    if "--json" in argv:
        print(json.dumps(m, indent=1, default=str))
    else:
        print(you.render(m))
    return 0


def cmd_discover(argv: list[str]) -> int:
    """What MAYANK can do for you that you have not used, each on evidence from your own store (pcim.discover).
    `--json` for scripts; `no ID` never shows that one again. Reads only; nothing is sent anywhere."""
    from . import discover as dsc
    from . import terminal as T
    import contextlib
    import io
    err = io.StringIO()
    try:
        with contextlib.redirect_stderr(err):
            ci, uid = T._open()
    except SystemExit:
        print("mayank discover: no ALTER identity here (alter setup creates one)", file=sys.stderr)
        return USAGE
    if argv[:1] == ["no"]:
        if len(argv) != 2:
            print("usage: mayank discover no ID", file=sys.stderr)
            return USAGE
        try:
            dsc.dismiss(ci, uid, argv[1])
        except ValueError as e:
            print(f"mayank discover: {e}", file=sys.stderr)
            return USAGE
        print(f"{argv[1]}: not shown again.")
        return 0
    here = None
    try:
        from .terminal import _here
        here = _here(ci, uid)
    except Exception:
        here = None
    from .horizon.runtime import Runtime
    r = Runtime(ci, uid, origin="terminal").discover(here=here)
    if "--json" in argv:
        print(json.dumps(r, indent=1))
        return 0
    fs = r["findings"]
    if not fs:
        print("Nothing to suggest: you already use what your store shows would help, or there is not enough of your "
              "own evidence yet.")
    for i, f in enumerate(fs, 1):
        print(f"{i}. {f['name']}  [{f['id']}]")
        print(f"   {f['does']}")
        print(f"   why you: {f['evidence']}")
        if f.get("first"):
            print(f"   first: {f['first']}")
        print(f"   try: {f['command']}" + ("   (in mayank's view)" if f["command"].startswith("/") else ""))
        print(f"   it will not: {f['wont']}")
    print(f"Read from your store in {r['ms']:.0f} ms; nothing was sent anywhere. `mayank discover no ID` hides one.")
    return 0


def cmd_history(argv: list[str]) -> int:
    """What MAYANK did lately: kernel runs, background jobs and this project's goals, newest first."""
    as_json = "--json" in argv
    n = next((int(a) for a in argv if a.isdigit()), 20)
    from .kernel import queue
    from .kernel.core import open_store
    rows = []
    s = open_store(home())
    for x in s.runs(n):
        rows.append({"kind": "run", "id": x["id"], "t": x["t"], "status": x["status"], "text": x.get("instruction") or ""})
    for j in queue.jobs(s, n):
        rows.append({"kind": "job", "id": j["id"], "t": j["t"], "status": queue.shown_status(j, queue.is_live(home())),
                     "text": j.get("text") or ""})
    ci, uid, here = where()
    if ci is not None:
        from . import goals as G
        gs = G.GoalStore(ci)
        for g in gs.list(uid, here.project_id if here else None, limit=n):
            rows.append({"kind": "goal", "id": g.id, "t": _ts(g.created_at), "status": gs.shown_status(g), "text": g.objective})
    rows.sort(key=lambda r: r["t"] or 0, reverse=True)
    rows = rows[:n]
    if as_json:
        print(json.dumps({"schema": SCHEMA, "type": "history", "items": rows}, indent=1, default=str))
        return OK
    from .textsafe import terminal_safe
    if not rows:
        print('nothing yet: mayank "what is 15% of 80"')
    for r in rows:
        print(terminal_safe(f"{time.strftime('%m-%d %H:%M', time.localtime(r['t'] or 0))}  {r['kind']:4} {r['id']:18} "
                            f"{str(r['status'])[:30]:30}  {r['text'][:60]}"))
    return OK


def _ts(iso) -> float:
    import datetime as dt
    try:
        return dt.datetime.fromisoformat(str(iso)).timestamp()
    except ValueError:
        return 0.0


def cmd_cancel(argv: list[str]) -> int:
    ids = [a for a in argv if not a.startswith("-")]
    if len(ids) != 1:
        print("usage: mayank cancel JOB_OR_GOAL", file=sys.stderr)
        return USAGE
    i = ids[0]
    if i.startswith("job_"):
        from .kernel import queue
        from .kernel.core import open_store
        said = queue.cancel(open_store(home()), i)
        print(f"{i}: {said}")
        return OK if said.startswith(("cancelled", "cancelling")) else NOT_DONE
    if i.startswith("goal_"):
        from . import alter as A
        return A.main(["cancel", i])
    print(f"mayank cancel: {i} is neither a background job (job_…) nor a goal (goal_…)", file=sys.stderr)
    return USAGE


def cmd_resume(argv: list[str]) -> int:
    ids = [a for a in argv if not a.startswith("-")]
    if ids and ids[0].startswith("job_"):
        from .kernel import queue
        from .kernel.core import open_store
        said = queue.retry(open_store(home()), ids[0])
        if said == "queued":
            queue.ensure_worker(home())
        print(f"{ids[0]}: {said}")
        return OK if said == "queued" else NOT_DONE
    if ids and ids[0].startswith("goal_"):
        from . import alter as A
        return A.main(["resume", *ids])
    if ids:
        print(f"mayank resume: {ids[0]} is neither a background job (job_…) nor a goal (goal_…)", file=sys.stderr)
        return USAGE
    if sys.stdin.isatty() and sys.stdout.isatty():
        return session(resume=True)
    from .kernel import queue
    pid = queue.ensure_worker(home())
    print(f"started the background worker (pid {pid})" if pid else "nothing waiting in the background")
    return OK


def cmd_config(argv: list[str]) -> int:
    from . import alter as A
    rc = A.main(["config", *argv])
    if not argv or argv[:1] == ["list"]:
        print("\nMAYANK (environment, read when each command starts):")
        print(f"  MAYANK_NOTIFY={os.environ.get('MAYANK_NOTIFY', '1')}       a notification when a background job ends (0: off)")
        print(f"  MAYANK_LINGER_S={os.environ.get('MAYANK_LINGER_S', '60')}    seconds the background worker waits for more")
    return rc


def cmd_logs(argv: list[str]) -> int:
    """The local server's log and the background worker's status lines (ids and statuses, never text)."""
    n = next((int(a) for a in argv if a.isdigit()), 30)
    logs = [("server", home() / "kernel" / "serve.log"), ("server", Path.home() / ".alter" / "pcim-serve.log"),
            ("worker", home() / "kernel" / "queue.log"), ("worker stderr", home() / "kernel" / "queue.crash")]
    shown = 0
    from .textsafe import terminal_safe
    for name, p in logs:
        if p.exists() and p.stat().st_size:
            lines = p.read_text(errors="replace").splitlines()[-n:]
            print(f"== {name}: {p} (last {len(lines)} lines)")
            for line in lines:
                print(terminal_safe(line))
            shown += 1
    if not shown:
        print("no logs yet")
    return OK


def cmd_restart(argv: list[str]) -> int:
    from .kernel import cli as K
    K.main(["stop", *argv])
    return K.main(["start", *argv])


def cmd_doctor(argv: list[str]) -> int:
    """`ci doctor` (environment, identity, store), then what MAYANK itself needs, each line checked now."""
    import shutil
    import subprocess
    as_json = "--json" in argv
    checks: list[dict] = []

    def add(name: str, ok: bool | None, detail: str) -> None:
        checks.append({"name": name, "ok": ok, "detail": detail})
    exe = shutil.which("mayank")
    add("on your PATH", bool(exe), exe or "mayank is not on PATH: run ./install.sh, then open a new terminal")
    for sh in ("zsh", "bash"):
        if shutil.which(sh):
            try:
                # interactive and login, as a new Terminal window is: zsh reads ~/.zshrc only when interactive
                r = subprocess.run([sh, "-lic" if sh == "zsh" else "-lc", "command -v mayank"], capture_output=True, text=True,
                                   timeout=10, stdin=subprocess.DEVNULL,
                                   env={"HOME": str(Path.home()), "PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "TERM": "dumb"},
                                   cwd="/")
                found = r.stdout.strip()
                add(f"a new {sh} finds it", bool(found), found or f"a new {sh} login shell does not find mayank")
            except (OSError, subprocess.SubprocessError) as e:
                add(f"a new {sh} finds it", None, f"could not check: {type(e).__name__}")
    rec = install_record()
    add("install record", bool(rec), f"{rec.get('source')} at {str(rec.get('commit'))[:10]}" if rec else
        "none (installed before install.json existed): mayank update needs ./install.sh run once")
    from .kernel import confine, queue
    sb = confine.status()
    add("sandbox", sb["ok"], sb["backend"] + " · " + sb["why"] if sb["ok"] else sb["why"])
    key = home() / "master.key"
    if key.exists():
        add("key file private", not (key.stat().st_mode & 0o077), f"{key} mode {oct(key.stat().st_mode & 0o777)}")
    from .kernel import cli as K
    add("server", K._up(K.PORT), f"http://127.0.0.1:{K.PORT}/mayank" if K._up(K.PORT) else "not running (mayank start)")
    add("background worker", True, "running" if queue.is_live(home()) else "not running (it starts when a job waits)")
    with contextlib.suppress(Exception):
        from .kernel.core import open_store
        c = queue.counts(open_store(home()))
        stuck = c.get("interrupted", 0)
        add("background jobs", not stuck, f"{sum(c.values())} total" + (f", {stuck} waiting for you (mayank queue)" if stuck else ""))
    if as_json:
        print(json.dumps({"schema": SCHEMA, "type": "doctor", "checks": checks}, indent=1))
        return OK if all(c["ok"] is not False for c in checks) else NOT_DONE
    from . import terminal as T
    rc = T.main(["doctor"])
    print("\nMAYANK")
    for c in checks:
        print(f"  [{'OK  ' if c['ok'] else 'FAIL' if c['ok'] is False else '??  '}] {c['name']}: {c['detail']}")
    return OK if rc == 0 and all(c["ok"] is not False for c in checks) else NOT_DONE


def cmd_update(argv: list[str]) -> int:
    """The latest main, installed from the checkout this was installed from, in a fresh detached worktree (your own
    working trees are never touched); --check only says whether there is one."""
    import subprocess
    rec = install_record()
    src = rec.get("source")
    if not src or not Path(src).exists():
        print("mayank update: no install record to update from. Run ./install.sh once from your checkout.", file=sys.stderr)
        return NOT_SET_UP

    def git(*a):
        return subprocess.run(["git", "-C", src, *a], capture_output=True, text=True, timeout=300)
    f = git("fetch", "--quiet", "origin")
    if f.returncode:
        print(f"mayank update: git fetch failed: {f.stderr.strip()[:300]}", file=sys.stderr)
        return NOT_DONE
    latest = git("rev-parse", "--verify", "-q", "origin/main").stdout.strip()
    if not latest:
        print(f"mayank update: {src} has no origin/main to update from", file=sys.stderr)
        return NOT_DONE
    have = str(rec.get("commit") or "")
    if have and latest == have:
        print(f"up to date: {have[:10]}")
        return OK
    if have and git("merge-base", "--is-ancestor", have, latest).returncode != 0:   # never older, never another branch
        print(f"mayank update: the installed {have[:10]} is not behind main (a branch install, or newer); left as it is. "
              "./install.sh from the checkout you want installs that.", file=sys.stderr)
        return NOT_DONE
    print(f"installed {have[:10] or '(unknown)'} · latest main {latest[:10]}")
    if "--check" in argv:
        return OK
    dest = Path(os.environ.get("ALTER_HOME", Path.home() / ".alter")) / "src" / latest[:12]
    if not dest.exists():
        w = git("worktree", "add", "--detach", str(dest), latest)
        if w.returncode:
            print(f"mayank update: {w.stderr.strip()[:300]}", file=sys.stderr)
            return NOT_DONE
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PCIM_EMBEDDER")}
    env["MAYANK_INSTALL_SOURCE"] = src   # the record keeps your checkout as the source, not this worktree
    r = subprocess.run(["bash", str(dest / "install.sh")], env=env)
    if r.returncode == 0:
        from .kernel import cli as K
        if K._up(K.PORT):
            print("restart the server to run the new code: mayank restart")
    return OK if r.returncode == 0 else NOT_DONE


# ------------------------------------------------------------------ the session
BANNER = """MAYANK
Contextual Intelligence Runtime

Runtime: {runtime}
Workspace: {workspace}
Session: {session}
Model routing: {routing}

What would you like to accomplish?  (/help for what you can say; a line ending in \\ continues)"""

SESSION_HELP = """  plain words       a request: routed as `mayank "…"` is (the route and its reason are printed)
  /bg <request>     the same in the background (a notification says how it ended)
  /jobs · /history · /timings · /status · /models    what is going on, from the records (no model call)
  /cancel ID        a background job or a goal
  while a goal runs: say anything to steer it · "pause" · "resume" · "yes"/"no" to an approval · /fix …
  Ctrl-C stops a request at its next step · /quit or Ctrl-D leaves (goals and jobs keep going)"""


def _history_file() -> Path:
    p = home() / "kernel" / "history"
    p.parent.mkdir(parents=True, exist_ok=True)
    if not p.exists():
        p.touch(mode=0o600)
    os.chmod(p, 0o600)
    return p


def session_turns(store, sid: str, limit: int = 20) -> list[dict]:
    from cryptography.exceptions import InvalidTag
    out = []
    for i, t, rt, ref, st, body in store.x("SELECT id, t, route, ref, status, body FROM turns WHERE session=? ORDER BY id DESC LIMIT ?",
                                           (sid, limit)):
        try:
            b = store.open(body, f"turn:{sid}:{i}") or {}
        except (InvalidTag, ValueError, TypeError):
            b = {"unreadable": True}
        out.append({"t": t, "route": rt, "ref": ref, "status": st, **b})
    return out[::-1]


def add_turn(store, sid: str, route_: str, ref: str | None, status: str | None, text: str, answer: str | None,
             provenance: dict | None = None) -> None:
    """`provenance`: {"sent": record ids, "only": vendors} the answer rested on, sealed with it, so a resumed
    session's follow-up carries the answer only where those records may go (conversation.py)."""
    body = {"text": text, "answer": (answer or "")[:4000]}
    if provenance:
        body.update({k: provenance[k] for k in ("sent", "only") if k in provenance})
    with store.lock:
        cur = store.db.execute("INSERT INTO turns (session, t, route, ref, status, body) VALUES (?,?,?,?,?,?)",
                               (sid, time.time(), route_, ref, status, b""))
        i = cur.lastrowid
        store.db.execute("UPDATE turns SET body=? WHERE id=?", (store.seal(body, f"turn:{sid}:{i}"), i))


def last_session(store) -> str | None:
    r = store.x("SELECT session FROM turns ORDER BY id DESC LIMIT 1")
    return r[0][0] if r else None


def session(resume: bool = False, inp=None, out=print) -> int:
    """`mayank` in a terminal: ALTER's conversation (goals, steering, approvals, /fix) with MAYANK's routing in front,
    a persistent line history (owner-only), multi-line input, and turns kept sealed in kernel.db so `mayank resume`
    picks the conversation up again."""
    import uuid

    from . import alter as A
    from .kernel import queue
    from .kernel.core import open_store
    store = open_store(home())
    sid = (last_session(store) if resume else None) or "ses_" + uuid.uuid4().hex[:12]
    ci, uid, here = where()
    if inp is None:
        inp = _readline_input()
    models = "automatic (through ALTER's consent rules)" if ci else "local only (no ALTER identity: alter setup)"
    out(BANNER.format(runtime="Ready" + (" · background worker running" if queue.is_live(home()) else ""),
                      workspace=(f"{here.name} ({here.root})" if here else f"{Path.cwd()} (not a project: questions and "
                                 "calculations)"), session=f"{sid}" + (" (resumed)" if resume else ""), routing=models))
    if resume:
        for t in session_turns(store, sid, 6):
            out(f"  · {t.get('text', '')[:70]}  → {t.get('status')}")
    turns = [t for t in session_turns(store, sid, 6) if t.get("route") == "ask"]

    def handle(line: str) -> bool:
        text = line.strip()
        if not text:
            return True
        if text in ("/quit", "/exit", "exit", "quit"):
            return False
        if text == "/help":
            out(SESSION_HELP)
            return True
        simple = {"/jobs": lambda: queue_cli(["queue"]), "/history": lambda: cmd_history([]),
                  "/timings": lambda: queue_cli(["timings"]), "/status": lambda: queue_cli(["status"]),
                  "/models": lambda: _ci(["models"])}
        if text in simple:
            simple[text]()
            return True
        if text.startswith("/cancel "):
            cmd_cancel([text.split(None, 1)[1]])
            return True
        bg = text.startswith("/bg ")
        body = text[4:].strip() if bg else text
        r = route(body, here)
        if r["route"] == "goal" and conv is not None and not bg:
            add_turn(store, sid, "goal", None, "said", body, None)
            return conv.handle(body)   # ALTER's own conversation: a new goal, or words for the running one
        o = Out()
        res = request(body, out=o, background=bg, session=turns)
        o.result(res)
        ctx = res.get("context") or {}
        prov = {"sent": ctx["sent"], "only": ctx.get("vendors")} if "sent" in ctx else None
        add_turn(store, sid, res["route"], res.get("id"), res.get("status"), body, res.get("answer"), prov)
        if res["route"] == "ask":
            turns.append({"text": body, "answer": res.get("answer"), "status": res.get("status"), **(prov or {})})
        return True

    conv = A.Conversation(ci, uid, here, out=out) if (ci and here) else None
    if conv is not None:
        conv._inp = inp
        th = threading.Thread(target=conv._loop, daemon=True)
        th.start()
    try:
        while True:
            try:
                line = inp("mayank > ")
                while line.endswith("\\"):
                    line = line[:-1] + "\n" + inp("....... ")
            except EOFError:
                out("")
                break
            except KeyboardInterrupt:
                out("")
                continue
            try:
                if not handle(line):
                    break
            except KeyboardInterrupt:
                out("stopped.")
    finally:
        if conv is not None:
            conv._stop.set()
    out(f"session {sid} saved · mayank resume picks it up")
    return OK


def _redact_history(readline) -> int:
    """Credential-shaped text in the line history replaced by [REDACTED:kind] before it is written (the history
    file is owner-only plaintext and outlives the session). Returns how many lines changed."""
    from .sovereignty.credentials import redact
    n = 0
    for i in range(readline.get_current_history_length()):
        line = readline.get_history_item(i + 1)
        if not line:
            continue
        clean, kinds = redact(line)
        if kinds:
            readline.replace_history_item(i, clean)
            n += 1
    return n


def _readline_input():
    try:
        import atexit
        import readline
        hist = _history_file()
        with contextlib.suppress(OSError):
            readline.read_history_file(str(hist))
        readline.set_history_length(2000)

        def save():
            with contextlib.suppress(OSError):
                _redact_history(readline)   # a key pasted at the prompt is not kept in plain text on disk
                readline.write_history_file(str(hist))
                os.chmod(hist, 0o600)
        atexit.register(save)
    except ImportError:   # no line editing on this Python: plain input still works
        pass
    return input


def queue_cli(argv: list[str]) -> int:
    from .kernel import cli as K
    return K.main(argv)


def _ci(argv: list[str]) -> int:
    from . import terminal as T
    return T.main(argv)


# ------------------------------------------------------------------ the front door
def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        rc = _main(argv)
        sys.stdout.flush()
        return rc
    except KeyboardInterrupt:
        print("", file=sys.stderr)
        return CANCELLED
    except BrokenPipeError:   # `mayank --stream … | head`: the reader left; nothing more to say, and no traceback at exit
        with contextlib.suppress(OSError):
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return OK
    except Exception as e:   # an internal error: said once, in the form asked for, with exit 70
        return Out(as_json="--json" in argv or "--stream" in argv).result(failure(SOFTWARE, f"{type(e).__name__}: {e}"))


def wants_tui() -> bool:
    """The full-screen terminal for a person at a real terminal; the classic session where it cannot draw (a dumb
    terminal, MAYANK_UI=plain) or was not asked for."""
    return (sys.stdin.isatty() and sys.stdout.isatty() and os.environ.get("TERM", "") not in ("", "dumb")
            and os.environ.get("MAYANK_UI", "").lower() != "plain")


def interactive(motion: bool | None = None) -> int:
    """The full-screen MAYANK (horizon/tui.py); /plain inside it hands over to the classic session."""
    from .horizon import tui
    if tui.run(lite=motion is False) == "plain":
        return session()
    return OK


def cockpit(argv: list[str] | None = None, port: int = 8765) -> int:
    """The graphical view: ALTER's server (started if it is not running) and the dashboard, signed in with a one-time
    code. It draws the website's own particle universe; the terminal and the page share one session log (the page shows
    a question asked in the terminal as it happens) and the same kernel.db (--agents opens straight onto its runs)."""
    import argparse

    from .kernel import cli as kcli
    from . import alter
    argv = list(argv or [])
    if "--port" in argv and argv.index("--port") + 1 < len(argv):
        port = int(argv[argv.index("--port") + 1])
    if kcli.cmd_start(argparse.Namespace(port=port)) != 0:
        return SOFTWARE
    view = ["--view", "agents"] if "--agents" in argv else []
    return alter.main(["mayank", *view, "--port", str(port)] + (["--print"] if "--print" in argv else [])) or OK


def _main(argv: list[str]) -> int:
    if argv in (["--plain"], ["--lite"]) or not argv:
        if argv == ["--plain"]:
            return session()
        if wants_tui():
            return interactive(motion=False if argv == ["--lite"] else None)
        if sys.stdin.isatty() and sys.stdout.isatty():
            return session()
        piped = read_stdin()
        if piped:   # `echo "what is 2 + 2" | mayank`
            return cmd_request([piped.strip(), "--no-stdin"])
        print(usage(short=True))
        return OK
    head = argv[0]
    if head in ("-h", "--help", "help"):
        print(usage(short="--all" not in argv[1:]))
        return OK
    if head in ("-V", "--version", "version"):
        print(version())
        return OK
    if head == "--no-alter":   # the kernel's own option, kept where it was
        return queue_cli(argv)
    lead: list[str] = []   # options first: `mayank --json "what is 2 + 2"`, `mayank --json ask "…"`
    while argv and argv[0].startswith("-"):
        a = argv.pop(0)
        if a not in REQUEST_FLAGS and a.split("=")[0] not in REQUEST_VALUES:
            return Out(as_json="--json" in argv or "--json" in lead).result(
                failure(USAGE, f"unknown option {a}; mayank --help lists them"))
        lead.append(a)
        if a in REQUEST_VALUES and argv:
            lead.append(argv.pop(0))
    if not argv:
        return cmd_request(lead)
    head, argv = argv[0], argv + lead
    rest = argv[1:]
    if head in FRONT and any(a in ("-h", "--help") for a in rest):   # help is never an action: `mayank update --help`
        lines = [ln for ln in __doc__.splitlines() if ln.strip().startswith(f"mayank {head}") or f" {head} " in ln[:40]]
        print("\n".join(lines) or __doc__)
        return OK
    if head == "cockpit":
        return cockpit(rest)
    if head in ("ask",):
        return cmd_request(rest, force="ask")
    if head == "run":
        return cmd_request(rest)
    if head == "execute":
        return cmd_request(rest, force="goal")
    if head == "plan":
        return _ci(["plan", *rest])
    if head == "amplify":
        return _ci(["-a", *rest]) if rest else _ci(["mode", "amplify"])
    if head == "learn":
        if rest and not rest[0].startswith("-"):
            return _ci(["-l", *rest])
        return queue_cli(argv)   # `mayank learn` alone: refit the kernel's policy, as it always did
    if head in ("voice", "call", "tasks", "devices"):   # the phone line (phone/cli.py)
        from .phone import cli as P
        if head == "call":
            if rest[:1] != ["me"]:
                print("usage: mayank call me [--when-complete TASK] [--yes]  (only your own number is ever called)",
                      file=sys.stderr)
                return USAGE
            return P.call_me(rest[1:])
        return {"voice": P.voice, "tasks": P.tasks, "devices": P.devices}[head](rest)
    if head == "demo":
        from . import demo
        return demo.main(rest)
    if head == "memo":
        from .invest.cli import main as memo_main   # lazy: the verified research memo (pcim/invest)
        return memo_main(rest)
    table = {"analyze": cmd_analyze, "history": cmd_history, "discover": cmd_discover, "you": cmd_you, "cancel": cmd_cancel, "resume": cmd_resume,
             "config": cmd_config, "logs": cmd_logs, "restart": cmd_restart, "doctor": cmd_doctor, "update": cmd_update}
    if head in table:
        return table[head](rest)
    if head in KERNEL:
        return queue_cli(argv)
    if head == "research" and rest and any(c.isspace() for c in rest[0]) and rest[0] not in RESEARCH:
        from . import alter as A   # `mayank research "canopy causes the heat"`: what in your notes could break it
        return A.main(["research", "test", *rest])
    if head in ALTER:
        from . import alter as A
        return A.main(argv)
    if head in CI:
        return _ci(argv)
    if any(c.isspace() for c in head.strip()):   # `mayank "what you want" [--json]`: a quoted request has a space inside
        return cmd_request(argv)
    near = difflib.get_close_matches(head, sorted(COMMANDS), n=1) if len(argv) == 1 else []   # several words are a request without its quotes
    hint = f" Did you mean `mayank {near[0]}`?" if near else ""
    words = " ".join(a for a in argv if not a.startswith("-"))
    print(f"mayank: {head!r} is not a command.{hint} A request goes in quotes: mayank \"{words}\" "
          "(nothing was sent anywhere).", file=sys.stderr)
    return USAGE


if __name__ == "__main__":
    raise SystemExit(main())
