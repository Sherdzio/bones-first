# bones-first

**Big picture first. Details later. Proof always.**

[![tests](https://github.com/Sherdzio/bones-first/actions/workflows/test.yml/badge.svg)](https://github.com/Sherdzio/bones-first/actions/workflows/test.yml)
[![license: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

A skill for AI agents. It is a written way of working ([SKILL.md](SKILL.md)) and a small program, `bones`, that enforces it. The agent asks `bones` what comes next. The program calls no model of its own accord: it keeps the plan, runs the checks, starts only the commands you chose, and refuses steps that skip the proof.

## When it helps

- You ask for several things at once, or one large thing with parts that can be built side by side.
- The work must be checked by someone other than the one who did it.
- Your agent tends to polish details before the whole works, go in circles, or say "done" without evidence.

## When not

- A question, a one-line change, or anything you can check at a glance.
- When speed or few tokens matter most. Even a small job gets a worker, a second look and a verifier.

## Install

You build the program with [Blood](https://github.com/anomalyco/blood). CI uses version 0.0.30.

```bash
curl -fsSLO https://github.com/anomalyco/blood/raw/HEAD/tools/install/install.sh
sh install.sh --version 0.0.30
export PATH="$HOME/.blood/bin:$PATH"

git clone https://github.com/Sherdzio/bones-first ~/.claude/skills/bones-first
cd ~/.claude/skills/bones-first/blood
blood build bones_first.main -o bones
```

On Windows, install Blood with its PowerShell installer, have LLVM/Clang and the Visual Studio Build Tools, and build with `-o bones.exe`.

Where the folder goes:

- **Claude Code:** `~/.claude/skills/bones-first`, as above.
- **Another agent with skills:** the folder it reads skills from, often `~/.agents/skills/bones-first`.
- **An agent without skills:** copy [adapters/AGENTS.snippet.md](adapters/AGENTS.snippet.md) into its instruction file.
- **A chat without a shell:** run `bones brief ROLE` yourself and paste the text into the model.

## First use

1. **Choose who plays which role.** Tell your agent: *"Use bones-first for this."* The first time, it asks which model is critic, worker and verifier, and whether it starts them itself or through a command of their own. "You start all of them" is the simplest answer. The choice is kept. [Setups](references/models.md)
2. **Give the task**, in your own words. Rough is fine.
3. **Start.** The agent says what it understood and goes on. After that nobody is asked anything. You get a report.

## How it works

1. **Measure:** the agent lists what you asked for and the files each thing will change.
2. **Cut:** a small job stays in one layer; a larger one becomes tasks of one to four results each, in layers.
3. **Critic:** a fresh agent attacks a larger plan, at most twice; only blocking findings send it back.
4. **Lock:** the goal and what counts as proof are frozen.
5. **Work:** tasks that do not wait for each other run in parallel, each in its own copy of the project.
6. **Merge:** finished work comes back one task at a time and is checked with the rest.
7. **Second look:** another agent assumes something is missing, tries to find it, and repairs it.
8. **Verify:** a verifier tries each result against your own words; a failure goes back to its task.
9. **Stuck:** after three failed attempts at a task it is given up; a failing layer gets a search for a proven cause.
10. **End:** what cannot be proven ends as `unfinished`, with the reason, instead of a false success.

## Measured so far

In 19 recorded runs of version 2.2 planning and plan reviews took 75% of the time and the work of the sub-agents 8%; 2.3 was built to change that.

Whether the structure beats one good agent has not been shown yet.

## Honest limits

- It enforces a process, not taste or judgement. A weak check gives weak proof.
- It cannot see who really wrote a review. It compares names and asks for evidence; someone set on cheating can.
- Several agents cost more tokens than one.
- A plan runs commands on your computer. Read a plan you did not write before you lock it.
- CI builds and tests on Linux only.

## Make it stricter (optional)

| For | File | Effect |
|---|---|---|
| Claude Code | [settings.example.json](adapters/claude-code/settings.example.json) | The agent is sent back if it stops too early |
| Claude Code | [agents](adapters/claude-code/agents) | Critic and verifier as subagents; copy to `~/.claude/agents/` |
| Git | [pre-push](adapters/git/pre-push) | No push while a task is open |
| CI | [github-actions.yml](adapters/ci/github-actions.yml) | Proves a committed task again on a clean machine |

## More

- Details of the method: [contract](references/contract.md), [order](references/order.md), [cutting into tasks](references/split.md), [roles](references/structure.md), [sharpening a request](references/request.md), [saving tokens](references/tokens.md).
- Working on this repository: [agent.md](agent.md).
- Changes: [CHANGELOG.md](CHANGELOG.md).

MIT license.
