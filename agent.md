# Working on bones-first

For an agent or a person who changes this repository. To *use* the skill, read [SKILL.md](SKILL.md).

## What it is for

Agents skip steps, polish too early, run in circles and say "done" without evidence. `bones` is a program that decides what comes next and refuses to go on without proof; the models do the work. The measure of a change is whether the delivered result gets better.

## Build and test

Needs Blood (CI uses 0.0.30).

```bash
cd blood
blood check
blood build bones_first.main -o bones      # bones.exe on Windows
blood test
```

CI (`.github/workflows/test.yml`, Linux) also refuses any Python file and runs `bones status` in an empty folder.

The version is written in three places; change them together: `VERSION` in `blood/cli.blood`, `version` in `blood/package.blood` and in the head of `SKILL.md`. Add a line to [CHANGELOG.md](CHANGELOG.md).

## Layout

- `SKILL.md`, `references/`: what the agents read. `adapters/`: hooks and snippets for other tools.
- `blood/`: the program. Tests are in `*_tests.blood`.

| Module | Holds |
|---|---|
| `main` | entry point, finding the project folder, dispatch |
| `cli` | argument parser, help texts, version |
| `contract` | validation of the plan and its task cards, file patterns |
| `measure` | `bones plan`: measures the results and writes the draft |
| `state` | replay of the log, what is next, reviews needed, unfinished work |
| `commands_core` | init, critic, lock, amend, check, verdict, diagnose, finish, gate and the rest of the lead's commands |
| `commands_tasks` | status, tasks, task, spawn |
| `tasks` | the copies of the workers, sync, merge, hand-in |
| `taskgraph` | collisions between tasks, waves, longest chain |
| `textmerge` | three-way merge of lines |
| `checks` | running criteria and judging verdicts |
| `evidence` | size estimate, conflicts, claims, reading coverage |
| `brief` | prompts for the roles, roles and messages, report, who may run what |
| `groups` | several verifiers at the same time |
| `io` | files, JSON, hashes, the log, locks, processes |

## Must always hold

1. No work is lost, whoever is killed at whatever moment. A merge is complete or did not happen.
2. Nobody's lines disappear unnoticed: losing another's change is refused or reported.
3. Nothing is "done" while a check fails, a verdict is missing or stale, or a file changed after the proof.
4. A failure that is not the worker's fault does not count against it.
5. Every refusal is `PROBLEM:` lines and one `NEXT:` step that really works. No circle of refusals.
6. The state comes only from `.bones/log.jsonl`, a hash chain.
7. After the start nobody waits for the user. What cannot be proven ends as `unfinished`, and `gate` fails.
8. The goal and the words of the criteria cannot be weakened after the lock. Only the user's words raise limits or accept unproven work.
9. Critic and verifier are not the one who did the work, or the report says so.
10. No network, provider or interpreter is needed by the program itself. Checks and role commands are the user's own.

## Traps

- **Role prompts exist twice.** `brief.blood` embeds the text of `references/role-*.md`. Change both; a test fails while they differ.
- **Help texts in `cli.blood` are written by hand**, apart from the parser.
- **Hashes depend on the exact JSON text** (number formatting included). Changing the writer breaks the logs of running tasks.
- **`BONES=1` is set for every command the program runs**, and `hook-stop` does nothing then. Do not use that name for anything else.
- **`status` and `check` must agree.** If `status` works out the next step apart from what `check` refused, the two send each other in circles. Fix the rule, then follow only `NEXT:` through a whole run.
- **A second sync** must not treat an unsettled conflict as settled.
- **A file that changes while a check runs** is not proven.
- **An unreadable file is not a deleted file.**
- **Skipped folders** (`node_modules`, `.venv`, tool caches, editor folders) are invisible: work in them never arrives.
- **Line ends, executable marks and capital letters** differ between systems; each can lose or invent a change.
- **Two tasks that add lines at the same place** of a file, its end too, get a conflict.
- **Process numbers are reused.** Kill a recorded worker only if its start time still matches.
- **Every check at every merge is too slow.** Only quick checks of others run then; the layer check runs all.
- **A wide `writes`** (a whole folder) collides with everything, and nothing runs side by side.
- **A lead who raises the size limit** avoids cutting. Only the user's quoted words raise it.
- **Green tests are not the end.** Earlier reviews found serious faults while all tests passed. Send fresh critics, each with one angle, and reproduce each finding before you repair it.

## Measuring the skill

In 19 recorded runs of version 2.2 planning and plan reviews took 75% of the time and the work of the sub-agents 8%; 2.3 was built to change that.

Whether the structure beats one good agent has not been shown yet.

To find out:

- Two arms: one agent alone, and the same agent with the skill. Same model, same settings, same load on the machine.
- Grade with hidden tests written by someone who did not build the skill, never by a model that judges a model.
- The agents must not be able to reach the tests, the answers or each other's folders.
- Fix the rules before the start, repeat every arm several times, report every run, also failed and unfinished ones.
- Read the logs of lost cases to learn why.
- **Never fit the skill to a benchmark.** A rule that only helps the measured tasks is a fault.

## Known limits

- No benefit over one good agent is proven.
- The program checks what can be checked. A check that proves nothing can still pass; spotting it is the critic's job.
- It cannot see who really wrote a review.
- Size limits and timing limits are estimates that were never measured.
- The tests do not walk random paths through `NEXT:`, so a circle can hide.
- CI runs on Linux only; Windows and macOS are not checked there.
- Merges run one after another.
