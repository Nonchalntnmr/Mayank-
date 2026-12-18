# 03 Cognitive Twin: reconnaissance and design (Phase 1)

Base: branch omega/integrate at 10b6d73. All paths are relative to `src/pcim/` unless they start with `tests/`. Nothing in the repo was changed except this file. One experiment was run offline with a recording adapter, in a scratch directory (`/private/tmp/claude-501/omega/a03/`).

## 1. Current state

### 1.1 What "the twin" is today
`twin.py` is a weekly review. It is a report generator, not a person model. Its docstring says so: every statement is computed from CI's records, "Nothing about the person is inferred beyond them", and the review "makes no model call" (twin.py:1-27). It reads interactions, attempts, project notes, claims and stated goals (`_facts`, twin.py:173-187) and produces `did / stuck / next / accountability / challenges / priorities` (Review, twin.py:110-130). The saved snapshot (`pcim-twin/1`, twin.py:134-141) holds derived counts only.

`twin_do.py` adds counts from `ci do` records, off by default, opt-in per user through `include_do` and `exclude_do`, audited (twin_do.py:36-64, 75-104). It returns integers only.

### 1.2 Does the twin change task execution? No.
- `twin` is imported in exactly one non-test place: `terminal.py` (terminal.py:64, 468, 542, 702). A grep over `src/` for imports of `twin`, `profile`, `learning` and `growth` finds no use of the twin in `mayank.ask`, `engine.ask`, `ask_routed`, `route`, `resolve_mode`, `horizon/runtime.py` or `kernel/`.
- `mayank.ask` just calls `ci.ask_routed` (mayank.py:846-870).
- `horizon/runtime.py:for_you` (runtime.py:320-334) reports only the mode decision and the routing preference. Its docstring says "nothing inferred here".
- `ci.resolve_mode` (engine.py:542-545) uses `modes.resolve(requested, default, task_type, growth_tasks)`. Precedence is request, then growth goal, then default (modes.py:116-124).
- The one behavioural path from the twin is `CognitiveTwin.apply` (twin.py:495-508). With `--apply`, a weekly adjustment adds a growth goal through `set_growth_goals`, which makes LEARN the mode for that task type. That is opt-in and weekly. It is not a per-request influence.
- `profile.intelligence_dna` (profile.py:64-79) is a read-only document. Its only importer is `engine.py` (engine.py:48, 743). It already separates stated, inferred and learned, but nothing in the request path reads it.
- `learning.ContinualLearner` (learning.py:62-122) is a per-user Bayesian posterior over which memory items to select. It is versioned, rollbackable and resettable. It influences which notes are sent, not what the person prefers.

### 1.3 What does change execution: stored memory, and it works
`engine.select_context` takes `memory.current(user_id)`, scopes by project, applies egress, builds candidates and lets the learned policy choose within a token budget (engine.py:307-358). Candidates include all standing items (preference, constraint, goal) as one channel (policy/candidates.py:70-73), plus pinned items. Chosen items go to the packet as `profile` if pinned and user-stated or above, else as `memories` (engine.py:348, 406-410). The receipt records `sent`, `withheld_by_egress`, `selection` and `route` (engine.py:419-445).

Measured with a recording adapter (Section 3 uses the same method). Before: `ask_routed("u", Q)` gives `receipt["sent"] == []`. After `remember(..., "preference")` and `remember(..., "goal")`: `sent == [("goal","notes"), ("preference","notes")]`. So stated context already changes what is sent. Three gaps:
1. Selection is by a learned policy under a budget. A stated preference is a candidate, not a guarantee, and it is not tied to a task type.
2. Nothing acquires context except an explicit `ci remember` (cli.py:72, 122). Repeated behaviour is never turned into a proposal, so no person model forms on its own.
3. Memory never changes mode, plan or route. `resolve_mode`, `route` and the planner do not read it.

### 1.4 Assessment against the requested properties (the memory layer is the real person store)

| Property | Where | Verdict |
|---|---|---|
| Observed vs inferred vs hypothesis kept distinct | Trust enum: UNTRUSTED, INFERRED, IMPORTED, USER_STATED, USER_CONFIRMED (types.py:24-44). `gate_kind` downgrades a standing kind (preference, goal, constraint) below USER_STATED to a `fact` and holds the proposed kind in provenance (sovereignty/injection.py:58-66, memory.py:102-107). `intelligence_dna` splits stated / inferred / learned (profile.py:68-75). | Partial. Stated vs inferred is solid. "Observed" (counts from records) lives in twin.py snapshots, not in memory. "Hypothesis" does not exist as a state: an INFERRED item is applied to context like any other. |
| Confidence | `MemoryItem.confidence`, validated 0..1 (memory.py:90). `effective_confidence` (memory.py:53-57). Only the learned policy uses it (candidates take `effective_confidence`, engine.py:333). No evidence count or interval is stored. | Present, thin. |
| Temporal decay | Inferred items: half-life by kind (memory.py:36, 53-57). Goals: TTL of 180 days unless restated (memory.py:35, 110-111). Facts, constraints and user-stated preferences do not decay, by design (memory.py:15-17). | Present and reasoned. |
| Provenance | `source`, `trust`, `parents` (lineage), `provenance` dict, `tags`, audit line per write (memory.py:113-149). Egress follows lineage through ancestors and withholds if one was deleted (sovereignty/egress.py:46-70, 79-84). | Strong. |
| Contradiction resolution | Keyed assertions supersede by trust then valid time; a weaker or older claim opens a conflict (memory.py:121-141). Same claim again is a reaffirmation (memory.py:124-129). Conflicted items are flagged in the packet (engine.py:342). Resolution of an open conflict needs a user action. | Strong for keyed items. Free-text items have no key, so they accumulate. |
| User correction | `correct` (memory.py:152-172): the corrected claim takes over the old valid time and the old row was "never true". `retract` and `restore` are reversible (185-194). `delete` cascades by lineage and is irreversible (201-218). `confirm` promotes a held proposal (174-183). | Strong. |
| Consent | Non-user sources need a "store" grant to write (memory.py:93-96) and an "egress" grant per vendor to send (egress.py:79-84). Twin counts from `ci do` are opt-in (twin_do.py:36-64). `ci weekly --deep` asks first (twin.py docstring). | Strong. There is no consent surface for "learn from my behaviour". |
| Cross-user isolation | `_owned` rejects other users' ids (memory.py:221-225). Egress rejects wrong-owner (egress.py:76-77). Project scope via `in_scope` (engine.py:146). Tests: tests/test_isolation.py (cross-user, cross-project, token), tests/test_memory_and_sovereignty.py (erasure, lineage, injection). | Strong. |
| Per-user learned state | `policy_for(user_id)` and a sealed per-user policy state (learning.py:69-86). Only the prior is shared, with caps and a promotion gate (learning.py:14-21). | Strong. |

Conclusion: the substrate is good. The missing part is a bridge. Nothing derives a candidate preference from the person's own recorded behaviour, nothing keeps it inert until confirmed, and nothing makes a confirmed one change a plan-level decision.

## 2. Design: "twin_model", the smallest bridge

Principle: add no store and no new trust level. Reuse `TemporalMemory` so consent, egress, decay, correction, deletion and isolation come for free. Add one module that (a) proposes, (b) applies, and (c) explains.

### 2.1 Dimensions (closed vocabulary, non-sensitive)
A small whitelist, each with a typed value and one defined effect. Anything else cannot be created.

| dimension | value | effect when applicable |
|---|---|---|
| `mode_default` (per task type) | execute, amplify, learn, plan, challenge | default mode for that task type (see 2.3) |
| `answer_style` (per task type or all) | one of `concise`, `detailed`, `bulleted` | the stated preference text is pinned into the packet's profile section |
| `active_project` | a project id the person marked | scopes project memory without needing the folder; listed in the profile section |

No dimension covers health, religion, sexuality, politics, finance, identity or mood. `dimension` is validated against the whitelist in code, and `twin_model` never reads free text for inference. Statements typed by the person stay in ordinary memory (`ci remember`), which already carries sensitivity labels.

### 2.2 Entries and their epistemic status
Each entry is a `MemoryItem` with `source="twin"`, `tags=("twin", "dim:<name>", "tt:<task_type>")`, and `key="twin/<dim>/<task_type>"`:
- **stated**: the person says it (`ci twin set ...`). Trust USER_STATED, kind `preference`, confidence 1.0, `source="user"`, pinned. Source `user` means the existing egress grant applies.
- **inferred (proposal)**: derived from records. Trust INFERRED. `gate_kind` stores it as kind `fact` with `proposed_kind=preference` (memory.py:102-107), so by existing rules it is not a standing preference and is not pinned. `provenance` holds `{evidence: {k, n}, window_days, rule, from: [interaction ids]}`, and `parents` hold the stored evidence items where there are any. Confidence is the lower Wilson bound (growth.wilson, already imported by pilot.py:27).
- **hypothesis**: evidence below the threshold. Not stored. `propose()` returns it with `status="hypothesis"` so the person can see "2 of 3 requests, not enough". It is never applied and never sent.
- **observed**: raw counts. They stay in `twin.py` snapshots, which are already counts-only. The new module only reads them to derive a proposal.

Promotion is one step and only by the person: `memory.confirm` (memory.py:174-183) makes it USER_CONFIRMED and promotes it to `preference`; `pin` makes it a profile item. A twin proposal is applicable only when `trust.rank >= USER_STATED`. This enforces "inferred never changes execution on its own".

### 2.3 Derivation rule (one, deterministic, no model call)
`propose_mode_defaults(ci, uid, now)` reads the person's own interactions in the last 60 days from `window_interactions` (evaluation.py:30-33). The input is `receipt.intelligence_mode.source == "request"`, so only modes the person explicitly asked for count (twin.py:286 reads the same field). For a task type T, if one mode M was explicitly requested on at least 4 of the last 5 explicit requests (min n = 5, Wilson lower bound at least 0.5), propose `mode_default[T] = M`. Otherwise report a hypothesis. A proposal decays with the existing 120-day half-life for inferred preferences and expires if the person stops. Retracting or deleting it also removes the evidence items it cited.

Opt-in: `ci twin learn on|off` grants the `twin` source a "store" grant and an "egress" grant for the vendors the person already authorized, audited like `twin_do` (twin_do.py:41-54). With learning off, `propose` returns `None` and nothing is stored.

### 2.4 Applying it (two hooks, both optional and off when nothing is confirmed)
1. **Mode.** `modes.resolve` gains an optional `twin: tuple[str, str] | None` (mode, item id). Precedence becomes: request, growth goal, twin default, person's default, built-in default. The decision carries `source="twin"` and `why="you asked for <mode> on 4 of your last 5 <type> requests, and confirmed it (<item id>)"`. Call sites: `engine.resolve_mode` (engine.py:542-545) and the inline resolve in `engine.ask` (engine.py:398-403). Both ask `twin_model.mode_for(ci, uid, task_type)`, which returns `None` unless the item is current, USER_STATED or above, and not conflicted. Effect: `md.mode`, `md.directives` and `md.among` change, and so does the `DIRECTIVES` list in the packet (engine.py:406-410).
2. **Context.** After `select_context` in `engine.ask` (engine.py:394), `twin_model.pinned_for(ci, uid, task_type, project_id)` returns confirmed `answer_style` and `active_project` items for that task type. They are merged into `profile` ahead of the policy's choice, so they cannot be dropped by the budget. They go through the same egress and credential filters first (engine.py:379-392 run before this point, so the hook goes just after them). The receipt gets `receipt["twin"] = {"applied": [{id, dim, value, trust, why}], "skipped": [...]}`.

`for_you` (horizon/runtime.py:320) adds `out["twin"] = receipt-style list`, so the terminal can show what shaped the request. That is a display change only.

### 2.5 Person controls
`ci twin show` lists stated, proposed, hypothesis, and what each changed (from receipts). `ci twin set|confirm|reject|forget <id>` map to `remember`, `confirm`, `retract` and `delete` (cascade). `ci twin learn off` stops proposals and leaves stored items alone. `reject` writes a retracted item with the same key, so the same proposal is not made again until the evidence changes (evidence hash in provenance).

### 2.6 Why this is the smallest change
It reuses the memory layer for decay, supersession, consent, egress and deletion. The new logic is one derivation rule, one whitelist, and two small hooks. It does not alter the learned policy, the router, the planner or `twin.py`'s review. It cannot infer a sensitive attribute because the vocabulary is closed. It makes no model call.

## 3. Offline acceptance test (asserts on what was sent and decided, never on prose)

`tests/test_twin_model.py`. Use the `Recorder` adapter pattern from tests/test_amplify.py:57-76 (records prompts, `can_plan = False`), `PersonalCI(tmp_path / "data", seed=0)`, `ci.onboard("u", "A", ("claude-cli",))`, `PCIM_EMBEDDER=hashing-512` (tests/conftest.py).

```python
Q = "Write a function that parses a CSV header"          # classifies as code

def test_a_confirmed_mode_default_changes_the_mode_and_the_packet(tmp_path):
    ci, recs = make(tmp_path)                            # Recorders for haiku/sonnet/opus
    first = ci.ask_routed("u", Q)
    assert first.receipt["intelligence_mode"] is None or first.receipt["intelligence_mode"]["source"] != "twin"
    assert first.receipt.get("twin", {}).get("applied", []) == []
    for _ in range(5):                                    # five explicit requests for learn on code
        ci.ask_routed("u", Q, mode="learn")
    twin_model.learn_on(ci, "u")
    props = twin_model.propose(ci, "u")
    p = next(x for x in props if x.dim == "mode_default" and x.task_type == "code")
    assert p.status == "proposed" and p.value == "learn" and p.evidence == (5, 5)
    # inferred never applies on its own
    assert ci.resolve_mode("u", Q).source != "twin"
    ci.memory.confirm("u", p.item_id)
    later = ci.ask_routed("u", Q)
    md = later.receipt["intelligence_mode"]
    assert md["mode"] == "learn" and md["source"] == "twin" and p.item_id in md["why"]
    last = [r for r in recs.values() if r.prompts][-1].prompts[-1]
    assert modes.LEARN_DIRECTIVE in last.system + last.user   # the directive reached the model input
    assert first.receipt["prompt_sha256"] != later.receipt["prompt_sha256"]
    assert later.receipt["twin"]["applied"][0]["id"] == p.item_id
```

Further tests, same file, each with its assertion:
- test_hypothesis_is_shown_never_stored_or_sent (proposed name): 2 explicit requests give `status="hypothesis"`, `ci.memory.current` holds no twin item, and `receipt["twin"]["applied"] == []`.
- test_learning_is_off_until_the_person_opts_in (proposed name): `propose` returns `None` with no grant, `learn_on` writes an audit entry `twin.include`, and `learn_off` stops new proposals.
- test_a_stated_answer_style_is_pinned_ahead_of_the_budget (proposed name): set `budget_tokens` very low, fill memory with filler items, and assert `receipt["sent"]` contains the style item with `where == "profile"`. A second ask for a different task type must not contain it (`tt:` scope).
- test_correction_and_forget_remove_the_effect (proposed name): `memory.correct` on the item changes the applied value next request; `retract` removes it (`applied == []`); `delete(cascade=True)` removes the item and its evidence parents (`store.get_item` is `None`).
- test_a_changed_mind_supersedes_not_accumulates (proposed name): stating `learn` and then `execute` under the same key leaves exactly one current item, and the old one stays in `as_of`.
- test_decay_and_expiry (proposed name): with a frozen `now`, an unconfirmed proposal's `effective_confidence` halves at 120 days, and `mode_for` ignores an expired or unconfirmed item.
- test_isolation (proposed name): user `v` with the same history gets no item from `u`, `mode_for("v")` is `None`, and the receipt of `v` lists none of `u`'s ids. `u`'s items never appear in `v`'s `memory.export`.
- test_no_sensitive_dimension (proposed name): `twin_model.set(ci, "u", dim="health", ...)` raises `ValueError`, and `propose` output keys are a subset of the whitelist.
- test_egress_still_governs (proposed name): revoke the vendor grant; `applied == []`, `withheld_by_egress` lists the style item, and nothing reaches the recorder.
- test_credential_shaped_style_text_is_withheld (proposed name): a style item containing a key-shaped string is withheld (engine.py:379-392 path).
- test_receipts_are_content_free (proposed name): `receipt["twin"]` and the audit lines hold ids, dimension names and counts only (audit refuses content-sized strings, per tests/test_memory_and_sovereignty.py:231).

Run: `PYTHONPATH=src PCIM_EMBEDDER=hashing-512 pytest tests/test_twin_model.py tests/test_twin_do.py tests/test_memory_and_sovereignty.py tests/test_isolation.py tests/test_amplify.py -q` (targeted only).

## 4. Phase 2 ownership

New files (owned outright):
- `src/pcim/twin_model.py` (dimensions, `propose`, `set`, `learn_on|off`, `mode_for`, `pinned_for`, `explain`).
- `tests/test_twin_model.py`.
- docs/omega/03_twin_model.md (proposed name) (short user-facing note; only if the coordinator wants it).

Minimal hooks in shared files (smallest possible diffs; to be coordinated with the other agents who touch them):
- `src/pcim/modes.py`: add the optional `twin` argument to `resolve` and the `source="twin"` branch (about 6 lines).
- `src/pcim/engine.py`: `resolve_mode` (542-545) and `ask` (398-403, plus one call after 392 and one receipt key at about 445). About 15 lines. `engine.py` is likely shared with Agent 01 or 02, so the hooks should be one function call each so conflicts stay trivial to merge.
- `src/pcim/terminal.py`: `cmd_twin` subcommands `learn`, `set`, `show`, `confirm`, `reject`, `forget` (terminal.py:695). This is shared with the terminal owner.
- `src/pcim/horizon/runtime.py`: `for_you` adds the twin list (display only). Optional, after the engine hooks land.

Not touched: `twin.py` review logic, `twin_do.py`, `profile.py`, `beliefs.py`, `learning.py`, `growth.py`, `memory.py`, `policy/*`, `routing.py`.

## 5. Risks and open points
- Whether `PCIM_EMBEDDER=hashing-512` classifies `Q` as `code` must be checked when writing the test; if not, the test should pick a prompt that `classify_task` maps to `code` (modes and routing use the same classifier).
- `ask_routed` is called outside a project in the test. Project-scoped twin items use `in_scope` (engine.py:146) and are covered by a separate test.
- The prompt-level assertion on `LEARN_DIRECTIVE` depends on `ContextPacket` rendering directives into `system` or `user`; if it renders elsewhere, assert on `md.directives` and on `packet_hash` instead.
- Short-term conversation memory is separate and is not designed here. The twin item `active_project` should not be confused with a session's current topic.
- Engine hook conflicts with other agents are the main schedule risk. Keep each hook to one line plus an import.
