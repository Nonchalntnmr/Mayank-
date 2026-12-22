# CI security model

**Scope.** CI as built:

- a local server on 127.0.0.1;
- one encrypted SQLite store in `$PCIM_HOME`;
- one or more people, each with their own bearer token;
- model calls to several vendors:
  - Anthropic, through the API or the local `claude` CLI login;
  - OpenAI, wire-tested only;
  - a mock;
- governed tools on folders the person authorized;
- model-to-model delegation through the exchange gateway;
- the phone gateway (Twilio and OpenAI Realtime webhooks on 127.0.0.1, reached through a tunnel you set up) and the voice tools;
- MAYANK's kernel agents, which run model-written code under an OS sandbox (`kernel/confine.py`);
- the opt-in research watchers (OpenAlex papers, Crossref retractions).

This document says "controlled" only where code enforces a rule *and* a named test exercises
it. Model instructions are never counted as a control. Everything below is enforced at the
application boundary.

## Assets

- the person's context: memory, projects, transcripts, claims;
- the authorized workspaces and the files in them;
- provider credentials and the person's Claude login;
- the master key;
- the integrity of the audit trail;
- the person's money: model spend.
- the code that ships: the repository, its pinned dependencies, the CI that builds it, and the release files.

## Trust boundaries

1. **Browser, CLI or MCP client → API.** Bearer token per user, stored hashed. Bound to localhost by default.
2. **CI → vendor.** Everything sent crosses the vendor's boundary.
3. **Model → tools.** The model is untrusted. Anything it proposes passes the governor.
4. **Workspace content → model.** Files, documents and tool output are untrusted input.
5. **Tests → machine.** `run_tests` executes repository code, so it is code execution.
6. **Model → model.** A verifier sees only what the gateway resolves for it. Its reply is untrusted.
7. **CI → `claude` CLI subprocess.** It runs with the person's Claude login. Its tools, MCP servers, settings and hooks are off, and it is never rerouted off Anthropic.
8. **Dependencies and CI actions → the build.** Third-party packages and GitHub Actions run in CI and ship in the wheel. They are untrusted until pinned and audited.

## Threats and controls

### Exposure of context

| threat | control | status |
|---|---|---|
| Project content reaches a vendor the person never chose, or revoked | Per-project provider access by vendor, checked before the briefing, before every model step, before every delegation, and on every MCP call that touches a project; refusals audited as `egress.blocked` | controlled (`test_milestone1_sixteen_steps` step 16, `test_revocation_stops_a_session_paused_on_an_approval`, `test_mcp_lists_and_writes_only_where_the_vendor_has_access`) |
| A memory item reaches a vendor without consent | Egress guard per item: SECRET never leaves; superseded, retracted or expired items never go; text flagged as instructions is held until confirmed; every source in the item's lineage needs an egress grant at or above its sensitivity | controlled (`test_memory_and_sovereignty.py`; E1 prompt-level: 0% of CI prompts contained private or injected content) |
| Memory a vendor may not see is laundered through a model-written note, claim or file | Lineage on model-written notes and claims (the memory their session was shown). Vendor-filtered briefings, evidence and closing messages. The person previews and releases | controlled (`test_a_claim_derived_from_restricted_memory_needs_a_release_to_go_elsewhere`, milestone step 7) |
| Consent is revoked but an open session keeps sending the old context | Context epoch: any revocation, retraction, deletion, unpin or correction ends the session that carried it, and stops a paused turn, across processes | controlled (`test_withdrawing_context_ends_the_session_that_carried_it`) |
| One project's memory contaminates another, or a request with no project | Scope tags; candidates filtered by `in_scope` before egress and selection | controlled (`test_project_memory_never_reaches_another_project_or_a_projectless_request`) |
| Another user on the same server reads or acts on someone's data | Every row carries the user id, and every read filters by it; project rows are sealed with the project key | controlled (`test_another_user_cannot_read_or_act_on_anything`: 33 endpoints return 404, and no id appears in any listing) |
| Provider B receives Provider A's transcript | B starts from a compiled briefing; disclosures record exactly what B was sent | controlled (milestone steps 8–9). **Not controlled:** the briefing quotes A's last message when allowed, so anything A repeated from the person's own words goes with it |
| A verifier sees evidence it may not see | Refs resolved for the recipient: this project only; memory through egress; derived content through lineage; withheld refs recorded | controlled (`test_verification_sends_only_what_the_recipient_may_see`) |
| Environment variables reroute "Anthropic" traffic elsewhere | CLI child drops `CLAUDE_CODE_USE_*` and `ANTHROPIC_*BASE_URL`; SDK endpoint pinned; `local` must be loopback | controlled (`test_the_cli_child_is_never_rerouted_off_anthropic`, `test_the_local_provider_must_stay_on_this_machine`) |
| Secrets in the workspace reach the provider | Secret-looking names (a list, including `.envrc`, `*.tfstate`, `*.tfvars`, `.htpasswd`, `*.jks`) are never read, listed or searched; a secret folder, MAYANK's own home and system folders cannot be a workspace; on the agent path a credential-shaped value in a file or tool result is replaced by a placeholder before the model sees it; the exchange withholds evidence that holds one | controlled by name, and by shape on the agent and exchange paths (`test_read_list_search_and_secrets_never_listed`, `test_s8_*`, `test_evidence_with_a_credential_is_withheld_from_the_verifier`). **Not controlled:** a secret with no recognisable shape pasted into an ordinary file. The tool-level `read_file` gate (`sovereignty/content.py`) recognises fewer shapes than the egress tripwire (`credentials.py`); the agent's withholder covers the difference |
| The token is stored or logged in clear | The database holds only a hash; audit payloads are length-capped (strings over 200 characters are refused) and by convention carry ids, counts and hashes | controlled for the database and the log (`test_the_token_is_never_stored_or_logged_in_clear`). **Not controlled:** `$PCIM_HOME/token` is the token in clear, owner-only (0600), because the terminal, `pcim-mcp` and `alter mayank` read it. A test process run on the host cannot read it (see "Tests → machine" below), but any other process of the same OS user can |
| Data at rest is read from disk | Per-record AES-GCM, crypto-shredding, `secure_delete`, WAL truncation, database file 0600 | controlled (`test_plaintext_never_reaches_the_database_file`, `test_delete_destroys_the_key_and_the_ciphertext_cannot_be_opened`). **Not controlled:** the master key is on the same disk (0600) |
| A failing MAYANK source puts record content, ids or paths on the page | The field reports a fixed phrase chosen by the error's type; the exception's text, every path cut to its last part, goes to the server log only | controlled (`test_a_source_error_reaches_the_page_as_a_fixed_phrase_and_the_log_without_paths`, `test_one_unreadable_source_is_reported_and_the_rest_still_draws`) |
| The egress audit's shareable report lets someone confirm a known account id | Ids appear only as opaque per-run labels (equal ids, equal labels), never as hashes of the value | controlled (`test_an_id_label_compares_ids_but_carries_nothing_of_them`) |

### Integrity of actions and records

| threat | control | status |
|---|---|---|
| Prompt injection in a file makes the model act against the person | Every run or write needs approval or an expiring grant (with an optional risk ceiling: a grant made over HTTP has none, and covers medium-risk actions, including an unconfined test run of code MAYANK just wrote); high-risk writes always ask; content is fenced as data; no governed tool sends, publishes or spends | controlled for actions (`test_governor_rule_table`, `test_s2_files_that_run_code_at_test_start_are_high_risk`). **Not controlled:** a wrong *answer*; what an approved test run does with the network and the project's own files |
| Injection plants a lasting preference | Untrusted text is stored as a fact with a proposed kind until confirmed | controlled (`test_untrusted_text_cannot_become_a_standing_preference`) |
| A claim or note forges a ledger line or a person-written note for later models | Stored text collapsed to one line; CI's labels first | controlled (`test_stored_text_cannot_forge_a_briefing_line`) |
| Consensus mistaken for truth | Model agreement gives at most `corroborated`; only a linked fresh test or the person settles a claim | controlled (`test_model_agreement_is_never_verification`) |
| A model verifies its own claim | Canonical model identity, so the same model through two transports is one | controlled (`test_the_same_model_through_another_transport_is_not_independent`) |
| A stale test settles a claim | Refused if the workspace changed after the run started | controlled (`test_a_test_run_older_than_the_last_change_cannot_settle_a_claim`) |
| A tool reads or writes outside the workspace | `jail()`; `$HOME`, `/`, its ancestors, credential folders under `$HOME`, system folders and MAYANK's own home cannot be roots; `.git` never written | controlled (`test_jail_blocks_traversal_absolute_symlink_secrets_and_git_writes`, `test_s8_secret_and_system_folders_cannot_be_workspace_roots`) |
| An autonomous task widens its own permissions | Only the person creates grants; checked on every call and again at execution; immediate revocation. Over HTTP, approving a task or a run step, setting the mode, creating a grant and resuming after a halt each need an approver secret that exists only in the server's memory and in the page `alter mayank` signed in (`X-Mayank-Approver`); the token file is not enough. A host test run is also denied `$PCIM_HOME` (macOS) | controlled (`test_autonomous_grant_limits_revocation_and_expiry`, `test_revocation_after_approval_blocks_at_execution`, `test_s1_token_alone_cannot_approve_grant_or_resume`, `test_s1_host_test_run_cannot_read_pcim_home`). **Not controlled:** another process of the same OS user that can write `$PCIM_HOME/handoff/` can obtain the approver secret through `alter mayank`'s sign-in; on Linux a host test run (not `test_confinement=required`) is not denied `$PCIM_HOME` |
| A side effect runs twice | (session, tool_use_id) is unique | controlled (`test_the_same_model_call_never_executes_twice`) |
| Concurrent turns corrupt a transcript | Reload under the session lock | controlled (`test_concurrent_turns_on_one_session_lose_nothing`) |
| A forged tool result enters the transcript | Only CI writes `tool_result` blocks, from task records; CLI turns are nonce-delimited | controlled by construction; the CLI nonce lowers the rate of text-level forgery but does not bound it |
| Audit tampering | Hash chain (SHA-256), verified on read, held to a keyed checkpoint of its head kept beside the database (`pcim.db.audit-head`: the last entry's seq and hash, HMAC under a key derived from master.key and never stored) | an edit to a row, deletion of the first rows, deletion of the last rows and a re-chain after an edit are all detected when done by someone who can edit the database but does not hold master.key (`test_audit_chain_detects_tampering`, `test_s4_*`). **Not controlled:** restoring an older database together with an older checkpoint, or deleting the checkpoint (a store without one verifies the chain alone); anything done by someone who holds master.key; an approval row does not commit to the task's arguments. The trusted boundary is master.key and the checkpoint file: exporting `head()` somewhere an attacker cannot write is what turns this into proof (`test_s4_an_old_checkpoint_*`, kept as a known gap) |
| An upstream header value splits a local relay's response (the CLI identity probe, the egress audit) | Relayed header names and values are put on one line (CR and LF removed: a folded value is unfolded) | controlled (`test_the_probe_relay_cannot_be_made_to_split_its_response`, `test_both_relays_put_a_header_on_one_line`) |

### Availability and cost

| threat | control | status |
|---|---|---|
| A turn loops or overspends | `TurnLimits`: rounds, tool calls per step and per turn, seconds, cost, input tokens; checked before every model call | controlled (`test_each_turn_limit_binds_before_the_next_model_call` and siblings). The cost limit binds only for priced models |
| A model-written regex hangs the server | Search in a child process, killed at 10 s | controlled (`test_a_catastrophic_regex_is_stopped_not_left_running`) |
| Runaway tests | Timeout; cancel kills the process group; halt | controlled (`test_timeout_and_cancel_kill_the_process`, `test_halt_cancels_and_blocks_until_resume`) |
| Halt does not stop spending | Sends refused while halted; a running turn stops before its next model call | controlled (`test_a_halt_during_a_turn_stops_before_the_next_model_call`) |
| Oversized input | Free-text request fields carry length limits; no HTTP body over 3 MiB is read and a chunked body is refused; MCP text arguments are bounded | controlled (`test_mcp_refuses_oversized_input`, `test_s7_oversized_fields_and_bodies_are_refused`). Fields that are identifiers or short enums rely on the body cap |

### Supply chain and CI

| threat | control | status |
|---|---|---|
| A pinned dependency has a published vulnerability | `pip-audit` reads every pin in `requirements-lock.txt` on every pull request, every push to main and weekly; the release refuses a lock with a known vulnerability | at release: controlled (`test_the_lock_is_audited_on_every_change_weekly_and_at_release`). **On pull requests it reports but is not a required check**, so it does not block a merge |
| The lock is ambiguous or inconsistent | Every line is `name==version`, each package once; every optional extra must resolve against the lock on every Python CI runs (a dry run, in each required pytest job) | controlled (`test_the_lock_pins_every_package_exactly_once`, `test_ci_resolves_every_optional_extra`) |
| The installer's own pip is vulnerable | pip is pinned in the lock (so it is audited), and the installer brings the venv's pip to that pin | controlled (`test_the_installer_brings_pip_to_the_audited_pin`; the slow end-to-end `test_install_setup_doctor_upgrade_rollback_uninstall`) |
| A moved tag makes CI run other code | Every action is pinned to a full commit SHA, the release named in a comment | controlled (`test_every_action_is_pinned_to_a_full_commit_sha`) |
| A workflow's token is left where a later step can read it | Every checkout sets `persist-credentials: false`; workflows default to a read-only token | controlled (`test_every_checkout_drops_its_credentials`) |
| A commit on main is never tested | Concurrency keyed on the pull request, or else the commit: a later push cannot cancel or drop a main commit's run | controlled (`test_no_push_to_main_can_cancel_another`) |
| An update arrives that CI cannot judge | Dependabot groups the packages CI installs apart from the semantic stack it never installs; the voice engine comes alone | partly controlled (`test_dependabot_groups_follow_what_ci_installs`). **Not controlled:** CI only resolves the semantic stack and the voice engine; their runtime is checked by hand (compare embeddings; synthesize speech) |
| A security bug in the code or the workflows goes unseen | CodeQL on the Python source and on `.github/workflows`, on every pull request, every push to main and weekly | runs (`test_dependabot_and_codeql_cover_python_and_the_workflows`). **Not a required check:** a finding does not block a merge |
| A release is cut from unreviewed or mislabeled code | The tag must equal pyproject's version, the commit must be on main, and release notes must exist; the workflow only drafts | controlled (`test_a_release_needs_the_matching_tag_a_commit_on_main_and_notes`, `test_the_release_workflow_runs_the_check_and_only_drafts`) |
| Release files are swapped after the build | Signed build provenance (Sigstore) for the wheel, the sdist and a CycloneDX SBOM; `gh attestation verify <file> -R Nonchalntnmr/Mayank-` checks a downloaded file | **detected, if the file is verified** (`test_the_release_can_be_rehearsed_without_releasing`: the signing step runs in every release and every rehearsal). Exercised by a rehearsal, not yet by a tagged release: run 46780823276 on `9303b36` signed all three files. `gh attestation verify`, enforcing this repository, the signing workflow, the commit and `refs/heads/main`, passed for each file, and failed for the wheel with one byte appended and for the same wheel claimed to come from another commit |
| A merge leaves out commits pushed just before it | When a pull request closes merged, `merge-check.yml` compares the head that was merged with the branch, and names every commit left out | **detected, after the merge** (`test_a_merge_of_a_stale_head_names_the_commit_it_left_out`). GitHub cannot refuse such a merge: #81 left out 05f38a1, which followed in #82. A merge with `gh pr merge --match-head-commit` is refused when the head moved |
| The license does not travel with the package | Pyproject declares Apache-2.0 and both license files; the installer's build copies them | controlled (`test_the_license_is_the_unmodified_apache_2_text`, `test_the_installer_builds_its_wheel_with_the_license_files`) |

## Consent enforcement, in one place

| what | where it is decided | when |
|---|---|---|
| may CI store items from this source? | `ConsentLedger.allows(store)` in `memory.remember` | at write |
| may this vendor see this item? | `EgressGuard.check` (sensitivity, currency, instruction hold, lineage grants) | at every selection, against one grants snapshot |
| may this vendor see this project? | `Workspace.require_provider` | before every step and delegation |
| may this vendor see this derived note or claim? | `Workspace.derived_blocked` (its lineage, through the egress guard) | at every briefing and every resolution of evidence |
| does an open session still match current consent? | the context epoch | before every send and every model step |

Revocation takes effect at the next decision point. There is no window in which a revoked
grant still lets content out.

## MCP security

- **Identity.** `pcim-mcp` runs as the local user, reading the token from `$PCIM_HOME`. Any process running as that OS user can do the same.
- **Vendor.** `$PCIM_MCP_PROVIDER` names the vendor the calling agent forwards content to. The default is Anthropic.
  - Project listing, briefing, project-scoped context and project writes require that vendor's access to the project.
  - Personal context passes the egress guard for that vendor.
- **Writes.** Memories from an agent are stored as `agent:mcp`, trust `imported`, and need a store grant the person gives once. They can never become standing preferences without confirmation. Notes are attributed to `mcp:<vendor>`.
- **Inputs.** Validated by the SDK's typed signatures, and length-bounded as on the HTTP API.
- **Execution.** CI executes nothing on an MCP client's behalf. The client's own tools stay under its own permission system.

## Data lifecycle

| stage | rule |
|---|---|
| creation | Memory through `memory.remember`: consent check, injection scan, standing-kind gating, supersession or conflict, scope tags. Project content through `Workspace`. Model-written content records its provider, model, session and lineage |
| retention | Nothing expires silently, except goals (180-day valid time) and inferred items (confidence decays with a half-life). Approvals expire after an hour. Idle sessions close after two hours |
| modification | Content is immutable. A correction or supersession closes the old row's system time and links to the new one. Retraction is reversible. All of these end open sessions that carried the old version |
| deletion | `memory.delete` destroys the item's key and cascades through lineage. First, every answer that was given one of those items loses what it said: the interaction's response and feedback, and every receipt field that can carry text (the receipt keeps its ids, counts, hashes, route and twin dimension names), sealed again under its own key (the question and the numbers stay); in MAYANK's session log, the answer and the other events of the same question; for the identity MAYANK's kernel runs as, the kernel's saved turns, and its answer cache is cleared. The audit entry counts what was redacted and names a copy it could not reach. `delete_project` destroys the project key (transcripts, tasks, backups, claims, exchange records) and deletes memory scoped to the project. `erase` destroys every key the user has. `secure_delete` is on and the WAL is truncated after deletions |
| caches | The decrypted-item cache and the embeddings index are cleared on any item write in this process, and whenever another process commits (`data_version`). Unwrapped keys are dropped when their key is destroyed. Nothing is cached across restarts |
| what deletion does not reach | 1. What was already sent to a vendor (their retention terms apply; disclosures record what went where). 2. The audit log, which keeps ids, counts and hashes of what was erased as the record of the erasure. 3. Backups or copies of `$PCIM_HOME` made outside CI. 4. A derived note whose source was deleted, which is withheld from every vendor and stays visible to the person for review |

## Accepted risks

- **Host `run_tests` is not a full sandbox.** On macOS the test process runs under a Seatbelt profile that denies reading or writing `$PCIM_HOME`, `~/.pcim`, `~/.alter`, `~/.ssh`, `~/.aws`, `~/.gnupg`, `~/.config/gh` and `~/Library/Keychains`, and its environment is scrubbed by name. It can still read the rest of your files, use the network and use your other credentials. On Linux, `test_confinement=required` gives a disposable copy with no network; the default host run has no such denial. Approving a test run means trusting that repository's code nearly as much as running it yourself.
- **Remaining audit work (not yet built):** anchoring the audit head outside the database, keying the chain, binding task arguments into approval rows, atomic undo and plan-level rollback.
- **Live calls bill the person's Claude account.** They go through the `claude` CLI login, under that account's terms. Anthropic API and OpenAI paths are wire-tested only.
- **New projects start with the onboarding providers.** This is an explicit, visible, revocable default; `providers: []` creates a project with none.
- **One process per store.** Session locks are in-process.
- **Fencing and nonces lower the rate of injection, but do not bound it.** No answer is trusted for an action without the governor.
- **One maintainer.** Branch protection requires the tests and ruff to pass, but no review, and the supply-chain audit and CodeQL are not required checks. A second reviewer, and required reviews, would close this.
