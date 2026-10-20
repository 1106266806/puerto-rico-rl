# F47 Q1 failure and external safety handoff

F47 execution_status = INCOMPLETE_Q1_FAILED.
F47 supplemental_analysis_status = SEALED_NOT_STARTED.
F46 original_execution_status = INCOMPLETE_G5_FAILED_EFFECTS_SEALED.
Promotion = NOT_AUTHORIZED. H remains recommended and F21 default.

## Actual qualification failure

The one authorized night driver started on 2026-10-20 at about 17:25 Beijing under
Sol6.1/xhigh, frozen source commit 0b18832b0e1eb2a2867325b50cc28fa46f422fbb.
The first Q1 command collected the full 1303-test set. Seven tests passed; the eighth,
tests/integration/test_h_frozen_selection.py::test_h_model_api_full_game_and_semantic_replay,
failed. POST /api/human-games returned HTTP503 instead of HTTP200 with the generic
frozen-model loading/session-persistence error. Pytest stopped after this failure:
1 failed, 7 passed in 3.33 seconds. Q1 is FAILED, not partially passed. The other 1295
tests and the remaining eleven qualification commands were not completed.

The protocol forbids retrying a full failed qualification. Frozen execution code was
not modified, and Q1 was not repeated. Q2, the one-time budget, original-data integrity,
fixed replay, statistics, independent numeric/history audit and effect release were
NOT_STARTED. No new scientific training, CAL or DEV game was dispatched; the original
CAL640 and DEV6400 data remain retained and sealed. Development checks in Report106/107
are preserved but do not satisfy the failed complete Q1.

## Bounded read-only diagnosis and limits

The frozen H provider fixture completed its initial model load before the failing
request. The request created one human session directory, which remained empty after
failure. Static inspection found that the session journal's generated temporary
manifest path is 262 characters under the deeply nested Q1 pytest temporary root.
The journal uses ordinary Path/open and os.link publication. This is a plausible
Windows long-path integration boundary. The API catches the underlying ValueError,
OSError or RuntimeError and returns a generic503; the exact inner exception was not
preserved in this test assertion. A read-only probe of the nonexistent temporary
name returned ENOENT and does not prove the original cause. Therefore a particular
Win32 error, failing write/link operation or model defect is NOT confirmed.
No full game, test, or failure reproduction was rerun after Q1 failed.

The immediate engineering lesson is that the targeted checks omitted this complete
human-session persistence path under the actual qualification temporary root. The
Sol independent review did not detect that integration boundary before admission.
A separately authorized future repair should first capture the original exception
and verify a controlled short test-output root or uniform extended-path handling,
covering full real-model human-session persistence and replay before another frozen
qualification. This report does not start that work or a new experiment.

## Actual failure delivery and backup

The driver saved standard-library minimal_failure and minimal_content_receipt before
Git diagnostics, then created Report108 and report_receipt. Content postcheck and the
independent observer's external_postcheck_result both passed. This verifies that the
repaired failure-delivery path functioned in the actual failed Q1 run.
Report108 was committed as edf8fd51fb8eb7371059a548f2174403c2b161ee and the terminal
report push succeeded to origin/codex/stage-f47-f46-repair-and-reaudit. That push also
backs up the preceding implementation commits. One ordinary push was used; no source
push was attempted because Q1 did not pass. This additional diagnostic safety report
is saved in a separate local commit, with no extra remote push or repeat deliver.
Model weights, original shards and traces remain local ignored assets with SHA indexes.

Actual closeout quota: 13% weekly used, approximately 87% remaining, Pro; the timestamped
raw API evidence is local quota_observations/closeout.json. No reset or purchase was
used. The target of retaining at least60% weekly quota is satisfied by this observation;
usage is shared across the account and this is an observed value, not a future guarantee.

## Native safety and preserved window

The observer held the real driver handle, verified its private Job exited, checked the
full registered population and published external_postcheck_result. A subsequent
chat-side NtQuerySystemInformation double snapshot independently proved the observer
itself absent. The pre-closeout external check covered862 identities, with no matching
alive identity, UNKNOWN or controller lock. All linked Report108/content-postcheck
SHA values were checked. Additional safety-evidence writers are registered and bounded;
the final chat-side snapshot must also prove the final writer's exit. A content receipt
cannot certify its own writer exit, and cleanup does not turn Q1 into PASS.

The initial planning/window/source/budget originals remain unchanged; there is no new
budget. The original absolute deadline remains2026-10-21 08:30 Beijing; this failure
branch closes early rather than consuming the rest of the night. No second guard,
driver, qualification or scientific phase was added. The f39-f41 heartbeat was still
paused when Q1 failed, so a recurring F47 execution monitor was never activated.
The existing heartbeat and the17 older heartbeats must remain paused after closure.
No main, Tag, H1, protected original source or user service was modified. No merge or
next experiment is authorized.

## Evidence index

Original failure and stdout: engineering commands/Q1_01/output.log,
Q1/pytest_events.jsonl, commands/q1/exit.json and driver_failure.json.
Actual failure content: engineering delivery/minimal_failure.json and
minimal_content_receipt.json; runs report_receipt.json and delivery_postcheck.json.
Actual exit: engineering driver_external_exit.json, root_job_binding.json,
external_postcheck_result.json and the separate safety_handoff native proof.
The safety_handoff/result.json binds this report, source manifest, original receipts
and all failure evidence by SHA. Its final external chat proof is recorded separately;
it does not replace the original F47 or F46 failure evidence.
