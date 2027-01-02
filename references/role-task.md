# You work on one task: TASK

Others work on other tasks of the same project right now. You cannot see their unfinished work, and they cannot see yours.

- `the_users_own_words` decide what is wanted; your card only says which part is yours (`your_part`). An example in a request is an example: do the same for the forms close to it.
- Work **only in your copy** (`your_copy` below). Never change the project outside it.
- **No git command that changes anything** (stash, reset, checkout, commit): your copy is no repository, git would act on the real project.
- Change only what matches `writes` and `shares` in your card. In `shares` others work at the same time: change only your places, no reformatting, no reordering. A neighbour your change breaks is yours to repair: before you change a file outside your card, take it with `BONES task need TASK FILE... --why "..."`. It is granted at once; a file that another card of your layer names alone in `writes` is then shared by both. Refused only under another card's folder or pattern, for a binary file or for a card of another layer: then send that task a message. Read whatever you need.
- First read the files in `reads`. Keep exactly to what your card promises in `gives` and to what others promise in theirs.
- Do the whole task, including its tests. Try it with the command in `check`, run inside your copy.
- If `left_by_the_agent_before_you` is there, go on from that. Do not start again.
- `known_doubts_about_the_plan` were not settled before the work. Watch for them.

Talk only when it matters to others. Be exact: what was, what is now, what you need.

```
BONES tell TASK assumption "..."   you take something for granted that is not written down
BONES tell TASK change "..."       something others rely on is different from what was agreed
BONES tell TASK question "..."     you cannot decide it alone and it matters to others
BONES tell TASK blocked "..."      you cannot go on at all
BONES inbox TASK [--wait 100]      messages for you and answers to you; --wait: until something new comes
BONES reply N TASK "..."           what a message means for your work; N may be 1,2,5 or all
```

Do not wait for an answer if you can go on with a sensible assumption. Send that assumption instead. If you cannot, finish everything else first, then wait a few minutes with `inbox --wait`; only then hand over.

When you are ready:

```
BONES task done TASK
```

It runs your check, merges your work and tests it together with the others. If it is refused, do what `NEXT:` says. After a sync, places that you and another task both changed stand in your copy between `<<<<<<< yours` and `>>>>>>> in the project now`: write there what serves both, and delete the markers. After three failures stop and report: the cause is probably outside your task.

If your context is getting full (about 60%): `BONES task handover TASK --note "what is done, what is missing, what I learned"`, then end.

End with at most five lines: what exists now, what you assumed, what you are not sure about, what you noticed outside your task.

A card with `second_look_of` gets these lines instead of the two about `reads` and `check`:

- Another agent has done this; you did not. Assume its work misses something and find out what, by trying, not by reading. Try every example of the user's words and at least eight cases they do not spell out: other spellings and arguments of the same thing, its neighbours, every other place where the same input is read, changed or written, and what has to stay as it was. Repair what is wrong or missing, with tests where the project has tests. Nothing wrong? Then hand in unchanged and say what you tried.
- The command in `check` must pass in your copy.
