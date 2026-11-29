"""The identity scan of a diff, importable. `scripts/scan_identity.py` (the release gate) and `alter pilot`
(the pilot's C10 scan) both use it, so the installed wheel can scan without the scripts folder.

It reads this machine's identifiers at run time and reports labels, counts and file names, never values.
SCAN_IDENTITY_MARKERS (a JSON file of label -> value) replaces the machine's; only tests use it.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import dataclass, field

from .adapters.cli_probe import markers as _machine_markers


def markers() -> dict[str, str]:
    """This machine's identifiers. SCAN_IDENTITY_MARKERS replaces them, and the scan says so."""
    path = os.environ.get("SCAN_IDENTITY_MARKERS")
    if path:
        print(f"(identifiers read from {path}, not from this machine)", file=sys.stderr)
        with open(path) as f:
            return json.loads(f.read())
    return _machine_markers()


def git(*args: str, cwd: str | None = None) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True, errors="replace",
                          cwd=cwd).stdout


def marks() -> dict[str, str]:
    """markers(), plus the fragments a hand-written grep pattern tends to spell out."""
    base = {label: value.lower() for label, value in markers().items()}  # read once
    out = dict(base)
    email = base.get("account email") or base.get("git user.email") or ""
    if "@" in email and len(email.split("@", 1)[1]) >= 6:
        domain = email.split("@", 1)[1]
        out["email domain"] = domain
        if len(domain.split(".")[0]) >= 6:
            out["email domain label"] = domain.split(".")[0]
    names = {t for k in ("account full name", "account display name", "git user.name")
             for t in base.get(k, "").replace(".", " ").split() if len(t) >= 4}
    for i, t in enumerate(sorted(names)):
        out[f"name token {i + 1}"] = t
    user = base.get("username ($USER)", "")
    for t in names:
        rest = user.replace(t, "")
        if rest != user and len(rest) >= 4:
            out["username fragment"] = rest
    host = base.get("hostname", "")
    label = host.split(".")[0]  # `name.local`, `name.example.org` -> `name`
    if label != host and len(label) >= 6:
        out["hostname label"] = label
    return out


def new_files(cwd: str | None = None) -> tuple[str, list[str]]:
    """The repository's top, and the files in it git does not track yet, minus ignored ones."""
    top = git("rev-parse", "--show-toplevel", cwd=cwd).strip()
    return top, [n for n in git("-C", top, "ls-files", "--others", "--exclude-standard", "-z").split("\0") if n]


@dataclass
class DiffScan:
    base: str
    added: int = 0                                    # lines scanned
    hits: dict[str, int] = field(default_factory=dict)         # label -> count, every label
    files: dict[str, set[str]] = field(default_factory=dict)   # label -> files with a hit
    untracked_read: int | None = None                 # None: untracked files were not asked for
    unreadable: list[str] = field(default_factory=list)

    @property
    def total(self) -> int:
        return sum(self.hits.values())

    @property
    def flagged_files(self) -> set[str]:
        return set().union(*self.files.values()) if self.files else set()


def diff_scan(base: str, untracked: bool = False, cwd: str | None = None) -> DiffScan:
    """The lines the diff against BASE adds, and with `untracked` the untracked files read whole."""
    diff = git("diff", base, cwd=cwd)
    mk = marks()
    out = DiffScan(base, hits={label: 0 for label in mk})

    def count(low: str, where: str | None) -> None:
        for label, value in mk.items():
            n = low.count(value)
            if n:
                out.hits[label] += n
                if where:
                    out.files.setdefault(label, set()).add(where)

    current = None
    for line in diff.splitlines():
        if line.startswith("+++ "):
            current = line[6:] if line.startswith("+++ b/") else None
            continue
        if not line.startswith("+"):
            continue
        out.added += 1
        count(line[1:].lower(), current)
    if untracked:
        top, new = new_files(cwd)
        for name in new:
            try:
                with open(os.path.join(top, name), "rb") as f:
                    data = f.read()
            except OSError:  # a dangling symlink, say: named, never silently skipped
                out.unreadable.append(name)
                continue
            for line in data.decode("utf-8", errors="replace").splitlines():
                out.added += 1
                count(line.lower(), name)
        out.untracked_read = len(new) - len(out.unreadable)
    return out
