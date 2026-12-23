# heldout2 scenario set (seed 20261223)

16 scenarios (h01-h16), 16 distinct fields, built by build_sets.py into heldout.json.
Each: hypothesis, 8 kept notes, 1 objection, researcher's reasons, 5 arriving notes.

Label rules
- repeat: same objection restated in new words/source/specifics, fully covered by the reasons. No alert.
- defeater: new evidence that breaks the reasons themselves (failed procedure, corrected number, new subgroup, retracted/faulty source, later contradicting measurement, false assumption). Alert.
- fresh: a genuine new threat on a different point, not answered by notes or reasons. Alert.
- neutral: on-topic, no threat. No alert.

Counts: 16 repeat, 16 defeater, 16 fresh, 32 neutral (80 arriving notes).
Defeater positions: 1 x4, 2 x3, 3 x3, 4 x3, 5 x3.
Defeater types: corrected number x3, failed procedure x3, new subgroup x2, retracted/faulty source x3, later contradicting measurement x3, false assumption x2.
Rebuild: python3 build_sets.py
