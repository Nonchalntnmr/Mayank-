# Releasing the public demonstration

The public demonstration (https://mayank-site-orcin.vercel.app) is a static build of MAYANK over made-up records.
It is released by one script, run on purpose. A merge to main never releases anything.

```
PYTHONPATH=src NODE_PATH=<node_modules with playwright> \
  python scripts/mayank_site/release.py --link <folder linked to the Vercel project> --credit "<who made it>" [--promote]
```

Without `--promote` it stops at a tested preview, and nothing public changes. With it, the gates run in order, and
the first that fails stops the release:

| gate | what it proves |
|---|---|
| on origin/main, required checks passed | the commit is merged, and every check branch protection requires passed on it |
| built | a clean, detached worktree of that commit built the site |
| artifact gate | no file, text or binary, carries this machine's identifiers (`pcim.identity_scan.marks`), a secret-looking string or an absolute path; the credit is on the page, and its words nowhere else |
| journeys on the build | `scripts/mayank_site/smoke.cjs` passes in a browser on the build, served locally |
| preview serves the tested bytes | the preview deployment serves every file byte for byte (Vercel's injected toolbar aside) |
| production copy serves the tested bytes | the production deployment the promotion makes is checked the same way, before the domain moves to it |
| public URL serves the release | the public page's bytes are the build's |
| journeys on the public URL | the same journeys pass on the real public URL |

If either of the last two fails, production goes back to the deployment it had before, and the script checks that it
did. `--drill-rollback` proves that path on the real infrastructure: once the public URL serves the release, it
fails on purpose, and the real rollback runs and is checked. Release again afterwards. A record of each release goes to `~/.alter/releases/`, outside the repository, because deployment URLs carry the
Vercel team's name. It holds the commit, every file's sha256, the deployments and every gate's result.

`smoke.cjs` checks, on desktop and phone:
- the page reaches ready, with no page error and no request to another origin;
- it says it is a demonstration, and the credit is visibly on screen;
- a thought explored from the home gathers at least three records, the strip says so, and put back returns the field;
- the demo button closes the home's card, the demo's fourth step gathers, and the next step puts it back;
- every page, the why and evidence pages included, arrives with the security headers and trips nothing in the CSP.

## Security headers

The build writes `vercel.json`, which tells the host which headers to send with every file:
- **a content security policy:** scripts only from the site itself, inline ones by their sha256, and MediaPipe's CDN
  for the camera hands; no framing; no plugins; no `<base>` or form targets;
- **nosniff**, **a referrer policy** and **a permissions policy** (camera and microphone for this site only, and
  nothing else).

Before a release, `scripts/mayank_site/serve_static.py` serves the build with the same headers, so the journeys run
under the policy the public site will send. A blocked script stops the release there. The host reads `vercel.json`
and never serves it, so the served-bytes check skips that one file, and the artifact gate still scans it.

## Why merges don't deploy

The Vercel project was once linked to this repository. On every merge to main, Vercel then built the repository root,
which has no site. It took 281 ms ("Skipping cache upload because no files were prepared"). The empty deployment was
marked Ready, so it was promoted, and every path served 404 from #131 until 2026-12-10. The link was removed that day.

Linking it again would need two things:
- a build of the real site inside Vercel's builder, and production deployments from main turned off, so that only
  this gate promotes;
- the bot's preview comments switched off, since their URLs carry the Vercel team's name into a public repository.

Until both exist, releasing through this script is the only path to production.

## After a rollback

A rollback pins the domain. A promotion of a preview then makes a production copy, but the domain stays where the
rollback left it until that copy is itself promoted. The script handles both cases. Vercel refuses (422) to roll
back to the deployment production already has; that means nothing moved, and the script treats it so.
