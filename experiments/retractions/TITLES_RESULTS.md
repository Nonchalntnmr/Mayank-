# References without a DOI: results

Protocol: `TITLES_PROTOCOL.md`, committed after the rules were frozen (commit 5e81846) and before the references
were made. Material: `titles-sample.json`, the 200 papers of `sample.json` written as IEEE and APA references with
no DOI, committed before measuring (sha256 b36e8ddc…). Measured once against the live Crossref, in 853 seconds (one
request a second), with no model (`titles-results.json`). The run used check.html's own code
(`scripts/mayank_site/check.js`, through `titles.cjs`).

| measure | result | criterion |
|---|---|---|
| retracted papers matched to their DOI and alerted as retracted | **99/100** | at least 90% |
| controls alerted as retracted | **0/100** | none |
| references matched to the wrong DOI | **1/200** | at most 1 |
| references not matched (reported as "not checked") | 12/200 | reported |

**Verdict against the protocol: met.**

**The one miss, which is also the one wrong match.** Retracted paper 10.1155/2022/6426763 (Hindawi). Crossref's top
candidate was 10.1155/2023/9897138, Hindawi's retraction *notice*, titled "Retracted: Development of Novel
Bio-mulberry-Reinforced…": the same form other publishers use when they rename the retracted paper itself
("RETRACTED: …"). The rules treated it as the paper renamed: no authors, the title word for word, the year within
one. The notice carries no retraction of its own, so the page would have called the reference clean. The paper
itself, titled "[Retracted] Development…", was the second candidate. That makes this the dangerous kind of error:
a retraction missed, not a false alarm.

**The 12 not matched**, all controls, all listed as "not checked", none called clean. Nine are front matter with no
real title: "Table of Contents", "GOVERNMENT", "Correction", "Corrigendum", "In this Issue", "Book Reviews",
"Od Redakcji", "Éditorial", and an untitled record. Three are research papers whose titles have fewer than three
significant words ("Numerical solution", "Coloring in the Space", "The Journey of Poetry"). The rules refuse such
titles on purpose, because a two-word title matches too many papers.

## After the measurement (not blind): the fix

A record titled like a renamed paper ("Retracted: …", "[Retracted] …", "Notice of Retraction …") now counts as
the paper only if it carries a retraction notice of its own; otherwise it is a notice, and it is skipped. The
"[Retracted]" bracket form is also recognised as a renaming. A test covers both Hindawi records. The fix can only
refuse more candidates, so its worst case is a reference listed as "not checked", never one wrongly called clean.

The same 200 references after the fix (`titles-results-after-fix.json`): **100/100 retracted papers alerted, 0/100 controls, 0/200 wrong matches, 12/200 not matched** (914 seconds). The only reference whose outcome changed is the Hindawi one. This rerun is not blind: the fix
was written knowing which reference failed. The blind result is the table above.

**What this does not show.** The references were built from Crossref's own records, with full journal names where
Crossref has no short one. Real reference lists abbreviate, misspell and truncate, so real recall will be lower.
This measures the matching rules, not how well people cite. A paper Crossref does not index cannot be matched.
Every match the page makes this way says "matched by title", so a reader can check it.

## How the rules were tuned

Only on two draws of random Crossref papers outside `sample.json` (`titles-dev-1.json`, `titles-dev.json`, 30
retracted and 30 controls each).

- **First draw: 27/30 retracted found, 0/30 controls alerted, 0/60 wrong.** The three misses were IEEE papers renamed
  "Notice of Retraction: …", which the rules had skipped as notices. Since then, a record with a notice title counts
  as the paper when it carries a notice of its own. A title with markup ("6<sup>th</sup>") is also read as one word.
- **Second draw: 30/30 retracted found, 0/30 controls alerted, 1/60 wrong.** The wrong match was an authorless record
  ("…Reviewer of the Year Prize 2025") whose long title shared the reference's words. Since then, an authorless record
  needs its title word for word in the reference.

The rules were frozen after that, and were not run on the measurement's references before the blind run.
