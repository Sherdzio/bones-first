# Cutting the work into tasks

Do this while planning, without being asked. Two questions:

1. **Does it have to be cut?** The script estimates how much one agent would need. Above the limit (100,000 tokens, unless the user chose another) it refuses the plan. You cannot raise it: cut, name the files that are really needed instead of whole folders, or set `own_lead`. A file above 48 kB counts as searched, not read; list it in `read_fully` if it has to be read to the end.
2. **Can it be cut?** If parts do not wait for each other, cut even when one agent could do it all. Twelve independent checks are twelve tasks.

Do not cut when a part would have to guess what another one decides, or when handing over costs more than doing it.

## How

`bones plan` writes the first draft: a card per result, from 9 results on up to 4 on one card, those with common files together (`result` says which; the worker sees that request as `your_part`, and all of the user's words) and its **second look** (`S1`, `second_look_of`, `needs` and `replaces` T1, same `result`, `writes`, `shares`, `check`); a file that several results name goes into `shares`. `check` is `whole_check`; name a narrower one where the whole takes long. Join or split cards together with their second looks. Cards with `result` need no `gives` or `assumes`, and none of them goes without a second look.

A second look is a fresh agent that assumes the work misses something, tries it and repairs; it may hand in unchanged. When the verifier fails a request criterion, the program opens the last card of that result again with what was seen: three failed attempts per card, then it is given up.

1. Layers 1 and 2 stay with you: the outcome, the skeleton, and **what the parts hand to each other**. Write names, formats, units and empty cases into a file. Empty files the skeleton needs belong into `touch` of the skeleton as well, otherwise they count as early work of the later layer. Everything a task would otherwise have to guess belongs there.
2. Cut the next layer where the fewest things cross the line: by result (export, search, chapter 3), not by job title (design, coding, testing).
3. One card per task, in `tasks` of that layer:

```json
{"id": "T2",
 "goal": "the API returns every report of a month",
 "needs": [],
 "reads": ["docs/format.md", "src/db.sh"],
 "writes": ["src/api/**", "tests/api_test.sh"],
 "gives": "GET /reports?month=YYYY-MM returns a JSON list as described in docs/format.md; an empty month gives []",
 "assumes": ["dates are UTC", "amounts are whole cents"],
 "uses": ["test database"],
 "check": "sh tests/api_test.sh"}
```

| Field | Meaning |
|---|---|
| `needs` | Tasks that must be merged first. Only if this one really uses their result, not because both change the same file |
| `why_waits` | Needed with `needs`: which result it uses. Also needed when a card in a later layer reads nothing that the layer before makes; the better answer is to move that card forward |
| `reads` | Files it has to understand |
| `writes` | Files only this task changes, including its own tests |
| `shares` | Single files that several tasks change in different places: a big module, a route table. They are joined line by line; the same line changed twice is shown to the later one |
| `gives` | What others may rely on |
| `assumes` | What it takes for granted. The critic compares these lists: here hidden links show up |
| `uses` | Things that are not files and cannot be shared: a database, a port, a device. Never used twice at the same time |
| `check` | Shows that this task is done, without tasks it does not need. `expect`, `must_fail` and `timeout` work as for criteria |
| `replaces` | Tasks whose result this one may correct, for example a second reader who undoes wrong repairs of the first. When it is done, its check counts instead of theirs |
| `own_lead` | `true` for a task that is still too large: its worker cuts again |

4. Give the layer a criterion that tests **all parts together**. Tasks prove the parts, only this proves the whole.
5. `bones status` shows the waves and the longest chain. More agents do not shorten that chain, a format settled earlier does.

**Searching, checking, reading a lot?** One agent overlooks things, and no command can show what is missing. `plan` adds the second wave for cards with `result`; for others add it yourself: fresh readers for the same material who first look themselves and only then compare (`needs` and `replaces` the first).

## When two tasks may run at the same time

The script checks every pair:

- neither changes a file the other reads or changes. The exception are files in `shares`: several may share one, and others may read it; whoever only reads it has to look at the new version before handing in,
- neither waits for the other,
- they do not need the same thing in `uses` (such pairs simply take turns).

The critic checks what a script cannot see: whether they assume the same.

**A file everybody needs to change** is no reason to queue. If each one touches a different place, put it into `shares` of each. If they would touch the same lines (one long list, one version number), give it one owner: a last task that puts it together, or an earlier layer that prepares a place for each part.

**Several requests at once** (a list of bugs, chapters, records) -> one result each, usually as many independent tasks. **One large thing** -> its big parts as results (frontend, backend, import), the decision they share as the frame; `plan` refuses a large thing listed as one. Start from one card per item and join only those that really need each other's result or would change the same lines.

## Running it

```
bones spawn                 the worker has its own command: everything runs by itself. It takes as long as
                               the work does: start it in the background if your shell stops long commands
bones task start            otherwise: prints one short prompt per task; start all of them at once
bones wait                  returns when a worker asks something, hands in, or a place gets free
bones tasks                 who is ready, running, done
```

Each worker gets its own copy of the project and hands in with `task done`. Then the script brings in what others have merged, runs its check there, merges, and repeats the quick checks (up to two seconds) of finished tasks in the project, the related ones first, for a few seconds in all, because everybody else waits meanwhile. If one fails, the merge is undone. A slow check is proven in the copy only; the quick ones of the others still run. `bones check` always runs all of them in the project, side by side: they must not write into the project.

Start the workers in the background if you can, then `bones wait` in a loop: a question answered at once saves a whole new worker. If you can only start them and wait for all, look at the messages as soon as you are back.

Read the results, not the way there. As lead you answer questions, decide what crosses the lines, and otherwise keep your hands off files that belong to a running task.

| Happens | Do |
|---|---|
| A worker asks | `bones reply N lead "..."`. If the answer concerns others: `bones tell lead assumption "..."` |
| A running task needs a file outside its card | Its worker takes it: `bones task need T1 FILE... --why "..."`, granted at once when no other unfinished card writes it and it is not in `out_of_scope`, `prepared` or `ignore`; as `shares` if others share it. No new plan; the report lists it. A file in `in_scope` on no card is taken along at the hand-in |
| The cut turns out wrong | Change the cards and `amend`. Tasks whose card stays the same keep their state |
| A finished task needs a repair | `bones task again ID --why "..."` |
| A fact or its source is wrong | `bones claims --from T1 --add FILE` replaces the list of that task, also when it is done |
| A task failed three times | It is given up. Tasks that do not need it go on, then the work is unfinished |
| A worker is gone or full | `bones tasks` prints its prompt again. Start a fresh worker with it, it goes on in the same copy |
| Everything is done, but the layer fails | Find the part at fault, `task again`. A few lines you may repair yourself in the project |

With more than eight open tasks, an `assumption` has to be answered only by the tasks it is linked to; the others can read it.

A worker should do one task and end. Pieces so small that they take minutes: put them into one card.

The copy leaves out the git folder and links installed packages (`node_modules`, `.venv`). Symbolic links are refused at the hand-in; make those yourself. An "executable" mark is merged. What file managers and editors write (`.DS_Store`, `.vscode`) never counts.
