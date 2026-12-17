# MAYANK in the terminal (`mayank`)

Type `mayank` in a terminal. The cognitive core sits at the top, the conversation below it, and the composer at the
bottom. The composer is usable at once (0.09 s in a pseudo-terminal test); the kernel wakes behind it.

| | |
|---|---|
| `mayank` | the full-screen MAYANK |
| `mayank --lite` | the same, with no motion (or `MAYANK_REDUCED_MOTION=1`) |
| `mayank --plain` | the classic line session, for goals and approvals (or `MAYANK_UI=plain`); a dumb terminal or a pipe gets it too |
| `mayank cockpit` | the graphical view: the website's own particle universe, opened on the same runs |

Inside: **Enter** asks · **↑ ↓** recall earlier questions · **PgUp PgDn** scroll · **Ctrl-C** stops a running question
(twice when idle, leaves) · **Ctrl-D** leaves. `/why` shows the last answer's receipt, `/lite` toggles motion,
`/cockpit` opens the graphical view, `/plain` switches to the classic session, `/help` lists all of this.

## One look: the website's

`src/pcim/tui/design.py` takes its colours from the site's own code, not from a description of it:

- **From the site's CSS variables (`src/pcim/dashboard/mayank.html`):** a warm obsidian ground (`#050403`), warm ink
  (`#efe8db`) at three strengths, copper `#d6935f`, cyan `#86c9cf`, and `#ec8a74` for failure.
- **From the particle shader's constants (`mayank-gl.js`):** platinum for the brightest points, violet as a faint
  accent, amber for disagreement.
- **The wordmark:** spaced wide, as the site sets it (0.56em).

Copper is the main light, as in the shader. Cyan and violet are accents. There is no green.

## The core moves only when the run does

The kernel announces what it does on its event bus (`kernel/core.py` `Bus`). `src/pcim/tui/protocol.py` turns each
event into the core's state. That is the only way the state changes. Time animates a state; it never changes one. The
single exception is that a finished run settles back to rest.

| phase | started by | drawn as |
|---|---|---|
| idle | nothing running | slow orbits |
| intent | `run.start` | the points draw in to the centre |
| memory | `memory.used` with items | one cluster per item; brightness is its measured relevance, and it fades with age (the kernel's half-life: relevance halves every 30 days) |
| orchestrate | `model.start` | one branch per model being asked, each in its own colour |
| verify | `answer.ready` | a pathway to the claim: a moving pulse while the check is actually running |
| verified, grounded, checked, tested | `verify.result` (evidence) | one solid bright line to a filled node ● |
| two models agree | `verify.result` "corroborated" | two thin lines meeting at a half-filled node ◐: agreement, not evidence |
| contradict | `verify.result` "disputed" | the field splits in two, in amber, toward two claims ◆ ◆; it stays shown as the run ends |
| execute | `code.run`, `part.done` | points flow outward |
| complete | `run.done` | everything eases back to rest |

Four events were added to the kernel for this (`kernel/runtime.py`). Each is emitted where the run already does the
thing:

- `model.start`: a real model call begins. A cached or shared answer never sends it.
- `memory.used`: the items the Context agent retrieved, with their relevance and age.
- `answer.ready`: the answer the moment it exists, before it is checked. The second model is asked only after it.
- `verify.result`: how the answer was checked (`verification_summary`). It keeps two models agreeing apart from
  independent evidence.

## Answers as objects

`src/pcim/tui/objects.py` draws each part of an answer in its own form:

- **headings:** copper;
- **lists:** a copper mark and a hanging indent;
- **code:** on its own panel, never wrapped;
- **tables:** aligned, with a ruled header;
- **quotations:** a bar on the left;
- **bold and inline code:** as type, never as asterisks.

Under each answer sits its verdict, in words as well as colour ("✓ verified · computed here and checked a second way",
"≈ two models agree · agreement, not evidence", "⚠ two models disagree", with the other model's answer). Then comes its
receipt: memory used, models asked, time, cost. `/why` shows every check and how it was made.

## The cockpit

`mayank cockpit` starts ALTER's local server if it is not running and opens the dashboard signed in, on the agents
view. The dashboard is the code the website is built from (`src/pcim/dashboard/`: the same particle engine, hand
gestures and forms). It reads the same `kernel.db` the terminal writes. So a question asked in the terminal appears
there as it runs: agents lighting as they start, the answer before its check, then evidence or agreement, each drawn
apart.

## Speed

`scripts/bench_tui.py`, no model:
- a full frame draws in about 1 ms at every size from 80×24 to 320×90;
- the 900-point core alone draws in 0.8–1.1 ms in any phase;
- at 24 frames a second that is about 2–3% of one CPU core.

Drawing runs on the main thread; the kernel runs on its own, so drawing never waits on a model. A computer that takes
over 25 ms a frame gets half the points. When nothing is happening, the screen draws 10 frames a second; with `--lite`,
only when something changes.

## Not done yet, and said so

- **Gestures and voice:** they are not wired to this screen. The cockpit keeps the site's hand gestures; the terminal
  is keyboard-first.
- **The cockpit's own particle body:** it does not yet reorganise around a run's evidence. Its agents view does follow
  the run, event by event.
- **The memory universe:** it cannot be explored from the terminal yet. The memory phase shows what a question drew
  on; searching and expanding clusters is the cockpit's.
- **Context from earlier questions:** each question is its own kernel run. The classic session (`--plain`) keeps
  ALTER's conversation, goals and approvals.
