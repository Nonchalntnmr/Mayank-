"""`mayank`: MAYANK from the terminal.

  mayank                       enter MAYANK: your records as a living nucleus, one line to ask in, answers as
                               structured objects whose claims are checked against your records (--lite: no motion)
  mayank cockpit               the same session in the spatial view (the page, full-resolution particles), signed in
  mayank session [--json]      what the session log holds now · mayank session forget deletes it
  mayank start                 start ALTER's server for the dashboard (127.0.0.1:8765), if it is not running
  mayank status                this computer, ALTER's identity and models, and what the kernel has learned
  mayank agents                the twenty agents: what each does, needs, gives, may do, and how it has done
  mayank think "..."           read, plan, simulate, critique and choose, without executing anything
  mayank do "..."              the whole run; local only unless --cloud; ALTER does code work only with --goal;
                               asked for a function, a model writes it and a different model writes tests from the
                               request alone; the code runs against them confined (no files, network or processes)
  mayank simulate "..."        the plans' Monte Carlo, and a what-if on your beliefs when the text is one
  mayank learn                 refit the kernel's policy on held-out outcomes; --rollback N, --policies
  mayank benchmark             the evaluation suite (1,000+ scenarios); --live N adds model runs
  mayank runs | show RUN       past runs, and every event of one: each decision can be inspected
  mayank timings               each plan's time (p50, p95, p99) and model calls per verified answer, from your runs
  mayank do "..." --background queue it and return at once; a worker runs it, and a notification says how it ended
  mayank queue                 background jobs; show JOB, cancel JOB, retry JOB, resume (start the worker)
  mayank dashboard             open MAYANK, signed in
  mayank stop                  stop the server `mayank start` started
"""
from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

PORT = 8765


def credit() -> str:
    try:
        from importlib.metadata import metadata
        return metadata("contextual-intelligence").get("Author") or "the ALTER authors"
    except Exception:
        return "the ALTER authors"


def home() -> Path:
    return Path(os.environ.get("PCIM_HOME", Path.home() / ".pcim")).expanduser()


def _kernel(args):
    from .runtime import Kernel
    return Kernel.open(home(), use_alter=not getattr(args, "no_alter", False))


def _up(port: int) -> bool:
    import urllib.request   # here, not at the top: most commands never ask
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=1.5) as r:
            return r.status < 500
    except Exception:
        return False


def hardware() -> dict:
    out = {}
    try:
        from ..mesh import _accelerator, _memory_bytes
        mem = _memory_bytes()
        out["memory_gb"] = round(mem / 2 ** 30, 1) if mem else None
        out["accelerator"] = _accelerator()
    except Exception:
        pass
    try:
        out["chip"] = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True, timeout=3).stdout.strip() or None
        out["cores"] = int(subprocess.run(["sysctl", "-n", "hw.ncpu"], capture_output=True, text=True, timeout=3).stdout.strip() or 0) or os.cpu_count()
    except Exception:
        out["cores"] = os.cpu_count()
    import shutil
    out["local_runtimes"] = {t: bool(shutil.which(t)) for t in ("ollama", "mlx_lm.generate", "llama-server", "lms")}
    gb = out.get("memory_gb") or 0
    out["fits"] = ("a 3B-8B model at 4-bit" if gb >= 12 else "a 1B-3B model at 4-bit" if gb >= 6 else "no local language model")
    return out


def cmd_start(args) -> int:
    if _up(args.port):
        print(f"ALTER's server is already running: http://127.0.0.1:{args.port}/mayank  (mayank dashboard opens it signed in)")
        return 0
    k = home() / "kernel"
    k.mkdir(parents=True, exist_ok=True)
    log = open(k / "serve.log", "ab")
    exe = Path(sys.executable).with_name("pcim")
    cmd = [str(exe) if exe.exists() else "pcim", "serve", "--host", "127.0.0.1", "--port", str(args.port)]
    p = subprocess.Popen(cmd, stdout=log, stderr=log, stdin=subprocess.DEVNULL, start_new_session=True)
    (k / "serve.pid").write_text(str(p.pid))
    for _ in range(80):
        if _up(args.port):
            print(f"started (pid {p.pid}): http://127.0.0.1:{args.port}/mayank  · mayank dashboard opens it signed in · mayank stop stops it")
            return 0
        if p.poll() is not None:
            break
        time.sleep(0.25)
    print(f"the server did not come up; see {k / 'serve.log'}", file=sys.stderr)
    return 1


def cmd_stop(args) -> int:
    pid_file = home() / "kernel" / "serve.pid"
    if not pid_file.exists():
        print("nothing to stop: `mayank start` did not start a server" + (" (one is running; it was started another way)" if _up(args.port) else ""))
        return 0
    pid = int(pid_file.read_text().strip() or 0)
    try:
        cmdline = subprocess.run(["ps", "-o", "command=", "-p", str(pid)], capture_output=True, text=True).stdout
        if "pcim" in cmdline and "serve" in cmdline:
            os.kill(pid, signal.SIGTERM)
            print(f"stopped the server (pid {pid})")
        else:
            print(f"pid {pid} is no longer ALTER's server; nothing stopped")
    except ProcessLookupError:
        print("it had already stopped")
    pid_file.unlink(missing_ok=True)
    return 0


def cmd_status(args) -> int:
    from . import decide
    k = _kernel(args)
    hw = hardware()
    print(f"MAYANK · created by {credit()}")
    print(f"  computer   {hw.get('chip') or '?'} · {hw.get('cores')} cores · {hw.get('memory_gb')} GB · {hw.get('accelerator') or '?'}")
    rt = [t for t, ok in hw["local_runtimes"].items() if ok]
    print(f"  local LLM  {', '.join(rt) if rt else 'none installed'} (fits {hw['fits']})")
    print(f"  ALTER      {'identity ' + k.uid if k.uid else 'no identity (alter setup): the kernel runs without memory or models'}")
    arms = k.models.arms() if k.models else []
    print(f"  models     {', '.join(arms) if arms else 'none'} · used only with --cloud, through ALTER's consent and egress rules")
    print(f"  server     {'running: http://127.0.0.1:%d/mayank' % args.port if _up(args.port) else 'not running (mayank start)'}")
    from . import confine
    sb = confine.status()
    print(f"  sandbox    {sb['backend'] + ' · ' + sb['why'] if sb['ok'] else 'none: ' + sb['why'] + ' (code is written but not run)'}")
    rows = k.store.x("SELECT status, COUNT(*), AVG(ms), AVG(agents) FROM runs GROUP BY status ORDER BY 2 DESC")
    total = sum(r[1] for r in rows)
    print(f"  runs       {total}" + ("".join(f" · {r[0]} {r[1]}" for r in rows) if rows else ""))
    if rows:
        print(f"             mean agents per run {sum(r[1] * (r[3] or 0) for r in rows) / total:.1f} · mean time {sum(r[1] * (r[2] or 0) for r in rows) / total:.0f} ms")
    pairs = k.store.forecasts()
    b = decide.brier(pairs)
    print(f"  forecasts  {len(pairs)} scored" + (f" · Brier {b:.4f} (0 is perfect; always saying 50% scores 0.25)" if b is not None else ""))
    from . import timings
    t = timings.plan_timings(k.store)
    for i, line in enumerate(timings.lines(t)[:6]):
        print(f"  {'by plan' if i == 0 else '':10} {line}")
    if len(t["plans"]) > 6:
        print(f"             and {len(t['plans']) - 6} more: mayank timings")
    from . import queue
    q = queue.counts(k.store)
    if q:
        print(f"  background {q.get('queued', 0)} queued · {q.get('running', 0)} running · {q.get('done', 0)} done"
              + (f" · {q['failed']} failed" if q.get("failed") else "") + (f" · {q['interrupted']} waiting for you (mayank queue)" if q.get("interrupted") else "")
              + f" · worker {'running' if queue.is_live(home()) else 'not running'}")
    v, _ = k.store.policy()
    print(f"  policy     version {v or 'default'}" + (f" of {len(k.store.policies())}" if v else ""))
    for a in k.store.arms()[:8]:
        print(f"  model arm  {a['ctx']:9} {a['arm']:22} success {a['p_mean']:.0%} over {a['n']} · median {a['ms_median'] or 0:.0f} ms")
    return 0


def cmd_agents(args) -> int:
    from .agents import all_agents
    k = _kernel(args)
    print(f"MAYANK · twenty agents · created by {credit()}\n")
    group = None
    for a in sorted(all_agents().values(), key=lambda a: a.spec.number):
        s = a.spec
        if s.group != group:
            group = s.group
            print(group.upper())
        n, mean, sd = k.store.duration(s.name)
        stats = f"{n} runs, median {2.718281828 ** mean:.1f} ms" if n else "not run yet"
        flags = ", ".join(x for x in (("core" if s.core else ""), ("can use a model" if s.uses_model or "call_model" in s.permissions else ""),
                                      ("may: " + ", ".join(sorted(s.permissions)) if s.permissions else "")) if x)
        print(f"  {s.number:02d} {s.name:13} {stats:28} {flags}")
        if args.verbose:
            print(f"     {s.does}\n     needs {', '.join(s.needs)}{' (+ ' + ', '.join(s.optional) + ')' if s.optional else ''} -> gives {', '.join(s.gives)}"
                  f" · {s.budget.seconds:g} s, {s.budget.model_calls} model call(s), ${s.budget.usd:g}, {s.budget.retries} retry")
    return 0


def _run(args, mode: str) -> dict:
    k = _kernel(args)
    here = None
    if getattr(args, "goal", False) and k.ci is not None:
        from ..terminal import _here
        here = _here(k.ci, k.uid, Path.cwd())
    return k.run(args.text, mode=mode, allow_models=getattr(args, "cloud", False), allow_goals=getattr(args, "goal", False),
                 authorized=getattr(args, "yes", False), files_root=getattr(args, "files", None), here=here,
                 workers=getattr(args, "workers", None), check=getattr(args, "check", False))


def _queue(args, mode: str) -> int:
    """`--background`: the run goes in kernel.db's queue and a worker runs it (kernel/queue.py)."""
    from . import queue
    if getattr(args, "goal", False):
        print("not queued: --goal work already runs in the background as an ALTER goal (alter goal)", file=sys.stderr)
        return 2
    if getattr(args, "no_alter", False):
        print("not queued: --no-alter runs only in the foreground", file=sys.stderr)
        return 2
    from .core import open_store
    store = open_store(home())   # the key and kernel.db only: queueing needs neither ALTER nor the twenty agents
    jid = queue.enqueue(store, args.text, mode=mode, cloud=getattr(args, "cloud", False), files=getattr(args, "files", None),
                        yes=getattr(args, "yes", False), check=getattr(args, "check", False), workers=getattr(args, "workers", None))
    n = queue.ahead(store, jid)
    queue.ensure_worker(home())
    if args.json:
        print(json.dumps({"job": jid, "status": "queued", "ahead": n}))
        return 0
    print(f"queued {jid}" + (f" ({n} ahead of it)" if n else "") + ". It runs in the background; "
          f"a notification says how it ended.\n  where it is: mayank queue · its result: mayank queue show {jid}")
    return 0


def cmd_queue(args) -> int:
    from . import queue
    from ..textsafe import terminal_safe
    k = _kernel(args)
    live = queue.is_live(home())
    if args.action == "resume":
        pid = queue.ensure_worker(home())
        print(f"started the worker (pid {pid})" if pid else "the worker is already running" if live else "nothing is waiting")
        return 0
    if args.action in ("show", "cancel", "retry") and not args.job:
        print(f"mayank queue {args.action} JOB", file=sys.stderr)
        return 2
    if args.action == "cancel":
        print(f"{args.job}: {queue.cancel(k.store, args.job)}")
        return 0
    if args.action == "retry":
        said = queue.retry(k.store, args.job)
        if said == "queued":
            queue.ensure_worker(home())
        print(f"{args.job}: {said}")
        return 0
    if args.action == "show":
        j = queue.job(k.store, args.job)
        if j is None:
            print(f"no job {args.job}", file=sys.stderr)
            return 1
        print(f"{j['id']} · {queue.shown_status(j, live)} · attempt {j['attempts']}\n  {terminal_safe(j.get('text') or '(unreadable)')}")
        r = k.store.run(j["run"]) if j["run"] else None
        if r is not None:
            print(f"\n{terminal_safe(r.get('answer') or '(no answer yet)')}\n\n{r['status']} · {r['cls']} · plan {r.get('plan')} · "
                  f"{r['agents'] or 0} agents · {r['ms'] or 0:.0f} ms\n  inspect: mayank show {r['id']}")
        return 0
    rows = queue.jobs(k.store, args.n)
    print(f"worker {'running' if live else 'not running'}" + ("" if rows else " · no background jobs: mayank do \"...\" --background"))
    for j in rows:
        print(f"{j['id']}  {time.strftime('%m-%d %H:%M', time.localtime(j['t']))}  {queue.shown_status(j, live)[:48]:48}  "
              f"{terminal_safe((j.get('text') or '(unreadable)')[:50])}")
    return 0


def _show_reading(s: dict) -> None:
    it, amb, obj, con = s["intent"], s["ambiguity"], s["objective"], s["constraints"]
    print(f"reading    {it['cls']} (p {max(it['probs'].values()):.2f}) · answer as {it['form']}")
    print(f"objective  {obj['goal']}")
    if con["hard"] or con["conflicts"]:
        print(f"constraints {'; '.join(con['hard']) or 'none'}" + (f" · CONFLICT: {'; '.join(con['conflicts'])}" if con["conflicts"] else ""))
    print(f"ambiguity  entropy {amb['entropy']:.2f} · value of asking {amb['voi']:.3f} vs cost {amb['ask_cost']:.2f} -> {'ask' if amb['clarify'] else 'act'}")


def cmd_think(args) -> int:
    if args.background:
        return _queue(args, "think")
    r = _run(args, "think")
    s = r["state"]
    if args.json:
        print(json.dumps({k: v for k, v in r.items() if k != "state"}, default=str, indent=1))
        return 0
    _show_reading(s)
    print(f"coalition  {len(r['coalition']) + 3} agents: Security, Intent, Memory, " + ", ".join(r["coalition"]))
    sim, pred = s.get("simulation", {}), (s.get("prediction") or {}).get("p", {})
    rej = (s.get("route") or {}).get("rejected", {})
    for p in s.get("plans", []):
        m = sim.get(p["name"], {})
        line = f"  plan {p['name']:8} p {pred.get(p['name'], m.get('p', 0)):.2f}"
        if m:
            line += f" · {m['ms_p50']:.0f} ms (p95 {m['ms_p95']:.0f}) · ${m['cost']:.4f} · EU {m['eu']:+.3f}±{m['eu_se']:.3f}"
        print(line + (f"  [rejected: {rej[p['name']]}]" if p["name"] in rej else ""))
    route = s.get("route") or {}
    if route:
        print(f"choice     {route['plan']}" + (f" with {route['arm']}" if route.get("arm") else "") + f" (EU {route['eu']:+.3f}; front: {', '.join(route['front'])})")
    for i in (s.get("critique") or {}).get("issues", []):
        print(f"critic     {i}")
    print(f"nothing was executed · {r['ms']:.0f} ms · run {r['run']}")
    return 0


def cmd_do(args) -> int:
    if args.background:
        return _queue(args, "do")
    r = _run(args, "do")
    if args.json:
        print(json.dumps({k: v for k, v in r.items() if k != "state"}, default=str, indent=1))
        return 0 if r["verified"] else 1
    from ..textsafe import terminal_safe
    print(terminal_safe(r["answer"] or "(no answer)"))   # a model's answer may carry escape sequences (a clipboard write, say)
    print(f"\n{r['status']} · {r['cls']} · plan {r['plan']}" + (f" ({r['arm']})" if r.get("arm") else "")
          + f" · {len(r['ran'])} agents · {r['ms']:.0f} ms" + (f" · ${r['cost']:.4f}" if r["cost"] else ""))
    for c in r["checks"]:
        print(f"  {'ok ' if c['ok'] else 'NO '} {c['name']}: {c['how']}")
    code = r.get("code") or {}
    if code.get("repairs"):
        print(f"  repaired {code['repairs']} time(s): " + "; ".join(f"{t.get('passed')}/{t.get('n')} passed" for t in code.get("tried", []) if not t.get("kept")))
    if code.get("kept"):
        print("  the writer kept its code: it says the failing test(s) contradict the request")
    ref = code.get("referee") or {}
    for c in ref.get("aside", []):
        print(f"  set aside: {c} (a third model, {ref.get('arm')}, worked it out alone and got what the code returns)")
    for c in ref.get("upheld", []):
        print(f"  upheld: {c} (the third model agrees with the test)")
    for f in code.get("failures", [])[:5]:
        print(f"  still failing: {f['call']} should {'' if f['want'].startswith('raises') else 'return '}{f['want']}; got {f['got']}")
    if code.get("said"):
        print(f"  the writer says: {code['said']}")
    for n, why in r["failed"].items():
        print(f"  {n}: {why}")
    print(f"  inspect: mayank show {r['run']}")
    return 0 if r["verified"] or r["status"] in ("asked", "declined", "corroborated", "tested", "checked", "grounded", "not in the files") else 1


def cmd_simulate(args) -> int:
    if args.background:
        print("not queued: only do and think run in the background", file=sys.stderr)
        return 2
    r = _run(args, "think")
    s = r["state"]
    _show_reading(s)
    for name, m in (s.get("simulation") or {}).items():
        print(f"  {name:8} P(success) {m['p']:.3f} · time p50 {m['ms_p50']:.0f} ms, p95 {m['ms_p95']:.0f} ms · cost ${m['cost']:.4f} · EU {m['eu']:+.3f} ± {m['eu_se']:.3f} ({m['n']} runs)")
    if s["intent"]["cls"] == "whatif":
        k = _kernel(args)
        rr = k.run(args.text, mode="do", only={"Context", "Planning", "Routing", "Automation", "Verification", "Learning"})
        print(rr["answer"])
    return 0


def cmd_learn(args) -> int:
    from . import decide
    from .agents import optimize
    k = _kernel(args)
    if args.policies:
        for p in k.store.policies():
            print(f"  v{p['version']} {'(active) ' if p['active'] else ''}{time.strftime('%Y-%m-%d %H:%M', time.localtime(p['t']))} {p['note']}")
        return 0
    if args.rollback is not None:
        k.store.activate_policy(args.rollback)
        print(f"policy version {args.rollback} is active")
        return 0
    if args.improve:
        import tempfile
        from . import bench
        print("trying one change at a time, in throwaway stores, on the development suite and held-out set v1 (fixtures):")
        with tempfile.TemporaryDirectory(prefix="mayank-improve-") as d:
            res = bench.improve(k.policy, Path(d), budget_s=args.budget)
        if res["chosen"]:
            c, b = res["chosen"], res["base"]
            note = (f"improve: {json.dumps(c['change'])}: dev {b['dev']}->{c['dev']}, held-out {b['held']}->{c['held']}, "
                    f"agents per run {b['agents']}->{c['agents']}")
            v = k.store.save_policy(bench.merge_policy(k.policy, c["change"]), note, activate=True)
            print(f"accepted as policy v{v}: {note}. Undo: mayank learn --rollback {v - 1 if v > 1 else 0}")
        else:
            print("no change beat the current policy on every count; it stays as it is")
        return 0
    out = optimize(k.store, k.policy, min_n=args.min_n)
    print(json.dumps(out, indent=1, default=str))
    pairs = k.store.forecasts()
    for b in decide.calibrate(pairs)["bins"]:
        print(f"  forecasts {b['lo']:.1f}-{b['hi']:.1f}: {b['n']:4d} said {b['mean_p']:.2f} on average, {b['rate']:.2f} happened")
    return 0


def cmd_runs(args) -> int:
    k = _kernel(args)
    for r in k.store.runs(args.n):
        print(f"{r['id']}  {time.strftime('%m-%d %H:%M', time.localtime(r['t']))}  {r['status']:13} {str(r['cls']):9} "
              f"{str(r.get('plan')):8} {r['agents'] or 0:2d} agents {r['ms'] or 0:7.0f} ms  {(r.get('instruction') or '')[:60]}")
    return 0


def cmd_show(args) -> int:
    k = _kernel(args)
    r = k.store.run(args.run)
    if r is None:
        print(f"no run {args.run}", file=sys.stderr)
        return 1
    print(f"{r['id']} · {r['status']} · {r['cls']} · {r.get('plan')} · {r['ms']} ms\n  {r.get('instruction')}\n  -> {r.get('answer')}\n")
    t0 = None
    for e in k.store.events(run=args.run, limit=2000):
        t0 = t0 or e["t"]
        d = {kk: v for kk, v in (e["data"] or {}).items() if kk not in ("instruction", "trace")}
        print(f"  +{(e['t'] - t0) * 1000:7.1f} ms  {e['kind']:13} {e['agent'] or '':13} {json.dumps(d, default=str)[:150]}")
    return 0


def cmd_timings(args) -> int:
    from . import timings
    from .core import open_store
    t = timings.plan_timings(open_store(home()), limit=args.limit)   # the key and kernel.db: no model, no agents
    if args.json:
        print(json.dumps(t, indent=1))
        return 0
    if not t["plans"]:
        print("no finished runs yet: mayank do \"what is 15% of 80\"")
        return 0
    print(f"MAYANK · time by plan, over your latest {t['runs']} finished run(s) · p50/p95/p99 by nearest rank\n")
    for line in timings.lines(t):
        print("  " + line)
    return 0


def cmd_dashboard(args) -> int:
    from .. import alter
    return alter.main(["mayank"]) or 0


def cmd_cockpit(args) -> int:
    """The spatial view of the same session: start ALTER's server if it is not running, then open the page
    signed in (a one-time code; the token never goes in a URL). The terminal and the page read and write one
    session log, so a question asked in either shows in both."""
    rc = cmd_start(args)
    if rc:
        return rc
    from .. import alter
    return alter.main(["mayank", "--port", str(args.port)] + (["--print"] if args.show else [])) or 0


def cmd_session(args) -> int:
    from ..horizon import bus
    from ..terminal import _open
    ci, uid = _open()
    if args.action == "forget":
        n = bus.forget(ci, uid)
        print(f"session log deleted ({n} stored version{'s' if n != 1 else ''}); nothing else was touched")
        return 0
    got = bus.since(ci, uid, 0, bus.RING)
    if args.json:
        print(json.dumps(got, indent=2))
        return 0
    print(f"{got['kept']} event(s) kept of the newest {got['ring']}; last #{got['cursor']}")
    for e in got["events"][-30:]:
        what = e.get("text") or e.get("chosen") or e.get("served_by") or e.get("state") or ""
        print(f"  #{e['seq']:<5} {e['ts'][11:19]}  {e['origin']:<8} {e['kind']:<13} {str(what)[:70]}")
    return 0


def cmd_benchmark(args) -> int:
    from . import bench
    return bench.main(args)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="mayank", description=__doc__.split("\n\n")[0])
    ap.add_argument("--no-alter", action="store_true", help="do not use ALTER's identity, memory or models")
    ap.add_argument("--lite", action="store_true", help="the terminal view without motion (low power, slow links)")
    sub = ap.add_subparsers(dest="cmd")
    p = sub.add_parser("cockpit")
    p.add_argument("--port", type=int, default=PORT)
    p.add_argument("--print", dest="show", action="store_true", help="print the link instead of opening it")
    p = sub.add_parser("session")
    p.add_argument("action", nargs="?", default="show", choices=["show", "forget"])
    p.add_argument("--json", action="store_true")
    for name in ("start", "stop", "status"):
        p = sub.add_parser(name)
        p.add_argument("--port", type=int, default=PORT)
    p = sub.add_parser("agents")
    p.add_argument("-v", "--verbose", action="store_true")
    for name in ("think", "do", "simulate"):
        p = sub.add_parser(name)
        p.add_argument("text")
        p.add_argument("--cloud", action="store_true", help="allow a model (through ALTER's routing and consent rules)")
        p.add_argument("--goal", action="store_true", help="let ALTER do code work in this project (it asks before writing)")
        p.add_argument("--files", type=Path, help="a folder the run may read")
        p.add_argument("--yes", action="store_true", help="authorise an action on the world (ALTER's approvals still apply)")
        p.add_argument("--check", action="store_true", help="put a short answer nothing could compute to a second, different model")
        p.add_argument("--workers", type=int)
        p.add_argument("--background", action="store_true", help="queue it and return at once; a worker runs it")
        p.add_argument("--json", action="store_true")
    p = sub.add_parser("learn")
    p.add_argument("--rollback", type=int)
    p.add_argument("--policies", action="store_true")
    p.add_argument("--min-n", type=int, default=20)
    p.add_argument("--improve", action="store_true", help="bounded self-improvement: try policy changes on fixtures, keep a strict improvement")
    p.add_argument("--budget", type=float, default=600.0, help="seconds --improve may spend")
    p = sub.add_parser("runs")
    p.add_argument("n", nargs="?", type=int, default=20)
    p = sub.add_parser("show")
    p.add_argument("run")
    p = sub.add_parser("timings")
    p.add_argument("--limit", type=int, default=500, help="how many of the latest finished runs to read")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("queue")
    p.add_argument("action", nargs="?", default="list", choices=["list", "show", "cancel", "retry", "resume"])
    p.add_argument("job", nargs="?")
    p.add_argument("-n", type=int, default=20)
    sub.add_parser("dashboard")
    p = sub.add_parser("benchmark")
    p.add_argument("--n", type=int, default=1000)
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--live", type=int, default=0, help="also run this many scenarios against real models (uses your quota)")
    p.add_argument("--concurrency", default="1,2,4,8,12,16,20")
    p.add_argument("--out", type=Path)
    a = ap.parse_args(argv)
    if a.cmd != "queue":   # jobs a reboot or a crash left waiting carry on whenever `mayank` is used
        try:
            from . import queue
            queue.ensure_worker(home())
        except Exception:   # never in the way of the command itself
            pass
    if not a.cmd and not a.no_alter and sys.stdin.isatty() and sys.stdout.isatty():
        from ..horizon import tui
        return tui.run(lite=a.lite)
    if not a.cmd:
        print(f"MAYANK · created by {credit()}\n")
        print(__doc__.split("\n\n", 1)[1])
        return 0
    return {"start": cmd_start, "stop": cmd_stop, "status": cmd_status, "agents": cmd_agents, "think": cmd_think, "do": cmd_do,
            "simulate": cmd_simulate, "learn": cmd_learn, "runs": cmd_runs, "show": cmd_show, "timings": cmd_timings, "queue": cmd_queue, "dashboard": cmd_dashboard,
            "benchmark": cmd_benchmark, "cockpit": cmd_cockpit, "session": cmd_session}[a.cmd](a)


if __name__ == "__main__":
    raise SystemExit(main())
