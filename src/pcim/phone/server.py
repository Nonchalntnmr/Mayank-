"""The phone gateway: the three webhooks Twilio and OpenAI call, on this Mac (127.0.0.1:8790 by default), reached from
the internet only through a tunnel you set up (docs/MAYANK_PHONE.md). Each request is verified before anything else.

    POST /phone/twilio/incoming   Twilio, when the number rings: allowlist, then a PIN on the keypad
    POST /phone/twilio/pin        Twilio, with the digits: a grant, then the call handed to OpenAI over SIP
    POST /phone/openai/webhook    OpenAI, when the call reaches it: the grant redeemed, the call accepted with the tools
    GET  /phone/health            whether this gateway is up (no detail)

Twilio may retry a webhook: a retried step gets the same answer it got the first time (no second grant). An OpenAI
webhook id is acted on once. Signatures are checked against the public URL configured, never the one this server sees
(a tunnel or a proxy changes it)."""
from __future__ import annotations

import os
import time

from fastapi import FastAPI, Request   # module level: route signatures are resolved from here (annotations are strings)
from fastapi.responses import JSONResponse, Response

from . import config, flow, security as S

PORT = int(os.environ.get("MAYANK_PHONE_PORT", "8790"))


def create_app(*, store=None, load=config.load, secret=config.secret, http=None, connect=None, where=None):
    from ..kernel.core import open_store
    app = FastAPI(title="MAYANK phone gateway", docs_url=None, redoc_url=None, openapi_url=None)
    st = store or open_store(config.home())

    def xml(body: str) -> Response:
        return Response(body, media_type="application/xml")

    async def twilio(request: Request, step: str, make) -> Response:
        cfg = load()
        params = form_params(await request.body())
        try:
            S.verify_twilio(cfg["public_url"].rstrip("/") + f"/phone/twilio/{step}", params,
                            request.headers.get("x-twilio-signature"), secret("twilio-auth-token") or "")
        except S.WebhookError:
            return Response("forbidden", status_code=403)
        key = f"twilio:{params.get('CallSid', '')}:{step}"
        row = st.x("SELECT body FROM phone_idem WHERE key=?", (key,))
        if row:   # Twilio retried this step: the same answer again, and nothing done twice
            return xml((st.open(row[0][0], f"idem:{key}") or {}).get("twiml", flow.say_and_hang_up("Goodbye.")))
        body = make(cfg, params)
        with st.lock:
            st.db.execute("INSERT OR IGNORE INTO phone_idem (key, t, body) VALUES (?,?,?)",
                          (key, time.time(), st.seal({"twiml": body}, f"idem:{key}")))
        return xml(body)

    @app.post("/phone/twilio/incoming")
    async def incoming(request: Request):
        return await twilio(request, "incoming", lambda cfg, p: flow.incoming(st, cfg, p, cfg["public_url"]))

    @app.post("/phone/twilio/pin")
    async def pin(request: Request):
        return await twilio(request, "pin", lambda cfg, p: flow.pin(st, cfg, p))

    @app.post("/phone/openai/webhook")
    async def openai_webhook(request: Request):
        body = await request.body()
        try:
            event = S.verify_openai(dict(request.headers), body, secret("openai-webhook-secret") or "")
        except S.WebhookError as e:
            return JSONResponse({"error": str(e)}, status_code=400)
        if not S.first_time(st, "openai:" + request.headers.get("webhook-id", "")):
            return JSONResponse({"duplicate": True})
        decision, plan = flow.realtime_incoming(st, load(), event)
        if decision == "ignore":
            return JSONResponse({"ignored": event.get("type")})
        import httpx
        from . import realtime
        key = secret("openai-api-key") or ""
        client = http or httpx.Client()
        call_id = str((event.get("data") or {}).get("call_id", ""))
        if decision == "reject":
            realtime.reject(client, call_id, key)
            return JSONResponse({"rejected": True})
        code = realtime.accept(client, call_id, plan["session"], key)
        if code < 300:
            from .tools import Session
            ci, uid, _ = (where or _where)()
            realtime.start_sideband(call_id, key, Session(plan["scopes"], st, ci, uid, call_id), connect=connect)
        return JSONResponse({"accepted": code < 300})

    @app.get("/phone/health")
    def health():
        return {"ok": True}

    return app


def form_params(body: bytes) -> dict:
    """Twilio's webhook body (application/x-www-form-urlencoded), by the standard library: FastAPI's own form parsing
    needs the python-multipart package, which an ALTER install does not have. A name given more than once keeps every
    value, in order (Twilio's signature covers them all)."""
    from urllib.parse import parse_qsl
    got: dict[str, list[str]] = {}
    for k, v in parse_qsl(body.decode("utf-8", errors="replace"), keep_blank_values=True):
        got.setdefault(k, []).append(v)
    return {k: v[0] if len(v) == 1 else v for k, v in got.items()}


def _where():
    from .. import front
    return front.where()


def main() -> int:
    import uvicorn
    uvicorn.run(create_app(), host="127.0.0.1", port=PORT, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
