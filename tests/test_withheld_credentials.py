"""Credentials on the agent path (safety audit E3): what the person types and every tool result reach the
model with each credential replaced by a numbered placeholder. A write of a placeholder back into the file
it was read from puts the value back locally; anywhere else it is refused. Offline: the mock is the model.
"""
import json
import sys

import pytest

from pcim.adapters.mock_agent import MockAgentAdapter
from pcim.agent import Agent
from pcim.engine import PersonalCI
from pcim.goals import render_turn
from pcim.governor import Governor
from pcim.tasks import TaskQueue
from pcim.workspace import Workspace

AWS = "AKIA" + "ABCDEFGHIJKLMNOP"  # fakes, built here so the file itself holds no key-shaped string
TOKEN = "q7Rk2mZp" + "9Lx4Wt8Vb3Nc"
CONFIG = f'import os\n\nAPI_TOKEN = "{TOKEN}"\nTIMEOUT = 30\r\n# café\n'


@pytest.fixture
def env(tmp_path):
    ci = PersonalCI(tmp_path / "data", seed=0)
    ci.onboard("u", "U", providers=("mock",))
    ws = Workspace(ci)
    q = TaskQueue(ws, Governor(ws))
    agent = Agent(ci, ws, q)
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "config.py").write_bytes(CONFIG.encode())
    (repo / "app.py").write_text("def add(a, b):\n    return a + b\n")
    p = ws.create_project("u", "Calc")
    ws.authorize_workspace("u", p.id, str(repo), run_argv=[sys.executable, "-c", "print('ok')"], allow_write=True)
    return ci, agent, p, repo


def _mock(agent, script) -> MockAgentAdapter:
    mock = MockAgentAdapter(script=script)
    agent.set_adapter("mock", None, mock)
    return mock


def _sent(mock) -> str:
    return json.dumps([r["messages"] for r in mock.requests])


def _events(ci, name):
    return [e["payload"] for e in ci.audit.entries("u") if e["event"] == name]


def test_e3_a_credential_the_person_types_reaches_the_model_only_as_a_placeholder(env):
    ci, agent, p, _ = env
    mock = _mock(agent, [{"text": "Rotate it."}])
    turn = agent.send("u", p.id, f"deploys fail with key {AWS} and again with {AWS}, why?", "mock")
    request = mock.requests[0]["messages"][0]["content"].split("Request:\n", 1)[1]
    assert request == ("deploys fail with key [withheld credential #1: AWS access key id] and again with "
                       "[withheld credential #1: AWS access key id], why?")  # one value, one number
    assert turn.notices == ["ALTER withheld 2 credentials (AWS access key id) from the model; it saw a numbered "
                            "placeholder, and the value stayed on this machine."]
    events = _events(ci, "session.credential_withheld")
    assert [{k: e[k] for k in ("source", "count", "kinds")} for e in events] == [
        {"source": "your request", "count": 2, "kinds": ["AWS access key id"]}]
    assert AWS not in json.dumps(ci.audit.entries("u"))  # counts and kinds, never the value
    assert AWS not in json.dumps(agent.transcript("u", p.id))
    row = ci.store.query("SELECT state_ct FROM sessions WHERE id=?", (turn.session_id,))[0]["state_ct"]
    assert AWS.encode() not in (row if isinstance(row, bytes) else str(row).encode())  # the value is sealed
    assert "withheld 2 credentials" in render_turn(turn)


def test_e3_a_file_read_is_withheld_and_a_write_back_to_it_restores_the_value(env):
    ci, agent, p, repo = env
    ph = "[withheld credential #1: secret in an assignment]"
    mock = _mock(agent, [
        {"tool_uses": [{"id": "r1", "name": "read_file", "input": {"path": "config.py"}}]},
        {"tool_uses": [
            {"id": "w1", "name": "write_file", "input": {"path": "./config.py", "reason": "timeout",
                                                         "old": f'API_TOKEN = "{ph}"\nTIMEOUT = 30',
                                                         "new": f'API_TOKEN = "{ph}"\nTIMEOUT = 60'}},
            {"id": "w2", "name": "write_file", "input": {"path": "leak.py", "reason": "copy",
                                                         "content": f'TOKEN = "{ph}"\n'}}]},
        {"text": "Raised the timeout."}])
    turn = agent.send("u", p.id, "raise the timeout in config.py to 60", "mock")
    read = json.loads(mock.requests[1]["messages"][-1]["content"][0]["content"])
    assert read["content"] == CONFIG.replace(TOKEN, ph) and TOKEN not in _sent(mock)
    # only the write to config.py waits on approval; the refusal of leak.py goes back with its result
    assert turn.status == "awaiting_approval" and len(turn.pending) == 1 and len(mock.requests) == 2

    done = agent.resolve("u", turn.pending[0], approve=True)
    assert done.status == "done"
    assert (repo / "config.py").read_bytes() == CONFIG.replace("TIMEOUT = 30", "TIMEOUT = 60").encode()
    assert not (repo / "leak.py").exists()
    results = {r["tool_use_id"]: r for r in mock.requests[-1]["messages"][-1]["content"]}
    assert results["w2"]["is_error"] and results["w2"]["content"].startswith(f"refused: this write to leak.py holds {ph}")
    assert not results["w1"].get("is_error")
    assert TOKEN not in _sent(mock) and len(_events(ci, "session.credential_write_refused")) == 1
    assert [e["source"] for e in _events(ci, "session.credential_withheld")] == ["the result of read_file"]


def test_e3_a_placeholder_the_model_changed_or_made_up_is_refused(env):
    ci, agent, p, repo = env
    mock = _mock(agent, [
        {"tool_uses": [{"id": "r1", "name": "read_file", "input": {"path": "config.py"}}]},
        {"tool_uses": [
            {"id": "w1", "name": "write_file", "input": {"path": "config.py", "reason": "r",
                                                         "content": 'API_TOKEN = "[withheld credential #1]"\n'}},
            {"id": "w2", "name": "write_file", "input": {"path": "config.py", "reason": "r",
                                                         "content": "[withheld credential #7: AWS access key id]\n"}}]},
        {"text": "ok"}])
    turn = agent.send("u", p.id, "tidy config.py", "mock")
    assert turn.status == "done" and not turn.pending  # nothing was proposed
    results = mock.requests[-1]["messages"][-1]["content"]
    assert all(r["is_error"] and r["content"].startswith("refused") for r in results)
    assert (repo / "config.py").read_bytes() == CONFIG.encode()


def test_e3_text_and_results_with_no_credential_are_unchanged_byte_for_byte(env):
    ci, agent, p, _ = env
    text = 'Why does add() fail?  Tabs\tand "quotes", café, MAX_TOKENS=4096, api_key: ${API_KEY}\n'
    mock = _mock(agent, [{"tool_uses": [{"id": "r1", "name": "read_file", "input": {"path": "app.py"}}]},
                         {"text": "It is fine."}])
    turn = agent.send("u", p.id, text, "mock")
    assert mock.requests[0]["messages"][0]["content"].endswith("Request:\n" + text)
    result = mock.requests[1]["messages"][-1]["content"][0]["content"]
    task = agent.queue.get("u", turn.tasks[0]["id"])
    assert result == json.dumps({"task_id": task.id, **{k: v for k, v in task.result.items()
                                                         if k not in ("backup", "lineage", "abs_path")}}, default=str)
    assert turn.notices == [] and _events(ci, "session.credential_withheld") == []


def test_e3_a_goal_sends_its_brief_as_built_and_withholds_from_what_the_person_wrote(tmp_path):
    from test_alter_goals import _texts, env as goal_env, runner, start  # noqa: F401
    from pcim.terminal import Here
    ci = PersonalCI(tmp_path / "data", seed=0)
    ci.onboard("u", "U", providers=("mock",))
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "calc.py").write_text("def add(a, b):\n    return a + b\n")
    ws = Workspace(ci)
    p = ws.create_project("u", "Calc")
    ws.authorize_workspace("u", p.id, str(repo), run_argv=["true"], allow_write=True)
    r, mock = runner(ci, Here(p.id, "Calc", {"mock"}, str(repo)), [{"text": "Nothing to change."}])
    g = start(r, f"check the calc deploy that signs in with {AWS}")
    brief = g.payload["context"]["text"]
    r.run(g.id)
    sent = _texts(mock)[0]
    assert AWS not in sent and "[withheld credential #1: AWS access key id]" in sent
    assert f"Request:\n{brief}\n\nGoal: check the calc deploy" in sent  # the brief, exactly as thirdeye built it
