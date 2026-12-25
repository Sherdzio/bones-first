# Which model plays which role

Any split works. The script knows roles, not vendors: a role is a command that reads the brief from standard input and prints its answer.

`~/.bones-first/roles.json` (or the file named in `BONES_ROLES`) belongs to you, not to the project. A project cannot bring its own.

```json
{
  "critic":   {"name": "claude-opus",  "command": "claude -p --model opus --tools Read,Grep,Glob"},
  "verifier": {"name": "claude-opus",  "command": "claude -p --model opus --tools Read,Grep,Glob"},
  "worker":   {"name": "deepseek-v4.1-flash", "command": "cmdc -p --yolo --skip-onboarding -m deepseek/deepseek-v4.1-flash"}
}
```

`cmdc` is [Command Code](https://commandcode.ai/docs/headless) on Windows; elsewhere it is called `cmd`. Without `--yolo` it can only read, which is right for a critic. With it, the model writes files and runs commands without asking.

Then the lead uses `bones.py ask critic`, `ask worker`, `ask verifier` and `ask diagnose --say "what I think went wrong"`. Without this file, `bones.py brief ROLE` prints the prompt for you to pass on.

| Field | Meaning |
|---|---|
| `name` | Appears in the log and the report. The script writes it, the model cannot claim to be someone else |
| `command` | Runs in the project folder |
| `env` | Extra variables; `null` removes one |
| `env_from` | `{"ANTHROPIC_AUTH_TOKEN": "DEEPSEEK_API_KEY"}` takes the value from your shell. Never write a key into the file |

`diagnose` uses the entry `critic` unless it has its own.

## Setups

- **One model for everything.** The simplest. A fresh context removes the attachment to one's own work, but not shared blind spots.
- **A strong model thinks, a cheap one writes.** Lead, critic and verifier are the strong model; the worker does the bulk. This is the example above. Contract and criteria then decide the result, so spend your best model there.
- **Critic from another vendor.** Models from one company tend to make the [same mistakes](https://arxiv.org/abs/2506.07962). Another vendor helps, but only partly. A `check` command helps most, whoever wrote the work.

## Good to know

- The worker gets one layer at a time and may run commands. Use a project folder you can restore, for example with git.
- Give critic and verifier read-only tools. If they change a file, their answer is refused.
- Any command-line agent works: replace the command with that of Codex, OpenCode, Ollama or your own script. Try it alone first: `echo "Say hello" | YOUR COMMAND`.
- A model started by `ask` cannot use the commands of the lead, such as `check`, `verdict` or `decide`. It may rehearse with `check --dry`.
- An answer that is not wanted as JSON (the worker's) is printed short; the rest is in `bones.py out N`.
