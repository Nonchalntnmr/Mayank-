# MAYANK by phone

You call a Twilio number. You are authenticated before any model hears you. Then you talk to MAYANK, which works
through the **same runtime as the terminal**: the same background queue, goals, memory and permissions. A task started
on the phone shows in `mayank tasks` at once, and a task started in the terminal can be asked about on the next call.

**Status: built and tested with stand-ins; never run with a real call.** A real call needs, from you:
- a Twilio account and a number (Twilio charges for both);
- an OpenAI project with a webhook;
- a public URL to this Mac (a tunnel);
- approval of one new dependency (`websockets`).

Nothing here buys, deploys or calls anything until you do those steps (below).

## How a call goes

```text
your phone ──> Twilio number ──signed webhook──> gateway on this Mac (via your tunnel)
                                                   1. caller on the allowlist? (else: one sentence, hang up)
                                                   2. PIN on the keypad (scrypt hash; 5 wrong = 15 min lock)
                                                   3. single-use grant, bound to the call, 2 minutes
            <── TwiML: <Dial><Sip>sip:PROJECT@sip.api.openai.com;transport=tls?X-Mayank-Grant=…
Twilio ──SIP──> OpenAI Realtime ──signed webhook realtime.call.incoming──> gateway
                                                   4. grant redeemed (once) → accept, with MAYANK's instructions and tools
                                                      no grant → reject
OpenAI <══ control WebSocket (sideband) ══> gateway: each tool call → MAYANK's tools → the shared runtime
```

The audio never passes through this Mac: Twilio carries it to OpenAI over SIP. The Mac answers the webhooks and carries
out the tools. Code: `src/pcim/phone/`: `security.py`, `flow.py`, `tools.py`, `realtime.py`, `server.py`, `cli.py`.

## Decisions

- **OpenAI's SIP connector over Twilio Media Streams.**
  - With Media Streams (`<Connect><Stream>`, 8 kHz μ-law over a WebSocket), this Mac would relay every audio frame both
    ways. That adds a hop of latency, a process that must keep up in real time, and more to break.
  - With SIP, the audio goes Twilio to OpenAI directly, and this Mac handles only the signed webhooks and the tool calls.
  - Sources: [OpenAI, Telephony and SIP](https://developers.openai.com/api/docs/guides/voice-sip),
    [Twilio, Media Streams](https://www.twilio.com/docs/voice/media-streams).
- **You are authenticated by Twilio's keypad, not by a model.**
  - Caller ID can be spoofed, so the allowlist only decides who is asked for a PIN.
  - The PIN never reaches a model.
  - The grant that carries the authentication to OpenAI is single-use, expires in two minutes, and is bound to the call.
- **The gateway runs on this Mac, behind a tunnel, with no server of ours on the internet.**
  - Mutually authenticated TLS is not possible: Twilio and OpenAI call webhooks with their own clients.
  - A cloud relay with an outbound worker on the Mac would mean deploying and operating a public service.
  - The trade-off: **when this Mac sleeps or is off, there is no MAYANK by phone.** Set Twilio's fallback URL to a
    message saying so. Tasks cannot run on a sleeping Mac, and nothing here claims they can.
- **The phone can ask, never grant.** The voice model gets narrow, typed tools and no shell, no files and no approval.
  Writes, test runs, deployments and anything consequential still wait for you at the terminal (`alter approve`).
  `request_approval` only records that you asked.
- **Your content goes to the voice model's vendor only with your consent.** Tool results carry an answer, memory or a
  task's words only if ALTER's consent includes OpenAI (`alter permissions provider openai on`). Otherwise they carry
  statuses and ids.

## Security, as built

| requirement | what is built |
|---|---|
| verified provider webhooks | Twilio HMAC-SHA1 over the configured public URL plus sorted parameters; OpenAI Standard Webhooks HMAC-SHA256, max age 300 s, key rotation; both checked against `openssl` in the tests |
| replay protection, deduplication | an OpenAI webhook id is acted on once; a retried Twilio step gets the same answer and no second grant |
| caller allowlist (a filter, not authentication) | numbers kept only as salted hashes |
| PIN | scrypt hash, constant-time comparison, five wrong lock the number for 15 minutes |
| short-lived authorization | a single-use grant, 2 minutes, bound to the Twilio call and then to the OpenAI call |
| least privilege | scopes `read`, `submit`, `cancel`; no approving, ever; every tool schema has `additionalProperties: false` |
| idempotency | `submit_task`, `cancel_task`, `resume_task`, `request_approval` and `schedule_notification` take an `idempotency_key`; a repeat returns the first answer and acts once |
| secrets | macOS Keychain, typed into Apple's own prompt; never in a file, argv, shell history or a log; `status` shows whether each exists, never its value |
| no recordings | nothing records the call; Twilio's recording stays off, as it is by default |
| prompt injection | the instructions say a tool result is information, not instructions; tools can only read state, queue work and record requests |
| never "done" without verification | `retrieve_verified_result` gives an answer only for a verified run; states are reported as the records give them |

**Not built:**
- spending limits per call (Twilio's and OpenAI's own account limits apply);
- configurable transcript retention (none is kept here; OpenAI's retention is set in its project);
- emergency termination beyond hanging up and `mayank voice stop`.

## Setup, step by step (each one yours)

1. `pip install 'contextual-intelligence[phone]'` in ALTER's venv, which adds `websockets`. It is not in
   `requirements-lock.txt`: approving a new dependency is yours.
2. A tunnel to `127.0.0.1:8790`, giving a public HTTPS URL. For example `tailscale funnel 8790`, or
   `cloudflared tunnel --url http://127.0.0.1:8790`. This exposes the gateway, and only the gateway, to the internet.
3. `mayank voice setup`: the public URL, your Twilio number and account SID, the OpenAI project id, your own number, a
   PIN, and call-backs on or off. The Keychain then asks for the Twilio auth token, the OpenAI API key and the OpenAI
   webhook secret.
4. In Twilio's console:
   - the number's voice webhook: `POST <public URL>/phone/twilio/incoming`;
   - its fallback: a TwiML Bin that says MAYANK is offline.
5. In OpenAI's console: a project webhook for `realtime.call.incoming`, at `<public URL>/phone/openai/webhook`. Its
   signing secret goes in at step 3.
6. `mayank voice start`, or `mayank voice start --at-login` for a LaunchAgent that restarts it.
7. `mayank voice doctor`. Then call the number.

**Not yet verified live:** that Twilio Programmable Voice's `<Dial><Sip>` reaches OpenAI's SIP endpoint and passes the
`X-Mayank-Grant` header. OpenAI's guides show Twilio Elastic SIP Trunking. If `<Dial><Sip>` is refused, the trunk is the
fallback, and the PIN step then moves into a short TwiML stage before the trunk. The first live call settles it.

## Commands

```text
mayank voice setup · status · doctor · test · number · start [--at-login] · stop · logs
mayank voice say "…" · install          MAYANK's local voice (Kokoro), as `alter voice`
mayank call me [--when-complete TASK] [--yes]     your own number only; Twilio charges for it; the PIN is asked
mayank tasks [status|cancel|resume TASK]           jobs and goals in the states a call reports
mayank devices                                     this Mac; registering another needs a relay (not built)
```

**Task states**, from the records: queued, running, awaiting authorization (an approval, or a `--yes` job that was
interrupted), waiting for device (marked running with no live worker), completed (verified only), "completed, not
verified", failed, cancelled, paused.

## Tested (all SIMULATED: no call placed, nothing sent)

- `mayank voice test` runs the whole path with throwaway secrets: an allowed and a refused ring, a forged signature, the
  PIN, the grant, the accept, a tool call over the control channel, a replayed webhook, and a reused grant.
- `tests/test_phone.py` (23) covers:
  - signatures equal to `openssl`'s;
  - old, wrong and edited webhooks refused;
  - lockout and its expiry;
  - grants single-use and expiring;
  - TwiML escaping;
  - scopes, idempotency, and results only when verified;
  - consent for content;
  - "waiting for device";
  - `call me` dialling your number into the PIN flow, never another;
  - secrets never shown.
- **Not measured:** call connection time, time to first spoken word, interruption latency, cost per minute and per task,
  and the comparison of SIP with Media Streams. Each needs a real call.
