# Stage F.1 Cross-Round Planning, Production Timing and Sample-Weighted Curriculum Repair

## 1. Execution summary

- Prompt: prompts/16_STAGE_F1_CROSS_ROUND_PLANNING_PRODUCTION_TIMING_AND_SAMPLE_WEIGHTED_CURRICULUM_REPAIR_PROMPT.md
- Protocol: ppo_stage_f1_sample_weighted_curriculum_v1
- Execution date: 2026-08-28
- Branch: feature/stage-f1-cross-round-production-curriculum-repair
- Overall bounded-validation result: PASS
- Long PPO training/resume: NO
- Checkpoint written or selected: NO
- Champion promotion or league promotion: NO
- Track A training opponent pool: NO Expert Bots

This run implemented and validated the Stage F.1 diagnostic/repair layer only. It did not start a new PPO run and did not use Stage F, Stage E, E.1, or failed checkpoint artifacts as a training start.

## 2. Protected baseline and isolation

The official champion remains D0:

~~~text
checkpoint: runs/ppo_baseline/stage_d_curriculum/phase3/resume_after_pause_1150000_to_1300000/checkpoints/step_001300000.pt
global_step: 1,300,000
sha256: DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90
~~~

The Stage F best checkpoint at 1,450,000 steps (562768521E25516FF5E038B6A60AB620C97E706C4A40A99DCBF4C72E302C4AE4) remained diagnostics-only. No checkpoint was overwritten or promoted. Track A and Track B remained isolated: the v4 Expert Bot registry is local/diagnostic and its formal-training and Track-A-opponent flags are false.

## 3. Track A — cross-round strategy and production timing

The implementation adds a rules-visible cross-round planning layer in src/puerto_rico/bots/cross_round_planning.py. It models relative advantage, next-round initiative, Governor reserve, setup/follow-up value, production handoff risk, production windows, goods-supply pressure, exit safety, and timing-aware role/action scores. Hidden plantation order, opponent secret VP, and other omniscient fields are not used.

### P01–P07 acceptance status

| Protocol | Result | Evidence |
|---|---|---|
| P01 Relative Advantage | PASS | Public structural/production advantage and reserve signals |
| P02 Next-Round Initiative | PASS | Governor rotation and next-round position/initiative |
| P03 Governor Reserve | PASS | Reserve value and delayed conversion/role scoring |
| P04 Cross-Round Setup | PASS | Setup, follow-up, induced-response and sequence value |
| P05 Production Handoff Risk | PASS | Theoretical production → public supply → Craftsman order → expected actual production |
| P06 Production Window Control | PASS | Timing engine, monopoly windows, missed-cycle and exit control |
| P07 Goods Supply Pressure | PASS | Scarcity, denial, ship/storage exit safety and public token pressure |

### Scenario matrix

All scenarios S01–S15 passed deterministic acceptance checks. The required representative relationships also passed:

| Check | Scenarios | Result |
|---|---|---|
| Market reset / induced response | S08 vs S09 | PASS |
| Temporary Coffee monopoly window | S06 vs S07 | PASS |
| Goods-token denial and production order | S10 vs S11 | PASS |
| Unsafe exit vs Warehouse/Wharf buffer | S12 vs S13 | PASS |
| Governor/position and handoff effect | S01 vs S02 | PASS |
| Skip-Craftsman scarcity correction | S14 vs S15 | PASS |

The scenario artifacts are in runs/strategy_cross_round/stage_f1/scenarios/ and are local ignored outputs.

### Expert behavior version and freeze

The behavior layer was upgraded for diagnostics to:

~~~text
StrategicHeuristicBot: cross-round enabled
SLD_v3: SingleLuxuryDiversifiedBotV4
QB_v3: QuarryBuildingBotV4
HHE_v3: HaciendaHospiceExpansionBotV4
registry: expert_pool_v4
registry sha256: 86561195CE2930C106A65F5AD80D4FB108CF0D700E8C5A98C39F6B25CE437118
~~~

The freeze decision is FROZEN for the behavior contract/registry of Strategic, SLD_v3, QB_v3, and HHE_v3. This is not a strength-promotion claim. The bounded paired benchmark is diagnostic only; no candidate was promoted into PPO training or the Track A opponent pool. No third Expert Bot was added.

### Paired benchmark

The old and new policies used identical seeds, seat rotations, and contexts (RRR, SSS, D0, EXPERT_MIXED). The bounded run covered 256 games total: 32 paired games per old/new comparison, across four comparisons.

| Pair | New vs old | Games | Avg rank improvement* | Avg score delta | Rank better | Rank non-worse |
|---|---|---:|---:|---:|---:|---:|
| Strategic | cross-round Strategic vs legacy Strategic | 32 | +0.0938 | +2.469 | 12.5% | 90.6% |
| SLD | SLD_v3 vs SLD_v2 | 32 | -0.0313 | -0.656 | 6.3% | 90.6% |
| QB | QB_v3 vs QB_v2 | 32 | -0.0625 | -2.094 | 0.0% | 93.8% |
| HHE | HHE_v3 vs HHE_v2 | 32 | -0.0938 | -0.781 | 0.0% | 93.8% |

*Avg rank improvement = old rank - new rank; positive is better. The Strategic result improved on this bounded sample. The three Expert deltas are mixed/negative, so they remain frozen diagnostic behavior labels and are not promotion evidence. A larger strength benchmark is recommended before any future promotion decision.

Local paired benchmark and replay reports:

~~~text
runs/strategy_cross_round/stage_f1/paired_benchmark/
runs/game_reports/stage_f1_cross_round/
runs/game_reports/expert_bots_v4/
~~~

All are local and Git-ignored.

## 4. Track B — sample-weighted curriculum repair

Prompt 15's historical share failure was reproduced from the archived run summary:

~~~text
old historical sample share: 18.6245%
floor: 20%
reproduced: YES
cause: fixed episode/slot proportions interacted with unequal episode lengths
~~~

The repair is implemented by SampleWeightedCurriculumScheduler. It schedules by environment samples and sample debt rather than fixed episode/slot proportions, while retaining deterministic episode, curriculum, seed, composition, learner-seat, and pending-episode cursors. State snapshots include sample/decision/episode counters, rolling sample history/shares, deficits, and all resume-critical cursors.

### 200,000 environment-step dry-run

| Bucket | Actual sample share | Target | Floor | Target deviation |
|---|---:|---:|---:|---:|
| HISTORICAL | 24.948% | 25% | 20% | -0.052 pp |
| STRATEGIC_HEAVY | 29.993% | 30% | 25% | -0.007 pp |
| HUMAN_EXPERT_STYLES | 25.025% | 25% | 20% | +0.025 pp |
| MIXED_ANCHORS | 20.034% | 20% | 15% | +0.034 pp |

Result: PASS. All floors passed, shares summed to one, maximum target deviation was below 3 percentage points, and no_ppo_update=true. The dry-run also recorded rolling-window shares, decision shares, episode counts, expected episode sample lengths, and sample deficits.

### Resume and determinism

The scheduler resume test split a deterministic sequence into a 37-episode prefix and an 83-episode continuation. Restored continuation matched the uninterrupted continuation:

~~~text
resume continuity: PASS
determinism: PASS
full assignment digest: 742F5E5E0A867F182FB48A6AAEF5A9E9877758389CF5ADA7025F141223A980FB
restored continuation digest: C3DF4344B411D6ADE8C6071A267442C02F841EE94E721C49353CD83446657D65
~~~

The future-only F.2 configuration is ready at:

~~~text
configs/ppo_stage_f2_cross_round_sample_weighted.json
~~~

It is disabled for training, starts only from official D0, forbids the failed/diagnostic starts, preserves prior Stage F guards including latest_not_best, freezes the v4 Expert labels, and keeps P01–P07 diagnostic rather than imitation targets.

## 5. Guard and information-boundary validation

- Preserved Stage F guards: PASS (sss_retention, conversion_guard, role_guard, colonist_capacity_guard, game_pace_guard, rrr_retention, abc_retention, expert_style_guard, mixed_strategic_guard, latest_not_best).
- Official D0 id/step/SHA validation: PASS.
- Future F.2 training_enabled: false.
- Expert v4 registry: PASS; formal training and Track A opponent-pool flags: false.
- Hidden-information audit: PASS; strategy/scenario features use rules-visible public information only.
- Cross-process replay and local battle replay validation: PASS.

## 6. Validation commands

| Command | Result |
|---|---|
| PYTHONPATH=src python scripts/run_stage_f1_track_a.py --benchmark-seed-count 2 | PASS; 256 bounded benchmark games, S01–S15 PASS, freeze/determinism PASS |
| PYTHONPATH=src python scripts/dry_run_stage_f1.py --env-steps 200000 | PASS; no PPO update |
| PYTHONPATH=src python -m pytest -q | PASS; 186 passed |
| python -m ruff check src tests scripts validation | PASS |
| python -m compileall -q src scripts tests validation | PASS |
| targeted python -m mypy ... | PASS; 14 source files |
| python scripts/play_random_games.py --games 1000 --seed 0 | PASS; 1,000 games, 269,603 decisions |
| python scripts/validate_cross_process_replay.py --games 4 --seed 93000 | PASS; 8 configurations |
| python scripts/validate_replays.py <representative expert v4 report> | PASS |
| python scripts/benchmark_env.py --games 100 | PASS; 126.11 games/s, 33,060.27 decisions/s |

The 256-game benchmark is intentionally bounded and diagnostic. It is not a PPO training result and does not authorize promotion.

## 7. Git and archive status

- Implementation commit: 4e91abe feat: add Stage F1 cross-round planning and curriculum repair.
- Report: reports/19_STAGE_F1_CROSS_ROUND_PLANNING_PRODUCTION_TIMING_AND_SAMPLE_WEIGHTED_CURRICULUM_REPAIR_REPORT.md.
- Prompt archive used: prompts/16_STAGE_F1_CROSS_ROUND_PLANNING_PRODUCTION_TIMING_AND_SAMPLE_WEIGHTED_CURRICULUM_REPAIR_PROMPT.md (already present; no duplicate created).
- prompts/07 through prompts/16 remain user-owned untracked files and were not staged.
- runs/, checkpoints, replay logs, calibration artifacts, and local battle reports remain ignored and uncommitted.
- main was not modified, merged, tagged, reset, rebased, or force-pushed.
- The report is committed separately after this implementation commit and the current development branch is backed up with a normal push; final commit/push hashes are recorded in the task handoff.

## 8. Final readiness

Stage F.1 is ready for handoff as a bounded diagnostic and curriculum-repair stage. The next PPO repair stage may use the future-only F.2 configuration, but should start from D0 at 1.3M and retain the frozen v4 labels. Before any Expert promotion, run a larger fixed-seed/seat strength benchmark because the bounded SLD_v3/QB_v3/HHE_v3 deltas did not establish strength improvement.

~~~text
Strategic new version: FROZEN
SLD_v3: FROZEN
QB_v3: FROZEN
HHE_v3: FROZEN
Prompt 15 historical sample share reproduced: YES
New sample-weighted curriculum: PASS
All sample floors: PASS
Scheduler determinism: PASS
Scheduler resume: PASS
Stage F.2 config: READY (future-only; training disabled)
Long PPO training performed: NO
Champion promotion: NO
Official champion: D0 @ 1,300,000
Battle reports: LOCAL ONLY / GIT IGNORED
~~~
