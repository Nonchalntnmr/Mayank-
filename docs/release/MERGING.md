# Merging without publishing an email address

This repository is public, and its history is not rewritten. Every commit that reaches `main` publishes its
author, its committer and its message for good. So pull requests are merged with `scripts/merge_pr.py`,
never with GitHub's merge button or `gh pr merge`.

## Why not the merge button

- **The button, and `gh pr merge` (the same API):** these author the merge commit with the account's primary
  email address, even with "Keep my email addresses private" turned on.
- **`gh pr merge --author-email <noreply>`:** refused with "Invalid email address".
- **`--rebase`:** keeps the authors, but stamps the personal address as the committer of every rebased commit.
- **`--squash`:** the squashed commit is made by the same API.

The only way to choose the identity on a merge commit is to make that commit yourself.

## What the script does

```
PYTHONPATH=src ~/projects/contextual-intelligence/.venv/bin/python scripts/merge_pr.py --pr N --head SHA --dry-run
PYTHONPATH=src ~/projects/contextual-intelligence/.venv/bin/python scripts/merge_pr.py --pr N --head SHA
```

`--head` takes the full commit id of the head that was tested and reviewed. Run the script from any worktree
of this repository. It never checks anything out, and it changes no file in any working tree.

1. **Check the pull request.** The script refuses unless the pull request is open, comes from this
   repository, targets `main`, and its head is `--head`. GitHub's API and `git ls-remote` must both agree on
   that head.
2. **Make M.** The script fetches, then makes a merge commit M with `git merge-tree` and `git commit-tree`.
   - The first parent is the remote's `main`; the second is the head.
   - The author and committer are `<login> <id+login@users.noreply.github.com>`, read from the GitHub account.
   - The message is `Merge pull request #N from <owner>/<branch>` plus the Co-Authored-By trailer. The pull
     request's title is left out, because a title can name a person.
   - M is never signed, because a signature names a key.
3. **Fail closed.** Every commit in `origin/main..M` may carry only noreply or bot addresses. That covers the
   author, the committer, every other identity header, and every address in the message.
   - Allowed: anything at `users.noreply.github.com`, and `noreply@github.com`.
   - Allowed in messages only: Dependabot's sign-off address and the Claude co-author address.
   - The script also runs `scripts/scan_identity.py --history origin/main --head M`, which looks for this
     machine's identifiers.
   - On any finding it prints the commit and the label, never the value, and pushes nothing.
4. **Push M to the pull request's branch.** This is a fast-forward, because M contains the head. CI then runs
   on M.
5. **Wait for the checks.** The script reads the checks that `main`'s protection requires, then waits until
   every one of them has succeeded on M. It stops on any failure.
6. **Push M to `main`.** First, the script confirms that `main` has not moved since M was made, and that CI's
   test merge of M has M's tree. Then it runs `git push origin M:main`.
   - This is a plain fast-forward push; nothing is ever forced.
   - Protection accepts the push only because the required checks passed on M. `enforce_admins` is on, so
     the owner cannot bypass them either.
   - If `main` has moved, or the push loses a race, the script goes back to step 2 with the pull request's
     new head, M. The next merge commit then has `main` as its first parent and M as its second.
7. **Verify.** The script checks four things:
   - the pull request shows MERGED (GitHub marks it merged once `main` contains its head);
   - `main` is M;
   - M's author and committer are noreply addresses;
   - `main`'s tree is the tree CI tested.

`--dry-run` stops after step 3.

| Exit | Meaning |
| --- | --- |
| 0 | Merged and verified, or the dry run passed. |
| 1 | Refused or stopped. `main` is unchanged; M may have been pushed to the pull request's branch only. |
| 2 | Bad input. |
| 3 | `main` is M, but a verification failed. |

The script refuses to run unless `main`'s protection still decides the merge. It stops if any of these
holds:
- `main` is not protected;
- no status check is required;
- `enforce_admins` is off;
- a review is required (a pushed merge cannot meet that);
- linear history or signed commits are required;
- the branch is locked.

## The CI job and the pre-push hook

`.github/workflows/commit-identity.yml` applies the same rule to every pull request. It runs
`scripts/merge_pr.py --check-commits BASE HEAD` over the commits the pull request adds. It needs no secret,
since its only permission is `contents: read`, and it holds no personal value. On `main`, it reports a
merge made with the button after the fact.

The job is not a required check yet. To make it one, the owner can add its context to `main`'s protection:

```
gh api -X POST repos/Nonchalntnmr/Mayank-/branches/main/protection/required_status_checks/contexts \
  -f 'contexts[]=commit identity (noreply authors and committers only)'
```

`scripts/hooks/pre-push` refuses, before anything leaves the machine, to push a commit that would publish a
non-noreply address. It checks only what the remote does not already have. Install it once per clone
(worktrees share it):

```
cp scripts/hooks/pre-push "$(git rev-parse --git-common-dir)/hooks/pre-push"
chmod +x "$(git rev-parse --git-common-dir)/hooks/pre-push"
```

The rule is written twice, in the script and in the hook, so that the hook still works after it is copied.
`test_the_address_rule_and_the_hook_agree` checks that the two copies match.

## Validated

The flow was first run on a separate private repository, `Nonchalntnmr/merge-privacy-test`. Its `main` had
the same kind of protection: one required check, `enforce_admins` on, and no review requirement.

- **(a) A clean merge.** Pull request 1 merged with two plain pushes. GitHub showed it MERGED, with M (made
  by the script) as its merge commit. M's author and committer were noreply addresses, and no merge API was
  called.
- **(b) Protection still holds.** A direct push to `main` of a commit with no passing check was rejected:
  "GH006: Protected branch update failed … Required status check "test" is expected".
- **(c) Fail closed.** For pull request 2, which contained a commit authored with a dummy non-noreply
  address, the script printed `author is not a noreply address` and stopped before pushing. The remote's
  refs were identical before and after. The pre-push hook had refused the same commit.
- **(d) Main moved.** While pull request 3 waited for CI on M, another tested commit was pushed to `main`.
  The script noticed that `main` had moved and merged again. The second merge had `main` as its first parent
  and the first M as its second. After CI passed on it, it landed as a fast-forward. Every author and
  committer field on that repository's `main` is a noreply address.

`tests/test_merge_pr.py` covers the same cases offline, with a bare repository and a fake GitHub:
- the address rule;
- a stale head;
- a failed check;
- `main` moving, both before the final push and during it;
- the pushes, which are never forced;
- the protection preconditions;
- a conflict;
- the identity scan;
- the CI job;
- the hook.

## Limits

- **Pull requests from forks are refused.** The script cannot push to a fork's branch.
- **History already on `main` keeps the addresses it carries.** Cleaning it would rewrite public history,
  and that is the owner's separate decision.
- **The account settings are still worth turning on.** "Keep my email addresses private" and "Block command
  line pushes that expose my email" stop a leak at GitHub, whatever tool made the commit.
