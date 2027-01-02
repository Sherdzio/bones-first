# Who does what

| Role | Job | Must not |
|---|---|---|
| **Lead** (main conversation) | contract, order, decisions, talk to the user | approve its own work |
| **Worker** | one whole layer or one independent part, with its checks | judge itself, change the contract |
| **Critic** | attacks the plan before the work; searches for the cause after three failures | repair, invent findings |
| **Verifier** | looks at the result with fresh eyes, tries to break it | know how it was made, repair |
| **Gate** (`bones`, not a model) | order, scope, checks, attempts, history | be persuaded |

With one agent, lead and worker are the same. Critic and verifier are always a fresh context.

## Without subagents

`bones brief ROLE` prints the complete prompt. Paste it into a new chat, another tool or another provider, and save the JSON reply. A different model as critic or verifier is useful: it has other blind spots.

## How many workers

As many as there are pieces that do not wait for each other. The structure is not chosen from a list of job titles, it follows from the work:

- small task: two agents, one after the other: one does it, a second one looks again,
- several independent pieces: one worker each, at the same time ([split.md](split.md)),
- a piece that is itself too large: its worker becomes a lead and cuts again.

More agents are not automatically better. In a [study of 180 configurations](https://arxiv.org/html/2512.08296v1), a coordinated team was much better on work that splits into parallel parts, and every team was worse on work that builds step by step. So the cut decides, not the number. No chain planner -> programmer -> tester -> reviewer for the same piece of work: every handover loses context.

Verifiers work side by side too: `bones brief verifier --only L3.1,L3.2`.

## What the gate cannot do

It cannot see who really wrote a review. It compares names and versions, demands evidence and refuses a second, friendlier opinion on unchanged work. Someone determined to cheat can still do it. The strongest protection is `bones gate --rerun` in CI, on a machine the agent does not control.
