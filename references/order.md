# The order: big picture first

One question decides the order: **if this turns out wrong, what else is thrown away?** Whatever ruins the most comes first. Difficulty, fun and visibility do not matter.

| Task | 1 Frame | 2 Skeleton | 3 Parts | 4 Details | 5 Polish |
|---|---|---|---|---|---|
| New feature in a program | inputs, outputs, where state lives | one simple case runs from start to end | every required case | bad input, limits, failures | messages, docs, speed |
| Report or article | who reads it, what they must decide | sections with one sentence each | each section makes its point | numbers, sources, exceptions | wording, layout |
| Research question | what exactly is asked, what would answer it | list of sources, first rough answer | findings per sub-question | counter-evidence, weak spots | short answer on top |
| Data analysis | decision, metric, which rows count | raw data to a rough result | all segments | outliers, gaps, rounding | charts, labels |
| Event or trip | purpose, people, date, limits | rough schedule for all days | bookings per day | transfers, allergies, plan B | gifts, playlists |
| Moving a system | what must never stop, how to go back | one unimportant case moved and moved back | all cases | permissions, time zones, leftovers | clean-up, handbook |
| Course or training | what people can do afterwards | all lessons in one line each | lesson contents | exercises, solutions | slides, examples |

## Signs that the order is wrong

- You are improving something that may be deleted tomorrow.
- A late layer contains a decision ("choose the format", "agree on the audience"). Decisions belong in layer 1.
- Layer 2 is one finished part instead of the whole in rough form.
- Nobody could say after layer 1 whether the direction is right.

## How the script enforces it

- Layers need scales that go from 1 to 5 and start with 1.
- `touch` tells which files belong to a layer. Touching the files of a later layer is refused.
- Every check runs all lower layers again.
- A lower layer that breaks opens again, together with everything above it.

If all layers work on the same file, `touch` cannot tell them apart. Then give the early layers a `check` that measures the result, so later work cannot damage it unnoticed.
