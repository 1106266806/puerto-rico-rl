# F52 source provenance repair and preflight

This report records development evidence, not a complete V1/V2 or original-data reaudit. The original F46 CAL640 and DEV6400 remain read-only and sealed. No new scientific updates, games, seed draws or checkpoint selection occurred. F46-F51 failure history is unchanged. H remains recommended, F21 remains default, promotion is NOT_AUTHORIZED.

## Root cause and repair

F51's actual failure showed the F20 parent using the archived D checkout while spawned workers imported the new C checkout. The eleven original raw source/config SHA values matched the parent and differed from the child checkout; the corresponding content differed only in CRLF/LF. Parent-only package path changes did not bind a fresh interpreter. The first historical sys.path mutator was not instrumented, so its exact origin remains unknown.

F52 installs an explicit immutable module-source authority before project imports in every qualified Python parent and spawned worker. It binds exact paths and raw SHA for581 module/namespace entries:205 archived read-only,369 current-worktree,7 namespaces. Authenticated raw bytes are compiled directly, never a cached pyc. Missing, conflicting, changed or unknown bindings refuse startup before work; sitecustomize errors fail closed. Original F20 SHA checks remain strict. Normalized-content/AST comparisons only establish unchanged inherited algorithms during manifest construction; they never replace runtime raw SHA checks. Historical raw authority comes from the inherited SHA inventory and its authenticated original F51 source record. New tests always execute from the new tree. The two explicit context extensions preserve inherited default algorithms by AST comparison.

Historical context/seed environment isolation uses explicit current qualification bindings; no production globals or old manifests are patched. All ten F42-F51 contexts and their original input/window/source authorities were exercised. Ten execution components retain F51 behavior except explicit new namespaces. The safety architecture is frozen before launch: one driver, held-handle observer, guardian, watchdogs and private kill-on-close Jobs; bootstrap and test processes join the complete native registry by exact PID and creation ticks.

## Actual final-candidate development checks

-711 context, seed, pause/resume, ACK/READY, long-path H/F21, fault-evidence, identity and native safety tests:PASS,611.60s,2133 complete setup/call/teardown records.
-22 source-provenance, stale-bytecode, historical real-spawn and actual F20 update/recovery tests:PASS,338.75s,66 complete phase records. AST inventory covers81 concrete callsites and74 unique targets; all targets crossed real spawn, and pool targets additionally crossed a real ProcessPoolExecutor. This source/import preflight does not execute historical scientific workloads.
-Full new-tree collection1660; all1558/1475/1400/1371/1303/1134 historical nodes retained by explicit mapping, not count alone.
-Full-repository Ruff, qualification format checks, extra new-test format checks,72 src modules and153 execution/helper modules mypy, compile:PASS. Frontend6 tests and build:PASS; frontend source is unchanged across candidates.
-Actual TARGETED engineering instrument:12 updates,4 recovery updates,1 direct old-U-equivalence update;224 engineering games in56 shards;224 dual-path action/semantic/RNG replays;106 shadow comparisons;50 independent synthetic statistics at1e-12:PASS. Separate instrument delivery and independent native/lock postcheck:PASS. These are engineering counts only and are not CAL/DEV samples.

Earlier candidate failures and differing candidate boundaries are retained. The first aggregate instrument command reserved only900s; its inherited900s dispatch-stop reserve correctly refused all work (zero commits). The retained clarification and subsequent1800s aggregate envelope preserve the per-update900s limit without changing source or safety rules. Only development checks were repeated; no complete V1/V2 has run at this report time.

## Window and remaining work

The user explicitly confirmed2026-10-22 08:30 Beijing. T0 remains conservatively01:26, with earlier experiments' windows untouched. Only a new full12-command V1 may start before04:00, after local commit, exact frozen source verification and a fresh actual quota gate. V1 gets9000s and must finish no later06:30. The one unchanged post-V1 budget requires at least32400s (9h); this cannot fit the current deadline. Therefore full original-data integrity/replay/V2/statistics/independent numeric and heavy historical SHA audits are expected NOT_STARTED_TIME_BUDGET, effects stay SEALED. The actual once-only budget is decided from completed V1 timing; this report is not that admission receipt. No scope/scale/checks are removed to claim supplemental completion.

Compute stops07:15, new network07:30, content/hard reap07:45, writers/workers/guardian exit08:00, observer and chat-side complete-set native double snapshots08:10, safety handoff/heartbeat pause08:20, all owned native processes exited08:30. Earlier leases win. Current historical protection is415565 rows, inheriting all399371 old records; final heavy SHA verification is NOT_COMPLETED. Native pre-freeze proof permits only its evidence writer and cannot certify that writer's own exit.

Quota start API44% used, ordinaryUsageAllowed=true, Pro; no numeric quota cap per current user authorization. This historical observation does not replace the fresh freeze gate. Local verified Git commit is the backup threshold; source and terminal push each at most once30s, no force, no main/Tag changes. Models/raws remain local ignored assets. Branch codex/stage-f52-spawn-provenance-repair, base439794d3f28165cb713ffa60f0a78aaa70090ca9; the source commit/local blob receipt is recorded after this report. No merge is requested or authorized.

Prompt: prompts/99_STAGE_F52_SPAWN_PROVENANCE_REPAIR_AND_REAUDIT_PROMPT.md. Inspectable evidence index follows; complete logs, intermediate failures and original native integer identities remain local under the F52 engineering root.

```json
{
  "source_binding_sha256": "115E91A2D3804757A0D8D899290032389E1DE45E2F35EF1E669D84056272EEEF",
  "source_fingerprint": "BFF3A091CD7978B944742F54E13AA7111495439F610AB0074D9B20E780491C06",
  "proofs": {
    "contextpreflight01": {
      "status": "PASS",
      "nodes": 711,
      "events": 2133,
      "all_three_phases_pass": true,
      "evidence": "C:\\Users\\Lenovo\\.codex\\worktrees\\f52-spawn-provenance-repair\\\u6ce2\u591a\u9ece\u5404\\runs\\engineering_validation\\stage_f52_spawn_provenance_repair_and_reaudit\\development\\contextpreflight01\\pytest_events.jsonl",
      "evidence_sha256": "A0D87D67F536C646879935528E519920CA8CCC6861FD25A9B040FBB70EE4D47C",
      "command_receipt_sha256": "7B3034A0726B31ED564F36F390DB117BB2F01230ADB56FCFBCB2929A17A32C27",
      "wall_seconds": 613.9109690189362
    },
    "real_spawn03": {
      "status": "PASS",
      "nodes": 22,
      "events": 66,
      "all_three_phases_pass": true,
      "evidence": "C:\\Users\\Lenovo\\.codex\\worktrees\\f52-spawn-provenance-repair\\\u6ce2\u591a\u9ece\u5404\\runs\\engineering_validation\\stage_f52_spawn_provenance_repair_and_reaudit\\development\\real_spawn03\\pytest_events.jsonl",
      "evidence_sha256": "5DE978C2B16FA3476479F871A00D8E64AE7CECEB3793B12645EA1454D24B3B2A",
      "command_receipt_sha256": "02BEB933EA329B8DFB0E8DA2025FBB33E90775FAFE849343BDE276BB7D084CF9",
      "wall_seconds": 340.48043990135193
    }
  },
  "evidence": {
    "runs\\engineering_validation\\stage_f52_spawn_provenance_repair_and_reaudit\\final_preflight_contracts.json": "9614C6C199698D044BF8066C31AF050B67940FE7520A16ED743930BC3FB820E2",
    "runs\\engineering_validation\\stage_f52_spawn_provenance_repair_and_reaudit\\source_binding_manifest.json": "115E91A2D3804757A0D8D899290032389E1DE45E2F35EF1E669D84056272EEEF",
    "runs\\engineering_validation\\stage_f52_spawn_provenance_repair_and_reaudit\\spawn_entry_inventory.json": "F428D6923079B79666354E373EB5091F329790AB7AD8A26FFDC4DA7B7BB075B3",
    "runs\\engineering_validation\\stage_f52_spawn_provenance_repair_and_reaudit\\spawn_preflight.json": "CFB599CEEF3B6951D30D19E41A9C41F034FAEFA1DCB0BAAF583725EC1D20CB1E",
    "runs\\engineering_validation\\stage_f52_spawn_provenance_repair_and_reaudit\\component_inheritance_review.json": "ED4AF5CF8A4AA535F4B77F90B236A4BE6CE81DA45C2824B166F25348B128E9C3",
    "runs\\engineering_validation\\stage_f52_spawn_provenance_repair_and_reaudit\\pre_freeze_native_clear.json": "E753AB72DF830B48F01F1DF64F37E5D5437AE6DDDF2FC95F5935DE05305C2627",
    "runs\\engineering_validation\\stage_f52_spawn_provenance_repair_and_reaudit\\qualification_test_map.json": "1DCD396B3765EAE125A2CED08A15DCBFAC7679B1BA291820C7D5777764A5AD3D",
    "runs\\engineering_validation\\stage_f52_spawn_provenance_repair_and_reaudit\\development\\instrumentpreflight01\\envelope_clarification.json": "86B4FE38998F59ED12AECB7F8A56E65C9403854A9ABD3FF58CA004D9B786C717",
    "runs\\engineering_validation\\stage_f52_spawn_provenance_repair_and_reaudit\\instrument_targeted_d6758441\\instrument_result.json": "50BEE695B8F871B5F04CD58BA23A3E66B59AB3E21990A046EBAA4D9067FC2BC0",
    "runs\\engineering_validation\\stage_f52_spawn_provenance_repair_and_reaudit\\instrument_targeted_d6758441\\instrument_postcheck.json": "2DC0FC992148D33C108F0525B3113A4B86BDAE4113DCA180D8AB341FCC461B7D"
  }
}
```
