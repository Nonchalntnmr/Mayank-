# 08 Bayesian machinery: what is implemented, whether it is right, whether the numbers are calibrated

Agent 08, repository `alter-omega`, branch `omega/integrate` (10b6d73). Read-only except this file. No model was called. Every number below
comes from code I ran: the repository's own functions where possible, otherwise small numpy simulations with the seeds given.
Scripts are in `/private/tmp/claude-501/omega/a08/` (not in the repository): `sim_bandit.py`, `sim_blr.py`, `sim_cal.py`, `kern.py`, `misc.py`,
`misc2.py`, `real.py`, `intent.py`, `route2.py`, `extra.py`. All run with `PYTHONPATH=src PCIM_EMBEDDER=hashing-512` (`route2.py` also once with the
MiniLM embedder, offline). Paths are relative to the repository root; `file:line` is at 10b6d73.

## 0. Summary

There are seven uncertainty mechanisms. Four are genuine Bayesian updates, two are supervised or hand-set probabilities, and one is a
model's own stated number.

| # | Mechanism | Where | Kind | Verdict |
|---|---|---|---|---|
| M1 | Model arms: Beta posterior per (task class, model), Thompson sampling | `kernel/decide.py:53`, `kernel/core.py:241`, `kernel/agents.py:1448` | Beta-Bernoulli | Conjugacy correct. **Reward is the wrong signal** (unchecked = failure). No forgetting. |
| M2 | Success forecast per plan, calibration refit | `kernel/decide.py:147-175`, `kernel/agents.py:1498` | Beta mean + binned shrinkage | Forecast is a proper posterior mean. **The refit is fitted to the wrong object** (published, already corrected, forecasts). |
| M3 | Bayesian linear value model of context | `policy/learned.py:196-205`, `engine.py:460`, `horizon/runtime.py:444` | Gaussian conjugate (known sigma^2) | Algebra correct. **One interaction can be counted many times.** Shown sd is mostly noise, not belief. No drift handling by default. |
| M4 | Assist-mode bandit | `assist.py:69-85` | Beta with fractional reward | Quasi-Bayesian, same issues as M1/M3. Minor. |
| M5 | Learned tier estimate and its "confidence" | `routing_learned.py` | Softmax regression, temperature | **Not a posterior.** Calibrated in cross-validation (ECE 0.041), looser on two small outside sets (0.09 and 0.16). |
| M6 | Beliefs (user-stated confidence, evidence, dependencies) | `beliefs.py:81-107` | Log-odds Bayes, noisy-AND | Arithmetic correct for its stated assumptions. **Shared ancestors are double counted.** No resolved data to calibrate on. |
| M7 | Clarification decisions | `kernel/decide.py:122`, `intent_compiler.py:61-63,617-660` | Value of information; thresholds on model-stated p | VOI math correct. Thresholds are on an LLM's self-reported probability, which is informative (AUROC 0.97, n=34) but not calibrated, and unmeasurable for calibration with present data. |

Defects, with evidence (details in section 2 to 8):

1. **M1/M2: the success signal is "ended with an independent check", not "was right".** `kernel/agents.py:1448` updates an arm with `bool(ver["ok"])`.
   A correct answer that nothing could check, or that two models merely agreed on ("corroborated"), counts as a failure. Real kernel, scripted models that are
   always correct, 30 runs: both arms end at Beta(1,16), mean 0.059, and the forecast for the `model` plan decays to 0.029. On the recorded full run of
   104 tasks (`experiments/confidently_wrong/full/rows.jsonl`) the 64 `model`-plan answers were right 63 times and would score 0 successes (posterior mean 0.015 against 0.970).
2. **M2: the calibration refit double applies.** `optimize` (`kernel/agents.py:1498`) fits bands to stored forecasts, which are the already-corrected values,
   then applies the new bands to the raw value. Simulation (overconfidence 0.30, seeds 0-99): Brier 0.2060 against 0.1873 when the raw forecast is stored (floor 0.1849).
3. **M3: no idempotency.** `engine.feedback` (`engine.py:460-467`) updates the posterior on every call. Real engine, one interaction, three feedback calls: `n_updates` 3.
   The stored reward row keeps only the last value.
4. **M3: the displayed belief sd is the predictive sd** (`horizon/runtime.py:454`), which includes observation noise. With the weak prior it goes 1.118 to 0.559 over 200
   updates while the sd of the mean goes 1.000 to 0.251, so the number on screen understates learning by about half at n=200 and the shown mean is not clipped to [0,1].
5. **M3/M1: both posteriors assume stationarity.** Under an abrupt change the greedy linear policy's 90% intervals cover 0.70 of outcomes; the Beta arms' regret doubles.
6. **M6: diamond dependencies are squared.** Belief D resting on A and B, both resting on C: reported 0.5132, joint-probability value 0.6415.

Improvements worth implementing (acceptance tests in section 9): P1 censor unchecked outcomes for arms; P2 discount arms; P3 store the raw forecast and
refit on it; P4 idempotent feedback; P5 show epistemic sd and default forgetting 0.99; P6 exact or flagged shared-ancestor handling in beliefs.

## 1. Notation

Bernoulli outcome $y\in\{0,1\}$. Beta$(a,b)$ with mean $a/(a+b)$. $\mathcal N(\mu,\Sigma)$ Gaussian. Reliability table: bins of the stated probability, mean stated
probability against observed frequency. Brier $=\frac1n\sum(p_i-y_i)^2$. ECE $=\sum_j \frac{n_j}{n}\lvert \bar y_j-\bar p_j\rvert$.

---

## 2. M1: model arms (Thompson sampling over models)

### 2.1 As implemented

State per (context $c$ = task class, arm $k$): $(a,b)$, a log-normal latency (Welford on $\log$ ms) and a running mean cost.

- Prior: $\theta_{ck}\sim\mathrm{Beta}(1,1)$ (`kernel/core.py:237`, the default row).
- Likelihood: $y\mid\theta\sim\mathrm{Bernoulli}(\theta)$.
- Update (`kernel/core.py:244-245`): $a\leftarrow a+y,\ b\leftarrow b+1-y$. Exactly the conjugate rule. No decay, no weights.
- Choice (`kernel/decide.py:53-64`): draw $\tilde\theta_k\sim\mathrm{Beta}(a_k,b_k)$ and $\tilde s_k\sim\mathrm{LogNormal}$, pick
  $$\arg\max_k\ \tilde\theta_k R-\lambda_c\,\bar c_k-\lambda_t\,\tilde s_k,\qquad R=1,\ \lambda_c=2\ \text{per USD},\ \lambda_t=0.01\ \text{per s}.$$
  This is Thompson sampling for the $\theta$ term. Cost enters through its running mean (not sampled), which is fine. Latency is drawn from the observation
  distribution (`lat_sd`), not from the posterior of its mean; with $\lambda_t=0.01$ and seconds-scale latency the term is of order $10^{-2}$ and adds noise rather than bias.

Reward signal. `Learning.run` (`kernel/agents.py:1439-1448`): `ok = ver["ok"] or rec["ok"]`, but the arm is updated with `bool(ver["ok"])` when the
answer's source is `model` or `parts`. `ver["ok"]` is true only when an independent check passed (a local computation agrees, a test passes). Models that were
asked something no checker can settle always return `ok=False`.

### 2.2 Checks

**Conjugacy**: correct. **Double counting**: none in this path (one update per run; `INSERT OR REPLACE` under a lock, `core.py:242`).

**Biased signal (defect 1).** Write $\kappa\in\{0,1\}$ for "a checker could settle it" with $P(\kappa=1)=q$, independent of correctness. The observed success is
$y_{\rm obs}=\text{correct}\cdot\kappa$, so $E[y_{\rm obs}]=q\theta_k$, and the posterior concentrates on $q\theta_k$ instead of $\theta_k$. Two harms:
(a) ranking between arms keeps its order but the gap shrinks by $q$, so identification slows; (b) the cost penalty $\lambda_c c_k$ is not scaled by $q$, so
as $q\to0$ the utility is dominated by cost and the cheapest model wins whatever its quality. If $\kappa$ correlates with the arm (a model that writes shorter, more checkable
answers) the bias is also in the ranking. The correct treatment is censoring: when $\kappa=0$ the outcome is missing, not 0, and $\theta_k$ is updated only on $\kappa=1$ runs
(posterior of $P(\text{correct}\mid\text{checked})$, valid if checkability is independent of correctness given the arm).

Real-code evidence (`/private/tmp/claude-501/omega/a08/kern.py`, `Kernel(Store(None))` with `ScriptedModels`, both arms always correct, `force={"plan":"model"}`):

```
statuses Counter({('answered, unchecked', False): 30})
arms: [('write','sim:a',1.0,16.0,0.059), ('write','sim:b',1.0,16.0,0.059)]
forecasts scored 30 outcomes sum 0 ; plan_record(model) (0, 30) ; check_rate 0.029
```

Recorded run (`real.py` on `experiments/confidently_wrong/full/rows.jsonl`, 104 tasks, plans local 30, model 64, compose 10): of the 64 `model` answers 58 were
`corroborated`, 4 `unverified`, 2 `disputed`, and 63 were actually right. The statuses are the run's recorded status; the arm update would have been 0 successes of 64
(Beta mean 0.015) against 63 of 64 right (0.970). This is inferred from `status != verified`, not read from an arm table, which these rows do not contain.

**Non-stationarity.** Provider models change silently (the repo names versions, `claude-sonnet-5-5`, but a hosted alias can move). The Beta posterior never forgets: after $n$ runs
its effective window is all of them.

### 2.3 Simulations (decision utility, regret in utility units)

Setup (`sim_bandit.py`, real `decide.choose_arm` for the current rule). Three arms with true success $(0.60,0.75,0.90)$, cost USD $(0.0005,0.003,0.015)$, seconds
$(1,2,4)$, default weights, so true utilities are $(0.589,0.724,0.830)$. $T=600$ rounds, 200 seeds (0 to 199), mean cumulative regret (standard error).

Abrupt drift: at $t=300$ the best arm drops from 0.90 to 0.45 (true utility 0.380; "mid" becomes best).

| rule | regret, non-stationary | regret, stationary |
|---|---|---|
| current (no forgetting) | 61.70 (1.21) | 10.38 (0.56) |
| discount $\gamma=0.98$ on $(a-1,b-1)$ | 32.01 (0.62) | 14.11 (0.60) |
| discount $\gamma=0.95$ | 30.37 (0.54) | 19.84 (0.60) |

Unchecked-as-failure, stationary, $q=P(\text{checked})$; "censored" updates only when checked:

| $q$ | current | censored |
|---|---|---|
| 1.0 | 10.38 (0.56) | 10.38 (0.56) |
| 0.5 | 40.36 (1.37) | 16.90 (0.78) |
| 0.2 | 67.11 (1.61) | 29.17 (1.26) |
| 0.1 | 83.39 (1.35) | 40.84 (1.39) |

Censoring halves or better the regret whenever checks are not universal. Discounting is a trade: roughly $+36\%$ regret when nothing changes ($\gamma=0.98$) against
$-48\%$ when something does. Both are small code changes.

---

## 3. M2: plan success forecast and its calibration

### 3.1 As implemented

For plan $m$ with $k$ verified and $n-k$ not verified settled runs (`kernel/core.py:293`):
$$\hat p_m=\frac{a_0+k}{a_0+b_0+n},\quad (a_0,b_0)=\begin{cases}(4,1)&m\in\text{CHECKED\_PLANS}\\(1,4)&m=\text{model}\\(2,2)&\text{else}\end{cases}$$
(`kernel/decide.py:147-152`). This is the posterior mean of a Beta-Bernoulli model and the predictive probability that the next run ends verified. Proper.

Correction (`decide.py:154-179`): bin the pairs $(p_i,y_i)$ into 5 equal bands; per band $j$ with $n_j$ pairs, $\bar p_j$, $\bar y_j$:
$$p'=\mathrm{clip}_{[.01,.99]}\Big(p+w_j(\bar y_j-\bar p_j)\Big),\qquad w_j=\frac{n_j}{n_j+8}.$$
Refit (`kernel/agents.py:1498-1514`): once at least 20 scored forecasts exist, fit on the first 70% of `store.forecasts()`, accept the fit if the Brier of
`apply_calibration(p, new)` on the last 30% beats Brier of `p` by $10^{-4}$.

`Routing` stores the published forecast `forecast = apply_calibration(check_rate(...), cal)` (`agents.py:679-683`) and `Learning` settles it with
`ok = ver["ok"] or rec["ok"]` (`agents.py:1440,1475`).

### 3.2 Checks

**What it forecasts.** "Ends verified", by design (comment at `decide.py:140-142`). That is a forecast of checkability as much as of correctness. Replaying the 104 recorded rows through
`check_rate` in file order (`real.py`; outcome $y$ = status in {verified, grounded, checked, tested}, from `kernel/runtime.py:92`):

- against "ended verified": Brier 0.0053 (base-rate-only 0.2367); the 64 model-plan forecasts average 0.043 against observed 0.000 (reliable, because the target is checkability);
- if the kernel counted correctness instead (same rows, same order, outcome = `mayank_ok`): Brier 0.0437, against 0.0095 for always saying the base rate, and the `model` forecast averages 0.821 against 0.984
  observed (a Beta prior of mean 0.2 climbing slowly). So under that target the forecast is under-confident and worse than the base rate; the two targets give different numbers because the update itself changes.

The number is therefore not the probability that the answer is right. A screen that labels it "chance this is right" would mislead; `kernel/cli.py:144` and `kernel/telemetry.py:107` call it a Brier score of success forecasts, which is accurate only if
"success" is read as "ended verified".

**Defect 2: the refit is fitted to the wrong object.** Let $r$ be the raw forecast and $f_\theta(r)$ the correction in force when it was published. The store keeps
$p=f_\theta(r)$. `calibrate` computes $\delta'_j=\bar y_j-\bar p_j$ of the *published* values, and `apply_calibration` then adds $w_j\delta'_j$ to the *raw* $r$. If the raw forecast is
biased by $\Delta$ and the correction in force removed $w\Delta$, the next fit sees a residual bias $(1-w)\Delta$ and, applied to $r$, replaces the old correction with that smaller one. The
sequence oscillates instead of converging to the fixed point $\theta^\star=w\Delta$. The held-out acceptance test has the same flaw: it applies the new bands to values that already had the old ones.
Two lesser points: `forecasts()` has no `ORDER BY` (`core.py:316`), while the 70/30 split relies on time order, and `INSERT OR REPLACE` (`core.py:287`) moves a re-forecast run's row; and the band edges
create steps of up to $w\lvert\delta\rvert$ in $p'$ at 0.2, 0.4, ...

**Simulation** (`sim_cal.py`, real `optimize`). Raw forecast $r\in\{0.35,0.5,0.65,0.8,0.9\}$ uniform, true success $r-\text{bias}$, $T=600$, refit every 20 runs, Brier over the last 300
runs, 100 seeds (0 to 99), paired difference with standard error:

| overconfidence | uncorrected | current | store raw, fit on raw | paired diff | floor (true prob.) |
|---|---|---|---|---|---|
| 0.15 | 0.2333 | 0.2168 | 0.2119 | 0.0049 (0.0006) | 0.2109 |
| 0.30 | 0.2747 | 0.2060 | 0.1873 | 0.0188 (0.0008) | 0.1849 |

**What the repository reports.** `experiments/mayank_kernel/results.json` `calibration`: 818 forecasts, held-out Brier 0.186 raw, 0.0001 corrected. The file's own note (`RESULTS.md:66`) says every held-out run
succeeded, so the correction only learned "always succeeds"; I agree and add that with a single class of outcomes the reliability table has two non-empty bands (0.4-0.6: n 426, mean 0.50, rate 1.0; 0.8-1.0: n 146, mean
0.89, rate 1.0), which cannot say anything about calibration where tasks fail. Raw run records with stored forecasts and failures do not exist in `experiments/`; the kernel `heldout_v2` set has failures (13/88 ok) but no stored forecasts.

---

## 4. M3: Bayesian linear value model of context (`policy/learned.py`)

### 4.1 As implemented

Prior $\beta\sim\mathcal N(\mu_0,\Sigma_0)$ (`designed_prior`, `policy/prior.py:35`: weights sd 0.05, intercepts sd 0.25, $\sigma^2=0.1$; or a fitted `PopulationPrior`). Likelihood
$r\mid x,\beta\sim\mathcal N(x^\top\beta,\sigma^2)$ with $\sigma^2$ fixed (`prior.noise_var`). State: precision $P$ and $b=P\mu$ (`learned.py:179-184`). Update (`learned.py:196-205`):
$$P\leftarrow P+\frac{xx^\top}{\sigma^2},\qquad b\leftarrow b+\frac{x\,r}{\sigma^2},\qquad \beta\mid\mathcal D\sim\mathcal N(P^{-1}b,\ P^{-1}).$$
Posterior predictive (`horizon/runtime.py:452-455`): $r^\star\mid x\sim\mathcal N\big(x^\top\mu,\ x^\top P^{-1}x+\sigma^2\big)$. Both lines are the exact conjugate results for known $\sigma^2$.

Reward $r$ (`feedback.py:25-55`): verified success 1 (minus 0.175 if corrected), failure 0; otherwise a rating, thumbs or a penalised 1. Fixed weights. In `ContinualLearner`, `greedy=True`:
the policy acts on the posterior mean, no Thompson draw; exploration comes only from variation in candidates.

Forgetting (`learned.py:199-203`): $P\leftarrow\gamma P+(1-\gamma)P_0$, $b\leftarrow\gamma b+(1-\gamma)b_0$ before each update. By induction
$$P_t=P_0+\frac1{\sigma^2}\sum_{s\le t}\gamma^{t-s}x_sx_s^\top,\qquad b_t=b_0+\frac1{\sigma^2}\sum_{s\le t}\gamma^{t-s}x_sr_s,$$
the prior is kept at full weight and only the likelihood is exponentially discounted (a power likelihood). That is the sound "stabilised" form. Default $\gamma=1$ (`learning.py:64`).

### 4.2 Checks

**Conjugacy, variance handling**: correct. Known $\sigma^2$, no hyperprior on it. The offered $\sigma^2$ is a modelling choice (0.1 in the shipped prior, 0.25 in `weak()`); rewards are mostly 0/1, whose
variance is $m(1-m)\le0.25$ and heteroscedastic. Misspecified $\sigma^2$ matters only for the reported interval, since the posterior mean is invariant to a common scale on $(P_0,\sigma^2)$ only if the prior is scaled
with it, which is not done.

**Defect 3: one interaction counted many times** (`engine.py:460-467`). `feedback` calls `reward_from_signals`, `set_feedback` (an `UPDATE` that overwrites, `store.py:721`) and then `learner.update` unconditionally.
Real engine (`misc.py`, `PersonalCI` on a fresh temp directory, default adapter, no model call): one `ask`, three `feedback(rating=5)` calls give `n_updates` 3 and the stored reward row 1.0. The posterior behaves as if
three independent people had judged three interactions. A verdict that is *changed* (worked then did-not-work, via `record_outcome`) accumulates both. The assist bandit (`engine.py:469`) is updated on every call too.

**Repeated identical context.** Even with one update per feedback, the model treats a repeated near-identical $x$ as independent evidence. Real engine, six asks of the same request with rating 5
(`misc2.py`): the sd of $x^\top\beta$ falls 0.642, 0.284, 0.211, 0.176, 0.154, 0.138 over the six updates. This is correct under the stated independence assumption, but the shown sd then measures "how
often it was asked", not "how well it is known".

**Defect 4: what is displayed.** `predictive()` returns $\sqrt{x^\top P^{-1}x+\sigma^2}$ and the mean unclipped. Weak prior, $d=44$, $\sigma^2=0.25$, unit-norm random $x$ (`misc.py` section B, seed 0, 0/1 rewards at rate 0.6):

| n | sd of mean | shown predictive sd |
|---|---|---|
| 0 | 1.000 | 1.118 |
| 5 | 0.954 | 1.077 |
| 20 | 0.815 | 0.957 |
| 100 | 0.381 | 0.629 |
| 200 | 0.251 | 0.559 |

The shown number falls to about 0.56, a floor of $\sigma$ that does not reflect learning. With the shipped `designed_prior`, the starting mean of $x^\top\mu$ for a real context is already 0.971
(`misc2.py`, i=0) before any feedback, above 1 for some $x$, so "how well the context serves you" opens near the ceiling by construction of the prior intercept (0.6) plus summed feature means.

**Coverage under the model and under drift** (`sim_blr.py`; real `BayesLinearPolicy`, `PopulationPrior.weak(d=6, sd=0.5)`, $K=8$ candidates per round, $T=400$, 100 seeds 0 to 99, Gaussian reward
noise sd 0.3 known, greedy action; coverage of the 90% predictive interval from `predictive()` for $t>50$):

| environment | $\gamma$ | regret (se) | coverage |
|---|---|---|---|
| stationary | 1 (default) | 6.14 (0.19) | 0.901 |
| | 0.99 | 6.61 (0.19) | 0.907 |
| | 0.97 | 8.63 (0.22) | 0.916 |
| abrupt change at $T/2$ | 1 | 94.68 (4.96) | 0.700 |
| | 0.99 | 50.65 (2.41) | 0.801 |
| | 0.97 | 26.04 (0.99) | 0.874 |
| | 0.95 | 22.33 (0.67) | 0.899 |
| random walk, sd 0.04 per step | 1 | 46.63 (1.92) | 0.703 |
| | 0.99 | 28.77 (1.05) | 0.782 |
| | 0.97 | 18.84 (0.52) | 0.854 |

With the right $\sigma^2$ and stationary data the interval is calibrated (0.901 against 0.90 nominal), confirming the algebra. Under drift the default $\gamma=1$ covers 0.70. A covariance-inflation
(Kalman random walk, $q=0.02$) variant I also ran was worse than discounting on regret (26.7 stationary) but over-covers (0.96); not recommended as tuned.
Noise misspecification, stationary, $\gamma=1$: assumed noise_var 0.09 (true) coverage 0.901; 0.25 gives 0.994; 0.01 gives 0.418. So a fixed $\sigma^2$ that is too small makes the reported sd badly
overconfident. The shipped prior uses 0.1 with rewards that include 0/1 outcomes (variance up to 0.25 at $m=0.5$).

`designed_prior` weights have sd 0.05, so for a feature sum with $\lVert x\rVert^2=143$ (`misc2.py`), one feedback adds precision about 1430 in direction $x$ against prior precision about 400 per coordinate: the first update moves
$x^\top\beta$ a long way. Not an error; it explains the fast early shrinkage above and means prior scale and feature scale must be tuned together.

---

## 5. M4: assist-mode bandit (`assist.py`)

Per (task, mode): Beta$(1,1)$, update $a\leftarrow a+r$, $b\leftarrow b+1-r$ with fractional $r\in[0,1]$, Thompson draw by `rng.beta` (`assist.py:69-85`). With fractional rewards this is a quasi-likelihood update, not a
posterior; its mean is still a consistent estimator of the mean reward, but the variance is too small by the Bernoulli-to-fractional ratio. It inherits the feedback double counting of defect 3, has no forgetting,
and its reward is the same engineered signal as M3 (an interaction the person did not rate contributes nothing, so unrated modes are not penalised).

---

## 6. M5: the learned requirement estimate (`routing_learned.py`)

Not Bayesian. Multinomial logistic regression, class-balanced, L2 (the grid minimum 0.3 was chosen in every fold), Nesterov gradient descent (`:101-120`), then one temperature $T$ on out-of-fold logits
(`:128-145`): $P=\mathrm{softmax}(z/T)$. Confidence = $\max_k P_k$, shown as `p=0.xx` in the reason line (`:448`). Below a threshold the tier escalates to the higher of the top two.

### 6.1 Reliability

Cross-validation (stored in `src/pcim/data/routing_model.json`, nested 5-fold x 3, n=395 x 3 pooled), MiniLM+hashing head: ECE 0.052 before the temperature, 0.041 after; pooled log loss 0.597.

| bin | n | mean confidence | accuracy |
|---|---|---|---|
| 0.33-0.40 | 12 | 0.382 | 0.083 |
| 0.40-0.50 | 88 | 0.460 | 0.534 |
| 0.50-0.60 | 185 | 0.554 | 0.573 |
| 0.60-0.70 | 172 | 0.648 | 0.669 |
| 0.70-0.80 | 202 | 0.753 | 0.738 |
| 0.80-0.90 | 241 | 0.852 | 0.846 |
| 0.90-1.00 | 285 | 0.950 | 0.930 |

Hashing head (the one used when MiniLM is not configured): ECE 0.053 before, 0.063 after the temperature, so the temperature makes it slightly worse (as the module docstring says).

Outside the training file (`route2.py`: `assess()` as shown to the user, probabilities rounded to 3 dp; 95% bootstrap CI over items, seed 0, 2000 resamples):

| set, head | n | accuracy | mean conf. | ECE (CI) | Brier top-label | Brier multiclass |
|---|---|---|---|---|---|---|
| `heldout.json`, MiniLM | 40 | 0.625 | 0.780 | 0.161 (0.098-0.315) | 0.196 | 0.439 |
| `sealed2.json`, MiniLM | 60 | 0.750 | 0.733 | 0.092 (0.062-0.222) | 0.187 | 0.376 |
| `heldout.json`, hashing | 40 | 0.650 | 0.638 | 0.186 (0.102-0.324) | 0.231 | 0.526 |
| `sealed2.json`, hashing | 60 | 0.667 | 0.644 | 0.118 (0.073-0.247) | 0.221 | 0.479 |

Reading: on `heldout.json` the primary head is overconfident (0.78 against 0.625; bins 0.7-0.8 and 0.8-0.9 hit 0.60 and 0.71), and the CI includes the cross-validation value only at its lower end. On `sealed2.json`
mean confidence 0.733 against accuracy 0.750 is well matched but the top bin (n=10) is 0.80 right at 0.94 stated. With n=40-60 the ECE is dominated by bin noise: recomputing the same hashing-head ECE on
unrounded probabilities gives 0.216 instead of 0.186 on `heldout.json` (`dbg.py`), so a 3-dp rounding alone moves it by 0.03. The shipped confidence is calibrated in the sense of cross-validation on one author's labels;
the evidence outside it is too small to confirm that, and mildly against. Nothing here would justify showing more than one significant digit.

---

## 7. M6: beliefs (`beliefs.py`)

### 7.1 As implemented

$\text{own}=\sigma\!\big(\mathrm{logit}(\mathrm{clip}(p_0,.01,.99))+\sum_i s_i\,r_i\ln \mathrm{BF}_i\big)$, $\mathrm{BF}\in\{1.5,3,10\}$, $s_i=\pm1$, source reliability $r_i\in(0,1]$ (`:81-92`);
posterior clamped to $[0.001,0.999]$. $H=\prod_a P(a)$; effective $=\text{own}\cdot H+\min(q,\text{own})(1-H)$ with $q$ the stated "otherwise" (0 if absent) (`:95-106`). Resolved beliefs
are 1 or 0 for what rests on them (`:307-322`). Brier is scored on the first stated confidence and on the effective probability at resolution (`:870-900`).

### 7.2 Checks

**Correct**: the log-odds sum is exact Bayes for items conditionally independent given the claim's truth; $\mathrm{BF}^r$ is a tempered likelihood and keeps odds-form Bayes. The total-probability mixture with $q\le\text{own}$
is a valid decomposition. The clamp keeps the posterior away from 0 and 1. The reference vectors are in `tests/fixtures/beliefs_vectors.json`.

**Evidence independence is assumed, not checked.** Three "moderate" items move $p_0=0.5$ to $0.9643$ (BF 27) whether they are three sources or one source quoted three times; nothing deduplicates. The BFs
3 and 10 are labels, not estimated likelihood ratios.

**Defect 6: shared ancestors are squared.** `effective` takes the product of the assumptions' *effective* probabilities, which already contain their own ancestors. For D (own 0.99) resting on A (0.9) and B (0.9),
each resting on C (0.8) (`misc.py`, section C, real `_values`): D = 0.5132. If each own-event is independent and C is shared, $P(A\wedge B\wedge C)=0.9\cdot0.9\cdot0.8=0.648$, so D = 0.99 x 0.648 = **0.6415**. The error
is a factor $P(C)$ per shared ancestor, always in the pessimistic direction.

**No calibration data exist in the repository.** `beliefs.calibration` computes first and final Brier from resolved beliefs and refuses bins below ten; all of those records live in a person's own store, none in `experiments/`.
So whether stated confidences are calibrated cannot be measured here; the tool reports it per person once ten beliefs resolve. Self-check and Amplify confidence levels are on the grid {0.5,...,0.99} (`:61`), which
makes a reliability table natural. The challenger's `p_claim_holds` (`challenge.py:64,146-160`) is a model-stated number whose Brier is computed after at least ten decided challenges; also no data present.

---

## 8. M7: clarification decisions

### 8.1 Value of information (kernel `Intent`, `kernel/agents.py:140-161`, `decide.py:122-135`)

Readings $s$ with probabilities $p_s$ (normalised), actions $a=s$, utility 1 if the action matches, $\rho=0.25$ otherwise. Then
$$\mathrm{VOI}=\sum_s p_s\cdot1-\max_a\Big(p_a+\rho(1-p_a)\Big)=(1-\rho)(1-p_{\max}),$$
asking costs 0.18, so ask iff $p_{\max}<1-0.18/0.75=0.76$ (checked in `misc.py`: the code returns the same). Correct. The input probabilities are a keyword classifier's, with a hand mixing rule
`flat = min(1, 0.45 x cues)` (`agents.py:158`), not a posterior. A single supported reading with at least one vague cue is padded to $[p,\,1-p\ \text{or}\ 0.5]$ and always asks (VOI 0.294 with one cue, `misc.py`).

### 8.2 Compiler gate (`intent_compiler.py:61-63, 617-660`)

Asks when the top reading $p<0.6$, or top minus second $<0.2$, or a consequential assumption has confidence $<0.8$, plus rule signals. All probabilities are stated by the planning model. Nothing recalibrates them.

Data: `experiments/intent_heldout/raw_new.jsonl` (50 requests, the model's raw JSON parsed) with the set's labels `must_clarify` (21 true, 13 false, 16 unlabelled), `intent.py`:

- stated top $p$ values are coarse: 0.8 (22 items), 0.6 (10), 0.7 (8), 0.5 (8), 0.9 (1), 0.4 (1). The model reaches 0.9 once in 50: it rarely says it is sure.
- AUROC of $1-p_{\rm top}$ for `must_clarify`: **0.967** (n=34, 21 positives; bootstrap 95% CI 0.903 to 1.000, seed 0). Mean top $p$ 0.55 where a question was needed, 0.777 where not.
- the rule $p<0.6$ or margin $<0.2$ fires on 15/21 needed questions and 0/13 unneeded; sweeping the one threshold: $t=0.7$ gives 18/21 and 2/13; $t=0.75$ gives 20/21 and 3/13; $t=0.8$ gives 21/21 and 5/13.
- 17 requests have top $p\ge0.8$; 9 of them are labelled "must not be ready", so a high stated probability does not mean "no question needed" (consequential actions drive that; the gate's other rules cover them).

This says the stated $p$ ranks well and the 0.6 gate is conservative at no false alarms, with n too small to choose between 0.6 and 0.75. It does not say that $p=0.8$ means 80%: no label for "reading was what the person meant"
exists in the data, so the calibration of the number cannot be computed. The eval records `needs_question`/`asked` per arm (`experiments/eval_v6/raw.jsonl`) but not the compiler's $p$.

---

## 9. Proposals, with offline experiments and acceptance tests

Ordered by value per line of change.

**P1. Censor unchecked outcomes in the arm update.** Files: `src/pcim/kernel/agents.py:1439-1470` (the three `update_arm` calls and the `ok` value passed), `src/pcim/kernel/core.py:241` (add an `n_unchecked` counter; keep `a`,`b` for checked runs only).
Define "checked" as `ver["ok"] or ver["failed"]` for the model path (a check ran and said yes or no), and for `parts`/`cite`/`program` the existing `checked/grounded/tested` flags.
Experiment: `sim_bandit.py` B2 (above). Acceptance:
(i) a test in `tests/test_kernel.py`: `ScriptedModels` with two always-correct arms, 30 runs of "write a haiku about rain": `store.arm(ctx,"sim:a")` still has $a+b=2$ (currently $a+b=17$) and `n_unchecked==30`;
(ii) a regret test: with $q=0.5$ and the three-arm setup, mean regret over seeds 0-199 at $T=600$ is at most 20 (current 40.36; censored 16.90).
Not changed: the forecast of "ends verified" (M2) keeps its meaning; only arms stop reading "unchecked" as "wrong".

**P2. Discount arm counts.** Files: `kernel/core.py:241-251`; one constant `ARM_DISCOUNT = 0.98` in `decide.py`. Before the update, $a\leftarrow1+\gamma(a-1)$, $b\leftarrow1+\gamma(b-1)$ (prior kept). Experiment B1/B3.
Acceptance: after an abrupt change at $t=300$ the mean regret of the 200-seed run is at most 35 (current 61.70, $\gamma=0.98$ gives 32.01), and stationary regret at most 15 (current 10.38, $\gamma=0.98$ gives 14.11). Make it a policy knob so it can be turned off.

**P3. Store the raw forecast and refit on it.** Files: `kernel/core.py:102,286-318` (add column `p_raw`, written by `add_forecast`; `forecasts()` returns `(p_raw, outcome)` ordered by `t` for `calibrate`, and a separate `published()` for Brier reporting),
`kernel/agents.py:679-683,1498-1514` (pass the raw value; held-out Brier compares `apply_calibration(p_raw, new)` against `apply_calibration(p_raw, current)`).
Experiment: `sim_cal.py`. Acceptance: `tests/test_kernel_forecast.py` gains a simulation test (overconfidence 0.30, 600 runs, refit every 20, 100 seeds): mean Brier over the last 300 runs $\le$ floor + 0.005 (fix 0.1873 against floor 0.1849; current 0.2060), and the sequence of accepted corrections is monotone to within one band.

**P4. Idempotent feedback.** Files: `engine.py:460-470`, `learning.py` `ContinualLearner.update` (add `replace(user_id, x, r_old, r_new)` that subtracts $xx^\top/\sigma^2$ and $x r_{\rm old}/\sigma^2$ and adds the new pair, valid at $\gamma=1$; for $\gamma<1$ rebuild from the interaction log),
`assist.py:82` (same for $(a,b)$), `store.py:721` (read the prior reward before the write).
Acceptance in `tests/test_adapters_and_learning.py`: one `ask`, `feedback(rating=5)` three times: `policy.n_updates` rises by 1 (currently 3); then `feedback(rating=1)`: `n_updates` stays 1 and `mean()` equals the posterior from a single `r=0` update (to $10^{-9}$).

**P5. Show the belief, not the noise; default forgetting 0.99.** Files: `horizon/runtime.py:444-458` (return `sd_mean = sqrt(x P^-1 x)` beside `sd`, mean clipped to [0,1] for display), `horizon/tui.py` belief plot (use `sd_mean`), `learning.py:64` (`forgetting=0.99` default, still a parameter).
Experiment: `sim_blr.py`. Acceptance: (i) `sd_mean**2 + noise_var == sd**2` to $10^{-9}$ and `sd_mean` strictly decreasing over 6 updates at fixed $x$ in `tests/test_horizon.py`; (ii) in the 100-seed simulation $\gamma=0.99$ gives regret at most 7.2 stationary (current 6.14, measured 6.61) and at most 55 under abrupt change (94.68, measured 50.65), with 90% coverage at least 0.78 under abrupt change.
If $\gamma=0.99$ is judged too costly before any real drift is seen, ship P5(i) alone.

**P6. Shared ancestors in beliefs.** Files: `beliefs.py:95-106,307-322`. Compute $H$ as the exact probability over the shared *root* own-events by enumeration when the dependency graph below a belief has at most 12 root nodes (the limit is 16 per `MAX_RESTS_ON`); otherwise keep the product and set a
`shared_ancestor: true` flag shown in the belief view. Acceptance: in `tests/test_beliefs.py` the diamond (C 0.8; A, B 0.9 resting on C; D 0.99 resting on A, B) gives $0.6415\pm10^{-3}$ (currently 0.5132), and every case in `tests/fixtures/beliefs_vectors.json` is unchanged (no shared ancestors there).

**P7 (measurement, not code).** To make M7 and M5 calibratable: write one record per clarification gate decision `{p_top, margin, min_conf, asked, answer_changed_plan}` into the run store, and one per tier estimate `{p, tier, outcome_tier}` where the outcome is the cheapest tier that passed the check. Files:
`intent_compiler.py:590-680`, `routing_learned.py:assess`, `kernel/core.py` (new table). Acceptance: after 100 gated requests `beliefs`-style reliability bins (ten per bin) can be produced from the store without a model call. Until then neither the 0.6 gate nor the confidence display can be called calibrated outside cross-validation.

Not recommended: Thompson sampling in M3. `learning.py` documents that G0 found its exploration cost not repaid; nothing I ran contradicts that. Hierarchical or non-Gaussian rewards (logit link) for M3 would be principled but is not a small change; P5 removes the
most misleading symptom.

## 10. What I did not verify

- The M1 claim about the recorded run is inferred from recorded statuses, not from an arm table (those rows have none). The real-kernel run (`kern.py`) shows the mechanism directly.
- `PCIM_EMBEDDER=hashing-512` was used throughout except one MiniLM run (cached offline). No paid model call; the `ScriptedModels` and adapter used by `PersonalCI` are the repository's offline ones.
- I did not run the repository's test-suite; each acceptance test above is new and untested.
- Calibration of the planning model's stated probabilities cannot be measured with existing records (section 8.2).

Reproduce (from the repository root): `PYTHONPATH=src PCIM_EMBEDDER=hashing-512 ~/projects/contextual-intelligence/.venv/bin/python /private/tmp/claude-501/omega/a08/<script>.py`. Seeds are 0 to 199 (bandit), 0 to 99 (linear, calibration), 0 (bootstraps, 2000 resamples, and the weights of `misc.py`).
