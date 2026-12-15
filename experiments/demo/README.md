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

### 2026-12-15, Claude Haiku via claude-cli, commit 337121f (live): stopped at the budget

- **Times:** step 1 1.2 s · step 2 6.9 s · step 3 5.2 s · the live test **332 s**.
- **Spend:** the test over all 258 notes spent the whole $0.25 cap.
- **Where it stopped:** the cap refused the next call, the first call of the watch (step 5), so steps 5–9 did not run.
- **What was lost:** the script then kept nothing, because it wrote the receipt only at the end. It now writes the
  test's receipt as soon as the test finishes, and a budget stop in steps 5–7 is recorded in the receipt rather than
  ending the run.

**What this shows:**
- **Too slow for a live pitch.** A test over a whole court opinion and complaint takes about five and a half minutes.
  For a live investor demonstration that is too slow, so show a recorded run, or start the test before the meeting.
- **More than $0.25 per run.** A complete run on Haiku costs more than that; budget about $0.50 for all the steps.
- **A cheaper run.** `--leave-out ftc-v-kroger-complaint-2024-02-26.pdf` drops the 76 complaint passages, which are
  mostly about market definition. That leaves 182 notes.

No receipt from a live run is kept here yet. The next live run's receipt goes in this folder, named
`receipt-<date>-<model>-<commit>.md` and `.json`.

## Honest limits

- **One question, one run, one model.** It demonstrates the workflow; it measures nothing. The research tools'
  measured results are in `experiments/watch`, `experiments/invalidate` and `experiments/retractions`. Those used
  earlier prompts, before the threat types of #204.
- **A one-sided pack.** It lacks Kroger's own filings, for the reason above, and the receipt names that gap.
- **A model's judgment is not a finding.** The receipt quotes every passage verbatim and labels every judgment as the
  model's, so a reader can check each one against the document.
