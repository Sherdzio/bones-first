# Role: diagnose / analysis certificate (v20)

After row failure thresholds (3/9 within the active round; forced round analysis; K same engine), produce a certified diagnosis instead of guessing. The script runs the experiment itself.

`bones row analysis --row ROW --certificate cert.json [--timeout SEC]`

Required JSON:

```json
{
  "criterion_id": "C1",
  "proof_fingerprint": "unique-new-fingerprint",
  "repro_command": "command reproducing the symptom (must exit nonzero as declared)",
  "repro_exit": 1,
  "experiment_command": "command showing the changed result (must exit 0)",
  "output_hash": "must equal the script's hash of experiment output",
  "refs": [{"path": "src/file.blood", "line": 12, "symbol": "optional text"}],
  "witness_files": [{"path": "src/file.blood", "hash": "..."}],
  "critic": {"actor_id": "critic#1", "lease_id": "L1"}
}
```

Rules:

- `proof_fingerprint` must be new (not used by any earlier analysis of the row); reusing an old fingerprint is rejected.
- `repro_command` must really run and exit with the declared nonzero `repro_exit`; `experiment_command` must really exit 0 and its actual output hash must equal `output_hash`. A claimed hash that does not match is rejected.
- `refs` must point to real project files/lines/ranges/symbols (no absolute/escaping paths); optional `witness_files` hashes are verified against disk.
- `critic.actor_id` + `critic.lease_id` must be an active, unused critic lease from the registry (not a self-declared `fresh:true` flag). The lease is consumed by an accepted analysis.
- Invalid certificates count as rejected submissions at that analysis position (max 3 per position → user limit) and never pass.
- Analysis #2/#3 require new proof fingerprints/experiments; the same areas are allowed for "deeper" only with new evidence/experiment/precise refs.

If faulty artifact is a check proof itself (wrong/weak test), route is autonomous `bones dispute` (fresh critic lease, frozen superset control_cases, real old/new runs); not contract amend. Dispute replay marks old criterion+proof_version failure events superseded in history, replays rows skipping them (events reset, history kept, dispute_replays recorded) and new proof failures count normally. A judge proof, changed effect, protected field, or inability to prove equivalence goes through foundation gate + signed user decision. Plan/card/order changes use `bones recut --file RECUT.json` with fresh critic lease + real evidence; from must be state open and have no active lease/copy on from row (closed/replaced and active lease/copy rejected; `host confirm/merge/cleanup first`); old from row becomes state=replaced/replaced_by new and new inherits history/counters/swing; structural recut (>1 row/card/task, shares, multiple modules, structural_risk:true) requires valid coupling_report for current scope else rejected; contract amend rejects plan fields and derived criterion requires actor/lease only (no plan_critic_id). Alarm active requires N5 checkpoint for current scope with alarm_seq >= alarm alarm_seq (alarm record stores scope_hash, alarm_seq, created_ms; pre-alarm checkpoint stale, new post-alarm checkpoint required); blocks row pass/merge/gate until valid N5. Claims for read_fully must cover all lines/real sources; coverage stores file_hash and stale coverage fails cover/gate until resubmit; gate re-validates cover_validate and host state attestation (fresh after every state change/rerun; state/audit self-hash+chain are self-consistency, same-account rehash passes load but stale attestation blocks gate; full protection requires OS isolation).
