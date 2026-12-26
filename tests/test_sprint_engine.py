"""What the 2026-12-24 audit found and this sprint fixed: a calculator that answered half a question and called it
checked, "all clear" about notes nobody read, local models found but never used, and failures reported as something else."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from test_alter_goals import W, env as goal_env, runner, start  # noqa: F401  (fixture)
from test_amplify import env  # noqa: F401  (fixture)

from pcim import alter, front, local_model, mesh, plan_exec, registry, routing, terminal
from pcim.adapters.base import ProviderError
from pcim.adapters.mock_agent import MockAgentAdapter
from pcim.engine import PersonalCI, RoutingError
from pcim.kernel import solvers
from pcim.types import Sensitivity


# ---------------------------------------------------------------- the calculator
@pytest.mark.parametrize("text", [
    "what is 10% of 50% of 200", "what is 15% of 240 and 20% of 80", "what is 5% of 200 more than 100",
    "3 feet 2 inches in cm", "what is 1,5 plus 2", "what is 12 divided by two plus 3 * 4", "what is x plus 3",
    "what is one plus 3", "invest 1000 at 2% a month for 3 years", "start with 1000, invest 100 a month at 5% for 10 years",
    "5% of $3k",
])
def test_a_calculation_it_cannot_read_whole_is_declined_not_guessed(text):
    assert solvers.solve(text) is None


@pytest.mark.parametrize("text,value", [
    ("5% of 2 million", 100_000), ("20% off 80", 64), ("what percent of 80 is 20", 25), ("what is 2 to the power of 10", 1024),
    ("half of 150", 75), ("what is 15% of 240", 36), ("what is the potential energy of a 7 kg mass at 89 m height?", 6111.63),
    ("average speed 120 km in 90 minutes", 80), ("invest 1000 at 5% for 10 years compounded monthly", 1647.0095),
    ("monthly payment on a 300000 loan at 6% over 30 years", 1798.6516),
])
def test_what_it_reads_whole_it_still_answers_and_checks(text, value):
    s = solvers.solve(text)
    assert s is not None and abs(s.value - value) < 1e-3 and solvers.check(s)[0]


def test_money_put_in_every_month_is_not_one_deposit():
    s = solvers.solve("invest $400 monthly at 5% annual for 10 years")
    total = 0.0
    for _ in range(120):
        total = total * (1 + 0.05 / 12) + 400
    assert abs(s.value - total) < 1e-6 and "end of each month" in s.text and solvers.check(s)[0]


# ---------------------------------------------------------------- no reassurance about what was not read
def test_nothing_read_is_never_all_clear():
    assert "Nothing was tested" in alter._all_clear({"considered": 0})
    assert "threatens it strongly" in alter._all_clear({"considered": 3})
    from pathlib import Path
    js = (Path(alter.__file__).parent / "dashboard" / "mayank-app.js").read_text()
    assert js.index("rep.considered === 0 ?") < js.index("Nothing in your notes threatens it strongly")


# ---------------------------------------------------------------- a model on this computer
class _Server(BaseHTTPRequestHandler):
    reply = "ok"
    seen: list = []

    def _send(self, d):
        b = json.dumps(d).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):  # noqa: N802
        self._send({"data": [{"id": "tiny:1b"}]})

    def do_POST(self):  # noqa: N802
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        type(self).seen.append(body)
        self._send({"model": body["model"], "choices": [{"message": {"content": type(self).reply}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 3, "completion_tokens": 1}})

    def log_message(self, *a):
        pass


@pytest.fixture
def local(env, monkeypatch, tmp_path):  # noqa: F811
    """A set-up person who granted only Anthropic, and a model server running on this computer."""
    _Server.reply, _Server.seen = "ok", []
    srv = HTTPServer(("127.0.0.1", 0), _Server)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_port}/v1"
    monkeypatch.setattr(mesh, "LOCAL_SERVERS", (("ollama", url),))
    monkeypatch.setenv("PCIM_HOME", str(tmp_path / "home"))
    ci = PersonalCI(tmp_path / "home", seed=0)
    ci.onboard("u", "U", providers=("claude-cli",))
    monkeypatch.setattr(terminal, "_open", lambda: (ci, "u"))
    yield ci, url, env
    srv.shutdown()


def test_a_found_local_model_can_be_used_and_answers_what_must_stay_here(local, capsys):
    ci, _, calls = local
    with pytest.raises(RoutingError, match="stay on this computer"):
        ci.ask_routed("u", "my diagnosis is private", sensitivity=Sensitivity.SENSITIVE)
    assert not calls.exists()   # it was refused, not sent to the cloud model that was ready
    assert terminal.cmd_models(["use-local"]) == 0
    assert "tiny:1b" in capsys.readouterr().out
    r = ci.ask_routed("u", "my diagnosis is private", sensitivity=Sensitivity.SENSITIVE)
    assert r.receipt["route"]["served_by"] == "local:tiny:1b" and not calls.exists()
    assert "my diagnosis is private" in json.dumps(_Server.seen[-1])
    assert terminal.cmd_models(["forget-local"]) == 0 and local_model.current() == ("", "")


def test_the_front_door_keeps_a_question_on_this_computer(local):
    ci, _, calls = local
    args = dict(r={"route": "ask", "why": ""}, out=front.Out(as_json=True), ci=ci, uid="u", on_device=True)
    r = front.ask_request("what is my plan", **args)
    assert r["exit"] == front.NOT_SET_UP and "stay on this computer" in r["error"]["message"]
    terminal.cmd_models(["use-local", "tiny"])
    assert front.ask_request("what is my plan", **args)["model"] == "tiny:1b" and not calls.exists()


def test_a_local_model_that_does_not_answer_is_not_saved(local):
    _Server.reply = ""
    assert terminal.cmd_models(["use-local"]) == 1 and local_model.saved() == {}


@pytest.mark.parametrize("url", ["http://10.0.0.5:11434/v1", "http://127.0.0.1.evil.test/v1", "http://127.0.0.1@evil.test/v1",
                                 "file:///etc/passwd"])
def test_only_this_computer_is_local(tmp_path, monkeypatch, url):
    monkeypatch.delenv("PCIM_LOCAL_MODEL", raising=False)
    monkeypatch.delenv("PCIM_LOCAL_BASE_URL", raising=False)
    monkeypatch.setenv("PCIM_HOME", str(tmp_path))
    with pytest.raises(ValueError):
        local_model.save("m", url)
    (tmp_path / local_model.FILE).write_text(json.dumps({"model": "m", "base_url": url}))   # edited by hand
    assert local_model.current() == ("", "") and not registry.find("local", None).model


def test_secret_text_goes_to_no_model(local):
    with pytest.raises(RoutingError, match="secret"):
        local[0].ask_routed("u", "x", sensitivity=Sensitivity.SECRET)


# ---------------------------------------------------------------- the model a goal gets
def test_work_with_tools_gets_the_model_its_task_needs(local, monkeypatch):
    ci, *_ = local
    tier = {"t": 1}
    monkeypatch.setattr(routing.routing_learned, "estimate_tier", lambda *a, **k: (tier["t"], 0.9, "stub"))

    def pick(vendors=frozenset({"anthropic", "local"})):
        return plan_exec._model(set(vendors), None, None, ci=ci, uid="u", task="fix the typo in the readme")
    assert pick() == ("claude-cli", "sonnet")   # never below a standard model for work on files
    tier["t"] = 3
    assert pick() == ("claude-cli", "opus")
    terminal.cmd_models(["use-local"])
    assert pick() == ("claude-cli", "opus")     # a local model has no tools here: never picked for a goal
    assert plan_exec._model({"anthropic"}, "claude-cli", "haiku", ci=ci, uid="u", task="x") == ("claude-cli", "haiku")
    assert plan_exec._model({"anthropic"}, None, None) == ("claude-cli", "opus")


# ---------------------------------------------------------------- failures say what happened
class FailsAfterWriting(MockAgentAdapter):
    def agent_step(self, *a, **k):
        if len(self.requests) == 1:
            self.requests.append({"messages": [{"content": ""}]})
            raise ProviderError("usage limit reached", kind="quota")
        return super().agent_step(*a, **k)


def test_a_goal_keeps_the_work_of_a_turn_that_failed_part_way(goal_env):  # noqa: F811
    ci, _, _, repo, here = goal_env
    r, _ = runner(ci, here, FailsAfterWriting(script=[W()]))
    g = r.run(start(r).id)
    assert g.status == "paused" and "a + b" in (repo / "calc.py").read_text()
    assert len(g.payload["sessions"]) == 1 and g.payload["sessions"][0] in g.payload["session_costs"]


def test_a_hung_login_is_waited_on_once(local, monkeypatch):
    ci, *_ = local
    tried = []

    def hang(uid, task, provider, model, *a, **k):
        tried.append(model)
        raise ProviderError("timed out", kind="timeout", retryable=True)
    monkeypatch.setattr(ci, "ask", hang)
    with pytest.raises(RoutingError) as e:
        ci.ask_routed("u", "hello there")
    assert len(tried) == 1 and "timed out" in e.value.attempts[1]["error"]


def test_a_run_no_model_answered_failed_and_can_be_queued_again(tmp_path):
    from pcim.kernel import queue
    from pcim.kernel.core import Store
    from pcim.kernel.runtime import Kernel

    class Down:
        calls = 0

        def arms(self):
            return ["claude-cli:opus"]

        def ask(self, prompt, arm):
            return None, {"error": "RoutingError: every routed model failed (credential problem: claude-cli)"}
    k = Kernel(Store(None), models=Down(), seed=1, audit=False)
    r = k.run("Explain why rivers meander", allow_models=True)
    assert r["status"] == "failed" and "no model answered" in r["answer"] and "credential" in r["answer"]
    job = {"id": "job_1", "run": "r1", "text": "Explain why rivers meander", "mode": None, "cloud": True, "yes": False,
           "files": None, "workers": 1, "check": False}
    k.run = lambda *a, **kw: r
    assert queue._run_job(k, job) == ("failed", "no model answered")


@pytest.mark.parametrize("text,said", [
    ("convert 26 miles to kilometres", "41.842944 kilometers"), ("how many km/h is 10 m/s", "36 km/h"),
    ("convert 50 mph to kilometres per hour", "80.4672 km/h"), ("a $60 bag at 20% off, what do I pay", "48"),
    ("fares went from 80 to 100, what percent increase is that", "25% increase"),
    ("from 200 to 150, what is the percent change", "25% decrease"), ("the bill is 50, tip 20%, total?", "60"),
    ("tip: 20% on 45 dollars", "9"), ("drove 180 miles in 3 hours, what was my speed in mph", "60 mph")])
def test_everyday_phrasings_are_worked_out_here(text, said):
    s = solvers.solve(text)
    assert s is not None and s.text == said and solvers.check(s)[0]


@pytest.mark.parametrize("text", [
    "convert 10 km to miles per gallon", "a $60 bag at 20% off, how much do I save", "a $60 bag at 20% off then 10% off",
    "it rose from 5% to 7%, what percent change is that", "how many square feet is 12 square metres",
    "drove 180 miles in 3 hours, what was my speed in km/h", "convert 9.8 m/s^2 to km/h"])
def test_what_those_forms_do_not_cover_is_left_to_a_model(text):
    assert solvers.solve(text) is None


@pytest.mark.parametrize("text,kind", [
    ("compare postgres and mysql", "research"), ("what is the largest planet", "general"), ("debugging the parser", "code"),
    ("writing a poem", "writing"), ("the plans we made", "planning"), ("a wedding for ninety people", "general")])
def test_a_task_word_is_a_word_not_the_start_of_another(text, kind):
    from pcim.intent import classify_task, top_type
    assert top_type(classify_task(text)) == kind
