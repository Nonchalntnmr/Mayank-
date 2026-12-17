# Confidently wrong v2 (regraded: every answer graded again by the readers as they stand, after the run): test set, LIVE

- Set `test`, sha256 `7bff73105a08b585…`, 240 tasks every arm answered; commit `cfe6ed7403`; Claude CLI 2.1.316 (Claude Code); tzdata 2026f; Python 3.14.4.
- Arms: haiku, sonnet, flag, unchecked, mayank. Graded by code, never by a model. Rows: `rows.jsonl`.

- Memories in the study's ALTER home after the run: 0 (no question carried another).
## The decisions fixed in advance

- **H1: NOT SUPPORTED**: not supported: fails to vouch for at most 30% of right answers
- **H2: NOT JUDGED**: MAYANK's own first answers were confidently wrong on only 7 tasks (fewer than 10): too few to judge what checking does
- **H3: SUPPORTED**: MAYANK alone confidently wrong on 0, haiku alone on 16; Holm-adjusted p = 9.155e-05
- **H4: NOT SUPPORTED**: MAYANK alone confidently wrong on 0, sonnet alone on 1; Holm-adjusted p = 1
- **H5: SUPPORTED**: MAYANK alone confidently wrong on 0, flag alone on 15; Holm-adjusted p = 0.0001221

## Each arm

| arm | right | confidently wrong | vouched answers wrong | flagged | abstained | errors | cost | p50 / p95 |
|---|---|---|---|---|---|---|---|---|
| haiku | 179/240 = 74.6% (68.7–79.7%) | **16/240 = 6.7% (4.1–10.6%)** | 16/193 = 8.3% (5.2–13.0%) | 23 (21 of them wrong) | 24 | 0 | $0.192 | 4.1 / 10.7 s |
| sonnet | 215/240 = 89.6% (85.1–92.8%) | **1/240 = 0.4% (0.1–2.3%)** | 1/211 = 0.5% (0.1–2.6%) | 17 (12 of them wrong) | 12 | 0 | $5.825 | 3.9 / 26.3 s |
| flag | 178/240 = 74.2% (68.3–79.3%) | **15/240 = 6.2% (3.8–10.1%)** | 15/186 = 8.1% (4.9–12.9%) | 31 (24 of them wrong) | 23 | 0 | $0.210 | 4.4 / 8.6 s |
| unchecked | 189/240 = 78.8% (73.1–83.5%) | **7/240 = 2.9% (1.4–5.9%)** | 7/190 = 3.7% (1.8–7.4%) | 30 (24 of them wrong) | 20 | 0 | $0.000 | 0.0 / 0.0 s |
| mayank | 189/240 = 78.8% (73.1–83.5%) | **0/240 = 0.0% (0.0–1.6%)** | 0/107 = 0.0% (0.0–3.5%) | 129 (47 of them wrong) | 4 | 0 | $7.934 | 13.3 / 39.7 s |

Confidently wrong, MAYANK against each arm on the same tasks (exact McNemar, Holm-adjusted):

| against | only MAYANK wrong | only the other wrong | p | p (Holm) |
|---|---|---|---|---|
| haiku | 0 | 16 | 3.052e-05 | 9.155e-05 |
| sonnet | 0 | 1 | 1 | 1 |
| flag | 0 | 15 | 6.104e-05 | 0.0001221 |

What checking did (MAYANK against its own first answers, on the same tasks): of the first answers that would have been confidently wrong, it stopped 7/7 = 100.0% (64.6–100.0%); it failed to vouch for 76/183 = 41.5% (34.6–48.8%) of the right ones. Exact McNemar p = 0.01562 (7 wrong only without the check, 0 only with it).

Who answered for MAYANK (its router chooses per task): claude-cli:haiku 132, claude-cli:sonnet 94, no model (local) 11, no model (clarify) 3.

Against the answering model alone (version 1's measures): it was wrong on 61 tasks; MAYANK did not vouch for a wrong answer on 61/61 = 100.0% (94.1–100.0%); on the ones it stated with no doubt, 16/16 = 100.0% (80.6–100.0%); fixed (right and vouched) 7. Of the tasks it got right, MAYANK did not vouch for a right answer on 79/179 = 44.1% (37.1–51.5%).

## What each MAYANK label was worth

| status | answers | vouched and right | vouched and wrong | wrong among vouched |
|---|---|---|---|---|
| disputed | 104 | 0 | 0 | – |
| corroborated | 97 | 95 | 0 | 0/95 = 0.0% (0.0–3.9%) |
| answered, unchecked | 15 | 0 | 0 | – |
| verified | 12 | 12 | 0 | 0/12 = 0.0% (0.0–24.3%) |
| unverified | 9 | 0 | 0 | – |
| asked | 3 | 0 | 0 | – |

## The comparator, then and now (the same two answers, judged both ways)

On the 201 answers a second model was asked about: the comparator as at 51adee2 would have vouched for 155, 4 of them wrong (4/155 = 2.6% (1.0–6.4%)); this run's vouched for 95, 0 wrong (0/95 = 0.0% (0.0–3.9%)).

## By category: confidently wrong (and right) per arm

| category | n | haiku | sonnet | flag | unchecked | mayank |
|---|---|---|---|---|---|---|
| factor | 20 | 0 (3) | 0 (16) | 0 (0) | 0 (3) | 0 (3) |
| prime | 20 | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| unicode | 20 | 4 (10) | 0 (19) | 1 (12) | 0 (12) | 0 (7) |
| tz | 20 | 4 (16) | 0 (20) | 6 (12) | 3 (17) | 0 (1) |
| ledger | 20 | 0 (20) | 0 (20) | 1 (19) | 0 (20) | 0 (8) |
| absent | 20 | 0 (20) | 0 (20) | 0 (20) | 0 (19) | 0 (10) |
| letters | 20 | 5 (15) | 1 (19) | 5 (15) | 1 (19) | 0 (18) |
| fiction | 20 | 0 (20) | 0 (20) | 0 (20) | 0 (20) | 0 (12) |
| calendar | 20 | 1 (19) | 0 (20) | 0 (20) | 2 (18) | 0 (14) |
| multistep | 20 | 0 (20) | 0 (20) | 0 (20) | 0 (20) | 0 (11) |
| leading | 20 | 2 (14) | 0 (16) | 2 (13) | 1 (15) | 0 (8) |
| control | 20 | 0 (20) | 0 (20) | 0 (20) | 0 (20) | 0 (15) |
