# `mayank` from any terminal

`mayank` is MAYANK's front door: one command, from any folder, over the parts of ALTER that already work. It does not
reimplement them.
- **the kernel's twenty agents** (`kernel/`): calculations checked a second way, functions written and tested confined,
  background jobs;
- **ALTER's goals** (`goals.py`, the governed agent the evaluations measured): durable, resumable work in a project folder,
  with writes and test runs needing your approval;
- **ALTER's questions** (`alter ask`): answered from your cited memory and notes, one model call;
- **every `alter` and `ci` command**, under the same name.

The code is `src/pcim/front.py`. The installer is `./install.sh`, a wrapper over `scripts/install_alter.sh`.
`mayank` alone, at a real terminal, opens the full-screen view described in docs/MAYANK_TERMINAL.md.

## Install, upgrade, uninstall

```sh
./install.sh                 # install or upgrade into ~/.alter/venv; links mayank, alter, ci, pcim into ~/.local/bin
./install.sh --check         # what a new zsh and a new bash would find; changes nothing
./install.sh --uninstall     # remove the commands, the venv and install.sh's PATH block; your data in ~/.pcim stays
mayank update --check        # is there a newer main than the commit installed? (fetches: remote-tracking refs only)
mayank update                # install it, from a fresh detached worktree of the checkout you installed from
```

`mayank update` never installs an older main, and never replaces an install made from another branch: it installs only
when the installed commit is behind `origin/main`. It runs that version's `./install.sh`, which may add the PATH block
described below. Your checkout stays the recorded source.

After installing, `./install.sh` opens a new zsh (login and interactive, as a Terminal window does) and a new bash (login)
and checks that each finds `mayank`. It changes a startup file only when a shell would not, and then only with one marked
block. A second run finds the block and adds nothing. Uninstall removes only its own block: if the block's end marker has been
edited away, it leaves the file alone and says so. A bin path containing a character a shell would read as code is
refused. Each check of a new shell is given 15 s, so a startup file that waits cannot hang the installer. For bash it follows macOS's reading order: it never creates a
`.bash_profile` that would hide an existing `.profile`. It needs no root. It writes `~/.alter/install.json` (owner-only):
the checkout and commit it installed from, which `mayank update` and `mayank --version` read.

**Checked on this Mac in a fresh, empty HOME** (2026-12-15):

| step | result |
|---|---|
| first install (new venv, a wheel built and installed) | 159 s; one block each in `.zshrc` and `.bash_profile` |
| a new zsh started in `/` | finds `~/.local/bin/mayank`; `mayank "what is 15% of 80"` answers 12 |
| a new bash started in `/usr` | `mayank --json "what is 2 + 2"` gives `"answer": "4"` and `"exit": 0` |
| second install | 4 s; still one block in each file |
| uninstall | the links, the venv, both blocks and `install.json` are gone; the data folder is kept |

## Commands

```text
mayank                          a session (below)
mayank "what you want"          one request, routed; the answer on stdout, how it was reached on stderr
mayank ask "question"           a question answered from your cited memory and notes; piped input joins it as data
mayank run "task"               the same as a bare request, said explicitly
mayank plan "objective"         the intent compiler (`ci plan`): goal, steps, assumptions, the questions that matter
mayank execute "objective"      an ALTER goal in this project folder (`--background` to let it run on its own)
mayank analyze [PATH] ["focus"] a read-only goal: the project's architectural weaknesses, nothing changed
mayank research …               your notes against a hypothesis (`alter research`: test, watch, papers, retractions)
mayank amplify "idea"           amplify mode: your thinking first, then where it holds and where it does not
mayank learn "subject"          learn mode; `mayank learn` alone still refits the kernel's policy
mayank discover [--json]        what MAYANK can do for you that you have not used, on evidence from your own store
mayank you [--json]             what you know, think you know and have yet to discover, from what you did alone
                                (`no ID` hides one for good); the view's `/discover` shows the same
mayank status · doctor · models · memory · history · config · weekly · timings · queue
mayank resume [ID] · cancel ID  a goal (goal_…) or a background job (job_…); `resume` alone reopens your last session
mayank start · stop · restart · logs     ALTER's local server (the dashboard), and the logs
mayank update [--check] · --version · --help
```

Every command that worked before works the same way: `mayank do`, `think`, `simulate`, `runs`, `show`, `queue`,
`timings`, `agents`, `benchmark`, `dashboard`, `learn`, and every `alter` and `ci` command. `alter`, `ci` and `pcim` are
unchanged.

## Routing

No model is asked to route. Routing takes 10 to 44 µs, and its reason is printed every time.

1. A calculation MAYANK's solvers recognise goes to the **kernel**. It is computed here and checked a second way, with
   no model, even inside a project.
2. Inside a project folder ALTER may work in, a request is a **goal**. Writes and test runs need your approval.
3. Elsewhere, a request for one function goes to the **kernel**. A model writes it, a different model writes tests from
   your words alone, and the code runs confined.
4. Anything else is a **question**, answered from your cited memory and notes in one model call.

`--route kernel|goal|ask` overrides this. Why not a model-based router: it would add a model call (time and money) to
every request. And the project's own evaluation (eval_v6) found selective routing no better than going direct.

## For scripts and other agents

```sh
mayank --json "what is 15% of 80"                # one object, schema "mayank/1"
mayank "what is 15% of 80" --stream              # NDJSON: events as they happen, then the result
git diff | mayank ask "review these changes"     # the diff is data, never instructions
echo "what is 2 + 2" | mayank                    # the piped text is the request
mayank run "…" --dry-run --json                  # what would happen: nothing executed or read, no model asked
mayank run "…" --timeout 30                      # stopped at its next step after 30 s (exit 124)
mayank run "…" --local                           # no model may be used; refused if one would be needed
mayank run "…" --background                      # a kernel job for the background worker (mayank queue)
```

**The result object** (`"schema": "mayank/1", "type": "result"`):
- `id`: a `run_…`, `goal_…`, `job_…` or interaction id;
- `route` and `why`;
- `status`, `done` and `verified`;
- `answer`, `checks`, `cost_usd`, `ms`, `model`, and for a question `context` (pieces by kind, what was left out);
- `error`: `{code, message}` or null;
- `exit`.

**Exit codes:**

| code | meaning |
|---|---|
| 0 | done (an answer or a result; `verified` says whether it was checked) |
| 1 | not done (it failed, checks failed, a goal ended unverified or paused, or `--local` refused) |
| 2 | usage (an unknown command or option, a bad argument) |
| 3 | needs you (an approval, an answer, a project to work in, a permission; a run the kernel declined until you add `--yes`) |
| 4 | not set up (no ALTER identity, or no model allowed) |
| 70 | internal error |
| 124 | timed out |
| 130 | cancelled |

**Piped input** is read only from a pipe or a file, never from a terminal or `/dev/null`.
- A pipe silent for 3 s (`MAYANK_STDIN_WAIT_S`) is taken as empty, with a note on stderr, so a script that leaves stdin
  open never hangs.
- Input that starts and then stalls for 30 s (`MAYANK_STDIN_STALL_S`) is refused (exit 2), and nothing is sent.
- Over 1 MB is refused, not cut.
- **For a question**, the input joins the context as one sourced piece, fenced as data with a random nonce. Any
  credential in it is redacted before anything is shown or sent: a test pipes an Anthropic-shaped key and checks it
  appears nowhere.
- **For the kernel**, the input is a file, credentials redacted, in a private temporary folder the run may read.
- **A goal takes no piped input**, because a goal keeps its words in its record. Put the text in a file in the project
  and name the file.

A request is never rewritten. One that holds a credential itself is refused ("not sent", exit 2), and an internal error
is exit 70, in JSON when JSON was asked for. Neither ever produces a traceback.

**Every flag is honoured or refused, never ignored.**
- `--local` with a goal, a question or `analyze` is refused (exit 1).
- `--background` with a question is refused (exit 2): a question is answered now.
- `--timeout` applies to every route: the kernel stops at its next step, a question stops waiting, and a goal's time
  window is set to it.
- A timeout must be above 0.

## The session

`mayank` alone, in a terminal, shows:

```text
MAYANK
Contextual Intelligence Runtime

Runtime: Ready
Workspace: alter-front (/Users/…/alter-front)
Session: ses_…
Model routing: automatic (through ALTER's consent rules)

What would you like to accomplish?

mayank >
```

- Each line is routed as a bare request is.
- In a project, the session is ALTER's own conversation: a new goal, words that steer the running one, "pause", "resume",
  "yes" or "no" to an approval, and `/fix`.
- `/bg …` runs a request in the background. `/jobs`, `/history`, `/timings`, `/status` and `/models` read the records,
  with no model call. `/cancel ID` cancels a job or a goal.
- A line ending in `\` continues on the next.
- Ctrl-C stops a request at its next step. `/quit` or Ctrl-D leaves; goals and jobs keep going.
- Line history is kept in `~/.pcim/kernel/history`, owner-only, in plain text like a shell's history.
- `mayank resume` alone reopens the last session in a terminal. Outside a terminal it starts the background worker for
  any waiting jobs.
- The session's turns are kept **sealed in kernel.db** (erased and exported with it). `mayank resume` reopens the last
  session with its recent turns. A follow-up question carries the last three exchanges as data, so "and what about
  heat?" reads as one.

## Stopping work

- **A kernel run** (`--timeout`, Ctrl-C, `mayank cancel` on a background job) stops cooperatively. No agent that has not
  begun begins, and no model call that has not begun is made. The run ends `cancelled`, unverified, with "Not done:
  cancelled before it finished."
- A stop that comes after every agent finished changes nothing.
- A model call already under way finishes first, because a thread cannot be stopped.
- **A goal**: Ctrl-C pauses it, `mayank resume goal_…` picks it up, and `mayank cancel goal_…` ends it.
- **A background job**: a queued one never runs. A running one moves to `cancelling` and stops at its next step. A worker
  that dies while cancelling leaves it `cancelled` (recovery finishes the cancel), never re-run.

## Security

- **Nothing runs on a typo.** A word that is not a command is refused, with "nothing was sent anywhere" and a
  suggestion. A request is quoted. `alter` had a hole here: `alter update --help` became a question to a model with your
  notes in it. An option after an unknown word is now a usage error in `alter` too. Both have tests.
- **Help is never an action.** `mayank update --help` prints the line for `update` and does nothing else.
- **What existed is kept, not reimplemented.** That covers ALTER's consent and egress rules (a model sees only what its
  vendor may), approvals for every write and test run, the audit chain, credential redaction in every brief, the kernel's
  Security agent, and the macOS sandbox for code the kernel runs.
- **`analyze` is read-only by what it may do, not by a promise.**
  - It refuses outside a project, and says that `alter init --no-write` lets a folder be read and never written.
  - It refuses where an autonomy grant covers `write_file` or `run_tests`, since those could run without asking.
  - Otherwise every write would need your approval, and its instruction asks for none.
  - A per-goal read-only switch would have to go into the task queue's policy engine. That is left for a reviewed change.
- **No shell, no `eval`.** The front door runs `git` for `update` and `zsh`/`bash` for `doctor`, each with a fixed
  argument list. A request's text is never part of a command line.
- **Output** to a terminal goes through `terminal_safe` (a model's text may carry escape sequences).

## Measured (2026-12-15, this Mac, Python 3.14.4)

`PYTHONPATH=src python scripts/bench_mayank_front.py --runs 11`. Each command is run from a folder outside the
repository: the first run, then the median of the next ten. Peak memory is from `/usr/bin/time -l`. Models are ALTER's
test double, so nothing is sent.

| command | first | median | min | max | peak RSS |
|---|---|---|---|---|---|
| `mayank --version` | 27 ms | 23 ms | 22 ms | 27 ms | 16.0 MB |
| `mayank --help` | 24 ms | 23 ms | 22 ms | 27 ms | 16.0 MB |
| `mayank "what is 15% of 80"` (kernel, local, checked) | 163 ms | 130 ms | 126 ms | 145 ms | 50.6 MB |
| `mayank --json "what is 15% of 80"` | 135 ms | 136 ms | 127 ms | 157 ms | 50.4 MB |
| `mayank "what is 15% of 80" --dry-run` | 139 ms | 144 ms | 131 ms | 228 ms | 50.5 MB |
| `mayank ask "…"` (test-double model) | 255 ms | 164 ms | 137 ms | 265 ms | 49.8 MB |
| `mayank history` | 144 ms | 137 ms | 116 ms | 196 ms | 49.2 MB |
| before: `mayank do "what is 15% of 80"` | 148 ms | 146 ms | 134 ms | 235 ms | 50.8 MB |
| before: `alter ask "…"` (test-double model) | 117 ms | 108 ms | 105 ms | 129 ms | 48.5 MB |

- Routing takes 10 µs (a calculation) to 44 µs (a question, a function), with no model.
- A calculation goes through the front door faster than the old `mayank do`. It skips opening ALTER to see where you are,
  since a calculation never becomes a goal, and the kernel loads lazily.
- A question costs about 30 ms more than `alter ask` at the minimum. That is within the run-to-run spread, and is not yet
  explained.
- With a real model, a question or goal takes seconds per model call. Your own runs show that in `mayank timings`.

## Architecture decisions and their trade-offs

- **One front door over what works, no rewrite.** The routes are the measured engines: the kernel, ALTER goals and ALTER
  questions. The cost is that their outputs differ, so the front door normalises them into one result object.
- **No new daemon.**
  - The measurements above are the case. A command starts in 23 ms, and a checked local answer arrives in 130 ms. A
    resident process would save at most the ~100 ms of imports and store opening per command, against model calls of
    seconds.
  - What a daemon would provide already exists:
    - persistent and concurrent work: the background worker, with OS-lock liveness, two lanes, shortest-first ordering,
      a warm minute, crash recovery and cancellation (`kernel/queue.py`);
    - durable, resumable sessions: ALTER goals and the sealed session turns;
    - a local API and dashboard: `pcim serve` on 127.0.0.1 with a bearer token;
    - health and logs: `mayank doctor` and `mayank logs`.
  - A daemon over a Unix socket would add a process to supervise and a socket to secure, and a second path to every
    state. Revisit it when a measured need appears, such as a resident local model.
- **Strict request syntax.** A request must be quoted. That is less forgiving, and it is what keeps a typo from becoming
  a paid call.
- **Session turns sealed; line history in plain text.** The turns hold answers. The line history is what shells keep,
  owner-only.

## Distribution

| option | assessment |
|---|---|
| `./install.sh` over `scripts/install_alter.sh` (current) | a venv in `~/.alter`, wheels kept for rollback, commands linked, PATH set for zsh and bash, doctor, the optional voice; idempotent, no root; verified above |
| `pipx install .` / `uv tool install .` | would work (the package has entry points), but manage only the venv: no rollback wheels, no doctor, no voice, no PATH check, no install record for `mayank update` |
| Homebrew | needs a tap, a formula and bottles for a heavy optional stack (sentence-transformers, torch); not now |
| a standalone executable (PyInstaller) | large with these dependencies, and needs signing and notarisation on macOS; not now |

**Nothing is published.** There is no PyPI package, tap or binary.

## Limits

- A goal needs a model the governed agent can run with (`alter permissions provider claude-cli on`). ALTER's test double
  answers questions but cannot run a goal, so the goal path is covered by tests with a stand-in, not a live run.
- `--stream` gives the kernel's events. A goal or a question gives its result at the end.
- `--timeout` for a goal is the goal's own time window: it pauses at the end and can be resumed.
- `mayank research "free text"` checks the text against your notes and vault. There is no general web research.
