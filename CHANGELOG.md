# Changelog

## 2.3.0

- One call runs a command once: cards and criteria with the same command and expectation share the result while no file changes. Put files a check generates into `ignore`, or every run counts as a change.
- A worker takes a file its change breaks by itself (`bones task need`), also one that another task names alone in `writes`, which both then share; the report lists these files.
- The program is now written in Blood and built into one binary. Python is no longer needed.
- It measures a task before it cuts it. A small job gets one layer and no critic; a larger one gets a task for each thing you asked for.
- Every task gets a second look by another agent that assumes something is missing and tries to find it.
- Your own words are part of the proof: the verifier tries each result the way you asked for it, and a failure goes back to its own task.
- The critic reviews a plan at most twice. Only blocking findings send it back; doubts still open are passed on and listed.
- Once the work has started nobody is asked anything. What cannot be proven ends as `unfinished`, never as a success.
- The goal cannot be quietly changed after the plan is locked.

## Earlier versions

- 2.2.1: a plan that the critic kept rejecting now stops after nine reviews.
- 2.2.0: `status` no longer sends the agent in circles; topics the user wants left out; a complete example.
- 2.1.0: many workers at once: shared files, quicker merges, sources for facts, protection of each other's work.
- 2.0.0: sharpens a rough request and cuts large work into parallel tasks.
- 1.2.0: asks which model plays which role before the first task.
- 1.1.0: a model can be chosen per role.
- 1.0.0: big picture first, details later, proof always.
