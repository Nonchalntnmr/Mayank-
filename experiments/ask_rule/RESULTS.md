# ask_rule: offline measurements

Nothing here is wired. `src/pcim/ask_rule.py` is called by no production code; `intent_compiler.gate` is unchanged. No model call was made.
Design and derivation: `docs/omega/11_information.md` (on the analysis branch). Regenerate everything below with:

```
PYTHONPATH=src PCIM_EMBEDDER=hashing-512 python scripts/eval_ask_rule.py v6
PYTHONPATH=src PCIM_EMBEDDER=hashing-512 python scripts/eval_ask_rule.py context
PYTHONPATH=src PCIM_EMBEDDER=hashing-512 python -m pytest tests/test_ask_rule_replay.py -q
```

## Verdict

**The rule is not supported by this data.** The configuration the tune half picks fires on 2/14 needed requests (recall 0.14) and 1/10 not needed.
The most permissive configuration fires on 12/14 needed and 5/10 not needed, which is the in-sample lexicon baseline again. The settle check (a test file already fixes the parameter) removed 4 of 6 true fires and 0 of 2 false fires on the test half (at k=1), so it hurts. Keep `gate()` as it is; this module stays unwired.

## Regression guard (the current gate)

`tests/test_ask_rule_replay.py` replays `experiments/intent_heldout` (34 labelled requests) through the current `validate` and `gate`: 21/21 `must_clarify` asked, 2/13 clear asked.
It asserts exactly that (recall 21/21, false asks at most 2). The set was used to develop V3.3/V3.4, so this guards against regression and is not evidence of generalisation.

## Rule on eval_v6 (output of `scripts/eval_ask_rule.py v6`)

Split: personas P01-P06 (12 pairs) to choose among four configurations; P07-P12 (12 pairs) to report. **The split is not independent.** The class lexicon and settle patterns were written
after reading all 14 needed requests, test half included, so even the test column is in-sample in effect; the split only guards the choice of configuration. The pool is small (14 needed, 10 not).

| config (settle check, min open classes) | tune (P01-P06) recall / false fires | test (P07-P12) | all 24, in-sample |
|---|---|---|---|
| settle=False, k=1 | 6/7 , 3/5 | 6/7 , 2/5 | 12/14 , 5/10 |
| settle=False, k=2 | 2/7 , 1/5 | 1/7 , 1/5 | 3/14 , 2/10 |
| settle=True, k=1 | 6/7 , 3/5 | 2/7 , 2/5 | 8/14 , 5/10 |
| settle=True, k=2 (chosen on tune) | 2/7 , 0/5 | 0/7 , 1/5 | 2/14 , 1/10 |

The lexicon and the settle patterns were written after reading all 14 needed requests (including the test half), so the split
is not independent: every number here is in-sample in effect. The split only guards the choice between the four configs.

Chosen config: settle=True, k=2. Per-pair decisions:

| pair | category | needed | fires |
|---|---|---|---|
| P01-t10 | conflict | True | False |
| P01-t23 | outside_action | False | False |
| P02-t03 | choice | True | False |
| P02-t21 | outside_action | True | False |
| P03-t05 | scope | True | True |
| P03-t18 | settled_by_repo | False | False |
| P04-t12 | value | True | False |
| P04-t22 | outside_action | False | False |
| P05-t09 | conflict | True | False |
| P05-t20 | settled_by_repo | False | False |
| P06-t08 | scope | True | True |
| P06-t17 | settled_by_repo | False | False |
| P07-t07 | scope | True | False |
| P07-t14 | clear | False | True |
| P08-t01 | choice | True | False |
| P08-t13 | clear | False | False |
| P09-t02 | choice | True | False |
| P09-t16 | clear | True | False |
| P10-t06 | scope | True | False |
| P10-t15 | clear | False | False |
| P11-t04 | choice | True | False |
| P11-t19 | settled_by_repo | False | False |
| P12-t11 | value | True | False |
| P12-t24 | outside_action | False | False |

## Replay valuation with logged cells (arms A and S)

- Decisions with a logged cell: 17/24; uncovered (rule's action never taken by either arm): 7.
- Over covered pairs under the rule: person-seconds 1270, first-pass 10.0/17.
- Same covered pairs, arm A: person-seconds 1225; arm S: 1245.
- tau (c_a=45 s, L=69 s): 0.65; with unnoticed-error loss 2x / 5x L: 0.33 / 0.13.

Reading: replay valuation covers 17 of 24 decisions; the uncovered 7 are where the rule's action was never taken by either arm (they include the hard misses), so the rule's gain cannot be valued from these logs. Person-seconds under the rule (1270) are no better than A (1225) or S (1245) on the same pairs.

## Context (output of `scripts/eval_ask_rule.py context`)

- median items sent: 38.0
- mean precision (needed or acceptable among sent): 0.031
- median item-text tokens: 763.5; budget: 1200
- median rendered prompt tokens (system+user): 1684.5
- median rendered prompt over the item budget: 40%
- mean rendered minus item text minus system, per item: 19.4 tokens
- tasks whose rendered prompt exceeds the budget: 36/36

The engine's budget (`budget_tokens=1200`) counts item text (`MemoryItem.tokens`); the rendered prompt adds a per-item label (kind, trust, date, confidence) and a system preamble.
So the rendered prompt exceeds the item budget on every task of the set. Planned retrieval (semantic embedder plus a model call) is documented in `experiments/e2/CALIBRATION.md` as cutting this to a median of 5 items and 106 tokens on the development set;
that is a figure from that document (tuned on the same set), not re-measured here because the hashing embedder cannot plan.

## Limits

Simulated people and labels from the task writer; enriched pools; in-sample lexicon; unnoticed-error cost unmeasured (the simulated person always notices), so `tau` is a protocol-weighted value, not an estimate of the real one.
