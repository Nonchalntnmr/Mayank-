# 17. Cross-examination of `twin_model` (commit 6aac63b, branch omega/twin)

Read-only review of `~/projects/omega-twin`: `src/pcim/twin_model.py`, `tests/test_twin_model.py`, and the hooks in `modes.py`, `engine.py` (`:354, :398-412, :452`, `resolve_mode` at `:552-558`) and `terminal.py:714-719`. Attack tests: `/private/tmp/claude-501/omega/a17/twin/test_attack_twin.py`, run with `PYTHONPATH=~/projects/omega-twin/src` (test test_path (proposed name) asserts the worktree is what was imported). Result: 14 passed; each "confirmed" below means the attack succeeded, each "refuted" means the defence held. Offline, mock/recording adapters, temp homes.

## Verdict

Sound in its core: off by default, closed vocabulary, templated content, user-scoped through the memory layer. Two real defects (T1, T2) and four smaller ones. T1 and T2 should be fixed before this merges.

| # | Issue | Verdict | Severity |
|---|---|---|---|
| T1 | System-initiated requests count as "explicit" evidence, so the twin can propose a default the person never chose | confirmed | Medium |
| T2 | `memory.correct` on a twin item bypasses the closed vocabulary: free text is applied and sent to the vendor | confirmed | Medium |
| T3 | `forget` leaves the applied value and item id in old receipts | confirmed | Low |
| T4 | An unconfirmed proposal is sent to the vendor as an ordinary note | confirmed | Low |
| T5 | `learn_off` leaves the twin store and egress grants live; the audit chain keeps twin rows after erase | confirmed | Low |
| T6 | Content and `value` can disagree after `correct` | confirmed | Low |
| T7 | Learning is on by default | refuted | |
| T8 | Request text leaks into stored content, provenance or audit | refuted | |
| T9 | Untrusted or API-written items can apply | refuted | |
| T10 | Cross-user leak | refuted | |
| T11 | Deleted or erased twin items remain in the database file or WAL | refuted | |

## Confirmed

### T1. A system request counts as an explicit mode request
`twin_model._explicit_modes` (`twin_model.py:110-121`) counts every interaction whose receipt says `intelligence_mode.source == "request"`. `twin.CognitiveTwin.deep` resolves `"amplify"` as a request for its own weekly prompt (`twin.py:608`, `purpose: "weekly-deep"`), and `twin._facts` excludes those rows precisely because they are not the person's (`twin.py:174-176`). `_explicit_modes` does not.

Test test_A3_system_requests_poison_proposals (proposed name), five weekly-deep calls:
```
proposals from system-initiated weekly-deep calls: [{'dim': 'mode_default', 'task_type': 'planning', 'value': 'amplify', 'evidence': (5, 5), 'item_id': 'mem_393a...', 'status': 'proposed'}]
```
Scenario: five weeks of `ci weekly --deep` and the twin proposes "my default mode for planning is amplify" with 5-of-5 evidence. It needs a confirm to apply, so the harm is a misleading proposal, not a changed default. Any other internal caller passing `mode=` (`challenge.py:102` passes `mode="challenge"`) has the same effect.
Fix: in `_explicit_modes`, skip rows whose `receipt["route"]["purpose"]` is set (as `twin._facts` does), and require a flag set by user-facing entry points rather than inferring from `source == "request"`. Test: the test above, expecting `propose` to return `[]`.

### T2. `correct` bypasses the closed vocabulary
`_check` guards `set_stated` only (`twin_model.py:62-71, 118-122`). `memory.correct` keeps `key`, `tags` and `pinned` of the old item and takes new free `content` with `value` unchecked (`memory.py:152-172`), at trust USER_CONFIRMED, which `_applicable` accepts (`twin_model.py:213-215`). `apply_context` then puts the item's content in the profile section and the vendor receives it.
Test test_A4_correct_bypasses_closed_vocabulary (proposed name):
```
ci.memory.correct("u", it.id, "I am being treated for depression; keep answers concise", value="concise")
free text reached vendor: True
```
This is the person's own act (REST `POST /v1/memory/{id}/correct`, `api.py:327`), so it is not an attack by a third party, but it defeats the headline guarantee "content is built from templates" and puts a sensitive statement into every request for the vendor's whole lifetime, pinned ahead of the budget.
Fix: in `apply_context` (and `mode_for`) render the content from `_TEXT[dim]` and `i.value` rather than reading `i.content`, and reject items where `content != template(value)`. Test: the above, asserting the word is absent from the prompt and the item reported under `skipped` with reason `not-templated`.

### T6. Content and value can disagree (same cause as T2)
test_A5_content_value_mismatch (proposed name): after `correct(..., "I prefer detailed answers", value="concise")` the item applies as `concise` while its text says `detailed`, and `show()` prints only the value. The person sees one thing, the vendor reads another. Same fix as T2.

### T3. `forget` leaves traces in receipts
Receipt `twin.applied` holds `{id, dim, value, trust}` and `intelligence_mode.why` embeds the value and id (`engine.py:411-412`; `modes.py:124-125`). Receipts are sealed per interaction and are not touched by `memory.delete`.
Test test_A8 (proposed name):
```
after forget, receipt still holds: ['learn', 'bulleted', 'mem_2282...', 'mem_3176...', 'default for code']
```
The memory item itself is gone from the db and the WAL (T11), so only the receipt retains "you set bulleted as your default for code". The vocabulary is non-sensitive, which is why this is Low. Same class as my finding 3 (copies of deleted data in interactions). Fix: tie into the purge-copies work (delete interactions whose receipt cites the id), or drop `value` and `why` from the receipt and keep ids only.

### T4. A proposal reaches the vendor before it is confirmed
The module says "nothing applies until you confirm" (`twin_model.py:11-13`) and holds an INFERRED item as an inert fact. An inert fact is still an ordinary memory item, so the normal selector can choose it, `learn_on` has already granted `twin` egress, and the receipt lists it under `sent`.
Test test_A7 (proposed name): `unconfirmed proposal in sent: True | in prompt: True`.
Effect: the vendor reads "For code requests, my default mode is learn." before the person has seen or confirmed it. Low sensitivity, but it contradicts the stated behaviour. Fix: exclude `TAG` items below USER_STATED from `select_context` candidates (one condition where `trusted(i)` is computed, `engine.py:300-360`), or grant `twin` egress only when the first item is confirmed. Test: assert the proposal id is not in `receipt["sent"]`.

### T5. Opt-out leaves grants; erase leaves audit rows
`learn_off` only flips a flag (`twin_model.py:98-100`); the `store` and per-vendor `egress` grants made by `learn_on` stay live. Test test_A2 (proposed name): `twin grants still live after learn_off: [('store','*'), ('egress','anthropic')]`. After `erase`, the audit chain still has `consent.grant source=twin` x2 and `twin.include source=learn` for the erased user (test test_A9 (proposed name)); this is my finding 5, not specific to the twin. Fix: `learn_off` should revoke the two grants it created (match on `note="twin: person model"`); the audit part waits for finding 5.

## Refuted

- **T7, default on.** test_A1_off_by_default (proposed name): ten explicit requests with no opt-in leave no twin item, no twin grant, `propose` returns `None` and `show()` is `{'learning': False, 'items': []}`. `twin_model.py:57-59, 170-172`. `ci twin show` calls `propose` only when learning is on (`twin_model.py:246-249`). The only code path that stores without the flag is `set_stated`, which is the person's own command.
- **T8, request text in stored content.** test_A13 (proposed name): a request containing a marker string, five times, then `propose`; the marker is absent from item content, provenance and audit rows. Content is `_TEXT[dim].format(tt=, v=)` with `tt` from `TASK_TYPES` and `v` from `DIMENSIONS` (`twin_model.py:41-44, 118-122, 186`); provenance holds counts, a window length and a hash of mode and counts (`twin_model.py:178-183`). The existing test `test_the_vocabulary_is_closed...` covers the same ground.
- **T9, untrusted write applies.** test_A6 (proposed name): a web-ingested item tagged `twin` (UNTRUSTED, key unset), and an INFERRED item with the right key and tag, both fail to apply (`_applicable` needs trust `>= USER_STATED`, `twin_model.py:213-215`). test_A11 (proposed name): the REST write path cannot set tags, so a forged `twin/...` key alone does nothing. Only the person's own `confirm`, `set` or `correct` promotes; T2 is the gap inside that.
- **T10, cross-user.** test_A10 (proposed name): `reject`, `forget` and `memory.correct` with another user's item id raise `KeyError` (`memory._owned`), `egress.check` returns `wrong-owner`. `show`, `mode_for`, `pinned_for` and `_explicit_modes` all take the uid and read through `memory.current` and `window_interactions`. The model is per-user; no population pooling.
- **T11, deletion.** `twin_model.forget` calls `memory.delete(cascade=True)`, which destroys the item key and flushes the WAL (`store.py:578-598`). test_A8 (proposed name) and test_A9 (proposed name) read the raw `pcim.db*` bytes after forget and after erase: the item text ("prefer bulleted", "prefer concise") is not present. Remaining traces are the receipt copies (T3) and audit metadata (T5).

## Sensitive-attribute inference and egress
- No inference of sensitive attributes. The module never reads request text (it reads only `task_type` and the receipt's `mode` field), the dimensions are `mode_default` and `answer_style`, and `_check` rejects other dimensions, values and task types (existing test plus test_A13 (proposed name)). T2 is the only route to arbitrary text, and it needs the person's own `correct`.
- Egress of twin entries goes through `ci.egress.check` plus the credential tripwire for non-local vendors, and a twin-sourced item needs its own grant (`twin_model.py:200-210`; existing test `test_egress_still_governs...`). The gap is T4 (an inert proposal travels as an ordinary note) and T5 (grants outlive `learn_off`).
- The receipt and audit hold ids, dimension names and a closed value only (`test_receipts_and_audit_hold_ids...`, test_A13 (proposed name)); T3 is about their persistence, not their content.

## Recommended fixes before merge
1. T1: exclude system-purpose and internal-mode requests from `_explicit_modes`.
2. T2/T6: render applied content from template and value; refuse mismatches.
3. T4: keep sub-USER_STATED twin items out of candidate selection.
4. T5: `learn_off` revokes the grants `learn_on` made.
5. T3: follow the purge-copies fix, or drop `value` and `why` from the receipt.
