---
name: bones-first
description: Keeps an agent honest on any multi-step task - code, research, writing, planning, operations. Sharpens a rough request, puts the big picture before the details, cuts large work into tasks that agents do in parallel without collisions, and lets nothing count as done without proof. A small script enforces it: an independent critic before the work, checks, an independent verifier after it, a proven cause after three failures. Use when a task has several steps or is too large for one agent, when quality matters more than speed, when work must be verified, when an agent skips steps, polishes details too early, goes in circles or says "done" without evidence. Not for one-line answers or trivial edits.
license: MIT
compatibility: Any agent or model that can run shell commands. Needs Python 3.9+, no packages, no network.
metadata:
  version: "2.2.1"
---

# bones-first

You do not decide what comes next. `scripts/bones.py` does. Your loop:

1. Run `python SKILL_FOLDER/scripts/bones.py status`.
2. Do what the line `NEXT:` says. Nothing else.
3. Repeat until `STATE: done` (or `finished, NOT independently reviewed`, if nobody else could look), then report to the user.

Below, `bones.py` stands for that full command. Run it in the project folder. Use `python3` or `py` if `python` is missing.

**Why:** an error in the foundation makes all work above it worthless. Finishing one part while the whole is still wrong is the most expensive mistake there is.

## When to use which size

| Task | Do this |
|---|---|
| A question, a one-line edit, or work you can hold in your head at once and check yourself | do not use this skill |
| One result, at most 3 files, and a mistake costs little | `bones.py init --size small ...` (one layer, no reviewer) |
| Anything else, also one page that matters | `bones.py init --kind general\|code\|research --request "the user's own words, complete"` |

`code` adds a conflict check and a check that must fail. `research` adds sources for every fact (`status` says where; tasks hand in theirs). You need nothing else from the reference files unless `NEXT:` or this page points to them.

## 0. Who plays which role

Before the first task, `init` refuses until the user has chosen. Ask in one message, for **critic**, **worker** and **verifier**:
1. Which model, from which provider?
2. Started how: by you as a fresh subagent, or by a command of its own (another program, another provider)?

You are the lead, whatever model you are. Offer "you start all of them" as the simplest answer. Never choose for the user and never ask for a key. Save the answers with `bones.py roles --set ROLE NAME ["COMMAND"]`, then run `bones.py roles --test`. The choice is kept for later tasks; `init` prints it, so tell the user in one line and change it if they want. How a command must look: [references/models.md](references/models.md).

A role with its own command: `bones.py ask critic|worker|verifier|diagnose` sends the brief and hands in the answer. That takes as long as the model works: if your shell stops long commands, start it in the background. A separate worker does the work; you plan, decide and read its changes.

## 1. Plan: `.bones/contract.json`

The user gives a vision. Understanding it, planning and splitting are **your** job: never tell the user to phrase it better, to use a command or to ask for agents.

**Sharpen first.** Fill in `sharpened`: what the user really wants, what an expert would add, what would prove it. Deeper, not bigger; ideas beyond the request go into `proposals`. Tell the user in two or three sentences what you understood and go on. How: [references/request.md](references/request.md).

**Then the layers.** `init` writes a template with five. Keep the order, replace every TODO and **drop what you do not need**: two or three layers are enough for a one-page result, and every layer costs a round of proof.

| Scale | Layer | Question it answers |
|---|---|---|
| 1 | Frame | What is the outcome, for whom, and which decisions does everything rest on? |
| 2 | Skeleton | Does the whole thing exist from start to end, in rough form? |
| 3 | Parts | Is every main part complete, and do the parts fit? |
| 4 | Details | Are exceptions, special cases and exact values right? |
| 5 | Polish | Wording, appearance, speed, comfort |

One result must be able to meet all criteria at once. Test your order with one question: *if this layer turns out wrong, what above it is thrown away?* Whatever ruins the most comes first. Examples from different fields: [references/order.md](references/order.md).

Every criterion has exactly one kind of proof:
- `check`: a command that ends with exit code 0. Prefer this. Most things can be counted, compared or searched.
- `judge`: a question for the verifier, plus `watch`, the files it depends on.

Words such as "good" or "works properly" are refused. Write what one would see or measure.
Files you write only for the checks (scripts, samples) go into `prepared` and are frozen by the lock; all other work starts after it. A format or a decision that all parts rest on is best written now too, into `prepared`: then the critic sees it.
Put questions for the user into `questions`. `answered` means the user or the material says so; `assumed` means you decided. Ask only when the answer changes the result; otherwise write your assumption. All fields: [references/contract.md](references/contract.md).

**Then cut.** Look for parts that do not wait for each other and give each a card in `tasks` of its layer: goal, needs, reads, writes, gives, assumes, check. The script refuses collisions, waits without a reason and work too large for one agent; the critic looks for hidden links. A list of independent requests starts as one card each. One big file that several tasks change in different places goes into `shares`, it is no reason to queue. Up to 32 run at once; `max_parallel` changes that, but only before the lock. Tasks come in twos or more, and never in the first layer. Decisions the parts share belong in an earlier layer. If nothing can be cut, say why in `why_no_split`. Read [references/split.md](references/split.md) before you write cards.

## 2. Conflicts, critic, lock

- With kind `code` (not on small tasks): look for conflicts with what already exists and write `.bones/conflicts.json`, **before** the critic, because what you find may change the plan. If there is a conflict, tell the user before you build.
- Try each `check` command once. "The file is not there yet" is fine; a command that can never run is not.
- `bones.py brief critic` prints a complete prompt. Give it to a **fresh context**: a subagent, a new chat or another model. Save its JSON reply unchanged, then `bones.py critic FILE`.
- `bones.py lock` freezes the contract. A later change needs `amend --reason` and a new review. Keep the id of a layer that has failed before.

## 3. Work, one layer at a time

- If the layer has tasks: `bones.py tasks` and do what `NEXT:` says. Start all ready workers **at the same time**, each as a fresh subagent with the one-line prompt that is printed. Then `bones.py wait` in a loop and answer their questions at once. Do not do their work and do not read their files before they are merged. No subagents available? Then do the tasks yourself, one after another, with the same commands.
- Do only the current layer. Work on a later one is refused as `out of order`.
- Change only files in `in_scope`. For anything else you notice: `bones.py note "..."`.
- `bones.py check --dry` rehearses for free. `bones.py check` counts as an attempt.
- Every check runs the lower layers again. If your work broke one, it opens again together with everything above it.
- `verdict missing` or `verdict stale` means: `bones.py brief verifier` (add `--layer L2` for a certain layer), fresh context, save the reply unchanged, `bones.py verdict FILE`.
- If later layers work on the same file, set `"recheck": "at_finish"` on the earlier verdicts. Otherwise every edit asks for a new one.

## 4. When it does not work

Do not go to the user after three failures. Go wider:

```
3 attempts -> search 1 -> 3 repairs -> search 2 -> 3 repairs -> search 3 -> 3 repairs -> only now the user
```

The same search starts when finished layers break again three times in total, because then two layers undo each other.

A search means: stop repairing. Worker and critic look **together** at the wider context (`bones.py brief diagnose`; add your own view as the worker below it), rule out other explanations and prove the cause. `bones.py diagnose FILE` runs the proof itself. A guess is refused, and so is a cause that already failed. If the cause sits in a lower layer, the work goes back there.

## 5. Finish and report

`bones.py finish` proves everything once more and writes `.bones/REPORT.md`. Then tell the user, briefly and in their language:
1. the result,
2. the proof for each criterion,
3. everything under **Not proven**, word for word,
4. what you noticed but did not change.

## Rules

- Never edit `log.jsonl`, `baseline.json` or a reviewer's reply. Never write a review or verdict yourself in another name. If you cannot open a fresh context, ask the user to paste the brief into another chat (`bones.py pause --waiting-for "..."`). If he is away as well: `bones.py alone --why "..."`. Then the work goes on, but the gate stays shut until he accepts that nobody else has seen it. Say so first when you report. Only the user may allow you to review yourself: `"allow_self_review": true` in the contract, and the report will say so.
- Never weaken a check to pass it.
- `decide` records the **user's** words. Never use it on your own.
- If the user is wrong about a fact, say so and give the source.
- Facts carry a source, conclusions are marked as conclusions, the rest is marked as unverified. Never invent a source.
- "Read it line by line" means: list the file in `read_fully`, keep `.bones/coverage.json`, prove it with `bones.py cover`.
- "Go deeper" means new sources and a new angle (`round: 2` in the claims), not the same answer in longer form.
- Topics the user never wants to hear about unless he asks: `bones.py roles --skip "TOPIC" ...` puts them into every new task. Do not choose any yourself. A concrete, severe danger still gets one sentence.

## Save tokens

`bones.py run COMMAND` keeps the full output in a file and shows only the telling lines. Search the rest with `bones.py out N --grep WORD`. Do many small steps in one script and print only the result. More: [references/tokens.md](references/tokens.md).

A fresh subagent that can run commands needs no pasted brief: tell it to run `bones.py --root PROJECT brief critic` (or `brief verifier --only L3.1`) and to do what it says.

## Several agents

Use them for **independence** (critic, verifier) and for **tasks** that do not wait for each other. The structure follows from the work, not from job titles. Roles and limits: [references/structure.md](references/structure.md).
