# bones-first

**Big picture first. Details later. Proof always.**

[![tests](https://github.com/Sherdzio/bones-first/actions/workflows/test.yml/badge.svg)](https://github.com/Sherdzio/bones-first/actions/workflows/test.yml)
[![license: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

AI agents love to polish. They perfect one detail while the whole is still wrong, call it done, and all of that work is thrown away an hour later. Telling them not to do it helps until the conversation gets long.

`bones-first` does not ask. It is an [Agent Skill](https://agentskills.io) with a small gatekeeper script that refuses to move on:

```
$ bones check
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
| Takes a rough request literally | It first writes down what you really want and what an expert would add. Your own words stay in the log, and the critic compares the plan with them |
| One agent for a job that is far too large | The script estimates the size and refuses. The work is cut into tasks, and the ones that do not wait for each other run at the same time |
| Parallel agents overwrite each other | Every pair of tasks is checked for collisions before the start. Each worker has its own copy; a merge that breaks a quick check is undone, slow checks run again with the whole layer |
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
  -> unfinished: the report says what is proven and what is not
```

The gatekeeper runs the proof itself. A guess is refused, and so is a cause that already failed. If the cause sits in a lower layer, the work goes back there.

## Install

Needs Blood 0.0.25+ with its native toolchain (on Windows: LLVM/Clang and Visual Studio Build Tools). No account, no network at runtime.

```bash
git clone https://github.com/Sherdzio/bones-first ~/.claude/skills/bones-first
cd ~/.claude/skills/bones-first/blood
blood build bones_first.main -o bones
```

On Windows build with `-o bones.exe` instead of `-o bones`. Put `blood/` on `PATH` and call `bones` (`bones.exe` on Windows), or call `blood/bones` (`blood/bones.exe` on Windows) directly, then say: *"Use bones-first for this."*

An agent without skill support: copy [adapters/AGENTS.snippet.md](adapters/AGENTS.snippet.md) into its instruction file. A chat without a shell: run `bones brief ROLE` yourself and paste the output into any model.

### Make it stricter (optional)

| Where | File | Effect |
|---|---|---|
| Claude Code | [settings.example.json](adapters/claude-code/settings.example.json) | The agent is sent back to work if it stops too early |
| Claude Code | [agents](adapters/claude-code/agents) | Critic and verifier as subagents. Copy to `~/.claude/agents/` |
| Git | [pre-push](adapters/git/pre-push) | No push while a task is open |
| CI | [github-actions.yml](adapters/ci/github-actions.yml) | Proves everything again on a clean machine. The strongest protection |

## The team

Lead, worker, critic, verifier, and a gate that is not a model. No chain of job titles: [why, and when several workers make sense](references/structure.md).

## Large work: a graph, not an org chart

You write the vision. The lead cuts the work into tasks with a goal, the files they read and change, what they give to others and what they take for granted. The script calculates which ones can run together, the critic looks for hidden links, and then the workers start side by side:

```
  L2: 20 tasks, up to 10 at the same time, in 2 wave(s): T1 T2 T3 ... T10 | U1 U2 U3 ... U10
    longest chain: T1 -> U1 (more agents cannot make it shorter)
```

A task that is still too large gets its own lead and is cut again. Agents exchange short, typed messages (assumption, change, question, blocked), and nobody can hand in before answering those meant for him. [How to cut](references/split.md), [design and reasons](agent.md)

## Your models, your choice

Before the first task the agent asks you who plays which role: which model, from which provider, and how it is started. One model for everything, or a split: a strong one thinks and checks, a cheap one writes; one vendor works, another criticises. The choice is kept and can be changed at any time. [Setups](references/models.md)

## Saves tokens

`bones run COMMAND` keeps the full output in a file and shows the model only the lines that matter; `bones out N --grep WORD` finds the rest. The idea is Cloudflare's [Code Mode](https://blog.cloudflare.com/code-mode-mcp/): search and execute, and keep the middle out of the conversation. In our own test, a command that printed 1.5 MB reached the model as less than 1 KB. Short commands save nothing. [More](references/tokens.md)

## Honest limits

- It enforces the process, not taste. Weak criteria give weak proof. That is why the critic reads them first.
- It cannot see who really wrote a review. It compares names and versions and demands evidence. Someone determined to cheat can. `gate --rerun` in CI is the answer to that.
- It costs time and tokens. Use `--size small` for small things and nothing at all for one-liners.
- Contracts run commands on your computer. Read a contract from someone else before you lock it.
- **That it gives better results than one good agent alone is not shown yet.** On small tasks one agent was as good; larger comparisons were too few or not finished. The clearest effect so far came from the independent critics: they found more than 60 serious faults in this very script while all its tests were green. Numbers, plan and open points: [agent.md](agent.md). Measure it yourself: [bench](bench/bench.py).
- It enforces what can be checked. A check that proves nothing (`test 1 = 1`) still passes the script; spotting it is the job of the critic.

## Files

[SKILL.md](SKILL.md) is what the agent reads. [blood/](blood/) is the native Blood gatekeeper (454 Blood tests; `blood check` and `blood test`). The original Python reference in [scripts/](scripts/), [tests/](tests/) and [bench/](bench/) remains as oracle until removal; it is not yet proven at full conformance with the Blood port. Details: [order](references/order.md), [contract](references/contract.md), [structure](references/structure.md), [models](references/models.md), [tokens](references/tokens.md), [request](references/request.md), [split](references/split.md). [agent.md](agent.md) hands the whole project to another agent: goal, design, tests, open points. [bench/bench.py](bench/bench.py) is the legacy benchmark harness used to compare it with a single agent on 24 real issues.

```bash
cd blood
blood check
blood test
```

MIT license.
