# bones-first

**Big picture first. Details later. Proof always.**

[![tests](https://github.com/Sherdzio/bones-first/actions/workflows/test.yml/badge.svg)](https://github.com/Sherdzio/bones-first/actions/workflows/test.yml)
[![license: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

AI agents love to polish. They perfect one detail while the whole is still wrong, call it done, and all of that work is thrown away an hour later. Telling them not to do it helps until the conversation gets long.

`bones-first` does not ask. It is an [Agent Skill](https://agentskills.io) with a small gatekeeper script that refuses to move on:

```
$ bones.py check
Check of L1 (Frame) and everything below it
  ok   L1.1: the plan names one date and one room (exit code 0)
  FAIL out of order: menu.md belongs to L4, but L1 is not finished
PROBLEM: L1 is not finished
NEXT: fix it and check again (2 attempt(s) left before a wider search; check --dry is free)
```

It works for code, reports, research, planning, operations. It works with **any model and any provider**, because the script calls none: it reads files, runs commands and says no.

## What it enforces

| Habit of agents | What happens here |
|---|---|
| Details before the foundation | Five layers, from the whole to the details. The next one opens only when the one below is proven |
| Later work silently breaks earlier work | Every check runs all lower layers again. A broken layer opens again, with everything above it |
| "Done!" without evidence | Each criterion needs a command that passes, or a verdict by someone else with evidence |
| Tests that cannot fail | `must_fail` checks: a wrong result has to be caught, for the right reason |
| Marking its own homework | An independent critic before the work, an independent verifier after it |
| Quietly moving the goal posts | The contract is locked. Changes are recorded and reviewed again |
| Going in circles | After 3 failures the repairs stop and the search for the cause begins |
| "While I was at it..." | Files outside the scope are refused. Other finds become notes |
| Collisions with what already exists | A conflict check before the first line of code |
| Invented facts | Every claim is sourced, an inference with its basis, or marked unverified |
| "I read the whole file" | A reading log that must cover every line |

## When it gets stuck

```
3 attempts
  -> search 1: worker + critic look wider and PROVE a cause -> 3 repairs
  -> search 2: somewhere new, another cause                 -> 3 repairs
  -> search 3                                               -> 3 repairs
  -> only now: the user decides
```

The script runs the proof itself. A guess is refused, and so is a cause that already failed. If the cause sits in a lower layer, the work goes back there.

## Install

Needs Python 3.9 or newer. No packages, no account, no network.

```bash
# with the skills CLI, for most agents
npx skills add Sherdzio/bones-first

# or by hand, for example for Claude Code
git clone https://github.com/Sherdzio/bones-first ~/.claude/skills/bones-first
```

An agent without skill support: copy [adapters/AGENTS.snippet.md](adapters/AGENTS.snippet.md) into its instruction file. A chat without a shell: run the script yourself and paste the output of `bones.py brief ROLE` into any model.

Then simply say: *"Use bones-first for this."*

### Make it stricter (optional)

| Where | File | Effect |
|---|---|---|
| Claude Code | [settings.example.json](adapters/claude-code/settings.example.json) | The agent is sent back to work if it stops too early |
| Claude Code | [agents](adapters/claude-code/agents) | Critic and verifier as subagents. Copy to `~/.claude/agents/` |
| Git | [pre-push](adapters/git/pre-push) | No push while a task is open |
| CI | [github-actions.yml](adapters/ci/github-actions.yml) | Proves everything again on a clean machine. The strongest protection |

## The team

Lead, worker, critic, verifier, and a gate that is not a model. No chain of job titles: [why, and when several workers make sense](references/structure.md).

## Your models, your choice

Before the first task the agent asks you who plays which role: which model, from which provider, and how it is started. One model for everything, or a split: a strong one thinks and checks, a cheap one writes; one vendor works, another criticises. The choice is kept and can be changed at any time. [Setups](references/models.md)

## Saves tokens

`bones.py run COMMAND` keeps the full output in a file and shows the model only the lines that matter; `bones.py out N --grep WORD` finds the rest. The idea is Cloudflare's [Code Mode](https://blog.cloudflare.com/code-mode-mcp/): search and execute, and keep the middle out of the conversation. In our own test, a command that printed 1.5 MB reached the model as less than 1 KB. Short commands save nothing. [More](references/tokens.md)

## Honest limits

- It enforces the process, not taste. Weak criteria give weak proof. That is why the critic reads them first.
- It cannot see who really wrote a review. It compares names and versions and demands evidence. Someone determined to cheat can. `gate --rerun` in CI is the answer to that.
- It costs time and tokens. Use `--size small` for small things and nothing at all for one-liners.
- Contracts run commands on your computer. Read a contract from someone else before you lock it.
- There is no controlled study that shows better results. What we have is experience. An independent critic tried to cheat the first version and found 23 defects in two rounds. Then Claude Sonnet 5.6 turned messy phone notes into a one-page plan with it, with a fresh critic and verifier each time. They caught a check that found "nut" in "minutes", an unproven claim added while polishing, and a plan that could have gone out with a date in the past. After three failures the search for the cause found two criteria that demanded opposite things. The same trial showed the price: 25 independent answers for one page, because it used all five layers. Reported defects are fixed, almost all with a test. A check that proves nothing (`test 1 = 1`) still passes the script; spotting it is the job of the critic.

## Files

[SKILL.md](SKILL.md) is what the agent reads. [scripts/bones.py](scripts/bones.py) is the gatekeeper. Details: [order](references/order.md), [contract](references/contract.md), [structure](references/structure.md), [models](references/models.md), [tokens](references/tokens.md).

```bash
python -m unittest discover -s tests   # the tests play a dishonest agent and must be refused
```

MIT license.
