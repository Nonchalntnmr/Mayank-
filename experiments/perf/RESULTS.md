# Retrieval and field timings, before and after F1 and F3

Script: `scripts/bench_omega_perf.py` (offline, hashing-512, homes under a scratch root, no model calls).
Before: the same script run with `PYTHONPATH` at origin/main 10b6d73. After: this branch (`omega/perf`).
Same homes for both. Median, min and max of 5 repeats (7 for the last row group), shared 10-core machine, so
absolute values move with load; compare the pairs. Synthetic records: 8-20 random words, four kinds.

| N | measure | before median (min-max) ms | after median (min-max) ms |
|---|---|---|---|
| 1,000 | select_context warm | 13.8 (11.5-15.9) | 4.2 (3.6-7.3) |
| 10,000 | select_context warm | 108.8 (96.7-130.0) | 26.4 (22.1-34.2), 7 reps |
| 50,000 | select_context warm | 504.3 (500.7-565.0) | 122.2 (107.4-162.4), 7 reps |
| 1,000 | mayank.build(project=False) | 8.3 (6.5-14.9) | 11.6 (8.8-19.0) |
| 10,000 | mayank.build(project=False) | 62.1 (59.7-69.7) | 33.5 (29.8-44.4) |
| 50,000 | mayank.build(project=False) | 379.4 (368.3-424.4) | 33.6 (29.7-37.0) |
| 50,000 | memory.search warm (not changed here) | 73.7 (66.0-98.8) | 77.7 (70.6-105.9) |

Targets: select_context at 50k at most 150 ms (met, 122 ms); build at 50k at most 60 ms (met, 34 ms).
The 1,000-record build is within noise of before (its max is dominated by one slow first repeat).

## What changed

- F1: `sovereignty/content.py` memoises `labels()` (thin wrapper; no caller markers; keyed on a hash of the text and
  cleared whenever any pattern, flag or the placeholder rule changes). `sovereignty/egress.py` caches, per item, only
  what does not depend on the ledger or the clock (content labels, instruction flag, lineage sources, top
  sensitivity, intact), keyed on the item's own fields and the store's item generation (`items_generation()`: SQLite
  data_version plus own writes). The consent ledger and the current time are read fresh on every decision, so a
  revoked or expired grant is never served from the cache. `engine.select_context` reads the store's items without
  copying 50k objects and copies only the chosen ones (`copy_items=False` on `memory.current`/`store.list_items`).
- F3: `mayank._memory` reads only the newest `MAX_ENTITIES` memories (a SQL `LIMIT` when the full list is not cached)
  and records how many it left unread (`omitted` and the source's entity count stay exact); `_exchanges` reads only
  the newest 400 interactions (`list_interactions(newest=400)`).
- Tests (correctness only, no timing): `tests/test_egress_cache.py`, `tests/test_field_limits.py`.

Not done here (routed elsewhere): F2 (`mayank.search` cap), F4 (index append, `memory.search` copy), F5/F6 (`verify.py`).
Note: `memory.search` still copies every item (`memory.current` default); F4 owns that.
