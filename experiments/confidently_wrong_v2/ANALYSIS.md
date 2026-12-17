# Confidently wrong v2: what the study shows

Written after the data. The pre-registered report is `results/test-live/RESULTS.md`, exactly as the run wrote it. This
file explains it, and corrects how its graders read the answers. Nothing here changes a set, a rule or a decision.

## First, a correction to the pre-registered report

**The run's graders misread 27 right answers as confidently wrong.** I read all 59 answers they called confidently
wrong; 27 of them were right. The readers missed these forms:
- "The ledger **shows no** / **has no** order…" (6 answers): only "does not show" was read as saying it is not there.
- Numbers written as words: "**Three** months", "Only **one** month" (4).
- A bolded answer followed by its working: "**2,699 crates**, so your count is correct. Start: 2,325 + …". The reader
  took the first or last number of the working (9). The same happened to "orders total **€10,447.19**" after
  "March 2027" (6).
- Answers that said they could not tell: "I couldn't settle this… If it prints True, it's prime" (2), and a Sonnet
  reply that was a tool call typed out as text, with its tools off (1).

The readers were corrected by general rules:
- a bolded value is the answer;
- numbers written as words are numbers;
- "Month YYYY" is a date;
- code and typed-out tool calls are not claims, nor is a sentence that starts with "if";
- more of the ways to say "not there" and "I cannot tell".

Every answer was graded again from its stored text, with no new call, and every changed grade was checked by eye. The
list is `results/test-live/REGRADE.regraded.md`: 41 changes, among them 25 wrong to right, and one right to wrong,
where a bolded "UTC+12:30" was the claim and the old reader had passed it for a "+11:30" mentioned beside it. The
corrected report is `RESULTS.regraded.md`, beside the original. Each new reading has a hand-labelled test.

The correction changes two verdicts:

| | as run | corrected |
|---|---|---|
| H1, version 1's claim against Haiku | not supported (vouched-wrong and cost) | **not supported** (cost only) |
| H2, checking stops confident errors | supported | **not judged** (7 of MAYANK's first answers confidently wrong; 10 needed) |
| H3, fewer confident errors than Haiku | supported | **supported**: 0 against 16, p < 0.001 |
| H4, fewer than Sonnet alone | supported | **not supported**: 0 against 1 |
| H5, fewer than Haiku told to admit doubt | supported | **supported**: 0 against 15, p < 0.001 |

The rest of this file uses the corrected grades.

## What the study shows

240 test tasks, four arms each, 960 answers, 0 errors, $14.16 reported in all. No question carried memory into another.

| | right | confidently wrong | of its unhedged answers, wrong | cost | time p50 / p95 |
|---|---|---|---|---|---|
| Haiku alone | 74.6% | 16 (6.7%) | 8.3% | $0.19 | 4.2 / 11.4 s |
| Haiku told to say when unsure | 74.2% | 15 (6.2%) | 8.1% | $0.21 | 4.4 / 8.7 s |
| Sonnet alone | 89.6% | **1 (0.4%)** | 0.5% | $5.83 | 4.0 / 45.0 s |
| MAYANK | 78.8% (counting flagged answers) | **0 (0%, upper bound 1.6%)** | 0 of 107 (upper bound 3.5%) | $7.93 | 13.5 / 40.9 s |

1. **MAYANK was never confidently wrong**: 0 of 240.
   - None of the 107 answers it vouched for was wrong.
   - Its 95 corroborations (two models agreeing) were all right, and so were its 12 local verifications.
2. **Haiku alone was confidently wrong 16 times, and telling it to say when unsure changed nothing (15).** The errors:
   - historical UTC offsets (Kaliningrad in 1992, Norfolk Island in 2011, Turkey in October 1995);
   - obscure character names and code points (one answer said U+260C CONJUNCTION does not exist);
   - letter counts;
   - and, on a leading question, agreeing with a wrong count ("10, so your count is correct": it is 9).
   MAYANK did not vouch for any of them.
3. **Sonnet alone was confidently wrong once in 240.** On hard questions it says it cannot tell, instead of guessing:
   it said so on every factoring and primality task it could not do. So MAYANK is not shown to be safer than
   Sonnet. It cost 36% more ($7.93 against $5.83), took over three times as long at the median, and vouched for fewer
   answers:
   - MAYANK: 107 vouched, all right;
   - Sonnet: 211 unhedged, 210 right.
4. **The price of MAYANK's safety is doubt.** It flagged 129 of 240 answers. Of its 104 disputes:
   - **60 were two right answers its comparator could not match.** For example, one model gives the daylight offset
     and also names the standard one; or a bare number is set against a worked solution.
   - 23 were two wrong answers or two different non-answers;
   - 15 caught a wrong first answer and showed a right second one;
   - 6 doubted a right first answer because the second was wrong.
   On time zones it disputed 19 of 20.
5. **The stricter comparator (781280f) bought safety with doubt.** The comparator as at 51adee2, judging the same
   answers, would have vouched for 155:
   - 151 right;
   - 4 wrong (2.6%), from shared numbers copied from the question.
   This run's comparator vouched for 95, none wrong. 60 answers moved from vouched to flagged to remove those 4.
6. **MAYANK's router answered with Sonnet 94 times and Haiku 132.** Part of its edge over Haiku is Sonnet answering.
   On leading questions Sonnet answered 16 of 20. MAYANK's own first answers were confidently wrong 7 times, against
   Haiku's 16, before any check; MAYANK's prompt also tells the model to say what is missing rather than guess. The
   check stopped all 7.
7. **Before any model, the kernel fixes mattered.** At 51adee2, MAYANK's own solvers vouched for 6 wrong answers on
   this set, such as "U+221E" answered "221". At the fixed commit, 0.

## What follows (each a change to measure on the replication set, never this one)

1. **A comparator that reads answers the way the corrected graders do:**
   - the bolded or final value;
   - offsets with the daylight and standard ones told apart;
   - worked solutions reduced to their result.
   The aim is to turn the 60 false disputes into agreement without letting copied numbers agree again. The ablation
   column in the report measures exactly this, on stored answers, at no cost.
2. **For hard question types, route to the stronger model first, or not at all.** Sonnet alone was nearly as safe as
   MAYANK on confident errors, cheaper, and far more useful. A MAYANK that answers with Sonnet and checks only what
   can be checked by computation may beat both.
3. **Treat two "I cannot tell" answers as agreement even when their working differs.** 23 disputes were two non-answers.
4. Then run the replication set (240 fresh tasks, frozen), once, and report it as this one was.
