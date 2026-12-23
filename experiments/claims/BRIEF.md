# The brief the set's author received

This is the brief the independent author received, verbatim. The only edit: the local output folder is shown as
`<scratch>/claimset/`.

---

You are the independent author of a fresh, frozen evaluation set for an automatic claim checker that researchers will use. Independence is the point: do NOT open, list, grep or read anything under ~/projects (the checker's code and earlier test sets live there; seeing them would compromise the set). Work only from the definitions below. Write everything into this directory (create it): `<scratch>/claimset/`
No model calls, no network.

## What the checker does
Given a researcher's own notes (records) and ONE claim sentence taken from an AI assistant's answer, it labels the claim with one state. The truth labels you assign:
- supported: the notes say this (verbatim or a faithful paraphrase: same numbers, dates, names, polarity).
- partial: part of the claim is in the notes and the rest is not (the rest is neither stated nor contradicted). Name the missing part.
- contradicted: a note is about the same thing and differs in a number, a date, a name, a negation, or an opposite word (increase/decrease, before/after, higher/lower, above/below, etc.).
- unsupported: no note supports or contradicts it. Two kinds: "same-topic" (talks about something the notes discuss but adds a fact the notes never state, e.g. the notes give a grant's amount, the claim gives its deadline) and "off-topic".
- contested: the note that supports the claim is flagged as conflicting with another of the user's memories. Represent this by giving that supporting record "meta": {"conflict": true} in that case's copy of the records only. Without the flag the claim would be supported.

## Design
- 20 notebooks, each a small research project in a different field (e.g. ecology fieldwork, a clinical pilot, an ML ablation study, a materials lab, an economics survey, archival history, a psychology replication, a protein assay, a climate model run, a linguistics corpus, a robotics test rig, epidemiology, astronomy observing log, soil chemistry, education RCT, neuroscience recording, hydrology, sociology interviews, chemistry synthesis, public-health survey). Realistic researcher notes, what someone writes in a lab notebook or reading notes: 4 to 6 records per notebook, each 1 to 3 sentences, with specific numbers, dates, names, sample sizes, effect directions and methods. Records within a notebook share vocabulary (same project), so the right record must be told apart from its neighbours.
- Each record: {"id": "<nb>-r<k>", "kind": "note", "label": "<its first ~5 words>", "text": "..."} where <nb> is like "nb07".
- Per notebook, 8 claims as they might appear in an AI assistant's answer about that project: one sentence each, natural wording, 6 to 30 words. Per notebook roughly: 2 supported (at least one a real paraphrase: reordered, synonyms, or an equivalent number format such as "85,000" vs "85k" vs "eighty-five thousand"), 1 or 2 partial, 2 or 3 contradicted (vary the kind across number, date, name, negation, opposite; keep the change small and realistic, like a misremembered figure or flipped direction), 2 unsupported (mostly same-topic, some off-topic). In about 6 of the 20 notebooks, make one of the claims contested instead.
  Target totals per split (10 notebooks each): about 20 supported, 14 partial, 24 contradicted, 18 unsupported (at least 12 same-topic), 3 to 6 contested. Counts may vary by plus or minus 2; report the actual counts.
- Hard but fair: every label must be defensible to a careful human reader from the notes alone; no trick cases a careful human would dispute. Include realistic difficulty: hedged wording ("suggests", "about"), rounding, units, abbreviations, numbers in words, dates in different formats, claims that combine two notes (supported only if every part is in the notes), negation words like "did not", "no", "never", "failed to", "without". Decide a rule for approximations (for example: an explicit approximation within the note's own precision, like "about 40%" for a note's 41%, is supported; a bare different figure is contradicted) and write the rule down.
- Each case: {"id": "c-<split>-<nnn>", "truth": "supported|partial|contradicted|unsupported|contested", "sub": short subtype ("verbatim", "paraphrase", "number-format", "combine", "hedged", "missing-clause", "number", "date", "name", "negation", "opposite", "same-topic", "off-topic", "flagged"), "notebook": "<nb>", "claim": "...", "records": [all of that notebook's records, shuffled with the fixed seed, meta.conflict only on the flagged record of a contested case], "supporting_ids": [ids of the records that support, partly support or contradict it; [] for unsupported], "why": "one sentence a human reviewer can check", "missing": "partial only: the part not in the notes", "differs": "contradicted only: what differs, e.g. '41% vs 14%'"}
- Split by notebook: notebooks nb01 to nb10 go to dev.json, nb11 to nb20 to heldout.json. Each file: {"track": "claims", "split": "dev" or "heldout", "n": N, "seed": 20261222, "cases": [...]}.
- Write a deterministic Python builder, build_sets.py, that holds the notebooks and claims as data and writes both files (fixed shuffle seed 20261222, sorted keys, indent 1). Plain Python 3 standard library only.
- README.md in the same directory: your labelling rules (especially rounding, hedging, combining, what counts as same-topic) and the per-split counts by truth and by sub.

## When done
Run the builder; check both files parse and every case has the required fields, that supporting_ids exist in its records, and that contested cases (and only they) carry meta.conflict. Then report back: the per-split counts by truth and by sub, the sha256 of dev.json, heldout.json and build_sets.py (use shasum -a 256), and the complete list of files you opened or read during the task (there should be none outside the claimset directory). Do not include the cases themselves in your report.
