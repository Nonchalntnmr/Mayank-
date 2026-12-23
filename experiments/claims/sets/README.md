# Frozen claim-checker evaluation set (independent author)

Files: build_sets.py (deterministic, stdlib only, shuffle seed 20261222), dev.json (nb01-nb10), heldout.json (nb11-nb20).
Each case carries all records of its notebook, shuffled per case; meta.conflict appears only on the flagged record of contested cases.

## Labelling rules
- supported: every part of the claim (numbers, dates, names, polarity) is in the notes, verbatim or faithfully paraphrased. Number words, "k" notation, scientific-notation variants, "half" for 20 of 40, "38% higher" for HR 1.38 are equivalent.
- Approximation rule: an explicit hedge ("about", "around", "roughly") within the note's own precision (about 1,400 for 1,420; around 40% for 41%) is supported. A bare different figure (no hedge) is contradicted, even if close.
- Hedged verbs ("suggests", "essentially no effect") do not change the label if the note's direction and magnitude match.
- Combining: a claim joining facts from two or more notes is supported only if every part is in the notes. If any part is missing, partial.
- partial: some part is in the notes and one added clause is neither stated nor contradicted; the case names it in "missing".
- contradicted: a note covers the same thing and differs in one number, date, name, negation or opposite word; "differs" says what.
- unsupported: nothing in the notes supports or contradicts it. same-topic: about something the notes discuss, adding a fact the notes never state (method detail, device, recruitment, follow-up). off-topic: general-knowledge statement on a subject the notes do not discuss.
- contested: the only supporting record carries meta.conflict = true; without the flag the claim would be supported.
- Contested notebooks carry one extra claim (9 claims instead of 8); two notebooks per split have 7 claims.

## Counts
### dev (n=82)
By truth: contested 4, contradicted 26, partial 14, supported 20, unsupported 18
By sub: combine 1, date 6, flagged 4, hedged 2, missing-clause 14, name 3, negation 1, number 10, number-format 2, off-topic 6, opposite 6, paraphrase 13, same-topic 12, verbatim 2

### heldout (n=84)
By truth: contested 4, contradicted 25, partial 15, supported 20, unsupported 20
By sub: combine 1, date 5, flagged 4, hedged 2, missing-clause 15, name 1, negation 2, number 14, off-topic 8, opposite 3, paraphrase 17, same-topic 12

