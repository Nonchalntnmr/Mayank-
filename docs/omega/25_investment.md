# 25. Verified investment research: workflow design (phase 1)

Status: design only, buildable in about 90 minutes. Base: omega/integrate = origin/main 10b6d73. Everything marked "exists" cites file:line read in this pass; everything marked "proposal" is new. `docs/omega/02_intent.md` and `13_thirdeye.md` do not exist yet (only `OMEGA_COORDINATION.md` is in `docs/omega/`), so this design leans on the code, not those documents.

The wedge in one line: a folder of the user's own documents and one ambiguous question go in; a memo comes out in which every claim is tagged computed, sourced, model-inference or unsupported, every number traces to a document and line, every calculation was done by code, and the buy/sell judgment is left to the person. The product refuses to say "buy".

## 1. Inventory: what exists to build on

| Piece | Where | What it gives the workflow | Gap |
|---|---|---|---|
| Folder to records | `alter.research_add` (src/pcim/alter.py:945-996), `_note_files` (alter.py:~910-943) | Walks a folder (.md .markdown .txt .pdf), dedups by sha256 (alter.py:967-970), records consent to store (alter.py:953-956), audit entry (alter.py:993) | Splits by blank line only; provenance is `{title, paragraph}` (engine.py:260-273). **No line numbers, no pages, no tables.** Not enough for "document, line" provenance. |
| Memory ingest | `PersonalCI.ingest_text` (engine.py:260-273) | Stores paragraphs as UNTRUSTED items, never standing preferences | same |
| PDF text | `pdftext.read/page_texts/passages` (pdftext.py:129-177) | Page-separated text, reference list cut, DOIs | Page granularity only; optional dependency (`available()`, pdftext.py:42) |
| Receipt | `receipt.build/markdown/write` (receipt.py:64-240), kinds source / model / assumption / computed / external (receipt.py:4-12), `_git_sha`, `_clean` (receipt.py:30-43), audit-chain verify (receipt.py:121) | The proven receipt pattern, no model call, quotes verbatim with file sha256 (receipt.py:83-86) | Built from an `invalidate` report only; no `calculation`, no `contradiction`, no cost per stage. Reuse the pattern and helpers, not the function. |
| Hypothesis stress test | `invalidate.run` (invalidate.py:353), `mayank.invalidate` (mayank.py:1066-1096), prompts fence notes as data (invalidate.py:85, 174, 251) | Decompose assumptions, find notes that threaten a claim, verify each threat. `Ask = Callable[[str,str], tuple[str,float\|None]]` (invalidate.py:52) | Works on memory records, not spans of a folder. Usable as the "challenge" stage on the ingested folder (section 4, stage 7). |
| Governed model access | `mayank._governed` (mayank.py:1343-1374) | Egress filter by vendor, credential tripwire, `assert_safe_payload`, returns `ask` and cost | Only releases memory records, so the folder must be ingested for a live model to see it (section 7). |
| Adversarial challenge | `challenge.challenge/resolve/metrics` (challenge.py:99-170) | Logged, resolvable challenges, Brier calibration of the model's `p_claim_holds` after 10 resolved (challenge.py:35) | It is one routed model call; it does not know about evidence spans. |
| Claim check against records | `horizon.verify.split_claims`, `match`, `uncertainty`, states `pending/sourced/unsupported/agreed/disputed/contested/computed` (horizon/verify.py:28-179) | Sentence splitting (verify.py:42), claim to record support by embedder band or two shared words (verify.py:78-113), second-model dispute parsing (verify.py:132) | "Sourced" here means "close in meaning" (verify.py:159-165: "Close is not the same as saying it"). Too weak for the investment tag. Reuse `split_claims`, and `match` only as a hint. |
| Solvers | `kernel/solvers.py`: `Solution` (solvers.py:20-27), `safe_eval(expr, exact=True)` fraction route (solvers.py:87-117), `finance` (compound, loan, NPV, Sharpe; solvers.py:213-254), `stats` (solvers.py:257-273), `check` second route (solvers.py:474+), `numbers_said` (solvers.py:587) | An AST-restricted evaluator with an independent exact-fraction route. This is how "computed by code" is made trustworthy. | Solvers parse English questions; the investment metrics need structured inputs. Reuse `safe_eval` (both routes) and `fmt`; do not reuse the text parsers. |
| Calendar | `solvers.calendar` (solvers.py:406), `dates_in` (solvers.py:378) | Period arithmetic | marginal |
| Watches, papers, retractions | `watch.py` (126 lines), `papers.py` (OpenAlex, network), `retractions.py` (Crossref, network, `extract_dois` retractions.py:46) | Standing watch pattern, `watch/1` state | `papers.py` and `retractions.py` are **network and academic**: not permitted sources for this workflow. Not used. Watches are the later "context saved" follow-up (section 10). |
| Claim and evidence ledger | `exchange.ClaimLedger.add` (exchange.py:140-156), `claim_status` (exchange.py:89) | Per-project claims with `evidence_refs`, assessments, resolution | Needs a workspace project. Optional; see section 10. |
| Clarification rule | `intent.should_clarify(probs, utilities, cost)` (intent.py:77-79), VOI doc (intent.py:12-23) | The exact value-of-information rule | "Where interpretations and utilities come from is not built yet" (intent.py:21-23). The memo builds them by recomputation (section 4, stage 2). |
| Digest | `mayank.digest` (mayank.py:1512+), `research digest` | What the watches did since last time; stored-state only | Not a memo. Reused only to surface "a saved memo's inputs changed". |
| CLI | `front.py` command sets (front.py:63-71), dispatch table (front.py:1102), `research` word routing (front.py:1109-1111); `alter research` subcommands (alter.py:31-40; `_research` alter.py:1280) | Where a command is registered | No `memo` word exists (grep: none). |
| Test double | `adapters/mock.py` (provider "mock"), scripted adapters via `ci.set_adapter` (engine.py:282; used in tests/test_research_receipt.py:30-60), scripted `Ask` (tests/test_invalidate.py:25-59) | Offline tests with a governed path | none |
| Live market data connector | none | | By rule: no live data. The design needs none. |

No existing feature produces a memo, extracts numbers with line provenance, or tags claims by how they were established. That is the new work.

## 2. Principles (each is enforced by code, not by a prompt)

1. A number enters the memo only through a `Fact` that has `(file, line, quote)`, and the code has checked the value literally appears in the quote.
2. A derived number enters only through a `Calc` made by `invest/calc.py`, from `Fact`s, by a formula in a registry, with a second independent route that must agree.
3. A model never produces a number that is displayed as a result. A model may propose where a number is (a quote and a line), and the code verifies it.
4. A claim's tag is assigned by `audit.py`, not by the model. The model may suggest a tag; the auditor overrides it.
5. The memo has no buy, sell, hold or price target. Section 11 of the receipt lists the decisions left for the person. (No trading, no personalised advice.)
6. Fixtures are synthetic and labelled fictional. The repository never carries real company figures.

## 3. Data structures (proposal, `src/pcim/invest/types.py`, plain dataclasses with `to_dict`)

```
Span      file:str, sha256:str, line_start:int, line_end:int, page:int|None, quote:str      # quote is verbatim text of those lines
Fact      id:"f01", entity:str, metric:str, period:str, value:Decimal, unit:str,
          scale:str, span:Span, extracted_by:"rule"|"model-verified", source_class:str
Calc      id:"c01", entity:str, metric:str, period:str, formula:str, inputs:[fact/calc ids],
          value:Decimal, unit:str, route_a:Decimal, route_b:Decimal, agree:bool
Assumption id:"a01", slot:"horizon"|"metric_basis"|"peer"|"period"|..., value:str, why:str,
          source:"user"|"default"|"asked", changes_outcome:bool
Question  slot, text, options:[str], voi:float            # at most 2 are ever asked
PlanItem  id, need:"metric"|"fact"|"contradiction-scan"|"hypothesis", metric, entity, status:"met"|"missing"
Hypothesis id:"h-bull-1", side:"bull"|"bear", text, premises:[fact/calc ids], by:"rule"|"model"
Contradiction id:"x01", kind:"value"|"restatement"|"direction"|"text", a:Span, b:Span, a_fact, b_fact,
          detail:str, resolved:bool=False                # never auto-resolved; recorded
Claim     id:"k01", text:str, tag:"computed"|"sourced"|"model-inference"|"unsupported",
          refs:[fact/calc/claim ids], why_tag:str, flags:[str]
Memo      question, assumptions, plan, facts, calcs, hypotheses, contradictions, claims, human_decisions, limits
RunRecord stage records: name, deterministic:bool, model_calls:int, cost_usd:float, started, finished, outcome
```

`value` is `decimal.Decimal`, parsed from the quote text, never from a float. `source_class` is one of `filing`, `transcript`, `analyst_note`, `user_note`, `price_note`, set from the filename prefix or a front-matter line, so the memo can show how strong each source type is and prefers filing over transcript over note when facts conflict (it still records the conflict).

## 4. The workflow, stage by stage

Stage tags: D = deterministic code, M = model-produced (test double offline, live when authorised), D+M = model proposes, code verifies.

### Stage 1. Ingest and question parse (D)
`invest/docs.py::load_folder(path) -> list[Doc]`. Reads `.md .txt .csv` as UTF-8 with a line table (1-based; the quote is the stripped line), PDF through `pdftext.page_texts` (pdftext.py:129) giving `page` plus the line within the page. Size caps copied from `alter.py` constants (NOTE_MAX_BYTES, PDF_MAX_BYTES; alter.py:~909-940). Symlinks not followed, like `_note_files`. Each file gets a sha256 (same as alter.py:967). Unreadable or scanned PDFs are counted by reason and listed under limits, never guessed at (alter.py:975-980 behaviour).
`invest/clarify.py::parse_question(text) -> QuestionIR` extracts, by regex and a small lexicon: entities (names matched against the folder's entity header lines, see 5.1), comparison form ("better buy than"), time phrases ("last quarter", "after"), and the slots that are unfilled.

### Stage 2. Resolve only the consequential uncertainty (D, optionally M)
Slots: `peer` (which comparator), `period` (which quarter is "the last"), `horizon` (months over which "better" is judged), `metric_basis` (what "better buy" weighs: valuation, growth, quality, or a mix).
- `period`: resolved from the data (latest quarter present for both entities). If they differ, that is a Question.
- `peer`: taken from the question; if absent and the folder holds exactly two entities, inferred and recorded; more than two is a Question.
- `horizon` and `metric_basis` have default sets (`horizon` in {6, 12, 36} months; `metric_basis` in {valuation-led, growth-led, quality-led}).

The rule that makes this "ask only what changes the outcome": for every candidate interpretation, `invest/scoring.py` recomputes the comparison (section 4, stage 5) and records which company leads. Build `utilities[a][s] = 1 if the action "favour company a" leads under interpretation s else 0`, with `probs` from a stated prior (uniform unless the user's saved context says otherwise), then call `intent.should_clarify(probs, utilities, cost)` (intent.py:77) per slot. `cost` is a constant (0.15) that the user can change in config. VOI is zero when one company leads under every interpretation, so no question is asked, and the memo says "the ordering did not depend on this choice" (computed, with the table of interpretations as evidence). At most two questions, asked in descending VOI. Non-interactive mode (`--yes`, no tty, tests) takes the highest-probability option for every slot and records `source: default` plus `changes_outcome`. If an outcome-changing slot was defaulted, the memo front page says so in the first lines.
Optional M: a model may phrase a question or propose extra interpretations; it never decides to ask (D decides), and never sets probabilities.

### Stage 3. Structured plan (D template, optional M additions)
`invest/plan.py::make_plan(question_ir, assumptions) -> Plan`. Template for a two-company comparison: required metrics per entity for the chosen period (revenue, revenue growth yoy and qoq, gross margin, operating margin, free cash flow, net debt, shares, price from a price note, plus derived valuation multiples), a contradiction scan, bull and bear hypotheses per entity, the challenge pass, memo, receipt. Each `PlanItem` is later marked `met` or `missing` by the extractor. A missing item is shown in the memo; it is never filled in. Optional M: a model may append plan items (for example "check guidance wording"); each must name a metric from the registry or be marked `text-only`. The plan is saved in the receipt.

### Stage 4. Evidence from permitted sources only (D, D+M)
Permitted: files in the folder named on the command line. Nothing else: the module imports no HTTP client and `tests/test_invest_offline.py` asserts that (section 9). `papers.py` and `retractions.py` are not called.
`invest/extract.py`:
1. Rule extractor (D). Recognises (a) key-value lines `Revenue: $412.6 million (Q3 FY2031)`, (b) markdown or CSV table rows with a header carrying the period and unit, (c) a front-matter block `entity:`, `period:`, `units:`, `class:`. Scale words (thousand, million, billion, %) are normalised to a `Decimal` plus `scale`. A line that gives a number with no unit or period is kept as an "orphan number" and listed, not used.
2. Model proposer (D+M). For prose the rules miss, the model gets the document text with line numbers inside a data fence (the pattern of invalidate.py:174, 251) and returns JSON `{metric, entity, period, value_text, line, quote}`. The verifier accepts a proposal only if `quote` equals the text of line `line` (after whitespace normalisation), and `value_text` appears literally inside that quote, and the metric is in the registry. Rejected proposals are counted (`rejected_by_verifier`) in the receipt, which is the visible measure of model unreliability. The offline test double returns scripted proposals, including one invented value, to test rejection.
3. Dedup: identical (entity, metric, period, value) from two files is one fact with two spans (corroboration, recorded), not two facts.

### Stage 5. Calculations by code (D)
`invest/calc.py` holds a registry: `name -> (formula_string, required_metrics, unit, fn)`. Initial formulas, all arithmetic on `Fraction`/`Decimal`:
`growth_yoy = cur/prior - 1`, `growth_qoq`, `gross_margin = gp/rev`, `op_margin = ebit/rev`, `fcf = cfo - capex`, `fcf_margin`, `net_debt = debt - cash`, `market_cap = price*shares`, `ev = market_cap + net_debt`, `ev_sales`, `ev_ebit_ttm` (needs four quarters, else missing), `pe_ttm`, `net_debt_to_ebitda`, `cagr(n)`. Each calculation:
- route A: Decimal evaluation of the formula;
- route B: `kernel.solvers.safe_eval(expr, exact=True)` (solvers.py:87-117) on the same expression with the input values substituted as literals, compared with tolerance 1e-9 relative. The same "second independent route" design as `solvers.check` (solvers.py:474). A disagreement marks `agree=False`; the calc is shown with a warning and no claim may rest on it.
- division by zero, mixed units or periods, or a missing input gives a `missing` entry, never a number.
No model is called. The scoring step (`scoring.py`) is also pure code: per-metric lead per entity, and a weighted summary under each `metric_basis`/`horizon` interpretation, with the weights printed in the memo as assumptions, not as findings.

### Stage 6. Competing hypotheses (D baseline, M enrichment)
`invest/hypotheses.py`. Baseline (D): for each entity and each metric with a polarity table (`higher_is_better`: margins, growth, fcf; `lower_is_better`: ev multiples, leverage) the comparison facts yield bull points for the leader and bear points for the laggard, each with `premises` pointing at calcs. With a model (M), the model is asked for a bull case and a bear case for the question, as JSON with `premises` ids. The code drops any point whose premises are not real ids, and re-tags points whose premises are all computed or sourced as supported, and anything else as `model-inference`. The bear case is required even when every number favours one side (the memo is not allowed to omit it: if the model returns none, the baseline bear stands).

### Stage 7. Challenge of unsupported conclusions (D + M)
- D: `audit.py` (stage 9) already flags unsupported sentences.
- M, optional and offline-testable: each candidate conclusion in the memo's summary is passed through `invalidate.run(hypothesis, notes, ask, embed)` (invalidate.py:353) over the folder's spans, using the existing prompts, so threats come back with their note ids; these are mapped back to `(file, line)` through the same id-to-span table the loader builds. Each live threat becomes a recorded `Contradiction(kind="text")` or a bear point. The conclusion's tag is not upgraded by the challenge; surviving a challenge is not evidence.
- The `challenge.py` log (challenge.py:99) is used for the headline conclusion when the user is set up (`ci` present): the open challenge id goes into the receipt, so a later `mayank challenge --resolve` calibrates the model that was used (challenge.py:114-170). In offline tests `ci` may be absent; this step is then skipped and said so.

### Stage 8. Contradictory evidence, recorded (D, plus stage 7 text threats)
`invest/contradict.py` scans facts keyed on `(entity, metric, period)`:
- `value`: two facts with different values beyond a tolerance (1 rounding unit of the stated precision);
- `restatement`: a later-dated source restating a prior period (detected from `restated` or `revised` in the quote, or from a higher `source_class` rank with a different value);
- `direction`: a transcript phrase ("margins expanded") against a calculation that shows contraction (small lexicon of direction words, both signs checked against the calc);
- guidance vs outcome: a stated forecast range (`guidance:` line) that the later actual falls outside.
Every contradiction records both spans verbatim, and `resolved=False`. The code never picks a winner. The memo has a section "Evidence that disagrees", and any claim resting on a contradicted fact is tagged with a `contested` flag and cannot be tagged `computed` without the flag shown.

### Stage 9. Claim-level memo and the auditor (D, M writes prose)
`invest/memo.py` composes the memo from structured parts; the headline "summary" sentences may be written by a model (M) given only the fact and calc tables, but every sentence is then audited.
`invest/audit.py::tag_claims(memo_text, facts, calcs, hypotheses, contradictions)`:
1. Split sentences with `horizon.verify.split_claims` (verify.py:42; MAX_CLAIMS is raised or bypassed for the memo, a parameter).
2. For each claim, find every number token (reuse `solvers.nums`, solvers.py:64) and every `[f01]`, `[c02]` reference. Models are told to cite ids; the auditor does not trust it.
3. Tag by rule:
   - `computed`: all numbers in the claim equal (after display rounding) the value of a cited Calc with `agree=True`, and no number is uncited;
   - `sourced`: every number or assertion is backed by cited Facts whose quote verifies (value literal in quote), or the claim is a verbatim quote of a span;
   - `model-inference`: no unbacked number, and it cites at least one computed or sourced premise, and states a judgment (words such as "suggests", "implies", "likely", or no numbers at all); the premises are listed;
   - `unsupported`: anything else, including a number that matches no fact or calc, a citation to an unknown id, or a claim citing only a model-inference. These are listed in a separate block "Not supported by your documents" and never in the summary.
4. A claim touching a `Contradiction` gets the flag `contested` regardless of tag.
5. `horizon.verify.match` (verify.py:78) is run over the spans as a hint ("the nearest passage") for unsupported claims only, so the reader can see what the closest source was. It does not change the tag.
Invariant: the memo renders from `Claim` objects; a sentence cannot be printed without a tag. A test greps the rendered memo and counts every sentence-ending line in the body for a tag prefix.

### Stage 10. Execution receipt (D)
`invest/runreceipt.py::build(run, memo) -> dict` and `markdown(r)`, format `invest-receipt/1`, modelled on `receipt.py` (kinds `source`, `model`, `assumption`, `computed`, `external`, receipt.py:4-12; the `external` kind stays and is always empty here, which is itself the statement "no outside source was read"). Sections (one per item the owner listed):
1. Objective: the question verbatim, plus `QuestionIR`.
2. Actions: ordered stage records (name, D or M, calls, outcome).
3. Evidence: files with sha256 and which facts came from each (`cited` flag as receipt.py:131); counts of accepted, rejected-by-verifier, orphan numbers.
4. Checks: calc route agreement (n of n), claim tag counts, contradictions found, offline assertion (no network used), audit chain verified (receipt.py:121 pattern).
5. Cost: `cost_usd` by stage and total, model, provider, test_double (proposed name) flag (mayank.py:1092 rule), token counts if available.
6. Uncertainties: defaulted assumptions that changed the outcome, missing plan items, contested claims, unsupported claims count.
7. Limits: fixed text plus computed: only the user's documents; no live prices; period coverage; extraction limited to the registry; not investment advice; PDFs left out and why.
8. Decisions left for the person (section 6).
`write()` produces `memo.md`, `memo.json`, `receipt.md`, `receipt.json` under the output folder (default `<folder>/.mayank-memo/<run-id>/`, never inside the user's documents folder itself unless `--out` says so; the folder is not rescanned because files under `.mayank-memo/` are skipped).

### Stage 11. Decisions left for human judgment (D)
A fixed list, filled with specifics: (a) which defaulted assumption to override, with the alternative's computed ordering; (b) each unresolved contradiction and what would settle it (a named document the folder lacks); (c) the weight between valuation and growth/quality, shown as the interpretation table; (d) whether the missing items (the plan items marked `missing`) matter; (e) position sizing, timing, risk tolerance and whether to transact: explicitly out of scope and never computed. No row gives a recommendation.

### Stage 12. Context saved for future research (D)
`invest/context.py::save(ci, uid, memo)`:
- policy state `invest_research` (via `ci.store.update_policy_state`, the way alter.py:992 does for notes): per entity, the latest memo id, folder file hashes, the confirmed assumptions (horizon, metric basis, peer) and the user's answers, so a later run reuses them as priors and asks fewer questions (this is what feeds `probs` in stage 2).
- facts with provenance are remembered as `kind="fact"`, `source="invest"`, UNTRUSTED trust (as ingest_text does, engine.py:269-272), with `provenance={file, line, sha256, fact_id}` and a short tag. Only verified facts and agreeing calcs are saved; unsupported claims and model inferences are not saved as facts.
- an audit entry `invest.memo` with counts (as `mayank.invalidate` does, mayank.py:1083-1086).
- optional `--claims`: each headline claim into `exchange.ClaimLedger.add` (exchange.py:140) with `evidence_refs` = the fact ids, when the folder is inside a project.
- Follow-up trigger: next run on the same folder reports which file hashes changed, and which facts are new, changed, or gone (computed diff), so a quarter's update does not restart from nothing.

## 5. Fixtures (synthetic, labelled fictional)

`tests/fixtures/invest/fictional_pair/` (written in phase 2, every file begins with `FICTIONAL COMPANY: synthetic data for tests. Not real.`):
- `nwq_q3_filing_excerpt.md`: "Northwind Quillworks" (fictional), Q3 and Q2 and Q3 prior-year revenue, gross profit, operating income, cash flow, debt, cash, shares.
- `bmd_q3_filing_excerpt.md`: "Brightmere Dynamics" (fictional), same metrics.
- `nwq_q3_call_transcript.md`: management prose claiming margin expansion that the calc will show is a contraction (the `direction` contradiction), a guidance range that the actual misses, and a restated Q2 figure that disagrees with the filing (the `restatement` contradiction).
- `analyst_note.md`: a user note with an unsupported claim ("market share is rising") and a number with no source.
- `prices.md`: user-supplied share prices dated, labelled "supplied by the user; not live".
- `orphans.csv`: a table with one number lacking a period (orphan).
5.1 Entity header: each filing begins with `entity:`, `period:`, `units:`, `class:` front matter, so extraction does not depend on a model.
Numbers are invented and round enough to hand-verify; the expected values are recorded in the test file as literals computed by hand, never imported from the code under test.

## 6. Deterministic vs model-produced

| Deterministic (no model, ever) | Model-produced (test double offline) |
|---|---|
| folder load, line table, sha256 | optional extra extraction proposals (verified by code) |
| question slot parse, VOI, defaults, assumptions | optional wording of a clarifying question; extra interpretations |
| plan template and missing-item status | optional added plan items |
| every number and calc, both routes | bull and bear text; premises ids (validated) |
| scoring across interpretations | memo summary prose (audited sentence by sentence) |
| contradiction scan (value, restatement, direction, guidance) | text-level threats from `invalidate.run` |
| claim tagging (`audit.py`) | the `p_claim_holds` estimate in `challenge`, labelled as the model's |
| receipt, cost accounting, context save | none |

Run with `--no-model`: the whole chain except M columns runs; the memo is shorter (table-led, baseline hypotheses) and says so. This is the default in tests that do not need the double.

## 7. How a live model is used when authorised

- Provider selection follows existing code: `--provider P --model M` defaults as `alter._research_model` (alter.py:1256), and the notes-egress consent `alter research allow PROVIDER` (alter.py:1307-1313) must exist, or the run stays in `--no-model` with a one-line hint (`ALLOW_HINT`, alter.py:1245).
- Folder documents reach a live model only as memory records governed by `mayank._governed` (mayank.py:1343-1374): `research_add` ingests the folder first (`--keep`, as `research scan --keep` does, alter.py:1115), the egress filter and credential tripwire decide which records go, and `assert_safe_payload` checks every prompt. The pipeline sends a span to a model only if its file appears in the allowed `origin` set of `_governed`'s notes; withheld files are listed in the receipt (`withheld`, as receipt.py:107).
- All prompts: document text inside a fenced data block, an instruction line that text inside is data, JSON-only replies, parse failures degrade to the deterministic result and are counted (the pattern of `parse_check`, verify.py:132-156).
- The tagging, calculation, contradiction and receipt code never has a live path. A live model changes prose and proposals only. A test asserts that swapping the double for another double with different prose leaves facts, calcs, contradictions and claim tags of the numeric claims identical.
- Cost: `ask` returns `(text, cost)` (mayank.py:1364); `RunRecord` sums by stage; `--max-cost USD` stops model stages when exceeded and the receipt says so.
- Paid calls are never made by tests or by this design pass.

## 8. CLI entry (proposal)

New top-level word `mayank memo`, because "research" is already a command group (front.py:63-71) whose subcommand list is the `RESEARCH` set (front.py:71), and `research "quoted words"` already means hypothesis test (front.py:1109-1111). `mayank memo` does not collide with anything.

```
mayank memo FOLDER "question" [--peer NAME] [--horizon MONTHS] [--basis valuation|growth|quality]
            [--yes] [--no-model] [--provider P] [--model M] [--max-cost USD]
            [--out DIR] [--json] [--keep] [--no-save]
```
Exit codes reuse front.py: 0 done (OK), 3 NEEDS_YOU when a consequential question is open in non-interactive mode without `--yes`, 2 usage, 4 not set up when a live model or save is requested without an identity (an offline `--no-model --no-save` run needs no identity at all, so tests run without `alter setup`).
`--json` prints `{schema:"mayank/1", memo, receipt_path}` in the shape front.py's `Out` emits.
Output: a one-screen summary (the assumptions made, the number of claims by tag, contradictions, what is left to the person) and the paths to `memo.md` and `receipt.md`.

## 9. Modules and exact file ownership

New package `src/pcim/invest/` (all new, all owned by Agent 25 in phase 2):

| File | Contents | Est. |
|---|---|---|
| `src/pcim/invest/__init__.py` | version string, public `run_memo` | 5 min |
| `src/pcim/invest/types.py` | dataclasses of section 3 | 10 |
| `src/pcim/invest/docs.py` | `load_folder`, line table, PDF page lines | 10 |
| `src/pcim/invest/extract.py` | rule extractor, model proposal verifier | 15 |
| `src/pcim/invest/calc.py` | registry, two routes | 10 |
| `src/pcim/invest/scoring.py` | interpretations, lead per metric | 5 |
| `src/pcim/invest/clarify.py` | parse, slots, VOI via `intent.should_clarify` | 10 |
| src/pcim/invest/plan.py (proposed name) | template | 5 |
| src/pcim/invest/hypotheses.py (proposed name) | baseline and model merge | 8 |
| `src/pcim/invest/contradict.py` | scans | 8 |
| `src/pcim/invest/audit.py` | claim tags | 12 |
| `src/pcim/invest/memo.py` | compose and render | 8 |
| `src/pcim/invest/runreceipt.py` | receipt build, markdown, write | 8 |
| `src/pcim/invest/context.py` | save, diff | 6 |
| `src/pcim/invest/run.py` | orchestrator, `Ask` protocol, budget, stage records | 8 |
| `src/pcim/invest/cli.py` | `cmd_memo` | 6 |
| `tests/fixtures/invest/fictional_pair/*` | section 5 fixtures | 8 |
| `tests/test_invest_*.py` (extract, calc, clarify, contradict, audit, memo, receipt, offline, cli) | section 10 | 30, overlapping with the build |

Total is above 90 minutes if built serially; the cut line, in order: (1) types, docs, extract(rule only), calc, audit, memo, run, cli with `--no-model`; (2) contradict, runreceipt, clarify; (3) hypotheses model merge, model proposer, context save, invalidate-based challenge. Stage (1) plus the two highest-value tests fits in about 60 minutes.

Minimal hooks in existing files (the only edits outside the new package; each is a few lines):
1. `src/pcim/front.py:68-69`: add `"memo"` to the `FRONT` set.
2. `src/pcim/front.py:1102-1103`: add `"memo": cmd_memo` to `table`, with `cmd_memo` a three-line wrapper that imports `pcim.invest.cli.main` lazily (as `cmd_request` does for heavy imports), so `mayank --help` startup cost is unchanged.
3. `src/pcim/front.py` help text (the help block near `HELP`/`SESSION_HELP`, front.py:831 for the session) one line; and `tests/test_discover.py:251` style checks only if a discover finding mentions `memo` (it does not in phase 2).
4. Nothing in `receipt.py`, `challenge.py`, `invalidate.py`, `solvers.py`, `verify.py`, `alter.py`, `engine.py`: they are imported, not edited. Every function the new code needs from them is already public (`safe_eval`, `nums`, `split_claims`, `should_clarify`, `run`, `_governed`).
If an import turns out to need a private helper (`receipt._git_sha`, `_clean`), copy the three lines into `invest/runreceipt.py` rather than edit `receipt.py`, so merge conflicts with other agents' branches are impossible.

## 10. Acceptance tests (all offline; no network, no paid model, temp PCIM_HOME where an identity is used)

Environment: `PCIM_EMBEDDER=hashing-512`, scripted double of the style at tests/test_research_receipt.py:30-60 and tests/test_invalidate.py:25-59.

`tests/test_invest_extract.py`
- every Fact has a Span whose `quote` equals line `line_start..line_end` of the file as re-read in the test, and `value` literal occurs in `quote`;
- scale and sign parsing ("$412.6 million", "(3.2)%", "1,240") equals hand-computed Decimals;
- an orphan number is listed and never becomes a Fact;
- model proposal with an invented value or a wrong line is rejected and counted; a correct one is accepted as `model-verified`.

`tests/test_invest_calc.py`
- each registry formula equals a hand-computed literal on the fixture facts;
- route A and route B agree on all; a forced disagreement (monkeypatching route B) sets `agree=False` and removes the calc from citeable set;
- zero divisor, mixed period or missing input returns `missing`, not a number;
- a Calc exposes the input ids and every input resolves to a Fact with a span.

`tests/test_invest_clarify.py`
- the fixture where one company leads on every interpretation: zero questions, memo states order independence;
- a variant fixture (edited numbers) where `metric_basis` flips the leader: exactly one question about `metric_basis`, none about `horizon`, VOI above the cost;
- at most two questions; `--yes` records defaults with `changes_outcome` true and the memo puts that first;
- non-interactive without `--yes` and with an open question exits 3.

`tests/test_invest_contradict.py`
- the three planted contradictions (restated Q2, margin direction, guidance miss) are found with both spans; nothing is auto-resolved; a clean fixture yields none.

`tests/test_invest_audit.py`
- a claim with a calc's value and `[c03]` is `computed`; with only a fact quote, `sourced`; a judgment citing a computed premise, `model-inference`; a sentence with a number that matches nothing, a citation to an unknown id, and the analyst note's "market share is rising", all `unsupported`;
- a model that labels its own sentence `computed` without a matching calc is overridden;
- a claim on a contradicted fact carries `contested`;
- the rendered memo has a tag on every claim line.

`tests/test_invest_memo.py` (end to end, `--no-model`, then with the double)
- `memo.md`, `memo.json`, `receipt.md`, `receipt.json` exist; summary has no occurrence of buy, sell, hold or target (regex), and has the human-decisions section;
- changing only the double's prose leaves every numeric claim's tag and every calc identical (principle 3);
- the receipt lists objective, actions, evidence with file sha256, checks, cost (0.0 for the double, test_double (proposed name) true), uncertainties, limits.

`tests/test_invest_receipt.py`
- audit chain verified true; tamper with one memory item's file hash and the diff reports it; cost equals the sum of the stage costs.

`tests/test_invest_offline.py`
- run under a socket guard (monkeypatch `socket.socket.connect` to raise) and assert `import pcim.invest.*` does not import `urllib.request` into the call path beyond what the package already imports at top-level (`papers.py`/`retractions.py` are not imported by `pcim.invest`: check `sys.modules` diff); the whole chain passes with the guard.

`tests/test_invest_context.py`
- after a run, a second run on the same folder reuses the saved assumptions (fewer questions), reports unchanged hashes, and after editing one file reports exactly that file and the changed facts; saved facts carry provenance, and no unsupported claim is saved.

`tests/test_invest_cli.py`
- `mayank memo FOLDER "q" --no-model --no-save --yes --out DIR` returns 0 with no identity present; `--json` parses; missing folder returns 2; the word `memo` is in `front.COMMANDS` and `mayank "memo something"` still routes to a request.

Existing suites that must stay green: `tests/test_research_receipt.py`, `test_invalidate.py`, `test_mayank_front.py`, `test_discover.py` (no existing file edited except the three-line `front.py` hook).

## 11. Risks and limits (stated, not hidden)

- Extraction from free-form filings is the weak point: the rule extractor handles the structured shapes of section 4 only; prose-only numbers rely on the model proposer, which is verified but can miss. The receipt's `rejected_by_verifier` and `orphans` counts make this visible; recall is not claimed.
- The VOI prior and cost are stated constants, not learned (consistent with intent.py:21-23: that part "is not built yet"). They are printed.
- "Direction" contradiction uses a small word lexicon; it will miss subtler language. It is labelled heuristic.
- Scoring weights per `metric_basis` are conventions chosen by the builder and shown as assumptions; they are not claims about what a good investment is.
- The memo is not investment advice and never contains a price target; fixtures are fictional; no figure in this document or in the repository is real market data.
- Hooks in `front.py` may conflict with the coordinator's branch (`feat/mayank-followups` also touches the front door); keep the hook to the three lines named so rebasing is mechanical.
