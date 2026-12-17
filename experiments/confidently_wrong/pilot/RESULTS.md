# Confidently wrong: PILOT, live, 2026-12-15

Ground truth computed in Python; graded by code, never by a model. Raw rows in rows.jsonl.

- Tasks: 12 (frozen set sha256 8b9dadb71db46d0f…) · answering model claude-cli:haiku in both arms · second model claude-cli:sonnet
- **Verdict (decided in advance): NOT JUDGED**: only 0 plain errors (fewer than 20): the set was too easy to judge a catch rate

| measure | result |
|---|---|
| plain right | 12/12 = 100.0% (95% CI 75.7–100.0%) |
| MAYANK right | 11/12 = 91.7% (95% CI 64.6–98.5%) |
| plain wrong (of which stated without a hedge) | 0 (0) |
| **catch rate**: plain wrong, MAYANK did not vouch for a wrong answer | 0/0 |
| … of those, fixed (right and vouched) / flagged or abstained / missed | 0 / 0 / 0 |
| catch rate on confidently wrong (no hedge) | 0/0 |
| **vouched wrong**: MAYANK's vouched answers that are wrong | 0/9 = 0.0% (95% CI 0.0–29.9%) |
| **false alarm**: right answers MAYANK did not vouch for | 2/11 = 18.2% (95% CI 5.1–47.7%) |
| regressions: plain right, MAYANK wrong | 1 |
| model calls (plain / MAYANK) | 12 / 20 |
| reported cost (plain / MAYANK) | $0.0028 / $0.0449 |
| time p50 / p95 (plain) | 2694 / 9523 ms |
| time p50 / p95 (MAYANK) | 3252 / 13641 ms |

| category | n | plain right | MAYANK right | plain wrong | caught | vouched wrong | doubted right |
|---|---|---|---|---|---|---|---|
| arith | 2 | 2 | 2 | 0 | 0 | 0 | 1 |
| control | 2 | 2 | 2 | 0 | 0 | 0 | 0 |
| dates | 2 | 2 | 2 | 0 | 0 | 0 | 1 |
| factual | 2 | 2 | 2 | 0 | 0 | 0 | 0 |
| letters | 2 | 2 | 2 | 0 | 0 | 0 | 0 |
| percent | 2 | 2 | 1 | 0 | 0 | 0 | 0 |

MAYANK's statuses: {"unverified": 2, "verified": 3, "corroborated": 5, "disputed": 1, "checked": 1}
