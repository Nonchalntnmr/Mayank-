# Security policy

ALTER holds a person's private context and decides how much of it reaches a model provider. A
security bug here can expose someone's data, so please report one privately.

## Reporting a vulnerability

- **Where:** GitHub's private reporting. Open the repository's **Security** tab and choose
  **Report a vulnerability**. Only the maintainer sees the report until a fix is published.
- **Not** in a public issue, pull request or discussion.
- **What to include:** what you ran, what you expected, what happened, and the version
  (`alter --version`) or commit.

**What to expect.** ALTER has one maintainer. The aim is to reply within 7 days with whether
the report is accepted. Fixes land on `main` first. The alpha gets no backports. Once a fix is
out, the advisory credits you, unless you'd rather it didn't.

## Supported versions

| version | supported |
|---|---|
| `main` (0.3.0a2, alpha) | yes |
| 0.2.0rc1, 0.2.0rc2 (candidates, never published) | no |

## What counts

The threat model is `docs/CI_SECURITY_MODEL.md`. It marks a threat "controlled" only where code
enforces the rule *and* a named test exercises it. The most valuable report shows one of those
claims is false. In particular:

- **Leaks:** context reaches a provider without the person's consent. Every path off the
  machine is listed in `docs/SECURITY_WHAT_LEAVES.md` (section 5). A path that sends content
  off the machine and is missing from that list is a report that counts.
- **Isolation:** one person or project reads another's memory.
- **Tools:** a model, or content in a workspace, gets a tool action past the governor without
  approval or a grant, or a process started by an approved test run approves, grants or resumes
  anything.
- **Storage:** stored records can be read, or survive deletion, other than as the security
  model documents.
- **Audit trail:** it can be forged or silently altered by someone who cannot write the
  database. The chain is unkeyed and its head is not anchored, so a writer of the database can
  drop the last entries or re-chain it undetected; the security model lists that as not controlled.
- **Sign-in:** the local API accepts a request without a valid token, or an `alter mayank`
  sign-in code can be reused or guessed.

## What does not count

- A limit the security model already marks **Not controlled**, such as the master key being on
  the same disk, or a secret pasted into an ordinary file. A way to make one of these worse than
  documented does count.
- What a model provider does with content ALTER was allowed to send.
- A wrong answer from a model. The governor controls actions, not answers.
