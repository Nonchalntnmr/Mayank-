# Research: test a hypothesis, then keep watching it

MAYANK's research tools answer one question: **what could break my hypothesis?** They read your notes with a model
you have allowed, and nothing is saved by a test.

**In one command.** `alter research start ~/notes --hypothesis "your hypothesis"` adds the notes (a folder, an
Obsidian vault or files), asks once before they may go to the model (`--yes` says yes; nothing is assumed, and a no
stops before any call), tests the hypothesis, keeps watching it, and says what to do each day. On a terminal it asks
for whatever it is not told. The sections below are each step on its own.

## Where your notes come from

- **Your Obsidian vault**, once you have sent it to that model's vendor: `alter permissions vault on --path <vault>
  --provider claude-cli`. Each section of each note is one note to the research tools. Never read: a note marked
  `private: true` or tagged `private` (`tags: [private]`, or a block list with `- private`), a section whose heading
  carries `#private` (`## Reviews #private`, with every section under it), and the folders of `vault.exclude`. A PDF
  in the vault is read (as passages, like `alter research add`) only when a note ALTER may read links to it
  (`![[paper.pdf]]`), never from an excluded folder, never over 50 MB; its DOIs reach the retraction check. A section
  keeps its identity when you edit it (its file and heading): a watch checks the edited words again and updates that
  section's alert instead of raising a second one; watches made before this change keep their place.
- **Folders and files of notes and papers** (`.md`, `.markdown`, `.txt`, `.pdf`): `alter research add ~/notes
  ~/papers`. They are stored on this computer as untrusted documents (source "notes"); a file already added is
  skipped. They go to a model only after `alter research allow claude-cli`, and `alter consent revoke` takes that
  back. A PDF becomes passages of a few sentences each, with its reference list cut; the reader is the `pdf` extra
  (`pip install "contextual-intelligence[pdf]"`; the installer includes it). A scanned PDF has no text to read and is
  left out with that reason: there is no OCR. A paper of 15 pages is about 30 notes.
- **What ALTER already keeps for you** (your memory), under the consents you gave it.

From the terminal: `alter research test "…"`, `alter research watch "…"`, `alter research check`,
`alter research watches`, `alter research papers WATCH on|off`.

## A receipt of a test

`alter research test "…" --receipt run.md` (or `run.json`) writes what the run did, line by line, each line labelled
by kind: **source** (quoted verbatim from a stored note, with its file and that file's sha256), **model** (the model's
judgment: an assumption list, a threat's reason and strength, a coverage grade; never evidence by itself),
**assumption**, **computed** (counts, cost, hashes, times) and **external** (Crossref). It says what left the computer
and to whom, from the egress audit entries written during that run, and whether the audit chain verifies. It makes
no model call. `experiments/demo/` keeps the receipt of a live run on public court and agency documents.

## Which model reads them

By default the Claude Code login on this computer (`claude-cli`, Claude Haiku), so a researcher with Claude Code
needs nothing else. Without it, name another with `--provider` and `--model` on `research test` and `research watch`
(a watch keeps the model it was started with):

```
alter research allow local
alter research test "…" --provider local --model llama3.1      # Ollama on 127.0.0.1:11434; notes never leave
alter research allow openai
OPENAI_API_KEY=… alter research watch "…" --provider openai --model gpt-5-mini
```

`ALTER_RESEARCH_PROVIDER` and `ALTER_RESEARCH_MODEL` set the defaults. `local` reads `PCIM_LOCAL_BASE_URL` (any
OpenAI-compatible server: Ollama, LM Studio, llama.cpp), `anthropic` reads `ANTHROPIC_API_KEY`, `google` reads
`GEMINI_API_KEY`. The measured results below are for Claude Haiku; a smaller local model will miss more, and nothing here has
measured by how much.

## Test a hypothesis

On MAYANK's home, write the hypothesis and choose **Test a hypothesis** (or `POST /v1/mayank/invalidate` with
`{"hypothesis": "..."}`). `src/pcim/invalidate.py` then:

1. lists the assumptions the hypothesis silently rests on (measurement, scope, confounds, mechanism, replication);
2. reads your notes: all of them for up to 120, or, for more, the ones a model's inclusive first pass keeps plus the
   ones nearest each assumption by the local embedder;
3. judges them two ways: in small batches, each note against the hypothesis and every assumption, and all together,
   for what only shows when two notes are compared;
4. checks each candidate once more for how strong it is and whether another of your notes already answers it.
   Nothing is dropped: a doubtful one is kept as weaker, an answered one is kept and marked.

Each threat has a type: a direct contradiction, one that breaks what the hypothesis rests on, a counterexample, a
confound, a failed replication, a measurement problem, a scope limit, reverse causation (the effect may drive the
cause), selection (who or what got into the sample: survivorship, attrition, self-selection), identification (the
design cannot isolate the effect, even with no particular confound named) or a rival interpretation (the same result
fits another account as well).

**Addressed, not removed.** In interpretive work a note often answers an objection without being able to remove it:
an argument against it, a reading of the evidence that favours the hypothesis. Such a threat is marked *addressed,
still standing*, with your note beside it. It stays among the live threats (after an open one of the same strength),
and a watch still raises it; only a note that fully removes a threat mutes it. Not yet measured.

The panel lists the strong and moderate threats first, then the weaker ones, then the ones your notes answer, each
with the note, the assumption it attacks and why. The field gathers those notes. A test takes about a minute and, on
Claude Haiku, about two cents for a few dozen notes.

**A short list first.** Threats that attack the same assumption in the same way with nearly the same reason are one
argument (`invalidate.condense`, by the local embedder, no model call), shown once with how many notes and how many
distinct files back it: many passages of one document count as one source. The terminal and the panel show every
strong argument and the five best-backed moderate ones; the rest are counted, and `alter research test … --all` or
the panel's "show all" lists every threat. Nothing is removed from the report. On the recorded development runs this
made the list 37% shorter with 44% fewer decoys, but 13 of 69 planted threats that had their own line moved into a
group or behind "show all" (`experiments/condense/README.md`, in-sample). With the lexical embedder (`--no-semantic`
installs) threats rarely group, so every moderate one is shown.

**What it is and is not good at, measured.** On the development scenarios
(`experiments/invalidate/results/dev-v3-haiku.json`), the full list held 96 to 98% of the planted threats, every one
that works through a hidden assumption, but also more than half of the decoys. Cut to the length of a well-prompted
single answer from the same model, it found about the same. A test is a thorough first pass, not a better reasoner
than the model it uses.

## One record per hypothesis

`alter research start` keeps its test on the watch it starts. One record holds everything about the hypothesis:

- its wording now, and each earlier wording;
- its assumptions, with your word on each;
- each threat the test found, kept as an **objection** with:
  - an id (`obj_…`) and a state: `open`, `resolved` or `reopened`;
  - the exact passage, the file it came from and the passage's sha256;
  - every decision on it, oldest first. A second decision is added to the first, never written over it.
- the threats another note of yours answers;
- the notes the test read as **supporting** the hypothesis, with their passages;
- what the last test could not decide.

The watch reuses the test's assumptions, so starting one costs no second model call.

```
alter research show WATCH [--json]          the whole record (the page and the API show the same one)
alter research assume WATCH confirm all     the assumptions hold
alter research assume WATCH correct 2 "…"   how assumption 2 should read (the old wording is kept as "was")
alter research assume WATCH drop 3          it does not hold; restore 3 takes that back
alter research assume WATCH add "…"         one of your own
alter research decide WATCH obj_… retain|revise "why" [--to "new wording"]
alter research retest WATCH                 test again, as worded now, with the assumptions as you left them
```

**On a terminal, `start` asks** whether the assumptions hold: Enter confirms them all, a number corrects that one,
and `d` with a number drops it. With `--yes` it doesn't ask.

**What `retest` reads.** It reads your assumptions as you left them, without dropped ones. It doesn't work them out
again.

- A new threat becomes an open objection.
- A note that already has an objection keeps it, with its decisions.
- An objection on an assumption you dropped stays open until you decide it, and says that its assumption was dropped.

**When an objection comes back.** A note added later can make the same argument as an objection you resolved.

1. The watch first asks whether anything you kept answers it. Your recorded reasons count, since they are kept as a
   note.
2. If something does, the note stays quiet. It is muted, and the objection stays resolved.
3. If nothing answers it, and its reason is close to the resolved objection's, that objection is **reopened**. The
   new passage, its file and sha256 are attached, and you decide again. Your earlier decisions stay on it.
4. Closeness is measured by the store's embedder, at the same cut the test uses to group threats. No model is
   called.

A different argument becomes a new open objection. When a note that answered a threat is deleted, the threat comes
back, reopened.

**Measured (preliminary).** Your reasons often do not keep a restated objection quiet. On 12 held-out scenarios × 2
runs (`experiments/reopen/RESULTS.md`), the answer step found the recorded reasons answering only 8 of 24 repeats.
The other 16 came back as alerts; ordinary retrieval let 14 back. Reopening does not change whether an alert is
announced. It decides only how it is filed: on the resolved objection, or as a new one.

**When only your own reasons answered it.** A threat that your own earlier reasons answered is muted, but it is not
hidden. A reason is not evidence. `alter research show` lists such threats as "answered only by your own earlier
reasons", and the digest marks them. `alter research reopen WATCH OBJECTION|NOTE "why"` opens any objection again,
with your reason, without deleting anything; earlier decisions stay.

**What raises an alert.** Only a moderate or strong threat does. A slight one is kept on the record, with `material`
false, without interrupting you. The digest counts slight ones as minor and lists reopenings.

Assumption changes are kept in the record's assumption log. The audit log records each action, never the words. The
record's shape is contract `mayank/1` ([MAYANK_API_V1.md](MAYANK_API_V1.md)).

## You, measured alone

Before `alter research start` reads your notes, it asks two things on a terminal: how sure you are that the
hypothesis holds (0 to 100), and the threat you expect most. Either can be skipped, or given as `--predict 70` and
`--expect "…"`.

- **After the test,** it says whether MAYANK found the threat you expected. The match is by closeness in meaning,
  with no model call. A miss means one of you missed something.
- **When you stop watching,** `alter research stop WATCH --held|--failed` records how it went, and your prediction
  is scored against that.
- **In the report,** `alter research report` gives your calibration over your watches as a Brier score (0 is perfect;
  always guessing 50 gives 0.25), and how often you saw the main threat coming.
- **What it measures** is you, not MAYANK. A prediction given later (`alter research predict WATCH 40 "…"`) is marked
  as given after results.

## Keep watching

**How each new note is checked.** Since 2026-12-23 the default is one call. It holds the hypothesis, the 8 kept notes
nearest the new note, and the note: the ordinary-retrieval arm of the watch experiment. On the pre-registered
held-out scenarios it matched the earlier two-step check (detect, then look for an answer) at about a third of the
cost, and it matched it again after an objection was resolved (`experiments/watch/RESULTS.md`,
`experiments/reopen/RESULTS.md`).

- `alter research method WATCH two-step` switches a watch back, and the record's `method` says which one it uses.
- `ALTER_WATCH_METHOD=two-step` makes two-step the default for new watches.
- Papers found for a watch are still checked the two-step way, since that path was not part of the comparison.

**Your decisions are part of the check.** Once you have decided an objection, each new note is read alongside it.
The note is shown with your reasons and, if you gave it with `--unless`, what would change your mind.

- A restatement that your decision answers stays quiet. It is listed as answered by your own reasons, a reason and
  not evidence, and you can reopen it.
- A note with evidence your reasons do not cover, or one that meets your condition, raises an alert.
- With nothing decided, the check is exactly the measured one.

**Measured** (pre-registered, a fresh held-out set of 16 scenarios × 2 runs, `experiments/reopen/RESULTS.md`
addendum):

| | with your decisions | without |
|---|---|---|
| restatements that came back | 3 of 31 | 9 of 31 |
| notes breaking the reasons that were caught | 32 of 32 | 30 of 32 |

This is not significant (p = 0.07), and the result is preliminary.

After a test, **keep watching this hypothesis** (or `POST /v1/mayank/watches`). From then on, every record you add
is checked as MAYANK finds it (`src/pcim/watch.py`): the new record against the hypothesis, and, if it could break
it, whether a record you already keep fully answers it. The page checks when it opens and when records arrive, and
only new records cost a call. **watching** at the bottom left lists each watch, its alerts, and the ones your notes
already answered; **stop watching** ends one. `GET /v1/mayank/watches` lists them; `POST /v1/mayank/watches/check`
checks now. One check per watch runs at a time, whether it comes from the app or a terminal (a lock file next to the
store, dropped by the system if the process dies): a second check waits two seconds, then leaves that watch alone and
says so (`busy` in the reply; "Already being checked elsewhere" in the terminal). A stop or a rating made while a
check runs is kept.

**What you decide.** An alert asks for a decision: keep the hypothesis as it is, or revise its wording, and why.
`alter research decide WATCH ALERT retain "why"` or `alter research decide WATCH ALERT revise "why" --to "the new
wording"` (or **record your decision** under the alert in **watching**; `POST /v1/mayank/watches/{id}/alerts/{note}/decision`)
keeps it with the alert and in the watch's history, on this computer, with no model call. A revision changes what
the watch checks from then on; it does not check your older notes against the new wording (`alter research test` does).
Your reasons are also kept as a note of yours, known to the watch at once, so a later objection they respond to is
shown with them (`--no-note` keeps them only with the alert). `alter research history WATCH` (`GET
/v1/mayank/watches/{id}/history`) shows the first wording, each decision with its reasons, and the wording now;
`alter research report` counts the decisions, and the audit log records each one, never its words.

**A reply that cannot be read decides nothing.** If the model's verdict on a new record or paper is not readable (not
JSON, or no clear yes or no on whether it threatens the hypothesis), the record is *unknown*: it is never taken as "no
threat", it does not count as checked, and the next check tries it again. The terminal says "Not checked yet: N",
the reply carries `unknown` per watch (and `unknown_papers`), and the audit entry counts them. Before this, such a
reply was read as "no threat" and the record was never looked at again. Assumptions that cannot be read are marked
as not worked out (`assumptions_unknown`), never shown as a hypothesis that rests on nothing.

**A digest, every morning.** `alter research digest` says, in one line and then in detail, what the watches did since the
last digest: "312 new papers checked · 1 could break your hypothesis · 3 objections muted (your notes answer them) · 1
cited paper retracted". It lists the alerts, an example of a muted objection with the note that answers it, new
retraction notices, and the alerts not yet rated. It makes no model call: it reads what the checks stored.
`--since 2026-12-01` looks back without resetting, and `--json` is for scripts. `alter research check --quiet` checks
everything and prints nothing; it exits 3 when there is something new, 0 when not (`--json` prints the new alerts
instead). To run it every morning at 8 with cron (`crontab -e`; cron mails what a job prints):

```sh
0 8 * * * alter research check --quiet; [ $? -eq 3 ] && alter research digest
```

On macOS, launchd runs a job even after the laptop was asleep at 8. Save as
`~/Library/LaunchAgents/com.alter.research-digest.plist`, then `launchctl load` it. The digest goes to the log
file:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>com.alter.research-digest</string>
  <key>ProgramArguments</key><array>
    <string>/bin/sh</string><string>-c</string>
    <string>$HOME/.local/bin/alter research check --quiet; [ $? -eq 3 ] &amp;&amp; $HOME/.local/bin/alter research digest</string>
  </array>
  <key>StartCalendarInterval</key><dict><key>Hour</key><integer>8</integer><key>Minute</key><integer>0</integer></dict>
  <key>StandardOutPath</key><string>/tmp/alter-digest.log</string>
</dict></plist>
```

**What nobody has checked.** A threat that is in none of your notes cannot be found by reading your notes. So each test also grades every assumption the hypothesis rests on against the notes nearest it: **checked** (a note reports a result that would have come out differently were the assumption false), **partly** (a note bears on it but leaves a gap) or **no**. A confound note is not evidence on causal direction, and two groups do not test a linear relation. The ones graded no are listed first, each with what is left unchecked. It is one extra model call (about $0.004 on Haiku). If the reply cannot be read, coverage is shown as unknown, never as a blind spot. The same holds for every step:
a reply that cannot be read decides nothing. A screening reply that cannot be read keeps its whole batch; a note the
judge's reply leaves out (or cannot be read about) is judged once more and, if it is still not judged, listed as
**not judged**, and "nothing threatens it" is then said only of the notes that were judged; a reviewer's reply that
cannot be read verifies nothing and drops nothing (the threats are shown as found, counted as not double-checked);
assumptions and the read-together pass that cannot be read are said to be so. The terminal, the page and the receipt
("What it could not decide") all show it, and the audit entry counts the notes not judged. **Not measured yet**: on the demonstration's notebook it graded 5 of 10 assumptions unchecked, and a first, looser wording graded all 10 checked. That is why the rule is strict.

**Is a paper your notes rest on still standing?** `alter research retractions on` (or **check the papers my notes cite** in the watching panel) collects every DOI your notes, vault and added PDFs cite, reference lists included, and checks them with Crossref, which carries the Retraction Watch database. It runs about once a day, with `alter research check` or the app's own checks. Only the DOIs go there, never a note. A retraction, an expression of concern or a correction is raised once (again only if it gets worse), with the notes and PDFs that cite the paper and the watched hypotheses that rest on those notes. Measured (`experiments/retractions/`): 100 papers named by random Crossref retraction notices and 100 random articles, written into notes and a PDF reference list in seven ways. Blind, 99 of 100 retracted papers were alerted and no control was. The one miss was a DOI broken across a line inside its prefix, which is now handled. No model is called. A paper cited without a DOI cannot be checked.

**A whole library at once, with nothing set up.** `alter research scan ~/Zotero/storage` (any folders or files of PDFs and notes) reads every DOI in them, a PDF's reference list included, and asks Crossref the same way, at once: how many files and DOIs it found, then every cited paper that is retracted, under an expression of concern or corrected, worst first, with the files that cite it. It needs no `alter setup`, no consent and no model, stores nothing (`--keep` adds the files as notes, as `research add` would), follows no symbolic link, and keeps the same size limits. `--json` prints the whole result; it exits 3 when something cited is retracted or under concern, 0 otherwise, 1 when Crossref could not be reached, 2 on a usage error. Crossref's public pool takes one request a second for 40 DOIs, so 4,000 distinct DOIs take about two minutes. The public site's [check page](https://mayank-site-orcin.vercel.app/check.html) does the same for a pasted reference list, in the browser.

**Rate every alert.** Each alert has three buttons in the watching panel, **useful**, **already knew** and **noise** (or `alter research rate WATCH ALERT useful|knew|noise`; `alter research check` prints the command for each alert). Pressing the chosen one again takes it back. The ratings stay on this computer; the audit log records the verdict, never the alert's text. `alter research report` counts, per watch, what was checked, what was raised and how it was rated, and the share of rated alerts that were useful; `alter research report --json` prints the same counts with no hypothesis, note or paper text, so they can be shared as they are. Whether the watch's alerts are worth reading is the next thing to measure, and only people rating real alerts can measure it.

**New papers.** A watch can also look at what is published: **also watch new papers** in the watching panel, or
`alter research papers WATCH on` (`src/pcim/papers.py`). The model writes two to four search queries from the
hypothesis and its assumptions, once; you see them, because they are what goes to OpenAlex (a free index of scholarly
works in every field) and nothing else does: no note, no record, no name. At each check, the works published since
the last one are fetched, the fifteen nearest the hypothesis and its assumptions are kept, and each is checked like a
new note, against your notes. On a first run for the demonstration's street-tree hypothesis it flagged three 2026
papers whose findings bear against a single canopy-cooling coefficient, for $0.02. **Paper watching has not been
measured** the way note watching has. Without an API key OpenAlex allows about 100 searches a day from one address
(1000 credits; a search costs 10), so about 25 checks of a watch with four searches; past that, a check says the
daily limit is used up, and the papers it missed come at the next check.

**Measured.** The keeps-watching experiment (`experiments/watch/PROTOCOL.md`, committed before the held-out run;
`experiments/watch/RESULTS.md`): 14 held-out research scenarios nobody tuning the watch had read, notes arriving one
at a time, three runs of each arm, all on Claude Haiku 5.5.

| | threats caught | false alarms on decoys | objections the notes already answer, raised anyway | cost |
|---|---|---|---|---|
| the model, each new note alone | 93% | 28% | 67% | $0.29 |
| the model, every note re-read at each arrival | 85% | 9% | 14% | $0.70 |
| MAYANK's watch | 89% | 19% | 27% | $0.88 |

Against checking each new note with the model alone, the watch raised 39 points fewer of the objections the notes
already answer (fewer in 8 of the 14 scenarios, more in none; sign test p = 0.008) and caught 4 points fewer threats,
which met the protocol's criterion. Re-reading every note at each arrival raised fewer false alarms still, but missed
15% of the threats. The watch cost the most of the three in this test, under a tenth of a cent per note. These are
written scenarios on one model; the human pilot has not run.

**Against ordinary retrieval.** This comparison was pre-registered in an addendum and run on 2026-12-22, on the same
14 scenarios with three runs each. The retrieval arm was one call with the hypothesis, the 8 kept notes nearest the
new note, and the note.

| | threats caught | false alarms on decoys | objections the notes already answer, raised anyway | cost |
|---|---|---|---|---|
| ordinary retrieval | 88% | 16% | 18% | $0.36 |
| MAYANK's watch | 91% | 20% | 21% | $1.03 |

**The watch is not better.** Neither difference is significant, and the criterion was not met. The gain over
checking each note alone comes from reading it with related notes in view, which ordinary retrieval also does.

**After an objection is resolved** (preliminary, `experiments/reopen/RESULTS.md`): on 12 held-out scenarios × 2 runs,
both designs caught every note that broke the reasons the researcher recorded. Both also raised again most of the
repeats those reasons answer: 16 of 24 for the watch, 14 of 24 for retrieval. A recorded decision does not yet keep a
resolved objection quiet.

## What leaves your computer

Every model call goes through ALTER's governance, exactly as a question does: only records this provider's vendor
may receive (consent and egress; `alter permissions provider claude-cli on`), never a record that looks like it holds
a credential, every payload checked before it leaves, and each test, watch and check in the audit log with its
counts (`mayank.invalidate`, `mayank.watch`, `mayank.watch.check`, `mayank.watch.stop`). Watches are kept in your
encrypted policy state, by record id.

## On the public demonstration

The static site cannot call a model. It shows a test and a watch recorded once with Claude Haiku on its made-up
notebook (`scripts/mayank_site/invalidate_demo.py`, kept in `scripts/mayank_site/demo-invalidate.json`), and says so.
