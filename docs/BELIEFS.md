# Beliefs

A belief is how sure you are of a claim MAYANK already shows: a challenged hypothesis, one of its
assumptions, a claim from a project's ledger, a debate, or a goal. It keeps that record's id. You state a
confidence, evidence moves it by Bayes' rule, a change travels to every belief that rests on it, and
when the claim resolves your calibration is scored. The engine is `src/pcim/beliefs.py`; the page is
the belief panel in MAYANK's inspector, and the calibration view (`B`, or `:calibration`).

Nothing here calls a model. A model's words reach a belief only as a proposal, and a proposal never
counts until you accept it.

## What is stored

One sealed JSON document per person, in policy state `mayank_beliefs`, encrypted with the person's key
like every other policy state. Each belief holds:

- `stated`: every confidence you stated, `{p, provenance: "stated", ts}`. The last is used; the first is
  scored. It is read as **"assuming what it rests on holds"**.
- `evidence`: `{id, direction: supports|contradicts, strength: slight|moderate|strong, text, provenance,
  by, status, ts}`, and `reliability` (0.05 to 1) when you trust the source less than fully. Provenance is one of:
  - `stated`: yours. Counts.
  - `observed`: a record ALTER holds: a `run_tests` task it executed. The result decides the direction
    (passed supports, failed contradicts), as when a test settles a claim in the ledger; or a goal that
    has finished (`ref` is its id: done with no correction supports, anything else contradicts). Counts.
  - `proposed`: a model's, with its name. `pending` until you accept it (it then counts, at the strength
    you choose) or reject it. The API refuses to accept `proposed` evidence from a client.
- `rests_on`: the beliefs this one needs. A link that would close a loop is refused.
- `otherwise`: every `{p, provenance: "stated", ts}` you gave for how likely the claim is even if something it
  rests on fails (its other support). The last is used; absent, it is 0.
- `history`: append-only `{ts, own, effective, cause}` for every change, propagated ones included
  (with `via` and `root`).
- `resolution`: `{outcome: held|failed, ts, own, effective, first}`, set by you.

Where proposals come from: every turn of a debate about the record (`for` supports, `against`
contradicts; the debate's `about` field names the record, otherwise the debate itself is the belief),
and, for a challenged hypothesis, each counterexample and the strongest objection. They arrive when you
first hold a belief in the record, and after each new debate turn. Text is the first sentence. Strength
is `moderate`.

## The formulas, and the mechanism each drives

The reference cases are `tests/fixtures/beliefs_vectors.json`; the
engine reproduces every one to 1e-9.

1. **Own probability**, P(claim | what it rests on holds):

       own = sigmoid( logit(clamp(p0, 0.01, 0.99)) + Σ ±r ln BF ),  clamped to [0.001, 0.999]
       BF: slight 1.5, moderate 3, strong 10;  + supports, − contradicts
       r: the item's reliability, 1 unless you said you trust its source less (0.05 to 1)

   Bayes' rule in log-odds: each counted item multiplies the odds by its factor, BF^r. The factors sit at the
   usual Bayes-factor thresholds (3 to 10 "moderate", 10 to 30 "strong", Lee and Wagenmakers after Jeffreys).
   Reliability tempers the likelihood (BF^r, as a power prior discounts data): a source you half trust moves the
   log-odds half as far. It drives the number on
   the belief, the arithmetic the inspector shows (prior → ×BF … → own), and the peak's height.
2. **Effective probability**, P(claim):

       H = Π effective(assumption)
       effective = own × H + min(otherwise, own) × (1 − H)

   Total probability over whether everything it rests on holds, the assumptions independent. With otherwise
   = 0 (the default) it is a noisy-AND, own × H: every assumption is necessary, and a change in one scales the
   claim, and all that rests on it, by the same ratio. A claim with other support (otherwise > 0) moves less,
   and if what it rests on fails it keeps that support. It is capped at own, so an assumption holding never
   makes a claim less likely. It drives propagation:
   a change to any belief recomputes every belief resting on it, transitively, in topological order
   (Kahn's algorithm), each with a history entry. The page draws this as a pulse along each `rests_on`
   link, one step per depth, and moves the dependent's peak when the pulse arrives.
3. **A resolved belief** keeps the own and effective probability it had when it resolved (that is what is
   scored), and closes: its confidence, evidence and links no longer change. For what rests on it, it
   counts as 1 if it held and 0 if it failed, conditioning on what was observed (a failed one leaves what rests
   on it at its `otherwise`). Resolving a hypothesis
   also settles its challenge record the same way, and a claim its ledger entry, so the challenger and
   the verifier models are scored on the same outcome; a record already settled the other way is a
   conflict (409).
4. **Brier** = (p − outcome)², held = 1, failed = 0. Calibration uses resolved beliefs only:
   - the first stated confidence and the effective probability at resolution, each against the outcome;
   - "updating helped" = mean(Brier_first − Brier_final); above 0, the evidence moved you toward what happened;
   - ten reliability bins only from 10 resolved beliefs; below that, "n resolved; N more needed";
   - the challenger's own calibration, exactly as `challenge.metrics` computes it, beside yours.
5. **Self-marked checks.** In a test MAYANK writes and marks, you pick 50, 60, 70, 80, 90 or 99% before
   checking. The attempt is recorded exactly as `/v1/growth/probe` records it, so mastery (BKT) moves as
   before; the confidence goes in a side map (`mayank_test_confidence`) keyed by the attempt. Reported
   overall, per skill and per level: Brier, accuracy, mean confidence, and over- or underconfidence.
   Forgetting a skill forgets these too.

## Assumptions, and how they fail

- **The factors are a fixed scale, not learned likelihoods.** "Strong" means a likelihood ratio of 10
  because you said so. Two people's "moderate" differ. How diagnostic the finding would be is the strength;
  how far you trust where it came from is the reliability. Both are your judgement.
- **Evidence items are treated as independent.** Three items reporting the same fact count three times.
  Nothing detects double counting.
- **Assumptions are independent, and necessary unless you give other support.** A claim that survives an
  assumption failing is understated until you say how likely it is without it (`otherwise`), and that is one
  number for "not everything holds", not one per assumption. Correlated assumptions (two that fail together)
  are double-penalised. Evidence on a claim moves only its own probability, never what it rests on.
- **The first stated confidence is conditional** ("assuming what it rests on holds"), but it is scored
  against the claim's outcome. For a belief with assumptions, Brier_first therefore mixes in the
  assumptions; Brier_final, from the effective probability, does not.
- **Small n.** Below 10 resolved beliefs the diagram is withheld, and every small sample says so.
- **Outcomes are what you record.** Nothing verifies that a claim held.
- **A model's proposal can be accepted uncritically.** Acceptance is a person's decision; MAYANK only
  makes sure it is one.

## Goal predictions

Goals are what you run every day, so each one can be a prediction that ALTER's own records settle.

**The claim:** "this goal ends done, with no correction from you." The belief's id is the goal's id and
its label is `Done with no correction from you: <the objective>`.

**Asking.** When you start a goal from a terminal (`alter "…"`, `alter goals start`, `alter say` to a
finished goal, or a goal in the `alter` conversation), ALTER asks one line: `How sure are you it ends
done with no correction from you? 1–99 %, Enter to skip`. Enter skips. A bad answer is asked once more,
then skipped. An answer is a stated confidence like any other (`beliefs.state_confidence`). Nothing
asks when input or output is not a terminal, so scripts, tests and background workers never block. A
correction starts a follow-up goal, which is a new prediction and is asked again. Nothing is ever
created for a goal you did not answer for.

**Held and failed.** ALTER's goal record decides, not you:

- *held*: the goal finished `done` (verified, unchanged, answered, or accepted by you with
  `alter goals accept`), and you have filed no correction of it;
- *failed*: it finished `unverified`, `failed`, `stopped` or `cancelled`;
- *failed, later*: you correct it (`alter say GOAL "…"` or `/fix …`). If it had resolved held, its
  outcome is corrected to failed, and the follow-up goal is a prediction of its own.

Cancelled counts as failed, as in the pilot's rule that a cancelled goal is not verified-done:
cancelling a bad run cannot hide a miss.

**Resolved by the record.** When a goal ends (a background worker included) or is corrected, ALTER
settles your prediction, if you made one, and stores `by: "ALTER's goal record"` in the resolution.
If settling fails, the goal's outcome is kept as it is and the audit log notes `belief.goal_unsettled`.
Only the record resolves it: resolving a goal's prediction by hand is refused, whether the goal is
still going or has ended, and whether or not your answer agrees with the record. Nothing can be stated
about a goal once it has ended, neither a confidence nor evidence: hindsight is not a prediction, and
it would flatter the calibration.

Observed evidence for another belief can name a finished goal, read the same way as its prediction:
done with no correction supports, anything else contradicts (`goal <id>: done, then corrected by you`
when a correction is the reason). A goal's own end is not evidence for its own prediction.

**Shown.** `alter goals show GOAL` has a line such as `prediction: you said 80% · it held`. Resolved
goal predictions appear in the calibration view like any other belief; their label says what was
claimed. A goal's belief panel is not in MAYANK's inspector yet: state it from the terminal, or through
the API with the goal's id.

**Limit.** Resolved goal predictions do not count against the 2,000-belief limit; they have their own,
5,000. Open ones count.

**Privacy.** The label holds the first 160 characters of the goal's objective, sealed like every belief.
Forgetting a goal (`alter goals forget`, or deleting its project) deletes its belief and history too,
so the objective's words do not outlive the goal.

**Turn it off:** `alter config set predictions off` (on by default; `alter config get predictions`).
Predictions already made stay, and are still settled from the goal record.

## Cost

A change reads and rewrites one document under the store's write lock. Recomputing every value is
O(B + L) for B beliefs and L links (topological order), and the propagation walk touches only the
dependents. Bounds: 2,000 beliefs, 200 evidence items each, 16 assumptions each.

## API

| Route | Does |
|---|---|
| `GET /v1/mayank/beliefs` | full export: every belief with its evidence, history and computed numbers, and the self-check confidences |
| `GET /v1/mayank/calibration` | the report above |
| `POST /v1/mayank/beliefs/{id}/confidence` `{p}` | state or change your confidence |
| `POST …/{id}/evidence` `{provenance: stated\|observed, direction, strength, text, ref, reliability?}` | add evidence (reliability 0.05 to 1, default 1) |
| `POST …/{id}/otherwise` `{p}` | how likely it is even if something it rests on fails (0: it needs all of it) |
| `POST …/{id}/evidence/{eid}/accept` `{strength?}`, `…/reject` | decide on a proposal (reject also sets your own aside) |
| `POST …/{id}/rests_on` `{on}`, `DELETE …/{id}/rests_on/{on}` | link and unlink |
| `POST …/{id}/resolve` `{outcome}` | held or failed (again, to correct it) |
| `PUT …/{id}/resolve_by` `{date: "YYYY-MM-DD" \| null}` | set or remove the date you mean to resolve it by |
| `GET /v1/mayank/beliefs/due` | open beliefs whose date has come, oldest first, and how many have no date |
| `DELETE /v1/mayank/beliefs/{id}` | delete the belief and its history; what rested on it stops resting on it |
| `POST /v1/mayank/tests/answer` `{skill, correct, confidence}` | a self-marked check with its confidence |

Each change returns the belief, the `propagated` list (id, via, depth, before, after) and the dependents'
new state. Audit entries name ids only, never text. A static snapshot is read-only: it shows beliefs and
its own calibration, and offers no control.

## Resolve-by dates and reminders

Calibration needs at least 10 resolved beliefs, so a belief that is never resolved scores nothing. A belief
can carry a date to come back to it: `resolve_by`, ISO `YYYY-MM-DD`, set by the person.

- **Set it** on an open belief (one you have stated a confidence on): today or later, at most five years
  ahead. `None` (or `alter beliefs date ID none`) removes it. A resolved belief refuses it. Each change is
  a history entry ("you set a date to resolve it: …", "you removed the date") and changes no number.
  Documents written before this field existed load with no date.
- **Due** means open, with a date that is today or earlier, and of a kind the person settles: hypothesis,
  assumption, claim or debate (`beliefs.PERSON_RESOLVED`). A belief of any other kind is never listed.
  The date is compared with the computer's local date. `beliefs.due` lists them oldest date first, and
  also counts open beliefs of those kinds with no date that are more than 14 days old.
- **Where you are reminded**, with no model call and nothing printed when nothing is due: `alter status`
  and the start of the `alter` conversation print one line, `N beliefs are due to resolve: alter beliefs due`;
  `alter weekly` prints it with the undated count ("N open beliefs have no date to resolve"); MAYANK shows
  the count in its HUD and marks the belief in its panel.
- **Terminal.** `alter beliefs` lists open beliefs with their effective probability and date;
  `alter beliefs due`; `alter beliefs resolve ID held|failed` (the same as the button: a challenge's or
  claim's record is settled the same way); `alter beliefs date ID YYYY-MM-DD|none`.

Nothing is resolved for you: the reminder is a line, not an action.

## Not implemented

- No learned likelihoods: strengths are a fixed scale, not estimated from data.
- No causal model: `rests_on` is a product of necessary conditions with one "other support" term, not a
  causal graph; there is no intervention, confounding or explaining away.
- No dependence between evidence items, and no partial assumptions (an assumption either holds or not).
- No hierarchical or time-decaying beliefs: old evidence counts as much as new.
- Debate judges' verdicts are not proposals (only the turns are); challenges made in the terminal are
  not resolved into beliefs automatically.
