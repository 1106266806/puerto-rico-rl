# F55 native timeout repair and full-body preflight checkpoint

Observed: 2026-10-23T23:00:11.984316+08:00 (Beijing). Intermediate development checkpoint; NOT final acceptance.

## Actual state

- body_execution02: FAILED_DEVELOPMENT_PREFLIGHT at its original7200-second deadline; no complete body PASS exists.
- candidate10: contracts15, compat04, static10, instrument10 and independent postcheck10 PASS under one unchanged source fingerprint.
- Unique body_execution03: RUNNING, target1792 tests /5376 complete setup-call-teardown events. Partial counts below are not full acceptance.
- Official binding/source_manifest/freeze/Q1/Q2/night driver/budget: NOT_RUN or NOT_CREATED. Scientific bank/pilot/CAL/formal/DEV/statistics/numeric and heavy history audit: NOT_RUN; effects NOT_ASSESSED.
- safe_to_sleep: false. The full body is intentionally alive; this report does not certify its exit.
- T0 remains2026-10-23 16:08:30.834+08:00; absolute stop remains2026-10-26 08:30+08:00 /1792974600. Earlier frozen leases prevail; no extension or reset.

## Preserved timeout and bounded repair

body_execution02 expired at original finish_at1792763618.3922608 (2026-10-23 21:53:38.3922608 Beijing); failure was recorded at21:53:38.975. Native receipt is ERROR_OR_UNKNOWN with TimeoutError (bounded command exceeded deadline). Actual completed events:1553 setup PASS,1552 call PASS,1552 teardown PASS; target1787 was incomplete. The last F31 s0R real-update test was unfinished. Raw logs/events/failure/exit receipts remain unchanged; no result.json was fabricated.

After that failure, full-host NtQuerySystemInformation with System PID4 and GetProcessTimes cross-check, plus independently corroborated legacy registrations, proved all4564 then-owned identities exited in two snapshots. The separately registered diagnosis writer also has a later external exit proof.

The pre-freeze repair affects only scripts/f55_native.py, tests/training/test_f55_registration.py and docs/stage-f55-role-state-replay.md. Repeated command polling now discovers the exact native creation-time subtree with a validated full-host Nt snapshot and root GetProcessTimes cross-check. Chronological parent edges reject PID reuse; a live unreadable root or unknown host view fails closed. Ordinary root exit needs a second full-host Nt confirmation. Private Job assignment/reclamation, full-population exit checks, scientific implementation and the7200-second body limit are unchanged.

Five added regression nodes cover native subtree/PID-reuse edges, corroborated root exits, live/host UNKNOWN refusal, and a real private-Job grandchild. Their PASS does not establish end-to-end body performance. Original source bytes, repair index and timing diagnosis remain preserved. Candidate09 qualifications are historical and cannot be combined with candidate10.

## Committed source and same-candidate evidence

- Branch codex/stage-f55-role-state-replay; base3ac4dd26fcd0366da2eedc225a964cd8d53201a7.
- Repair source commit faf4782e6be95bf06359a0e457e354b8ab7f5fb0. Earlier F55 code and Report135 commits remain intact; no duplicate source commit.
- Source fingerprint 1F484F30A853D9E8CC27436EBC0A817608209CB3FAF725A75A2D0FB9CD48BC24.
- candidate10 raw binding SHA242ACE2B2BDC48ECCC76F95B640BC363540B5A53BA04F3B29FDD4A6B612F9BBC;669 modules/namespaces.
-723 execution dependencies compared with local Git blobs: VERIFIED_PREFLIGHT_ONLY. This backup does not replace complete body acceptance or formal freeze.
- contracts15:37 tests /111 complete phases PASS.
- compat04:214 tests /642 complete phases PASS, including actual75 spawn entries /82 callsites. Actual source_spawn inventory/result match candidate10; no redundant spawn run.
- static10: all nine commands NATIVE_NORMAL_EXIT/0: Ruff, format, src/script mypy, compile, random10, cross-process replay2, six web tests and build.
- QA group actually exited0, wall604.748851776123 seconds.
- instrument10:12 real engineering updates, four recovery updates, one old-U equivalence update,224 engineering games /56 shards,224 action/semantic/RNG replays,116 shadow checks and50 independent synthetic-statistics cases PASS.
- Independent postcheck10 PASS without instrument locks/survivors; both command receipts NATIVE_NORMAL_EXIT/0. Instrument pipeline tool actually exited0. Development evidence only; scientific samples0.
- Instrument result SHA05E56685AACDB27DFD95851C58157F8822AB9E93283DF5D70866318275830E0C.
- Independent postcheck SHA65B3DDE2D3E772429ABA0695AE82067CF14D6B090CA97C6E17C8A9542E209261.

## Unique new body and native supervision

- Label body_execution03; exec session7747 is a historical locator, not identity evidence.
- Child started_at 1792767352.5115328; fixed finish_at 1792774551.203144 = 2026-10-24T00:55:51.203144+08:00.
- Parent has only15 extra seconds for failure evidence and Job reclamation. The child lease is not extended.
- Target1792 includes all prior1787 and historical1755/1694/1660/1558/1475/1400/1371/1303/1134 mapped nodes; all original qualification plugins and actual bodies are enabled.
- Before launch, all4783 registered identities including the preceding gate writer passed external full-host native/legacy double snapshots with no exclusions; tool proof SHA DC2727EEC0C7E2FFD2314682D655ABD0BD6AADEF5D08BDE8870A06D7F31AC086.
- Child assigned_suspended_before_resume=true / held_handle_IsProcessInJob=true. Parent registered self-deadline; child private kill-on-close Job before first instruction.
- Actual partial counts: {"call/passed": 165, "setup/passed": 166, "teardown/passed": 165}. These may advance after this checkpoint.
- Current full-host proof and live identities:

```json
{
  "native": [
    {
      "name": "parent",
      "pid": 59236,
      "created_ticks": 134372409491876359,
      "state": "MATCHING_ALIVE",
      "GetProcessTimes_match": true
    },
    {
      "name": "pytest",
      "pid": 54828,
      "created_ticks": 134372409525130230,
      "state": "MATCHING_ALIVE",
      "GetProcessTimes_match": true
    }
  ],
  "host_snapshot": {
    "method": "NtQuerySystemInformation_SystemProcessInformation",
    "self_crosscheck_GetProcessTimes": true,
    "host_System_PID4_visible": true,
    "query_status": 0,
    "process_count": 449,
    "buffer_sha256": "AD9BB8A7D7F2620B37D0B2C62227FA1CD6537926128A5215E363C4008ABB2549",
    "at": 1792767611.9497159
  }
}
```

Subsequent supervision must use actual launch/native creation ticks and result/failure/exit receipts, not require old PIDs to remain alive forever. While body03 is alive, do not edit execution source/tests/docs, start another body/heavy check, or restart because interactive exec wait returned.

## Outstanding gates and unchanged science

Only actual complete1792/5376 body PASS, unchanged fingerprint and native exit allow exclusive raw copies of candidate10, actual same-candidate spawn evidence and body03 inventory/result into official paths. Same-candidate final_preflight_contracts and real Sol/xhigh acceptance, fresh freeze quota, complete source manifest and723 Git-blob checks must precede one official freeze/driver launch. This checkpoint substitutes for none of those gates.

Prepare/history inheritance/registries/seeds were performed once. Protected history is588619 items across13 contexts; heavy SHA audit is NOT_RUN. Do not rebuild baselines or alter old failures. U/R retention design, paired repeats, fixed endpoints, CAL/DEV scope and independent numeric criteria remain Prompt103; H recommendation/F21 default unchanged. Formal Q1/Q2 each get one full attempt; failure goes to truthful delivery, not a repair/retry loop.

## Quota, Git and archival status

- Actual model gpt-6.1-sol/xhigh/Standard verified from current genuine turn_context. No Astra handoff.
- Last historical development quota:2026-10-23 19:46:01 Beijing, weekly49%, ordinaryUsageAllowed=true, Pro, reset1793293910. It is not a freeze/admission/closing credential. No quota reset purchased/used; no new quota API needed for this body.
- Report135 remains its historical intermediate checkpoint, raw SHA7CF0E1EF04710F4F19C5E119535F29E26115BD0A930C56E57A7A031791C7C216; not retroactively rewritten.
- Prompt103 already archived; this is next report136. Reports are outside execution source_files; its separate archival commit must preserve fingerprint.
- F55 code/report commits are local; no F55 push yet. Eventual unique frozen driver alone may make one source push and one terminal-report push, each ordinary30 seconds. No force push, main merge or Tag change.
- Ignored model/bank/raw traces are local SHA-indexed artifacts, not GitHub model backups. This is not a final report_receipt, delivery_postcheck or external_postcheck.

## Evidence SHA index

Paths relative to this F55 tree. Completed evidence indexed by raw bytes; live event file has no final SHA.

| Evidence | Raw SHA256 |
| --- | --- |
| prompts/103_STAGE_F55_ROLE_STATE_REPLAY_PROMPT.md | 61C4BCF39121793A60C7FE0D36060D0CC3E0B11C954FF1E3FB970A10BC805199 |
| reports/135_STAGE_F55_EXECUTION_PREFLIGHT_CHECKPOINT_REPORT.md | 7CF0E1EF04710F4F19C5E119535F29E26115BD0A930C56E57A7A031791C7C216 |
| runs/engineering_validation/stage_f55_role_state_replay/source_binding_candidates/candidate10.json | 242ACE2B2BDC48ECCC76F95B640BC363540B5A53BA04F3B29FDD4A6B612F9BBC |
| runs/engineering_validation/stage_f55_role_state_replay/qualification_test_map.json | 6CD0E7EEEECCB749D5C770E327A0A0467754975E1DDE1C3681A8455974BDB2B7 |
| runs/engineering_validation/stage_f55_role_state_replay/historical_context_registry.json | 03405E50F2D0FB60570600B3A75DA293744BFCEEEFC2E939C6214A097765D200 |
| runs/engineering_validation/stage_f55_role_state_replay/historical_authority_registry.json | E5786AA5F9E53880B1542DE6ED512DA3D494AFDC5AB3D08070F2CAE6973CD017 |
| runs/engineering_validation/stage_f55_role_state_replay/development/body_execution02/failure.json | 906561B433B9826A7ECDCBD8D380C07807532D13FED2DE4AEFBE2C7759D29B35 |
| runs/engineering_validation/stage_f55_role_state_replay/commands/body_execution02/exit.json | 1775BC1AC10DB98CD6A46B3A7F328E9F1EBCAEDDC559E40F9166A4FAFD4B4500 |
| runs/engineering_validation/stage_f55_role_state_replay/development/body_execution02/timeout_diagnosis.json | 2352FDF53BA843B8554CB40B49B4C16B3D7FECD46333BB75C60D051538E64DFB |
| runs/engineering_validation/stage_f55_role_state_replay/development/body02_timeout_native_fix/repair_plan_and_edits.json | 354597124E455A75AF7B017851861F3DCF3190C1D1ECC290B74782BB5A583EBA |
| runs/engineering_validation/stage_f55_role_state_replay/development/candidate10/qa_result.json | F1650C43C4B08F11898CD8BA9BD7DDADCD8D6345EE713FFC72580843AE5444A5 |
| runs/engineering_validation/stage_f55_role_state_replay/development/contracts15/pytest_events.jsonl | 874CA7A8A9878FB26A2BCB5AEC0FFAF7A8D691A7469EBDC998A7C814B015E36C |
| runs/engineering_validation/stage_f55_role_state_replay/development/compat04/pytest_events.jsonl | F2120E6E9233AB81B1390D6CF02DF9CD76763BC0FD2084624DDCDABCD8D97F2D |
| runs/engineering_validation/stage_f55_role_state_replay/development/compat04/source_spawn_inventory.json | 625F0D633964DDECBFE76DA354FFF96B67DD568E6ABB7B1CC43738E8B7BF1DF7 |
| runs/engineering_validation/stage_f55_role_state_replay/development/compat04/source_spawn_preflight.json | 7ED939E114EB43CAF5120BA08ED0093B402A9D1E0B2250B18DA30722C19B8D7D |
| runs/engineering_validation/stage_f55_role_state_replay/development/candidate10/instrument_evidence.json | A6944B3B207AD838D39A0E68274E1410986836D876B6C63C233A96EC553D7F67 |
| runs/engineering_validation/stage_f55_role_state_replay/instrument_targeted_9374001f/instrument_result.json | 05E56685AACDB27DFD95851C58157F8822AB9E93283DF5D70866318275830E0C |
| runs/engineering_validation/stage_f55_role_state_replay/instrument_targeted_9374001f/instrument_postcheck.json | 65B3DDE2D3E772429ABA0695AE82067CF14D6B090CA97C6E17C8A9542E209261 |
| runs/engineering_validation/stage_f55_role_state_replay/commands/instrument10/exit.json | 72F4402643B07BE3B71E2CDCB824D949C4C3CA45D27DEF28027EE610078CBDBB |
| runs/engineering_validation/stage_f55_role_state_replay/commands/postcheck10/exit.json | 846B5CAE19F9E538971F41A088DF83B6471AA417B9C8F7F14517435D68394C6A |
| runs/engineering_validation/stage_f55_role_state_replay/development/candidate10/local_blob_precheck.json | E018B02B5E6EF36B61BFF9A2BB638D597D7098562388CAD34A896332C489A26E |
| runs/engineering_validation/stage_f55_role_state_replay/development/candidate10/source_commit.json | C39AB18E38F6535830996D07477C302657EC71FCEC9D2C8C47E186BC54B6663A |
| runs/engineering_validation/stage_f55_role_state_replay/development/candidate10/native_before_body03.json | 847E281A45DEBED96094C7ABDBE9DD0FC39269D0B9452DB08AA8EEE5A49A5D5E |
| runs/engineering_validation/stage_f55_role_state_replay/development/body_execution03/launch_native_checkpoint.json | 24BA95D6D42742703F12ED4EDB89F4BDF8A8C5C91C600CD1BF5765A5AA0208E5 |
| runs/engineering_validation/stage_f55_role_state_replay/commands/body_execution03/launch.json | D169BF5D26495F0FAF5548DA116BC5B38FB4B672AD87437A2CE21640D82874E5 |
| runs/engineering_validation/stage_f55_role_state_replay/commands/body_execution03/job_assignment.json | 5023B1FE9FD706E62CD265A39DFB2E48E6C55B1FC6CFC8E2AABDB2F37A38D4F0 |
