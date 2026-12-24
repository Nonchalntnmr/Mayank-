# Engineering ledger

The running record of what MAYANK/ALTER demonstrably does, what changed and by how much, what is still at risk, and
what comes next. Updated with the pull requests that change it. Numbers come from results files in `experiments/`;
"live" means real models, "fixture" synthetic and offline.

Last updated: 2026-12-23.

## State at main `be11f68` (2026-12-23): read this first

**Update at main `022f31f`, then #271 (2026-12-23, later the same day).** The audit's fixes, the iOS work, the
identity check on every write and the renamed scores are merged:
- #261 makes the safety checks fail closed (main `5723bf3`);
- #262 makes the local page run no third-party code (main `84eded5`);
- #263 is this ledger; #267 and #269 brought it up to date;
- #264 gates code and docs drift (main `e96a1c4`);
- #265 runs the identity check on approved plans (main `0d8f6ef`);
- #266 makes the iOS prototype read the whole record (main `3bcbeab`);
- #268 runs the identity check on every file a model writes, and lists every model call with its checks (main
  `0fe3b9c`);
- #270 builds the iOS app with Xcode and runs it on an iPhone simulator, where 8 UI tests drive it (main `022f31f`).
  How it is built and tested: section 8;
- #271 renames the scores nothing calibrated, so they no longer read as probabilities (item 6).

Each was merged by `scripts/merge_pr.py`, after the four required checks passed on the exact merge commit. Items 2,
3, 4, 6 and 8 below are closed. The rest of this section describes `be11f68`.

Where this section and the older ones below disagree, this one is current. The older sections are as of 2026-12-09 to 2026-12-13 (#201), and are kept as history.

### 1. Current state (main `be11f68`, 2026-12-23)

- **Product.** MAYANK/ALTER is a local-first research assistant. It tests a researcher's hypothesis against their own
  notes, keeps watching it as notes arrive, and keeps one record per hypothesis (contract `mayank/1`,
  `docs/MAYANK_API_V1.md`). The record holds the wordings, the assumptions the person confirms or corrects, the
  objections with passage-level provenance, the decisions with reasons (reopenable), the supporting notes, and what
  the person expected before results.
- **Surfaces.** The CLI (`alter research …`), the local HTTP API (127.0.0.1, bearer token), and the web page (Now,
  Mind, Intentions, Authority, Capture). There is also an iOS prototype (`ios/`), never built for iOS.
- **Users.** None yet. The researcher pilot is designed with a stop rule fixed before anyone starts
  (`docs/release/RESEARCH_PILOT_PROTOCOL.md`), and has not run.
- **Baseline tests.** The full suite at `be11f68` gave 2784 passed, 17 skipped and 1 expected failure, in 9 min 58 s. The
  expected failure is the documented audit-checkpoint boundary.

### 2. What the evidence says (pre-registered unless marked)

| question | result | where |
|---|---|---|
| Are sums better done here than by a small model asked directly? | **No**: 31 right and 19 declined against 50 of 50 (one run, not pre-registered) | experiments/front_door/models.py |
| Does the watch catch threats better than checking each note alone? | Quieter, not more sensitive: 27% vs 67% already-answered objections raised, but 89% vs 93% caught | experiments/watch/RESULTS.md |
| …better than ordinary retrieval (8 nearest notes, one call)? | **No.** 91% vs 88% caught, 21% vs 18% repeats raised, at about 3 times the cost; not significant | experiments/watch/RESULTS.md, addendum |
| Does a one-shot hypothesis test beat one well-prompted model call? | **No**, at equal list length | experiments/invalidate/RESULTS.md |
| After an objection is resolved, does either design keep restatements quiet? | **No.** About 2/3 came back in both (preliminary) | experiments/reopen/RESULTS.md |
| …when the check reads the researcher's decisions? | 3/31 restatements vs 9/31 without, defeaters 32/32 vs 30/32; not significant (p = 0.07) | experiments/reopen/RESULTS.md, addendum 2 |
| Is the claim check's "near your records" trustworthy? | Wrong for 12% of claims the notes do not back (was 25%), default embedder only | experiments/claims/RESULTS.md |
| Does MAYANK's own pipeline accept MAYANK's claims? | No: its strongest objections are the results above (not pre-registered) | experiments/dogfood/README.md |

### 3. Architectural decisions

| decision | why | where |
|---|---|---|
| One record per hypothesis on the watch, not the separate challenge/beliefs store | The watch already had stable ids, revision history, consent-aware retrieval and all three surfaces | #250 |
| One-call retrieval is the watch's default detector; two-step is kept as an option | It matched the two-step check at about a third of the cost | #256 |
| The default check reads the researcher's decisions | It targets the measured weakness: restatements of resolved objections | #258 |
| Assumptions stay out of detection | Measured: showing them lowered recall (`watch.py` docstring) | watch.py |
| The phone has no live connection | The server listens on 127.0.0.1 only; no pairing with per-device tokens over TLS exists | ios/README.md |
| Merges go only through `scripts/merge_pr.py` (noreply identity, CI on the merge commit) | Branch protection, required checks, no personal address in history | docs/release/MERGING.md |

### 4. Critical weaknesses and backlog

Ranked. Each item has a root cause, an acceptance criterion and its status.

1. **No differentiated value is proven yet.**
   - Root cause: the pipeline was built before value was shown.
   - Accept when: the pilot meets its continue thresholds (`docs/release/RESEARCH_PILOT_PROTOCOL.md`), or a held-out
     run shows a significant advantage over retrieval. #258 points that way (3/31 vs 9/31, p = 0.07).
   - Status: **open**. Needs users.
2. **Third-party code ran in the origin that holds the token** (camera hands from a CDN, no CSP).
   - Accept when: the files are local and SHA-256 pinned, `script-src 'self'`, and a test fails on an external
     script origin.
   - Status: **fixed, merged** (#262, main `84eded5`). Headless Chromium: the hand tracker loads under the policy,
     and a CDN import is refused. On the installed server the page is sent with the policy, `nosniff` and
     `no-referrer`, and the vendor route refuses unknown files.
3. **Security checks failed open, and audit gaps were silent** (`kernel/agents._scan`, the `kernel.run` audit
   write, the queue worker, the history write, the Ctrl-C reconcile).
   - Accept when: fault-injection tests show caution goes up and gaps are reported.
   - Status: **fixed, merged** (#261, main `5723bf3`). 3 of the 5 new tests fail on `be11f68`. Full suite on the
     branch: 2789 passed, 17 skipped, 1 xfailed.
4. **Execution and egress are split across paths.** There are four executors (kernel, goals, plan_exec, plain ask).
   The egress guard covers memory items only (`sovereignty/egress.py:3`). The identity guard runs in goals only
   (`goals.py:836`).
   - Accept when: a test lists every path that calls a model or writes a file and shows each one goes through the
     egress and identity checks.
   - Status: **fixed, merged** (#265 for plans, main `0d8f6ef`; then #268, main `0fe3b9c`).
     - `tests/test_one_gate.py` lists the 10 calls of a model outside the adapters, each with what it sends and where
       its checks are. Memory goes only through the egress guard, and the whole payload through the credential check
       before the call. The experiments' harnesses and one fixed probe are named as such.
     - The same test shows the four executors reach a model only through those calls. Nothing outside the adapters
       makes a provider's client, and the phone line's memory goes through the guard. A new call fails until it is
       listed.
     - A model changes a file only with `write_file`, which only the queue carries out. Since #268 the queue runs the
       identity check on every write: agent sessions in the terminal, on the page and through the API, goals and
       plans. The kernel reaches the tool only by starting a goal; plain ask never does.
     - The audit's wording was off. The kernel and plain ask write no file of their own; the unchecked writes were
       agent sessions outside goals and plans.
     - Still true: the guard decides about memory items. File contents a session reads pass the credential
       tripwire and the workspace's provider grant, not the guard.
5. **Model-written test code runs on the host by default, unconfined** (`sandbox.py`).
   - Accept when: runs are confined by default where Seatbelt or bubblewrap exists, receipts say "confined", and a
     test covers it.
   - Status: **open**.
6. **Heuristic scores read as probabilities.** The keyword softmax (`intent.py:43`; this entry used to say
   `kernel/intent.py`, which does not exist) and the model's own stated p (`intent_compiler.py:620`) are uncalibrated.
   - Accept when: ECE is at most 0.05 on labelled held-out data, or the scores are renamed so they no longer read as
     probabilities.
   - Status: **fixed** by renaming (#271).
     - Calibration could not be measured: the held-out intent sets record whether a plan should be ready or ask, not
       which reading the person meant, so nothing scores the model's p. Labels would have to come from real use.
     - What a person reads now names each score: the route's "keyword score" instead of `p=`; the gate's "the model
       rates the most likely reading 0.45, under 0.6 (its own rating, not a measured probability)"; the plan view's
       "Readings, as the model rates them". The keys, the thresholds and every decision are unchanged.
     - Not in this item: the learned router's p (`routing_learned.py`) is a probability, temperature-calibrated on
       out-of-fold logits. Its recorded ECE is 0.024 pooled; the mean over folds is 0.041 with the semantic embedder
       and 0.063 with the hashing fallback, which is above 0.05. It is out-of-fold, not held-out.
7. **Compute access is advice only.** `mesh.place` is not wired to routing (`mesh.py:286`).
   - Accept when: routing uses placement for sensitive work, and a test proves that work never leaves trusted hosts.
   - Status: **open**. The mission's "distributed compute" is aspirational today.
8. **Code and docs have drifted:**
   - orphan modules (`ask_rule.py`, `answer_receipt.py`, `intent_monitor.py`);
   - a `neural` extra pointing at a missing `policy/neural.py`;
   - README test counts (115, against 2784 run);
   - "keeps watching" with no built-in scheduler;
   - the module docstring of `watch.py` still describes the two-step check.

   Accept when: CI fails on a new orphan module or on a missing file named in pyproject.

   Status: **fixed, merged** (#264, main `e96a1c4`).
   - `tests/test_reachability.py` fails on a module no entry point reaches, and on a file or console script named in
     pyproject that does not exist.
   - The `neural` extra is gone.
   - The README's count, its "keeps watching" wording and `watch.py`'s docstring now match the code.

   Still to decide:
   - `answer_receipt.py` and `intent_monitor.py` are on the gate's known-unreached list: wire them or remove them.
   - The gate counts `scripts/` and `experiments/` as entry points, so `ask_rule.py`, which only the offline
     `scripts/eval_ask_rule.py` imports, passes the gate. It is still not part of the product.

### 5. Failed approaches and lessons

- **The watch's two-step design.** It was built as the differentiator and did not beat ordinary retrieval. Lesson:
  compare against the simplest strong baseline before building on a design.
- **The first claim-check set.** It was written by someone who had read the checker, so it overstated accuracy.
  Lesson: an independent author writes the test sets, from definitions only.
- **Dev gains in the claim check.** False warnings fell from 4 to 1 on dev, and the gain did not carry over to
  held-out. Lesson: only held-out counts.
- **A throwaway install** repointed the developer's real `~/.local/bin` links. Lesson: set `ALTER_BIN` as well as
  `ALTER_HOME`.

### 6. Verified improvements (most recent first)

| change | measured | PR |
|---|---|---|
| Sums not read whole are declined; something wanted becomes a plan; `mayank demo`; local models; goals keep failed work; privacy gaps closed | requests written blind: wrong sums 4 of 12 given → 0 of 13, wanted/asked 55/80 → 79/80; demo 3/3 live (docs/BENCHMARKS.md) | not yet a pull request |
| The public retraction check matches references without a DOI by title, and stops counting unknown DOIs as clean | pre-registered (TITLES_PROTOCOL.md, rules frozen first, tuned only on 2 separate draws): 99/100 retracted found, 0/100 controls alerted, 1/200 wrong match (Hindawi's "Retracted: …" notice; fixed after, not blind); a fake-Crossref journey in the release gates | #274 |
| The public site's layout is checked at seven sizes before release | the new check fails main's build at 5 of 7 sizes (four layers on the welcome card on a phone) and passes with the fix; 32 journeys | #273 |
| The iOS app redesigned, with an icon; Xcode's accessibility audit on every screen | 80 audit issues on the old design, 0 now (two exceptions, both the system's glass); the 8 UI tests pass unchanged | #272 |
| Heuristic scores no longer read as probabilities (item 6) | 7 tests; with the old wording put back, 3 fail | #271 |
| The iOS app built with Xcode and run on an iPhone simulator | 18 package tests on the simulator; 8 UI tests drive the app; an unsigned arm64 build; 2 bugs found and fixed (the capture test failed before its fix) | #270 |
| Every write gets the identity check; every model call and the write path are listed with their checks | 29 tests; with the queue's check taken out, 5 of them fail | #268 |
| The iOS prototype reads the whole record | 18 Swift tests on macOS; not built for iOS (no Xcode) | #266 |
| Approved plans get the identity check goals had | 5 tests: an identifier in a written file is reported by label, never by value; a clean file gives no warning; a failed check is said | #265 |
| Code and docs drift is gated | the gate fails on `be11f68` (the `neural` extra) and on a planted orphan module | #264 |
| The local page runs no third-party code (hands local, strict CSP) | Chromium: tracker loads under the policy, CDN refused | #262 |
| Safety checks fail closed; audit gaps are said | fault-injection tests (3 of 5 fail on main) | #261 |
| The page matches the terminal for predictions, outcomes and "what would change your mind" | headless Chromium: no errors, every action reached the API | #260 |
| Predict before results; calibration (Brier) | tests; not yet measured on people | #259 |
| The check reads decisions | 3/31 vs 9/31 restatements (p = 0.07) | #258 |
| The pilot's stop rule and counts | tests | #257 |
| Retrieval is the default | the experiments behind #256 | #256 |
| Claim check: missing clause | false reassurance 25% → 12% held-out (p = 0.02) | #249 |

### 7. Audit, 2026-12-23

**Method.** An independent read-only agent read all 89 modules; the high findings were then reproduced before any
fix. In summary:

- **Implemented:** answering and routing, memory (bitemporal, deletion destroys keys), orchestration (governor on
  every tool call), the hypothesis workflow, latency work (warm processes, caches), voice, camera hands (real
  MediaPipe).
- **Partial:**
  - intent: the gate trusts the model's p, and "evolution" means only re-compiling;
  - user modelling: nothing is inferred passively;
  - the kernel: regex solvers, 13 of 88 held-out phrasings parsed, and the "twenty agents" mostly deterministic
    functions;
  - security: the chain is tamper-evident, not tamper-proof, and `master.key` sits beside the database;
  - the web page: no automated accessibility test.
- **Simulated, and labelled so:** XR, and the phone line (not run against the live service).
- **Aspirational:** resource and compute discovery beyond suggesting unused features.
- **Hard-coded output:** none found presented as intelligence. One case of framing: the page's starter questions call
  template answers "intent".

### 8. Blockers

- **No users.** The pilot needs five researchers, recruited by the owner.
- **No signed iOS build.** Since #270 the app builds with Xcode and runs on an iPhone simulator, but nothing is
  signed: the bundle id is a placeholder and no Apple developer team is set. So it has not run on a phone or gone to
  TestFlight; both need the owner's Apple developer account (`ios/README.md`).
  - `ios/scripts/check-ios.sh`: the package's 18 tests on the simulator, the app driven there by 8 UI tests, and an
    unsigned device build. CI runs it on macOS (job `ios`, evidence, not yet required).
  - The first run found two bugs, both fixed: the keyboard stayed open over the tab bar after a note was kept, and
    the sample banner's colour spread under the title (ivory on copper, about 2.5:1).
- **The public site release** waits for the owner's approval.

### 9. Next highest-impact action

1. **Recruit the pilot (owner).** It is the only path to item 1.
2. **Engineering:** item 5, confinement by default. Items 4 and 6 are fixed (#268, #271).

## Production

| what | state (2026-12-11) |
|---|---|
| public demonstration | main 1534db5 (#102 to #173), released 2026-12-11 through the gate in `scripts/mayank_site/release.py` (docs/RELEASE.md): 28 of 28 files byte for byte on the preview and the production copy, 0 artifact findings, the journeys passing on the build and on the public URL, the public deployment confirmed by Vercel's own record and three per-build files. A first attempt stopped closed when a fresh production copy briefly served a different file; production never moved, and the gate now lets a copy settle for a minute (#174). The rollback target is the 2026-12-10 release of 058e277. |
| how it is released | by that script only. The Vercel project was unlinked from this repository on 2026-12-10, after its merges had deployed an empty build for a week (see "Why merges don't deploy" in docs/RELEASE.md). |
| the owner's local ALTER | installed from 144b68c and validated: 0 kernel, api or goals files differ from the merged source. `pcim serve` on port 8765 was restarted on it, after a backup of the data folder (without the key). |
| how pull requests merge | `scripts/merge_pr.py` (#172, docs/release/MERGING.md): a merge commit made locally under the noreply identity, every address in it checked (fail closed), CI run on that exact commit, then main fast-forwarded with no force; branch protection (4 required checks, enforce_admins) still decides. Proven first in a test repository: a clean merge, an unchecked push refused, a personal address refused before publishing, main moving mid-merge. #171 and #172 merged this way, every author and committer a noreply address. Web and API merges (`gh pr merge`, any method) put the owner's personal address on the merge commit, so they are no longer used. |
| model access used for checks | `claude-cli` (the Claude Code login); no API key is set on this machine |

## Demonstrated, with evidence

| capability | evidence | kind |
|---|---|---|
| Calculations read by a model, computed and checked locally | 24/24 verified, same accuracy as asking directly (`live-4.json`) | live |
| A model's reading of what is asked adds caution only | vague 7/7, conflicts 3/4, acts 5/5, clear 12/12 (`live-understanding.json`) | live |
| Code run before it is trusted (sandbox, separate tests, repair, referee) | 37/37 "tested" answers right; Haiku's drafts were right on all 38 (`live-code*.json`) | live |
| Tests written from the request alone catch bugs | 374/388 planted bugs (96.4%) against 362 for an equal number of hidden tests, p = 0.036 (`code-mutation.json`) | live tests, offline scoring |
| Caught bugs are repaired | 24/24 in one call each, none called tested while wrong (`live-code-repair.json`) | live |
| Writing checked against stated requirements | 24/24 against 20/24 asking directly, p = 0.125 (`live-writing-v2.json`) | live |
| Answers from files with quotations checked | 22/24 in the run (23/24 counting one live rerun after a fix) against 24/24 given the whole handbook: checking and privacy, not accuracy (`live-grounded*.json`) | live |
| Code-plan latency, overlapping the test writer with the draft | p50 8.7 s to 5.9 s, faster on 11 of 12 (#107; `live-code-overlap.json`) | live |
| The sandbox holds | denials probed per machine; escape attempts contained on macOS and on GitHub's macOS and Linux runners | measured |
| Camera hands, on the interaction gauntlet | engine: 14 of 15 tests pass, the miss being latency (100/200 ms to 63/90% of a step against 50 ms); page: 11 of 11, among them a diagram held one to one within 0.92 px at rest and 0.30 px of drift after a move, and one record picked inside the densest clusters through the lens, 5 of 5 (`scripts/mayank_gauntlet.mjs`, #130) | fixture: synthetic hands |
| A first action within 5 s of arriving | the home ready at 2.5 s, its box focused at once, on a first visit (#133) | fixture: static build, headless browser |
| A private demonstration exposes nothing | 0 requests reached the person's store, and 0 carried their token, over search, select, three forms and the *more* panel (#135) | fixture: throwaway home, headless browser |
| The canvas at 60 FPS on supported hardware | 120 FPS, the display's own refresh, in each of five forms at 1440×900 and device scale 2, with 42,000 points and with 160,000; a frame drawn in 0.03 to 0.24 ms (Chrome on the GPU of an Apple M5 laptop) | measured: one device, demonstration data |
| Voice states read from what is happening | one conversation went off, listening, thinking, speaking, listening, stopped with the microphone closed, then off, each change announced once (#138) | fixture: stand-in recognizer and voice, headless browser |
| Agent activity in plain words, from real execution | a run's story is built only from its record in kernel.db, and no agent is named for merely running (#141) | fixture: throwaway home, headless browser |
| A first meaningful action with no typing | the home's three questions are answered from the records' own structure: one click had the field answer in 0.15 to 1.3 s, 1.2 to 4.5 s after arriving, and the home card names no record (#143) | fixture: throwaway demonstration home, headless browser |
| Text readable at every size | 0 of 8,218 visible texts under 11 px (main: 3,988 of 8,210), 0 in ordinary case under 12 px (1,624), 0 under 4.5:1 against what is behind it (828), and field labels never overlapping, at four window sizes (every depth at 1440 px, human and architect at the other three) (#144) | fixture: headless browser |
| Amplify Mode's loop, end to end | nothing sent before the person's own answer and confidence; that answer carried out through routing; a reply in three parts shown part by part (the stand-in's reply, relabelled in the browser, since the stand-in writes none); the verdict recorded by the server and counted in calibration (#145) | fixture: the offline stand-in model; a real model's replies not yet measured |
| Actions taken back exactly, or asked about twice | each undo returned the server's state to what it was: a pin, a retraction, a confidence (60% → 70% → 60%, all three kept in its history), a rests-on link, and evidence just added (set aside, every dependent number back); denying, cancelling and setting aside your own evidence waited for a second click (#147) | fixture: throwaway demonstration home, headless browser |
| Zooming in moves from concepts to evidence | in four forms, 4 to 8 records named at the form's framing, 9 to 15 closer and 11 to 18 close in, regions giving way; every "rests on" line (6 of 6) named a record linked to it; 0 overlapping labels at any distance (#148) | fixture: throwaway demonstration home, headless browser |
| How thinking moved, week by week | checked against the field itself: all 12 weeks' record counts and what was done matched; every "about" word was in at least two of the person's own titles that week, and every "new" word in none of an earlier week's; what models wrote is counted apart from what the person did (#149) | fixture: throwaway demonstration home, headless browser |
| A place kept, and returned to | `S` kept the form, the view and the record open; *places* brought back the form, the record and the view exactly in height, distance and target, the angle then moving only with the field's idle turn; `⌘Z` took a kept place back; places lasted a reload; twelve at most (#153) | fixture: throwaway demonstration home, headless browser |
| No accessibility violations in the new states | every axe rule for WCAG 2.0 and 2.1, A and AA, on the home, the field, the inspector with its undo toast, *more* with places, week by week, Amplify's *your answer first* and calibration: 0 violations, once the search results became options in a listbox the box controls (they had one critical) (#155) | fixture: headless browser, axe |
| A release that cannot ship what it has not tested | the first release of main through the gate: 25 of 25 files byte for byte on the preview and on the production copy, 0 artifact findings across this machine's 18 identifier kinds, 12 of 12 journeys on the build, then 13 of 13 on the public URL. An earlier run stopped before anything public moved, when the domain stayed pinned after a rollback; the script now promotes the production copy itself (#167) | live: Vercel and the public URL, headless browser |
| A start six times faster, never worse on a slow link | `ready` 900 to about 150 ms unthrottled; Slow 4G 1632 to 1623 ms; Fast 3G 2683 to 2751 ms (+2%); the main-thread block at load 0.85 to 0.08 s. A precomputed body (byte-identical to the computed one, test-enforced) races a worker; a fetch-only first version measured 8 s on Fast 3G and was rejected (#171) | measured: headless Chrome on the GPU, throttled through CDP, 3 to 7 runs each |
| Fifteen of nineteen product-audit findings fixed | each reproduced on main in a browser before the fix and checked after, desktop and phone; the combined stack passed 23 checks plus the follow-ups, and the full suite (#168 to #171) | fixture: static demo and a throwaway home, headless browser |
| One fact no longer moves every belief by one ratio | before: all 15 beliefs of the demo cascade scaled by exactly 0.2653. After: support beyond what a belief rests on (`otherwise`) and a source's reliability (BF^r); a belief with 30% other support moves 35.5 to 31.4%, a strong contradiction from a shaky source (r = 0.4) moves 80 to 61.4%, not 28.6%; old numbers unchanged by default; 228 browser what-ifs equal the server's (#173) | recomputed by hand and by tests |
| What you can show you learned | the calibration panel showed the server's own three measures: 74 of 103 unassisted checks right, 1 of 1 marked answers not holding, no check yet a week after another (#157) | fixture: throwaway demonstration home, headless browser |
| The field opens where you left it, and asks before changing more | after a reload the field opened in the form chosen by hand (one the page set was not kept); the third reach for the architect's detail at the human depth brought one suggestion, whose two answers each held (switch: the depth changed; keep: it did not), and neither asked again (#158) | fixture: throwaway demonstration home, headless browser |
| How a belief came to be, step by step | all 15 steps of one belief's history matched the server's record: its value after each change, when, and what made it change; *because* opened the belief a change came from, a redraw kept the step, and play advanced (#160) | fixture: throwaway demonstration home, headless browser |
| A thought the field gathers around | the 19 records a thought lit gathered, each within 1e-6 of the distance its closeness gives, nearer the centre the closer it was; none of the other 264 came nearer or into the gathering; each way out (its button, Esc, another form, going home, another intent) returned every record to within 1e-6 of its place, and a refresh that shifted every index kept it; on desktop, phone and reduced motion, and in the static build (36 of 40 lit) (#162) | fixture: throwaway demonstration home and the static build, headless browser |

Not demonstrated: any outcome for a real person. The pilot has not run, so "hours saved" is unmeasured and the gate stays CONDITIONAL.

## An external product audit, checked against the source

An audit of the public demo site (which holds made-up data only) listed missing components. Read against the code:

| audit says missing | in the source | status |
|---|---|---|
| belief revision | `beliefs.py`: evidence, propagation, calibration | exists; the site shows it on demo data |
| persistent background execution | `goals.py`: durable, resumable background workers for code goals | exists for code; not yet for MAYANK requests |
| personal model | `twin.py` (weekly review), `profile.py`, `growth.py` (knowledge tracing) | exists in part; nothing learned from MAYANK runs |
| semantic memory | MiniLM embeddings when installed (installed here); hashing otherwise | exists |
| parallel agents | the kernel's graph scheduler; overlapped model calls | exists |
| adversarial verification | independent tests, a referee, an independent review (this ledger's risks) | exists |
| scoped permissions, audit trail | approvals, jail, autonomy grants, audit chain | exists; rollback partial |
| integrations (email, calendar, browser) | model adapters and an MCP server only | missing |
| an interactive demo, clear differentiation | `evidence.html` puts the live results on the site, built from the result files, losses included; the demo stays read-only | in part: not yet deployed |
| site performance | 120 FPS on one real device in every form tried, up to 160,000 points; the 2 FPS had come from an automated browser drawing without a GPU | measured on one device |
| one brand | MAYANK, ALTER and PCIM all appear | to fix |

## Open risks, ranked

1. **An erased id can be registered again.** Refusing it means keeping a keyed hash of every erased id, which is itself a trace kept: a trade-off for the owner to decide.

   Erase covers every table with a person's rows, their goals' files and kernel.db (#109); backups include kernel.db (#112); the export carries every table with a person's rows, and MAYANK's runs for their owner (#114).
2. **Model-written code on the host:** under an autonomy grant, ALTER goals' test runs default to no confinement on macOS.
3. **The in-process harness can be fooled by adversarial code:** it can fake a raised error. Expected values never enter the sandbox, so it can only fake what the code itself does.
4. **Model selection is split across six paths,** and goals pick the first available model.
5. **The requirement reader and the intent reader are lexical:** an unrecognised phrasing is not enforced. That is silent, though safe.
6. **Publishing safeguards depend on a person running them:** the identity scan is a local gate, not a CI check. Until #108 it
   also passed a commit whose committer was the local identity, which a rebase stamps; it caught one before any push.
7. **Camera hands are measured on synthetic hands only:** the gauntlet's landmarks carry Gaussian jitter, and no recording of
   real hands has been measured. Its one missed target, latency, has to be tuned on real recordings: lighter smoothing cut it
   to 67/100 ms but broke rest detection on synthetic jitter. Since #132 the person chooses: the quickest smoothing reaches
   67/100 ms with a diagram 3.0 px from rest after a move, against 0.92 px at the default.
8. **Tests that leaned on timing now check what they mean:** the kernel's abandoned-attempt test waits on the scheduler
   instead of a sleep (#152), the catastrophic-regex test keeps its 1 s deadline for the pattern but gives the benign
   search after it room to start its own interpreter (#156), and the development suite times a resource task that
   answered right but over its 400 ms once more, alone in a fresh store, against the same limit (#161). Each failed once
   on a slow runner, and none was reproduced here.

Fixed in this cycle, each found by an independent review and reproduced first:
- the symlink leak in file answers (#102);
- inverted negations in writing requirements (#104);
- world actions dropped from function requests (#105);
- a writer refereeing its own code (#105);
- loose comparisons (#105);
- Homebrew listing from the sandbox (#105);
- the kernel endpoint serving any identity (#106);
- unsanitised model text in `mayank do` (#106);
- the goals log race (#103);
- a double model call when two agents ask the same thing at once (#107);
- the identity scan passing a committer or author identifier (#108);
- erase leaving goals, specialist rows and kernel.db behind (#109);
- a timed-out kernel agent writing late or calling a model after its run ended (#110);
- backups without kernel.db, and a wrong key restoring silently (#112);
- an export that left out most of a person's data (#114);
- concurrent project-note and claim writes losing updates (#116), measured afresh: the ledger's earlier "65/200, #47" had no results file and pointed at an unrelated PR.

Found while fixing those, and reproduced first:
- `mayank` failing on every run once ALTER was set up after it first ran (#112);
- a denied or cancelled task still starting, a double approval running twice, and a one-use grant over-used (#117), with five more holes an independent review then found in the first fix.
- a cancel that could not reach a test run in another process (#122), which #117's review found. Restart recovery already left a test run alone while its project lock was held, and other tools finish in milliseconds, with their true outcome recorded (#117).

Found by the owner, then measured and reproduced first:
- camera hands far too sensitive, because each frame's movement fed the camera's velocity (#127: a 40% sweep turned the field 183°, now 69°);
- a narrated demo too technical to follow (#126).

Found by measuring, and reproduced first:
- the kernel's forecast scoring whether a plan's steps would run, not the verified end a run is scored on (#125: in a replay, a Brier score above 0.55 fell below 0.05);
- camera hands (#128 to #130), by tests written against the previous engine and then by the interaction gauntlet: a label swap spinning the view, a hand coming into view or going out of it taking a hold over, crossing hands switching identity, a diagram turned on letting go of a pan, drift from a reference taken from lagging smoothing, repeated scaling drifting across holds, the mouse blocked after a hand hold, the field turning by itself while hands were tracked, and dense clusters where one record could not be picked;
- a record held by camera hands wandering 1.90 px at rest, now under 0.5 px (#132);
- the dashboard's syntax check passing a script the browser refuses, an `else` that had lost its `if` (#135).
- going home again leaving the last thought's strip on screen under the home card (#137), found by testing #132 to #136 together;
- Escape leaving the microphone open in a conversation, though the chip said it ended it (#138);
- the legend's line about solid and dashed lines running under the talk dock at 1280×800 (#140), and the agents button overlapping the dock by 56 to 66 px at 1180 to 1280 px wide (#141);
- the key to the network's lines overlapping the status block by 7 px since #141, and a phone's demonstration badge covering the status buttons (#144);
- a `pcim serve` started before Amplify Mode silently answering without the person's answer, found by testing the merged build against an old server: the page now says so (#145);
- four one-way actions acting on a single click, with nothing saying they were final, and a retracted memory the page could not restore though the server can (#147);
- a new zoom variable shadowing #144's zone type inside the zone loop, a temporal-dead-zone error only the browser caught (#148, before review);
- on a real store made mostly of commits, the first week-by-week words were merge-line noise and a model's debate wording: the words now come only from the person's own records, and what models wrote is counted apart (#149, before review);
- cognitive zoom crowding the narrated story's calm screen when the story's camera came close: at step 4, 11 labels and a "rests on" line (#151, found by measuring the story after #148 merged);
- the search results' rows not being options in their listbox, so a screen reader could not read them (#155, found by an axe sweep; older than the recent work);
- the first learning panel counting beliefs that had moved as mistakes found: 11, where 10 were updating, not mistakes (#157, before review).

Found reading a pull request before it merged, and fixed in it:
- a week's notable-record buttons holding list positions that a refresh could reorder, and Escape missing the panel once
  focus had left it (#149);
- a gathering's put-back button under the thought's strip, where it could not be clicked; the form's structure left lit
  where gathered records had been; and spotlights holding list positions that a refresh could shift, which the talk's
  spotlight shared (#162).

Seen once on CI and not reproduced here, even under load:
- a kernel test racing the scheduler's own timeout on a starved runner (#150's ubuntu job). It now waits for the scheduler
  instead of a fixed sleep (#152);
- the development suite's resource-0221 at 408 ms against its 400 ms limit, on main after #160 (ubuntu, Python 3.14). It
  takes 6 ms here, and the 20 resource tasks 2 to 6 ms. A right answer over its limit is now timed once more in a fresh
  store (#161).

All of these are merged.

## Active experiments

None open. Overlapped test writing shipped in #107: the code plan's median fell from 8.7 s to 5.9 s, live.

## The 20 highest-leverage improvements

Ranked by capability gain and defensibility against cost, with security and privacy weighted up. Cost is S, M or L.

| # | improvement | gain | cost | evidence today |
|---|---|---|---|---|
| 1 | Refuse erased ids; erase (#109), backup (#112) and export (#114) cover every store: done | privacy promise kept | M | audit: code reading |
| 2 | Overlapped test writing, with the dedup race fixed: done (#107) | -32% p50 on code | S | live, 12 problems |
| 3 | Background MAYANK runs: a durable queue, resume, notification: built (#184) | work continues while away | M-L | 17 tests: real worker processes, a reboot-interrupted queue resumed, erase killing a worker |
| 4 | A public evidence page built from the live studies, negatives included: built, not yet deployed | differentiation | S-M | results exist |
| 5 | Abandoned attempts can no longer write or call a model: done (#110) | reliability | M | review repro |
| 6 | One model-selection service | consistency, cost | M | audit |
| 7 | Compare-and-swap on project data and claims: done (#116) | no lost notes | S-M | 30-39 of 200 kept before, 200 after |
| 8 | The sandbox required for unapproved test runs (Seatbelt for goals) | host safety | L | audit |
| 9 | Record and replay of model calls: every failure a regression case | compounding, zero-cost regressions | M | design |
| 10 | Per-plan p50/p95/p99 and calls per success in `mayank status` and the panel: built (`mayank timings`, #201) | observability | S | 20 tests; read on a real store, read-only |
| 11 | Measured retrieval precision for memory | memory quality | M | none |
| 12 | Site frame rate measured on real devices, with an adaptive point budget | experience | M | one device: 120 FPS at 160,000 points; other devices and the budget not done |
| 13 | One product name on the site: MAYANK, powered by ALTER | clarity | S | audit |
| 14 | Pilot instrumentation for hours saved, confirmed by the person | north-star metric | M | none |
| 15 | Type checking and a coverage floor on security-critical modules | defects caught earlier | M | none |
| 16 | Schema versions and migrations for the four table-creating modules | upgrades safe | M | audit |
| 17 | Read-only calendar and email through consented connectors | integration | L | none |
| 18 | A local model for offline reading (needs the person's OK for the download) | offline: held-out v2 13/88 now | M | measured |
| 19 | Evidence hygiene: v7/v8 raw-row hashes; withdraw unbacked claims | trust | S | audit |
| 20 | Split alter.py and terminal.py by command | change safety | L | audit |

## Next actions

1. The evidence page: a protected preview first; going public waits for "deploy".
2. Propose the keyed-hash trade-off for refusing erased ids (risk 1).
3. Background MAYANK runs (asynchronous work), on the goals worker's pattern: built in #184 (`mayank do --background`, `mayank queue`).
4. Camera hands on a real recording ("record hands", replayed by the gauntlet's `--recording`), to tune the latency.
5. Done 2026-12-10, at the owner's word: the public site was rolled back, unlinked from this repository, and then
   released from main through the gate (#167).
6. The product review's remaining priorities: an adaptive interface (#158, open); contradictions found as well as
   recorded (nothing to find in this data yet: none of its 38 contradictions joins two records that both hold a belief);
   and of its P2s, cognitive replay and collaborative thinking.
7. Amplify Mode on a real model: one question so far, on Haiku through the Claude Code login, in a throwaway home.
   It kept the three parts, called a right answer right without inventing a flaw, was recorded for calibration, and
   cost $0.00058. The dozen-question measurement is still to do.
8. Done 2026-12-10: the owner's `pcim serve` runs the current code.

## Backlog from the 2026-12-10 audits

Three independent audits ran against main's code: product experience (four personas, desktop and phone), security
and privacy (the public build, the live site, the local API), and performance. Priority = user impact × severity ×
confidence / complexity, each scored 1 to 5.

| # | finding (evidence in the audit's report) | priority |
|---|---|---|
| 1 | Clicking "Type to MAYANK" does not focus the box, so typing a sentence fires single-key shortcuts: help, keep a place, light, forms | 5×5×5/2 = 62 |
| 2 | A thought with no real match still "gathers" its "closest" records and opens the first, with no "nothing here is about this" | 5×5×5/2 = 62 |
| 3 | On a phone, the thought's strip covers the form switcher and Esc does not close it; form buttons are 20 px tall | 4×4×5/2 = 40 |
| 4 | "Build something" says it started, then a toast says it cannot (it needs a project selected) | 4×4×5/2 = 40 |
| 5 | The public site sends no CSP, frame-ancestors, Referrer-Policy, Permissions-Policy or nosniff header | 3×3×5/2 = 22 |
| 6 | The public demo's activity feed reads as live, though it replays a recording | 3×3×4/2 = 18 |
| 7 | Challenge and question strips ask "what would it take to change your mind?" with nowhere to answer | 4×3×4/3 = 16 |
| 8 | One belief shows four probabilities (sure, effective, own, model) and unexplained terms (Brier, knowledge tracing) | 4×3×4/3 = 16 |
| 9 | The local app's retrieval is dominated by the person's own past requests and stand-in text | 4×4×4/4 = 16 |
| 10 | The public repository's history carries the owner's real e-mail in author fields; only a history rewrite removes it, which is the owner's decision | 3×4×5/5 = 12 |

Where each stands (2026-12-11): 1 fixed in #168; 2 in #169; 3, 4 and 6 to 8 in #170 and #171; 5 (security headers, with
the journeys run under them before a release) and 9 (requests after what is known, at most three, and copies folded;
a request's model text collapsed) in #180. On the audit's own home, "tree canopy" went from
five of the top 25 being requests to none. 10 waits for the owner.

## Research: test a hypothesis, keep watching it (2026-12-13)

MAYANK now leads with one question, "what could break your hypothesis?" (docs/HYPOTHESIS_TESTING.md). Two experiments, both
on Claude Haiku 5.5, on written research scenarios with planted threats and decoys, 14 of them sealed before any
held-out run (experiments/invalidate/HELDOUT_SEAL.json):
- **A one-off test** (experiments/invalidate/RESULTS.md): the pipeline's full list held 96 to 98% of the planted
  threats, but at the same list length it was no better than one well-prompted call to the same model, so the
  protocol's win was not met on development data and its held-out run was not made. No such claim is made.
- **A watch** (experiments/watch/RESULTS.md, protocol committed before the run): against checking each new note with
  the model alone, 39 points fewer alerts on objections the notes already answer (67% to 27%; fewer in 8 of 14
  scenarios, more in none, p = 0.008), with 4 points fewer threats caught (93% to 89%): the protocol's criterion, met.
  Re-reading every note at each arrival is quieter (14%) but misses 15% of the threats. The watch cost the most.

Both experiments together spent about $3.70 of model calls.

## Dropped: Third Eye

The camera-gesture prototype (Third Eye Genesis) was dropped on 2026-12-11 at the owner's call, to keep the focus on MAYANK. It was never merged; its pull requests (#176, #177) were closed, and the research branches stay on the remote as an archive. ALTER's evidence gatherer, which shares the name (`src/pcim/thirdeye.py`), is unrelated and stays.

## Open, needing the owner

- The owner's personal e-mail is in the public history (author and committer fields, every web merge until #171). A cleanup plan with a verified dry run on a local mirror exists, outside the repository; a rewrite waits for the owner's approval.

