"""Context saved for future research: what a person confirmed (priors for the next question), which files and facts the last
run saw, so a later run reports what changed. A small JSON file in the MAYANK home (PCIM_HOME), owner-only. Unsupported
claims and model inferences are never saved as facts."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path


def path_for(folder) -> Path:
    home = Path(os.environ.get("PCIM_HOME") or Path.home() / ".pcim")
    return home / "invest" / (hashlib.sha256(str(Path(folder).resolve()).encode()).hexdigest()[:16] + ".json")


def load(folder) -> dict:
    p = path_for(folder)
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return {}


def _fkey(f) -> str:
    return f"{f.entity}|{f.metric}|{f.period}|{f.span.file}:{f.span.line_start}"


def snapshot(R: dict) -> dict:
    slots = {a.slot: a.value for a in R["assumptions"] if a.source in ("user", "asked")}
    return {"run": R["id"], "slots": slots, "files": {d.name: d.sha256 for d in R["docs"]},
            "facts": {_fkey(f): str(f.value) for f in R["facts"]}, "question": R["question"]}


def diff(prev: dict, R: dict) -> dict:
    """Files added, changed, removed; facts new, changed, gone, against the last saved run on this folder."""
    if not prev:
        return {"first_run": True}
    cur_files = {d.name: d.sha256 for d in R["docs"]}
    cur_facts = {_fkey(f): str(f.value) for f in R["facts"]}
    pf, pk = prev.get("files", {}), prev.get("facts", {})
    return {"first_run": False, "previous_run": prev.get("run"),
            "files_added": sorted(set(cur_files) - set(pf)), "files_removed": sorted(set(pf) - set(cur_files)),
            "files_changed": sorted(n for n in cur_files if n in pf and pf[n] != cur_files[n]),
            "facts_new": sorted(set(cur_facts) - set(pk)), "facts_gone": sorted(set(pk) - set(cur_facts)),
            "facts_changed": sorted(k for k in cur_facts if k in pk and pk[k] != cur_facts[k])}


def save(folder, R: dict) -> Path:
    p = path_for(folder)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(snapshot(R), indent=1, sort_keys=True))
    try:
        os.chmod(p, 0o600)
    except OSError:
        pass
    return p
