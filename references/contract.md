# The contract (v20)

The contract is a JSON object frozen with `bones contract lock --file contract.json`. It is the effect (what must be true) and its proofs; `init` stores it in `.bones/v20/state.json` and computes `effect_hash`/`lock_hash`.

## Fields

| Field | Meaning |
|---|---|
| `goal` | One sentence: what will be true when this is done. Protected (N1/F6). |
| `kind` | `general`, `code` or `research`. Protected. |
| `effect` | The concrete end result protected by F6. Protected. |
| `effect_hash` | Filled by the script from the protected effect fields if absent; used by derivative criteria. |
| `rules` | Extra rules. Protected. |
| `in_scope`, `out_of_scope`, `ignore`, `read_fully`, `allow_self_review`, `max_unverified_share` | Scope/reading/self-review limits. Protected. Every file/path pattern listed in `read_fully` must be fully covered (all lines 1..line_count) by `claims submit`/`cover`; `gate run` re-validates this and blocks `gate_failed` if coverage is missing/incomplete or claim sources are fake. |
| `max_parallel` | Optional positive integer limit for active F8 task copies; default 32. |
| `prepared` | Frozen auxiliary files/interfaces/harnesses: list of strings or objects `{path, hash}`. Existing entries and content are protected; a new auxiliary entry may be added only through a derived criterion/decomposition and cannot replace an existing one. Its hash must match the real file. |
| `questions` | `[{q, status: assumed|answered, answer, blocking}]`. Answered questions are protected; changes need the foundation gate. |
| `criteria` | `[{criterion_id, effect, kind: check|judge, parent_criterion_id?, effect_hash?, equivalently_decomposes?}]`. Existing `criterion_id`/effect/kind are protected. |
| `proofs` | `[{criterion_id, proof_version, kind: check|judge, ...}]`. Existing versions are protected except for `dispute` on `check`. |

There is no `size` / `small` field; full mode is always used.

## Proofs

- **`check`**: `command` is executed by the script in the project root; exit 0 means pass. `control_cases` are inputs/cases for `check` proofs: each item may be an object `{input, expect_exit}` (`expect_exit` 0 good, nonzero bad) or a string; for a `case_command` template containing `{case}`, the script runs each case and checks the expected exit. Optional `assertion_ids` lists known assertion identifiers for failure signatures. `never_fails` is rejected if it would weaken a disputed proof.
- **`judge`**: question/rubric/`watch` for `judge` criteria; the script requires a fresh verifier report (`bones verifier submit`) for the current `scope_hash` with a verdict for the criterion and proof version. It has no executable command/control cases.

Example (v20 shape):

```json
{
  "goal": "add, list and count notes from the command line",
  "kind": "code",
  "effect": "all three commands agree on one notes file",
  "rules": ["keep one line format"],
  "in_scope": ["src/**", "tests/**"],
  "out_of_scope": ["a graphical interface"],
  "ignore": [], "read_fully": [], "allow_self_review": false, "max_unverified_share": 0.2,
  "questions": [{"q": "Which language?", "status": "answered", "answer": "Blood"}],
  "prepared": [{"path": "format.md", "hash": "computed by script"}],
  "criteria": [
    {"criterion_id": "C1", "effect": "add.py appends one note", "kind": "check"},
    {"criterion_id": "C2", "effect": "commands agree on format", "kind": "judge"}
  ],
  "proofs": [
    {"criterion_id": "C1", "proof_version": 1, "kind": "check", "command": "blood run src/add.blood", "control_cases": [{"input": "good", "expect_exit": 0}, {"input": "bad", "expect_exit": 1}]},
    {"criterion_id": "C2", "proof_version": 1, "kind": "judge", "question": "Do all three commands follow format.md?", "watch": ["src/**", "format.md"]}
  ]
}
```

## Amend boundary (N1/F6) and recut

`bones contract amend --file amend.json` accepts `{reason, changes?, new_criterion?, plan_critic?, new_prepared?}`. Allowed without user:

- a derived criterion: `new_criterion` with new `criterion_id`, existing `parent_criterion_id`, `effect_hash` equal to the approved effect, equivalent decomposition (`equivalently_decomposes: true`), plus `plan_critic:{actor_id, lease_id}` from a fresh active unused critic lease (CLI marks the lease used with purpose `amend_plan`); no separate `plan_critic_id` field is required;
- auxiliary `new_prepared` that does not replace an existing prepared path and whose hash matches the real file.

Plan/card/order changes (`plan`, `cards`, `order`, `waves`, `notes`, `tasks`, `why_no_split`) are **rejected by `amend`** with a message to use recut with critic review. Use:

`bones recut --file recut.json` with `{reason, critic:{actor_id, lease_id}, evidence_refs, changes?|plan/cards/order/..., from?/new? or rows:[{from,new}], coupling_report?}`. Requires fresh active unused critic lease (purpose `recut`, marked used) and real `evidence_refs`; from exists with state open and no active lease/copy on from row (closed/replaced and active lease/copy rejected; host confirm/merge/cleanup first), and new is a new row id (new without from justified by mandatory non-empty reason). Old from row becomes `state="replaced"`, `replaced_by=new` (lineage preserved); new row inherits history/counters/swing and records `replaced_from`. Structural recut (>1 row/card/task, `shares`, multiple modules, `structural_risk:true`) requires valid `coupling_report` for current scope (`check_coupling_report_real`), else rejected. `finish_check`/gate ignore replaced rows; contract fields, plan snapshot, `lock_hash`, `scope_hash` and `recuts` updated.

Protected field changes are rejected; use the foundation gate (`bones foundation propose/critic/resolve --token`) for goal/effect/kind/rules/scope/prepared/existing proof/judge changes. A faulty `check` proof is replaced through `bones dispute`, never through `amend`; dispute replay marks matching old criterion+proof_version failure events superseded in history, replays rows without them and records `dispute_replays`, while new proof failures count normally. `k extend` requires active unused `plan_critic` lease (purpose `k_extension`, marked used) for ANY extension containing `new_criteria`, `new_proofs`, `new_tasks` or `recut`; validates existing parent, approved `effect_hash`, `equivalently_decomposes:true`, and real check control cases/judge question+watch; K `recut:{from,new}` requires from exists/open non-replaced and no active lease/copy on from row, and new absent (missing/replaced/active lease or copy from rejected), marks old replaced/replaced_by and new replaced_from with inherited history/counters/swing. K register validates real distinctness evidence_refs and evidence_artifacts hashes. Coverage stores file_hash and stale coverage is rejected until resubmit. Alarm records alarm_seq/created_ms; N5 checkpoint must have alarm_seq >= alarm.alarm_seq. Gate requires fresh host state attestation (stale/invalid/missing rejected; state/audit self-hash+chain are self-consistency, same-account rehash passes load but stale attestation blocks gate; full protection needs OS isolation/permissions/separate user/service, not enforced by CLI).
