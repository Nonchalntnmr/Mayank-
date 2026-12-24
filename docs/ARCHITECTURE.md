# Architecture, in one page

The full specification is `docs/omega/ARCHITECTURE.md` (written at an earlier commit); the kernel is in
`docs/MAYANK_KERNEL.md`. This page is the map, and what changed on 2026-12-24.

```
mayank "…"  src/pcim/front.py
   ├─ a sum it reads whole ──────► kernel/solvers.py: computed, then checked by a second route; no model
   ├─ in an authorised project ──► goals.py: a coding goal; writes and tests wait for approval or a bounded grant
   ├─ something wanted ──────────► intent_compiler.py: a plan with its questions; nothing runs     (new)
   └─ anything else ─────────────► mayank.py ask ► engine.py ► routing.py ► one model, consent checked first
alter research …  src/pcim/alter.py ► invalidate.py (first test) ► watch.py (each later note)
mayank demo  src/pcim/demo.py: the research flow on made-up notes                                  (new)
```

- **Storage:** SQLite under `PCIM_HOME`, encrypted per record; a hash-chained audit log.
- **Model choice:** `src/pcim/routing.py` takes the cheapest allowed model whose tier meets the estimated need. Work
  with tools needs at least the middle tier. Above PERSONAL sensitivity only a local model may answer; secret text is
  refused. A provider that timed out is not tried again for the same request.
- **Local model:** `src/pcim/local_model.py` keeps one address and model name, loopback only. Set by
  `mayank models use-local`.
- **Serving:** `src/pcim/api.py` on 127.0.0.1 with a token.
- **Clients:** the page in `src/pcim/dashboard/`, the iOS prototype in `ios/`, both reading contract `docs/MAYANK_API_V1.md`.

One person, one computer. There is no multi-user service, and nothing here has been scaled.
