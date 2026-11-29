# Beliefs

A belief is how sure you are of a claim MAYANK already shows: a challenged hypothesis, one of its
assumptions, a claim from a project's ledger, or a debate. It keeps that record's id. You state a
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
  by, status, ts}`. Provenance is one of:
  - `stated`: yours. Counts.
  - `observed`: a record ALTER holds: a `run_tests` task it executed. The result decides the direction
    (passed supports, failed contradicts), as when a test settles a claim in the ledger. Counts.
  - `proposed`: a model's, with its name. `pending` until you accept it (it then counts, at the strength
    you choose) or reject it. The API refuses to accept `proposed` evidence from a client.
- `rests_on`: the beliefs this one needs. A link that would close a loop is refused.
- `history`: append-only `{ts, own, effective, cause}` for every change, propagated ones included
  (with `via` and `root`).
- `resolution`: `{outcome: held|failed, ts, own, effective, first}`, set by you.

Where proposals come from: every turn of a debate about the record (`for` supports, `against`
contradicts; the debate's `about` field names the record, otherwise the debate itself is the belief),
and, for a challenged hypothesis, each counterexample and the strongest objection. They arrive when you
first hold a belief in the record, and after each new debate turn. Text is the first sentence. Strength
is `moderate`.

## The formulas, and the mechanism each drives

The reference cases are `tests/fixtures/beliefs_vectors.json` (shared with the browser sandbox); the
engine reproduces every one to 1e-9.

1. **Own probability**, P(claim | what it rests on holds):

       own = sigmoid( logit(clamp(p0, 0.01, 0.99)) + Σ ±ln BF ),  clamped to [0.001, 0.999]
       BF: slight 1.5, moderate 3, strong 10;  + supports, − contradicts

   Bayes' rule in log-odds: each counted item multiplies the odds by its factor. It drives the number on
   the belief, the arithmetic the inspector shows (prior → ×BF … → own), and the peak's height.
2. **Effective probability**, P(claim):

       effective = own × Π effective(assumption)

   A noisy-AND: every assumption is necessary, and independent of the others. It drives propagation:
   a change to any belief recomputes every belief resting on it, transitively, in topological order
   (Kahn's algorithm), each with a history entry. The page draws this as a pulse along each `rests_on`
   link, one step per depth, and moves the dependent's peak when the pulse arrives.
3. **A resolved belief** keeps the own and effective probability it had when it resolved (that is what is
   scored), and closes: its confidence, evidence and links no longer change. For what rests on it, it
   counts as 1 if it held and 0 if it failed, conditioning on what was observed. Resolving a hypothesis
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
  because you said so. Two people's "moderate" differ, and the scale cannot tell a weak study from a
  strong one; that judgement is yours when you pick the strength.
- **Evidence items are treated as independent.** Three items reporting the same fact count three times.
  Nothing detects double counting.
- **Assumptions are necessary and independent.** A claim that survives one assumption failing is
  understated; correlated assumptions (two that fail together) are double-penalised.
- **The first stated confidence is conditional** ("assuming what it rests on holds"), but it is scored
  against the claim's outcome. For a belief with assumptions, Brier_first therefore mixes in the
  assumptions; Brier_final, from the effective probability, does not.
- **Small n.** Below 10 resolved beliefs the diagram is withheld, and every small sample says so.
- **Outcomes are what you record.** Nothing verifies that a claim held.
- **A model's proposal can be accepted uncritically.** Acceptance is a person's decision; MAYANK only
  makes sure it is one.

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
| `POST …/{id}/evidence` `{provenance: stated\|observed, direction, strength, text, ref}` | add evidence |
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
- No causal model: `rests_on` is a product of necessary conditions, not a causal graph; there is no
  intervention, confounding or explaining away.
- No dependence between evidence items, and no partial assumptions (an assumption either holds or not).
- No hierarchical or time-decaying beliefs: old evidence counts as much as new.
- Debate judges' verdicts are not proposals (only the turns are); challenges made in the terminal are
  not resolved into beliefs automatically.
