# F52 V1 failure diagnosis and independent safety handoff

F52 execution_status=INCOMPLETE_V1_FAILED; engineering_status=FAILED; supplemental_analysis_status=SEALED_NOT_RUN; promotion_status=NOT_AUTHORIZED. The failed full V1 was not rerun and no frozen execution source was modified. F46-F51 original failure states remain unchanged. Original CAL640 and DEV6400 are retained read-only; no new scientific games, updates, seeds, checkpoint selection or effects release occurred. H remains recommended and F21 remains default.

## Actual V1 outcome

The one V1 started about02:54 on2026-10-22 Beijing. Full pytest collected1660;1020 passed and1 failed in1389.58s.3063 evidence records show1021 successful setups,1020 successful calls,1 failed call and1021 successful teardowns.639 tests were not executed. The remaining11 complete-qualification commands were NOT_STARTED. Earlier development lint/type/frontend/instrument passes are not substituted for those missing formal checks. No full V1 PASS receipt exists.

Failure: tests/training/test_stage_f21_training.py::test_f21_parent_waits_for_ready_and_dispatches_each_task_once, line556, expected four recorded READY workers, actual two. The full gate passed the earlier F20 source-identity/wave and cross-process recovery cases, plus the new provenance and all-target real-spawn checks. This supports those individual repairs but does not make the full engineering gate pass.

## Preserved event diagnosis

The actual lifecycle journal has four SPAWN, two READY, eight DISPATCH, eight COMMITTED, four RETIRED and one controller interval. All eight unique task files exist with the expected content; each task/lease was dispatched and committed once. Every dispatch followed that worker's READY. Worker0 completed seven tasks and worker1 one. All four spawned workers have startup registrations bound to the same official raw-source manifest.

The scheduler exits when all eight commits satisfy done(). The fixture opens its gate immediately; it has no barrier requiring all four workers' READY messages before the short queue may drain. Thus early-ready workers can complete all tasks before later workers are recorded READY. The final four-READY assertion assumes a startup ordering that the fixture does not arrange. These preserved records and source support a scheduling-sensitive test-contract problem; no rerun or OS latency ablation was performed, so the exact OS scheduling cause and any bootstrap/import-latency contribution remain unconfirmed. This is not evidence that an original scientific game is invalid.

Development preflight covered exact raw source/import identity for every inventoried callback, but omitted execution of this lifecycle helper body under controlled staggered READY/fast-drain ordering. Therefore its preflight was insufficient for this additional behavioral contract. Do not weaken SHA checks, delete the four-READY assertion, or alter production scheduling solely to satisfy this test. A future authorized round should use a test-only event barrier for this scenario, retain eight exactly-once commits and per-worker READY-before-DISPATCH assertions, and add deterministic delayed-readiness cases across all related lifecycle fixtures. This report does not authorize or start that repair/next experiment.

## Checkpoints, backup and safety

The once-only post-V1 budget, long-task quota admission,1760-transaction integrity, CAL320/DEV1280 fixed replay, V2, original-data statistics, independent numerical audit, final415565-row historical SHA and effects release were NOT_STARTED_FAILED_V1, not a time/quota rejection. The prior forecast that nine hours could not fit remains historical; no budget was recomputed or frozen after this failure. Existing immutable source contains632 dependencies and97 static artifacts, all reverified unchanged, including exact raw runtime binding.

Repair commit50b19f728832a0ad8b223684cf347688d2019ac0 and automatic Report127 commit338d14fb52386f02cc84536ddc3521e6fa8b182c were backed up by the single terminal-report normal push to origin/codex/stage-f52-spawn-provenance-repair. Source-admission push was never reached. This independent safety report is committed locally only; no extra push, force, main merge or Tag operation occurs. Large models/raws remain local ignored assets, not GitHub model backup.

Driver45308/ticks134370824632805132 exited1; guardian43288/ticks134370824651865738 exited0; observer47596/ticks134370824615809195 is absent natively. Observer held-handle driver/Job exit and content/external postcheck passed. This writer independently reverified the complete registered native population with NtQuerySystemInformation double snapshots and a GetProcessTimes self cross-check; only its own identity is temporarily allowed, no locks remain. The writer cannot certify its own exit. This content receipt therefore keeps safe_to_sleep=false until a subsequent chat-side complete-set native double snapshot proves this writer and all registered identities absent or PID-reused, with no UNKNOWN/locks. Safe exit will not change failed execution into PASS.

The unchanged absolute deadline is2026-10-22 08:30 Beijing. The run is being closed early after its real failure. A new closure API observation reports45% weekly use, ordinaryUsageAllowed=true, Pro; no purchase or reset used. After final external exit verification the existing F52 heartbeat must be paused, old17 remain paused, and no next experiment starts.

```json
{
  "source_manifest_sha256": "D399BBD88973D3C5C37DEAB7542B2A1C9C4C669AC1831FA5EA232953D83DFE25",
  "source_binding_sha256": "115E91A2D3804757A0D8D899290032389E1DE45E2F35EF1E669D84056272EEEF",
  "pytest_evidence": {
    "counts": {
      "setup:passed": 1021,
      "call:passed": 1020,
      "teardown:passed": 1021,
      "call:failed": 1
    },
    "unexecuted_tests": 639,
    "remaining_commands_not_started": 11
  },
  "evidence": {
    "reports\\127_STAGE_F52_SUPPLEMENTAL_REAUDIT_REPORT.md": "5AAD2964030C1E36FAB13D8B95A026C6D919C480143F8DFFDBA3560C5AD64DB4",
    "runs\\ppo_baseline\\stage_f52_spawn_provenance_repair_and_reaudit\\report_receipt.json": "BC14A19140064C322E8A9AD1DD91F673CBAE5BE5FE2492FE46A6827B40358827",
    "runs\\ppo_baseline\\stage_f52_spawn_provenance_repair_and_reaudit\\delivery_postcheck.json": "3F5592B73A3406E50125E05C79C44E0B85F73A1B2572A6FFB638920C2B5472AB",
    "runs\\engineering_validation\\stage_f52_spawn_provenance_repair_and_reaudit\\external_postcheck_result.json": "E31A6E16ECAA5A579909446DBE503EA249284920020E968CFFFF1734C33E8325",
    "runs\\engineering_validation\\stage_f52_spawn_provenance_repair_and_reaudit\\driver_external_exit.json": "62DE7126CFEE951A27C8B0445CD6B9F906520D3BAFF18A2C83F552C20325B959",
    "runs\\engineering_validation\\stage_f52_spawn_provenance_repair_and_reaudit\\guardian_external_exit.json": "320D8B6FF8D81182B3130CFE6F49F45D86D4546C72EF53B096DEE26CB662A3D9",
    "runs\\engineering_validation\\stage_f52_spawn_provenance_repair_and_reaudit\\V1\\pytest_events.jsonl": "650C57F8B3FFB1B96FF7D506B1A0CB0F9A04F07F5BBAB930FB0F35C0EAF52089",
    "runs\\engineering_validation\\stage_f52_spawn_provenance_repair_and_reaudit\\commands\\V1_01\\output.log": "BC6189C6A8916F22C747FAB7189840C5FAB2D7AAD6E4D6C62FF9FF2D7D637587",
    "runs\\f52t\\v1\\test_f21_parent_waits_for_read0\\events.json": "0E5FF387C04D59859CE41243C35A6F426313DCB3EDA1DE4843DC49400C0C0478",
    "runs\\engineering_validation\\stage_f52_spawn_provenance_repair_and_reaudit\\safety_handoff\\failure_diagnosis.json": "5209B9CCDB2DA5B8C23BAB681823D1F1481435C52E1B346E9D3922507489279F",
    "runs\\engineering_validation\\stage_f52_spawn_provenance_repair_and_reaudit\\safety_handoff\\source_identity.json": "F52755C34785883556B727C9E94007318738A25DFD9078865513CDF1D1446176",
    "runs\\engineering_validation\\stage_f52_spawn_provenance_repair_and_reaudit\\safety_handoff\\native_before_writer_exit.json": "0917321C42A27B3ADE5D44DA3AAF2568D91E94B0333FF9CC34941F09AAC4E2C3",
    "runs\\engineering_validation\\stage_f52_spawn_provenance_repair_and_reaudit\\quota_observations\\closure.json": "267CF46272B50B9075D813E19C2A0C2BBEE0FC2A4714B8C1AD3A2969C58E426E"
  },
  "writer": {
    "pid": 46352,
    "created_ticks": "134370856169460569"
  },
  "safe_to_sleep": false
}
```
