# 27. Competition: AI for investment research, and assistants that cite or verify

Agent 27, competitive intelligence. All external facts accessed 2026-12-17 through web search and a few page fetches. Most search results were summaries of pages, not the pages themselves, so each external fact is marked with how it was obtained. Pricing is labelled "public list price as of 2026-12-17" or "not public". No paid model API was called. I did not read docs/omega/01, 13 or 25 (only OMEGA_COORDINATION.md existed when I wrote this).

## 1. What MAYANK actually implements (from the repo, not the docs' framing)

Read: README.md, docs/STRATEGY.md, experiments/confidently_wrong_v2/ANALYSIS.md, src/pcim/kernel/ (agents.py, cw.py, grounding.py, solvers.py), src/pcim/retractions.py, src/pcim/thirdeye.py.

Implemented and evidenced:
- **Status ladder that keeps agreement apart from evidence.** `kernel/cw.py` and `kernel/runtime.py` label answers verified, corroborated (a second model agrees, "weaker than verified"), tested, checked, grounded, or disputed. `TRUSTED` includes corroborated, so "vouches for" is wider than "verified".
- **Computation before language.** `kernel/solvers.py` computes what code can compute (compound interest, arithmetic, code points, time zones, etc.).
- **Quotation grounding over a person's own files.** `kernel/grounding.py`: BM25 over a local folder, model must quote, a program checks each quote is in the named file, and numbers in the answer must appear in the quotes. The file itself says this is weaker than verified (no check the quote means what the answer says).
- **Retraction check.** `retractions.py`: DOIs against Crossref, no model.
- **Local-first consent and audit.** Per-provider consent, disclosure log, hash-chained audit, router that avoids unauthorized vendors.
- **A pre-registered study.** `experiments/confidently_wrong_v2/ANALYSIS.md`: 240 tasks, 4 arms. Corrected grades: MAYANK 0 of 240 confidently wrong (upper bound 1.6%); Haiku 16; Sonnet alone 1. MAYANK is not shown safer than Sonnet alone, cost 36% more, took over 3x the median time, flagged 129 of 240 answers, and 60 of its 104 disputes were two right answers its comparator could not match. The task set was time zones, letter counts, code points, primes and similar. None of it is finance.

Not implemented (verified by grep and directory listing):
- **No finance data connectors.** No EDGAR, XBRL, 10-K parser, earnings transcripts, market data, or expert-network feed anywhere under src/. The only finance code is toy compound-interest/NPV solvers and a keyword list in `kernel/agents.py`.
- **No investment-research product surface.** The README's lead product is "what could break your hypothesis" over a researcher's own notes. STRATEGY.md is about a personal-context/memory layer and its competitors are Mem0, Zep and the model vendors' memory features. It does not mention investment research or the wedge.
- **Small and local.** One person, one computer, SQLite, Python alpha; "the human pilot has not run"; no real users; no multi-user hosting, no SOC 2.
- **Claims vs code.** The headline "verified investment research" is a plan, not a shipped capability. What exists is a general verification architecture plus a non-finance study.

## 2. Competitors

Evidence grades: V = vendor's own statement; P = press or analyst report; I = independent measurement. Unless stated, pricing is "not public" (enterprise quote).

### 2.1 Investment-research incumbents and startups

**AlphaSense.** Market-intelligence search over filings, broker research, transcripts, expert calls, plus Generative Search and Deep Research; Enterprise Intelligence adds a customer's internal content. Customers: corporates, banks, funds, consultants. Pricing: not public (page shows "Contact Us"); third-party aggregators report a $18,375/yr median and $12k to $100k+ ranges (crowdsourced, unverified); a credit scheme (100 credits for Deep Research) appears in one source only. Citations: answers cite the exact source snippet (V). Accuracy claim: none I could find with a number. Sources: https://alpha-sense.com/pricing/ , https://www.costbench.com/software/financial-data-terminals/alphasense/ , https://prospeo.io/s/alphasense-pricing-reviews-pros-and-cons , https://venturebeat.com/ai/alphasense-launches-its-own-deep-research-for-the-web-and-your-enterprise-files-heres-why-it-matters (all accessed 2026-12-17; search-result summaries).

**Hebbia (Matrix).** Grid-style agent that runs a question across thousands of documents; hedge funds, PE, banks, asset managers, law firms. Pricing: not public; aggregators conflict ($3,000 to $10,000+ per seat per year, or six to seven figures at institutions), none confirmed by Hebbia. P: roughly a third of the top 50 US asset managers reported as customers. Citations: each cell links to page and paragraph (V). Security attestations listed (SOC 2 Type 2, ISO 27001, ISO 42001) (V). I found no independent accuracy benchmark; a "Hebbia Financial AI Benchmark (2026)" is referenced but I did not find results. Sources: https://sacra.com/c/hebbia/ , https://www.g2.com/products/hebbia-ai-2026-02-24/reviews , https://metronome.com/pricing-index/hebbia (2026-12-17).

**Rogo.** AI platform for investment banks, PE, corporates and asset managers; Excel and Copilot integration. P: reported $400M Series E at $3.75B (December 2026), over 100M ARR, over 500 customers including seven of the eight largest global investment banks. These figures come from secondary coverage; I did not find a primary press release. Pricing not public. Sources: https://www.unite.ai/rogo-raises-400m-series-e-at-3-75b-valuation-to-expand-financial-ai/ , https://finimize.com/content/rogo-hits-100-million-arr-as-banks-put-ai-to-work (2026-12-17). Accuracy: I found no published number.

**Bloomberg (Terminal AI).** Document Search & Analysis, AI-powered earnings call summaries shown beside the original transcript, ASKB conversational interface (beta as of February 2026 per its announcement). Library over 400 million documents. Customers: Terminal subscribers. Pricing: not public in these sources. Citations: summaries sit beside the source text so the user can check each point (V). Sources: https://professional.bloomberg.com/products/bloomberg-terminal/ai/ , https://www.bloomberg.com/company/press/bloomberg-launches-ai-powered-earnings-call-summaries (2026-12-17).

**FactSet (Mercury, Transcript Assistant, Pitch Creator, platform-wide assistant).** Conversational layer over FactSet fundamentals, estimates, transcripts, and Excel templates; developer Conversational API. Customers: banks and buy side. Pricing: not public. FactSet said queries are not used to train models (V). Material is 2023 to 2025 press; I could not confirm current feature status or pricing. A vendor-interview page titled "auditability can matter more than accuracy" exists (https://sacra.com/research/svp-technology-product-strategy-factset-auditability-over-accuracy), which is relevant to positioning but I did not read it in full. Sources: https://investor.factset.com/news-releases/news-release-details/factset-launches-factset-mercury-supercharge-junior-banker (2026-12-17).

**Fintool.** Agentic equity research over SEC filings, transcripts, presentations. Acquired by Microsoft in April 2026 (reported by several outlets; Microsoft made no formal announcement, price undisclosed; the CEO confirmed it); team moved into Office. The old fintool.com benchmark URL now 301-redirects to microsoft.com (observed 2026-12-17). Self-reported accuracy: 98% on FinanceBench (V), 90% on a Finance Agent benchmark versus 55% for a base Claude model (V, run by Fintool; not independent). Sources: https://fintool.com/press/fintool-outperforms-analysts-sec-filings , https://www.neowin.net/news/microsoft-acquires-fintool-to-supercharge-excel-with-financial-ai-agents/ (2026-12-17).

**Brightwave.** Research agent for investment teams, diligence on private and public opportunities, report and model generation; partnership with Quartr for transcripts and filings. Funding found: $6M seed (June 2024) and $15M Series A (October 2024); I found no later round. Customers cited: firms with over $120B AUM in aggregate (V, 2024). Pricing: not public. Sources: https://www.businesswire.com/news/home/20240611417446/en/Brightwave-Secures-6-Million-Seed-Round-to-Launch-AI-Powered-Financial-Research-Assistant , https://businesswire.com/news/home/20241029778071/en (2026-12-17).

### 2.2 General assistants moving into finance

**Claude (Anthropic).** Per Anthropic's own post of 2026-05-05: ten finance agent templates (pitch builder, earnings reviewer, model builder, valuation reviewer, KYC screener, etc.) as plugins for Cowork/Claude Code or as Managed Agents cookbooks; Excel, PowerPoint and Word add-ins generally available; connectors to FactSet, S&P Capital IQ, MSCI, PitchBook, Morningstar, Chronograph, LSEG, Daloopa and more, plus Moody's MCP app. Audit: full tool-call audit log in Managed Agents; human review before anything is filed. Accuracy claim: leads Vals AI's Finance Agent benchmark at 64.37% (Opus 4.7 at that date), an independent leaderboard. Customer testimonials without figures. Pricing: consumer and team plans are public elsewhere; I did not retrieve the current rate card. Source: https://www.anthropic.com/news/finance-agents (fetched 2026-12-17). Note: the MAYANK repo itself runs on Claude models, so Anthropic is both supplier and competitor.

**ChatGPT deep research (OpenAI).** Multi-step web and file research with cited reports; connectors; a personal-finance preview in May 2026 (Pro tiers, US). Pricing as reported by third parties: Plus $20/month, Pro $100 and $200/month; deep-research caps conflict across sources and I did not retrieve OpenAI's current page. Not an institutional-finance product; no licensed market-data connectors identified in what I read. Sources: https://help-lb.openai.com/en/articles/9793128-what-is-chatgpt-pro , https://9to5mac.com/2026/05/15/openai-just-released-new-personal-finance-features-for-chatgpt-customers/ (2026-12-17).

**Perplexity (Finance).** Search assistant with a finance mode over SEC filings and earnings calls; one source says 40+ live financial tools including LSEG data. Pricing: Pro $20/month, Max $200/month (July 2025 TechCrunch report); enterprise seat figures conflict ($34 to $40+), unconfirmed. Citations are inline by default. Sources: https://techcrunch.com/2025/07/02/perplexity-launches-a-200-monthly-subscription-plan/ , https://sacra.com/research/perplexity (2026-12-17).

### 2.3 Academic-evidence assistants (the "cites its claims" cluster, adjacent not core)

**Elicit** and **Consensus.** Literature search and extraction with paper-level citations, aimed at researchers and clinicians. Third-party price lists conflict (Elicit tiers from free to about $11, $39 to $49, and $89 to $229 per month; Consensus Free, Pro about $20, Deep about $65). Treat as unverified; the vendor pages are authoritative and I did not retrieve them. I found no independent accuracy evaluation. These are closer to MAYANK's hypothesis-breaking research product than to the investment wedge. Sources: https://costbench.com/compare/consensus-vs-elicit/ , https://www.activepieces.com/blog/elicit-pricing-2026-plans-costs-and-usage-limits (2026-12-17).

### 2.4 Independent evidence on accuracy

The only independent yardstick I found is Vals AI's Finance Agent benchmark. It reports base models only: Fintool, Rogo and AlphaSense are not on the leaderboard (checked https://www.vals.ai/benchmarks/fabv2, 2026-12-17). Top scores are in the mid-60s percent (v2 partial credit 65.40%; v2.1 top reported 67.85% in one summary). So no investment-research product has independently published accuracy, and the best base models get roughly two thirds on expert-written financial questions. No competitor reported a "confidently wrong" rate, which is what MAYANK measures.

## 3. Honest comparison

| Dimension | Competitors | MAYANK |
|---|---|---|
| Licensed data (filings, transcripts, estimates, expert calls, 400M docs) | Clearly superior: AlphaSense, Bloomberg, FactSet, Claude connectors | None. Local files only |
| Connectors, Excel/Office, enterprise security | Clearly superior: Hebbia, Rogo, Claude add-ins | None for finance |
| Scale, distribution, funding, customers | Rogo 500+ customers, Bloomberg, Microsoft/Fintool | Zero users; pilot not run |
| UI | Mature | Terminal plus a spatial demo page |
| Citations to source | Standard everywhere (page and paragraph, snippet, side-by-side transcript) | Present, and mechanically checked: quotes must exist word for word in the file |
| Distinguishing agreement from evidence | I found no competitor stating this distinction | Core design: corroborated is labelled weaker than verified |
| Computation instead of model arithmetic | Claude and ChatGPT can run code; finance vendors' handling not documented in what I read | Built in as the first layer, with tests, but only for toy finance (compound interest, NPV) |
| A measured confident-error rate with disclosed false-alarm cost | None found | Yes, with a correction and a cost: 0/240, but not better than Sonnet alone, 129 of 240 flagged |
| Local-first, per-vendor consent, hash-chained audit | Enterprise vendors offer SOC 2 and tenancy controls; Managed Agents has an audit log | Stronger for a single individual; unproven for an institution |

### Where MAYANK is genuinely differentiated
1. The explicit refusal to count model agreement as verification, with the status carried to the user. I found no competitor describing it. It is cheap to copy as a label, harder to copy as a measured discipline.
2. Mechanical quote-checking with number-in-quote enforcement. Competitors link to citations, which makes human checking fast, but I found no statement that a program rejects an answer whose quote is absent. Absence of evidence in marketing copy is not proof they lack it.
3. Published negative and corrected results, including the grader error and the loss to Sonnet on cost and speed. That is unusual and is a credibility asset with a sceptical buyer, but it also shows the effect over a strong base model is not established.
4. Personal-scale sovereignty: an individual analyst's own notes never leave without consent.

### Where competitors win outright
Data, breadth, enterprise trust, workflow integration (Excel, decks, models), customers, and capital. A diligence buyer chooses first on data coverage. MAYANK has none of the data, and the Vals results show the leading labs themselves are in the same race with the same models.

### What is easy to copy
- Status labels and "verified vs corroborated" UX: weeks of work for Anthropic, Hebbia or Rogo.
- Quote-presence checking: a few hundred lines; likely a feature request away.
- Calculation tools: already available to Claude and ChatGPT via code execution.
- The general lesson "a second model should not count as verification": publishable by anyone.

Harder to copy: a long, honest record of measured confident-error rates on the buyer's own task type, and an architecture that is default-deny on what leaves the machine. Neither is a moat by itself.

## 4. Implications for the wedge (verified investment research)

1. **The wedge as stated has no product yet.** No finance data, no filings parser, no investment-specific evidence. The only finance-adjacent checking is the retraction scan (academic) and quote grounding (any text).
2. **Do not compete on research breadth.** AlphaSense, Hebbia, Rogo and Claude-with-FactSet-connectors win that. A plausible niche is the verification layer: take any analyst's draft or any vendor's output and mechanically check numbers and quotes against the filing. That fits the grounding code, and it does not require licensed data if the user supplies the filings.
3. **The claim must be re-measured on finance tasks.** The 0/240 result came from time zones, letter counts and primes, where code can compute the answer. Finance questions (segment revenue, guidance language, adjusted EBITDA definitions) are mostly "grounded", the weaker status, not "verified". The ANALYSIS.md result that Sonnet alone was nearly as safe is the main warning.
4. **Put MAYANK on an independent yardstick.** Run the Vals Finance Agent or FinanceBench questions with the confident-error metric, which no one else reports. That is the one comparison that could differentiate it, and it needs model spend that was not made here.
5. **Dependence risk.** Anthropic ships finance agents and an audit log on the same models MAYANK uses; Microsoft absorbed Fintool into Excel. A single-person alpha with no data, targeting a segment where a $3.75B company is growing quickly, should treat "verified" as a feature to sell to or through these platforms, not against them.

## 5. Caveats on this document
- Most competitor facts are from search-result summaries of vendor, press and aggregator pages. Pricing from aggregators (CostBench, Prospeo, Sacra, Metronome) is unreliable and conflicting; I flagged each.
- Several 2026 model names and funding figures come from the search tool's summaries and could not be cross-checked; the Rogo Series E in particular lacks a primary source in my results.
- I did not test any competitor product, so statements that a competitor lacks a feature (for example quote-rejection) mean "I found no public description", not "does not exist".
- Docs 01, 13 and 25 were not available to compare against.
