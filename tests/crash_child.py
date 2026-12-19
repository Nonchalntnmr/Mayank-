"""Child-process scenarios for crash/interrupt tests (real SIGKILL / SIGINT). Not a test module.

usage: python tests/crash_child.py <scenario> <dir>
"""
import json
import os
import signal
import sys
import time
from pathlib import Path

os.environ.setdefault("PCIM_EMBEDDER", "hashing-512")
from pcim.adapters.mock_agent import MockAgentAdapter  # noqa: E402
from pcim.agent import Agent  # noqa: E402
from pcim.engine import PersonalCI  # noqa: E402
from pcim.governor import Governor  # noqa: E402
from pcim.tasks import TaskQueue  # noqa: E402
from pcim.tools import Executor  # noqa: E402
from pcim.workspace import Workspace  # noqa: E402

UID = "u"
PY = sys.executable


class KillAfterWrite(Executor):
    """Writes for real, then dies before the queue can record the result (the worst window)."""
    def run(self, task_id, tool, args, spec, **kw):
        r = super().run(task_id, tool, args, spec, **kw)
        if tool == "write_file" and os.environ.get("KILL_AFTER_WRITE") == "1":
            os.kill(os.getpid(), signal.SIGKILL)
        return r


class KillBeforeWrite(Executor):
    def run(self, task_id, tool, args, spec, on_intent=None, **kw):
        def die(intent):
            if on_intent:
                on_intent(intent)
            os.kill(os.getpid(), signal.SIGKILL)
        return super().run(task_id, tool, args, spec, on_intent=die, **kw)


class FaultAt(Executor):
    """A write with a chosen fault: FAULT_AT is sleep_after_intent, before_replace, sleep_after_write or after_write.
    It touches `intent_done` / `written` in the scenario directory so the parent can aim a signal."""
    def run(self, task_id, tool, args, spec, on_intent=None, **kw):
        if tool != "write_file":
            return super().run(task_id, tool, args, spec, on_intent=on_intent, **kw)
        where = os.environ.get("FAULT_AT", "")

        def die():
            os.kill(os.getpid(), signal.SIGKILL)

        def oi(intent):
            if on_intent:
                on_intent(intent)
            (D / "intent_done").write_text("1")
            if where == "sleep_after_intent":
                time.sleep(float(os.environ.get("SLEEP", "6")))
        import pcim.tools as T
        real = T.os.replace
        if where == "before_replace":
            T.os.replace = lambda a, b: die()
        try:
            r = super().run(task_id, tool, args, spec, on_intent=oi, **kw)
        finally:
            T.os.replace = real
        (D / "written").write_text("1")
        if where == "after_write" or os.environ.get("DIE_AFTER") == "1":
            die()
        if where == "sleep_after_write":
            time.sleep(float(os.environ.get("SLEEP", "6")))
        return r


class Slow(MockAgentAdapter):
    def agent_step(self, *a, **k):
        (D / "in_model_call").write_text("1")
        time.sleep(float(os.environ.get("SLOW_S", "8")))
        return super().agent_step(*a, **k)


def W(i, path="a.txt", content="v1\n"):
    return {"text": "write", "tool_uses": [{"id": f"w{i}", "name": "write_file",
            "input": {"path": path, "content": content, "reason": "r"}}]}


def setup(autonomy):
    ci = PersonalCI(D / "data", seed=0)
    ci.onboard(UID, "U", providers=("mock",))
    repo = D / "repo"
    repo.mkdir(exist_ok=True)
    ws = Workspace(ci)
    p = ws.create_project(UID, "P", objective="o")
    ws.authorize_workspace(UID, p.id, str(repo), run_argv=[PY, "-c", "print('1 passed')"], allow_write=True)
    if autonomy:
        ws.grant_autonomy(UID, p.id, ["write_file", "run_tests"], max_actions=50)
        ws.set_mode(UID, "autonomous")
    (D / "pid").write_text(p.id)
    ci.store.close()


def world(script, executor=None, adapter=None):
    ci = PersonalCI(D / "data", seed=0)
    ws = Workspace(ci)
    pid = (D / "pid").read_text()
    q = TaskQueue(ws, Governor(ws), executor=executor)
    agent = Agent(ci, ws, q)
    agent.set_adapter("mock", None, adapter or MockAgentAdapter(script=script))
    return ci, ws, pid, q, agent, D / "repo"


def tasks(q, pid):
    return [(t.tool, t.status, t.args.get("path")) for t in reversed(q.list(UID, pid, limit=100))]


def main(name):
    if name == "setup_auto":
        setup(True)
    elif name == "setup_noauto":
        setup(False)
    elif name == "run_crash":
        from pcim.run_service import RunService
        ex = KillBeforeWrite() if os.environ.get("KILL_BEFORE_WRITE") == "1" else KillAfterWrite()
        ci, ws, pid, q, agent, repo = world([W(1), {"text": "done"}], executor=ex)
        svc = RunService(ci, agent=agent)
        work = [{"id": "w1", "role": "builder", "objective": "write a.txt", "require_write": True}]
        run = svc.start(UID, pid, "make a.txt", {"mock"}, provider="mock", work=work)
        (D / "rid").write_text(run["id"])
        svc.advance(UID, pid, run["id"])
    elif name == "run_fault":
        from pcim.run_service import RunService
        ci, ws, pid, q, agent, repo = world([W(1), {"text": "done"}], executor=FaultAt())
        svc = RunService(ci, agent=agent)
        work = [{"id": "w1", "role": "builder", "objective": "write a.txt", "require_write": True}]
        run = svc.start(UID, pid, "make a.txt", {"mock"}, provider="mock", work=work)
        (D / "rid").write_text(run["id"])
        svc.advance(UID, pid, run["id"])
    elif name == "chat_fault":
        ci, ws, pid, q, agent, repo = world([W(1), {"text": "done"}], executor=FaultAt())
        agent.send(UID, pid, "write a.txt", "mock", None)
    elif name == "recover":
        ci, ws, pid, q, agent, repo = world([])
        print("RECOVER", q.recover())
    elif name == "run_slow":
        from pcim.run_service import RunService
        ci, ws, pid, q, agent, repo = world([], adapter=Slow(script=[W(3), {"text": "done"}]))
        svc = RunService(ci, agent=agent)
        run = svc.start(UID, pid, "g", {"mock"}, provider="mock", work=[{"id": "w1", "role": "builder", "objective": "o"}])
        (D / "rid").write_text(run["id"])
        svc.advance(UID, pid, run["id"])
        print("ADVANCE_RETURNED")
    elif name == "plan_make":
        from pcim import intent_compiler as ic
        from pcim.types import new_id, utcnow
        ci, ws, pid, q, agent, repo = world([])
        steps = [{"id": "s1", "action": "write a.txt", "kind": "write", "depends_on": []},
                 {"id": "s2", "action": "write b.txt", "kind": "write", "depends_on": ["s1"]}]
        spec = ic.validate({"goal": "make files", "interpretations": [{"goal": "g", "p": 0.9}], "steps": steps,
                            "success_criteria": ["files exist"], "outcomes": []}, [], request="make files")
        rec = {"id": new_id("plan"), "ts": utcnow().isoformat(), "text": "make files", "answers": None, "parent": None,
               "interaction": None, "served_by": "test", "project_id": pid, "context_items": [], "spec": spec,
               "gate": ic.gate(spec, "make files").as_dict(), "error": None, "status": "approved",
               "steps_state": {}, "outcomes_state": {}}
        ic._save(ci, UID, rec)
        (D / "plan").write_text(rec["id"])
    elif name == "plan_slow":
        from pcim import plan_exec as px
        ci, ws, pid, q, agent, repo = world([], adapter=Slow(script=[{"text": "s1"}, {"text": "s2"}]))
        px.execute(ci, UID, (D / "plan").read_text(), pid, {"mock"}, provider="mock", agent=agent)
        print("EXECUTE_RETURNED")
    elif name == "goal_crash":
        from pcim import goals as G
        ci, ws, pid, q, agent, repo = world([W(30), {"text": "Changed a.txt. Outcome: reached"}], executor=KillAfterWrite())
        r = G.GoalRunner(ci, UID, G.here_for(ci, UID, pid), agent=agent, out=lambda s: None)
        g = r.start("create a.txt containing v1", provider="mock", model=None)
        (D / "gid").write_text(g.id)
        r.run(g.id)
    else:
        sys.exit("unknown " + name)


if __name__ == "__main__":
    D = Path(sys.argv[2])
    signal.signal(signal.SIGINT, signal.default_int_handler)  # a parent started in the background leaves SIGINT ignored
    main(sys.argv[1])
