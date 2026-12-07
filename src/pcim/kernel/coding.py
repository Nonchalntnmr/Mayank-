"""Code that is run before it is trusted: writing it, testing it from the request alone, judging, repairing.

The Coding agent asks a model for a function. The Verification agent asks a different model for test cases,
working from the request and the function's signature only: it never sees the code. The cases are data
(arguments and an expected value, or the error a call must raise), not code, so nothing the test writer says
is executed. confine.run calls the function on each case's arguments in the sandbox; the expected values never
enter it. Judging happens here. A failure goes back to the model that wrote the code (Recovery), at most a few
times, and the same tests are run again.

Passing tests written this way makes code "tested": stronger than unchecked, weaker than verified, because the
tests are a model's reading of the request and can be wrong. When the code and the tests still disagree after
repair, the answer is "disputed" and both sides are shown.
"""
from __future__ import annotations

import ast
import builtins
import copy
import json
import math
import re

CODE_PROMPT = """Write Python code for the request below.

Reply with one ```python code block and nothing else. The block defines the function the request asks for, and any helpers it needs. Use only the Python standard library. The code must not read or write files, use the network, or print: it is run in a sandbox and tested.

Request: {request}"""

TESTS_PROMPT = """Write test cases for a Python function, working only from its description. You will not see its code.

Description: {request}
Signature: {signature}

Reply with {n} lines and nothing else, one JSON object per line:
{{"args": [the positional arguments, in order], "expect": the exact return value}}
or, where the description says a call must fail:
{{"args": [...], "raises": "ValueError"}}

The args list holds the arguments themselves: the call f([1, 2], 3) is {{"args": [[1, 2], 3], ...}}. Use JSON values only: lists for lists and tuples, null for None. Cover ordinary inputs and every edge case the description mentions. Test only behaviour the description specifies: do not invent requirements, such as an error for an input it says nothing about. Work out each expected value carefully, step by step in your head, before you write it."""

REPAIR_PROMPT = """Your Python function failed some tests. The tests were written by someone else from the request alone, so a test can be wrong: the request is what counts.

Request: {request}

Your code:
```python
{code}
```

{passed} of {n} tests passed. These failed:
{failures}

Fix the code so that it does what the request says. Where a failing test contradicts the request, keep the behaviour the request asks for. Reply with the complete corrected code in one ```python code block; after it, if a test contradicts the request, one line per such test saying why."""

REFEREE_PROMPT = """Work out what a Python function should return, from its description alone. You will not see its code, its tests or anyone's answer.

Description: {request}
Signature: {signature}

For each numbered call below, reply with one line of JSON and nothing else: {{"call": number, "expect": the exact return value}}, or {{"call": number, "raises": "ErrorName"}} where the description says the call must fail. Use JSON values: lists for lists and tuples, null for None. Work each one out carefully.

{calls}"""

_FENCE = re.compile(r"```[ \t]*([A-Za-z0-9_+-]*)[^\n]*\n(.*?)```", re.S)


_MODS = (r"(?:a|an|the|me|us|one|small|simple|short|quick|tiny|pure|recursive|helper|utility|clean|efficient|fast|robust|"
         r"generic|async|new|python|python3|py)")
_ASK_FN = re.compile(rf"\b(?:write|implement|create|build|make|give me|define|code up|generate|code)\s+(?:{_MODS}\s+){{0,4}}"
                     r"(?:function|def|routine)s?\b")
_ASK_SIG = re.compile(r"\b(?:write|implement|create|build|make|define|code up)\b[^.?!]*\b[a-z_][a-z0-9_]*\([^()]*\)")
_OTHER_LANGUAGE = re.compile(r"\b(?:javascript|typescript|node\.?js|java|golang|rust|c\+\+|c#|ruby|php|swift|kotlin|scala|haskell|"
                             r"sql|bash|powershell|perl|lua|matlab)\b")


def wants_function(text: str) -> bool:
    """A request to write a Python function: "write a (small, Python...) function", or a named signature with Python.
    Not "what is the function of...", not an essay about a function, not another language (only Python runs confined)."""
    t = text.lower()
    if _OTHER_LANGUAGE.search(t):
        return False
    return bool(_ASK_FN.search(t) or (re.search(r"\bpython\b", t) and _ASK_SIG.search(t)))


def request_signature(request: str) -> str | None:
    """The signature a request names ("write a function merge_intervals(intervals) that..."), as a def line, or None.
    A test writer needs only this and the request, so it can start before any code exists."""
    for m in re.finditer(r"\b([A-Za-z_][A-Za-z0-9_]*)\(([^()]*)\)", request):
        name, params = m.group(1), m.group(2).strip()
        if name in ("print", "len", "range", "str", "int", "list", "dict", "set", "tuple", "float", "round", "sorted", "max", "min", "sum", "abs"):
            continue
        try:
            tree = ast.parse(f"def {name}({params}):\n    pass\n")
        except SyntaxError:
            continue
        fn = tree.body[0]
        if fn.args.vararg or fn.args.kwarg or not all(isinstance(a, ast.arg) for a in fn.args.args):
            continue
        return f"def {name}({params}):"
    return None


def extract_code(reply: str | None) -> str | None:
    """The code in a model's reply: its longest fenced Python block that parses, or the whole reply if it parses."""
    if not reply:
        return None
    blocks = [b for lang, b in _FENCE.findall(reply) if lang.lower() in ("", "python", "py", "python3")]
    for b in sorted(blocks, key=len, reverse=True):
        if _parses(b) and "def " in b:
            return b.strip("\n") + "\n"
    return reply.strip() + "\n" if _parses(reply) and "def " in reply else None


def _parses(src: str) -> bool:
    try:
        ast.parse(src)
        return True
    except (SyntaxError, ValueError):
        return False


def entry(code: str | None, request: str = "") -> dict | None:
    """Which function the request is about, and its signature (shown to the test writer instead of the code)."""
    if not code:
        return None
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError):
        return None
    defs = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and not n.name.startswith("_")]
    defs = defs or [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    if not defs:
        return None
    named = [d for d in defs if re.search(rf"\b{re.escape(d.name)}\b", request)]
    if named:
        fn = named[0]
    else:   # the function nothing else calls: helpers come first and are called by it
        called = {n.func.id for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
        roots = [d for d in defs if d.name not in called]
        fn = (roots or defs)[-1]
    a = fn.args
    positional = a.posonlyargs + a.args
    required = len(positional) - len(a.defaults)
    bare = copy.copy(fn)
    bare.body, bare.decorator_list = [ast.Expr(ast.Constant(...))], []
    head = ast.unparse(bare)
    return {"name": fn.name, "signature": head.splitlines()[0], "min_args": required,
            "max_args": None if a.vararg else len(positional), "is_async": isinstance(fn, ast.AsyncFunctionDef)}


def parse_tests(reply: str | None, ent: dict | None = None, limit: int = 20) -> list[dict]:
    """Test cases from a reply: one JSON object per line with "args" and "expect" or "raises". Anything else is
    skipped. An args list that cannot fit the signature but would as a single argument is taken as one."""
    out, seen = [], set()
    for ln in (reply or "").splitlines():
        ln = ln.strip().rstrip(",")
        ln = re.sub(r"^(?:[-*•]|\d+[.)])\s*", "", ln)
        if not ln.startswith("{"):
            continue
        try:
            c = json.loads(ln)
        except ValueError:
            continue
        if not isinstance(c, dict) or "args" not in c or not ({"expect", "raises"} & set(c)):
            continue
        args = c["args"] if isinstance(c["args"], list) else [c["args"]]
        if ent and not _fits(len(args), ent) and _fits(1, ent):
            args = [args]
        case = {"args": args}
        if isinstance(c.get("kwargs"), dict):
            case["kwargs"] = c["kwargs"]
        if "raises" in c and c["raises"] not in (None, False):
            m = re.match(r"\s*([A-Za-z_][\w.]*)", c["raises"]) if isinstance(c["raises"], str) else None
            case["raises"] = m.group(1).split(".")[-1] if m else "Exception"   # "ValueError: bad" is a ValueError
        else:
            case["expect"] = c["expect"]
        key = json.dumps(case, sort_keys=True, default=str)
        if key in seen:   # the same test twice is one test: three copies are not three tests
            continue
        seen.add(key)
        out.append(case)
        if len(out) >= limit:
            break
    return out


def _fits(n: int, ent: dict) -> bool:
    return n >= ent["min_args"] and (ent["max_args"] is None or n <= ent["max_args"])


def _key(k) -> str:
    if isinstance(k, str):
        return k
    return json.dumps(k, sort_keys=True)


def same(got, want) -> bool:
    """Does an encoded return value (confine's encoding) equal an expected JSON value? Lists and tuples are the
    same; a set equals a list of the same items in any order; numbers within a relative 1e-6 (integers exactly);
    True is not 1; dictionary keys compare as text, since JSON keys are text."""
    if isinstance(got, dict):
        if "__set__" in got:
            return isinstance(want, list) and _same_bag(got["__set__"], want)
        if "__dict__" in got:
            if not isinstance(want, dict):
                return False
            items = {_key(k): v for k, v in got["__dict__"]}
            return len(items) == len(got["__dict__"]) == len(want) and all(_key(k) in items and same(items[_key(k)], v) for k, v in want.items())
        if "__float__" in got:
            return isinstance(want, float) and repr(want) == got["__float__"]
        return False
    if isinstance(got, bool) or isinstance(want, bool):
        return isinstance(got, bool) and isinstance(want, bool) and got == want
    if isinstance(got, (int, float)) and isinstance(want, (int, float)):
        if isinstance(want, int):   # a whole number is expected exactly: 123456789.5 is not 123456789, nor 5e-10 zero
            return got == want if isinstance(got, int) else (math.isfinite(got) and got.is_integer() and int(got) == want)
        if not math.isfinite(got) or not math.isfinite(want):
            return False
        d = _decimals(want)   # to the precision the test wrote it with ("3.3333"), else very close
        if d is not None and d <= 9:
            return abs(got - want) <= 0.5 * 10 ** -d + 1e-12 * max(1.0, abs(want))
        return math.isclose(got, want, rel_tol=1e-9, abs_tol=1e-12)
    if isinstance(got, list) and isinstance(want, list):
        return len(got) == len(want) and all(same(g, w) for g, w in zip(got, want))
    return type(got) is type(want) and got == want


def _decimals(x: float) -> int | None:
    r = repr(float(x))
    return None if "e" in r or "inf" in r or "nan" in r else len(r.split(".")[1].rstrip("0")) if "." in r else 0


_BUILTIN_ERRORS = {n for n in dir(builtins) if isinstance(getattr(builtins, n), type) and issubclass(getattr(builtins, n), BaseException)}


def raised_as(want: str, raised: list[str]) -> bool:
    """Did a call raise the error a test asks for? A built-in name means Python's own class ("Exception" is not met by
    SystemExit, "ValueError" not by a ValueError the code defines itself); any other name is the request's own error."""
    if want == "BaseException":
        return bool(raised)
    if want in _BUILTIN_ERRORS:
        return want in raised
    return any(n.split(".")[-1] == want for n in raised)


def _same_bag(got: list, want: list) -> bool:
    if len(got) != len(want):
        return False
    left = list(got)
    for w in want:
        i = next((i for i, g in enumerate(left) if same(g, w)), None)
        if i is None:
            return False
        left.pop(i)
    return True


def show(v, limit: int = 160) -> str:
    """An encoded value written the way Python would print it."""
    def r(x):
        if isinstance(x, dict):
            if "__set__" in x:
                return "{" + ", ".join(r(i) for i in x["__set__"]) + "}" if x["__set__"] else "set()"
            if "__dict__" in x:
                return "{" + ", ".join(f"{r(k)}: {r(v)}" for k, v in x["__dict__"]) + "}"
            if "__float__" in x:
                return f"float({x['__float__']!r})"
            if "__repr__" in x:
                return x["__repr__"]
            return "{" + ", ".join(f"{k!r}: {r(v)}" for k, v in x.items()) + "}"
        if isinstance(x, list):
            return "[" + ", ".join(r(i) for i in x) + "]"
        return repr(x)
    s = r(v)
    return s if len(s) <= limit else s[: limit - 3] + "..."


def call_text(func: str, case: dict) -> str:
    parts = [show(a, 80) for a in case.get("args", [])] + [f"{k}={show(v, 60)}" for k, v in (case.get("kwargs") or {}).items()]
    return f"{func}({', '.join(parts)})"


def judge(func: str, cases: list[dict], run: dict) -> dict:
    """Compare what each call did with what its case expects. Here, outside the sandbox."""
    if not run.get("ran"):
        return {"ran": False, "why": run.get("why"), "passed": 0, "n": len(cases), "failures": []}
    if not run.get("loaded"):
        return {"ran": True, "loaded": False, "error": run.get("error"), "passed": 0, "n": len(cases),
                "failures": [{"call": "loading the code", "want": "it loads", "got": run.get("error") or "it did not load"}]}
    passed, failures = 0, []
    results = run.get("results") or []
    for i, c in enumerate(cases):
        r = results[i] if i < len(results) else {}
        if "raises" in c:
            ok = raised_as(c["raises"], r.get("raised") or [])
            want = f"raises {c['raises']}"
        elif "expect" in c:
            ok = "value" in r and same(r["value"], c["expect"])
            want = show(c["expect"])
        else:   # a case with nothing to compare against passes nothing
            ok, want = False, "(no expected value was given)"
        if ok:
            passed += 1
            continue
        got = ("timed out" if r.get("timeout") else f"raised {r['raised'][0]}: {r.get('message', '')}" if "raised" in r
               else show(r["value"]) if "value" in r else "no result")
        failures.append({"call": call_text(func, c), "want": want, "got": got, "index": i, "result": r})
    return {"ran": True, "loaded": True, "passed": passed, "n": len(cases), "failures": failures, "printed": run.get("printed", "")}


def normal(src: str | None) -> str:
    """Code with blank lines and trailing spaces removed: a reply that only re-sends the same code is no repair."""
    return "\n".join(ln.rstrip() for ln in (src or "").strip().splitlines() if ln.strip())


def parse_rulings(reply: str | None, n: int) -> dict[int, dict]:
    """A referee's answers, by call number: {"expect": value} or {"raises": name}."""
    out: dict[int, dict] = {}
    for ln in (reply or "").splitlines():
        ln = re.sub(r"^(?:[-*•]|\d+[.)])\s*", "", ln.strip()).rstrip(",")
        if not ln.startswith("{"):
            continue
        try:
            c = json.loads(ln)
        except ValueError:
            continue
        if isinstance(c, dict) and isinstance(c.get("call"), int) and 1 <= c["call"] <= n and c["call"] not in out:
            if "raises" in c and c["raises"] not in (None, False):
                m = re.match(r"\s*([A-Za-z_][\w.]*)", c["raises"]) if isinstance(c["raises"], str) else None
                out[c["call"]] = {"raises": m.group(1).split(".")[-1] if m else "Exception"}
            elif "expect" in c:
                out[c["call"]] = {"expect": c["expect"]}
    return out


def agrees_with_code(ruling: dict, result: dict) -> bool:
    """Did a referee, working alone, arrive at exactly what the code did?"""
    if "expect" in ruling:
        return "value" in result and same(result["value"], ruling["expect"])
    return ruling.get("raises") in (result.get("raised") or [])


def failure_lines(j: dict, limit: int = 6) -> str:
    return "\n".join(f"- {f['call']} should {'return ' if not f['want'].startswith('raises') else ''}{f['want']}; it {_did(f['got'])}"
                     for f in j["failures"][:limit])


def _did(got: str) -> str:
    return got if got.startswith(("raised", "timed out")) else f"returned {got}" if got != "no result" else "gave no result"


def after_code(reply: str | None, limit: int = 400) -> str:
    """What a model said after its code (why it thinks a test is wrong, say)."""
    if not reply:
        return ""
    tail = reply.rsplit("```", 1)[-1] if reply.count("```") >= 2 else ""
    return " ".join(tail.split())[:limit]


def present(code: str) -> str:
    return "```python\n" + code.rstrip("\n") + "\n```"
