---
name: bones-first
description: Keeps an agent honest on any multi-step task - code, research, writing, planning, operations. v20 engine: one Blood binary `bones`, full mode always, explicit roles including delegator/coupling/review, locked contract with protected fields, interactive pinned-key signed decisions, real proof/test execution, 12-event repair loop with certified analysis and direction controllers, task copies/merge, N5 alarm checkpoints, claims/cover, recut, coupling cases K, registry leases with real launcher attempts/host-confirmed close, alone_review reviewer leases, and release gate with honest status codes.
license: MIT
compatibility: Any agent/model that can run shell commands. Needs Blood 0.0.25+ and the native `bones` binary built from `blood/` entry `bones_first.v20.main`. No network at runtime.
metadata:
  version: "20.0.0"
---

# bones-first v20

`bones` is one script/one CLI and one binary. It never relies on a model's word: exit codes, real commands, files, hashes, registry leases and signed decisions decide what happens. Full mode is always on; `--size`/`--size small` does not exist and the script chooses the number of rows/agents.

Build/install (package entry `bones_first.v20.main`; `bones_first.main` delegates to the same CLI):

```bash
cd blood
blood build bones_first.v20.main -o bones      # on Windows: -o bones.exe
```

Detailed command reference and state/audit format: [references/v20-structure-blood.md](references/v20-structure-blood.md). Contract: [references/contract.md](references/contract.md). Splitting: [references/split.md](references/split.md). Roles: [references/models.md](references/models.md) and role prompts: [worker](references/role-worker.md), [critic](references/role-critic.md), [diagnose](references/role-diagnose.md), [task](references/role-task.md), [verifier](references/role-verifier.md). Ordering/sources: [order](references/order.md), [request](references/request.md), [structure](references/structure.md), [tokens](references/tokens.md).

Work in the project folder. `.bones/v20/state.json` is durable state and `.bones/v20/audit.jsonl` is an append-only hash-chained audit; every load verifies both, and every mutation commits atomically with rollback. Never hand-edit state, audit, verdicts, proofs or tests to force a pass.

## 1. Roles, keys and start

User configures roles once in `roles.json`; every required slot must be present: `lead` (current conversation, only user interface), `delegator` (operational delegation and leases), `worker` (writers), `critic` (critics: plan/diagnosis/direction/necessity/impact/distinctness/N5), `coupling` (coupling & consistency controller), `verifier` (judge criteria), `review` (final N6). Optional: `diagnose`. A role entry may carry `command` for `agent launch` and an object `reserve:{command,model}` used after 3 primary failures (state `reserve_used` per role).

**Keys: interactive TTY only, before `init`; seed only in environment; trust anchor outside repo.** `user keygen` and `host keygen` require a real interactive terminal (`std.sys.Tty.prompt_no_echo`, typed `CONFIRM <kind> keygen`), refuse to overwrite an existing public key or an existing role key in trust, write **only** `.bones/v20/user.pub`/`host.pub`, register/update `~/.bones-first/trust.json` (`user_pub_hex`, `host_pub_hex`), and return `seed_hex` once in JSON. Copy that seed only into `BONES_USER_SEED` / `BONES_HOST_SEED` in your separate trusted terminal — never save it in the repo/home and never export it in the agent session. Trust anchor is outside the repo: protect it with OS permissions; the agent must not edit it. Run keygen before initializing; pipes exit 2:

```bash
# separate trusted interactive user/host terminal, before init:
bones user keygen      # prompts CONFIRM user keygen; writes .bones/v20/user.pub, prints seed_hex once -> set BONES_USER_SEED in this terminal only
bones host keygen      # prompts CONFIRM host keygen; writes .bones/v20/host.pub, prints seed_hex once -> set BONES_HOST_SEED in this terminal only
```

`init` reads `~/.bones-first/trust.json` (temp HOME/USERPROFILE in tests), requires existing valid `.bones/v20/user.pub` and `.bones/v20/host.pub` equal to trust keys, and pins trust `user_pub_hex`/`host_pub_hex` in state. Own keys without matching trust exit 2. `load_verified_state` additionally requires state pinned keys == trust (missing/changed/different trust yields `__error`); all decisions verify with pinned/trust keys. Replacing `.pub` files after init does not make attacker-signed tokens valid; foreign state/audit whose pinned keys differ from trust is rejected. Threat model: state_hash and audit chain are self-consistency checks, not authenticity against a same-OS-account process; a process that can write repo/home/trust can rewrite state fields and recompute state_hash + audit chain with the same pinned keys, which load accepts (documented limitation). `gate run` requires a fresh host attestation signed by the trust host key over current `{state_hash,audit_hash,scope_hash,tree_hash}`, so stale/invalid attestation blocks gate; full protection against same-account malicious rewriting/rewind requires OS isolation/permissions/separate user or service, which the CLI does not enforce. No seed file is written to disk/home/repo and there is no `BONES_TTY` bypass.

Lead sharpens the request, writes contract/plan, and initializes (with optional prompt manifests):

```bash
bones init --roles roles.json --contract contract.json
bones prompt-check --role critic --file manifest.json
```

Prompt manifest: `version`, `actor_id`, `sources`, `checklist`, full `text` (or `prompt_file`, ≥300 chars) with identity/role, goal, context/sources, accuracy/analytic rules, truth + NO PASS, unexpected dependencies, format, `provider_modes`, prohibitions; `coupling` also names `structural_components`, `requires_work`, `scope_hash`. Freshness/neutrality is enforced by registry leases/actors, not JSON flags.

User/host signing commands also require a real interactive TTY and confirmation (`CONFIRM <topic> <decision>` / `CONFIRM host_close confirmed`), read the seed from `BONES_USER_SEED`/`BONES_HOST_SEED` (32-byte hex), and check that its public key equals the one pinned at init; missing/invalid env or mismatch exits 2 without writing a token:

```bash
# in the trusted interactive terminal, with BONES_USER_SEED/BONES_HOST_SEED set only there:
bones decision basis --kind <foundation|row_retry|row_accept|retry_assignment|pause|retry_gate|unreviewed|host_close> ...
bones user sign --topic T --decision D --basis H --quote "user's own words" --nonce N [--out FILE]
bones host sign-close --lease L --quote "host confirmed closed" --nonce N [--cause work|unknown|infra] [--evidence-file PATH] [--out FILE]
bones host attest [--out FILE]   # TTY CONFIRM state attest + BONES_HOST_SEED; default .bones/v20/state.attest.json
```

Every gated command takes `--token FILE`; missing/wrong-basis/tampered/reused tokens are rejected (exit 2). `host_close` tokens sign `cause` (`work|unknown|infra`, CLI default `unknown`) plus `evidence_path`/`evidence_hash`; non-host_close tokens require empty cause/evidence fields. `--cause infra` requires project-relative existing `--evidence-file PATH` (hash signed), otherwise fallback treats close as work. `host attest` signs `state_attest` over `{state_hash,audit_hash,scope_hash,tree_hash}` for current refreshed tree; `gate run` requires a valid attestation verified with trust host key for the current basis (missing/stale/foreign signature -> `gate_failed` blocker); `gate --rerun` requires fresh attestation after the first gate commit changes state/audit. `decision basis` itself needs no TTY.

## 2. Contract, N1 and recut

Contract fields: `goal`, `kind` (general|code|research), `effect`, `rules`, `in_scope`, `out_of_scope`, `ignore`, `read_fully`, `allow_self_review`, `max_unverified_share`, `max_parallel`, `prepared`, `questions`, `criteria` (`criterion_id`, `effect`, `kind`), `proofs` (`criterion_id`, `proof_version`, `kind: check|judge`; check has executable `command`, `control_cases`, `case_command` with `{case}`, `assertion_ids`; judge has question/rubric/watch). `init --contract` locks immediately; explicit lock:

```bash
bones contract lock --file contract.json
```

Protected fields (`goal`, `effect`, `criterion_id`, `kind`, `rules`, scopes, answered questions, existing `prepared`, existing proofs) change only through the foundation gate. `contract amend` only allows an auxiliary non-replacing `prepared` and a derived equivalent criterion (`parent_criterion_id`, approved `effect_hash`, `equivalently_decomposes:true`, fresh active unused `plan_critic` lease). **Plan/cards/order/waves/notes/tasks changes are rejected by `contract amend`; use `recut` with a fresh critic lease:**

```bash
bones recut --file RECUT.json
```

`RECUT.json` needs `reason`, `critic:{actor_id,lease_id}` (active unused critic lease), real `evidence_refs`, optional `changes` / top-level plan/card/order/waves/notes/tasks/why_no_split updates, and `from`/`new` (or `rows:[{from,new}]`; `new` without `from` is justified by mandatory reason). `from` must exist and have `state=="open"` (`closed`/`accepted_unproven`/`replaced` rejected), and no active lease or active task copy on the from row is allowed (`active lease/copy on from row blocks recut; host confirm/merge/cleanup first`). Old `from` row becomes `state="replaced"`, `replaced_by=new` (lineage preserved); new row inherits history/counters/swing and records `replaced_from`. `finish_check`/gate ignore replaced rows and do not require their closure. Structural recut changing >1 row/card/task or containing `shares`, multiple modules, or `structural_risk:true` requires a valid `coupling_report` (current scope, real coverage/refs via `check_coupling_report_real`) in the document; missing/invalid rejected. Contract `lock_hash`, plan snapshot, `scope_hash` and `recuts` record are updated; lease marked used.

Foundation gate for changing the fixed goal/effect/rules/proofs/judge: gate A (`foundation propose`) validates real files/lines/hashes/commands/coupling report and creates an inactive pending proposal; fresh necessity critic (`foundation critic`) revalidates gate B against current tree/scope (`necessary:false` returns to work); only signed user token resolves (`foundation resolve --token ...`). Tree change expires proposal. Approve sets `post_foundation` and requires fresh coupling then impact critic submission; affected rows reopen preserving swing/history.

Faulty `check` proof is repaired autonomously by `dispute --file DISPUTE.json`: fresh critic lease, frozen `control_cases` superset (good and bad), script really runs old and new proofs on all cases, rejects weaker proof, marks old `superseded_bad_proof`, bumps proof_version. `row_check_real` failures record `criterion_id`/`proof_version` in event detail; after contract swap `dispute_apply_real` marks matching old failure events `superseded=true` in history, replays rows skipping superseded events (events/counters reset, history kept), appends `dispute_replays` with counts; new failures on new proof version count normally. `judge` goes through foundation.

## 3. Rows, loop, certificates, repair, task copies

Rows are `PREP`, `T1..Tn`, `INTEGRACJA`, `K1..Kn`. Each has 12 failure events (`work_failure`/`no_delivery`), max 3 accepted analyses, 2 controllers, swing/history.

```bash
bones row add --id T1 --kind T
bones row check --row T1 --criterion C1 --timeout 30   # runs real proof command
bones row pass --row T1 --criterion C1 --timeout 30    # pass only on exit 0
```

Thresholds 3 → analysis #1; 6 → controller #1 + analysis #2; 9 → controller #2 + analysis #3; 12 → `events_12` and user retry/accept/stop. Analysis certificate (`row analysis --row R --certificate cert.json`): `criterion_id`, new unique `proof_fingerprint`, `repro_command` exiting declared nonzero, `experiment_command` exiting 0, matching `output_hash`, real refs, fresh unused critic lease. Controller certificate (`row controller --certificate`): `direction`, gaps/areas/questions/excluded_alternatives, report_coverage/fingerprint, real refs, fresh critic lease. Pass resets active round, keeps swing; third return opens forced round (analysis + repairs 1..3 → `forced_fail`). `row retry`/`row accept` need signed tokens; accept = `accepted_unproven` (never PASS) with complete `accepted_exception` signature. `no_delivery --infra` has `writer:null`, no strike/swing, still counts; work/unknown charges writer. `row reclassify` replays history.

**F8 parallel task copies** (`max_parallel` from contract, default 32; one active copy per row):

```bash
bones task copy --row T1 --lease L --dest .bones/work/T1/W1   # copies project tree (no .bones/reports); lease.copy=dest
bones task merge --row T1 --copy .bones/work/T1/W1            # requires copy active and no active lease on copy
```

Copy records `task_copies[dest] = {row, writer, lease_id, base_hash, base_manifest, status, created_ms, cleaned?}`. `task copy` requires row state `open` (closed/replaced rejected) and matching active worker lease. Active unmerged copies (`status=="active"`) block `finish_check`/`gate_run_real` with `task copy not merged: PATH`; merged copies without cleanup (`status=="merged"` and no `cleaned=true`) block with `task copy not cleaned: PATH`. `task merge` sets `status="merged"`; cleanup canonicalizes paths (replace `\` with `/`, split on `/`, skip empty and `.` segments, reject any `..` segment and absolute/drive/empty paths, join with single `/`; `.bones/work/T1/./W1` and `.bones/work//T1/W1` canonicalize to `.bones/work/T1/W1`) and uses canonical paths for all comparisons and for removal (`root + canonical`); `cleanup_temp` removing a registered merged copy sets `cleaned=true` preserving `status="merged"` (or `status="cleaned"` with `merged:true`) only when the canonical removed path equals the full copy path or is a parent directory on `/` boundary (`copy_path` starts with `removed+"/"`); partial copy subdir (e.g. `.bones/work/T1/W1/src`) does not mark the copy cleaned, parent `.bones/work/T1` marks T1/W1,T1/W2 but not T10/W1. Cleanup blocking uses normalized full path or `/` boundary (`a==b || starts_with(a,b+"/") || starts_with(b,a+"/")`), so unrelated prefixes like T1/T10 never match; active lease/copy nested inside or containing the cleaned path blocks. Gate requires merge AND cleanup of every registered copy. Merge detects every modified/new/deleted path conflict against base manifest before any write; conflict returns `conflicts` and leaves root untouched: if target row is not open it is reopened with `reopen`/`merge_conflict` replay (`row_reopened:true`, `state_changed:true`, CLI commits state exit 2), while an already-open row keeps events/analyses/controllers/history (`merge_conflict_warning:true`, `row_reopened:false`, `state_changed:false`, no state rewrite); otherwise applies writes/deletes, runs contract `neighbor_checks`, sets `status="merged"`, `merged_hash` and refreshes `scope_hash`. Backup/rollback collects `rollback_problems`; `restored:true` only when every touched file was restored, otherwise `restored:false` with `rollback_problems`. CLI `task merge` force-commits only when `state_changed` or `row_reopened` is true; copy-not-found/active-lease/backup errors exit 2 without changing state_hash.

## 4. Claims/cover, coupling, K cases, N5 alarm

**Claims/read_fully**:

```bash
bones claims submit --file CLAIMS.json [--row T1]
bones cover [--file REPORT.json]
```

`CLAIMS.json`: `files:[{path, lines:[{from,to}]} or {path, lines_read:[...]}]`, `claims:[{text, source|ref|evidence_refs}]`. Paths/lines/sources are validated real; every `read_fully` contract target must be covered for ALL lines 1..line_count, otherwise submit/cover fails (nonzero exit). Coverage entries store `file_hash` (content hash); `read_fully_coverage_problems` compares current file hash and rejects missing/changed with `"stale coverage for PATH: file changed since read; resubmit"`; ranges accumulate only for same hash and resubmitting new hash replaces stale entry. **`gate run` also enforces this:** stale coverage, missing/partial coverage or fake claim source blocks with `gate_failed` (`read_fully_status:"invalid"`).

**Coupling/K** canonical report (`scope_hash`, `covered_scopes`, `dependencies`, `findings`, `options_within_goal`, `goal_change_required`, `impact_forecast`, `recommended_option`, `open_questions`, real `evidence_refs`). Core = `interfaces ∪ dependency_edges ∪ criteria` non-empty; `case_key` from core only.

```bash
bones coupling validate --file report.json
bones k register --id K1 --finding finding.json --from REF --distinctness distinct.json
bones k extend --id K1 --finding finding.json --requires-work true --report report.json --writer W1
```

`k register` always requires a fresh active unused critic lease in distinctness (`actor_id`, non-empty `lease_id`; always marked used) and real validation of `distinctness.evidence_refs` (`refs_problems`) plus `evidence_artifacts`/`evidence_hashes` hashes (`check_hash_artifacts`) with project `root`; fake file/line/hash rejected. `k extend` requires active unused `plan_critic:{actor_id,lease_id}` (purpose `k_extension`, marked used) for ANY extension containing `new_criteria`, `new_proofs`, `new_tasks`, or `recut`; validates report/scope/diff/work signals, new criteria ids/parent/effect/equivalence, new proof criterion/version/no duplicates and real check control cases good+bad (judge question/watch). K extension `recut:{from,new}` validates from exists with `state=="open"` and no active lease/copy on from row (closed/replaced rejected), new does not exist, marks old row `state=replaced`/`replaced_by=new`, copies history/counters/swing to new and records `replaced_from`. Evidence-only `requires_work=false` attaches finding/evidence/aliases with no reopen/swing/forced_fail; work extensions follow K state table. `contract amend` derived criterion requires actor/lease only (no separate `plan_critic_id`).

**N5 checkpoint and coupling alarm**:

```bash
bones alarm --reason TEXT --file EVIDENCE.json
bones n5 checkpoint --file REPORT.json --actor A --lease L
```

Alarm evidence JSON has real `evidence_refs`; sets `coupling_alarm=true` and `alarm_required=true`, records alarm with `scope_hash` at alarm time, incremented `alarm_seq` and `created_ms`. `n5 checkpoint` requires active unused critic lease (`n5`), current `scope_hash`, real `evidence_refs`, non-empty findings (claim/text) and checklist; stores in `n5_checkpoints` with current `alarm_seq` and `created_ms`, marks lease used. While alarm is active, `row check`/`row pass` closure for an open row, `task merge` and `gate run` require a valid N5 checkpoint for current scope with checkpoint `alarm_seq >= alarm.alarm_seq`; a checkpoint made before the alarm stays stale (without it row pass stays blocked, merge fails, gate adds `n5_status:"missing"`); a checkpoint made after the alarm unblocks.

## 5. Agents, leases, launcher, pause, assignment, auto events

```bash
bones agent start --role review --actor review#1 --file manifest.json [--assignment A1] [--now 10]
bones agent heartbeat --lease L1 --now 20
bones agent sweep --now 5000 --ttl 1000
bones agent finish --lease L1                  # initiate only
bones agent confirm --lease L1 --token .bones/v20/decisions/hc1.json
bones agent revoke --lease L1
bones agent shutdown-all                       # initiates all; host confirmations required
bones agent launch --lease L1 [--timeout SEC] [--delay-ms MS]   # real role.command launcher
```

`agent start` for a worker requires non-empty `row_id`/`row` in manifest or CLI `--row R`, validates the row exists and has `state=="open"` (closed/replaced rejected); lease stores `row_id`. Evaluators (`critic/coupling/verifier/review/diagnose/dispute_critic`) always receive `assignment_id`: explicit `--assignment AID`/manifest is validated (exists, actor matches, active); missing uses stable `AUTO-<actor>` in state.assignments, preserving counters/status when it exists and rejecting non-active `eval_limit`/`delegation_limit` (retry_assignment/reconfigure required), creating it only when missing. `assignment add` is immutable for existing ids (no overwrite/reset) and rejects a new id for an actor with a limited assignment (`actor has eval_limit|delegation_limit; use retry_assignment token or reconfigure`). `false_reference` with explicit evaluator assignment requires it to exist and match actor (else ok:false, no strike/counter); empty resolves active lease assignment, last lease assignment, active/last assignment, or creates `AUTO-<actor>` without bypassing counters. `agent start` and `agent launch` reject runs with `pause.paused=true` or `provider.unavailable=true`. Manifest `close_cause`/`infra_evidence` are ignored for automatic close decisions; signed host close token is authoritative.

`agent launch` reads `roles[role].command`, runs it via `run_command_result` with manifest prompt stdin; timeout is `--timeout` or min positive of lease `turn_timeout_ms`/`operation_timeout_ms` (ms to seconds ceil, min 1; default 30 s), up to 3 attempts with delay (`--delay-ms` default 30000). Attempts logged in `launch_attempts` with `via:"primary"/"reserve"`, `attempt, order, exit, timed_out, output_hash, at_ms`. Exit 0 sets `launch_state="started"`, `session_started=true`, `launch_output_hash` (not valid_report). After 3 primary failures, if role `reserve.command` exists and `reserve_used[role]` is not true, up to 3 reserve attempts run; `reserve_used[role]=true` is recorded in state whenever reserve is attempted regardless of outcome (so later launches never call reserve again); success sets `session_started=true`; missing/failed reserve returns `ok:false`, `launcher_failure:true` and pauses `launcher_failure_local`. After 3 primary failures CLI exits 2 and force-commits state/pause; missing role command -> `unsupported`, pause `unsupported_launcher`, state committed, exit 2/ok:false.
State `provider:{unavailable,terminal,health_attempts,last_health_ms}`: `provider down --reason TEXT` marks unavailable and pauses `provider_unavailable`; new agent starts and launches refuse unavailable or paused. `provider health --healthy true|false [--now MS]`: first false sets unavailable=true and pause `provider_unavailable` (suspending active leases/active_unclosed), third false sets persistent `terminal=true`; true sets unavailable=false/reset attempts and auto-resumes only a nonterminal provider pause/history when registry empty/unclosed-free, while terminal pause stays paused (unavailable=false) waiting for user; `pause resume --action resume_provider --token` requires provider.unavailable=false and clears `terminal=false`, paused=false, unavailable=false after active_unclosed; `pause resume --action reconfigure --token` also clears `provider.unavailable=false`, `provider.terminal=false`, `provider.health_attempts=0` and bumps generation/phase so start/launch/gate are not blocked by provider flags.

Leases persist until signed host confirmation (`host_close` token: TTY, pinned/trust host key, signed cause/evidence); `shutdown-all`/`revoke`/`stop`/`finish` never clear `active_unclosed`. On host-confirmed close: evaluator lease with assignment_id and no valid report gets one idempotent automatic `eval_no_delivery` using signed token `cause` (3 -> `eval_limit`; `eval_no_delivery_charged`); worker lease with row_id and not delivered/charged gets one automatic `no_delivery` using signed token cause. Infra (`writer:null`, no writer charge/swing) is honored only when signed `cause=="infra"` AND `evidence_path` is project-relative existing file whose content hash equals signed `evidence_hash`; missing/fake evidence falls back to work charging writer. Manifest/lease close_cause/infra_evidence never decide. `row_check_real` pass marks matching worker lease `delivered=true`; `false_reference`/assignment_event mark charged to prevent double count.

Pause freezes leases (`suspended`/`active_unclosed`), keeps counters; `pause resume --action A --token` and `pause stop --token` need user tokens (interactive TTY). Strike 3 blocks actor; false reference by evaluator = strike + assignment eval_no_delivery; by writer = strike + row work_failure.

## 6. Alone/unreviewed, release gate

If no fresh context can review, unreviewed is a technical fallback, never PASS:

```bash
bones unreviewed --mode alone --lease Lw    # requires active worker lease Lw; stores source lease/session
bones alone-review --lease Lw --role review|coupling|verifier|critic --file manifest-actor-W.json [--now MS]
```

`alone-review` requires active worker lease + unreviewed mode + matching manifest actor; creates new lease same session/actor, new lease_id, `read_only=true`, `unreviewed=true`, `alone_review=true`, frozen `review_snapshot:{root_manifest, copies:[{path,manifest,base_manifest}], expected_final_manifest, contract_hash, plan_hash}` with `files_hash=digest(review_snapshot)` (root manifest without `.bones`/reports/verdicts; copies includes every active `task_copies` at start plus parent lease `copy` if unregistered with base_manifest=root_manifest; each copy manifest from copy dir; expected_final_manifest overlays changes/new/deletions vs base_manifest; conflicting different edits to same path between copies reject alone-review; contract_hash=`contract_scope_fingerprint`; plan_hash=`digest(plan)`), `parent_lease=Lw`. Submits recompute current root manifest and manifests of all snapshot copies and require match with lease snapshot/hash, parent lease `state=="active"` (not closing/revoke_pending/suspended/closed) and run not paused, save `review_snapshot` (incl. copies/expected_final_manifest)+`files_hash` in state record (survives merge/cleanup); edits to repo or any snapshot copy after start reject submit. Read_only/alone_review lease may only be used for report submissions (`n6:`, `verifier:`, `coupling:`), rejected for analysis/controller/dispute/impact/recut/K/N5/etc; active read_only blocks task copy/merge. Gate does NOT read mutable copy dirs: from report `review_snapshot` it computes expected_final_manifest, requires stored expected == computed, current root manifest == expected, snapshot `contract_hash`/`plan_hash` match current `contract_scope_fingerprint`/`digest(plan)`, and every snapshot copy `task_copies[path]` merged AND cleaned (`cleaned=true` or cleaned+merged; cleanup_temp sets it); snapshot with no copies requires expected_final_manifest == root_manifest == current root. Only `alone_review=true` report qualifies for this rebind despite old `scope_hash`; normal fresh reports require exact current scope. N6/coupling/verifier gate lookup accepts exact scope or the alone snapshot rebind (same helper `report_scope_matches_gate`/`alone_report_matches_final_scope`); gate result/state.gate records `bound_scope_hash` (old report scope) and `accepted_scope_hash` (current final scope). Root/any-copy edits after submit, skipping merge or cleanup of any snapshot copy fail gate; valid all-copy merge+cleanup passes; parent may already be closed after submit.

In unreviewed mode, `coupling submit`, `verifier submit`, `review submit --kind n6` require an `alone_review`+`read_only`+`unreviewed` lease, matching files_hash, active parent at submit, and report flag `unreviewed:true` or `alone:true`; normal leases rejected; reviewed mode rejects alone leases/reports. N6 is always required for current scope; same mode rule applies to coupling and verifier judge verdicts. Missing required reports keep gate `gate_failed`.

Release gate expects closed/accepted rows (replaced ignored), confirmed empty registry, resolved foundation, no open K, valid fresh host state attestation, N6 per mode, paired N5 checkpoint if alarm active, coupling when required, read_fully coverage current, and runs real final tests:

```bash
bones verifier submit --file verifier.json --actor verifier#1 --lease Lv
bones review submit --kind n6 --file n6.json --actor review#1 --lease Lr
bones finish --timeout 30
bones gate run --timeout 30
bones gate run --rerun --timeout 30
```

Statuses/exit: `finished` 0 PASS; `finished_with_user_exceptions` 2; `finished_unreviewed` 3; `finished_unreviewed_with_user_exceptions` 4; `gate_failed` 1. `gate run --rerun` requires stored snapshot, compares scope_hash/tree_hash/results_hash only, and requires a fresh host attestation after the first gate commit changed state/audit. Snapshot saved also on `gate_failed`. Unreviewed acceptance pending blocks report until signed `topic=unreviewed` token for `decision basis --kind unreviewed`:

```bash
bones decision basis --kind unreviewed
# trusted interactive terminal: user sign --topic unreviewed --decision accept|reject --basis ... --quote ... --nonce ...
bones gate accept-unreviewed --token .bones/v20/decisions/u.json
bones gate reject-unreviewed --token .bones/v20/decisions/r.json
bones gate run --rerun --timeout 30
```

`cleanup --file paths.json` only removes `.bones/work/...` paths after hashing evidence and with no active lease or active task copy; canonicalization collapses `.`/`//` aliases (`T1/./W1`, `//T1/W1` → `T1/W1`), rejects `..`/absolute/drive/empty, uses canonical paths for all comparisons and `root + canonical` removal; matches use full canonical path or `/` boundary (T10 never blocks T1 and vice versa), active lease/copy blocks when copy is nested inside or contains cleaned path; merged task copies get `cleaned=true` only when their full path or a parent directory is removed (not partial subdir). Never touches user files, `.bones` logs/evidence/reports.

## Honest limits

- The binary is a structure/state gatekeeper with a real single-session provider launcher (`agent launch`: role primary command, up to 3 attempts, delay, timeout kill-tree, reserve command after 3 primary failures, reserve_used always set after reserve attempt, failure pause, unsupported pause; start/launch reject paused/unavailable) plus an explicit provider health state machine (`provider down`/`provider health`: first false sets unavailable+pause, third false sets terminal=true; true auto-resumes only nonterminal empty-registry pause; terminal needs user resume_provider token with unavailable=false). It is not a long-lived multi-process supervisor/daemon. Host close confirmations and gate state attestations are cryptographic tokens; `~/.bones-first/trust.json` is outside repo and must be protected by OS permissions.
- User/host keygen/sign require TTY and are meant for a separate trusted terminal; keygen writes pub and trust anchor `~/.bones-first/trust.json`, seed only in env `BONES_USER_SEED`/`BONES_HOST_SEED`; init pins trust keys in state; state/audit load requires pinned keys == trust; later `.pub` replacement cannot validate tokens. State/audit hash+chain are self-consistency checks: same-OS-account rewrite of state fields + recomputed state_hash/audit with same pinned keys passes load (documented limitation); fresh host attestation at gate rejects stale/invalid basis, but full protection from same-account malicious rewriting/rewind requires OS isolation/permissions/separate user or service; the binary does not enforce that.
- `judge` criteria require fresh verifier reports; coupling/N6/impact/foundation/N5 reports are validated structurally by real refs/hashes/commands and active registry leases, not by a built-in AI judge.
- Alone mode still validates N6/coupling/verifier via same-session read-only `alone_review` leases with files_hash/parent-active enforcement; it never skips required reviews and can never be PASS. `row check`/`row pass` cannot close a row while an active alarm lacks valid N5 for current scope.
- Legacy Python was removed after critic acceptance; the skill and CI use only the Blood binary.
