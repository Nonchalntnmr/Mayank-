"""MAYANK by phone (pcim/phone/): who may reach it, checked before any model hears a word; the tools a call may use; and
the whole call path SIMULATED. No call is placed and nothing is sent anywhere: providers are stand-ins, secrets are
throwaway, and signatures are checked against an independent implementation (openssl)."""
from __future__ import annotations

import base64
import json
import os
import secrets
import subprocess
import sys
import time
from pathlib import Path

import pytest

from pcim.kernel.core import open_store
from pcim.phone import config, flow, security as S, tools

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture
def store(tmp_path):
    return open_store(tmp_path)


@pytest.fixture
def cfg():
    c = {**config.DEFAULTS, "salt": secrets.token_hex(8), "public_url": "https://example.invalid",
         "twilio_number": "+15555550100", "twilio_account_sid": "ACx", "openai_project_id": "proj_x"}
    c["callers"] = [S.number_key("+1 (555) 555-0123", c["salt"])]
    c["pin"] = S.pin_record("246810")
    return c


def openssl_hmac(alg: str, key: bytes, data: bytes) -> str:
    r = subprocess.run(["openssl", "dgst", f"-{alg}", "-mac", "HMAC", "-macopt", f"hexkey:{key.hex()}", "-binary"],
                       input=data, capture_output=True, check=True)
    return base64.b64encode(r.stdout).decode()


# ------------------------------------------------------------------ provider signatures, against an independent implementation
def test_the_twilio_signature_is_what_openssl_computes():
    url, token = "https://mycompany.com/myapp.php?foo=1&bar=2", "12345"
    params = {"To": "+18005551212", "Digits": "1234", "From": "+12349013030", "Caller": "+12349013030", "CallSid": "CA1234567890ABCDE"}
    data = (url + "".join(k + params[k] for k in sorted(params))).encode()
    assert S.twilio_signature(url, params, token) == openssl_hmac("sha1", token.encode(), data)


def test_a_twilio_signature_is_refused_when_forged_or_unkeyed_and_the_port_form_is_accepted():
    url, token, params = "https://example.invalid/phone/twilio/pin", "secret-token", {"Digits": "1", "CallSid": "CA1"}
    good = S.twilio_signature(url, params, token)
    S.verify_twilio(url, params, good, token)
    S.verify_twilio(url, params, S.twilio_signature("https://example.invalid:443/phone/twilio/pin", params, token), token)
    for sig, tok in (("forged", token), (good, "another"), (None, token), (good, "")):
        with pytest.raises(S.WebhookError):
            S.verify_twilio(url, params, sig, tok)
    with pytest.raises(S.WebhookError):
        S.verify_twilio(url, {**params, "Digits": "2"}, good, token)                 # a changed parameter


def test_the_openai_signature_is_what_openssl_computes_and_old_or_wrong_ones_are_refused():
    key = secrets.token_bytes(32)
    secret = "whsec_" + base64.b64encode(key).decode()
    body, wid, ts = b'{"type":"realtime.call.incoming","data":{"call_id":"c1"}}', "wh_1", str(int(time.time()))
    sig = S.openai_signature(wid, ts, body, secret)
    assert sig == "v1," + openssl_hmac("sha256", key, f"{wid}.{ts}.".encode() + body)
    h = {"webhook-id": wid, "webhook-timestamp": ts, "webhook-signature": "v1,old v1,x " + sig}   # rotation: any v1 may match
    assert S.verify_openai(h, body, secret)["data"]["call_id"] == "c1"
    with pytest.raises(S.WebhookError):
        S.verify_openai({**h, "webhook-timestamp": str(int(ts) - 301)}, body, secret)  # older than 300 s
    with pytest.raises(S.WebhookError):
        S.verify_openai(h, body, "whsec_" + base64.b64encode(secrets.token_bytes(32)).decode())
    with pytest.raises(S.WebhookError):
        S.verify_openai(h, body + b" ", secret)                                         # the raw body, byte for byte


def test_an_event_is_acted_on_once(store):
    assert S.first_time(store, "openai:wh_1") and not S.first_time(store, "openai:wh_1")


# ------------------------------------------------------------------ the caller: a filter, then a PIN, then a grant
def test_callers_are_kept_as_salted_hashes_and_compared_by_digits(cfg):
    assert S.allowed("+15555550123", cfg) and S.allowed("1-555-555-0123", cfg) and not S.allowed("+15555550999", cfg)
    assert "5555550123" not in json.dumps(cfg)


def test_a_pin_is_hashed_checked_and_five_wrong_lock_the_number(store, cfg):
    with pytest.raises(ValueError):
        S.pin_record("123")
    assert "246810" not in json.dumps(cfg["pin"])
    k, now = "caller", 1000.0
    assert S.check_pin(store, k, "246810", cfg["pin"], now) == "ok"
    assert [S.check_pin(store, k, "000000", cfg["pin"], now) for _ in range(5)] == ["wrong"] * 4 + ["locked"]
    assert S.check_pin(store, k, "246810", cfg["pin"], now + 60) == "locked"          # even the right one, while locked
    assert S.check_pin(store, k, "246810", cfg["pin"], now + S.LOCK_S + 1) == "ok"   # and it lifts


def test_a_grant_is_single_use_short_lived_and_bound_to_its_call(store):
    g = S.issue_grant(store, "CA1", ["read", "submit"], now=100.0)
    assert S.redeem_grant(store, "made-up", "rtc_1", now=101.0) is None
    late = S.issue_grant(store, "CA2", ["read"], now=100.0)
    assert S.redeem_grant(store, late, "rtc_2", now=100.0 + S.GRANT_TTL_S + 1) is None
    got = S.redeem_grant(store, g, "rtc_1", now=101.0)
    assert got["scopes"] == ["read", "submit"] and got["twilio_call"] == "CA1"
    assert S.redeem_grant(store, g, "rtc_3", now=102.0) is None                        # never twice


# ------------------------------------------------------------------ the call path (TwiML, then OpenAI)
def test_a_number_not_allowed_or_locked_is_hung_up_on_before_any_pin(store, cfg):
    assert "<Gather" not in flow.incoming(store, cfg, {"From": "+15555550999"}, cfg["public_url"])
    k = S.number_key("+15555550123", cfg["salt"])
    for _ in range(5):
        S.check_pin(store, k, "000000", cfg["pin"])
    assert "<Gather" not in flow.incoming(store, cfg, {"From": "+15555550123"}, cfg["public_url"])


def test_an_allowed_number_is_asked_for_its_pin_on_the_keypad_and_urls_are_escaped(store, cfg):
    x = flow.incoming(store, {**cfg}, {"From": "+15555550123"}, 'https://e.invalid/"><Hangup/><x a="')
    assert '<Gather input="dtmf" numDigits="6"' in x and "<Hangup/><x" not in x.split("<Say>")[0]


def test_the_right_pin_hands_the_call_to_openai_with_a_grant_and_a_wrong_one_does_not(store, cfg):
    wrong = flow.pin(store, cfg, {"From": "+15555550123", "Digits": "111111", "CallSid": "CA1"})
    assert "<Sip>" not in wrong and "not right" in wrong
    right = flow.pin(store, cfg, {"From": "+15555550123", "Digits": "246810", "CallSid": "CA1"})
    assert "<Sip>sip:proj_x@sip.api.openai.com;transport=tls?X-Mayank-Grant=" in right


def test_openai_is_told_to_accept_only_with_a_live_grant(store, cfg):
    def event(grant):
        return {"type": "realtime.call.incoming", "data": {"call_id": "rtc_1", "sip_headers": [{"name": "X-Mayank-Grant", "value": grant}]}}
    assert flow.realtime_incoming(store, cfg, event("nope"))[0] == "reject"
    g = S.issue_grant(store, "CA1", ["read"])
    what, plan = flow.realtime_incoming(store, cfg, event(g))
    assert what == "accept" and plan["scopes"] == ["read"] and plan["session"]["tools"] == tools.TOOLS
    assert "no way to approve anything" in plan["session"]["instructions"]
    assert flow.realtime_incoming(store, cfg, {"type": "something.else", "data": {"call_id": "x"}})[0] == "ignore"


def test_the_whole_call_path_simulated_end_to_end():
    from pcim.phone import cli
    said = []
    assert cli.simulate([], out=said.append) == 0
    assert said[0].startswith("SIMULATED: no call was placed and nothing was sent") and all("[OK" in s for s in said[2:])


def test_a_retried_twilio_step_gets_the_same_answer_and_no_second_grant(store, cfg):
    from fastapi.testclient import TestClient

    from pcim.phone import server
    token = "tok"
    c = TestClient(server.create_app(store=store, load=lambda: cfg, secret=lambda n: token))
    params = {"CallSid": "CA9", "From": "+15555550123", "Digits": "246810"}
    sig = S.twilio_signature(f"{cfg['public_url']}/phone/twilio/pin", params, token)
    a = c.post("/phone/twilio/pin", data=params, headers={"X-Twilio-Signature": sig}).text
    b = c.post("/phone/twilio/pin", data=params, headers={"X-Twilio-Signature": sig}).text
    assert a == b and store.x("SELECT COUNT(*) FROM phone_grants")[0][0] == 1


# ------------------------------------------------------------------ the tools a call may use
def sess(store, scopes=("read", "submit", "cancel"), vendors=None):
    ci = type("CI", (), {"authorized_vendors": lambda self, uid: set(vendors or ())})()
    return tools.Session(scopes, store, ci if vendors is not None else None, "me", "rtc_1")


def test_every_tool_has_a_strict_schema_and_nothing_approves():
    names = {t["name"] for t in tools.TOOLS}
    assert names == {"submit_task", "plan_task", "inspect_task", "cancel_task", "resume_task", "list_workspaces",
                     "inspect_device", "retrieve_verified_result", "search_authorized_memory", "request_approval",
                     "schedule_notification"}
    assert all(t["parameters"]["additionalProperties"] is False for t in tools.TOOLS)
    assert not any("approve" in n and n != "request_approval" for n in names)


def test_scopes_bad_arguments_and_unknown_tools_are_refused(store):
    s = sess(store, scopes=("read",))
    assert "may not submit" in tools.call(s, "submit_task", {"request": "x", "idempotency_key": "k"})["error"]
    assert tools.call(s, "rm_rf", {})["error"] == "no tool 'rm_rf'"
    assert tools.call(s, "inspect_task", "{not json")["error"] == "arguments are not JSON"
    assert "idempotency_key is required" in tools.call(sess(store), "cancel_task", {"task_id": "job_x"})["error"]


def test_a_repeated_submission_acts_once(store, tmp_path, monkeypatch):
    from pcim.kernel import queue
    monkeypatch.setenv("PCIM_HOME", str(tmp_path))
    monkeypatch.setattr(queue, "ensure_worker", lambda home: None)
    s = sess(store)
    a = tools.call(s, "submit_task", {"request": "what is 15% of 80", "idempotency_key": "k1"})
    b = tools.call(s, "submit_task", {"request": "what is 15% of 80", "idempotency_key": "k1"})
    assert a["ok"] and a["task_id"].startswith("job_") and b["task_id"] == a["task_id"] and b["repeat"] is True
    assert queue.counts(open_store(tmp_path)) == {"queued": 1}


def test_a_result_is_given_only_verified_and_only_to_a_vendor_the_person_allowed(store):
    from pcim.kernel import queue
    j = queue.enqueue(store, "what is 2 + 2")
    st = tools.call(sess(store), "retrieve_verified_result", {"task_id": j})
    assert st["answer"] is None and st["state"] == "queued" and "not verified" in st["note"]
    assert "consent" in tools.call(sess(store, vendors=set()), "search_authorized_memory", {"query": "x"})["error"]


def test_a_task_waiting_on_a_dead_worker_reads_as_waiting_for_device(store):
    from pcim.kernel import queue
    j = queue.enqueue(store, "what is 2 + 2")
    queue._claim(store)
    assert tools.task_state(sess(store), j)["state"] == "waiting for device"


def test_request_approval_records_and_approves_nothing_and_callbacks_need_consent(store, monkeypatch):
    r = tools.call(sess(store), "request_approval", {"what": "deploy the site", "idempotency_key": "a1"})
    assert r["ok"] and "only the person approves it" in r["note"]
    assert store.x("SELECT status FROM phone_notify")[0][0] == "approval requested"
    monkeypatch.setattr(config, "load", lambda: {**config.DEFAULTS, "callbacks": False})
    assert "callbacks are off" in tools.call(sess(store), "schedule_notification", {"task_id": "job_x", "idempotency_key": "n1"})["error"]


# ------------------------------------------------------------------ the terminal side
def run_mayank(tmp_path, *args, **env):
    e = {**os.environ, "PCIM_HOME": str(tmp_path / "home"), "PCIM_EMBEDDER": "hashing-512", "PYTHONPATH": str(REPO / "src"),
         "MAYANK_NOTIFY": "0", "MAYANK_LINGER_S": "0", **env}
    return subprocess.run([sys.executable, "-m", "pcim.front", *args], capture_output=True, text=True, env=e, cwd=str(tmp_path),
                          stdin=subprocess.DEVNULL, timeout=120)


def test_nothing_is_called_without_setup_and_only_your_own_number_ever(tmp_path):
    assert run_mayank(tmp_path, "voice", "number").returncode == 1
    assert run_mayank(tmp_path, "call", "me", "--yes").returncode == 4
    r = run_mayank(tmp_path, "call", "+15555550999")
    assert r.returncode == 2 and "only your own number" in r.stderr
    r = run_mayank(tmp_path, "devices", "register")
    assert r.returncode == 2 and "relay deployed on the internet" in r.stderr


def test_status_shows_whether_secrets_exist_never_what_they_are(tmp_path):
    r = run_mayank(tmp_path, "voice", "status", "--json", MAYANK_SECRET_TWILIO_AUTH_TOKEN="s3cr3t-value")
    d = json.loads(r.stdout)
    assert d["secrets"]["twilio-auth-token"] is True and "s3cr3t-value" not in r.stdout + r.stderr


def test_a_call_me_dials_your_number_into_the_pin_flow(tmp_path, monkeypatch, cfg):
    from pcim.phone import cli
    monkeypatch.setenv("MAYANK_SECRET_TWILIO_AUTH_TOKEN", "tok")
    monkeypatch.setenv("MAYANK_SECRET_MY_NUMBER", "+15555550123")
    sent = []

    class Http:
        def post(self, url, **kw):
            sent.append((url, kw["data"]))
            return type("R", (), {"status_code": 201})()
    assert cli.place_call(cfg, http=Http()) == 0
    url, data = sent[0]
    assert url == "https://api.twilio.com/2010-04-01/Accounts/ACx/Calls.json"
    assert data["To"] == "+15555550123" and data["Url"] == "https://example.invalid/phone/twilio/incoming"


def test_mayank_voice_say_is_still_the_local_voice(monkeypatch):
    from pcim import alter as A
    from pcim.phone import cli
    seen = []
    monkeypatch.setattr(A, "main", lambda argv: seen.append(argv) or 0)
    assert cli.voice(["say", "hello"]) == 0 and seen == [["voice", "say", "hello"]]


def test_the_gateway_needs_no_python_multipart(monkeypatch):
    """An ALTER install has no python-multipart (FastAPI's form parser): the gateway reads Twilio's forms itself."""
    from pcim.phone import cli, server
    for name in ("python_multipart", "multipart"):
        monkeypatch.setitem(sys.modules, name, None)                        # as if not installed
    assert server.form_params(b"CallSid=CA1&From=%2B15555550123&Digits=&X=1&X=2") == {
        "CallSid": "CA1", "From": "+15555550123", "Digits": "", "X": ["1", "2"]}
    said = []
    assert cli.simulate([], out=said.append) == 0 and all("[OK" in x for x in said[2:])
