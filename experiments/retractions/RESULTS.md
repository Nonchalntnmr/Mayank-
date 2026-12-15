# Retraction watch: results

Protocol: `PROTOCOL.md` (committed before the sample was drawn). Sample: `sample.json`, drawn 2026-12-15 and committed
before measuring (sha256 0753675a…b840). It holds 100 retracted papers, each named by a random Crossref retraction
notice, and 100 random Crossref journal articles as controls; no control was found retracted from the notice side.
Measured once against the live Crossref, in 15 seconds, with no model call (`results.json`).

| measure | result | criterion |
|---|---|---|
| retracted papers alerted as retracted | **99/100** | at least 95% |
| controls alerted as retracted | **0/100** | none |
| cited DOIs recovered: notes | 98/100 | at least 98% |
| cited DOIs recovered: PDF reference list | 100/100 | at least 98% |
| controls with another notice (correction, concern) | 0/100 | reported |

**Verdict against the protocol: met.**

**Every miss.** The one retracted paper missed (10.2741/4740) and the one control not recovered (10.2307/2259014)
had the same cause. Both were written in the "broken across a line" form, and the break fell inside the DOI's
numeric prefix ("10.274-" then "1/4740" on the next line). The extractor rejoined a broken DOI only when the break
came after the "/". Every other form was recovered in notes and in the PDF: doi.org links, "doi:", bare, upper case,
a trailing period, and parentheses.

## After the measurement (not blind): the fix

`extract_dois` now also rejoins a DOI broken anywhere in its prefix, and a test covers both examples. The fix took
two steps. The first covered a break between digits ("10.274-" / "1/4740"). The rerun then still missed a break just
before the "/" ("10.2307-" / "/2259014"), and the second step covered that too.

The same sample after the fix (`results-after-fix.json`): **100/100 retracted papers alerted, 0/100 controls,
200/200 DOIs recovered (notes 100/100, PDF 100/100).** These reruns are not blind: the fix was written knowing which
DOIs failed. The blind result is the table above.

**What this does not show.** Whether Crossref and Retraction Watch know about every retraction. Papers cited without
a DOI (common in computer science reference lists). How often real researchers' notes carry DOIs at all. The
notebook here is synthetic.
