# MAYANK

MAYANK is a spatial view of ALTER's own state, at `/mayank` on `pcim serve`. It draws a person-shaped
cloud of points. Each bright point is a record ALTER holds: a memory, a goal, a task, an agent, a
claim, a hypothesis, a skill or a plan. The dim points around them are structure. The same points
re-form into nine other views (forms) of the same records. The page follows the audit chain live.
Every action it takes goes through ALTER's existing routes, so it has no authority of its own.

```sh
pcim serve                                   # then open http://127.0.0.1:8765/mayank and paste ~/.pcim/token
```

To see it without your own data, use clearly marked demonstration data in a throwaway home:

```sh
python scripts/mayank_demo.py --home /tmp/mayank-demo           # seed
PCIM_HOME=/tmp/mayank-demo pcim serve                           # open /mayank; token in /tmp/mayank-demo/token
python scripts/mayank_demo.py --home /tmp/mayank-demo --live    # optional: keep ALTER busy (real tasks in a scratch folder)
```

**A static demonstration you can share.** This has no ALTER behind it and holds demonstration data
only:

```sh
python scripts/mayank_static.py --out ../mayank-site     # then deploy the folder to any static host
python scripts/mayank_static.py --out ../mayank-site --credit "Your Name"   # optional: "created by ..." on the page and why.html
```

The builder seeds a fresh throwaway home and records real governed actions in it. It writes the
field and those audit events as JSON next to the page. The page then runs read-only:
- no sign-in;
- search matches words, since a static page has no embedder;
- the recorded events replay on a loop, labelled as a replay;
- every action button is replaced by a note saying this is a snapshot.

Only a static build also has:
- **a row of links** under the wordmark: the guided demo, why, install and source;
- **a guided demo** (`▶ demo`, or a link ending `/#demo`; starting it closes the home's card): a narrated talk of a
  little over three minutes,
  in five parts, through all ten forms: a mind as a web of beliefs; how one person's beliefs are weighed
  (Bayes' rule, in odds, with each form's mathematics shown: the audit chain's hash, PCA, Bayes' rule in
  log-odds, the noisy-AND, knowledge tracing, the timeline's blend); one fact; what compounds; whose it is.
  Its centre is a **what-if**: the open belief the most others rest on (found in the data, not named in the
  code) takes one strong contradiction, computed in the browser by ALTER's own rule (`whatIf` in
  `mayank-forms.js`, the arithmetic of `beliefs.py`), and the change travels through everything resting on it
  by the same path a real change takes. In the demonstration data a plan stands on that one assumption,
  fifteen beliefs up to five steps deep, each stated at 90% or more given the one beneath it. While the talk is
  on it, everything else dims, the maths climbs the chain's longest path, and the cascade runs slower than a
  real change, with a count at the left of how many beliefs it moved and how many it took from more likely true
  to more likely false (under even odds), and, with the sound on, one falling tone for each depth it reaches.
  Each peak it moves leaves a ghost, a ring at its old height with a dashed line down (or up) to the peak, so
  the size of the change still reads once it is over. The camera starts close on the belief the fact hits and
  widens as each step lands (under reduced motion it frames the whole chain at once and stays still). When the
  talk says the mathematics shows which question to test first, that belief is named beside it.
  It is labelled as a what-if, nothing is sent or saved, and it is put back afterwards.
  `tests/test_mayank_site.py` puts the same contradiction through `beliefs.add_evidence` on a freshly seeded
  demo store and checks that the numbers, depths and paths match, and that every number and count the
  narration says is the data's. Before the what-if, the talk asks the field a question ("Does tree canopy cool a
  street?") and the field gathers around it, as it does around a thought explored from the home: the same gathering
  and the same search (by words, in the browser), the closest record nearest the centre. The next step puts it back.
  The demo also flies to the record that shows a form best (the busiest goal, the outcome most
  work serves, the most mastered skill: on a phone without opening its panel) and replays the history in the
  timeline. A few lines appear large over the field (not on a phone). Each step undoes the last unless it
  goes on from it. It is narrated in ALTER's own voice (Kokoro-82M, recorded from the captions by
  `scripts/mayank_site/narrate.py`), with a sound switch; the builder leaves the voice out if any caption has
  changed since. Choosing a form, a number key or Escape ends it. A first visit makes `▶ demo` glow a few times;
- **your turn** (the end card's `your turn`, or a link ending `/#try`): any belief's panel offers a what-if of the
  visitor's own, evidence for it or against it, slight, moderate or strong. Before it, the panel says how many
  beliefs rest on that one and how many one strong fact against it would leave more likely false than true.
  It runs as the talk's one fact does (the same spotlight, count, tones, ghosts and camera; on a phone the
  panel shrinks so the field has the room), and `put it all back` restores every value. Closing the panel,
  choosing another form or starting the talk puts it back too. It is computed in the browser by ALTER's own
  rule and never saved. `tests/test_mayank_site.py` checks every choice a visitor has (each open belief with a
  number of its own, both directions, all three strengths: 114 in the demonstration data) against the steps of
  ALTER's own update on a copy of the seeded store: the same numbers, depths and paths;
- **`why.html`:** why ALTER exists, what MAYANK shows, and what is real here and what is not;
- **link previews:** a large image (`static/og.jpg`) and a description that says the data is made up.

The image and the why page's clip (`static/demo.mp4`) live in `scripts/mayank_site/`. They are made
from a build by `scripts/mayank_site/capture.mjs`, which needs Google Chrome and `playwright-core`;
neither is a dependency of ALTER. `tests/test_mayank_site.py` checks the build, the media and the
demo's steps.

The builder refuses to write any file that contains an absolute path, the throwaway home's path or
the machine's user name.

## What each point is

`src/pcim/mayank.py` builds the field from ALTER's records, reading them through the same objects
the API and the terminal use. Sealed content is opened only for its owner, and nothing is invented.

| Kind | Source | Relations |
|---|---|---|
| memory | `TemporalMemory` (bitemporal) | `supersedes` (a keyed correction), `contradicts` (a detected conflict), `derived_from` |
| project, decision, note | `Workspace` | `part_of` |
| goal | `GoalStore`; its Third Eye citations become `evidence` points | `evidence`, `produced` (outcome memory) |
| task | `TaskQueue`: every tool call proposed or run | `ran_for` (its goal or agent, by session) |
| run, agent | `RunService`: specialist runs and their work items | `part_of`, `depends_on` |
| claim | `ClaimLedger` | `evidence` (the tasks it cites) |
| hypothesis, assumption, counterexample, alternative, experiment | `ci challenge` records | `supports`, `contradicts`, `tests`, `revises` |
| skill | growth mastery (Bayesian Knowledge Tracing; only unassisted attempts move it) | the tree comes from the skill's path, `a / b / c` |
| plan, outcome / step | intent-compiler plans | `depends_on`, `serves` |
| request | routed model calls (interactions) | `informed` (the memory items sent) |
| vault note | your Obsidian vault, from the path set with `alter config set vault.path` (never the `~/Documents` fallback). Never a note marked `private: true` or tagged `private`, a `#private` section, a `vault.exclude` folder, or a symlink out of the vault | `links_to` (wikilinks) |
| commit | each authorized project's git history: subject and date, never the author | `follows`, `part_of` |
| debate, argument | debates between two models (below) | `supports` / `contradicts`, `informed` (the records each side was sent) |

- If a source can't be read, the field lists it under `sources` with a fixed phrase for what went
  wrong ("a file it reads is missing"), and still draws everything else. The exception's own text,
  with every path cut to its last part, goes to the server log, never to the page.
- The field keeps the newest 4,000 entities and reports how many it left out.
- Constellation positions come from the store's own embedder (the one memory uses), projected to
  three dimensions with PCA.
- Records marked `[demo]` are flagged, and the page shows a banner with their count.

## Forms

The same particles move between forms. Each record keeps its point and its index, and only the arrangement changes.
Records are the bright, large points; everything dim around them is structure, and in every form it is drawn from
the same particles, owned by a record, so a record that lights (an event, a search hit, a source of an answer) lights
its own structure. Nothing is drawn that the data does not have.

1. **Human.**
   - Head: memory, skills and hypotheses.
   - Torso: projects, goals, plans and decisions.
   - Arms: runs, agents and tasks.
   - Legs: claims, evidence and requests.

   Within each part, records with similar meaning sit together. Each structure point belongs to its
   nearest record, so when a record's event arrives, that part of the body lights up.
2. **Constellation.** Position is meaning: the records' embeddings (the store's own embedder), projected to three
   dimensions, centred on their median and scaled by one factor for all three axes. Each glow is a k-means group of
   those positions, coloured by the kind it holds most, and labelled with its two commonest kinds, its size and the
   record nearest its centre. A floor of rings gives depth.
3. **Network.** Every recorded relation is a curve, coloured by family: supports, evidence and tests; contradicts
   (amber, breathing); derived from, depends on and supersedes (cyan); part of, informed and linked (violet, thin).
   Curves bend gently through their groups, relations fade as their ends grow far apart, and packets run along the
   supporting and derived ones in the direction the support or derivation flows. Records are laid out by a force
   layout on the relations, pulled toward their semantic group.
4. **Timeline.** A tube along the time axis: oldest on the left, now on the right. Each kind is a strand winding
   around it. Tick marks are real calendar dates. Position blends real time with order (half and half), so a burst of
   records written in one sitting stays readable; the ticks follow the same easing. A strand glows where its own
   records fall. The right-hand end is the later of the newest record and the present moment. Records with no
   recorded time wait in a column to the left and are counted, not placed in time.
5. **Grid.** A cross-tabulation: a row for each kind, a column for each status (the eleven commonest, then "other",
   ordered to gather the table toward its diagonal). Each point is one record in the cell its kind and status put it
   in, oldest first. A cell's tile deepens with how many records it holds.
6. **Execution.** Read left to right:
   - a goal's sources and its project;
   - the goal or run;
   - its agents and tasks;
   - the claims those tasks support.

   Each column is named by the kinds it holds. Channels join the recorded relations, with packets running left to
   right. A task waiting for approval pulses cyan.
7. **Hypotheses.** A landscape of peaks. Each peak is a challenged claim (or a claim or an assumption you said how
   sure you are of).
   Its height is the effective probability where you hold a belief, otherwise the model's estimate, labelled as an
   estimate, not a measurement; the record stands at -0.55 + 1.1 p and a stem runs down to the floor. Rings at 0, 25,
   50, 75 and 100% are at the exact height of a record at that probability. Assumptions ring the foot of the hill,
   nearer the summit the more load-bearing; counterexamples and the strongest alternative sit in the valleys, and the
   experiment that could settle the claim sits above the summit. A change in a belief travels as a pulse to what
   rests on it.
8. **Mastery.** The skill tree grown from a root: domains, then areas, then skills. A skill stands as high as its
   Bayesian knowledge tracing mastery, with a stem to the ground and branches that brighten with mastery; only
   unassisted checks move it. A scale at the side marks 0 to 100%. The form names the next challenge from growth's
   `next_challenge`.
9. **Intention.** Where the work goes. Each outcome a person is after (a goal, an objective or a project) is a
   bright point on the right, glowing more the more serves it. What serves it comes in from the left along
   relations that say so, read in the right direction: part of, ran for, serves, supports and evidence and tests
   (the record they start from serves), depends on, served by and produced (the record they point to serves).
   One relation away nearest, then two, then three, each record joined to the one it was reached through, so every
   trail is a chain of recorded relations, and packets run toward the outcome. Informed, linked, follows, derived
   from and supersedes join records without one serving the other, contradictions argue, and nothing is reached
   through ALTER's own agents and models. One search from all the outcomes at once gives each record to the outcome it is fewest relations from;
   a record serving none stays out. With no outcome recorded, the form says so.
10. **You.** The person at the centre, a core ringed by orbits, and six spokes: knowledge (notes, claims, evidence
    and the facts in memory), ambitions (goals, objectives, projects, plans), preferences (the preferences and
    constraints in memory), skills, decisions (with the hypotheses, assumptions, alternatives, counterexamples,
    arguments and debates around them) and experiences (runs, tasks, commits, requests, experiments). A memory goes
    where its own kind says (any other kind to knowledge). Each record sits on its facet's spoke, ranked by weight
    with the weightiest nearest the centre; a facet
    with no record says "none recorded yet". Records not about the person, like ALTER's own agents and models, stay
    out. Key `0` chooses it.

Records a form is not about (the other kinds, in execution, hypotheses, mastery, intention and you) keep their particles, as a quiet
shell of distant, dim points around the scene.

**Moving between forms** takes about 1.8 seconds. Records travel on gentle arcs, and structure follows the record it
belongs to in the new form, with curl-noise drift in transit. Leaving the body, it dissolves from the head down while
the breath fades; returning, it assembles from the feet up; between any other two forms, records sweep through the
semantic groups in order. Relations dim while records travel and the new ones rise as they land. With
`prefers-reduced-motion` nothing travels: a quick crossfade (about 0.45 s).

**Labels** never overlap and never sit under the HUD (including the bottom 120 px). Each frame the candidates are
ranked and placed in screen space: the selected and hovered record always, then search hits and the path you are
following, then the form's own subjects (peaks, goals and runs, skills), then the records with the most relations,
weight and recency. Records are capped (a handful, fewer on a phone); hover or focus a point to name it. Zone labels
(cluster names, dates, kinds, statuses, probabilities, skill paths) are taken from the records themselves.

## Interaction

**Opening it.** `alter mayank` opens MAYANK in your browser, signed in, with no token to paste:
- It writes a one-time code (32 random bytes, valid 60 s, once; on disk only its SHA-256, in an owner-only
  `<PCIM_HOME>/handoff/`) and opens `/mayank#code=…`.
- The page trades the code once for the token through `POST /v1/mayank/handoff`, keeps the token for that
  tab, and wipes the code from the address bar.
- The token itself never goes in a URL, so it is not in your history. A spent or expired code gets nothing.
- The token screen is still there for anyone who would rather paste ALTER's token (`~/.pcim/token`;
  not a model API key).

**The home** asks "What's on your mind?" A thought typed there lights the records closest to it, and one of three
things is done with it: explore it, challenge it, or build it. Under those, three questions need no typing, each
answered from the records' own structure, with no model and no search:
- *What am I working on?* lights the goals, objectives and projects still open, and opens the one with the most
  relations.
- *What am I most sure of?* opens the unresolved belief held with the highest confidence, and first asks what would
  change your mind. In a demonstration it then shows what would fall if a strong fact went against it, with nothing
  saved; with ALTER, the counterargument is a button that says it is a routed model call.
- *Where do my records disagree?* lights every record in a contradiction, and opens the one in the most.

A question nothing answers is not offered, and the home itself names no record: what is shown is chosen by the
person's click. In a demonstration the questions speak of "these records".

**Explored, a thought gathers the field around it.** Only records about the thought count: those that share a word
that says what something is about (not "the", "my" or "about"), or that are close in meaning, half way up the
embedder's calibrated relevance band. When none is, the strip says so, and nothing is lit, gathered or opened.
The nearest of unrelated records are still nearest, but they are not an answer. The records its search lights (the closest 36 at most) come to
the middle of the open part of the page, below the strip and beside the inspector. Each sits exactly as near the
centre as it is close to the thought: the distance is the search's own closeness and nothing else. The closest is
innermost; a record only just lit sits at the edge. They are spread on a golden spiral so none hides another. The
rest of the field steps back past the gathering, never nearer than it was, and dims, and the form's structure dims
with it.

The strip says what the distance means and carries "put the field back". It also says what the gathered are, read
from their own kinds, beliefs and links with no model: the beliefs among them first, with how sure you are of them,
then the kinds most of them are, then where they disagree. That is one of them against another if there is such a
pair, or else what most of them argue against outside the gathering, and how sure you are of that. That button, Esc, the strip's ×, another
form, going home, another intent, or a thought too thin to gather (fewer than three records lit) each return the
field to its form, and the strip then says so. A second thought gathers in the same place without pushing anything
further. A live refresh keeps the gathering, and its spotlight follows its records. The gathered are named closest
first, none over another. On a phone the inspector stays closed, so the gathering has the screen; tapping the
closest opens it.

**Learning by doing:** one line, once, right after the first time a person clicks a record, changes the form or
gets an answer, saying what they are looking at and one thing to do next. Never over the narrated story, and not
on a phone.

- **Navigate:** drag to turn, right-drag to move, scroll to zoom.
- **Cognitive zoom:** the closer you come, the finer the grain, the same in every form (measured against the
  form's own framing). Far out, the field names its regions; closer, twice as many records and fewer regions; close
  in, no regions but the form's own, and each record near the centre also says what it rests on (or how many records
  argue against it), read from its own links. The labels never overlap at any distance.
- **Inspect:** click a point to open the inspector, which shows:
  - kind and status;
  - the record's provenance: source, time and project;
  - its relations;
  - **what this rests on**, the chain back through evidence, support and provenance.

  The chain is also highlighted in the field.
- **Find a path:** ⌘-click a second point to see the path between the two.
- **It follows what you do,** and never changes behind your back. It opens in the form you last chose (a button
  or a key; the gesture tour's passes do not count), in the live app only. And when you keep reaching for the
  architect's detail at a simpler depth (the twenty agents, a `:` command), it suggests the architect depth once, three
  times in, with *switch to architect* or *keep this depth*. Whatever you answer, it does not ask again.
- **Places:** `S` keeps the place you are at (the form, where the camera is, and the record open there), and
  *places* under *more* takes you back: the form, a flight to the same view, then the record, if it is still shown.
  Kept in this browser, twelve at most, newest first; a demonstration's places are kept apart from your own. Keeping
  one can be taken back (`⌘Z`), and one can be forgotten (its ×).
- **Week by week** (`W`, or *your thinking* under *more*): how your thinking moved, newest week first, up to twelve.
  Each week says what you did (asked, debated, challenged, decided, noted, built) and, apart, what models wrote for you
  (a debate's arguments, a challenge's counterexamples and assumptions), so a model's words are never counted as yours.
  It gives the words most particular to that week's own questions, notes, decisions and claims (not commits, whose
  subjects are mostly merge lines), the words no earlier week had, and its notable records, each one click from the field.
  All from the records' own dates and titles, with no model.
- **Talk or type.** Voice is the way in. A calm microphone orb sits at the bottom centre with the line
  "Talk to MAYANK": click it or press `K`. Typing is always one key away: press `/` (or `:`), or click
  "Type instead" beside the orb. There is no permanent search bar; the input is the small "Type
  instead" field, and it widens when you focus it. Where voice cannot work (the browser has no speech
  recognition, or this is the read-only snapshot) the orb gives way to the input, and a line says why.
- **Search:** `/` searches by meaning (the store's embedder) and by words. Matching records light
  up, and the rest dim.
- **Commands:** `:` opens a command line: `form`, `challenge <claim>`, `approve`, `deny`, `isolate`,
  `expand`, `putback`, `halt`, `resume`, `refresh` and `help`.
- **Pull out:** drag a point to pull it out of the field, where it stays. "Put back N entries" returns
  every pulled point. While a thought's strip shows, the strip carries it, since the floating button would sit under
  the strip out of reach.
- **Shortcuts:** `1`–`8` switch forms, `I` isolates, `E` expands, `[` and `]` change point size, `L`
  changes the light. `?` opens the help panel, which lists them all.
  Typing a sentence with no box focused goes to the search box: a key that could start a word waits a quarter of
  a second, and a second character that soon means typing, so no shortcut fires. A key on its own is its shortcut.
  Keys no sentence starts with (`/`, `:`, `[`, `]`, `?`), held keys, Escape and the arrows act at once. The dock's
  words act too: they start talking where that works, else they focus the box.
- **The control tray** (bottom right) keeps the few controls you reach for: reset view (`R`), light
  (`L`), time-lapse (`Z`), help (`?`) and "more". "More" opens a panel with the palettes (copper, the
  default, lava, ocean, aurora and mono), point size (`[` `]`), camera hands (`C`), simulated hands
  (`G`), the gesture tour (`H`), the headset preview (`X`) and the frame rate. Every control keeps
  its shortcut and an accessible name. `Esc` closes the panel.
- **The legend** (bottom left) is a quiet strip of coloured dots, "Records · N kinds". Open it to
  hide or show a kind. It remembers whether you left it open. Open, it also says how to read a point
  and a line. Every visual property of a record means one thing, the same in every form:

  | what you see | what it means |
  |---|---|
  | colour | its kind (the legend's buttons) |
  | size | how many relations it has, recorded or a model's suggestion (the inspector lists them): a hub is large and a loose end small, each doubling adding the same step, up to a cap. It had been a weight that meant confidence for a memory, mastery for a skill and a fixed amount for each other kind |
  | brighter and larger | close to your search or thought, or in use now (an answer drew on it, a run touched it), and the record you select or point at |
  | amber | against, or failed: a counterexample, or a status such as failed, denied, contested or refuted |
  | dimmed | replaced, retracted or closed |
  | whiter | held, verified, mastered or succeeded |
  | blue-green | running |
  | a solid line, a dashed line | a relation ALTER recorded; a model's suggestion or ALTER's own check |

  Where a record sits is the one property each form gives its own meaning, and each form's note says it.
- **Panels** share one style: the inspector with its belief panel, the answer, the debate, a run,
  calibration (`B`), the help and the toasts. They are quiet glass over the field with a close button
  and a visible focus ring. A reading panel (calibration, help, a check) dims the field behind it.
- **Type** has one scale, set once in the stylesheet, and every step grows with the window. Capitals (section
  names, tags, the forms) run from 11 px at 1280 px wide to 12.5 px at 1920; data and the plain tags from 12 to 13.5;
  a record's name in the field from 12.5 to 14; a region's name from 11 to 12; small and body text from 12 and 13 at
  1440 to 13.5 and 14.5. Nothing that is read is set under 11 px, nor under 12 px in ordinary case, and small text
  is at least 4.5:1 against what is behind it. The field's labels are measured from the stylesheet, so they never
  overlap at any size, and the key to the network's lines sits under the live status, where no label may cover it.

## Acting through ALTER

| On | Action | Route (existing unless noted) |
|---|---|---|
| a task waiting for you | approve (it runs now), deny, cancel | `/v1/tasks/{id}/approve`, `/deny`, `/cancel` |
| a run or agent | pause, resume, cancel, steer | `/v1/projects/{pid}/runs/{rid}/…` |
| a memory | confirm, pin, retract | `/v1/memory/{id}/…` |
| anything claimed | challenge this (a routed model call; the page asks first) | **new** `POST /v1/mayank/hypotheses` → `challenge.challenge` |
| a hypothesis | record held, failed or inconclusive | **new** `POST /v1/mayank/hypotheses/{id}/resolve` → `challenge.resolve` |
| a hypothesis | bring evidence (a routed model call; the page asks first) | **new** `POST /v1/mayank/hypotheses/{id}/evidence` |
| a skill | take a test MAYANK writes and marks (below), or record a check done elsewhere | `/v1/growth/probe` (`assisted: false`) |
| a question (end it with `?`, `:ask`, or say it) | MAYANK answers, and shows the records the answer rests on (a routed model call; the page asks once per session) | **new** `POST /v1/mayank/ask` → `ask_routed` |
| a typed question, with *let me think first* on | you answer first and say how sure you are; then MAYANK answers (Amplify Mode, below) | **new** `POST /v1/mayank/ask` with `first`; `POST /v1/mayank/amplify/{id}/mark` |
| an assumption | interrogate it on its own: it becomes the claim under challenge, linked back to it (`interrogates`) | **new** `POST /v1/mayank/hypotheses/{id}/assumptions/{k}/challenge` |
| a project (`:goal <objective>`) | start a run; its agents appear in the execution form | `POST /v1/projects/{pid}/runs` |
| a run | advance one agent turn (a model call; the page asks first) | `POST /v1/projects/{pid}/runs/{rid}/advance` |
| everything | Stop-all, and resume | `/v1/autonomy/halt`, `/resume` |

**Amplify Mode** (*answers* under *more*: *answer me* or *let me think first*, kept in the browser) is for
someone who does not want MAYANK to do their thinking. With it on, a typed question is not answered at once:
1. **Yours first.** The page asks for your own answer and how sure you are (50, 60, 70, 80, 90 or 99%). Nothing
   is sent until you have both, and the records closest to the question are lit meanwhile, with no model: what you
   already hold. *Just tell me* asks as usual instead.
2. **Then MAYANK's.** One routed model call carries your answer, fenced as yours and never as an instruction. It
   asks for three labelled parts: an answer of its own; *on yours*, what in yours is right and what is wrong or
   missing, saying plainly when it is right and inventing no flaw; and one question you can answer to check the
   difference yourself. A reply without the three parts in order is shown whole.
3. **Your verdict.** You mark whether yours held. Kept beside the interaction are how sure you said you were
   (before any answer was seen, and not changeable later) and that verdict, not your answer, which is in the
   interaction like any question. A second verdict replaces the first.

Calibration (`B`) shows your answers before MAYANK's: how many you marked, how often yours held at each level of
sureness, and the Brier score, beside the self-marked checks. A spoken question is answered as before, since a
conversation is not a form. A demonstration asks no model, so it has no Amplify Mode. When the offline stand-in
replies instead of a model, there is nothing to mark yours against, and the page says so.

**Taking an action back.** What can be taken back offers to be: its toast carries an *undo*, and `⌘Z` (`Ctrl+Z`)
takes back the last one, up to ten, in order. An undo is the action's own inverse, offered only where it puts back
exactly what the server held, and it is an ordinary call recorded like any other, so the history keeps both.

| done | taken back by |
|---|---|
| pin, unpin a memory | the other |
| retract a memory (it stops being used, and stays to read) | restore it (a retracted memory also offers *restore*) |
| pause a running run, resume a paused one | the other; only when the click changed it |
| Stop-all | resume |
| rest a belief on another, or stop | the other |
| set or remove a resolve-by date | the date it had, while that date can still be set |
| say how sure you are | the figure you said before, said again; a first statement has none |
| accept a model's proposal, or set one aside | the other |
| add evidence of your own, or link a test run | setting it aside: it stops counting, and the ledger keeps it |

What cannot be taken back says so before it acts, and its button asks for a second click within four seconds, saying
why: denying a task (it never runs), cancelling a task or a run, and setting aside your own or observed evidence (only
a model's proposal can be counted again). Recording an outcome and deleting a belief already ask first, since
calibration scores the outcome as it was recorded.

**Bringing evidence** puts the claim back to the same challenge, together with the person's evidence,
as a new record that `revises` the old one. The change in the model's estimate is then on the
record: the inspector shows it as "34% → 46%", or shows that it didn't move. The challenge mode's
routing, consent, egress checks and audit apply as they do to any other request.

**Answers show what they rest on.** An answer comes back with the IDs of the memory items ALTER sent
with the question (`receipt.sent`). Those points light up, the answer panel lists them, and the new
request record links to each one (`informed`) and to the model that served it (`served_by`).

**Tests MAYANK writes and marks itself.** `mayank-learn.js` has 23 question generators. Each one
computes its own answer, with no model involved, for skills such as:
- eigenvalues, determinants, SVD, PCA;
- Bayes' rule, martingales, gradients, convexity, Fourier periods;
- heaps, dynamic programming, hypothesis tests, difference-in-differences;
- portfolio variance, shrinkage, VaR, put-call parity;
- Lagrangian and Hamiltonian mechanics, entropy.

How it works:
- Difficulty starts from mastery and moves up or down after each answer.
- The rest of the page dims while you answer.
- The working appears only after you answer.
- The result is recorded as an unassisted check, the only kind that moves mastery.

The mastery form lists skills that are due for review on the FSRS schedule. A skill with no generator
falls back to an honest self-check. A test (outside the repository) verified 28,800 generated
questions against independently computed answers.

**Traces.** A task shows what actually ran:
- the command (absolute paths cut to their last part), its exit code and the tail of its output;
- whether it ran sandboxed or on the host;
- for a write, the file, its size and its hash.

A goal shows its verification line, a run shows its event history, and an agent shows its attempts
and their problems.

**Contradictions** are drawn in every form. A memory in conflict pulses amber and says that neither
claim wins until you settle it.

**Voice** uses the browser's Web Speech API, where available (Chrome, Safari). Press `V` or the
small microphone in the input, then say a search or a question. Questions are asked, and spoken
answers are read aloud. `Esc` stops a spoken answer.

**The natural voice** (`voice.py`, optional). With it installed, MAYANK speaks with Kokoro-82M, an open
text-to-speech model (Apache-2.0), run through `kokoro-onnx` (MIT) on ONNX Runtime, on this computer.
- **Install:** `alter voice install`. It installs the `[voice]` extra (`kokoro-onnx==0.4.7`) into ALTER's
  Python if it is missing, and fetches the two model files once (about 120 MB) from the kokoro-onnx
  release, each checked against a pinned SHA-256.
- **Where it lives:** `ALTER_VOICE_DIR`, else `~/.alter/voice`. Check it with `alter voice status`;
  hear it with `alter voice say "…"`.
- **Choosing a voice:** "more" → Voice lists the 28 English voices ("Heart · US, female" and so on). The
  choice is remembered in this browser, and "hear it" plays a short line. A fresh install can take
  the voice in one step: `scripts/install_alter.sh --voice`.
- **How a reply is spoken:**
  - The page asks `GET /v1/mayank/voice` at start. When the voice is installed, each sentence of a reply
    is made by `POST /v1/mayank/voice` (16-bit WAV) and played through Web Audio while the next is made.
  - The body hears the real audio: an `AnalyserNode` gives the loudness, the speaking state lasts while
    sound plays, and each rise in loudness sends a wave down from the head and lights the next record
    the answer drew on.
  - Barge-in stops the sound at once and drops sentences still being made.
- **Fallback:** if the voice is missing or fails, the browser's voice speaks, chosen as before:
  Premium, then Enhanced or natural, then the less robotic compact voices, never a novelty voice.
- **What is spoken:** never a stand-in answer. The offline mock's reply is replaced by one honest line.
  Markup, note markers, record ids and links are stripped, on the page and again on the server.
- **espeak-ng:** text becomes sounds through espeak-ng (GPL-3.0), loaded at run time from
  `espeakng-loader`. It keeps its data path in a buffer of about 160 bytes, so its data is copied once
  into the voice folder when the installed path is longer.
- **Measured** on an Apple M5: about 7.5 times faster than real time. A sentence comes back in about
  0.6 s with the model loading, and the model loads in about 0.3 s.

**Your history as a time-lapse (`Z`).** Press play and the field rebuilds itself record by record,
from your oldest note to now:
- each record appears at its own moment, and lights as it appears;
- audit events scroll by on their dates;
- a superseded memory dims at the moment it was replaced, and a contradiction shows from when it was
  found;
- in the mastery form, each skill stands as high as it was then, replayed from unassisted attempts
  only.

The slider moves through records rather than empty months: time is warped by where things happened,
and the bar shows the real date and a count. You can scrub, pause, and play at 1×, 4× or 16×.

**Talk (`K`).** A spoken conversation, started only by you (a click on the orb, or `K`):
- you speak, MAYANK answers aloud, and it listens again;
- while it speaks, the records it was given light up one by one, and the answer scrolls as a caption;
- "stop talking", `K` or `Esc` ends it (`Esc` also ends one spoken search, `V`).

**The voice's five states.** The voice is always in one of five states, and the dock names it. Each
state is read from something actually happening, never from a timer:

| state | when | the orb |
|---|---|---|
| listening | a recognizer is running (talk, or one spoken search) | solid copper, the microphone; its rings follow your voice |
| thinking | a spoken question is with ALTER (the request is in flight) | dim, three dots, an arc turning around it |
| speaking | a reply is playing (an utterance from its start to its end, or the natural voice's audio) | solid copper, a speaker; its rings follow MAYANK's own voice: the natural voice's measured loudness, or each word boundary the browser's voice reports |
| stopped | the voice has just ended: shown for 2.6 s | grey outline, the microphone crossed out: "Stopped · Microphone off" |
| off | none of these | the breathing invitation: "Talk to MAYANK" |

"Microphone off" is said only once the microphone really is closed: a conversation closes it before
the dock shows "stopped", and if it is still closing the dock says so. Each change is also announced
once, in a polite live region, for anyone not looking at the dock ("Stopped. The microphone is off.").
Under `prefers-reduced-motion` the thinking arc is drawn still, dashed.

The first time, a notice says what leaves the computer (below), and you confirm the microphone.
Each answer is a routed model call, and the page asks once per session. It uses the browser's Web
Speech API.

**The body listens.** When talk (or `V`) is listening, the page reads the microphone's level with
`getUserMedia` and a Web Audio `AnalyserNode`: the root-mean-square of the live signal, mapped from
-55 to -15 dBFS onto 0 to 1, with a quick attack and a slow release. That level is a signal in
`cognitiveSignals` (`level`, or `null` when the microphone is not open), and nothing animates
attention without it. While MAYANK is in the listening state with a live level, its attention follows
the level and its head leans in a little, in proportion. The orb's ring follows it too. If the
browser will not give the page the microphone, the recognizer's own listening state still puts the
body in the listening mode at its fixed attention, and the level is simply absent. Under
`prefers-reduced-motion` the lean and the pulsing invitation stop; the ring is drawn still.

**Barge-in.** While MAYANK speaks, a second recognizer stays armed. When the person starts to speak
(the recognizer's `speechstart`, or a result), and the microphone level is above 0.3 where we have
one, the page cancels `speechSynthesis`, ends the speaking state and its waves in the same call, and
keeps listening: the words said over MAYANK become the next question. The level check is there so
that MAYANK's own voice coming back through the speakers is not taken for the person. Without
headphones that can still happen, and the help panel says so.

**Privacy: what leaves the machine during voice use.**
- *Audio.* Recognition is the browser's, and the page cannot see where it happens. The Web Speech
  specification says that with `processLocally` false (the default) "user speech data might be sent to
  a remote server for processing"; MDN says that depending on the browser the audio "might be sent to a
  server-based recognition service" or "processed on the user's device". In Chrome, recognition is done
  by Google's servers by default (this is the longstanding behaviour, and the page says so in the notice in
  Chrome; it is not something we could check against a Google document from here). Elsewhere the
  notice says only that the browser may use its own speech service or process audio on the device. The
  page never sets `processLocally`.
- *The microphone stream.* The page's own stream (for the level) goes only to an `AnalyserNode`. It is
  not recorded, not played back and not sent anywhere. Its tracks are stopped when talk or voice
  search ends and when the page is hidden.
- *Text.* The words recognised, and the records ALTER selects for them, go to the model through
  ALTER's routing, after the one-time-per-session confirmation. Consent, egress checks and the audit
  apply as for a typed question.
- *Spoken replies.* With the natural voice installed, replies are spoken on this computer: the text
  goes only from the page to ALTER's own server and back as audio, and the notice says so. Without it,
  the page uses the browser's voice. If the browser reports that voice as not local
  (`SpeechSynthesisVoice.localService` false), the notice adds that the reply text goes to that voice's
  provider.
- *Indicators.* While the microphone stream or a recognizer is live, "Microphone on" is shown above
  the orb, the orb is filled, and its caption says what it is doing. The spec asks browsers for their
  own indicator as well; the browser's tab indicator is separate from this one.
- *The static snapshot* cannot ask a model or talk, so it offers typing only.

**A private demonstration.** To show MAYANK to someone without your own records on screen, choose
"private demonstration" under *more*, or open `/mayank?private=1`. The page then runs on made-up records shipped
with ALTER, exactly as the public demonstration does, and asks your ALTER for nothing (it does not even keep your
token while it runs). A green banner says so; its "end" brings your own records back. The snapshot is rebuilt with
`scripts/mayank_static.py --private-demo`, which refuses any record that is not demonstration data, and any data
that names this machine.

**Camera hands (`C`).** Real hand tracking from the computer's camera, using Google's MediaPipe
HandLandmarker in the browser:
- The video is processed on the machine and never uploaded or recorded. The page asks before it turns
  the camera on.
- The tracker, about 17 MB at a pinned version, comes from jsdelivr and Google the first time.
- MediaPipe's 21 landmarks per hand are the same layout as MAYANK's hand model.

Gestures:
- point at a record, then pinch to take it out; move to pull it, and open your hand to leave it;
- close a hand, or pinch empty space, to hold the field: move to turn it (in a diagram, to move it
  like a map; in the body, to turn it and travel along it), push or pull to zoom, open to let go;
- with two hands closed or pinched, the field is held between them: apart to move in, together to step
  back, turn to rotate, move both to pan;
- swipe an open hand to change form, and hold both palms open to put everything back;
- where records crowd too close to point at one, rest a pointing finger on them: they open out like a
  lens (a fisheye around the finger, about 16 px apart at its centre). Point at one and pinch to take it.
  Open your hand or move away, and they go back where they were;
- `U` undoes the last move made by hand.

How it behaves:
- A hold is measured from where it began, not frame by frame. A resting hand moves nothing, moving back
  brings the field back, and a pan moves what was under the hand exactly as far as the hand moves on
  the screen.
- Which hand is which goes by where each hand was heading and what it was doing, not by the tracker's
  left/right label, which it sometimes swaps.
- A hand out of view for under half a second keeps its hold and picks up again from where things are.
  Handing a hold from one hand to two, or back, never jumps.
- With camera hands on, nothing moves unless a hand moves it (there is no idle turn), and the mouse
  takes over at once.
- Three profiles (precision, natural, cinematic) set how far the field moves for a hand's move.
- Head view is opt-in: the same camera finds where your eyes are, and the view moves with your head,
  as if the screen were a window.
- "Record hands" saves what the tracker saw (positions only, no video) so it can be replayed exactly.

`scripts/mayank_gauntlet.mjs` runs the spatial brief's tests that need no person on the real hand
engine, fed synthetic hands with the tracker's jitter. With `--recording file.json` it replays a
recording through the engine. With `--page` and playwright-core it also runs the in-page tests on a
static build. It reports the median, p95 and p99 for each test, and every target it misses. At this
writing it misses one: the latency from a hand's move to the camera, 100 ms to 63% of a step and 200 ms
to 90%. The target is 50 ms motion to photon, before the camera, tracker and display add theirs.

**Two models debate (`:debate <claim>`).** Two models take opposite sides of a claim, citing your
records. The server picks them: Sonnet argues for, Opus against and Haiku judges, through the Claude CLI
if it is installed, else the Anthropic API if a key is set, and only if you allow Anthropic. Otherwise
ALTER's routing chooses each turn's model, which may be one model playing every part; each turn shows
which model served it either way.
- They alternate for four turns, each answering the other's strongest point and ending with its
  honest estimate.
- A third model judges which arguments the evidence supports.
- The debate appears as a peak on the hypotheses landscape, with its arguments on either side and the
  records each side was sent.
- That is five routed model calls, and the page asks first.
- Routes: `POST /v1/mayank/debates`, `…/{id}/turn`, `…/{id}/judge`.

**An ambition, on autopilot (`:do <ambition>`).** Starts a run whose default plan is three agents
(builder, then interface, then verifier) and advances it turn after turn. Meters show model steps,
tool calls and attempts against the run's limits, the cost so far, and each agent's status. It stops:
- at every approval: the waiting tasks pulse cyan, and approving or denying one goes through the run;
- at the run's budget, or when the run is blocked, paused, interrupted or finished, with the reason;
- whenever you press stop.

Each turn is a model call.

**Hands and a headset, simulated.** These show how MAYANK would be operated by gesture and in a
headset. No camera or headset is read, and the page says so on screen the whole time.
- **Simulated hands (`G`).** `mayank-xr.js` has a kinematic hand model with 21 joints, the layout
  hand-tracking APIs use, and poses for point, pinch, open and fist. The right hand follows
  the cursor, points when it is over a record and pinches on click.
- **Gesture tour (`H`).** A scripted pair of hands performs each gesture: point, pinch to select,
  pinch and pull a record out, open the hand to leave it there, move two hands apart to move into the
  structure, swipe to the next form, close a hand and move it to turn the field and push to zoom, and
  put palms down to put everything back.

  The gestures are not animations of results. They call the same select, pull-out, expand, form and
  put-back actions as the mouse.
- **Headset preview (`X`).** The scene is drawn once per eye, side by side, with lens vignettes. You
  stand life-size in front of the figure, with both hands visible.
  - A record is picked by the ray from your eye through where the fingertip points, and pinching
    selects it. The ray is aimed from the pointing pose, so the curling finger of a pinch doesn't
    move it.
  - Drag while pinching to pull the record toward you; shift + move or the arrow keys look around.
  - `M` switches between a wireframe room, which stands in for camera passthrough in mixed reality,
    and a void (virtual reality).

**Live updates.** `GET /v1/mayank/events?after=SEQ&run_after=SEQ&wait=20` long-polls two sources:
- the audit chain;
- the specialist runs' own event log. Runs do not write to the audit chain, and only their run and
  project IDs are read.

Each event names the records it touched, and those records light up. An event that changes records
triggers a field refresh: existing points move from where they are, and new records emerge from
the head.

## Beliefs

Any hypothesis, assumption, claim or debate can hold your belief: how sure you are of it. The arithmetic,
its assumptions and what is not implemented are in [BELIEFS.md](BELIEFS.md); this is what the page does.

- **On the hypotheses form, a peak's height is your effective probability** where you hold a belief,
  otherwise the model's estimate (labelled as one). A claim or an assumption becomes a peak once you say how
  sure you are of it. Each hill's contours belong to its peak, so they dim and light with it. Labels say
  "yours 47%" or "est. 34%".
- **The inspector's belief panel** has:
  - a confidence slider labelled "assuming what it rests on holds", and, once it rests on something, a second one
    for how likely it is even if what it rests on fails (its other support; 0 means it needs all of it);
  - the arithmetic, plainly: prior → ×BF … → own; × each assumption (+ other support × the rest) → effective;
  - a history sparkline, with the latest causes in words;
  - the evidence ledger, each item badged `stated`, `observed` (a test run ALTER executed) or
    `proposed · <model>`, with accept (at a strength you pick) or reject for proposals;
  - forms to add your own evidence (with how far you trust its source: sound, some doubt, shaky) and to link a test run;
  - what it rests on (add, remove) and what rests on it; a link that would loop is not offered;
  - a "Resolve by" date (set, clear; today to five years ahead) once you have said how sure you are, and
    a copper-ruled "Due" note on a belief whose date has come (see Resolve-by dates in
    [BELIEFS.md](BELIEFS.md)); a due peak's label, when one is shown (selected, hovered or highlighted), also says "due";
  - it held, it failed (and, for a hypothesis, it was inconclusive), and delete.
- **The HUD** shows "N beliefs due to resolve" under the counts when any are due, and nothing otherwise.
  A click selects the one with the oldest date; click again for the next. It does not move or pulse.
- **Propagation.** A change sends a pulse along each `rests_on` link to the beliefs resting on it, in the
  server's topological order, one step per depth. When it arrives, that peak rises or sinks to its new
  height and its label shows the change ("18.2% → 7.2%"). The pulse is warm when the number rose and rose
  when it fell, and only runs where a number changed. It is the only animation beliefs add, and under
  `prefers-reduced-motion` there is none: the peaks are simply where they now belong.
- **Debates** started from a belief's record (`two models debate it`) are about that record; each turn
  arrives on your belief as a proposal.
- **Calibration (`B`, or `:calibration`):** your first stated confidence and your effective probability
  at resolution against what happened (Brier for each, and whether updating helped), a reliability
  diagram from 10 resolved beliefs with a table of the same numbers, your self-marked checks (how sure
  against how often right, per skill and per level), and the challenger's calibration beside yours.
  Small numbers say so.
- **Replay how it came to be** (a belief's panel, once it has changed more than once): its history, step by step,
  from the first statement to now. Each step is what the belief was after a change, when, and what made it change,
  as the server recorded it then; a change that came from beliefs it rests on names them, one click from the field.
  The step is ringed on the belief's line, survives the panel being drawn again, and plays on its own (or a step a
  press under reduced motion).
- **What you can show you learned** opens the calibration panel: the product review's three measures, each read from
  what ALTER records. *Explained it yourself*: your unassisted checks, and how many were right (an assisted one never
  counts). *Mistakes you found yourself*: your answers before MAYANK's that you marked as not holding. *Kept it*: a check
  at a skill a week or more after you first got it right, and how often it was still right. A belief the evidence moved
  toward what happened is updating, shown in the panel's own tiles, not counted as a mistake found.
- **Self-marked checks** ask how sure you are (50 to 99%) before you check an answer; it is recorded
  beside the attempt, and mastery moves exactly as before.

### Show the rule

Two formulas move every number. Nothing else does: no hidden weights, no model call.

**Evidence on a belief** is Bayes' rule in odds. Each item multiplies the odds by its factor: slight 1.5,
moderate 3, strong 10 (divided, not multiplied, when it contradicts). These are the usual Bayes-factor
thresholds (Jeffreys; Lee and Wagenmakers: 3 to 10 moderate, 10 to 30 strong). A source you only partly trust
counts as the factor to the power r, your reliability for it (1 by default):

    odds(own) = odds(stated) × Π BF^(±r)        own = odds ÷ (1 + odds)

The demo's assumption: Sam said 60% (odds 1.5) and added slight support (× 1.5), giving odds 2.25, which is 69.2%.
A strong contradiction divides by 10, giving odds 0.225, which is **18.4%**. The same fact at other strengths:
moderate gives 42.9%, and slight gives 60.0%. A strong one from a shaky source (r = 0.4, so it counts as 10^0.4 ≈ 2.5)
gives 47.3%.

**What rests on a belief** is total probability over whether everything it rests on holds. H is the product of
those beliefs' probabilities, own is how sure you are assuming they hold, and *otherwise* is how likely the claim is
even if one of them fails (its other support, 0 unless you say so, and never above own):

    P(claim) = own × H + otherwise × (1 − H)

With otherwise = 0, P(claim) = own × H. A change in one assumption then scales the claim, and everything
resting on it, by the same ratio. In the demo that ratio is 18.4 ÷ 69.2 = 0.265, and fourteen of the fifteen
beliefs resting on the assumption move by exactly that factor. That is the rule applied to how the demo is built:
each step was stated "given the one beneath it", with no other support, so each one needs the assumption. A belief
with other support moves less. The ambulance-calls claim keeps 30% even if the cooling hypothesis it rests on fails
(shade cuts people's exposure whatever it does to a block's temperature), so the same fact takes it only from 35.5%
to 31.4% (× 0.887). Two necessary assumptions still give the same ratio, because a claim that needs both falls with
either. Only other support breaks the ratio. Set it in the belief panel ("And if what it rests on fails?"), or with
`POST …/{id}/otherwise {p}`.

Every belief control is a button, select or input reachable with Tab, with a visible focus ring and an
accessible name. The demo seeder (`scripts/mayank_demo.py`) makes beliefs with every provenance, two
chains of assumptions, eleven resolved beliefs and a dozen self-marked checks with confidences, all
marked `[demo]`.

## How it is built, and why

- **WebGL2, with no dependencies and no build step.** There are three ES modules and one HTML file
  in `src/pcim/dashboard/`, shipped in the wheel by the existing `dashboard/*` package data. Neither
  Three.js nor React Three Fiber is used:
  - the package serves static files from Python, and has no Node toolchain to bundle them;
  - a CDN would break the offline, local-first rule, and would tell a third party when the page is
    opened.

  The scene is points, lines and one background quad, which takes about 400 lines of renderer code.
- **The GPU does the morphing.** Every particle has a `from` position, a `to` position and its own
  delay. A change of form is a uniform going from 0 to 1, with turbulence in transit and a slight
  drift at rest. The CPU mirrors the easing exactly, so picking and labels track the points.
- **WebGPU is not used.** WebGL2 already holds the frame-rate cap at 160,000 points, and works in more
  browsers.
- **Long polling, not a WebSocket.** Traffic from server to page is one-way, and actions are ordinary
  REST calls. Long polling also needs no new server dependency.

**Measured** (Chrome, headless, through ANGLE on Metal with an Apple M5): 60 fps, the browser's frame
cap, in every form at 42,000, 120,000 and 160,000 points, with about 0.1 ms of CPU per frame. GPU time
was not measured separately.

Building the field from a real store with 172 records took 3.8 s with the MiniLM embedder (this
includes loading the model), and 0.01 s once the embeddings were cached. With demonstration data and
the hashing embedder it takes 49 ms.

## The body: an organism, not a scan

The human form is built from layers and moves through anatomical weights, not through a global scale.
Everything below is a visual metaphor for a computational state. Nothing in it suggests feeling, and
nothing in it is an event unless a real signal sets it.

**Layers** (`sampleBody` in `mayank-forms.js`, 42,000 points; each keeps its region: head, torso, arms, legs):

| Layer | Share | What it is | Colour |
|---|---|---|---|
| membrane | 62% | the surface, up to 11 mm under it; denser on silhouette contours (acceptance rises where the SDF normal turns away from the view direction), denser in the head, hands and feet; creases (inner thigh, armpit) are thinned | one continuous palette tint, rim-lit from the normal, platinum where the surface turns from the eye, dimmer on the far side |
| neural | 13% | a spine, intercostal arcs, trunks into each limb, side branches, twigs, and fine fibres into every finger and toe; each point stores its distance along the tree from the sacrum | restrained cyan |
| brain | 10% | three folded cortex shells with a longitudinal groove, thalamus, corpus callosum, a ridged cerebellum, brainstem; each point stores its depth, cortex to core | warm, brighter toward the core |
| field | 7% | a sparse volume inside the body | faint tint |
| atmosphere | 8% | points drawn out along the surface normal, thinning with distance | faint violet |

The figure is gender-neutral, in a slight contrapposto (weight on one leg, that hip higher, the shoulders
tilting the other way, soft elbows). It has a cranium with a brow ridge, nose ridge and cheekbones shown
by density alone (no eyes, no skin, no armour), a neck with trapezius slope, clavicles, a rounded rib
cage tapering to a waist, a distinct abdomen, deltoids, a pelvis, tapered thighs and calves, feet, and
hands with a palm and five gently curled fingers each. The membrane takes one tint from the selected
palette; only records carry a kind's own colour. Contradictions are amber.

Per-point vertex attributes (beyond position, size, colour and record reference): the surface normal,
a layer id, the fibre distance (or brain depth), the head and hand weights, and the chest, abdomen,
shoulder and neck weights. Records carry no stored weights; the vertex shader derives the same weights
from their position, so a record moves with the tissue around it.

**Respiration** (`Embody` in `mayank-gl.js`; the oscillator runs on the CPU, the shader gets the curve,
its velocity, an abdomen curve lagged by 6% of a cycle, and a slowly settling glow). The curve is
asymmetric: inhale about 40% of the cycle (38 to 42%, drawn per cycle), exhale about 60% with a short
rest. The period is drawn afresh each cycle between 4 and 7 s, with a few percent of jitter inside the
cycle, and is scaled by the state's breath rate. On inhale the rib cage widens and deepens, chest-weighted,
with a lift; the shoulders rise; the abdomen moves forward a beat later; the atmosphere draws inward;
the chest and the brain core brighten and a soft pulse runs up the neural tree by fibre distance; on
exhale all of it reverses and the light settles over about 1.3 s. Independently of the breath: head and
neck micro-movements, a weight shift every 10 to 14 s, and a tiny finger curl, each on its own clock.
Breathing fades out within about a fifth of a morph away from the human form and back in as the particles
return, so it never pops; a rebuild that stays human keeps it at full weight.

**Awakening.** On first load the structure and the records gather from the atmosphere around the body
over about 2.6 s while the light rises from darkness, then the first breath begins. With
`prefers-reduced-motion` it is a fade of about 0.7 s with no particle motion.

**What drives each state** (`cognitiveState` in `mayank-gl.js`, fed by `cognitiveSignals` in
`mayank-app.js`; a state with no real signal is not shown):

| State | Real signal | Effect |
|---|---|---|
| speaking | a `SpeechSynthesisUtterance` is playing (`onstart` to `onend`/`onerror`); each `onboundary` the engine reports | a luminous wave runs down from the head and upper torso per word; cancel or interrupt clears it at once |
| listening | the recognizer is running (the mic button, or talk mode's recognizer) | stiller, slower breath, attention up |
| reasoning | a POST to the server is in flight: an ask, talk waiting for its answer, a debate turn or judge | faster breath, localized flicker in the brain |
| executing | a live audit event arrived in the last few seconds (the snapshot's replay counts, and says it is a replay) | cyan intensifies along the records the event names, and a pulse runs out the tree from the spine |
| disagreement | a debate is running (`startDebate`); each real turn lights the record under debate and what supports or contradicts it, the contradicting ones amber | calm; no theatre |
| learning | a refresh brought records that were not there before | they enter from the atmosphere and settle into their region |
| uncertainty | the selected record has a probability (`peakP`) | its structure loosens in proportion to closeness to 50% |
| attention | a record is selected | the head and upper torso turn a little toward it |
| idle | none of the above | slow, expansive breathing (a slightly longer period and a deeper breath) |

Not shown because no real signal exists for it: any state of the model's "confidence" while it is
answering, any sense of effort or load, and anything while the page is not in the human form (the
body only changes through the signals above when it is visible; the records and the amber flags still do).

For automated tests and screenshots, `window.__mayank` can set these signal variables, send a wave or
hold the breath at a phase (`simulate`, `waves`, `holdBreath`). That changes only the page in the tab
where it is called: no record, no other viewer and nothing on the server.

**Reduced motion.** Breathing stays at about a third of its amplitude, secondary motion is cut to a
third, pulses and waves do not travel (a static glow on the head and chest, or on the neural layer),
there is no camera drift and no attention turn, and the awakening is a fade.

**Light.** A deep obsidian background with a warm bloom, a faint violet haze and a floor glow;
membrane in copper to platinum, cyan nerves and violet atmosphere as accents, records the brightest
points, each with a soft halo (a cheap sprite halo; no blur pass).

**Measured** on this machine (Chrome through ANGLE on Metal, Apple M5, the page's own fps readout,
42,000 structure points and 220 records): 60 fps in the idle human form, 59 to 60 during a morph
between human and constellation, and 60 fps averaged across the first 2.8 s of the awakening (the
worst single frame was 17 ms in the final run). Loading builds the body in about 0.6 s.

## Not built yet

These parts of the brief are not implemented. Nothing on the page pretends otherwise.

- **A real headset.** The headset view is a simulation. A real WebXR session is not built; the renderer
  already draws per eye, which a session would reuse.
- **Camera hands with a real hand in front of a camera.** The gesture logic was tested with synthetic
  landmark frames, and its figures come from them. The full pipeline (camera, tracker download,
  tracking) was tested with Chrome's fake camera, which shows no hands. How well it tracks a real hand
  has to be judged on a real camera, and measured on recordings with the gauntlet's `--recording`.
- **Voice and talk on real hardware.** Both were tested with a stand-in speech recognizer and
  synthesizer, because a headless browser has no microphone. The microphone level was tested with
  Chrome's fake audio device (a real `getUserMedia` stream and `AnalyserNode`). Barge-in was tested
  by firing the recognizer's events at the real handlers. Not tested live: the real recognizer's
  `speechstart` timing, and whether a laptop's own speaker output trips the barge-in despite echo
  cancellation. Recognition itself is the browser's.
- **Questions for arbitrary skills.** Tests cover the 23 generators. MAYANK does not ask a model to
  write questions for other skills.
- **Plans run only from the terminal.** Plans are drawn, but compiling or running an intent-compiler
  plan still happens in the terminal (`ci plan`, `alter`). Runs, by contrast, can be started and
  advanced from the page.
- **Agent internals.** The page shows what the records and the audit chain say. It doesn't show, and
  doesn't claim to show, a model's internal reasoning.

## Tests

- `tests/test_mayank.py` covers:
  - each source and its relations;
  - statuses and measurements coming from the records;
  - an unreadable source being reported while the rest still draws;
  - demonstration flags;
  - search;
  - field caching keyed to the audit chain;
  - the long-poll feed;
  - authentication on the routes and the shipped assets;
  - the hypothesis routes, with the model call mocked;
  - the demo seeder refusing a home it didn't make;
  - asking, with the records sent;
  - interrogating an assumption;
  - traces without absolute paths;
  - contradictions and review schedules;
  - a new run reaching the field and the live feed.
- `tests/test_beliefs.py` covers the reference vectors (directly and through the API), Bayes updates
  with stated and observed evidence, proposals that count only once accepted, transitive propagation in
  topological order, refused loops, resolution (and the challenge or claim it settles), calibration
  below and from 10, self-check confidence beside unchanged mastery, export, delete, sealing, and the
  field's links.
- A beliefs browser pass (Playwright driving Chrome, outside the repository) checked 42 things on a
  fresh demo home: peak heights, the panel, a keyboard-driven change propagating in order with its
  pulses and moving peaks, accepting and rejecting proposals, evidence, rests on, resolve, delete, the
  calibration view, self-check confidence, Tab reach, visible focus and names, reduced motion, and the
  static snapshot staying read-only.
- An end-to-end browser pass (Playwright driving Chrome, outside the repository) checked 18
  interactions:
  - clicking to inspect;
  - semantic search, and Enter flying to the top result;
  - pulling a point out and putting it back;
  - approving a waiting task: it ran, its event arrived live, and its point lit up;
  - recording a hypothesis outcome;
  - an unassisted check moving mastery from 0.28 to 0.70;
  - switching forms from the keyboard;
  - no page errors.
- A second browser pass checked 16 more:
  - a question offered as "Ask MAYANK", answered with the model that served it and the 24 records
    it drew on, which lit up;
  - a test question written, a right answer marked right with its working and recorded, and a wrong
    answer marked wrong;
  - a test run's trace;
  - interrogating an assumption;
  - `:goal` starting a run whose agents appear;
  - a spoken question asked, answered and read aloud;
  - no page errors.
- A third browser pass checked the simulated hands and headset, with 14 checks:
  - the hand appears and says no camera is used;
  - pointing and pinching selects a record;
  - the tour runs all eight gestures, and its pinch, pull, spread and swipe do the real actions;
  - palms down puts everything back;
  - the headset view draws both hands in two eyes, and its ray picks a record;
  - a pinch selects that record, and the aim holds during the pinch;
  - `M` switches the room;
  - it holds 60 fps;
  - `Esc` exits;
  - no page errors.
