# agent.md: build, test and improve `bones-first`

You are the agent who takes this project over. This file is written for you, whatever model you are. It holds everything the agent before you knew: what the user wants, how the thing works, how it was tested, what came out, what is missing. You were not there, so where a decision has a reason, the reason is written down.

State: 27 December 2026, version 2.2.1. Repository: https://github.com/Sherdzio/bones-first (MIT). Current implementation: Blood 0.0.25 package in `blood/`; the Python reference in `scripts/`, `tests/` and `bench/` remains as oracle until removal.

**Three rules for the whole job**

1. **The only measure is effectiveness**: does an agent with this skill deliver a better, proven result than the same agent without it? Leave **cost** (money, tokens, number of agents, running time as an expense) and **security** out of your plans, analyses, reviews and reports, and tell every critic to do the same. Only if the user brings one of them up himself does it count, and then only for that question. Speed counts as a quality of the process (waiting that helps nobody is a fault), not as an expense.
2. **Think for yourself.** This file is one agent's view. He made many mistakes, and critics found most of them, not he. Something important is probably missing here that nobody has noticed. Part 10 is your order to look for it. If you disagree with something here, test it and follow the result. **You have probably loaded this whole file at once. Still write your own analysis (part 10) before you weigh my list of open points (part 11)**, and look for what is not on it.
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
| Blood package, references, adapters | Native Blood port in `blood/` with 454 Blood tests (`blood check`, `blood test`; CI builds and tests it on Linux). The Python reference in `scripts/`, `tests/` and `bench/` remains the oracle until removal; full conformance of the port has not yet been shown |
| Reviews | Two critics on 2.0, four rounds on 2.1. Then four critics and a newcomer worked through this file, the benchmark kit and the last changes of the script; what they found is repaired in 2.2.0. After those repairs **no further critic** has looked, and the last one still found a blocking fault. A random walker, with which the third one found his, is now part of the tests |
| Behaviour with real models | Tried with Claude models only. A full run succeeded on a code search. Three large runs were stopped by the user before they were finished |
| **Proof that it helps** | **Missing.** Not one comparison shows yet that one agent with this skill beats the same agent without it. This is the most important open point |
| Benchmark kit | `bench/bench.py`: 24 real issues, graded by scripts. Built once completely, self test passed (untouched code solves 0 of 24, the authors' code 24 of 24). A structure without a model (`bench/fake_model.py`) runs from the request to the gate. **Never run with real models** |

## 3. Work order

Do the steps in this order. Each has a command, the expected result, and what to do otherwise. Keep a file `RESULTS.md` outside the repository and write the real output of every step into it as you go.

Words used here: `BLOOD` = Blood 0.0.25+ with its native toolchain on `PATH`; `REPO` = the folder of the clone; `BENCH` = a folder **outside** `REPO` for the legacy benchmark. `PY` = Python 3.9+ for the legacy reference oracle in `scripts/`, `tests/` and `bench/`, kept until removal; it is not the current implementation.

### Step 1: get it and see that it works

```bash
git clone https://github.com/Sherdzio/bones-first REPO
cd REPO/blood
blood build bones_first.main -o bones
blood check
blood test
```

On Windows build with `-o bones.exe` instead of `-o bones`. The native package is in `blood/`; `blood check` checks it and `blood test` runs the 454 Blood tests. The original Python reference oracle, kept until removal, is separate:

```bash
cd REPO
PY -m unittest discover -s tests
PY tests/walker.py seeds=0-60
```

- A native test fails: run it alone with `blood test -k "NAME"`. If it passes alone, it is a timing problem of a slow machine: note it. If it fails alone, that is your first real finding: repair the native gatekeeper, not the test, unless you can show that the test is wrong.
- Cannot clone: ask the user for the folder. If there is really none, you can rebuild it from parts 4 to 7, but not word for word: the prompts in `references/` and many small rules are only in the repository. The behaviours in parts 6 and 7 are then your test plan.

### Step 2: read

`SKILL.md`, then every file in `references/`, then the Blood modules in `blood/` from top to bottom together with part 5 of this file (`blood/main.blood`, `contract.blood`, `state.blood`, `io.blood`, `checks.blood`, `evidence.blood`, `brief.blood`, `commands_core.blood`, `commands_tasks.blood`, `tasks.blood`, `taskgraph.blood`, `textmerge.blood`, `cli.blood`, and their `*_tests.blood`). The legacy Python reference in `scripts/` can be consulted while it remains as oracle. Write down every place where this file, the references and the code say different things. The code is what really happens; which of the three is *right* is for you to judge.

### Step 3: find out what your own tools can do

The skill needs two abilities, and harnesses differ:

| Question | How to find out | Use |
|---|---|---|
| Can you start a fresh sub-agent, several at once, in the background? | Start two that each write the time into a file | The lead starts critic, workers and verifier itself |
| Can a sub-agent start sub-agents? | Let one try | Needed for `own_lead`; without it, use commands |
| Is there a command that starts a model without a conversation (print, exec, headless mode), reads the prompt from **standard input**, works in the current folder without asking, and ends? | `echo "Write the word ok into the file ok.txt" \| COMMAND` in an empty folder. The file must exist afterwards | `bones roles --set worker NAME "COMMAND"`, `bones spawn`, and the legacy benchmark driver |

Also find out:

- **How long may one shell command run**, and can it run in the background? `ask`, `spawn` and the benchmark take as long as the models work: minutes to hours. If your shell stops them earlier, the review is lost. Then start them in the background and look at the output later.
- **Is the command signed in?** A command that exists can still refuse to work. Only the file `ok.txt` proves it.
- **Can you start it with read-only tools?** Use that for critic and verifier. New files they leave behind are only named; if they change an existing one, their answer is refused.

If the command takes its prompt as an argument instead, write a wrapper of three lines that reads standard input and passes it on. The choice is kept in `~/.bones-first/roles.json`; the variable `BONES_ROLES` names another file.

```bash
bones roles --set critic   NAME "COMMAND"
bones roles --set worker   NAME "COMMAND"
bones roles --set verifier NAME "COMMAND"
bones roles --skip "cost" "security"
bones roles --test
```

| What you have | What you do |
|---|---|
| A command | As above. `ask` and `spawn` do the rest; the benchmark runs by itself |
| Only sub-agents | `roles --set ROLE NAME` without a command. You start them with the prompts the script prints. Benchmark: `bench.py start` |
| Neither | Set names only (`roles --set critic NAME`, the same for worker and verifier), otherwise `init` refuses. You can do steps 1, 2, 5 (your own analysis and repairs) and the legacy benchmark `make` and `selftest`. In step 4 use `bones alone --why "..."`: you review yourself, and the expected end is `STATE: finished, NOT independently reviewed` with a shut gate. Tests A and B, critic rounds and the matching lines of part 12 stay open. Tell the user at once: a command that starts a model is the one thing this job needs from him |

Which model plays which role is the user's choice. If he has not said, ask once. For the benchmark it is settled: the **same** model with the same settings in every role and in both arms.

### Step 4: one small real run, watched closely

Use the skill yourself on a real task with at least three independent parts and at least one `judge` criterion in the layer with the tasks, for example three small commands for a little tool with a common format file (`references/contract.md` has a complete plan of this kind). Follow only `NEXT:`. Write down every moment in which you waited without need, did not know what to do, read something twice, or did something only because the script wanted it. That list is worth more than any reading of the code.

Expected: `bones gate` prints `GATE PASSED`; `.bones/log.jsonl` contains `critic`, `lock`, `task_start`, `task_done`, `verdict`, `finish`.
Otherwise: if `NEXT:` ever leads you in a circle or to a command that is refused, that is a blocking fault. Keep the folder, write a test that reproduces it, then repair.

### Step 5: measure the version as it is

Part 9: `make`, `make-big`, `selftest`, then one round of tests A and B with the **unchanged** skill. Without this first measurement nobody can say later whether your changes improved anything. If the full round takes too long for your environment, take fewer issues, but the same ones in both arms, and say so.

### Step 6: improve, led by what you saw

1. Your own analysis (part 10), then the comparison with my list (part 11). The logs of step 5 come first: what cost the structure an issue is more important than any idea.
2. Repair. For each repair a test that fails without it.
3. All tests, then fresh critics (part 10 says how). Until a round finds nothing blocking and nothing major.
4. Measure again, under new names. Both measurements go into the report, also if the second one is worse.

If the skill does not win, that is a result, not a failure of yours. Say it.

**How to hand over changes.** Work on a branch of your own, one topic per commit, message = what was wrong and what is right now. Raise `VERSION` in `blood/cli.blood`, `version` in `blood/package.blood` and `version` in `SKILL.md` together when behaviour changes. If you may push, push the branch and open a draft pull request: CI runs only for pull requests and for `main`; merging into `main` and making a release are the user's decision. If you may not push, give him `git format-patch main`.

### Step 7: check yourself and report

Part 12 is the list that has to be true. Part 13 is the form of the report.

---

## 4. How it works

### The loop

The lead runs `bones status`, does what `NEXT:` says, and repeats until `STATE: done`. There is no other instruction to remember. The script starts no model by itself except through commands the user has set.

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
| 3 failures of a layer or a task, or finished layers broke again 3 times | Critic and worker together: the search for the cause. At most 3 searches, each followed by 3 repairs; three refused answers use a search up |
| After that | Nobody: the work is unfinished, which is reported as such |

Small work (`--size small`, or what `bones plan` measures as small: at most 3 results in 8 files): one agent, one layer, no critic; the verifier only for the questions the plan has. Something you can hold in your head at once: do not use the skill.

### Why it is built like this

| Decision | Reason |
|---|---|
| A script with hard refusals, not only instructions | Instructions fade in long contexts; an exit code does not |
| One file of Python without packages | Runs wherever an agent has a shell. Rust would be faster, but almost all the time goes into models and checks |
| Commands instead of an API of a provider | Any model that can read standard input can play any role |
| Tasks live inside layers | "Big picture first" stays true, and parallel work gets a common, proven base |
| `must_fail` | A check that cannot fail proves nothing |
| The lead proposes the cut, the script calculates, the critic attacks | Meaning needs a model; collisions, waves and sizes are arithmetic |
| A copy per task, not git branches | Works for every kind of file, without git, and half-finished work stays invisible |
| Merges one at a time, each proven, undone if it breaks a check | "Works alone, fails together" is caught at the merge that caused it |
| Only quick checks (2 s) of others run again at a merge, for 3 s in all | Repeating all would grow with the square of the number of tasks. The layer check runs them all. So a break that only a slow check sees is found at the layer check, not at the merge |
| Files in `shares` are joined line by line | Large modules made everybody queue; most changes are in different places |
| Four kinds of typed messages; an answer is due before the hand-in | Open chat between agents fills up with vague text. A precise note about a change helps |
| Evidence is run by the script (`check`, `must_fail`, proof of a cause) | A claim that something passed is not evidence |
| The log is a hash chain and the only state | Nobody can quietly rewrite the history, and a crash loses nothing |

## 5. Specification

The reference while you read the code. The wording of the prompts and all fields are in `references/`. Where the code differs, find out which is right.

### 5.1 Files

```
SKILL.md                     what the agent reads (open Agent Skills format: name, description, body)
references/                  contract, split, order, request, models, structure, tokens; role-critic, role-task, role-worker,
                             role-verifier, role-diagnose (the prompts of the roles)
blood/package.blood          native Blood package manifest (entry bones_first.main)
blood/main.blood             CLI entry and command dispatch
blood/*.blood                the native gatekeeper modules: contract, state, io, checks, evidence, brief, commands_core,
                             commands_tasks, tasks, taskgraph, textmerge, cli; blood/*_tests.blood holds the 454 Blood tests
adapters/                    stop hook and sub-agent files for one harness, git pre-push, CI, text for AGENTS.md
scripts/, tests/, bench/     legacy Python reference oracle, kept until removal (254 tests, walker, benchmark kit)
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
| `mark.json` | Which layer the present files belong to: how early work on a later layer is noticed |
| `out/`, `replies/`, `hook.json`, `archive/` | Outputs of commands, answers of models started with `ask`, memory of the stop hook, finished tasks |
| `log.lock`, `merge.lock`, `spawn.lock`, `spawn.json` | Locks held by the operating system; processes of the scheduler with their start time |
| `conflicts.json`, `claims.json`, `claims/ID.json`, `coverage.json` | Evidence of the lead and the tasks |
| `evidence/`, stored outputs, `REPORT.md` | Files the verifier refers to, full outputs of commands, the report |

### 5.2 The contract

Fields of the contract, criteria, conflicts, claims and coverage: `references/contract.md`. Fields of a card: `references/split.md`. The rules the script applies to them:

- `sharpened` is compulsory except for `small`: `understood` (not a copy of the request), `professional` (at least two), `raw_material`, `outside_check`, `proposals`.
- Scales of layers run from 1 to 5, start with 1, never go down. `in_scope` may not be everything.
- **Order.** `touch` of a layer names its files. While a layer is open, a changed file that belongs to a later one is refused (`out of order`). Files several layers name cannot be told apart that way; then early layers need a `check` that measures the result. Files the skeleton needs belong into the skeleton's `touch` too.
- **Scope.** Every check compares all files with the baseline: what is not in `in_scope` may not change. `prepared` files are made before the lock and frozen by it. All other work before the lock is refused.
- **What makes a critic's answer valid:** the hash of this version of the contract, another name than the worker's, at least three different things in `examined`, `against_request`, `order_risk`, and with parallel tasks three `pairs` (or all). Findings `blocking` and `major` stay open until the contract was changed and reviewed again, or they are rejected with a reason that goes into the report.
- **What makes a verdict valid:** hash of the contract, at least two entries in `tried_to_break`, `observed`, and `evidence` that exists as a file.
- **Hashes** are the first 16 characters of SHA-256; line ends do not matter.
- `skip_topics`: what critics, verifiers and the report leave out. `init` fills it from `roles --skip`.
- A criterion has exactly one of `check` and `judge`. Vague words ("good", "works properly") are refused. So are commands that cannot fail (`true`, `|| true`, a plain `echo`). A pipe needs `expect`, because only its last command counts (not into `diff` or `cmp`).
- `must_fail` passes only if the command fails **and** prints `expect`.
- Kind `code`: conflict check, and proof that the checks can fail (`must_fail`, or with tasks: the script tries the check of each task without its work). Kind `research`: sources for every fact and at least one `judge`; the last one also covers the facts, so its verdict is out of date when a claim changes.
- Cards: ids unique (not `lead`, `all`, or names Windows reserves), tasks in twos or more, never in the first layer, no circles in `needs`. `assumes` may not be empty. `needs` asks for `why_waits`, and so does a card without `needs` from the third layer on that reads nothing the layer before produces.
- **Collision** of two tasks that may run together: one writes what the other writes or reads. Exception: files in `shares` of both; a file in `shares` of one may be read by others.
- **Size**: `2000 + bytes / 4 × 2.5` tokens over `reads` + `writes` + `shares`. A file above 48,000 bytes counts as 48,000 unless it is in `read_fully`. Above the limit (100,000; only the user raises it: `roles --context N --quote "his words"`) the plan is refused.
- A layer without tasks (after the first) needs `why_no_split`.

### 5.3 States

Entries in the log: `init critic lock amend check verdict close reopen diagnose decide task_start task_sync synced task_allow task_fail task_done task_again task_handover task_taken tell reply note pause alone asked finish`.

Layer: open → (`check` all right and all verdicts fresh) → closed → open again when one of its checks fails later. Task: open → running → done; `task again` opens it; a changed card starts it again and keeps the old copy.

- **Counting.** A failed `check`, a verdict with `pass: false`, a lower layer that broke, and a failed hand-in count. `check --dry`, missing verdicts and refusals for form do not.
- **Three failures** set `diagnose`: repairs are refused until a cause is **proven**. The proof is a command whose output contains `expect` (the script runs it) or files that show it. A cause that already failed is refused. `layer_at_fault` opens that layer. After three searches: `escalated`, only `decide` (the user's words) helps.
- **Swings**: finished layers that break again three times in total start the same search, because then two layers undo each other.
- **Amend**: the contract may change after the lock, with a reason and a new review. Layers and cards that stayed the same keep their state. A layer with failed attempts cannot disappear.
- **Verdict**: tied to a hash of the files it watches. A second opinion on unchanged work is refused unless it says what was wrong (`overrules`). A failed verdict becomes `stale` as soon as something it watches changes. A `false` on a criterion with a command (a *doubt*) is a failed verdict like any other: it counts as a failure, rests on the files of its layer and on the command, and from then on a verifier has to answer this criterion too, until one passes it (on unchanged work only with `overrules`). A doubt about a lower layer opens that layer.
- **Broken neighbour**: if a finished task's check fails in the project without the new work, nobody pays for it; `NEXT:` tells the lead to open that task again, and the others hand in afterwards.
- **Finish** proves everything again, writes the report, stores hashes. **Gate** passes only when nothing changed since; `gate --rerun` proves it again on another machine.
- **Alone**: no fresh context and no user available. The work goes on, and the gate stays shut until the user accepts unreviewed work.

### 5.4 Life of a task

1. **Start** (under the merge lock): copy the project without git folder and caches, link installed packages, store the snapshot and the originals of the files it may change.
2. **Work** in the copy. Messages with `tell`, `inbox`, `reply`.
3. **Hand in** (`task done`). In this order, each a possible refusal:
   1. unreadable files, links, files outside the card. A file in `in_scope` that is on no card and in no layer is taken along and noted; otherwise the lead can `task allow` it,
   2. nothing changed; conflicts not settled; markers left in a file,
   3. lines that a sync brought from others and that are gone now (`--kept "why"` overrides this and an unsettled whole-file conflict),
   4. unanswered messages; missing claims; inner task not finished,
   5. news: did others change a file this work reads or mentions? Then `task sync` and look first,
   6. otherwise take over what others have merged, without a round trip,
   7. the own check in the copy.
4. **Merge** (one at a time): was the copy or its base changed during the check? Any news? Join files both changed. Write the journal, save the old versions, put the files in place (all or nothing each), run the own check if it is quick (a slow one was proven a moment ago in the copy), then in any case the quick checks of finished tasks, linked ones first, within the budget.
5. Something fails: undo everything. Then run the failing check without the merge: if it fails there too, it is not this task's fault, and the lead is told.
6. All fine: record `task_done`, drop the copy, say what is ready now.

**`spawn`** does this with the worker's command: starts everything that is ready, the longest chain first; passes the brief to standard input; after the model ends it hands in itself; a refusal is given to the next turn as a note; after 6 turns without success the task counts as failed and the lead gets a message. Signals stop all workers and count nothing.

**Without a command**, `task start` prints one short prompt per task for sub-agents, and `bones wait` returns when somebody asks, hands in, or a place gets free.

### 5.5 Joining texts

`merge(base, mine, theirs)`: small files are compared with Python's `SequenceMatcher`; for large ones (more than 250,000 pairs of lines) lines that are unique in both serve as anchors, with a search for the shortest edit between them. What only one side changed is taken from that side. What both changed in the same way counts once. Neighbouring lines of which each side changed others (rows of a table) are joined. **Lines both sides insert at the same place are a conflict**, also when both only append to the end of a file. A conflict stands between `<<<<<<< yours (T1)`, `======= and here the other version` and `>>>>>>> in the project now`. The project decides the line ends. Binary files and files with more than 200,000 lines are not joined.

### 5.6 Messages

| Type | Meaning | Who has to answer before handing in |
|---|---|---|
| `assumption` | I take this for granted | The tasks it concerns: all open ones, with more than 8 open tasks only the linked ones |
| `change` | Something others rely on is different now | The open tasks that depend on the sender; if there are none, all open ones |
| `question` | I cannot decide this alone | The lead |
| `blocked` | I cannot go on | The lead |

`--to` overrides this. The lead has to answer as well when an assumption concerns a finished task or when there are more than 8 open tasks. Messages of the lead go to all open tasks. Unanswered messages to the lead stop `check` and `spawn`.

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

`bones --help` lists all of them, `bones COMMAND --help` the options. For the lead: `init status brief roles ask critic lock amend check verdict diagnose tasks task(start|again|allow) spawn wait reply tell reopen decide note alone pause claims cover finish report gate archive`. For workers: `task done|sync|handover`, `tell inbox reply claims`. For everybody: `run`, `out`.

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
9. No package, no network, no provider needed at runtime. Native Blood 0.0.25+ binary built from `blood/` on Linux, Windows and macOS; the legacy Python oracle needs Python 3.9+.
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
| Neighbouring rows changed by two tasks | A useless conflict every time, in every table and list. (Rows both *append* still are one: part 11) |
| Following `NEXT:` and nothing else | `check` asked for the verdict and `status` sent back to `check`, for ever: with a `judge` in a layer with tasks, after any repair, and with a worker command after each piece of work. Four rounds of critics and 236 tests had not seen it; a newcomer who simply did what he was told ran into it. Two repairs in a row covered only some of the cases, because `status` worked out the next step apart from what `check` had just refused. Repairing single cases does not help here: change `status`, then run `tests/walker.py` |
| Tidying up after a reviewer | New files were moved away, and with them the work a task had merged meanwhile. The repair of a small nuisance had become the worst fault of the version |
| The answers of a benchmark | Lay one folder above the agents; then, after the repair, in the neighbouring folder, because the start of a later issue contains the fixes of the earlier ones |
| A slow check of the own task | Switched off the quick checks of all others at its merge |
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

Current native Blood suite: 454 tests in `blood/*_tests.blood`, run by `blood test`; `blood check` checks the package and CI builds and tests it on Linux (`.github/workflows/test.yml`). Full conformance of the Blood port against the legacy Python oracle has not yet been shown.

Legacy Python oracle (kept until removal, 254 tests in `tests/`, originally run on every push to `main` and every pull request on 3 systems × 2 Python versions): they play agents that lie, skip, crash, collide, or are killed at each step of a merge (one test ends the process at every single point and checks that nothing is lost). A mutation test broke about 94 lines of the legacy gatekeeper one by one: the tests noticed most; what they did not notice and is still open: the line in the message about similar lines (`ft_alike`), files removed during a sync (`sy_removed`), the check whether a lower layer needs a verdict (`ck_lower_need`), the marks of locks during a merge (`lk_mark`, `lk_merging`), and which neighbour check runs again after a failure (`n_part_after_bad`). The names are those of my harness, which is not in the repository; the words in brackets say where to look. The second half of the newest group was never evaluated. **A new mutation run is a good early task**: take a function of the gatekeeper, change one condition, comparison or line, run the tests of its class, put it back; a change no test notices is either dead code or a missing test. Give each process its own copy of the repository.

**What you cannot repeat:** the material behind 8.2 to 8.5 (speed scripts, the five small tasks, the 17,000 lines with planted faults, the older grader) and the mutation harness are not in the repository. These are historical results of the legacy Python oracle, not yet rerun for the Blood port. Take these numbers as the report of the agent before you, not as something proven. What you can repeat: the Blood tests, the legacy walker, the benchmark of part 9.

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
| 2.2, critic and newcomer on this file | 3 blocking (this file and the benchmark kit: answers within reach of the agents), one circle between `check` and `status`, 16 major, among them unequal chances for the two arms |
| 2.2, second critic | 3 blocking (merged work taken away during a review, more of the circle, answers in the neighbouring folder), 8 major in the benchmark kit (outages counted as results, lost runs) |
| 2.2, third critic | 2 blocking (a failed verdict and a second round of the worker both led in a circle), 5 major (messages the lead never saw, a verifier's finding that vanished, blame for a broken neighbour, an old grade kept for a repeated issue). Found with a random walker: 5 of 60 walks never reached the gate. After the repairs: 60 of 60, 15 of 15 with commands, 15 of 15 without reviewers |
| 2.2, fourth critic | 1 blocking (a doubt on a layer without questions for a verifier: a circle, and a way round it), 5 major (findings lost beside a doubt, a worker who never heard the proven cause, `complete` for a lead who did everything alone). The state behind it was rebuilt instead of patched. The walker, with a changed plan, then found one more circle by itself: at the end, when a verdict only had to be confirmed. After the repair: 60 of 60, 15 of 15, 15 of 15 |
| Next round | **has not happened** |

The numbers do not fall steadily: 4, 3, 1, 2, 3, 3, 2, 1 areas or faults that block. Part of it is new code of the last days (the kit), part of it was there from the beginning. Do not assume that the script is finished.

## 9. The missing proof: the benchmark

**Question:** the same model, the same setting, the same issues. Does the full structure solve more than one agent alone?

### 9.1 What is measured

`bench/bench.py` (legacy Python reference oracle, kept until removal; not yet adapted to measure the Blood binary) clones the library `sqlglot` and builds 24 folders, one per real issue: the code just before the real fix, plus `REQUEST.md` with a title and one example. The rest of what the authors tested for this fix is hidden. A check counts only if it fails before the authors' fix and passes after it. No model grades anything.

- **Main number: issues solved** = all hidden checks of the issue pass and no old test broke that worked before.
- Second: hidden checks passed. Third: old tests broken.
- Some issues have only one hidden check. That is why the second number matters too.

### 9.2 Prepare

```bash
pip install duckdb pandas pytz python-dateutil numpy
PY REPO/bench/bench.py make BENCH           # 24 lines "NN ... hidden checks, ... old tests". 2 cores: about an hour
PY REPO/bench/bench.py make-big BENCH       # the same issues as one large request
PY REPO/bench/bench.py selftest BENCH       # must end with SELFTEST PASSED
```

Expected (measured on 26 December 2026, Linux, 2 cores): no issue left out, 93 hidden checks in all, per issue 01 to 24: 2, 1, 1, 2, 9, 4, 1, 2, 2, 2, 26, 7, 4, 1, 1, 5, 6, 1, 4, 5, 2, 2, 2, 1. `make-big` prints `big: 24 issues, 92 hidden checks, 1865 old tests`. `selftest` takes about 40 minutes and ends with untouched 0/24, authors 24/24, large task 0/1 and 1/1, `SELFTEST PASSED`. Old tests that already fail before any change are excluded by themselves (`may_fail`).

- Python 3.10+ here. An interrupted `make` goes on where it stopped.
- `left out: ...` for an issue: the number of issues is smaller on your machine; report it, compare on the same set in both arms.
- `SELFTEST FAILED`: untouched code must solve 0 and the authors' code all of them. Look for a missing package first. **Do not start a comparison before this passes.**
- Memory runs out: `BENCH_JOBS=1`.

### 9.3 Test A: 24 full structures against 24 single agents

Every issue gets **its own agent** in arm 1, and **its own complete structure** (lead, critic, at least one worker, verifier) in arm 2. All with the same model and settings. Arm 3 is the single agent, followed by three fresh agents who check and complete the work: it answers "is it the structure, or just more work?".

```bash
b() { PY REPO/bench/bench.py "$@"; }
b drive BENCH rehearsal --only 01 --skill REPO -- PY REPO/bench/fake_model.py   # no model. Expected: 'gate passed', 'complete': True, 2 turns
b drive BENCH solo1  --at-once 8 -- COMMAND
b drive BENCH again1 --at-once 8 --again 3 -- COMMAND
b drive BENCH full1  --at-once 4 --skill REPO -- COMMAND        # --reviewer "COMMAND with read-only tools" if you have it
#   ... the same with 2 and 3, then:
b grade BENCH solo1                                             # and every other run
b compare BENCH solo1,solo2,solo3 full1,full2,full3
b compare BENCH again1,again2,again3 full1,full2,full3
```

`COMMAND` is the one from step 3, with absolute paths. After the rehearsal try one issue with it: `--only 01` and a name such as `try1`. `drive` writes the prompts of all arms, starts a lead again that ended before the gate passed (up to 10 turns), and stores the output of every turn and `drive.json` in `BENCH/runs/NAME`: seconds, turns, state, events in the log, and `complete` (critic, worker and verifier were really somebody else, as the log shows). If the command itself fails three times in a row (service away, limit reached), the issue is marked as `error`, is not graded, and three such issues stop the run. After that, or after an interruption, give the same command again: what is recorded stays, everything else starts afresh. (`--only` is the exception: it repeats the named issues in any case and forgets their old grade.)

Every agent works in `~/work/RANDOM/project` (or below `BENCH_WORK`), with nothing beside it but, in arm 2, a copy of `SKILL.md`, `references/` and `scripts/`. Finished folders are moved into `BENCH/runs/NAME/NN`. Leave `BENCH_WORK` for this purpose only.

Without a command: `bench.py start BENCH NAME [--skill REPO]` makes the folders and prints one prompt per issue; start one sub-agent for each with exactly this prompt. For arm 3, start three more after it, one after another, with the text `AGAIN` in `bench.py`. For arm 2 it must be able to start sub-agents. If it cannot, you have to play the lead of each structure yourself, and then you must not have seen the hidden checks. Say so in the report.

**Rules, fixed before the start**

1. No prompt names `BENCH`, `REPO` or the origin of the issues. The skill must **not** be installed in the harness of arms 1 and 3 (skill folder, AGENTS file). Look into the transcripts afterwards: did one read `hidden.json`, this repository, the folder of another issue, the network or an installed `sqlglot`? Then that attempt is void: close the way, repeat it with `drive BENCH NAME --only NN ...`, grade it again, and say so in the report.
2. Do not look at hidden checks before all runs of a round are finished.
3. A structure that ends without passing the gate is graded as it stands. It counts. "The process did not finish" is a result about the skill.
4. Report how many structures were `complete` (`grade` says it for every issue). For structures you started by hand the log cannot show who played which role: look into the transcripts and say what you found. An arm 2 that skipped its critic or verifier is not the skill; find out why it did.
5. **Repeat.** One run decides nothing: in 8.5 the same agent passed 30 and 42 checks. At least three runs per arm, all reported, also the bad ones.
6. Do not change the skill between runs of the same round. After a change, a new round with new names, and **both** numbers stay in the report.

**How to read it.** The rule is built into `compare`: per issue, in how many of its runs did each arm solve it; then a sign test over the issues where that differs. Only a clear difference shows: 8 to 1 is significant (p = 0.04), 6 to 2 is not (p = 0.29). Hidden checks and broken old tests stand beside it. If it says "no difference shown", write that. Do not write "slightly better".

### 9.4 Test B: one large request

Test A cannot show whether **cutting** helps: each issue is small. In test B one agent, or one structure, gets all issues at once. This is the case the skill was built for, and the one where a single agent left 14 of 24 open.

```bash
b drive BENCH bigsolo1  --timeout 28800 -- COMMAND
b drive BENCH bigagain1 --timeout 28800 --again 3 -- COMMAND
b drive BENCH bigfull1  --timeout 28800 --skill REPO -- COMMAND
b grade BENCH bigsolo1                                          # prints "big: x/24 issues solved" and which
b compare BENCH bigsolo1,bigsolo2,bigsolo3 bigfull1,bigfull2,bigfull3
```

Names beginning with `big` use the large task. Same rules, same reading: `compare` treats every issue inside the large request as one issue. Old tests that broke cannot be blamed on a single issue here, so they are only counted: a structure that solves more and breaks more has not won.

The numbers in 8.5 come from an older grader (98 checks). Do not compare yours with them; run the single agent again.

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

- **Leave one part out** (arms of their own, only after the main result): structure without critic, without verifier, without cutting. Which part carries the result?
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
- The prompts for critics were always mine, so they looked where I pointed.

## 11. Open points I know of

Most important first. "Idea" is only that.

| # | Point | Idea |
|---|---|---|
| 1 | No proof that the skill helps | Part 9 |
| 2 | No review of the script since the last repairs | Part 10 |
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
| 19 | The release tag for the current version exists only once the user has made the release | Ask him, or name a commit |
| 20 | Two tasks that append to the end of the same file (tests, a changelog, a list of routes) always get a conflict, which costs a round each. In test B this will happen often | Join them if both sides only insert, and let the check prove it; or one test file per task on the card |
| 21 | A plan whose layers contradict each other in `touch` is accepted and fails only at the first check; the repair needs an amend and a new review | Compare `touch`, `writes` and `prepared` across layers before the lock |
| 22 | When one agent plays all roles (`alone`), most of the forms are ceremony | A shorter path for this case |
| 23 | The walker knows one plan only: no inner tasks (`own_lead`), no shared files with conflicts, no `task sync` by a worker with a command, no messages while `spawn` runs in the background | Vary the plan at random too. Every time the plan was changed, something new came to light |
| 24 | The report lists `prepared` files among the changed ones | Name them separately |

## 12. Done means

Check every line yourself, with a command or a file you can show.

- [ ] Step 1 was run on this machine; the output is in `RESULTS.md`.
- [ ] The result of step 3 (what your harness can do) is written down, and every role was started at least once with a real model.
- [ ] One real task went from the request to `GATE PASSED` (step 4), with the list of what got in the way.
- [ ] The unchanged version was measured before you changed anything.
- [ ] Your answers to the ten questions in part 10 were written **before** you worked on part 11.
- [ ] A round of critics after your last change found nothing blocking and nothing major.
- [ ] For every repaired fault there is a test that fails without the repair.
- [ ] All tests pass on your machine, and CI is green if you may push.
- [ ] `bench.py selftest` passed.
- [ ] Test A: three arms, at least three runs per arm, or a statement why fewer and what that means.
- [ ] Test B: the same.
- [ ] Every lost issue is in one of the boxes of 9.5.
- [ ] `README.md`, `SKILL.md`, `references/` and this file say what the code does now, including the honest result of the benchmark.
- [ ] Your report exists (part 13).

If a line cannot be reached, leave it open and say why. An open line is fine; a false tick is not.

## 13. Report

To the user, short, in the language he writes in (so far Polish). Facts first, no praise.

1. **Does it help?** The numbers of tests A and B in one table: solved, checks, old tests broken, for every run. One sentence on what they prove and what they do not.
2. **What you changed**, and the finding that made you change it.
3. **What you found that is not in this file.**
4. **Where you disagree with this file.**
5. **What is not proven**, word for word, and what would prove it.

What is a fact, what is your conclusion and what is unverified has to be visible. Do not mention cost or security unless he has asked.
