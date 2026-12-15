"""The voice session's control line: accept or reject the call OpenAI announced, then carry out the tools the voice model
calls, over the "sideband" WebSocket OpenAI's SIP guide describes (wss://api.openai.com/v1/realtime?call_id=…).

Endpoints and event names are as OpenAI's Realtime SIP guide documents them (POST /v1/realtime/calls/{call_id}/accept
and /reject; `response.function_call_arguments.done` in, `conversation.item.create` with a `function_call_output` and
`response.create` out). NOT YET RUN against the live service: that needs your OpenAI project, a Twilio number and a
public URL (docs/MAYANK_PHONE.md). The tests drive it with a stand-in socket and a stand-in HTTP client.

The WebSocket client is the `websockets` package, the `phone` extra; it is loaded only when a call is accepted."""
from __future__ import annotations

import json
import threading

API = "https://api.openai.com/v1/realtime/calls"
WSS = "wss://api.openai.com/v1/realtime?call_id={call_id}"


def accept(http, call_id: str, session: dict, api_key: str) -> int:
    r = http.post(f"{API}/{call_id}/accept", headers={"Authorization": f"Bearer {api_key}"}, json=session, timeout=10)
    return r.status_code


def reject(http, call_id: str, api_key: str, status: int = 603) -> int:
    r = http.post(f"{API}/{call_id}/reject", headers={"Authorization": f"Bearer {api_key}"}, json={"status_code": status},
                  timeout=10)
    return r.status_code


def _connect(url: str, api_key: str):
    try:
        from websockets.sync.client import connect
    except ImportError:
        raise RuntimeError("the phone line needs the websockets package: pip install 'contextual-intelligence[phone]'") from None
    return connect(url, additional_headers={"Authorization": f"Bearer {api_key}"}, open_timeout=10)


def serve_tools(ws, session) -> int:
    """Read the call's events until it ends; answer each tool call through tools.call. Returns how many were answered.
    A tool's answer is sent back as data for the model; the model then speaks (response.create)."""
    from .tools import call
    answered = 0
    for raw in ws:
        try:
            ev = json.loads(raw)
        except (TypeError, ValueError):
            continue
        if ev.get("type") != "response.function_call_arguments.done":
            continue
        out = call(session, str(ev.get("name", "")), ev.get("arguments") or "{}")
        ws.send(json.dumps({"type": "conversation.item.create",
                            "item": {"type": "function_call_output", "call_id": ev.get("call_id"), "output": json.dumps(out)}}))
        ws.send(json.dumps({"type": "response.create"}))
        answered += 1
    return answered


def start_sideband(call_id: str, api_key: str, session, connect=None) -> threading.Thread:
    """The control line, in a thread for the life of the call (the webhook has to be answered at once)."""
    def run():
        with (connect or _connect)(WSS.format(call_id=call_id), api_key) as ws:
            serve_tools(ws, session)
    th = threading.Thread(target=run, daemon=True, name=f"mayank-call-{call_id[:8]}")
    th.start()
    return th
