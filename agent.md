# agent.md: build, test and improve `bones-first`

You are the agent who takes this project over. This file is written for you, whatever model you are. It holds everything the agent before you knew: what the user wants, how the thing works, how it was tested, what came out, what is missing. You were not there, so where a decision has a reason, the reason is written down.

State: 26 December 2026, version 2.1.0. Repository: https://github.com/Sherdzio/bones-first (MIT).

**Three rules for the whole job**

1. **The only measure is effectiveness**: does an agent with this skill deliver a better, proven result than the same agent without it? Leave **cost** (money, tokens, number of agents, running time as an expense) and **security** out of your plans, analyses, reviews and reports, and tell every critic to do the same. Only if the user brings one of them up himself does it count, and then only for that question. Speed counts as a quality of the process (waiting that helps nobody is a fault), not as an expense.
2. **Think for yourself.** This file is one agent's view. He made many mistakes, and critics found most of them, not he. Something important is probably missing here that nobody has noticed. Part 10 is your order to look for it. If you disagree with something here, test it and follow the result.
3. **Nothing counts as done without proof you have seen yourself.** That includes every claim in this file.

## Contents

1. Goal · 2. Where we stand · 3. Work order, step by step · 4. How it works · 5. Specification · 6. What must always hold · 7. Traps · 8. Tests so far and their results · 9. The missing proof: benchmark · 10. Think for yourself · 11. Open points · 12. Done means · 13. Report

---

## 1. Goal

### What the user wants

A universal skill, usable by any agent, model and provider, for any kind of work (code, reports, research, planning, operations). The user writes only a vision, often roughly. **Everything else is the job of the models**: understanding it, making it deeper, planning, cutting it into parts, starting agents, checking, repairing.

His requirements, in the order he gave them:

- Rigorous verification of rules, processes, procedures and code. Nothing is "done" without proof.
- Biggest context first, details later. If the whole is wrong, polishing a part was wasted.
- Universal: one example he gave (a silhouette before the details of a 3D figure) was an example, not the subject.
- The rough request has to be turned into a professional one: what does he really want, what would an expert add? Deeper, not bigger.
- Work is split among sub-agents **automatically**, whenever it makes sense. He does not want to ask for it, and he does not want a fixed list of job titles; the structure has to follow from the work.
- When something fails: 3 attempts, then worker and critic **together** look for the cause in a wider context, then 3 repairs. That search happens up to three times. Only then is the user asked.
- An independent critic for plans and results. Critics leave out cost and security unless he asks.
- Any split of models: one model for everything, or a strong one that thinks and a cheaper one that writes, also from different providers. The agent asks once who plays which role.
- Long output stays out of the conversation (the idea of Cloudflare's Code Mode: search and execute).
- MIT licence, public repository, no hint of anybody's personal setup in it.
- Tests have to be objective: checks by scripts or by people who had nothing to do with the work, **not** a model that judges a model.

### What it is for, in one sentence

Models know what good work looks like and still skip steps, polish too early, run in circles and say "done" without evidence, more so the longer the conversation gets. A script does not forget and cannot be talked round, so the script decides what comes next and the model does the work.

## 2. Where we stand

| Part | State |
|---|---|
| Script, references, adapters | Complete, 236 tests green on Linux; CI runs Linux, Windows and macOS with Python 3.9 and 3.13 |
| Reviews | Four rounds of critics on 2.1, two critics on 2.0. Everything they found as blocking or major is repaired, with tests. After the last repairs **no further round** has taken place |
| Behaviour with real models | Tried with Claude models only. A full run succeeded on a code search. Three large runs were stopped by the user before they were finished |
| **Proof that it helps** | **Missing.** Not one comparison shows yet that one agent with this skill beats the same agent without it. This is the most important open point |
| Benchmark kit | `bench/bench.py`: 24 real issues, graded by scripts. Never used for a full comparison yet |

## 3. Work order

Do the steps in this order. Each has a command, the expected result, and what to do otherwise. Keep a file `RESULTS.md` outside the repository and write the real output of every step into it as you go.

Words used here: `PY` = your Python 3.9+ (`python3`, `python` or `py`); `REPO` = the folder of the clone; `BENCH` = a folder **outside** `REPO` for the benchmark.

### Step 1: get it and see that it works

```bash
git clone https://github.com/Sherdzio/bones-first REPO
cd REPO
PY scripts/bones.py --version                 # expected: 2.1.0 or newer
PY -m unittest discover -s tests              # expected: "OK", 236 tests or more, 2 to 5 minutes
```

- A test fails: run it alone (`PY -m unittest tests.test_bones.CLASS.TEST`). If it passes alone, it is a timing problem of a slow machine: note it. If it fails alone, that is your first real finding: repair the script, not the test, unless you can show that the test is wrong.
- Cannot clone: ask the user for the folder. If there is really none, build it from part 5; the behaviours listed in parts 6 and 7 are then your test plan.

### Step 2: read

`SKILL.md`, then every file in `references/`, then `scripts/bones.py` from top to bottom together with part 5 of this file. Write down every place where this file, the references and the code say different things. The code is what really happens; which of the three is *right* is for you to judge.

### Step 3: find out what your own tools can do

The skill needs two abilities, and harnesses differ:

| Question | How to find out | Use |
|---|---|---|
| Can you start a fresh sub-agent, several at once, in the background? | Start two that each write the time into a file | The lead starts critic, workers and verifier itself |
| Can a sub-agent start sub-agents? | Let one try | Needed for `own_lead`; without it, use commands |
| Is there a command that starts a model without a conversation (print, exec, headless mode), reads the prompt from **standard input**, works in the current folder without asking, and ends? | `echo "Write the word ok into the file ok.txt" \| COMMAND` in an empty folder. The file must exist afterwards | `bones.py roles --set worker NAME "COMMAND"`, `bones.py spawn`, and the benchmark driver |

If the command takes its prompt as an argument instead, write a wrapper of three lines that reads standard input and passes it on. Then:

```bash
PY scripts/bones.py roles --set critic   NAME "COMMAND"
PY scripts/bones.py roles --set worker   NAME "COMMAND"
PY scripts/bones.py roles --set verifier NAME "COMMAND"
PY scripts/bones.py roles --test              # expected: every role answers
```

Which model plays which role is the user's choice. If he has not said, ask once. For step 6 it is settled: the **same** model with the same settings in every role and in both arms.

### Step 4: one small real run, watched closely

Use the skill yourself on a real task of 30 to 60 minutes with at least three independent parts, for example three new small commands for a little tool with a common format file. Follow only `NEXT:`. Write down every moment in which you waited without need, did not know what to do, read something twice, or did something only because the script wanted it. That list is worth more than any reading of the code.

Expected: `bones.py gate` prints `GATE PASSED`; `.bones/log.jsonl` contains `critic`, `lock`, `task_start`, `task_done`, `verdict`, `finish`.
Otherwise: if `NEXT:` ever leads you in a circle or to a command that is refused, that is a blocking fault. Keep the folder, write a test that reproduces it, then repair.

### Step 5: work through part 10 and part 11

First your own analysis (part 10), **then** compare it with my list (part 11), so that my list does not narrow your view. Repair what is wrong. After each round of repairs: all tests, then a **fresh** critic (part 10 says how). Go on until a round finds nothing blocking and nothing major.

### Step 6: run the benchmark

Part 9. If the skill does not win, that is a result, not a failure of yours: find out from the logs *why*, repair it, and run again with a new name for the run.

### Step 7: check yourself and report

Part 12 is the list that has to be true. Part 13 is the form of the report.

---

## 4. How it works

### The loop

The lead runs `bones.py status`, does what `NEXT:` says, and repeats until `STATE: done`. There is no other instruction to remember. The script starts no model by itself except through commands the user has set.

```
request (word for word) -> sharpened -> contract: layers, criteria, tasks
  -> conflicts with what exists -> critic (fresh) -> lock
  -> layer 1 -> check -> layer 2: tasks in parallel -> check + verifier -> ...
  -> finish (everything proven again) -> report -> gate
```

### Layers and tasks

**Layers are gates.** Up to five, from the whole to the details: Frame, Skeleton, Parts, Details, Polish. The next opens only when the one below is proven. Every check proves all lower layers again; if one broke, it opens again with everything above it.

**Tasks are a graph inside a layer.** Each has a card: goal, needs, reads, writes, gives, assumes, check. Everything that waits for nothing starts at the same time, each task in its own copy of the project. Finished work is merged one at a time and proven together with the rest.

The first layer never has tasks: that is where the decisions are made which all parts share.

### The agents

| Role | How many | Does | Must not |
|---|---|---|---|
| **Lead** | 1: the conversation with the user | Sharpens the request, writes the contract, cuts the work, answers questions, decides what crosses the lines | Approve its own work, touch files of a running task |
| **Critic** | 1 fresh one per version of the plan | Attacks the plan before the work: order, proof, gaps, hidden links between tasks, needless waiting. Later: searches for the cause together with the worker | Repair, invent findings, know the lead's reasoning |
| **Worker** | 1 per task, each with its own copy | One task with its tests, hands in with `task done` | Judge itself, change the contract, leave its card |
| **Verifier** | At least 1 per layer with a `judge` criterion; several side by side with `--only` | Opens the result with fresh eyes, tries to break it, compares facts with their sources | Know how it was made, repair |
| **Inner lead** | 1 per task with `own_lead` | A worker whose task is still too large: runs the whole procedure again inside its copy | Ask the user (it asks the outer lead) |
| **Gate** | the script, not a model | Order, scope, checks, attempts, history | Be persuaded |

There is deliberately no chain planner → programmer → tester → reviewer for one piece of work: every handover loses context.

### When an agent is started

| Condition | Who is started |
|---|---|
| The plan is complete, or was changed after a review | A fresh critic |
| A task is open, everything in its `needs` is merged, nothing in its `uses` is in use, a place is free (default 32) | A fresh worker, all such tasks at once |
| Estimated need above the limit (100,000 tokens) | Nobody: the plan is refused until it is cut, or the task gets `own_lead` |
| Searching or checking, where no command can show what was overlooked | A second wave: a fresh reader for the same material, `replaces` the first |
| A worker's context is about 60 % full, or it ended without a result | A fresh worker in the same copy, with the note of the one before (`handover`) |
| A `judge` criterion has no valid verdict (missing, or something it watches changed) | A fresh verifier |
| 3 failures of a layer or a task, or finished layers broke again 3 times | Critic and worker together: the search for the cause. At most 3 searches, each followed by 3 repairs |
| After that | Nobody: the user decides |

Small work (`--size small`: one result, at most 3 files): one agent, one layer, no critic, no verifier. Something you can hold in your head at once: do not use the skill.

### Why it is built like this

| Decision | Reason |
|---|---|
| A script with hard refusals, not only instructions | Instructions fade in long contexts; an exit code does not |
| One file of Python without packages | Runs wherever an agent has a shell. Rust would be faster, but almost all the time goes into models and checks |
| Commands instead of an API of a provider | Any model that can read standard input can play any role |
| Tasks live inside layers | "Big picture first" stays true, and parallel work gets a common, proven base |
| The lead proposes the cut, the script calculates, the critic attacks | Meaning needs a model; collisions, waves and sizes are arithmetic |
| A copy per task, not git branches | Works for every kind of file, without git, and half-finished work stays invisible |
| Merges one at a time, each proven, undone if it breaks a check | "Works alone, fails together" is caught at the merge that caused it |
| Only quick checks (2 s) of others run again at a merge, for 3 s in all | Repeating all would grow with the square of the number of tasks. The layer check runs them all |
| Files in `shares` are joined line by line | Large modules made everybody queue; most changes are in different places |
| Four kinds of typed messages; an answer is due before the hand-in | Open chat between agents fills up with vague text. A precise note about a change helps |
| Evidence is run by the script (`check`, `must_fail`, proof of a cause) | A claim that something passed is not evidence |
| The log is a hash chain and the only state | Nobody can quietly rewrite the history, and a crash loses nothing |

## 5. Specification

Enough to rebuild it, and the reference while you read the code. Where the code differs, find out which is right.

### 5.1 Files

```
SKILL.md                     what the agent reads (open Agent Skills format: name, description, body)
references/                  contract, split, order, request, models, structure, tokens; role-critic, role-task, role-worker,
                             role-verifier, role-diagnose (the prompts of the roles)
scripts/bones.py             the gatekeeper (about 4000 lines)
scripts/taskgraph.py         overlap of file patterns, collisions, waves, longest chain
scripts/textmerge.py         three-way merge of text
adapters/                    stop hook and sub-agent files for one harness, git pre-push, CI, text for AGENTS.md
tests/test_bones.py          the tests play a dishonest or unlucky agent
bench/bench.py               the benchmark
```

In the project being worked on, everything is in `.bones/`:

| File | Content |
|---|---|
| `contract.json`, `contract.locked.json` | The plan as it is edited; the plan that counts |
| `log.jsonl` | One entry per line: `n, type, data, prev, hash`. The state is always calculated from it (`replay`) |
| `baseline.json` | Hash of every file at the start |
| `work/ID/` | The copy of a task. Beside it `ID.HASH.json` (snapshot of its base), `ID.base` (originals of the files it may change), `ID.mine`, `ID.theirs`, `ID.merged`, `ID.undo`, `ID.oldN` (unfinished work whose card changed) |
| `versions/HASH` | Older versions of files that running tasks started from |
| `merge.json` | Journal of the merge going on; whoever comes next undoes a half-finished one |
| `log.lock`, `merge.lock`, `spawn.lock`, `spawn.json` | Locks held by the operating system; processes of the scheduler with their start time |
| `conflicts.json`, `claims.json`, `claims/ID.json`, `coverage.json` | Evidence of the lead and the tasks |
| `evidence/`, stored outputs, `REPORT.md` | Files the verifier refers to, full outputs of commands, the report |

### 5.2 The contract

Fields of the contract, criteria, conflicts, claims and coverage: `references/contract.md`. Fields of a card: `references/split.md`. The rules the script applies to them:

- `sharpened` is compulsory except for `small`: `understood` (not a copy of the request), `professional` (at least two), `raw_material`, `outside_check`, `proposals`.
- Scales of layers run from 1 to 5, start with 1, never go down. `in_scope` may not be everything.
- A criterion has exactly one of `check` and `judge`. Vague words ("good", "works properly") are refused. So are commands that cannot fail (`true`, `|| true`, a plain `echo`). A pipe needs `expect`, because only its last command counts.
- `must_fail` passes only if the command fails **and** prints `expect`.
- Kind `code`: conflict check, and proof that the checks can fail (`must_fail`, or with tasks: the script tries the check of each task without its work). Kind `research`: sources for every fact and at least one `judge`; the last one also covers the facts, so its verdict is out of date when a claim changes.
- Cards: ids unique (not `lead`, `all`, or names Windows reserves), tasks in twos or more, never in the first layer, no circles in `needs`. `assumes` may not be empty. `needs` asks for `why_waits`, and so does a card in a later layer that reads nothing the layer before produces.
- **Collision** of two tasks that may run together: one writes what the other writes or reads. Exception: files in `shares` of both; a file in `shares` of one may be read by others.
- **Size**: `2000 + bytes / 4 × 2.5` tokens over `reads` + `writes` + `shares`. A file above 48,000 bytes counts as 48,000 unless it is in `read_fully`. Above the limit (100,000; only the user raises it: `roles --context N --quote "his words"`) the plan is refused.
- A layer without tasks (after the first) needs `why_no_split`.

### 5.3 States

Entries in the log: `init critic lock amend check verdict close reopen diagnose decide task_start task_sync synced task_allow task_fail task_done task_again task_handover task_taken tell reply note pause alone finish`.

Layer: open → (`check` all right and all verdicts fresh) → closed → open again when one of its checks fails later. Task: open → running → done; `task again` opens it; a changed card starts it again and keeps the old copy.

- **Counting.** A failed `check`, a verdict with `pass: false`, a lower layer that broke, and a failed hand-in count. `check --dry`, missing verdicts and refusals for form do not.
- **Three failures** set `diagnose`: repairs are refused until a cause is **proven**. The proof is a command whose output contains `expect` (the script runs it) or files that show it. A cause that already failed is refused. `layer_at_fault` opens that layer. After three searches: `escalated`, only `decide` (the user's words) helps.
- **Swings**: finished layers that break again three times in total start the same search, because then two layers undo each other.
- **Amend**: the contract may change after the lock, with a reason and a new review. Layers and cards that stayed the same keep their state. A layer with failed attempts cannot disappear.
- **Verdict**: tied to a hash of the files it watches. A second opinion on unchanged work is refused unless it says what was wrong (`overrules`). A `false` on a `check` criterion stops with a message instead of being dropped.
- **Finish** proves everything again, writes the report, stores hashes. **Gate** passes only when nothing changed since; `gate --rerun` proves it again on another machine.
- **Alone**: no fresh context and no user available. The work goes on, and the gate stays shut until the user accepts unreviewed work.

### 5.4 Life of a task

1. **Start** (under the merge lock): copy the project without git folder and caches, link installed packages, store the snapshot and the originals of the files it may change.
2. **Work** in the copy. Messages with `tell`, `inbox`, `reply`.
3. **Hand in** (`task done`). In this order, each a possible refusal:
   1. unreadable files, links, files outside the card. A file in `in_scope` that is on no card and in no layer is taken along and noted; otherwise the lead can `task allow` it,
   2. nothing changed; conflicts not settled; markers left in a file,
   3. lines that a sync brought from others and that are gone now (`--kept "why"` overrides),
   4. unanswered messages; missing claims; inner task not finished,
   5. news: did others change a file this work reads or mentions? Then `task sync` and look first,
   6. otherwise take over what others have merged, without a round trip,
   7. the own check in the copy.
4. **Merge** (one at a time): was the copy or its base changed during the check? Any news? Join files both changed. Write the journal, save the old versions, put the files in place (all or nothing each), run the own check if it is quick, then the quick checks of finished tasks, linked ones first, within the budget.
5. Something fails: undo everything. Then run the failing check without the merge: if it fails there too, it is not this task's fault, and the lead is told.
6. All fine: record `task_done`, drop the copy, say what is ready now.

**`spawn`** does this with the worker's command: starts everything that is ready, the longest chain first; passes the brief to standard input; after the model ends it hands in itself; a refusal is given to the next turn as a note; after 6 turns without success the task counts as failed and the lead gets a message. Signals stop all workers and count nothing.

**Without a command**, `task start` prints one short prompt per task for sub-agents, and `bones.py wait` returns when somebody asks, hands in, or a place gets free.

### 5.5 Joining texts

`merge(base, mine, theirs)`: lines unique in both versions are anchors; between them a search for the shortest edit (up to 1500 edits), and for small blocks Python's `SequenceMatcher`. Regions only one side changed are taken from that side. Regions both changed in the same way count once. New rows of both sides at the same place are kept, both. Anything else becomes a conflict between `<<<<<<< yours (T1)`, `======= and here the other version` and `>>>>>>> in the project now`. The project decides the line ends. Binary files and files with more than 200,000 lines are not joined.

### 5.6 Messages

| Type | Meaning | Who has to answer before handing in |
|---|---|---|
| `assumption` | I take this for granted | The tasks it concerns: all open ones, with more than 8 open tasks only the linked ones |
| `change` | Something others rely on is different now | the same |
| `question` | I cannot decide this alone | The lead |
| `blocked` | I cannot go on | The lead |

### 5.7 Numbers

| Constant | Value | Why |
|---|---|---|
| `MAX_ROUNDS`, `MAX_ANALYSES` | 3, 3 | The user's rule |
| `CONTEXT_LIMIT` | 100,000 tokens | Half of a common window; the rest is for repairs. A starting value, never measured |
| `READ_FACTOR` | 2.5 | Attempts, output, reading again. Never measured |
| `SEARCHED` | 48,000 bytes | A longer file is searched, not read. Never measured |
| `MAX_PARALLEL` | 32 | 8 was a bottleneck with 24 independent issues |
| `TOGETHER` | 4 | Checks side by side |
| `SLOW`, `MERGE_BUDGET` | 2 s, 3 s | Everybody else waits during a merge |
| `MANY` | 8 | From here on not everybody answers every assumption |

"Never measured" is an invitation.

### 5.8 Commands

`bones.py --help` lists all of them, `bones.py COMMAND --help` the options. For the lead: `init status brief roles ask critic lock amend check verdict diagnose tasks task(start|again|allow) spawn wait reply tell reopen decide note alone pause claims cover finish report gate archive`. For workers: `task done|sync|handover`, `tell inbox reply claims`. For everybody: `run`, `out`.

Every refusal has the same form: `PROBLEM:` one line each, then `NEXT:` one step that is really possible. Exit code 1. That form is part of the product: an agent that gets a refusal without a way forward starts to work around the script.

## 6. What must always hold

If you change anything, these stay true. Most have tests; a new test for each one you can break is welcome.

1. No work is lost, whoever is killed at whatever moment. A merge is complete or did not happen.
2. Nobody's lines disappear unnoticed: every loss of another's change is refused or stated in the report.
3. Nothing is "done" while a check fails, a verdict is missing or out of date, or a file changed after the proof.
4. A failure that is not the worker's fault does not count against it.
5. Every refusal names a next step that works. No circle of refusals.
6. The same state gives the same answer: everything comes from the log, not from memory.
7. Only the user's words raise limits, accept unproven work, or end the search.
8. Critic and verifier are never the one who did the work, or the report says so on top.
9. No package, no network, no provider needed. Python 3.9 on Linux, Windows and macOS.
10. Plans made with an older version can be finished with a newer one.

## 7. Traps

Each of these happened. The first column is what to try against any change of yours.

| Trap | What happened |
|---|---|
| Two syncs in a row | The second one treated the unsettled conflict as settled and threw the other's work away |
| Unreadable file | Counted as deleted, and the hand-in deleted it for everybody |
| A file is written while a slow check runs | It was merged without ever being checked |
| Folder names that are skipped (`build`, caches) | Work in them vanished without a word |
| Old text written back over a newer version | Undid the work of others although every check was green |
| Lines that look alike | The protection against lost lines took one for the other |
| Neighbouring rows added by two tasks | A useless conflict every time, in every table and list |
| Line ends, executable marks, upper and lower case | Three separate ways to lose or invent changes, above all on Windows |
| Sockets and pipes in the folder | Blocked every hand-in |
| Ctrl-C, SIGTERM, a closed terminal | Counted as a failed attempt; children went on writing |
| A process number used again by a stranger | The clean-up would have killed the wrong program |
| All checks at every merge | 8 tasks took 452 s instead of 30 s |
| 8 places as a default | 24 independent issues waited for each other for no reason |
| Critic before the conflict check | The conflicts changed the plan, so the critic had to come twice |
| A file outside the card | One more round with lead and critic for one line |
| A question to the lead while he waits for all workers | Nobody answered. Hence `wait`, and "assume, tell, go on" |
| A wide `writes` ("the whole folder") | Collides with everything, so nothing ran in parallel |
| The limit per agent raised by the lead himself | All three large runs did it (8 to 10 million tokens) and so avoided cutting. Now only the user can |
| A later layer that does not need the one before | 24 independent items waited for a ceremony |
| Verifier says "false" on a criterion with a command | Was dropped silently |
| A false fact with a real link | Passed as "sourced", until the verifier had to open the sources |
| Tests that are green | Said nothing: with all tests green, two critics found 32 serious faults, and four later rounds found more. **Never take green tests as the end** |
| Tasks chosen by the author of the skill | Too easy: everybody scored 100 % and nothing could be seen |
| A model that decides which checks are fair | Two models disagreed on many of them; the user threw the idea out, rightly |
| Lead and author in one person | One result looked good for the skill because the lead knew the answers |
| Two processes in the same folder | Results of a whole mutation test were worthless |

## 8. Tests so far and their results

### 8.1 Tests of the script

236 tests, run on every push (3 systems × 2 Python versions). They play agents that lie, skip, crash, collide, or are killed at each step of a merge (one test ends the process at every single point and checks that nothing is lost). A mutation test broke about 94 lines of the script one by one: the tests noticed most; what they did not notice and is still open: the line in the message about similar lines (`ft_alike`), files removed during a sync (`sy_removed`), the check whether a lower layer needs a verdict (`ck_lower_need`), the marks of locks during a merge (`lk_mark`, `lk_merging`), and which neighbour check runs again after a failure (`n_part_after_bad`). The names are those of my harness, which is not in the repository; the second half of the newest group was never evaluated. **A new mutation run is a good early task.**

### 8.2 Speed, with fake workers

Two cores; the "workers" only write files, so this measures the script, not models.

| Case | Before | After |
|---|---|---|
| 8 tasks, each check takes 30 s | 452 s | 30.5 s |
| 12 tasks that share one file | 176 s, 6 of 12 not finished | 17.7 s, all finished |
| 100 tasks, 3000 files | not measured | 125 s |
| 200 mixed tasks, 8 places | 1946 s | 263 s (165 s would be ideal) |
| 24 independent issues, 8 places → 24 places | 3:20 min | 1:27 min |

### 8.3 Small and medium tasks, real models

Hidden checks passed; worker always Claude Sonnet 5.6 (medium). One run each. "+5 reviews" = the same agent told five times to review its own work.

| Task | One agent | +5 reviews | Skill without critic |
|---|---|---|---|
| Shop module | 20/20 | 20/20 | 20/20 |
| Sales analysis | 13/13 | 13/13 | 13/13 |
| Office system | 79/79 | 79/79 | 79/79 |
| Offsite plan (text) | 18/20 | 19/20 | 18/20 |
| Briefing (text) | 20/20 | 20/20 | 20/20 |

Meaning: tasks too easy to show a difference. No benefit seen, no harm either.

### 8.4 Searching 17,000 lines for 34 planted faults

| Variant | Found | Fine lines broken | Time |
|---|---|---|---|
| One agent (Sonnet) | 31 | 0 | 3.6 min |
| +5 reviews | 32 | 0 | 16 min |
| Plan from the skill, one agent | 33 | 0 | 6.3 min |
| First wave of parallel workers only | 33 | 2 | 2.7 min |
| Full process (two waves, critic, verifier) | 33 | 0 | about 18 min |

One run each. **The lead of the full process was Claude Opus and had built the task**, so the last row is not a fair win. The second wave did undo two wrong repairs of the first, which is what it is for.

### 8.5 24 real issues of `sqlglot` in **one** request

98 hidden checks written by the authors of the library. "Fair" = the 61 checks that, by two models' judgement, follow from the request; the user later rejected such judging, so the raw number is the one to trust.

| One Sonnet alone | Run 1 | Run 2 | Run 3 |
|---|---|---|---|
| Raw checks of 98 | 30 | 42 | 42 |
| Fair checks of 61 | 26 | 37 | 38 |
| Issues solved of 24 | 10 | 10 | 10 |
| Old tests broken | 0 | 0 | 0 |
| Minutes | 53 | 74 | 79 |
| After 3 reviews of its own: raw | 30 | 42 | not graded |

So reviewing its own work **three times changed nothing measurable**, and 14 of 24 issues stayed open. There is a lot of room here: this is where independent eyes and a good cut have to show what they are worth.

Three runs with the skill on the same task were stopped unfinished (6 of 7, 3 of 5 and 2 of 8 tasks merged, no verifier reached). They are **no result**. What they did show were the weaknesses of 2.0 listed in part 7: limits raised by the lead, wide cards, needless layers, a lead who could not answer.

### 8.6 Reviews by critics

| Round | Found (repaired unless part 11 says otherwise) |
|---|---|
| 2.0, two critics, tests green | 32 serious |
| 2.1, round 1, four critics with different angles | 4 areas blocking, about 25 major |
| Round 2 | unreadable = deleted, skipped folders, old text over new; merges in a queue, Ctrl-C, long paths, wrong Python |
| Round 3 | sockets, false facts with a source, claims of removed tasks |
| Round 4 | 2 blocking (similar lines lost, "false" ignored), 5 major (loop of status, claims after the finish, 8 places, order of conflicts and critic, files outside the card) |
| Round 5 | **has not happened** |

Each round found less than the one before, but none found nothing.

## 9. The missing proof: the benchmark

**Question:** the same model, the same setting, the same issues. Does the full structure solve more than one agent alone?

### 9.1 What is measured

`bench/bench.py` clones the library `sqlglot` and builds 24 folders, one per real issue: the code just before the real fix, plus `REQUEST.md` with a title and one example. The rest of what the authors tested for this fix is hidden. A check counts only if it fails before the authors' fix and passes after it. No model grades anything.

- **Main number: issues solved** = all hidden checks of the issue pass and no old test broke that worked before.
- Second: hidden checks passed. Third: old tests broken.
- Some issues have only one hidden check. That is why the second number matters too.

### 9.2 Prepare

```bash
pip install duckdb pandas pytz python-dateutil numpy
PY REPO/bench/bench.py make BENCH           # 24 lines "NN ... hidden checks, ... old tests". 2 cores: about 40 minutes
PY REPO/bench/bench.py make-big BENCH       # the same issues as one large request
PY REPO/bench/bench.py selftest BENCH       # must end with SELFTEST PASSED
```

- Python 3.10+ here. An interrupted `make` goes on where it stopped.
- `left out: ...` for an issue: the number of issues is smaller on your machine; report it, compare on the same set in both arms.
- `SELFTEST FAILED`: untouched code must solve 0 and the authors' code all of them. Look for a missing package first. **Do not start a comparison before this passes.**
- Memory runs out: `BENCH_JOBS=1`.

### 9.3 Test A: 24 full structures against 24 single agents

Every issue gets **its own agent** in arm 1, and **its own complete structure** (lead, critic, at least one worker, verifier) in arm 2. All with the same model and settings.

```bash
PY REPO/bench/bench.py drive BENCH solo1  --at-once 8 -- COMMAND
PY REPO/bench/bench.py drive BENCH full1  --at-once 4 --skill REPO -- COMMAND
PY REPO/bench/bench.py grade BENCH solo1
PY REPO/bench/bench.py grade BENCH full1
PY REPO/bench/bench.py compare BENCH solo1 full1
```

`COMMAND` is the one from step 3. `drive` writes the prompts of both arms, starts the lead again if it ends before the gate passes (up to 10 times), and stores what happened in `drive.json`: seconds, turns, state, and how often a critic, lock, hand-in, verdict and finish appear in the log.

Without such a command: `bench.py start BENCH NAME` makes the folders; start one sub-agent per folder yourself, with exactly the two prompts in `bench.py` (`ALONE`, `STRUCTURE`). For arm 2 that sub-agent must be able to start sub-agents. If it cannot, you have to play the lead of each structure yourself, and then you must not have seen the hidden checks. Say so in the report.

**Rules, fixed before the start**

1. Agents get no hint where `BENCH` is, and no access to its `issues/` folder or to another copy of the library. Look into a few transcripts afterwards: did one read `hidden.json`, the network or an installed `sqlglot`? Then that run of that issue is void in both arms.
2. Do not look at hidden checks before all runs of a round are finished.
3. A structure that ends without passing the gate is graded as it stands. It counts. "The process did not finish" is a result about the skill.
4. Before you grade arm 2, look at `drive.json`: every issue needs `critic` ≥ 1, `lock` ≥ 1, `verdict` ≥ 1 or a stated reason. An arm 2 that skipped its critic is not the skill.
5. **Repeat.** One run decides nothing: in 8.5 the same agent passed 30 and 42 checks. At least three runs per arm (`solo1 solo2 solo3`, `full1 full2 full3`), all reported, also the bad ones.
6. Do not change the skill between runs of the same round. After a change, a new round with new names, and **both** numbers stay in the report.

**How to read it.** `compare` lists the issues only one arm solved and an exact sign test for one pair of runs. With 24 issues only a clear difference shows: 8 to 1 is significant (p = 0.04), 6 to 2 is not (p = 0.29). Over several runs, count for each issue how often each arm solved it and compare per issue. If the difference is not clear, write "no difference shown". Do not write "slightly better".

### 9.4 Test B: one large request

Test A cannot show whether **cutting** helps: each issue is small. In test B one agent, or one structure, gets all issues at once. This is the case the skill was built for, and the one where a single agent left 14 of 24 open.

```bash
PY REPO/bench/bench.py drive BENCH bigsolo1 --timeout 28800 -- COMMAND
PY REPO/bench/bench.py drive BENCH bigfull1 --timeout 28800 --skill REPO -- COMMAND
PY REPO/bench/bench.py grade BENCH bigsolo1      # prints "big: x/24 issues solved" and which
PY REPO/bench/bench.py grade BENCH bigfull1
```

The name of a run decides: names beginning with `big` use the large task. Three runs per arm here as well. Useful third arm: the single agent, told three times to review and repair its own work; it answers "is it the structure, or just more work?".

### 9.5 Then find out *why*

For every issue the structure lost or both lost, read its `.bones/log.jsonl` and the transcripts, and put it into one of these boxes:

| Box | Points to |
|---|---|
| The contract missed what the hidden checks ask for (similar inputs, other dialects) | Sharpening, critic's prompt |
| The contract had it, the worker did not do it | Card, check too weak |
| Worker did it, the merge or a later step damaged it | Script |
| Critic or verifier said "fine" although it was visibly incomplete | Prompt of that role |
| The process ate the attempts: refusals, circles, waiting | Script, `NEXT:` |
| Not derivable from the request by anybody | The task: ignore, but count it |

The largest box is your next repair. That is how the skill gets better: from logs, not from ideas.

### 9.6 Further tests worth doing

- **Leave one part out**: structure without critic, without verifier, without cutting. Which part carries the result?
- **Not code**: a research question with facts that can be looked up, a plan with limits that can be calculated. The checks must be computable, not a matter of taste.
- **Another library**, so that we do not tune to one. The kit works on any project whose fixes come with tests: change `URL`, `HEAD`, `ISSUES`, the pattern of the test files.
- **Different models in the roles**: does a critic from another provider find more?

## 10. Think for yourself

This is an order, not a courtesy. The agent before you overlooked, among other things, that 24 issues were independent of each other; that his own first grader read the wrong tests; that eight places were too few; and that his comparison answered a question nobody had asked. The user noticed half of these. So:

**First without my list.** Before you read part 11, answer in writing, each with evidence (file and line, or an experiment):

1. Is the basic idea right? Would a much smaller skill, only a good critic and a good verifier with real checks, achieve the same? What would you delete?
2. Where does the process make a good model worse: by filling its context, by rules it obeys instead of thinking, by a plan frozen too early?
3. What does the lead have to decide at a moment when it cannot know yet?
4. Which refusal would *you* work around? Why?
5. What does the script believe that a model merely says?
6. What happens with 1 task, with 200, with a project of 100,000 files, with a check that takes an hour, with a worker that never ends, with two leads in one folder?
7. What happens when the request itself is contradictory, or changes in the middle?
8. Which kinds of work has nobody tried: long texts, translations, data, design, work without any file?
9. What does your own model do differently from the ones it was tried with? Shorter context, other habits in tool calls, JSON with text around it, stopping early? **All prompts were tuned with Claude models only.**
10. Which question is missing here?

**Then with critics.** For each round start several fresh critics at the same time, each with one angle and without the findings of the others:

- order and logic of the process, seen by a lead in the middle of the work,
- loss of work: kill, crash, collide, sync twice, rename, delete,
- waiting: where does somebody wait for nothing?
- the texts: can a model that sees only `SKILL.md` do the right thing at every step?
- the other systems: Windows and macOS, long paths, open files, upper and lower case,
- the evidence: how can a wrong result still pass?
- somebody who thinks the whole thing is unnecessary and has to prove it.

Give each: the repository, its angle, "find what makes it fail; reproduce every finding with a command; an empty list is a valid answer; leave out cost and security". Reproduce every finding yourself before you repair it: in earlier rounds some were wrong. Repair, write a test that fails without the repair, run everything, start the next round with **new** critics. Stop after a round without blocking and major findings. If the tenth round still finds some, the design is the cause, not the details: say so and propose a simpler one.

**Where I am probably blind**

- I built it, so I see faults in the details and hardly question the whole.
- The script has grown to about 4000 lines. Every critic added rules; none was asked to take any away.
- I tested mostly what a dishonest agent does. Honest agents that are merely confused are more frequent.
- I have measured the script with fake workers and the models on tasks I had chosen.
- I read few of the transcripts of the workers to the end.

## 11. Open points I know of

Most important first. "Idea" is only that.

| # | Point | Idea |
|---|---|---|
| 1 | No proof that the skill helps | Part 9 |
| 2 | No review since the last repairs | Part 10 |
| 3 | Never tried with another model family. Unknown whether its JSON, its habits and its length of context fit | Steps 3 and 4 |
| 4 | Size limits are guesses | Measure: at which size do single agents begin to miss things? Set the numbers accordingly, perhaps per model |
| 5 | The compulsory first layer is a ritual when the request is just a list of independent items | Allow a plan with one layer of tasks if nothing is shared, with the critic confirming exactly that |
| 6 | Last layer: its commands run up to three times (check, check after the verdict, finish) with unchanged files | Remember the hash of the files for which a check was green |
| 7 | `wait` returns at every hand-in and prints all prompts again | Print only what is new |
| 8 | After a fact was found wrong, `NEXT:` says "repair the layer" instead of naming `claims --from T1 --add FILE` | Name the task the claim came from |
| 9 | A `check` that cannot run at all is noticed only after the lock. `SKILL.md` asks the lead to try it before; the script does not enforce it | Let `lock` run every check once and refuse "program not found" |
| 10 | After an outer sync, the gate of an inner task says "files changed" although nothing is wrong | Treat files that came from a sync separately in `gate` too |
| 11 | In research, the last `judge` covers the facts. If it sits in an early layer, every new claim opens it again | Say so at the lock, or have its own step before `finish` |
| 12 | `assumes` may not be empty, so models write fillers | Allow an empty list with a reason, or let the critic fill it |
| 13 | Reading is declared, not observed: a card can forget a file. The script notices only files whose names appear in the work | Perhaps compare with what the worker's tools report |
| 14 | Merges run one after another | Fine up to about 200 tasks; measure beyond |
| 15 | Windows and macOS only in CI: no long real session there, no files locked by an editor for long | A real run on each |
| 16 | Some lines without a test (8.1) | Mutation run |
| 17 | An inner lead that needs sub-agents, in a harness where sub-agents cannot start any | Commands instead (`roles --set`); say it in `split.md` |
| 18 | Four other open-source agent stacks (gstack, pstack, mstack, astack) were to be read for ideas; it was never done | Read them for the angle "what do they do that we do not", not to copy |
| 19 | The tag `v2.1.0` that `adapters/ci/github-actions.yml` names exists only once the user has made the release | Ask him, or name a commit |

## 12. Done means

Check every line yourself, with a command or a file you can show.

- [ ] Step 1 was run on this machine; the output is in `RESULTS.md`.
- [ ] The result of step 3 (what your harness can do) is written down, and every role was started at least once with a real model.
- [ ] One real task went from the request to `GATE PASSED` (step 4), with the list of what got in the way.
- [ ] Your answers to the ten questions in part 10 were written **before** part 11 was worked on.
- [ ] A round of critics after your last change found nothing blocking and nothing major.
- [ ] For every repaired fault there is a test that fails without the repair.
- [ ] All tests pass on your machine, and CI is green if you may push.
- [ ] `bench.py selftest` passed.
- [ ] Test A: at least three runs per arm, or a statement why fewer and what that means.
- [ ] Test B: the same.
- [ ] Every lost issue is in one of the boxes of 9.5.
- [ ] `README.md`, `SKILL.md`, `references/` and this file say what the code does now, including the honest result of the benchmark.
- [ ] Your report exists (part 13).

If a line cannot be reached, leave it open and say why. An open line is fine; a false tick is not.

## 13. Report

To the user, in his language, short. He is direct, wants facts, and prefers criticism to praise.

1. **Does it help?** The numbers of tests A and B in one table: solved, checks, old tests broken, for every run. One sentence on what they prove and what they do not.
2. **What you changed**, and the finding that made you change it.
3. **What you found that is not in this file.**
4. **Where you disagree with this file.**
5. **What is not proven**, word for word, and what would prove it.

What is a fact, what is your conclusion and what is unverified has to be visible. Do not mention cost or security unless he has asked.
