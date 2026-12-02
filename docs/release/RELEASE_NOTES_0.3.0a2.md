# ALTER 0.3.0a2 (alpha)

**What it is.**
- The second alpha: everything merged to `main` since 0.3.0a1 (2026-11-21), through #79.
  `CHANGELOG.md` lists every change with its pull request.
- **Alpha:** it works end to end, but is not validated by people. The human pilot (`PILOT.md`) has
  not run.
- **The gate stays CONDITIONAL** (`READINESS.md`).
- **No performance claim** over direct model execution. eval_v7 (ALTER goals against direct
  execution) failed item 3a; eval_v8, a second attempt on a fresh pool, passed all six items. Neither
  claims that ALTER does better than direct execution.
- **The first release with signed files.** The wheel, the sdist and a software bill of materials
  each carry signed build provenance (below). No earlier version was published as a release.

## New

- **MAYANK**, ALTER's state as one explorable field at `/mayank` on `pcim serve`
  (`docs/MAYANK.md`):
  - eight forms, following the audit chain live, acting only through ALTER's existing routes;
  - Obsidian vault notes and each project's git history (subjects and dates, never authors) as
    records, a time-lapse, three-model debates and an autopilot;
  - a voice-first interface with a microphone-consent notice, and a natural voice that runs on this
    computer (Kokoro-82M: `alter voice`, `scripts/install_alter.sh --voice`);
  - `alter mayank` opens it signed in through a one-time code; the token never goes in a URL.
- **Beliefs** (`docs/BELIEFS.md`): a stated belief with a confidence, updated by Bayes' rule from
  evidence, with changes carried to the beliefs that rest on it; resolve-by dates, a due list
  (`alter beliefs`), and calibration scored once beliefs resolve.
- **Goal predictions:** a new goal asks once, in a terminal, how sure you are (1 to 99 %) that it
  ends done with no correction from you. Enter skips it. ALTER's own goal record settles it, and
  `alter config set predictions off` turns the question off.
- **Corrections:** `alter say <goal> "…"` to a finished goal, or `/fix …` in the conversation, starts
  a follow-up goal that records what it corrects. A follow-up that changes nothing waits for you;
  `alter goals accept` (or `/accept`) closes it as done, on your word.
- **Specialist runs:** a specialist engine and a persistent run service, shared by `alter runs` and
  the web dashboard. Confined test runs (Linux bubblewrap) are an option (`alter init
  --confine-tests`); by default tests still run on this machine after your approval, as in 0.3.0a1.
- **Onboarding and the pilot:** `alter setup`, `alter config`, `alter report` (the pilot's metrics
  from ALTER's own records) and `alter pilot "task" --estimate N`.

## Changed

- **Python 3.12 is the minimum** (it was 3.11): the lowest version CI tests.
- **License: Apache-2.0** (`LICENSE`, `NOTICE`). 0.3.0a1 had no license file.
- **The installer** installs the web dashboard by default (`--no-web` leaves it out), brings the
  venv's pip to the pinned, audited version, and builds its wheel with the license files.
- **The `anthropic` extra** accepts `anthropic` 2.x (`>=1,<3`), and the lock pins 2.14.0.
- **The context renderer's preamble is shorter** (833 to 508 characters, every rule kept).
  `CHANGELOG.md` gives the measurement and its limits.

## Fixed

- **Goals:** cancelling no longer resumes the model, and a cancelled goal never runs tools from a
  reply still in flight; a goal is not done when ALTER's own outcome line says the request is not
  reached; a test run whose worker died is stopped, not left running; `/accept` no longer refuses
  a goal that has just started waiting for you.
- **Safety-audit fixes:** a lost `master.key` is never replaced by a new one; one damaged goal record
  no longer takes ALTER down; undo no longer overwrites a change made after the write.
- **Elsewhere:** local embedding-model loading is quiet and offline (a cached load no longer
  contacts the model hub); MAYANK debates get three different models when Anthropic is allowed;
  the C10 identity scan reads new files; the installer keeps rollback wheels for builds that share
  a version.

## Security

- **Credentials are withheld from the model** on the agent path (replaced by placeholders), and the
  vault opt-in names its vendors. Every safety-audit finding is fixed, decided or accepted.
- **Dependencies:** 21 published advisories in four pinned packages were fixed. `pip-audit` checks
  the lock on every pull request, every push to `main`, weekly and at release; it reports none.
- **CodeQL** scans the code and the workflows. Its findings (HTTP response splitting in two local
  relays, a quadratic regex, linkable id hashes, path text in MAYANK errors) are fixed, and no alert
  is open.
- **The supply chain:** every action pinned to a commit SHA, Dependabot, private vulnerability
  reporting (`SECURITY.md`), and a threat model for the supply chain and CI
  (`docs/CI_SECURITY_MODEL.md`).

## Verify the files

`release.yml` builds the files from the tagged commit on `main` and signs their provenance with
Sigstore. To check a downloaded file:

```sh
gh attestation verify contextual_intelligence-0.3.0a2-py3-none-any.whl -R Nonchalntnmr/Mayank- \
  --signer-workflow Nonchalntnmr/Mayank-/.github/workflows/release.yml
```

Add `--source-digest "$(git rev-parse 'v0.3.0a2^{commit}')"` to pin the exact commit too. The
SBOM, `contextual_intelligence-0.3.0a2.cdx.json`, lists the exact pinned set the package is installed
with (`requirements-lock.txt`).

## Install and upgrade

```sh
scripts/install_alter.sh          # from a checkout of v0.3.0a2; or: scripts/install_alter.sh <the .whl>
alter setup
cd <project> && alter init --tests "<its test command>" && alter
```

**Upgrading from 0.3.0a1.** Run the script with the new wheel or checkout; it prints
`upgrade: 0.3.0a1 -> 0.3.0a2`. Your data in `~/.pcim` needs no step: 0.3.0a2 adds four tables (for
specialist runs) and new policy-state entries (beliefs, predictions) on first use, and changes none
of 0.3.0a1's tables. **Rolling back** to 0.3.0a1 keeps your data, and was checked both ways
(`ROLLBACK.md`).

## Known limits

- The human pilot has not run, so nothing here is validated by people.
- CI installs the package without the semantic stack and the voice engine, and only checks that they
  resolve against the lock. Their runtime is checked by hand.
- The confined test checks run on Linux in CI, but are not a required check.
- One maintainer: no review is required before a merge, and the dependency audit and CodeQL report
  on pull requests without blocking them.
