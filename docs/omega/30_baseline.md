# 30. Baseline at origin/main

Checkout: `omega/integrate` = origin/main at `10b6d73` (Merge pull request #221, capability-discovery). Version string printed by the program: `mayank 0.3.0a2 (commit 10b6d737a5)`.
Interpreter: Python 3.14.4 (project venv), darwin arm64. All runs used `PYTHONPATH=src`, `PCIM_EMBEDDER=hashing-512`, a fresh `PCIM_HOME` under `/private/tmp/claude-501/omega/a30/`. No model or network calls were made.

## 1. Full test suite

```
PCIM_HOME=$(mktemp -d /private/tmp/claude-501/omega/a30/home.XXXX) PCIM_EMBEDDER=hashing-512 PYTHONPATH=src <python> -m pytest -q -p no:cacheprovider
```
Key lines:
```
FAILED tests/test_docs_index.py::test_every_doc_listed_exactly_once - Asserti...
1 failed, 2145 passed, 17 skipped in 263.96s (0:04:23)
```
| passed | failed | skipped | xfailed | wall |
|---|---|---|---|---|
| 2145 | 1 | 17 | 0 | 263.96 s (4 min 23 s) |

(Total collected 2163. The `s` marks came from conditional skips; I did not list skip reasons.)

### The one failure: `tests/test_docs_index.py::test_every_doc_listed_exactly_once`
Root cause, from reading the test and the files: the test requires that every file under `docs/` is listed exactly once in `docs/README.md`. The checkout contained an untracked `docs/omega/OMEGA_COORDINATION.md`, written by this coordinated effort, and it is not in the index. Assertion output: `Right contains one more item: 'docs/specialist-engine.md'` is only the diff display (that file is listed, at `docs/README.md:27`, and tracked); the real extra is the omega file. A set comparison I ran afterwards found no listed-but-missing path and no duplicates; the only on-disk-but-unlisted files are under `docs/omega/`. `git ls-tree -r --name-only HEAD docs | grep -c omega` printed `0`, so the committed tree has no such file.
This is not a product defect. It is an artifact of the working tree. Every new file under `docs/omega/` (including this one) will keep the test failing until the files are either listed in `docs/README.md` or kept outside `docs/`. This must be handled at integration.

## 2. Syntax gate

```
ruff check --isolated --no-cache --select E9,F63,F7,F82 --target-version py312 src tests scripts
All checks passed!
```
Exit status 0.

## 3. Historical claims

### 3a. "645 passing tests": FALSE as a test count
Search: `grep -rnI "\b645\b" README.md CHANGELOG.md docs experiments scripts`.
- `docs/INTENT_V2_REPORT.md:338`: `| A (direct) | **16/16** ... | 645 / 30 s | $2.62 | 102 |` and `:356` `645 s vs 1380 s person time`. `docs/CI_INTENT_MESH.md:306`: `645 s person time`. The 645 is modelled person time in seconds for direct execution.
- `docs/TRACEABILITY.md:142`: `645 passing tests | none | unsupported`. `docs/PROJECT_CONTEXT.md:165-166`: the directive's "645 passing tests" has no artifact.
- Other hits (`tokens_in: 645`, a task sum) are unrelated.
No release or test record ever reports 645 passed. Earlier real counts in the repo: 557 passed, 4 skipped (`docs/engineering/PROGRESS.json`), 654 passed, 4 skipped (`PR_DESCRIPTION_0.3.0a1.md`), 731 passed (`READINESS.md:27`), 1249 passed, 13 skipped (`READINESS.md:12`). Current measured number: **2145 passed, 17 skipped, 1 failed** (section 1).

### 3b. "37/37 local end-to-end checks": REPRODUCED
Source: `docs/release/PR_DESCRIPTION.md:100` (`python scripts/e2e_terminal.py`: 37/37, on the checkout and on the installed wheel), `docs/engineering/PIPELINE_MAP.md:9`. I read `scripts/e2e_terminal.py` first: it drives the real `ci` entry point in subprocesses against a fake `claude` script on `PCIM_CLAUDE_BIN` and a temporary git repo, so it makes no model calls.
```
PCIM_HOME=<fresh> PCIM_EMBEDDER=hashing-512 HF_HUB_OFFLINE=1 PYTHONPATH=src <python> scripts/e2e_terminal.py
...
PASS ci learn answers in learn mode

37 of 37 checks passed
```
37 PASS lines, 0 FAIL lines, 12.98 s total. Checkout only: the installed-wheel variant (`E2E_INSTALLED=1`) was not run. Note: other, unrelated 37/37 figures exist (H4 in `docs/INTENT_V2_REPORT.md:89`; "tested" coding answers in `experiments/mayank_kernel/RESULTS.md:207`); `docs/TRACEABILITY.md:148` already flags this.

### 3c. "24/24 direct execution and routing evaluations": CANNOT BE REPRODUCED OFFLINE
Source: eval_v5 (`docs/release/V1_GATE.md:28-29`, `PR_DESCRIPTION.md:62`: direct 24/24, keyword router 24/24, V3.3 planning 21/24, planning-assisted 22/24) and eval_v6 (all three arms 24/24, `docs/release/READINESS.md:260-262`).
Why not re-executable: `scripts/eval_v5.py` (read, not run) uses a persona agent (`claude-cli:sonnet`), the governed agent through the real CLI with a model, and three blinded model judges; `eval_v6.py` is the same design. Re-running costs paid model calls, which is excluded. Only the `score` step has no model calls, and it aggregates recorded results.
What I did instead (aggregation of the stored `raw.jsonl`, using the same last-row-wins and reused-from-A rule as `final_rows()`; script at `/private/tmp/claude-501/omega/a30/recount.py`):
```
eval_v5 pairs 24 {'A': '24/24', 'P': '21/24', 'PA': '22/24', 'R': '24/24'}
eval_v6 pairs 24 {'A': '24/24', 'R': '24/24', 'S': '24/24'}
```
The stored records agree with the claim, but that is a consistency check of the records, not a reproduction of the runs. The claim is also context-dependent: `docs/TRACEABILITY.md:143` says several different 24/24 results exist and must not be combined, and no arm was shown better than direct (eval_v6 first pass: direct 18/24, router 17/24, selective 17/24).

## 4. Startup time

Entry point (`pyproject.toml`): `mayank = "pcim.front:main"` (also `ci = pcim.terminal:main`, `alter = pcim.alter:main`, `pcim = pcim.cli:main`).
```
python -m pcim.front --version
mayank 0.3.0a2 (commit 10b6d737a5)
```
Six timed runs with `/usr/bin/time -p`: `real 0.02` each (a bare `python -c pass` is `real 0.01`). Finer numbers from the repo's own benchmark, read first (`scripts/bench_mayank_front.py`; model calls go to the test double only, throwaway home, run from outside the repo):
```
PYTHONPATH=src python scripts/bench_mayank_front.py --runs 5
command                                            first  median    min    max  peak RSS
mayank --version                                    24ms    23ms   23ms   23ms   16.1 MB
mayank --help                                       43ms    44ms   41ms   46ms   22.6 MB
mayank "what is 15% of 80"  (kernel, local)        138ms   134ms  133ms  135ms   50.4 MB
mayank ask "..."  (ALTER, test-double model)       118ms   125ms  123ms  128ms   49.5 MB
mayank history                                     125ms   114ms  112ms  119ms   49.0 MB
```
So `mayank --version` is about 23 ms (median of 5; first run 24 ms), and the first real command about 130 ms.

Terminal first frame: not measured as such. `scripts/bench_horizon.py` (read first; synthetic fields, no model) measures draw-plus-diff cost per frame inside an already running process, not process start to first frame. Its idle results, `PYTHONPATH=src python scripts/bench_horizon.py`:
```
    size  records  state   p50 ms   p95 ms  KB/frame
80x24          0   idle      0.3     0.44       0.5
120x36      1000   idle     3.31     3.58       3.5
200x60      1000   idle     4.01     4.32       7.8
320x90      4000   idle     5.71     6.25      14.0
320x90      4000   busy     6.38     7.62      18.3
```
Starting the terminal to the first drawn frame is therefore not covered by an existing script; a rough bound is the ~125 ms startup of a local command plus about 0.3 to 6 ms for the frame.

## Notes
- Timings were taken after the test suite finished, with nothing else running.
- The suite took 264 s; the run had no parallelism (no xdist).
