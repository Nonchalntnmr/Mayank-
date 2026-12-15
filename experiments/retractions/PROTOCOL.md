# Retraction watch: protocol (written before the sample was drawn and before any measurement)

**Question.** If a researcher's notes and PDFs cite retracted papers, does the retraction watch
(`src/pcim/retractions.py`, `mayank.retractions_check`) alert on every one of them as retracted? And does it stay
silent about papers that were not retracted?

**Material** (`run.py sample`, frozen to `sample.json` and committed before `measure` runs):
- **Retracted papers:** 100 papers, each named by a random Crossref retraction notice.
- **Controls:** 100 random Crossref journal articles. A control's truth comes from the notice side
  (`filter=updates:<doi>`). The watch reads the other side (each paper's `updated-by`), so the truth is not read
  through the code being measured. A control that some notice retracts moves to the retracted set and is reported.

**Notebook** (`run.py measure`): a throwaway home.
- **How the DOIs are written:** each DOI appears in one of seven ways people write DOIs: a doi.org link, `doi:`,
  bare, upper case, with a trailing period, in parentheses, or broken across a line.
- **Where they appear:** half are in notes. The other half are in the reference list of a PDF that is added with
  `alter research add` and read by `pdftext`.
- **The run:** the check is turned on and run once against the live Crossref. No model is called.

**Measures:**
- **Recall:** retracted papers alerted as retracted.
- **False alerts:** controls alerted as retracted.
- **Extraction:** cited DOIs recovered by the citation index, for notes and for the PDF.
- **Reported:** other notices on controls (corrections, expressions of concern) and the time taken.

**What counts as working** (decided now):
- recall of at least 95%;
- no control alerted as retracted;
- at least 98% of DOIs recovered from both notes and the PDF.

Every miss and every false alert is listed with its reason, whatever the result.

**Known limits, stated now.**
- Both directions are Crossref's data, so this measures the pipeline (finding DOIs as people write them, batching,
  reading the notices) against Crossref's own records, not Crossref's completeness.
- A retraction that Crossref and Retraction Watch don't know about is outside what this can catch.
- A paper cited without a DOI is outside it too. Reference lists in computer science often carry none.
- The notebook is synthetic.

**Cost.** No model calls. A few hundred Crossref requests, one a second (the public pool's limit).
