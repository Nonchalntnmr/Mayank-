# MAYANK in the terminal

`mayank` opens MAYANK in a terminal. `mayank cockpit` opens the same session in the browser. Both are windows onto one runtime (`src/pcim/horizon/`). A question asked in either one shows up in both.

```
mayank                 the terminal view (--lite: no motion)
mayank cockpit         the spatial view: ALTER's page at /mayank, signed in with a one-time code (--agents: the kernel's runs)
mayank session         what the shared session log holds; `mayank session forget` deletes it
```

Inside the terminal view:

| | |
|---|---|
| `enter` | ask |
| `/m TEXT` | search your records |
| `tab` | move into the claims or results list |
| `enter` on a claim | open its evidence, method, history and receipt |
| `/check` | send the claims to a second, different model (one model call) |
| `/halt`, `/resume` | the stop-all switch (the same one the page uses). It stops actions (writes, test runs); a question is still answered, and the title row says so: "actions halted · questions still answered" |
| `/forget` | delete the session log |
| `/lite` | turn motion off or on |
| `/cockpit` | open the page |
| `/model haiku` | answer with that model from now on (faster and cheaper than what routing may pick) |
| `/model auto` | let routing choose again; `/model` alone lists the models you may use |
| `/why` | the last answer's receipt: where it was routed and why, the model, cost, records sent, every check, and every model routing considered |
| `/plan TEXT` · `/ask TEXT` | make it an objective, or a question (said plainly, an ambition becomes an objective without it) |
| `/answer TEXT` · `/approve` | answer the objective's questions in your words; approve it (in a project folder it starts working at once; each write and test run still waits for you) |
| `/allow` · `/allow all` · `/deny why` · `/show` | answer what the run waits on; see what it would write first |
| `/done ID` · `/retry` · `/stop` | you did your part · re-run a stopped part · cancel the run |
| `/autonomy low` · `/autonomy medium` · `/autonomy off` · `/autonomy` | in this project, let actions at or below that risk go ahead without asking (high always asks); end it; see it |
| `/undo [TASK]` | undo the latest write in this project, or the one named |
| `/yes` · `/no` · `/fixed` | did the answer work? MAYANK learns from it, and shows how its belief moved |
| `/plain` | hand over to the classic session (goals in a project folder, approvals, steering) |
| `esc`, `ctrl-c` | while something runs: drop the questions waiting, then stop a kernel run at its next step, then (for a model call, which cannot be interrupted) stop waiting: the call finishes on its own and its answer is dropped. `ctrl-c` quits when nothing runs |
| `←` `→` on an open claim | choose among the records it rests on; `enter` opens that record |
| `?` | list the keys |

While a model works, the screen says which and for how long ("waiting for opus · 4 s"), from this window's own clock.

## One front door, one view

`mayank` is one command (`src/pcim/front.py`, docs/MAYANK_CLI.md). With no arguments, at a real terminal, it opens this
view; everything else (`mayank "…"`, `ask`, `plan`, `execute`, `research`, `update`, the phone line, `--json`) is the
front door's. A request typed into the view goes where the front door would send it (`front.route`, no model call):

| route | when | what happens in the view |
|---|---|---|
| kernel | a calculation MAYANK's solvers recognise, or one function to write | the kernel's agents run it (`Runtime.kernel_run`); a calculation is computed here and checked a second, independent way, with no model; its claims are **computed and checked**; ctrl-c stops it |
| ask | any other question | answered from your cited memory and notes through ALTER's governed ask (one model call); its claims are checked against your records |
| goal | inside a project folder ALTER may work in | answered as a question here, and the view says how to have MAYANK work on it instead (`/plain`, or `mayank execute "…"`) |

Every turn is kept sealed in kernel.db (`front.add_turn`), so `mayank history` and `mayank resume` see it. Home also says
what the kernel holds: jobs running or waiting in the background, and answers in the last day it did not vouch for.

## Ambition, not instructions

The person says what they want; MAYANK does the rest of the asking. Three things in the view carry that, each built on
machinery ALTER already had:

**An ambition becomes an objective.** A sentence that wants something ("I want to start a weekend bakery delivery
service in my neighbourhood") is told from a question by plain rules that say why (`horizon/objective.py`
`is_ambition`; `/plan` and `/ask` override them). It goes to ALTER's intent compiler: one routed model call in plan mode,
checked by code, with every action the person asked for kept as an outcome. The view shows the objective in the order a
person reads it: the goal; the readings of the sentence with their probabilities when it can mean more than one thing;
what they will have and whether MAYANK can do it or it is theirs to do; when it is done (the success criteria); the way
there, in dependency levels; what was assumed; what MAYANK needs from them. `/answer` gives it their words and it is
compiled again as a revision; `/approve` records the decision. Nothing runs from the view: in a project folder the
approved objective runs through ALTER's governed agent, writes and test runs still needing approval.

In the nucleus the person stays at the centre: the body does not dissolve for an ambition. The objective unfolds around
the figure, its steps on rings outward from the chest (one ring per dependency level, joined where one step waits on
another), the outcomes outermost; each reading of the sentence is a branch from the head as long as its probability,
amber while MAYANK must ask which was meant (intent divergence, from the compiler's own `interpretations`). Positions
are layout; what is drawn is the record.

**An approved objective runs in the view.** In a project folder ALTER may work in, `/approve` starts it at once
(`Runtime.run_objective`): the same governed agent session `ci execute` runs (plan_exec), every tool call passing the
governor, so each write and test run still waits for the person unless they granted autonomy. Approving the objective
authorized no tool. The view says how the run stands, from the plan's own record: each step's state (done, working,
waiting for you, incomplete, yours), what is happening now (from the audit chain: what it wants to do, what you allowed,
what finished and how long it took), and how many outcomes are met. When it waits, it says exactly for what: the tool,
the file or command, why, and how much it would write. `/show` opens what it would write in full; `/allow` lets the first
action go ahead (`/allow all`: every one waiting), `/deny why` refuses it; each answer is resolved under the plan's lock,
as `ci approve` does, and the run carries on. `/done ID` marks a step only the person can do, `/retry` re-runs a stopped
part, `/stop` cancels the run, and `/halt` still stops everything. The view never allows an action for the person.

**What the objective allows, before anything runs.** The approved objective's scope (its sealed IR: the permissions its steps need, its hard constraints such as "do not modify any file", and the files it names) travels with every action its run proposes (`intent_trace.scope_of`, sealed with the task). The governor refuses an action outside it when it is proposed and again when it is about to run (`Governor.decide`, `Governor.recheck`), so a read-only objective leaves your files unchanged and starts no test run, even under an autonomy grant, after an approval or after a restart. A plan narrows authority and never grants it: an action inside its scope still needs everything it needed before. The check made after the actions stays, as a second line. A message sent outside a plan ends the scope for what is proposed after it; a legacy plan with no IR has none.

In the figure each step takes its recorded state: done steps brighten, a working step breathes cyan, a step waiting on
the person is amber, their own part is copper, and every action the agent takes travels out from the person to the step
it serves.

**Autonomy follows the stakes.** Every write and test run now carries a risk level, with its reasons, worked out by
plain code from the action itself (`src/pcim/risk.py`):

| level | what it covers |
|---|---|
| low | reversible and contained: a new file, a small edit, a test or a document (every write keeps the bytes it replaced, so `/undo` restores it); tests re-run with no change since the last run, or run confined |
| medium | reversible but large or consequential: a rewrite of most of a file, a very large or hidden new file; tests that would run code MAYANK just wrote, on this computer, unconfined (a test run has no undo) |
| high | runs code, changes what gets installed, or destroys work: build, CI and dependency files, scripts, anything under `scripts/`, `bin/` or `.github/`, a write that removes most of a file, anything that configures how the tests run |

`/autonomy low` (or `alter permissions autonomy grant --risk low`) lets low-risk actions in this project go ahead
without asking, within the grant's actions and minutes; `/autonomy medium` adds medium. A high-risk action asks under
every grant, including grants made before calibration. The governor assesses the risk again at execution time and
refuses an action whose risk rose since it was allowed. Every ask says why it asks, with the risk; an action that went
ahead on its own says so in the activity line; `/undo` reverses the latest write (or the one named), and
`/autonomy off` ends it. Without autonomy nothing changes: everything asks, now with its risk shown.

**MAYANK understands the person first.** Before an answer, one line says what shaped it: the mode the request was taken
in and why (a skill the person is growing is taught rather than done for them) and how they asked models to be chosen.
It is read from their settings and growth record (`Runtime.for_you`).

**Every answer can teach it.** `/yes`, `/no` or `/fixed` goes through ALTER's own outcome path (`record_outcome`). That
updates, in closed form, the Bayesian linear policy that chooses which of the person's records go with a request, under a
token budget and a privacy cost (policy/learned.py: the knapsack of the objective in docs/03). The view draws the belief
before and after, the posterior predictive for this answer's context as two curves, with the numbers. One lesson moves it
a little (on the live run: 0.60 ± 0.34 to 0.64 ± 0.33); it is shown exactly as it moved.

**The model was chosen under constraints.** `/why` lists every model routing considered and what kept or ruled each out
(a vendor the person has not granted, a context window too small, unavailable, a test double), then the chosen one and its
fallbacks. Model selection stays beneath the surface and is one key away.

## One design system

The terminal does not have a design language of its own. `horizon/design.py` holds the website's values, copied from `dashboard/mayank.html` (its CSS custom properties) and `dashboard/mayank-gl.js` (the shader's named colours). A test fails if the page changes and this file does not.

| token | value | meaning, on the page and here |
|---|---|---|
| `--bg` | `#050403` | the near-black room |
| `--ink`, `--ink2`, `--ink3` | `#efe8db` at 100 / 80 / 62% | text, then quieter text |
| shader `PLAT` | (0.98, 0.90, 0.80) | a lit record |
| shader `CYAN`, `--cyan` | fibre and `#86c9cf` | something pending or in flight |
| shader `VIOLET` | (0.52, 0.42, 0.80) | structure that carries no record |
| shader `AMBER` | (0.93, 0.67, 0.30) | a contradiction |
| `--copper` | `#d6935f` | warm body light and the accent |
| wordmark | `M A Y A N K`, weight 300, spacing 0.56em | one space between letters in a terminal cell |

The site is warm platinum and copper on near-black. Violet appears on the site only as the dim structure, so that is the only place it appears here too. Nothing in either palette is green.

## The runtime and its events

`horizon/runtime.py` takes a question through these steps. Each step emits one event, at the moment it becomes true:

| event | what it records | where it comes from |
|---|---|---|
| `intent` | the question and its subject words | `mayank.content_words` |
| `retrieve` | the nearest records, their scores, and which are about the question | `mayank.search` (the store's embedder plus word match) |
| `orchestrate` | the chosen model and its fallbacks; no model is called at this step | `ci.route` |
| `answer` | the model, cost, seconds, which records were sent, and whether the answer came from the test double | `mayank.ask`, governed as always |
| `claims` | the answer's checkable sentences | `verify.split_claims` |
| `verify` | one claim's state, its evidence and the method used | `verify.match`, or a second model |
| `contradiction` | a claim whose support is itself contested | a memory conflict, or a dispute |
| `correction` | a second model's correction, kept beside the claim and never written over it | `verify.parse_check` |
| `execute` | an action ALTER took | the audit chain (`mayank.events`) |
| `complete`, `halt`, `resume`, `error` | end of a step, the stop-all switch, a failure with its reason | |

The events go into one log, `horizon/bus.py`. The log is a policy state in the person's store, sealed with their key like every other record. Writes go through a database write lock, so the terminal process and the server process can append at the same moment without losing an event. The log keeps the newest 400 events.

Both windows rebuild the current turn with the same rules: `horizon/session.py` in the terminal and `dashboard/mayank-session.js` on the page. A test replays one event log through both and requires the same result.

The two directions work like this:

- **Terminal to page.** The page long-polls `GET /v1/mayank/session`, lights the records each event names, and shows the turn in its own type (screenshot: "SESSION · ASKED IN THE TERMINAL").
- **Page to terminal.** `POST /v1/mayank/ask` now goes through the same runtime. Its response is a superset of the old one, plus `claims`. The terminal polls the log and shows "asked in the cockpit".
- **Shared controls.** `POST /v1/mayank/session/check` checks the current turn from either window. `DELETE /v1/mayank/session` deletes the log. Halt and resume use the switch the page's halt route already uses.

## Two forms: the body and the field

At rest the records stand in the page's own body: the same 26,000 points the page ships
(`dashboard/mayank-body-26000.bin.gz`), coloured as its shader colours them. The membrane is drawn as a luminous outline,
the nerve fibre is restrained cyan, the brain glows from copper to platinum, and the atmosphere is faint violet. Each
record stands in its region, from the page's `mayank.REGIONS`: memories and hypotheses in the head, projects, goals and
plans in the torso, runs, agents and tasks in the arms, and claims and evidence in the legs.

When a question arrives (`intent`), the records leave the body for their places by meaning, each on its own small delay.
They return about six seconds after the work is complete. A search, an open record or a claim keeps the field form while it
is on screen. A band of light runs down the body for a real event in flight (an answer, a verdict, a contradiction, an
action); in reduced motion it is a still glow.

## What the nucleus shows

Every visual property has one meaning, written in `horizon/nucleus.py`:

| property | meaning |
|---|---|
| position (field form) | where the record sits in the field: its text embedded by the store's embedder and projected to 3D. These are the coordinates the page uses. Near means similar. |
| position (body form) | the record's region of the body, by its kind, as on the page |
| brightness at rest | the record's weight in the field (a memory's confidence, lowered once superseded), faded by age with a stated 30-day half-life |
| brightness during a question | the record's measured relevance to the question (the search score) |
| links | recorded relations (supersedes, contradicts, derived from); contradictions are amber |
| pulse | an event that names the record |
| branches above | the routed model and its fallbacks; the one that answered turns platinum |
| nodes below | the answer's claims; the selected claim is joined to the records it rests on |
| violet shells | structure only; they never carry data |

When no event arrives, nothing changes state. A test runs 400 steps with no events and checks that the nucleus stays at rest. Reduced motion (`MAYANK_REDUCED_MOTION=1`, or `--lite`) stops the rotation and the breathing.

## Claims and verification (Third Eye for an answer)

Each state says how the claim was checked:

| state | display text | meaning |
|---|---|---|
| sourced | **near your records** | The closest sentence of a record sent with the question says what the claim says (strength `aligned`), or is close in meaning with nothing in it differing (strength `near`). Three or more content words in a row that the sentence does not have are a part of the claim it does not say, and are never shown as near. The record is named, with its raw similarity and the embedder's relevance band. The claim view also says: *close is not the same as saying it: open a record to read what it says.* |
| partial | **partly in your records** | Part of the claim is in a record; the part that is not is named, and is unchecked. |
| contradicted | **a record may say otherwise** | The closest record sentence is about the same thing and differs in a number, date, name, negation or opposite word; the difference is named. A flag to look at, not a verdict: the claim is not called false. |
| unsupported | | No record of yours supports or contradicts it; it is the model's statement alone. |
| agreed | | A second, different model did not dispute it. This is agreement, not evidence, and it is never shown as "verified". |
| disputed | | A second model disputed it. Its reason and correction appear beside the claim. |
| contested | | A record the claim rests on contradicts another of your memories. |
| computed | **computed and checked** | The kernel computed it here and checked it a second, independent way (for example, recomputed with exact fractions); no model was asked. The only state backed by an independent method. |

If no second model is available, `/check` says so and sends nothing.

How often the states are wrong was measured on a fresh set that an independent author wrote, with research notes
from 20 fields; the [results](../experiments/claims/RESULTS.md) give every figure. The held-out half was never used
to build the check, and the figures below use the default embedder.

- **"near your records":** wrong for 7 of 60 claims the notes do not back (12%, 95% interval 6% to 22%; it was 25%
  before the missing-clause rule). With the lexical embedder (hashing-512, used when the semantic extra is not
  installed) it went from 7 to 6, not a significant change.
- **"a record may say otherwise":** fires on 7 of 55 claims that nothing contradicts (13%).
- **Missed support:** 7 of 20 claims the notes do back are not shown as near.

The notes were constructed, and the claims were read one at a time.

## Answers as objects

`horizon/blocks.py` turns the model's Markdown into blocks:

- spaced-capital headings
- wrapped prose with bold text and cyan code
- links as numbered citations, listed under the answer
- lists with a hanging indent
- code with a gutter and its language
- tables on hairlines
- LaTeX turned into Unicode (`\frac{x^T A x}{x^T x}` becomes `(xᵀ A x)⁄(xᵀ x)`)

A table whose last column is all numbers also gets bars, drawn from those numbers and nothing else. No `#`, `*`, backtick or pipe reaches the screen.

## Home

Home shows only what is recorded and needs the person:

- active goals
- actions waiting for approval
- beliefs due to resolve
- watch alerts
- running runs
- records added this week
- what the audit chain recorded since the terminal last closed (counts by event, no text)

A source that cannot be read is named, never filled in. When nothing is waiting, home says "Nothing is waiting on you." and nothing else.

## What MAYANK can do for you (discovery)

Most of what MAYANK can do is invisible until someone says it exists. `/discover` (and `mayank discover`) reads your
store and names a capability only on evidence of your own, with its numbers: what MAYANK would do, the exact command,
and what it will not do. Home shows the two strongest under "you could also". Enter on one puts its command in the
composer for you to edit and send; nothing is sent for you. `/discover no N` hides one for good (sealed, and recorded
in the audit chain as `discover.dismiss`). It only reads, on this computer: counts from plain columns, the session
log, the text of the newest 150 model requests, and for the retraction check the DOIs in your notes. Nothing is
called and nothing leaves the computer. A capability is never offered once your store shows it used (the audit
chain, your settings, or for `/check` the session log).

| capability | shown when your store holds | command |
|---|---|---|
| Calculations, computed here | 2+ recent model requests the kernel's solvers compute exactly (with what they cost) | type the calculation |
| Ambitions become objectives | 2+ recent requests that asked for something to be done, answered as questions | `/plan …` |
| Let low-risk work go ahead | 3+ low-risk actions approved by hand in this project in 30 days | `/autonomy low` |
| Undo any write | writes MAYANK made on its own under autonomy, none undone | `/undo` |
| One switch stops everything | an active autonomy grant or a running goal, never halted | `/halt` |
| Teach it what helps you | 5+ answers that carried records to learn about, none rated | `/yes` `/no` `/fixed` |
| A second model on every claim | 2+ recent claims resting on nothing in your records, and a second model to ask | `/check` |
| Answers from your own notes | 3+ recent questions that found nothing of yours, and no notes or vault | `mayank research add PATH` |
| Test a claim against your notes | 10+ notes and no claim tested | `mayank research "…"` |
| Keep watching a claim | a claim tested and none watched | `mayank research watch "…"` |
| Know if a paper you cite is retracted | DOIs cited in your notes, and the check off | `mayank research retractions on` |

Strongest evidence first: a suggestion's strength is its count over the threshold in the table. On the demo store
of the live runs it read in 11–12 ms and offered two: undo (three writes had gone ahead under `/autonomy low`) and
teaching it what helps (five answers carried records, none rated).

## What you know, measured on you (`/you`, `/try`)

MAYANK's bet is a question about the person, not the AI: does working with it raise the rate at which you can do
things yourself? `/you` (and `mayank you [--json]`) answers it only from what you did without help, never from how
often the AI succeeded (`pcim/you.py`, over the attempt log and BKT of `growth.py`, the self-checks of
`beliefs.py` and the spaced review of `spacing.py`):

| group | shown when |
|---|---|
| know | mastery of at least 0.85 (Bayesian Knowledge Tracing) on at least 3 attempts alone, the last one right |
| think you know | you do at least 0.25 better with help than alone (3 or more each), or you said you were at least 0.2 surer than you turned out to be on 3 or more self-checks |
| yet to discover | skills you have only ever done with help |
| check again | due for another check alone by the spaced-review schedule (FSRS-4.5's published defaults) |

The headline answers the question itself: your unassisted attempts, first half against second half (a change of 0.2
either way is "better" or "worse"), with the counts; until there are 6, it says how many more.

`/try [skill]` is one check on your own; with no skill named, the one whose predicted success alone is nearest 85%:

1. how sure you are that you can do it alone, before you see anything (50, 60, 70, 80, 90 or 99%);
2. a question and its reference answer, written by a routed model that is sent the skill's name and nothing else of
   yours (it is written while you decide how sure you are, and shown only after);
3. your answer, typed without help; it stays on this computer, nothing is sent;
4. the reference answer, then your own mark: `/right` or `/wrong`. Only your mark is recorded, as an unassisted
   check (`beliefs.record_selfcheck`), so mastery, review dates and your calibration move. `esc` abandons the check
   and records nothing.

Measured (2026-12-18, a demo store in a real terminal, claude-cli): the question was ready 0.47 s after the
confidence was typed, 3 s after `/try`; written after the confidence instead, it took 7.35 s (Sonnet, as routed).

Limits: you mark your own answer, and the reference answer is the model's, not checked; one person's attempts are
small samples, so a skill needs 3 attempts before it is placed and the headline needs 6; it describes these skills,
not intelligence or ability in general.

## Measured

All numbers were taken on 2026-12-17 on this machine: macOS 27.2, arm64, Python 3.14.

**Start-up**, measured in a real pseudo-terminal on a throwaway demo store (`mayank`, 120×36, MiniLM):

| | before | now |
|---|---|---|
| wordmark on screen, composer usable | 0.18–0.19 s | 0.18–0.21 s |
| your records on screen | 3.56–3.61 s | 0.28–0.33 s |
| a question typed at once, answered (offline double) | after the records | 3.2–3.4 s |

The records used to wait for meaning space: every start embedded every record again (2.4 s for 1,500 records,
growing with the store) after importing the embedder (3.3 s). Now a memory's place comes from the vector the store
already holds for it (sealed with your key, re-embedded by the engine whenever the embedder changes), the records
are drawn at once in the body, and meaning space follows in the background. The view stays in the body until the
places are real.

**The first question** no longer waits for the embedder (2026-12-18, the same harness at 150×45 on main after #222,
three runs each, the question typed the moment the records appear):

| | answered after Enter (offline double) | the view's own "in N s" |
|---|---|---|
| before: the search waited for sentence-transformers to import | 3.45–3.73 s | 3.3–3.7 s |
| now: the cached MiniLM runs in numpy | 0.11–0.12 s | 0.1 s |

Every question embeds its text (the search, the learned router, the claims' check), and the first embedding of a
sitting used to import torch and sentence-transformers first: 3 to 6 seconds. Now calls of up to 64 texts run the
same model in numpy (`pcim/minilm.py`): the same weights from the Hugging Face cache, the same tokenizer, mean
pooling and normalisation, ready 0.23 s after the process starts, 11 ms a question, torch never imported. Measured
against sentence-transformers' own vectors: cosine at least 0.9999998 on hard text (accents, CJK, emoji, a
256-token truncation, zero-width characters) and on 1,500 random sentences, and the same ten nearest for every
query tried. The view loads it in the background as it opens. torch stays faster for big batches (1,500 texts in
4.3 s against 18 s), so a call of more than 64 texts (re-embedding a store) still goes to sentence-transformers
where it is installed. A model it does not recognise, or no `tokenizers`, falls back to sentence-transformers.

On exit the terminal is restored (exit status 0, alternate screen left).

**One live question** on a demo store, pinned to `claude-cli:opus` ("In three short paragraphs, how should I plan
a week of studying linear algebra?"):

| | first words on screen | whole answer |
|---|---|---|
| before: planner on Opus, nothing shown until the end | — | 16.2 s (8.0–8.4 s on the other runs) |
| now: planner on Haiku, the answer shown as it is written | 3.75 s and 4.49 s | 8.0 s and 8.4 s |

Every question makes two calls: a retrieval planner writes up to four searches for your records, then the answer.
E2 measured planning with Haiku (recall at 10 from 0.72 to 0.86); it had been running on the answering model. It
now runs on Haiku through the same login (`PCIM_PLANNER_MODEL` changes it; `same` restores the old behaviour), and
not at all when the store holds nothing it could find. The receipt names the planning model (`plan_model`). Run
to run, the variation is large; these are single runs, not a benchmark.

**The planner started while you type** (2026-12-18, the same demo store, pinned to `claude-cli:opus`, "What should
I remember about how eigenvalues relate to PCA?", three runs each, alternating):

| | the planner's call | first words | whole answer |
|---|---|---|---|
| started when the question is asked | 1.65, 4.24, 8.04 s | 2.82, 5.72, 9.60 s | 7.2, 10.4, 14.2 s |
| started while the question is typed | 0.83, 0.84, 0.95 s | 2.24, 2.31, 2.61 s | 6.9, 7.0, 7.3 s |

Measured phase by phase first: of 2.92 s to the first words, the planner's call took 1.65 s, and every call starts a
fresh claude CLI, whose start-up and per-call setup run before the request is sent (the installed build without this
change spiked to 4.06 s on one of three runs too). The planner stays: it is what keeps a question to the records it
needs (E2: precision 0.29 against 0.04 unplanned, 5 records sent instead of 41). Its system prompt is fixed and its
model is Haiku, so the view starts its CLI at the first character of a question (not of a `/` command): the process
waits for its prompt and sends nothing until the question is asked, a call takes it only if it matches in
everything (binary, model, flags, environment, system prompt), and one not used within 90 s, or still waiting at
exit, is stopped. The answer's own call cannot start early: its system prompt holds the assist mode and the profile
chosen after planning. `cli_probe` now has a fourth trial, a prewarmed call: clean on CLI 2.1.316.

**An agent's steps start each other's CLI** (2026-12-18). An approved objective runs as agent steps, each a call
with the session's one system prompt. Inside the agent loop (`keeping_warm()`), each step takes the CLI the step
before it started and starts the next step's while its own call runs. A one-shot call (the claim verifier) starts
nothing, and the step after the last is stopped unused. Five steps back to back through the real CLI (Haiku, tiny
replies), two runs each:

| | five steps | steps 2 to 5, each |
|---|---|---|
| each step starts its own CLI | 7.74 s, 6.07 s | 1.15–2.03 s |
| the next step's CLI started during this one | 4.52 s, 4.24 s | 0.59–1.05 s |

Earlier (2026-12-17, before these changes): first answer at 6.1 s and 8.7 s on two runs, costing $0.021 and $0.025;
all claims matched to records within 41 ms of the answer; `/check` sent to `claude-cli:sonnet` disputed none of the
6 claims.

**Streaming and identity.** The answer is read from the CLI's stream-json output, whose last line is the same
result object the plain call prints, so receipts and costs are unchanged; claims and checks wait for the whole
answer. Only how the CLI prints changes. `python -m pcim.adapters.cli_probe` rotates through an answer, an
agent step, a streamed answer and (since 2026-12-18) an answer from a prewarmed CLI, recording each request
through its relay: on CLI 2.1.316 all four were clean.
An objective being compiled shows its draft (the most likely reading and the steps written so far) until code has
checked the finished reply.

**Frame cost** (`scripts/bench_horizon.py`, draw plus diff, synthetic fields):

| terminal | records | p50 | p95 |
|---|---|---|---|
| 80×24 | 4,000 | 2.5 ms | 2.5 ms |
| 200×60 | 1,000 | 3.3 ms | 4.4 ms |
| 320×90 | 4,000 | 5.0 ms | 5.5 ms |

Frames are drawn on the main thread and model calls run on a worker thread, so drawing never waits for inference.

Frame rate:

- 24 frames/s while something moves
- 12 frames/s for the first 8 s after, then 4 frames/s of checking, with nothing written while the picture is the same
- at rest, with no event, nothing drifts: the nucleus' sway, spin, breathing and wobble run only while a real state is
  active. Measured at 120x40 on an idle window: 36-54 KB/s before, 0 KB/s after. `MAYANK_AMBIENT=1` brings the
  slow drift back
- at most 6 frames/s in lite or reduced mode

Layout: below about 100x44 the nucleus is not drawn (the words keep at least 14 rows); at 104 columns and up it stands
beside them. The answer comes first, then how it was reached. A line under the wordmark names the model (routing, or
the one you pinned), what this window's answers have cost, and anything switched off. A mistyped `/command` says
"no command /x" and names the nearest; only `/m TEXT` searches.

If the measured frame time passes 60% of the frame budget, the number of structure points drops.

**Colour.** 24-bit colour is used when the terminal says it supports it. Otherwise the xterm 256-colour cube is used, and no colour at all with `NO_COLOR`.

## Not done, and why

- **Streaming covers the `claude-cli` provider only.** The governed `ask` path (consent, egress, audit, fallback) is unchanged; the answer is shown as the CLI writes it. The Anthropic API, OpenAI-compatible, Google and local adapters still return a whole answer, which appears the moment it arrives. Agent steps and retrieval plans are never streamed.
- **Gestures.** The cockpit is the page, so it keeps the page's camera-hands and XR as they are. Nothing new was added for gestures, and the terminal has none.
- **No voice in the terminal.** `alter voice` exists, but the terminal view does not use it.
- **The cockpit is the existing page plus a session panel.** It was not rebuilt; its renderer, shaders and body are unchanged.
