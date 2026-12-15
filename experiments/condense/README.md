# Condensing a test's threat list (offline, no model spend)

**Why.** The live Kroger–Albertsons run (PR #209, `experiments/demo/`) left 151 threats standing, 76 of them strong
or moderate, one line each. Only the three strong ones were useful; the rest repeated a handful of arguments from
two documents. `invalidate.condense` groups threats that make the same argument and shows a short default view;
`alter research test … --all` and the panel's "show all" still list every threat, and the stored report keeps every
item (each with its `group`).

**Metric, stated before it was computed** (`offline.py`'s docstring): on the 12 recorded development runs
(`experiments/invalidate/results/dev-v3-haiku.json`: 6 scenarios × native pile and 400 notes, Claude Haiku), the
planted threats a researcher sees in the default view, and the number of entries in it. Before: every live strong or
moderate threat, one entry per note. After: every strong group and the first 5 moderate ones. A planted note is seen
when it leads a shown group (strict) or is one of a shown group's notes, reported as "also in N other notes"
(lenient). Decoys in the default view were added after the first computation.

**Honest labels.** In-sample: the grouping threshold (`SAME_ARGUMENT`, 0.9 of the embedder's relevance band) was
chosen on these same runs, from 0.7 / 0.9 / 1.1 / 1.3, as the loosest setting whose largest Kroger group stayed
under about 20 notes; 0.7 made one group of 43. No held-out check exists. The planted labels are the scenario
writers' and are not exhaustive.

## Results

| development runs (12) | before | after, MiniLM (semantic) | after, hashing (lexical) |
|---|---|---|---|
| entries in the default view | 169 | 106 | 110 |
| planted threats seen, strict (of 90; 87 found at all) | 69 | 56 | 57 |
| planted threats seen, lenient | 69 | 66 | 57 |
| decoys shown as entries | 18 | 10 | 12 |

The default view is 37% shorter and shows 44% fewer decoys, at a cost: 13 planted threats that used to be their own
entry are now behind "show all" or inside a group (10 of them inside a shown group). The share of entries that are
planted threats rises from 41% to 53%. With the hashing embedder threats almost never group, so the cut only hides;
`mayank.invalidate` therefore shows every moderate group when the embedder is lexical.

**Kroger–Albertsons live receipt** (151 live threats, 76 strong or moderate): MiniLM makes 49 groups; the
default view has **8 entries**, with 41 more groups (89 notes) behind "show all".

1. **strong**, rival interpretation against a5 — 21 note(s), 2 distinct source(s). Lead: `ftc-v-kroger-complaint-2024-02-26.pdf` passage 34: “56. The proposed acquisition is presumptively illegal in overlapping local markets surrounding more than 1500 Kroger and Albertsons supermarkets within the above referenced geographic areas. The proposed acquisition is p…”
2. **strong**, counterexample against a5 — 2 note(s), 1 distinct source(s). Lead: `dor-2024-12-10-opinion.txt` passage 115: “PX7006 ¶ 153. This number goes up to 716 large format stores markets if it is assumed that the divested stores lose thirty percent of their sales. Id. ¶ 154. Dr. Hill's market concentration analysis found that, even assu…”
3. **strong**, direct contradiction against a5 — 1 note(s), 1 distinct source(s). Lead: `dor-2024-12-10-opinion.txt` passage 134: “While many markets remain presumptively anticompetitive assuming the divestiture functions perfectly, a relatively small loss of sales or closure of stores short of a failure would still significantly increase the number…”
4. **moderate**, rival interpretation against a5 — 14 note(s), 2 distinct source(s). Lead: `dor-2024-12-10-opinion.txt` passage 153: “Conclusion Based on the limited evidence presented, the Court tentatively finds that the proposed union grocery labor market, including the CBA areas geographic market, is a plausible, relevant market for antitrust purpo…”
5. **moderate**, indirect via assumption against a9 — 6 note(s), 2 distinct source(s). Lead: `ftc-v-kroger-complaint-2024-02-26.pdf` passage 8: “There are major execution risks associated with Defendants’ proposed divestiture, and the American public—not Defendants—would bear the costs of any failure. 12. On February 26, 2024, the Commission found reason to belie…”
6. **moderate**, rival interpretation against a1 — 6 note(s), 2 distinct source(s). Lead: `dor-2024-12-10-opinion.txt` passage 169: “Whole Foods Mkt, 548 F.3d at 1035. When a plaintiff establishes a likelihood of success on the merits there is a presumption in favor of granting a preliminary injunction; however, the court must still weigh the public a…”
7. **moderate**, indirect via assumption against a9 — 6 note(s), 2 distinct source(s). Lead: `dor-2024-12-10-opinion.txt` passage 130: “Independence of the Divestiture Buyer C&S would remain interdependent with the merged firm for many years as a result of the TSA. The scope of the TSA is broad in both services and time. This poses a significant issue fo…”
8. **moderate**, rival interpretation against a5 — 6 note(s), 2 distinct source(s). Lead: `dor-2024-12-10-opinion.txt` passage 103: “Id. ¶ 201. Plaintiffs' finance and economics expert witness Aaron Yeater analyzed defendants' efficiencies claims. Mr. Yeater found that defendants had not demonstrated that all of efficiencies were verifiable or merger-…”

Files: `offline.py`, `results-minilm.json`, `results-hashing-512.json`. Reproduce:
`PYTHONPATH=src python experiments/condense/offline.py --embedder st:sentence-transformers/all-MiniLM-L6-v2
--kroger <receipt json from PR #209> --out results-minilm.json`.
