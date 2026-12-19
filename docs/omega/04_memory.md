# 04. Long-term memory: reconnaissance and design (Agent 04, phase 1)

Base: omega/integrate = origin/main 10b6d73. Nothing in the repository was changed except this file.
All numbers below were produced offline in a temp home under `/private/tmp/claude-501/omega/a04/` (scripts
`evalset.py`, `run_eval.py`, `proto.py`, `ctx.py` there; they will be moved into `experiments/recall/` in phase 2).
No model call was made. Embedders: `hashing-512` (the test default) and `st:sentence-transformers/all-MiniLM-L6-v2`
(cached locally; run with `HF_HUB_OFFLINE=1`, no network).

## 1. What exists (with citations)

| Piece | What it does | Where |
|---|---|---|
| Bitemporal store | Keyed assertions supersede; trust+valid-time decide; otherwise a conflict is opened | `src/pcim/memory.py:121-140` |
| Raw search | Cosine over sealed vectors, current rows only, no decay, no lexical signal, no provenance filter | `memory.py:281-296` |
| Field search | Cosine + 0.5 x query-word share over every entity kind (including superseded rows), then `known_first` folds duplicates and demotes "requests" | `src/pcim/mayank.py:732-764`, `known_first` `:772-790` |
| `content_words` | 3+ letter, stopword-filtered, crude suffix stemmer (`ing ed ly s`); English only | `mayank.py:716-729` |
| Model-call context | `select_context` -> candidates (`policy/candidates.py:44-85` unplanned, `:97-130` planned) -> learned policy -> `render` | `src/pcim/engine.py:311-373`, `src/pcim/adapters/render.py:50-85` |
| Embedders | `HashingEmbedder` (lexical, declared unfit for quality claims `embed.py:7-11`), `SentenceEmbedder` (local MiniLM), default chosen by `default_embedder_name` | `embed.py:53-88, 124-172, 205-210` |
| Condense | Groups *threat lists* of `invalidate`; not applied to memory records | `src/pcim/invalidate.py:294-340`, `experiments/condense/README.md` |
| Spacing | FSRS scheduling of *skill* review; unrelated to retrieval | `src/pcim/spacing.py:1-60` |
| Beliefs "contradicts" | Direction of evidence on a hypothesis (`supports`/`contradicts`), not a relation between memory records | `src/pcim/beliefs.py:57, 195-204, 534` |

Callers of `TemporalMemory.search`: only `phone/tools.py:248` (returns `text` and `kind` only) and
`kernel/agents.py:290` (applies its own 30-day half-life). Callers of `mayank.search`: `api.py:752`,
`horizon/runtime.py:120`.

## 2. Labelled set and measurements

Set: 41 records (40 distinct facts, preferences, constraints, goals, episodes plus one superseded pair for `city` and
one for `ide`, written through `ci.remember` with `key=`/`value=`), and 20 queries with known relevant records:
15 paraphrases with little or no word overlap, 3 about a keyed fact that changed (relevant = the *current* row),
2 lexical. Relevant sets have 1-3 records. Content is generic and fictional.

Retrieval, ranked top 10, recall@5 / MRR:

| Path | hashing-512 | MiniLM (local) |
|---|---|---|
| `memory.search` (raw cosine, current only) | 0.517 / 0.464 | 0.958 / 1.000 |
| `mayank.search` (field, includes history) | 0.592 / 0.438 | 0.958 / 0.877 |
| `mayank.search`, MRR on the 3 "changed fact" queries | 0.25 | 0.611 |
| Superseded rows inside the top 5 of `mayank.search` (20 queries) | 8 | 5 |

MiniLM saturates this set on `memory.search` (MRR 1.0): the set cannot show gains over it, only regressions, so every
acceptance test below states a no-regression bound for MiniLM and the gain for hashing or for `mayank.search`.
This is a small, easy, in-sample set; it supports the *direction* of findings, not production rates.

Lexical hybrid prototype (cosine + w x IDF-weighted `content_words` overlap, current rows, `proto.py`):

| w | hashing recall@5 / MRR | MiniLM recall@5 / MRR |
|---|---|---|
| 0 | 0.517 / 0.482 | 0.958 / 1.000 |
| 0.25 | 0.592 / 0.496 | 0.958 / 0.917 |
| 0.5 | 0.592 / 0.484 | 0.958 / 0.910 |

Reading: a lexical term adds +0.075 recall@5 for hashing, almost nothing for MRR, and hurts MiniLM. It must be limited
to the lexical embedder and should not be oversold. The real lever for the hashing case is the embedder, not fusion:
`embed.py:7-11` already says so.

Context selection (`select_context`, budget 1200, fresh policy, `plan_context=False`, 41 records plus two near-duplicate
diet notes added):

| | hashing | MiniLM |
|---|---|---|
| Items chosen per query (of ~41 candidates) | 36.6 | 35.5 |
| Tokens per query | 506 | 491 |
| Share of relevant records chosen | 0.95 | 1.00 |
| Implied precision (about 1.35 relevant per query) | ~3.5% | ~3.8% |
| Near-duplicate diet notes both sent | yes (2 of 2 plus the original) | yes (1 of 2 plus the original) |

A cold store sends nearly everything. The budget is larger than the store, the policy threshold is "expected gain > 0"
(`policy/learned.py:219-232`), and `dedup_cos=0.92` (`:156`) did not fold paraphrased duplicates.
This agrees with E1's "context precision 3.3%" quoted at `embed.py:10`.

## 3. Assessment

**Provenance.** Written well, surfaced poorly. `MemoryItem` carries `source`, `trust`, `provenance`, `flags`,
`parents` (`types.py:84-113`), and `render` labels trust, date, low confidence and conflicts for the model
(`adapters/render.py:36-57`). But search results drop it: `mayank.search` rows are `id, score, semantic, lexical, about,
shared` (`mayank.py:762-763`); the phone tool returns text and kind only (`phone/tools.py:249`); the kernel context agent
returns text, kind, age, similarity (`kernel/agents.py:293-296`). A caller cannot tell a user-confirmed constraint from
an imported or inferred note, nor see that a result is conflicted.

**Temporal decay.** Exists in three disconnected places, with different meanings:
(a) `effective_confidence` halves *inferred* items only, per kind (`memory.py:36, 53-57`); user-stated items never decay
(deliberate, `memory.py:15-17`); (b) goals get a 180-day TTL (`memory.py:35, 110-111`); (c) policy features use
`exp(-age/180)` and the heuristic `0.5^(age/90)` (`policy/features.py:~55`, `heuristic.py:43, 71`).
`TemporalMemory.search` and `mayank.search` apply none. `kernel/agents.py:285, 296` applies a flat 30-day half-life
(`decide.relevance`, `kernel/decide.py:133-134`) to *every kind* by `recorded_at`: a six-month-old allergy note scores
about 1.6% of a fresh one in that agent. That contradicts the stated design that constraints must not silently expire.

**Contradictions.** Only keyed writes are checked (`memory.py:122-140`: the whole block sits under `if key is not None`).
Two unkeyed notes ("I am vegetarian", later "I ate steak last night and loved it") never produce a conflict.
When a conflict does exist (lower-trust newer claim) it is flagged on the item and rendered to the model, but search
results do not carry the flag and no result names its counterpart. `mayank` draws the link
(`mayank.py:219-220`) only in the field graph. Separately, `mayank.search` returns superseded rows ranked beside current
ones (Section 2: a stale `city = Lisbon` outranks `city = Austin`), because `_memory` adds non-current rows with status
`superseded` (`mayank.py:199-204`) and `search` never filters on it (`:732-764`).

**Compression for model calls.** Budgeted greedy selection with embedding dedup (`policy/select.py:22-62`) and compact
labels (`render.py:36-57`) exist. Measured above: no real compression on a store smaller than the budget, duplicates
survive. `invalidate.condense` shows the project already has a grouping technique with a measured trade-off
(`experiments/condense`, in-sample), but it is not wired to memory.

**Tests present** (no retrieval-quality test exists): `tests/test_memory_and_sovereignty.py`, `tests/test_relevance_selection.py`,
`tests/test_policy_and_sim.py`, `tests/test_spacing.py`, `tests/test_condense.py`, `tests/test_mayank_about.py`.
`grep -il "mrr|recall"` over `tests/` finds none about memory retrieval.

## 4. Design (each item measurable on the labelled set)

Principle: one retrieval function that every caller shares, so the fixes land once.

### D1. `recall()`: one retrieval path with provenance, current-only by default
New module `src/pcim/recall.py`: `recall(ci, uid, query, k=8, now=None, include_history=False) -> list[Recall]`.
`Recall` = `item_id, text, kind, score, similarity, effective_confidence, trust, source, recorded_at, valid_from,
conflicted, conflicts_with (ids), superseded_by, shared_words`. `TemporalMemory.search` stays as the raw primitive;
`mayank.search` gains `include_history=False` and filters entities whose `status` is not `current` unless asked (the
field still draws history; only *search* hides it by default, with the History view passing `True`). The phone tool and the
kernel agent switch to `recall()` and pass provenance through.

Acceptance (`tests/test_recall_eval.py`, labelled set):
1. `mayank.search` default: zero superseded rows in the top 5 for all 20 queries (baseline 5 MiniLM, 8 hashing);
   MRR on the 3 changed-fact queries >= 0.9 with MiniLM (baseline 0.611).
2. Overall MiniLM recall@5 >= 0.95 and MRR >= 0.95 (no regression); hashing recall@5 >= 0.59.
3. Every returned record has non-empty `trust`, `source`, `recorded_at`; a conflicted item has `conflicted=True` and the
   counterpart's id; `include_history=True` returns the old row with `superseded_by` set.
4. Phone `_memory` payload includes `trust` (unit test with a fake session).

### D2. One decay rule, kind-aware, never for standing constraints
`src/pcim/recall.py::decay(item, now)`: `1.0` for pinned, constraints, user-stated or confirmed facts and preferences;
`0.5^(age/H)` with `H` = 90 days for episodes, `INFERRED_HALF_LIFE_DAYS` for inferred items, and goals as today (TTL).
Use it in `recall()` only as a tie-breaker multiplier on similarity (`sim x (0.7 + 0.3 x decay)`) so that old relevant
facts are still found. `kernel/agents.py` drops its flat 30-day rule for this one. Half-lives are proposals, not fitted;
the doc and the code must say so.

Acceptance: (1) invariant tests: a constraint recorded 400 days ago scores >= a fresh one for the same text; a 400-day
episode scores below 0.85 of a fresh one and above 0 for a perfect match; (2) on the labelled set with every record
back-dated (`valid_from`) between 0 and 400 days at random with a fixed seed, MiniLM MRR >= 0.95 and the peanut
constraint stays in the top 5 for "do I have any food restrictions"; the kernel's old rule fails the second check
(demonstrate it in the test as an `xfail` baseline or a computed number).

### D3. Contradiction candidates without a key (suggest, never overwrite)
`src/pcim/recall.py::contradiction_candidates(ci, uid, item)` called from a new optional hook in
`TemporalMemory.remember` for unkeyed `preference|constraint|fact` rows, only when the embedder is semantic
(`planned_retrieval` True): neighbours above 0.7 of the band whose content differs in polarity (a small negation and
antonym list, English only) open a conflict with status `suggested` (a new value of the existing `conflicts.status`
column, which already holds `open`, `store.py:600-621`), flagged `conflicted` for the model label. The old note is never
superseded automatically.
Not measured yet. Phase 2 adds 8 labelled contradictory pairs and 40 non-contradictory neighbours to the set and
accepts only if precision >= 0.8 and recall >= 0.5 at the chosen threshold with MiniLM; otherwise D3 ships as
"surface existing conflicts in recall results" only (the part of D1). With hashing the hook is a no-op by design.

### D4. Context compaction before render
`src/pcim/recall.py::compact(chosen, task_emb, budget)` applied to `ContextSelection.chosen` (one call in
`engine.select_context`, after `pol.select`, a shared file so the coordinator must agree): (1) fold same-kind items whose
cosine exceeds 0.8 (keep the higher trust, then newest, record the folded id in `provenance["folded"]` of the packet
only, never deleting memory); (2) keep pinned and constraints always; keep other items only if relevance (embedder band)
>= 0.25 or within the top 8. Packet metadata records how many were folded and dropped.

Acceptance: on the labelled set with the two duplicate diet notes added: average tokens per query <= 250 (baseline
~500); share of relevant records still present >= 0.95 with MiniLM and >= 0.85 with hashing (baseline 1.00 / 0.95);
exactly one of the three diet notes survives per food query, the peanut constraint is always present; an adversarial
test that a *pinned* constraint is never folded or dropped.

### D5. Lexical fusion for the lexical embedder only (small, optional)
In `recall()`, when `planned_retrieval` is False, score = cosine + 0.25 x IDF-weighted `content_words` overlap.
Acceptance: hashing recall@5 >= 0.59 (baseline 0.517) and MiniLM bit-identical to D1 results. Expected gain is small
(+0.075 recall@5, +0.014 MRR measured); if phase 2 cannot reproduce it, drop D5 and say so. Separately recommend the
coordinator make a `semantic` install the documented requirement for MAYANK's memory, since it is worth +0.44 recall@5
here.

### Order and risk
D1 first (largest measured gain, mostly plumbing), then D2, D4, D3, D5. Risks: D4 can drop a relevant note when the
embedder is weak, hence the always-keep rules and the hashing bound; D3 false positives annoy the user, hence
`suggested` status and the precision gate; D2 half-lives are guesses.

## 5. Files I would own (phase 2)

New:
- `src/pcim/recall.py`
- `tests/test_recall_eval.py`
- `tests/fixtures/recall_set.py` (the labelled set, 41 records and 20 queries, extended with contradiction pairs)
- `experiments/recall/` (`run_eval.py`, `README.md`, `results-hashing-512.json`, `results-minilm.json`)

Edited, memory-owned:
- `src/pcim/memory.py` (optional contradiction hook, expose `decay`; `search` unchanged)

Small edits in shared files, each needs the coordinator's agreement and a minimal diff:
- `src/pcim/mayank.py` (`search`: `include_history` filter and provenance fields only; no change to `field`/`build`)
- `src/pcim/kernel/agents.py` (the context agent block at lines 280-300: call `recall`, drop the flat half-life)
- `src/pcim/phone/tools.py` (`_memory`, lines 244-249: pass provenance)
- `src/pcim/engine.py` (`select_context`, one call to `compact`)

Not touched: `twin.py` (Agent 03), `front.py` and `horizon/` (coordinator's follow-up memory), `embed.py`, `store.py`,
`spacing.py`, `beliefs.py`, `invalidate.py`, any short-term conversation memory.

## 6. Limits of this reconnaissance
The set is small, written by me, and in-sample; MiniLM saturates it. The "implied precision" is computed from chosen
counts and the average relevant count, not from a per-item check. D3 and the D2 half-lives are unmeasured proposals.
The kernel-agent decay figure (1.6%) is arithmetic on its 30-day default (`0.5^(180/30)`), not a run.
