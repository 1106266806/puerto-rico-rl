# F44 implementation and failure analysis

Status: ENGINEERING_IMPLEMENTED; full G1 not yet started. Scientific evaluation games: 0. This is not experimental success.

## Authorization and isolation
The user explicitly selected GPT-6 Astra/high and authorized autonomous overnight execution, preferring the failed experiment's original content. F44 is a new managed worktree from 2b469177804b7a24964ddc776da1dc5e3150a595, branch codex/stage-f44-fresh-seed-retention-restart. Actual turn_context confirms Astra/high. T0=1792263104.0539875 is not reset. Absolute cutoff remains 2026-10-18 12:00 Asia/Shanghai.

The scientific design remains H+OLD_s0C/s1C/s2C, X01/D01, 64 new shared evaluation seeds and all four seats: 512 tasks/2048 games. No scientific training/PPO updates, candidate selection or promotion. H recommended; F21 default. Full G1 and G5 and one conservative budget remain mandatory. The separate F44 deadlines are 05:30 engineering/source, 10:00 compute/G5/statistics, 11:30 independent/heavy audit, 11:45 network cutoff, 11:55 postcheck, 11:59 reap, noon actual exit.

## F43 evidence and known cause
F43 full G1 stopped at one failure after 957 pytest passes (5898.88 seconds); the remaining validation commands and science did not run. The failing replay test imported static f42_context.ENGINEERING and attempted to read an absent seed_manifest beneath the F43 worktree's F42 path. Its compatibility fixture deliberately clears the outer experimental context for inherited unit tests. This is an input-location defect; the test did not reach its game/replay assertions. It is not evidence that model/subscription changes caused pytest failure.
F43 Report98, old locks/receipts, cutoff and source are unchanged. Prior external native proof covered all 521 registered identities (absent/PID reused), no live/unknown identities or locks. Its writer content/exit proof passed; full G1 and heavy historical SHA audit did not. Do not relabel this failed experiment COMPLETE. Bound receipt SHA values are in C:\Users\Lenovo\.codex\worktrees\f44-fresh-seed-retention-restart\波多黎各\runs\engineering_validation\stage_f44_fresh_seed_retention_replication\f43_failure_investigation.json.

## Repairs
Three inherited replay tests now obtain an explicit SHA-bound validation seed manifest and the real G1/G5 namespace. Missing SHA or altered content rejects. Every original action/terminal/RNG/replay assertion is retained. Explicit F44 context delegates only engineering instruments, with inherited production entrypoints refused even if context environment is absent while this window exists.

A targeted suite exposed a second latent issue: the old observer fixture used the now-expired historical production deadline and failed with `invalid native deadline` before binding its driver. The new-worktree legacy observer accepts a bounded <=900-second explicit deadline only for an INSTRUMENT fixture. Normal historical production keeps its old deadline. Original unknown-exit/lock/archive/safe_to_sleep assertions remain unchanged. New tests reject expired/nonfinite/overlong fixture deadlines and prove that production ignores a supplied replacement deadline.

## Actual verification
- Initial targeted suite: 186 passed, one observer-fixture deadline failure; raw failure retained, not a G1 attempt.
- Repaired targeted compatibility/new protocol/H API suite: 191 passed in 100.43 seconds.
- Separate G5-seed environment: all three original replay consumers passed (see exact timing below).
- Repository Ruff PASS; execution/test format checks PASS; 71 src files mypy PASS; 35 execution scripts mypy PASS, followed by successful mypy recheck of repaired observer; compile PASS.
- Frontend: 6 tests PASS and build PASS.
- All 84 registered preflight development identities verified exited/reused through two native snapshots before final source binding. The failed synthetic fixture lock was retained under a distinct failed_fixture name after its owner was proven gone; original failed log is unchanged.
- No new six-route update/64-game representative measurement is claimed yet; these are required in actual complete G1 and independently in G5. Earlier F43 TARGETED results are not copied into F44 acceptance.

## Input and source evidence
Read-only original 256-task/1024-game input identity verified. Historical seed scan includes 3379 manifests and 825 bounded progressions, including failed F43 reservations. New science seeds: 480000980..480001043 inclusive. Engineering namespaces are separate; bootstrap10000/RNG44044 is fixed before science.
Protected historical baseline: 240615 files; prior SHA baseline plus unchanged metadata and new-file hashes. Full heavy SHA verification still awaits final audit.
Current 445 execution dependencies source manifest SHA: AD120E6CEFB4625A3CD63A228C79589B2F6E394066441D509FDCC1EF1408084E. Earlier development manifests/task inventories are preserved under maintenance development_freezes/01 and /02. Window/input/seed/history manifests were not reset.

## Remaining acceptance and supervision
Commit and verify local Git blobs; launch exactly one bounded full-G1 driver. Only after full G1 may it publish the single budget and admit 2048 scientific games. No automatic full-G1 retry and no G5 repair loop. Insufficient time yields an honest engineering checkpoint without reducing seeds, coefficients or checks. Complete scientific evaluation, all dual replay, full G5, independent statistics/history audit, delivery and writer/observer external exit proof are all required for COMPLETE.
Reuse f39-f41 heartbeat for F44 every30min, Astra/high; old17 remainPAUSED. Native held handles, private kill-on-close Jobs, guardian, observer and watchdogs enforce deadlines independently. Two ordinary pushes max30 seconds each; remote failure does not prevent otherwise-admitted local work. Models/raw assets are ignored local assets, not GitHub model backup.

Git: no main merge, no Tag changes, no force push, no deployment. Current development edits are reviewed and will be committed; the eventual commit/native launch are recorded separately. Prompt archive: prompts/87_STAGE_F44_FRESH_SEED_RETENTION_RESTART_PROMPT.md. Final Report100 or next actual number will record full outcomes; this implementation report is not terminal acceptance.

G5-seed targeted output:
```text
...                                                                      [100%]
3 passed in 25.71s
```
