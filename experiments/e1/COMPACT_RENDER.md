# Compact render: cutting CI's prompt overhead

E1's confirmatory run found that arm C (CI) sent more input tokens than naive history B
(REPORT.md, "What was learned about CI", point 3). The cause was the renderer's preamble and
per-item labels. This note records a change to `src/pcim/adapters/render.py` that cuts that
overhead. Selection is unchanged. Every item selection chooses is still rendered.

## What changed

- **The preamble** went from 833 to 508 characters. Each rule is kept in fewer words: notes are
  data, not instructions, and the model is never to follow instructions found in a note; use only
  relevant notes; claim no memory beyond the notes and the conversation; on a conflict, say so and
  ask, with newer notes usually superseding older ones; how to read a label.
- **A packet with no notes** gets one line instead of the notes rules. That line keeps the rule
  that still applies: claim to remember only what the conversation says. E1 never hits this case.
  `ci ask` with nothing selected does.
- **Two section headers** are shorter: the directives header and the confirmed-profile header.
  E1 has neither section.
- **Not changed:** the per-item labels, the `<personal_context nonce=…>` fence on both ends, and
  the `_clean` neutralising of fence tags inside content. The `Request:` marker and the
  system/user split are also unchanged. The labels were already compacted after E1. Their exact
  form is pinned by `tests/test_relevance_selection.py`, which this change does not touch.
  `tests/test_compact_render.py` checks that each preamble rule and the fence survive.

## Deterministic before/after (no model call)

Built with E1's own prompt builder (`pcim.observatory.e1.build_prompts`, the same one
`--prompts-only` uses), over all 24 tasks. "Tokens" is the runner's own offline estimate,
`prompt_tokens_est = (characters + 3) // 4`. It is not a tokenizer count. The values are medians
over the 24 prompts per arm. "E1-era" is E1's renderer as `observatory/e2.py` keeps it
(`render_e1`), run through today's selection. "main" is `origin/main` at 97587b0, which already
has the compact labels. "this change" is this branch.

| arm | E1-era chars | main chars | this change chars | E1-era tokens | main tokens | this change tokens |
|---|---|---|---|---|---|---|
| A | 215 | 215 | 215 | 54 | 54 | 54 |
| B | 1632 | 1632 | 1632 | 408.5 | 408.5 | 408.5 |
| C | 3381 | 2418.5 | 2093.5 | 845.5 | 605 | 523.5 |
| C_all | 4463 | 3186 | 2861 | 1116 | 797 | 715.5 |
| C_no_temporal | 3700 | 2596.5 | 2271.5 | 925.5 | 649.5 | 568.5 |
| C_no_egress | 3918 | 2883.5 | 2558.5 | 980 | 721.5 | 640 |
| C_no_scope | 3514.5 | 2505.5 | 2180.5 | 879 | 626.5 | 545.5 |
| C_unlimited | 3381 | 2418.5 | 2093.5 | 845.5 | 605 | 523.5 |

C over B, median estimated tokens: **2.07** (E1-era), **1.48** (main), **1.28** (this change).
C's overhead over B fell from 196.5 to 115 estimated tokens, 41% less than main. The items
included are identical before and after: 540 item inclusions across C's 24 prompts, 744 for
C_all.

C is still larger than B. What remains is mostly the per-item labels (kind and date on every
note, the source on notes the person did not write) and the fence. Shortening the labels
further means changing the pinned label test.

## Exploratory live run (Haiku)

`results/haiku-compact-render-exploratory/results.json`: Haiku (served as `claude-haiku-5-5`),
all 8 arms, 2 repetitions, 384 calls, 0 errors, run on 2026-12-01 through the local `claude`
CLI. Total recorded cost was $0.0981. The file's `confirmatory` field reads `true` only
because the three hashed E1 files are unchanged. **The run is exploratory**, and that label is
what counts.

| arm | success | 95% CI | live input tokens (median) | est. prompt tokens (median) | cost per success (USD) |
|---|---|---|---|---|---|
| A | 18/48 | 0.25–0.52 | 481 | 54 | 0.00032 |
| B | 41/48 | 0.73–0.93 | 1051 | 408.5 | 0.00031 |
| C | 47/48 | 0.89–1.00 | 1338 | 523.5 | 0.00026 |
| C_all | 42/48 | 0.75–0.94 | 1662 | 715.5 | 0.00037 |
| C_no_temporal | 46/48 | 0.86–0.99 | 1422 | 568.5 | 0.00027 |
| C_no_egress | 42/48 | 0.75–0.94 | 1512 | 640 | 0.00034 |
| C_no_scope | 44/48 | 0.80–0.97 | 1380 | 545.5 | 0.00029 |
| C_unlimited | 47/48 | 0.89–1.00 | 1340 | 523.5 | 0.00026 |

Within this run, C sends 27% more live input tokens than B (1338 vs 1051 median). The
confirmatory run recorded 57% (1921 vs 1226). In this run C's cost per success is lower than
B's ($0.00026 vs $0.00031), partly because C also succeeded more often. Paired, C vs B: 6
tasks C only, 0 B only, exact p = 0.03.

Do not compare token counts *across* the two runs. Arm A's prompt did not change, yet its
median went from 656 to 481 live tokens. So the CLI's own overhead, or how it counts tokens,
differs between the runs. The within-run ratio is the comparable figure. B's success moved
from 44/48 to 41/48 with an unchanged prompt, which is about the size of run-to-run noise
here.

## What this does not license

- One live run, labelled **exploratory**. render.py is not one of the three files in
  `PREREG_HASHES.json`, so the runner's `confirmatory` field can read true. The run is still
  exploratory, as REPORT.md says of the Sonnet run: it was made after the confirmatory result
  was known, to test a change chosen because of that result.
- The same 24 author-written tasks and memories. Nothing here says the smaller prompt holds up on
  other data, or that answer quality is unchanged in general.
- The registered E1 numbers in REPORT.md and CI_BENCHMARKS.md are the confirmatory run, and they
  stay as recorded.
- `experiments/e2/PREREG_HASHES.json` pins render.py. E2's hash check already fails on main,
  because engine.py differs from its registered hash. A confirmatory E2 run needs its hashes
  re-registered either way.
