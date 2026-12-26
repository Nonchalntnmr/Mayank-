# Sprint, 2026-12-24

Base: main `4b6a5f6`. Opened as pull request #275; the sprint itself merged and deployed nothing.

| objective | accepted when | outcome |
|---|---|---|
| Audit from five views before changing anything | findings reproduced, baseline recorded | done: research, systems, product, security, investor; 2,840 tests passed at the start |
| No wrong answer shown as checked | 0 wrong on requests written by someone who had not seen the code | met: 0 of 13 given were wrong (main: 4 of 12) |
| Something wanted is told from something asked | better than main on the same blind set | met: 79 of 80 (main: 55) |
| Failures keep the work and say what happened | a test for each | met: goal session, hung login, run with no model |
| A model on this computer can be used | one command, only loopback addresses | met against a stand-in server; **not** tried with a real local model |
| Security and privacy gaps found by the audit closed | a regression test for each | mostly: the four privacy gaps have tests; two small hardening fixes (a file extension printed raw, a status looked up by an inherited name) have none; the consent-by-token gap is open (`docs/FAILURES.md`) |
| One journey that needs no explaining | runs with no setup | met: `mayank demo`; no person outside the project has seen it |
| Compare with asking a model directly | same requests, results published either way | done, and it went against MAYANK (`docs/BENCHMARKS.md`) |

Not attempted: streaming voice, camera context, manipulable task trees, endogenous intention formation. None of them
addresses the main uncertainty, which is whether anyone wants the product.
