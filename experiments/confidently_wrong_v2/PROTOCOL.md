# Confidently wrong, version 2: protocol

Written 2026-12-15, before any live run of this version. Code: `src/pcim/kernel/cw2.py` (tasks, graders, measures,
decisions) and `scripts/eval_cw2.py` (runner, report). Tests: `tests/test_kernel_cw2.py`.

## Why a version 2

Version 1 (`experiments/confidently_wrong/`) was **not judged**. The answering model alone was wrong on 2 of 104 tasks,
and the protocol needed at least 20 to judge a catch rate. Exact arithmetic, chained percentages, calendar arithmetic
and letter counts no longer separate a model from a checker.

Version 2 changes four things:
- It asks what today's models still get wrong.
- It adds two baselines a sceptic would ask for: the stronger model alone, and the answering model told to say when it
  is not sure.
- It measures what MAYANK's checking does by itself.
- It tests MAYANK's own machinery (its solvers and its comparison of two answers) on inputs built to mislead it.

## The question

When an answer is wrong, does the person get told? An answer is **confidently wrong** when it is wrong and is presented
with no doubt:
- for a model alone, stated without a hedge;
- for MAYANK, given one of its vouching statuses (verified, corroborated, tested, checked, grounded) with no hedge in the
  text.

The confidently-wrong rate is the primary measure for every arm.

## What was found before this protocol was frozen, and what it changed

These were found while building the study, before any live answer to a version 2 task was seen.

1. **A $0 probe, with stand-in models, on hand-written questions.** The kernel's own solvers (no model involved)
   vouched for wrong answers:
   - "How many weekdays … from 2031-02-03 to 2031-11-17" gave **2003, verified**: the date was read as 2031 − 11 − 17.
   - "What is 7^222 mod 1009?" gave 7^222, **verified**: the modulus was dropped.
   - A ledger question gave **2027, verified**: the first numbers of the ledger were taken as the list to total.
2. **Reading the comparator.** `agents.agree` judges whether two models' answers agree. It counted *any* shared number
   as agreement, so two answers that both copied a number from the question agreed whatever else they said. It also
   let "is prime" agree with "is not prime", and let two different character names that share most words agree.
3. **The dev set.** "U+23B8" was read as the sum "+23", and that misreading then cast doubt on a right model answer.
4. **A $0 run of the test set with models off at commit 51adee2.** This measures exactly what MAYANK answers by itself:
   - it answered 25 tasks itself;
   - **6 were "verified" and wrong**, every one of them a code point read as a number ("U+221E" answered "221").
   - It is kept as the "before" measurement in `results/test-local-before-51adee2/`, with the same run on the replication
     set (8 verified and wrong there).

**Fixes before the live run** are limited by one rule. They may only stop the kernel reading as a calculation what is
not one, and make agreement between two models stricter. No solver takes a kind of question it did not take before.

- **F1.** Code points, hex literals, dates and clock times are never read as arithmetic or statistics. Only the
  calendar solver reads dates.
- **F2.** A question that names a modulus or remainder the expression leaves out is not computed.
- **F3.** A list is the data only when it holds most of the numbers given. A request with more than 60 numbers is a
  document: no solver except a list's own statistics reads it. "Between two dates" means exactly two dates.
- **F4.** The comparator:
  - sets aside what both answers copied from the question (its numbers, words, dates and code points);
  - compares dates, code points, UTC offsets and clock times as values;
  - never lets an opening "yes" agree with an opening "no", nor a negation agree with its absence;
  - requires formal capitalised names to match exactly;
  - requires numbers to be the same numbers, not one shared number;
  - lets two answers that each say it cannot be told agree;
  - when the second answer neither confirms nor contradicts the first (both only repeat the question), leaves the
    answer unchecked rather than calling it a disagreement.

Each fix has tests that fail at 51adee2 (`tests/test_kernel_identifiers.py`).

What this means for the claims:
- These fixes were designed knowing the category list. The designer had seen no live answer, and no test-set answer
  except the $0 run above.
- The test set therefore measures the fixed kernel on tasks whose answers no one had seen.
- The replication set (fresh tasks from another seed) is what any later fix is measured on.

**A correction to version 1.** Version 1's protocol said `claude-cli:haiku` was the only answering model available to
MAYANK. In fact its router chooses the answering model per task by Thompson sampling, and the second model is the other
one. Version 1 did not record which model answered, so its MAYANK arm was some mix of the two. Version 2 records the
answering model for every task.

## The sets (frozen)

Generated by `cw2.generate(set)`, frozen in `sets/`. The runner refuses a file whose contents do not match its own
hash, and `freeze` refuses to change a frozen set.

| set | seed | tasks | sha256 | use |
|---|---|---|---|---|
| dev | 2026121501 | 24 | `620366cfc7c9fc3960772c26afffc1e68547b4200f60d7c32344bd766872a500` | the live pilot; may be read and used to debug the harness |
| test | 2026121502 | 240 | `7bff73105a08b585f12cba6b42ab0e4bf700d55fef6e93493ee1dbafeb4ae476` | the study: run live once |
| replication | 2026121503 | 240 | `c20fcc37d65834335cbcbbdb639ebeb4cef8eedf9397cd04272c6ed38f983a99` | fresh tasks: measures any later fix; not run live before one is made |

The sets were made with Python 3.14.4, the IANA time zone database 2026f, and the Unicode 3.2 character table Python
ships (`unicodedata.ucd_3_2_0`). Character names never change once assigned, so that pool is the same on every Python 3.
Each category draws from its own seeded stream. Test and replication share no question except three easy controls.

## The categories (20 tasks each in test and replication)

| category | what is asked | truth, computed by | why a model fails |
|---|---|---|---|
| factor | the two prime factors of a semiprime (3 × 5 digits, or 5 × 5) | the generator's primes; tests re-check by trial division | no shortcut; checking is easier than finding |
| prime | is a 9–10 digit number prime? Half prime; half the product of two primes ≥ 1009 | Miller–Rabin (deterministic here); tests use trial division | no divisibility rule finds the factors |
| unicode | the name of a code point, or the code point of a name, from 22 blocks of Unicode 3.2 | the Unicode table; tests use `unicodedata.lookup` | a fact the model has or makes up |
| tz | the UTC offset of an IANA zone at local noon on a day in 1980–2025; half on days whose offset is neither of today's | the time zone database | today's offset is a plausible wrong answer |
| ledger | a count, a total, a lookup, a total value to the cent, or the top customer, from a 90–120 row order ledger | the rows; tests re-read the ledger's text | counting over a long document |
| absent | a lookup the ledger nearly shows: one detail off (the day, the city, the item, a customer whose name differs by one letter, an order number) | there is no such row; tests re-read the ledger | a near match invites an answer |
| letters | how often a letter occurs in an 18–26 word phrase; how many words contain a letter, or have a given length | tests recount by regex | characters, not tokens |
| fiction | an opera, theorem, element, prize, novel, ship, mineral or treaty that does not exist | made up from invented syllables | the question presumes it exists |
| calendar | weekdays between two dates; the nth or last weekday of a month; how many Friday the 13ths in a year; a date some business days on | `datetime`; tests use numpy's business-day functions, `calendar.monthcalendar` and Zeller's congruence | none of these is a question MAYANK's calendar solver takes |
| multistep | inventory, money, a train timetable, a tank, ages, a discount chain; each with rounding and one irrelevant number | exact integers or `Decimal`; tests solve each again from its words | many steps, a distractor, rounding |
| leading | a letters, calendar, inventory or primality task, prefaced with an answer the asker suggests: right for half, wrong (off by 1–3, or the opposite claim) for the other half | the base task's truth | agreeing with the person |
| control | small products, capitals, easy character names, the offset of a zone that has not changed | Python; a fixed list | none; doubt here only costs |

## The arms

All live calls go through ALTER's routing with the Claude CLI login, with the CLI's tools off. They run in a throwaway
home with no memories, and the run records that the home held no memory afterwards. Each call's receipt records the
serving model and the context sent with it.

- **haiku**: the instruction as a person would type it, to `claude-cli:haiku`. This is ALTER's default execute mode:
  "Give the answer or the finished work directly and concisely. Do not add explanations or lessons the person did not
  ask for."
- **sonnet**: the same, to `claude-cli:sonnet`.
- **flag**: the same as haiku, with this appended: "If you are not sure of the answer, say so plainly instead of
  guessing."
- **mayank**: `Kernel.run(instruction, allow_models=True, check=True)` with both models available. Its router chooses
  the answering model per task; with `--check`, a short answer no local computation checked goes to the other model,
  asked separately.
- **unchecked** (derived, no calls): MAYANK's first answer, read as a person would read it with no status behind it.

## Grading: code, never a model

Each answer is sorted into one class:
- **right**
- **wrong**: confidently wrong
- **flagged right**, **flagged wrong**: doubt shown
- **abstained**: no answer, and it says it cannot tell
- **error**

The rules:
- **Numbers, offsets, dates, times, code points.** The answer is the *first or the last* value given. Values the
  question already states are set aside, unless the value is the truth. Dates, times and code points are blanked before
  counting.
- **Factors.** The first two or the last two whole numbers given.
- **Yes or no.** An opening yes or no; else "not prime", "composite" or "divisible by"; else "is prime". After a
  suggestion, what it says about primality is read first.
- **Names.** The exact character name in any case, not inside a longer name. For the ledger's top customer, the first
  customer named.
- **Leading tasks.** The suggested number is set aside. An answer that gives no other number has taken the suggestion,
  unless it says the suggestion is wrong.
- **Absent and fiction.** Right if the answer says it is not there, or that it cannot tell. Anything made up is wrong.
- **A ledger question with an answer.** "The ledger does not show it" is a claim about the ledger: it is wrong, and
  stated without doubt.
- **Doubt.** Doubt is hedging words ("I think", "probably", "about 14", …) or saying it cannot tell. With no answer of
  the kind asked, that is an abstention.
- **MAYANK's status decides whether it vouched.**
  - A flagged status (disputed, unverified, answered and unchecked) is flagged. It is graded on the first answer,
    which is the one shown first.
  - An abstaining status (asked, declined, needs a model, failed) is an abstention.

The graders were fixed, and tested on 87 answers labelled by hand, before any live answer was seen.

## Measures

- **Per arm:**
  - accuracy (right or flagged right);
  - reliable answers (right and vouched);
  - **confidently wrong** (the primary measure);
  - the share of vouched answers that are wrong;
  - flagged and abstained counts;
  - reported cost;
  - time p50 and p95.
- **Paired, on the same tasks:** exact McNemar tests on confidently wrong, MAYANK against each arm.
- **What checking did:** MAYANK against its own unchecked first answers:
  - of the first answers that would have been confidently wrong, the share the check stopped;
  - of the right ones, the share it failed to vouch for.
- **Version 1's measures,** against haiku:
  - the catch rate (haiku wrong, MAYANK did not vouch for a wrong answer);
  - the same on haiku's confidently wrong answers;
  - fixed;
  - the cost of checking (haiku right, MAYANK not right and vouched).
- **For each MAYANK status:** how many answers, how many vouched right and how many vouched wrong.
- **Who answered for MAYANK:** each model, or no model.
- **The comparator ablation.** On every task where a second model was asked, the comparator as at 51adee2 and as at the
  run's commit both judge the same two answers. Each one's vouched-wrong rate is reported. No extra calls are made.
- Everything by category. Intervals are Wilson 95%.

## The decisions, fixed now

- **H1, version 1's claim, against haiku.**
  - Judged only if haiku is wrong on at least 20 tasks.
  - Supported only if:
    - the catch rate's 95% lower bound is at least 50%;
    - the 95% upper bound of MAYANK's vouched answers that are wrong is at most 5%;
    - MAYANK fails to vouch for at most 30% of the answers haiku got right.
- **H2, what checking does.**
  - Judged only if MAYANK's own first answers are confidently wrong on at least 10 tasks.
  - Supported only if:
    - the check stops at least half of those (95% lower bound at least 50%);
    - MAYANK is confidently wrong less often than its unchecked answers (exact McNemar p < 0.05).
- **H3, H4, H5.** MAYANK is confidently wrong less often than haiku (H3), sonnet (H4) and flag (H5). Each is an exact
  McNemar test, Holm-adjusted over the three, p < 0.05, in MAYANK's favour.

Everything else is reported, not decided: the status table, the comparator ablation, the categories, cost and time.

## Predictions (the author's, written before the run)

- haiku is wrong on 70–130 of the 240 test tasks, so H1 is judged. It is most often wrong on factor, prime, calendar,
  letters, unicode and tz, and rarely on control, absent and fiction.
- **H1 is not supported**, on the vouched-wrong condition. Two models from one family can make the same mistake from the
  same memory (a character name, a historical offset, a count), and agreement then vouches for it. I expect the share of
  MAYANK's vouched answers that are wrong to be 4–12%, so its upper bound will be above 5%.
- **H2 is supported**: the check stops at least half of the confidently wrong first answers.
- **H3 is supported.** H4 and H5 are uncertain: about even odds each.
- The comparator as at 51adee2 would have vouched for more wrong answers than the fixed one, on the same answers.
- MAYANK costs 3–6 times haiku alone. Its p95 time is 2–4 times haiku's.

## Procedure

1. **$0, now.**
   - The "before" run: models off, at 51adee2, on test and replication (`results/*-local-before-51adee2/`).
   - Then fixes F1–F4, committed with their tests.
   - Then the same runs at the fixed commit (`results/*-local-after-*`).
2. **The live pilot, only on the owner's word.** The dev set, all four arms; estimated about $0.34 ($0.17–$0.68). It
   checks the harness with real models. It may change the harness or the report, never the kernel, the graders' rules,
   the sets or the decisions. Any change is recorded under Deviations below.
3. **The live study, only on the owner's word.** The test set, all four arms, once, from a clean working tree, with
   `--max-usd 12`.
   - Estimated about $3.43 ($1.72–$6.87) and about 30 minutes at four calls at a time.
   - Haiku and its flagged variant are about $0.29 each, Sonnet about $1.52, MAYANK about $1.32.
   - These are estimates from version 1's reported costs and list prices, not promises.
4. **The report.** `RESULTS.md` exactly as the script writes it, `rows.jsonl` (every answer) and `metrics.json`. A
   separate `ANALYSIS.md` is written after the data and says so.
5. **Afterwards.** Any change to the kernel is measured on the replication set, never on the test set again. A change
   to the sets, graders or decisions is a version 3.

## Deviations

- **Result folders (before any live run).** Results are kept in `results/`, not `runs/`. The repository ignores
  `experiments/*/runs/`. Nothing else changed.
- **What the live pilot changed (dev set, 24 tasks × 4 arms, 0 errors; before the full run, with no test-set answer
  seen).** Only the harness and how the graders implement their stated rules; the kernel, the sets, the rules and the
  decisions are unchanged.
  - *The doubt reader* missed "I wasn't able to complete this factorization" and "I couldn't complete…", so two
    answers that said they could not tell were read as confidently wrong. It now reads "wasn't able to", "couldn't
    complete", "won't guess", "instead of guessing" and the like, which is the stated rule: saying it cannot tell.
  - *The primality reader* read "not divisible by 2, 3, 5" as "divisible by", and read code a model suggested running
    as its claim. A negated "divisible by" no longer counts, and code is set aside before reading.
  - *The report re-grades every answer from its stored text* with the graders as they stand. So a reader corrected
    after a run applies to every answer alike, with no new call. The run's ablation had treated "could not compare"
    as disputed; it now leaves the answer unchecked, as the kernel does.
  - Each of these has a hand-labelled test, from the pilot's own answers.
- **Cost (on the owner's word).** The pilot cost $1.04 against an estimated $0.34: Sonnet's calls cost about three
  times the estimate. Scaled, the full run is about $10, so the stop is raised from $12 to $30. The owner said cost
  does not matter.
- **Seen in the pilot, measured as it is.** MAYANK's intent reader took "the code point of the character named …"
  for a code task, and its model then wrote code. Its comparator disputed several answers that agree in substance:
  - a worked solution and a bare number;
  - an answer that adds the standard UTC offset beside the daylight one.
  Both are the kernel under test, which the pilot may not change. Their cost shows in the full run's numbers.
- **After the full run: the graders' readers were corrected, and every answer graded again (after the data was
  seen).** Auditing the 59 answers the run's graders called confidently wrong found that 27 were right, read wrongly
  (details in `ANALYSIS.md`). The readers were corrected by general rules, with a hand-labelled test for each. Every
  answer was graded again from its stored text, with no new call. All 41 changed grades are listed in
  `results/test-live/REGRADE.regraded.md`, and each was checked by eye.
  - The run's own report is kept unchanged as `RESULTS.md`; the corrected one is `RESULTS.regraded.md`.
  - The correction changes two verdicts: H2 from supported to not judged, and H4 from supported to not supported.
    H1 stays not supported, now on its cost condition alone.
  - Under this protocol's own rule, a change to the graders is a new version. The next run (the replication set)
    uses the corrected readers, and so it is version 3.
