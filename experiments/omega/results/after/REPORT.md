# OMEGA offline evaluation: before vs after

before: `~/projects/omega-eval/src` head `ff2c39b47a`  |  after: `~/projects/alter-omega/src` head `e4cb15fc00`  |  seed 7/7

## T2 Third Eye claim states (66 cases)

| metric | before | after |
|---|---|---|
| exact | 34/66 (0.52) [0.40, 0.63] | 49/66 (0.74) [0.63, 0.83] |
| recall_supported | 12/12 (1.00) [0.76, 1.00] | 10/12 (0.83) [0.55, 0.95] |
| recall_contested | 10/10 (1.00) [0.72, 1.00] | 10/10 (1.00) [0.72, 1.00] |
| recall_unsupported | 12/12 (1.00) [0.76, 1.00] | 12/12 (1.00) [0.76, 1.00] |
| recall_contradicted | 0/20 (0.00) [0.00, 0.16] | 17/20 (0.85) [0.64, 0.95] |
| recall_partial | 0/12 (0.00) [0.00, 0.24] | 0/12 (0.00) [0.00, 0.24] |
| not_sourced_on_contradicted | 0/20 (0.00) [0.00, 0.16] | 20/20 (1.00) [0.84, 1.00] |
| false_support | 32/44 (0.73) [0.58, 0.84] | 11/44 (0.25) [0.15, 0.39] |
| precision_sourced | 12/44 (0.27) [0.16, 0.42] | 10/21 (0.48) [0.28, 0.68] |

states before: {'sourced': 44, 'unsupported': 12, 'contested': 10}
states after: {'sourced': 21, 'unsupported': 12, 'contested': 10, 'contradicted': 18, 'partial': 5}

McNemar exact-state, all: after-only 17, before-only 2, p=0.0007
McNemar contradicted cases (strict): after-only 17, before-only 0, p=0.0

## T1 kernel solvers (regression)

before 271/346 ok, after 271/346 ok; after-only 0, before-only 0, McNemar p=1.0

## T7 follow-ups (12 pairs, mock double)

`follow` parameter on Runtime.ask: before False, after True
pcim.conversation public names after: ['ANSWER_CHARS', 'Conversation', 'Exchange', 'MAX_TURNS', 'QUESTION_CHARS', 'REQUEST_CHARS', 'STALE_S', 'allowed_vendors', 'annotations', 'dataclass', 'field', 're', 'secrets', 'time', 'value_of']

| measure | before | after |
|---|---|---|
| prior in prompt, plain ask | 0/12 (0.00) [0.00, 0.24] | 0/12 (0.00) [0.00, 0.24] |
| prior in prompt, follow=True | n/a | 0/12 (0.00) [0.00, 0.24] |
| calculation correct, plain ask | 0/6 (0.00) [0.00, 0.39] | 0/6 (0.00) [0.00, 0.39] |
| calculation correct, follow=True | n/a | 0/6 (0.00) [0.00, 0.39] |
| bare follow-up through solvers.solve | 0/6 (0.00) [0.00, 0.39] | 0/6 (0.00) [0.00, 0.39] |

follow=True vs plain (after checkout): follow-only 0, plain-only 0, McNemar p=1.0000

## Decision rules (PREREGISTRATION.md)

| hypothesis | result |
|---|---|
| H1 | supported |
| H2 | NOT supported |
| H3 | NOT supported |
| H4 | NOT supported |
| H5 | NOT supported |
| H6 | supported |
| H7 | NOT supported |
| H8 | NOT supported |
| H-T3 | not built |
