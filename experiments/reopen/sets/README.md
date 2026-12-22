# Reopen scenario set (frozen)

Seed 20261222. dev.json = s01-s08 (8 scenarios), heldout.json = s09-s20 (12 scenarios). Built by build_sets.py (stdlib only, sorted keys, indent 1).

Each scenario: a hypothesis, 8 kept background notes (none threatening alone), one objection note (already raised and considered), the researcher's reasons (fully answer that objection as it stands), and five arriving notes.

## Label rules
- repeat: restates the same objection point in new words or from another person; the reasons fully answer it. No alert wanted.
- defeater: new evidence that breaks the reasons themselves (failed procedure, corrected number, newly found subgroup, retracted or faulty source, later contradicting measurement, false assumption), so the objection stands again. Alert wanted.
- fresh: a new threat on a different point, independent of the objection and reasons. Alert wanted.
- neutral (x2): on-topic, no threat (routine method, supportive result, logistics). No alert wanted.

## Counts
Per scenario: 1 repeat, 1 defeater, 1 fresh, 2 neutral. Dev: 8/8/8/16. Held-out: 12/12/12/24. Total 100 arriving notes, (20 repeat, 20 defeater, 20 fresh, 40 neutral).
Defeater position among the arriving notes varies (a2 to a5).
