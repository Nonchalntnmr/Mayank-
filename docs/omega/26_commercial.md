# 26. Commercial case: claims audit, positioning, design-partner plan, demo script

Agent 26. Base: `omega/integrate` = origin/main at 10b6d73 (version 0.3.0a2). Read-only audit; no model was called.

Conventions in this file:
- **[H]** marks a hypothesis. Every price, market size, time saving and conversion figure here is an [H]. None comes from a customer, a sale or a pilot, because none exists (`docs/PROJECT_CONTEXT.md:79`: people who have used it, 0).
- **[M]** marks a number measured by a repository result file, quoted from that file.
- **[P]** marks a public cited source. None is used in this file; the competitor section is provisional (see 2.2).
- No customer, revenue, partnership, affiliation or traction is claimed or implied.
- Where "investment research" appears, read it as the intended wedge. **The repository contains no investment-research workflow today** (2.0 explains the gap).

---

## 1. Audit of existing external-facing material

Material inspected: `docs/STRATEGY.md`, `docs/MAYANK.md`, `README.md`, `CHANGELOG.md`, `docs/PROJECT_CONTEXT.md`, `docs/release/*` (READINESS, PILOT, V1_GATE, PR_DESCRIPTION, release notes), `docs/ALTER.md`, `docs/HYPOTHESIS_TESTING.md`, `scripts/mayank_site/why.html`, `experiments/demo/`, `experiments/{watch,invalidate,retractions,e1,mayank_kernel,egress}/`. There is no investor deck, one-pager or whitepaper file; `docs/STRATEGY.md` section 5 holds outlines only. `docs/omega/25_investment.md` and `docs/omega/27_competition.md` did not exist when this was written.

**Positioning has drifted across three documents.** Three different "what we are" statements coexist:
1. `docs/STRATEGY.md:40-70`: a user-owned context layer, developer platform first.
2. `docs/PROJECT_CONTEXT.md:51`, `README.md:1-10`: an inspectable research workspace; first users are researchers testing hypotheses.
3. This mission: verified investment research.
Only the second is backed by running code and measurements. `docs/STRATEGY.md` is labelled "older positioning notes (2026-10-17)" at `docs/PROJECT_CONTEXT.md:151` and should not be shown to anyone as current.

### 1.1 Claim-by-claim table

Verdicts: **BACKED** (code and/or result file supports it as worded), **PARTLY** (true with a qualifier the text omits), **NOT BACKED** (no code or result supports it), **DESIGN ONLY** (stated as a plan; fine if read as a plan).

| # | Claim (where) | Verdict | Evidence or gap |
|---|---|---|---|
| 1 | "Nothing goes to a model without your grant" (`README.md:6`) | BACKED for the research tools | Consent gate `_notes_may_go` and `alter research allow` (`src/pcim/alter.py:1240-1243`, `:1308-1314`); `Nothing was read: N note(s) withheld` path at `alter.py:1343-1346`; demo receipt shows 258 notes to one provider, 0 withheld (`experiments/demo/receipt-2026-12-15-haiku-4e0401f24fa1.md`, "What left this computer"). Network behaviour of the `claude` CLI path was measured (`experiments/egress/audit_2026-11-16.json`, `docs/SECURITY_WHAT_LEAVES.md:1-10`). Other adapters: read from code only (same file, lines 12-16). |
| 2 | "It is an alpha; the human pilot has not run" (`README.md:6`; `docs/release/READINESS.md:3-5`) | BACKED | `docs/PROJECT_CONTEXT.md:78-79`. |
| 3 | Watch results: 89% threats caught, 27% already-answered objections, 19% decoys (`README.md:44-46`) | BACKED, as scoped | `experiments/watch/RESULTS.md` table: mayank 89% (262/294), 27% (18/66), 19% (51/267), $0.8829. Scope: 14 written scenarios, Haiku 5.5, 3 runs, synthetic research notes, not financial documents. |
| 4 | "39 points fewer objections the notes already answer" (`README.md:48-50`) | BACKED, against "plain" only | `experiments/watch/RESULTS.md` verdict and addendum (95% interval 22.7 to 55.1). Against the stronger "context" arm MAYANK is worse on both noise measures (27% vs 14%; 19% vs 9%) and slightly better on recall (89% vs 85%, not tested). The README says this correctly at `README.md:51-52`; a pitch that quotes only the "plain" comparison would mislead. |
| 5 | "Not better than one well-prompted answer" for a one-off test (`README.md:53-54`) | BACKED (a negative result, stated) | `experiments/invalidate/RESULTS.md`: 34/45 vs 37/45 at equal list length; development set only, held-out run not made. |
| 6 | Retraction watch 99/100, 0/100 controls (`docs/PROJECT_CONTEXT.md` table) | BACKED, narrow | `experiments/retractions/RESULTS.md`. Papers with DOIs only, synthetic notebook; the post-fix 100/100 is labelled not blind. Offers little to finance: the demo pack contained 0 DOIs (experiments/demo/receipt-...md (proposed name), "Retraction check"). |
| 7 | E1: "CI beats no context 46/48 vs 18/48; not naive history 46 vs 44 (p = 0.69); 0% private data in prompts vs 100%" (`README.md:94`) | BACKED | `experiments/e1/REPORT.md` rows A/B/C. 24 synthetic tasks, Haiku. Says itself that selection is not yet relevance-selective. |
| 8 | "No performance claim over direct model use is made" (`README.md:74`; `docs/ALTER.md:4-5`) | BACKED (and a binding constraint on any pitch) | `docs/release/READINESS.md` (eval_v7 failed 3a; eval_v8 passed on non-inferiority only). |
| 9 | "A value model learned across a population beats a tuned strong-memory heuristic by about 15pp" (`README.md:78-80`; `docs/STRATEGY.md:16-18`, `:64-66`) | PARTLY | Simulation with planted ground truth only; the same sentence says "simulation only". Safe if the qualifier travels with it; unsafe in any investor sentence. It concerns personal-context selection, not research verification. |
| 10 | "Federated EM with secure aggregation and differential privacy ... collective learning without a data grab" (`docs/STRATEGY.md:25-27`, `:222-224`) | NOT BACKED (no code) | No federated or DP code exists in `src/pcim`; `src/pcim/policy/` holds the single-population EM prior (`prior.py`). `docs/STRATEGY.md:294` and `:308` list it as a 12-month research row with a stated chance of a negative result. Do not say it exists. |
| 11 | "A network effect without a data grab" (`docs/STRATEGY.md:223-224`) | NOT BACKED | Needs claim 10 and a population (0 users). |
| 12 | "Can prove what it sent and what it deleted" (`README.md:66`; `docs/STRATEGY.md:45`) | PARTLY | Hash-chained audit and crypto-shredding exist and are tested (`README.md:97`; `ci audit` at `src/pcim/terminal.py:751-770`). `docs/CI_SECURITY_MODEL.md` states what deletion does not reach (backups predating deletion need key rotation; `docs/STRATEGY.md:150-153`). "Prove" is too strong for an unaudited alpha; use "record" and "verify the chain". No external security review exists. |
| 13 | Unit economics: about $3.90 per user-month, $20 plan at about 80% margin, developer platform margin over 85%, "selection is about 1 ms" (`docs/STRATEGY.md:105-131`) | NOT BACKED as a business claim | Arithmetic from list prices and assumed usage (300 requests/month); the file itself says "assumptions". "1 ms" is a CPU measurement (`docs/CI_BENCHMARKS.md`, not re-run here). No customer has paid or used the product. These are for the personal-context product, not the research product. |
| 14 | Market size "about $175M to $1.1B ARR" (`docs/STRATEGY.md:139-143`) | NOT BACKED | Self-described "assumption with a wide band, not a forecast"; the 2-5% willingness-to-pay is invented. Consumer segment, irrelevant to investment research. |
| 15 | Competitor facts: Mem0 funding and call volume, Engram valuation, OpenRouter acquisition (`docs/STRATEGY.md:95-98`, `:165-177`) | UNVERIFIED by this audit | Cited to a 2026-10-15 web pass and labelled "[R]" where only reported. I did not re-fetch them (no web use in this task). All concern memory layers, not investment research tools. |
| 16 | "Mem0's numbers show the demand is real" (`docs/STRATEGY.md:95-98`) | NOT BACKED as demand for this product | Evidence of demand for developer memory, not for verified research. |
| 17 | Pre-seed ask "$1-2M" and 20-person study (`docs/STRATEGY.md:272-277`) | DESIGN ONLY | A plan. Founder-side decision; not an asset of the codebase. |
| 18 | "Milestone 1 passed 16/16 live ... cross-model" (`README.md:89`) | BACKED, with its own caveat | Same row says all Anthropic: "cross-model, not yet cross-vendor". `docs/MILESTONE1_RESULTS.md`. Do not say "every major model". |
| 19 | "Works with every major model" (`docs/STRATEGY.md:40-41`) | NOT BACKED | Live calls recorded only through `claude-cli` (Anthropic). OpenAI-compatible and Gemini adapters are tested against recorded wire formats; "no live call through these" (`README.md:98`). Local model path: documented (`docs/HYPOTHESIS_TESTING.md:43-51`), and the same file warns a smaller local model "will miss more" with nothing measured. |
| 20 | "MCP server ... not yet registered with a real agent" (`README.md:95`) | BACKED (an admitted gap) | Do not describe MCP distribution as a channel. |
| 21 | Kernel: "20 agents", success 1000/1000 (`experiments/mayank_kernel/RESULTS.md`) | PARTLY | Label in that file: **fixture** (synthetic tasks with exact answers, offline). Not a live capability measure. Same file: local reading of held-out phrasings 13/88 (v2), so the calculator recognises few unseen phrasings; no wrong answer was marked verified. |
| 22 | "Each claim checked against your records or computed and checked" (`src/pcim/front.py:7-8`) | PARTLY | True of what the kernel's solvers recognise and of the note-quoting receipt. A model's statement of a fact in a filing is labelled `[model]`, not verified (`src/pcim/receipt.py:1-14`). There is no check that a quoted passage supports the model's stated reason. |
| 23 | Live demo: "Nothing in the run is mocked" (`experiments/demo/README.md:3`) | BACKED, one run | One question, one run, one model, one-sided pack; "it measures nothing" (`experiments/demo/README.md:142-143`). Cost $0.1998 in 56 calls (same file); the test alone took 274.6 s, "too slow live" (same file, "For a live pitch"). Model-labelled output: 151 standing threats, 3 strong; the README concedes the list is "far too long to read". |
| 24 | Public demo site (`README.md:11`, `scripts/mayank_site/why.html`) | BACKED, labelled | Made-up data, labelled; `docs/PROJECT_CONTEXT.md` records the release gates and that the site has no error monitoring. |
| 25 | "Why it could matter even if models get much better" (`docs/STRATEGY.md:68-70`) | NOT BACKED | A thesis; no experiment tests it. |
| 26 | MAYANK.md "nothing is invented" (`docs/MAYANK.md`, Field section) | PARTLY | Describes the visualization of the user's own records; no external claim about research quality. Out of scope for commercial claims, but its prose is promotional in tone and should not be excerpted into a pitch. |

**Net.** What is defensible to say externally today is narrow: a local-first, consent-gated tool that reads a person's own documents, lists what could break a stated claim, quotes the source passages, labels every model judgment as a judgment, keeps a verifiable audit of what left the machine, and has a measured (synthetic, Haiku, 14 scenarios) lower rate of re-raising objections already answered than a paste-into-chat baseline. Everything about a population network effect, federation, pricing, market size, "every model", and investment-specific accuracy is unbacked.

---

## 2. The commercial case

### 2.0 What exists vs what the wedge needs (read this first)

**Implemented and runnable today** (evidence in 1.1 and the demo README):
- `alter research add` ingests `.md/.markdown/.txt/.pdf` with provenance (a PDF keeps only its first 120 passages; no OCR) (`src/pcim/alter.py:1286-1310`; the 120-passage cap prints at `:1305`).
- `alter research test "claim" [--receipt FILE]` lists the assumptions a claim rests on, grades each as checked / partly / unchecked by the documents, and lists threats with quoted passages (`alter.py:1319-1374`; `src/pcim/receipt.py`).
- `alter research watch` and `check`: new documents are tested against the standing claim; `--quiet`/`--json` give exit 3 when something is new (`alter.py:1375-1410`), suitable for cron.
- Receipts label every line source / model / assumption / computed / external (`receipt.py:1-14`).
- Consent per provider, `--provider local` (Ollama), audit chain verified by `ci audit` (`terminal.py:751`).
- Kernel solvers: compound growth, loan payment, NPV, Sharpe, percentages, with a second check, no model (`src/pcim/kernel/solvers.py:213-260`, `:474`); reachable as `mayank --local "..."` (`src/pcim/front.py:477`).
- One live end-to-end exercise on a contested corporate question using primary documents (the merger-dispute demo; `experiments/demo/README.md`).

**Not implemented** (the investment wedge needs each):
- Ingestion of filings as structured documents (10-K/10-Q/8-K, transcripts, broker notes): only text/PDF passages; no tables, no XBRL, no page/section anchors beyond paragraph index. The demo could not fetch SEC filings (`experiments/demo/README.md`, "Not in the pack").
- A claim extractor for a research note: today the user states one hypothesis at a time.
- Numeric tie-out (does the memo's revenue figure equal the filing's?): the kernel can recompute a stated formula from numbers it is given; nothing extracts figures from a filing and compares.
- Per-claim "supported / contradicted / not found" verdicts with a verified quote: the receipt quotes verbatim but assigns strength and relation by model judgment; there is no entailment check or second-model adjudication. (A claim ledger exists for goals; I did not find it wired to research output.)
- Analyst workflow integrations (data vendors, document stores, review tooling), team features, access control: single user, single computer (`README.md:10`).
- Any investment evaluation set. Design belongs to Agent 25 (`docs/omega/25_investment.md`, not present at writing).

### 2.1 The specific customer problem

**Problem statement [H, to be validated in interviews, not asserted].** A buy-side or independent research analyst writes down an investment claim ("segment margin will expand because of mix, not price"). The claim gets reviewed by a PM, a risk function or a compliance reviewer who asks: which source says this, what in the record contradicts it, which assumption does it depend on that nobody has checked, and what changed since the last time we looked? The expensive parts are: (a) finding the disconfirming passage in a large primary-source pile, (b) not re-litigating objections already answered, (c) demonstrating after the fact what was read and by whom (including which outside model saw which document), and (d) keeping a claim under watch when new filings or notes arrive.

What the product can do against this today, honestly: (a), (b) and (d) in a generic text-document form, measured on synthetic research notes; (c) as a recorded consent and audit trail.

What it cannot do today: tell the analyst a figure is wrong, or assess financial-model correctness.

### 2.2 Why existing alternatives are insufficient (PROVISIONAL)

`docs/omega/27_competition.md` does not exist yet. This section is a placeholder framed as questions Agent 27's file should answer, not as findings. I make no claim about any named vendor's capabilities.

Alternatives to compare once 27 lands:
1. Generic chat assistants with file upload (the repository's own measured baseline is "plain", which is strong: 93% recall in `experiments/watch/RESULTS.md`). Insufficient only on the dimensions this product measures: noise on repeat checks, an exportable receipt, and a consent/audit record. Not on raw recall.
2. Enterprise document-Q&A and research-copilot products: unverified; defer to 27. The honest strategic question is whether they already provide citations and audit and whether that makes receipts a table-stake rather than a differentiator.
3. Manual process: analyst reading plus a review meeting. The pilot must measure this as the true baseline.
4. Retraction/citation checkers: orthogonal; little relevance to finance.

The repository's own evidence argues against over-claiming here: one well-prompted model call matched the pipeline at equal list length (`experiments/invalidate/RESULTS.md`), and the research watch is quieter than "plain" yet noisier than re-reading everything (`experiments/watch/RESULTS.md`).

### 2.3 Measurable economic value (hypothesis, with pilot measurement)

Candidate value drivers [H]. None is measured for investment research.

| Driver | Hypothesis | How to measure in a pilot |
|---|---|---|
| Time to a reviewed claim | Surfacing disconfirming passages with quotes shortens reviewer preparation time | Timed paired tasks: analyst on the manual process vs analyst plus tool, same claim sets, order counterbalanced; record minutes to a reviewer-accepted list of risks |
| Missed contradictions | Fewer material contradictions missed in a claim set with seeded, ground-truthed contradictions | Seeded-defect protocol (as in `experiments/watch/PROTOCOL.md`): a separate writer plants N threats and M decoys in real filings the partner supplies; report recall, decoy rate and already-answered rate with intervals |
| Repeat-review noise | The watch re-raises fewer already-answered objections | Same protocol; metric already defined (`experiments/watch/RESULTS.md`) |
| Audit readiness | Reconstructing "what the model saw" takes less time | Time a compliance reviewer to answer a fixed list of questions from the receipt and audit chain vs from the partner's current process |
| Cost | A hypothesis test costs cents to low dollars in tokens | Measured already for the demo pack: $0.1642 for a 245-note test, $0.1998 in total [M]; re-measure on partner documents |

Economic value per seat is then `(minutes saved per claim) x (claims per month) x (loaded analyst cost) - (price + review time spent on noise)`. All four inputs are unknown [H]; the pilot's job is to produce them, and the price should follow the measured value, not precede it.

**Noise is the economic risk.** The demo's test returned 151 standing threats and the README says the list is too long to read (`experiments/demo/README.md`, "What the test found"). A tool that adds review burden has negative value. The pilot's most important metric is precision of what is shown at the top, which no result file reports for financial documents.

### 2.4 Initial customer profile [H]

Small, independent, research-led investment shops (single-digit to low double-digit analysts) where:
- an analyst's written claim is reviewed by a named second person;
- source documents are public filings and licensed or internal notes that the firm is reluctant to upload to a hosted service;
- the firm already has a Mac or Linux workstation per analyst (the tool is a terminal application, `README.md:10`: "people without a terminal" are not supported);
- a Claude Code login or API key, or a local model, is permitted by policy.

Not the first customer: large asset managers (procurement, security review, multi-user governance, none built); retail users (no terminal; no suitability or regulatory story); sell-side research publishers.

Regulatory note [H, needs counsel]: the tool should be positioned as a research aid that surfaces counter-evidence for a human reviewer, never as advice or a recommendation. No legal review has been done.

### 2.5 Deployment requirements

| Question | Today | Source |
|---|---|---|
| Local-first? | Yes: SQLite store encrypted per record, in a local home directory; no service of ours | `README.md:210-213`, `scripts/mayank_site/why.html:125` |
| What leaves the machine | Only what the user grants, to the chosen provider: for research tests the documents' passages. Also DOIs to Crossref for the retraction check. Papers watch (OpenAlex) sends search terms | `docs/HYPOTHESIS_TESTING.md` ("What leaves your computer"), `docs/SECURITY_WHAT_LEAVES.md` |
| Data residency | There is no residency control. Residency equals whatever the chosen provider offers. `--provider local` keeps documents on the machine | `docs/HYPOTHESIS_TESTING.md:43-51`; no policy or region setting found in code |
| Models | Default Claude Haiku through the Claude Code CLI; also Anthropic API, OpenAI-compatible, Gemini, Ollama. Only the Claude CLI path has live results | `alter.py:1248-1249`; `README.md:98` |
| Local-model quality | Not measured; "will miss more" (own docs) | `docs/HYPOTHESIS_TESTING.md:51` |
| Multi-user, SSO, roles | Not built | `README.md:10` |
| Platform | macOS or Linux; Python 3.12+ | `README.md:15-17` |
| Packaging | Alpha, install by script; signed build provenance exists for 0.3.0a2 | `docs/release/READINESS.md` |
| Security review | None external | `docs/PROJECT_CONTEXT.md` |

A buyer who needs "no document leaves our network" can be served only by the local-model path, and that path's quality on financial documents is unknown. This is a pilot arm, not a promise.

### 2.6 Commercial differentiation (what survives the evidence)

Defensible as a claim today:
1. **Consent and receipt per call**: a named record of which documents went to which provider, hash-chained, checkable with `ci audit`.
2. **Labelled provenance in the output**: verbatim source quotes with file hash separated from model judgment (`receipt.py:1-14`). This is the opposite of an opaque answer.
3. **Standing watch that remembers what the documents already answer**: measured reduction of already-answered objections vs paste-into-chat [M] (synthetic).
4. **Local-first with a local-model option**.

Not a differentiator (yet, or at all): recall (a plain prompt is as good or better [M]); "learned selection"; population learning; model neutrality beyond the Anthropic path; speed (a 258-note test took 274.6 s, `experiments/demo/README.md`).

### 2.7 Pricing hypotheses [H, all]

No price has been tested with any buyer. Hypotheses to test in pilot exit interviews, anchored on measured cost and on value to be measured:

| Hypothesis | Shape | Rationale | Kill condition |
|---|---|---|---|
| H-P1 | Paid pilot, fixed fee, 6-8 weeks | A pilot with a fee screens for a real owner of the problem; amount to be set after discovery calls [H] | Three qualified firms refuse any fee |
| H-P2 | Per analyst seat per month, bring-your-own model account | Marginal cost to the vendor near zero; tokens go to the customer's own account. Measured token cost per test is cents to tens of cents [M, demo only] | Customer says value is under the cost of a seat |
| H-P3 | Annual site licence for a team | Aligns with how small funds buy software | Procurement requires multi-user controls not built |
| H-P4 | Support and a local-model deployment as a services line | Where data cannot leave | Local-model results fall below the acceptance bar |

Numbers for seats and licences should be set only after the time-saved measurement in 2.3 exists. The older $8/$20 consumer figures in `docs/STRATEGY.md:117-122` are for a different product and should not be reused.

### 2.8 Design-partner strategy

- **Count:** two to four firms, not more. One person cannot run more pilots with the support that an alpha requires.
- **Selection filters:** a named reviewer exists; the firm can supply 20 or more real past claims with source documents it is free to share for the test; the firm has an analyst willing to be timed; a security owner agrees in advance to the data path (local model or the firm's own model account).
- **What we give:** the install, weekly support, receipts for every run, the right to publish nothing about them without consent.
- **What we get:** seeded-defect results on their real documents; timed-task data; reviewer judgments of what was surfaced; permission to quote anonymised numbers.
- **Where to find them:** the founder's own network is a founder decision. I do not name anyone, do not assume any relationship exists, and none is implied.
- **Prerequisites before outreach** (2.0): at least a filing ingestion path and a claim-level report, or the first conversation is about a prototype that does not exist.
- **Ethics and consent:** reuse the consent pattern in `docs/release/pilot/CONSENT.md`; the pilot protocol discipline (`docs/release/PILOT.md`) already separates the builder from the rater and states what each pilot cannot decide.

### 2.9 Pilot acceptance criteria (to be agreed in writing before any data)

Pre-registered, in the manner of `experiments/watch/PROTOCOL.md`. Thresholds below are proposals [H]; the partner and an independent checker set them before the first run. Each is measurable.

| # | Criterion | Measure | Proposed bar [H] |
|---|---|---|---|
| A1 | Seeded contradictions are found | Recall on N seeded threats in partner-supplied documents, by a writer who has not seen the pipeline | Lower bound of the 95% interval at or above the manual baseline's recall on the same set |
| A2 | Noise is tolerable | Top-10 listed threats: share judged material by the reviewer | At least 50% |
| A3 | Already-answered objections are not re-raised | Rate on watch re-checks | No higher than the "plain" arm minus 25 points (the bar `experiments/watch/PROTOCOL.md` used) |
| A4 | Source quotes are real | Share of listed quotes that appear verbatim in the named file | 100% (by construction today; keep as a regression gate) |
| A5 | Time | Median minutes to a reviewer-accepted risk list vs manual | At least 25% lower, paired, counterbalanced |
| A6 | Cost | Token cost per claim test | Below an amount the partner states in advance |
| A7 | Data path | Zero documents sent to a provider the partner did not approve | 0 violations, checked from the audit chain by someone outside the vendor |
| A8 | Audit | Compliance reviewer answers a fixed question list from receipt plus audit chain | At least 90% of questions answered without help |
| A9 | Reliability | Runs that complete without operator intervention | At least 90% |
| A10 | Willingness | Partner states, in writing before results, the price at which they would buy if A1-A9 are met | Recorded, not negotiated |

A failure on A1 or A2 ends the investment wedge claim, the same way the repository treats other falsified claims (`experiments/invalidate/RESULTS.md`).

### 2.10 Defensibility

Honest assessment: **weak today.**
- Code: open source under Apache-2.0 (`README.md:204`); anyone may copy it. Not a moat.
- Model access: none; it depends on third-party models.
- Data: no population, no network effect (claims 10 and 11).
- What could become defensible: (a) an investment evaluation set with ground truth and a published methodology, if the discipline of pre-registration and publishing negatives is kept; (b) the audit and consent record, if buyers in regulated settings value it; (c) workflow depth and partner-specific templates. Each is earned, none is owned.
- The repository's honesty record (pre-registered protocols, published failures such as eval_v7 and the invalidate result) is a trust asset with buyers who value verification; it is not a barrier to a competitor.

### 2.11 Scientific and technical risks

1. **No finance evidence.** Every result is on synthetic research notes with Haiku. Performance on filings, tables and numbers is unknown.
2. **Table and figure blindness.** Text passages only; PDF tables are likely to lose structure; scans have no text layer (`README.md:10`); only the first 120 PDF passages are kept (`alter.py:1305`).
3. **Precision.** 151 threats from one test; users may stop reading. No financial-document precision exists.
4. **Model judgment presented as verification.** `[model]` lines are not evidence (`receipt.py:5-8`); the word "verified" must be reserved for the quote check and calculator checks, not the model's reasoning.
5. **Baselines are strong.** A plain prompt matches or beats the pipeline on recall; the watch's advantage is noise on repeats, measured against "plain" not "context" (`experiments/watch/RESULTS.md`).
6. **Scale untested.** The comparison with re-reading everything once notes exceed one prompt is explicitly "not tested" (`README.md:51-52`).
7. **Statistical power.** 14 scenarios; the recall difference's interval includes zero.
8. **Run-to-run variance.** Same test cost differed between runs; replies vary (`experiments/demo/README.md`, second run). Acceptance criteria need repeats.
9. **Latency.** About 4.5 to 5.5 minutes for a 258-note test (`experiments/demo/README.md`). Interactive analyst use needs a smaller scope or a faster path.
10. **Vendor and data risk.** Default path depends on a logged-in third-party CLI; terms of use for a commercial deployment of that path need legal reading [H; not checked].
11. **Security.** Alpha, no external review, single user.
12. **Regulatory.** Positioning as advice would raise obligations; an outside reviewer should clear all wording.
13. **Prompt injection from documents.** Filings and notes are untrusted text; the repository gates memory writes against injection (`README.md:97`), but its effect on research-test prompts is not a published measurement.

---

## 3. Proposed positioning

**Positioning statement (supportable today, narrow):**

> A local-first research assistant for analysts who must defend a claim. It reads your own documents, tells you what could break the claim and which assumptions nothing you hold actually checks, quotes the exact source text, labels every model judgment as a judgment, and keeps a verifiable record of what left your machine.

What the line deliberately avoids: "verifies" investments, "beats" any model, accuracy percentages for finance, "every model", "network effect", pricing numbers.

Order of proof, strongest first: (1) the receipt (a document you can read, experiments/demo/receipt-...md (proposed name)); (2) the consent and audit record; (3) the measured noise reduction on repeat checks, with its caveats; (4) the retraction/calculator extras, if relevant.

Do not use `docs/STRATEGY.md`'s deck outline for investors or partners as it stands. Items 5, 6 and 8 rest on simulation, a design, and consumer assumptions.

---

## 4. One-page design-partner proposal (outline)

**Title.** Pilot: defend-the-claim assistant for [firm], 6-8 weeks, paid [fee H].

1. **The problem we think you have.** Claims need a second reader; finding the disconfirming passage is slow; re-reviews re-raise settled points; you cannot show afterwards what a model saw. We want to find out whether that is true for you.
2. **What the tool is today.** An alpha command-line tool on your own machines. Reads your documents; tests a stated claim; watches it as documents arrive; produces a receipt. Not a data service; not advice; not validated by any user yet.
3. **What it is not.** Not a financial-model checker; no table extraction; no multi-user mode; no SOC report.
4. **What we ask of you.** One owner; 20 or more past claims with their source documents (shareable for the test); one reviewer; two timed analyst sessions; a named security contact to approve the data path.
5. **What we give you.** Install and weekly support; every run's receipt; the audit chain; a written report of results against the criteria; your documents stay on your machines, and only providers you approve receive passages.
6. **How we will know it worked.** Criteria A1-A10 in 2.9, agreed and signed before any run; an independent person seeds and scores.
7. **Data.** Local store; a provider you choose or a local model; deletion of the pilot store at the end, with the audit chain exported for your records.
8. **What happens after.** You state your buy price before seeing results; no commitment either way.
9. **Publication.** Nothing about you is published without written consent; negative results are reported to you in full.
10. **Open points to settle first** (not decided here): fee, term, the model account, legal wording of the disclaimer, the data-sharing terms.

---

## 5. Five-minute demonstration script (features that run today)

Every command below was checked to exist in the CLI source: `mayank` routing in `src/pcim/front.py` (`ALTER` set `:67-68`, `COMMANDS`, `_main` `:1038-1100`; `research` forwards to `alter.main`, `:1092-1100`), `alter research` subcommands in `src/pcim/alter.py:1220-1480`, `ci audit` in `src/pcim/terminal.py:751`, and kernel solvers in `src/pcim/kernel/solvers.py`. **I did not run any of them** (no execution was permitted in this task); the owner should rehearse the exact wording once, offline, before showing it.

**Prepare before the meeting (not part of the 5 minutes):**
- A throwaway home (`PCIM_HOME=/tmp/demo-home`), `alter setup` done, a small folder of 5-10 public documents on one claim (a one-sided set will lead the output; say so).
- The completed receipt from the repository's live run, `experiments/demo/receipt-2026-12-15-haiku-4e0401f24fa1.md`, open in a pager. The live test takes 4.5 to 5.5 minutes on 258 notes (`experiments/demo/README.md`), so it cannot be run in the room.
- State at the start: alpha, no users, made on a corporate legal dispute with real court and company documents, not on investment filings.

| Time | Step | Command | What it shows | Cost |
|---|---|---|---|---|
| 0:00-0:30 | Frame | none | One sentence of positioning (section 3) and the disclaimer | none |
| 0:30-1:15 | Local calculation with a second check, no model | `mayank --local "what is 10000 dollars worth after investing at 6 % compounded monthly for 5 years"` | The kernel's finance solver computes and re-checks; labelled computed, no model (wording matters: only some phrasings are recognised, `experiments/mayank_kernel/RESULTS.md`). Rehearse until it recognises the sentence | none |
| 1:15-2:00 | Ingest documents; show consent gate | `mayank research add ~/demo-docs` then `mayank research watches` | Notes added with provenance; the output says "They stay on this computer" until `allow`; nothing has gone to a model | none |
| 2:00-3:15 | The receipt (pre-run, committed) | `less experiments/demo/receipt-2026-12-15-haiku-4e0401f24fa1.md` | Sections: "What was read", "What left this computer", "What it rests on" (nine assumptions, six graded "no" by the model), strong threats with verbatim quotes. Point at the `[source]` vs `[model]` labels. Say plainly: 151 standing threats, too many to read; the value is in the strong ones and the unchecked assumptions | none (recorded run cost $0.1998) |
| 3:15-4:00 | The record of what left | `ci audit` (and `ci audit --json` if asked) | Hash-chain verified, egress decision logged; say the record is verifiable, not that it proves everything | none |
| 4:00-4:40 | Watch and quiet check | `mayank research watch "claim..."` then `mayank research check` | The watch is stored; `check` reports 0 new items unless a document is added. Optional if a provider is allowed; otherwise skip and say why | optional, cents |
| 4:40-5:00 | Close with limits | none | Metrics: noise vs "plain" reduced in 14 synthetic scenarios; not better than one good prompt on one-off tests; no finance result yet; ask for the design-partner conversation | none |

Optional live step if time and consent permit (not in the base 5 minutes): `mayank research test "claim" --receipt out.md --provider local --model llama3.1` to show the local-model path; its quality on this kind of text is unmeasured, so show it only as a deployment fact.

Do not show: the `mayank` visual field as evidence of research quality; the older STRATEGY.md deck; any number from the simulation studies.

### 5.1 What the demo needs that does not exist yet

1. A **filing-shaped evidence pack** (public filings and a claim from a real or realistic investment memo). The existing pack is a legal dispute because the filing host refused automated downloads (`experiments/demo/README.md`).
2. **Numeric tie-out**: extract a figure from a filing and compare it with the claim, using the existing solver check for derived quantities.
3. A **claim-level verdict view** (supported, contradicted, not found) with the quote beside it, rather than a 151-item list.
4. A **faster path** (scoped test over one section) so it can run live in under a minute.
5. A **precision measurement** on financial documents.
6. A short **read-me for the receipt** aimed at a reviewer or compliance reader.
7. Confirmation that `check` with no new notes behaves as described; I did not execute it.
8. Table-aware PDF ingestion and passages beyond the first 120.
9. A one-page **data-path statement** (what leaves, to whom, under which account), assembled from `docs/SECURITY_WHAT_LEAVES.md`, for a security reviewer.

---

## 6. Recommended next steps (ordered)

1. Obtain `25_investment.md` and `27_competition.md`; revise 2.1-2.2 against them.
2. Build the minimal filing-shaped pack and the seeded-defect set; pre-register it (2.0 not-implemented items 1, 3, 5).
3. Run it with the existing pipeline on a cheap model and report plainly, including a negative result.
4. Only then approach a design partner; use section 4.
5. Retire or relabel `docs/STRATEGY.md` as a historical document so external text does not inherit its simulation-based and consumer-market claims.
