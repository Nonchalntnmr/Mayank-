"""`mayank voice …`, `mayank call me`, `mayank tasks`, `mayank devices`: the phone line from the terminal.

Nothing here buys a number, places a call, opens this Mac to the internet or starts anything at login unless you run the
command that says so. `mayank voice test` runs the whole call path SIMULATED, with throwaway secrets, and says so."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

from . import config

USAGE = """mayank voice setup                 the line's settings; secrets go into the Keychain (you type them into Apple's prompt)
mayank voice status · doctor        what is set, what is missing, whether the gateway is up (no secret is ever shown)
mayank voice test                   the whole call path SIMULATED: signed webhooks, PIN, grant, accept, a tool call
mayank voice number                 the Twilio number calls come to
mayank voice start [--at-login]     the gateway on 127.0.0.1:8790 (--at-login: a LaunchAgent keeps it running)
mayank voice stop · logs
mayank voice say "…" · install      MAYANK's own voice on this computer (alter voice)
mayank call me [--when-complete TASK] [--yes]     a call to your own number (Twilio charges for it)
mayank tasks [status|cancel|resume TASK]           background jobs and goals, as a call sees them
mayank devices                      what can do work: this Mac (the gateway runs on it)"""


def voice(argv: list[str]) -> int:
    sub = argv[0] if argv else "status"
    rest = argv[1:]
    if sub in ("say", "install"):
        from .. import alter as A
        return A.main(["voice", *argv])
    fn = {"setup": setup, "status": status, "doctor": doctor, "test": simulate, "number": number, "start": start,
          "stop": stop, "logs": logs}.get(sub)
    if fn is None or "--help" in rest or "-h" in rest:
        print(USAGE)
        return 0 if fn is not None or sub in ("--help", "-h", "help") else 2
    return fn(rest)


# ------------------------------------------------------------------ settings
def setup(argv: list[str]) -> int:
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        print("mayank voice setup asks questions: run it in a terminal", file=sys.stderr)
        return 2
    import getpass

    from . import security as S
    cfg = config.load()
    print("MAYANK phone line: nothing is bought, deployed or called by this. Enter keeps what is set.\n")

    def ask(key: str, prompt: str) -> None:
        cur = cfg.get(key) or ""
        got = input(f"{prompt}{f' [{cur}]' if cur else ''}: ").strip()
        if got:
            cfg[key] = got
    ask("public_url", "Public HTTPS URL that reaches this Mac's gateway (e.g. a Tailscale Funnel or Cloudflare Tunnel URL)")
    ask("twilio_number", "Your Twilio number (E.164, e.g. +15551234567)")
    ask("twilio_account_sid", "Twilio account SID (AC…)")
    ask("openai_project_id", "OpenAI project id (proj_…)")
    ask("openai_model", "Realtime model")
    mine = input("Your own phone number (the one allowed to call, and to be called back; stored hashed): ").strip()
    if mine:
        k = S.number_key(mine, cfg["salt"])
        cfg["callers"] = sorted(set(cfg.get("callers", [])) | {k})
        cfg["my_number_key"] = k
        print("Now Apple's Keychain asks for your number once more, so a call-back can dial it (kept in the Keychain).")
        config.ask_secret("my-number")
    if not cfg.get("pin") or input("Set a new PIN? [y/N]: ").strip().lower() == "y":
        a, b = getpass.getpass("PIN (6 to 12 digits): "), getpass.getpass("Again: ")
        if a != b:
            print("The PINs differ; nothing was saved.", file=sys.stderr)
            return 1
        cfg["pin"] = S.pin_record(a)
    cfg["callbacks"] = input(f"Allow MAYANK to call you back when a task ends? [{'Y/n' if cfg.get('callbacks') else 'y/N'}]: "
                             ).strip().lower() in (("", "y", "yes") if cfg.get("callbacks") else ("y", "yes"))
    config.save(cfg)
    for name in config.SECRETS:
        if not config.has_secret(name) or input(f"Replace the {name} in the Keychain? [y/N]: ").strip().lower() == "y":
            print(f"Apple's Keychain now asks for the {name} (typed into its prompt, never into MAYANK):")
            config.ask_secret(name)
    left = config.missing(config.load())
    print("\nStill to do: " + ("; ".join(left) if left else "nothing in MAYANK"))
    print("Then, in the consoles (docs/MAYANK_PHONE.md has each step): point the Twilio number's voice webhook at "
          f"{cfg.get('public_url', '<public url>').rstrip('/')}/phone/twilio/incoming, and add an OpenAI project webhook for "
          f"realtime.call.incoming at {cfg.get('public_url', '<public url>').rstrip('/')}/phone/openai/webhook.")
    return 0


def status(argv: list[str]) -> int:
    cfg = config.load()
    as_json = "--json" in argv
    info = {"configured": path_exists(), "number": cfg.get("twilio_number") or None, "public_url": cfg.get("public_url") or None,
            "callers": len(cfg.get("callers", [])), "pin": bool(cfg.get("pin")), "scopes": cfg.get("scopes"),
            "callbacks": bool(cfg.get("callbacks")), "secrets": {n: config.has_secret(n) for n in config.SECRETS},
            "gateway": gateway_pid() is not None, "missing": config.missing(cfg)}
    if as_json:
        print(json.dumps(info, indent=1))
        return 0
    print(f"phone line   {'ready' if not info['missing'] else 'not ready'} · number {info['number'] or 'none'} · "
          f"gateway {'running' if info['gateway'] else 'not running'}")
    print(f"callers      {info['callers']} allowed · PIN {'set' if info['pin'] else 'not set'} · may {', '.join(info['scopes'])}"
          f" · call-backs {'on' if info['callbacks'] else 'off'}")
    print("secrets      " + " · ".join(f"{n} {'in the Keychain' if ok else 'missing'}" for n, ok in info["secrets"].items()))
    for m in info["missing"]:
        print(f"  missing: {m}")
    return 0


def path_exists() -> bool:
    return config.path().exists()


def doctor(argv: list[str]) -> int:
    status(argv)
    ok = True
    try:
        import websockets  # noqa: F401
        print("[OK  ] websockets: installed (the control line of a call)")
    except ImportError:
        ok = False
        print("[FAIL] websockets: not installed; pip install 'contextual-intelligence[phone]' (the phone extra)")
    url = config.load().get("public_url")
    if url:
        try:
            import httpx
            r = httpx.get(url.rstrip("/") + "/phone/health", timeout=5)
            print(f"[{'OK  ' if r.status_code == 200 else 'FAIL'}] {url} reaches the gateway: HTTP {r.status_code}")
            ok &= r.status_code == 200
        except Exception as e:
            ok = False
            print(f"[FAIL] {url} does not reach the gateway: {type(e).__name__}")
    return 0 if ok and not config.missing(config.load()) else 1


def number(argv: list[str]) -> int:
    n = config.load().get("twilio_number")
    print(n or "no number set: mayank voice setup")
    return 0 if n else 1


# ------------------------------------------------------------------ the gateway process
def _pid_file() -> Path:
    return config.home() / "kernel" / "phone.pid"


def _log_file() -> Path:
    return config.home() / "kernel" / "phone.log"


def gateway_pid() -> int | None:
    try:
        pid = int(_pid_file().read_text().strip())
        cmd = subprocess.run(["ps", "-ww", "-o", "command=", "-p", str(pid)], capture_output=True, text=True).stdout
        return pid if "pcim.phone.server" in cmd else None
    except (OSError, ValueError):
        return None


PLIST = Path.home() / "Library" / "LaunchAgents" / "ai.mayank.phone.plist"


def start(argv: list[str]) -> int:
    if gateway_pid():
        print(f"the gateway is already running (pid {gateway_pid()})")
        return 0
    if "--at-login" in argv:
        return _launch_agent()
    _pid_file().parent.mkdir(parents=True, exist_ok=True)
    log = open(_log_file(), "ab")
    os.chmod(_log_file(), 0o600)
    p = subprocess.Popen([sys.executable, "-P", "-m", "pcim.phone.server"], stdout=log, stderr=log, stdin=subprocess.DEVNULL,
                         start_new_session=True, cwd=str(config.home()), env=dict(os.environ, PCIM_HOME=str(config.home())))
    _pid_file().write_text(str(p.pid))
    print(f"the gateway is running on 127.0.0.1:8790 (pid {p.pid}). It is reachable from the internet only through the "
          "tunnel you choose (docs/MAYANK_PHONE.md); none is opened by this.")
    return 0


def _launch_agent() -> int:
    """A LaunchAgent: the gateway starts at login and is restarted if it stops. Written and loaded only on --at-login."""
    import plistlib
    PLIST.parent.mkdir(parents=True, exist_ok=True)
    plist = {"Label": "ai.mayank.phone", "ProgramArguments": [sys.executable, "-P", "-m", "pcim.phone.server"],
             "RunAtLoad": True, "KeepAlive": True, "WorkingDirectory": str(config.home()),
             "EnvironmentVariables": {"PCIM_HOME": str(config.home())},
             "StandardOutPath": str(_log_file()), "StandardErrorPath": str(_log_file())}
    PLIST.write_bytes(plistlib.dumps(plist))
    os.chmod(PLIST, 0o600)
    r = subprocess.run(["launchctl", "bootstrap", f"gui/{os.getuid()}", str(PLIST)], capture_output=True, text=True)
    print(f"wrote {PLIST}; launchd {'started it' if r.returncode == 0 else 'said: ' + r.stderr.strip()[:200]}. "
          "mayank voice stop removes it.")
    return 0 if r.returncode == 0 else 1


def stop(argv: list[str]) -> int:
    did = False
    if PLIST.exists():
        subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}", str(PLIST)], capture_output=True)
        PLIST.unlink()
        did = True
        print(f"removed the LaunchAgent {PLIST}")
    pid = gateway_pid()
    if pid:
        import signal
        os.kill(pid, signal.SIGTERM)
        did = True
        print(f"stopped the gateway (pid {pid})")
    _pid_file().unlink(missing_ok=True)
    if not did:
        print("the gateway was not running")
    return 0


def logs(argv: list[str]) -> int:
    f = _log_file()
    if not f.exists():
        print("no gateway log yet")
        return 0
    from ..textsafe import terminal_safe
    for line in f.read_text(errors="replace").splitlines()[-50:]:
        print(terminal_safe(line))
    return 0


# ------------------------------------------------------------------ the simulation
def simulate(argv: list[str], out=print) -> int:
    """The whole call path, SIMULATED, in a throwaway home with throwaway secrets: nothing is called or sent."""
    import base64
    import secrets
    import tempfile

    from fastapi.testclient import TestClient

    from ..kernel.core import open_store
    from . import security as S
    from . import server
    tmp = Path(tempfile.mkdtemp(prefix="mayank-phone-sim-"))
    sec = {"twilio-auth-token": secrets.token_hex(16), "openai-api-key": "sk-simulated",
           "openai-webhook-secret": "whsec_" + base64.b64encode(secrets.token_bytes(32)).decode()}
    caller = "+15555550123"
    cfg = {**config.DEFAULTS, "salt": secrets.token_hex(8), "public_url": "https://example.invalid",
           "twilio_number": "+15555550100", "twilio_account_sid": "ACsimulated", "openai_project_id": "proj_simulated"}
    cfg["callers"] = [S.number_key(caller, cfg["salt"])]
    cfg["pin"] = S.pin_record("246810")
    store = open_store(tmp)

    class Http:
        def __init__(self):
            self.sent = []

        def post(self, url, **kw):
            self.sent.append((url, kw.get("json")))
            return type("R", (), {"status_code": 200})()

    class Socket:   # the call's control line: one tool call, then the call ends
        def __init__(self):
            self.sent = []

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def __iter__(self):
            yield json.dumps({"type": "response.function_call_arguments.done", "call_id": "fc_1", "name": "inspect_device",
                              "arguments": "{}"})

        def send(self, m):
            self.sent.append(json.loads(m))
    http, sock = Http(), Socket()
    app = server.create_app(store=store, load=lambda: cfg, secret=sec.get, http=http, connect=lambda url, key: sock,
                            where=lambda: (None, None, None))
    c = TestClient(app)

    def twilio(step: str, params: dict):
        sig = S.twilio_signature(f"{cfg['public_url']}/phone/twilio/{step}", params, sec["twilio-auth-token"])
        return c.post(f"/phone/twilio/{step}", data=params, headers={"X-Twilio-Signature": sig})
    steps = []
    r = twilio("incoming", {"CallSid": "CAsim", "From": caller, "To": cfg["twilio_number"]})
    steps.append(("ring, an allowed number: asked for its PIN", r.status_code == 200 and "<Gather" in r.text))
    r = twilio("incoming", {"CallSid": "CAsim2", "From": "+15555550999", "To": cfg["twilio_number"]})
    steps.append(("ring, a number not allowed: hung up on", "Hangup" in r.text and "<Gather" not in r.text))
    r = c.post("/phone/twilio/incoming", data={"CallSid": "CAsim3", "From": caller}, headers={"X-Twilio-Signature": "forged"})
    steps.append(("a forged Twilio signature: refused (403)", r.status_code == 403))
    r = twilio("pin", {"CallSid": "CAsim", "From": caller, "Digits": "246810"})
    grant = r.text.split("X-Mayank-Grant=")[1].split("<")[0] if "X-Mayank-Grant=" in r.text else ""
    steps.append(("the right PIN: the call handed to OpenAI over SIP with a one-time grant", bool(grant) and "<Sip>" in r.text))
    event = {"type": "realtime.call.incoming", "data": {"call_id": "rtc_sim", "sip_headers": [{"name": "X-Mayank-Grant",
                                                                                              "value": grant}]}}
    body = json.dumps(event).encode()

    def openai(body: bytes, wid: str):
        ts = str(int(time.time()))
        return c.post("/phone/openai/webhook", content=body, headers={
            "webhook-id": wid, "webhook-timestamp": ts,
            "webhook-signature": S.openai_signature(wid, ts, body, sec["openai-webhook-secret"])})
    r = openai(body, "wh_1")
    accepted = r.json().get("accepted") and http.sent and http.sent[0][0].endswith("/rtc_sim/accept")
    steps.append(("OpenAI announces the call: grant redeemed, call accepted with MAYANK's tools", bool(accepted)))
    for _ in range(50):
        if sock.sent:
            break
        time.sleep(0.05)
    out_item = next((m for m in sock.sent if m.get("type") == "conversation.item.create"), {})
    steps.append(("a tool call over the control line answered (inspect_device)",
                  json.loads(out_item.get("item", {}).get("output", "{}")).get("device") == "this Mac"))
    r = openai(body, "wh_1")
    steps.append(("the same webhook again: acted on once", r.json().get("duplicate") is True))
    r = openai(json.dumps({**event, "data": {**event["data"], "call_id": "rtc_sim2"}}).encode(), "wh_2")
    steps.append(("a second call with the used grant: rejected", r.json().get("rejected") is True))
    out("SIMULATED: no call was placed and nothing was sent; throwaway secrets, a throwaway home.\n")
    for what, ok in steps:
        out(f"  [{'OK  ' if ok else 'FAIL'}] {what}")
    import shutil
    shutil.rmtree(tmp, ignore_errors=True)
    return 0 if all(ok for _, ok in steps) else 1


# ------------------------------------------------------------------ calls out, tasks, devices
def call_me(argv: list[str], http=None) -> int:
    """A call to your own number, only: it rings, and the PIN is asked as for any call. Twilio charges for it."""
    from ..kernel.core import open_store
    cfg = config.load()
    if "--when-complete" in argv:
        i = argv.index("--when-complete")
        task = argv[i + 1] if i + 1 < len(argv) else ""
        if not cfg.get("callbacks"):
            print("call-backs are off: mayank voice setup turns them on", file=sys.stderr)
            return 3
        import uuid
        st = open_store(config.home())
        nid = "ntf_" + uuid.uuid4().hex[:12]
        with st.lock:
            st.db.execute("INSERT INTO phone_notify (id, t, status, ref, body) VALUES (?,?,?,?,?)",
                          (nid, time.time(), "callback when done", task, st.seal({"by": "terminal"}, f"notify:{nid}")))
        print(f"{nid}: a call when {task} ends, within quiet hours and the daily limit (the gateway places it)")
        return 0
    left = config.missing(cfg)
    if left or not config.has_secret("my-number"):
        print("not set up: " + "; ".join(left + ([] if config.has_secret("my-number") else ["your own number"])), file=sys.stderr)
        return 4
    if "--yes" not in argv:
        if not sys.stdin.isatty() or input("Twilio charges for this call. Place it now? [y/N]: ").strip().lower() != "y":
            print("not called")
            return 3
    return place_call(cfg, http=http)


def place_call(cfg: dict, http=None) -> int:
    import httpx
    sid, token, to = cfg["twilio_account_sid"], config.secret("twilio-auth-token"), config.secret("my-number")
    r = (http or httpx).post(f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Calls.json", auth=(sid, token),
                             data={"To": to, "From": cfg["twilio_number"],
                                   "Url": cfg["public_url"].rstrip("/") + "/phone/twilio/incoming"}, timeout=15)
    print("calling you now" if r.status_code < 300 else f"Twilio refused: HTTP {r.status_code}")
    return 0 if r.status_code < 300 else 1


def tasks(argv: list[str]) -> int:
    from ..kernel import queue
    from ..kernel.core import open_store
    from .tools import Session, task_state
    from .. import front
    st = open_store(config.home())
    ci, uid, _ = front.where()
    sess = Session(["read"], st, ci, uid)
    if argv and argv[0] in ("status", "cancel", "resume") and len(argv) > 1:
        if argv[0] == "status":
            print(json.dumps(task_state(sess, argv[1]), indent=1))
            return 0
        return front.cmd_cancel([argv[1]]) if argv[0] == "cancel" else front.cmd_resume([argv[1]])
    rows = [("job", j["id"], task_state(sess, j["id"]).get("state"), j.get("text") or "") for j in queue.jobs(st, 20)]
    if ci is not None:
        from .. import goals as G
        rows += [("goal", g.id, task_state(sess, g.id).get("state"), g.objective) for g in G.GoalStore(ci).list(uid, None, 20)]
    req = st.x("SELECT id, status FROM phone_notify ORDER BY t DESC LIMIT 10")
    from ..textsafe import terminal_safe
    for kind, i, state, text in rows:
        print(terminal_safe(f"{kind:4} {i:18} {str(state)[:26]:26} {text[:60]}"))
    for i, status_ in req:
        print(f"note {i:18} {status_}")
    if not rows and not req:
        print("no tasks")
    return 0


def devices(argv: list[str]) -> int:
    if argv and argv[0] in ("register", "revoke"):
        print("Only this Mac does work in this design: the gateway runs on it, so a call reaches the same runtime as the "
              "terminal. A second machine, or a cloud worker for when this Mac sleeps, needs a relay deployed on the "
              "internet: that is yours to authorise (docs/MAYANK_PHONE.md, 'Not built').", file=sys.stderr)
        return 2
    from ..kernel import queue
    print(f"this Mac · gateway {'running' if gateway_pid() else 'not running'} · background worker "
          f"{'running' if queue.is_live(config.home()) else 'not running'} · offline when asleep or off: a call then hears "
          "Twilio's fallback (docs/MAYANK_PHONE.md)")
    return 0
