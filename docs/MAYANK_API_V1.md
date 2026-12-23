# MAYANK API, contract mayank/1

The record of one hypothesis is the same in the terminal (`alter research show WATCH --json`), on the page, and
through the HTTP API. Its shape is fixed by these two files:

- [`docs/api/mayank-v1.schema.json`](api/mayank-v1.schema.json): JSON Schema (draft-07, using type, enum, const,
  required, properties and items).
- [`docs/api/mayank-v1-sample.json`](api/mayank-v1-sample.json): a synthetic record that every client decodes in its
  own tests.

`tests/test_one_record.py` checks both the live record and the sample against the schema.

## Versioning

**Every record carries `"contract": "mayank/1"`.**

- **Adding a field or an enum value keeps the version.** A client ignores a field it doesn't know, and should show an
  unknown enum value as the raw word.
- **A breaking change gets a new version.** Removing or renaming a field, or changing its type or meaning, makes
  `mayank/2`, served beside `mayank/1` until clients move.

## Access

- **The server listens on 127.0.0.1 only.** Every route needs the bearer token from `alter setup`; without it the
  answer is 401.
- **Nothing here is exposed to the network,** and no remote client is supported yet.
- **The iOS prototype reads a record you export and send it yourself,** or uses sample data. It has no live
  connection until pairing with a per-device token over TLS exists.

## Routes

| method and path | what | model call |
|---|---|---|
| `GET /v1/mayank/watches` | every watch | no |
| `POST /v1/mayank/watches` `{"hypothesis"}` | put a hypothesis under watch | yes |
| `GET /v1/mayank/watches/{id}` | **the record** (contract mayank/1) | no |
| `POST /v1/mayank/watches/{id}/assumptions/{aid}` `{"action": "confirm"\|"correct"\|"drop"\|"restore", "text"?}` | your word on one assumption; `aid` may be `all` (confirm) | no |
| `POST /v1/mayank/watches/{id}/assumptions` `{"text"}` | add an assumption | no |
| `POST /v1/mayank/watches/{id}/alerts/{ref}/decision` `{"decision": "retain"\|"revise", "why", "to"?, "note"?, "unless"?}` | decide an objection; `ref` is its `obj_…` id or its note id | no |
| `POST /v1/mayank/watches/{id}/alerts/{ref}/feedback` `{"verdict": "useful"\|"knew"\|"noise"\|"clear"}` | rate an objection | no |
| `POST /v1/mayank/watches/{id}/alerts/{ref}/reopen` `{"why"}` | open an objection again (one you resolved, or a threat a note of yours answered), with your reason | no |
| `POST /v1/mayank/watches/{id}/method` `{"method": "retrieval"\|"two-step"}` | how the watch checks each new note | no |
| `POST /v1/mayank/watches/{id}/retest` | test again with the assumptions as left | yes |
| `GET /v1/mayank/watches/{id}/history` | wordings and decisions | no |
| `POST /v1/mayank/watches/{id}/stop` `{"outcome"?: "held"\|"failed"}` | stop watching (the record stays); the outcome scores your prediction | no |
| `POST /v1/mayank/watches/{id}/prediction` `{"confidence"?: 0-100, "expected"?}` | what you expect, marked as after results | no |
| `POST /v1/mayank/invalidate` `{"hypothesis"}` | a test on its own (not kept) | yes |

**Errors:**

- 401: no token.
- 404: unknown watch, objection or assumption.
- 409: no model may be used.
- 422: bad input, such as a decision without reasons, a revision without a new wording, or a correction without
  words.

## The record

| field | type | meaning |
|---|---|---|
| `contract` | `"mayank/1"` | |
| `id`, `created`, `hypothesis` | string | the watch's id, when it started, the wording now |
| `versions` | [{`wording`, `at`, `why`}] | the first wording, then each revision with its reasons |
| `stopped` | bool | |
| `prediction`, `outcome` | object or null | what you expected (`confidence`, `expected`, `matched` objection, `before_results`) and how it went (`value`: held or failed) |
| `method` | `"retrieval"` or `"two-step"` | how each new note is checked. `retrieval`, the default, is one call with the 8 nearest kept notes |
| `assumptions` | [{`id`, `text`, `status`, `was`}] | `status`: `proposed`, `confirmed`, `corrected` (`was` is the first wording), `dropped` or `added` |
| `assumptions_unknown` | bool | the model's reply could not be read, so the list is not "none" |
| `objections` | [Objection] | open and reopened first, strongest first |
| `answered` | [{`note`, `text`, `why`, `answered_by`, `origin`, `at`, `by_your_reasons`}] | threats another note of yours answers; `by_your_reasons` when the answer was only your own earlier reasons |
| `support` | [{`note`, `text`, `source`, `origin`, `sha256`, `why`, `target`, `assumption`, `verified`}] | notes the last test read as supporting; `verified` is false: the judge's reading, not checked (table fragments and passages of a few words are left out) |
| `test` | {`at`, `calls`, `cost_usd`, `considered`, `notes`, `unread`, `unjudged`, `unverified`, `uncovered`} or null | what the last test read, and what it could not decide |
| `history` | [{`at`, `decision`, `objection`, `alert`, `alert_text`, `why`, `hypothesis`, `to`?}] | decisions, oldest first |
| `assumption_log` | [{`at`, `assumption`, `action`, `text`?}] | your changes to the assumptions |
| `counts` | {`open`, `resolved`, `reopened`, `support`, `answered`, `assumptions`: {status: n}} | |
| `checked`, `calls`, `cost_usd` | numbers | notes the watch checked, model calls, and their cost |

**An Objection:**

| field | meaning |
|---|---|
| `id` | `obj_…`. Older records get an id worked out the same way every time they are read |
| `origin` | `test` (found by a test) or `watch` (raised by a note added later) |
| `state` | `open`, `resolved` or `reopened` |
| `note`, `text`, `source`, `file`, `sha256` | the note, the exact passage read, where it came from, and the sha256 of that passage |
| `why`, `type`, `strength`, `target`, `assumption`, `assumption_status` | why it threatens the hypothesis; its kind; `slight`, `moderate` or `strong`; the assumption it attacks and your word on that assumption |
| `decision`, `decisions` | the latest decision, and every decision `{decision, why, at, to?, unless?}`; `unless` is what would change your mind, read by the check |
| `material` | `false` for a slight or doubted threat: kept, not announced |
| `argument` | the test's group: objections making the same argument share it (`null` for one the watch raised) |
| `reopened` | each reopening, oldest first: new evidence `{at, note, text, file, sha256, why, strength}`, or `{at, why, answered_by}` when the note that answered it is gone |
| `feedback`, `addressed`, `doubted`, `edited`, `cleared_by_edit`, `reopened`, `at` | your rating; a note that addresses it but does not remove it; the reviewer's doubt; the section was edited; the edit cleared it; reopenings; when it was raised |
