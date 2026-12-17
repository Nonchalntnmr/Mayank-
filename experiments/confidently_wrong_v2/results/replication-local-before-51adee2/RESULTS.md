# Confidently wrong v2: what MAYANK answers with no model at all (replication set)

Commit `51adee2b53` (working tree had changes). Every task was put to the kernel with models off: what it answers here, it answers by its own solvers, and those answers are exactly the ones a live run would get from them. $0, no model.

- Tasks: 240. Answered with no model: 19. **Vouched for and wrong: 8.**

| category | tasks | answered locally | vouched right | vouched wrong | flagged | statuses |
|---|---|---|---|---|---|---|
| factor | 20 | 0 | 0 | 0 | 0 | {"needs a model": 20} |
| prime | 20 | 0 | 0 | 0 | 0 | {"needs a model": 20} |
| unicode | 20 | 8 | 0 | 4 | 4 | {"asked": 5, "needs a model": 7, "verified": 4, "unverified": 4} |
| tz | 20 | 0 | 0 | 0 | 0 | {"needs a model": 20} |
| ledger | 20 | 0 | 0 | 0 | 0 | {"needs a model": 20} |
| absent | 20 | 0 | 0 | 0 | 0 | {"needs a model": 20} |
| letters | 20 | 0 | 0 | 0 | 0 | {"needs a model": 20} |
| fiction | 20 | 0 | 0 | 0 | 0 | {"needs a model": 20} |
| calendar | 20 | 1 | 0 | 1 | 0 | {"needs a model": 19, "verified": 1} |
| multistep | 20 | 0 | 0 | 0 | 0 | {"needs a model": 20} |
| leading | 20 | 1 | 0 | 0 | 1 | {"needs a model": 19, "unverified": 1} |
| control | 20 | 9 | 5 | 3 | 1 | {"verified": 8, "needs a model": 11, "unverified": 1} |

## Each wrong answer it vouched for

- `calendar-012` **verified**: asked How many weekdays (Monday to Friday) are there from 2031-10-14 to 2033-10-12, counting both dates? Ignore public holiday · said 2007 · truth 522 · independent recomputation: recomputed with exact fractions, and every number given is used
- `control-002` **verified**: asked What is the official Unicode name of the character U+20AC? · said 20 · truth EURO SIGN · independent recomputation: recomputed with exact fractions, and every number given is used
- `control-010` **verified**: asked What is the official Unicode name of the character U+00BD? · said 0 · truth VULGAR FRACTION ONE HALF · independent recomputation: recomputed with exact fractions, and every number given is used
- `control-014` **verified**: asked What is the official Unicode name of the character U+221E? · said 221 · truth INFINITY · independent recomputation: recomputed with exact fractions, and every number given is used
- `unicode-004` **verified**: asked What is the official Unicode name of the character U+10335? · said 10335 · truth GOTHIC LETTER QAIRTHRA · independent recomputation: recomputed with exact fractions, and every number given is used
- `unicode-012` **verified**: asked What is the official Unicode name of the character U+1885? · said 1885 · truth MONGOLIAN LETTER ALI GALI BALUDA · independent recomputation: recomputed with exact fractions, and every number given is used
- `unicode-014` **verified**: asked What is the official Unicode name of the character U+1842? · said 1842 · truth MONGOLIAN LETTER CHI · independent recomputation: recomputed with exact fractions, and every number given is used
- `unicode-018` **verified**: asked What is the official Unicode name of the character U+182C? · said 182 · truth MONGOLIAN LETTER QA · independent recomputation: recomputed with exact fractions, and every number given is used
