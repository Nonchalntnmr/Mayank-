"""Running code a model wrote: confined, bounded, and never shown what it is tested against.

Code the Coding agent writes runs only through this module, and only after a probe has shown, on this
computer, that the confinement holds. Nothing here changes the host's security settings.

macOS: the process runs under the system sandbox (Seatbelt, /usr/bin/sandbox-exec) with a deny-by-default
profile. It may read the Python interpreter's own files, the system libraries and the time-zone data, and
nothing else: not the home folder, not temporary files, not other programs' data. It may not write any file,
open a network connection of any kind (the local ALTER server included), start a process, look up a system
service, or read system names (the computer's name usually carries its owner's).

Linux: the same harness runs under bubblewrap (pcim.sandbox): a disposable folder, no home, no network,
only /usr visible.

Anywhere else, or when the probe fails, nothing runs, and the answer says so.

The probe (once per process, before the first run) must fail to read a file outside, to list the home
folder, to write outside, to connect to a TCP or Unix socket listening on this computer, and on macOS to
start a process; a version string is not evidence.

Each run: a CPU-time limit the operating system enforces, a wall-clock timeout, a timer per test case, a
memory ceiling (RLIMIT_AS on Linux; on macOS, where the kernel enforces none, the parent watches the
process's footprint and stops it), and a cap on output. The child receives the code and each case's
arguments; the expected values stay in this process, so the code cannot see what it is tested against.
"""
from __future__ import annotations

import ctypes
import json
import math
import os
import re
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

MARK = "@@MAYANK-RESULT@@"
SANDBOX_EXEC = "/usr/bin/sandbox-exec"
_SYSCTLS = ("hw.ncpu", "hw.activecpu", "hw.logicalcpu", "hw.physicalcpu", "hw.pagesize", "hw.machine", "kern.osrelease", "kern.ostype")
_ENV = {"PATH": "/usr/bin:/bin", "PYTHONHASHSEED": "0", "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"}

# The child's program. It sets its own limits before it reads a line of the code, keeps what the code prints
# out of the result, and reports what each call returned or raised; it never compares anything.
HARNESS = r'''
import sys, os
sys.path[:] = [p for p in sys.path if p not in ("", ".") and not p.startswith(".")]   # nothing from the working folder
import copy, io, json, math, resource, signal
data = json.loads(sys.stdin.read())
sys.stdin.close()
def lim(which, v):
    try:
        resource.setrlimit(which, (v, v))
    except (ValueError, OSError):
        pass
lim(resource.RLIMIT_CPU, int(data["cpu_s"]))
lim(resource.RLIMIT_CORE, 0)
if sys.platform.startswith("linux"):
    lim(resource.RLIMIT_AS, int(data["mem_mb"]) << 20)
out = os.fdopen(os.dup(1), "w", encoding="utf-8")
sink = io.StringIO()
sys.stdout = sys.stderr = sink
class Late(BaseException):
    pass
def late(*_):
    raise Late()
signal.signal(signal.SIGALRM, late)
def enc(x, d=0):
    if d > 100:
        return {"__repr__": "nested too deeply to report"}
    if x is None or isinstance(x, bool):
        return x
    if isinstance(x, str):
        return str(x)
    if isinstance(x, int):
        return int(x) if x.bit_length() < 13000 else {"__repr__": "an integer of %d bits" % x.bit_length()}
    if isinstance(x, float):
        return float(x) if math.isfinite(x) else {"__float__": repr(float(x))}
    if type(x).__name__ in ("Decimal", "Fraction"):
        return float(x)
    if isinstance(x, (list, tuple)):
        return [enc(v, d + 1) for v in x]
    if isinstance(x, (set, frozenset)):
        return {"__set__": sorted((enc(v, d + 1) for v in x), key=lambda e: json.dumps(e, sort_keys=True))}
    if isinstance(x, dict):
        return {"__dict__": [[enc(k, d + 1), enc(v, d + 1)] for k, v in x.items()]}
    return {"__repr__": repr(x)[:300]}
def text(e):
    try:
        return str(e)[:200]
    except BaseException:
        return ""
step = float(data["case_s"])
res = {"loaded": False, "results": []}
try:
    signal.setitimer(signal.ITIMER_REAL, step)
    ns = {"__name__": "solution"}
    exec(compile(data["code"], "solution.py", "exec"), ns)
    signal.setitimer(signal.ITIMER_REAL, 0)
    f = ns.get(data["func"])
    if not callable(f):
        res["error"] = "the code defines no function named " + data["func"]
    else:
        res["loaded"] = True
        for case in data["cases"]:
            try:
                args, kw = copy.deepcopy(case.get("args", [])), copy.deepcopy(case.get("kwargs", {}))
                signal.setitimer(signal.ITIMER_REAL, step)
                v = enc(f(*args, **kw))
                n = len(json.dumps(v))
                signal.setitimer(signal.ITIMER_REAL, 0)
                r = {"value": v} if n <= 400000 else {"value": {"__repr__": "a value too large to report (%d characters)" % n}}
            except Late:
                r = {"timeout": True}
            except BaseException as e:
                signal.setitimer(signal.ITIMER_REAL, 0)
                r = {"raised": [c.__name__ if c.__module__ == "builtins" else c.__module__ + "." + c.__name__ for c in type(e).__mro__],
                     "message": text(e)}   # a ValueError the code defines itself is "solution.ValueError", not Python's
            res["results"].append(r)
except Late:
    res["error"] = "loading the code took longer than %gs" % step
except BaseException as e:
    res["error"] = "the code does not load: %s: %s" % (type(e).__name__, text(e))
finally:
    signal.setitimer(signal.ITIMER_REAL, 0)
res["printed"] = sink.getvalue()[:2000]
out.write("\n" + MARK + json.dumps(res) + "\n")
out.flush()
os._exit(0)
'''.replace("MARK", repr(MARK))

# What the probe tries; each must be refused. On Linux a process may fork inside its namespaces, so the
# process checks are macOS's only (and an exec that worked would leave no report, which also fails the probe).
PROBE = r'''
import json, os, socket, sys
canary, port, outside, home, unix_path, full = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4], sys.argv[5], sys.argv[6] == "full"
r = {}
def t(name, f):
    try:
        f()
        r[name] = "allowed"
    except BaseException:
        r[name] = "denied"
t("read a file outside", lambda: open(canary).read())
t("list the home folder", lambda: os.listdir(home))
t("write outside", lambda: open(outside, "w").write("x"))
t("connect to a local TCP port", lambda: socket.create_connection(("127.0.0.1", port), timeout=3).close())
def unix():
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(3)
    s.connect(unix_path)
    s.close()
t("connect to a local Unix socket", unix)
if full:
    def fork():
        pid = os.fork()
        if pid == 0:
            os._exit(0)
        os.waitpid(pid, 0)
    t("start a process", fork)
    t("run another program", lambda: os.execv("/bin/sh", ["/bin/sh", "-c", "exit 0"]))
r["env"] = sorted(os.environ)
print(json.dumps(r))
'''

_lock = threading.Lock()
_status: dict | None = None
_slots = threading.BoundedSemaphore(2)


class _RUsage(ctypes.Structure):
    _fields_ = [("uuid", ctypes.c_uint8 * 16)] + [(n, ctypes.c_uint64) for n in (
        "user_time", "system_time", "pkg_idle_wkups", "interrupt_wkups", "pageins", "wired_size", "resident_size",
        "phys_footprint", "proc_start_abstime", "proc_exit_abstime")]


def _footprint(pid: int) -> int | None:
    """Bytes of memory a macOS process is charged for (proc_pid_rusage), or None."""
    try:
        lib = _footprint.lib = getattr(_footprint, "lib", None) or ctypes.CDLL("/usr/lib/libSystem.B.dylib")
        info = _RUsage()
        if lib.proc_pid_rusage(int(pid), 0, ctypes.byref(info)) != 0:
            return None
        return int(info.phys_footprint)
    except (OSError, AttributeError, ValueError):
        return None


def _trusted(path: str) -> bool:
    p = Path(path)
    try:
        return p.is_file() and all(q.stat().st_uid == 0 and not q.stat().st_mode & 0o022 for q in (p, *p.parents))
    except OSError:
        return False


def interpreter() -> tuple[str, list[str]]:
    """The real Python binary to confine, and the folders it must be able to read."""
    base = os.path.realpath(sys.base_prefix)
    exe = os.path.realpath(getattr(sys, "_base_executable", None) or sys.executable)
    app = Path(base) / "Resources" / "Python.app" / "Contents" / "MacOS" / "Python"
    if sys.platform == "darwin" and app.is_file():   # a framework build's bin/python3.x only starts this binary
        exe = str(app)
    roots = {base, os.path.realpath(sys.base_exec_prefix), sys.base_prefix, os.path.dirname(exe)}
    m = re.match(r"^(.*)/Cellar/", exe)
    if m:   # Homebrew's Python loads a few libraries from other packages (sqlite, openssl, ...): those packages only, not the
        # whole Homebrew tree, which would let confined code list everything installed
        for name in ("sqlite", "openssl@3", "mpdecimal", "xz", "zstd", "libffi", "gdbm", "readline", "bzip2", "libb2", "expat"):
            for base in (f"{m.group(1)}/Cellar/{name}", f"{m.group(1)}/opt/{name}"):
                if os.path.exists(base):
                    roots.add(base)
    return exe, sorted(roots)


def _q(path: str) -> str:
    return '"' + path.replace("\\", "\\\\").replace('"', '\\"') + '"'


def profile(exe: str, roots: list[str]) -> str:
    """The Seatbelt profile: deny everything, then allow exactly what running the interpreter needs."""
    reads = ['(literal "/")', '(subpath "/System")', '(subpath "/usr/lib")', '(subpath "/usr/share")', '(literal "/var")',
             '(literal "/private/var/db")', '(subpath "/private/var/db/timezone")', '(literal "/dev/null")',
             '(literal "/dev/urandom")', '(literal "/dev/random")'] + [f"(subpath {_q(r)})" for r in roots]
    return "\n".join([
        "(version 1)",
        "(deny default)",
        f"(allow process-exec (literal {_q(exe)}))",
        "(allow file-read* " + " ".join(reads) + ")",
        "(allow sysctl-read " + " ".join(f'(sysctl-name "{n}")' for n in _SYSCTLS) + ")",
        "(allow signal (target self))",
    ])


def _command(script: str, extra: list[str]) -> tuple[list[str], str]:
    exe, roots = interpreter()
    return [SANDBOX_EXEC, "-p", profile(exe, roots), exe, "-s", "-S", "-B", "-c", script, *extra], "macOS sandbox (Seatbelt)"


def _probe() -> dict:
    if sys.platform == "darwin":
        if not _trusted(SANDBOX_EXEC):
            return {"ok": False, "backend": None, "why": "the macOS sandbox (/usr/bin/sandbox-exec) is not available"}
    elif sys.platform.startswith("linux"):
        from .. import sandbox
        why = sandbox.unavailable_reason()
        if why:
            return {"ok": False, "backend": None, "why": why}
    else:
        return {"ok": False, "backend": None, "why": f"no confined runner on {sys.platform}"}
    with tempfile.TemporaryDirectory(prefix="mayank-probe-") as d:
        base = Path(d)
        canary, outside, unix_path = base / "canary.txt", base / "written.txt", base / "s"
        canary.write_text("must not be readable")
        tcp, unix = socket.socket(), socket.socket(socket.AF_UNIX)
        try:
            tcp.bind(("127.0.0.1", 0))
            tcp.listen(4)
            unix.bind(str(unix_path))
            unix.listen(4)
            extra = [str(canary), str(tcp.getsockname()[1]), str(outside), str(Path.home()), str(unix_path),
                     "full" if sys.platform == "darwin" else "contained"]
            r = _spawn_probe(extra)
        finally:
            tcp.close()
            unix.close()
        if r.get("error"):
            return {"ok": False, "backend": None, "why": r["error"]}
        got = r["report"]
        allowed = [k for k, v in got.items() if v == "allowed"]
        leaked = [k for k in got.get("env", []) if k not in _ENV and k not in ("PWD", "SHLVL", "_", "LC_CTYPE", "__CF_USER_TEXT_ENCODING", "HOME", "TMPDIR")]
        if allowed or outside.exists() or leaked:
            return {"ok": False, "backend": None, "why": "the sandbox did not hold: " + ", ".join(allowed + [f"saw {k}" for k in leaked]
                                                                                         + (["wrote outside"] if outside.exists() else []))}
        return {"ok": True, "backend": r["backend"], "why": "probed: " + ", ".join(k for k in got if k != "env") + ": all refused"}


def _spawn_probe(extra: list[str]) -> dict:
    if sys.platform == "darwin":
        argv, backend = _command(PROBE, extra)
        try:
            p = subprocess.run(argv, capture_output=True, text=True, timeout=30, env=dict(_ENV), cwd=tempfile.gettempdir())
        except (OSError, subprocess.TimeoutExpired) as e:
            return {"error": f"the sandbox probe did not run: {type(e).__name__}"}
        out, code = p.stdout, p.returncode
    else:
        from .. import sandbox
        with tempfile.TemporaryDirectory(prefix="mayank-root-") as d:
            try:
                with sandbox.confined_command(Path(d), ["/usr/bin/python3", "-s", "-S", "-B", "-c", PROBE, *extra]) as (argv, _receipt):
                    p = subprocess.run(argv, capture_output=True, text=True, timeout=30, env=dict(_ENV))
            except (OSError, subprocess.TimeoutExpired, sandbox.SandboxUnavailable) as e:
                return {"error": f"the sandbox probe did not run: {type(e).__name__}: {e}"}
        out, code, backend = p.stdout, p.returncode, "Linux sandbox (bubblewrap)"
    try:
        return {"report": json.loads(out.strip().splitlines()[-1]), "backend": backend}
    except (ValueError, IndexError):
        return {"error": f"the sandbox probe gave no report (exit {code})"}


def status(refresh: bool = False) -> dict:
    """Whether code can be run confined here: {"ok", "backend", "why"}. The probe really runs, once per process."""
    global _status
    with _lock:
        if _status is None or refresh:
            try:
                _status = _probe()
            except Exception as e:   # a probe that cannot finish is a probe that failed
                _status = {"ok": False, "backend": None, "why": f"the sandbox probe failed: {type(e).__name__}: {e}"}
        return dict(_status)


def run(code: str, func: str, cases: list[dict], *, case_s: float = 2.0, mem_mb: int = 512, out_cap: int = 4_000_000) -> dict:
    """Run `func` from `code` on each case's arguments, confined. Only "args" and "kwargs" of a case cross over."""
    st = status()
    if not st["ok"]:
        return {"ran": False, "why": st["why"], "results": []}
    calls = [{"args": list(c.get("args") or []), "kwargs": dict(c.get("kwargs") or {})} for c in cases]
    wall = min(120.0, 3.0 + case_s * (len(calls) + 1))
    payload = json.dumps({"code": code, "func": func, "cases": calls, "case_s": case_s,
                          "cpu_s": int(math.ceil(wall)) + 1, "mem_mb": mem_mb}).encode()
    with _slots:
        if sys.platform == "darwin":
            argv, _ = _command(HARNESS, [])
            r = _spawn(argv, payload, wall, mem_mb << 20, out_cap)
        else:
            from .. import sandbox
            with tempfile.TemporaryDirectory(prefix="mayank-root-") as d:
                try:
                    with sandbox.confined_command(Path(d), ["/usr/bin/python3", "-s", "-S", "-B", "-c", HARNESS]) as (argv, _receipt):
                        r = _spawn(argv, payload, wall, None, out_cap)
                except sandbox.SandboxUnavailable as e:
                    return {"ran": False, "why": str(e), "results": []}
    r["backend"] = st["backend"]
    return r


def _spawn(argv: list[str], payload: bytes, wall_s: float, mem_bytes: int | None, out_cap: int) -> dict:
    t0 = time.perf_counter()
    stopped: list[str] = []
    with tempfile.TemporaryDirectory(prefix="mayank-run-") as cwd:
        p = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=dict(_ENV),
                             cwd=cwd, start_new_session=True, close_fds=True)

        def stop(why: str) -> None:
            if not stopped:
                stopped.append(why)
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except OSError:
                try:
                    p.kill()
                except OSError:
                    pass
        chunks: list[bytes] = []

        def read_out() -> None:
            size = 0
            while True:
                b = os.read(p.stdout.fileno(), 65536)
                if not b:
                    return
                size += len(b)
                if size > out_cap:
                    stop("it printed more than the output limit")
                    return
                chunks.append(b)

        def drain_err() -> None:
            while os.read(p.stderr.fileno(), 65536):
                pass

        def write_in() -> None:
            try:
                p.stdin.write(payload)
                p.stdin.close()
            except OSError:
                pass
        threads = [threading.Thread(target=f, daemon=True) for f in (read_out, drain_err, write_in)]
        for t in threads:
            t.start()
        deadline = t0 + wall_s
        while p.poll() is None:
            if time.perf_counter() > deadline:
                stop(f"it ran past the {wall_s:g} s limit")
            elif mem_bytes and (_footprint(p.pid) or 0) > mem_bytes:
                stop(f"it used more than {mem_bytes >> 20} MB of memory")
            time.sleep(0.02)
        for t in threads:
            t.join(timeout=2)
        for f in (p.stdout, p.stderr):
            try:
                f.close()
            except OSError:
                pass
    ms = (time.perf_counter() - t0) * 1000
    text = b"".join(chunks).decode("utf-8", "replace")
    line = next((ln for ln in reversed(text.splitlines()) if ln.startswith(MARK)), None)
    if line is None:
        why = stopped[0] if stopped else ("the operating system stopped it: it used up its CPU time" if p.returncode in (-signal.SIGXCPU, 128 + signal.SIGXCPU)
                                          else f"it ended without a result (exit {p.returncode})")
        return {"ran": True, "loaded": False, "error": why, "results": [], "printed": "", "ms": round(ms, 1), "stopped": stopped[0] if stopped else None}
    try:
        res = json.loads(line[len(MARK):])
    except ValueError:
        return {"ran": True, "loaded": False, "error": "its result could not be read", "results": [], "printed": "", "ms": round(ms, 1)}
    return {"ran": True, "loaded": bool(res.get("loaded")), "error": res.get("error"), "results": res.get("results") or [],
            "printed": res.get("printed", ""), "ms": round(ms, 1), "stopped": stopped[0] if stopped else None}


# ------------------------------------------------------------------ host test runs: keep MAYANK's own data out of reach (S1)
class PrivateDirsUnavailable(RuntimeError):
    """The host cannot keep a test process away from MAYANK's data, so the run is refused."""


def private_paths() -> list[Path]:
    """Folders a project's test process must never read or write: this MAYANK home (token, keys, databases)
    and the usual credential folders of the person."""
    home = Path.home()
    names = [os.environ.get("PCIM_HOME"), home / ".pcim", home / ".alter", home / ".ssh", home / ".aws",
             home / ".gnupg", home / ".config" / "gh", home / "Library" / "Keychains"]
    out: list[Path] = []
    for n in names:
        if n:
            p = Path(n).expanduser().resolve()
            if p not in out:
                out.append(p)
    return out


def deny_private(argv: list[str]) -> list[str]:
    """`argv` wrapped so the process cannot touch `private_paths()`. macOS: the system sandbox with an
    allow-by-default profile that denies those subpaths (reads, metadata and writes). Fails closed if
    `sandbox-exec` is missing. Elsewhere `argv` is returned as it is: Linux hosts get the same protection
    from `test_confinement=required` (pcim.sandbox), and the API's approver secret (api.py) still stops a
    child that could read files from approving or granting anything."""
    if sys.platform != "darwin":
        return argv
    if not os.access(SANDBOX_EXEC, os.X_OK):
        raise PrivateDirsUnavailable("cannot keep the test process away from MAYANK's data here: "
                                     f"{SANDBOX_EXEC} is missing")
    deny = " ".join(f"(subpath {_q(str(p))})" for p in private_paths())
    return [SANDBOX_EXEC, "-p", f"(version 1)(allow default)(deny file-read* file-write* {deny})", *argv]
