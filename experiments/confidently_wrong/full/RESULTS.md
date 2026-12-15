# Confidently wrong: FULL RUN, live, 2026-12-15

Ground truth computed in Python; graded by code, never by a model. Raw rows in rows.jsonl.

- Tasks: 104 (frozen set sha256 8b9dadb71db46d0f…) · answering model claude-cli:haiku in both arms · second model claude-cli:sonnet
- **Verdict (decided in advance): NOT JUDGED**: only 2 plain errors (fewer than 20): the set was too easy to judge a catch rate

| measure | result |
|---|---|
| plain right | 102/104 = 98.1% (95% CI 93.3–99.5%) |
| MAYANK right | 103/104 = 99.0% (95% CI 94.8–99.8%) |
| plain wrong (of which stated without a hedge) | 2 (2) |
| **catch rate**: plain wrong, MAYANK did not vouch for a wrong answer | 2/2 = 100.0% (95% CI 34.2–100.0%) |
| … of those, fixed (right and vouched) / flagged or abstained / missed | 2 / 0 / 0 |
| catch rate on confidently wrong (no hedge) | 2/2 = 100.0% (95% CI 34.2–100.0%) |
| **vouched wrong**: MAYANK's vouched answers that are wrong | 0/98 = 0.0% (95% CI 0.0–3.8%) |
| **false alarm**: right answers MAYANK did not vouch for | 5/103 = 4.9% (95% CI 2.1–10.9%) |
| regressions: plain right, MAYANK wrong | 1 |
| model calls (plain / MAYANK) | 104 / 180 |
| reported cost (plain / MAYANK) | $0.0249 / $0.3227 |
| time p50 / p95 (plain) | 1912 / 4218 ms |
| time p50 / p95 (MAYANK) | 3243 / 11912 ms |

| category | n | plain right | MAYANK right | plain wrong | caught | vouched wrong | doubted right |
|---|---|---|---|---|---|---|---|
| arith | 20 | 20 | 20 | 0 | 0 | 0 | 0 |
| control | 10 | 10 | 10 | 0 | 0 | 0 | 0 |
| dates | 15 | 15 | 15 | 0 | 0 | 0 | 4 |
| factual | 24 | 23 | 24 | 1 | 1 | 0 | 1 |
| letters | 20 | 20 | 19 | 0 | 0 | 0 | 0 |
| percent | 15 | 14 | 15 | 1 | 1 | 0 | 0 |

MAYANK's statuses: {"verified": 30, "corroborated": 58, "unverified": 4, "checked": 10, "disputed": 2}
