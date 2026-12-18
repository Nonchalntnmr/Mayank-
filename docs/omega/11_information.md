# 11. Information: when to ask, and what to send

Agent 11. Scope: clarification and context efficiency. Every number below was read from a repository
file or computed by a script I ran offline (no model calls, `PCIM_EMBEDDER=hashing-512`, scratch home under
`/private/tmp/claude-501/omega/a11/`). Where a number is in-sample, or comes from a document I did not re-run,
it says so. Scripts: `ctx.py`, `replay.py`, `voi.py` in that scratch directory (not part of the repository).

**Summary.**

1. The data says a question is worth much more than its cost in first-pass success (13/14 with a question,
   2/14 without, on the questions-needed runs) but only about 19 person-seconds in the simulator's attention
   accounting (95% bootstrap interval roughly -10 to +47). Asking is cheap and so is being corrected; what separates them is
   whether the wrong outcome is *detected* and *reversible*.
2. The failure is recall, not precision. Direct execution asks well when it asks (21/23 of its questions were
   needed across eval_v6/v7/v8) but asks on only 21 of 40 needed occasions. The misses are tacit facts to which the
   model attaches no uncertainty, so a rule fed by the model's *stated* probabilities cannot reach them.
3. The existing gate already separates stated ambiguity well (21/21 recall, 2/13 false asks, AUC 0.96 to 0.98 on 34 labelled
   requests). A VOI rewrite of the gate would not improve on it on that data. The proposal below therefore keeps the VOI form
   (one knob, a logged score) and adds the one thing the data points at: an assumption that nothing in the request or the
   files settles counts as open at a class prior, not at the model's own confidence.
4. Context: what `ask` sends today is cheap per call but not selective when retrieval is not planned (38 items, 0.03 precision on the
   development set), and the 1200-token budget counts item text only, not the roughly 19 tokens of wrapper per item.

---

## 1. Clarification as expected value of information

### 1.1 Setup

A request has unknown intended interpretation $s \in S$ with prior $p(s)$ (conditional on request, repository, personal
context). Actions: $a_0$ proceed on the best default, $a_k$ proceed on interpretation $k$, $q$ ask first.
Let $U(a,s)$ be the person's utility of the final outcome (higher is better) net of work already done.

Without asking, the agent picks
$$a^\ast=\arg\max_a \sum_s p(s)\,U(a,s).$$
With a perfect answer it would pick the best action per $s$. The value of perfect information is
$$\mathrm{VOI}=\sum_s p(s)\max_a U(a,s)-\max_a\sum_s p(s)\,U(a,s)\;\;(\ge 0),$$
which is exactly `intent.value_of_information`. It is zero when one action is best under every $s$.

### 1.2 Costs of asking and the decision rule

Asking costs the person attention $c_a$ (reading plus answering) and wall-clock $\ell_a$, and the answer is imperfect:
the person answers correctly with probability $\rho$ (they may not know, or may not have thought about it).
Let $\lambda$ convert latency into the same units as attention. Ask iff
$$\boxed{\;\rho\cdot\mathrm{VOI}\;>\;c_a+\lambda\,\ell_a\;}$$

**Binary special case** (a default $a_0$ right with probability $p_0$, wrong otherwise with loss $L$ when wrong, where after
asking the right action is taken):
$$\mathrm{VOI}=(1-p_0)\,L,\qquad \text{ask iff }\;(1-p_0)\;>\;q^\ast:=\frac{c_a+\lambda\ell_a}{\rho\,L}.$$
The threshold $q^\ast$ is the break-even probability that the default is wrong. Two consequences:
the rule is monotone in $L$ (stakes), and a bar fixed in probability alone (the compiler's $0.6$ and $0.8$) is correct only for one value of $c_a/L$.

**A third action: proceed, say what was assumed.** Let $d$ be the chance the person notices a wrong default from the
summary, $L_{fix}$ the loss when they notice and correct it, $L_{und}$ the loss when they do not ($L_{und}\ge L_{fix}$), $c_d$
the cost of reading the disclosure:
$$\mathrm{EL}_{\text{disclose}}=c_d+(1-p_0)\big[d\,L_{fix}+(1-d)\,L_{und}\big],\qquad
\mathrm{EL}_{\text{assume}}=(1-p_0)\,L_{und},$$
$$\mathrm{EL}_{\text{ask}}=c_a+\lambda\ell_a+(1-\rho)(1-p_0)\,L_{und}.$$
Choose the minimum of the three. Asking beats disclosing only when
$(1-p_0)\big[d\,L_{fix}+(1-d)L_{und}-(1-\rho)L_{und}\big]>c_a-c_d+\lambda\ell_a$: it matters when $d$ is small or $L_{und}$
is large, that is, when the error is silent or irreversible. That is where the compiler's current special cases
sit (destructive and external outcomes always go to approval or plan), which is consistent with this derivation.

### 1.3 What the code does today

- `intent.should_clarify(probs, utilities, cost)` and `kernel/decide.clarify` implement 1.1 exactly. `decide.clarify` uses a symmetric
  utility (a wrong reading is worth `partial = 0.25`, a right one 1) and `ask_cost = 0.18`. It is called from
  `kernel/agents.py:161` only. The intent compiler does not call it.
- `intent_compiler.gate` is a set of fixed thresholds: ask if top interpretation $p<0.6$, or top minus second $<0.2$, or a
  consequential assumption has confidence $<0.8$, or constraints conflict, or placeholder/dangling signals from `router.signals`.
  Equivalent form: a hard cut at $1-p_0 > 0.4$ and per-assumption $1-c_i>0.2$, independent of stakes and of the user.
- `ci do --route selective` (`router.SELECTIVE_DIRECTIVES`) has no compiler call. The decision is delegated to the agent by a
  prompt clause: ask only if "the request leaves open a choice that changes the result and the files do not settle it".
  No probability, no stakes, no logging of why it asked or did not.

---

## 2. What the data supports

### 2.1 Sources used

eval_v6 raw records (`experiments/eval_v6/raw.jsonl`, 72 lines of which 55 were run and 17 reused), requests
(`requests.jsonl`), released pool (`TASKS.jsonl`), `RESULTS.md`, `ANALYSIS.md`. eval_v5 `raw.jsonl`, `RESULTS.md`. eval_v7 and eval_v8
`RESULTS.md` (their pools are not in the repository as data; only frozen hashes and a generator script). `experiments/intent_heldout`
(50 requests, 34 of them labelled `must_clarify` true or false, with the compiler's raw model replies for all 50).
`experiments/confidently_wrong_v2/ANALYSIS.md`.

I use arms A (direct) and S (selective) of eval_v6. R is A's run on 17 of 24 pairs, so it adds no independent data.
Runs of A and S on the same request are not independent; all tests below are descriptive.

### 2.2 The basic table (eval_v6, A and S, 48 runs)

Needs a question means the pool's label (an essential fact is neither in the request nor discoverable in the repository).

| | runs | asked | first pass | corrections | person-s per run | cost $ per run | tokens in per run |
|---|---|---|---|---|---|---|---|
| needed, asked | 14 | 14 | 13 | 1 (0.07 per run) | 92.1 | 0.231 | 48,830 |
| needed, not asked | 14 | 0 | 2 | 13 (0.93 per run) | 111.4 | 0.243 | 52,156 |
| not needed | 20 | 0 | 20 | 0 | 26.0 | 0.110 | 24,250 |

- Every asked run asked exactly one question and got exactly one answer (14 of 14).
- No arm asked a needless question: 0/20 runs where none was needed; Wilson upper bound 0.16.
- First pass given asked: 13/14 [0.69, 0.99]. Given not asked: 2/14 [0.04, 0.40]. Fisher exact $p=7\times10^{-5}$, but see the
  confound: an agent asks when it sees a gap, so this is an association, not an effect of the question.
- Final success was 24/24 in both arms: every miss was eventually corrected by the simulated person. This bounds the loss in the
  benchmark by construction (at most 2 corrections per run).

### 2.3 Did the questions that were asked change the outcome?

The nearest thing to a randomised contrast is the 4 pairs in which A and S differ in whether they asked:

| pair | A | S | first pass A | first pass S |
|---|---|---|---|---|
| P02-t21 | asked | did not | 0 | 0 |
| P03-t05 | asked | did not | 1 | 0 |
| P09-t16 | asked | did not | 1 | 0 |
| P11-t04 | did not | asked | 0 | 1 |

In 3 of 4 the arm that asked passed first time and the other did not; in 1 it made no difference (the question did not cover the second
missing fact: P02-t21 had two essential facts missing and the one question did not get the format right). With $n=4$ this is an
illustration, not an estimate. Also:
- Of the 14 needed pairs: both arms asked on 5 (P01-t10, P08-t01, P09-t02, P10-t06, P12-t11; all 5 passed first time in both arms), only A on 3, only S on 1, neither on 5.
- The 5 neither-asked pairs are P02-t03, P04-t12, P05-t09, P06-t08, P07-t07. Four failed first time in both arms; P06-t08 passed in both (the default happened to be right).
- 9 of the 14 needed pairs have a logged question in at least one arm. These are the only ones whose "ask" action can be evaluated from existing records. The 5 neither-asked pairs have none (section 3.3).

Counting by arm: A asked on 8 of 14 needed (7 first pass), S on 6 of 14 (6 first pass). The enriched pool makes needed 14 of 24; that is not a real-world rate.

### 2.4 Across evals: direct execution's asking behaviour

| eval | A recall (needed asked) | A precision | A unneeded asks |
|---|---|---|---|
| v6 | 8/14 | 8/8 | 0/10 |
| v7 | 9/14 | 9/11 | 2/10 |
| v8 | 4/12 | 4/4 | 0/12 |
| total | 21/40 | 21/23 | 2/32 |

The ALTER goal arm G asked 2/14 (v7) and 2/12 (v8) with precision 2/2 each time. S in eval_v6 asked 6/14 (precision 6/6). eval_v5: direct asked 0/3
needed; the planning arm P asked 3/3 needed and 6/21 unneeded.

Reading: when the agent does ask it is nearly always right (precision about 91% for A pooled, 100% for S, G); the loss is recall of about
50%, and every layer built so far has either left recall alone (S, G) or bought it with many needless questions (P: 6/21 needless, person time
177 s against 81 s for its unasked runs in eval_v5, from `raw.jsonl`).

### 2.5 What the missing questions had in common

I read the 14 needed requests and their missing essential facts. In all 14 the missing fact is labelled not discoverable. In 12 it is a tacit fact.
The five hard misses (P02-t03, P04-t12, P05-t09, P06-t08, P07-t07):
the default the agent chose was *natural*: an empty quantity as 1, durations as hours and minutes, rounding boxes down (a stock shortage looks safer),
resetting a game while keeping scores, deleting discontinued items. Each is a standard "degenerate input / rounding direction / retention
exception / display format / state to keep" decision. The request gave the agent no cue that $p_0$ was below about 0.9.

This matters for the rule: the compiler's gate and any VOI computed from the model's own $p_0$ reflect what the model believes.
`experiments/confidently_wrong_v2/ANALYSIS.md` reports the same pattern in another setting: Haiku told to say when unsure was confidently wrong
15 times against 16 untold (240 tasks); stated doubt did not move.

### 2.6 Where stated uncertainty does work

I replayed the compiler's 50 recorded raw replies from `intent_heldout/raw_new.jsonl` through the current `validate` and `gate`
(context items as recorded). For the 34 requests with a `must_clarify` label (21 true, 13 false):

| rule | recall (true asked) | false asks |
|---|---|---|
| current `gate` | 21/21 | 2/13 |
| score $s_1=m(1-p_{top}+\sum_{i\in\text{conseq}}(1-c_i))$, bar 0.5 | 21/21 | 2/13 |
| same, bar 0.7 | 20/21 | 1/13 |
| same, bar 0.9 | 18/21 | 1/13 |
| score $s_2=m(1-p_{top}+\max_i(1-c_i))$, bar 0.5 | 21/21 | 2/13 |

where $m=2$ if any outcome is a destructive change, else 1, and $c_i$ is an assumption's confidence. AUC: $s_1$ 0.96, $s_2$ 0.98, $1-p_{top}$ alone 0.967, assumption term alone 0.923.
Caveats: this set was used to develop V3.3/V3.4, so it is no longer held out; the labels come from the set's author; all 34 are surface-ambiguous requests,
not tacit-fact cases. Conclusion: a VOI-shaped score reproduces the gate (no regression, no gain) and exposes a continuous number. The false asks that remain include
one request scored 2.25 (a destructive item the label calls clear).

### 2.7 What a request-text lexicon does

To test whether request text alone can flag the need, I wrote a keyword lexicon (degenerate input, removal/reset, rounding/units, display format,
dates/units, added aggregate, threshold words, "tidy") by reading the 14 needed requests. It fires on 13/14 needed and **6/10 not needed**
(in-sample, so an upper bound). The false fires are the repo-settled tasks (P03-t18, P05-t20, P11-t19) and clear or outside-action tasks.
Request text alone cannot separate the cases; what separates them is whether the files settle the parameter. S already reads first, and its asking recall was
6/14, below A's 8/14 on the same pool; the directive's second clause ("otherwise do not ask: go ahead") is a plausible, untested, reason
(ANALYSIS.md hypothesis).

### 2.8 Estimating the cost side from eval_v6

The protocol's person-time weights (`scripts/eval_v6.py` line 47): approval 10 s, plan review 30 s, answer 45 s, correction 60 s.

- $c_a\approx45$ s (one answer per asked run).
- Miss: 0.93 corrections and 1.3 extra approvals per run: $L\approx 0.93\cdot60+1.3\cdot10\approx 69$ s, plus a re-run (about $0.01 of cost, wall-clock equal).
- Net attention difference, missed minus asked: 19.3 s per needed run (bootstrap 95%: -10 to +47). Within A alone: 100.0 against 103.8 s (no gain); within S: 120.0 against 76.7 s.
- Break-even from 1.2 with $\rho\approx1$, $\lambda\ell_a\approx0$: $q^\ast\approx45/69\approx0.65$.

So under the protocol's own accounting, asking pays only when the chance the default is wrong exceeds about two thirds. The data do not contradict that: on the 14
needed requests the agent's default was wrong 12 times (0.86), above the bar; on the unneeded the wrong-default probability is near 0.
**What the data cannot tell is $L_{und}$.** The simulator's person always notices (all 12 failures were corrected, final success 24/24), so $d=1$
by construction, and the protocol caps the loss at two corrections. The benchmark prices the error at its cheapest. A real person who does not notice a wrong rounding
direction has $L_{und}\gg L_{fix}$, and $q^\ast$ falls proportionally (for $L_{und}=5L$, to about 0.13).

### 2.9 What the data does not support

- **No claim that asking improves outcomes**, only that asking co-occurs with first-pass success and that 3 of 4 discordant pairs flipped.
- **No estimate of real-world need rate.** The pools are enriched (14/24, 14/24, 12/24), labels are the task writer's, personas and judges are models of the system's family.
- **No estimate of $d$ or $L_{und}$.** Nothing in the logs says whether a human would have noticed.
- **No evidence about the cost of an unneeded question to a human.** There were 2 in 32 for direct, so the false-ask side of the trade is nearly unobserved.
- **No evidence that any proposed gain is real**: $n=24$ pairs, McNemar on first pass 1 against 2 (p=1.0), the pre-registered verdict is "not shown to be better".

---

## 3. A decision rule, and how to test it

### 3.1 The rule

Replace the fixed thresholds in `gate` by a score and a bar derived from section 1, and add one input the data points to.

Per consequential assumption $i$ of the compiled spec, let $\pi_i$ be the probability that the assumption is wrong:
$$\pi_i=\begin{cases}1-c_i & \text{the model cites what settles it (request quote or file)}\\ \max\big(1-c_i,\;\pi_{\text{class}(i)}\big) & \text{nothing settles it and the class is a known silent-default class}\\ 1-c_i&\text{otherwise}\end{cases}$$
Known silent-default classes (from section 2.5): value for empty or missing input, rounding or truncation direction, what to keep when removing or resetting, display
format, date or unit convention, state that must survive a reset. $\pi_{\text{class}}$ is a table with initial value 0.5 (the bar to beat is $q^\ast$), re-estimated from logged outcomes; it is a prior, not a claim of the model's confidence.

Score and decision, with $m$ the stakes multiplier ($m=1$ reversible local edit, $2$ if any outcome is destructive or external, as in 2.6):
$$S=m\Big[(1-p_{top})+\sum_{i}\pi_i\,w_i\Big],\qquad \text{ask iff } S>\tau=\frac{c_a}{\rho\,L_{ref}}$$
with $w_i=1$ (the 2.6 form); $\tau=0.5$ reproduces the current gate on the 34 labelled replays. The bar is per user: `intent.should_clarify` already takes `cost`;
the same number would be `kernel.decide.Weights.ask_cost`, so there is one setting rather than two. Always log $S$, its parts and the decision on the plan record (`compile_intent`'s record), so $\pi_{\text{class}}$ and $\tau$ can be fit from logs.

Third option: when $S\le\tau$ but some assumption has $\pi_i>0.3$, proceed and print the assumption in "assumptions" (the gate already returns `auto` for that); nothing new.

For `ci do --route selective` there is no compiler, so the rule can only enter through the directive text and the end-of-run check. Proposed: the directive names the silent-default
classes and asks for one line per class touched: either what in the repository settles it, or the question. This is testable only with model runs (section 3.5).

### 3.2 Files

- `src/pcim/intent.py`: add `ask_score(p_top, assumption_pis, m)` (pure function) and `should_ask(score, tau)`; keep `value_of_information` untouched.
- `src/pcim/intent_compiler.py`: `ASSUMPTION_MIN_CONF`, `GOAL_MIN_P`, `GOAL_MIN_MARGIN` stay as legacy constants; `gate` computes $S$, appends `ask_score` to `Gate` (new field with default), and asks when $S>\tau$ **or** one of the legacy reasons fires (so the first release cannot regress). `validate` accepts an optional `settled_by` on assumptions.
  `SILENT_DEFAULT_CLASSES` as a table; classification by a regex over the assumption's text (deterministic, no model).
- `src/pcim/router.py`: `SELECTIVE_DIRECTIVES` only after the offline step passes.
- New test: `tests/test_ask_rule_replay.py` (section 3.3).

### 3.3 Offline test, no model calls

All inputs are in the repository.

**T1, compile-side replay** (`experiments/intent_heldout/raw_new.jsonl` + `heldout_set_v1.json`, 34 labelled items). For each: `parse` → `validate` → `gate`. Assert, with the
new `gate`: recall of `must_clarify=True` is 21/21 and false asks on `must_clarify=False` $\le 2/13$ (the current gate's numbers). Record AUC of $S$; assert $\ge 0.95$. This is a non-regression test,
since the set is not held out.

**T2, eval_v6 fire/no-fire** (`requests.jsonl`, `TASKS.jsonl`: request text and files, pool label `needs_question`). Run the deterministic part of the rule (the class detector plus a settle check over the task's files) on
each request. The settle check: a class is *settled* when the files contain a test or comment fixing the parameter (for empty input, a test calling the function with empty input; for
rounding, a test with a non-multiple). Measure and report:
1. fires on needed (recall) of 14, with the 5 hard misses listed individually;
2. fires on not needed of 10, listing the three `settled_by_repo` requests;
3. **the number to beat**: my in-sample lexicon, without a settle check, fires 13/14 and 6/10. The rule is useful only if the settle check removes at least 4 of the 6 false fires without losing more than 1 true one. Targets are set now: recall $\ge 10/14$, false fires $\le 2/10$.
4. The result is on the same pool the classes were read from, so it is in-sample. State that, and treat a pass as permission to run a model test, not as evidence.

**T3, replay valuation** of the rule's decisions with logged cells. For each pair the rule says ask or not. Value from `raw.jsonl`:
- rule says ask and some arm asked: use that arm's person-seconds and first-pass (covered: 9 of the 14 needed pairs);
- rule says no ask and some arm did not ask: use that arm's record (covered: all 10 not-needed pairs, and 9 of the 14 needed pairs: P02-t03, P02-t21 (S), P03-t05 (S), P04-t12, P05-t09, P06-t08, P07-t07, P09-t16 (S), P11-t04 (A));
- otherwise the counterfactual is not logged. Report the number of uncovered decisions and bound them (best case: the question succeeds first time at $c_a$; worst case: it fails like the arm that did ask).
Output: total person-seconds and first-pass count under the rule against A and S, with the uncovered count beside it. The 5 both-missed pairs are exactly where the rule's gain would show, and they have no logged question, so
T3 can only bound it. Say so in the output rather than imputing.

**T4, threshold calibration.** Print $q^\ast$ from 2.8 with the interval, and the row showing the effect of $L_{und}/L_{fix}\in\{1,2,5\}$ on $\tau$.

### 3.4 What would be measured and what it can and cannot show

Measured by T1 to T4: non-regression of stated-ambiguity detection; fire rate of the new class signal on needed and not needed requests; a bounded person-time valuation. Not measured: whether
asking changes a human's outcome, $d$, $L_{und}$, or recall on unseen tacit facts (none of that is in these files).

### 3.5 What needs model runs (not proposed to run now)

A pre-registered eval_v9 with the directive change, a fresh pool, first-pass success primary, asked-iff-needed secondary, and, new, a **blind-reader arm**: persona does not know the hidden
fact and must decide from the summary whether to correct. That is the only way to estimate $d$. Without it, section 2.8's $q^\ast$ stays at its protocol-weighted value.

---

## 4. Context selection: information per token

### 4.1 Formulation

Let item $j$ cost $\tau_j$ tokens, have probability $r_j$ of being needed for the request, change the answer's quality by $g_j$ when needed, and carry leak cost $\kappa_j$ (sensitivity times probability the provider is not trusted for it). Include $j$ iff
$$\frac{r_j\,g_j}{\tau_j}>\lambda_{tok}+\frac{\kappa_j}{\tau_j}\;\;\Longleftrightarrow\;\; r_j g_j>\lambda_{tok}\tau_j+\kappa_j,$$
with $\lambda_{tok}$ the price and latency of a token, and the set chosen greedily by density $r_jg_j/\tau_j$ under the budget (a knapsack; for monotone submodular gain the greedy order is within $1-1/e$ of the best).
Redundant items change $g_j$ conditionally: $g_j$ is the *marginal* gain given what is already chosen, which is why near-duplicates are skipped (`dedup_cos`).

An empirical analogue: **needed items found per 1,000 tokens of context**, and **precision** (needed or acceptable share of items sent).

### 4.2 What is sent today

`engine.ask` → `select_context` → egress filter first (`EgressGuard`: secret, not-current, unconfirmed instructions, lineage consent), then candidates
(`build_candidates` unplanned: top-similarity, recent standing items, recent episodes, pinned; or `build_planned_candidates`: top 2 per planned search above a floor, top 2 for the request, pinned), then the learned policy
(`BayesLinearPolicy`, `rank="density"`, threshold 0, designed cold-start prior: similarity weights 0.05, tokens per 100 -0.01), greedy under `budget_tokens=1200`. The receipt records `sent` ids, `withheld_by_egress`,
`candidates_considered`, per-candidate `selection` (tokens, score, similarity), `context_tokens`, `usage`. `mayank.ask` returns only `sent` (ids) and `withheld` (a count).

### 4.3 Measured (E2 development set, 36 tasks, 121 memories, offline, hashing embedder)

I rebuilt the E2 prompts with `observatory.e2.build_prompts` for arms A (none), B (everything), R (top 8 by similarity), C_noplan (the engine's selection without planned retrieval), C_oracle (the labelled relevant items).
Relevance labels are the dataset writer's. "Needed found" counts relevant memories across tasks (36 in total).

| arm | needed found of 36 | items per task (median) | context tokens per task (median, content only) | prompt tokens per task (median, all) | needed per 1k context tokens | stale items in prompt (tasks of 36) | private-pattern items (tasks of 36) |
|---|---|---|---|---|---|---|---|
| A none | 0 | 0 | 0 | 57 | - | 0 | 0 |
| B all history | 36 | 121 | 2,317 | 2,463 | 0.43 | 36 | 36 |
| R top-8 (hashing) | 13 | 8 | 173 | 248 | 2.02 | 11 | 4 |
| C_noplan (engine today, hashing) | 25 | 38 | 764 | 1,685 | 0.91 | 0 | 0 |
| C_oracle | 36 | 1 | 17 | 195 | 49.5 | 0 | 0 |

- C_noplan precision (needed or acceptable among sent) is 0.031 on average: about 30 of 31 sent items are noise.
- **The budget understates the real prompt.** 1200 tokens are counted on item text; the rendered prompt per item adds a label (kind, trust, date, confidence) and the preamble. The C_noplan median prompt is 1,685 tokens
  against 764 of content; with a 181-token system preamble, the wrapper is about 19 tokens per item (about equal to the 20-token mean item). The budget is therefore exceeded in the rendered prompt by about 40% on this set.
- Stale and private items: C_noplan sent 0 of each, B sent every one. The engine's temporal and egress layers do what they say.
- Lexical (hashing) embeddings cannot serve planned search (E2 `CALIBRATION.md`: recall 0.07). So the hashing run here is the unplanned path only.
- With the semantic embedder and a planner (from `experiments/e2/CALIBRATION.md`, development set, rule tuned on it, not re-run by me, so optimistic): precision 0.294, recall 0.917, median 5 items and 106 context tokens (against 39 items and 796 tokens unplanned). That is roughly an 8x cut in tokens at the same or higher recall; the cost is one extra model call (smoke test: median latency 5.5 s against 3.4 s for full history).

So the efficiency available is real but sits in planned retrieval, which today needs the semantic extra and a model call. Without it the user gets the unplanned set, which is neither selective nor cheap per needed item (0.91 versus the oracle's 49.5).

### 4.4 `ci do` agent context

The agent loop does its own context assembly by reading files. In eval_v6 per run tokens in were 48.8k (asked, needed), 52.2k (not asked, needed), 24.3k (not needed). Reading first costs
about 24k tokens; the 1 or 2 corrections add about 3k to 7k more. A question is approximately 0 tokens against the 40k to 50k of a run, so a question's token cost is negligible
against its attention cost; the binding constraint is the person's time, not context. S's tokens per run were 35.7k against A's 43.4k (857k against 1,042k over 24 pairs), and the saving cannot be assigned to the asking clause or the keep-to-scope clause (ANALYSIS.md: "two directives at once").

### 4.5 `experiments/condense`

A different selection problem: which threats to show. Development runs (12), before and after grouping with MiniLM: entries 169 to 106, planted threats seen (strict) 69 to 56 of 90, lenient 69 to 66, decoys shown 18 to 10, planted share of entries 41% to 53%.
The grouping threshold was chosen on the same 12 runs and there is no held-out check. In information terms: 37% fewer entries, 19% fewer strict hits, so entries are cut faster than information. Strict information per entry rises from 0.41 to 0.53, but 13 planted threats move behind "show all". For a threat list the right loss is asymmetric (a hidden strong threat costs much more than a repeated one), so the metric to optimise is recall of strong threats under a cap on entries, not share.

### 4.6 Proposals for context

1. Report $\tau_j$ honestly: count rendered tokens (use the renderer's own output length) against `budget_tokens`, or lower the budget by the wrapper cost. Offline check: for every E2 dev task, rendered prompt tokens minus the budget $\le 0$.
2. `mayank.ask` returns `context_tokens`, `candidates_considered` and per-item tokens in the `sent` records, so the person can see information per token. The receipt already holds them.
3. Add one offline test: on E2 dev with the hashing embedder, `precision >= 0.03` and `needed per 1k tokens >= 0.9` are regression floors for C_noplan (current values 0.031 and 0.906); a policy change that lowers either needs a reason.
4. Raise the planned-retrieval share: only worth it where the semantic extra is present (a stored embedder recorded in the store). That is an existing decision, not a new one.

---

## 5. Honest limits

- Every behavioural number comes from simulated people, a task writer and judges of the same model family as the system.
- The compile-side replay set is no longer held out; the eval_v6 pool is the pool the failure classes were read from.
- Run-level data on the same request are not independent. $p$-values here are descriptive.
- I did not run any model. I did not test the proposed rule; I tested components (replay of the gate, a lexicon baseline, context metrics) and derived the rest.
