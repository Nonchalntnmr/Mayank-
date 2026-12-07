"""Planted bugs: how often do tests written from the request alone catch a real mistake?

The live code studies found nothing to catch: the writer's first drafts were right. To measure catching anyway, this
module plants the kind of single-point mistakes people and models make into a correct reference solution:
- a boundary: `<` for `<=`, `>` for `>=`, `==` for `!=`;
- an operator: `+` for `-`, `//` for `/`, `%` for `//`, `*` for `+`;
- a condition: `and` for `or`, a dropped `not`;
- an off-by-one: a whole number one too high or one too low;
- a missing check: a validation that raises, never raising.

A mutant counts as a real bug only if the problem's hidden tests catch it. Some mutants behave exactly like the
original, and some differ only where the request says nothing; neither is a bug. Each mutant is one change at one
place, so the line it changed can be named. The mutants are this repository's own code, run confined like any
other.
"""
from __future__ import annotations

import ast

_COMPARE = {ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt, ast.Eq: ast.NotEq, ast.NotEq: ast.Eq}
_ARITH = {ast.Add: ast.Sub, ast.Sub: ast.Add, ast.FloorDiv: ast.Div, ast.Mult: ast.Add, ast.Mod: ast.FloorDiv}
_LOGIC = {ast.And: ast.Or, ast.Or: ast.And}
_SYMBOL = {ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">=", ast.Eq: "==", ast.NotEq: "!=", ast.Add: "+", ast.Sub: "-",
           ast.FloorDiv: "//", ast.Div: "/", ast.Mult: "*", ast.Mod: "%", ast.And: "and", ast.Or: "or"}
KINDS = {"boundary": "a comparison's boundary", "operator": "an arithmetic operator", "logic": "and/or swapped",
         "not": "a dropped not", "off-by-one": "a number one too high or too low", "guard": "a missing validation check"}


def _sites(tree: ast.AST) -> list[tuple]:
    """Every place a single mutation can be made, in a stable order."""
    out = []
    for node in ast.walk(tree):
        at = (getattr(node, "lineno", 0), getattr(node, "col_offset", 0))
        if isinstance(node, ast.Compare):
            out += [(at, "boundary", i) for i, op in enumerate(node.ops) if type(op) in _COMPARE]
        elif isinstance(node, ast.BinOp) and type(node.op) in _ARITH:
            out.append((at, "operator", None))
        elif isinstance(node, ast.BoolOp) and type(node.op) in _LOGIC:
            out.append((at, "logic", None))
        elif isinstance(node, ast.Constant) and type(node.value) is int and abs(node.value) <= 100_000:
            out += [(at, "off-by-one", 1), (at, "off-by-one", -1)]
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            out.append((at, "not", None))
        elif isinstance(node, ast.If) and len(node.body) == 1 and isinstance(node.body[0], ast.Raise) and not node.orelse:
            out.append((at, "guard", None))
    return out


def _nodes(tree: ast.AST) -> list[ast.AST]:
    """The nodes _sites visits, in the same order, so a site can be found again in a fresh copy of the tree."""
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Compare):
            out += [node for op in node.ops if type(op) in _COMPARE]
        elif isinstance(node, ast.BinOp) and type(node.op) in _ARITH:
            out.append(node)
        elif isinstance(node, ast.BoolOp) and type(node.op) in _LOGIC:
            out.append(node)
        elif isinstance(node, ast.Constant) and type(node.value) is int and abs(node.value) <= 100_000:
            out += [node, node]
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            out.append(node)
        elif isinstance(node, ast.If) and len(node.body) == 1 and isinstance(node.body[0], ast.Raise) and not node.orelse:
            out.append(node)
    return out


def _replace(tree: ast.AST, old: ast.AST, new: ast.AST) -> None:
    for parent in ast.walk(tree):
        for field, value in ast.iter_fields(parent):
            if value is old:
                setattr(parent, field, new)
                return
            if isinstance(value, list) and any(v is old for v in value):
                value[next(i for i, v in enumerate(value) if v is old)] = new
                return


def mutants(src: str, limit: int = 16) -> list[dict]:
    """Single-point mutants of `src`: {"kind", "what", "line", "code"}, at most `limit`, spread evenly over the code."""
    try:
        sites = _sites(ast.parse(src))
    except SyntaxError:
        return []
    lines = src.splitlines()
    out = []
    for k, (at, kind, arg) in enumerate(sites):
        tree = ast.parse(src)
        node = _nodes(tree)[k]
        if kind == "boundary":
            old = type(node.ops[arg])
            node.ops[arg] = _COMPARE[old]()
            what = f"{_SYMBOL[old]} became {_SYMBOL[_COMPARE[old]]}"
        elif kind == "operator":
            old = type(node.op)
            node.op = _ARITH[old]()
            what = f"{_SYMBOL[old]} became {_SYMBOL[_ARITH[old]]}"
        elif kind == "logic":
            old = type(node.op)
            node.op = _LOGIC[old]()
            what = f"{_SYMBOL[old]} became {_SYMBOL[_LOGIC[old]]}"
        elif kind == "off-by-one":
            what = f"{node.value} became {node.value + arg}"
            node.value = node.value + arg
        elif kind == "not":
            _replace(tree, node, node.operand)
            what = "a not was dropped"
        else:
            node.test = ast.Constant(False)
            what = "a check that raises never fires"
        ast.fix_missing_locations(tree)
        try:
            code = ast.unparse(tree)
            compile(code, "mutant.py", "exec")
        except (SyntaxError, ValueError):
            continue
        line = at[0]
        out.append({"kind": kind, "what": what, "line": line,
                    "at": lines[line - 1].strip()[:100] if 0 < line <= len(lines) else "", "code": code})
    if len(out) > limit:
        step = len(out) / limit
        out = [out[int(i * step)] for i in range(limit)]
    return out
