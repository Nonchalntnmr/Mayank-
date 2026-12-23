# The researcher pilot: protocol and stop rule (written before anyone starts)

**Status.** Written on 2026-12-23. No participant has started.

**Change rule.** The thresholds below are the implementer's proposal. The owner may change them only before the
first participant's first day. After that, they stand. Whatever the numbers say is reported as they are, including
a stop.

**The participant guide** is [docs/RESEARCH_PILOT.md](../RESEARCH_PILOT.md). This file is the study around it.

## Why this pilot

MAYANK's own pre-registered tests found that its watch is no better than ordinary retrieval
(experiments/watch/RESULTS.md). They also found that a recorded decision does not keep a resolved objection quiet
(experiments/reopen/RESULTS.md).

Since 2026-12-23 the watch checks notes the retrieval way by default. What is left to learn cannot come from
written scenarios: **whether researchers use the record and find its alerts worth reading.** This pilot is that
test. New features wait for its result (the owner's decision, 2026-12-23).

## Who and how long

- **Participants:** five researchers, each with an active hypothesis and notes of their own. The founder is not
  one of them.
- **Duration:** 14 days from each participant's first `alter research start`.
- **Model:** the default (claude-cli, Haiku), under each person's own consent. Nothing is sent to MAYANK's authors.

## What is collected

Only `alter research report --json`, once at day 14, shared by each participant. It holds counts, never hypothesis,
note or paper text:

- active days and the weeks with activity;
- alerts, and how they were rated (useful, knew, noise);
- decisions (retained or revised);
- objections open, reopened or resolved, and who reopened them (the person, or new evidence);
- assumptions confirmed (and how many all at once), corrected, dropped or added;
- the watch method, and the cost.

There is also one written exit question, answered before the participant sees anyone's numbers: "Would you pay for
this? If so, how much per month, and for what part of it?" It is recorded and reported, and it does not count
toward the rule.

## The rule (fixed now)

**Continue** only if all three hold:

1. **Use.** At least 3 of the 5 were active on 4 or more separate days (`total.active_days`).
2. **Worth reading.** At least 20 alerts were rated across everyone, and at least 30% of them were rated
   "useful".
3. **The record is used.** At least 3 of the 5 recorded at least one decision with reasons (`retained` plus
   `revised` of 1 or more).

**Stop and change course** if either of these holds:

- fewer than 2 of the 5 were active on 4 or more days;
- fewer than 15% of the rated alerts were rated useful (with at least 20 rated).

**Anything else is inconclusive.** Fix what the participants hit and run once more with five new people. A second
inconclusive result counts as a stop.

## Also reported, not decisive

- Retention: weeks with activity, per person.
- Confirmations made all at once, as a share of all confirmations. A high share means rubber-stamping.
- Objections reopened by the person, against those reopened by evidence.
- Cost per person over the 14 days.
- The exit answers, verbatim and anonymised.
- What each person expected before results: how often the expected threat was found, and their calibration (Brier
  score) where they recorded an outcome.

## What this pilot does not decide

- Whether MAYANK beats a researcher's existing tools; there is no comparison arm.
- Whether it improves anyone's reasoning, which is not measured.
- Anything about researchers unlike these five.
