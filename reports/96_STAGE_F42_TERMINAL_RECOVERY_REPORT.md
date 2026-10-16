# F42 terminal recovery and delivery addendum

This addendum preserves Report95 and every original result, source manifest, budget, window, failure, and receipt. It does not rerun analysis, G1, G5, independent statistics, or the heavy historical audit. Frozen scientific and execution source remains unchanged.

## Completed evidence

- G1: all 12 commands PASS; 1055 pytest tests PASS; wall 6544.474592447281 seconds.
- G5: all 12 commands PASS; 1055 pytest tests PASS; wall 6268.931916236877 seconds.
- Offline analysis: 256 tasks / 1024 existing games, 47047 fixed sampled states, 141141 comparisons; 6127 legal greedy differences reproduced. Wall 45.398919343948364 seconds.
- Independent Python-fsum/max and seed-multiplicity audit: PASS, 13660 checked values; maximum absolute error 5.684341886080801e-13, below 1e-12.
- Heavy history audit: 236361 files, full SHA and metadata PASS. The supplemental postcheck repeated file-set/metadata and original-checkout protection, without replacing the heavy audit.
- Scientific new games, model inference, training samples, PPO updates: zero. Engineering instruments remain separate.

## Automatic terminal failure and its limits

At 2026-10-17 05:30:26 Beijing time, the original observer recorded failure because its terminal postcheck returned 1. The exact rejection was a matching live registered identity: PID50624, creation ticks134366598200315569.

The immutable native ledger identifies that identity as terminal_postcheck/descendant, owner PID40692 / ticks134366598199560739. The postcheck allowed itself and the observer while checking the global registered ledger, so its own still-live registered descendant caused the fail-closed rejection. The saved ledger does not contain the descendant executable image or its business role; neither is inferred here. The original observer_failure.json, terminal command output, exit record and postcheck failure remain unchanged. They are not reclassified as normal successful closure.

The driver's private command Job closed after the postcheck returned, and later external native snapshots proved the failed postcheck, its descendant, the original observer, driver and guardian had all exited. No PID-reused process was terminated. No automatic postcheck source was changed after G1.

## Supplemental independent safety chain

A maintenance-only helper was saved under runs/engineering_validation/stage_f42_offline_retention_audit/terminal_recovery_01/recover_postcheck.py. Its complete actual code was reviewed before use. SHA256: 57EA77541E51C377D3FE17190348B1694545637CC635B7855DF48F3750EACF45.

1. The supplemental postcheck writer held an authenticated self-process deadline handle, registered its PID/ticks, and had an actual <=900-second / 10:35 cutoff. It verified all final/validation/analysis/audit/report SHA bindings, original failure bindings, full regression results, source Git blobs and current protected-history file set/metadata. It published delivery_postcheck.json only after those checks passed.
2. Writer PID7660 / ticks134366605878459836 completed at 05:43:20 Beijing time; wall 10.999640464782715 seconds. Its exit was externally verified by another process using two native snapshots.
3. External verifier PID32484 / ticks134366606081125144 published external_postcheck_result.json at 05:43:30. It verified the postcheck writer and original observer had actually exited. That verifier then exited; the calling chat independently checked all1136 registered identities using two fresh NtQuerySystemInformation snapshots with self GetProcessTimes layout checks: 1135 absent, 1 reused, no matching survivor or UNKNOWN, and no controller lock.
4. This addendum writer and later Git receipt writers are themselves registered. A further read-only external native check after those writers exit is required before the chat announces safe_to_sleep. JSON writers deliberately do not certify their own exit; their safe_to_sleep=false fields retain that boundary.

Bindings:

- delivery_postcheck.json: 8D7C7351510AF2D959DDD7B07D54B57C060FE91DAC61629698F798C17BB003F7
- external_postcheck_result.json: 372DCBFF4D101AA469417FE726EBF9FB64AD934098E0192F118F7DE0F43B2560
- preserved observer_failure.json: B55310A3B7F0701E2D672361C09D42A3A033BB8DF8D08EBCE93EE9EB6FC8617E
- Frozen source_manifest.json: FD817CD08B96B87A06D3E09310E77545C58FCCD3DBEFA6EE209630D1FB49CEEE

## Findings and the next experiment

On X01, OLD_s0C and OLD_s1C each lose 0.109375 mean-rank units relative to H; neither rank-loss sign reverses when any one evaluation seed is removed. Each has negative rank gain at 3 of 4 focal seats. OLD_s2C has a small +0.015625 rank gain and one leave-one-seed-out reversal; it does not repeat the same rank-loss pattern. All three have negative first-place-rate point differences, with uncertainty reported in Report95.

On fixed H-origin role states, X01 greedy disagreement is about13.7%-14.3%, while D01 is about21.3%-22.7% even though D01 endpoint performance is better. Average H-preferred-action probability drops on X01 are -0.005783, +0.019439 and +0.001980; D01 drops are larger. A simple claim that more policy deviation causes the X01 loss is unsupported. X01 includes both close-ranking exchanges and changes with H margin above0.10. These probability margins are not action values.

These are post-hoc descriptions of fixed endpoints and existing games, not independent confirmation or action-level causal evidence. No K endpoint was trained. A beta0.10 versus0.20 paired experiment remains a future independent experiment; this round provides no K learning-effect evidence.

The measurement analysis passed its independent numeric checks. The automatic terminal chain failed one real deployment scenario despite G1/G5 passing. Before a large unattended experiment, fix the handling of postcheck-owned runtime descendants and add a real end-to-end failure/closure regression in a new source-admitted window. This supplemental safe closure is not evidence that the unchanged automatic supervisor is ready for that use.

Fixed outcomes: H recommended; F21 default; candidate NOT_SELECTED_BY_DESIGN; CONFIRM NOT_PLANNED; promotion NOT_AUTHORIZED; formal training NOT_RUN; learning effect NOT_EVALUATED.

## Git, backups and archive

Branch: codex/stage-f42-offline-retention-audit.
Source commit4702094b028b770b215e061ff93a83e4e6de3054 and main Report95 commit2c5f4e59989bbb758e9c767a01e154a076b62d3d were each ordinarily pushed and remotely verified. The two authorized push slots are exhausted. This addendum is saved in a subsequent local commit only; no third push is attempted. Raw inputs, trajectories and maintenance receipts remain local ignored assets, not GitHub model backups.

No main merge, tag, deployment, new experiment, historical overwrite or user-service change. The original33 untracked files and main/tags remain protected. Prompt85 is reused unchanged; Report94 is the implementation record, Report95 the analysis record, and this Report96 the terminal-recovery addendum. Completion notification must follow the last external native check, and the current heartbeat must then stop while old17 remain paused.
