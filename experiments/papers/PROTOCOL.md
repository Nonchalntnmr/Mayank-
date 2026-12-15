# Watching the literature: protocol (written before any run with a real model)

**Question.** When a paper that contradicts a watched hypothesis is published, does the watch's paper check
(`mayank._check_papers`: model-written searches on OpenAlex, the works nearest the hypothesis kept, each checked by
`pcim.watch.check`) find it and raise it, and how many other alerts come with it?

**Material.** `cases.json`: 17 hypotheses, each later contradicted by a specific paper (psychology 5, medicine 9,
economics 1, microbiology 1, physics 1). Each paper was checked in OpenAlex by DOI on 2026-12-14; the case records
its OpenAlex id, title and date. The notes (five per case) were written for this experiment from the literature
before that paper, by the same model family that built the watch, not by researchers.

**Procedure** (`run.py`). For each case, the watch starts from the hypothesis and notes, the model writes the
searches, and OpenAlex is searched for works published from 28 days before to 28 days after the paper's date (the
request a check makes, with an end date added). The 15 works nearest the hypothesis and its assumptions are kept
(the production limit). Triage is measured on those 15 with the contradicting paper put in place of the last one
when the search missed it, so every case measures triage.

**Arms**, both on Claude Haiku 5.5 through the claude-cli adapter, on the same works: `mayank` (each work checked
as a new note: detect, then whether a kept note answers it) and `plain` (all works in one message: which could break
the hypothesis?). The embedder is the default one when the semantic extra is installed (all-MiniLM-L6-v2).

**Runs.** Every case twice (`--repeat 2`), once. No change to the watch, the prompts or the cases after this file is
committed. The harness was checked only with a stand-in model (`--mock`).

**Measures.**
1. Retrieval: the paper among the works found; among the 15 kept.
2. Triage: `mayank` alerts on the paper (and `plain` names it), with the paper among the works checked.
3. End to end: found, kept and alerted by `mayank`.
4. Load: alerts on the other works per check. Other works in the window can be real threats too (a news piece on
   the same trial, another failed replication), so load is not a false-alarm rate. Up to 40 of `mayank`'s other
   alerts, drawn with a fixed seed, are graded by Claude Sonnet 5.5 (does the paper report evidence against the
   hypothesis or something it depends on?), and that share is reported as model-graded.

**What counts as working** (decided now):
- triage: `mayank` raises the contradicting paper in at least 70% of case-runs, and no more than 10 points below
  `plain`;
- end to end: at least 50% of case-runs;
- reported whatever it shows, per case.

**Known limits, stated before the result.** The cases are well known; the model may recognize the contradicting
result from training, which can inflate triage. This measures whether the pieces (searches, window, nearness cut,
check) work on real papers, not whether the watch spots a result nobody knows yet. Seventeen cases is small: a 95%
interval on a rate near 70% from 34 case-runs is roughly ±16 points, and the two runs of a case are not independent.

**Budget.** At most $2.50 of model calls, within the $10 the owner approved for experiments.
