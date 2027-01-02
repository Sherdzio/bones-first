# The contract: `.bones/contract.json`

| Field | Meaning |
|---|---|
| `sharpened` | What the request means and what makes the result deeper: [request.md](request.md). With `results` only `understood` is needed; `small` needs none |
| `goal` | One sentence: what is true when this is done |
| `kind` | `general`, `code` (conflict check, unless `frame` is `""`, + a check that must fail; with tasks the script tries each task's check without the work instead) or `research` (sources for every fact, and at least one `judge`: its verifier compares claims and sources) |
| `size` | `auto` (what `init` writes; `bones plan` replaces it), `standard` or `small` (one layer, at most 3 changed files, 8 with `results`; from `plan` with the cards T1 and S1; no critic, no conflict check, no `must_fail`, unless `rules` asks for them). `plan` picks `small` for at most 3 results in at most 8 files, no folder or pattern among them, that need at most half of the limit for one agent |
| `results` | `{"id": "R1", "what": "one thing the user asked for, in his words", "files": ["..."]}`, at most 200: several requests -> one each; one large thing -> its big parts. Every entry needs a `judge` criterion with `"result": "R1"`; `plan` writes it |
| `whole_check` | Before `plan`: the command that proves the project as a whole, or `""`. `plan` runs it once (up to 600 s) and puts it into every card and into the layer with the cards. `check` and `finish` run an identical command once while the files stay as they are (`ignore` does not count) |
| `frame` | Before `plan`: `""` means the results share no decision. The Frame layer is left out, and the first layer may then have tasks |
| `rules` | Extra proof for any kind: `conflicts`, `must_fail`, `sources` |
| `in_scope` | File patterns that may change: `src/**`, `*.md`, `docs/` |
| `out_of_scope` | What is deliberately not done, in words |
| `prepared` | Files written before the lock and frozen by it: what the checks need (`tools/**`), and a format all parts rest on. Never inside `.bones/`: the copies of the workers do not have that folder |
| `allow_self_review` | `true` only if the user agrees to go without an independent critic and verifier. The report says so |
| `ignore` | Generated files that do not count as changes: `dist/**` |
| `read_fully` | Files that must be read line by line; they count in full when the size of a task is estimated |
| `skip_topics` | Topics to leave out unless the user asks. `init` fills it from `bones roles --skip` |
| `max_unverified_share` | How many claims may stay unverified, 0 to 1. Default 0.2, and all of them are listed in the report |
| `questions` | `{"q": "...", "status": "answered\|assumed", "answer": "..."}` |
| `layers` | From scale 1 (the whole) to 5 (details), each with `touch` and `criteria`, and `tasks` if the work is cut: [split.md](split.md) |
| `why_no_split` | Needed when a layer after the first has no tasks: which one, and why one agent has to do all of it |
| `context_limit` | Tokens one agent may need. Only lower than what the user allows (100000, or his own number: `bones roles --context N --quote "his words"`), never higher |
| `max_parallel` | Tasks at the same time, default 32. `plan` writes 4 per processor, 4 to 32, never more than one wave holds |

The result has to exist as files. For work outside the computer, that is a plan, a protocol or a checklist.

## A complete small example

Three commands for a tool, one agent each. `format.md` and `check.sh` were written before the lock.

```json
{"sharpened": {"understood": "The user keeps notes in a text file and wants to add, list and count them from the shell without learning a tool.",
               "professional": ["one format file, so that the three commands cannot drift apart", "say what happens with an empty list"],
               "raw_material": ["format.md"],
               "outside_check": "a line added by the first command appears in the output of the second",
               "proposals": ["search in notes"]},
 "goal": "add, list and count work on the same notes file and agree with each other",
 "kind": "general", "size": "standard", "rules": [], "in_scope": ["format.md", "check.sh", "src/**"], "out_of_scope": ["a graphical interface"],
 "prepared": ["format.md", "check.sh"], "questions": [{"q": "Which language?", "status": "assumed", "answer": "shell, it is already there"}],
 "why_no_split": "L1 only: the format is one decision",
 "layers": [
  {"id": "L1", "scale": 1, "name": "Frame", "touch": [],
   "criteria": [{"id": "L1.1", "text": "format.md settles field order, separator and the empty case",
                 "judge": "Does format.md name the field order, the separator and what an empty file means?", "watch": ["format.md"]}]},
  {"id": "L2", "scale": 3, "name": "Parts", "touch": ["src/**"],
   "tasks": [
    {"id": "T1", "goal": "add.sh appends one note", "reads": ["format.md"], "writes": ["src/add.sh"],
     "gives": "sh src/add.sh FILE TEXT appends one line as in format.md", "assumes": ["the file may not exist yet"], "check": "sh check.sh add"},
    {"id": "T2", "goal": "list.sh prints all notes", "reads": ["format.md"], "writes": ["src/list.sh"],
     "gives": "sh src/list.sh FILE prints one note per line", "assumes": ["a missing file is an empty list"], "check": "sh check.sh list"},
    {"id": "T3", "goal": "count.sh prints the number of notes", "reads": ["format.md"], "writes": ["src/count.sh"],
     "gives": "sh src/count.sh FILE prints one whole number", "assumes": ["a missing file counts 0"], "check": "sh check.sh count"}],
   "criteria": [{"id": "L2.1", "text": "what add writes is what list prints and count counts", "check": "sh check.sh together"},
                {"id": "L2.2", "text": "all three explain a wrong call in the same way",
                 "judge": "Call each command without arguments. Do all three name their arguments and end with an error?", "watch": ["src/**"]}]}]}
```

## Criteria

```json
{"id": "L2.1", "text": "every section has a heading and at least one sentence", "check": "sh tools/outline.sh report.md"}
{"id": "L2.2", "text": "a report without a summary is refused", "check": "sh tools/outline.sh bad.md", "must_fail": true, "expect": "no summary"}
{"id": "L1.1", "text": "a reader knows after the first paragraph what to decide", "judge": "Read only the first paragraph. What is to be decided?", "watch": ["report.md"], "recheck": "at_finish"}
```

- `check` runs in the project folder. `timeout` is in seconds, default 900.
- `must_fail` passes only if the command fails **and** prints `expect`. That proves the check can catch the problem.
- In a pipe (`a \| b`) only the last command counts, so it needs `expect`. (Except `\| diff` and `\| cmp`.) Endings such as `\|\| true` are refused.
- Ask a `judge` question that two strangers would answer the same way. "Is anything unsuitable?" invites taste; "Does it name date, room and price?" does not.
- `judge` is answered by the verifier. When **anything** in a file in `watch` changes, the verdict is out of date. A folder needs a slash: `docs/`. With `"recheck": "at_finish"` it is confirmed once at the end instead of after every change; the first verdict is still due before its layer closes. Use that when later layers work on the same file. In early layers prefer a `check`.

Contracts run commands on your computer. Read a contract from someone else before you lock it.

## `.bones/conflicts.json`

```json
{"items": [
  {"area": "dependents", "result": "clear", "evidence": "only src/invoice.sh:14 calls total()"},
  {"area": "names", "result": "conflict", "evidence": "src/util.sh:3 already defines total", "resolution": "new name sum_total"}
]}
```

Areas: `dependents` (who relies on it), `dependencies` (what it relies on), `names`, `settings`, `data`. Results: `clear`, `conflict`, `n/a`. A reference such as `src/util.sh:3` is checked: the file and the line must exist.

## `.bones/claims.json`

The facts the lead uses. Tasks hand in their own with `bones claims --from T1 --add FILE`; `status` and the brief say when. The verifier compares claims with their sources.

```json
{"claims": [
  {"claim": "...", "status": "sourced", "source": "https://... or file.txt:12", "round": 1},
  {"claim": "...", "status": "inference", "basis": "follows from claims 1 and 2"},
  {"claim": "...", "status": "unverified"}
]}
```

A second research round must bring at least one new source.

## `.bones/coverage.json`

```json
{"notes.txt": {"hash": "from: bones cover --hashes", "parts": [{"lines": "1-40", "note": "what these lines say"}]}}
```

At most 80 lines per part, a different note for each, no gaps.
