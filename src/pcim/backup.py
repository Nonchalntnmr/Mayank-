"""Back up and restore ALTER's data folder ($PCIM_HOME), consistently (safety audit R7).

A plain `cp pcim.db`, taken while another process has the store open, can miss committed data that
is still in the write-ahead log. The audit lost 1 of 4 memory items that way. So:

- **Backup** copies the databases through SQLite's online backup API, which is consistent even
  while a store is in use: pcim.db, and MAYANK's kernel/kernel.db (its runs and what it has
  learned), when there is one. Alongside them go the token, the goal lock and log files (ids and
  statuses only), any goal crash file (a worker's traceback) and the probe record.
  - It writes into a new folder that is the owner's only (0700, files 0600), with a manifest
    giving each file's sha256.
  - **master.key is left out unless you ask for it.** A backup holding the key opens every sealed
    record in it. Keep the key apart, for example in a password manager.
  - A goal that is running is refused unless forced: its next checkpoint would not be in the copy.
- **Restore** first checks, reading the backup only, that the master.key given opens every data
  key in it: a wrong key writes nothing. A kernel.db whose data key it cannot open is left out
  (MAYANK starts a new one) rather than restored unreadable. Restore writes only into an empty or
  new folder, never over existing data, then opens the restored store and checks the audit chain. Projects are found by their absolute folders, so
  restore on the same paths.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import shutil
import sqlite3
from pathlib import Path

from .types import utcnow

DATABASES = ("pcim.db", "kernel/kernel.db")            # SQLite: copied through the online backup API
PLAIN = ("token", "cli_identity_probe.json", "mesh_bench.json")
KEY = "master.key"
KERNEL_KEY = "kernel/master.key"   # the kernel's own key, made only when it ran before ALTER was set up: a key, so kept out too


class BackupError(RuntimeError):
    pass


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def live_goals(home: Path) -> list[str]:
    """Goals a worker holds right now (the goals' OS locks), found without opening the store."""
    out = []
    for lock in sorted((home / "goals").glob("*.lock")) if (home / "goals").is_dir() else []:
        with open(lock, "a") as f:
            try:
                fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
            except BlockingIOError:
                out.append(lock.stem)
                continue
            fcntl.flock(f, fcntl.LOCK_UN)
    # Specialist workers use kernel-released project locks next to pcim.db.
    for lock in sorted(home.glob(".specialist-*.lock")):
        with open(lock, "a") as f:
            try:
                fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
            except BlockingIOError:
                out.append(lock.stem)
                continue
            fcntl.flock(f, fcntl.LOCK_UN)
    return out


def _empty_or_new(p: Path) -> None:
    if p.exists() and (not p.is_dir() or any(p.iterdir())):
        raise BackupError(f"{p} exists and is not empty; choose a new folder (nothing is ever written over)")


def backup(home: Path, dest: Path, *, with_key: bool = False, force: bool = False) -> dict:
    home, dest = Path(home), Path(dest)
    if not (home / "pcim.db").is_file():
        raise BackupError(f"no ALTER data at {home}")
    running = live_goals(home)
    if running and not force:
        raise BackupError(f"goal(s) running: {', '.join(running)}; pause them (alter pause <goal>) or pass --force")
    _empty_or_new(dest)
    old = os.umask(0o077)
    try:
        dest.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(dest, 0o700)
        files = []
        for name in DATABASES:
            if not (home / name).is_file():
                continue
            (dest / name).parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            src = sqlite3.connect(f"file:{home / name}?mode=ro", uri=True)
            dst = sqlite3.connect(dest / name)
            try:
                src.backup(dst)
            finally:
                dst.close()
                src.close()
            files.append(name)
        for name in PLAIN + ((KEY, KERNEL_KEY) if with_key else ()):
            if (home / name).is_file():
                (dest / name).parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                shutil.copy2(home / name, dest / name)
                files.append(name)
        if (home / "goals").is_dir():
            shutil.copytree(home / "goals", dest / "goals")
            files += [str(p.relative_to(dest)) for p in sorted((dest / "goals").rglob("*")) if p.is_file()]
        for f in files:
            os.chmod(dest / f, 0o600)
        warnings = []
        if "kernel/kernel.db" in files and not with_key:
            try:
                ring = _runtime_ring(home)
            except BackupError:
                ring = None
            if ring is not None and _unopened(dest / "kernel" / "kernel.db", "SELECT v FROM meta WHERE k='dek'", [ring]):
                warnings.append("MAYANK's kernel.db is still under the kernel's own key, which this backup does not hold, "
                                "so a restore would leave it out. Run `mayank` once (it moves kernel.db to ALTER's key) and "
                                "back up again, or back up with --with-key")
        manifest = {"created_at": utcnow().isoformat(), "with_key": with_key, "running_goals_at_backup": running,
                    "files": {f: _sha(dest / f) for f in files}, "warnings": warnings}
        (dest / "MANIFEST.json").write_text(json.dumps(manifest, indent=1))
        os.chmod(dest / "MANIFEST.json", 0o600)
    finally:
        os.umask(old)
    return manifest


def restore(src: Path, home: Path, *, key: Path | None = None) -> dict:
    """Copy a backup into an empty or new data folder, then open it and check it. The key is checked against the
    backup first, read-only, so a wrong key writes nothing; a kernel.db whose data key opens with neither this key
    nor the kernel's own key in the backup is left out (MAYANK starts a new one), never restored unreadable."""
    src, home = Path(src), Path(home)
    mf = src / "MANIFEST.json"
    if not mf.is_file():
        raise BackupError(f"{src} has no MANIFEST.json: not an ALTER backup")
    manifest = json.loads(mf.read_text())
    bad = [f for f, h in manifest["files"].items() if not (src / f).is_file() or _sha(src / f) != h]
    if bad:
        raise BackupError(f"the backup is damaged or incomplete: {', '.join(bad[:5])}")
    key_src = key if key is not None else (src / KEY if (src / KEY).is_file() else None)
    if key_src is None or not Path(key_src).is_file():
        raise BackupError("this backup holds no master.key; pass --key <path to the master.key you kept apart>")
    ring = _ring(Path(key_src))
    unopened = _unopened(src / "pcim.db", "SELECT wrapped FROM keys", [ring])
    if unopened:
        raise BackupError(f"this master.key does not open {unopened} of the data keys in the backup: it is not the key "
                          "they were made under. Nothing was restored")
    if os.environ.get("PCIM_MASTER_KEY") and _unopened(src / "pcim.db", "SELECT wrapped FROM keys",
                                                       [_key_ring(os.environ["PCIM_MASTER_KEY"].encode(), "PCIM_MASTER_KEY")]):
        raise BackupError("PCIM_MASTER_KEY is set, and ALTER would open the restored folder with it, but it does not open "
                          "the backup's data keys. Unset it, or set it to the key this backup was made under. Nothing was restored")
    files = list(manifest["files"])
    kernel_left_out = None
    if "kernel/kernel.db" in files:
        rings = [ring] + ([_ring(src / KERNEL_KEY)] if KERNEL_KEY in files else [])
        if _unopened(src / "kernel" / "kernel.db", "SELECT v FROM meta WHERE k='dek'", rings):
            files.remove("kernel/kernel.db")
            kernel_left_out = "its data key opens with neither this master.key nor a kernel key in the backup"
    _empty_or_new(home)
    old = os.umask(0o077)
    try:
        home.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(home, 0o700)
        for f in files:
            if f == KEY:
                continue
            (home / f).parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            shutil.copy2(src / f, home / f)
            os.chmod(home / f, 0o600)
        shutil.copy2(key_src, home / KEY)
        os.chmod(home / KEY, 0o600)
    finally:
        os.umask(old)
    from .engine import PersonalCI
    ci = PersonalCI(home)
    try:
        ok, err = ci.audit.verify()
        n_items = ci.store.query("SELECT COUNT(*) FROM items")[0][0]
    finally:
        ci.store.close()
    if not ok:
        raise BackupError(f"restored, but the audit chain does not verify: {err}")
    return {"home": str(home), "audit_chain": "verified", "memory_rows": int(n_items), "files": len(files),
            "kernel_runs": _kernel_runs(home), "kernel_left_out": kernel_left_out}


def _key_ring(raw: bytes, what: str):
    import base64
    import binascii

    from .sovereignty.crypto import KeyRing
    try:
        return KeyRing(base64.urlsafe_b64decode(raw.strip()))
    except (ValueError, binascii.Error) as e:
        raise BackupError(f"{what} is not an ALTER master key") from e


def _ring(path: Path):
    """A key file as a KeyRing, whatever its permissions (it is copied in at 0600)."""
    return _key_ring(path.read_bytes(), str(path))


def _runtime_ring(home: Path):
    """The key ALTER opens a folder with: PCIM_MASTER_KEY when it is set, else master.key; None when there is neither."""
    env = os.environ.get("PCIM_MASTER_KEY")
    if env:
        return _key_ring(env.encode(), "PCIM_MASTER_KEY")
    return _ring(home / KEY) if (home / KEY).is_file() else None


def _unopened(db: Path, sql: str, rings: list) -> int:
    """How many of the wrapped data keys `sql` selects from a backed-up database none of `rings` opens. Read-only and
    immutable: nothing is written beside a backup, not even SQLite's shared-memory file."""
    from cryptography.exceptions import InvalidTag
    con = sqlite3.connect(f"file:{db}?mode=ro&immutable=1", uri=True)
    try:
        wrapped = [r[0] for r in con.execute(sql).fetchall()]
    finally:
        con.close()
    bad = 0
    for w in wrapped:
        for r in rings:
            try:
                r.unwrap(w)
                break
            except InvalidTag:
                continue
        else:
            bad += 1
    return bad


def _kernel_runs(home: Path) -> int | None:
    """How many MAYANK runs a restored kernel.db holds, once it is whole. None when there is none."""
    db = home / "kernel" / "kernel.db"
    if not db.is_file():
        return None
    con = sqlite3.connect(db)
    try:
        if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise BackupError("restored, but kernel.db is damaged")
        return int(con.execute("SELECT COUNT(*) FROM runs").fetchone()[0])
    finally:
        con.close()
