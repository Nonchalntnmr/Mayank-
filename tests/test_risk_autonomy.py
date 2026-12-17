"""Risk-calibrated autonomy (risk.py, governor.py): friction follows the stakes.

An action whose worst case is small and reversible may go ahead within the person's autonomy; one that could run
code, change what gets installed or destroy work always asks; an action whose risk rose between the decision and
its execution is refused. Every level comes with its reasons. No network, no model call."""
import sys

import pytest

from pcim import risk
from pcim.engine import PersonalCI
from pcim.exchange import ClaimLedger
from pcim.governor import Governor
from pcim.tasks import TaskQueue
from pcim.workspace import Workspace

SRC = "".join(f"def f{i}():\n    return {i}\n\n" for i in range(30))   # 90 lines of plain code
REWRITE = "".join(f"def g{i}():\n    return {i * 7}\n\n" for i in range(30))   # two thirds of its lines changed


# ------------------------------------------------------------------ the risk of a write
@pytest.mark.parametrize("path,new,old,level", [
    ("tests/test_slug.py", "def test_x():\n    assert 1\n", None, "low"),
    ("src/slug.py", "def slug(s):\n    return s\n", None, "low"),
    ("docs/guide.md", "# Guide\n", None, "low"),
    ("src/app.py", SRC.replace("return 3\n", "return 33\n"), SRC, "low"),
    ("src/app.py", "".join(f"def g{i}():\n    return {i * 7}\n\n" for i in range(30)), SRC, "medium"),
    ("src/app.py", "def f0():\n    return 0\n", SRC, "high"),
    ("Makefile", "all:\n\techo hi\n", None, "high"),
    (".github/workflows/ci.yml", "on: push\n", None, "high"),
    ("scripts/deploy.py", "print(1)\n", None, "high"),
    ("tools/run.sh", "echo hi\n", None, "high"),
    ("src/tool.py", "#!/usr/bin/env python\nprint(1)\n", None, "high"),
    ("pyproject.toml", "[project]\n", None, "high"),
    ("requirements.txt", "requests\n", None, "high"),
    (".config/app.json", "{}\n", None, "medium"),
    ("src/big.py", "x = 1\n" * 500, None, "medium"),
    ("textutil.py", "def a():\n    return 1\n\n\ndef b(s):\n    return len(s.split())\n", "def a():\n    return 1\n", "low"),
])
def test_each_write_gets_a_level_and_its_reasons(path, new, old, level):
    r = risk.assess_write(path, new, old)
    assert r["level"] == level, r
    assert r["reasons"] and all(isinstance(x, str) and x for x in r["reasons"])
    assert r["reversible"] is True


def test_adding_to_a_small_file_is_not_a_rewrite():
    r = risk.assess_write("textutil.py", "def a():\n    return 1\n\n\ndef b(s):\n    return len(s.split())\n",
                          "def a():\n    return 1\n")
    assert r["level"] == "low" and "0 replaced" in r["reasons"][0]


def test_a_test_run_is_judged_by_what_it_will_run():
    assert risk.assess_run(wrote_since_last_run=0, confined=False)["level"] == "low"
    r = risk.assess_run(wrote_since_last_run=2, confined=False)
    assert r["level"] == "medium" and "cannot be undone" in r["reasons"][0] and r["reversible"] is False
    assert risk.assess_run(wrote_since_last_run=5, confined=True)["level"] == "low"
    assert risk.at_most("low", "medium") and not risk.at_most("medium", "low") and not risk.at_most("low", None)


# ------------------------------------------------------------------ the governor, calibrated
@pytest.fixture
def proj(tmp_path):
    ci = PersonalCI(tmp_path / "data", seed=0)
    ci.onboard("ana", "", ("mock",))
    root = tmp_path / "proj"
    (root / "src").mkdir(parents=True)
    (root / "src" / "app.py").write_text(SRC)
    ws = Workspace(ci)
    p = ws.create_project("ana", "Demo", objective="demo", providers=["mock"])
    ws.authorize_workspace("ana", p.id, str(root), allow_write=True, run_argv=[sys.executable, "-c", "print('ok')"])
    return ci, ws, p.id, root


def grant(ws, pid, ceiling, actions=20):
    aid = ws.grant_autonomy("ana", pid, ["write_file", "run_tests"], max_actions=actions, risk_ceiling=ceiling)
    ws.set_mode("ana", "autonomous")
    return aid


def test_low_risk_goes_ahead_and_higher_risk_asks_with_its_reasons(proj):
    ci, ws, pid, root = proj
    grant(ws, pid, "low")
    gov = Governor(ws)
    d = gov.decide("ana", pid, "write_file", {"path": "tests/test_new.py", "content": "def test_a():\n    assert 1\n"})
    assert d.action == "execute" and d.risk["level"] == "low" and "risk-calibrated" in d.reason
    d = gov.decide("ana", pid, "write_file", {"path": "src/app.py",
                                              "content": REWRITE})
    assert d.action == "approve" and d.risk["level"] == "medium" and "covers low risk and below" in d.reason
    d = gov.decide("ana", pid, "write_file", {"path": "Makefile", "content": "all:\n\techo hi\n"})
    assert d.action == "approve" and d.risk["level"] == "high" and "always asks" in d.reason


def test_high_risk_asks_even_under_a_blanket_grant(proj):
    ci, ws, pid, root = proj
    grant(ws, pid, None)                       # a grant made before calibration: no ceiling
    gov = Governor(ws)
    d = gov.decide("ana", pid, "write_file", {"path": "src/app.py",
                                              "content": REWRITE})
    assert d.action == "execute" and d.risk["level"] == "medium"
    d = gov.decide("ana", pid, "write_file", {"path": "scripts/go.py", "content": "print(1)\n"})
    assert d.action == "approve" and "always asks" in d.reason


def test_tests_that_would_run_freshly_written_code_ask_under_a_low_ceiling(proj):
    ci, ws, pid, root = proj
    grant(ws, pid, "low")
    q = TaskQueue(ws, Governor(ws), claims=ClaimLedger(ws))
    t = q.propose("ana", pid, "write_file", {"path": "tests/test_new.py", "content": "def test_a():\n    assert 1\n",
                                             "reason": "a test"})
    assert q.get("ana", t.id).status == "succeeded"           # low risk: went ahead, and it can be undone
    d = Governor(ws).decide("ana", pid, "run_tests", {})
    assert d.action == "approve" and d.risk["level"] == "medium" and "just wrote" in d.reason
    assert q.undo("ana", t.id)["undone"] and not (root / "tests" / "test_new.py").exists()
    audit = ci.store.query("SELECT payload FROM audit WHERE user_id='ana' AND event='task.propose'")
    assert any('"risk": "low"' in r["payload"] or '"risk":"low"' in r["payload"] for r in audit)


def test_a_risk_that_rose_after_the_decision_is_refused_at_execution(proj):
    ci, ws, pid, root = proj
    aid = grant(ws, pid, "low")
    gov = Governor(ws)
    args = {"path": "src/app.py", "old": "return 3\n", "new": "return 33\n"}
    d = gov.decide("ana", pid, "write_file", args)
    assert d.action == "execute" and d.authorization_id == aid
    (root / "src" / "app.py").write_text(SRC * 3)               # the file changed under it: now the same edit...
    args2 = {"path": "src/app.py", "content": "def f0():\n    return 0\n"}   # ...or a write that removes most of it
    assert gov.recheck("ana", pid, "write_file", args2, aid).action == "deny"
    assert "risk rose" in gov.recheck("ana", pid, "write_file", args2, aid).reason


def test_without_autonomy_every_ask_says_how_risky_it_is(proj):
    ci, ws, pid, root = proj
    d = Governor(ws).decide("ana", pid, "write_file", {"path": "tests/test_new.py", "content": "x = 1\n"})
    assert d.action == "approve" and "low risk" in d.reason and d.risk["level"] == "low"


def test_a_ceiling_is_low_or_medium_only(proj):
    ci, ws, pid, root = proj
    from pcim.workspace import WorkspaceError
    with pytest.raises(WorkspaceError):
        ws.grant_autonomy("ana", pid, ["write_file"], risk_ceiling="high")


def test_the_view_grants_shows_and_ends_calibrated_autonomy(proj, monkeypatch):
    from types import SimpleNamespace

    from pcim.horizon import tui
    from pcim.horizon.runtime import Runtime
    ci, ws, pid, root = proj
    rt = Runtime(ci, "ana")
    monkeypatch.setattr(tui, "_here_of", lambda rt_: SimpleNamespace(project_id=pid, name="Demo", vendors={"mock"}))
    assert "every write and test run asks you" in tui.autonomy(rt, [])
    msg = tui.autonomy(rt, ["low", "5", "10"])
    assert "low-risk" in msg and "high risk always asks" in msg and ws.get_mode("ana") == "autonomous"
    g = ws.active_auths("ana", pid, "autonomous")
    assert len(g) == 1 and g[0]["spec"]["risk_ceiling"] == "low" and g[0]["spec"]["max_actions"] == 5
    tui.autonomy(rt, ["medium"])
    assert [a["spec"]["risk_ceiling"] for a in ws.active_auths("ana", pid, "autonomous")] == ["medium"]
    assert "autonomy off" in tui.autonomy(rt, ["off"]) and ws.get_mode("ana") == "collaborative"
    assert ws.active_auths("ana", pid, "autonomous") == []
    app = tui.App(100, 30)
    app.submit("/autonomy low")
    assert app.jobs.get_nowait() == ("autonomy", ["low"])
    app.submit("/autonomy high")
    assert "/autonomy low" in app.notice[0] and app.jobs.empty()
    assert tui.activity_line({"event": "task.propose", "payload": {"tool": "write_file", "status": "approved", "risk": "low"}}) \
        .startswith("went ahead on its own: writing, low risk")
