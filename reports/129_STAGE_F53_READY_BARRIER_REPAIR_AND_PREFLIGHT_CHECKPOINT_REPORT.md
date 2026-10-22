# F53 READY barrier repair and execution-preflight checkpoint

This is a repair checkpoint, not a full engineering acceptance or scientific completion report.

The original failure assumed four READY messages would arrive before eight tiny jobs completed. The production supervisor remains asynchronous. Test Events now hold later READY messages until the first real commit, keep next_job available, and extend only test completion until all workers are observed READY. Six causal order/count cases preserve no-pre-READY-dispatch, exact order, exactly-once commits and cleanup.

Additional historical concurrency repairs replace the F25 one-second controller sleep with a pipe release after native registration and coordinate three F29 immutable publishers with a real Barrier. F21 evaluation extends only the test completion predicate. No original assertion or SHA validation was removed.

Complete actual-body preflight exposed explicit context gaps before V1: F52 lease selection now authenticates the current qualification protocol; historical output-contract tests clear only the outer F53 test output variable; the F33/F35 root contract derives its expectation from the authenticated entrypoint source and checks all three entrypoints share that source root. Earlier failed/stopped runs and the review-helper AttributeError remain preserved.

Parent/spawn source routing still authenticates exact original bytes and ignores pyc. Eleven historical contexts and82 fixtures are registered. All1694 nodes retain1660/1558/1475/1400/1371/1303/1134 historical mappings. Callback import/spawn checks complement actual test bodies; they do not substitute for them.

The final full preflight must finish and all final instrument/postcheck evidence must match candidate11 before freeze. V1/V2 each run once with all12 check classes on one committed frozen source. The Oct22 21:00 freeze and Oct23 08:30 all-process-exit deadlines remain; insufficient time yields the real checkpoint without shortening acceptance. Original6400 games stay sealed.

The latest real quota observation was57% used, ordinaryUsageAllowed=true, at2026-10-22T18:47:47+08:00. User permits >50%; this development observation does not replace future freeze/admission credentials. No purchase/reset is used.

```json
{
  "protocol": "stage_f53_ready_barrier_execution_preflight_v1",
  "status": "REPAIR_IMPLEMENTED_FULL_PREFLIGHT_RUNNING",
  "engineering_status": "NOT_YET_QUALIFIED",
  "source_fingerprint": "8B2A83619799A7FFC0978B7BB3160AA950C8975C1B23510FA7D59A0D0145BBF2",
  "source_binding_sha256": "A75E8F3CA2750FFFCB42672C5E73F5B18567AB03DDC38CCD7E0EF542133732CD",
  "candidate": "candidate11",
  "model": {
    "model": "gpt-6.1-sol",
    "effort": "xhigh",
    "turn_id": "01a16284-4f76-7e33-8d49-4b28cc5f26cc",
    "timestamp": "2026-10-22T10:33:29.875Z",
    "source": "C:\\Users\\Lenovo\\.codex\\sessions\\2026\\10\\14\\rollout-2026-10-14T00-39-51-01a0ca53-2085-7e81-bd29-e66d7ddf97f6_01a13622-7a57-72f3-9655-6b41d0b51ae9.jsonl",
    "service_tier": null
  },
  "original_assertions_retained": 248,
  "current_assertions": 251,
  "production_supervisor_AST_unchanged": true,
  "raw_SHA_policy": "STRICT_RAW_BYTES_UNCHANGED",
  "latest_complete_development_run": {
    "candidate": "candidate10",
    "passed": 1693,
    "failed": 1,
    "wall_seconds": 6700.1,
    "failure": "historical F33/F35 default-root expectation used current test location instead of authenticated entrypoint source"
  },
  "active_full_preflight": "body_execution05: entire1694, same five plugins and complete setup/call/teardown required",
  "V1": "NOT_STARTED",
  "V2": "NOT_STARTED",
  "final_instrument": "instrument11 RUNNING; prior candidate09 evidence is development-only",
  "static05": "PASS10 commands, TARGETED random10/crossprocess replay2; src/scripts typing, Ruff/format/compile/frontend",
  "scientific_new_games": 0,
  "scientific_new_updates": 0,
  "original_CAL_games_retained": 640,
  "original_DEV_games_retained": 6400,
  "supplemental_analysis_status": "SEALED_NOT_RUN",
  "historical_SHA_entries": 434160,
  "inherited_original_entries": 415565,
  "final_heavy_history_verification": "NOT_RUN",
  "old_failure_statuses": "F46_THROUGH_F52_PRESERVED",
  "recommendation": "H",
  "default": "F21",
  "promotion_status": "NOT_AUTHORIZED",
  "deadline_at": 1792715400.0,
  "safe_to_sleep": false,
  "git_status": "SOURCE_COMMIT_PENDING_AT_REPORT_CREATION; NO_PUSH; MAIN_TAG_UNCHANGED",
  "evidence_SHA_index": {
    "runs\\engineering_validation\\stage_f53_ready_barrier_execution_preflight\\repair_review_v2.json": "A8B958CC9F95CECF96D5261625945C16536D19799EB7E225B34BCD256924E8C3",
    "runs\\engineering_validation\\stage_f53_ready_barrier_execution_preflight\\development\\static05\\result.json": "A6E778D00CC19D7306CDF467306C4BDDA22487395782CC714AD143EA0EAF289F",
    "runs\\engineering_validation\\stage_f53_ready_barrier_execution_preflight\\development\\source_root11\\result.json": "F7B83161FB5A34979451091F4351906D5D935570558AD0F3F0F2AA8A9C4A6C7E",
    "runs\\engineering_validation\\stage_f53_ready_barrier_execution_preflight\\development\\body_execution04\\failure.json": "AB65C60AEDA0957840180D7803F2173667A2B47B395EEE0077B968CBBA5E87CD",
    "runs\\engineering_validation\\stage_f53_ready_barrier_execution_preflight\\source_binding_candidates\\candidate11.json": "A75E8F3CA2750FFFCB42672C5E73F5B18567AB03DDC38CCD7E0EF542133732CD",
    "runs\\engineering_validation\\stage_f53_ready_barrier_execution_preflight\\historical_context_registry.json": "CD12FDEBD902FEF9BBC8649EEED63B6AA9F75DA8575FEFBEF323785C5AB09FB0",
    "runs\\engineering_validation\\stage_f53_ready_barrier_execution_preflight\\quota_policy_override.json": "0D4F758AB0A5F33743AEFDC4F56E526F9CF4FDAFA9327D0517F07530BADFF223"
  },
  "at": 1792667201.0706005
}
```
