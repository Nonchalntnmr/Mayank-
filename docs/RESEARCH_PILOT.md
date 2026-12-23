# Trying MAYANK on your own research: a two-week pilot

MAYANK reads your research notes and tells you what in them could break your hypothesis. Then it keeps watching:
each note you add is checked against the hypothesis, and you are told when one could break it, unless your own
earlier notes already answer it. You decide what to do about it; MAYANK never decides for you.

**What has been measured, and what has not.**

- **Against ordinary retrieval.** In a pre-registered test on 14 written research scenarios (Claude Haiku, three
  runs each), the watch was **not better** than one call that shows the model the 8 notes nearest each new note.
  - It caught 91% of the planted threats against 88%.
  - It raised objections the notes already answered 21% of the time against 18%.
  - It cost about three times as much.
  - Neither difference is significant (`experiments/watch/RESULTS.md`).
- **Against checking each note alone.** Both are far quieter than checking each note on its own, which raised 67%.
- **After you resolve an objection.** A preliminary test found that neither design keeps it quiet when it is
  restated: about two-thirds came back (`experiments/reopen/RESULTS.md`).

It has not been measured with real researchers on real notes. That is what this
pilot is for, so your honest ratings, including "noise", are the most useful thing you can give.

How the results are read was fixed before anyone started (`docs/release/RESEARCH_PILOT_PROTOCOL.md`).

## What you need

- A Mac or Linux computer, Python 3.12 or newer, and `git`.
- The Claude Code CLI, signed in to your own Claude account (model calls go through it), or a local model
  (`docs/HYPOTHESIS_TESTING.md`, "Which model reads them").
- Your notes as Markdown, text or PDF files: a folder, several folders, or an Obsidian vault.

## Setting up (about ten minutes)

```sh
git clone https://github.com/Nonchalntnmr/Mayank-.git ~/projects/mayank
cd ~/projects/mayank && scripts/install_alter.sh
alter setup
alter research start ~/path/to/your/notes --hypothesis "your hypothesis, in one sentence"
```

`alter research start` adds your notes, asks once before they may go to the model (nothing is sent until you say
yes), lists what could break the hypothesis, and starts watching it.

## Each day (a few minutes)

1. Run `alter research check` after you add notes. It can also run every morning (`docs/HYPOTHESIS_TESTING.md`).
2. `alter research show WATCH` lists everything on your hypothesis:
   - its assumptions;
   - each objection, with its id (`obj_…`), the exact passage, the file it came from, and the passage's sha256;
   - the notes that support it.
3. Correct the assumptions if they are wrong: `alter research assume WATCH correct N "words"`, `drop N`, or
   `confirm all`.
4. Rate what it raises: `alter research rate WATCH OBJECTION useful|knew|noise`.
5. Record what you decided:
   - `alter research decide WATCH OBJECTION retain "why"` keeps the hypothesis;
   - add `--unless "what would change your mind"`, and later notes are checked against it;
   - or `alter research decide WATCH OBJECTION revise "why" --to "the new wording"` changes the hypothesis.
6. If something should not have been closed, run `alter research reopen WATCH OBJECTION "why"`.
7. When you stop, say how it went: `alter research stop WATCH --held` or `--failed`. Your prediction from the start
   is scored against it.

`alter research history WATCH` shows how your hypothesis and your reasons changed. The browser view
(`mayank cockpit`) shows the same record under **Mind**, and what needs you under **Now**.

## What leaves your computer

- Your hypothesis and the notes MAYANK reads go to the model you allowed, only when it tests or checks. Nothing
  else of yours does.
- Optional: watching new papers sends only search queries the model wrote to OpenAlex; checking whether a cited paper
  was retracted sends only DOIs to Crossref. Both are off until you turn them on.
- Notes marked `private: true` or tagged `private` in their frontmatter, and sections under a heading tagged
  `#private`, are never read, whether you add a folder or connect an Obsidian vault.

## What we ask you to share

Once a week, or at the end, the output of:

```sh
alter research report --json
```

It holds counts only: notes and papers checked, alerts, your ratings and decisions, what it cost, and on which days
(counted from your first watch, never as dates) you used it. It holds no hypothesis, note or paper text. Read it
before you send it. A short conversation about what helped and what did not is worth as much as the numbers.

## Stopping

- `alter research stop WATCH` stops one watch; its alerts and decisions stay with you.
- `alter research disallow claude-cli` takes back the consent: nothing more is sent.
- Everything MAYANK keeps is on your computer, in `~/.pcim` (the program is in `~/.alter`).

Questions or problems: reply to whoever invited you to the pilot.
