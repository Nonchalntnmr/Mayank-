# OMEGA baseline: MAYANK at origin/main 10b6d73 (0.3.0a2), before this effort

What was true when the work began, measured offline (no paid model calls) by Wave 1. Each line names its source: a
working paper in `docs/omega/` or a command whose output is recorded there. Historical claims are treated as claims
until reproduced.

## Tests and gates

| Check | Result | Source |
|---|---|---|
| Full suite (`PCIM_EMBEDDER=hashing-512 PYTHONPATH=src python -m pytest -q -p no:cacheprovider`) | 2145 passed, 1 failed, 17 skipped, 264 s. The one failure was this effort's own untracked `docs/omega/` file tripping `tests/test_docs_index.py`; the committed tree has none | docs/omega/30_baseline.md |
| Syntax gate (ruff E9,F63,F7,F82) | clean | docs/omega/30_baseline.md |
| Dashboard JS test (`node tests/test_run_dashboard.cjs`) | cannot start in a clean checkout (`.dev/node_modules/jsdom` missing): environment, not a verdict | docs/omega/01_architecture.md §5 |
| `mayank --version` | about 23 ms (median of 5); a local calculation about 134 ms | docs/omega/30_baseline.md |
| Terminal: usable composer | about 0.12 s; home list 0.18 s | docs/omega/19_terminal.md |

## Historical claims

| Claim | Verdict | Source |
|---|---|---|
| "645 passing tests" | **False.** 645 is modelled person-seconds for direct execution (docs/INTENT_V2_REPORT.md); docs/TRACEABILITY.md already says it has no artifact | docs/omega/30_baseline.md |
| "37/37 local end-to-end checks" | **Reproduced**: `scripts/e2e_terminal.py`, 37/37 in about 13 s (fake `claude`) | docs/omega/30_baseline.md |
| "24/24 direct execution and routing evaluations" | **Cannot be reproduced offline** (paid persona, agent and judge models). Stored raw records re-counted: consistent with the claim; no arm shown better than direct | docs/omega/30_baseline.md |

## Capabilities, classified

| Capability | Class at baseline | Evidence |
|---|---|---|
| Intent compilation | Implemented and verified against doubles; the intermediate form is an untyped dict, success criteria never machine-checked, tasks carry no plan id | docs/omega/01, docs/omega/02 |
| Clarification | Implemented; the gate scores 21/21 recall, 2/13 false asks on 34 labelled requests. Across eval_v6/v7/v8, direct execution asks on 21/40 needed occasions: recall, not precision, is the weakness | docs/omega/11 |
| Planning and recovery | Partially implemented. Reproduced with real SIGKILL/SIGINT: a write survives a kill while its task stays `running` with no undo backup, and a resumed goal re-issues it; `reconcile` is never called; cancel from a second process fails; a write-kind step can end `done` with no write | docs/omega/05 |
| Closed loops | Retry and budget caps hold, but: a goal ends `done` when the reply says "fixed" and no file changed; the kernel bandit counts an unchecked answer as a failure (both posteriors fell below 0.03 and the cheap, worse arm took 266/300 picks); feedback on one interaction updates the policy every time it is sent | docs/omega/09, docs/omega/08 |
| Short-term conversation memory | Partially implemented: the classic session only (front.py:326). The full-screen terminal that `mayank` opens sent every question alone | docs/omega/01 §0.5 |
| Long-term memory | Implemented; `mayank.search` returned superseded rows in the top 5 on 9 of 28 labelled queries (hashing); results dropped provenance; a capped field hid the oldest record's exact-text match at 10k records; decay was a flat 30-day half-life in the kernel, constraints included | docs/omega/04, docs/omega/10 |
| Cognitive twin | Partially implemented: `twin.py` is a weekly count report; nothing in it changed mode, plan or route | docs/omega/03 |
| Third Eye (claim verification) | Narrower than its name. `horizon/verify.match` is proximity to records. On a 79-case adversarial set: precision 0.40, contradiction detection 0/28; on an independent 66-case set written for the evaluation: contradicted 0/20, partial 0/12, 32/44 non-supported claims reported as `sourced` | docs/omega/13, experiments/omega/results/before |
| Model routing | Four selectors; only the kernel bandit learns. The ask path chose Sonnet or Opus for every one of 240 test questions under the default preference and the hashing fallback, never Haiku; no dollar cap on the ask path; a dispute between two models was only flagged | docs/omega/06 |
| Security | Software boundaries tested (130 passed). Reproduced: an approved host test run executes as the user, can read `$PCIM_HOME/token` and call approve/grant/resume; risk rated code-at-test-start files low; secret patterns missed common forms; audit truncation verified clean | docs/omega/16 |
| Privacy | Reproduced: the phone memory tool returned SECRET, SENSITIVE and instruction-flagged items to the realtime vendor (the egress guard blocks all three on the same data); `erase` left `kernel/history` (plaintext requests), `phone.json`, `token`, `handoff/`; forget paths left ciphertext in the WAL; `ledger.revoke` had no owner filter (one user revoked another's grant) | docs/omega/17 |
| Performance | `select_context` 10.6/107.5/511 ms at 1k/10k/50k records, 78% in the egress regex labeller; write-then-search 1059 ms at 50k (the index is dropped on every write) | docs/omega/10 |
| Evaluation | 27 experiment directories. Seven live comparisons against direct execution showed no gain in first-pass completion; the kernel's dev score 1000/1000 against 14.8% held out; in the confidently-wrong v2 run the graders misread 27 of 59 answers before an audit | docs/omega/12 |
| Investment research | Proposed (docs only): no module | docs/omega/01, docs/omega/25 |
| Commercial materials | 26 external-facing claims audited; federated learning with differential privacy, "works with every major model", the market size and pricing are not backed by code or results | docs/omega/26 |
| Competition | Licensed-data products (AlphaSense, Hebbia, Rogo, FactSet and Capital IQ connectors) win on data, connectors and scale; the defensible niche is verification over documents the user supplies | docs/omega/27 |

## Redundant or dead

`execution_routing.py` (35-line wrapper, one caller); `kernel/cw.py` (superseded by cw2); the `neural` extra in
pyproject.toml points at a file that does not exist; two executors (goals.py, plan_exec.py) for the same intent.
