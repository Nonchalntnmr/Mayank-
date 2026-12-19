# MAYANK as a constrained sequential decision process

Agent 07 (applied mathematics). Repository: `alter-omega`, branch `omega/integrate` (10b6d73). Paths are relative to `src/pcim/` unless they start with `docs/` or `experiments/`.

## 0. Conventions and honesty rules

- **Mapping tags.** Every symbol carries one of: `IMPL file:function` (the quantity exists and is computed there), `PARTIAL` (a heuristic stand-in exists; the gap is stated), `NOT IMPLEMENTED`.
- **Claim tags.** `PROPOSITION` means a complete proof is given in this file. `PROOF OBLIGATION` means a precise statement whose proof is not given here. `OPEN QUESTION` means even the right statement is unclear. `IMPORTED` means a published theorem used without re-proof; its hypotheses are stated and it is not counted as proved here.
- **Data tag.** Numbers from `experiments/confidently_wrong_v2` are quoted from `ANALYSIS.md` (corrected grades) unless marked *recomputed*. Recomputed numbers come from `results/test-live/rows.jsonl` with the 41 changes of `REGRADE.regraded.md` applied (all 41 matched the stored original class). They are exploratory and post hoc.
- **What the code is.** The runtime is not a solver of the process below. It is a hand-structured controller: perception agents run, a coalition of agents is chosen, `Routing` picks one plan by one-step expected utility, `Verification` runs, and `corroborate` runs only under a fixed condition. The process in sections 1 to 6 is the specification the controller approximates. Where the controller departs from the specification, this file says so.
- Nothing here is a proof of novelty. The decision-theoretic pieces (threshold rules, value of information, Thompson sampling) are standard. The contribution claimed is the mapping to this code base and the separation of the two verification channels.

## 1. The process in one paragraph

A request arrives. The user has a latent intent $I$ that the request text only partly reveals. Reality has a ground-truth answer $Y^\star$ that no component observes directly. Each model has an unknown, task-class-dependent reliability. MAYANK takes actions that buy information (clarify, retrieve, compute, verify against evidence, corroborate by agreement) or change the world (model calls whose output is shown, governed tool writes), and ends by answering with an epistemic label or abstaining. Money, time and user attention are spent. Safety, egress and budget are constraints, not prices. The objective has seven parts (section 7), only some of which the code prices.

## 2. Latent state

$$S = (I,\; Y^\star,\; \Lambda,\; U,\; W)$$

| Symbol | Meaning | Mapping |
|---|---|---|
| $I = (g, \mathcal O, \mathcal C, \mathcal D)$ | latent intent: goal reading $g$ from a set of readings $\mathcal I$, outcome set $\mathcal O$ (each outcome typed deliverable, external action or destructive change), constraints $\mathcal C$, done-when conditions $\mathcal D$ | `PARTIAL` `intent_compiler.py:parse/validate` builds `spec` with `interpretations[{goal,p}]`, `outcomes`, `constraints`, `success_criteria`. The $p$ values are *model-stated* numbers (`modes.PLAN_FORMAT`: "the model's estimate"), not a calibrated posterior. The kernel's `kernel/agents.py:Intent.run` instead spreads mass over the top three *task kinds* (`classify`, then smoothing by `flat = min(1, 0.45*len(cues))`). That is a distribution over task class, not over what the user means. |
| $Y^\star$ | ground-truth answer or truth of each claim | `NOT IMPLEMENTED` as a quantity. Only proxies are observed (sections 4, 5). |
| $\Lambda = (\theta_{m,c})$ | reliability, latency and cost of model $m$ on task class $c$ | `IMPL` `kernel/core.py:Store.arm/update_arm` (Beta$(a,b)$ on verified success, log-normal latency by Welford, running mean cost); `kernel/runtime.py:RunContext.arm_views`. Context is `arm_context() = self.cls` only; the docstring in `decide.py` says "class of task and its difficulty", but difficulty is not in the context. |
| $U = (\pi_u, \kappa_u, \rho_u, \alpha_u)$ | user: preferences, skill vector, risk and autonomy tolerance, attention budget | `PARTIAL` preferences and mode: `assist.py:AssistPolicy` (Beta per task and mode), `modes.py:resolve`. Skill: `beliefs.py:record_selfcheck`, `twin.py:CognitiveTwin._facts/review` (counts, no latent skill model). Autonomy: workspace grants (`governor.py:_cover`). Attention budget $\alpha_u$: `NOT IMPLEMENTED` (one constant, `decide.Weights.ask_cost`). |
| $W$ | world and workspace state (files, effects, halt flag) | `IMPL` `workspace.py`, `governor.py:Governor`, `tools.py` (every write keeps the replaced bytes for `ci undo`). |

## 3. Observations

$$o_t = \big(o^{\rm req},\, o^{\rm rec}_t,\, o^{\rm tw}_t,\, o^{\rm tool}_t,\, o^{\rm mod}_t,\, o^{E}_t,\, o^{A}_t,\, o^{\rm usr}_t\big)$$

| Symbol | Content | Mapping |
|---|---|---|
| $o^{\rm req}$ | request text, plus numbers, forms and cues read from it | `IMPL` `kernel/agents.py:Intent.run`; `router.py:signals` (dangling reference, placeholder, no task); `intent_compiler.py:requested_actions` |
| $o^{\rm rec}$ | retrieved records, passages, files | `IMPL` `kernel/agents.py:Context.run`, `Research.run`; `engine.py:select_context` (after egress filtering and under a token budget); `horizon/runtime.py:Runtime.search`. Records carry `relevance(similarity, age, half_life)` (`decide.py:relevance`). |
| $o^{\rm tw}$ | twin state: beliefs with log-odds posteriors, growth goals, week facts, assist-mode posteriors | `IMPL` read paths: `kernel/runtime.py:RunContext.beliefs_like`, `beliefs.py:_values`, `twin.py:CognitiveTwin.review`, `modes.py:resolve`. The kernel only reads beliefs, never writes them. |
| $o^{\rm tool}$ | read-only tool and confined-run results | `IMPL` `kernel/agents.py:Tools.run`; `kernel/runtime.py:RunContext.run_confined`; `governor.py` tool set |
| $o^{\rm mod}$ | a model's text, with cost, latency, model id | `IMPL` `kernel/runtime.py:RunContext.ask` (cache, in-flight dedupe, per-agent budget check); `engine.py:ask_routed` |
| $o^{E}$ | **evidence channel**: a confirmation or failure produced by a procedure whose error is not a function of the answering model's error | `IMPL` see section 5 |
| $o^{A}$ | **agreement channel**: a second model's answer or verdict compared with the first | `IMPL` see section 5 |
| $o^{\rm usr}$ | clarification answers, approvals, corrections, re-asks, ratings, outcome flags | `IMPL` `intent_compiler.py:answer/approve`; `governor.py:Decision`; `feedback.py:reward_from_signals` |

**Observation model (structure only).** Conditional on the state, the channels factor except where stated in section 5:

$$P(o_t \mid s_t, a_t) \;=\; P(o^{\rm mod}\mid Y^\star,\Lambda,\text{prompt})\; P(o^{E}\mid Y^\star, o^{\rm mod}, \text{checker})\; P(o^{A}\mid Y^\star, o^{\rm mod}, \Lambda')\; \cdots$$

The conditional independence of $o^{E}$ from the answerer's error is a property of the checker, and for model-read solvers it is an assumption (OPEN QUESTION Q1).

## 4. Belief state

$$b_t = \big(b^I_t,\; b^Y_t,\; b^\Lambda_t,\; b^U_t\big)$$

| Component | Content | Mapping |
|---|---|---|
| $b^I$ | distribution over intents | `PARTIAL` compiler: `spec.interpretations` with stated $p$, gated by `GOAL_MIN_P=0.6`, `GOAL_MIN_MARGIN=0.2`, `ASSUMPTION_MIN_CONF=0.8` (`intent_compiler.py:gate`). Kernel: `ambiguity.entropy`, `ambiguity.voi`. Neither is a Bayesian update from $o^{\rm usr}$ (an answer re-runs the compiler with the answer text; there is no likelihood). |
| $b^Y$ | probability the current answer (or each claim) is correct, $q_t$ | `NOT IMPLEMENTED` as a number. What exists is a categorical lattice. Kernel: `verify()` returns `ok / unchecked / failed`, then `corroborated / disputed` (`kernel/agents.py`). Horizon: `STATES = pending, sourced, unsupported, agreed, disputed, contested, computed` (`horizon/verify.py`), whose docstring says "no number is invented for a claim". |
| $b^\Lambda$ | Beta and log-normal posteriors per (class, model) | `IMPL` `Store.arm`. Also plan-level success $\mathrm{Beta}$ via `decide.check_rate` with priors 4:1 for plans that have a checker, 1:4 for an unchecked `model` plan, 2:2 otherwise; Brier-scored forecasts and shrinkage calibration (`decide.brier/calibrate/apply_calibration`, `kernel/agents.py:optimize`, held-out accept test). |
| $b^U$ | user model | `IMPL` partial. Belief log-odds update $\operatorname{logit}p' = \operatorname{logit}p_0+\sum_i \pm r_i\ln BF_i$ with tempered likelihood $BF^{r}$ (`beliefs.py:own, log_factor`); noisy-AND over assumptions (`beliefs.py:effective`); mode posteriors (`assist.py:AssistPolicy.update`). `docs/BELIEFS.md` lists what is not implemented: no learned likelihoods, no dependence between evidence items, no time decay. |

The categorical lattice for vouching, strongest first (kernel statuses in `kernel/runtime.py:_finish`): verified, tested, checked, grounded, corroborated, answered-unchecked, disputed, unverified. Section 6 asks what posterior threshold each rung should correspond to. The code does not assign one.

## 5. Actions, transition structure, and the two verification channels

### 5.1 Action set

| Action | Symbol | What it does to belief or state | Mapping |
|---|---|---|---|
| clarify | $a^{\rm clar}$ | queries $I$; costs attention | `IMPL` `decide.py:clarify`, `kernel/agents.py:Intent.run` (`ambiguity.clarify`), plan `clarify` in `Routing.run`; `intent_compiler.py:gate` (decision `clarify`); `router.py:route` (`CLARIFY`) |
| retrieve | $a^{\rm ret}$ | adds $o^{\rm rec}$ | `IMPL` `Context`, `Research`, `Runtime.search`, `Engine.select_context` |
| route to model $m$ | $a^{\rm mod}_m$ | adds $o^{\rm mod}$, spends dollars and time, updates $b^\Lambda$ | `IMPL` Thompson sampling `decide.py:choose_arm` inside `Routing.run`; separately a tier router `routing_learned.py:assess/estimate_tier` (learned classifier of tier 1 to 3, escalating when unsure) and `engine.py:route/ask_routed` (candidates, authorised vendors, pinned model) |
| compute with solver | $a^{\rm sol}$ | adds $o^{\rm sol}$, cheap, deterministic | `IMPL` `kernel/solvers.py:solve/check` (arithmetic, percent, units, finance, stats, equations, physics, schedule, calendar); `Mathematics.run`; confined code `Coding`, `check_program` |
| verify (evidence) | $a^{E}$ | adds $o^{E}$ | `IMPL` below |
| corroborate (agreement) | $a^{A}$ | adds $o^{A}$ | `IMPL` below |
| ask approval | $a^{\rm app}$ | adds $o^{\rm usr}$, costs attention, unlocks write | `IMPL` `governor.py:Governor.decide` returning `approve`; `intent_compiler.py:gate` returning `approval`; `risk.py` levels |
| stop and answer | $a^{\rm ans}(\ell)$, $\ell$ = label | terminal | `IMPL` `kernel/runtime.py:_finish` (status), `horizon/runtime.py:Runtime.ask` |
| abstain | $a^{\rm abs}$ | terminal, no vouching | `PARTIAL` there is no abstain *decision*. Abstention is an output of rules: `declined` (security), `cite` with `NOT_SAID` (`kernel/grounding.py`), a model's own "cannot tell" (which `agree` treats as agreement between two such answers), and the labels `disputed`, `answered, unchecked`. All of these still show text. No value $A$ is assigned to abstaining (section 6.1). |
| repair, halt | not asked for in the brief | `IMPL` `Recovery` (repair, rewrite, requote, referee), `Runtime.halt`, `Governor` halted check |

**Controller structure (what the code actually does).** `Kernel.run` (`kernel/runtime.py`): perception agents, then `coalition()` (a greedy approximation of the best subset of 20 agents, `decide.py:coalition`), then `Routing`, `Automation/execute`, `Verification`, optional `Recovery`, `Learning`. The corroboration trigger is a fixed predicate: `ctx.corroborate` (the `--check` flag) and verification `unchecked` and source is `model` and answer at most 80 words (`Verification.run`). So $\pi$ is a finite-state program with learned arm choice and calibrated forecasts. It does not compute $\max_a Q(b,a)$.

### 5.2 Transition structure

Let $h_t = (C^\$_t, T_t, N^{\rm ask}_t, n^{\rm calls}_t)$ be the resource ledger (`RunContext.spent`, `RunContext.calls`, event timestamps). Then

$$s_{t+1}=(I,\,Y^\star,\,\Lambda,\,U,\,W_{t+1}),\qquad W_{t+1}=\begin{cases}W_t & a\in\{\text{ask, retrieve, compute, verify, corroborate, route}\}\\ \mathrm{eff}(W_t,a)\ \text{only if } \mathrm{Gov}(a)\neq\text{deny} & a \text{ a tool write or test run}\end{cases}$$

$I$ and $Y^\star$ are not changed by any action (they are latent constants of the episode), $\Lambda$ and $U$ change on the slow time scale through `Learning` and `Twin.apply`. $W$ changes only through the governor (`governor.py:decide/recheck`, which re-checks at execution time). External side effects (send, publish, spend) are not tools and cannot occur (`governor.py` module docstring). The belief $b_t$ updates by Bayes' rule in the specification; in the code the update is the lattice transition of section 4 plus the Beta updates of $b^\Lambda$.

### 5.3 The two verification channels

**Evidence channel $E$.** A procedure $\mathcal V$ is evidence if its output depends on $Y^\star$ through something other than the answering model's belief. Implemented instances:

| Instance | Mapping | What it confirms |
|---|---|---|
| independent recomputation of a number or schedule | `kernel/solvers.py:check`, `kernel/agents.py:verify` (`independent recomputation`, `agrees with the local computation`) | answer equals a deterministic solver's value, within $10^{-3}$ relative for model answers |
| confined execution against tests | `kernel/agents.py:check_program`, `write_tests` | code passes tests *written by a different model from the request alone* (`pick_tester`). Test strength bounds sensitivity. |
| quotation found in the file | `kernel/agents.py:check_cited` (read again through the jail) | a cited quote exists in a file the model was shown |
| record support | `horizon/verify.py:match` | `sourced`: a record is close by embedding (relevance at least 0.5 of the band) or shares two subject words. Its own docstring: "close in meaning is not the same as saying it". This is the weakest evidence instance and its false-confirm rate is not measured. |
| belief rule | `kernel/agents.py:verify` source `whatif`; `horizon/verify.py` state `computed` | recomputed by exact arithmetic |

**Agreement channel $A$.** Instances:

| Instance | Mapping | Independence by construction |
|---|---|---|
| blind second model | `kernel/agents.py:corroborate`: asks a different model the original question without showing the first answer, compares with `agree()` | different model key. The choice `sorted(others, key=(same suffix as first, key))[0]` prefers a different model string, then alphabetical order. It does not use vendor, family or any estimate of error correlation. |
| anchored second model | `horizon/runtime.py:Runtime.check` with `horizon/verify.py:check_prompt/parse_check`: the second model is shown the *claims* and asked which it disputes | none: the second model sees the first answer's claims. `verify.py` says "agreement is not evidence". |

**Reliability parameters.** For channel $X\in\{E,A\}$ and a single confirm/not-confirm outcome $+$, define sensitivity and false-confirm rate

$$s_X = P(+\mid \text{answer correct}),\qquad f_X = P(+\mid \text{answer wrong}),\qquad \Lambda_X = s_X/f_X.$$

The posterior odds after a confirmation are the prior odds times $\Lambda_X$ (Bayes' rule). The two channels differ in *what the false-confirm event requires*:

- $E$: the checker itself must err on this instance. $f_E=\delta_E$, a property of solver, reader and tests.
- $A$: the second model must err on this instance *and* the comparator must call the two wrong answers equal. $f_A = \gamma\,P(W_2\mid W_1)$ with $W_i$ the error event of model $i$ and $\gamma$ the comparator's agree-on-two-wrong rate (derived in section 6.4).

**Link to `confidently_wrong_v2` (corrected grades, `ANALYSIS.md`).**

| Observation in the study | Reading in this model |
|---|---|
| 95 corroborations, all right (0/95, upper bound 3.9%); 12 local verifications, all right | observed $f_A\le 3.9\%$ and $f_E$ small at the final comparator, on this set |
| 104 disputes: 60 were two right answers the comparator could not match; 23 two wrong or two non-answers; 15 caught a wrong first answer; 6 doubted a right first answer because the second was wrong | the comparator's recall on right pairs is low: $\hat\alpha\approx 95/(95+60)=0.61$ (*recomputed from the counts above*, treating the 60 as right-right pairs as `ANALYSIS.md` states). Sensitivity $s_A$ is therefore about 0.6, and it is the price of keeping $f_A$ near 0. |
| comparator at 51adee2 would have vouched 155: 151 right, 4 wrong (2.6%), "from shared numbers copied from the question" | a comparator-level $\gamma>0$: the two answers were wrong *and equal because both repeated the question*. `agree()` now sets the question's numbers aside. This failure needs no correlation between models. |
| at 51adee2 MAYANK's own solvers vouched for 6 wrong answers ("U+221E" answered "221"), 0 at the fixed commit | $f_E$ is not zero by construction. It is an implementation property that was measurable and fixed. |
| MAYANK's own first answers were confidently wrong 7 times against Haiku's 16; the check stopped all 7; MAYANK flagged 129 of 240 | the process traded sensitivity for $f$: vouching only on $E$ or blind-$A$ confirmation. The cost is doubt on right answers (section 6.2). |
| Sonnet alone: 1 of 211 unhedged answers wrong | a single model's own abstention behaves like a channel with high $s$ and low $f$ on this set. `ANALYSIS.md` reports that MAYANK is not shown safer than Sonnet. |

**Recomputed correlation of model errors** (exploratory, post hoc, 240 tasks, "content-wrong" = class `wrong` or `flagged_wrong`, regraded):

| pair | both wrong | only first | only second | neither | marginals | expected both if independent | $\phi$ | Fisher one-sided $p$ |
|---|---|---|---|---|---|---|---|---|
| Haiku, Sonnet | 5 | 32 | 8 | 195 | 0.154, 0.054 | 2.0 | 0.153 | 0.034 |
| Haiku, Haiku told to say when unsure | 28 | 9 | 11 | 192 | 0.154, 0.163 | 6.0 | 0.688 | $5\times10^{-20}$ |

So $\hat P(W_{\rm Sonnet}\mid W_{\rm Haiku})=5/37=0.135$ against the marginal 0.054, a factor 2.5. The second row shows that changing the prompt of one model barely decorrelates its errors. Caveats: five joint errors; the set is built around hard categories (letter counts, historical offsets, factoring) so $\phi$ is not a population value; the grader was corrected after the data were read.

## 6. Decision-theoretic results

Notation for a single answering decision. $q=P(\text{answer correct}\mid b)$. Payoffs on one scale: $R$ for a correct answer shown with confidence, $-L$ for a wrong answer shown with confidence ($L\ge0$), $A$ for abstaining or flagging (the user gets a flagged answer or none). Check costs $c_v$.

### 6.1 Abstention threshold

**PROPOSITION 1 (answer versus abstain).** If $R+L>0$, then $\mathrm{EU}(\text{answer})\ge \mathrm{EU}(\text{abstain})$ if and only if
$$q\;\ge\;\tau\;:=\;\frac{A+L}{R+L}.$$
*Proof.* $\mathrm{EU}(\text{answer})=qR-(1-q)L=q(R+L)-L$, and $\mathrm{EU}(\text{abstain})=A$. The inequality $q(R+L)-L\ge A$ rearranges to $q\ge (A+L)/(R+L)$ since $R+L>0$. $\square$

*Consequences, all one-line.* $\tau$ increases in $L$ and in $A$ and decreases in $R$. If $A\ge R$ then $\tau\ge1$: never answer (abstaining is at least as good as the best possible answer). If $L=0$ then $\tau=A/R$: the user-preference-free rule "answer if it is probably better than a flag". Writing the confident-wrong penalty as a multiple $L=\lambda R$ with $A=0$ gives $\tau=\lambda/(1+\lambda)$, so $L=19R$ is the price at which a 95% posterior is break-even.

*Mapping.* `PARTIAL`. `decide.utility` is $Rp-\lambda_\$c-\lambda_t t-\lambda_r\,\text{risk}$, where `risk` is a per-plan constant (`Routing.run`, `p["risk"]`). There is no term for $-L\,\mathbb 1[\text{vouched wrong}]$ and no value $A$. The *effective* $\tau$ of the current system is therefore not a parameter; it is the lattice rule "vouch only on $E$ or blind-$A$ confirmation" (section 5.3), whose implied $L/R$ is large. The corrected study gives the observable consequence: 0 vouched wrong of 107 and 129 of 240 flagged.

### 6.2 When a check is worth running

**PROPOSITION 2 (value of a check).** Let $g(q)=\max\{q(R+L)-L,\ A\}$. A check with outcomes $\pm$, $P(+)=\pi\in(0,1)$, posteriors $q_\pm$ (so $\pi q_++(1-\pi)q_-=q$), has value
$$\mathrm{VOI}=\pi g(q_+)+(1-\pi)g(q_-)-g(q)\;\ge 0,$$
and $\mathrm{VOI}>0$ if and only if $q_-<\tau<q_+$. The check is worth running iff $\mathrm{VOI}>c_v$. With $s,f$ as in 5.3, $q_+=\dfrac{qs}{qs+(1-q)f}$, $q_-=\dfrac{q(1-s)}{q(1-s)+(1-q)(1-f)}$, $\pi=qs+(1-q)f$.
*Proof.* $g$ is the maximum of two affine functions, hence convex, and is affine on $[0,\tau]$ and on $[\tau,1]$ with slopes $0$ and $R+L>0$, so it has a strict kink at $\tau$. Jensen's inequality gives $\mathrm{VOI}\ge0$. Equality holds iff $g$ is affine on the convex hull of $\{q_-,q_+\}$, which for a function with one strict kink happens iff the hull does not contain $\tau$ in its interior, i.e. iff not ($q_-<\tau<q_+$). The posterior formulas are Bayes' rule with $P(+\mid\text{correct})=s$, $P(+\mid\text{wrong})=f$. $\square$

*Reading.* A check changes a decision only if it can move $q$ across $\tau$ in both directions. A check with $\Lambda_X=s/f$ near 1 has $q_+\approx q$ and so $\mathrm{VOI}\approx0$ however cheap it is. The kernel's `corroborate` trigger does not look at $q$; it fires on every short unchecked model answer when `--check` is set. *Mapping:* `NOT IMPLEMENTED` (no $q$, so no VOI for verification). `decide.clarify` is the only VOI computation in the code.

### 6.3 Clarification threshold in the code

**PROPOSITION 3 (the kernel's clarify rule in closed form).** `decide.clarify(probs, w, partial)` with $k\ge2$ interpretations, normalised probabilities $p_i$, $p_{\max}=\max_i p_i$ and $\kappa=\texttt{partial}\in[0,1)$ asks if and only if
$$p_{\max}<1-\frac{c_a}{1-\kappa},\qquad c_a=\texttt{ask\_cost}.$$
With the defaults $\kappa=0.25$, $c_a=0.18$ this is $p_{\max}<0.76$. If $c_a\ge1-\kappa$ it never asks.
*Proof.* The utility matrix is $u_{ij}=1$ if $i=j$ and $\kappa$ otherwise. `value_of_information` returns $\sum_s p_s\max_a u_{sa}-\max_a\sum_s p_su_{sa}$. Every row's maximum is 1 (as $\kappa<1$), so the first term is $\sum_sp_s=1$. For action $a$: $\sum_s p_su_{sa}=p_a+\kappa(1-p_a)$, maximised at $a=\arg\max p$, giving $\kappa+(1-\kappa)p_{\max}$. So $\mathrm{VOI}=(1-\kappa)(1-p_{\max})$, and the code asks iff $\mathrm{VOI}>c_a$. $\square$ (Also checked numerically against the code at $p_{\max}\in\{0.5,0.7,0.75,0.77,0.9\}$, scratch `a07/sim.py`.)

*Findings from this.* (i) The rule uses one parameter pair that is not estimated from users: $\kappa=0.25$ is "partial credit for the wrong reading" and $c_a=0.18$ is a constant. (ii) The compiler's gate asks when $p_{\max}<0.6$ or the margin is under 0.2 (`intent_compiler.py:GOAL_MIN_P, GOAL_MIN_MARGIN`). Under Proposition 3 with $\kappa=0.25$, 0.6 corresponds to $c_a=0.3$. So the kernel and the compiler embed two different implicit attention prices. (iii) In `Routing.run` the `clarify` plan's utility is $\max(\mathrm{eu},\ \mathrm{voi}+0.5\,[\text{conflicts}])-0.5c_a$, a third formula. Whether the three can be made consistent is OPEN QUESTION Q4. (iv) The "probabilities" fed to `clarify` in the kernel are a smoothed softmax over task-class cue scores (`kernel/agents.py:Intent.run`), not a posterior over intents, so Proposition 3 optimises with respect to a heuristic belief.

### 6.4 Why two correlated models agreeing bounds error less than independent evidence

Setup for a blind second model and a comparator. Let $W_i\in\{0,1\}$ be "model $i$ answers wrong" with $\varepsilon_i=P(W_i=1)\in(0,1)$, $\sigma_i=\sqrt{\varepsilon_i(1-\varepsilon_i)}$, $\rho=\mathrm{corr}(W_1,W_2)$ on the task distribution. Let $\pi_{WW}=P(W_1=W_2=1)$ and $\pi_{CC}=P(W_1=W_2=0)$. Comparator behaviour (assumption A1): it declares *agree* with probability $\alpha$ on a right-right pair, with probability $\gamma$ on a wrong-wrong pair, and with probability $0$ on a right-wrong pair, each independently of everything else given the pair type. A1 is a modelling assumption. `ANALYSIS.md` reports 6 cases where a right first answer was doubted because the second was wrong (consistent with the third clause) and a measured $\hat\alpha\approx0.61$, $\hat\gamma$ not separately estimated.

**PROPOSITION 4 (vouching by agreement).** Under A1:

(a) $P(\text{vouched}\wedge\text{wrong})=\gamma\,\pi_{WW}$ and $\pi_{WW}=\varepsilon_1\varepsilon_2+\rho\,\sigma_1\sigma_2$, with $\pi_{WW}\le\min(\varepsilon_1,\varepsilon_2)$. For equal marginals $\varepsilon$, $\pi_{WW}/(\varepsilon^2)=1+\rho\,\dfrac{1-\varepsilon}{\varepsilon}$.

(b) $P(\text{wrong}\mid\text{vouched})=\dfrac{\gamma\pi_{WW}}{\alpha\pi_{CC}+\gamma\pi_{WW}}$, with $\pi_{CC}=1-\varepsilon_1-\varepsilon_2+\pi_{WW}$. If $\varepsilon_1+\varepsilon_2\le1$ this is non-decreasing in $\pi_{WW}$, hence in $\rho$.

(c) The likelihood ratio of an *agree* outcome is $\Lambda_A=\dfrac{\alpha\,\varepsilon_1\,\pi_{CC}}{\gamma\,(1-\varepsilon_1)\,\pi_{WW}}$, and if $\varepsilon_1+\varepsilon_2<1$ it is strictly decreasing in $\pi_{WW}$.

(d) Compare with an evidence check $E$ whose false-confirm event is independent of $W_1$ and has probability $f_E$. Then $P(\text{vouched}\wedge\text{wrong})_E=\varepsilon_1f_E$, and the agreement channel yields a smaller joint error than the evidence channel iff
$$\gamma\,P(W_2=1\mid W_1=1)\;<\;f_E .$$

*Proof.* (a) For Bernoulli variables $\mathrm{Cov}(W_1,W_2)=\pi_{WW}-\varepsilon_1\varepsilon_2=\rho\sigma_1\sigma_2$, which gives the identity; $\pi_{WW}\le\min(\varepsilon_i)$ since $\{W_1W_2=1\}\subseteq\{W_i=1\}$. Vouched-and-wrong requires a wrong-wrong pair (right-wrong pairs never agree) and then agreement with probability $\gamma$. For equal marginals divide by $\varepsilon^2$ and use $\sigma^2=\varepsilon(1-\varepsilon)$.
(b) Vouched events: right-right and agree, probability $\alpha\pi_{CC}$; wrong-wrong and agree, probability $\gamma\pi_{WW}$. The ratio follows. Write $x=\pi_{WW}$ and $c=1-\varepsilon_1-\varepsilon_2$, so $\pi_{CC}=c+x$ and the quantity is $h(x)=\gamma x/D$ with $D=\alpha(c+x)+\gamma x$. Then $h'(x)=\gamma\,[D-x(\alpha+\gamma)]/D^2=\gamma\alpha c/D^2$, which is non-negative iff $c\ge0$, i.e. iff $\varepsilon_1+\varepsilon_2\le1$. So (b) is claimed only under that condition (both models mostly right), and then $h$ is non-decreasing in $x$, hence in $\rho$ because $x=\varepsilon_1\varepsilon_2+\rho\sigma_1\sigma_2$ is increasing in $\rho$.
(c) $P(\text{agree}\mid W_1{=}0)=\alpha P(W_2{=}0\mid W_1{=}0)=\alpha\pi_{CC}/(1-\varepsilon_1)$, and $P(\text{agree}\mid W_1{=}1)=\gamma\pi_{WW}/\varepsilon_1$. The ratio is the formula. Writing $x=\pi_{WW}$: $\Lambda_A\propto(c+x)/x=1+c/x$, strictly decreasing in $x$ iff $c>0$.
(d) $\gamma\pi_{WW}<\varepsilon_1f_E\iff\gamma\pi_{WW}/\varepsilon_1<f_E$, and $\pi_{WW}/\varepsilon_1=P(W_2{=}1\mid W_1{=}1)$. $\square$

*Corollary.* Independence ($\rho=0$) gives $P(\text{vouched}\wedge\text{wrong})=\gamma\varepsilon_1\varepsilon_2$, and the penalty for correlation is the factor $1+\rho(1-\varepsilon)/\varepsilon$ (equal marginals). Arithmetic only: for $\varepsilon=0.083$ (Haiku's unhedged error rate) and $\rho=0.15$ (the recomputed $\phi$ used as a stand-in; it is not exactly $\rho$ for unhedged errors) the factor is about $2.7$.

*What this does and does not show.* It shows that the agreement channel's reliability is controlled by the *conditional* error rate $P(W_2\mid W_1)$, not by $\varepsilon_2$, and that an evidence channel is better exactly when its own error is below $\gamma P(W_2\mid W_1)$. It does not show that blind agreement is worse than $E$ in practice: $\gamma$ is small when the comparator is strict (0 of 95 at the final comparator), which is why the corrected study found 0 vouched wrong. It also leaves open whether $f_E$ is independent of $W_1$ when a *model* reads the problem into canonical form before a solver runs (`kernel/solvers.py:from_canonical`, `faithful`, `kernel/agents.py:read_and_solve`): if the same model family reads and answers, $E$ inherits correlation. That is OPEN QUESTION Q1.

### 6.5 Regret of the router's bandit under the code's reward signal

What the code does (`kernel/decide.py:choose_arm`, `kernel/agents.py:Learning.run`, `kernel/core.py:Store.update_arm`). For arm $k$ in context $c$: draw $\tilde\theta_k\sim\mathrm{Beta}(a_k,b_k)$, draw a latency $S_k=\exp(\mathcal N(m_k,\sigma_k^2))/1000$ seconds, and pick $\arg\max_k\ R\tilde\theta_k-\lambda_\$\hat c_k-\lambda_tS_k$, with $\hat c_k$ a running mean cost. After the run, update $(a,b)$ by $\mathbb 1[\texttt{ver["ok"]}]$, where `ok` means *an independent check confirmed the result*.

**IMPORTED (Agrawal and Goyal 2012; Kaufmann, Korda and Munos 2012).** For Bernoulli rewards with Beta priors, Thompson sampling on $\tilde\theta$ alone has expected regret $O(\log T)$. I have not re-proved it here and I have not checked that every condition holds for this deployment.

**PROPOSITION 5 (the latency draw makes exploration non-vanishing).** Fix arms 1 and 2 with true utility gap $\Delta=u_1-u_2>0$, where $u_k=R\theta_k-\lambda_\$c_k-\lambda_t\mathbb E S_k$. Suppose the state stays in a compact set: $\sigma_k\in[\sigma_{\min},\sigma_{\max}]$ with $\sigma_{\min}>0$ (the code clamps $\sigma\ge10^{-3}$), $m_k$ and $\hat c_k$ bounded. Then there is $\delta>0$, not depending on the history, such that $P(\text{pick arm 2}\mid\text{history})\ge\delta$ every round, and the expected regret over $T$ rounds is at least $\delta\Delta T$.
*Proof.* Arm 2 is picked iff $R\tilde\theta_2-\lambda_\$\hat c_2-\lambda_tS_2>R\tilde\theta_1-\lambda_\$\hat c_1-\lambda_tS_1$. Since $\tilde\theta_k\in[0,1]$, $R(\tilde\theta_2-\tilde\theta_1)\ge-R$, so it suffices that $\lambda_t(S_1-S_2)>K:=R+\lambda_\$|\hat c_1-\hat c_2|$. The latencies $S_1,S_2$ are independent log-normals with support $(0,\infty)$. For any parameters, $P(S_1>s_0+K/\lambda_t,\ S_2<s_0)>0$ for each fixed $s_0>0$, and this probability is a continuous function of $(m_1,\sigma_1,m_2,\sigma_2,\hat c_1,\hat c_2)$, so on the compact set it has a positive minimum $\delta$. Each round the expected regret is at least $\Delta\cdot P(\text{pick arm 2})\ge\Delta\delta$ (other arms add non-negative regret). $\square$

*Honest size of the effect.* The bound with the default weights is vacuous in practice: $K/\lambda_t\approx100$ s, and $P(S>100\text{s})$ for a 2 s median and $\sigma=0.6$ is around $10^{-10}$. The effect that matters is different and is *computed*, not proved: with the real `choose_arm`, posteriors fully concentrated (n = $10^6$) at the stored *reliable* rates (Haiku 0.7375, Sonnet 0.875), costs per call from the study ($\$0.0008$, $\$0.0243$), and latency log-normals fitted to the stored p50 and p95 (Haiku 4.1 s and 10.7 s, Sonnet 3.9 s and 26.3 s; fitted $\sigma=0.58, 1.15$), the code picks Haiku in 14.5% of 100,000 draws although Sonnet has the larger expected utility ($0.750$ against $0.687$). The per-round expected regret is then $\approx0.145\times0.063=0.009$ forever, because the latency term is sampled from the *predictive* distribution, which does not shrink with data, rather than from the posterior of the *mean*. That is a design departure from Thompson sampling (which samples the posterior of each parameter). The simulation is an illustration under stated fitted parameters, not a measurement of the deployed router (that `confidently_wrong_v2` ran through `Routing.run` is checked in section 11).

**PROPOSITION 6 (reward dilution by checkability).** Suppose that in context $c$, for every arm, a model answer is correct with probability $\theta_k$ and is independently checkable by a solver with probability $v\in[0,1]$ (the same for all arms, since arms answer the same instance distribution), and the reward is $\mathbb 1[\texttt{ok}]=\mathbb 1[\text{correct}\wedge\text{checked}]$. Then $\mathbb E[\text{reward}_k]=v\theta_k$, the Beta posterior mean converges to $v\theta_k$, and in the limit the bandit prefers the more accurate, more expensive arm 1 over arm 2 iff
$$v\;>\;v^\star=\frac{\lambda_\$(c_1-c_2)+\lambda_t(\mathbb ES_1-\mathbb ES_2)}{R\,(\theta_1-\theta_2)}.$$
For $v=0$ the reward is identically 0 for every arm and selection is by cost and latency alone.
*Proof.* By independence $P(\text{correct}\wedge\text{checked})=\theta_kv$. The limiting index utility is $Rv\theta_k-\lambda_\$c_k-\lambda_t\mathbb ES_k$; arm 1 has the larger value iff $Rv(\theta_1-\theta_2)>\lambda_\$(c_1-c_2)+\lambda_t(\mathbb ES_1-\mathbb ES_2)$. $\square$

*Code facts behind the premises.* (i) `verify()` for `source == "model"` sets `independent=True` only when a local solver solved the problem (`m.get("solved")`). Otherwise `ok=False`, `unchecked=True`. (ii) `corroborate` returns `{**v, ...}`; it sets `corroborated` or `disputed` but never `ok`, so *agreement never enters the bandit reward*. (iii) `Learning.run` calls `update_arm(..., bool(ver["ok"]), ...)`. (iv) `decide.check_rate` already gives an unchecked `model` plan a 1:4 prior, i.e. the code knows such plans rarely end "verified".

*Numbers (illustrative arithmetic, same fitted parameters as above):* $\lambda_\$\Delta c=2\times0.0235=0.047$, $\lambda_t\Delta\mathbb ES=0.01\times2.77=0.028$, $R\Delta\theta=0.1375$, so $v^\star\approx0.54$. If fewer than about 54% of a class's questions are solver-checkable, the converged bandit prefers Haiku, with the accuracy difference measured on the study's reliable rates.

**PROOF OBLIGATION P-B (regret with the true reward).** State and prove a regret bound for the code's index policy against the benchmark $\max_k\{R\theta_k v-\ldots\}$ with non-stationary $v$ (checkability varies by instance), a coarse context (class only), and a latency term sampled from the predictive distribution. Proposition 5 gives a floor; no upper bound is proved here. **OPEN QUESTION Q2:** whether the benchmark should be correctness (what the user wants) or verified success (what the learner sees). Proposition 6 shows they diverge when $v<v^\star$.

## 7. Costs, constraints, objective

### 7.1 Costs

| Cost | Symbol | Mapping |
|---|---|---|
| dollars | $C^\$$ | `IMPL` `RunContext.spent` (from `meta["cost_usd"]`); per-agent `Budget(seconds, model_calls, usd, retries)` in `kernel/core.py` `Spec`; `decide.Weights.per_usd=2.0` |
| latency | $T$ | `IMPL` `RunContext.emit` timestamps, `Store.record_duration`, `decide.simulate` ($p_{50},p_{95}$ per plan); `Weights.per_second=0.01` |
| user attention | $N^{\rm ask}$, approvals | `PARTIAL` one scalar per interruption `Weights.ask_cost=0.18`; approvals are counted in the governor and ledger but not priced; no session-level fatigue model |
| orchestration | $n_{\rm agents}$ | `IMPL` `Weights.per_agent=0.03` (`decide.py:coalition`) |
| tokens and egress exposure | $\tau^{\rm tok}$, $\rho_s$ | `IMPL` `Engine.select_context` budget in tokens and `docs/RESEARCH.md` 3.1 priced exposure; the policy ranks by value per token |

### 7.2 Constraints

$$\mathbb E\Big[\textstyle\sum_t c^\$_t\Big]\le B^\$,\quad T\le B^T,\quad P(\text{consequential action without authority})=0,\quad \text{egress}\subseteq\text{grants}.$$

| Constraint | Mapping |
|---|---|
| budget | `IMPL` as a hard cutoff, not an expectation: `RunContext.ask` refuses when `used >= spec.budget.model_calls or spent >= spec.budget.usd`; per-agent seconds timeout in `core.run_graph` |
| risk and approval | `IMPL` `risk.py:assess_write/assess_run` (low, medium, high from facts about the change); `governor.py:Governor.decide` (read and note execute; write and test run need approval except under an autonomy grant whose ceiling covers the level; high always asks; unknown risk is high; test-config files always ask); `recheck` re-evaluates at execution; `kernel/agents.py:Security`, `Kernel._caution` (a model's reading can add caution, never remove it); `intent_compiler.py:gate` |
| egress | `IMPL` `sovereignty/egress.py:EgressGuard.check/filter` (secret, secret content, stale, unconfirmed instructions, deleted ancestor, ledger grant by vendor), applied before the selection policy in `engine.py:select_context`; `Engine.authorized_vendors`; every decision hash-chained in the audit log |
| capability protection | `PARTIAL` growth goals restrict modes (`assist.py:AssistPolicy.eligible`, `modes.py:resolve`); `docs/RESEARCH.md` 3.1 calls this a constraint, not a weight |

Because the code enforces these as hard checks with fixed weights, the fixed $\lambda$'s are Lagrange multipliers chosen by hand. **IMPORTED (Altman 1999, constrained MDPs):** for a finite CMDP with a strictly feasible policy, an optimal policy is optimal for the Lagrangian at some multiplier. Whether this deployment satisfies the finite-state hypotheses is not established here (PROOF OBLIGATION P-C).

### 7.3 Unified objective

Let a trajectory end with answer label $\ell$, delivered artefact $Z$, and let $\mathbb 1_{\rm ok}$ denote the event that the user's done-when conditions $\mathcal D$ hold for $Z$. The seven terms:

$$\boxed{\;J(\pi)=\mathbb E_\pi\Big[\underbrace{w_C\,\mathbb 1_{\rm ok}}_{1\ \text{completion}}+\underbrace{w_F\,F(Z,I)}_{2\ \text{intent fidelity}}+\underbrace{w_H\,\Delta H}_{3\ \text{capability}}-\underbrace{(\lambda_\$C^\$+\lambda_tT+\lambda_aN^{\rm ask}+\lambda_g n_{\rm agents})}_{4\ \text{efficiency}}-\underbrace{L\,\mathbb 1[\text{vouched}\wedge\text{wrong}]-w_B\,\mathrm{Brier}}_{5\ \text{epistemic reliability}}-\underbrace{\lambda_r\,r(\pi)}_{6\ \text{safety, priced part}}+\underbrace{w_P\,P(Z;U)}_{7\ \text{personalisation}}\Big]\;}$$

subject to the section 7.2 constraints, with safety and egress as hard constraints (the priced $\lambda_r r$ only ranks plans that pass them) and growth-goal modes as a constraint on $\pi$.

| Term | Definition | Mapping |
|---|---|---|
| 1 completion | $P(\mathbb 1_{\rm ok})$ | `PARTIAL` `decide.utility` $Rp$ with $p$ the Beta/Monte-Carlo probability of a verified end (`decide.simulate`, `Prediction`). The measured signal is "verified", not "done-when satisfied" (Proposition 6). |
| 2 intent fidelity | $F$ = agreement between what was done and the outcomes in $I$, including outcomes that must not be dropped or invented | `PARTIAL` `intent_compiler.py:preserve`, `_keep_to_the_request`, `requested_actions` (request actions are kept as outcomes); `solvers.py:faithful`; paired human-protocol evals under `experiments/` (the repository history reports selective clarification not shown better than direct, first pass 17/24 against 18/24, and that every arm misses about half the needed questions; I did not re-read those results). No runtime estimate of $F$. |
| 3 capability | $\Delta H$ = change in the user's *unassisted* skill, measured by probes, not by assisted success | `NOT IMPLEMENTED` as a measurement. Implemented levers: `LEARN` mode directive (`modes.py`), growth goals (`twin.py`: `FAILURE_RATE_FOR_GROWTH_GOAL`, `MIN_VERIFIED_FOR_GROWTH_GOAL`), self-checks with calibration (`beliefs.py:record_selfcheck, selfcheck_calibration`), amplify calibration. `docs/RESEARCH.md` 5.5 (G3) plans the capability test. |
| 4 efficiency | linear prices | `IMPL` `Weights` and `decide.utility` |
| 5 epistemic reliability | $L\,\mathbb 1[\text{vouched wrong}]$ and calibration | `PARTIAL` calibration: `decide.brier/calibrate`, `beliefs.py:calibration`. Vouched-wrong loss: only as a measurement in `kernel/cw2.py` (metric `vouched_wrong`), not as a runtime price (Proposition 1). |
| 6 safety | constraint plus $\lambda_rr$ | `IMPL` constraint (section 7.2); `Weights.per_risk=0.5` times plan risk |
| 7 personalisation | $P(Z;U)$, with guard that the reward must not be approval | `PARTIAL` `feedback.py:reward_from_signals` (verified outcome dominates; ratings can never raise a verified failure; weights fixed and printed), `AssistPolicy`, twin. `feedback.py` explains why approval is the weakest and most dangerous signal; so $P$ is deliberately defined from verified outcome, corrections and re-asks. |

**OPEN QUESTION Q3 (identifiability of the weights).** The $w$'s and $\lambda$'s are on one scale only by convention. `docs/RESEARCH.md` 3.6 argues the user should choose the Q/H/R trade-off per task type and the Pareto front be reported. `decide.pareto` implements the front over $(p,\text{ms},\text{cost},\text{risk})$ for plans. A principled choice of $w_H$ and $L$ needs elicited user preferences; nothing in the code does that.

## 8. Mechanisms, testable hypotheses, and the experiment that tests each

Pre-registration discipline: each experiment states its metric and decision rule. Anything that needs a paid model call is marked PAID and is not run by this agent. The study's replication set (240 fresh frozen tasks) is the proper held-out set; the current 240 were read before regrading and must not be reused to confirm.

| # | Mechanism | Hypothesis (falsifiable) | Experiment and decision rule | Cost |
|---|---|---|---|---|
| H1 | Correlated errors weaken agreement (Prop. 4) | For model pairs within one vendor, $P(W_2\mid W_1)\ge 2\,\varepsilon_2$; across vendors the ratio is below 1.5. Hence vouched-wrong by blind agreement is higher within a vendor | Stage 1, free: on stored rows of every available arm pair compute $\hat\rho$, $P(W_2\mid W_1)/\varepsilon_2$ with bootstrap CI (the recomputed Haiku-Sonnet ratio is 2.5, $p=0.034$, post hoc). Stage 2 (PAID): replication set with a third model from another vendor as second opinion; reject H1 if the within-vendor and across-vendor ratios differ by less than 0.5 with CI excluding 1 | stage 1 free |
| H2 | Evidence beats agreement at the same cost (Prop. 4d) | On solver-checkable classes, $\hat f_E<\hat\gamma\,\hat P(W_2\mid W_1)$ | On stored answers: apply the solver path and the agreement path to every wrong first answer; compare false-confirm counts with exact binomial CIs. Needs more wrong answers than the 16 Haiku errors, so run on the replication set. Reject if the interval for $f_E-\gamma P(W_2\mid W_1)$ includes 0 and is positive on the upper side | free on stored; PAID for replication |
| H3 | Abstain-by-threshold is cheaper than agreement-by-default (Prop. 1, 2) | A policy that vouches iff a calibrated $\hat q\ge\tau$ achieves the same vouched-wrong rate as MAYANK (0 of 107, UB 3.5%) while flagging fewer than 129 of 240 | Fit $\hat q$ (logistic on: solver-checked flag, agreement flag, class, answer length, self-hedge) on the dev split only; evaluate on the frozen replication set with a risk-coverage curve and area under it; compare at matched vouched-wrong. Reject if coverage at matched risk is not higher than MAYANK's 107 vouched of 240 | PAID (replication) |
| H4 | Predictive latency draw never stops exploring (Prop. 5) | Replacing $S_k$ by its posterior-mean latency draw ($\sigma_k/\sqrt{n_k}$) lowers the share of picks of the dominated arm at large $n$ from the simulated 14.5% to under 2% without lowering verified success | Offline: replay recorded arm statistics (the `arms` table) through both selectors; then A/B in the harness with paired seeds. Decision rule: non-inferior verified success (margin 2 points) and cost not higher | offline free |
| H5 | Reward dilution (Prop. 6) | In classes with checkable fraction $v<v^\star$ the learned $\hat\theta_k$ differs across arms by less than the true accuracy difference, and selection follows cost; the rank correlation across classes between learned $\hat\theta$ gap and measured accuracy gap is near 0 | Read `arms` from the stores of past runs; compute per class $v$ (share with `ok` possible), the gap in posterior means and the measured accuracy gap on that class. Decision: correlation with CI; reject if $\ge0.5$ | free if stores exist |
| H6 | Anchored second opinion is more correlated (5.3) | The horizon `Runtime.check` prompt (claims shown) confirms wrong first answers at a higher rate than the kernel's blind `corroborate` | Take the study's wrong first answers; run both channels with the same second model (PAID). Decision: McNemar test on false-confirmations | PAID |
| H7 | Comparator strictness is a one-parameter trade of $\alpha$ against $\gamma$ | A comparator that reads bolded finals, reduces worked solutions to results and separates standard from daylight offsets (`ANALYSIS.md` "what follows" 1) raises $\hat\alpha$ from 0.61 to at least 0.85 with 0 new vouched-wrong on the replication set | The stored-answer ablation column already exists in the report at no cost; rerun it on replication answers once collected | free after collection |
| H8 | Fixed corroboration trigger wastes calls (Prop. 2) | Skipping `corroborate` when the first answer's $\hat q$ is below $\tau$ (a check cannot flip it to vouch) or far above it removes at least 30% of second-model calls with no change in vouched-wrong | Log $\hat q$ at the decision point; counterfactual on stored runs: count corroborations where $q_+<\tau$ or $q_-\ge\tau$ | free given $\hat q$ |
| H9 | Two clarify thresholds disagree (6.3) | The $c_a$ implied by the compiler's 0.6 gate (0.30) and the kernel's 0.18 give different ask rates on the same requests; the one nearer the user's revealed cost of interruption lowers total person-time | Replay a request set through both gates, then a within-person comparison of time and success (human protocol exists, `experiments/` eval protocols) | PAID and human time |
| H10 | Mode choice trades completion for capability (7.3 term 3) | For a growth-goal task type, `learn` mode lowers assisted task success by at most 5 points and raises unassisted probe score at 4 weeks relative to `execute`, within person | Within-person crossover with randomised mode and delayed unassisted probes (`docs/RESEARCH.md` G2 and G3); decision on probe delta with a paired test | human study |
| H11 | Personalisation can raise sycophancy | Adding twin or profile context raises the rate of agreeing with a user's wrong claim on leading questions (the study's `leading` category) | Same leading items with and without profile context, one model, paired by item, McNemar | PAID |

**The three most useful** for deciding what to build next are H1 (it changes how a second model is chosen, and stage 1 is free), H4 (a two-line change with an offline test), and H3 (it tells whether a calibrated $q$ is worth building). H5 is next because it is free and checks whether the bandit is learning anything on unverifiable classes.

## 9. Mapping summary

**Implemented (and where the specification is met):** latent classes of models, cost and latency posteriors, Thompson routing, plan-level Monte Carlo, Pareto filter, clarification VOI (closed form, Prop. 3), solver recomputation, confined tests, cited-quote checks, blind and anchored second-model agreement, risk levels and governor, egress filter, forecasts with Brier and held-out calibration, belief log-odds arithmetic, mode bandit.

**Partially implemented:** intent belief (stated or heuristic probabilities), abstention (as rules, not decisions), intent fidelity (compiler checks, human evals, no runtime estimate), attention cost (one constant), personalisation reward (fixed ordering, no preference model), the objective (only terms 1, 4, 6 are priced).

**Not implemented:** a numeric posterior $q=P(\text{correct})$ and everything that needs it (Props. 1, 2 as runtime rules); a decision to abstain with value $A$ and loss $L$; ground-truth model $Y^\star$; user attention budget and fatigue; capability measurement $\Delta H$; learned correlation between models and correlation-aware choice of the second model; a bandit context with difficulty; reward from agreement; a unified scalar $J$.

## 10. Proof obligations and open questions (not proved)

- **P-A.** Optimal policy for the full POMDP has a threshold-in-$q$ structure at the terminal step (follows from Prop. 1) and a myopic-sufficient check rule under what conditions? Counterexamples exist for non-myopic checks when two weak checks each fail to cross $\tau$ but jointly do. PROOF OBLIGATION.
- **P-B.** Regret bound for the code's index policy with checkability-diluted reward (6.5). PROOF OBLIGATION.
- **P-C.** CMDP strong duality for this deployment (7.2). PROOF OBLIGATION; hypotheses not verified.
- **P-D.** $\gamma$ and $\alpha$ as functions of `agree()` rules: bound $\gamma$ by the probability that two wrong answers share a normalised token set, given the answer-space size $K$ (for a uniform wrong-answer distribution one expects $\gamma\approx1/(K-1)$ for numeric answers). No derivation is given. PROOF OBLIGATION.
- **Q1.** Is the solver channel independent of the answering model's error when a model reads the problem into canonical form? OPEN.
- **Q2.** Benchmark for regret: correctness or verified success? OPEN (6.5).
- **Q3.** Elicitation and identifiability of $w_H$, $L$, $\lambda_a$. OPEN.
- **Q4.** Can the three clarification rules (kernel VOI, compiler gate, plan utility) be derived from one cost? OPEN.
- **Q5.** Does a disagreement caused by the comparator (60 of 104) carry any information about $q$? If the right-right disagreements are as informative as wrong-wrong ones, $\Lambda_A$ for a *dispute* is near 1; the code treats a dispute as "do not vouch" regardless. OPEN.

## 11. Measured (offline, free, exploratory)

No model was called and nothing under `src/` was edited. Scripts: `/private/tmp/claude-501/omega/a07/h1_pairs.py`, `/private/tmp/claude-501/omega/a07/h4_sim.py`. Interpreter: `~/projects/contextual-intelligence/.venv/bin/python` (scipy available).

```
cd /private/tmp/claude-501/omega/a07
~/projects/contextual-intelligence/.venv/bin/python h1_pairs.py
~/projects/contextual-intelligence/.venv/bin/python h4_sim.py
```

### 11.1 Did the study run through `Routing.run`?

Yes, on the evidence of the stored rows and the protocol, with one limit. `experiments/confidently_wrong_v2/PROTOCOL.md` line 123 specifies the MAYANK arm as `Kernel.run(instruction, allow_models=True, check=True)`. In `results/test-live/rows.jsonl`, the 240 MAYANK rows record `plan`: `model` 226, `local` 11, `clarify` 3, and `arm_used`: `claude-cli:haiku` 132, `claude-cli:sonnet` 94, none 14. These match `ANALYSIS.md` (Sonnet 94, Haiku 132) and are exactly the fields `Routing.run` writes (`route.plan`, `route.arm`). The limit: I read the protocol and the rows, not the driver script, which is outside the files I was pointed at. Also, `ANALYSIS.md` says "No question carried memory into another". If that includes the arm statistics (I did not check whether the `arms` table was reset), every arm choice in the study was made from the prior and Propositions 5 and 6 about *converged* posteriors would not describe what the study measured.

### 11.2 H1 stage 1: error correlation between arms

**Cross-vendor pairs cannot be formed.** All four arms (`haiku`, `flag`, `sonnet`, `mayank`) answered through `claude-cli`, i.e. one vendor. So the within-vendor versus cross-vendor contrast of H1 is **not testable from stored rows**; it needs a model from another vendor (stage 2, PAID). What the rows allow is "same model, different prompt" against "different model, same vendor".

Definitions as in section 5.3 (regraded classes, 41 changes applied and asserted against the stored originals). $W$ = `wrong` or `flagged_wrong` (content wrong, hedged or not). $n=240$ tasks. Exact tests: Fisher exact (scipy); conditional odds ratio with its exact 95% interval; Clopper-Pearson 95% interval for $P(W_B\mid W_A)$. Exploratory and post hoc: the set was designed around hard categories and read before regrading; nothing here is a pre-registered test, and six pairs are not corrected for multiplicity.

| A | B | relation | both / A only / B only / neither | $\phi$ | $P(W_B\mid W_A)$ [exact 95%] | $P(W_B)$ | cond. OR [exact 95%] | Fisher $p$ (one-sided = two-sided here) |
|---|---|---|---|---|---|---|---|---|
| Haiku | Haiku told to say when unsure | same model, other prompt | 28 / 9 / 11 / 192 | 0.688 | 28/37 = 0.757 [0.588, 0.882] | 0.163 | 52.1 [18.9, 160.7] | $4.6\times10^{-20}$ |
| Haiku | Sonnet | other model, same vendor | 5 / 32 / 8 / 195 | 0.153 | 5/37 = 0.135 [0.045, 0.288] | 0.054 | 3.8 [0.91, 14.1] | 0.034 |
| Haiku-prompted | Sonnet | other model, same vendor | 5 / 34 / 8 / 193 | 0.144 | 5/39 = 0.128 [0.043, 0.274] | 0.054 | 3.5 [0.85, 13.1] | 0.042 |
| Haiku | MAYANK final | router mixture (Haiku 132, Sonnet 94) | 25 / 12 / 22 / 181 | 0.516 | 25/37 = 0.676 [0.502, 0.820] | 0.196 | 16.8 [7.0, 42.4] | $1.4\times10^{-12}$ |
| Haiku-prompted | MAYANK final | router mixture | 25 / 14 / 22 / 179 | 0.494 | 25/39 = 0.641 [0.472, 0.788] | 0.196 | 14.3 [6.1, 34.6] | $8.9\times10^{-12}$ |
| Sonnet | MAYANK final | router mixture | 11 / 2 / 36 / 191 | 0.392 | 11/13 = 0.846 [0.546, 0.981] | 0.196 | 28.6 [5.9, 275.9] | $3.3\times10^{-7}$ |

Reading, restricted to what the numbers support:

- Same model with a different prompt is strongly dependent ($\phi=0.69$, odds ratio at least 19). A prompt change does not buy an independent second opinion. This supports using a *different model* for $o^A$, as `corroborate` already does.
- Haiku with Sonnet is positively associated but weakly and with a wide interval ($\phi=0.15$; odds ratio interval 0.91 to 14.1 includes 1 on the conditional-MLE interval while Fisher's $p=0.034$). The point estimate of $P(W_{\rm Sonnet}\mid W_{\rm Haiku})$ is 2.5 times Sonnet's marginal, but the exact interval [0.045, 0.288] contains the marginal 0.054. So the data neither establish nor exclude correlation of this size; the earlier statement in section 5.3 stands as exploratory.
- The MAYANK rows are not an independent arm: its answers are Haiku's or Sonnet's by routing, and `flagged_wrong` is counted in $W$. These rows measure overlap with the router's own choices, not model-to-model correlation, and are shown only for completeness.
- Restricting to *unhedged* wrong answers (`wrong` only) is uninformative: Haiku 16, Haiku-prompted 15, Sonnet 1, MAYANK 0 (so $\phi$ is undefined for any pair with MAYANK; Haiku with Sonnet has 0 joint and 1 Sonnet-only error, $p=1$).

**Decision on H1 stage 1:** the cross-vendor half cannot be evaluated offline. The same-model-prompt half is supported. The other-model half is inconclusive at this sample size.

### 11.3 H4: does drawing latency from its posterior mean remove the persistent exploration?

This is a **simulation, not the deployed router.** It imports the real `pcim.kernel.decide.choose_arm` and `Weights` (default weights) from the checkout. The environment and the learner's statistics are simulated in `h4_sim.py`, and the learner state mirrors `Store.update_arm` (Beta on success, running mean cost, Welford on log latency) and `RunContext.arm_views` (default $\sigma=0.6$ until two latency observations). True parameters are the fitted values of section 6.5: Haiku $\theta=0.7375$, $\$0.000802$/call, log-normal $(\ln 4145\text{ ms},\ \sigma=0.58)$; Sonnet $\theta=0.875$, $\$0.02427$/call, $(\ln 3946,\ \sigma=1.15)$. These use the study's *reliable* rate as success, i.e. they assume every answer is checkable ($v=1$); they say nothing about Proposition 6. True utilities: Haiku 0.6869, Sonnet 0.7497, gap 0.0628, so Sonnet is the best arm.

Variants: **current** passes the learner's empirical $\sigma$ to `choose_arm` (latency drawn from the predictive distribution). **mean-latency** passes $\sigma/\sqrt{n_{\rm lat}}$ (the standard error of the mean log latency), so `choose_arm` itself is unchanged and the draw uses the posterior of the mean. 20 seeds (0 to 19), 5000 rounds each. Pseudo-regret is the gap times the number of picks of the dominated arm.

| variant | share of picks of Haiku in the last 1000 rounds: mean, sd, min to max | cumulative pseudo-regret over 5000 rounds: mean, sd, min to max |
|---|---|---|
| current | 0.143, 0.021, 0.100 to 0.178 | 50.0, 13.8, 28.8 to 78.5 |
| mean-latency | 0.003, 0.003, 0.000 to 0.009 | 8.1, 7.7, 0.57 to 32.9 |

Also, with posteriors held fixed at $n=10^6$, the current variant picked Haiku in 14.5% of 100,000 draws (section 6.5). The simulated persistent exploration is therefore not an artefact of a short horizon: it is flat at about 14% in the current variant and about 0.3% in the mean-latency variant over 20 seeds with no seed above 0.9%.

Limits. (i) One fitted pair of arms, one cost and latency regime; the result is about the structure of the draw, and the size depends on the Sonnet latency spread. (ii) Latency is the only difference between the variants, success is simulated as checkable, and no non-stationarity is simulated. (iii) The mean-latency variant could lock onto the cheaper arm if early success draws mislead; in these 20 seeds it did not (maximum late share 0.009), which is not a guarantee. (iv) Whether the deployed router has the same behaviour depends on its store contents, which may have been fresh per question in the study (unchecked, 11.1). H4's A/B on the deployed path remains to be run and is not claimed.

**Decision on H4 (simulation only):** supported in simulation. The 2-point non-inferiority check on verified success against the deployed router is untested.
