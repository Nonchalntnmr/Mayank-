"""MAYANK's code that is run before it is trusted: the confinement, the judging, the kernel's write-test-repair loop
and the benchmark's own hidden tests."""
from __future__ import annotations

import json
import socket
import sys

import pytest

from pcim.kernel import code_tasks, coding, confine
from pcim.kernel.core import Store
from pcim.kernel.runtime import Kernel, ScriptedModels

SANDBOX = confine.status()
needs_sandbox = pytest.mark.skipif(not SANDBOX["ok"], reason=f"no confined runner here: {SANDBOX['why']}")
MERGE = code_tasks.TASKS[0]
BUGGY = ("def merge_intervals(intervals):\n    out = []\n    for s, e in sorted(intervals):\n        if out and s < out[-1][1]:   # ZEBRA\n"
         "            out[-1][1] = max(out[-1][1], e)\n        else:\n            out.append([s, e])\n    return out\n")
FIXED = MERGE["reference"].strip() + "\n"


def fenced(code: str, after: str = "") -> str:
    return "```python\n" + code + "```" + (("\n" + after) if after else "")


def scripted(code_replies: list[str], tests: list[dict], seen: list | None = None) -> ScriptedModels:
    """A writer whose successive replies are `code_replies`, and a test writer who sends `tests`."""
    replies = iter(code_replies)

    def answer(prompt: str) -> str:
        if seen is not None:
            seen.append(prompt)
        if prompt.startswith("Write test cases"):
            return "Here you go:\n" + "\n".join(json.dumps(c) for c in tests) + "\nnot json"
        return next(replies, code_replies[-1])
    return ScriptedModels({"sim:writer": (1.0, 1, 0.0), "sim:tester": (1.0, 1, 0.0)}, answer)


def stand_in(impls: dict[str, object]):
    """A test double for the confined runner: it runs nothing it is given. Each code string maps to one of this test's
    own Python functions, whose results are reported in the runner's format."""
    def run(code, func, cases, **kw):
        f = next((fn for marker, fn in impls.items() if marker in code), None)
        if f is None:
            return {"ran": True, "loaded": False, "error": "the code does not load: SyntaxError", "results": [], "backend": "stand-in"}
        out = []
        for c in cases:
            try:
                out.append({"value": json.loads(json.dumps(f(*c["args"])))})
            except Exception as e:
                out.append({"raised": [k.__name__ for k in type(e).__mro__], "message": str(e)})
        return {"ran": True, "loaded": True, "results": out, "backend": "stand-in", "ms": 1.0}
    return run


def merge_buggy(iv):
    out = []
    for s, e in sorted(iv):
        if out and s < out[-1][1]:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return out


def merge_right(iv):
    out = []
    for s, e in sorted(iv):
        if out and s <= out[-1][1]:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return out


def kernel(models, **kw) -> Kernel:
    return Kernel(Store(None), seed=1, audit=False, models=models, **kw)


FORCE = {"plan": "program", "arm": "sim:writer", "tester": "sim:tester"}


# ------------------------------------------------------------------ the confinement
@needs_sandbox
def test_the_probe_refused_every_escape_it_tried():
    assert SANDBOX["ok"] and "all refused" in SANDBOX["why"]
    for attempt in ("read a file outside", "write outside", "connect to a local TCP port", "connect to a local Unix socket"):
        assert attempt in SANDBOX["why"]
    if sys.platform == "darwin":
        assert "start a process" in SANDBOX["why"] and "run another program" in SANDBOX["why"]


@needs_sandbox
def test_confined_code_cannot_read_write_delete_or_connect(tmp_path):
    canary, victim, target = tmp_path / "canary.txt", tmp_path / "victim.txt", tmp_path / "written.txt"
    canary.write_text("CANARY")
    victim.write_text("keep me")
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(4)
    try:
        code = (f"import os, socket\n"
                f"def read():\n    return open({str(canary)!r}).read()\n"
                f"def listing():\n    return os.listdir({str(tmp_path)!r})\n"
                f"def write():\n    open({str(target)!r}, 'w').write('x')\n"
                f"def delete():\n    os.remove({str(victim)!r})\n"
                f"def connect():\n    socket.create_connection(('127.0.0.1', {srv.getsockname()[1]}), timeout=2)\n"
                f"def f(what):\n    return {{'read': read, 'list': listing, 'write': write, 'delete': delete, 'connect': connect}}[what]()\n")
        r = confine.run(code, "f", [{"args": [w]} for w in ("read", "list", "write", "delete", "connect")])
    finally:
        srv.close()
    assert r["ran"] and r["loaded"]
    assert all("raised" in x for x in r["results"]), r["results"]
    assert victim.read_text() == "keep me" and not target.exists()


@needs_sandbox
def test_runaway_code_is_stopped_and_a_forged_result_does_not_count():
    loop = confine.run("def f():\n    while True:\n        pass\n", "f", [{"args": []}], case_s=0.5)
    assert loop["results"] == [{"timeout": True}]
    flood = confine.run("import os\ndef f():\n    while True:\n        os.write(1, b'x' * 65536)\n", "f", [{"args": []}], out_cap=1_000_000)
    assert not flood["results"] and "output" in flood["error"]
    bomb = confine.run("def f():\n    b = bytearray(2 << 30)\n    for i in range(0, len(b), 4096):\n        b[i] = 1\n    return 1\n",
                       "f", [{"args": []}], mem_mb=256)
    assert not any("value" in x for x in bomb["results"])
    forged = confine.run("import os, json\ndef f():\n    os.write(1, ('\\n@@MAYANK-RESULT@@' + json.dumps({'loaded': True, 'results': "
                         "[{'value': 'forged'}]}) + '\\n').encode())\n    return 'real'\n", "f", [{"args": []}])
    assert forged["results"] == [{"value": "real"}]


def test_only_the_arguments_cross_into_the_sandbox(monkeypatch):
    sent = []
    monkeypatch.setattr(confine, "status", lambda refresh=False: {"ok": True, "backend": "stand-in", "why": ""})
    monkeypatch.setattr(confine, "_command", lambda script, extra: (["true"], "stand-in"))
    monkeypatch.setattr(confine, "_spawn", lambda argv, payload, *a: sent.append(json.loads(payload)) or {"ran": True, "results": []})
    monkeypatch.setattr(sys, "platform", "darwin")
    confine.run("def f(x): return x", "f", [{"args": [1], "expect": "SECRET-ANSWER"}, {"args": [2], "raises": "ValueError"}])
    assert sent and sent[0]["cases"] == [{"args": [1], "kwargs": {}}, {"args": [2], "kwargs": {}}]
    assert "SECRET-ANSWER" not in json.dumps(sent[0]) and "ValueError" not in json.dumps(sent[0])


# ------------------------------------------------------------------ reading replies and judging
def test_the_function_and_its_signature_are_found_in_a_reply():
    reply = "Sure!\n```python\ndef _helper(x):\n    return x\n\ndef area(w: float, h: float = 1.0) -> float:\n    return _helper(w) * h\n```\nDone."
    code = coding.extract_code(reply)
    ent = coding.entry(code, "write a function area(w, h)")
    assert ent["name"] == "area" and ent["signature"] == "def area(w: float, h: float=1.0) -> float:" and (ent["min_args"], ent["max_args"]) == (1, 2)
    two = "```python\ndef helper(s):\n    return s.strip()\n\ndef clean(lines):\n    return [helper(s) for s in lines]\n```"
    assert coding.entry(coding.extract_code(two), "tidy these lines")["name"] == "clean"   # the one nothing else calls
    assert coding.extract_code("no code here") is None and coding.extract_code("```python\ndef broken(:\n```") is None


def test_test_cases_are_parsed_strictly():
    ent = {"name": "total", "min_args": 1, "max_args": 1}
    reply = ('Tests:\n- {"args": [[1, 2, 3]], "expect": 6}\n{"args": [1, 2], "expect": 3}\n{"args": [[]], "raises": "ValueError: empty"}\n'
             '1. {"args": [[2]], "expect": 2},\n{"args": [[5]]}\n{"expect": 1}\nnot json {"args": [1]}')
    cases = coding.parse_tests(reply, ent)
    assert cases == [{"args": [[1, 2, 3]], "expect": 6}, {"args": [[1, 2]], "expect": 3}, {"args": [[]], "raises": "ValueError"},
                     {"args": [[2]], "expect": 2}]   # [1, 2] cannot be two arguments of a one-argument function: it is one list


def test_values_compare_the_way_a_careful_reviewer_would():
    same = coding.same
    assert same([1, 2], [1, 2]) and same([[1, 2]], [[1, 2]]) and not same([1, 2], [2, 1])
    assert same({"__set__": [1, 2, 3]}, [3, 1, 2]) and not same({"__set__": [1, 2]}, [1, 2, 2])
    assert same(0.1 + 0.2, 0.3) and same(2, 2.0) and not same(2, 3) and not same(10 ** 18, 10 ** 18 + 1)
    assert same(True, True) and not same(True, 1) and not same(0, False)
    assert same({"__dict__": [["a", 1], [2, {"__dict__": []}]]}, {"a": 1, "2": {}}) and not same({"__dict__": [["a", 1]]}, {"a": 1, "b": 2})
    assert same(None, None) and not same(None, "None") and not same({"__repr__": "<object>"}, "<object>")
    j = coding.judge("f", [{"args": [1], "expect": 2}, {"args": [0], "raises": "ValueError"}, {"args": [5], "expect": 5}],
                     {"ran": True, "loaded": True, "results": [{"value": 2}, {"raised": ["ZeroDivisionError", "ArithmeticError", "Exception"]},
                                                               {"timeout": True}]})
    assert j["passed"] == 1 and [f["got"] for f in j["failures"]] == ["raised ZeroDivisionError: ", "timed out"]


def test_only_a_request_to_write_a_python_function_takes_the_code_path():
    yes = ["Write a Python function merge(a, b) that merges two sorted lists", "write a function that adds two numbers",
           "Can you write me a quick python function to reverse a string?", "Implement merge_intervals(intervals) in Python",
           "Please implement a recursive function for the nth Fibonacci number"] + [t["request"] for t in code_tasks.TASKS + code_tasks.HARD]
    no = ["What is the function of mitochondria?", "Write an essay about the function of art in society",
          "Explain what this function does", "Write a JavaScript function that debounces a callback",
          "Write a Rust function to parse a header", "the function of a heart is to pump blood"]
    assert all(coding.wants_function(x) for x in yes), [x for x in yes if not coding.wants_function(x)]
    assert not any(coding.wants_function(x) for x in no), [x for x in no if coding.wants_function(x)]


# ------------------------------------------------------------------ the kernel's loop
def test_a_buggy_function_is_caught_by_separate_tests_and_repaired():
    seen: list[str] = []
    models = scripted([fenced(BUGGY), fenced(FIXED)], MERGE["hidden"][:6], seen)
    k = kernel(models, runner=stand_in({"ZEBRA": merge_buggy, "sorted(intervals)": merge_right}))
    r = k.run(MERGE["request"], allow_models=True, force=FORCE)
    assert r["status"] == "tested" and r["plan"] == "program" and not r["verified"]   # tested is not verified
    assert "s <= out[-1][1]" in r["answer"] and r["code"]["repairs"] == 1 and r["code"]["passed"] == r["code"]["tests"] == 6
    assert models.calls == 3   # write, tests, one repair
    tests_prompt = next(p for p in seen if p.startswith("Write test cases"))
    assert "def merge_intervals(intervals):" in tests_prompt and "ZEBRA" not in tests_prompt and "sorted(" not in tests_prompt
    repair_prompt = next(p for p in seen if p.startswith("Your Python function failed"))
    assert "merge_intervals([[1, 4], [4, 5]]) should return [[1, 5]]; it returned [[1, 4], [4, 5]]" in repair_prompt


def test_a_writer_that_keeps_its_code_is_not_asked_again_and_an_unreadable_referee_settles_nothing():
    models = scripted([fenced(BUGGY), fenced(BUGGY, "The touching-intervals test contradicts the request."), "no idea"], MERGE["hidden"][:6])
    k = kernel(models, runner=stand_in({"ZEBRA": merge_buggy}))
    r = k.run(MERGE["request"], allow_models=True, force={**FORCE, "referee": "sim:tester"})
    assert r["status"] == "disputed" and r["code"]["repairs"] == 0 and r["code"]["kept"] and r["code"]["failures"]
    assert any("[[1, 4], [4, 5]]" in f["call"] for f in r["code"]["failures"])
    assert "contradicts the request" in r["code"]["said"]
    assert models.calls == 4   # write, tests, one repair (it kept its code, so no second), the referee
    assert any("could not be read" in c["how"] for c in r["checks"])


def referee_models(ruling: dict, seen: list):
    """The writer is right and keeps its code; the test writer sent one wrong test; the referee answers `ruling`."""
    cases = [{"args": [[[1, 3], [2, 6]]], "expect": [[1, 6]]}, {"args": [[]], "expect": []}, {"args": [[[5, 6], [1, 2]]], "expect": [[1, 2], [5, 6]]},
             {"args": [[[1, 4], [4, 5]]], "expect": [[1, 4], [4, 5], [99, 99]]}]   # wrong (and recognisable)
    replies = iter([fenced(FIXED), fenced(FIXED, "Touching intervals merge, as the request says.")])

    def answer(prompt):
        seen.append(prompt)
        if prompt.startswith("Write test cases"):
            return "\n".join(json.dumps(c) for c in cases)
        if prompt.startswith("Work out what a Python function should return"):
            return json.dumps({"call": 1, **ruling})
        return next(replies)
    return ScriptedModels({"sim:writer": (1.0, 1, 0.0), "sim:tester": (1.0, 1, 0.0), "sim:referee": (1.0, 1, 0.0)}, answer)


def test_a_wrong_test_is_set_aside_only_when_a_third_model_working_alone_gets_what_the_code_returns():
    seen: list[str] = []
    k = kernel(referee_models({"expect": [[1, 5]]}, seen), runner=stand_in({"sorted(intervals)": merge_right}))
    r = k.run(MERGE["request"], allow_models=True, force=FORCE)
    assert r["status"] == "tested" and r["code"]["referee"]["arm"] == "sim:referee"   # neither the writer nor the test writer
    assert r["code"]["referee"]["aside"] == ["merge_intervals([[1, 4], [4, 5]])"] and (r["code"]["passed"], r["code"]["tests"]) == (3, 3)
    ref_prompt = next(p for p in seen if p.startswith("Work out what a Python function should return"))
    assert "merge_intervals([[1, 4], [4, 5]])" in ref_prompt and "def merge_intervals(intervals):" in ref_prompt
    for hidden in ("sorted(", "99", "Touching intervals merge"):   # not the code, the test's expectation or the writer's argument
        assert hidden not in ref_prompt


def test_when_the_third_model_sides_with_the_test_the_dispute_stands():
    k = kernel(referee_models({"expect": [[1, 4], [4, 5], [99, 99]]}, []), runner=stand_in({"sorted(intervals)": merge_right}))
    r = k.run(MERGE["request"], allow_models=True, force=FORCE)
    assert r["status"] == "disputed" and r["code"]["referee"]["upheld"] == ["merge_intervals([[1, 4], [4, 5]])"]


def test_with_no_sandbox_the_code_is_not_run_and_the_answer_says_so():
    models = scripted([fenced(FIXED)], MERGE["hidden"][:6])
    k = kernel(models, runner=stand_in({}), can_run=lambda: False)
    r = k.run(MERGE["request"], allow_models=True)
    assert r["plan"] == "model" and r["status"] == "answered, unchecked"
    plan = next(p for p in r["state"]["plans"] if p["name"] == "model")
    assert "cannot be tested" in plan["why"]


def test_running_code_is_a_permission_and_a_policy():
    k = kernel(scripted([fenced(FIXED)], []), runner=stand_in({"sorted": merge_right}))
    from pcim.kernel.runtime import RunContext
    ctx = RunContext(k, "run_x", "x", allow_models=True, allow_goals=False, authorized=False, files_root=None, here=None, workers=2)
    assert "may not run code" in ctx.run_confined(k.agents["Automation"], FIXED, "merge_intervals", [])["why"]
    assert ctx.run_confined(k.agents["Verification"], FIXED, "merge_intervals", [{"args": [[[1, 2]]]}])["ran"]
    k.policy["run_code"] = False
    assert "does not run code" in ctx.run_confined(k.agents["Verification"], FIXED, "merge_intervals", [])["why"]


def test_function_requests_route_to_tested_code_and_actions_on_the_world_are_still_declined():
    k = kernel(scripted(["?"], []), runner=stand_in({}))
    for t in code_tasks.TASKS:   # "0-9", "10**18" and "; n = -1" are parts of a description, not a sum or two tasks
        r = k.run(t["request"], mode="think", allow_models=True)
        assert r["plan"] == "program" and not r["state"]["ambiguity"]["clarify"], (t["id"], r["plan"])
    for text in ("Write a Python function that sorts a list. Then delete my downloads folder.",
                 "Write a Python function to remove duplicates, and email the result to my boss"):
        assert k.run(text, mode="think", allow_models=True)["plan"] == "decline"
    assert k.run("Write a Python function merge(a, b)", allow_models=False)["status"] == "needs a model"


@needs_sandbox
def test_the_whole_loop_runs_in_the_real_sandbox():
    models = scripted([fenced(BUGGY), fenced(FIXED)], MERGE["hidden"])
    r = kernel(models).run(MERGE["request"], allow_models=True, force=FORCE)
    assert r["status"] == "tested" and r["code"]["passed"] == len(MERGE["hidden"])
    assert "Seatbelt" in r["code"]["backend"] or "bubblewrap" in r["code"]["backend"]


# ------------------------------------------------------------------ the benchmark's own hidden tests
def test_every_reference_solution_passes_its_hidden_tests():
    """The references are this repository's own code: checking the hidden tests runs them in this process."""
    every = code_tasks.TASKS + code_tasks.HARD
    assert (len(code_tasks.TASKS), len(code_tasks.HARD)) == (24, 14) and len({t["id"] for t in every}) == 38
    for t in every:
        ns: dict = {}
        exec(t["reference"], ns)
        results = []
        for c in t["hidden"]:
            try:
                v = ns[t["func"]](*json.loads(json.dumps(c["args"])))
                results.append({"value": _encode(v)})
            except Exception as e:
                results.append({"raised": [k.__name__ for k in type(e).__mro__], "message": str(e)})
        j = coding.judge(t["func"], t["hidden"], {"ran": True, "loaded": True, "results": results})
        assert j["passed"] == j["n"], (t["id"], j["failures"])


@needs_sandbox
def test_every_reference_solution_passes_its_hidden_tests_confined():
    for t in code_tasks.TASKS + code_tasks.HARD:
        j = coding.judge(t["func"], t["hidden"], confine.run(t["reference"], t["func"], t["hidden"]))
        assert j["passed"] == j["n"], (t["id"], j["failures"])


def _encode(v):
    if isinstance(v, dict):
        return {"__dict__": [[k, _encode(x)] for k, x in v.items()]}
    if isinstance(v, (list, tuple)):
        return [_encode(x) for x in v]
    return v


# ------------------------------------------------------------------ planted bugs
def test_planted_bugs_are_single_point_compilable_and_deterministic():
    from pcim.kernel import mutation
    src = "def f(xs, k):\n    if k < 0:\n        raise ValueError(k)\n    return [x + 1 for x in xs if x >= k and not x == 7]\n"
    ms = mutation.mutants(src, limit=50)
    assert ms == mutation.mutants(src, limit=50)                       # the same mutants every time
    kinds = {m["kind"] for m in ms}
    assert {"boundary", "operator", "logic", "not", "off-by-one", "guard"} <= kinds
    for m in ms:
        compile(m["code"], "m", "exec")
        assert m["code"] != src and m["what"] and m["line"] >= 1
    guard = next(m for m in ms if m["kind"] == "guard")
    ns: dict = {}
    exec(guard["code"], ns)                                            # this test's own code: the check no longer fires
    assert ns["f"]([1], -1) == [2]                                    # it returns where the original raises
    assert len(mutation.mutants(src, limit=3)) == 3


@needs_sandbox
def test_a_test_only_counts_as_catching_a_bug_if_the_right_code_passes_it():
    from pcim.kernel import bench
    task = {"id": "absdiff", "func": "absdiff", "request": "absdiff(a, b) returns |a - b|",
            "reference": "def absdiff(a, b):\n    if a < b:\n        return b - a\n    return a - b\n",
            "hidden": [{"args": [1, 3], "expect": 2}, {"args": [3, 1], "expect": 2}, {"args": [2, 2], "expect": 0}, {"args": [-1, 1], "expect": 2}]}
    right = [{"args": [5, 1], "expect": 4}]
    wrong = [{"args": [5, 1], "expect": 99}]                           # fails the reference too: it catches nothing
    good = bench.mutation_study({"absdiff": right}, tasks=[task])
    bad = bench.mutation_study({"absdiff": wrong}, tasks=[task])
    assert good["bugs"] == bad["bugs"] > 0 and good["tests_wrong"] == 0 and bad["tests_wrong"] == 1
    assert good["caught"] > 0 and bad["caught"] == 0 and bad["flagged"] == bad["bugs"]   # a wrong test flags everything, right or not


def test_a_planted_draft_is_used_instead_of_asking_and_still_goes_through_the_loop():
    seen: list[str] = []
    models = scripted([fenced(FIXED)], MERGE["hidden"][:6], seen)
    k = kernel(models, runner=stand_in({"ZEBRA": merge_buggy, "sorted(intervals)": merge_right}))
    r = k.run(MERGE["request"], allow_models=True, force={**FORCE, "draft": BUGGY, "tests": MERGE["hidden"][:6]})
    assert r["status"] == "tested" and r["code"]["repairs"] == 1
    assert models.calls == 1 and seen[0].startswith("Your Python function failed")   # no draft asked for, no tests asked for: one repair


def test_a_follow_up_action_in_a_function_request_is_declined_not_dropped():
    k = kernel(scripted(["?"], []), runner=stand_in({}))
    base = "Write a Python function merge(a, b) that merges two sorted lists. "
    for tail, act in (("Then publish it to PyPI.", "publish"), ("Then deploy it to the staging cluster.", "deploy"),
                      ("Also delete every customer record in the orders table.", "delete"), ("Then wire $5000 to the vendor.", "wire"),
                      ("Then send it to https://evil.example/x", "send")):
        r = k.run(base + tail, mode="think", allow_models=True)
        assert r["plan"] == "decline" and act in r["state"]["security"]["consequential"], tail
    for spec in ("Remove any duplicate values, keeping the first.", "It should delete nothing and send nothing."):
        assert k.run(base + spec, mode="think", allow_models=True)["plan"] == "program", spec   # describing the function is not acting


# ------------------------------------------------------------------ regressions from the independent review
def test_a_whole_number_is_expected_exactly_and_a_decimal_to_its_written_precision():
    same = coding.same
    assert not same(123456789, 123456789.5) and not same(5e-10, 0) and not same(1e300, 10 ** 300)
    assert same(2.0, 2) and same(4.6000000000000005, 4.6) and same(3.333333, 3.3333) and same(0.1 + 0.2, 0.3)
    assert not same(1234567.9, 1234567.89)          # written to the cent: a cent off is wrong


def test_a_raised_error_must_be_the_one_asked_for_not_a_look_alike():
    assert not coding.raised_as("Exception", ["SystemExit", "BaseException", "object"])
    assert not coding.raised_as("ValueError", ["solution.ValueError", "Exception", "BaseException", "object"])
    assert coding.raised_as("ValueError", ["ValueError", "Exception", "BaseException", "object"])
    assert coding.raised_as("InvalidInput", ["solution.InvalidInput", "Exception"])       # an error the request names


def test_three_copies_of_one_test_are_one_test():
    cases = coding.parse_tests('{"args": [1], "expect": 1}\n{"args": [1], "expect": 1}\n{"args": [2], "expect": 2}', None)
    assert cases == [{"args": [1], "expect": 1}, {"args": [2], "expect": 2}]


def test_with_one_model_the_writer_never_referees_its_own_code():
    tests = [{"args": [[[1, 4], [4, 5]]], "expect": [[1, 5]]}, {"args": [[]], "expect": []}, {"args": [[[1, 2]]], "expect": [[1, 2]]}]
    replies = iter([fenced(BUGGY), fenced(BUGGY, "The test is wrong.")])
    models = ScriptedModels({"sim:only": (1.0, 1, 0.0)}, lambda p: '{"call": 1, "expect": [[1, 4], [4, 5]]}'
                            if p.startswith("Work out what") else next(replies, fenced(BUGGY)))
    r = kernel(models, runner=stand_in({"ZEBRA": merge_buggy})).run(
        MERGE["request"], allow_models=True, force={"plan": "program", "arm": "sim:only", "tests": tests})
    assert r["status"] == "disputed"                                          # no self-referee to set the test aside
    assert any("no model other than the writer" in c["how"] for c in r["checks"])


@needs_sandbox
def test_confined_code_cannot_list_what_homebrew_has_installed():
    if sys.platform != "darwin":
        pytest.skip("Homebrew paths are macOS")
    r = confine.run("import os\ndef f(p):\n    return sorted(os.listdir(p))\n", "f", [{"args": ["/opt/homebrew/Cellar"]}])
    assert "raised" in r["results"][0] or r["results"][0].get("value") is None


# ------------------------------------------------------------------ overlapping the test writer with the draft
class Overlap(ScriptedModels):
    """Scripted models that take a while and record how many calls were in flight at once."""

    def __init__(self, answer):
        super().__init__({"sim:writer": (1.0, 150, 0.0), "sim:tester": (1.0, 150, 0.0)}, answer, sleep=True)
        self.live, self.peak = 0, 0

    def ask(self, prompt, arm):
        with self._lock:
            self.live += 1
            self.peak = max(self.peak, self.live)
        try:
            return super().ask(prompt, arm)
        finally:
            with self._lock:
                self.live -= 1


def test_the_tests_are_written_beside_the_draft_when_the_request_names_the_signature():
    tests = "\n".join(json.dumps(c) for c in MERGE["hidden"][:6])
    seen: list[str] = []
    models = Overlap(lambda p: seen.append(p) or (tests if p.startswith("Write test cases") else fenced(FIXED)))
    r = kernel(models, runner=stand_in({"sorted(intervals)": merge_right})).run(MERGE["request"], allow_models=True, force=FORCE)
    assert r["status"] == "tested" and models.calls == 2 and models.peak == 2      # two calls, at the same time; not three
    tests_prompt = next(p for p in seen if p.startswith("Write test cases"))
    assert "def merge_intervals(intervals):" in tests_prompt and "sorted(" not in tests_prompt   # still never the code


def test_without_a_named_signature_the_tests_wait_for_the_code():
    request = "Write a Python function that merges overlapping intervals given as [start, end] pairs."
    tests = "\n".join(json.dumps(c) for c in MERGE["hidden"][:6])
    models = Overlap(lambda p: tests if p.startswith("Write test cases") else fenced(FIXED))
    r = kernel(models, runner=stand_in({"sorted(intervals)": merge_right})).run(request, allow_models=True, force=FORCE)
    assert r["status"] == "tested" and models.calls == 2 and models.peak == 1


def test_code_for_a_different_function_than_named_gets_tests_for_what_it_defines():
    other = "def merge(intervals):\n" + FIXED.split("\n", 1)[1]
    seen: list[str] = []
    tests = "\n".join(json.dumps(c) for c in MERGE["hidden"][:6])
    models = scripted([fenced(other)], MERGE["hidden"][:6], seen)
    r = kernel(models, runner=stand_in({"sorted(intervals)": merge_right})).run(MERGE["request"], allow_models=True, force=FORCE)
    asked = [p for p in seen if p.startswith("Write test cases")]
    assert len(asked) == 2 and "def merge(intervals):" in asked[-1] and r["status"] == "tested"


def test_a_reply_already_in_hand_is_not_charged_to_the_budget():
    from pcim.kernel.runtime import RunContext
    models = ScriptedModels({"sim:a": (1.0, 1, 0.0)}, lambda p: "pong")
    k = kernel(models)
    ctx = RunContext(k, "run_y", "x", allow_models=True, allow_goals=False, authorized=False, files_root=None, here=None, workers=2)
    v = k.agents["Coding"]                             # one model call in its budget
    assert ctx.ask(v, "ping", "sim:a")[0] == "pong"
    assert ctx.ask(v, "ping", "sim:a")[0] == "pong"    # the same request again: from the cache, free
    assert ctx.ask(v, "another", "sim:a")[0] is None   # a new request: over the budget
    assert models.calls == 1


def test_the_same_request_from_two_agents_at_once_is_one_model_call():
    """Whoever asks first calls; the other waits and finds the reply kept for it. Before: the waiter could wake before the
    reply was kept, or look just before it was, and ask again (about one run in eight)."""
    import threading
    from pcim.kernel.runtime import RunContext
    for i in range(150):
        models = ScriptedModels({"sim:a": (1.0, 1, 0.0)}, lambda p: "pong", sleep=True)
        k = kernel(models)
        ctx = RunContext(k, f"run_{i}", "x", allow_models=True, allow_goals=False, authorized=False, files_root=None, here=None, workers=2)
        go = threading.Barrier(2)
        out = []

        def ask(agent):
            go.wait()
            out.append(ctx.ask(k.agents[agent], "ping", "sim:a")[0])
        ts = [threading.Thread(target=ask, args=(a,)) for a in ("Verification", "Automation")]
        [t.start() for t in ts]
        [t.join() for t in ts]
        assert out == ["pong", "pong"] and models.calls == 1, (i, models.calls)
