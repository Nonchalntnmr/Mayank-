# Does accumulated context change what MAYANK sends? (offline, scripted)

Status: HYPOTHESES WRITTEN BEFORE THE FIRST RUN. The relevance labels in `run.py` (`REQUESTS`, `rel`) were
also written before the first run. Results are appended below the line marked RESULTS once the run exists.

## Question

Does context a user legitimately gave MAYANK through its public APIs (stated preferences via `remember`, an
active project, a stated twin answer style and mode default, earlier questions in the same sitting) change what
the second interaction sends to the model, compared with a first interaction by a new user? Every outcome is
checkable without judging prose. The model is the offline `MockAdapter`.

## Hypotheses (fixed before running)

Unit of pairing: one request, asked in interaction 1 (new user, baseline records only) and again in
interaction N (after context was added). 8 standalone requests plus 3 follow-ups = 11 pairs.

- H1 Stated preference. An ordinary `remember`d preference ("short answers, conclusion first") is not pinned, so it
  competes for the token budget: I expect it to reach the prompt in some but NOT all N-requests (reach < 11/11).
  The twin answer style (`set_stated`) is pinned and applied by `twin_model.apply_context`: I expect 11/11.
  Both are 0/11 in interaction 1 because they do not exist yet; that part holds by construction and is not evidence.
- H2 Mode and directives. After a stated twin mode default of `learn` for the `code` task type, requests the
  classifier calls `code` get mode `learn` with source `twin` and the learn directive in the prompt; other task
  types are unchanged. On main this is `not_available`.
- H3 Follow-up antecedent. With the sitting carried (`conversation.py`), the earlier question's words reach the
  prompt of the follow-up in 3/3 chains; asked cold (interaction 1) 0/3. On main `not_available`.
- H4 Superseded fact. In interaction N no superseded record is sent (0/11), on both trees, because
  superseded-row hiding already exists in `memory.current`. Expected NOT to be new in this effort.
  In interaction 1 the old value is current, so it may be sent; that is correct behaviour, not a defect.
- H5 Relevance. Labelled-relevant recall over all labels rises at N, partly by construction (new relevant records
  exist). The informative checks are (a) recall of records that existed at both stages, and (b) precision of what
  is sent. I expect no crowding out in (a) but under a tight budget I would not be surprised if it happens.
- H6 Tokens. N sends more tokens than 1 (context costs tokens). Expected sign: positive.
- H7 Retracted preference. A preference the user stated and then retracted is never sent (0/11 at N).

Failure criteria: any hypothesis whose count differs from the expectation is reported as a failure of that
hypothesis, not re-labelled.

---

# RESULTS

Command (from the repo root; `origin_main` is `git archive origin/main` extracted to scratch, commit 10b6d73):

```
git archive origin/main | (mkdir -p /private/tmp/claude-501/omega/a23/main && tar -x -C /private/tmp/claude-501/omega/a23/main)
PYTHONPATH=src PCIM_EMBEDDER=hashing-512 /Users/<user>/projects/contextual-intelligence/.venv/bin/python experiments/personal/run.py
PYTHONPATH=src PCIM_EMBEDDER=hashing-512 .../python -m pytest tests/test_personal_effect.py
```

Raw per-request rows and every statistic: `experiments/personal/results.json`. Budget 60 context tokens per request,
`ci.ask(..., "mock")`, 11 pairs (8 requests + 3 follow-ups), seed 0. Seeds 0-4 were also run: every count below is
identical across seeds and the token difference moves by under 3 tokens, so the policy's randomness is not a factor here.
n = 11 pairs; p-values are exact (McNemar for binary, sign-flip for counts) and describe this scripted set only.

## Verdicts on the hypotheses

| | Hypothesis | Result | Verdict |
|---|---|---|---|
| H1a | ordinary `remember`d preference reaches only some N prompts | 11/11 at N, 0/11 at 1 (McNemar p=0.001); main gives the same 11/11 | PREDICTION WRONG. It reaches every prompt on both trees; it is not new here. |
| H1b | twin answer style 11/11 | 11/11 at N, 0/11 at 1 (p=0.001); main `not_available` | holds, new on this branch. 0 at interaction 1 is by construction. |
| H2 | stated mode default applies to code-typed requests, only | applied 5/7 code-typed requests (R1, R3, R6, R7, F3); 0 directives on non-code requests; main `not_available` | PARTLY FAILS. F1 and F2 were code-typed when cold but the fenced conversation text made the classifier call them `learning`, so the default did not apply. |
| H3 | antecedent (earlier question verbatim) in the follow-up prompt | 3/3 at N, 0/3 cold (exact McNemar p=0.25, 3 pairs cannot reach 0.05); main `not_available` | holds, but see H5 on retrieval |
| H4 | no superseded record sent at N, on both trees | 0/11 on both; old deadline sent 10/11 at 1 (correct then), 0/11 at N | holds; NOT new here (hiding exists on main) |
| H5 | relevance does not degrade | see below | PARTLY FAILS |
| H6 | N sends more tokens | this branch +98.7 input tokens per request (p=0.001); main +6.9 (p=0.26) | holds; the cost is real |
| H7 | retracted preference never sent | 0/11 on both | holds; not new |

## Tokens (mean per request, input tokens as the mock counts them)

| subset | interaction 1 | interaction N | diff | p |
|---|---|---|---|---|
| this branch, 8 standalone | 273.9 | 330.0 | +56.1 | 0.008 |
| this branch, 3 follow-ups | 269.3 | 481.7 | +212.3 | 0.25 |
| origin/main, 8 standalone | 273.9 | 281.5 | +7.6 | 0.37 |

The extra ~50 tokens on standalone requests are the pinned twin style and the learn directive; the follow-up cost is
the carried earlier exchange (question and the mock's echo of its answer).

## Relevance, against labels written before the run

| measure (mean over pairs) | this branch 1 -> N | origin/main 1 -> N |
|---|---|---|
| precision of records sent | 0.14 -> 0.44 | 0.14 -> 0.35 |
| recall of labelled-relevant records incl. standing preferences | 0.21 -> 0.76 | 0.21 -> 0.49 |
| recall of request-specific labels only | 0.57 -> 0.41 (p=0.63) | 0.57 -> 0.50 (p=1.0) |
| recall of baseline records that existed at both stages (n=9) | 0.83 -> 0.28 (p=0.0625) | 0.83 -> 0.39 (p=0.125) |
| request-specific recall, 3 follow-ups | 0.50 -> 0.17 | 0.50 -> 0.50 |

The precision and all-label recall gains are mostly an artefact of the labelling: the two standing preferences are
labelled relevant to every request and are sent every time. Without them, relevant records are retrieved LESS often
at N, not more, on both trees. With a 60-token budget the added preferences, style and directives take room and the
baseline records that matter are pushed out (0.83 -> 0.28). In this offline setup the selection is nearly
relevance-blind either way: unrelated notes (gym, tyres, library) are sent in most requests at both stages. The
carried conversation did not help retrieve the follow-up's record: F1 sent `sup_contact` cold and not at N.

## What is new in this effort versus what already existed

- Existed on main: stated preferences reaching the prompt, supersession hiding, retraction, project-scoped notes.
- New on this branch: twin answer style (pinned, applied, in receipt), mode default and its directive, follow-up
  antecedent carried in the prompt.
- Not new, despite being in the task description: no `recall.py` exists in this worktree (`omega/personal`), so recall
  changes were not separately measured; superseded-row hiding was measured through `memory.current`/`ci.ask`.

## What this does not show

- Any answer quality. The model is `MockAdapter`, which echoes the notes it was sent. "Reached the prompt" is not
  "was used well", and an unhelpful extra note can lower quality.
- That anything helps a real person. One synthetic user ("ana"), 11 pairs, one scripted order, one seed that does
  not matter. p-values describe this script, not a population.
- Out-of-sample labels. Relevance labels were written by the experimenter before the run but for this exact corpus
  and request set (in-sample); the labelling of standing preferences as globally relevant inflates precision and recall.
- Retrieval quality with a real embedder. The run uses the offline `hashing-512` embedder, whose selection is close to
  relevance-blind here; the crowding-out result could be smaller or larger with the semantic embedder.
- Learning from behaviour. The twin style and mode default were stated (`set_stated`), not learned and confirmed; the
  propose-then-confirm path and `learn_on` were not exercised. Observed-habit adaptation is untested.
- Timing: interaction N is seconds after interaction 1; decay and the no-decay-for-standing-facts rule were not
  tested. Egress limits on carrying earlier answers (an answer resting on a record another vendor may not see) were
  not tested. The `Runtime.ask(follow=True)` path was not used; the harness builds the prompt with
  `Conversation.prompt` and calls `ci.ask`.
- That the follow-up mode miss (F1, F2) is general: it is two requests, but the mechanism (the wrapper changes the
  classifier's task type) is general to any follow-up.
