# Does it help? What we measured for 2.0

December 2026, Claude Sonnet 5.6 with medium effort in every role. One run per cell, so these are observations, not statistics. The author of the skill also built the tasks.

## Tasks that fit into one agent

Five tasks with hidden traps. The answers were checked by hidden tests, the two texts by a grader who did not know which variant he read.

| Task | A: one agent | B: one agent, told to review itself five times | C: agent with the skill, but no subagents available |
|---|---|---|---|
| Discount codes for a small shop (20 hidden tests) | 20 | 20 | 20 |
| Revenue table from two messy exports (13 checks) | 13 | 13 | 13 |
| Back office tool, 8 modules (79 hidden tests) | 79 | 79 | 79 |
| Plan for a team trip from notes and mails (20 points) | 18 | 19 | 18 |
| One-page briefing on electric buses (20 points) | 20 | 20 | 20 |


**No measurable benefit.** One agent got (almost) everything right in 0.4 to 1.6 minutes. B took 0.8 to 3.9 minutes, C 1.5 to 2.8. In C the agents could not start subagents and the user was "away", so they stopped at the critic and said so openly. None of them reviewed itself under another name. This dead end is gone since then (`bones.py alone`).

## A task that is large to read

A real library of 17,000 lines in 29 files. A program had changed 34 single lines, each one valid code, each one noticed by the original tests, none by the examples in the documentation. Find and repair them without tests or a copy.

| Variant | Found | Fine lines changed | Original tests failing (73 before) | Time |
|---|---|---|---|---|
| A: one agent | 31 | 0 | 5 | 3.6 min |
| B: one agent, five more passes | 32 | 0 | 4 | 16 min |
| Planned with the skill, then carried out by one agent | 33 | 0 | 2 | 6.3 min |
| Skill, first wave: 10 workers side by side | 33 | **2** | 2 | 2.7 min for the wave |
| Skill, complete: second wave of 10 fresh readers, critic, verifier | 33 | 0 | 2 | about 18 min in all |

- The difference is small: one or two of 34. With one run each it could be chance.
- The second wave found nothing new, but took back both wrong repairs of the first.
- The plan needed four reviews. The critic was right each time: an empty proof would have passed; nothing could have shown an overlooked line; the second wave could not have been merged. The last point was a gap in the skill itself (`replaces` exists since then).
- The verifier found a fault in the library that is older than the damage and that nobody had listed clearly.
- One damage was missed by everybody: a default value that fits its documentation either way.

## What follows

- For work that a strong model can hold in its head at once: use `--size small` or no skill at all.
- It starts to pay where one agent cannot read everything, where nobody would notice a gap, or where a wrong "done" is expensive.
- Many workers save time in the wave, not in the planning. For 18 minutes of process the work itself took six.
- Not measured: weaker models as workers, projects over days, tasks without a clear right answer.

The library run used a version from the same day. Afterwards a second independent review found 21 more defects in the script, almost all about commands that are killed at a bad moment; they are repaired and tested, but the large run was not repeated.
