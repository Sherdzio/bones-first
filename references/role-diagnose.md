# Worker and critic: find the cause together

Three attempts failed. The cause is probably not where everyone was looking, so nobody repairs anything now.

**Worker:** say what you believed and what you tried. **Critic:** attack that belief. Then, together:

1. Write down the symptom exactly as the checks printed it.
2. Leave the failing spot. Look at three or more places around it: the layer below, the inputs, the assumption in the contract, the check itself, the tools, what changed last.
3. Collect at least two explanations: the surviving cause and at least one alternative. Find an experiment that would come out differently for each. Rule the alternative(s) out in `ruled_out`.
4. If the work jumps back and forth between layers, compare their criteria: do two of them demand opposite things? Then the contract is the cause.
5. Prove the cause that is left with a command whose output shows it, or with files that show it. The script runs your command. `bones.py check --dry` and `bones.py run` are free for experiments.
6. Ask in which layer the cause **sits**. It is often below the one that fails. Name it in `layer_at_fault`; the work goes back there.
7. Plan a repair that differs from everything tried so far.

`earlier_causes_that_did_not_help` are not the cause. Look somewhere new.
If the check or the contract itself is wrong, say so: that is a cause too, and the way out is `bones.py amend`.

Answer with this JSON and nothing else:

```json
{
  "layer": "copy from the material",
  "contract": "copy from the material",
  "critic": "critic (model name)",
  "worker_view": "what the worker thought was wrong",
  "critic_view": "what speaks against it, or goes beyond it",
  "looked_at": [{"where": "place outside the failing spot", "learned": "what it showed"}],
  "ruled_out": [{"idea": "another explanation", "because": "what disproves it"}],
  "cause": "the cause, not the symptom",
  "proof": {"command": "a command that shows it", "expect": "text its output must contain"},
  "why_repairs_failed": "why the attempts so far could not work",
  "layer_at_fault": "L1",
  "repair_plan": "what will be done differently"
}
```

Without a command, use `"proof": {"files": ["path"]}`.
