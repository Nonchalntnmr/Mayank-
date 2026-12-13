# Invalidation head-to-head: results

**Status: development set only. The held-out run was not made**, because the development set already showed that the
pipeline does not meet the claim the protocol tests (below). The held-out scenarios were then used, sealed and unread,
by the keeps-watching experiment (`experiments/watch/PROTOCOL.md`).

All runs on Claude Haiku 5.5 through the claude CLI, one run per arm per scenario, 6 scenarios, 45 planted threats,
39 decoys. Files: `results/dev-v1-haiku.json` (all three arms; pipeline v1), `results/dev-v2-haiku.json` (pipeline
with a strict reviewer that dropped candidates), `results/dev-v3-haiku.json` (pipeline as it stands: nothing dropped).

| arm | recall, native pile | recall, 400 notes | decoys flagged (native / 400) |
|---|---|---|---|
| plain | 82% | 78% | 46% / 41% |
| checklist | 82% | 91% | 28% / 41% |
| pipeline v1 | 91% | 73% | 33% / 33% |
| pipeline v2 (strict reviewer) | 73% | 73% | lower; real threats dropped with the noise |
| pipeline v3 (as it stands) | 96% | 98% | 56% / 56% |

**The finding that decided it.** Pipeline v3's higher recall comes from a longer list. Cut to as many flags as each
baseline named on the same scenario, it found 34/45 against the checklist's 37/45 on the native piles, and 40/45
against 41/45 at 400 notes (with fewer decoys: 10 against 16). At equal length it is not better than one well-prompted
call to the same model, so the protocol's win (10 points more recall at a decoy rate no more than 10 points higher)
is not met on development data, and no claim that the test beats asking the model directly is made.

Two things the development runs did show: the plain model is strong at this task (80 to 90% of planted threats,
including most that work through a hidden assumption), and single runs vary by several points, so any comparison
needs repeated runs. The scenario writers' labels are not exhaustive: several unlabelled flags were real threats
(non-random assignment, a baseline imbalance).

Spent on this experiment: about $1.20.
