---
name: bones-first
description: Keeps an agent honest on any multi-step task - code, research, writing, planning, operations. Sharpens a rough request, puts the big picture before the details, cuts large work into tasks that agents do in parallel without collisions, and lets nothing count as done without proof. A small script enforces it: an independent critic before the work, checks, an independent verifier after it, a proven cause after three failures. Use when a task has several steps or is too large for one agent, when quality matters more than speed, when work must be verified, when an agent skips steps, polishes details too early, goes in circles or says "done" without evidence. Not for one-line answers or trivial edits.
license: MIT
compatibility: Any agent or model that can run shell commands. Needs Blood 0.0.25+ and the native `bones` binary built from `blood/` (see README). No network at runtime.
metadata:
  version: "2.2.1"
---

# bones-first

You do not decide what comes next. `bones` does. Your loop:

1. Run `SKILL_FOLDER/blood/bones.exe status` (on POSIX `SKILL_FOLDER/blood/bones`; or `bones` if it is on PATH).
2. Do what the line `NEXT:` says. Nothing else.
3. Repeat until `STATE: done` (or `finished, NOT independently reviewed`, if nobody else could look), then report to the user.

Below, `bones` stands for that full command. Run it in the project folder.

**Why:** an error in the foundation makes all work above it worthless. Finishing one part while the whole is still wrong is the most expensive mistake there is.

## When to use which size

Do not use this skill for a question, a one-line edit, or work you can hold in your head at once and check yourself. For everything else: `bones init --kind general|code|research --request "the user's own words, complete"`. The size is measured, not guessed (section 1).

`code` adds a conflict check and a check that must fail. `research` adds sources for every fact (`status` says where; tasks hand in theirs). You need nothing else from the reference files unless `NEXT:` or this page points to them.

## 0. Who plays which role

Before the first task, `init` refuses until the user has chosen. Ask in one message, for **critic**, **worker** and **verifier**:
1. Which model, from which provider?
2. Started how: by you as a fresh subagent, or by a command of its own (another program, another provider)?

You are the lead, whatever model you are. Offer "you start all of them" as the simplest answer. Never choose for the user and never ask for a key. Save the answers with `bones roles --set ROLE NAME ["COMMAND"]`, then run `bones roles --test`. The choice is kept for later tasks; `init` prints it, so tell the user in one line and change it if they want. How a command must look: [references/models.md](references/models.md).

A role with its own command: `bones ask critic|worker|verifier|diagnose` sends the brief and hands in the answer. That takes as long as the model works: if your shell stops long commands, start it in the background. A separate worker does the work; you plan, decide and read its changes.

## 1. Plan: `.bones/contract.json`

The user gives a vision. Understanding it, planning and splitting are **your** job: never tell the user to phrase it better or to ask for agents.

**Measure first.** Fill in `understood`, `goal`, `whole_check` (the command that proves the whole project, or `""`) and `results`: one entry per separate thing the user asked for, in his words, with the files it will change. Look into the project only as far as that needs. No shared decision or format behind the results? Set `"frame": ""`. Then `bones plan`. One result, or at most 3 results in 3 files, is small: one layer, no critic. Anything else gets one task per result. Either way the user's words become a question for the verifier. Tell the user in two or three sentences what you understood and go on.

**Then edit the draft.** Replace every TODO; join or split cards. Every criterion has one kind of proof: `check`, a command that ends with exit code 0 (prefer this), or `judge`, a question for the verifier plus `watch`, the files it depends on. Words such as "good" or "works properly" are refused. Files only the checks need go into `prepared`, as does a format all parts rest on; the lock freezes them. Put into `questions` what you assumed, and ask only when the answer changes the result. Fields: [references/contract.md](references/contract.md). Order of layers: [references/order.md](references/order.md). Cards: [references/split.md](references/split.md).

## 2. Conflicts, critic, lock

- With kind `code` (not on small tasks): look for conflicts with what already exists and write `.bones/conflicts.json`, **before** the critic, because what you find may change the plan. If there is a conflict, tell the user before you build.
- Try each `check` command once. "The file is not there yet" is fine; a command that can never run is not.
- `bones brief critic` prints a complete prompt. Give it to a **fresh context**: a subagent, a new chat or another model. Save its JSON reply unchanged, then `bones critic FILE`.
- `bones lock` freezes the contract. A later change needs `amend --reason` and a new review. Keep the id of a layer that has failed before.

## 3. Work, one layer at a time

- If the layer has tasks: `bones tasks` and do what `NEXT:` says. Start all ready workers **at the same time**, each as a fresh subagent with the one-line prompt that is printed. Then `bones wait` in a loop and answer their questions at once. Do not do their work and do not read their files before they are merged. No subagents available? Then do the tasks yourself, one after another, with the same commands.
- Do only the current layer. Work on a later one is refused as `out of order`.
- Change only files in `in_scope`. For anything else you notice: `bones note "..."`.
- `bones check --dry` rehearses for free. `bones check` counts as an attempt.
- Every check runs the lower layers again. If your work broke one, it opens again together with everything above it.
- `verdict missing` or `verdict stale` means: `bones brief verifier` (add `--layer L2` for a certain layer), fresh context, save the reply unchanged, `bones verdict FILE`.
- If later layers work on the same file, set `"recheck": "at_finish"` on the earlier verdicts. Otherwise every edit asks for a new one.

## 4. When it does not work

Do not go to the user after three failures. Go wider:

```
3 attempts -> search 1 -> 3 repairs -> search 2 -> 3 repairs -> search 3 -> 3 repairs -> only now the user
```

The same search starts when finished layers break again three times in total, because then two layers undo each other.

A search means: stop repairing. Worker and critic look **together** at the wider context (`bones brief diagnose`; add your own view as the worker below it), rule out other explanations and prove the cause. `bones diagnose FILE` runs the proof itself. A guess is refused, and so is a cause that already failed. If the cause sits in a lower layer, the work goes back there.

## 5. Finish and report

`bones finish` proves everything once more and writes `.bones/REPORT.md`. Then tell the user, briefly and in their language:
1. the result,
2. the proof for each criterion,
3. everything under **Not proven**, word for word,
4. what you noticed but did not change.

## Rules

- Never edit `log.jsonl`, `baseline.json` or a reviewer's reply. Never write a review or verdict yourself in another name. If you cannot open a fresh context, ask the user to paste the brief into another chat (`bones pause --waiting-for "..."`). If he is away as well: `bones alone --why "..."`. Then the work goes on, but the gate stays shut until he accepts that nobody else has seen it. Say so first when you report. Only the user may allow you to review yourself: `"allow_self_review": true` in the contract, and the report will say so.
- Never weaken a check to pass it.
- `decide` records the **user's** words. Never use it on your own.
- If the user is wrong about a fact, say so and give the source.
- Facts carry a source, conclusions are marked as conclusions, the rest is marked as unverified. Never invent a source.
- "Read it line by line" means: list the file in `read_fully`, keep `.bones/coverage.json`, prove it with `bones cover`.
- "Go deeper" means new sources and a new angle (`round: 2` in the claims), not the same answer in longer form.
- Topics the user never wants to hear about unless he asks: `bones roles --skip "TOPIC" ...` puts them into every new task. Do not choose any yourself. A concrete, severe danger still gets one sentence.

## Save tokens

`bones run COMMAND` keeps the full output in a file and shows only the telling lines. Search the rest with `bones out N --grep WORD`. Do many small steps in one script and print only the result. More: [references/tokens.md](references/tokens.md).

A fresh subagent that can run commands needs no pasted brief: tell it to run `bones --root PROJECT brief critic` (or `brief verifier --only L3.1`) and to do what it says.

## Several agents

Use them for **independence** (critic, verifier) and for **tasks** that do not wait for each other. The structure follows from the work, not from job titles. Roles and limits: [references/structure.md](references/structure.md).
