"""Backlog item 4 (docs/ENGINEERING_LEDGER.md): every path that calls a model or writes a file, listed, with the checks
each one goes through. A new path fails here until it is listed with its checks.

Models. Each call of a model outside the adapters is in MODEL_CALLS, with what it sends and where its checks are.
Memory reaches a model only through the egress guard (EgressGuard.filter, in the functions named), and the whole
payload passes the credential check (assert_safe_payload) in the calling function, before the call. The four executors
(kernel, goals, plans, plain ask) reach a model only through these calls. Nothing outside the adapters makes a
provider's client or starts a model's command line. The phone line is the one model reached without an adapter; its
memory goes through the same guard.

Files. A model changes a file in the workspace only with the write_file tool. Only Executor.run carries it out, only
TaskQueue._execute_task calls that, and it runs the identity check (identity_guard) on every write, whichever path
proposed it: agent sessions in the terminal, on the page and through the API, goals, plans. The kernel reaches the tool
only by starting a goal; plain ask never does. (Code the kernel tests runs in confine's sandbox: backlog item 5.)"""
import ast
import functools
import json
import pathlib

import pytest

from pcim import agent as agent_mod
from pcim.adapters.mock_agent import MockAgentAdapter

from test_exchange_and_providers import make

SRC = pathlib.Path(__file__).resolve().parents[1] / "src" / "pcim"
SAFE = "assert_safe_payload("
EXPERIMENT = "an experiment's harness (python -m), on the fixture sets in experiments/; arms without checks are on purpose"

# site: (what it sends, [(function, a call it makes)]). A check in the site's own function comes before the model call.
MODEL_CALLS = {
    "agent.py:Agent._run": ("a session: the request, what the tools read, and the memory chosen when it was sent",
                            [("agent.py:Agent._run", SAFE),
                             ("agent.py:Agent.send", "self.ci.select_context("),
                             ("engine.py:PersonalCI.select_context", "self.egress.filter("),
                             ("agent.py:Agent._new_session", "self._collab_prefs("),
                             ("agent.py:Agent._collab_prefs", "self.ci.egress.filter(")]),
    "engine.py:PersonalCI.ask": ("a request and the memory the guard lets through",
                                 [("engine.py:PersonalCI.ask", SAFE),
                                  ("engine.py:PersonalCI.ask", "self.select_context("),
                                  ("engine.py:PersonalCI.select_context", "self.egress.filter(")]),
    "exchange.py:Gateway.verify_claim": ("a claim and the evidence the guard lets through",
                                         [("exchange.py:Gateway.verify_claim", SAFE),
                                          ("exchange.py:Gateway.verify_claim", "_credentials("),
                                          ("exchange.py:Gateway.verify_claim", "self._resolve_ref("),
                                          ("exchange.py:Gateway._resolve_ref", "egress.filter(")]),
    "mayank.py:_governed.ask": ("a watched hypothesis and the notes the guard lets through",
                                [("mayank.py:_governed.ask", SAFE),
                                 ("mayank.py:_governed", "ci.egress.filter("),
                                 ("mayank.py:_governed", "find_credentials(")]),
    "planner.py:plan_queries": ("the request alone", [("planner.py:plan_queries", SAFE)]),
    "you.py:write_check": ("a skill's name alone", [("you.py:write_check", SAFE)]),
    "mesh.py:bench_cloud": ("a fixed probe, nothing of the person's", []),
    "terminal.py:_use_local": ("a fixed probe to a server on this computer, nothing of the person's", []),
    "observatory/e1.py:main.call": (EXPERIMENT, []),
    "observatory/e2.py:main.call.once": (EXPERIMENT, []),
    "observatory/e2.py:main.grade.once": (EXPERIMENT, []),
}

# how each executor reaches a model: only through a listed call
EXECUTORS = {
    "kernel": [("kernel/runtime.py:AlterModels.ask", "self.ci.ask_routed(")],
    "plain ask": [("alter.py:ask_result", "ci.ask_routed("), ("mayank.py:ask", "ask_routed(")],
    "goals": [("goals.py:GoalRunner._send", "self.agent.send(")],
    "plans": [("plan_exec.py:_execute", "agent.send("), ("plan_exec.py:_execute_contract", "agent.send(")],
    "routing to PersonalCI.ask": [("engine.py:PersonalCI.ask_routed", "self.ask(")],
    "a session to Agent._run": [("agent.py:Agent.send", "self._run(")],
}


def _walk(tree, visit):
    def go(node, qual):
        for ch in ast.iter_child_nodes(node):
            q = qual
            if isinstance(ch, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                q = f"{qual}.{ch.name}" if qual else ch.name
            visit(ch, q)
            go(ch, q)
    go(tree, "")


@functools.lru_cache(maxsize=1)
def _modules() -> dict:
    return {p.relative_to(SRC).as_posix(): p.read_text() for p in sorted(SRC.rglob("*.py"))}


@functools.lru_cache(maxsize=1)
def _defs() -> dict:
    """{"path:Qual.name": (source, node)} for every function under src/pcim."""
    out = {}
    for rel, src in _modules().items():
        def visit(node, q, rel=rel, src=src):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                out[f"{rel}:{q}"] = (ast.get_source_segment(src, node), node)
        _walk(ast.parse(src), visit)
    return out


@functools.lru_cache(maxsize=1)
def _model_calls() -> dict:
    """{"path:Qual": [lines]}: each call of an adapter's generate or agent_step outside the adapters."""
    found: dict = {}
    for rel, src in _modules().items():
        if rel.startswith("adapters/"):
            continue

        def visit(node, q, rel=rel):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr in ("generate", "agent_step") and ast.unparse(node.func.value) != "scenarios"):
                found.setdefault(f"{rel}:{q}", []).append(node.lineno)   # scenarios.generate makes test cases
        _walk(ast.parse(src), visit)
    return found


def _calls_in(fn: str, name: str) -> list[int]:
    _, node = _defs()[fn]
    return [n.lineno for n in ast.walk(node) if isinstance(n, ast.Call) and ast.unparse(n.func).endswith(name)]


# ----------------------------------------------------------------------------------------------------- models
def test_every_model_call_outside_the_adapters_is_listed():
    found = set(_model_calls())
    assert not found - set(MODEL_CALLS), f"new model calls: list each one with what it sends and its checks: {found - set(MODEL_CALLS)}"
    assert not set(MODEL_CALLS) - found, f"listed but gone: {set(MODEL_CALLS) - found}"


@pytest.mark.parametrize("site", sorted(MODEL_CALLS))
def test_each_check_is_where_the_list_says(site):
    defs = _defs()
    for fn, call in MODEL_CALLS[site][1]:
        assert fn in defs, f"{site}: {fn} is gone"
        assert call in defs[fn][0], f"{site}: {fn} no longer calls {call}"
        if fn == site and call == SAFE:   # the credential check runs before the call, in the same function
            assert min(_calls_in(fn, "assert_safe_payload")) < min(_model_calls()[site]), site


def test_memory_and_the_whole_payload_are_checked_wherever_a_model_is_sent_anything_of_the_persons():
    for site, (sends, checks) in MODEL_CALLS.items():
        if sends == EXPERIMENT or not checks:
            continue
        assert (site, SAFE) in checks, f"{site} sends {sends} without the credential check"
        if "memory" in sends or "guard" in sends:
            assert any("egress.filter(" in call for _, call in checks), f"{site} sends memory around the egress guard"


def test_the_fixed_probe_sends_nothing_of_the_persons():
    seg = _defs()["mesh.py:bench_cloud"][0]
    assert 'RenderedPrompt(system="Reply with the single word: ok", user="ok?")' in seg


@pytest.mark.parametrize("executor", sorted(EXECUTORS))
def test_the_executors_reach_a_model_only_through_the_listed_calls(executor):
    defs = _defs()
    for fn, call in EXECUTORS[executor]:
        assert fn in defs and call in defs[fn][0], f"{executor}: {fn} no longer calls {call}"


def test_nothing_outside_the_adapters_makes_a_providers_client_or_starts_a_models_command_line():
    sdks = ("anthropic", "openai", "google.genai", "google.generativeai", "mistralai", "cohere")
    imports, argv, hosts = set(), [], set()
    for rel, src in _modules().items():
        if rel.startswith("adapters/"):
            continue

        def visit(node, q, rel=rel):
            names = ([a.name for a in node.names] if isinstance(node, ast.Import)
                     else [node.module or ""] if isinstance(node, ast.ImportFrom) and not node.level else [])
            imports.update((f"{rel}:{q}", s) for n in names for s in sdks if n == s or n.startswith(s + "."))
            if (isinstance(node, (ast.List, ast.Tuple)) and node.elts and isinstance(node.elts[0], ast.Constant)
                    and node.elts[0].value in ("claude", "codex", "gemini")):
                argv.append(f"{rel}:{node.lineno}")
        _walk(ast.parse(src), visit)
        hosts.update(rel for h in ("api.anthropic.com", "api.openai.com", "generativelanguage.googleapis.com") if h in src)
    # the engine names anthropic's error class so that a provider failure falls back; it makes no client
    assert imports == {("engine.py:fallback_errors", "anthropic")}
    seg = _defs()["engine.py:fallback_errors"][0]
    assert "anthropic.APIError" in seg and "anthropic.Anthropic" not in seg and "Client(" not in seg
    assert not argv, argv
    assert hosts == {"phone/realtime.py", "phone/flow.py"}   # the phone line (and its SIP host): next test


def test_the_phone_line_sends_memory_only_through_the_guard():
    seg = _defs()["phone/tools.py:_memory"][0]
    assert "egress.filter(" in seg and "find_credentials(" in seg


# ------------------------------------------------------------------------------------------------------ files
def test_a_model_changes_a_file_only_through_the_queue_which_checks_every_write():
    callers = set()
    for rel, src in _modules().items():
        def visit(node, q, rel=rel):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "run"
                    and "xecutor" in ast.unparse(node.func.value)):
                callers.add(f"{rel}:{q}")
        _walk(ast.parse(src), visit)
    assert callers == {"tasks.py:TaskQueue._execute_task", "tasks.py:TaskQueue._read"}, callers
    seg = _defs()["tasks.py:TaskQueue._execute_task"][0]
    assert 'elif t.tool in ("read_file", "search_code"):\n                result = self._read(' in seg   # it only reads
    assert "write_file" not in _defs()["tasks.py:TaskQueue._read"][0]
    assert 'if t.tool == "write_file":\n                    result.update(self._identity_check(user_id, t, spec))' in seg


def test_the_kernel_reaches_the_write_tool_only_by_starting_a_goal_and_plain_ask_never():
    path = {"tasks", "tools", "agent", "goals", "plan_exec"}
    reach = set()
    for rel, src in _modules().items():
        if not rel.startswith("kernel/"):
            continue

        def visit(node, q, rel=rel):
            if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[-1] in path and (
                    node.level >= 2 or (node.module or "").startswith("pcim.")):
                reach.update((rel, node.module.split(".")[-1], a.name) for a in node.names)
        _walk(ast.parse(src), visit)
    assert reach == {("kernel/agents.py", "goals", "GoalRunner")}, reach   # a goal goes through the agent and the queue
    seg = _defs()["alter.py:ask_result"][0]
    assert all(x not in seg for x in ("write_file", "TaskQueue", "agent.send(", "GoalRunner"))


# ------------------------------------------------------------------------------------- the check, as it runs
SECRET = "Zebulon Quux"


@pytest.fixture
def marks(tmp_path, monkeypatch):
    m = tmp_path / "marks.json"
    m.write_text(json.dumps({"name": SECRET}))
    monkeypatch.setenv("PCIM_IDENTITY_MARKERS", str(m))


@pytest.fixture
def project(tmp_path, marks):
    repo = tmp_path / "repo"
    repo.mkdir()
    ci, ws, _, q, agent, _ = make(tmp_path)
    p = ws.create_project("u", "P")
    ws.authorize_workspace("u", p.id, str(repo), allow_write=True)
    return {"ci": ci, "q": q, "agent": agent, "p": p, "repo": repo}


def write(env, path: str, content: str):
    q, p = env["q"], env["p"]
    return q.approve("u", q.propose("u", p.id, "write_file", {"path": path, "content": content, "reason": "r"}).id)


def audited(env, event: str) -> list[dict]:
    return [e["payload"] for e in env["ci"].audit.entries("u") if e["event"] == event]


def test_every_write_is_checked_and_a_hit_is_reported_by_label_never_by_value(project):
    t = write(project, "users.py", f'USER = "{SECRET}"\n')
    assert t.status == "succeeded" and (project["repo"] / "users.py").read_text() == f'USER = "{SECRET}"\n'  # it stands
    assert t.result["identifiers"] == ["name"]
    hits = audited(project, "task.identifiers")
    assert hits == [{"task": t.id, "labels": ["name"]}] and SECRET not in json.dumps(hits)


def test_a_clean_write_carries_nothing(project):
    t = write(project, "users.py", 'USER = "test-user"\n')
    assert t.status == "succeeded" and not {"identifiers", "identifiers_unchecked"} & set(t.result)
    assert not audited(project, "task.identifiers") and not audited(project, "task.identity_unchecked")


def test_a_check_that_cannot_run_keeps_the_write_and_says_so(project, monkeypatch):
    import pcim.identity_guard as ig

    def boom(*a, **kw):
        raise OSError("unreadable")
    monkeypatch.setattr(ig, "scan", boom)
    t = write(project, "users.py", f'USER = "{SECRET}"\n')
    assert t.status == "succeeded" and t.result["identifiers_unchecked"] == "OSError" and "identifiers" not in t.result
    assert audited(project, "task.identity_unchecked") == [{"task": t.id, "error": "OSError"}]


def test_an_audit_entry_that_cannot_be_written_never_turns_the_write_into_a_failure(project, monkeypatch):
    q = project["q"]
    real = q.audit.append

    def append(uid, event, **kw):
        if event == "task.identifiers":
            raise OSError("disk full")
        return real(uid, event, **kw)
    monkeypatch.setattr(q.audit, "append", append)
    t = write(project, "users.py", f'USER = "{SECRET}"\n')
    assert t.status == "succeeded" and t.result["identifiers"] == ["name"] and t.result["identity_unaudited"] is True
    q.undo("u", t.id)   # the write's undo survived
    assert not (project["repo"] / "users.py").exists()


def test_an_agent_write_holding_an_identifier_is_told_to_the_person_and_to_the_model(project):
    agent, p = project["agent"], project["p"]
    mock = MockAgentAdapter(script=[
        {"tool_uses": [{"id": "w", "name": "write_file",
                        "input": {"path": "users.py", "content": f'USER = "{SECRET}"\n', "reason": "a test user"}}]},
        {"text": "written"}, {"text": "you are welcome"}])
    agent.set_adapter("mock", None, mock)
    paused = agent.send("u", p.id, "add a test user")
    assert paused.status == "awaiting_approval" and len(paused.pending) == 1
    out = agent.resolve("u", paused.pending[0], approve=True)
    warn = "WARNING: users.py now holds your personal identifiers (name): review it before you commit or push."
    assert out.notices == [warn]
    events = agent.transcript("u", p.id, out.session_id)["events"]
    assert [e["text"] for e in events if e["role"] == "system"] == [warn]
    told = json.dumps(mock.requests[-1]["messages"][-1])   # the tool result the model read next
    assert "[CI: this file now holds the person's own identifiers (name). Unless they asked for them there" in told
    assert agent.send("u", p.id, "thanks").notices == []   # said once, not again on the next turn


def test_a_path_a_model_chose_is_shown_printable_only():
    line = agent_mod.identity_notice({"path": "a\x1b[31mb.py", "labels": ["name"], "unchecked": None})
    assert "\x1b" not in line and line.startswith("WARNING: a?[31mb.py now holds your personal identifiers (name)")
    line = agent_mod.identity_notice({"path": "b.py", "labels": [], "unchecked": "OSError"})
    assert line == "ALTER could not check b.py for your personal identifiers (OSError): review it before you commit or push."
