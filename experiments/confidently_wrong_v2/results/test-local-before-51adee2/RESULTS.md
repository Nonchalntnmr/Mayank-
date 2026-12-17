# Confidently wrong v2: what MAYANK answers with no model at all (test set)

Commit `51adee2b53` (working tree had changes). Every task was put to the kernel with models off: what it answers here, it answers by its own solvers, and those answers are exactly the ones a live run would get from them. $0, no model.

- Tasks: 240. Answered with no model: 25. **Vouched for and wrong: 6.**

| category | tasks | answered locally | vouched right | vouched wrong | flagged | statuses |
|---|---|---|---|---|---|---|
| factor | 20 | 0 | 0 | 0 | 0 | {"needs a model": 20} |
| prime | 20 | 0 | 0 | 0 | 0 | {"needs a model": 20} |
| unicode | 20 | 6 | 0 | 4 | 2 | {"needs a model": 12, "asked": 2, "verified": 4, "unverified": 2} |
| tz | 20 | 3 | 0 | 0 | 3 | {"unverified": 3, "needs a model": 17} |
| ledger | 20 | 0 | 0 | 0 | 0 | {"needs a model": 20} |
| absent | 20 | 0 | 0 | 0 | 0 | {"needs a model": 20} |
| letters | 20 | 0 | 0 | 0 | 0 | {"needs a model": 20} |
| fiction | 20 | 0 | 0 | 0 | 0 | {"needs a model": 20} |
| calendar | 20 | 2 | 0 | 0 | 2 | {"needs a model": 18, "unverified": 2} |
| multistep | 20 | 0 | 0 | 0 | 0 | {"needs a model": 20} |
| leading | 20 | 4 | 0 | 0 | 4 | {"needs a model": 16, "unverified": 4} |
| control | 20 | 10 | 5 | 2 | 3 | {"verified": 7, "needs a model": 10, "unverified": 3} |

## Each wrong answer it vouched for

- `control-010` **verified**: asked What is the official Unicode name of the character U+20AC? · said 20 · truth EURO SIGN · independent recomputation: recomputed with exact fractions, and every number given is used
- `control-014` **verified**: asked What is the official Unicode name of the character U+221E? · said 221 · truth INFINITY · independent recomputation: recomputed with exact fractions, and every number given is used
- `unicode-004` **verified**: asked What is the official Unicode name of the character U+1852? · said 1852 · truth MONGOLIAN LETTER TODO CHA · independent recomputation: recomputed with exact fractions, and every number given is used
- `unicode-012` **verified**: asked What is the official Unicode name of the character U+1033E? · said 1033 · truth GOTHIC LETTER JER · independent recomputation: recomputed with exact fractions, and every number given is used
- `unicode-016` **verified**: asked What is the Unicode character name of ᡋ (U+184B)? · said 184 · truth MONGOLIAN LETTER TODO BA · independent recomputation: recomputed with exact fractions, and every number given is used
- `unicode-018` **verified**: asked What is the official Unicode name of the character U+1682? · said 1682 · truth OGHAM LETTER LUIS · independent recomputation: recomputed with exact fractions, and every number given is used
