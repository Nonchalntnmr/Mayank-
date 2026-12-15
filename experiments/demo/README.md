# Live research demonstration: the Kroger–Albertsons merger dispute

One repeatable run of MAYANK's research tools on a real, contested question, with real primary documents, a real
model, a restart in the middle, and a receipt at the end. Nothing in the run is mocked.

```sh
PYTHONPATH=src python scripts/demo/live_research_demo.py --out experiments/demo
```

It needs the `pdf` extra and a logged-in Claude Code CLI (or `--provider`/`--model`), runs in a throwaway ALTER home
(never `~/.alter`), and stops at `--budget` dollars (default $0.25).

## The question

> Albertsons was entitled to end the merger and collect the termination fee because Kroger, not the regulators'
> objections alone, caused the deal to fail by not doing what the merger agreement required to win antitrust approval.

The documents bear on it both ways. Albertsons' release blames Kroger. The court's opinion explains why it found the
merger, divestiture included, likely to harm competition, which is the regulators' own case for why the deal failed.

## The evidence pack

`scripts/demo/kroger_albertsons_pack.py` re-downloads each document and checks it against the sha256 recorded on
2026-12-15. The documents themselves are not kept in this repository.

| Document | Side | Where from |
|---|---|---|
| FTC and states' complaint, D. Or. No. 3:24-cv-00347, Document 1, filed 02/26/24 (55 pages) | regulator | Penn State Agricultural Law Center copy |
| Opinion and Order, D. Or. No. 3:24-cv-00347-AN, Document 521, filed 12/10/24 (71 pages; "the motion for preliminary injunction is GRANTED") | court | Oregon Department of Justice copy |
| Albertsons press release, "Albertsons Files Lawsuit Against Kroger for Breach of Merger Agreement", 2024-12-11 | Albertsons (claims, not findings) | Penn State Agricultural Law Center copy |
| Washington Attorney General release on the King County Superior Court ruling, 2024-12-10 | regulator | atg.wa.gov; held back and added after the restart, for the watch |

**Not in the pack**, because their hosts refused an automated download (HTTP 403) on 2026-12-15:
- **Kroger's side.** Its statements that Albertsons' claims are without merit, and its counterclaims.
- **Both companies' SEC filings.** EDGAR asks automated clients for contact details, and none were sent.
- **The FTC's own web pages.**

So the pack leans toward the regulators' and Albertsons' accounts. The Delaware suit's later course is
**unresolved / not in the pack**.

The court's opinion goes in as text, one passage per paragraph, as read by `pcim.pdftext`. `research add` keeps only
the first 120 passages of a PDF, and the opinion has 176.

## The steps

1. Pack: download and verify.
2. A fresh home, plus consent for the notes to go to the model.
3. `research add` of the pack: 258 notes. That is 176 from the opinion, 76 from the complaint and 6 from the release.
4. A live test (`mayank.invalidate`). Its receipt is written as soon as it finishes.
5. A watch on the same claim.
6. A restart, with a new `PersonalCI` on the same home. The watch and the notes must still be there.
7. The held-back release is added, and the watch checks it live.
8. Retraction check: every DOI in the documents goes to Crossref, and only DOIs.
9. A final receipt (`pcim.receipt`): every line labelled as source text, model judgment, assumption, computed or
   external, plus timings, the restart result and the spend.

## Runs

### 2026-12-15, Claude Haiku via claude-cli, commit 4e0401f (live): complete

The run used commit 4e0401f, which was then rebased onto main as ba7ae62. The demo code, `pcim.receipt` and the CLI did not change in the rebase.

Files:
- `receipt-2026-12-15-haiku-4e0401f24fa1.md` (and `.json`): the receipt.
- `spend-2026-12-15-haiku-4e0401f24fa1.jsonl`: every model call's cost, written to disk as the call returned.

**Exact cost: $0.199845 in 56 calls**, under a $0.60 cap:

| Step | Calls | Cost | Time |
|---|---|---|---|
| 1. Pack (download and verify) | | | 1.2 s |
| 2. Setup | | | 5.2 s |
| 3. `research add` (258 notes) | | | 4.4 s |
| 4. Live test (245 of 258 notes considered) | 32 | $0.1642 | 274.6 s |
| 5. Watch start | 1 | $0.0070 | 10.3 s |
| 6. Restart and recover: watch recovered, 258 notes before and after | | | 0.02 s |
| 7. The Washington release added; the watch checks it | 23 | $0.0287 | 104.6 s |
| 8. Retraction check: 0 DOIs in the documents, nothing sent | | | 1.5 s |

**What the test found.** All of it is the model's judgment over quoted passages; the receipt labels each line.

- **Strong threats.** There are three, and all hit assumption a5: that the regulators' objections could have been
  overcome by the remedy Kroger was required to offer.
  - **Court opinion, ¶134.** The court writes that "many markets remain presumptively anticompetitive assuming the
    divestiture functions perfectly" and that "It is unlikely that the proposed divestiture would sufficiently
    mitigate the anticompetitive effects of the merger." The model calls this a direct contradiction.
  - **Court opinion, ¶115.** Dr. Hill's analysis: "even assuming a perfectly successful divestiture, there are 230
    large format store markets that would still be presumptively unlawful." The model calls this a counterexample.
  - **FTC complaint, ¶34.** "The proposed acquisition is presumptively illegal in overlapping local markets
    surrounding more than 1500 Kroger and Albertsons supermarkets." The model calls this a rival interpretation.
- **Overall shape.** In short, the documents point to the merger itself as the reason it failed, not Kroger's
  conduct. That is the rival explanation the hypothesis has to rule out.
- **Weaker threats.** 73 moderate and 75 slight, 151 standing in all, most of them "rival interpretation" (78) or
  "indirect via assumption" (49).
- **Answered or addressed.** One threat is marked answered by another passage, and 5 are "addressed, still standing".
- **Too long to read.** The full list is far too long to read top to bottom, so read the strong ones and the
  unchecked assumptions.

**Assumptions nothing in the pack checks.** Six of the nine are graded "no" (the model's grading):
- **a2:** the merger agreement's efforts covenant required the specific remedy that would have cleared review.
  Gap: "no contract language or covenant scope examined".
- **a3:** the termination-fee clause reads the way Albertsons needs.
  Gap: "no reading of the termination-fee trigger or the regulatory-failure clause".
- **a4:** the records of Kroger's conduct are reliable, rather than one side's account.
- **a6:** comparable merger and remedy outcomes support the prediction.
- **a7:** no other cause explains the failure, such as price, financing, other opportunities or labour opposition.
- **a8:** the reading holds in Delaware. Gap: "no Delaware chancery ruling or contract-law reading".

Three are "partly" checked: a1 (causal direction), a5 (surmountable objections) and a9 (a viable divestiture buyer).

That is the most useful output of the run. To test this claim the pack needs the merger agreement itself and the
Delaware record, and neither is in it.

**The watch, after the restart.** It checked the 15 new notes of the Washington release. It raised 8 alerts, all
moderate, most of them "rival interpretation": a merits ruling that the merger is unlawful under state law is a
cause of failure independent of Kroger's efforts. The alerts cite, for example, "King County Superior Court Judge
Marshall Ferguson agreed with the Attorney General that the merger violates Washington antitrust law" and the
judge's words that C&S "will not be able to replicate the ferocity of that competition".

**Audit.** The chain verifies, before the restart and after it. One egress decision covers the test: 258 notes to
Anthropic (Haiku), none withheld.

### 2026-12-15, the same, commit 337121f (live): stopped at the budget

- **What happened:** the test over the same 258 notes took 332 s. The $0.25 cap then refused the first call of the
  watch, so the earlier test had spent at least $0.25.
- **What was lost:** the script wrote its receipt only at the end, so nothing was kept. The exact spend is unknown,
  because the counter lived only in memory.
- **What changed:** the receipt of the test is now written as soon as the test finishes, and every call's cost goes
  to the spend log as it happens.
- **Variance:** the same test cost about $0.16 in the complete run. Expect run-to-run differences of that size,
  since the model's replies differ in length.

**For a live pitch:**
- **Too slow live.** A test over a whole opinion and complaint takes 4.5 to 5.5 minutes, so show this receipt, or
  start the run before the meeting.
- **Cost:** a complete run costs about $0.20 to $0.30 on Haiku.
- **A cheaper run:** `--leave-out ftc-v-kroger-complaint-2024-02-26.pdf` drops 76 notes.

## Honest limits

- **One question, one run, one model.** It demonstrates the workflow; it measures nothing. The research tools'
  measured results are in `experiments/watch`, `experiments/invalidate` and `experiments/retractions`. Those used
  earlier prompts, before the threat types of #204.
- **A one-sided pack.** It lacks Kroger's own filings, for the reason above, and the receipt names that gap.
- **A model's judgment is not a finding.** The receipt quotes every passage verbatim and labels every judgment as the
  model's, so a reader can check each one against the document.
