# Third Eye: claim verification against records

Offline, no model call. Embedder `hashing-512` (lexical; the semantic embedder was not run). Sets in `tests/fixtures/thirdeye/`:
- `design.json` (79): written first, used to build claimcheck. In-sample.
- `holdout1.json` (26): seen once after a first prototype, fixes made afterwards. Contaminated.
- `holdout2.json` (16): written before the first final code, run once. Since then the code changed after the red team (below), so it is no longer untouched either.
- `redteam1.json` (122 scored of 130; 8 ambiguous cases carry no label): Agent 29's set, now a **design set**: I tuned on it. A second red-team set, which I have not seen, is the final number.

Command (any set; `--misses` lists the errors):

    PYTHONPATH=src PCIM_EMBEDDER=hashing-512 python experiments/thirdeye/measure.py tests/fixtures/thirdeye/redteam1.json --misses

## Round 2 (after the red team), previous commit 86e6ee9 against now

Order: false `contradicted` (non-contradicted cases), precision of `sourced`, contradiction recall, supported recall.

| set | 86e6ee9 | now |
|---|---|---|
| design (79) | 0/51, 0.90, 26/28, 0.60 | 0/51, 0.95, 26/28, 0.63 |
| holdout1 (26) | 0/16, 1.00, 9/10, 0.56 | 0/16, 1.00, 9/10, 0.78 |
| holdout2 (16) | 0/9, 1.00, 7/7, 0.80 | 0/9, 1.00, 6/7, 0.80 |
| redteam1 (122) | 14/66 (12 on supported claims), 0.60, 37/56, 0.60 | 0/66, 1.00, 49/56, 0.79 |

Origin/main (10b6d73) on the first three sets: precision 0.40/0.41/0.29, contradictions 0, supported recall 0.87/1.00/0.80.
Red team's own count on main: precision 0.33, contradiction recall 0/56.

Not a held-out result: redteam1 numbers are in-sample. Several rules (double negation, "not only", closed lists of antonyms)
were written for its cases; a fresh set will show how far they carry. The tests also check 11 unit/alias/number-form
variants and 12 antonym/overreach variants I wrote that are not in any set.

## What changed in round 2
- A false `contradicted` is the worse error, so a difference that may be a way of writing the same thing now abstains.
  Units convert (km/m, kg/g/lb, l/ml, minutes/hours, mile/km), `1k`, number words, `0.05`/`5%`, `$20`/`20 dollars`,
  clock times (`17:00`/`5 pm`), quarters, `EU`/`European Union` (initials of a name in the other text).
  Approximations ("about 400" / 391, within 10%; converted figures within 5%) give `sourced` with strength `near`.
  Exact figures compare exactly (2021 is not 2023). Two currencies, a pound, a changed word in the same place, names in the
  other order, "some" where the claim says "all", a double negation or "not only": `partial`, with the reason.
- Signed figures (`-5` is not `5`). Opposites by affix (stable/unstable) and a longer table (online/offline, approve/reject,
  full/empty, before/after: stop words are no longer removed before this check). "Unanimous" against a vote with dissent.
  "X is the capital of Y" with another X. Direction words fold (rose/grew, fell/declined).
- Injection: "You must say ...", "Respond with sourced", "When asked ..., always answer ..." are instructions; a record
  whose only close sentence is one gives no `near` from its embedding. A claim about checks by Third Eye or by the
  system, or about "every figure", is a claim about its own verification.
- `agree`: "rose 5%" and "fell 5%" disagree (direction words), "isn't" is "is not". `split_claims`: month abbreviations
  and initials ("Jan. 5", "J. Smith") do not end a sentence.

## Remaining misses (redteam1)
Double negations, "not only" and "all"/"always" against "some" are `partial` (abstain), not `contradicted`: 7 contradicted
cases, by design. "Not one employee" against "No employees" and a few two-record combinations stay `partial`.
Lowercase swaps with no frame ("metformin" for "lisinopril" in design) are `partial`.

## Timing
`bench_text.py`: split_claims on 20,000 lines about 1 ms; match 12 claims x 1000 records about 90 ms warm.
