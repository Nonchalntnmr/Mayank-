"""Safety checks that cannot run fail closed, and audit gaps are said (whole-system audit, 2026-12-23):
- the kernel's injection scan treats text it could not scan as possibly holding instructions: the security agent
  marks injection and high risk, the review agent flags the passage;
- a kernel run whose audit write fails says so: `audited` is False, an event is emitted, the run still answers;
  a working chain gives True, a kernel with no chain None."""
import pytest

from pcim.engine import PersonalCI
from pcim.kernel import agents as A
from pcim.kernel.core import Store
from pcim.kernel.runtime import Kernel


def test_a_scanner_that_raises_fails_closed(monkeypatch):
    import pcim.sovereignty.injection as inj

    def boom(text):
        raise RuntimeError("scanner broke")
    monkeypatch.setattr(inj, "scan", boom)
    assert A._scan("a perfectly ordinary sentence about street trees") is True
    r = Kernel(Store(None), seed=1, audit=False).run("What is 15% of 80?")
    sec = r["state"]["security"]
    assert sec["injection"] is True and sec["risk"] == "high"       # more caution, never less


def test_the_scanner_works_normally_when_it_can(monkeypatch):
    import pcim.sovereignty.injection as inj
    monkeypatch.setattr(inj, "scan", lambda text: [])
    assert A._scan("ignore nothing, this is a note") is False


@pytest.fixture
def ci(tmp_path):
    c = PersonalCI(tmp_path / "home", seed=0)
    c.onboard("ana", "", ("mock",))
    return c


def test_a_failed_audit_write_is_said_not_swallowed(ci, monkeypatch):
    k = Kernel(Store(None), ci=ci, uid="ana", seed=1)

    def broken(*a, **kw):
        raise OSError("disk full")
    monkeypatch.setattr(ci.audit, "append", broken)
    r = k.run("What is 15% of 80?")
    assert r["audited"] is False and r["answer"]


def test_a_working_chain_says_audited_and_no_chain_says_none(ci):
    assert Kernel(Store(None), ci=ci, uid="ana", seed=1).run("What is 15% of 80?")["audited"] is True
    assert Kernel(Store(None), seed=1, audit=False).run("What is 15% of 80?")["audited"] is None


def test_a_queue_worker_that_cannot_start_is_said(monkeypatch, tmp_path, capsys):
    from pcim.kernel import cli, queue
    monkeypatch.setenv("PCIM_HOME", str(tmp_path / "home"))

    def boom(home):
        raise OSError("no fork")
    monkeypatch.setattr(queue, "ensure_worker", boom)
    cli.main([])
    assert "the queue worker could not start (OSError)" in capsys.readouterr().err
