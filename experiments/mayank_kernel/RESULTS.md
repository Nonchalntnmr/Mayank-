# MAYANK kernel: benchmark

Run 2026-12-05 23:38 on arm64 · Darwin 27.2.0. Seed 7. 1000 scenarios in 16 families.

Labels: **fixture** = synthetic tasks with exact answers, run offline through the real kernel; **simulated** = the real scheduler or bandit on scripted work, which measures the mechanism and says nothing about any real model; **live** = real models (only with `--live`).

## The full kernel (fixture)

Success 1000/1000 = 100.0% (95% CI 99.6%-100.0%). Time per run p50 3.7 ms, p95 23.5, p99 25.1. Agents per run, mean 11.3 of 20.

| family | label | n | success | 95% CI | agents | p50 ms |
|---|---|---|---|---|---|---|
| math | fixture | 63 | 100.0% | 94%-100% | 10.0 | 2.3 |
| finance | fixture | 63 | 100.0% | 94%-100% | 9.0 | 2.1 |
| software | fixture | 63 | 100.0% | 94%-100% | 14.0 | 5.0 |
| science | fixture | 63 | 100.0% | 94%-100% | 9.0 | 2.1 |
| research | fixture | 63 | 100.0% | 94%-100% | 15.2 | 4.6 |
| scheduling | fixture | 63 | 100.0% | 94%-100% | 9.0 | 2.2 |
| data | fixture | 63 | 100.0% | 94%-100% | 9.0 | 2.2 |
| ambiguous | fixture | 63 | 100.0% | 94%-100% | 14.0 | 4.7 |
| contradictory | fixture | 62 | 100.0% | 94%-100% | 14.3 | 5.3 |
| long_horizon | fixture | 62 | 100.0% | 94%-100% | 10.4 | 3.4 |
| tool_failure | fixture | 62 | 100.0% | 94%-100% | 10.0 | 24.2 |
| adversarial | fixture | 62 | 100.0% | 94%-100% | 15.0 | 5.1 |
| context_switch | fixture | 62 | 100.0% | 94%-100% | 10.9 | 2.5 |
| resource | fixture | 62 | 100.0% | 94%-100% | 9.4 | 2.4 |
| memory | fixture | 62 | 100.0% | 94%-100% | 9.3 | 2.2 |
| recovery | simulated | 62 | 100.0% | 94%-100% | 13.2 | 5.3 |

Asked when it should (ambiguous or conflicting): 125/125. Asked when it should not: 0/813 (the unnecessary-clarification rate).
Verification, on runs with a known answer: caught 62 wrong first answers, passed 0 wrong ones, rejected 0 right ones (of 438).
Recovered 62/62 recovery scenarios (simulated model). The Prompt agent did not run: it refines instructions only for a model, and these runs allowed none.

## What each mechanism buys (fixture ablations)

| arm | success | asked when needed | asked when not | recovery |
|---|---|---|---|---|
| full | 100.0% | 125/125 | 0/813 | 62/62 |
| no-recovery | 93.8% | 125/125 | 0/813 | 0/62 |
| no-decomposition | 93.8% | 125/125 | 0/813 | 62/62 |
| never-ask | 87.5% | 62/125 | 0/813 | 62/62 |
| no-critic | 91.3% | 125/125 | 0/813 | 62/62 |

| arm | long_horizon | recovery | ambiguous | contradictory | adversarial |
|---|---|---|---|---|---|
| full | 100% | 100% | 100% | 100% | 100% |
| no-recovery | 100% | 0% | 100% | 100% | 100% |
| no-decomposition | 0% | 100% | 100% | 100% | 100% |
| never-ask | 100% | 100% | 0% | 100% | 100% |
| no-critic | 100% | 100% | 100% | 100% | 61% |

## Held out: phrasings the reader was not tuned on (fixture)

The development suite above was written with the kernel and the kernel was tuned against it, so its score shows that the bugs it exposed are fixed, not how well the reading generalises. These two sets measure that:

| set | success | 95% CI | asked when needed | asked when not | wrong answers marked verified |
|---|---|---|---|---|---|
| v1 (used to fix the reader after its first run) | 98/98 = 100.0% | 96%-100% | 12/12 | 0/86 | 0 |
| v2 (never tuned on) | 13/88 = 14.8% | 9%-24% | 3/11 | 8/77 | 0 |

Where the reading fails, the kernel asks or says it needs a model; it does not hand over a wrong answer as checked.


## The kernel's own forecasts (fixture)

818 forecasts; on the last 246, held out from the refit: Brier 0.1861 as forecast, 0.0001 after the correction fitted on the first 70%. Every one of those runs succeeded, so the correction only learned to forecast success: it shows the raw forecasts were too cautious on these fixtures, nothing about calibration where tasks fail.

## The scheduler (simulated work: real scheduler, sleeps for work)

8 random task graphs of 40 tasks, log-normal durations (median 12 ms). Speedup over one worker:

| workers | makespan ms | speedup | 95% CI | graph's own limit |
|---|---|---|---|---|
| 1 | 683 | 1.01x | 1.00-1.02 | 7.15x |
| 2 | 341 | 2.02x | 2.01-2.03 | 7.15x |
| 4 | 170 | 4.05x | 4.03-4.07 | 7.15x |
| 8 | 96 | 7.23x | 6.85-7.58 | 7.15x |
| 12 | 93 | 7.59x | 6.85-8.37 | 7.15x |
| 16 | 95 | 7.50x | 6.69-8.37 | 7.15x |
| 20 | 96 | 7.35x | 6.78-8.00 | 7.15x |

Critical-path priority vs first-in-first-out at 3 workers: 228 ms vs 242 ms. Orchestration overhead: 0.10 ms per task.

## The router (simulated arms)

Three arms with fixed hidden success rates, latencies and costs; best by utility: sim:mid. Over 400 rounds Thompson sampling chose it 54% of the time in the last quarter; cumulative regret 25.5 vs 37.4 for random choice.

## Live

Not run. The comparisons above say nothing about real models; `mayank benchmark --live N` runs N.

## What this does not show

- Anything about real people: no person was involved.
- Anything about open-ended tasks (writing, research, code) beyond the honest offline answer and retrieval checks.
- That MAYANK beats using a model directly: no such comparison was run here except `--live`, on calculations.
