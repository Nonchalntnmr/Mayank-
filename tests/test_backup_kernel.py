"""MAYANK's kernel.db and its keys. A backup carries it: its runs, the newest still in the write-ahead log included,
and what it has learned. A restore checks that the master.key given opens pcim.db's data keys and kernel.db's. And
MAYANK keeps working when ALTER is set up after the kernel first ran under its own key. Throwaway homes only."""
from __future__ import annotations

import sqlite3

import pytest

from pcim import alter
from pcim import backup as B
from pcim.engine import PersonalCI
from pcim.kernel import telemetry
from pcim.kernel.core import Store
from pcim.kernel.runtime import Kernel
from pcim.sovereignty.crypto import KeyRing


@pytest.fixture
def bare(tmp_path, monkeypatch):
    monkeypatch.setenv("PCIM_EMBEDDER", "hashing-512")
    monkeypatch.delenv("PCIM_MASTER_KEY", raising=False)
    return tmp_path / "home"


def _set_up(home):
    ci = PersonalCI(home, seed=0)
    ana = ci.onboard("ana", "", ("mock",))
    (home / "token").write_text(ana["api_token"])           # ana is the identity `mayank` runs as
    return home


def _count(db, table):
    con = sqlite3.connect(db)
    try:
        return con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    finally:
        con.close()


def test_mayanks_runs_and_learning_survive_a_backup_and_restore(bare, tmp_path, capsys):
    home = _set_up(bare)
    k = Kernel.open(home)
    k.run("what is 15% of 80")
    k.run("what is 2 + 2")                                   # the kernel is still open: its newest writes sit in the WAL
    m = B.backup(home, tmp_path / "bk")
    assert "kernel/kernel.db" in m["files"] and "kernel/master.key" not in m["files"] and m["with_key"] is False

    r = B.restore(tmp_path / "bk", tmp_path / "back", key=home / "master.key")
    assert r["kernel_runs"] == 2
    back = tmp_path / "back" / "kernel" / "kernel.db"
    for table in ("runs", "events", "arms", "durations", "policies"):   # the runs, and what the kernel has learned
        assert _count(back, table) == _count(home / "kernel" / "kernel.db", table), table
    runs = telemetry.snapshot(tmp_path / "back")["runs"]                # sealed content opens with the restored key
    assert sorted(x["instruction"] for x in runs) == ["what is 15% of 80", "what is 2 + 2"]

    assert alter.main(["restore", str(tmp_path / "bk"), "--to", str(tmp_path / "again"),
                       "--key", str(home / "master.key")]) == 0
    assert "2 MAYANK run(s)" in capsys.readouterr().out


def test_a_restore_with_another_master_key_writes_nothing(bare, tmp_path):
    home = _set_up(bare)
    Kernel.open(home).run("what is 15% of 80")
    B.backup(home, tmp_path / "bk")
    before = sorted(p.name for p in (tmp_path / "bk").rglob("*"))
    other = tmp_path / "keys" / "other.key"
    KeyRing.load_or_create(other)                            # a different master key, made for this test
    with pytest.raises(B.BackupError, match="does not open 1 of the data keys in the backup.*Nothing was restored"):
        B.restore(tmp_path / "bk", tmp_path / "back", key=other)
    assert not (tmp_path / "back").exists()                  # so a second try, with the right key, can use the same folder
    assert sorted(p.name for p in (tmp_path / "bk").rglob("*")) == before   # the check wrote nothing beside the backup
    assert B.restore(tmp_path / "bk", tmp_path / "back", key=home / "master.key")["kernel_runs"] == 1


def test_a_kernel_db_no_key_in_hand_opens_is_left_out_and_mayank_starts_again(bare, tmp_path, capsys):
    home = _set_up(bare)
    Kernel.open(home, use_alter=False).run("what is 15% of 80")   # under the kernel's own key, as before ALTER
    B.backup(home, tmp_path / "bk")                                 # no keys in it
    r = B.restore(tmp_path / "bk", tmp_path / "back", key=home / "master.key")
    assert r["kernel_runs"] is None and "opens with neither" in r["kernel_left_out"]
    assert not (tmp_path / "back" / "kernel" / "kernel.db").exists()
    Kernel.open(tmp_path / "back").run("what is 2 + 2")             # never an unreadable kernel.db: MAYANK still runs
    assert [x["instruction"] for x in telemetry.snapshot(tmp_path / "back")["runs"]] == ["what is 2 + 2"]
    assert alter.main(["restore", str(tmp_path / "bk"), "--to", str(tmp_path / "again"),
                       "--key", str(home / "master.key")]) == 0
    assert "kernel.db was left out" in capsys.readouterr().out


def test_the_kernels_own_key_goes_only_into_a_backup_asked_to_hold_keys(bare, tmp_path):
    home = _set_up(bare)
    Kernel.open(home, use_alter=False).run("what is 15% of 80")
    assert "kernel/master.key" not in B.backup(home, tmp_path / "plain")["files"]
    held = B.backup(home, tmp_path / "held", with_key=True)["files"]
    assert {"master.key", "kernel/master.key"} <= set(held)
    dek = "SELECT v FROM meta WHERE k='dek'"                 # only the kernel's own key in the backup opens its kernel.db
    assert B._unopened(tmp_path / "held" / "kernel" / "kernel.db", dek, [B._ring(home / "master.key")]) == 1
    assert B.restore(tmp_path / "held", tmp_path / "back")["kernel_runs"] == 1


def test_a_home_without_mayank_backs_up_and_restores_as_before(bare, tmp_path):
    home = _set_up(bare)
    m = B.backup(home, tmp_path / "bk")
    assert not any(f.startswith("kernel/") for f in m["files"])
    assert B.restore(tmp_path / "bk", tmp_path / "back", key=home / "master.key")["kernel_runs"] is None


def test_mayank_keeps_working_when_alter_is_set_up_after_it_first_ran(bare):
    """It failed with InvalidTag on every run: kernel.db's data key was wrapped under the kernel's own key, and once
    ALTER was set up the kernel opened it with ALTER's."""
    Kernel.open(bare).run("what is 15% of 80")               # no ALTER yet: the kernel's own key
    home = _set_up(bare)
    Kernel.open(home).run("what is 2 + 2")
    assert sorted(x["instruction"] for x in telemetry.snapshot(home)["runs"]) == ["what is 15% of 80", "what is 2 + 2"]
    alone = Store(home / "kernel" / "kernel.db", KeyRing.load_or_create(home / "master.key"))   # ALTER's key alone
    alone.db.close()
    assert (home / "kernel" / "master.key").is_file()        # the former key is left where it is


def test_with_the_environment_key_set_mayank_still_moves_off_the_kernels_own_key(bare, monkeypatch):
    Kernel.open(bare).run("what is 15% of 80")               # no ALTER yet: the kernel's own key, in its file
    home = _set_up(bare)
    monkeypatch.setenv("PCIM_MASTER_KEY", (home / "master.key").read_text().strip())   # ALTER's key, given by the environment
    Kernel.open(home).run("what is 2 + 2")
    assert len(telemetry.snapshot(home)["runs"]) == 2


def test_a_loose_old_kernel_key_is_never_read_while_alters_key_opens_kernel_db(bare):
    home = _set_up(bare)
    Kernel.open(home).run("what is 15% of 80")               # kernel.db under ALTER's key
    own = home / "kernel" / "master.key"
    KeyRing.load_or_create(own)
    own.chmod(0o644)                                         # an old kernel key, readable by others: refused if it were read
    Kernel.open(home).run("what is 2 + 2")
    assert len(telemetry.snapshot(home)["runs"]) == 2


def test_restore_refuses_when_the_environment_key_would_open_nothing(bare, tmp_path, monkeypatch):
    home = _set_up(bare)
    B.backup(home, tmp_path / "bk")
    other = tmp_path / "keys" / "other.key"
    KeyRing.load_or_create(other)
    monkeypatch.setenv("PCIM_MASTER_KEY", other.read_text().strip())
    with pytest.raises(B.BackupError, match="PCIM_MASTER_KEY is set.*Nothing was restored"):
        B.restore(tmp_path / "bk", tmp_path / "back", key=home / "master.key")
    assert not (tmp_path / "back").exists()


def test_a_garbled_key_file_is_an_error_that_says_so(bare, tmp_path):
    home = _set_up(bare)
    B.backup(home, tmp_path / "bk")
    (tmp_path / "bad.key").write_text("not a key")
    with pytest.raises(B.BackupError, match="not an ALTER master key"):
        B.restore(tmp_path / "bk", tmp_path / "back", key=tmp_path / "bad.key")


def test_a_backup_says_when_it_cannot_carry_kernel_db_without_its_key(bare, tmp_path, monkeypatch, capsys):
    home = _set_up(bare)
    Kernel.open(home, use_alter=False).run("what is 15% of 80")   # still under the kernel's own key
    assert any("still under the kernel's own key" in w for w in B.backup(home, tmp_path / "bk")["warnings"])
    assert B.backup(home, tmp_path / "held", with_key=True)["warnings"] == []
    monkeypatch.setenv("PCIM_HOME", str(home))
    assert alter.main(["backup", str(tmp_path / "cli")]) == 0
    assert "Note: MAYANK's kernel.db is still under" in capsys.readouterr().out
