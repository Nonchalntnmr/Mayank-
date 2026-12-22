"""The governor: the backend authority over every tool call.

`decide()` returns execute | approve | deny for a proposed call. `recheck()` repeats the
checks at execution time, because an approval given a minute ago does not survive a halt,
a revoked workspace, or a symlink swapped in since. The UI only ever displays these
decisions; nothing it does can widen them.

Rules that hold in every mode (CI_ARCHITECTURE.md, "Governor rules"):
- paths resolve (symlinks included) inside the project's authorized root;
- secret-looking files are never read or written;
- `.git/` is never written; there is no git write operation at all;
- run_tests executes only the argv the person configured;
- external side effects (send, publish, spend) do not exist as tools, so they cannot be called.
"""

from __future__ import annotations

import dataclasses
import datetime as dt
import fnmatch
from pathlib import Path

from .types import utcnow
from .workspace import Workspace

RISK = {
    "read_file": "read", "list_files": "read", "search_code": "read", "git_status": "read",
    "record_note": "note", "record_claim": "note",
    "run_tests": "run", "write_file": "write",
}
PATH_TOOLS = {"read_file", "write_file"}
SECRET_NAMES = (".env", ".env.*", "*.key", "*.pem", "*.p12", "*.pfx", "id_rsa*", "id_ed25519*", "id_ecdsa*",
                "*credentials*", "*secret*", ".netrc", ".pypirc", ".npmrc", "*.db", "*.sqlite", "*.kdbx",
                "master.key", "token",
                      # more files that hold credentials (S8)
                      ".envrc", "*.tfstate", "*.tfstate.*", "*.tfvars", ".htpasswd", "*service?account*.json", "*.jks",
                      "*.keystore", "*.ovpn", ".boto", ".s3cfg", ".git-credentials", "*.p8", "*.gpg", "kubeconfig")
SECRET_DIRS = {".ssh", ".aws", ".gnupg", ".gcloud", ".azure", ".kube", ".docker", ".pcim", ".alter", ".terraform.d"}


# Files a test runner executes or obeys before any test: writing one is running code (safety audit E10)
TEST_CONFIG = frozenset({"conftest.py", "pytest.ini", "pyproject.toml", "setup.cfg", "tox.ini", "setup.py",
                         "package.json", "noxfile.py"})


class PathError(ValueError):
    pass


@dataclasses.dataclass
class Decision:
    action: str  # execute | approve | deny
    reason: str
    authorization_id: str | None = None
    risk: dict | None = None  # risk.py: the level of a write or test run, and why


def is_secret(path: Path) -> bool:
    # Case-folded: on a case-insensitive filesystem (macOS by default) .SSH is .ssh.
    return any(fnmatch.fnmatch(path.name.lower(), pat) for pat in SECRET_NAMES) or any(
        part.lower() in SECRET_DIRS for part in path.parts)


def jail(root: str | Path, rel: str, for_write: bool = False) -> Path:
    """Resolve `rel` inside `root` or raise. Rejects traversal, symlink escape, secrets, .git writes."""
    if not isinstance(rel, str) or not rel or "\x00" in rel:
        raise PathError("path must be a non-empty string")
    root_r = Path(root).resolve()
    p = (root_r / rel).resolve()
    if p != root_r and root_r not in p.parents:
        raise PathError(f"{rel} is outside the authorized workspace")
    rel_parts = p.relative_to(root_r).parts
    if is_secret(p.relative_to(root_r)) if rel_parts else False:
        raise PathError(f"{rel} looks like a secret; CI never reads or writes it")
    if for_write and any(part.lower() == ".git" for part in rel_parts):  # .GIT/config is .git/config on macOS
        raise PathError("writing inside .git is not allowed")
    return p


class Governor:
    def __init__(self, ws: Workspace):
        self.ws = ws

    def _base_checks(self, user_id: str, project_id: str, tool: str, args: dict) -> tuple[Decision | None, dict | None]:
        if self.ws.is_halted(user_id):
            return Decision("deny", "halted: execution is stopped until you resume"), None
        if tool not in RISK:
            return Decision("deny", f"unknown tool {tool!r}"), None
        risk = RISK[tool]
        if risk == "note":
            return None, None
        ws = self.ws.workspace_auth(user_id, project_id)
        if ws is None:
            return Decision("deny", "no workspace directory is authorized for this project"), None
        spec = ws["spec"]
        if tool in PATH_TOOLS:
            try:
                jail(spec["root"], args.get("path", ""), for_write=(tool == "write_file"))
            except PathError as e:
                return Decision("deny", str(e)), ws
        if tool == "write_file":
            from .sovereignty.content import ContentBlocked, assert_safe_payload
            try:
                assert_safe_payload({k: args[k] for k in ("content", "old", "new") if k in args})
            except ContentBlocked as e:
                return Decision("deny", str(e)), ws
        if tool == "run_tests" and not spec.get("run_argv"):
            return Decision("deny", "no test command is configured for this workspace"), ws
        if tool == "write_file" and not spec.get("allow_write"):
            return Decision("deny", "writes are not allowed in this workspace"), ws
        # git_status additionally refuses a home-directory repository at run time (tools.py).
        return None, ws

    def _autonomous_cover(self, user_id: str, project_id: str, tool: str) -> tuple[str | None, str]:
        aid, why, _ = self._cover(user_id, project_id, tool)
        return aid, why

    def _cover(self, user_id: str, project_id: str, tool: str) -> tuple[str | None, str, str | None]:
        """(grant id, why, its risk ceiling or None for a grant made before risk calibration)."""
        now = utcnow()
        for a in self.ws.active_auths(user_id, project_id, "autonomous"):
            s = a["spec"]
            if tool not in s["tools"]:
                continue
            if a["used_actions"] >= s["max_actions"]:
                return None, f"autonomous grant {a['id']} has used all {s['max_actions']} actions", None
            if a["first_used_at"] and (now - dt.datetime.fromisoformat(a["first_used_at"])).total_seconds() > s["max_seconds"]:
                return None, f"autonomous grant {a['id']} has run past its {s['max_seconds']}s limit", None
            ceiling = s.get("risk_ceiling")
            return a["id"], ("covered by risk-calibrated autonomy" if ceiling else "covered by autonomous grant"), ceiling
        return None, "no active autonomous grant covers this tool", None

    def _risk(self, user_id: str, project_id: str, tool: str, args: dict, ws: dict | None) -> dict:
        """The risk of this write or test run (risk.py). If it cannot be assessed it is high: under autonomy,
        an action whose risk is unknown asks."""
        from . import risk
        try:
            spec = (ws or {}).get("spec") or {}
            if tool == "write_file":
                p = jail(spec["root"], args.get("path", ""), for_write=True)
                old = p.read_text(encoding="utf-8", errors="replace") if p.is_file() else None
                if "content" in args:
                    new = str(args["content"])
                elif old is not None and "old" in args and "new" in args and old.count(str(args["old"])) == 1:
                    new = old.replace(str(args["old"]), str(args["new"]), 1)
                else:
                    raise ValueError("the change cannot be read")
                rel = p.relative_to(Path(spec["root"]).resolve()).as_posix()
                return risk.assess_write(rel, new, old)
            if tool == "run_tests":
                rows = self.ws.store.query(
                    "SELECT tool, status FROM tasks WHERE user_id=? AND project_id=? AND tool IN ('write_file', 'run_tests') "
                    "ORDER BY created_at DESC LIMIT 200", (user_id, project_id))
                wrote = 0
                for r in rows:
                    if r["tool"] == "run_tests" and r["status"] == "succeeded":
                        break
                    wrote += r["tool"] == "write_file" and r["status"] == "succeeded"
                return risk.assess_run(wrote_since_last_run=wrote, confined=spec.get("test_confinement") == "required")
        except Exception as e:   # unknown is high: never unattended
            return {"level": "high", "reasons": [f"its risk could not be assessed ({type(e).__name__})"], "reversible": False}
        return {"level": "high", "reasons": [f"{tool} has no risk assessment"], "reversible": False}

    @staticmethod
    def _outside_plan(scope: dict | None, tool: str, args: dict) -> "Decision | None":
        """An approved plan's scope, intersected with the authority there is: it can refuse an action (a write a
        read-only plan never asked for, a test run it forbids), and never allows one the rest would not."""
        if not scope:
            return None
        from .intent_trace import scope_refusal
        why = scope_refusal(scope, tool, args)
        if not why:
            return None
        plan = str(scope.get("plan") or "")[-8:]
        return Decision("deny", f"outside the approved plan {plan}: " + "; ".join(why) + "; nothing ran")

    def decide(self, user_id: str, project_id: str, tool: str, args: dict, scope: dict | None = None) -> Decision:
        from . import risk as R
        d, ws = self._base_checks(user_id, project_id, tool, args)
        if d:
            return d
        d = self._outside_plan(scope, tool, args)
        if d:
            return d
        risk = RISK[tool]
        if risk in ("read", "note"):
            return Decision("execute", f"{risk} tools run without approval in every mode")
        r = self._risk(user_id, project_id, tool, args, ws)
        mode = self.ws.get_mode(user_id)
        if mode == "autonomous" and tool == "write_file" and Path(args.get("path", "")).name.lower() in TEST_CONFIG:
            # these run code as soon as the tests run, so a write to them is never unattended (safety audit E10)
            return Decision("approve", f"{Path(args['path']).name} configures how tests run, and runs code when they "
                                       "do; it needs your approval even under autonomy", risk=r)
        if mode == "autonomous":
            aid, why, ceiling = self._cover(user_id, project_id, tool)
            if aid:
                if r["level"] == "high":   # friction follows the stakes: high risk asks under every grant
                    return Decision("approve", f"{R.words(r)}; a high-risk action always asks, under every grant", risk=r)
                if ceiling and not R.at_most(r["level"], ceiling):
                    return Decision("approve", f"{R.words(r)}; your autonomy covers {ceiling} risk and below, so it asks",
                                    risk=r)
                return Decision("execute", f"{why}: {R.words(r)}", aid, risk=r)
            return Decision("approve", f"{why}; needs your approval ({R.words(r)})", risk=r)
        return Decision("approve", f"{tool} {'runs code' if risk == 'run' else 'changes files'}; "
                                   f"{mode} mode needs your approval ({R.words(r)})", risk=r)

    def recheck(self, user_id: str, project_id: str, tool: str, args: dict, authorization_id: str | None,
                scope: dict | None = None) -> Decision:
        """At execution time: everything except the approval itself is checked again, the plan's scope included (it
        travels with the task, so an approval, a restart or a grant made since cannot widen it)."""
        from . import risk as R
        d, ws = self._base_checks(user_id, project_id, tool, args)
        if d:
            return d
        d = self._outside_plan(scope, tool, args)
        if d:
            return d
        if authorization_id:  # an autonomous execution must still be covered now, and still within its risk
            aid, why, ceiling = self._cover(user_id, project_id, tool)
            if aid != authorization_id:
                return Decision("deny", f"autonomous grant no longer covers this call: {why}")
            r = self._risk(user_id, project_id, tool, args, ws)
            if r["level"] == "high" or (ceiling and not R.at_most(r["level"], ceiling)):
                return Decision("deny", f"its risk rose since it was allowed ({R.words(r)}); nothing ran", risk=r)
        return Decision("execute", "rechecked")
