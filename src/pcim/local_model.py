"""The model on this computer that the person chose to use, remembered between runs.

mesh.discover() finds a running model server (Ollama, LM Studio, llama.cpp), but a found server answered nothing:
routing only knew a local model named in two environment variables. `mayank models use-local` saves the choice here
instead, and registry.py and the adapter read it. The environment variables still win, for scripts.

    $PCIM_HOME/local_model.json   {"model": "llama3.1:8b", "base_url": "http://127.0.0.1:11434/v1"}

Only a loopback address is ever saved or returned: "local" is the one provider that may be given sensitive text.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from urllib.parse import urlparse

FILE = "local_model.json"
LOOPBACK = ("127.0.0.1", "localhost", "::1")


def _path(home: Path | None = None) -> Path:
    return Path(home or os.environ.get("PCIM_HOME", Path.home() / ".pcim")).expanduser() / FILE


def is_loopback(url: str) -> bool:
    try:
        p = urlparse(url)
        return p.scheme in ("http", "https") and p.hostname in LOOPBACK
    except ValueError:
        return False


def saved(home: Path | None = None) -> dict:
    """{"model", "base_url"}, or {} when nothing usable is saved. A damaged or non-loopback file is no choice."""
    try:
        d = json.loads(_path(home).read_text())
    except (OSError, ValueError):
        return {}
    if not isinstance(d, dict) or not isinstance(d.get("model"), str) or not d["model"].strip():
        return {}
    if not isinstance(d.get("base_url"), str) or not is_loopback(d["base_url"]):
        return {}
    return {"model": d["model"], "base_url": d["base_url"]}


def current() -> tuple[str, str]:
    """(model, base URL) of the local model in use: the environment, else the saved choice, else ("", "").
    A model named in the environment never borrows the saved server: the two may not belong together."""
    model, base = os.environ.get("PCIM_LOCAL_MODEL", ""), os.environ.get("PCIM_LOCAL_BASE_URL", "")
    if model or base:
        return model, base
    s = saved()
    return s.get("model", ""), s.get("base_url", "")


def save(model: str, base_url: str, home: Path | None = None) -> Path:
    if not model.strip():
        raise ValueError("name the model")
    if not is_loopback(base_url):
        raise ValueError("a local model must be served from this computer (127.0.0.1 or localhost)")
    p = _path(home)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps({"model": model, "base_url": base_url}, indent=1))
    os.chmod(tmp, 0o600)
    os.replace(tmp, p)
    return p


def forget(home: Path | None = None) -> bool:
    try:
        _path(home).unlink()
        return True
    except FileNotFoundError:
        return False
