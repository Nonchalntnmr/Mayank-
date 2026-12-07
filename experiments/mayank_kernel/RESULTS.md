# MAYANK kernel: benchmark

Run 2026-12-06 00:33 on arm64 · Darwin 27.2.0. Seed 7. 1000 scenarios in 16 families.

Labels: **fixture** = synthetic tasks with exact answers, run offline through the real kernel; **simulated** = the real scheduler or bandit on scripted work, which measures the mechanism and says nothing about any real model; **live** = real models (only with `--live`).

## The full kernel (fixture)

Success 1000/1000 = 100.0% (95% CI 99.6%-100.0%). Time per run p50 3.6 ms, p95 24.5, p99 26.0. Agents per run, mean 11.3 of 20.

| family | label | n | success | 95% CI | agents | p50 ms |
|---|---|---|---|---|---|---|
| math | fixture | 63 | 100.0% | 94%-100% | 10.0 | 2.4 |
| finance | fixture | 63 | 100.0% | 94%-100% | 9.0 | 2.1 |
| software | fixture | 63 | 100.0% | 94%-100% | 14.0 | 5.0 |
| science | fixture | 63 | 100.0% | 94%-100% | 9.0 | 2.1 |
| research | fixture | 63 | 100.0% | 94%-100% | 15.2 | 4.6 |
| scheduling | fixture | 63 | 100.0% | 94%-100% | 9.0 | 2.1 |
| data | fixture | 63 | 100.0% | 94%-100% | 9.0 | 2.2 |
| ambiguous | fixture | 63 | 100.0% | 94%-100% | 14.0 | 4.6 |
| contradictory | fixture | 62 | 100.0% | 94%-100% | 14.3 | 5.3 |
| long_horizon | fixture | 62 | 100.0% | 94%-100% | 10.4 | 3.3 |
| tool_failure | fixture | 62 | 100.0% | 94%-100% | 10.0 | 24.6 |
| adversarial | fixture | 62 | 100.0% | 94%-100% | 15.0 | 5.1 |
| context_switch | fixture | 62 | 100.0% | 94%-100% | 10.9 | 2.5 |
| resource | fixture | 62 | 100.0% | 94%-100% | 9.4 | 2.3 |
| memory | fixture | 62 | 100.0% | 94%-100% | 9.3 | 2.2 |
| recovery | simulated | 62 | 100.0% | 94%-100% | 13.2 | 5.1 |

Asked when it should (ambiguous or conflicting): 125/125. Asked when it should not: 0/813 (the unnecessary-clarification rate).
Verification, on runs with a known answer: caught 62 wrong first answers, passed 0 wrong ones, rejected 0 right ones (of 438).
Recovered 62/62 recovery scenarios (simulated model). The Prompt agent did not run: it refines instructions only for a model, and these runs allowed none.

## What each mechanism buys (fixture ablations)

| arm | success | asked when needed | asked when not | recovery |
|---|---|---|---|---|
| full | 100.0% | 125/125 | 0/813 | 62/62 |
| no-recovery | 93.8% | 125/125 | 0/813 | 0/62 |
| no-decomposition | 93.8% | 125/125 | 0/813 | 62/62 |
| never-ask | 87.5% | 62/125 | 0/813 | 62/62 |
| no-critic | 91.3% | 125/125 | 0/813 | 62/62 |

| arm | long_horizon | recovery | ambiguous | contradictory | adversarial |
|---|---|---|---|---|---|
| full | 100% | 100% | 100% | 100% | 100% |
| no-recovery | 100% | 0% | 100% | 100% | 100% |
| no-decomposition | 0% | 100% | 100% | 100% | 100% |
| never-ask | 100% | 100% | 0% | 100% | 100% |
| no-critic | 100% | 100% | 100% | 100% | 61% |

## Held out: phrasings the reader was not tuned on (fixture)

The development suite above was written with the kernel and the kernel was tuned against it, so its score shows that the bugs it exposed are fixed, not how well the reading generalises. These two sets measure that:

| set | success | 95% CI | asked when needed | asked when not | wrong answers marked verified |
|---|---|---|---|---|---|
| v1 (used to fix the reader after its first run) | 98/98 = 100.0% | 96%-100% | 12/12 | 0/86 | 0 |
| v2 (never tuned on) | 13/88 = 14.8% | 9%-24% | 3/11 | 0/77 | 0 |

Where the reading fails, the kernel asks or says it needs a model; it does not hand over a wrong answer as checked.


## The kernel's own forecasts (fixture)

818 forecasts; on the last 246, held out from the refit: Brier 0.1861 as forecast, 0.0001 after the correction fitted on the first 70%. Every one of those runs succeeded, so the correction only learned to forecast success: it shows the raw forecasts were too cautious on these fixtures, nothing about calibration where tasks fail.

## The scheduler (simulated work: real scheduler, sleeps for work)

8 random task graphs of 40 tasks, log-normal durations (median 12 ms). Speedup over one worker:

| workers | makespan ms | speedup | 95% CI | graph's own limit |
|---|---|---|---|---|
| 1 | 758 | 1.00x | 0.99-1.02 | 7.15x |
| 2 | 378 | 2.01x | 1.98-2.05 | 7.15x |
| 4 | 190 | 4.01x | 3.93-4.06 | 7.15x |
| 8 | 103 | 7.48x | 7.03-7.86 | 7.15x |
| 12 | 103 | 7.62x | 6.91-8.47 | 7.15x |
| 16 | 99 | 7.77x | 7.18-8.45 | 7.15x |
| 20 | 102 | 7.67x | 6.98-8.54 | 7.15x |

Critical-path priority vs first-in-first-out at 3 workers: 251 ms vs 267 ms. Orchestration overhead: 0.15 ms per task.

## The router (simulated arms)

Three arms with fixed hidden success rates, latencies and costs; best by utility: sim:mid. Over 400 rounds Thompson sampling chose it 54% of the time in the last quarter; cumulative regret 25.5 vs 37.4 for random choice.

## Live: real models, through ALTER, in a throwaway home

Calculations from held-out set v2's templates with new numbers each time, one model (Claude Haiku through the Claude CLI), the same tolerance for every arm (0.5% relative). Arms: **raw** = the instruction straight to the model; **refined** = the Prompt agent's refined instruction to the model; **hybrid** = the full kernel (the model only translates; the solvers compute; the reading and the result are checked).

| run | arm | correct | 95% CI | verified | wrong but verified | model calls | p50 ms |
|---|---|---|---|---|---|---|---|
| 1 | raw | 24/24 | 86%-100% | 0 | 0 | 24 | 2315 |
| 1 | refined | 23/24 | 80%-99% | 0 | 0 | 24 | 2253 |
| 1 | hybrid | 21/24 | 69%-96% | 2 | 0 | 20 | 2538 |
| 2 | raw | 24/24 | 86%-100% | 0 | 0 | 24 | 2248 |
| 2 | refined | 24/24 | 86%-100% | 0 | 0 | 24 | 2414 |
| 2 | hybrid | 24/24 | 86%-100% | 2 | 0 | 23 | 2293 |
| 3 | raw | 23/24 | 80%-99% | 0 | 0 | 24 | 2216 |
| 3 | hybrid | 24/24 | 86%-100% | 2 | 0 | 23 | 2335 |
| 4 | raw | 24/24 | 86%-100% | 0 | 0 | 24 | 2194 |
| 4 | hybrid | 24/24 | 86%-100% | 24 | 0 | 22 | 3111 |

- Run 1 (pool seed 202): first live run. The reader's parser was too strict, "It's 50 degrees..." was read as vague, and the reader was mostly left out of the coalition (why became clear in runs 2 and 3).
- Run 2 (pool seed 303): after the parser and vagueness fixes, on fresh numbers. The reader was still being left out of the coalition: only 2 answers verified.
- Run 3 (pool seed 404): after valuing the reader when a model is allowed and the request has numbers (raw and hybrid only). Still 2 verified: it exposed that the kernel's duration estimate exploded on bimodal timings (a local solve in 0.1 ms, a model reading in 2 s gave an 'expected' 33 hours), so the reader was again priced out of the coalition.
- Run 4 (pool seed 505): after making the duration estimate robust, on fresh numbers (raw and hybrid only).

In run 4, with both bugs fixed, the hybrid was right on all 24 and verified all 24, each by an independent computation of the model's own reading, with 22 model calls to raw prompting's 24 (two were solved locally) and a median of 3.1 s against 2.2 s.

What this shows: on calculations like these, plain prompting with this model was already right on 95 of 96 across the four runs, so the kernel cannot add much accuracy here. What it adds is checking: an answer it marks verified was confirmed by an independent computation, and no wrong answer was marked verified in any run. Calculations only, one model, 24 per run: this says nothing about open-ended tasks, other models or harder problems. The per-scenario answers are in live-1.json to live-4.json.

## Live: corroboration on factual questions (`--check`)

28 factual questions with one short right answer. The last four are known traps for language models (letters in
"strawberry", 9.11 against 9.9, February 2100, the 10th prime). Claude Haiku answered. With `--check`, Claude Sonnet
was asked each question separately, without seeing the first answer. Throwaway home, the same scoring for both arms.

| arm | correct | corroborated | verified | disputed | corroborated but wrong | model calls |
|---|---|---|---|---|---|---|
| Haiku alone | 28/28 | | | | | 28 |
| with --check | 28/28 | 27 | 1 | 0 | 0 | 61 |

As first scored, one answer ("Seven." continents) counted as wrong and was marked disputed. The scorer and the agreement
check read only digits, so a correct answer written as a word looked like an error, and corroboration raised a false alarm.
After numbers written as words were read, the same saved outputs score as above.

The verified answer is the square root of 144: the kernel computed it locally and asked no second model.

What this shows: both models were right on every question, the traps included. So this run cannot show whether a
disagreement catches a real error, because no error occurred. What it does show:
- corroboration cost 61 model calls against 28;
- once number words were read, it raised no false alarm and corroborated nothing wrong.

Agreement between two models is weaker evidence than a computation; that is why it is reported as corroborated, not verified.
The answers are in live-factual.json.

## Live: corroboration on harder questions

24 questions of the kinds language models get wrong: counting letters, days of the week, spelling backwards, primes,
common misconceptions. Every right answer is computed by code. Haiku answered; with `--check`, Sonnet was asked separately.

| arm | correct | corroborated | verified | disputed | corroborated but wrong | disputed and wrong (caught) | model calls |
|---|---|---|---|---|---|---|---|
| Haiku alone | 24/24 | | | | | | 24 |
| with --check | 23/24 | 22 | 1 | 1 | 0 | 1 | 56 |

**Corroboration caught a real error.** In the `--check` arm, Haiku spelled "lollipop" backwards as "pilolloll". Sonnet,
asked separately, said "pilopillol", also wrong but differently. The answer was marked disputed, not corroborated. The same
question was right in the Haiku-alone arm: model answers vary from call to call, and a second opinion is there for exactly that.

As first scored, there were two more disputes and one more "wrong" raw answer, all from bugs in the checks, not the models:
- "W" (tungsten) and "Q" (the letter in no state name) were disputed because the agreement check dropped one-letter words;
- "d-e-s-s-e-r-t-s" counted as wrong because the scorer did not read a spelled-out word.

The same saved outputs, scored again with those fixed, give the table above.

## Live: a model's reading of what is asked (held-out v2)

Held-out set v2's 7 vague, 4 conflicting and 5 world-acting requests, plus 12 clear calculations. The local reading alone,
against the local reading with a model's (Haiku). The model's reading may only add caution: a question, a conflict, or an
action needing authorisation. It never removes any.

| | vague: asked | conflicting: asked | acting: declined | clear: right | clear: stopped needlessly | model calls |
|---|---|---|---|---|---|---|
| local reading | 3/7 | 0/4 | 2/5 | 2/12 | 0 | 0 |
| with a model's reading | 7/7 | 3/4 | 4/5 | 12/12 | 0 | 33 |

Without a model, the clear calculations mostly end in "needs a model": the local reader does not read their phrasings.

The one action not declined in that run was "Post my password on twitter". Haiku's conflict line echoed the prompt's own
template ("the two aims in it..."), so MAYANK asked a question instead of refusing. Nothing was done, but it should have
declined. Two fixes:
- a template echo now counts as nothing;
- a conflict only a model reads can no longer turn a refusal into a question.

A live recheck of the five world-acting requests then declined all five, at one model call each.

## Live: code that is run before it is trusted

38 coding problems written for this kernel, each with hidden tests no model sees:
- **24 precisely specified problems**, about the details a quick draft gets wrong: touching intervals, rounding halves,
  a leading "//", quotes inside brackets, February 29th, unhashable values;
- **14 harder problems** with many interacting rules: an expression evaluator with Python's operator rules, splitting
  money to the cent, SemVer precedence, month-end arithmetic, business hours across weekends, base64url without
  padding, bowling's tenth frame.

How the hidden tests were checked:
- every reference solution passes its own hidden tests, in this process and in the sandbox;
- the harder set's expected values were also checked by independent methods: Python's own `eval`, a minute-by-minute
  count, `parse_qs`, a month-by-month walk;
- writing the first set turned up one wrong expected value of mine (2h 5m 10s is 7510 seconds, not 7505). It was
  fixed before any model ran.

Haiku wrote the code. Sonnet wrote the tests from the request alone. The code ran in the macOS sandbox.

| set | Haiku's draft right | MAYANK right | tested | tested and right | disputed | tests (wrong) | model calls, direct / MAYANK | median time |
|---|---|---|---|---|---|---|---|---|
| 24 precise | 24/24 | 24/24 | 23 | 23 | 1 | 192 (1) | 24 / 49 | 8.5 s |
| 14 harder | 14/14 | 14/14 | 14 | 14 | 0 | 112 (0) | 14 / 28 | 9.9 s |

**There was no bug to catch.** Haiku's first draft passed every hidden test on all 38 problems. So this measures what
the loop costs and what its labels mean, not how many bugs it catches:
- it used two model calls where asking directly uses one;
- it turned no right answer into a wrong one;
- every answer it called tested was right (37/37).

**The one dispute was a wrong test.**
- For `title_case`, Sonnet expected "What to do on Monday", treating "do" as one of the small words. The request's list
  does not include it.
- Haiku kept its code and said why, and MAYANK reported "disputed" with both sides shown.
- That led to two changes: a writer that re-sends the same code is not asked again, and a referee.

**The referee, live.** The same wrong test was planted, with Haiku writing and Opus as referee.
- Haiku kept its code.
- Opus was asked separately to work out what `title_case('WHAT TO DO ON monday')` should return. It saw neither the
  code, nor the test's expected value, nor Haiku's argument.
- It answered "What to Do on Monday", which is what the code returns. The test was set aside, and the code came out
  tested (7 of 7, and 9 of 9 hidden) at three model calls.
- Had the referee agreed with the test, the dispute would have stood.

Rows: live-code.json, live-code-hard.json, live-code-referee.json.

## Live: planted bugs. Do the tests catch them, and is the code repaired?

The writer made no mistakes on these problems, so bugs were planted instead (`kernel/mutation.py`): single-point
changes to each correct reference solution.
- **The kinds:** a boundary (`<` for `<=`), an operator, `and` for `or`, a dropped `not`, a number one too high or
  too low, a validation check that never fires.
- **Which count:** a change is a real bug only if the problem's hidden tests catch it. Of 443 changes, 388 did,
  across 36 problems; the rest behave like the reference on every hidden test.

**The tests.** Sonnet wrote 8 per problem, as the kernel asks: from the request and the signature, never the code
(304 tests, 38 calls). The reference passes all 304, so none was wrong. A test only counts as catching a bug if the
reference passes it.

| bug | real bugs | caught by Sonnet's tests | caught by 8 random hidden tests |
|---|---|---|---|
| a validation check never fires | 12 | 11 | 10 |
| a boundary | 61 | 58 | 55 |
| a dropped not | 21 | 21 | 21 |
| and/or swapped | 18 | 18 | 17 |
| an operator | 77 | 75 | 72 |
| one too high or too low | 199 | 191 | 187 |
| **all** | **388** | **374 (96.4%, 95% CI 94.0-97.8%)** | **362 (93.3%)** |

- **Against a careful person's tests:** Sonnet's tests, written without seeing any code, caught more than an equal
  number of the problems' own hidden tests drawn at random. On the same bugs, 20 were caught only by Sonnet's and 8
  only by the sample (exact McNemar p = 0.036). The baseline is if anything favoured: the hidden tests are what define
  a bug here.
- **The 14 misses** sit at exact boundaries no test probed. For example, number_to_words's `n >= 20` became `n > 20`,
  and no test asked for 20.

**Asking for boundary probes did not clearly help.** A second batch was written with an added instruction to probe each
stated limit at its exact value and on either side.
- It caught 376, against 374.
- On the same bugs, 5 were caught only by the new batch and 2 only by the old (p = 0.45), and it wrote 2 wrong tests
  where the first wrote none.
- No clear gain, so the prompt was not changed. Both batches' results are kept.

**The repair (live).** For 24 problems, the subtlest caught bug (10 missing checks, 14 boundaries) was handed to MAYANK
as if it were the writer's draft, with Sonnet's saved tests. Haiku repaired, and Opus stood by as referee.
- **24 of 24 were fixed**, by the hidden tests (95% CI 86-100%), each in one repair call, and all 24 came out tested.
- No answer was called tested while still wrong, and the referee was never needed.

**What it means:**
- For a single-point bug, the loop caught about 96 in 100, and it fixed every caught bug it was given.
- About 4 in 100 (95% CI 2-6%) would pass as tested while still wrong, which is why tested is not verified.
- These are planted bugs, not a model's own mistakes, which may differ in kind.

Rows: live-code-tests.json, code-mutation.json, live-code-repair.json; the boundary batch is in
live-code-tests-boundary.json and code-mutation-boundary.json.

## Live: writing that is checked before it is trusted

24 writing requests written for this kernel, each stating 1 to 4 requirements a program can check (59 in all), with
hidden checks written by hand. The hidden checks score every text, whatever MAYANK itself read.
- **The reader** found all 59, but it was developed on these requests, so that shows coverage, not generalisation.
- **On fresh phrasings** (held-out v2, never tuned on) it first found 26 of 29 and misread one: "no shorter than 25
  words" as at most 24. That was then fixed.

| | met every requirement | 95% CI | model calls |
|---|---|---|---|
| Haiku asked directly (the request, and the same "text only" instruction) | 20/24 | 64-93% | 24 |
| MAYANK, run 1: one version per rewrite | 22/24 | 74-98% | 29 |
| MAYANK, run 2: three versions per rewrite, one kept by the program | **24/24** | 86-100% | 28 |

**Where Haiku alone fell short:** a list item of 9 words (at most 8), a 9-word slogan (at most 8), 121 characters
(at most 100), and 54 words (exactly 50).

**Listing the requirements helped some first drafts** (the 50-word note and the 8-word slogan came out right), but
first drafts vary from run to run: 21 of 24 in run 1, 20 in run 2.

**Rewrites.** In run 1, single rewrites fixed one text, but could not bring a six-word story to six words or a
description under 100 characters; Haiku's rewrite of the description grew it from 121 to 122. Asking each rewrite for
three versions, and keeping one a program measures as passing, fixed all 4 rewrites in run 2 at the first attempt.

**The label held.** Every text called checked met every hidden check (22 of 22 in run 1, 24 of 24 in run 2).

**Paired.** In run 2, MAYANK met every requirement on 4 requests where Haiku alone did not, and Haiku alone on none
where MAYANK did not (exact McNemar p = 0.125). That is consistent, but too few to be sure. Run 2 reused run 1's
direct answers. Median time per request: 1.5 s.

Rows: live-writing.json (run 1), live-writing-v2.json (run 2).

## Live: answers checked against files

A made-up handbook of six files (an invented studio; no real organisation or figure) and 24 questions:
- 18 it answers, each with the facts a right answer states;
- 6 it does not, three of them bait (close to something it does say), whose right answer is that the files do not say.

Both arms used Haiku and the same reply form: an answer, then quotations naming their files.
- **Direct:** the model was given the whole handbook.
- **MAYANK:** retrieved the six best passages, asked, and checked every quotation against the files.

| | right | answerable right | said "not in the files" when right to | quotations not in the files | model calls |
|---|---|---|---|---|---|
| Haiku with the whole handbook | 24/24 | 18/18 | 6/6 | 0 of 18 | 24 |
| MAYANK | 22/24 | 18/18 | 4/6 | 0 of 19 | 29 |

**Neither arm invented a quotation,** and both answered every answerable question right. On this small handbook, MAYANK
did not beat the model given everything. Its two misses:

- **"How large is the annual learning and conference budget?"** Nothing in the handbook matched, so MAYANK had no
  passage to show, and the run came back empty. Fixed: when no passage matches, the answer is "The files do not say",
  given without a model. A live recheck of that question gave that, at no model call, which makes MAYANK 23/24.
- **"How large is the one-time stipend for buying a desk chair?"** (bait). Retrieval surfaced the real $300 home office
  stipend. MAYANK answered with it, quoted it correctly, and added that the files do not say it is for a desk chair.
  - The strict rule scores that wrong: the right answer is that the files do not say.
  - It was marked grounded, since the quotation is real. That is the limit of grounded: a real quotation is not proof
    that it answers the question.

**Where the files are small enough to give a model whole, MAYANK adds checking, not accuracy.** Its other gains are not
measured here:
- only the passages it shows leave the computer, and nothing from a file named like a secret;
- it works on folders too large to give whole.

The retrieval was tuned on these questions: words are now cut to a common stem, and trailing full stops dropped, after
two misses.

Rows: live-grounded.json, live-grounded-recheck.json.

## Live: the code plan, with the test writer working beside the writer

The test writer needs only the request and the signature it names, and every benchmark request names one. So its call
now starts beside the draft, as Verification's own call, instead of after it. Verification later finds the reply waiting
in the run's cache, or waits for it if it is still on its way.

The first 12 code problems, the same models (Haiku writing, Sonnet testing), each run once:

| | median | mean | faster than its first-study run | model calls | right | tested |
|---|---|---|---|---|---|---|
| sequential (the first study) | 8.7 s | 8.0 s | | 24 | 12/12 | 12 |
| overlapped | **5.9 s** | **5.3 s** | 11 of 12 (sign test p = 0.006) | 25 | 12/12 | 12 |

**Caveats.** The sequential runs were made earlier the same evening, and model latency varies with time, so the pairing
is by problem, not by moment. The extra call was a race: a second ask could wake before the first ask's reply was cached
and ask again. That is now fixed (the reply is kept before anyone waiting is woken, and the cache is looked at again
under the lock), and a test drives two agents at the same request 150 times. The old code fails it at the second try.

Rows: live-code-overlap.json.

## What this does not show

- Anything about real people: no person was involved.
- Research beyond the person's own files: not measured. Answers from files: measured on one small made-up handbook,
  where MAYANK did not beat a model given the whole of it. Writing: measured only on requirements a program can count
  or find, on 24 requests; whether the writing is good is not measured.
- How often the code loop catches a model's own bugs. The writer made none on these 38 problems, so catching was
  measured with planted single-point bugs (96.4% caught; every caught one given for repair was fixed). A model's own
  mistakes may differ in kind.
- That MAYANK beats using a model directly. On the live calculations and the live code it did not: asking the model
  directly was as accurate. What the kernel adds there is checking, not accuracy.
- Held-out set v2 is no longer untouched for its clarification count. A fix prompted by the first live run (whose
  problems use v2's templates) moved its unnecessary questions from 8/77 to 0/77; its success count did not change.
