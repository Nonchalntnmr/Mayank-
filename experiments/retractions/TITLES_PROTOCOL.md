# References without a DOI: protocol (written before the references were made and before any measurement)

**Question.** When a reference carries no DOI, check.html looks it up with Crossref's bibliographic search and
accepts a candidate only under fixed rules (`matchRef` and `refuse` in `scripts/mayank_site/check.js`). Does that
find retracted papers cited without a DOI? And does it avoid naming the wrong paper, above all calling a paper
retracted when the one cited is not?

**The rules, frozen in commit 5e81846 before this protocol was written.**
- The candidate's title, with a publisher's "RETRACTED:" or "Notice of Retraction:" removed, has at least 3
  significant words, and at least 90% of them are in the reference.
- When the title has fewer than 6 significant words, or the record has no authors, the title appears in the
  reference word for word.
- When both have a year, they are within one year of each other.
- When the record names a first author, that surname is in the reference.
- A retraction, correction or concern notice is skipped, unless it is the paper itself renamed (it then carries a
  notice of its own).
- The first of Crossref's top 3 candidates that passes is taken; if none passes, the reference is "not checked".

They were tuned only on two draws of random Crossref papers outside `sample.json` (`titles-dev-1.json`,
`titles-dev.json`, 60 each). The second draw, before the last tightening: 30/30 retracted found, 0/30 controls
alerted, 1/60 wrong DOI accepted (an authorless front-matter record), which the last rule now refuses.

**Material** (`titles.cjs sample`, frozen to `titles-sample.json` and committed before `measure` runs). The 200
papers of `sample.json` (100 retracted, 100 controls, drawn 2026-12-15 for the DOI measurement). Each is written as
a reference from its own Crossref record, with no DOI and no link: even-numbered entries in IEEE style (initials,
quoted title, journal, volume, number, pages, year), odd-numbered in APA style (surname and initials, year, title,
journal, volume(issue), pages). Up to 6 authors; IEEE uses "et al." after 3. The title is written as originally
published, with a publisher's "RETRACTED:" or "Notice of Retraction:" removed, as citing authors write it.

**The run** (`titles.cjs measure`). Once, against the live Crossref, one request a second, no model. Each reference
goes through the same search and the same `matchRef` as the page.

**Measures.**
- **Recall:** retracted papers whose reference is matched to the right DOI and alerted as retracted.
- **False alerts:** controls whose reference leads to any paper alerted as retracted.
- **Wrong matches:** references (of the 200) matched to a DOI other than their own.
- **Reported:** references not matched at all, and the time taken.

**What counts as working** (decided now):
- recall of at least 90%;
- no control alerted as retracted;
- at most 1 wrong match in 200.

Every miss, false alert and wrong match is listed with the candidates and the rule that refused or accepted them,
whatever the result. The page states the result next to the DOI measurement, and the limits below.

**Known limits, stated now.**
- The references are built from the same Crossref records the search reads, with full journal names where Crossref
  has no short one. Real reference lists abbreviate, misspell and truncate, so real recall will be lower; this
  measures the matching rules, not real-world citation quality.
- A paper Crossref does not index cannot be matched.
- Book chapters, conference papers and preprints are only as present as they are in the random sample.
