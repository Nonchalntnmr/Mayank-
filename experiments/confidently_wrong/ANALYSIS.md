# Confidently wrong: what the full run shows (written AFTER the data; RESULTS.md in full/ is the pre-registered report)

**Verdict, as decided in advance: NOT JUDGED.** The answering model (`claude-cli:haiku`, tools off) was wrong on only
2 of 104 tasks, fewer than the 20 needed to judge a catch rate. The tasks were chosen because models answering alone
used to fail them (exact arithmetic on big numbers, chained percentages, calendar arithmetic, letters). This model does
not, so the claim "MAYANK catches confidently wrong answers" is neither supported nor refuted by this run.

**What the run does show** (95% Wilson intervals):
- **When MAYANK vouched, it was right: 0 wrong of 98 vouched answers** (0.0%, upper bound 3.8%). This is the strongest
  claim the data supports.
- **It fixed both plain errors:** a price chain off by 2¢ ($6,363.32 against $6,363.30), and "1900 had 366 days" (it
  had 365). Both were corroborated by a second model.
- **It doubted 5 of 103 right answers** (4.9%, upper bound 10.9%):
  - 4 are one gap: the kernel cannot compute days between dates itself, so those were "unverified";
  - 1 is "lollipop backwards", disputed though right.
- **One regression, flagged:** "parallelogram" was given 4 a's (it has 3), marked *disputed*, not vouched for. The
  wrong number is still what a person would read first.
- **What checking costs:** 180 model calls against 104; reported cost $0.32 against $0.025 (13×); time p50 3.2 s
  against 1.9 s, and p95 11.9 s against 4.2 s.

**What follows** (each a change to measure later, on a new protocol, never this set):
1. **A calendar solver** (days between two dates, the weekday of a date), so date arithmetic is verified locally with
   no model. Four of the five doubted right answers were dates.
2. **On a dispute, show both answers** ("4 according to one model, 3 according to another") rather than one of them.
3. **A version 2 set, where today's models do fail.** Candidates, each needing curated ground truth with sources:
   - facts after the models' training cutoff;
   - questions with a false premise;
   - quotes that must match a long document word for word;
   - many-step word problems with distractors.
   Arithmetic and letters no longer separate a model from a checker.
