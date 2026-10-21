# F51 failed qualification and safe handoff

F51 V1 failed after 884 passing tests at the F20 spawned-worker source-identity guard. The parent used the historical asset checkout and the worker loaded the new checkout; all 11 source/configuration files have different raw SHA values caused only by newline representation. The checksum guard correctly rejected the mismatch. The compatibility plugin validated normalized content, and the development preflight omitted this legacy spawn path. No frozen code was changed and V1 was not repeated.

The original CAL 640 and DEV 6400 games remain sealed and read-only. No supplemental scientific conclusion is published. The saved 628-test preflight remains valid only for its recorded scope; its earlier implication of complete historical dependency coverage was too broad and is superseded by this full-gate failure.

Original driver, guardian, observer and all earlier registered processes are absent or their PIDs were reused in both native snapshots; the safety writer itself still requires an external exit check. H remains recommended, F21 remains default, and promotion is not authorized.

The implementation and automatic failure report were pushed once. This safety report is committed locally without another push. Main and tags are unchanged.

```json
{
  "execution_status": "INCOMPLETE_V1_FAILED",
  "engineering_status": "FAILED",
  "supplemental_analysis_status": "SEALED_NOT_RUN",
  "promotion_status": "NOT_AUTHORIZED",
  "failed_node": "tests/training/test_stage_f20_training.py::test_f20_parent_wave_owns_worker_and_commits_complete_update",
  "pytest": {
    "collected": 1558,
    "passed": 884,
    "failed": 1,
    "not_executed": 673,
    "three_phase_events": 2655,
    "wall_seconds": 836.21
  },
  "remaining_eleven_commands": "NOT_STARTED_FAILED_V1",
  "following_stages": "budget/admission/data/fixed_replay/V2/statistics/numeric_and_final_history_audits/release: NOT_STARTED_FAILED_V1",
  "new_scientific_games": 0,
  "new_scientific_updates": 0,
  "original_CAL_games_retained": 640,
  "original_DEV_games_retained": 6400,
  "prior_failures_unchanged": true,
  "frozen_sources_verified": 599,
  "frozen_artifacts_verified": 85,
  "frozen_source_sha256": "E027B56B5F600A77F97A6744B5CE7542C15D6273503C71C392101EF7371AEBF5",
  "history_protection_count": 399371,
  "history_final_heavy_check": "NOT_COMPLETED",
  "preflight": "628 development tests and 1884 three-phase records PASS; this was not whole-suite runtime dependency coverage and did not cover the failed F20 spawn path",
  "diagnosis": "Historical pytest parent package path and multiprocessing spawn child import path resolve to different byte populations. Normalized source equivalence is insufficient for the original raw-byte source identity contract.",
  "diagnosis_limit": "The exact first sys.path mutation causing child resolution was not instrumented in the failed run; do not claim that specific mutator is proven.",
  "future_direction": "Before any new gate, bind import roots/source bytes explicitly for every process path and verify raw identity in an actual minimal spawn worker, including legacy F20 recovery/wave. Preserve original checksum guards; do not normalize away identity mismatches or edit old manifests.",
  "local_source_commit": "62f4216c372fe6cf1f861a8bc59c8594b66643c1",
  "automatic_failure_report_commit": "396a700c0fffc347e7b36fdf8e27ba534793f271",
  "remote_backup": "PUSH_COMMAND_SUCCEEDED",
  "remote_branch": "origin/codex/stage-f51-historical-context-preflight-and-reaudit",
  "safety_report_backup": "LOCAL_COMMIT_ONLY_NO_EXTRA_PUSH",
  "weekly_usage_closure": 44,
  "quota_observed_at": 1792582832.0,
  "original_driver_job_exit_verified": true,
  "observer_exit_verified_by_pre_writer_native_snapshots": true,
  "native_pre_writer_population": 1616,
  "writer": {
    "pid": 16768,
    "created_ticks": 134370566533559442
  },
  "requires_chat_side_writer_exit": true,
  "safe_to_sleep": false,
  "deadline_at": 1792629000.0,
  "at": 1792583059.2679548,
  "evidence": {
    "reports/124_STAGE_F51_SUPPLEMENTAL_REAUDIT_REPORT.md": "C52709F69350A6F427DE2F6259880DB03B17517E3C468D4F3A7BBFC2B312B5FD",
    "runs/ppo_baseline/stage_f51_historical_context_preflight_and_reaudit/report_receipt.json": "1490DA64C1079792BC63C4AFB57DCE5730C0BF805FD8437D0FD643F74461FEE9",
    "runs/ppo_baseline/stage_f51_historical_context_preflight_and_reaudit/delivery_postcheck.json": "5E73CC42B8D4D5168382969632CF4DA6212B6A1A26EFFD03FDDAE8F8B0FB35E9",
    "runs/engineering_validation/stage_f51_historical_context_preflight_and_reaudit/external_postcheck_result.json": "50FE8B642272B2F2B34FA17092D45B568185AF2E7024C353631DC13FC005F194",
    "runs/engineering_validation/stage_f51_historical_context_preflight_and_reaudit/driver_external_exit.json": "AB29A5BCFB3BF5CF4298F82A5DB74C5C9D358939D020507562377562AC51DC99",
    "runs/engineering_validation/stage_f51_historical_context_preflight_and_reaudit/guardian_external_exit.json": "56766D7ECF17B2BF52BA84E0360FBD4B754DF3989E33F5ADF6DF12B6BD0F4DE9",
    "runs/engineering_validation/stage_f51_historical_context_preflight_and_reaudit/commands/V1_01/output.log": "0D8A7C21E2638F7775875CD7B97E357E8C4E5755B96FEFEB418F1302ABA811EF",
    "runs/engineering_validation/stage_f51_historical_context_preflight_and_reaudit/V1/pytest_events.jsonl": "EA6179674032085FD96173A627058EFE1E38CC97054A233F15EE7F4E11769EE5",
    "runs/engineering_validation/stage_f51_historical_context_preflight_and_reaudit/safety_handoff/source_provenance_diagnosis.json": "BF529C2EDE9A2EB558B56250E115C643D7A96C9201FF0E77292A7D9A677256DE",
    "runs/engineering_validation/stage_f51_historical_context_preflight_and_reaudit/safety_handoff/local_source_verification.json": "7F40625272D3EE09F9B0E9AD6F12D5D24CAC9C9919EBAFBE0DB7209C1C58B3F2",
    "runs/engineering_validation/stage_f51_historical_context_preflight_and_reaudit/safety_handoff/pre_writer_native_proof.json": "D931262C81FAE8FA8146712D4B017209E64A0EF5155CFD2C2E81D8BC98FD5DD4",
    "runs/engineering_validation/stage_f51_historical_context_preflight_and_reaudit/quota_observations/closure.json": "AC1DC5B33F43CDADBC14C04935B71481200393DA43DC9EC4899D0EBA9BE4675E"
  }
}
```
