"""Docs may only cite evidence that exists.

`docs/CI_SECURITY_MODEL.md` calls a threat "controlled" only where code enforces a rule and a
named test exercises it. Other docs cite tests and files the same way. If a cited test is
renamed or deleted, or a cited file is removed, the claim silently loses its evidence. This
test checks every backticked citation in `docs/**/*.md`, `experiments/**/*.md` and `README.md`:

* a test name (`test_x`, `test_x[param]`, `tests/f.py::test_x`) must be a `def test_x` under
  `tests/` (in that file, when the file is given);
* a repo-relative path starting `src/`, `tests/`, `scripts/`, `experiments/` or `docs/` must exist
  (`:line`, `#anchor` and `::name` suffixes are stripped; globs and `<placeholders>` are skipped).

Failures name the document, the line and the missing citation. Fix the citation if the thing
was renamed. If the evidence is gone, change the wording to say so; do not invent a stand-in.
"""

import ast
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PATH_PREFIXES = ("src/", "tests/", "scripts/", "experiments/", "docs/")

# (document, citation) -> one-line reason. Only for documents describing files deleted since,
# or documents whose owner is editing them. Keep this small; current docs get no exemptions.
ALLOWLIST: dict[tuple[str, str], str] = {
    ("docs/SECURITY_V1_INTEGRATION.md", "test_confinement"): "a workspace setting name, not a test",
    ("docs/release/INSTALL.md", "test_sandbox"): "a line name in `alter doctor` output, not a test",
    ("docs/CI_BENCHMARKS.md", "src/sharpe.py"): "file of the synthetic toy repo the benchmark ran on",
    ("docs/MILESTONE1_RESULTS.md", "src/sharpe.py"): "file of the synthetic toy repo the run used",
    ("docs/TEST_STRATEGY.md", "src/sharpe.py"): "file of the synthetic toy repo the run used",
    ("docs/EXISTING_SYSTEM_AUDIT.md", "docs/THREAT_MODEL.md"): "historical audit; file replaced by CI_SECURITY_MODEL.md",
    ("docs/release/HUMAN_EVAL.md", "experiments/human_eval/SEALED.txt"): "planned file, text says it does not exist yet",
    ("docs/release/HUMAN_EVAL.md", "experiments/human_eval/tasks.md"): "planned file, text says not yet written",
    ("docs/release/PILOT.md", "experiments/pilot"): "future export location, created when the pilot runs",
    ("docs/release/PILOT.md", "experiments/pilot/DEVIATIONS.md"): "future file, created when the pilot runs",
    ("docs/release/SAFETY_AUDIT_0.3.0a1.md", "tests/test_repl.py"): "cites a file on local agent branches, not main",
}

SPAN = re.compile(r"`([^`\n]+)`")
# \w, not [a-z0-9_]: a test may be named with capitals (test_demo_A_…), and its citation is checked too
TEST_CITE = re.compile(r"^(?:(?P<file>[\w./-]+\.py)::)?(?P<name>test_\w+)(?:\[.*\])?(?:\(\))?$")


def _doc_files() -> list[Path]:
    files = sorted((ROOT / "docs").rglob("*.md")) + sorted((ROOT / "experiments").rglob("*.md"))
    files.append(ROOT / "README.md")
    return [f for f in files if f.is_file()]


def _test_functions() -> dict[str, set[str]]:
    """Map each tests/ file (repo-relative) to the `test_*` function names it defines."""
    found: dict[str, set[str]] = {}
    for f in sorted((ROOT / "tests").rglob("*.py")):
        tree = ast.parse(f.read_text(encoding="utf-8"), filename=str(f))
        names = {
            n.name
            for n in ast.walk(tree)
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith("test_")
        }
        found[f.relative_to(ROOT).as_posix()] = names
    return found


def _spans(doc: Path):
    """Yield (line number, backticked text), skipping fenced code blocks."""
    fenced = False
    for no, line in enumerate(doc.read_text(encoding="utf-8").splitlines(), 1):
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
            continue
        if fenced:
            continue
        for m in SPAN.finditer(line):
            yield no, m.group(1).strip()


def _path_of(text: str) -> str | None:
    """The repo-relative path a span cites, or None if it is not a bare path citation."""
    if not text.startswith(PATH_PREFIXES) or re.search(r"[\s*<>{}$]", text):
        return None
    text = text.split("::")[0].split("#")[0]
    text = re.sub(r":\d+(?:[-,]\d+)*$", "", text)
    return text.rstrip(".,;)/") or None


def collect():
    """Return (test citations, path citations), each a list of (doc, line, text, extra)."""
    tests, paths = [], []
    for doc in _doc_files():
        rel = doc.relative_to(ROOT).as_posix()
        for no, text in _spans(doc):
            m = TEST_CITE.match(text)
            if m:
                tests.append((rel, no, text, (m.group("file"), m.group("name"))))
                if m.group("file"):
                    p = _path_of(m.group("file"))
                    if p:
                        paths.append((rel, no, text, p))
                continue
            p = _path_of(text)
            if p:
                paths.append((rel, no, text, p))
    return tests, paths


def _missing_tests() -> list[str]:
    defined = _test_functions()
    every = set().union(*defined.values())
    out = []
    for doc, no, text, (file, name) in collect()[0]:
        if (doc, text) in ALLOWLIST:
            continue
        if file:
            ok = name in defined.get(file if "/" in file else f"tests/{file}", set())
        else:
            ok = name in every
        if not ok:
            where = f"in {file}" if file else "under tests/"
            out.append(f"{doc}:{no}: cites test `{text}`, but no `def {name}` exists {where}")
    return out


def _missing_paths() -> list[str]:
    out = []
    for doc, no, text, path in collect()[1]:
        if (doc, text) in ALLOWLIST or (doc, path) in ALLOWLIST:
            continue
        if not (ROOT / path).exists():
            out.append(f"{doc}:{no}: cites path `{path}`, which does not exist")
    return out


def test_every_cited_test_exists():
    missing = _missing_tests()
    assert not missing, "docs cite tests that do not exist:\n" + "\n".join(missing)


def test_every_cited_path_exists():
    missing = _missing_paths()
    assert not missing, "docs cite files that do not exist:\n" + "\n".join(missing)


def test_the_guard_finds_citations():
    """The collector must keep seeing the security model's citations (a regex rot guard)."""
    tests, paths = collect()
    assert any(d == "docs/CI_SECURITY_MODEL.md" for d, *_ in tests)
    assert len(tests) >= 20 and len(paths) >= 20


def test_allowlist_entries_are_justified_and_live():
    tests, paths = collect()
    live = {(d, t) for d, _, t, _ in tests} | {(d, p) for d, _, _, p in paths}
    for (doc, cite), reason in ALLOWLIST.items():
        assert reason.strip(), f"allowlist entry ({doc}, {cite}) needs a reason"
        assert doc != "docs/CI_SECURITY_MODEL.md", "the security model gets no exemptions"
        assert (doc, cite) in live, f"allowlist entry ({doc}, {cite}) matches no citation; remove it"
