"""The twin's persistent person model: what the person said or confirmed, applied to later requests.

Not a second store. Entries are ordinary memory items (memory.py), so consent, egress, decay, correction,
supersession, deletion and per-user isolation are the memory layer's own rules. This module adds a closed
vocabulary, one derivation rule, and the two reads the engine uses.

- **Closed, non-sensitive vocabulary.** DIMENSIONS below. Values come from fixed lists, never free text, and
  content is built from templates. Nothing here reads a request's words to infer anything about the person.
- **Four states, kept apart.** observed (counts in ci weekly snapshots, not here); stated (the person set it:
  USER_STATED); proposed (derived from the person's own explicit mode requests, stored INFERRED, which
  memory.gate_kind holds as an inert fact); hypothesis (too little evidence: returned, never stored or applied).
- **Only the person promotes.** An item changes execution only at trust USER_STATED or above, current, and not
  conflicted. `confirm` is memory.confirm. Learning (`learn_on`) is off until the person opts in.
- **Explained.** What was applied goes into the receipt (`receipt["twin"]`) as ids and dimension names.
"""

from __future__ import annotations

import hashlib
import json

from . import twin_do
from .growth import wilson
from .modes import MODES
from .sovereignty.credentials import find_credentials
from .types import Sensitivity, Trust, utcnow

DIMENSIONS = {
    "mode_default": tuple(m for m in MODES if m != "plan"),
    "answer_style": ("concise", "detailed", "bulleted"),
}
TASK_TYPES_ALL = "all"
WINDOW_DAYS = 60
WINDOW_N = 5     # the last five explicit requests for a task type
MIN_AGREE = 4    # of which this many named the same mode
SOURCE = "twin"
TAG = "twin"

_TEXT = {
    "mode_default": "For {tt} requests, my default mode is {v}.",
    "answer_style": "For {tt} requests, I prefer {v} answers.",
}


def _tt_label(tt: str) -> str:
    return "all kinds of" if tt == TASK_TYPES_ALL else tt


def _key(dim: str, tt: str) -> str:
    return f"twin/{dim}/{tt}"


def _check(dim: str, value: str, tt: str) -> None:
    from .types import TASK_TYPES
    if dim not in DIMENSIONS:
        raise ValueError(f"dimension must be one of {sorted(DIMENSIONS)}")
    if value not in DIMENSIONS[dim]:
        raise ValueError(f"{dim} must be one of {DIMENSIONS[dim]}")
    if tt != TASK_TYPES_ALL and tt not in TASK_TYPES:
        raise ValueError(f"task type must be 'all' or one of {TASK_TYPES}")
    if dim == "mode_default" and tt == TASK_TYPES_ALL:
        raise ValueError("a mode default is set per task type")


def _tags(dim: str, tt: str) -> tuple[str, ...]:
    return (TAG, f"dim:{dim}", f"tt:{tt}")


def is_twin(i) -> bool:
    return TAG in i.tags and bool(i.key) and i.key.startswith("twin/")


def _templated(i) -> bool:
    """The text is exactly what the closed vocabulary would write for this key and value. A `memory.correct` can
    put other words in `content`; such an item is never applied or sent."""
    try:
        _, dim, tt = i.key.split("/")
        return i.content == _TEXT[dim].format(tt=_tt_label(tt), v=i.value)
    except (KeyError, ValueError):
        return False


def _twin_items(ci, uid: str, now=None) -> list:
    return [i for i in ci.memory.current(uid, now) if is_twin(i)]


# ------------------------------------------------------------------ consent
def learning_on(ci, uid: str) -> bool:
    return bool(twin_do._sources(ci, uid).get("learn"))


def _set_learn(ci, uid: str, on: bool) -> bool:
    def update(cur):
        try:
            state = json.loads(cur) if cur else {}
        except (TypeError, ValueError):
            state = {}
        state = state if isinstance(state, dict) else {}
        state["learn"] = bool(on)
        return json.dumps(state).encode()
    ci.store.update_policy_state(uid, twin_do.SOURCES_STATE, update, note="twin sources")
    ci.audit.append(uid, "twin.include" if on else "twin.exclude", source="learn")
    return bool(on)


def learn_on(ci, uid: str) -> bool:
    """Opt in: the twin may propose defaults from the person's own explicit mode requests. Grants the `twin`
    source permission to be stored, and to be sent to the vendors the person already authorized."""
    now = utcnow()
    have = {(g.purpose, g.provider) for g in ci.ledger.grants(uid) if g.active(now) and g.source == SOURCE}
    if ("store", "*") not in have:
        ci.consent(uid, SOURCE, "store", "*", Sensitivity.PERSONAL, note="twin: person model")
    for v in sorted(ci.authorized_vendors(uid)):
        if ("egress", v) not in have:
            ci.consent(uid, SOURCE, "egress", v, Sensitivity.PERSONAL, note="twin: person model")
    return _set_learn(ci, uid, True)


def learn_off(ci, uid: str) -> bool:
    """Stop learning and withdraw what learning was granted: the `twin` store and egress grants are revoked, and
    items the twin proposed and the person confirmed stop applying (they are source `twin`). What the person set
    themselves stays. Stored items remain until forgotten; `learn_on` restores the grants, and with them those items."""
    for g in ci.ledger.grants(uid):
        if g.source == SOURCE and g.active(utcnow()):
            ci.revoke(uid, g.id)
    return _set_learn(ci, uid, False)


# ------------------------------------------------------------------ stated
def set_stated(ci, uid: str, dim: str, value: str, task_type: str = TASK_TYPES_ALL):
    """The person says it. A later statement for the same dimension and task type supersedes this one."""
    if dim == "mode_default" and task_type == TASK_TYPES_ALL:
        raise ValueError("a mode default is set per task type")
    _check(dim, value, task_type)
    content = _TEXT[dim].format(tt=_tt_label(task_type), v=value)
    return ci.memory.remember(uid, content, "preference", key=_key(dim, task_type), value=value, source="user",
                              trust=Trust.USER_STATED, tags=_tags(dim, task_type),
                              pinned=(dim == "answer_style"), provenance={"twin": "stated"})


# ------------------------------------------------------------------ proposed
def _explicit_modes(ci, uid: str, now) -> dict[str, list[str]]:
    """task type -> modes the person asked for, newest last, from their own recorded requests."""
    import datetime as dt
    from .evaluation import window_interactions
    rows = window_interactions(ci, uid, now - dt.timedelta(days=WINDOW_DAYS), now + dt.timedelta(seconds=1))
    out: dict[str, list[str]] = {}
    for r in sorted(rows, key=lambda r: r["ts"]):
        md = (r.get("receipt") or {}).get("intelligence_mode") or {}
        route = (r.get("receipt") or {}).get("route") or {}
        # only a mode the person typed on their own request: not a system call (weekly --deep, plans, challenges)
        if md.get("source") == "request" and md.get("mode") in DIMENSIONS["mode_default"] \
                and route.get("typed_mode") is True and not route.get("purpose"):
            out.setdefault(r["task_type"], []).append(md["mode"])
    return out


def propose(ci, uid: str, now=None) -> list[dict] | None:
    """Proposals and hypotheses from the person's explicit mode requests, or None while learning is off.

    A task type whose last WINDOW_N explicit requests name one mode at least MIN_AGREE times is stored as a
    proposal (INFERRED: inert until the person confirms it). Fewer is a hypothesis: returned, never stored."""
    if not learning_on(ci, uid):
        return None
    now = now or utcnow()
    out = []
    for tt, modes in sorted(_explicit_modes(ci, uid, now).items()):
        last = modes[-WINDOW_N:]
        mode = max(sorted(set(last)), key=last.count)
        k, n = last.count(mode), len(last)
        rec = {"dim": "mode_default", "task_type": tt, "value": mode, "evidence": (k, n), "item_id": None}
        if n < WINDOW_N or k < MIN_AGREE:
            out.append(rec | {"status": "hypothesis"})
            continue
        key = _key("mode_default", tt)
        ev = hashlib.sha256(f"{mode}:{k}/{n}:{len(modes)}".encode()).hexdigest()[:12]
        existing = [i for i in ci.memory.all(uid) if i.key == key and TAG in i.tags and i.source in (SOURCE, "user")]
        if any(i.status == "retracted" and i.provenance.get("evidence_hash") == ev for i in existing):
            out.append(rec | {"status": "rejected"})
            continue
        cur = [i for i in existing if i.is_current(now)]
        if any(i.trust.rank >= Trust.USER_STATED.rank for i in cur):  # the person has already decided this
            out.append(rec | {"status": "decided", "item_id": cur[0].id})
            continue
        lcb = (wilson(k, n) or (0.0, 1.0))[0]
        res = ci.memory.remember(uid, _TEXT["mode_default"].format(tt=tt, v=mode), "preference", key=key, value=mode,
                                 source=SOURCE, trust=Trust.INFERRED, confidence=max(lcb, 0.01),
                                 tags=_tags("mode_default", tt),
                                 provenance={"twin": "proposed", "rule": f"{k} of last {n} explicit requests",
                                             "evidence": [k, n], "window_days": WINDOW_DAYS, "evidence_hash": ev})
        out.append(rec | {"status": "proposed", "item_id": res.item.id})
    return out


def reject(ci, uid: str, item_id: str) -> None:
    """Retract an item; the same evidence is not proposed again (see `propose`)."""
    ci.memory.retract(uid, item_id)


def forget(ci, uid: str, item_id: str) -> list[str]:
    """Delete an item for good, with anything derived from it."""
    return ci.memory.delete(uid, item_id, cascade=True)


# ------------------------------------------------------------------ applied
def _applicable(i, ci=None) -> bool:
    """Set or confirmed by the person, in the closed vocabulary; a twin-sourced one only while learning is on."""
    return (i.kind == "preference" and i.trust.rank >= Trust.USER_STATED.rank and "conflicted" not in i.flags
            and is_twin(i) and (i.source != SOURCE or ci is None or learning_on(ci, i.user_id)))


def mode_for(ci, uid: str, task_type: str, now=None) -> tuple[str, str] | None:
    """(mode, item id) the person set or confirmed as the default for this task type; else None."""
    best = None
    for i in _twin_items(ci, uid, now):
        if i.key == _key("mode_default", task_type) and _applicable(i, ci) and _templated(i) and i.value in DIMENSIONS["mode_default"]:
            if best is None or i.valid_from > best.valid_from:
                best = i
    return (best.value, best.id) if best else None


def pinned_for(ci, uid: str, task_type: str, project_id: str | None = None, now=None) -> list:
    """Stated or confirmed answer styles for this task type (and for all), most specific first."""
    from .engine import in_scope
    got = {}
    for tt in (TASK_TYPES_ALL, task_type):
        for i in _twin_items(ci, uid, now):
            if i.key == _key("answer_style", tt) and _applicable(i, ci) and i.value in DIMENSIONS["answer_style"] \
                    and in_scope(i, project_id):
                got[tt] = i
    return [got[t] for t in (task_type, TASK_TYPES_ALL) if t in got]


def apply_context(ci, uid: str, task_type: str, project_id, provider: str, chosen: list, profile: list,
                  memories: list, make_item, nonlocal_vendor: bool):
    """The engine's hook: add the person's confirmed styles to the profile section, ahead of the policy's budgeted
    choice, after the same egress and credential checks as any item. Returns (chosen, profile, memories, applied,
    skipped); a no-op when the person has none."""
    from .registry import vendor_of
    applied, skipped = [], []
    items = pinned_for(ci, uid, task_type, project_id)
    for it in items:
        ok, why = (True, "ok") if _templated(it) else (False, "not-templated")
        if ok:
            ok, why = ci.egress.check(uid, it, vendor_of(provider))
        if ok and nonlocal_vendor and find_credentials(it.content):
            ok, why = False, "credential-shaped content"
        if not ok:
            skipped.append({"id": it.id, "dim": "answer_style", "reason": why})
            continue
        if it.id not in {c.id for c in chosen}:
            chosen = [*chosen, it]
        memories = [m for m in memories if m.id != it.id]
        profile = [p for p in profile if p.id != it.id]
        profile.insert(0, make_item(it))
        applied.append({"id": it.id, "dim": "answer_style"})
    return chosen, profile, memories, applied, skipped


# ------------------------------------------------------------------ the person's view
def show(ci, uid: str) -> dict:
    now = utcnow()
    rows = []
    for i in _twin_items(ci, uid, now):
        dim = i.key.split("/")[1]
        status = "stated" if i.source == "user" else ("confirmed" if _applicable(i, ci) else "proposed")
        rows.append({"id": i.id, "dim": dim, "task_type": i.key.split("/")[2], "value": i.value, "status": status,
                     "trust": i.trust.value, "confidence": round(i.confidence, 2),
                     "applies": _applicable(i, ci) and _templated(i), "evidence": i.provenance.get("rule")})
    return {"learning": learning_on(ci, uid), "items": rows}


def cli(ci, uid: str, argv: list[str]) -> int | None:
    """`ci twin learn|set|show|confirm|reject|forget`; None for a verb that is not ours."""
    import sys
    verb, rest = argv[0], argv[1:]
    try:
        if verb == "learn" and rest in (["on"], ["off"]):
            (learn_on if rest == ["on"] else learn_off)(ci, uid)
            print("The twin may now propose defaults from your own explicit mode requests. Nothing applies until "
                  "you confirm it. Undo: ci twin learn off" if rest == ["on"] else "The twin stopped proposing.")
        elif verb == "set" and len(rest) in (2, 3):
            set_stated(ci, uid, rest[0], rest[1], *(rest[2:]))
            print("Saved. It applies to later requests. Remove it: ci twin forget <id> (see ci twin show).")
        elif verb == "show" and not rest:
            if learning_on(ci, uid):
                propose(ci, uid)
            s = show(ci, uid)
            print(f"Learning: {'on' if s['learning'] else 'off'}")
            for r in s["items"]:
                print(f"  {r['id']}  {r['status']:<9} {r['dim']} {r['task_type']} = {r['value']}"
                      + (f"  ({r['evidence']})" if r["evidence"] else "") + ("" if r["applies"] else "  [not applied]"))
        elif verb == "confirm" and len(rest) == 1:
            ci.memory.confirm(uid, rest[0])
            print("Confirmed. It applies to later requests.")
        elif verb == "reject" and len(rest) == 1:
            reject(ci, uid, rest[0])
            print("Rejected. The same evidence will not be proposed again.")
        elif verb == "forget" and len(rest) == 1:
            print(f"Deleted {len(forget(ci, uid, rest[0]))} item(s).")
        else:
            return None
    except (ValueError, KeyError) as e:
        print(f"ci twin {verb}: {e}", file=sys.stderr)
        return 2
    return 0
