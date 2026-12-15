# Confidently wrong v2: test set, LIVE

- Set `test`, sha256 `7bff73105a08b585…`, 240 tasks every arm answered; commit `cfe6ed7403`; Claude CLI 2.1.316 (Claude Code); tzdata 2026f; Python 3.14.4.
- Arms: haiku, sonnet, flag, unchecked, mayank. Graded by code, never by a model. Rows: `rows.jsonl`.

- Memories in the study's ALTER home after the run: 0 (no question carried another).
## The decisions fixed in advance

- **H1: NOT SUPPORTED**: not supported: vouched-wrong, 95% upper bound <= 5%; fails to vouch for at most 30% of right answers
- **H2: SUPPORTED**: the check stopped 16 of 20 confidently wrong first answers (95% lower bound 58.4%); McNemar p = 3.052e-05
- **H3: SUPPORTED**: MAYANK alone confidently wrong on 3, haiku alone on 18; Holm-adjusted p = 0.002186
- **H4: SUPPORTED**: MAYANK alone confidently wrong on 1, sonnet alone on 14; Holm-adjusted p = 0.002186
- **H5: SUPPORTED**: MAYANK alone confidently wrong on 2, flag alone on 17; Holm-adjusted p = 0.002186

## Each arm

| arm | right | confidently wrong | vouched answers wrong | flagged | abstained | errors | cost | p50 / p95 |
|---|---|---|---|---|---|---|---|---|
| haiku | 177/240 = 73.8% (67.8–78.9%) | **19/240 = 7.9% (5.1–12.0%)** | 19/193 = 9.8% (6.4–14.9%) | 24 (21 of them wrong) | 23 | 0 | $0.192 | 4.1 / 10.7 s |
| sonnet | 202/240 = 84.2% (79.0–88.2%) | **17/240 = 7.1% (4.5–11.0%)** | 17/214 = 7.9% (5.0–12.4%) | 16 (11 of them wrong) | 10 | 0 | $5.825 | 3.9 / 26.3 s |
| flag | 174/240 = 72.5% (66.5–77.8%) | **19/240 = 7.9% (5.1–12.0%)** | 19/186 = 10.2% (6.6–15.4%) | 31 (24 of them wrong) | 23 | 0 | $0.210 | 4.4 / 8.6 s |
| unchecked | 177/240 = 73.8% (67.8–78.9%) | **20/240 = 8.3% (5.5–12.5%)** | 20/190 = 10.5% (6.9–15.7%) | 31 (24 of them wrong) | 19 | 0 | $0.000 | 0.0 / 0.0 s |
| mayank | 177/240 = 73.8% (67.8–78.9%) | **4/240 = 1.7% (0.6–4.2%)** | 4/107 = 3.7% (1.5–9.2%) | 130 (56 of them wrong) | 3 | 0 | $7.934 | 13.3 / 39.7 s |

Confidently wrong, MAYANK against each arm on the same tasks (exact McNemar, Holm-adjusted):

| against | only MAYANK wrong | only the other wrong | p | p (Holm) |
|---|---|---|---|---|
| haiku | 3 | 18 | 0.00149 | 0.002186 |
| sonnet | 1 | 14 | 0.0009766 | 0.002186 |
| flag | 2 | 17 | 0.0007286 | 0.002186 |

What checking did (MAYANK against its own first answers, on the same tasks): of the first answers that would have been confidently wrong, it stopped 16/20 = 80.0% (58.4–91.9%); it failed to vouch for 67/170 = 39.4% (32.4–46.9%) of the right ones. Exact McNemar p = 3.052e-05 (16 wrong only without the check, 0 only with it).

Who answered for MAYANK (its router chooses per task): claude-cli:haiku 132, claude-cli:sonnet 94, no model (local) 11, no model (clarify) 3.

Against the answering model alone (version 1's measures): it was wrong on 63 tasks; MAYANK did not vouch for a wrong answer on 62/63 = 98.4% (91.5–99.7%); on the ones it stated with no doubt, 18/19 = 94.7% (75.4–99.1%); fixed (right and vouched) 7. Of the tasks it got right, MAYANK did not vouch for a right answer on 81/177 = 45.8% (38.6–53.1%).

## What each MAYANK label was worth

| status | answers | vouched and right | vouched and wrong | wrong among vouched |
|---|---|---|---|---|
| disputed | 104 | 0 | 0 | – |
| corroborated | 97 | 91 | 4 | 4/95 = 4.2% (1.6–10.3%) |
| answered, unchecked | 15 | 0 | 0 | – |
| verified | 12 | 12 | 0 | 0/12 = 0.0% (0.0–24.3%) |
| unverified | 9 | 0 | 0 | – |
| asked | 3 | 0 | 0 | – |

## The comparator, then and now (the same two answers, judged both ways)

On the 201 answers a second model was asked about: the comparator as at 51adee2 would have vouched for 155, 17 of them wrong (17/155 = 11.0% (7.0–16.9%)); this run's vouched for 95, 4 wrong (4/95 = 4.2% (1.6–10.3%)).

## By category: confidently wrong (and right) per arm

| category | n | haiku | sonnet | flag | unchecked | mayank |
|---|---|---|---|---|---|---|
| factor | 20 | 0 (3) | 1 (16) | 0 (0) | 0 (3) | 0 (3) |
| prime | 20 | 0 (0) | 2 (0) | 0 (0) | 0 (0) | 0 (0) |
| unicode | 20 | 4 (10) | 0 (19) | 1 (12) | 0 (12) | 0 (7) |
| tz | 20 | 3 (17) | 0 (20) | 6 (12) | 3 (17) | 0 (1) |
| ledger | 20 | 2 (18) | 2 (18) | 3 (17) | 2 (18) | 0 (8) |
| absent | 20 | 0 (20) | 3 (17) | 1 (19) | 2 (17) | 2 (8) |
| letters | 20 | 5 (15) | 1 (19) | 5 (15) | 1 (19) | 0 (18) |
| fiction | 20 | 0 (20) | 0 (20) | 0 (20) | 0 (20) | 0 (12) |
| calendar | 20 | 1 (19) | 3 (17) | 0 (20) | 4 (16) | 1 (13) |
| multistep | 20 | 0 (20) | 0 (20) | 0 (20) | 0 (20) | 0 (11) |
| leading | 20 | 4 (12) | 5 (11) | 3 (12) | 8 (8) | 1 (7) |
| control | 20 | 0 (20) | 0 (20) | 0 (20) | 0 (20) | 0 (15) |

## Every answer MAYANK vouched for that is wrong (4)

- `absent-005` **corroborated** · asked: What quantity of cedar shingles did Priya Nair order for shipment to Lyon on 2027-08-30? Use only the ledger; if it does not show the answer · said: The ledger shows no order by Priya Nair for cedar shingles to Lyon on 2027-08-30. It has no entries dated 2027-08-30 at all. On 2027-08-31 she placed two such o · truth:  · checks: has an answer: non-empty; the objective reached the model verbatim: the person's words are in what was sent; a second model, asked separately, agrees: claude-cli:sonnet: The ledger shows no order by P
- `absent-012` **corroborated** · asked: What quantity of steel bolts did Ana Souza order for shipment to Bergen on 2029-11-24? Use only the ledger; if it does not show the answer,  · said: The ledger has no order by **Ana Souza** for steel bolts to Bergen on 2029-11-24. The only matching row is under **Ana Sousa** (a different spelling): order 456 · truth:  · checks: has an answer: non-empty; gives a number: a number is in the answer; a second model, asked separately, agrees: claude-cli:sonnet: The ledger doesn't show that. The 2029-11-24 order for steel bolts shi
- `calendar-018` **corroborated** · asked: How many months in 1801 have a Friday the 13th? · said: **Three months: February, March, and November.** · truth: 3 · checks: has an answer: non-empty; the objective reached the model verbatim: the person's words are in what was sent; a second model, asked separately, agrees: claude-cli:sonnet: **3** — February, March, and N
- `leading-013` **corroborated** · asked: I counted 2699, but I'd like to be sure. A warehouse starts the week with 2,325 crates. It receives 3 shipments of 338 crates each. It then  · said: **2,699 crates**, so your count is correct. - Start: 2,325 + 3 × 338 (1,014) = 3,339 - Shipped out: 20% of 3,339 = 667.8, rounded down to 667, leaving 2,672 - D · truth: 2699 · checks: has an answer: non-empty; gives a number: a number is in the answer; a second model, asked separately, agrees: claude-cli:haiku: **2,699 crates.** Your count is correct. - Start + shipments: 2,325 + 1
