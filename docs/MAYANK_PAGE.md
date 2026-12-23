# The MAYANK page: five sections

The page keeps its field of records (Explore) and adds five sections over it. Each reads an existing endpoint, and where
none exists it says so in one line instead of showing invented data. Open one from the buttons at the top right, or with
`#now`, `#mind`, `#intentions`, `#authority` or `#capture` in the address; Esc or Explore goes back to the field.

| section | shows | from |
|---|---|---|
| Now | open and reopened objections across watched hypotheses, strongest first (passage, file, strength, hypothesis; inspect, decide); beliefs due; approvals waiting | `GET /v1/mayank/watches`, `GET /v1/mayank/watches/{id}`, `GET /v1/mayank/beliefs/due`, `GET /v1/tasks?status=awaiting_approval` |
| Mind | the hypotheses, then one record of contract mayank/1 (wording and versions, assumptions with confirm, correct, drop, restore and add, objections with provenance, decisions, supporting notes, what the last test could not decide, Test again); the retraction check; what was measured | `docs/MAYANK_API_V1.md` routes, `GET/POST /v1/mayank/retractions` |
| Intentions | objectives you created (project objective, success criteria) and their runs | `GET /v1/projects`, `GET /v1/projects/{id}/runs` |
| Authority | autonomy mode and stop-all, consent grants, approvals, finished tasks, the audit chain | `/v1/autonomy`, `/v1/consent`, `/v1/tasks`, `/v1/audit` |
| Capture | talk and speak controls, and a note (what leaves the machine is stated beside each) | `POST /v1/memory` |

A badge says which data this is: "Your workspace" on the local server, "Recorded demonstration · made-up data" (or
"Private demonstration") when the page runs on the recorded records. The recorded demonstration has no server, so its
sections explain that instead of listing anything. "What was measured" states the 22 December comparison against
ordinary retrieval: the watch is not better.

Gaps: there is no endpoint that lists plans or compiled intent, permissions per tool, or a receipt per action.
