# Role: verifier and N6 review (v20)

## Verifier (`verifier` slot)

Fresh verifier (`agent start --role verifier --actor ... --file manifest.json`) receives only goal, contract, criteria/proofs and current artifacts/reports. A `judge` criterion needs a verdict for the criterion and exact `proof_version` on the current `scope_hash`:

```json
{
  "scope_hash": "<current real scope_hash>",
  "verdicts": [
    {"criterion_id": "C2", "proof_version": 1, "pass": true,
     "evidence_refs": [{"path": "report.md", "line": 10}], "known_gap": "optional if fail"}
  ]
}
```

Submit with `bones verifier submit --file verifier.json --actor verifier#1 --lease Lv`. Script validates real refs, schema, current scope and active unused verifier lease matching role/actor, marks it used (valid_report=true); evaluators always have assignment_id (explicit or stable AUTO-<actor>). In unreviewed mode lease must be created via `bones alone-review --lease Lw --role verifier --file manifest.json` (same session/actor as active worker, read_only=true, alone_review=true, unreviewed=true, frozen review_snapshot root+copies(all active task_copies, each base_manifest+manifest)+expected_final_manifest+contract_hash/plan_hash, files_hash=digest(review_snapshot), parent_lease=Lw) and report must declare unreviewed:true/alone:true; submits recompute current root manifest and manifests of all snapshot copies + contract/plan and require match with lease snapshot/hash, parent lease state active (not closing/revoke_pending/suspended/closed) and run not paused, saving review_snapshot/files_hash/parent_active_at_submit/submitted_ms; parent closed/revoked/finish-without-token or file/any snapshot copy edited after alone-review creation rejects; read_only lease only report submissions (n6:/verifier:/coupling:), active read_only blocks copy/merge; active copies block finish/gate (`task copy not merged`) and merged copies need cleanup (`task copy not cleaned`; cleanup_temp marks cleaned=true only for full copy path or parent dir on `/` boundary, not partial subdir; cleanup path checks use `/` boundary so T10/T1 never collide); normal verifier leases rejected in unreviewed, alone lease rejected in reviewed; gate derives expected_final_manifest from report.review_snapshot (not mutable copy dirs), requires stored expected == computed, current root/contract/plan match and every snapshot copy merged/cleaned, checks read_only/alone mode (parent may close after submit), file or copy change after submit fails gate, wrong-mode verdicts ignored; alone reports with valid snapshot rebind from old scope to final all-copy merged tree (bound_scope_hash/accepted_scope_hash recorded), normal reports need current scope. Host-confirmed close of verifier lease with assignment and no valid report creates one idempotent auto eval_no_delivery using signed host token cause, 3 -> eval_limit; valid report or charged lease skips.

## N6 final review (`review` slot)

Fresh reviewer sees the final merged tree and reports:

```json
{
  "scope_hash": "<current scope_hash>",
  "verdict": "pass|fail",
  "findings": [{"claim": "...", "evidence_refs": [{"path": "src/a.blood", "line": 1}]}],
  "evidence_refs": [{"path": "src/a.blood", "line": 1}],
  "known_gaps": ["optional known accepted gaps confirmed for judge exceptions"]
}
```

Submit with `bones review submit --kind n6 --file n6.json --actor review#1 --lease Lr`. Negative verdict needs concrete findings; N6 always required for current scope including unreviewed. Negative N6 with new concrete error opens work normally; re-reporting accepted known gap without new error does not open. In unreviewed mode reviewer lease must be via `bones alone-review --lease Lw --role review --file manifest.json` (same session/actor as active worker, new lease_id, read_only=true, alone_review=true, unreviewed=true, frozen review_snapshot root+copies(all active task_copies, each base_manifest+manifest)+expected_final_manifest+contract_hash/plan_hash, files_hash=digest(review_snapshot), parent_lease=Lw) and report must include unreviewed:true/alone:true; submits recompute current root manifest and manifests of all snapshot copies + contract/plan and require match with lease snapshot/hash + parent lease state active and run not paused (saved review_snapshot/files_hash/parent_active_at_submit/submitted_ms persists cleanup), edit after creation (repo or any snapshot copy) or parent close/revoke/finish-without-token/pause rejects; read_only lease only report submissions and active read_only blocks copy/merge; active copies block finish/gate (`task copy not merged`) and merged copies need cleanup (`task copy not cleaned`; cleanup_temp marks cleaned=true only for full copy path or parent dir on `/` boundary, not partial subdir; cleanup path checks use `/` boundary so T10/T1 never collide); normal leases rejected unreviewed, alone rejected reviewed; gate derives expected_final_manifest from report.review_snapshot (not mutable copy dirs), requires stored expected == computed, current root/contract/plan match + every snapshot copy merged/cleaned, checks read_only/alone mode (parent may close after submit); file or copy change after submit fails gate; missing/wrong-mode N6 keeps gate_failed; alone reports with valid snapshot rebind from old scope to final all-copy merged tree (bound_scope_hash/accepted_scope_hash recorded), normal reports need current scope. unreviewed requires active worker lease; result never PASS and needs signed gate accept-unreviewed token (exit 3/4 NOT PASS).

All report references pass the hard script gate; false references cause strike + `eval_no_delivery` on that evaluator assignment (3 → `eval_limit`), never row/writer charge. Bad schema/missing fields are invalid reports (`eval_no_delivery`); valid but substantively rejected reports only consume the submission/position limit.
