"""Who may reach MAYANK by phone, checked before any model hears a word.

- **Provider webhooks are verified**, never trusted:
  - Twilio's `X-Twilio-Signature`: base64 HMAC-SHA1, keyed with the account's auth token, over the exact URL Twilio called
    and every POST parameter appended name then value, sorted by name.
  - OpenAI's webhooks (Standard Webhooks): `webhook-signature` holds `v1,<base64 HMAC-SHA256>` over
    `{webhook-id}.{webhook-timestamp}.{raw body}`, keyed with the base64 after `whsec_`. Older than 300 s is refused.
- **Replays are refused.** An event id (a Twilio call and step, an OpenAI webhook id) is accepted once.
- **The caller is filtered, then authenticated.** A number on the allowlist only gets to be asked for a PIN: caller ID
  can be spoofed. The PIN is kept as a scrypt hash, compared in constant time; five wrong PINs lock that number for
  15 minutes.
- **A grant carries the authentication to the voice session.** It is a random single-use token, bound to the Twilio
  call, good for two minutes, sent as a SIP header when the call is handed to OpenAI. The webhook that announces the call
  must present it, once, before the call is accepted.

Numbers are kept only as salted hashes. Nothing here logs a PIN, a token or a number."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from collections.abc import Mapping

TOLERANCE_S = 300
GRANT_TTL_S = 120
MAX_FAILS, LOCK_S = 5, 15 * 60


class WebhookError(ValueError):
    """A webhook that is not provably from its provider, or is a replay. Answer 4xx and do nothing."""


# ------------------------------------------------------------------ provider signatures
def twilio_signature(url: str, params: Mapping[str, object], auth_token: str) -> str:
    data = url
    for k in sorted(params):
        v = params[k]
        for x in (sorted(v) if isinstance(v, (list, tuple)) else [v]):
            data += k + str(x)
    return base64.b64encode(hmac.new(auth_token.encode(), data.encode(), hashlib.sha1).digest()).decode()


def verify_twilio(url: str, params: Mapping[str, object], signature: str | None, auth_token: str) -> None:
    """Raises WebhookError unless `signature` is Twilio's for this URL and these parameters. The URL is the public one
    Twilio called (a proxy or a tunnel changes what the server sees), tried with and without the default port, as
    Twilio's own helpers do."""
    if not signature or not auth_token:
        raise WebhookError("no Twilio signature, or no auth token to check it with")
    variants = {url}
    if url.startswith("https://") and ":443" not in url.split("/")[2]:
        host, _, rest = url[8:].partition("/")
        variants.add(f"https://{host}:443/{rest}")
    elif ":443/" in url:
        variants.add(url.replace(":443/", "/", 1))
    if not any(hmac.compare_digest(twilio_signature(u, params, auth_token), signature) for u in variants):
        raise WebhookError("the Twilio signature does not match")


def openai_signature(webhook_id: str, timestamp: str, body: bytes, secret: str) -> str:
    key = base64.b64decode(secret.removeprefix("whsec_"))
    mac = hmac.new(key, f"{webhook_id}.{timestamp}.".encode() + body, hashlib.sha256).digest()
    return "v1," + base64.b64encode(mac).decode()


def verify_openai(headers: Mapping[str, str], body: bytes, secret: str, now: float | None = None) -> dict:
    """The event, once its signature and age check out; raises WebhookError otherwise. `body` is the raw bytes."""
    h = {k.lower(): v for k, v in headers.items()}
    wid, ts, sig = h.get("webhook-id"), h.get("webhook-timestamp"), h.get("webhook-signature")
    if not (wid and ts and sig and secret):
        raise WebhookError("a webhook header is missing, or there is no secret to check it with")
    try:
        age = abs((now if now is not None else time.time()) - int(ts))
    except ValueError:
        raise WebhookError("the webhook timestamp is not a number") from None
    if age > TOLERANCE_S:
        raise WebhookError("the webhook is too old (or too new): a replay is refused")
    want = openai_signature(wid, ts, body, secret).split(",", 1)[1]
    if not any(v.partition(",")[0] == "v1" and hmac.compare_digest(v.partition(",")[2], want) for v in sig.split()):
        raise WebhookError("the OpenAI signature does not match")
    try:
        return json.loads(body)
    except ValueError:
        raise WebhookError("the webhook body is not JSON") from None


def first_time(store, event_id: str) -> bool:
    """True the first time an event id is seen, False for every replay (kept a day, then forgotten)."""
    now = time.time()
    with store.lock:
        store.db.execute("DELETE FROM phone_seen WHERE t < ?", (now - 86400,))
        try:
            store.db.execute("INSERT INTO phone_seen (id, t) VALUES (?, ?)", (event_id, now))
            return True
        except Exception:   # the primary key: seen before
            return False


# ------------------------------------------------------------------ the caller
def number_key(number: str, salt: str) -> str:
    """A phone number as it is stored and compared: digits only, salted and hashed."""
    digits = "".join(c for c in str(number) if c.isdigit())
    return hashlib.sha256(f"{salt}:{digits}".encode()).hexdigest()


def allowed(number: str, cfg: dict) -> bool:
    return bool(number) and number_key(number, cfg["salt"]) in set(cfg.get("callers", []))


def pin_record(pin: str) -> dict:
    if not (pin.isdigit() and 6 <= len(pin) <= 12):
        raise ValueError("a PIN is 6 to 12 digits")
    salt = secrets.token_bytes(16)
    h = hashlib.scrypt(pin.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)
    return {"salt": base64.b64encode(salt).decode(), "hash": base64.b64encode(h).decode(), "digits": len(pin)}


def check_pin(store, caller_key: str, pin: str, rec: dict, now: float | None = None) -> str:
    """"ok", "wrong" or "locked". Five wrong in a row lock the number for 15 minutes; a right one resets the count."""
    now = time.time() if now is None else now
    row = store.x("SELECT fails, locked_until FROM phone_pin WHERE caller=?", (caller_key,))
    fails, locked = (row[0] if row else (0, 0.0))
    if locked and locked > now:
        return "locked"
    salt = base64.b64decode(rec["salt"])
    got = hashlib.scrypt(str(pin).encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)
    if hmac.compare_digest(got, base64.b64decode(rec["hash"])):
        with store.lock:
            store.db.execute("INSERT OR REPLACE INTO phone_pin (caller, fails, locked_until) VALUES (?, 0, 0)", (caller_key,))
        return "ok"
    fails = (fails or 0) + 1
    with store.lock:
        store.db.execute("INSERT OR REPLACE INTO phone_pin (caller, fails, locked_until) VALUES (?, ?, ?)",
                         (caller_key, 0 if fails >= MAX_FAILS else fails, now + LOCK_S if fails >= MAX_FAILS else 0))
    return "locked" if fails >= MAX_FAILS else "wrong"


def is_locked(store, caller_key: str, now: float | None = None) -> bool:
    row = store.x("SELECT locked_until FROM phone_pin WHERE caller=?", (caller_key,))
    return bool(row and row[0][0] and row[0][0] > (time.time() if now is None else now))


# ------------------------------------------------------------------ the grant that carries it to the voice session
def issue_grant(store, twilio_call: str, scopes: list[str], now: float | None = None) -> str:
    now = time.time() if now is None else now
    gid = secrets.token_urlsafe(18)
    with store.lock:
        store.db.execute("INSERT INTO phone_grants (id, call, t, expires, used, rt_call, body) VALUES (?,?,?,?,?,?,?)",
                         (gid, twilio_call, now, now + GRANT_TTL_S, None, None,
                          store.seal({"scopes": sorted(set(scopes))}, f"grant:{gid}")))
    return gid


def redeem_grant(store, gid: str | None, rt_call: str, now: float | None = None) -> dict | None:
    """The grant's scopes, once: unknown, expired or used grants give None. Marks it used and binds the voice call."""
    if not gid:
        return None
    now = time.time() if now is None else now
    with store.lock:
        n = store.db.execute("UPDATE phone_grants SET used=?, rt_call=? WHERE id=? AND used IS NULL AND expires > ?",
                             (now, rt_call, gid, now)).rowcount
        if not n:
            return None
        body = store.db.execute("SELECT body, call FROM phone_grants WHERE id=?", (gid,)).fetchone()
    return {"grant": gid, "twilio_call": body[1], "rt_call": rt_call, **(store.open(body[0], f"grant:{gid}") or {})}
