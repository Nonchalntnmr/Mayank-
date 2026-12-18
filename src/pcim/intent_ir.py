"""IntentIR: a typed, validated, inspectable view of a compiled intent. It wraps; it replaces nothing.

The intent compiler (intent_compiler.py) already produces a typed spec as a dict: `validate` normalizes the
model's JSON, `preserve` restores requested actions the model dropped, `topo_levels` checks the graph and
`gate` decides ready | clarify | approval | blocked. Those stay the source of truth. This module reads the stored
plan record and builds frozen dataclasses around it, adding what the dict does not say: preferences, context,
capabilities, an execution budget, a risk policy, the permissions each step needs, the checks that would verify
each outcome, and a classification of every ambiguity as material (asked) or resolvable (assumed, recorded).

Rules this module keeps (docs/omega/02_intent.md):
- No model call, no clock, no randomness in the hashed body: the same record gives the same `ir_sha`.
- Anything that grants something (budget, risk ceiling, permissions granted) comes from code or stored grants,
  never from the model. A model field of that name is ignored and flagged.
- The IR never decides. `decision` is recomputed by `intent_compiler.gate`; the ambiguity partition mirrors the
  gate's own branches, and `validate_ir` checks the two cannot drift apart (rule C2).
- A build that fails never blocks the plan: `attach` records `ir_error` and moves on.
- Integrity has two layers, said plainly. `ir_sha` is an unkeyed hash: it detects corruption and careless edits,
  but anyone who can edit the record can recompute it. `rec["ir_mac"]` is a keyed seal made with the person's
  store key; `verify_record` checks it, and a forged IR cannot pass without that key. `spec_sha` binds the IR to
  the executable spec, so editing the spec (what runs) is reported by `check_against_record` (C6).
"""

from __future__ import annotations

import copy
import dataclasses
import hashlib
import json
import math
import random
import typing
from dataclasses import dataclass

from . import intent_compiler as ic
from .work_contracts import RunLimits

IR_VERSION = 1
SOURCES = ("request", "notes", "profile", "assumed")
MODEL_GRANT_FIELDS = ("budget", "risk_tolerance", "risk", "permissions", "limits", "autonomy")


class IRError(ValueError):
    def __init__(self, violations: list):
        self.violations = list(violations)
        super().__init__("; ".join(f"{v.code} {v.path}: {v.message}" for v in self.violations[:6]))


@dataclass(frozen=True)
class Violation:
    code: str
    path: str
    message: str


@dataclass(frozen=True)
class Reading:
    goal: str
    p: float | None


@dataclass(frozen=True)
class Objective:
    id: str                      # the plan record id: the root every downstream record links back to
    request: str                 # the person's words (rec["text"])
    request_sha: str             # sha256(request + "\n" + answers)
    goal: str
    readings: tuple[Reading, ...]
    parent: str | None
    answers: str | None


@dataclass(frozen=True)
class Outcome:
    id: str
    text: str
    kind: str                    # deliverable | external_action | destructive_change
    by: str                      # ci | ci_with_approval | you
    quote: str
    done_when: str
    restored: bool
    served_by_steps: tuple[str, ...]


@dataclass(frozen=True)
class Constraint:
    text: str
    source: str                  # request | notes | profile | assumed
    item_ids: tuple[str, ...]
    hard: bool = True            # absent means hard: the fail-safe reading


@dataclass(frozen=True)
class Preference:
    text: str
    source: str                  # profile | notes
    item_ids: tuple[str, ...]


@dataclass(frozen=True)
class ContextRef:
    kind: str                    # memory | project | workspace | answer | parent_plan
    ref: str
    memory_kind: str | None


@dataclass(frozen=True)
class Capability:
    name: str
    available: bool
    basis: str


@dataclass(frozen=True)
class Prerequisite:
    text: str
    resolved_by: str | None      # a step id, or None
    status: str                  # in_plan | assumed | unchecked


@dataclass(frozen=True)
class Assumption:
    id: str
    text: str
    confidence: float | None
    consequential: bool
    about: tuple[str, ...]
    cls: str                     # always "resolvable": a material one is an Ambiguity, not an Assumption
    basis: str                   # low_stakes | confident | person_owned | answered | readable_in_project


@dataclass(frozen=True)
class Ambiguity:
    id: str
    kind: str                    # reading | assumption | conflict | reference | empty | prerequisite
    cls: str                     # material | resolvable
    why: str
    resolution: str              # asked | surfaced | assumed | read_to_resolve | person_owns | deferred_after_answer
    question: str | None = None
    outcome_delta: str | None = None   # what would differ; empty until the model is asked for it
    voi: float | None = None           # recorded for inspection only; it never overrides the gate


@dataclass(frozen=True)
class Budget:
    limits: RunLimits
    max_cost_usd: float | None
    max_input_tokens: int | None
    estimate: dict | None        # kernel.decide.simulate under default priors, labelled so
    source: str                  # default | grant | goal | caller


@dataclass(frozen=True)
class RiskPolicy:
    ceiling: str | None          # low | medium | None (None: every consequential action asks)
    autonomy_mode: str
    source: str                  # workspace | default
    external_actions: str = "never"


@dataclass(frozen=True)
class Permission:
    name: str                    # read | write | run_tests | person_action | provider:<v> | memory:<kind>
    needed_by: tuple[str, ...]
    granted: bool | None         # None: decided per call at the governor, or the person's own action


@dataclass(frozen=True)
class Check:
    id: str
    outcome_id: str
    kind: str                    # tests_pass | file_changed | person_marks | none
    text: str
    machine_checked: bool


@dataclass(frozen=True)
class Node:
    id: str                      # "step:<id>" | "outcome:<id>" | "check:<id>"
    kind: str
    step_kind: str | None
    depends_on: tuple[str, ...]
    serves: tuple[str, ...]
    level: int | None
    text: str = ""               # a step's action, an outcome's text, a check's criterion


@dataclass(frozen=True)
class ExecGraph:
    nodes: tuple[Node, ...]
    levels: tuple[tuple[str, ...], ...]      # equals intent_compiler.topo_levels over the steps
    execution_mode: str                      # contract: one session; step: one session per step


@dataclass(frozen=True)
class IntentIR:
    version: int
    objective: Objective
    outcomes: tuple[Outcome, ...]
    constraints: tuple[Constraint, ...]
    preferences: tuple[Preference, ...]
    context: tuple[ContextRef, ...]
    capabilities: tuple[Capability, ...]
    prerequisites: tuple[Prerequisite, ...]
    graph: ExecGraph
    assumptions: tuple[Assumption, ...]
    ambiguities: tuple[Ambiguity, ...]
    budget: Budget
    risk: RiskPolicy
    permissions: tuple[Permission, ...]
    success: tuple[str, ...]
    verification: tuple[Check, ...]
    withdrawn: tuple[str, ...]
    decision: str                            # recomputed by intent_compiler.gate
    flags: tuple[str, ...]
    spec_sha: str = ""                       # digest of the executable spec this IR describes (rule C6)
    ir_sha: str = ""

    def body(self) -> dict:
        d = dataclasses.asdict(self)
        d.pop("ir_sha")
        return d

    def compute_sha(self) -> str:
        return hashlib.sha256(json.dumps(self.body(), sort_keys=True, separators=(",", ":")).encode()).hexdigest()

    def as_dict(self) -> dict:
        return json.loads(json.dumps(dataclasses.asdict(self)))     # JSON-shaped: what the record stores

    @classmethod
    def from_dict(cls, d: dict) -> "IntentIR":
        return _load(cls, d)

    def checked(self) -> "IntentIR":
        v = validate_ir(self)
        if v:
            raise IRError(v)
        return self


def spec_digest(spec: dict) -> str:
    """Digest of the spec `plan_exec` executes (steps, outcomes, levels, gate inputs): the IR is bound to it."""
    return hashlib.sha256(json.dumps(spec, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


def _load(tp, v):
    """Rebuild nested frozen dataclasses and tuples from `asdict` output."""
    if v is None:
        return None
    origin = typing.get_origin(tp)
    if dataclasses.is_dataclass(tp) and isinstance(v, dict):
        hints = typing.get_type_hints(tp)
        return tp(**{f.name: _load(hints[f.name], v[f.name]) for f in dataclasses.fields(tp) if f.name in v})
    if origin is tuple:
        args = [a for a in typing.get_args(tp) if a is not Ellipsis]
        return tuple(_load(args[0] if args else typing.Any, x) for x in v)
    if origin in (typing.Union, getattr(__import__("types"), "UnionType", None)):
        rest = [a for a in typing.get_args(tp) if a is not type(None)]
        return _load(rest[0], v) if len(rest) == 1 else v
    return v


# ---------------------------------------------------------------------- ambiguity partition
def _s(x, n=300):
    return " ".join(str(x).split())[:n]


def partition(spec: dict, request: str | None, after_answer: bool) -> tuple[list[Ambiguity], list[Assumption]]:
    """Every ambiguity in the spec, as material or resolvable. It follows `intent_compiler.gate` branch for
    branch (the same predicates, the same constants), so that "material and asked" is non-empty exactly when
    the gate says clarify. `validate_ir` and the tests check that, on fixed and on generated specs."""
    outs = spec.get("outcomes") or []
    steps = spec.get("steps") or []
    ci_work = any(o.get("by") != "you" and o["kind"] == "deliverable" for o in outs)
    has_cons = any(o["kind"] in ("external_action", "destructive_change") and (o.get("by") != "you" or not ci_work)
                   for o in outs)
    defer = after_answer and not has_cons and bool(steps or outs)
    amb: list[Ambiguity] = []
    assumed: list[Assumption] = []

    def add(kind, cls, why, resolution, question=None):
        amb.append(Ambiguity(f"m{len(amb) + 1}" if cls == "material" else f"r{len(amb) + 1}", kind, cls,
                             _s(why), resolution, question))

    interps = spec.get("interpretations") or []
    top = interps[0]["p"] if interps and interps[0]["p"] is not None else None
    second = interps[1]["p"] if len(interps) > 1 and interps[1]["p"] is not None else 0.0
    fires = None
    if top is None and len(interps) > 1:
        fires = "several readings of the request, none with a probability"
    elif top is not None and top < ic.GOAL_MIN_P:
        fires = f"the most likely reading has p={top:.2f} (< {ic.GOAL_MIN_P})"
    elif top is not None and len(interps) > 1 and top - second < ic.GOAL_MIN_MARGIN:
        fires = f"two readings are close (p={top:.2f} vs {second:.2f})"
    if fires:
        q = (spec.get("questions") or [None])[0] or (
            "Did you mean: " + " — or — ".join(i["goal"] for i in interps[:3]) + "?" if len(interps) > 1 else None)
        if defer:
            add("reading", "resolvable", fires + " (the person has answered once)", "deferred_after_answer", q)
        else:
            add("reading", "material", fires, "asked", q)

    risky = [a for a in spec.get("assumptions", []) if a["consequential"]
             and (a["confidence"] is None or a["confidence"] < ic.ASSUMPTION_MIN_CONF)]
    mine = {o["id"] for o in outs if o.get("by") == "you"}
    theirs = [a for a in risky if a.get("about") and set(a["about"]) <= mine]
    risky = [a for a in risky if a not in theirs]
    n = 0

    def mk(a, basis):
        nonlocal n
        n += 1
        return Assumption(f"a{n}", _s(a["text"]), a["confidence"], bool(a["consequential"]),
                          tuple(a.get("about") or ()), "resolvable", basis)

    for a in spec.get("assumptions", []):
        if a in theirs:
            assumed.append(mk(a, "person_owned"))
        elif a in risky:
            if defer:
                assumed.append(mk(a, "answered"))
            else:
                conf = "unknown" if a["confidence"] is None else format(a["confidence"], ".2f")
                add("assumption", "material", f"consequential assumption at confidence {conf}: {a['text']}", "asked",
                    f"Is this right: {a['text']}?")
        else:
            assumed.append(mk(a, "confident" if a["consequential"] else "low_stakes"))

    if request and not after_answer:
        from .router import signals
        sig = signals(request)
        if sig["dangling_reference"]:
            add("reference", "material", f"refers to something CI was not given: “{sig['dangling_reference']}”", "asked")
        elif sig["no_task"]:
            add("reference", "material", "there is nothing specific to do yet", "asked")
        elif sig["placeholder"]:
            add("reference", "material", f"a placeholder stands where the object should be: “{sig['placeholder']}”",
                "asked")
    for c in spec.get("conflicts") or []:
        if after_answer:
            add("conflict", "resolvable", f"conflicting constraints, already asked once: {c}", "deferred_after_answer")
        else:
            add("conflict", "material", f"conflicting constraints: {c}", "asked")
    if not steps and not outs:
        add("empty", "material", "the plan has no steps", "asked", "What should the result be?")
    return amb, assumed


def _prerequisites(spec: dict) -> tuple[list[Prerequisite], list[Ambiguity], list[Assumption]]:
    steps = spec.get("steps") or []
    has_read = any(s["kind"] == "read" for s in steps)
    consequential = any(s["kind"] in ("run", "write", "external") for s in steps)
    sw = [(s["id"], ic._content_words(s["action"])) for s in steps]
    prereqs, amb, asm = [], [], []
    for i, text in enumerate(spec.get("dependencies") or []):
        pw = ic._content_words(text)
        need = min(2, len(pw))
        hit = next((sid for sid, w in sw if need and len(pw & w) >= need), None)
        if hit:
            prereqs.append(Prerequisite(_s(text), hit, "in_plan"))
        elif has_read:
            prereqs.append(Prerequisite(_s(text), None, "assumed"))
            asm.append(Assumption(f"aP{i + 1}", _s(f"prerequisite holds: {text}"), None, False, (), "resolvable",
                                  "readable_in_project"))
        else:
            prereqs.append(Prerequisite(_s(text), None, "unchecked"))
            if consequential:    # surfaced, not asked: the gate does not ask about prerequisites
                amb.append(Ambiguity(f"mP{i + 1}", "prerequisite", "material",
                                     _s(f"prerequisite nothing in the plan produces or reads: {text}"), "surfaced"))
            else:
                amb.append(Ambiguity(f"rP{i + 1}", "prerequisite", "resolvable", _s(f"unchecked prerequisite: {text}"),
                                     "assumed"))
    return prereqs, amb, asm


# ---------------------------------------------------------------------- build
_PERMISSION_OF = {"read": "read", "write": "write", "run": "run_tests", "external": "person_action"}


def _checks(outcomes: list[dict], steps: list[dict], ws: dict | None) -> list[Check]:
    out, n = [], 0

    def add(oid, kind, text, machine):
        nonlocal n
        n += 1
        out.append(Check(f"c{n}", oid, kind, _s(text), machine))

    can_tests = bool((ws or {}).get("can_run_tests"))
    for o in outcomes:
        if o.get("by") == "you":
            add(o["id"], "person_marks", f"you mark it done: {o['text']}", True)
            continue
        served = [s for s in steps if o["id"] in s.get("serves", [])]
        machine = False
        if can_tests:
            add(o["id"], "tests_pass", "the project's tests pass after the last change", True)
            machine = True
        if any(s["kind"] == "write" for s in served) or (not served and any(s["kind"] == "write" for s in steps)):
            add(o["id"], "file_changed", "a file the plan changes actually changed", True)
            machine = True
        if o.get("done_when"):
            add(o["id"], "none", o["done_when"], False)    # the model's criterion: kept, never machine-checked
        elif not machine:
            add(o["id"], "none", o["text"], False)
    return out


def _estimate(spec: dict) -> dict | None:
    steps = spec.get("steps") or []
    if not steps:
        return None
    from .kernel import decide
    by = {s["id"]: s for s in steps}
    stages = [[decide.StepEst(sid) for sid in lvl if sid in by] for lvl in spec["levels"]]
    r = decide.simulate(stages, random.Random(0), n=200)
    return {"label": "prior", "n": r["n"], "seed": 0, **{k: round(float(r[k]), 6) for k in ("p", "ms_p50", "ms_p95", "cost")}}


def build_ir(rec: dict, *, workspace: dict | None = None, workspace_known: bool = False, mode: str = "collaborative",
             risk_ceiling: str | None = None, limits: RunLimits | None = None, budget_source: str = "default",
             memory_kinds: dict | None = None, memory_texts: dict | None = None, estimate: bool = True,
             model_fields: set | frozenset | None = None) -> IntentIR:
    """Pure: the same arguments give the same IR (same `ir_sha`). `workspace_known` says `workspace=None` means
    "no authorized folder" rather than "not looked up"; only then are permissions judged against it."""
    spec0 = rec.get("spec")
    if not spec0:
        raise IRError([Violation("V0", "spec", "the plan record has no spec (an invalid plan has no IR)")])
    spec = copy.deepcopy(spec0)
    request = rec.get("text") or ""
    answers = rec.get("answers")
    after = bool(answers)
    if request:
        ic.preserve(spec, request, answers)     # a no-op on a compiled record (it is flagged `_preserved_for`)
    flags = list(spec.get("flags") or [])
    if workspace_known:
        spec["missing_permissions"] = ic.missing_permissions(spec, workspace)
    decision = ic.gate(copy.deepcopy(spec), request or None, after_answer=after).decision

    outs_raw, steps = spec.get("outcomes") or [], spec.get("steps") or []
    outcomes = tuple(Outcome(o["id"], o["text"], o["kind"], o.get("by") or "ci", o.get("quote", ""),
                             o.get("done_when", ""), bool(o.get("restored")),
                             tuple(s["id"] for s in steps if o["id"] in s.get("serves", [])))
                     for o in outs_raw)
    constraints = tuple(Constraint(c["text"], c["source"], tuple(c.get("item_ids") or ())) for c in spec.get("constraints") or [])
    kinds, texts = memory_kinds or {}, memory_texts or {}
    sent = list(rec.get("context_items") or [])
    prefs = tuple(Preference(_s(texts.get(i, ""), 160), "profile", (i,)) for i in sent if kinds.get(i) == "preference")
    ctx = [ContextRef("memory", i, kinds.get(i)) for i in sent]
    if rec.get("project_id"):
        ctx.append(ContextRef("project", rec["project_id"], None))
        if workspace is not None:
            ctx.append(ContextRef("workspace", "authorized", None))
    if answers:
        ctx.append(ContextRef("answer", hashlib.sha256(answers.encode()).hexdigest()[:16], None))
    if rec.get("parent"):
        ctx.append(ContextRef("parent_plan", rec["parent"], None))

    ws = workspace if (workspace_known or workspace is not None) else None
    caps = [Capability("external_actions", False, "CI has no connectors that act in the world (intent_compiler)"),
            Capability("read", ws is not None, "an authorized project folder" if ws else "no folder is authorized"),
            Capability("write", bool(ws and ws.get("can_write")), "the workspace's write setting"),
            Capability("run_tests", bool(ws and ws.get("can_run_tests")), "the workspace's test command")]

    amb, assumptions = partition(spec, request or None, after)
    prereqs, pamb, passum = _prerequisites(spec)
    amb, assumptions = amb + pamb, assumptions + passum

    perms: dict[str, list[str]] = {}
    for s in steps:
        if s["kind"] in _PERMISSION_OF:
            perms.setdefault(_PERMISSION_OF[s["kind"]], []).append(s["id"])
    granted = {"read": ws is not None, "write": bool(ws and ws.get("can_write")),
               "run_tests": bool(ws and ws.get("can_run_tests")), "person_action": None}
    if not workspace_known and workspace is None:
        granted = {k: (None if k != "person_action" else None) for k in granted}   # not looked up: unknown
    permissions = [Permission(k, tuple(v), granted[k]) for k, v in sorted(perms.items())]
    if rec.get("served_by"):
        permissions.append(Permission(f"provider:{str(rec['served_by']).split(':')[0]}", (), True))
    for k in sorted({k for k in kinds.values() if k}):
        permissions.append(Permission(f"memory:{k}", (), True))

    levels = tuple(tuple(lv) for lv in spec.get("levels") or [])
    lvl_of = {sid: n for n, lv in enumerate(levels, 1) for sid in lv}
    checks = _checks(outs_raw, steps, ws)
    nodes = [Node(f"step:{s['id']}", "step", s["kind"], tuple(f"step:{d}" for d in s["depends_on"]),
                  tuple(f"outcome:{o}" for o in s.get("serves", [])), lvl_of.get(s["id"]), s["action"]) for s in steps]
    nodes += [Node(f"outcome:{o.id}", "outcome", None, tuple(f"step:{s}" for s in o.served_by_steps), (), None, o.text)
              for o in outcomes]
    nodes += [Node(f"check:{c.id}", "check", None, (f"outcome:{c.outcome_id}",), (), None, c.text) for c in checks]

    from .agent import TurnLimits
    tl = TurnLimits()
    budget = Budget(limits or RunLimits(), tl.max_cost_usd, tl.max_input_tokens, _estimate(spec) if estimate else None,
                    budget_source)
    flags += [f"no_step_for_ci_outcome: {o.id}" for o in outcomes if o.by != "you" and not o.served_by_steps]
    if sum(i["p"] for i in spec.get("interpretations") or [] if i["p"] is not None) > 1.05:
        flags.append("readings_overfull: the model's reading probabilities sum to more than 1")   # the prompt asks <= 1
    for k in MODEL_GRANT_FIELDS:
        if k in (model_fields or ()):
            flags.append(f"ignored_model_field: {k}")
    ir = IntentIR(
        IR_VERSION,
        Objective(rec["id"], request, hashlib.sha256(f"{request}\n{answers or ''}".encode()).hexdigest(),
                  spec["goal"], tuple(Reading(i["goal"], i["p"]) for i in spec.get("interpretations") or []),
                  rec.get("parent"), answers),
        outcomes, constraints, prefs, tuple(ctx), tuple(caps), tuple(prereqs),
        ExecGraph(tuple(nodes), levels, rec.get("execution_mode") or "step"),
        tuple(assumptions), tuple(amb), budget,
        RiskPolicy(risk_ceiling, mode, "workspace" if (risk_ceiling or workspace is not None) else "default"),
        tuple(permissions), tuple(spec.get("success_criteria") or []), tuple(checks),
        tuple(w.get("text", "") for w in spec.get("withdrawn") or []), decision, tuple(flags),
        spec_digest(spec0))
    return dataclasses.replace(ir, ir_sha=ir.compute_sha())


# ---------------------------------------------------------------------- validation
def validate_ir(ir: IntentIR) -> list[Violation]:
    """Every violation, not just the first. An empty list means the IR is internally consistent and still
    matches what the compiler's own code says about its request."""
    v: list[Violation] = []

    def bad(code, path, msg):
        v.append(Violation(code, path, msg))

    o = ir.objective
    if not o.id or not o.goal.strip() or not o.request.strip():
        bad("V1", "objective", "id, goal and request are required")
    ps = [r.p for r in o.readings if r.p is not None]
    if any(not (0.0 <= p <= 1.0) for p in ps):
        bad("V2", "objective.readings", "a probability outside [0, 1]")
    ids = {"outcome": [x.id for x in ir.outcomes], "check": [c.id for c in ir.verification],
           "assumption": [a.id for a in ir.assumptions], "node": [n.id for n in ir.graph.nodes]}
    for k, lst in ids.items():
        if len(set(lst)) != len(lst):
            bad("V3", k, f"duplicate {k} ids")
    nodeset = set(ids["node"])
    for n in ir.graph.nodes:
        for d in n.depends_on + n.serves:
            if d not in nodeset:
                bad("V3", n.id, f"refers to unknown node {d}")
    steps = [n for n in ir.graph.nodes if n.kind == "step"]
    try:
        lv = ic.topo_levels([{"id": n.id[5:], "depends_on": [d[5:] for d in n.depends_on]} for n in steps]) if steps else []
        if tuple(tuple(x) for x in lv) != ir.graph.levels:
            bad("V4", "graph.levels", "levels differ from topo_levels over the steps")
    except ic.SpecError as e:
        bad("V4", "graph", str(e))
    by_out = {x.id: x for x in ir.outcomes}
    for x in ir.outcomes:
        if x.kind not in ic.OUTCOME_KINDS:
            bad("S2", f"outcomes.{x.id}", f"unknown kind {x.kind}")
        if x.kind == "external_action" and x.by != "you":
            bad("S1", f"outcomes.{x.id}", "an external action must be the person's (CI has no connectors)")
    for n in steps:
        if n.step_kind not in ic.KINDS:
            bad("S2", n.id, f"unknown step kind {n.step_kind}")
        if n.step_kind == "external" and not any(by_out.get(s[8:]) and by_out[s[8:]].kind == "external_action"
                                                for s in n.serves):
            bad("V5", n.id, "an external step must serve an external_action outcome")
    mem = {c.ref for c in ir.context if c.kind == "memory"}
    for c in ir.constraints:
        if c.source not in SOURCES:
            bad("S4", "constraints", f"unknown source {c.source}")
        if c.source == "notes" and (not c.item_ids or not set(c.item_ids) <= mem):
            bad("S4", "constraints", f"notes constraint cites items that were not sent: {c.text[:60]}")
    need = {p.name for p in ir.permissions}
    for n in steps:
        want = _PERMISSION_OF.get(n.step_kind or "")
        if want and (want not in need or n.id[5:] not in next(p.needed_by for p in ir.permissions if p.name == want)):
            bad("S7", n.id, f"step needs permission {want} and none is listed for it")
    if any(p.granted is False for p in ir.permissions) and ir.decision not in ("blocked", "clarify"):
        bad("S7", "decision", "a required permission is not granted but the decision is neither blocked nor clarify")
    try:
        RunLimits(**dataclasses.asdict(ir.budget.limits))
    except (TypeError, ValueError) as e:
        bad("S5", "budget.limits", str(e))
    if ir.budget.max_cost_usd is not None and not (ir.budget.max_cost_usd > 0 and math.isfinite(ir.budget.max_cost_usd)):
        bad("S5", "budget.max_cost_usd", "must be positive and finite")
    from . import risk
    if ir.risk.ceiling is not None and ir.risk.ceiling not in risk.LEVELS:
        bad("S6", "risk.ceiling", f"unknown level {ir.risk.ceiling}")
    # S3: intent preservation, recomputed from the person's own words
    wd = set(ir.withdrawn)
    for a in ic.requested_actions(o.request):
        if not any(ic._matches({"kind": x.kind, "text": x.text, "quote": x.quote}, a) for x in ir.outcomes) \
                and a["clause"][:200] not in wd:
            bad("S3", "outcomes", f"the request asks to “{a['clause'][:60]}” and no outcome or withdrawal covers it")
    for a in ir.assumptions:
        if a.cls != "resolvable" or not a.basis:
            bad("C3", f"assumptions.{a.id}", "an assumption must be resolvable and state its basis")
        if a.consequential and (a.confidence is None or a.confidence < ic.ASSUMPTION_MIN_CONF) \
                and a.basis not in ("person_owned", "answered"):
            bad("C3", f"assumptions.{a.id}", "a consequential low-confidence assumption must be asked, not assumed")
    asked = [m for m in ir.ambiguities if m.cls == "material" and m.resolution == "asked"]
    if bool(asked) != (ir.decision == "clarify"):
        bad("C2", "ambiguities", f"{len(asked)} material question(s) but the gate decided {ir.decision}")
    for m in ir.ambiguities:
        if m.cls == "resolvable" and m.resolution == "asked":
            bad("C2", f"ambiguities.{m.id}", "a resolvable ambiguity is never asked")
    for x in ir.outcomes:
        if not any(c.outcome_id == x.id for c in ir.verification):
            bad("C4", f"outcomes.{x.id}", "no verification check")
    for c in ir.verification:
        if c.kind == "none" and c.machine_checked:
            bad("C4", f"verification.{c.id}", "an unchecked criterion cannot claim to be machine checked")
        if c.outcome_id not in by_out:
            bad("C4", f"verification.{c.id}", "check of an unknown outcome")
    if ir.ir_sha != ir.compute_sha():
        bad("C5", "ir_sha", "the hash does not match the body: the IR was changed after it was built")
    return v


def check_against_record(ir: IntentIR, rec: dict) -> list[Violation]:
    """C1: the IR's decision is what the compiler's gate says now, and the objective is this record's.
    C6: the record's executable spec is byte-for-byte the one the IR describes (an edit to the spec, which is
    what runs, makes the IR stale and says so)."""
    v = []
    if ir.objective.id != rec.get("id"):
        v.append(Violation("V1", "objective.id", "the IR belongs to another plan"))
    if rec.get("spec") is not None and ir.spec_sha != spec_digest(rec["spec"]):
        v.append(Violation("C6", "spec", "the plan's executable spec is not the one this IR was built from"))
    g = (rec.get("gate") or {}).get("decision")
    if g and g != ir.decision:
        v.append(Violation("C1", "decision", f"IR says {ir.decision}, the stored gate says {g}"))
    return v


# ---------------------------------------------------------------------- attach and render
def _context_for(ci, uid: str, rec: dict) -> tuple[dict, dict]:
    kinds = dict(rec.get("context_kinds") or {})
    texts = {}
    for i in rec.get("context_items") or []:
        try:
            it = ci.store.get_item(i)
        except Exception:
            it = None
        if it is not None:
            kinds.setdefault(i, it.kind)
            if it.kind == "preference":
                texts[i] = it.content
    return kinds, texts


def _grants(ci, uid: str, project_id: str | None) -> tuple[str | None, str]:
    from .workspace import Workspace
    w = Workspace(ci)
    ceiling = None
    if project_id:
        order = {"low": 0, "medium": 1}
        for a in w.active_auths(uid, project_id, "autonomous"):
            c = a["spec"].get("risk_ceiling")
            if c in order and (ceiling is None or order[c] > order[ceiling]):
                ceiling = c
    return ceiling, w.get_mode(uid)


def mac(ci, uid: str, ir: IntentIR) -> str:
    """Keyed seal over the IR's hash, its spec digest and its objective id, with the person's own store key
    (the way engine._tag keys its tags). `ir_sha` alone is unkeyed: whoever can edit a record can recompute it,
    so it detects corruption. This seal cannot be recomputed without the store key."""
    import hmac
    msg = "\n".join(("intent_ir/1", ir.ir_sha, ir.spec_sha, ir.objective.id)).encode()
    return hmac.new(ci.store._user_dek(uid), msg, "sha256").hexdigest()


def verify_record(ci, uid: str, rec: dict) -> list[Violation]:
    """Everything that can be said about a stored IR: structure, agreement with the record (C1, C6), and the keyed
    seal (C7). This, not `validate_ir` alone, is what tells deliberate editing from a good IR."""
    import hmac
    if not rec.get("ir"):
        return []
    try:
        ir = IntentIR.from_dict(rec["ir"])
    except Exception as e:
        return [Violation("C7", "ir", f"the stored IR cannot be loaded: {type(e).__name__}: {str(e)[:120]}")]
    v = validate_ir(ir) + check_against_record(ir, rec)
    want = rec.get("ir_mac")
    if not want:
        v.append(Violation("C7", "ir_mac", "the IR carries no keyed seal"))
    elif not hmac.compare_digest(str(want), mac(ci, uid, ir)):
        v.append(Violation("C7", "ir_mac", "the keyed seal does not match: the IR was edited by someone without the "
                                           "store key, or by an IR built for another record"))
    return v


def attach(ci, uid: str, rec: dict, workspace: dict | None, raw: dict | None = None) -> None:
    """Build the IR and store it on the record as `rec["ir"]`. Never raises: a failure is recorded as
    `rec["ir_error"]` and the plan goes on without an IR."""
    if not rec.get("spec"):
        return
    try:
        kinds, texts = _context_for(ci, uid, rec)
        ceiling, mode = _grants(ci, uid, rec.get("project_id"))
        ir = build_ir(rec, workspace=workspace, workspace_known=True, mode=mode, risk_ceiling=ceiling,
                      memory_kinds=kinds, memory_texts=texts, model_fields=set(raw or ()))
        bad = validate_ir(ir) + check_against_record(ir, rec)
        if bad:
            raise IRError(bad)
        rec["ir"] = ir.as_dict()
        rec["ir_mac"] = mac(ci, uid, ir)
        rec.pop("ir_error", None)
        ci.audit.append(uid, "plan.ir", plan=rec["id"], ir=ir.ir_sha[:16], decision=ir.decision,
                        material=sum(1 for m in ir.ambiguities if m.cls == "material"))
    except Exception as e:     # the IR is an inspection layer: it must never break the plan it describes
        rec.pop("ir", None)
        rec.pop("ir_mac", None)
        rec["ir_error"] = f"{type(e).__name__}: {str(e)[:300]}"


def load(rec: dict) -> IntentIR | None:
    """The stored IR, or None for a legacy record or one whose IR failed to build."""
    return IntentIR.from_dict(rec["ir"]) if rec.get("ir") else None


def render_ir(ir: IntentIR) -> str:
    L = [f"intent {ir.objective.id}  ·  ir {ir.ir_sha[:16]}  ·  decision {ir.decision}",
         f"Objective: {ir.objective.goal}"]
    for m in ir.ambiguities:
        L.append(f"  {m.cls:10} {m.kind:12} {m.resolution}: {m.why}")
    for a in ir.assumptions:
        L.append(f"  assumed ({a.basis}): {a.text}")
    for c in ir.verification:
        L.append(f"  verify {c.outcome_id} [{c.kind}]{'' if c.machine_checked else ' (not machine checked)'}: {c.text}")
    for p in ir.permissions:
        L.append(f"  permission {p.name}: {'granted' if p.granted else 'denied' if p.granted is False else 'per call'}")
    return "\n".join(L)
