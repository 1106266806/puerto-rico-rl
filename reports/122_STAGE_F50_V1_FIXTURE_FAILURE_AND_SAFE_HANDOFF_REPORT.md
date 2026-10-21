# F50 V1 fixture failure and safe handoff

F50 execution_status=INCOMPLETE_V1_FAILED. supplemental_analysis_status=SEALED_NOT_RUN. promotion_status=NOT_AUTHORIZED. Safety closure is independent from execution success. Original CAL640 and DEV6400 remain read-only and sealed, with no added scientific games, updates or seeds. H remains recommended; F21 remains default. F46—F49 failure history is unchanged.

## Actual full qualification failure

The sole V1 started on2026-10-21 at about16:55 Beijing with frozen source SHA D8C3DCA6A59F0B18117E6C23B010B105EF2946E0A4525C2DDBAEF7CCBE6F4A12,573 committed execution dependencies and27 frozen artifact bindings. Astra source commit3ed007d1d9383b4afb4fc0d658de213b8f754104 and Sol authorization/review commit a072e4a8de341c4c9fa3aad58124c61be20331b7 are preserved. Actual model Sol6.1/xhigh/Standard.

Pytest collected1475 items, then stopped with286 passed and1failed in283.55seconds. The remaining1188 nodes were not executed. The following11 qualification commands were not started. There is no fullV1 PASS and V2 was not started. The failure is:

`tests/training/test_f43.py::test_execution_context_exposes_bound_inputs_and_source` at line273 calls `ExecutionContext().validate()`, which reads the default F43 context rooted in the new F50 checkout. The missing file is:

`runs/evaluation/stage_f43_fresh_seed_retention_replication/implementation_window.json`.

This is a historical fixture integration omission. F50 prepare authenticated copies for F44 and F46/F47/F48 context fixtures, but omitted the F43 fixture. New-tree test functions and contexts correctly ran from the new checkout, so the old window was not implicitly available. Full node collection mapping proves tests are included; it does not prove all runtime fixture dependencies exist. The targeted seed consumers and Sol review did not exercise this F43 context contract. The earlier independent readiness conclusion in Report120 is superseded by this actual V1 failure; its historical original is retained. This omission should have been caught during preflight.

The original F49 failing node `test_f41_restart.py::test_trace_json_roundtrip_preserves_real_replay_and_rejects_event_change` PASSED in the actualV1. Thus the reported V1 error is specifically the missing F43 fixture. No scientific data validity or mechanism effect conclusion follows from this engineering failure.

## Preserved evidence and unstarted work

- Full pytest stdout, setup/call/teardown events, command launch/exit and frozen identities remain in the F50 engineering root. No frozen execution source was edited and V1 was not repeated.
- Original failure delivery Report121 was published before optional Git; report_receipt, delivery_postcheck and independent observer external_postcheck SHA chain verify. Report121 SHA7F764759981C91D4E10A3B35FCFC520C9B440A636EBFCBE4344DF5CAB6CDF579.
- Original report_receipt SHA39F91CF949E2954608E0DCE4E34B4C9D5231CE236517CFE167FDCD0E2E1EE909; delivery_postcheck SHA7A87C16D6C11BEFB3CD2DE8060747560BB00D98FE34109DF68C7DAB217F30E48; external_postcheck SHA9F1B5ED43F264F015A10AA105FA16A08454E6FB43CA37A1906A242108AEC37EF.
- One-time postV1 budget/admission, all1760-transaction integrity checks, fixed1600-game replay, V2, sealed statistics, independent numeric audit, final385312-file historical SHA and effect release were NOT_STARTED due to FAILED_V1. Do not label them time/quota refusal or fill missing counts with zero.
- V1's completed tests include originalH/F21 and storage/fault cases as shown by the actual event log, but no partial testing replaces the full12-command gate. Development76/1475 mapping and Astra engineering evidence remain developmental evidence.

## Safety and backup

The observer held driver59468/ticks134370465525120299, confirmed its exit(returncode1) and private Job closure. Guardian66440/ticks134370465540396484 exited(returncode0); observer68708/ticks134370465511709549 itself was then independently absent in chat-side Nt native double snapshots. No controller lock remains. All three stderr logs are retained.

Before this additional safety writer, chat-side full-population proof covered765 identities, all exited with no UNKNOWN or matching alive and no locks. That proof SHA4012E5BA90A6E82B1696BDE84B0FADDEB79A40E624E892A1B5849ED8A5170C93. This report's content writer is registered and bounded; it cannot certify its own exit. Further report/Git writers are included in the final external full-population proof after actual exit, with safety_handoff/result.json as the content index.

Report121 was locally committed as ecf32f554b54ba0d50d5f90d558f1753d25aefc8 and one normal terminal-report push succeeded to origin/codex/stage-f50-seed-binding-repair-and-reaudit, including source commits. The postV1 source push stage was never reached. This additional safetyReport122 receives a local commit only; no extra push is made. Model weights/shards/traces remain local ignored assets, not a GitHub model backup. No main merge, Tag change or user service change.

Closure API observation2026-10-21 17:10:29 Beijing:43% weekly used, about57% remaining, Pro, reset1793082816. Raw evidence is local quota_observations/closure.json. Prompt97 still records the user's authorization above50%; this failure was unrelated to quota. No purchase or reset was used. Original08:30 hard deadline and T0 are not changed; the run safely closes early. After complete external closure, pause this heartbeat; old17 stay paused, no next experiment starts automatically.

## Follow-up recommendation, not executed

A future authorized repair should enumerate historical ExecutionContext/window/source-manifest dependencies as a single authenticated fixture registry, copy required immutable bytes into only the new tree with origin/SHA provenance, and preflight every direct historical context contract under the exact formal plugin/environment before freezing. Cover F43/F44/F45/F46 and all inherited contexts, not only the most recently missing file. Preserve original assertions; do not redirect module globals, silently fall back, skip the test, or patch this already-failed frozen V1 and rerun it. No such repair or new qualification was started in F50.
