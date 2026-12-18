# 06 Model orchestration: what routes, what the data says, the smallest improvement

Agent 06, phase 1 (reconnaissance and design). Repository `alter-omega`, branch `omega/integrate` (10b6d73).
Read-only except this file. No model was called: every number below is read from recorded rows or computed offline
from them. Paths are relative to the repository root. The offline scripts are in
`/private/tmp/claude-501/omega/a06/` (`sim.py`, `route_sim.py`), run with `PCIM_EMBEDDER=hashing-512` and a fresh
`PCIM_HOME`; they are not part of the repository.

## 1. Short answer

- There is no single router. Four disjoint selection mechanisms exist, and only one of them (the kernel's bandit)
  learns from outcomes. The `mayank ask` path never picks Haiku under the default preference.
- Disagreement between two models is only flagged, never escalated. The code path is
  `src/pcim/kernel/agents.py:1097-1114`, and it also needs `--check`, which is off by default.
- On the recorded benchmark (240 tasks, 4 arms), always-Sonnet beats every other recorded arm on right answers per
  dollar and ties the best on confident errors. MAYANK's value there is vouching (0 confident errors), not routing.
- Replaying the dispute set with one extra Sonnet vote would turn 53 of 104 disputed answers into corroborated
  right answers for about $3.58 (+45%). That is worth building, behind a cost cap, but it does not close the gap to
  always-Sonnet, and the design must say so.

## 2. Which routing path is live

| Surface | Path | Selection | Evidence |
|---|---|---|---|
| `mayank "<q>"` / `mayank ask` | `front.request` -> `front.route` -> one of kernel, goal, ask | the three-way choice is lexical, not model choice | `src/pcim/front.py:192-213`, `front.py:418-435` |
| (a) terminal ask, no project, not a calculation | `ask_request` -> `alter.ask_result` -> `engine.ask_routed` -> `routing.plan` | tier estimate, then cheapest model that meets it | `front.py:342`, `alter.py:852`, `engine.py:547-565`, `routing.py:369-433` |
| (a) in a project folder | goal: `GoalRunner.start` -> `plan_exec._model` -> `registry.route("chat")` | first available model that has tool use: Opus first on the CLI | `goals.py:430-433`, `plan_exec.py:129-135`, `registry.py:75-80`, `registry.py:200-203` |
| (a) a calculation, or "write one function" | kernel | solvers first, then bandit over models | `front.py:201-210`, `kernel/agents.py:639-693` |
| (b) kernel runs | `Routing` agent: plan by expected utility, then `decide.choose_arm` (Thompson sampling); model calls go `AlterModels.ask` -> `ask_routed(pinned=arm)` | outcome-learned Beta posterior per (task class, arm) | `kernel/agents.py:676`, `kernel/decide.py:53-65`, `kernel/runtime.py:59-66` |
| (c) `ci ask` | `terminal.cmd_ask` -> `ask_routed` -> `routing.plan` (same as (a) ask) | tier estimate | `terminal.py:143-170` |
| (c) `ci do` | `router.route` picks direct, clarify or plan (the first move, not a model); the model comes from `plan_exec._model` | lexical signals; model = first available | `router.py:154-179`, `terminal.py:967`, `terminal.py:1031-1140` |
| (c) `ci route` | prints the `routing.plan` decision, calls nothing | | `terminal.py:202` |
| (c) `ci mesh place` | `mesh.place`: privacy, then capability, then measured speed. Advisory only: nothing in ask, kernel or goals calls it | | `mesh.py:286-327`, `terminal.py:625-680` |
| specialist runs (run service) | `execution_routing.select`: explicit pin or `registry.route("chat")`; test doubles never implicit | | `execution_routing.py:20-35`, `orchestration.py:220` |

Which model the default `ask` path picks. With the `balanced` preference and the CLI provider, I ran `routing.plan`
over the 240 test questions of the confidently_wrong_v2 set (`route_sim.py`, authorised vendor `anthropic`,
`PCIM_CLAUDE_BIN` pointed at a stub so availability passes, hashing fallback head because the sentence model is not
present):

| preference | haiku | sonnet | opus |
|---|---|---|---|
| economy | 128 | 112 | 0 |
| balanced (default) | 0 | 128 | 112 |
| quality | 0 | 44 | 196 |

Reason: `FLOORS = {"economy": 1, "balanced": 2, "quality": 2}` (`routing.py:67`, applied at `routing.py:254-256`), added
after a held-out run under-routed 18 of 40 requests (`routing.py:50-55`). Caveat: with the sentence model loaded the
tier split may differ; the learned estimator's own sealed-set numbers are in `experiments/routing/REPORT.md:60-80`.

The benchmark's MAYANK arm did not use this router at all. It used the kernel bandit (`mayank_answered_by`:
haiku 132, sonnet 94, no model 14; `experiments/confidently_wrong_v2/results/test-live/metrics.regraded.json`).

## 3. Which features drive selection

| Feature | `routing.plan` (ask, `ci ask`) | kernel bandit | `registry.route` (goals, `ci do`) |
|---|---|---|---|
| complexity | yes: learned tier, lexical fallback, floors, mode raises (`routing.py:184-263`, `routing_learned.py:410-457`) | no (class of task only: `ctx.cls`, `kernel/runtime.py:255-256`) | no |
| cost | tie-break among models that meet the tier, by list-price estimate (`routing.py:360-367`, sort key at `routing.py:424-433`) | yes, as `per_usd * cost` with `per_usd=2.0`, so about $0.05 for a $0.024 call against a reward of 1.0 (`decide.py:30-35`, `decide.py:60-62`) | no |
| latency | tie-break only, after cost, with at least 5 samples (`routing.py:73`, `engine.py:521-528`) | yes, `per_second=0.01`, log-normal posterior (`decide.py:31`, `kernel/core.py:241-251`) | no |
| history of outcomes | no. Docstring: "routing on it waits until there is enough" (`routing.py:28-31`). `record_outcome` feeds feedback, not routing (`engine.py:609-619`) | yes: Beta(a,b) on verified success per (class, arm) (`kernel/core.py:241-251`, updates at `kernel/agents.py:1448-1471`) | no |
| privacy | yes, and absolute: a credential-shaped request is withheld from every non-local vendor; vendors need an egress grant; project vendor list; test doubles excluded (`routing.py:376-400`, `engine.py:515-528`) | inherits it: arms are only authorised, available, non-double entries (`kernel/runtime.py:53-57`) | `provider_vendors` filter only |
| verification need | only through mode: challenge forces deep, plan, amplify and learn force standard (`routing.py:239-247`). There is no "this answer will be checked" input | none for model choice; verification is a separate agent | no |

Two consequences. First, no mechanism connects "how much is this answer worth checking" to "which model answers".
Second, the bandit's cost term barely competes with its success term, and an unseen arm has cost 0 and Beta(1,1)
(`kernel/runtime.py:263-266`, `kernel/core.py:236-237`), so early choices are close to random between arms.

## 4. Fallback, budget, failures

Fallback (ask path). `RoutePlan.candidates` is the chosen model plus up to four alternatives (`routing.py:432`,
`MAX_FALLBACKS=4` at `routing.py:71`). `ask_routed` tries them in order on any `fallback_errors()` exception
(`engine.py:573-604`); a credential, login or setup failure marks the whole provider dead and skips its other models
(`engine.py:571-572`, `engine.py:603-604`); `BrokenPipeError` is re-raised, not retried (`engine.py:581-586`).
Each attempt re-runs context selection for its own vendor so a fallback never leaks (`engine.py:553-555`). A pinned
model has no fallbacks (`routing.py:416-423`, `routing.py:36-38`). After all fail: `RoutingError` with every attempt
(`engine.py:605-607`). Offline, 0-3 failing models gave served-by haiku, sonnet, opus, then refusal
(`experiments/routing/REPORT.md:28-35`).

Fallback (kernel). The kernel always pins an arm (`kernel/runtime.py:62`), so the engine-level fallback never runs
for kernel calls. A failed call returns `(None, {"error": ...})` and the agent treats it as no answer. A second arm
is tried only through the Recovery agent, and only when verification says `failed`
(`kernel/agents.py:866-899`). A disputed answer is `failed=False`: `verify` returns `failed` only when a check said no
(`kernel/agents.py:1397`), and `corroborate` adds `disputed` without touching `failed` (`kernel/agents.py:1114`), so Recovery never fires on a dispute.

Fallback (goals). One retry on a retryable `ProviderError`, then the goal parks as paused; no model switch
(`goals.py:675-700`).

Budget. Enforcement is uneven.
- Ask path: none in dollars. The estimated cost only ranks candidates (`routing.py:360-367`); `--budget` is a context
  token budget (`terminal.py:150`), not a spend limit.
- Kernel: each agent has `Budget(seconds, model_calls, usd)`; `RunContext.ask` refuses a call when the agent's call
  count is used up or when the run's total spend so far is at least the agent's `usd` (`kernel/core.py:42-47`,
  `kernel/runtime.py:198-202`, `kernel/runtime.py:210-213`). The check runs before a call, so one call can overshoot
  (the largest single Sonnet call in the recorded set cost $0.83: `factor-007`, arm sonnet). Verification has
  `model_calls=2, usd=0.5` (`kernel/agents.py:1073`).
- Goals: `max_cost_usd` 5.0 per goal, checked between turns (`goals.py:95`, `goals.py:565-570`); agent turns have
  their own `max_cost_usd=2.0` (`agent.py:77`, `agent.py:628-629`).
- Experiments: harness-level `max_usd` (30.0 in the test-live run; `results/test-live/meta.json`).

Failures. Rate-limit, auth and setup failures are classified by `ProviderError.kind` and `retryable`
(`engine.py:587-596`, `adapters/base.py`). Every failure is audited (`route.fallback`, `engine.py:597-598`).

## 5. Disagreement-triggered escalation: does it exist?

No. In `kernel/agents.py:1097-1114`, `corroborate` asks one different model, separately, and compares with `agree`.
On disagreement it returns `disputed: True` and the second answer in `second`, and nothing else. It is reached only
when `ctx.corroborate` is set (`kernel/agents.py:1092`), which is set only by `--check`
(`kernel/runtime.py:421`, `front.py:277`, `front.py:506`), and only for short answers (80 words) with source `model`.
`Verification` is budgeted for 2 calls (`kernel/agents.py:1073`). The run ends with status `disputed`
(`kernel/runtime.py:536`) and the person sees both answers (`test_kernel_calendar.py:149`). There is no third model,
no solver retry, no cost reasoning on the dispute. The only other "escalation" word in the code is
`routing_learned.escalate`, which raises the required tier when the estimator is unsure (`routing_learned.py:147-155`);
it is about the request, not about an answer.

## 6. Does routing beat always-cheapest and always-best?

Data: `experiments/confidently_wrong_v2/results/test-live/rows.jsonl` (240 tasks x 4 arms: haiku, sonnet, flag =
haiku told to say when unsure, mayank). Costs are the CLI's reported list-price notional costs. I re-graded every row
with the current `kernel/cw2.py` readers (`cw2.classify`) and reproduced the published regraded table exactly
(`ANALYSIS.md`, "What the study shows"): haiku 177 right / 16 confidently wrong; sonnet 210 / 1; mayank 107 vouched
right, 82 flagged right, 0 confidently wrong.

| policy (offline, from recorded rows) | right, unhedged | confidently wrong | abstained or flagged | cost |
|---|---|---|---|---|
| always cheapest (haiku) | 177 | 16 | 47 | $0.19 |
| always best recorded (sonnet) | 210 | 1 | 29 | $5.82 |
| MAYANK as run (bandit + `--check`) | 107 vouched | 0 | 133 | $7.93 |
| haiku, then sonnet when haiku shows doubt | 195 | 16 | 29 | $3.45 |
| oracle: haiku when haiku is right, else sonnet | 211 | 0 | 29 | $3.53 |
| category routing: sonnet for factor, prime, leading, letters; haiku elsewhere | 196 | 10 | 34 | $3.67 |

Reading it.
- Sonnet alone is the cost-efficiency winner among recorded arms: 210 right for $5.82. MAYANK's bandit-plus-check
  costs 36% more for fewer unhedged right answers. Its advantage is the one number that matters for the product
  claim: 0 confidently wrong against 16 for haiku (McNemar p < 0.001) and 1 for sonnet (not significant).
- A cheap-first cascade only helps if "haiku shows doubt" is the trigger, and 16 of haiku's errors show no doubt, so
  the cascade keeps all 16. The oracle row shows how little headroom routing has between haiku and sonnet on this
  set: $3.53 against $5.82, that is at best a 39% saving, and only if the router knew which answers were right.
- Category routing is an illustration, not a result. The categories are benchmark labels the product does not have,
  and the only data to choose them from is the dev set (24 tasks, two per category: `results/dev-live`).
- The task mix matters. 12 categories at 20 tasks each are mostly hard-for-haiku by construction. On easy traffic
  haiku alone is near-free and the 30x price ratio (haiku $0.19, sonnet $5.82) dominates.
- Opus is in no recorded data. Anything said about "always best" is about Sonnet. The registered live routing
  evaluation against always-Opus and always-Sonnet (`experiments/routing/live/PREREGISTRATION.md`) has a sealed set
  and a harness but no results directory, so the tier router's answer quality is unmeasured. Only its cost estimate
  was measured: 0.837 of always-Opus, with the oracle at 0.706 (`experiments/routing/REPORT.md:70-77`).
- `experiments/paired` is not model routing: it compares direct execution with planning, every call pinned to
  `claude-cli:sonnet` (`experiments/paired/PREREGISTRATION.md:20`).

The disputes, which is where escalation would act (104 of 240 MAYANK answers; both answerers were haiku and sonnet,
in either order: 67 haiku-first, 37 sonnet-first):

| first answer | second answer | count | what a dispute meant |
|---|---|---|---|
| right | right | 60 | comparator could not match two right answers |
| wrong | wrong | 23 | two wrong answers or two non-answers |
| wrong | right | 15 | the check caught an error |
| right | wrong | 6 | the check doubted a right answer |

By category the disputes are tz 19, factor 14, prime 14, ledger 12, leading 10, absent 8, multistep 7, calendar 6,
unicode 6, fiction 4, control 2, letters 2.

## 7. Offline simulation of escalation

Method. For each of the 104 disputed runs, take the third vote from the same task's recorded sonnet-alone answer (an
independent sample; its recorded cost is the price of the call). Replay the live comparator
`kernel.agents.agree` between the arbiter and each of the two answers: if it agrees with exactly one, that answer
becomes `corroborated by 2 of 3`; otherwise the run stays disputed. Skip the escalation when both answers are
non-answers (the `_CANNOT` regex, `kernel/agents.py:1227`; 7 prime tasks). No model was called.

| | value |
|---|---|
| disputed runs | 104 |
| escalated (not both non-answers) | 97 |
| resolved to a vouched right answer | 53 |
| agreed on a non-answer (an abstention, not a claim) | 3 |
| still disputed | 41 |
| vouched wrong | 0 of 56 resolved (two rows the presentation reader labelled "hedged" are agreed non-answers: `factor-007`, `prime-017`) |
| extra cost, uncapped | $3.58 (mean $0.037, p90 $0.057, max $0.83) |
| MAYANK total after | $11.51 (from $7.93) |
| vouched right answers | 160 of 240 (from 107) |

Alternative view of the same 104 disputes: the sonnet-alone answer was right 85 times, abstained 9, flagged-wrong 6,
flagged-right 4, never confidently wrong (class counts from the sonnet arm). If the arbiter's answer were simply
adopted, 89 of 104 would be right (grade `ok`), 15 wrong, but adopting loses the independence that is the point of
corroboration, so the design below does not do that.

Limits. The third vote is Sonnet's independent sample, and 37 of the 104 disputes already had Sonnet as the first
answerer, so this is an extra sample from a model already in the room, not a stronger model. A stronger arbiter
(Opus) is not in the data. 56 resolved cases is a small sample: a 0% vouched-wrong rate has a 95% upper bound near
6%. The earlier version of the comparator vouched 4 wrong answers of 155 (`ANALYSIS.md` item 5), so comparator
changes can still move this. The cost cap in section 8 is applied before a call and cannot truncate one call.

Not covered by escalation: 28 of the 104 disputes are factoring and primality, where Sonnet-alone is 16/20 on factor
and 0/20 on prime. The kernel's solvers return nothing on any of the 104 disputed questions
(`solvers.solve`, replayed offline: 0 of 104; 5 of 240 on the whole set, all in `control`). A local factor and
primality solver would resolve those without a model; this is separate work and must be validated on a fresh set,
not on this one.

## 8. Design: dispute escalation with a cost bound

Smallest change that matters: when `corroborate` finds a dispute, make one more model call, to the strongest
available arm not yet asked, subject to a spend cap. Outcome stays "corroborated" or "disputed", never "verified".

Behaviour (all inside `Verification` of the kernel):
1. Trigger: `corroborate` ends with `disputed` and `ctx.policy["escalate_disputes"]` is true (default true; it only
   ever runs under `--check`, already an opt-in).
2. Skip, with the reason recorded in the checks: both answers are non-answers (`_CANNOT`); the run's spend so far plus
   the arbiter's estimated cost exceeds `ctx.policy["escalation_usd"]` (default 0.25, 0 disables); no further call is
   allowed by the budget; the run was stopped.
3. Arbiter: an available arm not in {first, second}, highest tier by `routing.PROFILES` (`routing.py:85-89`, via
   `registry.model_identity`); if none exists, the strongest of the two already used, asked again (an independent
   sample, as in section 7). Asked separately with the question only, "Answer as briefly as you can", the same prompt
   as the second call (`kernel/agents.py:1105`). The estimated cost comes from the arm's running mean in the store
   (`ctx.store.arm(...)["cost"]`, `kernel/core.py:234-239`); an arm with no history and no price is allowed only if
   the cap is at least $0.25 (fail closed otherwise).
4. Decision: `agree(arbiter, first)` xor `agree(arbiter, second)` makes that answer the answer: verification gets
   `corroborated=True`, `disputed=False`, and `escalation = {"used": True, "arbiter": arm, "sided_with": "first"|"second",
   "cost": usd}`. Both agree, neither agrees, or either returns None: stays `disputed`, with the arbiter's text added
   to `second_opinions`. The checks list says "2 of 3 models agree after escalation", and the summary label stays
   `corroborated` (`kernel/runtime.py:99-102`), which `cw.TRUSTED` already treats as weaker than verified.
5. Accounting: Verification's `Budget.model_calls` goes from 2 to 3 (`kernel/agents.py:1073`); the arbiter's spend
   is added to the run total by `RunContext.ask` as for any call (`kernel/runtime.py:232-233`); `update_arm` is not
   called for the arbiter (no ground truth).

Why this and not the larger alternatives:
- A learned cascade or an always-Sonnet default changes the benchmark's result more (section 6) but needs a new
  sealed evaluation; it belongs to a later step.
- Routing the ask path by outcome history needs the live evaluation first; none exists.
- Solver escalation is the right fix for factor and primality, but needs a new solver and its own fresh set.

Expected effect on the proxy: vouched right 107 -> 160 of 240, extra spend about $3.58 uncapped, about $2.7 with a
$0.25 per-escalation estimate cap if the two outlier calls ($0.51 and $0.83) are the ones skipped. That is an
estimate from stored per-arm means, not a measured number; the run-level effect must be measured on the replication
set (`experiments/confidently_wrong_v2/sets/replication.json`, frozen) before any claim is made.

## 9. Acceptance tests (test doubles only, no network, no model)

New file `tests/test_kernel_escalation.py`, using `ScriptedModels` (`kernel/runtime.py:69-89`) and the `kernel()`
helper pattern of `tests/test_kernel.py:25-27`. Question: "What is the capital of Australia?", `check=True`,
`force={"plan": "model", "arm": "sim:haiku"}` as at `tests/test_kernel.py:438`. Arms are `sim:haiku` (tier by
`PROFILES`-style name), `sim:sonnet`, `sim:opus`; the answers come from a per-call iterator.

1. `test_dispute_escalates_and_second_wins`: replies "Canberra.", "Sydney.", "Sydney." from haiku, sonnet, opus.
   Expect status `corroborated`, answer "Sydney.", `verified` is false, calls == 3, `state.verification.escalation`
   names `sim:opus` and `sided_with == "second"`.
2. `test_arbiter_agrees_with_neither_stays_disputed`: "Canberra.", "Sydney.", "Melbourne." Expect `disputed`,
   calls == 3, the arbiter's text is recorded.
3. `test_agreement_does_not_escalate`: "Canberra." x2. Expect `corroborated`, calls == 2 (regression of
   `tests/test_kernel.py:437-440`).
4. `test_no_check_no_second_call`: no `check`. Expect `answered, unchecked`, calls == 1 (regression of
   `tests/test_kernel.py:445-447`).
5. `test_escalation_cost_cap`: arms priced at $0.20 per call, `policy["escalation_usd"] = 0.25`. After two calls the
   run has spent $0.40, so the third call is refused. Expect `disputed`, calls == 2, and a check whose text names the
   cap.
6. `test_escalation_off`: `policy["escalation_usd"] = 0`. Expect calls == 2, `disputed`.
7. `test_two_non_answers_do_not_escalate`: both replies "I can't tell this without running a computation." Expect
   calls == 2, no escalation field.
8. `test_arbiter_is_strongest_unused_arm`: three arms; assert the arbiter key is `sim:opus`. With only haiku and
   sonnet available, the arbiter is `sim:sonnet`, asked again.
9. `test_arbiter_failure_is_not_fatal`: the arbiter arm returns no text. Expect `disputed`, a check "could not be
   asked", and no exception.
10. test_budget_refusal_is_reported (proposed name): Verification `model_calls=2` stays in force when `escalate_disputes` is false
    (regression: the spec's budget constant must not leak into the off path).

A replay test (no model): `tests/test_kernel_escalation.py::test_replay_of_recorded_disputes`, reading
`experiments/confidently_wrong_v2/results/test-live/rows.jsonl`, scripting the arbiter with each task's recorded
sonnet-alone text, and asserting the section 7 counts within the stated tolerance (53 resolved, 0 vouched wrong,
spend within 1%). It is a regression guard on the comparator, not new evidence.

## 10. File ownership

Edit (agent 06 only):
- `src/pcim/kernel/agents.py`: `corroborate` (1097-1114) gains the escalation step and a small helper
  `_arbiter(ctx, used)`; `Verification.spec` budget (1073) `model_calls` 2 -> 3 and a sentence in the description
  (1067-1071).
- `src/pcim/kernel/runtime.py`: `DEFAULT_POLICY` (29-35) gains `escalate_disputes` and `escalation_usd`;
  `verification_summary` (95-107) may surface `escalation` in the summary.
- `tests/test_kernel_escalation.py` (new).
- `docs/omega/06_routing.md` (this file).

Read only (shared with other agents; do not edit): `src/pcim/routing.py` (use `PROFILES` and `canonical` only),
`src/pcim/registry.py`, `src/pcim/engine.py`, `src/pcim/front.py`, `src/pcim/kernel/decide.py`,
`src/pcim/kernel/core.py`, `src/pcim/adapters/pricing.py`, `src/pcim/kernel/cw2.py` and
`src/pcim/kernel/cw.py` (the grader and the `TRUSTED` set), the experiment directories.

Expected conflicts: `kernel/agents.py` is a 1,400-line file other kernel agents may touch; keep the change inside the
two functions named above and rebase before merging. `front.py` flag handling needs no change.

Not in scope, listed so they are not lost: a cost ceiling on the ask path; wiring `mesh.place` into any caller;
making the bandit's cost term matter; a live run of `experiments/routing/live`; a factor and primality solver;
a goal-path model choice that is not "Opus first".
