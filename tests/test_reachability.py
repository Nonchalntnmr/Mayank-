"""Code and docs do not drift apart unnoticed (whole-system audit, 2026-12-23).

- **Reachability.** Every module under src/pcim is reachable from a real entry point: a console script in
  pyproject, or a module that scripts/ or experiments/ use. Reachable means through imports, `importlib` names, or
  a file a module starts by path. A module nothing reaches must be listed below, with the reason. The test fails on a
  new one, and on a listed one that has since been wired in or removed, so the list stays honest.
- **pyproject.** Every `src/pcim/…py` file named in pyproject exists, and every console script points at a function
  that does.
"""
import ast
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"

# module: why nothing reaches it. Remove the line when that changes.
KNOWN_UNREACHED = {
    "pcim.acceptance_http": "offline security acceptance harness (F02/F03), run by tests/test_acceptance_v1.py",
    "pcim.acceptance_v1": "offline acceptance evidence verifier, run by tests/test_acceptance_v1.py",
    "pcim.answer_receipt": "NOT WIRED: built and tested, no CLI, API or page calls it; wire it or remove it",
    "pcim.intent_monitor": "NOT WIRED: used only by answer_receipt; wire it or remove it",
}


def _modules() -> dict[str, Path]:
    out = {}
    for f in (SRC / "pcim").rglob("*.py"):
        name = ".".join(f.relative_to(SRC).with_suffix("").parts)
        out[name[: -len(".__init__")] if name.endswith(".__init__") else name] = f
    return out


def _imports(f: Path, modname: str) -> set[str]:
    pkg = modname if f.name == "__init__.py" else modname.rsplit(".", 1)[0]
    out: set[str] = set()
    for n in ast.walk(ast.parse(f.read_text())):
        if isinstance(n, ast.Import):
            out |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            if n.level:
                base = pkg.split(".")
                base = base[: len(base) - (n.level - 1)]
                b = ".".join(base + ([n.module] if n.module else []))
            else:
                b = n.module or ""
            out |= {b} | {f"{b}.{a.name}" for a in n.names}
        elif isinstance(n, ast.Constant) and isinstance(n.value, str):
            if re.fullmatch(r"pcim(\.\w+)+", n.value):            # importlib.import_module("pcim.x"), "-m pcim.x"
                out.add(n.value)
            elif re.fullmatch(r"\w+\.py", n.value):              # a sibling started by path: with_name("x.py")
                out.add(f"{pkg}.{n.value[:-3]}")
    return out


def _reached() -> tuple[set[str], dict[str, Path]]:
    mods = _modules()
    edges = {name: _imports(f, name) - {name} for name, f in mods.items()}
    roots: set[str] = set()
    for d in ("scripts", "experiments"):
        for f in (ROOT / d).rglob("*.py"):
            try:
                roots |= _imports(f, "x.y")
            except SyntaxError:
                continue
        for f in (ROOT / d).rglob("*.sh"):
            roots |= set(re.findall(r"pcim(?:\.\w+)+", f.read_text()))
    py = tomllib.loads((ROOT / "pyproject.toml").read_text())
    roots |= {v.split(":")[0] for v in py["project"].get("scripts", {}).values()}

    def resolve(m: str) -> set[str]:
        parts = m.split(".")
        for i in range(len(parts), 0, -1):
            c = ".".join(parts[:i])
            if c in mods:
                return {c} | {".".join(parts[:j]) for j in range(1, i) if ".".join(parts[:j]) in mods}
        return set()
    seen: set[str] = set()
    todo = [x for r in roots for x in resolve(r)]
    while todo:
        m = todo.pop()
        if m not in seen:
            seen.add(m)
            todo += [x for e in edges.get(m, ()) for x in resolve(e) if x not in seen]
    return seen, mods


def test_every_module_is_reachable_or_listed_with_its_reason():
    seen, mods = _reached()
    unreached = {m for m in mods if m not in seen and not m.endswith("__main__")}
    new = sorted(unreached - set(KNOWN_UNREACHED))
    assert not new, f"modules nothing reaches (wire them in, or list them with the reason): {new}"
    stale = sorted(m for m in KNOWN_UNREACHED if m not in unreached)
    assert not stale, f"listed as unreached but now reached or gone (remove them from KNOWN_UNREACHED): {stale}"


def test_files_and_scripts_named_in_pyproject_exist():
    text = (ROOT / "pyproject.toml").read_text()
    missing = [p for p in re.findall(r"src/pcim/[\w/]+\.py", text) if not (ROOT / p).is_file()]
    assert not missing, f"pyproject names files that do not exist: {missing}"
    for name, target in tomllib.loads(text)["project"]["scripts"].items():
        mod, func = target.split(":")
        f = SRC / Path(*mod.split(".")).with_suffix(".py")
        f = f if f.is_file() else SRC / Path(*mod.split(".")) / "__init__.py"
        assert f.is_file(), f"console script {name} points at a missing module {mod}"
        assert re.search(rf"^def {func}\(", f.read_text(), re.M), f"console script {name}: {mod} has no {func}()"
