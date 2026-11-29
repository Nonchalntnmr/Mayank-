"""Opening MAYANK already signed in, without putting the token in a URL.

`alter mayank` writes a one-time code, then opens the page at `/mayank#code=…`. The page trades the code
for the API token once, through `POST /v1/mayank/handoff`, and keeps the token for that tab only, as
before.

- The code is 32 random bytes and works once. It lasts 60 seconds, and a wrong or late one gets nothing.
- On disk, only its SHA-256 is kept, as a file name under `<PCIM_HOME>/handoff/` (0700), with the
  expiry inside. Anyone who could read that folder could read the token itself, which sits beside it.
- A code left in browser history is already spent or expired.
"""

from __future__ import annotations

import hashlib
import os
import secrets
import time
from pathlib import Path

TTL_S = 60


def _dir(home: Path) -> Path:
    d = Path(home) / "handoff"
    d.mkdir(mode=0o700, exist_ok=True)
    os.chmod(d, 0o700)
    return d


def _name(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


def _sweep(d: Path, now: float) -> None:
    for f in d.iterdir():
        try:
            if float(f.read_text().strip() or 0) < now:
                f.unlink(missing_ok=True)
        except (OSError, ValueError):
            f.unlink(missing_ok=True)


def issue(home: Path, ttl: int = TTL_S) -> str:
    """A fresh one-time code for this home's token."""
    d, now = _dir(home), time.time()
    _sweep(d, now)
    code = secrets.token_urlsafe(32)
    path = d / _name(code)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(f"{now + ttl:.3f}")
    return code


def redeem(home: Path, code: str) -> bool:
    """True once for a live code. The code is spent either way."""
    if not code or len(code) > 200:
        return False
    d = Path(home) / "handoff"
    path, spent = d / _name(code), d / f"{_name(code)}.{secrets.token_hex(8)}.spent"
    try:
        os.rename(path, spent)          # atomic: of two requests with one code, only one gets the file
    except OSError:
        return False
    try:
        expiry = float(spent.read_text().strip())
    except (OSError, ValueError):
        return False
    finally:
        spent.unlink(missing_ok=True)
    return time.time() <= expiry
