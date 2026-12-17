"""The phone line's settings (no secrets) and its secrets (the macOS Keychain).

Settings live in `$PCIM_HOME/phone.json`, owner-only: the public base URL, the Twilio number and account SID, the
OpenAI project and model, the callers allowed (salted hashes, never numbers), the PIN (a scrypt hash), scopes, quiet
hours and a daily limit on calls MAYANK makes. Secrets (Twilio's auth token, OpenAI's API key and webhook secret) are
kept in the Keychain, service "mayank". `mayank voice setup` has Apple's `security` tool ask for each one itself, so a
secret never passes through this program, a command line, shell history or a log. `MAYANK_SECRET_<NAME>` overrides a
Keychain item (for tests and for machines without a Keychain)."""
from __future__ import annotations

import json
import os
import secrets
import shutil
import subprocess
from pathlib import Path

SERVICE = "mayank"
SECRETS = ("twilio-auth-token", "openai-api-key", "openai-webhook-secret")
DEFAULTS = {"public_url": "", "twilio_number": "", "twilio_account_sid": "", "openai_project_id": "",
            "openai_model": "gpt-realtime", "callers": [], "pin": None, "scopes": ["read", "submit", "cancel"],
            "quiet_hours": ["22:00", "08:00"], "max_calls_per_day": 3, "callbacks": False, "my_number_key": ""}
SCOPES = ("read", "submit", "cancel")   # what a phone call may ever do; approving is never one of them


def home() -> Path:
    return Path(os.environ.get("PCIM_HOME", Path.home() / ".pcim")).expanduser()


def path() -> Path:
    return home() / "phone.json"


def load() -> dict:
    try:
        cfg = {**DEFAULTS, **json.loads(path().read_text())}
    except (OSError, ValueError):
        cfg = dict(DEFAULTS)
    if not cfg.get("salt"):
        cfg["salt"] = secrets.token_hex(16)
    return cfg


def save(cfg: dict) -> None:
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.fchmod(fd, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(cfg, f, indent=1)


def secret(name: str) -> str | None:
    """A secret, or None. Read from the Keychain (or MAYANK_SECRET_<NAME>); never printed by anything here."""
    env = os.environ.get("MAYANK_SECRET_" + name.upper().replace("-", "_"))
    if env:
        return env
    if not shutil.which("security"):
        return None
    r = subprocess.run(["security", "find-generic-password", "-s", SERVICE, "-a", name, "-w"], capture_output=True, text=True)
    return (r.stdout.strip() or None) if r.returncode == 0 else None


def has_secret(name: str) -> bool:
    return secret(name) is not None


def ask_secret(name: str) -> bool:
    """Apple's `security` asks for the value itself (-w with no value): it is typed into its prompt, never into this
    program. -U replaces an existing item."""
    if not shutil.which("security"):
        raise RuntimeError("no macOS Keychain here: set MAYANK_SECRET_" + name.upper().replace("-", "_"))
    return subprocess.run(["security", "add-generic-password", "-U", "-s", SERVICE, "-a", name, "-w"]).returncode == 0


def forget_secret(name: str) -> None:
    if shutil.which("security"):
        subprocess.run(["security", "delete-generic-password", "-s", SERVICE, "-a", name], capture_output=True)


def missing(cfg: dict) -> list[str]:
    """What still has to be set before the line can take a call; empty when ready."""
    need = []
    for k, what in (("public_url", "the public HTTPS URL Twilio and OpenAI reach (a tunnel to this Mac)"),
                    ("twilio_number", "the Twilio number"), ("twilio_account_sid", "the Twilio account SID"),
                    ("openai_project_id", "the OpenAI project id")):
        if not cfg.get(k):
            need.append(what)
    if not cfg.get("callers"):
        need.append("at least one allowed caller")
    if not cfg.get("pin"):
        need.append("a PIN")
    need += [f"the secret {n} (in the Keychain)" for n in SECRETS if not has_secret(n)]
    return need
