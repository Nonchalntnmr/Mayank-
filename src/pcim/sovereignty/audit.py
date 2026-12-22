"""Hash-chained, append-only audit log.

Every entry commits to the previous entry's hash, so editing or deleting any past entry
breaks verification from that point on. This gives tamper *evidence*, not tamper
*resistance*: someone with write access can rewrite the entire chain. Exporting the head
hash somewhere the attacker cannot write (an email to yourself, a git commit, a
transparency log) is what turns evidence into proof. `head()` exists for that.

A keyed checkpoint of the head is also kept beside the database (`Store.audit_head_path`): the last
entry's seq and hash with an HMAC under a key derived from master.key and never stored. `verify`
checks that the entry it vouches for is still there with the same hash, so deleting the last
entries or re-chaining after an edit is detected when done by someone who can edit the database but
does not hold master.key. The trusted boundary is that key and that file: restoring an older
database together with an older checkpoint, or deleting the checkpoint, is not detected; nor is
anything done by someone who holds master.key. A checkpoint can lag the database (two processes
appending), never lead it: an entry after the one it vouches for is fine.

Payloads must never contain personal content — ids, counts, provider names, reasons and
hashes only. `append` enforces a small allowlist of value types to make that hard to get
wrong by accident.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
from typing import Any

from ..store import Store
from ..types import utcnow

_ALLOWED_SCALARS = (str, int, float, bool, type(None))
_MAX_STR = 200  # long strings are almost always content leaking into the audit log


def _check(value: Any, path: str = "payload") -> None:
    if isinstance(value, str) and len(value) > _MAX_STR:
        raise ValueError(f"{path}: string of {len(value)} chars in an audit payload; log a hash instead")
    if isinstance(value, dict):
        for k, v in value.items():
            _check(v, f"{path}.{k}")
    elif isinstance(value, (list, tuple)):
        for i, v in enumerate(value):
            _check(v, f"{path}[{i}]")
    elif not isinstance(value, _ALLOWED_SCALARS):
        raise TypeError(f"{path}: {type(value).__name__} not allowed in an audit payload")


def _digest(prev_hash: str, user_id: str, ts: str, event: str, payload: str) -> str:
    h = hashlib.sha256()
    for part in (prev_hash, user_id, ts, event, payload):
        h.update(part.encode())
        h.update(b"\x1f")
    return h.hexdigest()


def _mac(key: bytes, seq: int, h: str) -> str:
    return hmac.new(key, f"audit-head/1\n{seq}\n{h}".encode(), "sha256").hexdigest()


class AuditLog:
    def __init__(self, store: Store):
        self.store = store

    def append(self, user_id: str, event: str, **payload: Any) -> str:
        _check(payload)
        body = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        with self.store._lock:  # read-then-write of the chain head must be atomic
            prev = self.store.last_audit_hash()
            ts = utcnow().isoformat()
            h = _digest(prev, user_id, ts, event, body)
            seq = self.store.insert_audit(user_id, ts, event, body, prev, h)
            self._checkpoint(seq, h)
        return h

    def _checkpoint(self, seq: int, h: str) -> None:
        """The head, keyed, in its file (written after the entry: it may lag the database, never lead it)."""
        path = self.store.audit_head_path()
        if path is None or seq is None:
            return
        tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
        try:
            tmp.write_text(json.dumps({"seq": seq, "hash": h, "mac": _mac(self.store.audit_key(), seq, h)}))
            os.chmod(tmp, 0o600)
            os.replace(tmp, path)
        except OSError:     # a checkpoint that cannot be written leaves the chain as it was; verify checks the rest
            pass

    def _read_checkpoint(self) -> tuple[int, str] | tuple[int, None] | None:
        """(seq, hash) the checkpoint vouches for; (seq, None) when it is there but does not verify; None if absent."""
        path = self.store.audit_head_path()
        if path is None or not path.exists():
            return None
        try:
            doc = json.loads(path.read_text())
            seq, h, mac = int(doc["seq"]), str(doc["hash"]), str(doc["mac"])
        except (OSError, ValueError, KeyError, TypeError):
            return 0, None
        return (seq, h) if hmac.compare_digest(mac, _mac(self.store.audit_key(), seq, h)) else (seq, None)

    def entries(self, user_id: str | None = None, limit: int | None = None) -> list[dict]:
        out = []
        for row in self.store.list_audit(user_id, limit):
            row = dict(row)
            row["payload"] = json.loads(row["payload"])
            out.append(row)
        return out

    def head(self) -> str:
        return self.store.last_audit_hash()

    def verify(self) -> tuple[bool, int | None]:
        """Recompute the whole chain, then hold it to the keyed checkpoint of its head. Returns (ok, seq of the first
        bad entry; for a missing or changed entry the checkpoint vouches for, that entry's seq)."""
        prev, hashes = "0" * 64, {}
        for row in self.store.list_audit():
            if row["prev_hash"] != prev:
                return False, row["seq"]
            if _digest(prev, row["user_id"], row["ts"], row["event"], row["payload"]) != row["hash"]:
                return False, row["seq"]
            prev = hashes[row["seq"]] = row["hash"]
        cp = self._read_checkpoint()
        if cp is not None and (cp[1] is None or hashes.get(cp[0]) != cp[1]):
            return False, cp[0]          # a forged checkpoint, or the entry it vouches for deleted or re-chained
        return True, None
