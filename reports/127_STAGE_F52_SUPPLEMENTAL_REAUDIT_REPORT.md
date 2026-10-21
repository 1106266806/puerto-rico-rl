# F52 supplemental re-audit

F46 failure history is preserved. H remains recommended; F21 remains default. No promotion is authorized.

Effects remain sealed. Missing checks are NOT_COMPLETED; saved transactions are retained without filling gaps or adding samples.


Content is written before optional Git diagnostics. Backup and external-exit receipts are separate and cannot turn a failed qualification into PASS.

```json
{
  "execution_status": "INCOMPLETE",
  "engineering_status": "NOT_VERIFIED",
  "supplemental_analysis_status": "SEALED",
  "original_execution_status": "INCOMPLETE_G5_FAILED_EFFECTS_SEALED",
  "previous_execution_status": "INCOMPLETE_Q1_FAILED",
  "original_F48_status": "INCOMPLETE_R1_PYTEST_INTERNAL_ERROR",
  "original_F49_status": "FAILED_E1_SEED_NAMESPACE",
  "original_F50_status": "INCOMPLETE_V1_FAILED",
  "error": "ordinary command failure v1: 1",
  "missing": [
    "validation_v1.json",
    "validation_v2.json",
    "data_integrity.json",
    "fixed_replay.json",
    "independent_numeric_audit.json",
    "history_audit.json",
    "supplemental_analysis.json"
  ],
  "receipts": {},
  "new_scientific_games": 0,
  "new_scientific_updates": 0,
  "deadline_at": 1792629000.0,
  "promotion_status": "NOT_AUTHORIZED",
  "safe_to_sleep": false,
  "original_failure": {
    "session_path": "Windows temporary manifest path >=260 failed before publication; extended IO paths verified",
    "pause_test": "pause injection was re-armed after resume; consumed and requested states now separate",
    "delivery": "optional Git failure preceded content publication; minimal evidence now precedes diagnostics",
    "seed_binding": "F49 E1_REPLAY was incorrectly read as legacy G1_REPLAY; explicit authenticated binding now required",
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
    "freeze": {
      "source": "codex_get_usage_limits",
      "observed_at": 1792608811.138,
      "weekly_used_percent": 45,
      "resets_at": 1793082816,
      "local_raw_evidence_sha256": "2DAAEC6A22FA188C896E7A3FDC802A76B8BEA4DEB3F318E322B14D939FA55838"
    },
    "start": {
      "source": "codex_get_usage_limits",
      "observed_at": 1792604815.408,
      "weekly_used_percent": 44,
      "resets_at": 1793082816,
      "local_raw_evidence_sha256": "A602A323C114CC7585873730682EBF7A15E3CFBA5AB96829BCF6D04E100D35D3"
    }
  },
  "qualification": {},
  "engineering_instruments": {
    "instrument_targeted_bca216ad": {
      "result": {
        "status": "NOT_COMPLETED",
        "counts": "UNVERIFIED_SEE_RECEIPTS"
      },
      "evidence": {
        "source_manifest.json": "55EBE67E6EBF01318F08035856E6A59EAAEA4C2FA9085B4413399D63EB89E06C"
      },
      "scientific_samples": 0
    },
    "instrument_targeted_d6758441": {
      "result": {
        "C_old_U_numeric_equivalence": "PASS",
        "at": 1792608545.0762384,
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
        "shadow_comparisons": 106,
        "source_hash": "55EBE67E6EBF01318F08035856E6A59EAAEA4C2FA9085B4413399D63EB89E06C",
        "status": "PASS"
      },
      "evidence": {
        "instrument_result.json": "50BEE695B8F871B5F04CD58BA23A3E66B59AB3E21990A046EBAA4D9067FC2BC0",
        "instrument_postcheck.json": "2DC0FC992148D33C108F0525B3113A4B86BDAE4113DCA180D8AB341FCC461B7D",
        "source_manifest.json": "55EBE67E6EBF01318F08035856E6A59EAAEA4C2FA9085B4413399D63EB89E06C"
      },
      "scientific_samples": 0
    }
  },
  "legacy_pytest_engineering": "Additional historical test fixtures are preserved under each qualification's pytest_tmp; their work is not included in scientific samples or in the named instrument counters. Do not infer a whole-suite inference total from those counters.",
  "asset_policy": "weights, original shards and traces are local ignored assets; Git backup covers code/reports only",
  "external_exit_evidence": "engineering/external_postcheck_result.json plus chat-side full-population double native snapshots"
}
```

