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
mayank do "summarise this folder" --files ~/notes --cloud --background   # queued; returns at once, a notification when it ends
mayank queue ; mayank queue show JOB   # background jobs, and one job's result; cancel JOB, retry JOB, resume
mayank timings                         # each plan's p50/p95/p99 and model calls per verified answer, from your runs
mayank do "who painted the mona lisa" --cloud --check   # a second, different model asked separately: corroborated or disputed
mayank learn                           # refit the kernel's policy on held-out outcomes; --rollback N
mayank learn --improve                 # bounded self-improvement: try policy changes, keep only a strict improvement
mayank benchmark                       # the 1,000-scenario suite, ablations, scheduler and router studies
mayank start ; mayank dashboard ; mayank stop   # ALTER's server and MAYANK's view (press A: what it did, and the twenty agents)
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
| 07 | Mathematics | Arithmetic, percentages, units, compound interest, loans, NPV, Sharpe, statistics, equations, physics, schedules. With `--cloud`, a model only translates what its own reading misses into the solvers' notation, and the reading is checked: the person's numbers, and only those. | real, each checked a second way |
| 08 | Simulation | Monte Carlo over each plan: P(success), time quantiles, cost, expected utility with its standard error | real |
| 09 | Prediction | Each plan's success probability, corrected by the forecast score | real |
| 10 | Critic | Conflicts, injected instructions in retrieved text, plans the run cannot do, plans predicted to fail, dominated plans | real |
| 11 | Routing | Highest expected utility among the Pareto front of plans; Thompson sampling over models | real |
| 12 | Coding | Asked for a function, a model writes it (standard library only), to be tested before it is trusted; project work goes to ALTER's GoalRunner, with `--goal` | real |
| 13 | Tools | Read-only: files the instruction names, inside the given folder, and listing | real, read-only |
| 14 | Automation | Carries out the chosen plan, with parts side by side and a checkpoint per part | real |
| 15 | Recovery | Bounded retries by other routes, each re-verified; code that fails its tests goes back to its writer with the failures, at most twice | real |
| 16 | Verification | A second computation, each part's own check, the person's numbers all used, constraints, a model's numbers against a local computation. "Verified" means an independent check confirmed it; a well-formed answer nothing could check is "answered, unchecked". For code: tests from a different model, written from the request alone, run against the code confined ("tested"). | real |
| 17 | Security | Asked-to actions that need authorising, injected instructions, what may leave the computer | real, lexical |
| 18 | Memory | Verified results cached, encrypted at rest | real |
| 19 | Learning | Updates the bandit, scores the forecast, credits each agent's value, keeps the result | real |
| 20 | Optimization | Refits the forecast correction and keeps it only if it wins on held-out outcomes. `mayank learn --improve` tries policy changes and keeps only a strict improvement. Every policy is versioned, with rollback. | real, bounded |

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
| Live comparison: raw vs refined vs the hybrid | four runs on held-out calculations with one model (see RESULTS.md) |
| Concurrency 1-20 measured, with CIs | done, on simulated work |
| Hardware detection | done (`mayank status`) |
| Local inference (MLX / Ollama) | not installed. A 16 GB M5 fits a 3-8B model at 4-bit. No adapter has run live. |
| Live dashboard of kernel events | done: MAYANK's view on `pcim serve`, key A, or "what it did" under the live status. Below the architect's depth a run reads as one intelligence, what MAYANK did: how it read the request, the plan it chose, the model calls and confined code runs it made, each check and how it was made, and the outcome, every line from the run's own record and none for an agent that merely ran. "show the twenty agents", or the architect's depth, shows the agents lighting as their events arrive, with the run's timeline, answer, checks and recent runs, polled every 1.2 s from kernel.db. |
| macOS Keychain for credentials | not done: ALTER's master key is a 0600 file |
| Distributed workers | not done |

## The hybrid: a model reads, the solvers compute, the kernel checks

With `--cloud`, when the local reading misses a calculation, Mathematics asks a model only to translate the
request into the solvers' notation (`solvers.READ_PROMPT`: `expr:`, `percent:`, `convert:`, `compound:` and so
on). The model computes nothing. Two checks run on what comes back:
- **faithfulness:** every number in the model's notation appears in the request, as digits or as a word; 0
  and 1 are allowed; most of the request's numbers must be used;
- **the computation:** the solver's own independent check.

A model that misreads is caught there, and the run falls back to an answer marked "answered, unchecked",
never "verified".

## Three grades of trust

| status | meaning |
|---|---|
| verified | an independent computation confirmed it: a second route to the number, the model's reading checked against the request, a schedule replayed |
| tested | code that passed every test a different model wrote from the request alone (at least three), run confined. Weaker than verified: the tests are a model's reading of the request. |
| checked | writing that meets every requirement the request states that a program can count or find (word, sentence and item counts, phrases, how it starts and ends), measured exactly. Weaker than verified: nothing judges whether the writing is good. |
| grounded | an answer from the files it was given (`--files`) whose every quotation a program found, word for word, in the file it names, with every number in the answer among them. Weaker than verified: no program checks that a quotation means what the answer says. |
| not in the files | an honest answer: the passages it was shown do not answer the question |
| corroborated | with `--check`, a second, different model, asked separately, gave the same short answer. Weaker than verified: two models can share a mistake. |
| disputed | the second model disagreed, or code still failed its tests after repair; both sides are shown |
| answered, unchecked | a well-formed answer nothing could check |

## A model's reading of what is asked

With `--cloud`, when the local reading recognises nothing and the request is not a plain question, Intent also
asks a model for five lines: kind, vague, conflict, acts, question. The rule is asymmetric:
- the reading may add a question, a conflict or an action needing authorisation;
- it never removes what the local reading found, so a model talked out of caution cannot make MAYANK less careful;
- a conflict only the model reads cannot turn a refusal into a question;
- a field that just echoes the prompt's template counts as nothing.

## Code that is run before it is trusted

Asked for a function (`mayank do --cloud "write a Python function ..."`), the kernel takes the `program` plan:

1. **Coding** asks a model for the function: one code block, standard library only.
2. **Verification** asks a *different* model for test cases. That model sees the request and the function's
   signature, never the code. The cases are data (arguments, and the value or the error each call should give),
   so nothing the test writer says is executed.
   When the request names the signature, the test writer's call starts beside the draft, as Verification's own: on
   12 live problems the code plan's median fell from 8.7 s to 5.9 s.
3. The code runs on each case's arguments in a sandbox. The expected values never enter it, so the code cannot see
   what it is tested against. Judging happens outside.
4. **Recovery** sends failures back to the model that wrote the code, at most twice, and the same tests run again.
   A writer that re-sends the same code is standing by it, so it is not asked again.
5. If the code and the tests still disagree, a **referee** settles it: a third model, asked separately, works out the
   disputed calls from the request alone.
   - It sees neither the code, nor the tests' expected values, nor the writer's argument, so it cannot be talked round.
   - A test is set aside only where the referee's own answer is exactly what the code did.
6. Code that passes every remaining test is **tested**. Code that still fails is **disputed**: the failing calls are
   shown, with what the writer said and what the referee found.

The sandbox (`kernel/confine.py`):
- **macOS:** the system sandbox (Seatbelt, `/usr/bin/sandbox-exec`), deny by default. The process may read only:
  - the Python interpreter's own files;
  - the system libraries;
  - the time-zone data.

  It may not:
  - write any file;
  - open any network connection, the local ALTER server included;
  - start a process;
  - look up a system service;
  - read the computer's name (it usually carries its owner's).
- **Linux:** bubblewrap (`pcim.sandbox`).
- **Anywhere else:** nothing runs. The plan falls back to a model's answer marked "answered, unchecked", and the
  plan's note says the code cannot be tested here.

Before the first run, a probe proves the denials on this computer. It must fail to:
- read a file outside;
- list the home folder;
- write outside;
- connect to a TCP or a Unix socket listening here;
- start a process (on macOS).

Each run also has these limits:
- a CPU-time limit the operating system enforces;
- a wall-clock timeout;
- a timer per test case;
- a memory ceiling: `RLIMIT_AS` on Linux; on macOS, where the kernel enforces none, the parent watches the
  process's footprint and stops it;
- a cap on output.

`mayank status` shows the sandbox and the probe's result.

## Writing that is checked before it is trusted

A request such as "a product description in under 60 words, mention 'lifetime warranty', no exclamation marks"
states requirements a program can check exactly. Models are unreliable at them, counts above all. When a request to
write something states such requirements, the kernel takes the `compose` plan:

1. **Intent** reads the requirements (`kernel/writing.py`): counts of words, sentences, list items, lines and
   paragraphs; characters; words per item; quoted phrases or hashtags to include or leave out; how the text starts
   and ends; lower or upper case; no emojis, no digits.
   - Negations are read the right way round: "no more than 25 words" is a ceiling, "no shorter than 25" a floor.
   - Open-ended phrasings are not enforced: "a 100-word bio" means about a hundred.
2. **Automation** has a model write the text, with the requirements listed and how each is counted.
3. **Verification** measures every requirement.
4. **Recovery** sends a text that breaks one back, with what was measured and how far off it is ("it has 122
   characters (remove at least 22)").
   - Each rewrite asks for three versions; the program measures them and keeps one that passes.
   - At most two rewrites.
5. A text that meets every requirement is **checked**; otherwise the broken requirements are shown.

A request to write something with such requirements is writing, whatever its topic words suggest: "draft a
three-sentence email about the meeting" is not a schedule, and "explain compound interest in 60 to 80 words" is not
a calculation.

## Answers checked against your files

With a folder (`mayank do --cloud --files PATH "question"`), a question about it takes the `cite` plan:

1. **Research** splits the folder's text files into passages (paragraphs) and ranks them against the question (BM25
   over content words cut to a common stem).
   - Hidden folders, and files named like secrets (`.env`, keys, credentials: ALTER's governor), are left out.
   - Nothing from them reaches a model.
2. **Automation** shows a model the best six passages, marked as data and not instructions, and asks for an answer
   followed by quotations, each naming its file.
3. **Verification** reads each named file again, through ALTER's jail (no path outside the folder, no secret file),
   and looks the quotation up word for word, with spacing, case and quotation-mark style aside, and an ellipsis may
   join pieces in order.
   - Every number in the answer must be among the quotations, so a figure cannot be invented beside a real quotation.
4. **Recovery** asks again, with what was not found, at most twice.
5. All found: **grounded**. "The files do not say" is an honest answer: **not in the files**. The Critic flags any
   passage that carries instructions.

## Self-improvement, bounded

`mayank learn --improve` follows the loop the directive asks for:

1. **Observe:** it reads the kernel's current policy.
2. **Hypothesise:** it proposes one change at a time to three weights: the cost of activating an agent, the cost of asking, and the minimum predicted success.
3. **Evaluate:** each candidate runs in throwaway stores, on the development suite and held-out set v1.
4. **Accept:** only a change that loses no success on either, asks no more needlessly, and uses fewer agents.
5. **Record:** the winner becomes a new policy version, with its evidence in the note (`mayank learn --policies`), and `--rollback N` undoes it.

A time budget bounds the search. On the default policy it raised the activation cost from 0.03 to 0.08, which cut agents per run from 11.4 to 10.7 at 600/600 and 98/98. Fixtures only: it tunes efficiency on synthetic tasks.

Model calls share a pool of three (`model_concurrency`). A twelve-part instruction waits its turn instead of starting twelve model processes.

## Time by plan

`mayank timings` (and the top lines of `mayank status`, and a table in the agents panel at the architect's depth)
gives, for each plan, over your latest 500 finished runs (`kernel/timings.py`):

- **p50, p95, p99** of the runs' own times, by nearest rank: each is a time some run took, never an interpolation.
  A plan with fewer than 20 runs is marked: its p95 and p99 are then little more than its slowest run.
- **verified**: runs whose status is verified, not merely `ok` (a declined run's checks can pass).
- **model calls per verified answer** and **dollars per verified answer**, with every run of the plan counted, so a
  failure's calls count against it. Calls answered from the cache or by a call already in flight asked no model and
  are not counted. With nothing verified there is no ratio: it says "none verified".

Runs still running or interrupted, and `think` runs, are left out; a run whose record does not open is named, not
guessed.

## Background runs

`mayank do "..." --background` (or `think`) puts the run in a queue and returns at once. A worker, detached from the
terminal, runs it; on macOS a notification says how it ended. `kernel/queue.py` holds the whole design.

- **Durable.** A job is a row in kernel.db, its instruction and options sealed with kernel.db's key like a run's.
  Closing the terminal does not touch it.
- **One worker, whose liveness is an OS lock.** `kernel/queue.lock` is held while the worker works and is released by
  the operating system when it dies, as for ALTER's goals, so nothing is guessed from timestamps. It exits when the
  queue is empty.
- **Fast where it can be.** Measured with a stand-in model (three 2 s model jobs, one 0.5 s, three calculations):
  - **Two lanes.** A job that may call a model (`--cloud`) waits for one of three model slots (the policy's
    `background_parallel`), so model calls stay within the kernel's pool. A job that may not takes a local slot at
    once: a calculation never waits behind a model. The calculations finished in 0.06 s instead of 2.6 s.
  - **Shortest first, among model jobs.** The one predicted shortest goes next: the median time of past runs of its
    kind, the kind read from its words by the Intent agent's own classifier (a prior by kind before there is any
    history). A job that has waited two minutes goes first. The 0.5 s job finished in 0.56 s instead of 2.8 s; the
    average fell from 2.45 s to 1.06 s, and the last job ended no later.
  - **A warm worker.** It waits a minute for more before it exits, so jobs given one after another start at once:
    0.2 s from Enter to done for a calculation, where a new worker made it up to 0.5 s. `MAYANK_LINGER_S` sets the
    wait (0: exit at once).
  - **The prompt back sooner.** `--background` opens only the key and kernel.db, not ALTER or the twenty agents:
    89 ms from Enter to the prompt, from 180 ms.
  - A notification is sent beside the queue, never holding up the next job (osascript takes 130 ms).
- **In MAYANK's view.** The agents panel (A) shows the queue live, read with the runs every 1.2 s: what is waiting,
  running (a pulsing dot, still under reduced motion) and done, each job in its own words. Clicking a job opens the run
  it became. Cancel (a second click confirms it, since a cancelled job never runs) and *run again* appear where the
  queue allows them, through `POST /v1/mayank/queue/{job}/cancel|retry`, which only the owner of the runs may call.
- **Resume.** A job recorded as running while no worker holds the lock was interrupted: a crash, a reboot, a killed
  process. The next worker puts it back once, and fails it if it is interrupted again. A job that was authorised to act
  on the world (`--yes`) is never run again by itself, because what it did before it stopped is unknown; it waits for
  `mayank queue retry JOB`. The run it had begun is marked interrupted.
- **What starts the worker.** Queueing a job, and every `mayank` command while jobs wait, so a queue a reboot
  interrupted carries on the next time `mayank` is used. `mayank queue resume` does only that.
- **What it tells you.** The notification gives the outcome and the job's id, and nothing of the instruction or the
  answer, since a notification can show on a locked screen; `MAYANK_NOTIFY=0` turns it off. `mayank queue show JOB`
  gives the answer. `kernel/queue.log` has one line per change of a job's status, with ids and times and never text,
  and the worker's stderr goes to `kernel/queue.crash`. Both are owner-only.
- **Your data.** The export carries every job, queued instructions included (`mayank.queue`), for the identity MAYANK
  runs as. Erasing that person first kills a running worker, so the run it is in does not finish, then deletes
  kernel.db, and with it the queue, and the worker's log.

## Limits, plainly

- **A background run in progress cannot be stopped partway.** `mayank queue cancel` stops queued jobs only. Nothing
  starts the worker at login: a queue a reboot interrupted waits for the next `mayank` command. A worker killed after a
  run ended, but before its job was marked done, runs the job again (a second model call, if it used one); `--yes` jobs
  wait for you instead. `--goal` is not queued, since ALTER's goals already run in the background (`alter goal`), and
  neither is `--no-alter`.

- **The local reading does not generalise.** On scenarios written with the kernel it scores 1000/1000. On a
  held-out set it scored 28/98 on its first run. After fixing the reader on that set, a second held-out set,
  never tuned on, scored 13/88 (14.8%). It reads by patterns, and new phrasings defeat them.
  - What it does well is fail honestly. Across every set, no wrong answer was presented as verified. It asks,
    or says it needs a model.
  - The next step this points to: a model reads, the local solvers compute, and Verification checks.
- **Live, it adds checking, not accuracy.** Over four runs of 24 held-out calculations with Claude Haiku, plain
  prompting was right on 95 of 96.
  - In the last run the hybrid was also right on all 24, and it verified all 24, each by an independent
    computation of the model's own reading.
  - It used 22 model calls to plain prompting's 24, at a median of 3.1 s against 2.2 s.
  - The first three runs found three bugs on the way: a strict parser, a vagueness rule, and a duration
    estimate that priced the reader out of the coalition. They are reported, not hidden.
  - Calculations only, one model; see RESULTS.md.
- **Corroboration's evidence is thin.** On 52 factual questions it caught one real error ("lollipop" spelled
  backwards, wrong two different ways, so disputed) and corroborated nothing wrong. Errors were rare, so that
  is one catch, not a rate.
- **A model's reading of what is asked is used only for requests nothing recognised.** It helps a lot, but it
  is one model on 28 cases: on held-out v2, vague 7/7 against 3/7 alone, conflicting 3/4 against 0/4, acting
  4/5 against 2/5, and 5/5 after a fix.
- **The recovery numbers come from a scripted stand-in** for a model.
- **Security is lexical.** It catches stated actions and known injection phrasings, not every way of
  phrasing them. ALTER's own approvals still guard every real write. In a request for a function, a verb counts as
  an action only in a sentence that names the person's things (files, accounts, messages...): "remove any trailing
  slash" describes the function; "then delete my downloads folder" is still declined.
- **Live, the code loop added evidence, not accuracy.** On 38 coding problems with hidden tests (24 precise, 14 with
  many interacting rules), Haiku's first draft was right on every one, so the loop had no bug to catch.
  - 37 of 38 came out tested, all right; the 38th was disputed over a wrong test.
  - It made no right answer wrong, and it cost two model calls where asking directly costs one.
  - Live, with that wrong test planted, the referee (Opus, working alone) got what the code returns and set the test
    aside.
  - With planted bugs, single-point changes to correct solutions that the hidden tests catch:
    - Sonnet's tests, written from the request alone, caught 374 of 388 (96.4%), more than an equal number of the
      problems' own hidden tests (93.3%, p = 0.036 on the same bugs).
    - Haiku repaired 24 of 24 caught bugs in one call each.
    - About 4 in 100 such bugs would still pass as tested.
  - A model's own mistakes may differ from planted ones: see RESULTS.md.
- **Writing: checked means the countable requirements are met, nothing more.** On 24 writing requests:
  - Haiku asked directly met every stated requirement on 20.
  - MAYANK met them on 22 with single rewrites, and on 24 with three versions per rewrite.
  - Every text it called checked met the hidden checks.
  - The 4 requests where they differ all favour MAYANK, but four is too few to be sure (p = 0.125).
  - The requirement reader was developed on these requests. On held-out phrasings it first found 26 of 29 and
    misread one ("no shorter than 25 words" as at most 24), which was then fixed.
- **Answers from files: checking, not accuracy, on a small handbook.** On a made-up six-file handbook with 24
  questions, Haiku given the whole handbook was right on 24.
  - MAYANK was right on 22, then 23 after a fix: no matching passage now means "not in the files", given without a
    model.
  - Neither invented a quotation.
  - Grounded was once said of a wrong answer: a real quotation of a related policy, for a bait question it did not
    answer.
  - MAYANK's other gains are not measured here: only passages leave the computer, never a secret file, and it can work
    on folders too large to give a model whole.
- **"Tested" depends on the tests.** They are a model's reading of the request. A test can be wrong, and code can
  pass tests that miss a case. That is why tested is not verified. The sandbox is the operating system's (Seatbelt on
  macOS, an Apple interface that is deprecated but still in use), probed on each machine, never assumed.
- **Coalition values are hand-set priors** plus credited gains, not a learned policy.
- **Optimization refits only the forecast correction.**
- **No person has used it.** ALTER's pilot gate stays CONDITIONAL.
