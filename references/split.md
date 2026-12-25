# Cutting the work into tasks

Do this while planning, without being asked. Two questions:

1. **Does it have to be cut?** The script estimates how much one agent would need. Above `context_limit` it refuses the plan.
2. **Can it be cut?** If parts do not wait for each other, cut even when one agent could do it all. Twelve independent checks are twelve tasks.

Do not cut when a part would have to guess what another one decides, or when handing over costs more than doing it.

## How

1. Layers 1 and 2 stay with you: the outcome, the skeleton, and **what the parts hand to each other**. Write names, formats, units and empty cases into a file. Everything a task would otherwise have to guess belongs there.
2. Cut the next layer where the fewest things cross the line: by result (export, search, chapter 3), not by job title (design, coding, testing).
3. One card per task, in `tasks` of that layer:

```json
{"id": "T2",
 "goal": "the API returns every report of a month",
 "needs": [],
 "reads": ["docs/format.md", "src/db.py"],
 "writes": ["src/api/**", "tests/test_api.py"],
 "gives": "GET /reports?month=YYYY-MM returns a JSON list as described in docs/format.md; an empty month gives []",
 "assumes": ["dates are UTC", "amounts are whole cents"],
 "uses": ["test database"],
 "check": "python -m pytest tests/test_api.py"}
```

| Field | Meaning |
|---|---|
| `needs` | Tasks that must be merged first. Only if this one really uses their result |
| `reads` | Files it has to understand |
| `writes` | Files only this task changes, including its own tests |
| `gives` | What others may rely on |
| `assumes` | What it takes for granted. The critic compares these lists: here hidden links show up |
| `uses` | Things that are not files and cannot be shared: a database, a port, a device. Never used twice at the same time |
| `check` | Shows that this task is done, without tasks it does not need. `expect`, `must_fail` and `timeout` work as for criteria |
| `replaces` | Tasks whose result this one may correct, for example a second reader who undoes wrong repairs of the first. When it is done, its check counts instead of theirs |
| `own_lead` | `true` for a task that is still too large: its worker cuts again |

4. Give the layer a criterion that tests **all parts together**. Tasks prove the parts, only this proves the whole.
5. `bones.py status` shows the waves and the longest chain. More agents do not shorten that chain, a format settled earlier does.

**Searching, checking, reading a lot?** One agent overlooks things, and no command can show what is missing. Plan a second wave: fresh readers for the same material who first look themselves and only then compare (`needs` and `replaces` the first).

## When two tasks may run at the same time

The script checks every pair:

- neither changes a file the other reads or changes,
- neither waits for the other,
- they do not need the same thing in `uses` (such pairs simply take turns).

The critic checks what a script cannot see: whether they assume the same.

**A file everybody needs to change** (settings, routes, a table of contents): one owner. Either a last task that puts it together, or an earlier layer that prepares a place for each part.

## Running it

```
bones.py spawn                 the worker has its own command: everything runs by itself. It takes as long as
                               the work does: start it in the background if your shell stops long commands
bones.py task start            otherwise: prints one short prompt per task; start all of them at once
bones.py tasks                 who is ready, running, done
```

Each worker gets its own copy of the project and hands in with `task done`. Then the script runs its check there, merges, and runs all finished checks again in the project. If one fails, the merge is undone. When these repeated checks take longer than a minute, the rest waits for `bones.py check`, which always runs all of them.

Read the results, not the way there. As lead you answer questions, decide what crosses the lines, and otherwise keep your hands off files that belong to a running task.

| Happens | Do |
|---|---|
| A worker asks | `bones.py reply N lead "..."`. If the answer concerns others: `bones.py tell lead assumption "..."` |
| The cut turns out wrong | Change the cards and `amend`. Tasks whose card stays the same keep their state |
| A finished task needs a repair | `bones.py task again ID --why "..."` |
| A task failed three times | The joint search for the cause, as for a layer |
| A worker is gone or full | `bones.py tasks` prints its prompt again. Start a fresh worker with it, it goes on in the same copy |
| Everything is done, but the layer fails | Find the part at fault, `task again`. A few lines you may repair yourself in the project |

A worker should do one task and end. Pieces so small that they take minutes: put them into one card.

The copy leaves out the git folder and links installed packages (`node_modules`, `.venv`). Symbolic links and a changed "executable" bit are not merged; do those yourself.
