# MAYANK's kernel: twenty agents, one store, one scheduler

MAYANK used to be a view of ALTER. The kernel makes it something that acts. An instruction goes in. It is
read, planned, simulated and critiqued, then carried out, checked independently and learned from, by twenty
specialist agents that share one run state, one event log and one scheduler. Everything a run does is an
event you can inspect. Nothing leaves the computer unless the run allows a model, and then only through
ALTER's own routing, consent and egress rules.

It is an alpha. The measured results, including where it fails, are in
[experiments/mayank_kernel/RESULTS.md](../experiments/mayank_kernel/RESULTS.md), and the limits are at the end of
this page.

## Start it

```sh
bash scripts/install_alter.sh          # installs ALTER, and links `mayank` next to `alter` in ~/.local/bin
mayank                                 # what it can do
mayank status                          # this computer, ALTER's identity and models, what the kernel has learned
mayank do "what is 15% of 80"          # local: no model, checked a second way
mayank think "make it fast but exhaustive"   # read, plan, simulate, critique, choose; executes nothing
mayank do "draft a note to my landlord" --cloud   # allow a model, through ALTER
mayank do "fix the failing test" --goal       # inside an ALTER project: ALTER does the work, asks before writing
mayank simulate "what if canopy is not the cause"   # Monte Carlo over the plans; a what-if on your beliefs
mayank runs ; mayank show RUN          # every decision of a run, in order
mayank learn                           # refit the kernel's policy on held-out outcomes; --rollback N
mayank benchmark                       # the 1,000-scenario suite, ablations, scheduler and router studies
mayank start ; mayank dashboard ; mayank stop   # ALTER's server and MAYANK's view
```

Without an ALTER identity (`alter setup`), the kernel still runs, with no memory and no models.

## How a run goes

```mermaid
flowchart TB
  I[instruction] --> P
  subgraph P[1. perception, side by side]
    SEC[17 Security] --- INT[01 Intent] --- MEM[18 Memory]
  end
  P --> C[2. coalition: the agents worth their cost here]
  C --> G
  subgraph G[3. the graph: edges from what each agent reads and writes; longest path first]
    direction LR
    CTX[02 Context] & DEC[04 Decomposition] & MATH[07 Mathematics] & RES[06 Research] & TOOLS[13 Tools] --> PLAN[05 Planning]
    PLAN --> SIM[08 Simulation] --> PRED[09 Prediction] --> CRIT[10 Critic] --> ROUTE[11 Routing]
    CTX --> PROMPT[03 Prompt]
    ROUTE --> AUTO[14 Automation] & CODE[12 Coding]
    PROMPT --> AUTO
    AUTO --> VER[16 Verification] --> REC[15 Recovery] --> LEARN[19 Learning] --> OPT[20 Optimization]
  end
  G --> E[(kernel.db: runs, events, model arms, forecasts, agent value, cache, policies; WAL; sealed)]
  E --> D[mayank status / show / dashboard]
  AUTO -. only with --cloud .-> A[ALTER: ask_routed: routing, consent, egress, receipt]
  CODE -. only with --goal .-> GR[ALTER: GoalRunner: approvals, tests]
  CTX -.-> AM[ALTER: memory, beliefs]
  E -.-> AU[ALTER: hash-chained audit log, one entry per run]
```

1. **Perception.** Security, Intent and Memory run first, at the same time.
2. **Coalition.** From what Intent found, the kernel picks the agents worth their cost
   (`decide.coalition`: greedy, with each agent's dependencies brought along). It does not search all 2^20
   subsets. A calculation the local solvers recognise uses about 9 agents. A vague request with files uses 15.
3. **The graph.** An agent's inputs come from whichever chosen agents produce them, so the graph builds
   itself. The scheduler (`core.schedule`, asyncio over a thread pool) runs it with these rules:
   - longest remaining path first;
   - a bounded pool;
   - a time limit and bounded retries per task;
   - speculative copies, where the first good result wins;
   - anything that needed a failed task is skipped.
4. **The record.** Every transition is an event. Learning then updates four things from the outcome:
   - the model bandit, with that model's verified success, latency and cost;
   - the forecast score;
   - each agent's credited value;
   - the cache of verified answers.

## The twenty

| # | agent | what it does | status |
|---|---|---|---|
| 01 | Intent | Reads the kind of task, the answer's form, the objective, its constraints and conflicts, and how ambiguous it is. It asks only when the value of the answer beats the cost of asking. | real, deterministic. The reading is brittle (see the limits) |
| 02 | Context | ALTER memory and beliefs, ranked by similarity halved every half-life of age | real |
| 03 | Prompt | The objective verbatim first, then how it was read, constraints, context and success criteria. It adds and never removes. | real; runs only for a model |
| 04 | Decomposition | Numbered or bulleted lines, separate questions, and then / finally / also joins | real, deterministic |
| 05 | Planning | Up to nine plan kinds, each with step odds, times and costs taken from measurements | real |
| 06 | Research | A bounded keyword search of a folder the run may read | real, local only; no network |
| 07 | Mathematics | Arithmetic, percentages, units, compound interest, loans, NPV, Sharpe, statistics, equations, physics, schedules | real, each checked a second way |
| 08 | Simulation | Monte Carlo over each plan: P(success), time quantiles, cost, expected utility with its standard error | real |
| 09 | Prediction | Each plan's success probability, corrected by the forecast score | real |
| 10 | Critic | Conflicts, injected instructions in retrieved text, plans the run cannot do, plans predicted to fail, dominated plans | real |
| 11 | Routing | Highest expected utility among the Pareto front of plans; Thompson sampling over models | real |
| 12 | Coding | Hands code work to ALTER's GoalRunner inside a project, with `--goal` | real (ALTER's goal path) |
| 13 | Tools | Read-only: files the instruction names, inside the given folder, and listing | real, read-only |
| 14 | Automation | Carries out the chosen plan, with parts side by side and a checkpoint per part | real |
| 15 | Recovery | Bounded retries by other routes, each re-verified | real |
| 16 | Verification | A second computation, each part's own check, the person's numbers all used, constraints, a model's numbers against a local computation | real |
| 17 | Security | Asked-to actions that need authorising, injected instructions, what may leave the computer | real, lexical |
| 18 | Memory | Verified results cached, encrypted at rest | real |
| 19 | Learning | Updates the bandit, scores the forecast, credits each agent's value, keeps the result | real |
| 20 | Optimization | Refits the forecast correction and keeps it only if it wins on held-out outcomes; every policy versioned, with rollback | real, narrow |

`mayank agents -v` shows each agent's full contract: its inputs, outputs, permissions, time limit, model
calls, spend limit and retries.

## The mathematics, where it is used

| Mechanism | Where | Used for |
|---|---|---|
| Bayesian updating (Beta posteriors) | Routing, Learning | model success; step odds in Planning |
| Bayesian updating (log-odds) | ALTER's belief rule | belief what-ifs |
| Expected utility, R·p − λ_cost·cost − λ_time·seconds − λ_risk·risk | Simulation, Routing | choosing among plans |
| Value of information (ALTER's `intent.value_of_information`) | Intent | whether to ask |
| Monte Carlo (800 draws per plan) | Simulation | P(success), latency p50/p95, cost, EU ± SE |
| Pareto front | Critic, Routing | plans no other plan beats on every count |
| Contextual bandit (Thompson sampling) | Routing | which model, per class of task |
| Calibration (Brier; binned shrinkage) | Prediction, Optimization | correcting the kernel's own forecasts |
| Relevance decay, 0.5^(age / half-life) | Context | ranking memories |
| Log-normal duration estimates (Welford) | scheduler, Planning | critical path, step times |
| Resource-constrained scheduling | `core.schedule` | longest path first, bounded workers |

## Capability inventory, against the directive

| Asked for | State |
|---|---|
| `mayank start / status / think / do / simulate / learn / benchmark / dashboard / stop` | done |
| 20 typed agents with contracts, budgets, timeouts, permissions | done |
| DAG from dependencies; critical-path scheduling; bounded pool; retries; timeouts; speculative execution with cancellation; failure isolation | done. One shared priority queue, so no per-worker work stealing. A model call already in flight cannot be interrupted. |
| Semantic deduplication and shared inference cache | partial: exact-normalised keys and in-flight deduplication, not embedding similarity |
| Minimal sufficient coalition | done (greedy approximation, hand-set priors plus credited value) |
| SQLite WAL state, event bus, encrypted at rest | done (sealed with ALTER's master key) |
| Bayesian updating, expected utility, VOI, calibration, bandit, Monte Carlo, Pareto, decay | done, each used at run time |
| Constrained optimisation, sequential decisions (MDP) | constrained only by budgets and rules; no MDP |
| Independent verification and bounded recovery | done |
| Learning measured on held-out data | the forecast correction is accepted only if it wins on held-out outcomes; model learning is a simulated study |
| 1,000+ reproducible scenarios, 16 families, ablations | done: see RESULTS.md |
| Live comparison: raw vs refined vs planning vs full | built (`--live N`), not yet run |
| Concurrency 1-20 measured, with CIs | done, on simulated work |
| Hardware detection | done (`mayank status`) |
| Local inference (MLX / Ollama) | not installed. A 16 GB M5 fits a 3-8B model at 4-bit. No adapter has run live. |
| Live dashboard of kernel events | not yet: the events are in kernel.db, but MAYANK's view does not show them yet |
| macOS Keychain for credentials | not done: ALTER's master key is a 0600 file |
| Distributed workers | not done |

## Limits, plainly

- **The local reading does not generalise.** On scenarios written with the kernel it scores 1000/1000. On a
  held-out set it scored 28/98 on its first run. After fixing the reader on that set, a second held-out set,
  never tuned on, scored 13/88 (14.8%). It reads by patterns, and new phrasings defeat them.
  - What it does well is fail honestly. Across every set, no wrong answer was presented as verified. It asks,
    or says it needs a model.
  - The next step this points to: a model reads, the local solvers compute, and Verification checks.
- **No live evaluation has been run.** Nothing here shows MAYANK beats using a model directly. The recovery
  numbers come from a scripted stand-in for a model.
- **Security is lexical.** It catches stated actions and known injection phrasings, not every way of
  phrasing them. ALTER's own approvals still guard every real write.
- **Coalition values are hand-set priors** plus credited gains, not a learned policy.
- **Optimization refits only the forecast correction.**
- **No person has used it.** ALTER's pilot gate stays CONDITIONAL.
