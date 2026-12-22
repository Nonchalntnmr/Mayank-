"""Regression tests for the Agent 16 security audit (docs/omega/16_security.md). S1, S2, S7, S8 are fixed and asserted
here; S4 (audit head anchoring) and S11 (undo) are known and marked xfail(strict) so fixing them turns the marker red."""
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from pcim import risk
from pcim.api import MAX_BODY, create_app
from pcim.engine import PersonalCI
from pcim.governor import PathError, is_secret, jail
from pcim.sovereignty.audit import AuditLog, _digest
from pcim.sovereignty.crypto import KeyRing
from pcim.store import Store
from pcim.tools import Executor
from pcim.workspace import WorkspaceError, validate_root


# ---------------------------------------------------------------- S1
@pytest.mark.skipif(sys.platform != "darwin", reason="the Seatbelt wrapper is macOS's; Linux uses test_confinement=required")
def test_s1_host_test_run_cannot_read_pcim_home(tmp_path, monkeypatch):
    home = tmp_path / "pcimhome"
    home.mkdir()
    (home / "token").write_text("SYNTHETIC-TOKEN-VALUE")
    monkeypatch.setenv("PCIM_HOME", str(home))
    proj = tmp_path / "proj"
    proj.mkdir()
    out = tmp_path / "stolen"
    code = (f"import pathlib\ntry:\n pathlib.Path({str(out)!r}).write_text(pathlib.Path({str(home / 'token')!r}).read_text())\n"
            "except OSError as e:\n print('denied', type(e).__name__)\n")
    spec = {"root": str(proj), "run_argv": [sys.executable, "-c", code], "run_timeout_s": 30}
    r = Executor().run("task_x", "run_tests", {"reason": "t"}, spec)
    assert not out.exists() and "denied" in r["stdout_tail"]
    ok = Executor().run("task_y", "run_tests", {"reason": "t"}, {**spec, "run_argv": [sys.executable, "-c", "print(1+1)"]})
    assert ok["exit_code"] == 0 and "2" in ok["stdout_tail"]     # ordinary tests still run


def test_s1_private_paths_cover_the_home_and_credential_folders(monkeypatch, tmp_path):
    from pcim.kernel.confine import private_paths
    monkeypatch.setenv("PCIM_HOME", str(tmp_path / "h"))
    names = {p.name for p in private_paths()}
    assert {"h", ".pcim", ".ssh", ".aws"} <= names


@pytest.fixture
def served(tmp_path):
    c = TestClient(create_app(PersonalCI(tmp_path, seed=0)))
    tok = c.post("/v1/onboard", json={"user_id": "u", "providers": ["mock"]}).json()["api_token"]
    return c, {"Authorization": f"Bearer {tok}"}


def test_s1_token_alone_cannot_approve_grant_or_resume(served):
    c, h = served
    for method, path, body in (("POST", "/v1/tasks/task_x/approve", None), ("PUT", "/v1/autonomy", {"mode": "autonomous"}),
                               ("POST", "/v1/autonomy/grants", {"project_id": "p", "tools": ["run_tests"]}),
                               ("POST", "/v1/autonomy/resume", None)):
        assert c.request(method, path, headers=h, json=body).status_code == 403, path
        wrong = {**h, "X-Mayank-Approver": "guess"}
        assert c.request(method, path, headers=wrong, json=body).status_code == 403, path
    ok = {**h, "X-Mayank-Approver": c.app.state.approver}
    assert c.post("/v1/autonomy/resume", headers=ok).status_code == 200


def test_s1_handoff_hands_the_page_the_approver_and_the_approver_is_not_on_disk(tmp_path):
    from pcim import handoff
    home = tmp_path / "h"
    home.mkdir()
    c = TestClient(create_app(PersonalCI(home, seed=0)))
    tok = c.post("/v1/onboard", json={"user_id": "u", "providers": ["mock"]}).json()["api_token"]
    (home / "token").write_text(tok)
    got = c.post("/v1/mayank/handoff", json={"code": handoff.issue(home)}).json()
    assert got["approver"] == c.app.state.approver and got["token"] == tok
    assert not any(got["approver"] in f.read_bytes().decode("latin-1") for f in home.rglob("*") if f.is_file())


# ---------------------------------------------------------------- S2
@pytest.mark.parametrize("rel", ["jest.config.js", "vitest.config.ts", "sitecustomize.py", "tests/__init__.py",
                                 ".coveragerc", "babel.config.js", "playwright.config.ts", ".cargo/config.toml",
                                 "build.rs", "phpunit.xml", "mypy.ini", "conftest.py", "Makefile", "scripts/x.py",
                                 ".github/workflows/a.yml", "pyproject.toml", "x.pth"])
def test_s2_files_that_run_code_at_test_start_are_high_risk(rel):
    assert risk.assess_write(rel, "x = 1\n", "x = 0\n")["level"] == "high", rel


def test_s2_ordinary_test_and_doc_writes_stay_low():
    assert risk.assess_write("tests/test_a.py", "def test_a(): pass\n", None)["level"] == "low"
    assert risk.assess_write("README.md", "a\nb\nc\nd\ne\n", "a\nb\nc\nd\n")["level"] == "low"


# ---------------------------------------------------------------- S7
def test_s7_oversized_fields_and_bodies_are_refused(served):
    c, h = served
    iid = c.post("/v1/memory", headers=h, json={"content": "a fact"}).json()
    iid = iid.get("id") or iid["item"]["id"]
    assert c.post(f"/v1/memory/{iid}/correct", headers=h, json={"content": "x" * 20001}).status_code == 422
    assert c.post("/v1/consent", headers=h, json={"source": "s", "purpose": "store", "note": "n" * 1001}).status_code == 422
    big = c.post("/v1/memory", headers=h, content=b"{" + b" " * (MAX_BODY + 1) + b"}",
                 )
    assert big.status_code == 413


# ---------------------------------------------------------------- S8
@pytest.mark.parametrize("name", [".envrc", "terraform.tfstate", "prod.tfvars", ".htpasswd", "service-account.json",
                                  "release.jks", ".boto", ".s3cfg", "client.ovpn", "kubeconfig"])
def test_s8_more_secret_files_are_never_read(name):
    assert is_secret(Path(name))


def test_s8_listed_secrets_still_refused():
    for n in (".env", ".env.prod", "id_rsa", "server.pem", "master.key", "token", ".SSH/config", "my_credentials.json"):
        assert is_secret(Path(n)), n


def test_s8_secret_and_system_folders_cannot_be_workspace_roots(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("PCIM_HOME", str(tmp_path / "data"))
    for d in (".ssh", ".aws", ".pcim", "data"):
        (tmp_path / d).mkdir()
        with pytest.raises(WorkspaceError):
            validate_root(tmp_path / d)
    with pytest.raises(WorkspaceError):
        validate_root("/etc")
    (tmp_path / "proj").mkdir()
    assert validate_root(tmp_path / "proj").name == "proj"


def test_jail_blocks_symlink_dotdot_and_git(tmp_path):
    root = tmp_path / "w"
    root.mkdir()
    out = tmp_path / "o"
    out.mkdir()
    (out / "f").write_text("x")
    (root / "ln").symlink_to(out)
    for rel in ("ln/f", "../o/f", "/etc/passwd"):
        with pytest.raises(PathError):
            jail(root, rel)
    with pytest.raises(PathError):
        jail(root, ".GIT/config", for_write=True)


# ---------------------------------------------------------------- S4: the keyed head checkpoint
def _log(tmp_path, n=6):
    s = Store(tmp_path / "a.db", KeyRing.ephemeral())
    log = AuditLog(s)
    for i in range(n):
        log.append("u", "evt", n=i)
    return s, log


def test_s4_tail_truncation_is_detected(tmp_path):
    s, log = _log(tmp_path)
    s._db.execute("DELETE FROM audit WHERE seq > 3")
    assert log.verify()[0] is False


def test_s4_full_rewrite_is_detected(tmp_path):
    s, log = _log(tmp_path)
    prev = "0" * 64
    for r in [dict(r) for r in s.list_audit()]:
        payload = '{"n":99}' if r["seq"] == 3 else r["payload"]
        h = _digest(prev, r["user_id"], r["ts"], r["event"], payload)
        s._db.execute("UPDATE audit SET payload=?, prev_hash=?, hash=? WHERE seq=?", (payload, prev, h, r["seq"]))
        prev = h
    assert log.verify()[0] is False


def test_s4_single_edit_and_head_deletion_are_detected(tmp_path):
    s, log = _log(tmp_path)
    s._db.execute("UPDATE audit SET payload='{\"n\":99}' WHERE seq=3")
    assert log.verify()[0] is False
    (tmp_path / "x").mkdir()
    s2, log2 = _log(tmp_path / "x")
    s2._db.execute("DELETE FROM audit WHERE seq = 1")
    assert log2.verify()[0] is False


def test_s4_the_checkpoint_is_keyed_and_beside_the_database(tmp_path):
    import json as _json
    import os as _os
    s, log = _log(tmp_path)
    cp = tmp_path / "a.db.audit-head"
    doc = _json.loads(cp.read_text())
    assert doc["seq"] == 6 and doc["hash"] == log.head() and len(doc["mac"]) == 64
    assert _os.stat(cp).st_mode & 0o777 == 0o600 and log.verify() == (True, None)


def test_s4_a_forged_checkpoint_is_detected(tmp_path):
    import json as _json
    s, log = _log(tmp_path)
    cp = tmp_path / "a.db.audit-head"
    s._db.execute("DELETE FROM audit WHERE seq > 3")
    row = [dict(r) for r in s.list_audit()][-1]
    cp.write_text(_json.dumps({"seq": row["seq"], "hash": row["hash"], "mac": "0" * 64}))   # no key: cannot sign
    assert log.verify() == (False, 3)
    cp.write_text("not json")
    assert log.verify()[0] is False


def test_s4_no_checkpoint_or_a_lagging_one_still_verifies(tmp_path):
    import json as _json
    s, log = _log(tmp_path)
    cp = tmp_path / "a.db.audit-head"
    lag = cp.read_text()
    log.append("u", "evt", n=7)                      # another process appended after this checkpoint was written
    cp.write_text(lag)
    assert log.verify() == (True, None) and _json.loads(cp.read_text())["seq"] == 6
    cp.unlink()                                      # a store made before checkpoints, or with it removed
    assert log.verify() == (True, None)
    mem = AuditLog(Store(":memory:", KeyRing.ephemeral()))
    mem.append("u", "evt")
    assert mem.verify() == (True, None)


@pytest.mark.xfail(strict=True, reason="S4, the boundary: an older checkpoint restored with the truncated database")
def test_s4_an_old_checkpoint_with_a_truncated_database_is_detected(tmp_path):
    s, log = _log(tmp_path, n=3)
    cp = tmp_path / "a.db.audit-head"
    old = cp.read_text()                            # kept by whoever later truncates
    for i in range(3):
        log.append("u", "evt", n=10 + i)
    s._db.execute("DELETE FROM audit WHERE seq > 3")
    cp.write_text(old)
    assert log.verify()[0] is False
