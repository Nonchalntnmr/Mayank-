"""Background runs: `mayank do "..." --background` queues the run and returns at once.

**The queue.** A job is a row of kernel.db's `queue` table. Its instruction and options are sealed with kernel.db's
data key, like a run's; its status is plain, so the queue can be counted without the key. Statuses:
- queued: waiting for the worker;
- running: the worker has it (its run id is recorded when it starts, so `mayank show RUN` follows it live);
- done: the run ended (`outcome` is the run's status: verified, checked, needs a model, ...);
- failed: the run raised, or it was interrupted twice;
- cancelled: cancelled while it was still queued;
- interrupted: it had been authorised to act on the world (`--yes`), and the worker died during it. It is never run
  again by itself, because what it did before it stopped is unknown: `mayank queue retry JOB` runs it again.

**The worker.** One per home, detached from the terminal. Two lanes, on one kernel: jobs that may call a model take
one of three model slots (the policy's `background_parallel`), so model calls stay within the kernel's pool, and the
one predicted shortest goes next (`predicted_ms`; one that has waited AGE_S goes first); jobs that may not take a
local slot at once, so a calculation never waits behind a model. Liveness is an OS file lock (`kernel/queue.lock`),
which the operating system releases when the worker dies, as for ALTER's goals: nothing is guessed from timestamps.
When the queue is empty the worker waits a minute (LINGER_S) for more, then exits. A job recorded as running while no
worker holds the lock was interrupted (a crash, a reboot, a killed process). The next worker puts it back in the
queue, once; a second interruption fails it.

**Starting it.** Queueing a job starts the worker if none is running, and so does every `mayank` command while jobs
wait, so a queue a reboot interrupted carries on the next time `mayank` is used (`mayank queue resume` does only that).
Nothing starts it at login.

**When a job ends.** On macOS a notification says the outcome and the job's id, and nothing of the instruction or
the answer (a notification can show on a locked screen). `MAYANK_NOTIFY=0` turns it off. `kernel/queue.log` gets one
line per job: ids, statuses and times, never text. The worker's stderr (a traceback, a library's warning) goes to
`kernel/queue.crash`, owner-only.

**Erasing the person** these runs belong to kills the worker first (`stop_worker`), so the run it is in does not
finish: nothing of theirs is acted on, sent or written afterwards.

**Limits.** A worker killed after a run ended but before its job was marked done runs that job again (`--yes` jobs
excepted, as above). A run in progress cannot be stopped partway, as a model call in flight cannot (docs/MAYANK_KERNEL.md):
cancel stops queued jobs. `--no-alter` is not queued: the worker opens kernel.db as `mayank` does by default, with one
key. `--goal` is not queued here: ALTER's goals already run in the background (`alter goal`).
"""
from __future__ import annotations

import contextlib
import fcntl
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

MAX_ATTEMPTS = 2   # an interrupted job is put back once; interrupted again, it fails
ACTIVE = ("queued", "running")
COLUMNS = "id, t, status, attempts, run, started, finished, outcome, body"


def kernel_dir(home: Path) -> Path:
    return Path(home) / "kernel"


def _owner_only(path: Path):
    """`path` opened to append, owner-only (0600) even if it was made otherwise."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    os.fchmod(fd, 0o600)
    return os.fdopen(fd, "a")


# ------------------------------------------------------------------ the queue, in kernel.db
def _exec(store, sql: str, args: tuple = ()) -> int:
    """A write through the store's lock (the scheduler's threads share its connection); how many rows it changed."""
    with store.lock:
        return store.db.execute(sql, args).rowcount


def enqueue(store, text: str, *, mode: str = "do", cloud: bool = False, files: str | None = None, yes: bool = False,
            check: bool = False, workers: int | None = None) -> str:
    if mode not in ("do", "think"):
        raise ValueError(f"only do and think are queued, not {mode}")
    job = "job_" + uuid.uuid4().hex[:12]
    body = {"text": text, "mode": mode, "cloud": bool(cloud), "files": str(Path(files).resolve()) if files else None,
            "yes": bool(yes), "check": bool(check), "workers": workers}
    store.x(f"INSERT INTO queue ({COLUMNS}) VALUES (?,?,?,?,?,?,?,?,?)",
            (job, time.time(), "queued", 0, None, None, None, None, store.seal(body, f"queue:{job}")))
    return job


def _row(store, r: tuple) -> dict:
    from cryptography.exceptions import InvalidTag
    out = dict(zip(("id", "t", "status", "attempts", "run", "started", "finished", "outcome"), r[:8]))
    try:
        out.update(store.open(r[8], f"queue:{r[0]}") or {})
    except (InvalidTag, ValueError, TypeError):
        out["unreadable"] = True   # a damaged job is named, never fatal; the worker fails it rather than guess
    return out


def jobs(store, limit: int = 20) -> list[dict]:
    return [_row(store, r) for r in store.x(f"SELECT {COLUMNS} FROM queue ORDER BY t DESC LIMIT ?", (limit,))]


def job(store, jid: str) -> dict | None:
    rows = store.x(f"SELECT {COLUMNS} FROM queue WHERE id=?", (jid,))
    return _row(store, rows[0]) if rows else None


def ahead(store, jid: str) -> int:
    """How many jobs will run before this one."""
    r = store.x("SELECT COUNT(*) FROM queue WHERE status IN ('queued','running') AND t < (SELECT t FROM queue WHERE id=?)", (jid,))
    return int(r[0][0])


def counts(store) -> dict[str, int]:
    return {s: n for s, n in store.x("SELECT status, COUNT(*) FROM queue GROUP BY status")}


def cancel(store, jid: str) -> str:
    """Cancel a job. A queued one never runs. A running one is marked `cancelling`: its worker stops it before its next
    step (no agent and no model call that has not begun), and it ends `cancelled`; a model call already under way
    finishes first, since a thread cannot be stopped."""
    n = _exec(store, "UPDATE queue SET status='cancelled', finished=? WHERE id=? AND status IN ('queued','interrupted')",
              (time.time(), jid))
    if n:
        return "cancelled"
    if _exec(store, "UPDATE queue SET status='cancelling' WHERE id=? AND status='running'", (jid,)):
        return "cancelling: it stops before its next step (a model call already under way finishes first)"
    j = job(store, jid)
    if j is None:
        return "no such job"
    return f"already {j['status']}"


def retry(store, jid: str) -> str:
    """Queue again a job that was interrupted or failed. Its attempts start over: the person asked for it."""
    n = _exec(store, "UPDATE queue SET status='queued', attempts=0, outcome=NULL, finished=NULL, t=? "
              "WHERE id=? AND status IN ('interrupted','failed')", (time.time(), jid))
    if n:
        return "queued"
    j = job(store, jid)
    return "no such job" if j is None else f"not retried: it is {j['status']}"


def recover(store) -> list[tuple[str, str]]:
    """Under the worker's lock: every job still recorded as running was interrupted, since no other worker can hold it.
    Put back once; failed the second time; and one that was authorised to act on the world waits for the person,
    since what it did before it stopped is unknown. Its run, if it began, is marked interrupted."""
    out = []
    for r in store.x(f"SELECT {COLUMNS} FROM queue WHERE status='cancelling'"):   # its worker died while stopping it
        _exec(store, "UPDATE queue SET status='cancelled', finished=? WHERE id=? AND status='cancelling'", (time.time(), r[0]))
        if r[4]:
            _exec(store, "UPDATE runs SET status='cancelled' WHERE id=? AND status='running'", (r[4],))
        out.append((r[0], "cancelled"))
    for r in store.x(f"SELECT {COLUMNS} FROM queue WHERE status='running'"):
        j = _row(store, r)
        if j.get("yes") or j.get("unreadable"):
            new, outcome = "interrupted", "it may have acted before it stopped, so it runs again only when you say"
        elif (j["attempts"] or 0) >= MAX_ATTEMPTS:
            new, outcome = "failed", f"interrupted {j['attempts']} times"
        else:
            new, outcome = "queued", None
        _exec(store, "UPDATE queue SET status=?, outcome=?, finished=? WHERE id=? AND status='running'",
              (new, outcome, None if new == "queued" else time.time(), j["id"]))
        if j["run"]:
            _exec(store, "UPDATE runs SET status='interrupted' WHERE id=? AND status='running'", (j["run"],))
        out.append((j["id"], new))
    return out


def lane(j: dict) -> str:
    """Which slots a job waits for. "model": it may call a model, so it counts against the model slots. "local": it
    may not, so it takes milliseconds of this computer and never waits behind a model."""
    return "model" if j.get("cloud") and not j.get("unreadable") else "local"


AGE_S = 120.0   # a model job that has waited this long goes next, however long it is predicted to take


def predicted_ms(store, j: dict, memo: dict | None = None) -> float:
    """How long the kernel expects this job's run to take, before running it: the median time of its past runs of
    the same kind (read from the words by the Intent agent's own classifier, in microseconds) that used a model, or
    any of that kind, or a prior by kind. Only an order: nothing is promised from it."""
    from .agents import classify_scores
    sc = classify_scores(j.get("text") or "")
    cls = max(sc, key=sc.get) if sc else "chat"
    memo = {} if memo is None else memo
    if cls not in memo:
        def median(rows):
            ms = sorted(r[0] for r in rows if r[0] is not None)
            return ms[len(ms) // 2] if ms else None
        recent = "SELECT ms FROM runs WHERE cls=? AND mode='do' AND status NOT IN ('running','interrupted','failed') {} ORDER BY t DESC LIMIT 50"
        memo[cls] = (median(store.x(recent.format("AND cost > 0"), (cls,))) or median(store.x(recent.format(""), (cls,)))
                     or PRIOR_MS.get(cls, 4000.0))
    return float(memo[cls])


PRIOR_MS = {"math": 2500.0, "data": 3000.0, "finance": 2500.0, "science": 2500.0, "schedule": 3000.0, "chat": 3000.0,
            "recall": 2000.0, "whatif": 3000.0, "research": 8000.0, "write": 9000.0, "plan": 9000.0, "code": 12000.0}


def _shortest_first(store, jobs: list[dict]) -> dict:
    """Among model jobs: one that has waited AGE_S goes first, oldest first; otherwise the one predicted shortest
    (shortest-expected-first lowers the average wait without making any job longer), oldest on a tie."""
    now, memo = time.time(), {}
    old = [j for j in jobs if now - j["t"] >= AGE_S]
    if old:
        return min(old, key=lambda j: j["t"])
    return min(jobs, key=lambda j: (predicted_ms(store, j, memo), j["t"]))


def _claim(store, want: str | None = None, pick=None) -> dict | None:
    """A queued job, now running, with the id its run will have: the oldest, or of one lane (`want`) chosen by
    `pick`. Cancelled in between, it takes another."""
    while True:
        rows = store.x(f"SELECT {COLUMNS} FROM queue WHERE status='queued' ORDER BY t")
        js = [_row(store, r) for r in rows]
        if want is not None:
            js = [j for j in js if lane(j) == want]
        if not js:
            return None
        chosen = pick(js) if pick else js[0]
        rid = "run_" + uuid.uuid4().hex[:12]
        n = _exec(store, "UPDATE queue SET status='running', attempts=attempts+1, started=?, run=? WHERE id=? AND status='queued'",
                  (time.time(), rid, chosen["id"]))
        if n:
            return job(store, chosen["id"])


def _end(store, jid: str, status: str, outcome: str) -> bool:
    return bool(_exec(store, "UPDATE queue SET status=?, outcome=?, finished=? WHERE id=? AND status IN ('running','cancelling')",
                      (status, outcome, time.time(), jid)))


# ------------------------------------------------------------------ without the key: counting, for starting a worker
def pending(home: Path) -> int:
    """Jobs waiting or recorded as running, read without opening anything sealed. 0 when there is no queue yet."""
    db = kernel_dir(home) / "kernel.db"
    if not db.exists():
        return 0
    try:
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=2)
        try:
            return int(con.execute("SELECT COUNT(*) FROM queue WHERE status IN ('queued','running','cancelling')").fetchone()[0])
        finally:
            con.close()
    except sqlite3.Error:   # no queue table yet (a kernel.db older than this), or a busy moment: nothing to start
        return 0


# ------------------------------------------------------------------ liveness: an OS lock, released when its holder dies
def _lock_path(home: Path) -> Path:
    d = kernel_dir(home)
    d.mkdir(parents=True, exist_ok=True)
    return d / "queue.lock"


@contextlib.contextmanager
def worker_lock(home: Path):
    """Held for as long as a worker works. Yields False, holding nothing, when another worker has it.

    It keeps trying for a second: `is_live` holds the lock shared for a moment, and a worker starting in that moment
    must not take it for another worker and leave the queue waiting."""
    fd = os.open(_lock_path(home), os.O_RDWR | os.O_CREAT, 0o600)
    with os.fdopen(fd, "r+") as f:
        deadline = time.monotonic() + 1.0
        while True:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    yield False
                    return
                time.sleep(0.05)
        f.seek(0)
        f.truncate()
        f.write(str(os.getpid()))
        f.flush()
        try:
            yield True
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def is_live(home: Path) -> bool:
    path = kernel_dir(home) / "queue.lock"
    if not path.exists():
        return False
    with open(path) as f:
        try:
            fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        fcntl.flock(f, fcntl.LOCK_UN)
        return False


def stop_worker(home: Path, wait_s: float = 3.0) -> bool:
    """Kill the worker at once (erasing the person whose runs these are): the run it is in does not finish, so nothing
    of theirs is acted on, sent to a model, written or told afterwards. Only a process that holds the lock and is this
    module's worker is killed. True if one was."""
    import signal
    path = kernel_dir(home) / "queue.lock"
    if not is_live(home):
        return False
    try:
        pid = int(path.read_text().strip() or 0)
        # -ww: without it Linux's ps cuts the line at 80 columns when it is not writing to a terminal, and a long path
        # to Python would hide the module name, so erase would leave the worker running
        cmd = subprocess.run(["ps", "-ww", "-o", "command=", "-p", str(pid)], capture_output=True, text=True, timeout=5).stdout
    except (OSError, ValueError, subprocess.SubprocessError):
        return False
    if pid <= 0 or pid == os.getpid() or "pcim.kernel.queue" not in cmd:
        return False
    with contextlib.suppress(ProcessLookupError):
        os.kill(pid, signal.SIGKILL)
    deadline = time.monotonic() + wait_s
    while is_live(home) and time.monotonic() < deadline:
        time.sleep(0.05)
    return not is_live(home)


def shown_status(j: dict, live: bool) -> str:
    if j["status"] == "running" and not live:
        return "interrupted (it resumes when the worker next starts)"
    if j["status"] in ("done", "failed", "interrupted") and j.get("outcome"):
        return f"{j['status']}: {j['outcome']}"
    return j["status"]


def spawn(home: Path) -> int:
    """A detached worker. `-P` and a working directory of its own (kernel/): `python -m` would otherwise import a file
    from wherever `mayank` was typed that is named like a module it uses."""
    d = kernel_dir(home)
    d.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, PCIM_HOME=str(Path(home).resolve()))
    here = str(Path(__file__).resolve().parents[2])   # the code that queued the job runs it, wherever `mayank` was typed
    env["PYTHONPATH"] = os.pathsep.join([here, *[str(Path(x).resolve()) for x in env.get("PYTHONPATH", "").split(os.pathsep) if x]])
    with _owner_only(d / "queue.log") as log, _owner_only(d / "queue.crash") as crash:
        p = subprocess.Popen([sys.executable, "-P", "-m", "pcim.kernel.queue", "work", "--log-fd", str(log.fileno())],
                             cwd=str(d), stdout=crash, stderr=crash, stdin=subprocess.DEVNULL, pass_fds=(log.fileno(),),
                             start_new_session=True, env=env)
    return p.pid


def ensure_worker(home: Path) -> int | None:
    """Start a worker if jobs wait and none is running. Two callers at once may both start one: the second finds the
    lock taken and exits."""
    if pending(home) and not is_live(home):
        return spawn(home)
    return None


# ------------------------------------------------------------------ telling the person
NOTIFY_SCRIPT = "on run argv\ndisplay notification (item 2 of argv) with title (item 1 of argv)\nend run"


def notify(title: str, text: str) -> bool:
    """A macOS notification. The words go to osascript as arguments, never into the script's source, so nothing in
    them is run. Off with MAYANK_NOTIFY=0, and anywhere osascript is not."""
    if os.environ.get("MAYANK_NOTIFY", "1") == "0" or sys.platform != "darwin" or not shutil.which("osascript"):
        return False
    try:
        return subprocess.run(["osascript", "-e", NOTIFY_SCRIPT, title, text], capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


# ------------------------------------------------------------------ the worker
def _same_file(path: Path, ino: int) -> bool:
    """kernel.db is still the file this worker opened. Erasing the person deletes it; a new one is someone else's."""
    try:
        return path.stat().st_ino == ino
    except OSError:
        return False


def _run_job(k, j: dict, stop=None) -> tuple[str, str]:
    """One job's run, on a thread of the worker's pool: its status and outcome. A raising run fails alone, its run
    marked failed, its traceback on stderr (queue.crash)."""
    if j.get("unreadable"):
        return "failed", "unreadable: its record does not open with this key"
    try:
        r = k.run(j["text"], mode=j["mode"], allow_models=j["cloud"], authorized=j["yes"],
                  files_root=Path(j["files"]) if j["files"] else None, workers=j["workers"], check=j["check"], run_id=j["run"],
                  stop=stop)
        if r["status"] == "failed":   # not "done": it can be queued again with `mayank queue retry`
            return "failed", "no model answered" if r.get("no_model") else "failed"
        return ("cancelled" if r["status"] == "cancelled" else "done"), r["status"]
    except Exception as e:
        import traceback
        traceback.print_exc()
        _exec(k.store, "UPDATE runs SET status='failed' WHERE id=? AND status='running'", (j["run"],))
        return "failed", type(e).__name__


LOCAL_SLOTS = max(2, min(8, (os.cpu_count() or 4) // 2))   # local runs are CPU only, milliseconds each
LINGER_S = 60.0   # the detached worker waits this long for more work before it exits


def work(home: Path, *, open_kernel=None, tell=notify, log=None, parallel: int | None = None,
         local: int | None = None, linger: float = 0.0) -> int:
    """Run queued jobs until there are none, under the lock; 0 jobs if another worker holds it. Returns how many ran.

    Two lanes, on one kernel:
    - **model**: jobs that may call a model, up to `parallel` side by side (the policy's `background_parallel`, 3),
      so model calls stay within the kernel's pool. The one predicted shortest goes next (`_shortest_first`), and one
      that has waited AGE_S goes before it.
    - **local**: jobs that may not, oldest first, up to `local` at once. A calculation never waits behind a model.

    A finished job's notification is sent beside the queue, never in its way. When the queue is empty the worker
    waits `linger` seconds for more (the detached worker: LINGER_S) before it lets go, so jobs given one after another
    start at once instead of each waiting for a new worker. Once kernel.db is no longer the file it opened (the person
    was erased), nothing more is started, written or told.

    After letting go of the lock it looks once more: a job queued just as it finished found the lock still held and
    started no worker, so this one takes it."""
    from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait

    from .runtime import Kernel
    home = Path(home)
    open_kernel = open_kernel or (lambda: Kernel.open(home))
    ran = 0
    while True:
        with worker_lock(home) as held:
            if not held:
                return ran
            k = open_kernel()   # one kernel, opened before any job: the key that sealed the jobs opens them
            slots = {"model": max(1, int(parallel or k.policy.get("background_parallel", 3))), "local": max(1, int(local or LOCAL_SLOTS))}
            db = Path(k.store.path)
            ino = db.stat().st_ino
            for jid, new in recover(k.store):
                _log(log, job=jid, status=new, note="interrupted before")
            running: dict = {}
            stops: dict[str, threading.Event] = {}

            def shortest(js):
                return _shortest_first(k.store, js)
            with ThreadPoolExecutor(slots["model"] + slots["local"], thread_name_prefix="mayank-job") as pool, \
                    ThreadPoolExecutor(1, thread_name_prefix="mayank-notify") as notices:
                idle_since = None
                while True:
                    for ln in ("local", "model"):
                        while sum(1 for x in running.values() if lane(x) == ln) < slots[ln] and _same_file(db, ino):
                            j = _claim(k.store, ln, shortest if ln == "model" else None)
                            if j is None:
                                break
                            ran += 1
                            _log(log, job=j["id"], run=j["run"], status="running", attempt=j["attempts"], lane=ln)
                            stops[j["id"]] = threading.Event()
                            running[pool.submit(_run_job, k, j, stops[j["id"]])] = j
                    if not running:
                        if not _same_file(db, ino):
                            break
                        idle_since = idle_since or time.monotonic()
                        if time.monotonic() - idle_since >= linger:
                            break
                        time.sleep(0.1)   # waiting for more: a count of kernel.db's queue, nothing opened
                        continue
                    idle_since = None
                    done, _ = wait(running, timeout=0.25, return_when=FIRST_COMPLETED)   # timed: a new job may arrive meanwhile
                    for (jid,) in k.store.x("SELECT id FROM queue WHERE status='cancelling'"):   # asked to stop: at its next step
                        if jid in stops:
                            stops[jid].set()
                    for f in done:
                        j = running.pop(f)
                        stops.pop(j["id"], None)
                        status, outcome = f.result()
                        if not _same_file(db, ino):
                            continue   # erased while it ran: nothing more is written, and no one is told
                        _end(k.store, j["id"], status, outcome)
                        _log(log, job=j["id"], run=j["run"], status=status, outcome=outcome)
                        notices.submit(tell, "MAYANK", f"{outcome} · {j['id']} · mayank queue show {j['id']}")
        if not pending(home):
            return ran


def _log(log, **line) -> None:
    if log is not None:
        print(json.dumps({**line, "at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}), file=log, flush=True)


def _main(argv: list[str] | None = None) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="python -m pcim.kernel.queue")
    ap.add_argument("cmd", choices=["work"])
    ap.add_argument("--log-fd", type=int, default=None, help="the status lines go here, and nothing else does")
    a = ap.parse_args(argv)
    log = os.fdopen(a.log_fd, "a", encoding="utf-8") if a.log_fd is not None else sys.stdout
    home = Path(os.environ.get("PCIM_HOME", Path.home() / ".pcim")).expanduser()
    try:
        try:
            linger = max(0.0, float(os.environ.get("MAYANK_LINGER_S", LINGER_S)))   # 0: exit as soon as the queue is empty
        except ValueError:
            linger = LINGER_S
        work(home, log=log, linger=linger)
    except Exception as e:
        import traceback
        traceback.print_exc()
        _log(log, status="crashed", error=type(e).__name__)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
