# From a rough request to a sharp one

The user writes a vision, often in a hurry. Do this yourself, without being asked and without waiting for an answer. The request stays word for word in the log; the critic compares your plan with it, not with your version.

Fill in `sharpened`. After `init` without `--size` only `understood` is needed; the rest belongs to `--size standard`:

| Field | Question |
|---|---|
| `understood` | In your own words: what does the user want, and which problem does it solve? |
| `professional` | What would a very good expert in this field do here that the request does not mention? At least two things |
| `raw_material` | What would that expert start from: which files, data, sources? Not a summary of them |
| `outside_check` | What, apart from you and the user, would show that the result is right? |
| `proposals` | Ideas that go beyond the request. They are shown in the report and **not** carried out |

Then write `goal`, the layers and the criteria from it.

- **Deeper, not bigger.** An empty list handled in the function that was asked for is deeper. A second function is bigger.
- Drop limits that do not serve the goal, add those that do. Limits the user set stay.
- Something an experiment can settle: try it, do not ask.
- Something only the user can know (taste, direction, a private fact) and that changes the result: `questions`, all at once, at the start.
- Everything else: decide, and write it down as `assumed`.

Then tell the user in two or three sentences what you understood and what you assume, in his language, and **go on working**.

Example. Request: *"make the export faster, it takes forever"*

```json
"sharpened": {
  "understood": "People wait for the monthly CSV export and think it hangs. They need the file in a time they accept, with the same content as today.",
  "professional": ["measure where the time goes before changing anything", "compare the new file with the old one byte by byte"],
  "raw_material": ["src/export.py", "the largest real month in data/", "a profile of one run"],
  "outside_check": "the old and the new export of the largest month are identical, and the time is measured by the same command",
  "proposals": ["a progress bar", "exports at night"]
}
```

The four questions come from the skill [`sharpen`](https://github.com/cursor/plugins/blob/main/pstack/skills/sharpen/SKILL.md) in pstack.
