# Stage F7.1 R2/R3/R4 Encoder Performance Optimization Report

Date: 2026-09-02
Prompt: `prompts/24_STAGE_F7_1_R2_R3_R4_ENCODER_PERFORMANCE_OPTIMIZATION_PROMPT.md`
Branch: `perf/stage-f7-1-r2r3r4-encoder-performance`
Optimization commit under test: `8c17ef795529d01e61e52bd4492ace750414b51a`

## Executive Decision

`F7_PERFORMANCE_READY`

The R2/R3/R4 encoder path is ready to pass the F7 performance gate. The optimization was limited to relational-summary batching and output-buffer construction. V2/V3 feature formulas, dimensions, action interfaces, reward logic, network definitions, training schedules, opponent registries, and public-information boundaries were not changed.

No PPO smoke run, PPO update, V2/V3 training continuation, battle evaluation, M1-H1 evaluation, promotion, or champion change was performed by this prompt.

## F7 Blocker Carried Forward

Report 26 recorded a process-gate pass but a lightweight performance gate failure: V3/V2 batch-size-4 latency was `397.3 / 189.3 = 2.0988x`, above the hard `2.0x` limit. The full earlier 6,763-state result was approximately `1.9176x`, so this task established a deterministic multi-subset benchmark before changing the implementation.

## Baseline and Profile

The pre-change baseline was frozen for all `6,763` frozen states before the source change. Baseline array digests were:

| Output | SHA-256 |
|---|---|
| V2 | `3EF9639B95E6EEC7670CAB8B2ED62CDC876AD9EF5AF0833FA0E494B5DC35BA65` |
| Relational R2/R3/R4 | `C34756903E0597228A31CEC9EB543E0AC0CB62287DA4365CDC1C5F90E88F9AD0` |
| Full V3 | `00316DADA458CB9A54248B04DCBEBD1F7085BAC1628FD5408B3E7A57F50F026A` |

The pre-change batch-4 profile identified `_build_relational_batch` as the dominant hotspot. Its cProfile sample accounted for about 57% of the sampled cumulative time, with repeated array conversion, stacking, and reduction calls. Representative pre/post component medians (microseconds) were:

| Component | Before | After |
|---|---:|---:|
| F6 prototype relational path | 1566.9 | 1607.9 |
| Relational scalar batch of 4 | 575.7 | 605.9 |
| V3 batch of 4 | 340.0 | 271.9 |
| Relational batch of 4 | 305.2 | 234.0 |
| V2 batch of 4 | 180.0 | 175.6 |
| V3 single lane | 170.7 | 172.4 |
| V2 single lane | 44.6 | 44.0 |
| Shared summary | 128.5 | 130.1 |

The F6 prototype and scalar reference paths are diagnostic references; the optimized production comparison is V2 versus batched V3.

## Optimization Iteration

One optimization iteration was used:

- replaced repeated `np.stack([np.asarray(...)])` calls for fixed relational fields with one typed array construction per field;
- merged ship-goods and trading-house reductions into shared broadcasted reductions;
- merged building-presence checks into one broadcasted reduction;
- vectorized the role-contested calculation;
- filled preallocated V2/V3 output buffers instead of repeatedly concatenating row arrays.

The change introduced no persistent cache. The output buffers are local per-call workspaces and do not retain state between games or observations. No formula, feature order, feature dimension, mask, or information boundary was changed.

## Semantic and Interface Equivalence

The post-change comparison against the frozen baseline passed for all `6,763` states:

- V2: bitwise identical; maximum absolute difference `0`; differing elements `0`.
- Relational output: bitwise identical; maximum absolute difference `0`; differing elements `0`.
- Full V3 output: bitwise identical; maximum absolute difference `0`; differing elements `0`.
- R2 `[0:4]`, R3 `[4:11]`, and R4 `[11:17]`: each bitwise identical.
- Batched relational output versus scalar reference: exact, shape `[6763, 17]`.
- Batched V3 output versus scalar lane evaluation: exact, shape `[6763, 464]`.
- All outputs finite; relational values remained within the expected `[-1, 1]` range. Full V3 base columns were checked according to their native ranges rather than incorrectly applying the relational range to the complete vector.

Initial-policy equivalence also passed on `1,000` states: logits, value, and masked probabilities had maximum delta `0`, with zero argmax mismatches.

## Information and Seat Audits

- Public-information audit: PASS. Forbidden hidden fields and terminal outcomes were rejected; no secret opponent VP or hidden plantation-deck order was exposed.
- Seat rotation audit: PASS for `128` states × `4` viewers (`512` checks).
- No normal observation or RL action contract was changed.

## Stable Benchmark Protocol

The benchmark used deterministic SHA-256 state-id subsets, batch size `4`, deterministic padding for the final lane, `200` warmup calls per timing block, `7` repetitions per block, and alternating V2→V3 / V3→V2 measurement order in the same process and state lists. Reported latency is the median mean-per-batch latency. The p95 column is the median of per-repetition p95 ratios.

| Subset | States | V2 median (us/batch) | V3 median (us/batch) | V3/V2 median | p95-ratio median | Ratios > 2.0x |
|---|---:|---:|---:|---:|---:|---:|
| B1 | 500 | 191.3928 | 274.8096 | 1.434416 | 1.431112 | 0 |
| B2 | 2,000 | 190.4930 | 274.2516 | 1.443788 | 1.446648 | 0 |
| B3 | 6,763 | 190.8957 | 274.1021 | 1.435873 | 1.435442 | 0 |

Aggregate median ratio: `1.436250x`. Every subset passed the hard `<=2.0x` limit, the stability `<=1.9x` limit, the preferred `<=1.8x` target, and the suggested p95 `<=2.0x` tail check.

For comparison, the pre-change stable benchmark medians were B1 `1.9061x`, B2 `1.8795x`, and B3 `1.8661x`, with aggregate `1.8850x`; its hard and stability gates passed but its B1/B2 p95 tail check failed. The single optimization removed that tail failure.

## V2 Slowdown Guard and Absolute V3 Improvement

Relative to the pre-change stable benchmark, V2 median latency changed by:

- B1: `+1.41%`
- B2: `+0.03%`
- B3: `+3.92%`

The maximum measured V2 increase was below the allowed `10%` guard. V3 improved by approximately `23.70%`, `23.47%`, and `20.16%` on B1/B2/B3 respectively. All final V3 medians were at or below `274.81 us/batch`, below the `357.6 us/batch` absolute-improvement target derived from the `397.3 us` blocked reference.

## Memory, Cache, and Reproducibility Audit

- No persistent encoder cache was added; cache result: `N/A`.
- No checkpoint, replay buffer, training cache, log, or other large artifact was staged.
- Benchmark and comparison artifacts remain under ignored `runs/strategy_diagnostics/stage_f7_1/`.
- The benchmark process reported one Python process; no extra trainer or evaluation worker was left running.
- Cross-process replay remained deterministic for `5` games across `10` random/explicit-Governor configurations, `2,703` decisions, and a SHA-256 replay digest.

## Final Gate

| Gate | Result |
|---|---|
| 6,763-state semantic equivalence | PASS, bitwise |
| Batch/scalar R2/R3/R4 equivalence | PASS, exact |
| Initial policy equivalence, 1,000 states | PASS, exact |
| Public-information audit | PASS |
| Seat rotation audit | PASS |
| B1/B2/B3 hard ratio | PASS |
| Stable ratio and p95 tail | PASS |
| V2 slowdown guard | PASS |
| Absolute V3 improvement | PASS |
| PPO/training scope boundary | PASS, not run |

Final decision: `F7_PERFORMANCE_READY`.

## Validation

The following checks passed after the optimization commit:

- `python -m pytest -q`: `226 passed`.
- `ruff check src tests scripts validation`: PASS.
- `python -m compileall -q src scripts tests validation`: PASS.
- Targeted mypy over the changed encoder, benchmark, F7 modules, and performance tests: PASS; no issues in `9` files.
- `pytest -q tests/training/test_stage_f7_1_performance.py tests/training/test_stage_f7_ablation.py`: `10 passed`.
- `python scripts/play_random_games.py --games 1000 --seed 0`: PASS; `269,603` decisions.
- `python scripts/validate_cross_process_replay.py --games 5 --seed 7000`: PASS.
- `python scripts/validate_stage_f7_preflight.py --limit 1000 ...`: PASS, including initial policy equivalence, semantic checks, public digest, and seat rotation.
- `python scripts/benchmark_stage_f7_1.py --mode compare`: PASS for all `6,763` states.
- `python scripts/benchmark_stage_f7_1.py --mode benchmark`: PASS for B1/B2/B3.

No PPO smoke, optimizer update, checkpoint creation, battle replay, or M1-H1 evaluation was run because those are outside Prompt 24 and require the next continuation prompt.

## Archive and Git Handoff

- Executed Prompt: `prompts/24_STAGE_F7_1_R2_R3_R4_ENCODER_PERFORMANCE_OPTIMIZATION_PROMPT.md` (already present; not duplicated or renumbered).
- New report: `reports/27_STAGE_F7_1_R2_R3_R4_ENCODER_PERFORMANCE_OPTIMIZATION_REPORT.md`.
- Source and benchmark commit: `8c17ef7 perf: optimize F7 relational batch encoder`.
- Report commit: created after the report was checked and staged.
- Main was not modified, merged, rebased, tagged, or force-pushed.
- Existing untracked historical Prompt archives were preserved and excluded from staging.

## Next Recommendation

Use the next explicitly authorized F7 continuation prompt for a lightweight performance confirmation, then follow its process/performance gates before any V2/V3 PPO smoke or the planned `+100,000` environment-step continuation. This report does not select a new champion or authorize promotion.
