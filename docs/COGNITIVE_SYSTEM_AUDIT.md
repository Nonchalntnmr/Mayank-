# MAYANK as a personal cognitive system: where it stands (2026-11-28)

**Why this exists.** On 2026-11-28 the owner set a brief: MAYANK should be a universal personal
cognitive system. It should model the person, challenge them, show their knowledge as a living
universe, compile intentions into governed action, build their own capability, and prove all of it.
The brief's first step was an audit. This is it. Section by section, it says:
- what already runs and is tested;
- what exists only in part;
- what is missing;
- what is being built now, and what needs the owner's decision.

**Its rule is the brief's own.** Nothing here claims more than the code and the evaluations show. "In
progress" means a branch exists and is not merged.

MAYANK is the face of ALTER (`src/pcim/`): a local-first system that runs on the person's machine. The
cognitive layers below are ALTER's. MAYANK draws them as one field of real records (`docs/MAYANK.md`).

## Baseline (reproducible)

| what | value | how to reproduce |
|---|---|---|
| code | `main` after #43 (#29–#43 merged on 2026-11-28) | `git log -1 origin/main` |
| tests | 1164 passed, 12 skipped (macOS, Python 3.14) | `scripts/check.sh` |
| CI | ruff, pytest on Ubuntu 3.12 and 3.14 and macOS 3.14, confined Linux checks; all pass | `.github/workflows/tests.yml` |
| MAYANK | 480 real records at 60 fps on an Apple M5 (WebGL2, Chrome) | measured 2026-11-28 with the #32 build |
| MAYANK browser checks | the beliefs run, 42 of 42, on a fresh demo home | the end-to-end scripts described in `docs/MAYANK.md` |
| against direct use of a model | eval_v8 passed its preregistered **non-inferiority** gate. No superiority is claimed. Asking for missing facts and first-pass success favoured direct use (not significant). | `experiments/eval_v8/` |
| with real people | pilot designed, decisions recorded, setup verified on the owner's machine (C11), one command per task (`alter pilot`), **not run** | `docs/release/PILOT.md`, `V1_GATE.md` |

## The brief, section by section

States:
- **real:** runs in the product and is covered by tests;
- **partial:** some of what the section asks for runs;
- **missing:** does not exist;
- **in progress:** a branch, not merged. None is open at the time of writing.

| § | the brief asks for | what exists | state |
|---|---|---|---|
| 1 | an audit and a baseline | this document | real |
| 2 | a living, probabilistic model of the person, with provenance, uncertainty, time and evidence; stated vs inferred vs unknown; inspect, correct, export, delete | `memory.py`: time-stamped assertions with five trust levels (untrusted, inferred, imported, stated, confirmed); supersession by authority; conflicts opened for the person; inferred confidence decays; deletion cascades and is irreversible by design. `profile.py`: the representation as a document the person reads. `growth.py`: skill mastery by Bayesian Knowledge Tracing. `twin.py`: the weekly review. Inspect: `alter memory`, MAYANK. Correct: `remember` / `forget`. Export: `alter backup`. | real, numeric beliefs over claims included (`beliefs.py`, #38). Emotional context is not modelled, on purpose. |
| 3 | an intellectual adversary: competing hypotheses, assumptions, counterarguments, revision; an adaptive disagreement policy | `challenge.py`: evidence-driven challenges tracked to an outcome, with the challenger's probabilities scored (Brier) once 10 resolve. Debates between two models with a judge (`mayank.py`). `exchange.py`: a claim ledger and cross-model verification. `router.py`: direct, clarify or plan, decided by code, not a model. | real, but the disagreement policy is partial: routing decides whether to clarify, and nothing yet decides when to challenge. No bias detection. |
| 4 | a living knowledge universe of actual state: evidence for and against, confidence, revisions, prerequisites, propagation, time travel | MAYANK: every particle is a real record. Semantic placement (embeddings and PCA), contradictions and supersession drawn, a time-lapse of history, search, voice, camera hands, and a simulated headset view. | real, belief propagation included (#38). Skill prerequisites and a then-and-now comparison are missing. |
| 5 | an intention compiler: interpret, retrieve, estimate ambiguity, decompose, constrain, choose tools and models, assess risk, check permission, execute, validate, feed back | `intent_compiler.py`: a rough instruction becomes a typed, inspectable task spec, with a deterministic gate. `goals.py`: durable, resumable work. `governor.py` and `tasks.py`: every tool call is a row before it runs, with approvals or bounded grants. `sandbox.py`: tests confined on Linux. Undo, a hash-chained audit log, and "done" only when verified, with a follow-up to a correction waiting for the person (#34). | real for work in a project folder. Wider digital actions are missing on purpose: ALTER cannot push, publish, send, spend or install. |
| 6 | one architecture that adapts to everyone: beginners, experts, accessibility, languages, phones, low-end hardware | `assist.py` adapts how to help. `modes.py` balances EXECUTE, AMPLIFY and LEARN. `mesh.py` measures local compute for local models. | partial. **ALTER is a developer tool today:** a CLI and local server, English, desktop. |
| 7 | metacognition: gaps, adaptive explanation, Socratic questions, recall, spaced repetition, confidence calibration, transfer; never optimise for dependence | `growth.py` measures skill alone against with help, and says why it never measures dependence. `spacing.py`: FSRS-4.5 review. Self-marked tests in MAYANK. LEARN mode. | real, the person's own confidence calibration included: beliefs and self-tests are scored (#38). Transfer is not measured. |
| 8 | a closed loop from perception to adaptation; failed predictions detected; no uncontrolled self-modification | `feedback.py` turns actions into signals. `learning.py`: controlled continual learning, with no uncontrolled self-modification. Goal outcomes are written to memory as episodes, and challenges are resolved. | real for one loop: belief, evidence, outcome, calibration (#38). Outcomes come from the person, or for a goal's prediction from ALTER's goal record (#43), and a resolve-by date brings a belief back (#41). Other subsystems still close their own loops. |
| 9 | a calm, precise interface; no decoration; every animation informative; progressive disclosure | MAYANK: particles are bound to records, and morphs and the time-lapse carry state. | partial: the surfaces for goals are CLI-first, and there is no progressive disclosure for newcomers. |
| 10 | value within 30 seconds, in a public sandbox with no key | the public site is a read-only demo with made-up data | built (#40): a client-side sandbox (a calibration check and a live belief update), no key, labelled, inside the MAYANK experience. **Not yet public:** a preview exists; production waits for the owner. A sandbox where a model challenges any input needs a hosted model (see "Decisions"). |
| 11 | a scientific foundation where every formula drives a mechanism | in use: BKT (`growth.py`), FSRS-4.5 (`spacing.py`), Wilson intervals (`pilot.py`), Brier (`challenge.py`), embeddings and PCA (MAYANK layout), a learned tier estimate for routing (`routing_learned.py`) | real for what is listed, and Bayes in log-odds with a noisy-AND for beliefs (#38, `docs/BELIEFS.md`). Not implemented, and not claimed: POMDPs, causal inference, information-theoretic uncertainty, multi-objective optimisation, active learning. |
| 12 | measurable advantage over conventional assistants, across diverse users | `evaluation.py` scorecards. Preregistered evaluations against direct execution (eval_v5 to eval_v8), with failures published (eval_v7 failed its gate on false "done"). | partial: non-inferiority only. Retention, independent reasoning, calibration, personalisation and diverse users are unmeasured. The pilot (C1–C11) and `HUMAN_EVAL.md` are designed, not run. |
| 13 | model-agnostic, local where possible, routing, caching, cost, privacy, portability | `registry.py`, `routing.py` and `mesh.py`: several vendors and local models, with consent per vendor and cost tracked. A local-first SQLite store encrypted with a per-user key. Identity isolation verified (C11). Backup and restore. | real for one person on one machine. Sync and multi-user hosting are missing on purpose. |
| 14 | a public website: "Intelligence should compound." | the read-only demo | built (#40), per the owner's later direction: no landing page. MAYANK stays full screen, with "Intelligence should compound." as an intro, and the sandbox and what is real as panels inside it. A preview exists; production waits for the owner. |
| 15 | phases, tests, honesty, parallel work | how the work is run: worktrees, tests and `check.sh` before any push, an identity scan, the owner merges | real |

## Phase 1, done on 2026-11-28: one complete loop

- **#38, beliefs.** The person states a belief and how sure they are. A model's challenge enters only as
  *proposed* evidence, which counts once the person accepts it. Evidence updates the belief by Bayes'
  rule in log-odds, changes propagate to what rests on it, and a resolution scores the first and the
  final answer (Brier), showing whether updating helped. Self-tests ask "how sure are you?" too. The
  math is fixed in shared test vectors that the app and the sandbox both reproduce.
- **#43, goal predictions.** Each goal can carry a prediction, "done with no correction from you",
  asked once in a terminal and settled only by ALTER's goal record. Nothing can be stated about a goal
  after it ends.
- **#41, resolve-by dates.** A belief can carry a date, and reminders appear where the person
  already looks (`alter status`, the conversation, the weekly review, MAYANK), with `alter beliefs` to
  resolve from the terminal.
- **#42, `alter pilot`.** One command per pilot task: log, start from a clean commit, scan the diff for
  identifiers, fill the sheet row.
- **#39, safety follow-ups.** Every finding in `SAFETY_AUDIT_0.3.0a1.md` is fixed, decided or accepted.
- **#40, the public site.** Built and previewed, not yet published.

## Then, in dependency order

1. **Feed the loop from what exists.** Done: the challenger's counterexamples and strongest objection
   arrive as proposed evidence, and goals feed it as predictions and observed evidence (#43). Not done,
   on purpose: memory contradictions are conflicting facts about the person, not claims a belief can be
   about. Still to do: spaced review that prioritises where the person is overconfident.
2. **An interaction policy:** cooperate, explain, clarify, challenge or execute, decided from signals that already exist: the router's ambiguity, the person's calibration, and the stakes. Evaluate it offline before any claim.
3. **Evidence:** run the pilot (C1–C11); `alter pilot` makes each task one command. Add calibration and retention to the measures, preregistered before data.
4. **Beyond developers** (the owner's decision): an app that needs no terminal, more languages, phones.

## Decisions that belong to the owner

Decided on 2026-11-28:
- the five safety-audit decisions (`V1_GATE.md` §6, `SAFETY_AUDIT_0.3.0a1.md`);
- the public sandbox stays model-free;
- ALTER stays a developer tool until the pilot passes.

Still open:
- **Publishing the new site:** a preview exists; production goes live on the owner's word.
- **A sandbox where a model answers any visitor.** It would need a hosted model: who pays, rate limits,
  abuse handling.
- **The name:** whether only MAYANK's visible interface says MAYANK, or everything does (the CLI,
  package and docs say ALTER today).

## Not claimed

- That MAYANK improves reasoning, retention or independence: unmeasured.
- That it beats a conventional assistant: eval_v8 shows non-inferiority on its gate, not superiority.
- That it works for non-developers, other languages or phones: it does not yet.
- The brief's sophisticated mathematics beyond the list in §11.
