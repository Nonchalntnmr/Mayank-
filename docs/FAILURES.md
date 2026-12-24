# What failed, and what is still broken

Older lessons: `docs/ENGINEERING_LEDGER.md` section 5.

## Still open after 2026-12-24

- **Killing MAYANK outright leaves its `claude` process running** until that call ends.
- **A failed goal turn is retried with little delay** and no growing pause.
- **The server's token alone can grant a provider consent** (`/v1/consent`). Anyone with the token already reads the
  store, so this widens what a stolen token can do.
- **The kernel's reading check declines correct readings** that use 100, 12 or 60 (19 of 50 in `docs/BENCHMARKS.md`).
- **Requests that refer to something missing** ("the attached file") are not always noticed before a model is asked.
- **A real local model has not been tried.** The tests use a stand-in server.
- **Tests on the host are unconfined on macOS** (ledger item 5, being worked on separately).
- **The page** still has small tap targets, a low-contrast "keep watching" button and internal words.

## Found and fixed

- The calculator showed wrong answers as checked: "10% of 50% of 200" gave 5, "15% of 240 and 20% of 80" gave 36, 400
  a month for ten years was read as one deposit. The check repeated the misreading.
- "Nothing in your notes threatens it" was shown when no note had been read.
- Private notes saved on Windows (or with a byte-order mark) were read as public.
- DOIs in sensitive notes were sent to Crossref; the public check page sent private BibTeX notes and file paths.
- "Plant" was read as "plan", "postgres" as "post", and a request no word placed was recorded as "code".

## Wrong turns in this sprint

- A guard for "7k" also refused "7 m height"; a test caught it.
- The suspicion that the model aliases had drifted was wrong; three live calls settled it.
- An audit said the page badge overlapped the buttons on the phone as well. Measured, only the desktop did.
- Work on calculator phrasings went on before the direct comparison was run. The comparison should have come first.
