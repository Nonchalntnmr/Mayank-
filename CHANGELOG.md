# Changelog

All notable changes to ALTER (the Python package `contextual-intelligence`) are recorded here.

The format follows [Keep a Changelog 1.1.0](https://keepachangelog.com/en/1.1.0/). Version numbers follow the package version in `pyproject.toml`. Each entry links the pull request that made the change, and states only what that pull request's title or description says it did.

## [Unreleased]

### Added

- The kernel's hybrid reading and live view. With `--cloud`, a model only translates a calculation the local reading misses into the solvers' notation; the solvers compute, and the reading is checked against the request's own numbers. "Verified" now means an independent check confirmed the result (a model's unchecked answer is "answered, unchecked"). MAYANK's view shows the twenty agents from kernel.db (key A). Four live runs on held-out calculations with Claude Haiku are in experiments/mayank_kernel. Plain prompting was right on 95 of 96. In the last run the hybrid was right on all 24 and verified all 24, with 22 model calls to 24. The duration estimate no longer explodes on bimodal timings, which had priced the reader out of the coalition. ([#92](https://github.com/Nonchalntnmr/Mayank-/pull/92))
- MAYANK's kernel and the `mayank` command: twenty typed agents (cognition, research, execution, evolution) over one encrypted SQLite store, one event log and an asyncio scheduler (critical path first, bounded workers, retries, timeouts, speculative copies, failure isolation). A run reads the instruction, picks the agents worth their cost, plans, simulates (Monte Carlo), critiques, routes (expected utility on a Pareto front; Thompson sampling over models), executes locally or through ALTER only when allowed, verifies independently, recovers within bounds and learns. A 1,000-scenario suite with ablations, held-out sets, and scheduler and router studies is in experiments/mayank_kernel; the local reading scores 13/88 on a held-out set it was never tuned on, and never presents a wrong answer as verified. ([#91](https://github.com/Nonchalntnmr/Mayank-/pull/91))
- The public MAYANK demonstration site gains a guided demo of about a minute, narrated in ALTER's own voice, a page on why ALTER exists and what is real there, link previews with an image, and links to install it and to the source. Only a static build has them; the local app is unchanged. ([#81](https://github.com/Nonchalntnmr/Mayank-/pull/81), [#82](https://github.com/Nonchalntnmr/Mayank-/pull/82))
- A check on every merged pull request: it fails, naming the commits, when a merge left out commits its branch had, as #81's merge left out the narrated demo that then followed in #82. ([#83](https://github.com/Nonchalntnmr/Mayank-/pull/83))
- MAYANK: two new forms. Intention (key 9) shows each goal, objective or project with what serves it flowing in along chains of recorded relations; you (key 0) shows the person at the centre, with every record on one of six spokes (knowledge, ambitions, preferences, skills, decisions, experiences) by what it says about them. The public demo now visits all ten forms, each with the mathematics it is drawn with (the audit chain's SHA-256, PCA, Bayes' rule in log-odds, knowledge tracing), flies to the record that shows a form best, and replays the history; the page passes axe-core with no violation. ([#84](https://github.com/Nonchalntnmr/Mayank-/pull/84))
- The MAYANK demo becomes a narrated talk of a little over three minutes, in five parts: a mind as a web of beliefs, Bayes' rule in plain words, one fact carried through everything resting on it (a what-if computed in the browser by ALTER's own rule, shown as one and never saved, checked against `beliefs.add_evidence` by a test), what compounds, and whose it is. ([#87](https://github.com/Nonchalntnmr/Mayank-/pull/87))
- The demo's one fact now moves a whole plan: in the demonstration data fifteen beliefs, up to five steps deep, rest on the one assumption, and the talk dims everything else, counts the beliefs it moves and those it takes below even odds, and sounds one falling tone per depth. On the hypotheses form an assumption you said how sure you are of becomes a peak, and each hill dims and lights with its peak. ([#88](https://github.com/Nonchalntnmr/Mayank-/pull/88))
- Your turn on the public demo: any belief can take a what-if of the visitor's own (evidence for or against, slight, moderate or strong), carried through everything resting on it as the talk's one fact is, computed in the browser by ALTER's own rule and never saved; a test checks all 114 choices in the demonstration data against ALTER's own update. Each peak a what-if moves leaves a ghost at its old height, the camera starts close on the belief the fact hits and widens as the change spreads, the talk names the question to test first, and its end card (and `/#try`) opens your turn. A selected record is placed in the part of the page its panel leaves open, and the static builder can name who made the site (`--credit`, given when building, so no name is kept in the repository). ([#89](https://github.com/Nonchalntnmr/Mayank-/pull/89))

### Security

- The `filelock` pin moves from 4.2.1 to 4.3.0, which fixes the 30 advisories now published against 4.2.1 (lock races and permission handling in its SQLite, soft and strict locks); `pip-audit` on the lock then reports none. ALTER's own code does not call filelock: it comes in through huggingface_hub and torch. ([#90](https://github.com/Nonchalntnmr/Mayank-/pull/90))

## [0.3.0a2] - 2026-12-01

The second alpha: everything merged to `main` after the 0.3.0a1 version bump (2026-11-21), through #79. Per its release notes it is still an alpha that is not validated by people, the gate stays CONDITIONAL, and no performance claim over direct model execution is made. It is the first version whose release files come with signed build provenance. See [`docs/release/RELEASE_NOTES_0.3.0a2.md`](docs/release/RELEASE_NOTES_0.3.0a2.md) ([#80](https://github.com/Nonchalntnmr/Mayank-/pull/80)).

### Added

- MAYANK: a page at `/mayank` on `pcim serve` draws ALTER's state as one explorable field of points, in eight forms, following the audit chain live and acting only through ALTER's existing routes. ([#31](https://github.com/Nonchalntnmr/Mayank-/pull/31))
- MAYANK: Obsidian vault notes and each project's git history (subjects and dates, never authors) appear as records, plus a time-lapse, spoken conversation, browser-side hand tracking, three-model debates and an autopilot. ([#32](https://github.com/Nonchalntnmr/Mayank-/pull/32))
- MAYANK: the body is rebuilt as an anatomical figure with breathing and state drawn from real signals; the interface becomes voice-first, with a microphone-consent notice, barge-in and a control tray; the other seven forms are rebuilt as their own structures with collision-free labels and animated morphs. ([#47](https://github.com/Nonchalntnmr/Mayank-/pull/47), [#48](https://github.com/Nonchalntnmr/Mayank-/pull/48), [#50](https://github.com/Nonchalntnmr/Mayank-/pull/50))
- A natural-sounding voice that runs on this computer (Kokoro-82M through `kokoro-onnx`): `alter voice status|install|say`, `GET`/`POST /v1/mayank/voice`, and a body that moves with the real audio. ([#49](https://github.com/Nonchalntnmr/Mayank-/pull/49))
- `alter mayank` opens MAYANK already signed in through a one-time code (the token never goes in a URL); a voice picker listing 28 voices; `scripts/install_alter.sh --voice` installs the voice. ([#51](https://github.com/Nonchalntnmr/Mayank-/pull/51))
- MAYANK beliefs: a person states a belief with a confidence, evidence updates it by Bayes' rule, changes propagate to beliefs that rest on it, and calibration is scored once beliefs resolve. ([#38](https://github.com/Nonchalntnmr/Mayank-/pull/38))
- Beliefs can have resolve-by dates and a due list: `alter beliefs` (with `due`, `resolve`, `date`), `PUT /v1/mayank/beliefs/{id}/resolve_by`, `GET /v1/mayank/beliefs/due`, and reminders in `alter status` that are silent when nothing is due. ([#41](https://github.com/Nonchalntnmr/Mayank-/pull/41))
- Goal predictions: each goal starts with an optional one-time question (1-99 %, asked in a terminal only) on whether it ends done with no correction, settled from ALTER's own goal record; `alter config set predictions off` turns it off. ([#43](https://github.com/Nonchalntnmr/Mayank-/pull/43))
- `alter pilot "task" --estimate N`: one command per pilot task, which refuses unless the project is a clean git repository, logs the task and starts the goal. ([#42](https://github.com/Nonchalntnmr/Mayank-/pull/42))
- Specialist engine, persistent run service, a shared terminal and web workflow, and confined (Linux bubblewrap) test evidence; where tests run is shown in `alter status`, the briefing and the dashboard, and by default tests still run on the host as in 0.3.0a1. ([#24](https://github.com/Nonchalntnmr/Mayank-/pull/24), [#25](https://github.com/Nonchalntnmr/Mayank-/pull/25))
- CI runs the confined Linux checks with a narrow AppArmor profile for `bwrap`, and `alter init --confine-tests` names the cause when an Ubuntu-style restriction blocks the sandbox. ([#29](https://github.com/Nonchalntnmr/Mayank-/pull/29))
- Corrections: `alter say <goal> "..."` to a finished goal, or `/fix ...` in the conversation, starts a follow-up goal that carries every correction so far. ([#34](https://github.com/Nonchalntnmr/Mayank-/pull/34))
- Apache-2.0 `LICENSE` and `NOTICE`, `SECURITY.md`, `CITATION.cff`, `.github/CODEOWNERS`, and a release workflow that only creates a draft prerelease from a `v<version>` tag. ([#56](https://github.com/Nonchalntnmr/Mayank-/pull/56))
- Supply-chain checks in CI: `pip-audit` on the lock, CodeQL, Dependabot and SHA-pinned actions, plus contributor files. ([#64](https://github.com/Nonchalntnmr/Mayank-/pull/64))
- A docs front door: `docs/README.md` indexes every document, and superseded documents carry history banners. ([#57](https://github.com/Nonchalntnmr/Mayank-/pull/57))
- The security model (`docs/CI_SECURITY_MODEL.md`) covers the supply chain and CI: 11 threats, each with the tests that exercise it, saying plainly where a check only reports or has not been exercised. ([#75](https://github.com/Nonchalntnmr/Mayank-/pull/75))
- This changelog, with a test of its format. ([#76](https://github.com/Nonchalntnmr/Mayank-/pull/76))
- A release rehearsal: running `release.yml` by hand on a `main` commit does every release step except drafting the release (the version and notes check, the build, the SBOM and its audit, and the signed build provenance), and keeps the files for 7 days as the run's artifact. ([#77](https://github.com/Nonchalntnmr/Mayank-/pull/77))
- Evaluation records for the V1 gate: eval_v7 (ALTER goals against direct execution) failed item 3a, and eval_v8, a second attempt on a fresh pool, passed all six items. The pull request claims no superiority over direct execution, and the gate stays CONDITIONAL. ([#21](https://github.com/Nonchalntnmr/Mayank-/pull/21), [#23](https://github.com/Nonchalntnmr/Mayank-/pull/23))
- Release-candidate integration for the V1 alpha: `alter report` pilot metrics, the V1 gate and pilot protocol, `alter setup` and `alter config`, a safety audit of 0.3.0a1, and goals that check the files they wrote for the person's identifiers. ([#14](https://github.com/Nonchalntnmr/Mayank-/pull/14), [#17](https://github.com/Nonchalntnmr/Mayank-/pull/17), [#18](https://github.com/Nonchalntnmr/Mayank-/pull/18))

### Changed

- Python 3.12 is now the minimum version, the lowest version CI tests; a test fails if the package metadata, installer, `ci doctor`, lint target and CI matrix disagree. ([#26](https://github.com/Nonchalntnmr/Mayank-/pull/26))
- The installer installs the web dashboard by default (`--no-web` leaves it out); `pcim serve` without it says how to add it, and `alter doctor` gains a `web_dashboard` check. ([#27](https://github.com/Nonchalntnmr/Mayank-/pull/27))
- Context renderer: a shorter preamble (833 to 508 characters, each rule kept). A deterministic, no-model-call measurement gives a median arm C to arm B prompt ratio of 1.48 to 1.28, in estimated tokens (`(chars+3)//4`, not a tokenizer count). An exploratory live Haiku run (one run, 2 repetitions, made after the confirmatory result was known) had C sending 27% more input tokens than B, against 57% in the confirmatory run, and the pull request says token counts must not be compared across those runs. ([#63](https://github.com/Nonchalntnmr/Mayank-/pull/63))
- The public site overlays and sandbox added by #40 (intro, no-key sandbox, "what's real" panel) were added and then removed again, restoring the full-screen demo. ([#40](https://github.com/Nonchalntnmr/Mayank-/pull/40), [#46](https://github.com/Nonchalntnmr/Mayank-/pull/46))
- CI: every optional extra must resolve against the lock on each tested Python, and Dependabot groups follow what CI installs. ([#70](https://github.com/Nonchalntnmr/Mayank-/pull/70))
- CI: a push to `main` gets its own concurrency group, so a later push does not cancel an earlier commit's run. ([#73](https://github.com/Nonchalntnmr/Mayank-/pull/73))

### Fixed

- Cancelling a goal no longer resumes the model; also one goal per project, partial approvals not counting as turns, a pause after a resume request winning over a late worker, and other second-review fixes. ([#9](https://github.com/Nonchalntnmr/Mayank-/pull/9))
- A cancelled goal no longer executes tools proposed by an in-flight model reply, and a cancelled goal no longer shows the agent's "Resume to continue" note as model-written. ([#14](https://github.com/Nonchalntnmr/Mayank-/pull/14), [#23](https://github.com/Nonchalntnmr/Mayank-/pull/23))
- Safety-audit fixes: a lost `master.key` is never replaced by a new one, one damaged goal record no longer takes ALTER down, undo no longer overwrites a change made after the write, and `write_file` keeps an exact previous version or does not write. ([#17](https://github.com/Nonchalntnmr/Mayank-/pull/17), [#18](https://github.com/Nonchalntnmr/Mayank-/pull/18))
- A test run whose goal worker died is stopped rather than left running: the test supervisor stops its test group when the caller exits, and resume marks the previous attempt interrupted. ([#19](https://github.com/Nonchalntnmr/Mayank-/pull/19))
- A goal is not marked done when ALTER's own outcome line says the request is not reached; the goal waits for the person instead. ([#20](https://github.com/Nonchalntnmr/Mayank-/pull/20))
- The installer keeps rollback wheels for builds that share a version, caching them by SHA-256. ([#22](https://github.com/Nonchalntnmr/Mayank-/pull/22))
- A follow-up to a correction that changes nothing now waits for the person instead of ending done. ([#34](https://github.com/Nonchalntnmr/Mayank-/pull/34))
- Specialist completion gates order tasks by when they ran rather than when they were proposed. ([#30](https://github.com/Nonchalntnmr/Mayank-/pull/30))
- Local embedding model loading is quiet and offline, which also fixes processes that still contacted the model hub when a cached model was loaded. ([#28](https://github.com/Nonchalntnmr/Mayank-/pull/28))
- MAYANK debates now get three different models when the person has allowed Anthropic, because the grant check compared the wrong provider name. ([#33](https://github.com/Nonchalntnmr/Mayank-/pull/33))
- The C10 identity scan now reads new files (found by a dry run of `PILOT.md`'s commands on `main`). ([#35](https://github.com/Nonchalntnmr/Mayank-/pull/35))
- The installer brings the venv's pip to a pinned, audited version. ([#68](https://github.com/Nonchalntnmr/Mayank-/pull/68))
- The installer builds its wheel with the license files. ([#72](https://github.com/Nonchalntnmr/Mayank-/pull/72))
- `/accept` and `alter goals accept` no longer refuse a goal that has just started waiting for the person: they wait for its worker to let go of the goal, as an approval does, instead of saying the goal is running. ([#78](https://github.com/Nonchalntnmr/Mayank-/pull/78))

### Security

- The home path and one model answer that named an institution were redacted from four recorded experiment files on `main` (safety audit H2 and H3), without rewriting history. ([#37](https://github.com/Nonchalntnmr/Mayank-/pull/37))
- Credentials are withheld from the model on the agent path (replaced by placeholders), the vault opt-in names its vendors, and every remaining low-severity safety-audit item is fixed, decided or accepted. ([#39](https://github.com/Nonchalntnmr/Mayank-/pull/39))
- Dependency pins with 21 published advisories in four packages (filelock, certifi, opentelemetry-api, setuptools) were bumped to patched versions; `pip-audit` then reported none. ([#64](https://github.com/Nonchalntnmr/Mayank-/pull/64))
- The first CodeQL findings: HTTP response splitting in two relays, a quadratic regex, linkable id hashes, and path text in MAYANK errors. ([#69](https://github.com/Nonchalntnmr/Mayank-/pull/69))
- A failed MAYANK data source now shows a fixed phrase, and the exception text goes to the server log (CodeQL alert 2). ([#74](https://github.com/Nonchalntnmr/Mayank-/pull/74))

### Dependencies

- Dependency updates ([#65](https://github.com/Nonchalntnmr/Mayank-/pull/65), [#67](https://github.com/Nonchalntnmr/Mayank-/pull/67), [#71](https://github.com/Nonchalntnmr/Mayank-/pull/71))

Plus 9 documentation-only and test-only pull requests: [#16](https://github.com/Nonchalntnmr/Mayank-/pull/16), [#36](https://github.com/Nonchalntnmr/Mayank-/pull/36), [#44](https://github.com/Nonchalntnmr/Mayank-/pull/44), [#52](https://github.com/Nonchalntnmr/Mayank-/pull/52), [#53](https://github.com/Nonchalntnmr/Mayank-/pull/53), [#54](https://github.com/Nonchalntnmr/Mayank-/pull/54), [#55](https://github.com/Nonchalntnmr/Mayank-/pull/55), [#58](https://github.com/Nonchalntnmr/Mayank-/pull/58), [#79](https://github.com/Nonchalntnmr/Mayank-/pull/79) (the #52 table edit was restored by #53, #54 and #55 add tests that check the docs against their recorded results, and #79 records the first release rehearsal in the security model).

## [0.3.0a1] - 2026-11-21

The first integrated alpha: one `alter` command that understands, remembers, acts, verifies and learns on a project folder. Per its release notes it is an alpha that works end to end but is not validated by people, the gate stays CONDITIONAL, and no performance claim over direct model execution is made. It adds durable goals, Third Eye context briefs, vault search, outcome memory, and an installer with `alter setup` and `alter config`; the notes also list 18 independent-review fixes and live-run fixes. See [`docs/release/RELEASE_NOTES_0.3.0a1.md`](docs/release/RELEASE_NOTES_0.3.0a1.md) ([#8](https://github.com/Nonchalntnmr/Mayank-/pull/8)).

## Release candidates that were never published

- **0.2.0rc2:** a restricted developer preview that was not merged to `main`, not pushed and not published; see [`docs/release/RELEASE_NOTES_0.2.0rc2.md`](docs/release/RELEASE_NOTES_0.2.0rc2.md).
- **0.2.0rc1:** a release candidate that was not merged to `main` and not published; see [`docs/release/RELEASE_NOTES_0.2.0rc1.md`](docs/release/RELEASE_NOTES_0.2.0rc1.md).
