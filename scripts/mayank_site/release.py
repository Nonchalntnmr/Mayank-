#!/usr/bin/env python3
"""Release the public MAYANK demonstration through gates, with automatic rollback.

    PYTHONPATH=src NODE_PATH=<node_modules with playwright> python scripts/mayank_site/release.py \\
        --link <folder linked to the Vercel project> --credit "<who made it>" [--commit SHA] [--promote]

Without --promote it stops after the preview: nothing public changes. The gates run in order, and the first one
that fails stops the release:

1. the commit is on origin/main, and every check its branch protection requires passed on it;
2. a clean, detached worktree of that commit builds the site (scripts/mayank_static.py, with the credit);
3. the artifact gate: no file, text or binary, carries one of this machine's identifiers
   (pcim.identity_scan.marks), a secret-looking string or an absolute path. The credit must appear on the page,
   and its words nowhere but in it;
4. the local gate: the browser journeys (smoke.cjs) pass on the build, served from this machine;
5. a preview deployment, never production, serves those same bytes, file by file (vercel curl, sha256);
6. that very deployment is promoted. The public URL then serves the same page, and the journeys pass on it in a
   browser;
7. if step 6 fails, production goes back to the deployment it had before (vercel rollback), and that is checked
   too.

Why it exists: the Vercel project was once linked to this repository. Each merge to main then built the repository
root, where there is no site, in 281 ms. The empty deployment was "Ready", so it went to production, and every path
404'd. Nothing here deploys on a merge: a release is this script, run on purpose, and it promotes only what it has
tested. A record of each release (commit, file digests, deployments, gate results) is written outside the
repository, since deployment URLs carry the Vercel team's name.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PUBLIC = "https://mayank-site-orcin.vercel.app"
GH_REPO = "Nonchalntnmr/Mayank-"
REQUIRED_FALLBACK = ("ruff (syntax errors and undefined names)", "pytest (ubuntu-latest, Python 3.12)",
                     "pytest (ubuntu-latest, Python 3.14)", "pytest (macos-latest, Python 3.14)")
# Strings that have no business in a public, made-up demonstration (matched case-insensitively, as bytes).
# Long enough to be searched in every file, media included, without matching by chance:
SECRETS = (b"sk-ant-", b"github_pat_", b"-----begin", b"anthropic_api_key", b"openai_api_key", b"master.key")
# Short ones, and paths, only in text, where four random bytes do not spell them:
SECRETS_TEXT = (rb"ghp_[0-9a-z]{20}", rb"akia[0-9a-z]{16}", rb"xox[bp]-[0-9a-z-]{10}", rb"bearer ey[0-9a-z_-]{10}")
ABS_PATHS = (b"/users/", b"/home/", b"/private/var/", b"/private/tmp/", b"c:\\users\\")
TEXT = {".html", ".js", ".mjs", ".cjs", ".css", ".json", ".txt", ".svg", ".xml", ".md", ".webmanifest", ".map"}
TOOLBAR = re.compile(rb"<script[^>]*vercel\.live[^>]*>\s*</script>", re.I)   # injected into previews' HTML


class GateFailed(Exception):
    pass


# ------------------------------------------------------------------ the artifact gate
HOST_CONFIG = {"vercel.json"}     # read by the host, never served: checked in the artifact gate, not fetched


def manifest(site: Path) -> dict[str, str]:
    """Every file of the build, by its path in the site, with its sha256."""
    return {p.relative_to(site).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(site.rglob("*")) if p.is_file() and ".vercel" not in p.relative_to(site).parts}


def artifact_findings(site: Path, marks: dict[str, str], credit: str | None) -> list[dict]:
    """What no public file may carry, by file and label, with counts and never the values. The credit, written
    out whole, is allowed (it is on the page on purpose); its words anywhere else are not."""
    out = []
    want = credit.lower().encode() if credit else b""
    for rel in manifest(site):
        raw = (site / rel).read_bytes().lower()
        if want:
            raw = raw.replace(want, b" ")
        for label, value in marks.items():
            v = value.lower().encode()
            if len(v) >= 3 and (n := raw.count(v)):
                out.append({"file": rel, "what": label, "count": n})
        for pat in SECRETS:
            if n := raw.count(pat):
                out.append({"file": rel, "what": f"secret-like {pat.decode()!r}", "count": n})
        if Path(rel).suffix.lower() in TEXT:
            for pat in SECRETS_TEXT:
                if n := len(re.findall(pat, raw)):
                    out.append({"file": rel, "what": f"secret-like {pat.decode()[:12]!r}", "count": n})
            for pat in ABS_PATHS:
                if n := raw.count(pat):
                    out.append({"file": rel, "what": f"absolute path {pat.decode()!r}", "count": n})
    return out


def credit_shown(site: Path, credit: str | None) -> bool:
    return not credit or credit.lower() in (site / "index.html").read_text(errors="replace").lower()


def same_bytes(local: bytes, served: bytes, rel: str) -> bool:
    """A preview serves the build's own bytes; its HTML may also carry Vercel's toolbar script, which is not ours."""
    if rel.endswith(".html"):
        served = TOOLBAR.sub(b"", served)
    return hashlib.sha256(local).digest() == hashlib.sha256(served).digest()


# ------------------------------------------------------------------ the release
@dataclass
class Release:
    link: Path
    credit: str | None
    commit: str | None = None
    promote: bool = False
    drill: bool = False                 # after the public URL serves the release, fail on purpose: the real rollback runs
    node_path: str = ""
    sh: callable = None                 # (argv, cwd, timeout) -> stdout bytes; raises on failure
    smoke: callable = None              # (base_url, site) -> dict with "pass"
    marks: callable = None              # () -> {label: identifier}; default: pcim.identity_scan.marks
    log: list = field(default_factory=list)
    settle_pause: float = 5
    settle_s: float = 60

    def __post_init__(self):
        self.sh = self.sh or _sh
        self.smoke = self.smoke or (lambda url, site: run_smoke(url, self.node_path, self.credit))

    def note(self, gate: str, ok: bool, **detail):
        self.log.append({"gate": gate, "ok": ok, "t": round(time.time(), 1), **detail})
        print(f"[{'ok' if ok else 'FAILED'}] {gate}" + (f": {json.dumps(detail)[:300]}" if detail else ""), flush=True)
        if not ok:
            raise GateFailed(gate)

    def differing(self, files: dict, site: Path, deployment: str) -> list[str]:
        """The files a deployment serves differently from the build, after it has had time to settle: right after a
        promotion, a fresh production copy can briefly answer a file with something else (seen on a real release).
        A file counts only if it still differs after the retries."""
        fetch = lambda rel: same_bytes((site / rel).read_bytes(), self.vercel("curl", "/" + rel, "--deployment", deployment, cwd=site, timeout=120), rel)
        bad = [rel for rel in files if rel not in HOST_CONFIG and not fetch(rel)]
        end = time.time() + self.settle_s
        while bad and time.time() < end:
            time.sleep(self.settle_pause)
            bad = [rel for rel in bad if not fetch(rel)]
        return bad

    def vercel(self, *args, cwd: Path, timeout=300) -> bytes:
        return self.sh(["npx", "--yes", "vercel", *args], cwd, timeout)

    def project(self, site: Path) -> str:
        return json.loads((site / ".vercel" / "project.json").read_text()).get("projectName", "")

    def vercel_said(self, *args, cwd: Path, timeout=300) -> str:
        """For the commands that report on stderr (inspect): both streams, as text."""
        return self.sh(["npx", "--yes", "vercel", *args], cwd, timeout, merge=True).decode(errors="replace")

    # 1
    def checked_commit(self) -> str:
        self.sh(["git", "fetch", "-q", "origin"], REPO, 120)
        sha = self.sh(["git", "rev-parse", self.commit or "origin/main"], REPO, 30).decode().strip()
        try:
            on_main = self.sh(["git", "merge-base", "--is-ancestor", sha, "origin/main"], REPO, 30) is not None
        except GateFailed:
            on_main = False
        self.note("on origin/main", on_main, commit=sha)
        runs = json.loads(self.sh(["gh", "api", f"repos/{GH_REPO}/commits/{sha}/check-runs?per_page=100"], REPO, 60))
        done = {r["name"]: r.get("conclusion") for r in runs.get("check_runs", [])}
        need = required_checks(self.sh) or REQUIRED_FALLBACK
        missing = [n for n in need if done.get(n) != "success"]
        self.note("required checks passed", not missing, required=len(need), not_passed=missing)
        return sha

    def run(self) -> dict:
        record = {"public": PUBLIC, "started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        work = Path(tempfile.mkdtemp(prefix="mayank-release-"))
        src = work / "src"
        try:
            sha = record["commit"] = self.checked_commit()
            # 2
            self.sh(["git", "worktree", "add", "-q", "--detach", str(src), sha], REPO, 120)
            site = work / "site"
            env_build = ["env", "PCIM_EMBEDDER=hashing-512", f"PYTHONPATH={src / 'src'}", sys.executable,
                         str(src / "scripts" / "mayank_static.py"), "--out", str(site)] + (["--credit", self.credit] if self.credit else [])
            self.sh(env_build, src, 900)
            files = record["manifest"] = manifest(site)
            record["site"] = str(site)          # kept for an audit after the release (a temporary folder)
            self.note("built", (site / "index.html").is_file(), files=len(files))
            # 3
            if self.marks is None:
                sys.path.insert(0, str(src / "src"))
                from pcim.identity_scan import marks as machine_marks
                self.marks = machine_marks
            found = artifact_findings(site, self.marks(), self.credit)
            self.note("artifact gate", not found and credit_shown(site, self.credit),
                      findings=found[:20], credit_on_page=credit_shown(site, self.credit))
            # 4
            local = serve(site)
            try:
                res = self.smoke(local["url"], site)
            finally:
                local["proc"].terminate()
            self.note("journeys on the build", res.get("pass", False), failed=[c["name"] for c in res.get("checks", []) if not c["pass"]])
            # 5
            (site / ".vercel").mkdir(exist_ok=True)
            (site / ".vercel" / "project.json").write_bytes((self.link / ".vercel" / "project.json").read_bytes())
            out = self.vercel("deploy", "--yes", cwd=site, timeout=600).decode()
            preview = record["preview"] = _last_url(out)
            self.note("preview deployed", bool(preview))
            differ = self.differing(files, site, preview)
            self.note("preview serves the tested bytes", not differ, files=len(files), differ=differ[:10])
            if not self.promote:
                record["promoted"] = False
                return record
            # 6
            before = record["previous"] = _production_deployment(self.vercel_said("inspect", PUBLIC.removeprefix("https://"), cwd=site))
            witnesses = [r for r in WITNESSES if r in files]
            prev_public = public_digests(witnesses)
            self.note("previous production recorded", bool(before), previous=bool(before))
            # Promoting a preview makes a production copy of it. After a rollback, Vercel keeps the domain where the
            # rollback put it until a production deployment is itself promoted, so: find the copy, check its bytes,
            # then promote it if the domain has not moved to it already.
            self.vercel("promote", preview, "--yes", "--timeout", "3m", cwd=site, timeout=400)
            prod = record["production"] = _newest_production(self.vercel_said("ls", self.project(site), cwd=site), before)
            self.note("production copy made", bool(prod))
            try:
                differ = self.differing(files, site, prod)
                self.note("production copy serves the tested bytes", not differ, differ=differ[:10])
                if _production_deployment(self.vercel_said("inspect", PUBLIC.removeprefix("https://"), cwd=site)) != prod:
                    self.vercel("promote", prod, "--yes", "--timeout", "3m", cwd=site, timeout=400)
                want_public = {r: files[r] for r in witnesses}
                ok = wait_for(lambda: public_digests(witnesses) == want_public
                              and _production_deployment(self.vercel_said("inspect", PUBLIC.removeprefix("https://"), cwd=site)) == prod, 180)
                self.note("public URL serves the release", ok, witnesses=witnesses)
                if self.drill:
                    self.note("drill: a failure on the public URL, raised on purpose", False)
                res = self.smoke(PUBLIC + "/", site)
                self.note("journeys on the public URL", res.get("pass", False),
                          failed=[c["name"] for c in res.get("checks", []) if not c["pass"]])
                record["promoted"] = True
            except GateFailed:
                # 7: back to what production was. Vercel refuses (422) when it still is: nothing moved.
                try:
                    self.vercel("rollback", before, "--yes", cwd=site, timeout=400)
                except GateFailed as e:
                    if "current production deployment" not in str(e):
                        raise
                back = wait_for(lambda: _production_deployment(self.vercel_said("inspect", PUBLIC.removeprefix("https://"), cwd=site)) == before
                                and public_digests(witnesses) == prev_public, 180)
                self.log.append({"gate": "rolled back", "ok": back})
                record["rolled_back"] = back
                raise
            return record
        finally:
            record["gates"] = self.log
            subprocess.run(["git", "worktree", "remove", "--force", str(src)], cwd=REPO, capture_output=True)
            self.record = record


# ------------------------------------------------------------------ helpers
def _sh(argv, cwd, timeout, merge=False) -> bytes:
    r = subprocess.run(argv, cwd=cwd, capture_output=True, timeout=timeout)
    if r.returncode:
        raise GateFailed(f"{' '.join(argv[:3])}…: exit {r.returncode}: {r.stderr.decode(errors='replace')[-400:]}")
    return r.stdout + r.stderr if merge else r.stdout


def required_checks(sh) -> list[str]:
    try:
        d = json.loads(sh(["gh", "api", f"repos/{GH_REPO}/branches/main/protection/required_status_checks"], REPO, 60))
        return [c.get("context") for c in d.get("checks", [])] or list(d.get("contexts", []))
    except Exception:
        return []


def _last_url(text: str) -> str:
    urls = re.findall(r"https://[a-z0-9.-]+\.vercel\.app", text)
    return urls[-1] if urls else ""


def _newest_production(listing: str, other_than: str) -> str:
    """The newest production deployment in `vercel ls` (newest first) that is not the one production had."""
    for line in listing.splitlines():
        m = re.search(r"(https://[a-z0-9.-]+\.vercel\.app)\s.*\bProduction\b", line)
        if m and m.group(1) != other_than:
            return m.group(1)
    return ""


def _production_deployment(inspect: str) -> str:
    m = re.search(r"^\s*url\s+(https://\S+)", inspect, re.M)
    return m.group(1) if m else ""


def _get(url: str) -> bytes:
    import urllib.request
    with urllib.request.urlopen(urllib.request.Request(url, headers={"Cache-Control": "no-cache"}), timeout=30) as r:
        return r.read()


# Two builds of one commit share index.html byte for byte; their data differ (build-time timestamps). So "the public
# URL serves this release" is checked on the domain's own deployment and on every one of these files, never on the
# page alone.
WITNESSES = ("index.html", "data/field.json", "data/replay.json")


def public_digests(rels) -> dict[str, str]:
    return {r: hashlib.sha256(_get(PUBLIC + "/" + ("" if r == "index.html" else r))).hexdigest() for r in rels}


def wait_for(cond, seconds: float) -> bool:
    end = time.time() + seconds
    while time.time() < end:
        try:
            if cond():
                return True
        except Exception:
            pass
        time.sleep(3)
    return False


def serve(site: Path) -> dict:
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    proc = subprocess.Popen([sys.executable, str(Path(__file__).with_name("serve_static.py")), str(site), str(port)], cwd=site,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{port}/"
    wait_for(lambda: _get(url) is not None, 20)
    return {"url": url, "proc": proc}


def run_smoke(url: str, node_path: str, credit: str | None) -> dict:
    env = {**os.environ, "NODE_PATH": node_path or os.environ.get("NODE_PATH", "")}
    if credit:
        env["MAYANK_CREDIT"] = credit
    r = subprocess.run(["node", str(Path(__file__).with_name("smoke.cjs")), url], capture_output=True, text=True,
                       timeout=600, env=env)
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except Exception:
        return {"pass": False, "checks": [{"name": "smoke ran", "pass": False, "detail": (r.stderr or r.stdout)[-400:]}]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--link", type=Path, required=True, help="a folder whose .vercel/project.json links the project")
    ap.add_argument("--credit", help="who made it (shown on the page); given here, never kept in the repository")
    ap.add_argument("--commit", help="the commit to release (default: origin/main)")
    ap.add_argument("--promote", action="store_true", help="promote the tested preview to production")
    ap.add_argument("--drill-rollback", action="store_true",
                    help="with --promote: once the public URL serves the release, fail on purpose so the real rollback runs and is checked")
    ap.add_argument("--node-path", default=os.environ.get("NODE_PATH", ""), help="node_modules holding playwright")
    ap.add_argument("--record", type=Path, default=Path.home() / ".alter" / "releases",
                    help="where the release record goes (outside the repository)")
    a = ap.parse_args(argv)
    rel = Release(link=a.link.expanduser(), credit=a.credit, commit=a.commit, promote=a.promote, drill=a.drill_rollback,
                  node_path=a.node_path)
    code = 0
    try:
        rel.run()
        print("released" if a.promote else "preview ready (nothing public changed)")
    except GateFailed as e:
        print(f"stopped at: {e}", file=sys.stderr)
        code = 1
    a.record.mkdir(parents=True, exist_ok=True)
    path = a.record / f"mayank-site-{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}.json"
    path.write_text(json.dumps(rel.record, indent=1))
    print(f"record: {path}")
    return code


if __name__ == "__main__":
    sys.exit(main())
