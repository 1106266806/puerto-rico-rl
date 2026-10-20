# F47 supplemental re-audit

F46 failure history is preserved. H remains recommended; F21 remains default. No promotion is authorized.

Effects remain sealed. Missing checks are NOT_COMPLETED; saved transactions are retained without filling gaps or adding samples.


Content is written before optional Git diagnostics. Backup and external-exit receipts are separate and cannot turn a failed qualification into PASS.

```json
{
  "execution_status": "INCOMPLETE",
  "supplemental_analysis_status": "SEALED",
  "original_execution_status": "INCOMPLETE_G5_FAILED_EFFECTS_SEALED",
  "error": "ordinary command failure q1: 1",
  "missing": [
    "validation_q1.json",
    "validation_q2.json",
    "data_integrity.json",
    "fixed_replay.json",
    "independent_numeric_audit.json",
    "history_audit.json",
    "supplemental_analysis.json"
  ],
  "receipts": {},
  "new_scientific_games": 0,
  "new_scientific_updates": 0,
  "deadline_at": 1792542600.0,
  "promotion_status": "NOT_AUTHORIZED",
  "safe_to_sleep": false,
  "original_failure": {
    "pause_test": "pause injection was re-armed after resume; consumed and requested states now separate",
    "delivery": "optional Git failure preceded content publication; minimal evidence now precedes diagnostics",
    "original_git_exit": "0xC0000142; original Windows initialization cause remains unconfirmed"
  },
  "model_sources": {
    "H": {
      "checkpoint_path": "D:\\spark\\\u7f16\u7a0b\u7ec3\u4e60\\\u6ce2\u591a\u9ece\u5404\\runs\\ppo_baseline\\stage_f32_frozen_state_rehearsal\\formal\\s0U\\milestone_000262144.pt",
      "checkpoint_sha256": "4C3BC648F248D7411A5F7F6AD6C448CB6060466BD5C1AB9A9D00DC14FC38C7EA",
      "config_path": "D:\\spark\\\u7f16\u7a0b\u7ec3\u4e60\\\u6ce2\u591a\u9ece\u5404\\configs\\ppo_stage_f32.json",
      "config_sha256": "05EC7AB3BFC6D5360AF54C7357824EE0CA1F9486E385C3FABED23FD4CBA17130",
      "identity": {
        "checkpoint_schema": {
          "action_schema_version": 3,
          "observation_schema_version": 2,
          "ppo_schema_version": 1,
          "ruleset_version": "basic-4p-v1"
        },
        "checkpoint_schema_sha256": "806C59F1D66AF40AEE83B75C8A65DE0D71AB017FFDEBC842EF62F3469868AD45",
        "checkpoint_sha256": "4C3BC648F248D7411A5F7F6AD6C448CB6060466BD5C1AB9A9D00DC14FC38C7EA",
        "config_path": "D:\\spark\\\u7f16\u7a0b\u7ec3\u4e60\\\u6ce2\u591a\u9ece\u5404\\configs\\ppo_stage_f32.json",
        "config_sha256": "05EC7AB3BFC6D5360AF54C7357824EE0CA1F9486E385C3FABED23FD4CBA17130",
        "identity": "A44365A9BE246AFE4F372B2F01F4B0C5D7B536238CBF70ADFDE3B3070A5DA529",
        "path": "D:\\spark\\\u7f16\u7a0b\u7ec3\u4e60\\\u6ce2\u591a\u9ece\u5404\\runs\\ppo_baseline\\stage_f32_frozen_state_rehearsal\\formal\\s0U\\milestone_000262144.pt",
        "schema": {}
      }
    },
    "s0C": {
      "checkpoint_path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\\u6ce2\u591a\u9ece\u5404\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\formal\\s0C\\checkpoints\\update_000128.pt",
      "checkpoint_sha256": "3275773C29BC0E98C3FC158F4517E1D7CA3524A015D297A0EECE17D6C87FA99F",
      "config_path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f46-bidirectional-role-swap\\\u6ce2\u591a\u9ece\u5404\\configs\\ppo_stage_f40.json",
      "config_sha256": "05EC7AB3BFC6D5360AF54C7357824EE0CA1F9486E385C3FABED23FD4CBA17130",
      "identity": {
        "checkpoint_schema": {
          "action_schema_version": 3,
          "observation_schema_version": 2,
          "ppo_schema_version": 1,
          "ruleset_version": "basic-4p-v1"
        },
        "checkpoint_schema_sha256": "806C59F1D66AF40AEE83B75C8A65DE0D71AB017FFDEBC842EF62F3469868AD45",
        "checkpoint_sha256": "3275773C29BC0E98C3FC158F4517E1D7CA3524A015D297A0EECE17D6C87FA99F",
        "config_path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f46-bidirectional-role-swap\\\u6ce2\u591a\u9ece\u5404\\configs\\ppo_stage_f40.json",
        "config_sha256": "05EC7AB3BFC6D5360AF54C7357824EE0CA1F9486E385C3FABED23FD4CBA17130",
        "identity": "94581F94C782A0D3A9F0295E8572718295069475CBF9E467688754024DE90169",
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\\u6ce2\u591a\u9ece\u5404\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\formal\\s0C\\checkpoints\\update_000128.pt",
        "schema": {}
      }
    },
    "s1C": {
      "checkpoint_path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\\u6ce2\u591a\u9ece\u5404\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\formal\\s1C\\checkpoints\\update_000128.pt",
      "checkpoint_sha256": "BEF1507266606468467A36661F61BE5AEEF0A32972E5CA028AA9969FF6C15B7C",
      "config_path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f46-bidirectional-role-swap\\\u6ce2\u591a\u9ece\u5404\\configs\\ppo_stage_f40.json",
      "config_sha256": "05EC7AB3BFC6D5360AF54C7357824EE0CA1F9486E385C3FABED23FD4CBA17130",
      "identity": {
        "checkpoint_schema": {
          "action_schema_version": 3,
          "observation_schema_version": 2,
          "ppo_schema_version": 1,
          "ruleset_version": "basic-4p-v1"
        },
        "checkpoint_schema_sha256": "806C59F1D66AF40AEE83B75C8A65DE0D71AB017FFDEBC842EF62F3469868AD45",
        "checkpoint_sha256": "BEF1507266606468467A36661F61BE5AEEF0A32972E5CA028AA9969FF6C15B7C",
        "config_path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f46-bidirectional-role-swap\\\u6ce2\u591a\u9ece\u5404\\configs\\ppo_stage_f40.json",
        "config_sha256": "05EC7AB3BFC6D5360AF54C7357824EE0CA1F9486E385C3FABED23FD4CBA17130",
        "identity": "02AC1B904BB7064C323EB37B45936C74CD8E0BCEDBC395920E6E6F956D73C9A8",
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\\u6ce2\u591a\u9ece\u5404\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\formal\\s1C\\checkpoints\\update_000128.pt",
        "schema": {}
      }
    },
    "s2C": {
      "checkpoint_path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\\u6ce2\u591a\u9ece\u5404\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\formal\\s2C\\checkpoints\\update_000128.pt",
      "checkpoint_sha256": "563A22FBF02A356EB129CE3F214D6866BAFFA028BAE286414EC834DAF7EB5E53",
      "config_path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f46-bidirectional-role-swap\\\u6ce2\u591a\u9ece\u5404\\configs\\ppo_stage_f40.json",
      "config_sha256": "05EC7AB3BFC6D5360AF54C7357824EE0CA1F9486E385C3FABED23FD4CBA17130",
      "identity": {
        "checkpoint_schema": {
          "action_schema_version": 3,
          "observation_schema_version": 2,
          "ppo_schema_version": 1,
          "ruleset_version": "basic-4p-v1"
        },
        "checkpoint_schema_sha256": "806C59F1D66AF40AEE83B75C8A65DE0D71AB017FFDEBC842EF62F3469868AD45",
        "checkpoint_sha256": "563A22FBF02A356EB129CE3F214D6866BAFFA028BAE286414EC834DAF7EB5E53",
        "config_path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f46-bidirectional-role-swap\\\u6ce2\u591a\u9ece\u5404\\configs\\ppo_stage_f40.json",
        "config_sha256": "05EC7AB3BFC6D5360AF54C7357824EE0CA1F9486E385C3FABED23FD4CBA17130",
        "identity": "536EDDA54D72491C43DE5A747263AEC688C34F4ECB93EF3550F87EF80FD69115",
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\\u6ce2\u591a\u9ece\u5404\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\formal\\s2C\\checkpoints\\update_000128.pt",
        "schema": {}
      }
    }
  },
  "quota_observations": {
    "astra_handoff": {
      "source": "codex_get_usage_limits",
      "observed_at": 1792482911.0,
      "weekly_used_percent": 7,
      "resets_at": 1793082816,
      "local_raw_evidence_sha256": "A19292AC15D0B856312495ED926C410EFA7FA470D06654AE34243C17F898F2E5"
    },
    "freeze": {
      "source": "codex_get_usage_limits",
      "observed_at": 1792488287.641,
      "weekly_used_percent": 13,
      "resets_at": 1793082816,
      "local_raw_evidence_sha256": "10F9A90BB8B1E6B0BFD191B1155DF81AAACA6BCB3B5743C2704743FC24217FAE"
    },
    "sol_handoff": {
      "source": "codex_get_usage_limits",
      "observed_at": 1792488172.431,
      "weekly_used_percent": 13,
      "resets_at": 1793082816,
      "local_raw_evidence_sha256": "1B07D9E7A21CBD7C701450E64E5ABE8F19A2A466062045BC25491ECF75C2498F"
    }
  },
  "qualification": {},
  "engineering_instruments": {
    "instrument_targeted_210b81ce": {
      "result": {
        "C_old_U_numeric_equivalence": "PASS",
        "at": 1792484632.6024594,
        "audit": {
          "scope": "ENGINEERING_SYNTHETIC_ONLY",
          "status": "PASS",
          "tolerance": 1e-12,
          "values_checked": 50
        },
        "evaluation_games": 224,
        "evaluation_shards": 56,
        "instrument_training_samples": 24576,
        "instrument_updates": 12,
        "legacy_reference_samples": 2048,
        "legacy_reference_updates": 1,
        "production_games": 0,
        "production_samples": 0,
        "real_shard_rejections": [
          "missing",
          "duplicate",
          "identity"
        ],
        "recorded_replay_games": 224,
        "recovery_validation_samples": 8192,
        "recovery_validation_updates": 4,
        "restore_trials": [
          "s0C",
          "s0K"
        ],
        "run_kind": "INSTRUMENT",
        "shadow_comparisons": 118,
        "source_hash": "646FD7A8821767A1B91535D63BECBCB025FDD5D96C51B6EC1293172F751ECB35",
        "status": "PASS"
      },
      "evidence": {
        "instrument_result.json": "F4E601836073FCEA5B2B60566ED2D005616931AB11A52792626F1E18A3F35600",
        "instrument_postcheck.json": "89DA6BCE7CFA7EBB5248C84F4DFEC9C17ECA93DD69A80DC0452701E1F4348FE4",
        "source_manifest.json": "646FD7A8821767A1B91535D63BECBCB025FDD5D96C51B6EC1293172F751ECB35"
      },
      "scientific_samples": 0
    },
    "instrument_targeted_a7c7339d": {
      "result": {
        "status": "NOT_COMPLETED",
        "counts": "UNVERIFIED_SEE_RECEIPTS"
      },
      "evidence": {
        "source_manifest.json": "087B9BEFE4B28A7E95E0CEA1D301AA9D789897CC7562E35373C4F564B9A00308"
      },
      "scientific_samples": 0
    },
    "instrument_targeted_d84dde0e": {
      "result": {
        "C_old_U_numeric_equivalence": "PASS",
        "at": 1792483309.7369707,
        "audit": {
          "scope": "ENGINEERING_SYNTHETIC_ONLY",
          "status": "PASS",
          "tolerance": 1e-12,
          "values_checked": 50
        },
        "evaluation_games": 224,
        "evaluation_shards": 56,
        "instrument_training_samples": 24576,
        "instrument_updates": 12,
        "legacy_reference_samples": 2048,
        "legacy_reference_updates": 1,
        "production_games": 0,
        "production_samples": 0,
        "real_shard_rejections": [
          "missing",
          "duplicate",
          "identity"
        ],
        "recorded_replay_games": 224,
        "recovery_validation_samples": 8192,
        "recovery_validation_updates": 4,
        "restore_trials": [
          "s0C",
          "s0K"
        ],
        "run_kind": "INSTRUMENT",
        "shadow_comparisons": 118,
        "source_hash": "EEF70BDAAB75280816D519955D3E9BF760C1F0FC5C245316BABA27C26C42810F",
        "status": "PASS"
      },
      "evidence": {
        "instrument_result.json": "35900B77ABF9AB3D289436E5C1CEDF8BA428C464F03552BB1B6700FB9EE85D9F",
        "instrument_postcheck.json": "7FF7949BB23046268348C67EA764A15D082737B21AE5A4C33737C851D0ED3F83",
        "source_manifest.json": "EEF70BDAAB75280816D519955D3E9BF760C1F0FC5C245316BABA27C26C42810F"
      },
      "scientific_samples": 0
    }
  },
  "legacy_pytest_engineering": "Additional historical test fixtures are preserved under each qualification's pytest_tmp; their work is not included in scientific samples or in the named instrument counters. Do not infer a whole-suite inference total from those counters.",
  "asset_policy": "weights, original shards and traces are local ignored assets; Git backup covers code/reports only",
  "external_exit_evidence": "engineering/external_postcheck_result.json plus chat-side full-population double native snapshots"
}
```

