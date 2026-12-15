# Configuration Reference (`0.3.0a2`)

## Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `PCIM_HOME` | `~/.pcim` | Directory holding `pcim.db`, `token`, `cli_identity_probe.json`, `goals/` and lock files. ALTER makes it owner-only (0700), as its files are 0600, and tightens an existing one of yours to 0700 when it opens the store. When that cannot be done (the folder is another user's, or the chmod fails), `alter doctor` warns and prints the `chmod 700` that fixes it. Session lock files that no process holds are removed when a session opens or closes. |
| `ALTER_HOME` | `~/.alter` | `scripts/install_alter.sh`: holds `venv/` and `wheels/` (every wheel installed, kept for rollback) |
| `ALTER_VOICE_DIR` | `$ALTER_HOME/voice` | `alter voice` and `/v1/mayank/voice`: the natural voice's model files (and espeak-ng's data when its installed path is too long). Tests set it. |
| `ALTER_PILOT_DIR` | `$ALTER_HOME/pilot` | `alter pilot`: the folder of the pilot sheets (`<id>_PILOT_SHEET.csv`) and the stored participant id. Tests set it so they never write to the real one. |
| `ALTER_BIN` | `~/.local/bin` | `scripts/install_alter.sh`: where it links `alter`, `ci` and `pcim` |
| `PYTHON` | this checkout's `.venv`, else the main checkout's | `scripts/check.sh` only: the interpreter for the checks |
| `PCIM_CLAUDE_BIN` | `claude` | Path or binary name for the Claude Code CLI |
| `PCIM_CLI_REQUIRE_ISOLATION` | unset (`!= "1"`) | Set to `"1"` to refuse `claude-cli` calls unless the installed CLI version is probed clean |
| `PCIM_EMBEDDER` | default embedder | Override embedder name (`hashing-<dim>` or `st:<model>`) |
| `HF_HUB_OFFLINE` | auto when cached | Set to `"1"` to prevent Hugging Face Hub network checks. ALTER sets it before it first imports sentence-transformers (huggingface_hub reads it only then) if the model is in the **default** cache (`~/.cache/huggingface/hub`); with `HF_HOME` or `HF_HUB_CACHE` elsewhere, set it yourself. |
| `PCIM_OPENAI_MODEL` | unset | Default model name for `OpenAICompatAdapter` when not passed explicitly |
| `CLAUDE_CONFIG_DIR` | `~/.claude` | Parent Claude CLI config directory (isolated per call when `isolate_identity=True`) |
| `CLAUDE_SECURESTORAGE_CONFIG_DIR` | set per call | `ClaudeCLIAdapter` sets it for the child: the parent's value, else the parent's `CLAUDE_CONFIG_DIR`, else `""` (the CLI's default login). Leaving it unset breaks the login (measured). |
| `E2E_INSTALLED` | unset | `scripts/e2e_terminal.py` only: `1` tests the installed package instead of the checkout |
| `PCIM_LIVE_CLI_PROBE` | unset | tests only: `1` runs the live identity-probe test (a few Haiku calls) |
| `PCIM_DO_ROUTING` | the built-in `router.ROUTING_DEFAULT` | `direct` or `adaptive`: what `ci do` does when no `--route` is given. `direct` still prints the router's advice. |
| `DISABLE_TELEMETRY`, `DISABLE_ERROR_REPORTING`, `DISABLE_AUTOUPDATER`, `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC` | set to `1` for every `claude` call | `ClaudeCLIAdapter` sets them unless you set them yourself. Without them, CLI 2.1.316 sends telemetry to Datadog on every call (`docs/SECURITY_WHAT_LEAVES.md`). |
| `FILTER_REPO` | `git-filter-repo` on PATH | `scripts/rewrite_history.py` only: the path to `git-filter-repo` |
| `SCAN_IDENTITY_MARKERS` | unset | tests only: a JSON file of fake identifiers that replaces this machine's in `scan_identity.py` and `rewrite_history.py` (they say so when it is used) |

## Per-person settings: `alter config`

`alter config` (or `alter config list [--json]`), `alter config get KEY`, `alter config set KEY VALUE`.
They are stored with your identity in `PCIM_HOME`, and apply to every project.

| Key | Values | Default | What it does | Also |
|---|---|---|---|---|
| `vault` | `on`, `off` | `off` | Search your Obsidian vault for each goal and question. Matching sections go to the model, only if its vendor is in `vault.providers`, and `alter context` shows them. | `alter permissions vault on\|off` |
| `vault.path` | a folder | the vault under `~/Documents` that has `13 Automation/Tools/nos.py`, else the only one there | Which vault. Setting it does not turn the vault on. | `alter permissions vault on --path P` |
| `vault.exclude` | folders, comma-separated, relative to the vault (`"Journal,Private"`) | none | Folders ALTER never reads, with everything under them. Names are compared ignoring case. `""` clears it. A path outside the vault is refused. | `private: true` in a note's frontmatter (below) |
| `vault.providers` | providers or vendors, comma-separated (`claude-cli,openai`) | when the vault is turned on with none named: the vendors your own statements may go to at that moment, but `mock` | The only vendors vault sections may go to, as vendor names (`claude-cli` is `anthropic`). A goal for another vendor, or a question no listed vendor may answer, gets no vault sections, and says so under "not included". A question that does carry them is routed only to these. Granting another vendor later never adds it: name it here. | `alter permissions vault on --provider P [--provider Q]` |
| `github` | `on`, `off` | `off` | Read the project's pull requests with `gh` (read-only). They go to the model with each goal. | `alter permissions github on\|off` |
| `memory` | `on`, `off` | `on` after `alter setup` or `alter init`, unless `--no-memory` | Store each goal's outcome in your memory, as an episode (`alter memory`; `alter memory forget <id>`). | `alter permissions memory on\|off` |
| `autonomy.mode` | `copilot`, `collaborative`, `autonomous` | `collaborative` | Reads and notes never ask. A write or test run asks, unless the mode is `autonomous` and an autonomy grant for that project covers it. | `alter permissions autonomy grant\|revoke` (sets it too) |
| `predictions` | `on`, `off` | `on` | A new goal asks once, in a terminal only, how sure you are (1 to 99 %) that it ends done with no correction from you. Enter skips it. ALTER's own goal record settles it later. | `alter goals show <goal>` prints what you said and how it went |

`on`/`off` also accept `true`/`false`, `yes`/`no` and `1`/`0`. A refused value changes nothing and
exits 2.

**What ALTER never reads in the vault.** None of these is read, matched, shown or sent to a model, by
search (`alter vault`), a goal's brief, `alter ask` or MAYANK:
- a note whose frontmatter says `private: true` (or `yes`, `on`, `1`), or tags it `private`
  (`tags: [private]`, or the block list `tags:` then `  - private`; case and a leading `#` do not
  matter). Only the frontmatter is read, to see the flag;
- a section whose heading carries the tag `#private` (`## Reviews #private`), with every section under
  it up to the next heading of the same or a higher level; the rest of the note is read;
- the folders of `vault.exclude`, and everything under them;
- a `.md` symlink that leads out of the vault, or into a folder it leaves out;
- the vault's own fixed list: `.obsidian`, `.trash`, `99 Templates`, `99 Archive`, `13 Automation/Tools`.

```sh
alter config set vault.exclude "Journal,Private"
```

`alter vault search` says how many notes it left unread. A note still in iCloud cannot be checked for
`private: true` until it is downloaded. Until then it is counted, never read; MAYANK lists it by its
title, as it lists every note still in iCloud. Use `vault.exclude` for a folder whose titles should
not show either.

**Who vault sections go to** (`vault.providers`). Only the vendors the vault opt-in names receive
vault sections. A goal for another vendor gets none, and its brief says so under "not included". A
question with vault sections in it is routed only among those vendors; a question none of them may
answer gets no vault sections. Turning the vault on with no vendor named holds it to the vendors
your own statements may go to at that moment, but `mock`, and says which. An opt-in made before the
vendors were recorded is held the same way the first time ALTER reads it. Either is recorded once in
the audit (`alter.vault_vendors`, vendor names only), and `alter doctor` shows it:
`vault: on, to anthropic`. A vendor granted later is never added: name it.

```sh
alter permissions vault on --provider claude-cli --provider openai   # or:
alter config set vault.providers claude-cli,openai
```

Per-project settings stay under `alter permissions`. These are the model providers, vault topics,
autonomy grants, and the workspace (`alter init --tests`, `--no-write`).
