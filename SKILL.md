---
name: bones-first
description: "Keeps an agent honest on any multi-step task - code, research, writing, planning, operations. Sharpens a rough request, puts the big picture before the details, cuts large work into tasks that agents do in parallel without collisions, and lets nothing count as done without proof. A small script enforces it: an independent critic before the work, checks, an independent verifier after it, a proven cause after three failures. Use when a task has several steps or is too large for one agent, when quality matters more than speed, when work must be verified, when an agent skips steps, polishes details too early, goes in circles or says 'done' without evidence. Not for one-line answers or trivial edits."
license: MIT
compatibility: Any agent or model that can run shell commands. Needs Blood 0.0.25+ and the native `bones` binary built from `blood/` (see README). No network at runtime.
metadata:
  version: "2.3.0"
---

# bones-first

You do not decide what comes next. `bones` does. Your loop:

1. Run `SKILL_FOLDER/blood/bones.exe status` (on POSIX `SKILL_FOLDER/blood/bones`; or `bones` if it is on PATH).
2. Do what the line `NEXT:` says, nothing else.
3. Repeat until `STATE: done` or `STATE: unfinished`, then report to the user. After the lock, never ask him and never wait for him.

Below, `bones` stands for that full command. Run it in the project folder.

**Why:** an error in the foundation ruins all work above it.

## When to use which size

Not for a question, a one-line edit, or work you can hold in your head and check yourself. Else: `bones init --kind general|code|research --request "the user's own words, complete"`. The size is measured, not guessed (section 1).

`code` adds a conflict check and a check that must fail. `research` adds sources for every fact (`status` says where; tasks hand in theirs). Read a reference file only when `NEXT:` or this page points to it.

## 0. Who plays which role

Before the first task, `init` refuses until the user has chosen. Ask in one message, for **critic**, **worker** and **verifier**:
1. Which model, from which provider?
2. Started how: by you as a fresh subagent, or by a command of its own (another program, another provider)?

You are the lead, whatever model you are. Offer "you start all of them" as the simplest answer. Never choose for him and never ask for a key. Save with `bones roles --set ROLE NAME ["COMMAND"]`; right after the user chose new roles, and only then, run `bones roles --test`. The choice is kept for later tasks; `init` prints it, so tell the user in one line and change it if they want. How a command must look: [references/models.md](references/models.md).

A role with its own command: `bones ask critic|worker|verifier|diagnose` sends the brief and hands in the answer. It takes as long as the model works: start it in the background if your shell stops long commands. A separate worker does the work; you plan, decide and read its changes.

## 1. Plan: `.bones/contract.json`

Understanding the request, planning and splitting are **your** job: never tell the user to phrase it better or to ask for agents.

**Measure first.** Fill in `understood`, `goal`, `whole_check` (the command that proves the whole project, or `""`) and `results`, with the files each changes: several requests -> one result each, in his words; one large thing -> its big parts; tests and docs belong to the result they serve. Look into the project only as far as that needs. No shared decision or format behind the results? Set `"frame": ""`. Then `bones plan`. At most 3 results in 8 files, cheap to read, are small: one layer with a card and its second look, no critic. Anything else gets both per result; long lists put up to 4 results on a card. Either way the user's words become a question for the verifier. Tell the user in two or three sentences what you understood and go on.

**Then edit the draft.** Replace every TODO; join or split cards. A `check` that takes long gets a narrower command. Every criterion has one kind of proof: `check`, a command that ends with exit code 0 (prefer this), or `judge`, a question for the verifier plus `watch`, the files it depends on. Words such as "good" or "works properly" are refused. Files only the checks need go into `prepared`, as does a format all parts rest on; the lock freezes them. Put into `questions` what you assumed: nobody answers after the start. Fields: [references/contract.md](references/contract.md). Order of layers: [references/order.md](references/order.md). Cards: [references/split.md](references/split.md).

## 2. Conflicts, critic, lock

- Kind `code`, unless small or `"frame": ""`: look for conflicts with what already exists and write `.bones/conflicts.json`, **before** the critic, because what you find may change the plan.
- Try each `check` command once. "The file is not there yet" is fine; a command that can never run is not.
- `bones brief critic` prints a complete prompt. Give it to a **fresh context**: a subagent, a new chat or another model. Save its JSON reply unchanged, then `bones critic FILE`.
- Only `blocking` findings send the plan back; after two reviews you lock anyway. Smaller findings: take in what helps, then lock, without another review.
- `bones lock` freezes the contract. Later changes: `amend --reason`. The goal and the words of criteria stay; a broken `check` may be repaired. Changing only the cut needs no review.

## 3. Work, one layer at a time

- If the layer has tasks: `bones tasks` and do what `NEXT:` says. Start all ready workers **at the same time**, each as a fresh subagent with the one-line prompt that is printed. Then `bones wait` in a loop and answer their questions at once. Do not do their work and do not read their files before they are merged. No subagents available? Then do the tasks yourself with the same commands; a second look needs another agent, else `bones alone`.
- Do only the current layer. Work on a later one is refused as `out of order`.
- Change only files in `in_scope`. For anything else you notice: `bones note "..."`.
- `bones check --dry` rehearses for free; `bones check` counts as an attempt.
- Every check runs the lower layers again. A broken one opens again with everything above it.
- `verdict missing` or `verdict stale` means: `bones brief verifier` (add `--layer L2` for a certain layer), fresh context, save the reply unchanged, `bones verdict FILE`.
- If later layers work on the same file, set `"recheck": "at_finish"` on the earlier verdicts. Otherwise every edit asks for a new one.

## 4. When it does not work

```
3 attempts -> search 1 -> 3 repairs -> search 2 -> 3 repairs -> search 3 -> 3 repairs -> unfinished
```

Finished layers that break again three times start a search too. A search means: stop repairing, look **together** with the critic at the wider context (`bones brief diagnose`) and prove the cause; `bones diagnose FILE` runs the proof; three refused answers use a search up. A request the verifier fails goes back to its card by itself. A task that fails three times is given up, the others go on. `unfinished` is an honest end: `bones finish`, report, never call it done.

## 5. Finish and report

`bones finish` writes `.bones/REPORT.md`. Then tell the user, briefly and in their language:
1. the result,
2. the proof for each criterion,
3. everything under **Not proven**, word for word,
4. what you noticed but did not change.

## Rules

- Never edit `log.jsonl`, `baseline.json` or a reviewer's reply. Never write a review or verdict in another name. No fresh context to be had: `bones alone --why "..."`; the work goes on and ends unfinished. Only the user may allow you to review yourself: `"allow_self_review": true`.
- Never weaken a check to pass it.
- `decide` records a later message of the **user**, never your own.
- If the user is wrong about a fact, say so and give the source.
- Facts carry a source; conclusions are marked as conclusions, the rest is marked as unverified. Never invent a source.
- "Read it line by line" means: list the file in `read_fully`, keep `.bones/coverage.json`, prove it with `bones cover`.
- "Go deeper" means new sources and a new angle (`round: 2` in the claims), not the same answer in longer form.
- Topics the user never wants to hear about unless he asks: `bones roles --skip "TOPIC" ...` puts them into every new task. Do not choose any yourself. A concrete, severe danger still gets one sentence.

## Save tokens

`bones run COMMAND` shows only the telling lines; search the rest with `bones out N --grep WORD`. Do many small steps in one script. More: [references/tokens.md](references/tokens.md).

A fresh subagent that can run commands needs no pasted brief: tell it to run `bones --root PROJECT brief critic` (or `brief verifier --only L3.1`) and to do what it says.

## Several agents

Use them for **independence** (critic, verifier) and for **tasks** that do not wait for each other. Roles and limits: [references/structure.md](references/structure.md).
