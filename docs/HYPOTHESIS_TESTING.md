# Research: test a hypothesis, then keep watching it

MAYANK's research tools answer one question: **what could break my hypothesis?** They read the notes ALTER keeps for
you (your memory records), with a model you have allowed, and nothing is saved by a test.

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

The panel lists the strong and moderate threats first, then the weaker ones, then the ones your notes answer, each
with the note, the assumption it attacks and why. The field gathers those notes. A test takes about a minute and, on
Claude Haiku, about two cents for a few dozen notes.

**What it is and is not good at, measured.** On the development scenarios
(`experiments/invalidate/results/dev-v3-haiku.json`), the full list held 96 to 98% of the planted threats, every one
that works through a hidden assumption, but also more than half of the decoys. Cut to the length of a well-prompted
single answer from the same model, it found about the same. A test is a thorough first pass, not a better reasoner
than the model it uses.

## Keep watching

After a test, **keep watching this hypothesis** (or `POST /v1/mayank/watches`). From then on, every record you add
is checked as MAYANK finds it (`src/pcim/watch.py`): the new record against the hypothesis, and, if it could break
it, whether a record you already keep fully answers it. The page checks when it opens and when records arrive, and
only new records cost a call. **watching** at the bottom left lists each watch, its alerts, and the ones your notes
already answered; **stop watching** ends one. `GET /v1/mayank/watches` lists them; `POST /v1/mayank/watches/check`
checks now.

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

## What leaves your computer

Every model call goes through ALTER's governance, exactly as a question does: only records this provider's vendor
may receive (consent and egress; `alter permissions provider claude-cli on`), never a record that looks like it holds
a credential, every payload checked before it leaves, and each test, watch and check in the audit log with its
counts (`mayank.invalidate`, `mayank.watch`, `mayank.watch.check`, `mayank.watch.stop`). Watches are kept in your
encrypted policy state, by record id.

## On the public demonstration

The static site cannot call a model. It shows a test and a watch recorded once with Claude Haiku on its made-up
notebook (`scripts/mayank_site/invalidate_demo.py`, kept in `scripts/mayank_site/demo-invalidate.json`), and says so.
