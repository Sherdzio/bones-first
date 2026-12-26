# Design of 2.0

The user writes a vision. Understanding it, splitting the work, starting agents and joining the results is the job of the agent, and the script checks each step.

## What was missing in 1.x

1. The contract was written straight from a rough request.
2. One worker per layer. Too small for a large project.
3. Nothing found out which pieces can run at the same time.

## Decisions

| Question | Decision | Why |
|---|---|---|
| Where do tasks live? | Inside a layer. Layers stay the gates, tasks form a graph within one | The order "big picture first" and all earlier rules stay valid |
| Fixed job titles? | No. A graph of tasks with dependencies | The structure follows from the work: one agent for a small task, a tree for a large one |
| Who cuts? | The lead proposes, the script calculates, the critic attacks | Meaning needs a model; collisions, waves and sizes are arithmetic |
| When? | While planning. The cut is part of the contract, reviewed and frozen with it | Nobody has to ask for it, and it cannot change unnoticed |
| When must work be split? | `2000 + bytes read / 4 x 2.5` tokens is more than `context_limit` (100,000) | An agent needs room for attempts, not only for reading. The numbers are starting values |
| When may two tasks run together? | Neither writes what the other reads or writes (Bernstein's conditions; files in `shares` are joined line by line) and neither needs the other | Can be decided from the cards |
| Shared things that are not files | `uses`: never two at the same time | One database, one port |
| Where does a worker work? | In its own copy: `.bones/work/ID` | Works without git and for any kind of file |
| How do results come together? | One at a time. The work of others is brought in, the own check runs in the copy, then the quick checks of finished tasks in the real project. If one fails, the merge is undone. The layer check runs all of them | "Works alone, fails together" is caught at the merge that caused it |
| How do agents talk? | A board with four kinds of messages. An answer is compulsory before a task can be done | Open chat fills up with vague messages; a precise note about a change helps |
| Hidden dependencies | Every card lists assumptions, the critic compares them. At the end the script looks whether the work mentions a file someone else has changed since | Not complete: that is why the merge test exists |
| A task that is still too large | `own_lead`: the worker opens its own bones-first task in its copy | The same rules on every level, no second mechanism |
| A task fails three times | The same joint search for the cause as for a layer | One way of escalating |
| An agent runs out of context | `task handover`: the next one goes on in the same copy with the note | The estimate may be wrong without any damage |
| Commands or subagents? | Both. `spawn` runs commands in parallel by itself; for subagents it prints one short prompt each | Any provider |

## What it cannot do

- The longest chain decides the time. More agents do not shorten it. The script shows it, the critic asks whether it can be cut.
- An error in the first layers is copied into every task.
- An assumption nobody is aware of is found by a check of the whole, or not at all.
- Reading is declared, not observed. A card can forget a file.
- Merges run one after another. Repeating every finished check at each merge would grow with the square of the number of tasks, so only quick ones are repeated, for a few seconds; the layer check runs them all.
- Token use is estimated from file sizes, because tools do not report it in one common way. The script does not learn from earlier runs.
