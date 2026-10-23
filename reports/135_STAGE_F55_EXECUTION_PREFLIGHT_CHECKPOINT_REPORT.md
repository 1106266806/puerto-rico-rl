# F55 execution-preflight checkpoint

Observed: 2026-10-23T20:11:49.639932+08:00 (Beijing). This is an intermediate development checkpoint.

## Actual state

- Protocol: stage_f55_role_state_replay_v1; scope ROLE_STATE_REPLAY_RETENTION_TRAINING.
- Status: DEVELOPMENT_BODY_PREFLIGHT_RUNNING. No complete body PASS is asserted.
- Scientific status: NOT_ASSESSED. Formal Q1/Q2, H bank, pilot, CAL, formal training, DEV, sealed statistics and independent numeric/history audits: NOT_RUN.
- safe_to_sleep: false. Native task is intentionally alive; this report is not a final exit receipt.
- Immutable T0: 2026-10-23 16:08:30.834+08:00. Hard stop: 2026-10-26 08:30+08:00. Earlier once-frozen leases will take precedence; no extension or reset.

## Committed implementation and same-candidate checks

Branch codex/stage-f55-role-state-replay; code commits 55f1b7f2cda408c69f123587fd9bfee3283944b4, 282166efda10818df765134b88bff6db25d2e29b, 2db1683008980fc4214f760d58661fe2c2aaa495, d43eb46b086af9abd7d7bfc1d9ad40073ceb714c. Current source fingerprint 21F0DD69EBDEAD02397FBF2FF8F68EFBEC95F62AE258C4B8A39F178410FEA58C. Candidate09 raw binding SHA 1059F3D38505C9110D1823D2BAEE1102FD5D32FD26A0E4EC9B310C5CDBBEE551; 669 modules/namespaces. Local prefreeze Git blob check covers 723 dependencies. Official source binding/manifest and freeze are not yet published.

- contracts14: 32 tests / 96 complete setup-call-teardown phases PASS.
- compat03: 214 tests / 642 complete phases PASS, including real 75 targets / 82 spawn callsites with the same binding. Original source_spawn proof is reused; no redundant extra spawn run.
- static09: nine checks PASS: Ruff, format, src and script mypy, compile, random10, cross-process replay2, six web tests and build.
- instrument09: real 12 engineering updates, four recovery updates, one equivalent old U update, 224 engineering games / 56 shards, 224 action/semantic/RNG replays, 116 shadows, 50 independent synthetic statistics PASS. Independent postcheck09 PASS, no locks or survivors. These are development evidence, not scientific samples or Q1/Q2.
- Unique full body_execution02: 1787 collected tests targeted / 5361 three-phase events targeted. Started 2026-10-23 19:53:38.3922608+08:00; fixed child deadline 2026-10-23 21:53:38.3922608+08:00. Parent has only 15 extra seconds for failure evidence and Job reclamation.
- Actual partial event counts at observation: {"call_pass": 838, "fail_or_error": 0, "setup_pass": 839, "teardown_pass": 838}. Partial counts are not complete acceptance and may change after this report.

## Preserved failures and candidate boundaries

All previous failed development commands and candidate01-08 records remain intact. body_execution01 was deliberately interrupted at about 8 percent to repair explicit archived-output compatibility; its partial events and actual native termination proof are retained, not used as a PASS. The 813-identity interruption double snapshot passed. Strict F55 output/phase context and current-registry compatibility repairs were committed before candidate09.

The five deliberate zero-byte corruption fixtures remain preserved by original path/raw SHA in negative_native_inputs. They are not production registrations; actual corrupt authorities remain rejected. contracts06 decoded collector comparison, contracts08 negative-input adapter, static05 import-order failure, compat01 old-stage leakage and compat02 missing F55 phase identity are separately preserved. No cross-candidate results are combined into PASS.

## Native supervision and quota

The pre-body 1069-identity population double snapshot passed excluding its then-running writer, which actually exited. The live parent and pytest below have been checked against a full-host NtQuerySystemInformation snapshot with System PID4 visible and GetProcessTimes cross-check. The pytest child was assigned suspended to its private kill-on-close Job before resume. Current live identities:

```json
{
  "host_snapshot": {
    "method": "NtQuerySystemInformation_SystemProcessInformation",
    "self_crosscheck_GetProcessTimes": true,
    "host_System_PID4_visible": true,
    "query_status": 0,
    "process_count": 482,
    "buffer_sha256": "EBD04890DA3AB898187D1890059D40F6A5862CBB30DF46A42E861F23231E07CA",
    "at": 1792757509.5834827
  },
  "live_targets": [
    {
      "pid": 67164,
      "created_ticks": 134372300164857672,
      "state": "MATCHING_ALIVE",
      "GetProcessTimes_crosscheck": true
    },
    {
      "pid": 49496,
      "created_ticks": 134372300196696212,
      "state": "MATCHING_ALIVE",
      "GetProcessTimes_crosscheck": true
    }
  ],
  "writer": {
    "pid": 60432,
    "created_ticks": 134372311058849715
  }
}
```

Actual model: gpt-6.1-sol / xhigh / Standard. Extra development API observation at 2026-10-23 19:46:01+08:00: weekly used49%, ordinaryUsageAllowed=true, Pro, reset1793293910. This is historical only and cannot satisfy a later freeze, long-task or closing request. No purchase or reset was used. User permits cumulative usage above50% without a numeric cap; ordinary permission must still be true.

## Next gate

Wait for this unique body to finish without editing its execution source or starting another heavy check. Only a real complete same-candidate body PASS with unchanged fingerprint permits raw-byte exclusive official evidence copies, actual Sol acceptance, a fresh quota-bound one-time freeze, then the unique native night driver. Complete Q1/Q2 failure terminates the round; no repair-and-rerun of formal qualifications. Time insufficiency produces a truthful safe handoff.

H remains recommended; F21 remains default. No main merge, Tag changes, promotion, champion/CONFIRM or next experiment is authorized. F54 and all earlier source, windows, failures, raw artifacts and SHA authorities remain read-only. Existing original-checkout untracked work is untouched. Models, traces and bank artifacts are ignored local assets with SHA indexes, not GitHub model backups. F55 source/final-report remote pushes remain unattempted at this checkpoint and will be recorded separately by the frozen driver, at most one ordinary30-second attempt each.

## Evidence SHA index

```json
{
  "commands/body_execution02/job_assignment.json": "91CE7F664C122BB5D5043C0A0A4705DC9767226373C78895460625FD80E80EDD",
  "commands/body_execution02/launch.json": "DDCCF6707F9794D7C6585B2D2784D257A518B3DA7709D7DFC47235881F9EC620",
  "development/body_execution02/inventory.json": "119CD381C074D5D09BFA088D94CEB0DD831C7FA88D13031EABF8CDBF151A5140",
  "development/body_execution02/launch_native_checkpoint.json": "EE24B91235E67E3F8F706E537852091897B511E8EFDA8F74E23361356AFFC917",
  "development/candidate09/instrument_evidence.json": "7AD6EB254D482090DE9AF8BCEBB10D72AFA1F5FFBCEDE78BA859C828DE4A06BD",
  "development/candidate09/local_blob_precheck.json": "349EFB47A14FE161A8606AFF16C34DBC32923C10BCBE955F13EAC4EFF4921CA8",
  "development/compat03/result.json": "F590E98D7E45E56644842E70C16AA8DB9DBE9353FEC3A3B3BE2CF6D8BB0CDF7D",
  "development/compat03/source_spawn_inventory.json": "625F0D633964DDECBFE76DA354FFF96B67DD568E6ABB7B1CC43738E8B7BF1DF7",
  "development/compat03/source_spawn_preflight.json": "B4A3A00BAA80A383D4D4ECE110AA3B2A7C2E4F16618F0C66C86B3D75BE24C703",
  "development/contracts14/result.json": "69A7EE97F6DF577965F6662D111F2F921568FEBDC7FAB6192D12D83D71640AB8",
  "development/negative_fixture_scope_repair.json": "FE4B5F59096C0269CE6B7E035D38A2DA922E2A33C39E704B450EA6FEACF17160",
  "development/quota_history/20261023_194601.json": "8ABF9C3F3B08510DA9028323C362EB0BD666AF692621BD5A0DA1FFD40E545DF8",
  "development/static09/result.json": "8F9BD341F38366E8BA7E60558C6722D7232E084029269292B03598506FCD4107",
  "source_binding_candidates/candidate09.json": "1059F3D38505C9110D1823D2BAEE1102FD5D32FD26A0E4EC9B310C5CDBBEE551"
}
```

Prompt: prompts/103_STAGE_F55_ROLE_STATE_REPLAY_PROMPT.md. Document: docs/stage-f55-role-state-replay.md. This report has the next independent report number and does not overwrite historical reports. It does not create an official report_receipt or claim final safety.
