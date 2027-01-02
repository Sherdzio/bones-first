# Which model plays which role

The user chooses, before the first task. Any split works: the script knows roles, not vendors.

```
bones roles                                   show the choice
bones roles --set critic NAME                 the lead starts it as a fresh subagent or chat
bones roles --set worker NAME "COMMAND"       it has its own command
bones roles --test                            one short message to every command; only right after choosing new roles
```

A command reads the brief from **standard input**, runs in the project folder without asking questions, and prints its answer. Most command-line agents have such a mode, often called print, exec or headless. For example with Claude Code:

| Role | Command |
|---|---|
| critic, verifier | `claude -p --model opus --tools Read,Grep,Glob` |
| worker | `claude -p --model sonnet --permission-mode acceptEdits --allowedTools Bash,Read,Edit,Write` |

`bones ask critic`, `ask worker`, `ask verifier` and `ask diagnose --say "what I think went wrong"` then do the rest. `diagnose` is played by the critic unless it gets its own entry.

## The file

The choice is kept in `~/.bones-first/roles.json` (or the file named in `BONES_ROLES`). It belongs to the user, not to the project: a project cannot bring its own commands. `context` and `context_quote` hold the limit for one agent and the user's words for it. `skip_topics` holds what every new task leaves out (`bones roles --skip "TOPIC" ...`). Two more fields can be added there by hand:

| Field | Meaning |
|---|---|
| `env` | Extra variables for this command; `null` removes one |
| `env_from` | `{"NAME_THE_PROGRAM_EXPECTS": "NAME_IN_YOUR_SHELL"}` takes the value from your shell. Never write a key into the file |

## Setups

- **One model for everything.** The simplest. A fresh context removes the attachment to one's own work, but not shared blind spots.
- **A strong model thinks, a cheap one writes.** Lead, critic and verifier are the strong model; the worker does the bulk. Contract and criteria then decide the result, so spend your best model there.
- **Critic from another vendor.** Models from one company tend to make the [same mistakes](https://arxiv.org/abs/2506.07962). Another vendor helps, but only partly. A `check` command helps most, whoever wrote the work.

## Good to know

- The worker gets one layer at a time and must be able to write files and run commands. Use a project folder you can restore, for example with git.
- Give critic and verifier read-only tools. New files they leave behind are only named; if they change or delete an existing one, their answer is refused.
- The script writes the name into the log and the report; the model cannot claim to be someone else.
- A model started by `ask` cannot use the commands of the lead, such as `check`, `verdict` or `decide`. It may rehearse with `check --dry`.
