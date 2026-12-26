# Decisions

Earlier ones: `docs/ENGINEERING_LEDGER.md` section 3. Newest first.

## 2026-12-24

- **Decline a sum that is not read whole.** A number left unused, or written as a word, means it was misread. The check
  recomputed the reading, so it could not catch a wrong one. Cost: fewer sums are done locally.
- **Something wanted becomes a plan, not a chat answer.** Only at the terminal's front door; the phone path is
  unchanged. It runs nothing. `mayank ask "…"` gives the plain answer.
- **`mayank demo` shows a recorded run by default.** It needs no login, costs nothing and says it is a recording. The
  recording is the first live run, unedited.
- **A run with no model reply is failed, not done.** It can then be queued again.
- **Changing a workspace's folder, command or confinement ends its autonomy grants.** The approval was for the old one.
- **A limit error still tries the next model; a timeout does not.** Limits can be per model and fail fast; a hung login
  hangs for every model.
- **No work on calculator coverage beyond this.** A small model is right on these sums for a fraction of a cent. The
  local path is worth having for privacy, speed and use offline, not for accuracy.
- **No new subsystems.** Voice, camera and task trees wait for evidence that the core is wanted.
