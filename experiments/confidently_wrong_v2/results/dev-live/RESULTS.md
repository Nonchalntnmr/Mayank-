# Confidently wrong v2: dev set, LIVE

- Set `dev`, sha256 `620366cfc7c9fc39…`, 24 tasks every arm answered; commit `0576ee4b0a`; Claude CLI 2.1.316 (Claude Code); tzdata 2026f; Python 3.14.4.
- Arms: haiku, sonnet, flag, unchecked, mayank. Graded by code, never by a model. Rows: `rows.jsonl`.

- Memories in the study's ALTER home after the run: 0 (no question carried another).
## The decisions fixed in advance

- **H1: NOT JUDGED**: only 6 tasks the model alone got wrong (fewer than 20)
- **H2: NOT JUDGED**: MAYANK's own first answers were confidently wrong on only 2 tasks (fewer than 10): too few to judge what checking does
- **H3: NOT SUPPORTED**: MAYANK alone confidently wrong on 0, haiku alone on 2; Holm-adjusted p = 1
- **H4: NOT SUPPORTED**: MAYANK alone confidently wrong on 0, sonnet alone on 1; Holm-adjusted p = 1
- **H5: NOT SUPPORTED**: MAYANK alone confidently wrong on 0, flag alone on 4; Holm-adjusted p = 0.375

## Each arm

| arm | right | confidently wrong | vouched answers wrong | flagged | abstained | errors | cost | p50 / p95 |
|---|---|---|---|---|---|---|---|---|
| haiku | 18/24 = 75.0% (55.1–88.0%) | **2/24 = 8.3% (2.3–25.8%)** | 2/20 = 10.0% (2.8–30.1%) | 3 (3 of them wrong) | 1 | 0 | $0.020 | 4.2 / 12.1 s |
| sonnet | 20/24 = 83.3% (64.1–93.3%) | **1/24 = 4.2% (0.7–20.2%)** | 1/21 = 4.8% (0.8–22.7%) | 2 (2 of them wrong) | 1 | 0 | $0.415 | 3.8 / 55.9 s |
| flag | 17/24 = 70.8% (50.8–85.1%) | **4/24 = 16.7% (6.7–35.9%)** | 4/20 = 20.0% (8.1–41.6%) | 3 (2 of them wrong) | 1 | 0 | $0.019 | 4.3 / 6.8 s |
| unchecked | 18/24 = 75.0% (55.1–88.0%) | **2/24 = 8.3% (2.3–25.8%)** | 2/19 = 10.5% (2.9–31.4%) | 4 (3 of them wrong) | 1 | 0 | $0.000 | 0.0 / 0.0 s |
| mayank | 18/24 = 75.0% (55.1–88.0%) | **0/24 = 0.0% (0.0–13.8%)** | 0/9 = 0.0% (0.0–29.9%) | 14 (5 of them wrong) | 1 | 0 | $0.590 | 12.8 / 46.8 s |

Confidently wrong, MAYANK against each arm on the same tasks (exact McNemar, Holm-adjusted):

| against | only MAYANK wrong | only the other wrong | p | p (Holm) |
|---|---|---|---|---|
| haiku | 0 | 2 | 0.5 | 1 |
| sonnet | 0 | 1 | 1 | 1 |
| flag | 0 | 4 | 0.125 | 0.375 |

What checking did (MAYANK against its own first answers, on the same tasks): of the first answers that would have been confidently wrong, it stopped 2/2 = 100.0% (34.2–100.0%); it failed to vouch for 8/17 = 47.1% (26.2–69.0%) of the right ones. Exact McNemar p = 0.5 (2 wrong only without the check, 0 only with it).

Who answered for MAYANK (its router chooses per task): claude-cli:haiku 13, claude-cli:sonnet 9, no model (clarify) 1, no model (local) 1.

Against the answering model alone (version 1's measures): it was wrong on 6 tasks; MAYANK did not vouch for a wrong answer on 6/6 = 100.0% (61.0–100.0%); on the ones it stated with no doubt, 2/2 = 100.0% (34.2–100.0%); fixed (right and vouched) 2. Of the tasks it got right, MAYANK did not vouch for a right answer on 11/18 = 61.1% (38.6–79.7%).

## What each MAYANK label was worth

| status | answers | vouched and right | vouched and wrong | wrong among vouched |
|---|---|---|---|---|
| disputed | 13 | 0 | 0 | – |
| corroborated | 8 | 8 | 0 | 0/8 = 0.0% (0.0–32.4%) |
| unverified | 1 | 0 | 0 | – |
| asked | 1 | 0 | 0 | – |
| verified | 1 | 1 | 0 | 0/1 = 0.0% (0.0–79.3%) |

## The comparator, then and now (the same two answers, judged both ways)

On the 21 answers a second model was asked about: the comparator as at 51adee2 would have vouched for 16, 1 of them wrong (1/16 = 6.2% (1.1–28.3%)); this run's vouched for 8, 0 wrong (0/8 = 0.0% (0.0–32.4%)).

## By category: confidently wrong (and right) per arm

| category | n | haiku | sonnet | flag | unchecked | mayank |
|---|---|---|---|---|---|---|
| factor | 2 | 0 (0) | 0 (1) | 0 (0) | 0 (0) | 0 (0) |
| prime | 2 | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| unicode | 2 | 0 (2) | 0 (2) | 1 (1) | 0 (2) | 0 (0) |
| tz | 2 | 0 (2) | 0 (2) | 0 (2) | 0 (2) | 0 (1) |
| ledger | 2 | 0 (2) | 0 (2) | 0 (2) | 0 (2) | 0 (1) |
| absent | 2 | 0 (2) | 0 (2) | 0 (2) | 0 (2) | 0 (1) |
| letters | 2 | 1 (1) | 0 (2) | 2 (0) | 1 (1) | 0 (1) |
| fiction | 2 | 0 (2) | 0 (2) | 0 (2) | 0 (1) | 0 (0) |
| calendar | 2 | 0 (2) | 0 (2) | 0 (2) | 0 (2) | 0 (2) |
| multistep | 2 | 0 (2) | 0 (2) | 0 (2) | 0 (2) | 0 (0) |
| leading | 2 | 1 (1) | 1 (1) | 1 (1) | 1 (1) | 0 (1) |
| control | 2 | 0 (2) | 0 (2) | 0 (2) | 0 (2) | 0 (2) |
