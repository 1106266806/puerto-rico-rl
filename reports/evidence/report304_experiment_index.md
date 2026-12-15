# Experiment archive for four-player Puerto Rico

This companion to the [course report](../report304_PUERTO_RICO_FINAL_PROJECT.md) connects each research question to its protocol, implementation and evidence. The primary test compares four policies on 256 matched scenarios. A separate follow-up compares the locked four-layer policy with a randomly sampled Evolver player on **1,024 new matched scenarios**. The [results table](report303_results.json) keeps these comparisons apart.

[Main evidence](#main-results-and-independent-checks) · [Stage 1](#stage-1-neural-policies-and-opponent-curricula) · [Stage 2](#stage-2-search-public-history-and-entity-models) · [Stage 3](#stage-3-scoring-legal-actions-throughout-the-game) · [Complete register](#complete-register) · [CSV index](report304_experiment_index.csv)

## Main results and independent checks

| Question | Experimental unit | Evidence |
| --- | --- | --- |
| Which candidate was selected? | Eight candidates and one reference, 64 development scenarios each | [Training plan](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt232_FULL_POLICY_LEARNING_ARMS.md) · [Selection code](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/scripts/sprint_analysis.py) · [Learning curves](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report303_learning.svg) |
| Did the selected policy improve over the earlier model? | Four policies on 256 matched scenarios, 64 per seat | [Primary plan](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt231_FULL_POLICY_STRENGTH_SPRINT.md) · [Evaluation](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/scripts/sprint_eval.py) · [Game outcomes](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report303_games.csv) |
| Did it outperform a randomly drawn teacher? | The focal policy changes while the other three seats and starting conditions are held fixed in each of 1,024 new scenarios | [Replacement protocol](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt242_RANDOM_TEACHER_REPLACEMENT.md) · [Implementation](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/scripts/sprint_benchmark.py) · [Replication figure](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report303_replication.svg) |
| Did more PPO improve on the locked policy? | A separate contrast on the same 1,024 follow-up scenarios, with the same reference games | [Replication plan](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt245_INDEPENDENT_PPO_REPLICATION.md) · [Implementation](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/scripts/sprint_confirmation.py) · [Estimates and intervals](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report303_results.json) |
| How do the policies fare at the same table? | The selected model, its earlier baseline, N09_P and a sampled Evolver play together, with 48 seeds and four seat rotations | [Arena protocol](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt234_DIRECT_ARENA.md) · [Implementation](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/scripts/sprint_arena.py) · [Seats and results](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report303_arena.csv) |

The [experiment ledger](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report303_FULL_POLICY_STRENGTH_SPRINT.md) accounts for 11,200 complete game runs across training, development, evaluation and interventions. Some runs share starting positions or reference trajectories. Inference uses the relevant matched units in each row above. Lower rank is better. Rank gain equals reference rank minus candidate rank, so a positive value favors the candidate. Players tied for first split one unit of credit. In the replacement study the selected policy improved mean rank by **0.170** (95% interval 0.087 to 0.252). Additional PPO changed mean rank by **0.002** (−0.069 to 0.074). All opponents were automated.

**Offline check.** From the project root, use Python 3.12 with NumPy to run the [independent verifier](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/scripts/sprint_recheck.py). It reads the archived tables without training, simulating new games or loading a network.

```shell
python scripts/sprint_recheck.py
```

This checks pairing, scenario and seat counts, model selection, point estimates and the registered 20,000-draw intervals. The optional `--quick` flag skips the interval calculation. The statistical check cannot establish that a model produced a given action. The [policy replay checks](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/scripts/sprint_robust.py) and [historical replay code](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/scripts/sprint_repeat_nine.py) document those separate checks and rely on additional local assets. Import seed columns as text to avoid rounding long integers.

For interactive inspection, download the [game dashboard](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report303_dashboard.html) and [action and probability viewer](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report303_probability.html) and open them locally. GitHub displays HTML source. The [integrity manifest](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report303_sha256.txt) covers the compact evidence package.

## Stage 1 Neural policies and opponent curricula

The headless rules engine gives each policy a player-specific observation and the set of legal moves. Semantic actions support replay independently of the interface. Early checkpoint evaluations use their historical scoring and rules version. The later experiments report fractional first-place credit under the revised four-player environment.

| Topic | Study records | Code or data |
| --- | --- | --- |
| Simulator, observations and action masks | [Rules](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/docs/rules-reference.md) · [RL interface](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/docs/rl-interface.md) · [Test matrix](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/docs/test-matrix.md) | [Engine](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/src/puerto_rico/core/engine.py) · [Visibility](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/src/puerto_rico/core/visibility.py) · [Replay](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/src/puerto_rico/core/replay.py) · [Action codec](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/src/puerto_rico/rl/action_codec.py) |
| Neural policy and terminal rewards | [PPO baseline](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/05_PPO_BASELINE_REPORT.md) · [Reward study](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/09_PPO_STAGE_C_BASELINE_STRENGTHENING_REPORT.md) · [Strategic holdout](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/10_PPO_STAGE_C_STRATEGIC_HOLDOUT_REPORT.md) · [Cross-play](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/11_PPO_STAGE_C5_CROSSPLAY_CHAMPION_VALIDATION_REPORT.md) | [PPO](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/src/puerto_rico/rl/ppo.py) · [Update history](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report297_updates.csv) · [Return curves](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report297_returns.svg) |
| Strength relative to changing opponents | [Opponent curriculum](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/13_PPO_STAGE_D_OPPONENT_CURRICULUM_TRAINING_FINAL_REPORT.md) · [Limited self-play](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/14_PPO_STAGE_E_LIMITED_SELF_PLAY_REPORT.md) · [Retention benchmark](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/18_PPO_STAGE_F_RETENTION_AWARE_MULTI_ECOLOGY_TRAINING_AND_EXPERT_STRENGTH_BENCHMARK_REPORT.md) | [Reconstruction](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/scripts/course_ppo_evidence.py) · [Checkpoint results](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report297_checkpoints.csv) · [Strength curves](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report297_strength.svg) |
| Long training runs and retention | [F21 holdout](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/53_STAGE_F21_2_HOLDOUT_COMPLETION_REPORT.md) · [F22 confirmation](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/54_STAGE_F22_CANDIDATE_CONFIRMATION_REPORT.md) · [F23 robustness](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/59_STAGE_F23_V2_ECOLOGY_ROBUSTNESS_FINAL_REPORT.md) · [F33–F35 confirmation](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/87_STAGE_F33_F35_CURRICULUM_CONFIRMATION_REPORT.md) | [Fresh seeds](https://github.com/1106266806/puerto-rico-rl/blob/2b469177804b7a24964ddc776da1dc5e3150a595/reports/98_STAGE_F43_FRESH_SEED_RETENTION_REPLICATION_REPORT.md) · [State replay](https://github.com/1106266806/puerto-rico-rl/blob/4b5a1f1aff65f0d00c00bb14e2faf1ae2f9d760e/reports/137_STAGE_F55_ROLE_STATE_REPLAY_REPORT.md) · [Production record](https://github.com/1106266806/puerto-rico-rl/blob/13cb0af920b8e106cdd8bc4fba85fecfea8f8e8f/reports/150_STAGE_F55S_MEASURED_PRODUCTION_OUTCOME_REPORT.md) |
| Cross-round credit and representation | [Production timing](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/21_STAGE_F3_MIXED_TABLE_CROSS_ROUND_DIAGNOSIS_REPORT.md) · [Observation variants](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/28_STAGE_F7_CONTROLLED_V2_V3_PPO_ABLATION_FINAL_REPORT.md) · [Compact features](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/35_STAGE_F11_COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION_EXECUTION_REPORT.md) | [Credit diagnosis](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/36_STAGE_F12_COMPACT_PPO_OPTIMIZATION_CREDIT_DIAGNOSTIC_REPORT.md) · [Role choices](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/41_STAGE_F16_M3_ROLE_SELECTION_DIAGNOSTIC_REPORT.md) · [Settler decisions](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/42_STAGE_F17_SETTLER_FOLLOWUP_DIAGNOSTIC_REPORT.md) |

## Stage 2 Search, public history and entity models

The original F21 search met its coverage target at only 2 of 24 positions, so the planned 432-game comparison did not run. A separate short-horizon search completed 72 pairs. The public-history experiment reached its development comparison, with 864 games. Its reserved test remained closed.

This edition adds three related datasets outside the historical register. See the [short-search results](report304_search.json), [public-history results](report304_history.json) and [expert advice comparison](report304_advice.json), alongside the [protocol summaries](report304_midterm_and_protocols.md). The search study used only two independent game seeds. Its result describes those development scenarios.

| Topic | Study records | Code or data |
| --- | --- | --- |
| Bounded search | [Protocol](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/docs/f21-finite-search-protocol.md) · [Coverage](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/168_F21_FINITE_SEARCH_VALIDATION_REPORT.md) | [Search](https://github.com/1106266806/puerto-rico-rl/blob/3d244a6db94a15187e95c4b68a4336d4ce4b535f/finite_search/search.py) · [Short horizon](https://github.com/1106266806/puerto-rico-rl/blob/3d244a6db94a15187e95c4b68a4336d4ce4b535f/finite_search/short.py) |
| Public history | [P3 engineering](https://github.com/1106266806/puerto-rico-rl/blob/eb1f86c34a996124c8cdf1e9ae22172f05515a54/reports/report253_P3_PUBLIC_HISTORY_PARALLEL_DEVELOPMENT.md) · [Research progress](../../reports/report262_BILINGUAL_RESEARCH_PROGRESS.md) | [History features](https://github.com/1106266806/puerto-rico-rl/blob/914ff08cba20c3a547aaaea0cd7d3b31bd0ffcde/src/puerto_rico/rl/public_history.py) · [Regression tests](https://github.com/1106266806/puerto-rico-rl/blob/914ff08cba20c3a547aaaea0cd7d3b31bd0ffcde/tests/training/test_public_history.py) |
| Expert pools and credit assignment | [Pilot](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report187_EXPERT_POOL_P2_PILOT_DELIVERY.md) · [Diagnostics](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report195_EXPERT_POOL_P2_DIAGNOSTIC_DELIVERY.md) · [Credit study](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report200_EXPERT_POOL_CREDIT_FINAL_REPORT.md) · [Follow-up](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report206_EXPERT_POOL_CREDIT_FOLLOWUP_FINAL_REPORT.md) | [Pool protocol](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/docs/expert-pool-p2-protocol.md) · [Independent credit review](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report196_credit_audit.json) |
| MLP and entity Transformer across opponent pools | [Factorial design](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/docs/generalist-factorial-protocol.md) · [Results](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report230_GENERALIST_FACTORIAL_FINAL_DELIVERY.md) | [Network](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/src/puerto_rico/rl/expert_pool_p2.py) · [Rank](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/assets/generalist_factorial_01/rank_gain.png) · [Reward](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/assets/generalist_factorial_01/training_reward.png) · [Entropy](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/assets/generalist_factorial_01/training_entropy.png) |
| Objectives, critic and advantage estimation | [Reward objectives](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report234_OBJECTIVE_REFINEMENT_FINAL_DELIVERY.md) · [Critic separation](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report237_CRITIC_SEPARATION_FINAL_DELIVERY.md) · [Advantage study](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report272_FINAL_PROJECT_ROADMAP_AND_NIGHT_AUDIT.md) | [Objective evidence](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/assets/objective_refinement_01/reviewed_results.json) · [Critic evidence](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/assets/critic_separation_01/analysis.json) · [Training comparisons](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report272_night01_results.json) |
| E6 guidance | [Coverage revision](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report253_E6_LIMITED_TEACHING_REVISION_RESULT.md) · [Single intervention](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report255_E6_ONE_INTERVENTION_DEV_RESULT.md) · [Advice selection](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report258_E6_PUBLIC_ADVICE_SELECTION_RESULT.md) | [Protocol](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/docs/e6-public-advice-selection-protocol.md) · [Scoring](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/scripts/e6_advice_selection_score.py) · [Continuation](https://github.com/1106266806/puerto-rico-rl/blob/de0d1741f07d2689ceddd02d0dd67cd0685f9349/scripts/e6_midterm_continue.py) |
| Value estimates for choosing roles | [Held-out positions](https://github.com/1106266806/puerto-rico-rl/blob/65a08a7e02afe47b9aff3ebb52f12b99126d33d4/reports/report267_MIDTERM_ROLE_Q_72_HOLDOUT_RESULT.md) · [Multiple experts](https://github.com/1106266806/puerto-rico-rl/blob/48f0fc8f25e7dff5bdea8f34c875999f21b63787/reports/report268_MIDTERM_MULTI_EXPERT_ROLE_VALUE_RESULT.md) · [Selective override](https://github.com/1106266806/puerto-rico-rl/blob/286b0348bd1910596d8eea13d9a42ad64068203d/reports/report269_MIDTERM_ROLE_OVERRIDE_RESULT.md) | [Data volume](https://github.com/1106266806/puerto-rico-rl/blob/5eac6963e16cb445a5e2b869bb0caac6adcb894e/reports/report270_MIDTERM_ROLE_DATA_SCALE_RESULT.md) · [Model capacity](https://github.com/1106266806/puerto-rico-rl/blob/b9d610890a0d1c208c1960a6542d6cb0180de684/reports/report271_MIDTERM_ROLE_VALUE_CAPACITY_RESULT.md) · [Cross-study audit](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report274_FINAL_PROJECT_REPLICATION_AND_STRENGTH_AUDIT.md) |
| Frozen policies, worker allocation and land selection | [Replication](https://github.com/1106266806/puerto-rico-rl/blob/b2ada31fe54a532fc203e2dc233fe90d045118d3/reports/report275_S0M_NEW_SEED_REPLICATION.md) · [Mayor ensemble](https://github.com/1106266806/puerto-rico-rl/blob/87a09a2eff3912cb05e3cde1201556530d2a9f60/reports/report281_N08_FROZEN_POLICY_ENSEMBLE_RESULT.md) · [Settler development](https://github.com/1106266806/puerto-rico-rl/blob/a13b7c6671224d40f7fa7f63edf54c7ecb51ff38/reports/report282_N09_SETTLER_CAPACITY_RESULT.md) · [Economic confirmation](https://github.com/1106266806/puerto-rico-rl/blob/93dd1e686c9cada188a3d996b72abcaff8692e40/reports/report283_N10_ECONOMIC_CONFIRM_RESULT.md) | [Matched tests](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report296_FINAL_PROJECT_NOON_RESULTS.md) · [Four lineups](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report296_confirm.json) · [Replay cases](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report296_dev.json) · [Audit](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/scripts/final_noon_audit.py) |
| Playable simulator and Evolver opponents | [Simulator v2](https://github.com/1106266806/puerto-rico-rl/blob/0cbc8bea4fed3f3e4079b60f8176a1c1c2741886/reports/161_LOCAL_BATTLE_V2_IMPLEMENTATION_REPORT.md) · [Interface](https://github.com/1106266806/puerto-rico-rl/blob/0cbc8bea4fed3f3e4079b60f8176a1c1c2741886/reports/162_LOCAL_BATTLE_UX_ACCEPTANCE_REPORT.md) · [Evolver integration](https://github.com/1106266806/puerto-rico-rl/blob/0cbc8bea4fed3f3e4079b60f8176a1c1c2741886/reports/165_LOCAL_BATTLE_EVOLVER_REPORT.md) | [Player adapter](https://github.com/1106266806/puerto-rico-rl/blob/0cbc8bea4fed3f3e4079b60f8176a1c1c2741886/src/puerto_rico/server/battle_evolver_policy.py) · [Adapter tests](https://github.com/1106266806/puerto-rico-rl/blob/0cbc8bea4fed3f3e4079b60f8176a1c1c2741886/tests/integration/test_battle_evolver.py) |

## Stage 3 Scoring legal actions throughout the game

Inspired by SpireNet, we tested whether a policy could score the legal alternatives in the current position. The first studies changed a single decision type. Later models used one network for every non-forced decision. A Builder candidate set includes Pass whenever the engine allows it. The role-choice experiments distinguish accuracy on simulated alternatives from placement in complete games.

| Question | Protocol and findings | Implementation or data |
| --- | --- | --- |
| What happens when the policy scores every legal building choice? | [Design](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report284_N08_Y_BUILDER_SCORING_DESIGN.md) · [Results](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report285_N08_Y_BUILDER_SCORING_RESULT.md) · [Replay analysis](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report286_N08_Y_BUILDER_REPLAY_DIAGNOSTICS.md) | [Scoring heads](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/scripts/n08y_builder_heads.py) · [Replay analysis](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/scripts/audit_n08y_builder_replays.py) |
| Can a role-only network realize the gain observed in simulated continuations? | [Design](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report287_N08_Y_ROLE_TRANSFORMER_DESIGN.md) · [Screen](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report288_N08_Y_ROLE_OPPORTUNITY_SCREEN_RESULT.md) · [Training](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report289_N08_Y_ROLE_TRAINING_RESULT.md) · [Complete games](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report290_N08_Y_ROLE_CONFIRMATION_RESULT.md) · [Diagnosis](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report291_N08_Y_ROLE_REPLAY_DIAGNOSTICS.md) | [Role models](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/scripts/n08y_role_models.py) · [Matched games](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/scripts/run_n08y_role_confirm.py) |
| Does increasing depth, width or sample count help? | [Capacity plan](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report292_N08_Y_ROLE_DEPTH_WIDTH_DESIGN.md) · [Capacity result](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report293_N08_Y_ROLE_DEPTH_WIDTH_RESULT.md) · [Data plan](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report294_N08_Y_ROLE_DATA_SCALE_DESIGN.md) · [Data result](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report298_ROLE_DATA_SCALE_RESULT.md) | [Three data sizes](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report298_levels.json) · [Figure](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report298_scale.svg) · [Audit](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/scripts/course_scale_audit.py) |
| Does the policy transfer from fixed opponents to a sampled pool? | [Random pool pilot](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report299_N09_RANDOM_EVOLVER_PILOT.md) · [Role imitation](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report300_N09_FOUR_LAYER_EVOLVER_CLONING.md) | [Pilot games](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report299_random_evolver.json) · [Imitation results](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report300_clone.json) |
| How does the first full policy scale? | [Imitation and PPO](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report301_FULL_TRANSFORMER_BC_PPO.md) · [Expanded training](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report302_FULL_TRANSFORMER_SCALE.md) | [Architecture](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/scripts/full_evolver_policy.py) · [Initial training](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report301_full_transformer.json) · [Expansion](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report302_scale.json) |
| How were the final candidates trained? | [Primary design](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt231_FULL_POLICY_STRENGTH_SPRINT.md) · [Training arms](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt232_FULL_POLICY_LEARNING_ARMS.md) · [Outcome ledger](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report303_FULL_POLICY_STRENGTH_SPRINT.md) | [Demonstrations](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/scripts/sprint_data.py) · [Features](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/scripts/sprint_features.py) · [Imitation](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/scripts/sprint_train.py) · [PPO](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/scripts/sprint_ppo.py) |
| Which changes mattered on the primary scenarios? | [Method ablations](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt239_LOCKED_METHOD_ABLATIONS.md) · [Role swap](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt241_ROLE_SWAP.md) | [Ablation code](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/scripts/sprint_crosscheck.py) · [Method effects](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report303_ablation.svg) · [Swap code](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/scripts/sprint_switch.py) · [Swap effects](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report303_role_swap.svg) |
| What happens against historical lineups? | [Transfer plan](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt233_CROSS_TABLE_TRANSFER.md) · [Implementation](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/scripts/sprint_extra.py) | [Transfer figure](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report303_transfer.svg) · [Matched rows](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report303_games.csv) |
| What changes after forcing one alternative? | [Preference pairs](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt235_MATCHED_PREFERENCE.md) · [Early construction](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt244_MATCHED_EARLY_MILL.md) | [Paired decisions](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report303_interventions.csv) · [Building triples](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report303_building.csv) · [Intervention code](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/scripts/sprint_mill.py) |
| Can a separate model predict first-place credit? | [Calibration plan](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt237_WIN_PROBABILITY.md) · [Transfer check](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt243_PROBABILITY_TRANSFER_CHECK.md) | [Forecast model](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/scripts/sprint_calibrate.py) · [Transfer evaluation](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/scripts/sprint_forecast_transfer.py) · [Calibration](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report303_calibration.svg) |

The three-level data study did not meet the criteria for its proposed five-arm confirmation. The planned 10,240 games were never played. The method ablations and role swap reuse the primary scenarios. Their results provide diagnostics, with independent replication reserved for the follow-up comparisons above.

## Complete register

The register covers the numbered Markdown records in the report and prompt directories through R303 and P246. We checked 91 remote branch heads, counted each distinct repository path once, and included the recovered course records listed below. A report number and a prompt number belong to separate sequences. Parallel branches sometimes used the same number for different studies, so the filename and source revision identify the record.

| Collection | Entries | Meaning |
| --- | ---: | --- |
| [Reports](#reports) | 317 | All report numbers from R01 to R303, including separate branch records, engineering checks, plans, stopped runs and scientific outcomes |
| [Prompts](#prompts) | 260 | All prompt numbers from P01 to P246, including operational instructions, revisions and pre-experiment protocols |
| [Supporting files](#supporting-files) | 88 | Archived plots, tables, scripts, dashboards, bibliographies, templates and checksums in the evidence and assets folders |

**How to read the links.** The [machine-readable register](report304_experiment_index.csv) gives the original record path and the actual publication target. Its 665 rows count records and files. One experiment may produce several rows. A protocol describes an intention. Check the matching outcome for completion, the unit of analysis and any stop decision before quoting a result.

- **Snapshot** links use a full, fixed Git commit. The CSV also gives the file's Git blob ID. Different branches may contain the same file.
- **Included** links point to 32 recovered Markdown files bundled with this edition. These documents remain on the course development branch.
- **Synopsis** links point to [English descriptions of 12 records](report304_midterm_and_protocols.md). These cover P23, P24, P190–P195 and R263–R266. Machine-specific instructions and private scheduling details are omitted.
- **Duplicate** maps P08 to its identical R09 report. Its inclusion preserves the original numbering without adding another trial.

Full raw trajectories, training caches, model checkpoints and machine-local dependencies are outside the published evidence package. Some older documents contain references to those local assets. The register points to their archived descriptions and to the portable evidence available in Git. The human match template is blank. No human games enter the results.

### Reports

<details>
<summary>R01–R23 · Simulator, PPO baselines and opponent curricula (23)</summary>

| ID | Archive record | Source |
| --- | --- | --- |
| R01 | [P0 REMEDIATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/01_P0_REMEDIATION_REPORT.md) | `05fb8f90` |
| R02 | [ACCEPTANCE REPORT ROUND2](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/02_ACCEPTANCE_REPORT_ROUND2.md) | `05fb8f90` |
| R03 | [ROUND2 REMEDIATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/03_ROUND2_REMEDIATION_REPORT.md) | `05fb8f90` |
| R04 | [ACCEPTANCE REPORT ROUND3](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/04_ACCEPTANCE_REPORT_ROUND3.md) | `05fb8f90` |
| R05 | [PPO BASELINE](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/05_PPO_BASELINE_REPORT.md) | `05fb8f90` |
| R06 | [PPO BASELINE STAGE B](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/06_PPO_BASELINE_STAGE_B_REPORT.md) | `05fb8f90` |
| R07 | [OPTIONALITY AUDIT](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/07_OPTIONALITY_AUDIT_REPORT.md) | `05fb8f90` |
| R08 | [VALIDATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/08_VALIDATION_REPORT.md) | `05fb8f90` |
| R09 | [PPO STAGE C BASELINE STRENGTHENING](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/09_PPO_STAGE_C_BASELINE_STRENGTHENING_REPORT.md) | `05fb8f90` |
| R10 | [PPO STAGE C STRATEGIC HOLDOUT](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/10_PPO_STAGE_C_STRATEGIC_HOLDOUT_REPORT.md) | `05fb8f90` |
| R11 | [PPO STAGE C5 CROSSPLAY CHAMPION VALIDATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/11_PPO_STAGE_C5_CROSSPLAY_CHAMPION_VALIDATION_REPORT.md) | `05fb8f90` |
| R12 | [PPO STAGE D OPPONENT CURRICULUM TRAINING](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/12_PPO_STAGE_D_OPPONENT_CURRICULUM_TRAINING_REPORT.md) | `05fb8f90` |
| R13 | [PPO STAGE D OPPONENT CURRICULUM TRAINING FINAL](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/13_PPO_STAGE_D_OPPONENT_CURRICULUM_TRAINING_FINAL_REPORT.md) | `05fb8f90` |
| R14 | [PPO STAGE E LIMITED SELF PLAY](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/14_PPO_STAGE_E_LIMITED_SELF_PLAY_REPORT.md) | `05fb8f90` |
| R15 | [PPO STAGE E1 STRATEGIC RETENTION REPAIR EXPERT BOT POOL V1](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/15_PPO_STAGE_E1_STRATEGIC_RETENTION_REPAIR_EXPERT_BOT_POOL_V1_REPORT.md) | `05fb8f90` |
| R16 | [PPO STAGE E2 BEHAVIOR DIAGNOSIS EXPERT BOT POOL V2](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/16_PPO_STAGE_E2_BEHAVIOR_DIAGNOSIS_EXPERT_BOT_POOL_V2_REPORT.md) | `05fb8f90` |
| R17 | [PPO STAGE E3 EXPERT BOT POOL V3 AND RETENTION REPAIR PROTOCOL](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/17_PPO_STAGE_E3_EXPERT_BOT_POOL_V3_AND_RETENTION_REPAIR_PROTOCOL_REPORT.md) | `05fb8f90` |
| R18 | [PPO STAGE F RETENTION AWARE MULTI ECOLOGY TRAINING AND EXPERT STRENGTH BENCHMARK](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/18_PPO_STAGE_F_RETENTION_AWARE_MULTI_ECOLOGY_TRAINING_AND_EXPERT_STRENGTH_BENCHMARK_REPORT.md) | `05fb8f90` |
| R19 | [STAGE F1 CROSS ROUND PLANNING PRODUCTION TIMING AND SAMPLE WEIGHTED CURRICULUM REPAIR](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/19_STAGE_F1_CROSS_ROUND_PLANNING_PRODUCTION_TIMING_AND_SAMPLE_WEIGHTED_CURRICULUM_REPAIR_REPORT.md) | `05fb8f90` |
| R20 | [STAGE F2 SAMPLE WEIGHTED CROSS ROUND PPO REPAIR TRAINING](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/20_STAGE_F2_SAMPLE_WEIGHTED_CROSS_ROUND_PPO_REPAIR_TRAINING_REPORT.md) | `05fb8f90` |
| R21 | [STAGE F3 MIXED TABLE CROSS ROUND DIAGNOSIS](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/21_STAGE_F3_MIXED_TABLE_CROSS_ROUND_DIAGNOSIS_REPORT.md) | `05fb8f90` |
| R22 | [STAGE F4 TARGETED MIXED TABLE PPO REPAIR](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/22_STAGE_F4_TARGETED_MIXED_TABLE_PPO_REPAIR_REPORT.md) | `05fb8f90` |
| R23 | [STAGE F5 MIXED TABLE DECISION ATTRIBUTION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/23_STAGE_F5_MIXED_TABLE_DECISION_ATTRIBUTION_REPORT.md) | `05fb8f90` |

</details>

<details>
<summary>R24–R44 · Observation features and decision diagnostics (21)</summary>

| ID | Archive record | Source |
| --- | --- | --- |
| R24 | [STAGE F6 OBSERVATION V3 RELATIONAL FEATURE PROTOTYPE](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/24_STAGE_F6_OBSERVATION_V3_RELATIONAL_FEATURE_PROTOTYPE_REPORT.md) | `05fb8f90` |
| R25 | [STAGE F7 CONTROLLED V2 VS V3 PPO ABLATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/25_STAGE_F7_CONTROLLED_V2_VS_V3_PPO_ABLATION_REPORT.md) | `05fb8f90` |
| R26 | [STAGE F7 CONTROLLED V2 VS V3 PPO ABLATION COMPLETION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/26_STAGE_F7_CONTROLLED_V2_VS_V3_PPO_ABLATION_COMPLETION_REPORT.md) | `05fb8f90` |
| R27 | [STAGE F7 1 R2 R3 R4 ENCODER PERFORMANCE OPTIMIZATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/27_STAGE_F7_1_R2_R3_R4_ENCODER_PERFORMANCE_OPTIMIZATION_REPORT.md) | `05fb8f90` |
| R28 | [STAGE F7 CONTROLLED V2 V3 PPO ABLATION FINAL](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/28_STAGE_F7_CONTROLLED_V2_V3_PPO_ABLATION_FINAL_REPORT.md) | `05fb8f90` |
| R29 | [STAGE F8 POST F7 DECISION ROUTER](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/29_STAGE_F8_POST_F7_DECISION_ROUTER_REPORT.md) | `05fb8f90` |
| R30 | [STAGE F8 1 V3 INTERFERENCE DIAGNOSTIC](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/30_STAGE_F8_1_V3_INTERFERENCE_DIAGNOSTIC_REPORT.md) | `05fb8f90` |
| R31 | [STAGE F8 2 SCALING NORMALIZATION FROZEN PROBE](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/31_STAGE_F8_2_SCALING_NORMALIZATION_FROZEN_PROBE_REPORT.md) | `05fb8f90` |
| R32 | [STAGE F8 3 COMPACT RELATIONAL FROZEN PROBE](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/32_STAGE_F8_3_COMPACT_RELATIONAL_FROZEN_PROBE_REPORT.md) | `05fb8f90` |
| R33 | [STAGE F9 RULES INTEGRITY AUDIT](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/33_STAGE_F9_RULES_INTEGRITY_AUDIT_REPORT.md) | `05fb8f90` |
| R34 | [STAGE F10 COMPACT RELATIONAL CONTROLLED PPO ABLATION DESIGN](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/34_STAGE_F10_COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION_DESIGN_REPORT.md) | `05fb8f90` |
| R35 | [STAGE F11 COMPACT RELATIONAL CONTROLLED PPO ABLATION EXECUTION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/35_STAGE_F11_COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION_EXECUTION_REPORT.md) | `05fb8f90` |
| R36 | [STAGE F12 COMPACT PPO OPTIMIZATION CREDIT DIAGNOSTIC](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/36_STAGE_F12_COMPACT_PPO_OPTIMIZATION_CREDIT_DIAGNOSTIC_REPORT.md) | `05fb8f90` |
| R37 | [STAGE F13A GRADIENT CONFLICT MITIGATION CORE PREFLIGHT](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/37_STAGE_F13A_GRADIENT_CONFLICT_MITIGATION_CORE_PREFLIGHT_REPORT.md) | `05fb8f90` |
| R38 | [STAGE F13 FULL BLOCKER RESOLUTION AND MITIGATION DESIGN](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/38_STAGE_F13_FULL_BLOCKER_RESOLUTION_AND_MITIGATION_DESIGN_REPORT.md) | `05fb8f90` |
| R39 | [STAGE F14 C11 GRADIENT CONFLICT MITIGATION CONTROLLED PPO EXECUTION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/39_STAGE_F14_C11_GRADIENT_CONFLICT_MITIGATION_CONTROLLED_PPO_EXECUTION_REPORT.md) | `05fb8f90` |
| R40 | [STAGE F15 G1 MITIGATION FAILURE DIAGNOSTIC](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/40_STAGE_F15_G1_MITIGATION_FAILURE_DIAGNOSTIC_REPORT.md) | `05fb8f90` |
| R41 | [STAGE F16 M3 ROLE SELECTION DIAGNOSTIC](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/41_STAGE_F16_M3_ROLE_SELECTION_DIAGNOSTIC_REPORT.md) | `05fb8f90` |
| R42 | [STAGE F17 SETTLER FOLLOWUP DIAGNOSTIC](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/42_STAGE_F17_SETTLER_FOLLOWUP_DIAGNOSTIC_REPORT.md) | `05fb8f90` |
| R43 | [STAGE F18 PLANTATION POSITION VALUE DIAGNOSTIC](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/43_STAGE_F18_PLANTATION_POSITION_VALUE_DIAGNOSTIC_REPORT.md) | `05fb8f90` |
| R44 | [STAGE F19 NATURAL CHAIN SENSITIVITY DIAGNOSTIC](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/44_STAGE_F19_NATURAL_CHAIN_SENSITIVITY_DIAGNOSTIC_REPORT.md) | `05fb8f90` |

</details>

<details>
<summary>R45–R88 · Long training, retention and frozen opponents (44)</summary>

| ID | Archive record | Source |
| --- | --- | --- |
| R45 | [STAGE F20 TRAINING STANDARDS LONG PPO DESIGN](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/45_STAGE_F20_TRAINING_STANDARDS_LONG_PPO_DESIGN_REPORT.md) | `05fb8f90` |
| R46 | [STAGE F20 NIGHT EXECUTION CONTRACT DESIGN](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/46_STAGE_F20_NIGHT_EXECUTION_CONTRACT_DESIGN_REPORT.md) | `05fb8f90` |
| R47 | [STAGE F20 G1 PREPARATION IMPLEMENTATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/47_STAGE_F20_G1_PREPARATION_IMPLEMENTATION_REPORT.md) | `05fb8f90` |
| R48 | [STAGE F20 LONG PPO FORMAL EXECUTION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/48_STAGE_F20_LONG_PPO_FORMAL_EXECUTION_REPORT.md) | `05fb8f90` |
| R49 | [STAGE F21 18H LONG PPO EXECUTION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/49_STAGE_F21_18H_LONG_PPO_EXECUTION_REPORT.md) | `05fb8f90` |
| R50 | [STAGE F21 V2 RUNTIME REPAIR](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/50_STAGE_F21_V2_RUNTIME_REPAIR_REPORT.md) | `05fb8f90` |
| R51 | [STAGE F21 V2 18H BUDGET STOP](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/51_STAGE_F21_V2_18H_BUDGET_STOP_REPORT.md) | `05fb8f90` |
| R52 | [STAGE F21 V3 28H PPO INTERRUPTED](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/52_STAGE_F21_V3_28H_PPO_INTERRUPTED_REPORT.md) | `05fb8f90` |
| R53 | [STAGE F21 2 HOLDOUT COMPLETION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/53_STAGE_F21_2_HOLDOUT_COMPLETION_REPORT.md) | `05fb8f90` |
| R54 | [STAGE F22 CANDIDATE CONFIRMATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/54_STAGE_F22_CANDIDATE_CONFIRMATION_REPORT.md) | `05fb8f90` |
| R55 | [STAGE F23 ECOLOGY ROBUSTNESS](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/55_STAGE_F23_ECOLOGY_ROBUSTNESS_REPORT.md) | `05fb8f90` |
| R56 | [STAGE F23 MANIFEST RECOVERY REPAIR](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/56_STAGE_F23_MANIFEST_RECOVERY_REPAIR_REPORT.md) | `05fb8f90` |
| R57 | [STAGE F23 V2 ECOLOGY EVALUATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/57_STAGE_F23_V2_ECOLOGY_EVALUATION_REPORT.md) | `05fb8f90` |
| R58 | [STAGE F23 V2 REMOTE BACKUP RECOVERY](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/58_STAGE_F23_V2_REMOTE_BACKUP_RECOVERY_REPORT.md) | `05fb8f90` |
| R59 | [STAGE F23 V2 ECOLOGY ROBUSTNESS FINAL](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/59_STAGE_F23_V2_ECOLOGY_ROBUSTNESS_FINAL_REPORT.md) | `05fb8f90` |
| R60 | [STAGE F24 FROZEN POOL CURRICULUM](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/60_STAGE_F24_FROZEN_POOL_CURRICULUM_REPORT.md) | `05fb8f90` |
| R61 | [LOCAL GIT BACKUP TRAINING POLICY](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/61_LOCAL_GIT_BACKUP_TRAINING_POLICY_REPORT.md) | `05fb8f90` |
| R62 | [STAGE F24 V2 FROZEN POOL CURRICULUM](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/62_STAGE_F24_V2_FROZEN_POOL_CURRICULUM_REPORT.md) | `05fb8f90` |
| R63 | [STAGE F24 INITIALIZATION RACE REPAIR](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/63_STAGE_F24_INITIALIZATION_RACE_REPAIR_REPORT.md) | `05fb8f90` |
| R64 | [STAGE F24 V3 FROZEN POOL CURRICULUM](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/64_STAGE_F24_V3_FROZEN_POOL_CURRICULUM_REPORT.md) | `05fb8f90` |
| R65 | [STAGE F25 POOL LR RETENTION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/65_STAGE_F25_POOL_LR_RETENTION_REPORT.md) | `05fb8f90` |
| R66 | [STAGE F26 TARGETED RETENTION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/66_STAGE_F26_TARGETED_RETENTION_REPORT.md) | `05fb8f90` |
| R67 | [H1 HUMAN FROZEN POLICY PLAY](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/67_H1_HUMAN_FROZEN_POLICY_PLAY_REPORT.md) | `05fb8f90` |
| R68 | [STAGE F27 POOL RATIO RETENTION WINDOW1](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/68_STAGE_F27_POOL_RATIO_RETENTION_WINDOW1_REPORT.md) | `05fb8f90` |
| R69 | [STAGE F27 POOL RATIO RETENTION WINDOW2](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/69_STAGE_F27_POOL_RATIO_RETENTION_WINDOW2_REPORT.md) | `05fb8f90` |
| R70 | [STAGE F28 PARENT POLICY ANCHOR WINDOW1](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/70_STAGE_F28_PARENT_POLICY_ANCHOR_WINDOW1_REPORT.md) | `05fb8f90` |
| R71 | [STAGE F28 PARENT POLICY ANCHOR WINDOW2](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/71_STAGE_F28_PARENT_POLICY_ANCHOR_WINDOW2_REPORT.md) | `05fb8f90` |
| R72 | [STAGE F29 FROZEN RETENTION DIAGNOSTICS](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/72_STAGE_F29_FROZEN_RETENTION_DIAGNOSTICS_REPORT.md) | `05fb8f90` |
| R73 | [STAGE F30 ROLE WEIGHTED ANCHOR WINDOW1](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/73_STAGE_F30_ROLE_WEIGHTED_ANCHOR_WINDOW1_REPORT.md) | `05fb8f90` |
| R74 | [TRAINING RUNTIME SAFETY REPAIR](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/74_TRAINING_RUNTIME_SAFETY_REPAIR_REPORT.md) | `05fb8f90` |
| R75 | [STAGE F30R RUNTIME SAFE WINDOW1](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/75_STAGE_F30R_RUNTIME_SAFE_WINDOW1_REPORT.md) | `05fb8f90` |
| R76 | [F30R WINDOWS LONG PATH REPAIR](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/76_F30R_WINDOWS_LONG_PATH_REPAIR_REPORT.md) | `05fb8f90` |
| R77 | [STAGE F30R RUNTIME SAFE WINDOW2](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/77_STAGE_F30R_RUNTIME_SAFE_WINDOW2_REPORT.md) | `05fb8f90` |
| R78 | [F30R VALIDATION PROCESS SCOPE REPAIR](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/78_F30R_VALIDATION_PROCESS_SCOPE_REPAIR_REPORT.md) | `05fb8f90` |
| R79 | [STAGE F30R RUNTIME SAFE WINDOW3](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/79_STAGE_F30R_RUNTIME_SAFE_WINDOW3_REPORT.md) | `05fb8f90` |
| R80 | [STAGE F30R RUNTIME SAFE WINDOW4](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/80_STAGE_F30R_RUNTIME_SAFE_WINDOW4_REPORT.md) | `05fb8f90` |
| R81 | [STAGE F31 ROLE ONLY ANCHOR](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/81_STAGE_F31_ROLE_ONLY_ANCHOR_REPORT.md) | `05fb8f90` |
| R82 | [STAGE F31 READONLY POSTPROCESS REPAIR](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/82_STAGE_F31_READONLY_POSTPROCESS_REPAIR_REPORT.md) | `05fb8f90` |
| R83 | [STAGE F32 ENGINEERING IMPLEMENTATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/83_STAGE_F32_ENGINEERING_IMPLEMENTATION_REPORT.md) | `05fb8f90` |
| R84 | [STAGE F32 FROZEN STATE REHEARSAL](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/84_STAGE_F32_FROZEN_STATE_REHEARSAL_REPORT.md) | `05fb8f90` |
| R85 | [STAGE F33 F35 ENGINEERING CHECKPOINT](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/85_STAGE_F33_F35_ENGINEERING_CHECKPOINT_REPORT.md) | `05fb8f90` |
| R86 | [STAGE F33 F35 STARTUP REPAIR](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/86_STAGE_F33_F35_STARTUP_REPAIR_REPORT.md) | `05fb8f90` |
| R87 | [STAGE F33 F35 CURRICULUM CONFIRMATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/87_STAGE_F33_F35_CURRICULUM_CONFIRMATION_REPORT.md) | `05fb8f90` |
| R88 | [STAGE F33 F35 TERMINAL POSTCHECK SUPPLEMENT](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/88_STAGE_F33_F35_TERMINAL_POSTCHECK_SUPPLEMENT_REPORT.md) | `05fb8f90` |

</details>

<details>
<summary>R89–R124 · Continuation studies, incident reviews and replication (38)</summary>

| ID | Archive record | Source |
| --- | --- | --- |
| R89 | [NIGHT AUTO RECOVERY IMPLEMENTATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/89_NIGHT_AUTO_RECOVERY_IMPLEMENTATION_REPORT.md) | `05fb8f90` |
| R89 | [STAGE F36 F38 ENGINEERING REPAIR](https://github.com/1106266806/puerto-rico-rl/blob/d06321a7051e13e395d7f7df21e02de8242aa7b1/reports/89_STAGE_F36_F38_ENGINEERING_REPAIR_REPORT.md) | `d06321a7` |
| R90 | [NIGHT TRAINING INTEGRATION AUDIT](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/90_NIGHT_TRAINING_INTEGRATION_AUDIT_REPORT.md) | `05fb8f90` |
| R90 | [STAGE F36 F38 H CONTINUATION](https://github.com/1106266806/puerto-rico-rl/blob/d06321a7051e13e395d7f7df21e02de8242aa7b1/reports/90_STAGE_F36_F38_H_CONTINUATION_REPORT.md) | `d06321a7` |
| R91 | [STAGE F39 F41 DIAGNOSTIC RESTART ENGINEERING](https://github.com/1106266806/puerto-rico-rl/blob/4f0e125e2903dc56ca4bece51826ab873b88fe68/reports/91_STAGE_F39_F41_DIAGNOSTIC_RESTART_ENGINEERING_REPORT.md) | `4f0e125e` |
| R92 | [STAGE F39 F41 DIAGNOSTIC RESTART](https://github.com/1106266806/puerto-rico-rl/blob/4f0e125e2903dc56ca4bece51826ab873b88fe68/reports/92_STAGE_F39_F41_DIAGNOSTIC_RESTART_REPORT.md) | `4f0e125e` |
| R93 | [STAGE F39 F41 DIAGNOSTIC CORRECTION AND TERMINAL AUDIT](https://github.com/1106266806/puerto-rico-rl/blob/13cb0af920b8e106cdd8bc4fba85fecfea8f8e8f/reports/93_STAGE_F39_F41_DIAGNOSTIC_CORRECTION_AND_TERMINAL_AUDIT_REPORT.md) | `13cb0af9` |
| R94 | [STAGE F42 IMPLEMENTATION](https://github.com/1106266806/puerto-rico-rl/blob/2c5f4e59989bbb758e9c767a01e154a076b62d3d/reports/94_STAGE_F42_IMPLEMENTATION_REPORT.md) | `2c5f4e59` |
| R95 | [STAGE F42 OFFLINE RETENTION AUDIT](https://github.com/1106266806/puerto-rico-rl/blob/2c5f4e59989bbb758e9c767a01e154a076b62d3d/reports/95_STAGE_F42_OFFLINE_RETENTION_AUDIT_REPORT.md) | `2c5f4e59` |
| R96 | [STAGE F42 TERMINAL RECOVERY](https://github.com/1106266806/puerto-rico-rl/blob/13cb0af920b8e106cdd8bc4fba85fecfea8f8e8f/reports/96_STAGE_F42_TERMINAL_RECOVERY_REPORT.md) | `13cb0af9` |
| R97 | [STAGE F43 IMPLEMENTATION](https://github.com/1106266806/puerto-rico-rl/blob/2b469177804b7a24964ddc776da1dc5e3150a595/reports/97_STAGE_F43_IMPLEMENTATION_REPORT.md) | `2b469177` |
| R98 | [STAGE F43 FRESH SEED RETENTION REPLICATION](https://github.com/1106266806/puerto-rico-rl/blob/2b469177804b7a24964ddc776da1dc5e3150a595/reports/98_STAGE_F43_FRESH_SEED_RETENTION_REPLICATION_REPORT.md) | `2b469177` |
| R99 | [STAGE F44 IMPLEMENTATION AND FAILURE ANALYSIS](https://github.com/1106266806/puerto-rico-rl/blob/2624e7e9aa67510239a8b1b14c817ce70a8a17ad/reports/99_STAGE_F44_IMPLEMENTATION_AND_FAILURE_ANALYSIS_REPORT.md) | `2624e7e9` |
| R100 | [STAGE F44 FRESH SEED RETENTION REPLICATION](https://github.com/1106266806/puerto-rico-rl/blob/2624e7e9aa67510239a8b1b14c817ce70a8a17ad/reports/100_STAGE_F44_FRESH_SEED_RETENTION_REPLICATION_REPORT.md) | `2624e7e9` |
| R101 | [STAGE F45 IMPLEMENTATION AND DEVELOPMENT VALIDATION](https://github.com/1106266806/puerto-rico-rl/blob/277ca5775a817233ce6c1dcdfe6cd0ba5cbb0c2a/reports/101_STAGE_F45_IMPLEMENTATION_AND_DEVELOPMENT_VALIDATION_REPORT.md) | `277ca577` |
| R102 | [STAGE F45 AUDIT REPAIR CK PAIRING](https://github.com/1106266806/puerto-rico-rl/blob/277ca5775a817233ce6c1dcdfe6cd0ba5cbb0c2a/reports/102_STAGE_F45_AUDIT_REPAIR_CK_PAIRING_REPORT.md) | `277ca577` |
| R103 | [STAGE F46 IMPLEMENTATION](https://github.com/1106266806/puerto-rico-rl/blob/3593a4ba96d3cf400ef7a929aa83d7264e2d0fb9/reports/103_STAGE_F46_IMPLEMENTATION_REPORT.md) | `3593a4ba` |
| R104 | [STAGE F46 EARLIER DEADLINE SAFETY](https://github.com/1106266806/puerto-rico-rl/blob/3593a4ba96d3cf400ef7a929aa83d7264e2d0fb9/reports/104_STAGE_F46_EARLIER_DEADLINE_SAFETY_REPORT.md) | `3593a4ba` |
| R105 | [STAGE F46 G5 FAILURE SAFE HANDOFF](https://github.com/1106266806/puerto-rico-rl/blob/3593a4ba96d3cf400ef7a929aa83d7264e2d0fb9/reports/105_STAGE_F46_G5_FAILURE_SAFE_HANDOFF_REPORT.md) | `3593a4ba` |
| R106 | [STAGE F47 ASTRA REPAIR HANDOFF](https://github.com/1106266806/puerto-rico-rl/blob/edf8fd51fb8eb7371059a548f2174403c2b161ee/reports/106_STAGE_F47_ASTRA_REPAIR_HANDOFF_REPORT.md) | `edf8fd51` |
| R107 | [STAGE F47 SOL INDEPENDENT REVIEW](https://github.com/1106266806/puerto-rico-rl/blob/edf8fd51fb8eb7371059a548f2174403c2b161ee/reports/107_STAGE_F47_SOL_INDEPENDENT_REVIEW_REPORT.md) | `edf8fd51` |
| R108 | [STAGE F47 SUPPLEMENTAL REAUDIT](https://github.com/1106266806/puerto-rico-rl/blob/edf8fd51fb8eb7371059a548f2174403c2b161ee/reports/108_STAGE_F47_SUPPLEMENTAL_REAUDIT_REPORT.md) | `edf8fd51` |
| R109 | [STAGE F47 Q1 FAILURE AND EXTERNAL SAFE HANDOFF](https://github.com/1106266806/puerto-rico-rl/blob/13cb0af920b8e106cdd8bc4fba85fecfea8f8e8f/reports/109_STAGE_F47_Q1_FAILURE_AND_EXTERNAL_SAFE_HANDOFF_REPORT.md) | `13cb0af9` |
| R110 | [STAGE F47 503 ROOT CAUSE AND F48 REPAIR PLAN](https://github.com/1106266806/puerto-rico-rl/blob/13cb0af920b8e106cdd8bc4fba85fecfea8f8e8f/reports/110_STAGE_F47_503_ROOT_CAUSE_AND_F48_REPAIR_PLAN_REPORT.md) | `13cb0af9` |
| R111 | [STAGE F48 ASTRA REPAIR AND SOL HANDOFF](https://github.com/1106266806/puerto-rico-rl/blob/581b585be0a10b97978f87aee7d94d3942816424/reports/111_STAGE_F48_ASTRA_REPAIR_AND_SOL_HANDOFF_REPORT.md) | `581b585b` |
| R112 | [STAGE F48 SOL INDEPENDENT HANDOFF REVIEW](https://github.com/1106266806/puerto-rico-rl/blob/581b585be0a10b97978f87aee7d94d3942816424/reports/112_STAGE_F48_SOL_INDEPENDENT_HANDOFF_REVIEW_REPORT.md) | `581b585b` |
| R113 | [STAGE F48 SUPPLEMENTAL REAUDIT](https://github.com/1106266806/puerto-rico-rl/blob/581b585be0a10b97978f87aee7d94d3942816424/reports/113_STAGE_F48_SUPPLEMENTAL_REAUDIT_REPORT.md) | `581b585b` |
| R114 | [STAGE F48 R1 INTERNAL ERROR AND SAFE HANDOFF](https://github.com/1106266806/puerto-rico-rl/blob/13cb0af920b8e106cdd8bc4fba85fecfea8f8e8f/reports/114_STAGE_F48_R1_INTERNAL_ERROR_AND_SAFE_HANDOFF_REPORT.md) | `13cb0af9` |
| R115 | [PYTEST FAULT ISOLATION REPAIR](https://github.com/1106266806/puerto-rico-rl/blob/13cb0af920b8e106cdd8bc4fba85fecfea8f8e8f/reports/115_PYTEST_FAULT_ISOLATION_REPAIR_REPORT.md) | `13cb0af9` |
| R116 | [STAGE F49 SOL INDEPENDENT REVIEW](https://github.com/1106266806/puerto-rico-rl/blob/0a94c83f468cc79160e8b963f0ee9dde5cf266d7/reports/116_STAGE_F49_SOL_INDEPENDENT_REVIEW_REPORT.md) | `0a94c83f` |
| R117 | [STAGE F49 ENGINEERING QUALIFICATION](https://github.com/1106266806/puerto-rico-rl/blob/0a94c83f468cc79160e8b963f0ee9dde5cf266d7/reports/117_STAGE_F49_ENGINEERING_QUALIFICATION_REPORT.md) | `0a94c83f` |
| R118 | [STAGE F49 SEED NAMESPACE FAILURE AND SAFE HANDOFF](https://github.com/1106266806/puerto-rico-rl/blob/13cb0af920b8e106cdd8bc4fba85fecfea8f8e8f/reports/118_STAGE_F49_SEED_NAMESPACE_FAILURE_AND_SAFE_HANDOFF_REPORT.md) | `13cb0af9` |
| R119 | [STAGE F50 ASTRA SEED BINDING REPAIR HANDOFF](https://github.com/1106266806/puerto-rico-rl/blob/ecf32f554b54ba0d50d5f90d558f1753d25aefc8/reports/119_STAGE_F50_ASTRA_SEED_BINDING_REPAIR_HANDOFF_REPORT.md) | `ecf32f55` |
| R120 | [STAGE F50 SOL INDEPENDENT REVIEW](https://github.com/1106266806/puerto-rico-rl/blob/ecf32f554b54ba0d50d5f90d558f1753d25aefc8/reports/120_STAGE_F50_SOL_INDEPENDENT_REVIEW_REPORT.md) | `ecf32f55` |
| R121 | [STAGE F50 SUPPLEMENTAL REAUDIT](https://github.com/1106266806/puerto-rico-rl/blob/ecf32f554b54ba0d50d5f90d558f1753d25aefc8/reports/121_STAGE_F50_SUPPLEMENTAL_REAUDIT_REPORT.md) | `ecf32f55` |
| R122 | [STAGE F50 V1 FIXTURE FAILURE AND SAFE HANDOFF](https://github.com/1106266806/puerto-rico-rl/blob/13cb0af920b8e106cdd8bc4fba85fecfea8f8e8f/reports/122_STAGE_F50_V1_FIXTURE_FAILURE_AND_SAFE_HANDOFF_REPORT.md) | `13cb0af9` |
| R123 | [STAGE F51 CONTEXT REPAIR PREFLIGHT](https://github.com/1106266806/puerto-rico-rl/blob/396a700c0fffc347e7b36fdf8e27ba534793f271/reports/123_STAGE_F51_CONTEXT_REPAIR_PREFLIGHT_REPORT.md) | `396a700c` |
| R124 | [STAGE F51 SUPPLEMENTAL REAUDIT](https://github.com/1106266806/puerto-rico-rl/blob/396a700c0fffc347e7b36fdf8e27ba534793f271/reports/124_STAGE_F51_SUPPLEMENTAL_REAUDIT_REPORT.md) | `396a700c` |

</details>

<details>
<summary>R125–R160 · Replays, recovery, mixed lineups and infrastructure (36)</summary>

| ID | Archive record | Source |
| --- | --- | --- |
| R125 | [STAGE F51 FAILURE SAFETY HANDOFF](https://github.com/1106266806/puerto-rico-rl/blob/13cb0af920b8e106cdd8bc4fba85fecfea8f8e8f/reports/125_STAGE_F51_FAILURE_SAFETY_HANDOFF_REPORT.md) | `13cb0af9` |
| R126 | [STAGE F52 SOURCE PROVENANCE PREFLIGHT](https://github.com/1106266806/puerto-rico-rl/blob/338d14fb52386f02cc84536ddc3521e6fa8b182c/reports/126_STAGE_F52_SOURCE_PROVENANCE_PREFLIGHT_REPORT.md) | `338d14fb` |
| R127 | [STAGE F52 SUPPLEMENTAL REAUDIT](https://github.com/1106266806/puerto-rico-rl/blob/338d14fb52386f02cc84536ddc3521e6fa8b182c/reports/127_STAGE_F52_SUPPLEMENTAL_REAUDIT_REPORT.md) | `338d14fb` |
| R128 | [STAGE F52 FAILURE DIAGNOSIS AND SAFETY HANDOFF](https://github.com/1106266806/puerto-rico-rl/blob/13cb0af920b8e106cdd8bc4fba85fecfea8f8e8f/reports/128_STAGE_F52_FAILURE_DIAGNOSIS_AND_SAFETY_HANDOFF_REPORT.md) | `13cb0af9` |
| R129 | [STAGE F53 READY BARRIER REPAIR AND PREFLIGHT CHECKPOINT](https://github.com/1106266806/puerto-rico-rl/blob/ec3cdd6397e13bfa4733c357e1fac230e90625bf/reports/129_STAGE_F53_READY_BARRIER_REPAIR_AND_PREFLIGHT_CHECKPOINT_REPORT.md) | `ec3cdd63` |
| R130 | [STAGE F53 ENGINEERING QUALIFICATION](https://github.com/1106266806/puerto-rico-rl/blob/ec3cdd6397e13bfa4733c357e1fac230e90625bf/reports/130_STAGE_F53_ENGINEERING_QUALIFICATION_REPORT.md) | `ec3cdd63` |
| R131 | [STAGE F53 ENGINEERING COMPLETION AND SAFETY HANDOFF](https://github.com/1106266806/puerto-rico-rl/blob/13cb0af920b8e106cdd8bc4fba85fecfea8f8e8f/reports/131_STAGE_F53_ENGINEERING_COMPLETION_AND_SAFETY_HANDOFF_REPORT.md) | `13cb0af9` |
| R132 | [STAGE F54 IMPLEMENTATION AND PREFLIGHT CHECKPOINT](https://github.com/1106266806/puerto-rico-rl/blob/08af6b0565c15a48ba2e15c1785ea169825cf1e4/reports/132_STAGE_F54_IMPLEMENTATION_AND_PREFLIGHT_CHECKPOINT_REPORT.md) | `08af6b05` |
| R133 | [STAGE F54 SUPPLEMENTAL REAUDIT](https://github.com/1106266806/puerto-rico-rl/blob/08af6b0565c15a48ba2e15c1785ea169825cf1e4/reports/133_STAGE_F54_SUPPLEMENTAL_REAUDIT_REPORT.md) | `08af6b05` |
| R134 | [STAGE F54 EXTERNAL SAFETY RECONCILIATION](https://github.com/1106266806/puerto-rico-rl/blob/13cb0af920b8e106cdd8bc4fba85fecfea8f8e8f/reports/134_STAGE_F54_EXTERNAL_SAFETY_RECONCILIATION_REPORT.md) | `13cb0af9` |
| R135 | [STAGE F55 EXECUTION PREFLIGHT CHECKPOINT](https://github.com/1106266806/puerto-rico-rl/blob/4b5a1f1aff65f0d00c00bb14e2faf1ae2f9d760e/reports/135_STAGE_F55_EXECUTION_PREFLIGHT_CHECKPOINT_REPORT.md) | `4b5a1f1a` |
| R136 | [STAGE F55 NATIVE TIMEOUT REPAIR AND BODY PREFLIGHT CHECKPOINT](https://github.com/1106266806/puerto-rico-rl/blob/4b5a1f1aff65f0d00c00bb14e2faf1ae2f9d760e/reports/136_STAGE_F55_NATIVE_TIMEOUT_REPAIR_AND_BODY_PREFLIGHT_CHECKPOINT_REPORT.md) | `4b5a1f1a` |
| R137 | [STAGE F55 ROLE STATE REPLAY](https://github.com/1106266806/puerto-rico-rl/blob/4b5a1f1aff65f0d00c00bb14e2faf1ae2f9d760e/reports/137_STAGE_F55_ROLE_STATE_REPLAY_REPORT.md) | `4b5a1f1a` |
| R138 | [STAGE F55R ADMIT CLI REPAIR AND DEVELOPMENT QA CHECKPOINT](https://github.com/1106266806/puerto-rico-rl/blob/13cb0af920b8e106cdd8bc4fba85fecfea8f8e8f/reports/138_STAGE_F55R_ADMIT_CLI_REPAIR_AND_DEVELOPMENT_QA_CHECKPOINT_REPORT.md) | `13cb0af9` |
| R139 | [STAGE F55R ADMIT CLI RECOVERY](https://github.com/1106266806/puerto-rico-rl/blob/13cb0af920b8e106cdd8bc4fba85fecfea8f8e8f/reports/139_STAGE_F55R_ADMIT_CLI_RECOVERY_REPORT.md) | `13cb0af9` |
| R140 | [STAGE F55S LEASE CLOCK REPAIR AND QA CHECKPOINT](https://github.com/1106266806/puerto-rico-rl/blob/13cb0af920b8e106cdd8bc4fba85fecfea8f8e8f/reports/140_STAGE_F55S_LEASE_CLOCK_REPAIR_AND_QA_CHECKPOINT_REPORT.md) | `13cb0af9` |
| R141 | [STAGE F55S LEASE CLOCK RECOVERY](https://github.com/1106266806/puerto-rico-rl/blob/13cb0af920b8e106cdd8bc4fba85fecfea8f8e8f/reports/141_STAGE_F55S_LEASE_CLOCK_RECOVERY_REPORT.md) | `13cb0af9` |
| R142 | [STAGE F55S SAFETY HANDOFF AND NEXT ROUND PLAN](https://github.com/1106266806/puerto-rico-rl/blob/13cb0af920b8e106cdd8bc4fba85fecfea8f8e8f/reports/142_STAGE_F55S_SAFETY_HANDOFF_AND_NEXT_ROUND_PLAN_REPORT.md) | `13cb0af9` |
| R143 | [STAGE F55S CONTINUATION ENTRY QUALIFICATION](https://github.com/1106266806/puerto-rico-rl/blob/13cb0af920b8e106cdd8bc4fba85fecfea8f8e8f/reports/143_STAGE_F55S_CONTINUATION_ENTRY_QUALIFICATION_REPORT.md) | `13cb0af9` |
| R144 | [STAGE F55S CONTINUATION OUTCOME](https://github.com/1106266806/puerto-rico-rl/blob/13cb0af920b8e106cdd8bc4fba85fecfea8f8e8f/reports/144_STAGE_F55S_CONTINUATION_OUTCOME_REPORT.md) | `13cb0af9` |
| R145 | [STAGE F55S CONT01 REGISTRATION RACE SAFETY HANDOFF](https://github.com/1106266806/puerto-rico-rl/blob/13cb0af920b8e106cdd8bc4fba85fecfea8f8e8f/reports/145_STAGE_F55S_CONT01_REGISTRATION_RACE_SAFETY_HANDOFF_REPORT.md) | `13cb0af9` |
| R146 | [STAGE F55S REGISTRATION RACE REPAIR AND BUDGET ASSESSMENT](https://github.com/1106266806/puerto-rico-rl/blob/13cb0af920b8e106cdd8bc4fba85fecfea8f8e8f/reports/146_STAGE_F55S_REGISTRATION_RACE_REPAIR_AND_BUDGET_ASSESSMENT_REPORT.md) | `13cb0af9` |
| R147 | [STAGE F55S SHORT WINDOW NIGHT PREPARATION AND SAFE HANDOFF](https://github.com/1106266806/puerto-rico-rl/blob/13cb0af920b8e106cdd8bc4fba85fecfea8f8e8f/reports/147_STAGE_F55S_SHORT_WINDOW_NIGHT_PREPARATION_AND_SAFE_HANDOFF_REPORT.md) | `13cb0af9` |
| R148 | [STAGE F55S INDEPENDENT SOURCE MIGRATION AND F55 REHEARSAL](https://github.com/1106266806/puerto-rico-rl/blob/13cb0af920b8e106cdd8bc4fba85fecfea8f8e8f/reports/148_STAGE_F55S_INDEPENDENT_SOURCE_MIGRATION_AND_F55_REHEARSAL_REPORT.md) | `13cb0af9` |
| R149 | [STAGE F55S MEASURED CONTINUATION ADMISSION CHECKPOINT](https://github.com/1106266806/puerto-rico-rl/blob/13cb0af920b8e106cdd8bc4fba85fecfea8f8e8f/reports/149_STAGE_F55S_MEASURED_CONTINUATION_ADMISSION_CHECKPOINT_REPORT.md) | `13cb0af9` |
| R150 | [STAGE F55S MEASURED PRODUCTION OUTCOME](https://github.com/1106266806/puerto-rico-rl/blob/13cb0af920b8e106cdd8bc4fba85fecfea8f8e8f/reports/150_STAGE_F55S_MEASURED_PRODUCTION_OUTCOME_REPORT.md) | `13cb0af9` |
| R151 | [STAGE F55S POSTTRAIN CONTINUATION PREFLIGHT](https://github.com/1106266806/puerto-rico-rl/blob/13cb0af920b8e106cdd8bc4fba85fecfea8f8e8f/reports/151_STAGE_F55S_POSTTRAIN_CONTINUATION_PREFLIGHT_REPORT.md) | `13cb0af9` |
| R152 | [EXPERIMENT OPERATIONS STANDARD](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/152_EXPERIMENT_OPERATIONS_STANDARD_REPORT.md) | `05fb8f90` |
| R153 | [OPS RELIABILITY REAL RECOVERY AND BASELINE](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/153_OPS_RELIABILITY_REAL_RECOVERY_AND_BASELINE_REPORT.md) | `05fb8f90` |
| R154 | [NIGHT RECOVERY PER ISSUE POLICY](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/154_NIGHT_RECOVERY_PER_ISSUE_POLICY_REPORT.md) | `05fb8f90` |
| R155 | [OPS RELIABILITY 02 SOL RECOVERY AND ENTRY](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/155_OPS_RELIABILITY_02_SOL_RECOVERY_AND_ENTRY_REPORT.md) | `05fb8f90` |
| R156 | [OPS RELIABILITY 02 RECOVERY EQUIVALENCE AND FIXED BASELINE](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/156_OPS_RELIABILITY_02_RECOVERY_EQUIVALENCE_AND_FIXED_BASELINE_REPORT.md) | `05fb8f90` |
| R157 | [ENGINEERING CLOSEOUT AND BOUNDED REVISION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/157_ENGINEERING_CLOSEOUT_AND_BOUNDED_REVISION_REPORT.md) | `05fb8f90` |
| R158 | [F21 LR RETENTION 01](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/158_F21_LR_RETENTION_01_REPORT.md) | `05fb8f90` |
| R159 | [F21 MIXED ROBUSTNESS 01](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/159_F21_MIXED_ROBUSTNESS_01_REPORT.md) | `05fb8f90` |
| R160 | [HEARTBEAT SUPERVISION STANDARD](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/160_HEARTBEAT_SUPERVISION_STANDARD_REPORT.md) | `05fb8f90` |

</details>

<details>
<summary>R161–R172 · Simulator versions, external opponents, finite search and expert pools (23)</summary>

| ID | Archive record | Source |
| --- | --- | --- |
| R161 | [F21 MIXED REPAIR CONTINUATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/161_F21_MIXED_REPAIR_CONTINUATION_REPORT.md) | `05fb8f90` |
| R161 | [LOCAL BATTLE V2 IMPLEMENTATION](https://github.com/1106266806/puerto-rico-rl/blob/0cbc8bea4fed3f3e4079b60f8176a1c1c2741886/reports/161_LOCAL_BATTLE_V2_IMPLEMENTATION_REPORT.md) | `0cbc8bea` |
| R162 | [EXTERNAL OPPONENT DEPLOYMENT](https://github.com/1106266806/puerto-rico-rl/blob/8aecd58f4b93f237a5abb0461b068c85967a50dc/reports/162_EXTERNAL_OPPONENT_DEPLOYMENT_REPORT.md) | `8aecd58f` |
| R162 | [F21 MIXED REPAIR RECHECK](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/162_F21_MIXED_REPAIR_RECHECK_REPORT.md) | `05fb8f90` |
| R162 | [LOCAL BATTLE UX ACCEPTANCE](https://github.com/1106266806/puerto-rico-rl/blob/0cbc8bea4fed3f3e4079b60f8176a1c1c2741886/reports/162_LOCAL_BATTLE_UX_ACCEPTANCE_REPORT.md) | `0cbc8bea` |
| R163 | [EVOLVER PYTHON PORT](https://github.com/1106266806/puerto-rico-rl/blob/8aecd58f4b93f237a5abb0461b068c85967a50dc/reports/163_EVOLVER_PYTHON_PORT_REPORT.md) | `8aecd58f` |
| R163 | [LOCAL BATTLE PLAYER SIDEBAR](https://github.com/1106266806/puerto-rico-rl/blob/0cbc8bea4fed3f3e4079b60f8176a1c1c2741886/reports/163_LOCAL_BATTLE_PLAYER_SIDEBAR_REPORT.md) | `0cbc8bea` |
| R164 | [EXTERNAL MIXED TABLE PARTIAL](https://github.com/1106266806/puerto-rico-rl/blob/8aecd58f4b93f237a5abb0461b068c85967a50dc/reports/164_EXTERNAL_MIXED_TABLE_PARTIAL_REPORT.md) | `8aecd58f` |
| R164 | [LOCAL BATTLE WORKSITE ICONS](https://github.com/1106266806/puerto-rico-rl/blob/0cbc8bea4fed3f3e4079b60f8176a1c1c2741886/reports/164_LOCAL_BATTLE_WORKSITE_ICONS_REPORT.md) | `0cbc8bea` |
| R165 | [EXTERNAL SEARCH COMPATIBILITY DIAGNOSTIC](https://github.com/1106266806/puerto-rico-rl/blob/8aecd58f4b93f237a5abb0461b068c85967a50dc/reports/165_EXTERNAL_SEARCH_COMPATIBILITY_DIAGNOSTIC_REPORT.md) | `8aecd58f` |
| R165 | [LOCAL BATTLE EVOLVER](https://github.com/1106266806/puerto-rico-rl/blob/0cbc8bea4fed3f3e4079b60f8176a1c1c2741886/reports/165_LOCAL_BATTLE_EVOLVER_REPORT.md) | `0cbc8bea` |
| R166 | [LOCAL BATTLE INLINE ACTIONS](https://github.com/1106266806/puerto-rico-rl/blob/0cbc8bea4fed3f3e4079b60f8176a1c1c2741886/reports/166_LOCAL_BATTLE_INLINE_ACTIONS_REPORT.md) | `0cbc8bea` |
| R166 | [NATIVE ACTION EQUIVALENCE AND TIMED GAMES](https://github.com/1106266806/puerto-rico-rl/blob/8aecd58f4b93f237a5abb0461b068c85967a50dc/reports/166_NATIVE_ACTION_EQUIVALENCE_AND_TIMED_GAMES_REPORT.md) | `8aecd58f` |
| R167 | [EXTERNAL STAGE AND BUDGET FACTORIAL](https://github.com/1106266806/puerto-rico-rl/blob/8aecd58f4b93f237a5abb0461b068c85967a50dc/reports/167_EXTERNAL_STAGE_AND_BUDGET_FACTORIAL_REPORT.md) | `8aecd58f` |
| R167 | [LOCAL BATTLE MAYOR ON BOARD](https://github.com/1106266806/puerto-rico-rl/blob/0cbc8bea4fed3f3e4079b60f8176a1c1c2741886/reports/167_LOCAL_BATTLE_MAYOR_ON_BOARD_REPORT.md) | `0cbc8bea` |
| R168 | [F21 FINITE SEARCH VALIDATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/168_F21_FINITE_SEARCH_VALIDATION_REPORT.md) | `05fb8f90` |
| R168 | [LOCAL BATTLE CAPTAIN STORAGE ON BOARD](https://github.com/1106266806/puerto-rico-rl/blob/0cbc8bea4fed3f3e4079b60f8176a1c1c2741886/reports/168_LOCAL_BATTLE_CAPTAIN_STORAGE_ON_BOARD_REPORT.md) | `0cbc8bea` |
| R169 | [NEXT GENERATION EXPERT POOL LOCAL PLAN](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/169_NEXT_GENERATION_EXPERT_POOL_LOCAL_PLAN_REPORT.md) | `05fb8f90` |
| R169 | [PORTABLE LOCAL BATTLE RELEASE](https://github.com/1106266806/puerto-rico-rl/blob/0cbc8bea4fed3f3e4079b60f8176a1c1c2741886/reports/169_PORTABLE_LOCAL_BATTLE_RELEASE_REPORT.md) | `0cbc8bea` |
| R170 | [EXPERT POOL P0P1 ENGINEERING](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/170_EXPERT_POOL_P0P1_ENGINEERING_REPORT.md) | `05fb8f90` |
| R170 | [OFFLINE LOCAL BATTLE RELEASE](https://github.com/1106266806/puerto-rico-rl/blob/0cbc8bea4fed3f3e4079b60f8176a1c1c2741886/reports/170_OFFLINE_LOCAL_BATTLE_RELEASE_REPORT.md) | `0cbc8bea` |
| R171 | [EXPERT POOL P0P1 RUNTIME REVISION02](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/171_EXPERT_POOL_P0P1_RUNTIME_REVISION02_REPORT.md) | `05fb8f90` |
| R172 | [EXPERT POOL P0P1 ACCEPTANCE](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/172_EXPERT_POOL_P0P1_ACCEPTANCE_REPORT.md) | `05fb8f90` |

</details>

<details>
<summary>R173–R206 · Expert pool implementation, credit assignment and evaluations (34)</summary>

| ID | Archive record | Source |
| --- | --- | --- |
| R173 | [ARCHIVE NUMBERING CONVENTION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report173_ARCHIVE_NUMBERING_CONVENTION.md) | `05fb8f90` |
| R174 | [EXPERT POOL P2 ENGINEERING REVIEW REQUEST](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report174_EXPERT_POOL_P2_ENGINEERING_REVIEW_REQUEST.md) | `05fb8f90` |
| R175 | [EXPERT POOL P2 ASTRA REVIEW](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report175_EXPERT_POOL_P2_ASTRA_REVIEW.md) | `05fb8f90` |
| R176 | [EXPERT POOL P2 REVISION02 ENGINEERING PROGRESS](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report176_EXPERT_POOL_P2_REVISION02_ENGINEERING_PROGRESS.md) | `05fb8f90` |
| R177 | [EXPERT POOL P2 EXPERT STATE TYPE REVIEW](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report177_EXPERT_POOL_P2_EXPERT_STATE_TYPE_REVIEW.md) | `05fb8f90` |
| R178 | [SOL ASTRA ESCALATION BOUNDARY](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report178_SOL_ASTRA_ESCALATION_BOUNDARY.md) | `05fb8f90` |
| R179 | [EXPERT POOL P2 TYPED STATE ENGINEERING](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report179_EXPERT_POOL_P2_TYPED_STATE_ENGINEERING.md) | `05fb8f90` |
| R180 | [EXPERT POOL P2 RESOURCE CONTINUATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report180_EXPERT_POOL_P2_RESOURCE_CONTINUATION.md) | `05fb8f90` |
| R181 | [EXPERT POOL P2 MEASURED STARTUP QUALIFICATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report181_EXPERT_POOL_P2_MEASURED_STARTUP_QUALIFICATION.md) | `05fb8f90` |
| R182 | [EXPERT POOL P2 COMPLETE TIMING GATE](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report182_EXPERT_POOL_P2_COMPLETE_TIMING_GATE.md) | `05fb8f90` |
| R183 | [EXPERT POOL P2 NATIVE AND REPAIR QUALIFICATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report183_EXPERT_POOL_P2_NATIVE_AND_REPAIR_QUALIFICATION.md) | `05fb8f90` |
| R184 | [EXPERT POOL P2 PRODUCTION FREEZE CANDIDATE](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report184_EXPERT_POOL_P2_PRODUCTION_FREEZE_CANDIDATE.md) | `05fb8f90` |
| R185 | [EXPERT POOL P2 LEAN SUPERVISION REVISION04](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report185_EXPERT_POOL_P2_LEAN_SUPERVISION_REVISION04.md) | `05fb8f90` |
| R186 | [EXPERT POOL P2 JSON VALIDATION REVISION05](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report186_EXPERT_POOL_P2_JSON_VALIDATION_REVISION05.md) | `05fb8f90` |
| R187 | [EXPERT POOL P2 PILOT DELIVERY](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report187_EXPERT_POOL_P2_PILOT_DELIVERY.md) | `05fb8f90` |
| R188 | [EXPERT POOL P2 DELIVERY VERIFICATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report188_EXPERT_POOL_P2_DELIVERY_VERIFICATION.md) | `05fb8f90` |
| R189 | [EXPERT POOL P2 PILOT ASTRA REVIEW](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report189_EXPERT_POOL_P2_PILOT_ASTRA_REVIEW.md) | `05fb8f90` |
| R190 | [EXPERT POOL P2 DIAGNOSTIC ENGINEERING](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report190_EXPERT_POOL_P2_DIAGNOSTIC_ENGINEERING.md) | `05fb8f90` |
| R191 | [EXPERT POOL P2 DIAG EVOLVER STORAGE REVIEW](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report191_EXPERT_POOL_P2_DIAG_EVOLVER_STORAGE_REVIEW.md) | `05fb8f90` |
| R192 | [EXPERT POOL P2 DIAG STORAGE ASTRA DECISION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report192_EXPERT_POOL_P2_DIAG_STORAGE_ASTRA_DECISION.md) | `05fb8f90` |
| R193 | [EXPERT POOL P2 STORAGE CONTINUATION QUALIFICATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report193_EXPERT_POOL_P2_STORAGE_CONTINUATION_QUALIFICATION.md) | `05fb8f90` |
| R194 | [EXPERT POOL P2 EXTERNAL MEMORY WAIT REVISION02](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report194_EXPERT_POOL_P2_EXTERNAL_MEMORY_WAIT_REVISION02.md) | `05fb8f90` |
| R195 | [EXPERT POOL P2 DIAGNOSTIC DELIVERY](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report195_EXPERT_POOL_P2_DIAGNOSTIC_DELIVERY.md) | `05fb8f90` |
| R196 | [EXPERT POOL P2 CREDIT REVIEW AND NEXT PLAN](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report196_EXPERT_POOL_P2_CREDIT_REVIEW_AND_NEXT_PLAN.md) | `05fb8f90` |
| R197 | [EXPERT POOL CREDIT ENGINEERING MILESTONE](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report197_EXPERT_POOL_CREDIT_ENGINEERING_MILESTONE.md) | `05fb8f90` |
| R198 | [EXPERT POOL CREDIT PRODUCTION ADMISSION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report198_EXPERT_POOL_CREDIT_PRODUCTION_ADMISSION.md) | `05fb8f90` |
| R199 | [EXPERT POOL CREDIT RESOURCE CONTINUATION02](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report199_EXPERT_POOL_CREDIT_RESOURCE_CONTINUATION02.md) | `05fb8f90` |
| R200 | [EXPERT POOL CREDIT FINAL](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report200_EXPERT_POOL_CREDIT_FINAL_REPORT.md) | `05fb8f90` |
| R201 | [EXPERT POOL CREDIT ASTRA REVIEW AND NEXT PLAN](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report201_EXPERT_POOL_CREDIT_ASTRA_REVIEW_AND_NEXT_PLAN.md) | `05fb8f90` |
| R202 | [EXPERT POOL CREDIT FOLLOWUP ENGINEERING](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report202_EXPERT_POOL_CREDIT_FOLLOWUP_ENGINEERING.md) | `05fb8f90` |
| R203 | [EXPERT POOL CREDIT FOLLOWUP OPERATIONAL REVISIONS](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report203_EXPERT_POOL_CREDIT_FOLLOWUP_OPERATIONAL_REVISIONS.md) | `05fb8f90` |
| R204 | [EXPERT POOL CREDIT FOLLOWUP SOURCE METADATA REVISION04](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report204_EXPERT_POOL_CREDIT_FOLLOWUP_SOURCE_METADATA_REVISION04.md) | `05fb8f90` |
| R205 | [EXPERT POOL CREDIT FOLLOWUP DIAGNOSIS AND TRAINING ADMISSION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report205_EXPERT_POOL_CREDIT_FOLLOWUP_DIAGNOSIS_AND_TRAINING_ADMISSION.md) | `05fb8f90` |
| R206 | [EXPERT POOL CREDIT FOLLOWUP FINAL](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report206_EXPERT_POOL_CREDIT_FOLLOWUP_FINAL_REPORT.md) | `05fb8f90` |

</details>

<details>
<summary>R207–R227 · Role value, economic decisions and confirmation (21)</summary>

| ID | Archive record | Source |
| --- | --- | --- |
| R207 | [EXPERT POOL ROLE DIAGNOSTIC NOON](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report207_EXPERT_POOL_ROLE_DIAGNOSTIC_NOON.md) | `05fb8f90` |
| R208 | [EXPERT POOL ROLE VALUE ENGINEERING](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report208_EXPERT_POOL_ROLE_VALUE_ENGINEERING.md) | `05fb8f90` |
| R209 | [EXPERT POOL ROLE VALUE FP32 REQUALIFICATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report209_EXPERT_POOL_ROLE_VALUE_FP32_REQUALIFICATION.md) | `05fb8f90` |
| R210 | [EXPERT POOL ROLE VALUE NATIVE CONTINUATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report210_EXPERT_POOL_ROLE_VALUE_NATIVE_CONTINUATION.md) | `05fb8f90` |
| R211 | [EXPERT POOL ROLE VALUE FINAL](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report211_EXPERT_POOL_ROLE_VALUE_FINAL_REPORT.md) | `05fb8f90` |
| R212 | [EXPERT POOL ROLE IDENTIFIABILITY FINAL](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report212_EXPERT_POOL_ROLE_IDENTIFIABILITY_FINAL_REPORT.md) | `05fb8f90` |
| R213 | [EXPERT POOL ROLE RELIABILITY FINAL](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report213_EXPERT_POOL_ROLE_RELIABILITY_FINAL_REPORT.md) | `05fb8f90` |
| R214 | [EXPERT POOL ROLE ECONOMY PROBE FINAL](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report214_EXPERT_POOL_ROLE_ECONOMY_PROBE_FINAL_REPORT.md) | `05fb8f90` |
| R215 | [GITHUB REPOSITORY OWNERSHIP](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report215_GITHUB_REPOSITORY_OWNERSHIP.md) | `05fb8f90` |
| R216 | [EXPERT POOL ROLE ECONOMY CONFIRM SPECIFICATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report216_EXPERT_POOL_ROLE_ECONOMY_CONFIRM_SPECIFICATION.md) | `05fb8f90` |
| R217 | [ROLE ECONOMY WINDOW ENGINEERING](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report217_ROLE_ECONOMY_WINDOW_ENGINEERING.md) | `05fb8f90` |
| R218 | [ROLE ECONOMY LEARNING IMPLEMENTATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report218_ROLE_ECONOMY_LEARNING_IMPLEMENTATION.md) | `05fb8f90` |
| R219 | [ROLE ECONOMY CONFIRM FINAL](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report219_ROLE_ECONOMY_CONFIRM_FINAL_REPORT.md) | `05fb8f90` |
| R220 | [ROLE ECONOMY LEARNING NIGHT INTEGRATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report220_ROLE_ECONOMY_LEARNING_NIGHT_INTEGRATION.md) | `05fb8f90` |
| R221 | [ROLE ECONOMY WINDOW FINAL DELIVERY](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report221_ROLE_ECONOMY_WINDOW_FINAL_DELIVERY.md) | `05fb8f90` |
| R222 | [REMOVE FULL WINDOW TIME ADMISSION GATE](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report222_REMOVE_FULL_WINDOW_TIME_ADMISSION_GATE.md) | `05fb8f90` |
| R223 | [ROLE ECONOMY LEARNING CONTINUATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report223_ROLE_ECONOMY_LEARNING_CONTINUATION.md) | `05fb8f90` |
| R224 | [ROLE ECONOMY ACTIVE START](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report224_ROLE_ECONOMY_ACTIVE_START.md) | `05fb8f90` |
| R225 | [F BACKUP MIGRATION AND PPO RECOVERY](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report225_F_BACKUP_MIGRATION_AND_PPO_RECOVERY.md) | `05fb8f90` |
| R226 | [ROLE ECONOMY RESOURCE RECOVERY](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report226_ROLE_ECONOMY_RESOURCE_RECOVERY.md) | `05fb8f90` |
| R227 | [ROLE ECONOMY LEARNING FINAL DELIVERY](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report227_ROLE_ECONOMY_LEARNING_FINAL_DELIVERY.md) | `05fb8f90` |

</details>

<details>
<summary>R228–R239 · Generalist architectures, objectives and critic experiments (12)</summary>

| ID | Archive record | Source |
| --- | --- | --- |
| R228 | [GENERALIST FACTORIAL ENGINEERING AND START](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report228_GENERALIST_FACTORIAL_ENGINEERING_AND_START.md) | `05fb8f90` |
| R229 | [GENERALIST RESOURCE WAIT RECOVERY](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report229_GENERALIST_RESOURCE_WAIT_RECOVERY.md) | `05fb8f90` |
| R230 | [GENERALIST FACTORIAL FINAL DELIVERY](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report230_GENERALIST_FACTORIAL_FINAL_DELIVERY.md) | `05fb8f90` |
| R231 | [OBJECTIVE READONLY DIAGNOSTIC](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report231_OBJECTIVE_READONLY_DIAGNOSTIC.md) | `05fb8f90` |
| R232 | [OBJECTIVE REFINEMENT ENGINEERING AND START](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report232_OBJECTIVE_REFINEMENT_ENGINEERING_AND_START.md) | `05fb8f90` |
| R233 | [OBJECTIVE MIDPOINT RESOURCE RECOVERY](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report233_OBJECTIVE_MIDPOINT_RESOURCE_RECOVERY.md) | `05fb8f90` |
| R234 | [OBJECTIVE REFINEMENT FINAL DELIVERY](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report234_OBJECTIVE_REFINEMENT_FINAL_DELIVERY.md) | `05fb8f90` |
| R235 | [OBJECTIVE FAILURE ANALYSIS AND NEXT PROPOSAL](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report235_OBJECTIVE_FAILURE_ANALYSIS_AND_NEXT_PROPOSAL.md) | `05fb8f90` |
| R236 | [CRITIC SEPARATION ENGINEERING AND START](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report236_CRITIC_SEPARATION_ENGINEERING_AND_START.md) | `05fb8f90` |
| R237 | [CRITIC SEPARATION FINAL DELIVERY](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report237_CRITIC_SEPARATION_FINAL_DELIVERY.md) | `05fb8f90` |
| R238 | [CRITIC SEPARATION CLOSEOUT AUDIT](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report238_CRITIC_SEPARATION_CLOSEOUT_AUDIT.md) | `05fb8f90` |
| R239 | [CRITIC RESULT ANALYSIS AND NEXT DIRECTION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report239_CRITIC_RESULT_ANALYSIS_AND_NEXT_DIRECTION.md) | `05fb8f90` |

</details>

<details>
<summary>R240–R260 · Expert guidance, advice selection and public history (22)</summary>

| ID | Archive record | Source |
| --- | --- | --- |
| R240 | [E6 STUDENT IMITATION EXECUTION PLAN](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report240_E6_STUDENT_IMITATION_EXECUTION_PLAN.md) | `05fb8f90` |
| R241 | [E6 G0 INTENT STATE HANDOFF](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report241_E6_G0_INTENT_STATE_HANDOFF.md) | `05fb8f90` |
| R242 | [E6 INTENT TRANSACTION ASTRA REVIEW](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report242_E6_INTENT_TRANSACTION_ASTRA_REVIEW.md) | `05fb8f90` |
| R243 | [E6 REV02 G0 PRIVATE LEARNABILITY RESULT](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report243_E6_REV02_G0_PRIVATE_LEARNABILITY_RESULT.md) | `05fb8f90` |
| R244 | [FRONTIER FRAMEWORK ALIGNMENT RULES](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report244_FRONTIER_FRAMEWORK_ALIGNMENT_RULES.md) | `05fb8f90` |
| R245 | [E6 MAINLINE NEXT TASK PLAN](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report245_E6_MAINLINE_NEXT_TASK_PLAN.md) | `05fb8f90` |
| R246 | [E6 MAINLINE ASTRA SCIENTIFIC REVIEW](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report246_E6_MAINLINE_ASTRA_SCIENTIFIC_REVIEW.md) | `05fb8f90` |
| R247 | [E6 GUIDANCE ENTRY DIAG RESULT](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report247_E6_GUIDANCE_ENTRY_DIAG_RESULT.md) | `05fb8f90` |
| R248 | [E6 ENTRY ANALYSIS NEXT DIRECTION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report248_E6_ENTRY_ANALYSIS_NEXT_DIRECTION.md) | `05fb8f90` |
| R249 | [E6 COVERAGE ASTRA REVIEW HANDOFF](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report249_E6_COVERAGE_ASTRA_REVIEW_HANDOFF.md) | `05fb8f90` |
| R250 | [E6 GUIDANCE COVERAGE VALUE 02](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report250_E6_GUIDANCE_COVERAGE_VALUE_02.md) | `05fb8f90` |
| R251 | [E6 GUIDANCE NOON CONTINUATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report251_E6_GUIDANCE_NOON_CONTINUATION.md) | `05fb8f90` |
| R252 | [E6 LIMITED TEACHING COVERAGE STOP](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report252_E6_LIMITED_TEACHING_COVERAGE_STOP.md) | `05fb8f90` |
| R253 | [E6 LIMITED TEACHING REVISION RESULT](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report253_E6_LIMITED_TEACHING_REVISION_RESULT.md) | `05fb8f90` |
| R253 | [P3 PUBLIC HISTORY PARALLEL DEVELOPMENT](https://github.com/1106266806/puerto-rico-rl/blob/eb1f86c34a996124c8cdf1e9ae22172f05515a54/reports/report253_P3_PUBLIC_HISTORY_PARALLEL_DEVELOPMENT.md) | `eb1f86c3` |
| R254 | [E6 TEACHING TRANSFER DIAGNOSTIC](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report254_E6_TEACHING_TRANSFER_DIAGNOSTIC.md) | `05fb8f90` |
| R255 | [E6 ONE INTERVENTION DEV RESULT](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report255_E6_ONE_INTERVENTION_DEV_RESULT.md) | `05fb8f90` |
| R256 | [E6 DISK RESERVE RECOVERY](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report256_E6_DISK_RESERVE_RECOVERY.md) | `05fb8f90` |
| R257 | [E6 MONITOR GAP RECOVERY](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report257_E6_MONITOR_GAP_RECOVERY.md) | `05fb8f90` |
| R258 | [E6 PUBLIC ADVICE SELECTION RESULT](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report258_E6_PUBLIC_ADVICE_SELECTION_RESULT.md) | `05fb8f90` |
| R259 | [E6 LABEL PRECISION QUALIFICATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report259_E6_LABEL_PRECISION_QUALIFICATION.md) | `05fb8f90` |
| R260 | [F DRIVE MIGRATION AND E6 SALVAGE](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report260_F_DRIVE_MIGRATION_AND_E6_SALVAGE.md) | `05fb8f90` |

</details>

<details>
<summary>R261–R283 · Midterm studies, role prediction and frozen policy comparisons (23)</summary>

| ID | Archive record | Source |
| --- | --- | --- |
| R261 | [BILINGUAL CLASS MIDTERM](../../reports/report261_BILINGUAL_CLASS_MIDTERM_REPORT.md) | Included |
| R262 | [BILINGUAL RESEARCH PROGRESS](../../reports/report262_BILINGUAL_RESEARCH_PROGRESS.md) | Included |
| R263 | [MIDTERM TRAINING ARRANGEMENT](report304_midterm_and_protocols.md) | Synopsis |
| R264 | [MIDTERM TRAINING EXECUTION LAUNCH](report304_midterm_and_protocols.md) | Synopsis |
| R265 | [AUTONOMOUS POLICY MIDTERM ROADMAP](report304_midterm_and_protocols.md) | Synopsis |
| R266 | [MIDTERM ROLE Q 72 EXECUTION PLAN](report304_midterm_and_protocols.md) | Synopsis |
| R267 | [MIDTERM ROLE Q 72 HOLDOUT RESULT](https://github.com/1106266806/puerto-rico-rl/blob/65a08a7e02afe47b9aff3ebb52f12b99126d33d4/reports/report267_MIDTERM_ROLE_Q_72_HOLDOUT_RESULT.md) | `65a08a7e` |
| R268 | [MIDTERM MULTI EXPERT ROLE VALUE RESULT](https://github.com/1106266806/puerto-rico-rl/blob/48f0fc8f25e7dff5bdea8f34c875999f21b63787/reports/report268_MIDTERM_MULTI_EXPERT_ROLE_VALUE_RESULT.md) | `48f0fc8f` |
| R269 | [MIDTERM ROLE OVERRIDE RESULT](https://github.com/1106266806/puerto-rico-rl/blob/286b0348bd1910596d8eea13d9a42ad64068203d/reports/report269_MIDTERM_ROLE_OVERRIDE_RESULT.md) | `286b0348` |
| R270 | [MIDTERM ROLE DATA SCALE RESULT](https://github.com/1106266806/puerto-rico-rl/blob/5eac6963e16cb445a5e2b869bb0caac6adcb894e/reports/report270_MIDTERM_ROLE_DATA_SCALE_RESULT.md) | `5eac6963` |
| R271 | [MIDTERM ROLE VALUE CAPACITY RESULT](https://github.com/1106266806/puerto-rico-rl/blob/b9d610890a0d1c208c1960a6542d6cb0180de684/reports/report271_MIDTERM_ROLE_VALUE_CAPACITY_RESULT.md) | `b9d61089` |
| R272 | [FINAL PROJECT ROADMAP AND NIGHT AUDIT](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report272_FINAL_PROJECT_ROADMAP_AND_NIGHT_AUDIT.md) | `05fb8f90` |
| R273 | [FINAL RL NIGHT01 DEVELOPMENT](https://github.com/1106266806/puerto-rico-rl/blob/e9690ca92b2f1aa80bf436d210d5f9ced80d767a/reports/report273_FINAL_RL_NIGHT01_DEVELOPMENT.md) | `e9690ca9` |
| R274 | [FINAL PROJECT REPLICATION AND STRENGTH AUDIT](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report274_FINAL_PROJECT_REPLICATION_AND_STRENGTH_AUDIT.md) | `05fb8f90` |
| R275 | [S0M NEW SEED REPLICATION](https://github.com/1106266806/puerto-rico-rl/blob/b2ada31fe54a532fc203e2dc233fe90d045118d3/reports/report275_S0M_NEW_SEED_REPLICATION.md) | `b2ada31f` |
| R276 | [N03 PAIRED BUILDER RESULT](https://github.com/1106266806/puerto-rico-rl/blob/b2ada31fe54a532fc203e2dc233fe90d045118d3/reports/report276_N03_PAIRED_BUILDER_RESULT.md) | `b2ada31f` |
| R277 | [N04 BUILDER RIDGE GATE RESULT](https://github.com/1106266806/puerto-rico-rl/blob/b2ada31fe54a532fc203e2dc233fe90d045118d3/reports/report277_N04_BUILDER_RIDGE_GATE_RESULT.md) | `b2ada31f` |
| R278 | [N05 FACTORIAL PUBLIC ROLES RESULT](https://github.com/1106266806/puerto-rico-rl/blob/b2ada31fe54a532fc203e2dc233fe90d045118d3/reports/report278_N05_FACTORIAL_PUBLIC_ROLES_RESULT.md) | `b2ada31f` |
| R279 | [N06 PUBLIC ROLE ROUTER RESULT](https://github.com/1106266806/puerto-rico-rl/blob/b2ada31fe54a532fc203e2dc233fe90d045118d3/reports/report279_N06_PUBLIC_ROLE_ROUTER_RESULT.md) | `b2ada31f` |
| R280 | [N07 PUBLIC POLICY SEARCH RESULT](https://github.com/1106266806/puerto-rico-rl/blob/c6b43fd583597b56a7349f1ac2672c22604ab8b3/reports/report280_N07_PUBLIC_POLICY_SEARCH_RESULT.md) | `c6b43fd5` |
| R281 | [N08 FROZEN POLICY ENSEMBLE RESULT](https://github.com/1106266806/puerto-rico-rl/blob/87a09a2eff3912cb05e3cde1201556530d2a9f60/reports/report281_N08_FROZEN_POLICY_ENSEMBLE_RESULT.md) | `87a09a2e` |
| R282 | [N09 SETTLER CAPACITY RESULT](https://github.com/1106266806/puerto-rico-rl/blob/a13b7c6671224d40f7fa7f63edf54c7ecb51ff38/reports/report282_N09_SETTLER_CAPACITY_RESULT.md) | `a13b7c66` |
| R283 | [N10 ECONOMIC CONFIRM RESULT](https://github.com/1106266806/puerto-rico-rl/blob/93dd1e686c9cada188a3d996b72abcaff8692e40/reports/report283_N10_ECONOMIC_CONFIRM_RESULT.md) | `93dd1e68` |

</details>

<details>
<summary>R284–R298 · Builder, role choice, capacity, data scaling and the Mayor test (15)</summary>

| ID | Archive record | Source |
| --- | --- | --- |
| R284 | [N08 Y BUILDER SCORING DESIGN](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report284_N08_Y_BUILDER_SCORING_DESIGN.md) | `05fb8f90` |
| R285 | [N08 Y BUILDER SCORING RESULT](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report285_N08_Y_BUILDER_SCORING_RESULT.md) | `05fb8f90` |
| R286 | [N08 Y BUILDER REPLAY DIAGNOSTICS](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report286_N08_Y_BUILDER_REPLAY_DIAGNOSTICS.md) | `05fb8f90` |
| R287 | [N08 Y ROLE TRANSFORMER DESIGN](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report287_N08_Y_ROLE_TRANSFORMER_DESIGN.md) | `05fb8f90` |
| R288 | [N08 Y ROLE OPPORTUNITY SCREEN RESULT](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report288_N08_Y_ROLE_OPPORTUNITY_SCREEN_RESULT.md) | `05fb8f90` |
| R289 | [N08 Y ROLE TRAINING RESULT](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report289_N08_Y_ROLE_TRAINING_RESULT.md) | `05fb8f90` |
| R290 | [N08 Y ROLE CONFIRMATION RESULT](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report290_N08_Y_ROLE_CONFIRMATION_RESULT.md) | `05fb8f90` |
| R291 | [N08 Y ROLE REPLAY DIAGNOSTICS](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report291_N08_Y_ROLE_REPLAY_DIAGNOSTICS.md) | `05fb8f90` |
| R292 | [N08 Y ROLE DEPTH WIDTH DESIGN](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report292_N08_Y_ROLE_DEPTH_WIDTH_DESIGN.md) | `05fb8f90` |
| R293 | [N08 Y ROLE DEPTH WIDTH RESULT](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report293_N08_Y_ROLE_DEPTH_WIDTH_RESULT.md) | `05fb8f90` |
| R294 | [N08 Y ROLE DATA SCALE DESIGN](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report294_N08_Y_ROLE_DATA_SCALE_DESIGN.md) | `05fb8f90` |
| R295 | [FINAL PROJECT NOON PLAN](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report295_FINAL_PROJECT_NOON_PLAN.md) | `05fb8f90` |
| R296 | [FINAL PROJECT NOON RESULTS](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report296_FINAL_PROJECT_NOON_RESULTS.md) | `05fb8f90` |
| R297 | [FINAL PROJECT RESEARCH EVIDENCE](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report297_FINAL_PROJECT_RESEARCH_EVIDENCE.md) | `05fb8f90` |
| R298 | [ROLE DATA SCALE RESULT](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report298_ROLE_DATA_SCALE_RESULT.md) | `05fb8f90` |

</details>

<details>
<summary>R299–R303 · Random opponents and four-layer full policies (5)</summary>

| ID | Archive record | Source |
| --- | --- | --- |
| R299 | [N09 RANDOM EVOLVER PILOT](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report299_N09_RANDOM_EVOLVER_PILOT.md) | `05fb8f90` |
| R300 | [N09 FOUR LAYER EVOLVER CLONING](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report300_N09_FOUR_LAYER_EVOLVER_CLONING.md) | `05fb8f90` |
| R301 | [FULL TRANSFORMER BC PPO](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report301_FULL_TRANSFORMER_BC_PPO.md) | `05fb8f90` |
| R302 | [FULL TRANSFORMER SCALE](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report302_FULL_TRANSFORMER_SCALE.md) | `05fb8f90` |
| R303 | [FULL POLICY STRENGTH SPRINT](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/report303_FULL_POLICY_STRENGTH_SPRINT.md) | `05fb8f90` |

</details>

### Prompts

<details>
<summary>P01–P20 · Simulator, baselines and opponent curricula (20)</summary>

| ID | Archive record | Source |
| --- | --- | --- |
| P01 | [DEVELOPMENT](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/01_DEVELOPMENT_PROMPT.md) | `05fb8f90` |
| P02 | [POST DEVELOPMENT OPTIONALITY AUDIT FIX](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/02_POST_DEVELOPMENT_OPTIONALITY_AUDIT_FIX_PROMPT.md) | `05fb8f90` |
| P03 | [ACCEPTANCE VALIDATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/03_ACCEPTANCE_VALIDATION_PROMPT.md) | `05fb8f90` |
| P04 | [P0 REMEDIATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/04_P0_REMEDIATION_PROMPT.md) | `05fb8f90` |
| P05 | [PPO BASELINE DEVELOPMENT](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/05_PPO_BASELINE_DEVELOPMENT_PROMPT.md) | `05fb8f90` |
| P06 | [ROUND2 REMEDIATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/06_ROUND2_REMEDIATION_PROMPT.md) | `05fb8f90` |
| P07 | [PPO STAGE C BASELINE STRENGTHENING](../../prompts/07_PPO_STAGE_C_BASELINE_STRENGTHENING_PROMPT.md) | Included |
| P08 | [PPO STAGE C BASELINE STRENGTHENING](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/09_PPO_STAGE_C_BASELINE_STRENGTHENING_REPORT.md) | Duplicate |
| P09 | [PPO STAGE C5 CROSSPLAY CHAMPION VALIDATION](../../prompts/09_PPO_STAGE_C5_CROSSPLAY_CHAMPION_VALIDATION_PROMPT.md) | Included |
| P10 | [PPO STAGE D OPPONENT CURRICULUM TRAINING](../../prompts/10_PPO_STAGE_D_OPPONENT_CURRICULUM_TRAINING_PROMPT.md) | Included |
| P11 | [PPO STAGE E LIMITED SELF PLAY](../../prompts/11_PPO_STAGE_E_LIMITED_SELF_PLAY_PROMPT.md) | Included |
| P12 | [PPO STAGE E1 STRATEGIC RETENTION REPAIR EXPERT BOT POOL V1](../../prompts/12_PPO_STAGE_E1_STRATEGIC_RETENTION_REPAIR_EXPERT_BOT_POOL_V1_PROMPT.md) | Included |
| P13 | [PPO STAGE E2 BEHAVIOR DIAGNOSIS EXPERT BOT POOL V2](../../prompts/13_PPO_STAGE_E2_BEHAVIOR_DIAGNOSIS_EXPERT_BOT_POOL_V2_PROMPT.md) | Included |
| P14 | [PPO STAGE E3 EXPERT BOT POOL V3 AND RETENTION REPAIR PROTOCOL](../../prompts/14_PPO_STAGE_E3_EXPERT_BOT_POOL_V3_AND_RETENTION_REPAIR_PROTOCOL_PROMPT.md) | Included |
| P15 | [PPO STAGE F RETENTION AWARE MULTI ECOLOGY TRAINING AND EXPERT STRENGTH BENCHMARK](../../prompts/15_PPO_STAGE_F_RETENTION_AWARE_MULTI_ECOLOGY_TRAINING_AND_EXPERT_STRENGTH_BENCHMARK_PROMPT.md) | Included |
| P16 | [STAGE F1 CROSS ROUND PLANNING PRODUCTION TIMING AND SAMPLE WEIGHTED CURRICULUM REPAIR](../../prompts/16_STAGE_F1_CROSS_ROUND_PLANNING_PRODUCTION_TIMING_AND_SAMPLE_WEIGHTED_CURRICULUM_REPAIR_PROMPT.md) | Included |
| P17 | [STAGE F2 CONTROLLED PPO TRAINING](../../prompts/17_STAGE_F2_CONTROLLED_PPO_TRAINING_PROMPT.md) | Included |
| P18 | [STAGE F3 MIXED TABLE CROSS ROUND DIAGNOSIS](../../prompts/18_STAGE_F3_MIXED_TABLE_CROSS_ROUND_DIAGNOSIS_PROMPT.md) | Included |
| P19 | [STAGE F4 TARGETED MIXED TABLE PPO REPAIR](../../prompts/19_STAGE_F4_TARGETED_MIXED_TABLE_PPO_REPAIR_PROMPT.md) | Included |
| P20 | [STAGE F5 MIXED TABLE DECISION ATTRIBUTION](../../prompts/20_STAGE_F5_MIXED_TABLE_DECISION_ATTRIBUTION_PROMPT.md) | Included |

</details>

<details>
<summary>P21–P41 · Observation features and decision diagnostics (21)</summary>

| ID | Archive record | Source |
| --- | --- | --- |
| P21 | [STAGE F6 OBSERVATION V3 RELATIONAL FEATURE PROTOTYPE AND FROZEN PROBE](../../prompts/21_STAGE_F6_OBSERVATION_V3_RELATIONAL_FEATURE_PROTOTYPE_AND_FROZEN_PROBE_PROMPT.md) | Included |
| P22 | [STAGE F7 CONTROLLED V2 VS V3 PPO ABLATION](../../prompts/22_STAGE_F7_CONTROLLED_V2_VS_V3_PPO_ABLATION_PROMPT.md) | Included |
| P23 | [STAGE F7 CONTINUATION AFTER PROCESS GATE](report304_midterm_and_protocols.md) | Synopsis |
| P24 | [STAGE F7 1 R2 R3 R4 ENCODER PERFORMANCE OPTIMIZATION](report304_midterm_and_protocols.md) | Synopsis |
| P25 | [STAGE F7 FINAL CONTINUATION V2 VS V3 PPO TRAINING](../../prompts/25_STAGE_F7_FINAL_CONTINUATION_V2_VS_V3_PPO_TRAINING_PROMPT.md) | Included |
| P26 | [STAGE F8 POST F7 DECISION ROUTER AND NEXT EXPERIMENT](../../prompts/26_STAGE_F8_POST_F7_DECISION_ROUTER_AND_NEXT_EXPERIMENT_PROMPT.md) | Included |
| P27 | [STAGE F8 1 V3 INTERFERENCE DIAGNOSTIC](../../prompts/27_STAGE_F8_1_V3_INTERFERENCE_DIAGNOSTIC_PROMPT.md) | Included |
| P28 | [STAGE F8 2 SCALING NORMALIZATION FROZEN PROBE](../../prompts/28_STAGE_F8_2_SCALING_NORMALIZATION_FROZEN_PROBE_PROMPT.md) | Included |
| P29 | [STAGE F8 3 COMPACT RELATIONAL FROZEN PROBE](../../prompts/29_STAGE_F8_3_COMPACT_RELATIONAL_FROZEN_PROBE_PROMPT.md) | Included |
| P30 | [STAGE F9 RULES INTEGRITY AUDIT](../../prompts/30_STAGE_F9_RULES_INTEGRITY_AUDIT_PROMPT.md) | Included |
| P31 | [STAGE F10 COMPACT RELATIONAL CONTROLLED PPO ABLATION DESIGN](../../prompts/31_STAGE_F10_COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION_DESIGN_PROMPT.md) | Included |
| P32 | [STAGE F11 COMPACT RELATIONAL CONTROLLED PPO ABLATION EXECUTION](../../prompts/32_STAGE_F11_COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION_EXECUTION_PROMPT.md) | Included |
| P33 | [STAGE F12 COMPACT PPO OPTIMIZATION CREDIT DIAGNOSTIC](../../prompts/33_STAGE_F12_COMPACT_PPO_OPTIMIZATION_CREDIT_DIAGNOSTIC_PROMPT.md) | Included |
| P34 | [STAGE F13A GRADIENT CONFLICT MITIGATION CORE PREFLIGHT](../../prompts/34_STAGE_F13A_GRADIENT_CONFLICT_MITIGATION_CORE_PREFLIGHT_PROMPT.md) | Included |
| P35 | [STAGE F13 FULL BLOCKER RESOLUTION AND MITIGATION DESIGN](../../prompts/35_STAGE_F13_FULL_BLOCKER_RESOLUTION_AND_MITIGATION_DESIGN_PROMPT.md) | Included |
| P36 | [STAGE F14 C11 GRADIENT CONFLICT MITIGATION CONTROLLED PPO EXECUTION](../../prompts/36_STAGE_F14_C11_GRADIENT_CONFLICT_MITIGATION_CONTROLLED_PPO_EXECUTION_PROMPT.md) | Included |
| P37 | [STAGE F15 G1 MITIGATION FAILURE DIAGNOSTIC](../../prompts/37_STAGE_F15_G1_MITIGATION_FAILURE_DIAGNOSTIC_PROMPT.md) | Included |
| P38 | [STAGE F16 M3 ROLE SELECTION DIAGNOSTIC](../../prompts/38_STAGE_F16_M3_ROLE_SELECTION_DIAGNOSTIC_PROMPT.md) | Included |
| P39 | [STAGE F17 SETTLER FOLLOWUP DIAGNOSTIC](../../prompts/39_STAGE_F17_SETTLER_FOLLOWUP_DIAGNOSTIC_PROMPT.md) | Included |
| P40 | [STAGE F18 PLANTATION POSITION VALUE DIAGNOSTIC](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/40_STAGE_F18_PLANTATION_POSITION_VALUE_DIAGNOSTIC_PROMPT.md) | `05fb8f90` |
| P41 | [STAGE F19 NATURAL CHAIN SENSITIVITY DIAGNOSTIC](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/41_STAGE_F19_NATURAL_CHAIN_SENSITIVITY_DIAGNOSTIC_PROMPT.md) | `05fb8f90` |

</details>

<details>
<summary>P42–P64 · Long training and frozen opponents (23)</summary>

| ID | Archive record | Source |
| --- | --- | --- |
| P42 | [STAGE F20 TRAINING STANDARDS LONG PPO DESIGN](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/42_STAGE_F20_TRAINING_STANDARDS_LONG_PPO_DESIGN_PROMPT.md) | `05fb8f90` |
| P43 | [STAGE F20 NIGHT EXECUTION CONTRACT DESIGN](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/43_STAGE_F20_NIGHT_EXECUTION_CONTRACT_DESIGN_PROMPT.md) | `05fb8f90` |
| P44 | [STAGE F20 G1 PREPARATION IMPLEMENTATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/44_STAGE_F20_G1_PREPARATION_IMPLEMENTATION_PROMPT.md) | `05fb8f90` |
| P45 | [STAGE F20 LONG PPO FORMAL EXECUTION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/45_STAGE_F20_LONG_PPO_FORMAL_EXECUTION_PROMPT.md) | `05fb8f90` |
| P46 | [STAGE F21 18H LONG PPO EXECUTION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/46_STAGE_F21_18H_LONG_PPO_EXECUTION_PROMPT.md) | `05fb8f90` |
| P47 | [STAGE F21 V2 RUNTIME REPAIR](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/47_STAGE_F21_V2_RUNTIME_REPAIR_PROMPT.md) | `05fb8f90` |
| P48 | [STAGE F21 V2 18H EXECUTION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/48_STAGE_F21_V2_18H_EXECUTION_PROMPT.md) | `05fb8f90` |
| P49 | [STAGE F21 V3 28H PPO EXPERIMENT](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/49_STAGE_F21_V3_28H_PPO_EXPERIMENT_PROMPT.md) | `05fb8f90` |
| P50 | [STAGE F21 2 HOLDOUT COMPLETION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/50_STAGE_F21_2_HOLDOUT_COMPLETION_PROMPT.md) | `05fb8f90` |
| P51 | [STAGE F22 CANDIDATE CONFIRMATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/51_STAGE_F22_CANDIDATE_CONFIRMATION_PROMPT.md) | `05fb8f90` |
| P52 | [STAGE F23 ECOLOGY ROBUSTNESS](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/52_STAGE_F23_ECOLOGY_ROBUSTNESS_PROMPT.md) | `05fb8f90` |
| P53 | [STAGE F23 MANIFEST RECOVERY REPAIR](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/53_STAGE_F23_MANIFEST_RECOVERY_REPAIR_PROMPT.md) | `05fb8f90` |
| P54 | [STAGE F23 V2 ECOLOGY EVALUATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/54_STAGE_F23_V2_ECOLOGY_EVALUATION_PROMPT.md) | `05fb8f90` |
| P55 | [STAGE F23 V2 REMOTE BACKUP RECOVERY](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/55_STAGE_F23_V2_REMOTE_BACKUP_RECOVERY_PROMPT.md) | `05fb8f90` |
| P56 | [STAGE F24 FROZEN POOL CURRICULUM](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/56_STAGE_F24_FROZEN_POOL_CURRICULUM_PROMPT.md) | `05fb8f90` |
| P57 | [LOCAL GIT BACKUP TRAINING POLICY](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/57_LOCAL_GIT_BACKUP_TRAINING_POLICY_PROMPT.md) | `05fb8f90` |
| P58 | [STAGE F24 V2 NOON EXECUTION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/58_STAGE_F24_V2_NOON_EXECUTION_PROMPT.md) | `05fb8f90` |
| P59 | [STAGE F24 INITIALIZATION RACE REPAIR](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/59_STAGE_F24_INITIALIZATION_RACE_REPAIR_PROMPT.md) | `05fb8f90` |
| P60 | [STAGE F24 V3 1230 EXECUTION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/60_STAGE_F24_V3_1230_EXECUTION_PROMPT.md) | `05fb8f90` |
| P61 | [STAGE F25 POOL LR RETENTION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/61_STAGE_F25_POOL_LR_RETENTION_PROMPT.md) | `05fb8f90` |
| P62 | [STAGE F26 TARGETED RETENTION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/62_STAGE_F26_TARGETED_RETENTION_PROMPT.md) | `05fb8f90` |
| P63 | [H1 HUMAN FROZEN POLICY PLAY](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/63_H1_HUMAN_FROZEN_POLICY_PLAY_PROMPT.md) | `05fb8f90` |
| P64 | [STAGE F27 RESUMABLE POOL RATIO RETENTION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/64_STAGE_F27_RESUMABLE_POOL_RATIO_RETENTION_PROMPT.md) | `05fb8f90` |

</details>

<details>
<summary>P65–P89 · Policy retention, state rehearsal and replication (27)</summary>

| ID | Archive record | Source |
| --- | --- | --- |
| P65 | [STAGE F27 WINDOW2 OVERNIGHT RESUME](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/65_STAGE_F27_WINDOW2_OVERNIGHT_RESUME_PROMPT.md) | `05fb8f90` |
| P66 | [STAGE F28 PARENT POLICY ANCHOR](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/66_STAGE_F28_PARENT_POLICY_ANCHOR_PROMPT.md) | `05fb8f90` |
| P67 | [STAGE F28 WINDOW2 NOON RESUME](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/67_STAGE_F28_WINDOW2_NOON_RESUME_PROMPT.md) | `05fb8f90` |
| P68 | [STAGE F29 FROZEN RETENTION DIAGNOSTICS](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/68_STAGE_F29_FROZEN_RETENTION_DIAGNOSTICS_PROMPT.md) | `05fb8f90` |
| P69 | [STAGE F30 ROLE WEIGHTED ANCHOR LONG RUN](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/69_STAGE_F30_ROLE_WEIGHTED_ANCHOR_LONG_RUN_PROMPT.md) | `05fb8f90` |
| P70 | [TRAINING RUNTIME SAFETY REPAIR](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/70_TRAINING_RUNTIME_SAFETY_REPAIR_PROMPT.md) | `05fb8f90` |
| P71 | [STAGE F30R RUNTIME SAFE NIGHT RESTART](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/71_STAGE_F30R_RUNTIME_SAFE_NIGHT_RESTART_PROMPT.md) | `05fb8f90` |
| P72 | [F30R WINDOWS LONG PATH REPAIR](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/72_F30R_WINDOWS_LONG_PATH_REPAIR_PROMPT.md) | `05fb8f90` |
| P73 | [STAGE F30R WINDOW2 LONG PATH FIXED RESUME](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/73_STAGE_F30R_WINDOW2_LONG_PATH_FIXED_RESUME_PROMPT.md) | `05fb8f90` |
| P74 | [F30R VALIDATION PROCESS SCOPE REPAIR](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/74_F30R_VALIDATION_PROCESS_SCOPE_REPAIR_PROMPT.md) | `05fb8f90` |
| P75 | [STAGE F30R WINDOW3 PROCESS SCOPE FIXED NIGHT](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/75_STAGE_F30R_WINDOW3_PROCESS_SCOPE_FIXED_NIGHT_PROMPT.md) | `05fb8f90` |
| P76 | [STAGE F30R COMPLETE CURRENT TASK AUTHORIZATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/76_STAGE_F30R_COMPLETE_CURRENT_TASK_AUTHORIZATION_PROMPT.md) | `05fb8f90` |
| P77 | [STAGE F31 ROLE ONLY ANCHOR](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/77_STAGE_F31_ROLE_ONLY_ANCHOR_PROMPT.md) | `05fb8f90` |
| P78 | [STAGE F31 READONLY POSTPROCESS REPAIR](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/78_STAGE_F31_READONLY_POSTPROCESS_REPAIR_PROMPT.md) | `05fb8f90` |
| P79 | [STAGE F32 FROZEN STATE REHEARSAL](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/79_STAGE_F32_FROZEN_STATE_REHEARSAL_PROMPT.md) | `05fb8f90` |
| P80 | [STAGE F32 72H NIGHT EXECUTION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/80_STAGE_F32_72H_NIGHT_EXECUTION_PROMPT.md) | `05fb8f90` |
| P81 | [STAGE F33 F35 NIGHT EXECUTION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/81_STAGE_F33_F35_NIGHT_EXECUTION_PROMPT.md) | `05fb8f90` |
| P82 | [NIGHT AUTO RECOVERY IMPLEMENTATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/82_NIGHT_AUTO_RECOVERY_IMPLEMENTATION_PROMPT.md) | `05fb8f90` |
| P82 | [STAGE F36 F38 H CONTINUATION](https://github.com/1106266806/puerto-rico-rl/blob/d06321a7051e13e395d7f7df21e02de8242aa7b1/prompts/82_STAGE_F36_F38_H_CONTINUATION_PROMPT.md) | `d06321a7` |
| P83 | [NIGHT TRAINING INTEGRATION AUDIT](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/83_NIGHT_TRAINING_INTEGRATION_AUDIT_PROMPT.md) | `05fb8f90` |
| P83 | [STAGE F39 F41 RETENTION DIAGNOSTIC](https://github.com/1106266806/puerto-rico-rl/blob/4f0e125e2903dc56ca4bece51826ab873b88fe68/prompts/83_STAGE_F39_F41_RETENTION_DIAGNOSTIC_PROMPT.md) | `4f0e125e` |
| P84 | [STAGE F39 F41 DIAGNOSTIC RESTART](https://github.com/1106266806/puerto-rico-rl/blob/4f0e125e2903dc56ca4bece51826ab873b88fe68/prompts/84_STAGE_F39_F41_DIAGNOSTIC_RESTART_PROMPT.md) | `4f0e125e` |
| P85 | [STAGE F42 OFFLINE RETENTION AUDIT](https://github.com/1106266806/puerto-rico-rl/blob/2c5f4e59989bbb758e9c767a01e154a076b62d3d/prompts/85_STAGE_F42_OFFLINE_RETENTION_AUDIT_PROMPT.md) | `2c5f4e59` |
| P86 | [STAGE F43 FRESH SEED RETENTION REPLICATION](https://github.com/1106266806/puerto-rico-rl/blob/2b469177804b7a24964ddc776da1dc5e3150a595/prompts/86_STAGE_F43_FRESH_SEED_RETENTION_REPLICATION_PROMPT.md) | `2b469177` |
| P87 | [STAGE F44 FRESH SEED RETENTION RESTART](https://github.com/1106266806/puerto-rico-rl/blob/2624e7e9aa67510239a8b1b14c817ce70a8a17ad/prompts/87_STAGE_F44_FRESH_SEED_RETENTION_RESTART_PROMPT.md) | `2624e7e9` |
| P88 | [STAGE F45 AUDIT REPAIR CK PAIRING](https://github.com/1106266806/puerto-rico-rl/blob/277ca5775a817233ce6c1dcdfe6cd0ba5cbb0c2a/prompts/88_STAGE_F45_AUDIT_REPAIR_CK_PAIRING_PROMPT.md) | `277ca577` |
| P89 | [STAGE F46 BIDIRECTIONAL ROLE SWAP](https://github.com/1106266806/puerto-rico-rl/blob/3593a4ba96d3cf400ef7a929aa83d7264e2d0fb9/prompts/89_STAGE_F46_BIDIRECTIONAL_ROLE_SWAP_PROMPT.md) | `3593a4ba` |

</details>

<details>
<summary>P90–P112 · Experiment supervision and replay recovery (23)</summary>

| ID | Archive record | Source |
| --- | --- | --- |
| P90 | [STAGE F46 EARLIER DEADLINE OVERRIDE](https://github.com/1106266806/puerto-rico-rl/blob/3593a4ba96d3cf400ef7a929aa83d7264e2d0fb9/prompts/90_STAGE_F46_EARLIER_DEADLINE_OVERRIDE_PROMPT.md) | `3593a4ba` |
| P91 | [STAGE F47 F46 REPAIR AND REAUDIT](https://github.com/1106266806/puerto-rico-rl/blob/edf8fd51fb8eb7371059a548f2174403c2b161ee/prompts/91_STAGE_F47_F46_REPAIR_AND_REAUDIT_PROMPT.md) | `edf8fd51` |
| P92 | [STAGE F48 503 DIAGNOSIS AND REPAIR PLAN](https://github.com/1106266806/puerto-rico-rl/blob/581b585be0a10b97978f87aee7d94d3942816424/prompts/92_STAGE_F48_503_DIAGNOSIS_AND_REPAIR_PLAN_PROMPT.md) | `581b585b` |
| P93 | [STAGE F48 SESSION PATH REPAIR AND REAUDIT](https://github.com/1106266806/puerto-rico-rl/blob/581b585be0a10b97978f87aee7d94d3942816424/prompts/93_STAGE_F48_SESSION_PATH_REPAIR_AND_REAUDIT_PROMPT.md) | `581b585b` |
| P94 | [PYTEST FAULT ISOLATION REPAIR](https://github.com/1106266806/puerto-rico-rl/blob/13cb0af920b8e106cdd8bc4fba85fecfea8f8e8f/prompts/94_PYTEST_FAULT_ISOLATION_REPAIR_PROMPT.md) | `13cb0af9` |
| P95 | [STAGE F49 FAULT ISOLATION QUALIFICATION](https://github.com/1106266806/puerto-rico-rl/blob/0a94c83f468cc79160e8b963f0ee9dde5cf266d7/prompts/95_STAGE_F49_FAULT_ISOLATION_QUALIFICATION_PROMPT.md) | `0a94c83f` |
| P96 | [STAGE F50 SEED BINDING REPAIR AND REAUDIT](https://github.com/1106266806/puerto-rico-rl/blob/ecf32f554b54ba0d50d5f90d558f1753d25aefc8/prompts/96_STAGE_F50_SEED_BINDING_REPAIR_AND_REAUDIT_PROMPT.md) | `ecf32f55` |
| P97 | [STAGE F50 SOL HANDOFF QUOTA OVERRIDE](https://github.com/1106266806/puerto-rico-rl/blob/ecf32f554b54ba0d50d5f90d558f1753d25aefc8/prompts/97_STAGE_F50_SOL_HANDOFF_QUOTA_OVERRIDE_PROMPT.md) | `ecf32f55` |
| P98 | [STAGE F51 HISTORICAL CONTEXT PREFLIGHT AND REAUDIT](https://github.com/1106266806/puerto-rico-rl/blob/396a700c0fffc347e7b36fdf8e27ba534793f271/prompts/98_STAGE_F51_HISTORICAL_CONTEXT_PREFLIGHT_AND_REAUDIT_PROMPT.md) | `396a700c` |
| P99 | [STAGE F52 SPAWN PROVENANCE REPAIR AND REAUDIT](https://github.com/1106266806/puerto-rico-rl/blob/338d14fb52386f02cc84536ddc3521e6fa8b182c/prompts/99_STAGE_F52_SPAWN_PROVENANCE_REPAIR_AND_REAUDIT_PROMPT.md) | `338d14fb` |
| P100 | [STAGE F53 READY BARRIER EXECUTION PREFLIGHT](https://github.com/1106266806/puerto-rico-rl/blob/ec3cdd6397e13bfa4733c357e1fac230e90625bf/prompts/100_STAGE_F53_READY_BARRIER_EXECUTION_PREFLIGHT_PROMPT.md) | `ec3cdd63` |
| P101 | [STAGE F53 COMPLETION BARRIER AMENDMENT](https://github.com/1106266806/puerto-rico-rl/blob/ec3cdd6397e13bfa4733c357e1fac230e90625bf/prompts/101_STAGE_F53_COMPLETION_BARRIER_AMENDMENT_PROMPT.md) | `ec3cdd63` |
| P102 | [STAGE F54 EXISTING DATA REAUDIT](https://github.com/1106266806/puerto-rico-rl/blob/08af6b0565c15a48ba2e15c1785ea169825cf1e4/prompts/102_STAGE_F54_EXISTING_DATA_REAUDIT_PROMPT.md) | `08af6b05` |
| P103 | [STAGE F55 ROLE STATE REPLAY](https://github.com/1106266806/puerto-rico-rl/blob/4b5a1f1aff65f0d00c00bb14e2faf1ae2f9d760e/prompts/103_STAGE_F55_ROLE_STATE_REPLAY_PROMPT.md) | `4b5a1f1a` |
| P104 | [STAGE F55R ADMIT CLI RECOVERY](https://github.com/1106266806/puerto-rico-rl/blob/13cb0af920b8e106cdd8bc4fba85fecfea8f8e8f/prompts/104_STAGE_F55R_ADMIT_CLI_RECOVERY_PROMPT.md) | `13cb0af9` |
| P105 | [STAGE F55S LEASE CLOCK RECOVERY](https://github.com/1106266806/puerto-rico-rl/blob/13cb0af920b8e106cdd8bc4fba85fecfea8f8e8f/prompts/105_STAGE_F55S_LEASE_CLOCK_RECOVERY_PROMPT.md) | `13cb0af9` |
| P106 | [STAGE F55S QUALIFIED CONTINUATION](https://github.com/1106266806/puerto-rico-rl/blob/13cb0af920b8e106cdd8bc4fba85fecfea8f8e8f/prompts/106_STAGE_F55S_QUALIFIED_CONTINUATION_PROMPT.md) | `13cb0af9` |
| P107 | [STAGE F55S REGISTRATION RACE REPAIR AND BUDGET ASSESSMENT](https://github.com/1106266806/puerto-rico-rl/blob/13cb0af920b8e106cdd8bc4fba85fecfea8f8e8f/prompts/107_STAGE_F55S_REGISTRATION_RACE_REPAIR_AND_BUDGET_ASSESSMENT_PROMPT.md) | `13cb0af9` |
| P108 | [STAGE F55S SHORT WINDOW NIGHT PREPARATION](https://github.com/1106266806/puerto-rico-rl/blob/13cb0af920b8e106cdd8bc4fba85fecfea8f8e8f/prompts/108_STAGE_F55S_SHORT_WINDOW_NIGHT_PREPARATION_PROMPT.md) | `13cb0af9` |
| P109 | [STAGE F55S INDEPENDENT SOURCE MIGRATION](https://github.com/1106266806/puerto-rico-rl/blob/13cb0af920b8e106cdd8bc4fba85fecfea8f8e8f/prompts/109_STAGE_F55S_INDEPENDENT_SOURCE_MIGRATION_PROMPT.md) | `13cb0af9` |
| P110 | [STAGE F55S MEASURED CONTINUATION](https://github.com/1106266806/puerto-rico-rl/blob/13cb0af920b8e106cdd8bc4fba85fecfea8f8e8f/prompts/110_STAGE_F55S_MEASURED_CONTINUATION_PROMPT.md) | `13cb0af9` |
| P111 | [STAGE F55S POOLED MEASURED PRODUCTION](https://github.com/1106266806/puerto-rico-rl/blob/13cb0af920b8e106cdd8bc4fba85fecfea8f8e8f/prompts/111_STAGE_F55S_POOLED_MEASURED_PRODUCTION_PROMPT.md) | `13cb0af9` |
| P112 | [STAGE F55S POSTTRAIN CONTINUATION](https://github.com/1106266806/puerto-rico-rl/blob/13cb0af920b8e106cdd8bc4fba85fecfea8f8e8f/prompts/112_STAGE_F55S_POSTTRAIN_CONTINUATION_PROMPT.md) | `13cb0af9` |

</details>

<details>
<summary>P113–P134 · Operations, simulator, search and expert pools (33)</summary>

| ID | Archive record | Source |
| --- | --- | --- |
| P113 | [EXPERIMENT OPERATIONS STANDARD](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/113_EXPERIMENT_OPERATIONS_STANDARD_PROMPT.md) | `05fb8f90` |
| P114 | [OPS RELIABILITY REAL RECOVERY](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/114_OPS_RELIABILITY_REAL_RECOVERY_PROMPT.md) | `05fb8f90` |
| P115 | [NIGHT RECOVERY PER ISSUE POLICY](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/115_NIGHT_RECOVERY_PER_ISSUE_POLICY_PROMPT.md) | `05fb8f90` |
| P116 | [OPS RELIABILITY 02 SOL RECOVERY](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/116_OPS_RELIABILITY_02_SOL_RECOVERY_PROMPT.md) | `05fb8f90` |
| P117 | [OPS RELIABILITY 02 ENGINEERING CONTINUATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/117_OPS_RELIABILITY_02_ENGINEERING_CONTINUATION_PROMPT.md) | `05fb8f90` |
| P118 | [OPS RELIABILITY 02 COMMITTED CONTINUATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/118_OPS_RELIABILITY_02_COMMITTED_CONTINUATION_PROMPT.md) | `05fb8f90` |
| P119 | [ENGINEERING CLOSEOUT AND BOUNDED REVISION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/119_ENGINEERING_CLOSEOUT_AND_BOUNDED_REVISION_PROMPT.md) | `05fb8f90` |
| P120 | [F21 LR RETENTION 01](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/120_F21_LR_RETENTION_01_PROMPT.md) | `05fb8f90` |
| P121 | [F21 MIXED ROBUSTNESS 01](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/121_F21_MIXED_ROBUSTNESS_01_PROMPT.md) | `05fb8f90` |
| P122 | [F21 MIXED REPAIR 01](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/122_F21_MIXED_REPAIR_01_PROMPT.md) | `05fb8f90` |
| P123 | [HEARTBEAT SUPERVISION STANDARD](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/123_HEARTBEAT_SUPERVISION_STANDARD_PROMPT.md) | `05fb8f90` |
| P124 | [F21 MIXED REPAIR CONTINUATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/124_F21_MIXED_REPAIR_CONTINUATION_PROMPT.md) | `05fb8f90` |
| P125 | [F21 MIXED REPAIR RECHECK](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/125_F21_MIXED_REPAIR_RECHECK_PROMPT.md) | `05fb8f90` |
| P125 | [LOCAL BATTLE V2 IMPLEMENTATION](https://github.com/1106266806/puerto-rico-rl/blob/0cbc8bea4fed3f3e4079b60f8176a1c1c2741886/prompts/125_LOCAL_BATTLE_V2_IMPLEMENTATION_PROMPT.md) | `0cbc8bea` |
| P126 | [EXTERNAL OPPONENT DEPLOYMENT](https://github.com/1106266806/puerto-rico-rl/blob/8aecd58f4b93f237a5abb0461b068c85967a50dc/prompts/126_EXTERNAL_OPPONENT_DEPLOYMENT_PROMPT.md) | `8aecd58f` |
| P126 | [LOCAL BATTLE UX IMPROVEMENTS](https://github.com/1106266806/puerto-rico-rl/blob/0cbc8bea4fed3f3e4079b60f8176a1c1c2741886/prompts/126_LOCAL_BATTLE_UX_IMPROVEMENTS_PROMPT.md) | `0cbc8bea` |
| P127 | [EVOLVER PYTHON PORT](https://github.com/1106266806/puerto-rico-rl/blob/8aecd58f4b93f237a5abb0461b068c85967a50dc/prompts/127_EVOLVER_PYTHON_PORT_PROMPT.md) | `8aecd58f` |
| P127 | [LOCAL BATTLE PLAYER SIDEBAR](https://github.com/1106266806/puerto-rico-rl/blob/0cbc8bea4fed3f3e4079b60f8176a1c1c2741886/prompts/127_LOCAL_BATTLE_PLAYER_SIDEBAR_PROMPT.md) | `0cbc8bea` |
| P128 | [EXTERNAL MIXED TABLE EVALUATION](https://github.com/1106266806/puerto-rico-rl/blob/8aecd58f4b93f237a5abb0461b068c85967a50dc/prompts/128_EXTERNAL_MIXED_TABLE_EVALUATION_PROMPT.md) | `8aecd58f` |
| P128 | [LOCAL BATTLE WORKSITE ICONS](https://github.com/1106266806/puerto-rico-rl/blob/0cbc8bea4fed3f3e4079b60f8176a1c1c2741886/prompts/128_LOCAL_BATTLE_WORKSITE_ICONS_PROMPT.md) | `0cbc8bea` |
| P129 | [EXTERNAL SEARCH COMPATIBILITY AUDIT](https://github.com/1106266806/puerto-rico-rl/blob/8aecd58f4b93f237a5abb0461b068c85967a50dc/prompts/129_EXTERNAL_SEARCH_COMPATIBILITY_AUDIT_PROMPT.md) | `8aecd58f` |
| P129 | [LOCAL BATTLE EVOLVER](https://github.com/1106266806/puerto-rico-rl/blob/0cbc8bea4fed3f3e4079b60f8176a1c1c2741886/prompts/129_LOCAL_BATTLE_EVOLVER_PROMPT.md) | `0cbc8bea` |
| P130 | [LOCAL BATTLE INLINE ACTIONS](https://github.com/1106266806/puerto-rico-rl/blob/0cbc8bea4fed3f3e4079b60f8176a1c1c2741886/prompts/130_LOCAL_BATTLE_INLINE_ACTIONS_PROMPT.md) | `0cbc8bea` |
| P130 | [NATIVE ACTION EQUIVALENCE](https://github.com/1106266806/puerto-rico-rl/blob/8aecd58f4b93f237a5abb0461b068c85967a50dc/prompts/130_NATIVE_ACTION_EQUIVALENCE_PROMPT.md) | `8aecd58f` |
| P131 | [EXTERNAL STAGE AND BUDGET AUDIT](https://github.com/1106266806/puerto-rico-rl/blob/8aecd58f4b93f237a5abb0461b068c85967a50dc/prompts/131_EXTERNAL_STAGE_AND_BUDGET_AUDIT_PROMPT.md) | `8aecd58f` |
| P131 | [F21 FINITE SEARCH VALIDATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/131_F21_FINITE_SEARCH_VALIDATION_PROMPT.md) | `05fb8f90` |
| P131 | [LOCAL BATTLE MAYOR ON BOARD](https://github.com/1106266806/puerto-rico-rl/blob/0cbc8bea4fed3f3e4079b60f8176a1c1c2741886/prompts/131_LOCAL_BATTLE_MAYOR_ON_BOARD_PROMPT.md) | `0cbc8bea` |
| P132 | [LOCAL BATTLE CAPTAIN STORAGE ON BOARD](https://github.com/1106266806/puerto-rico-rl/blob/0cbc8bea4fed3f3e4079b60f8176a1c1c2741886/prompts/132_LOCAL_BATTLE_CAPTAIN_STORAGE_ON_BOARD_PROMPT.md) | `0cbc8bea` |
| P132 | [NEXT GENERATION EXPERT POOL LOCAL PLAN](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/132_NEXT_GENERATION_EXPERT_POOL_LOCAL_PLAN_PROMPT.md) | `05fb8f90` |
| P133 | [EXPERT POOL P0P1 IMPLEMENTATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/133_EXPERT_POOL_P0P1_IMPLEMENTATION_PROMPT.md) | `05fb8f90` |
| P133 | [PORTABLE LOCAL BATTLE RELEASE](https://github.com/1106266806/puerto-rico-rl/blob/0cbc8bea4fed3f3e4079b60f8176a1c1c2741886/prompts/133_PORTABLE_LOCAL_BATTLE_RELEASE_PROMPT.md) | `0cbc8bea` |
| P134 | [OFFLINE LOCAL BATTLE RELEASE](https://github.com/1106266806/puerto-rico-rl/blob/0cbc8bea4fed3f3e4079b60f8176a1c1c2741886/prompts/134_OFFLINE_LOCAL_BATTLE_RELEASE_PROMPT.md) | `0cbc8bea` |
| P134 | [EXPERT POOL P2 IMPLEMENTATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt134_EXPERT_POOL_P2_IMPLEMENTATION.md) | `05fb8f90` |

</details>

<details>
<summary>P135–P162 · Expert training and role studies (28)</summary>

| ID | Archive record | Source |
| --- | --- | --- |
| P135 | [ARCHIVE NUMBERING CONVENTION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt135_ARCHIVE_NUMBERING_CONVENTION.md) | `05fb8f90` |
| P136 | [EXPERT POOL P2 ASTRA REVIEW](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt136_EXPERT_POOL_P2_ASTRA_REVIEW.md) | `05fb8f90` |
| P137 | [EXPERT POOL P2 CONTINUITY REVISION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt137_EXPERT_POOL_P2_CONTINUITY_REVISION.md) | `05fb8f90` |
| P138 | [SOL ASTRA ESCALATION BOUNDARY](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt138_SOL_ASTRA_ESCALATION_BOUNDARY.md) | `05fb8f90` |
| P139 | [EXPERT POOL P2 TYPED STATE CONTINUATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt139_EXPERT_POOL_P2_TYPED_STATE_CONTINUATION.md) | `05fb8f90` |
| P140 | [EXPERT POOL P2 PILOT ASTRA REVIEW](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt140_EXPERT_POOL_P2_PILOT_ASTRA_REVIEW.md) | `05fb8f90` |
| P141 | [EXPERT POOL P2 DIAGNOSTIC EXECUTION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt141_EXPERT_POOL_P2_DIAGNOSTIC_EXECUTION.md) | `05fb8f90` |
| P142 | [EXPERT POOL P2 DIAG STORAGE ASTRA REVIEW](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt142_EXPERT_POOL_P2_DIAG_STORAGE_ASTRA_REVIEW.md) | `05fb8f90` |
| P143 | [EXPERT POOL P2 STORAGE CONTINUATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt143_EXPERT_POOL_P2_STORAGE_CONTINUATION.md) | `05fb8f90` |
| P144 | [EXPERT POOL P2 CREDIT REVIEW](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt144_EXPERT_POOL_P2_CREDIT_REVIEW.md) | `05fb8f90` |
| P145 | [EXPERT POOL CREDIT IMPLEMENTATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt145_EXPERT_POOL_CREDIT_IMPLEMENTATION.md) | `05fb8f90` |
| P146 | [EXPERT POOL CREDIT OPERATIONAL CONTINUATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt146_EXPERT_POOL_CREDIT_OPERATIONAL_CONTINUATION.md) | `05fb8f90` |
| P147 | [EXPERT POOL CREDIT FINAL DELIVERY](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt147_EXPERT_POOL_CREDIT_FINAL_DELIVERY.md) | `05fb8f90` |
| P148 | [EXPERT POOL CREDIT ASTRA REVIEW](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt148_EXPERT_POOL_CREDIT_ASTRA_REVIEW.md) | `05fb8f90` |
| P149 | [EXPERT POOL CREDIT FOLLOWUP IMPLEMENTATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt149_EXPERT_POOL_CREDIT_FOLLOWUP_IMPLEMENTATION.md) | `05fb8f90` |
| P150 | [EXPERT POOL ROLE DIAGNOSTIC NOON](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt150_EXPERT_POOL_ROLE_DIAGNOSTIC_NOON.md) | `05fb8f90` |
| P151 | [EXPERT POOL ROLE VALUE IMPLEMENTATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt151_EXPERT_POOL_ROLE_VALUE_IMPLEMENTATION.md) | `05fb8f90` |
| P152 | [EXPERT POOL ROLE IDENTIFIABILITY IMPLEMENTATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt152_EXPERT_POOL_ROLE_IDENTIFIABILITY_IMPLEMENTATION.md) | `05fb8f90` |
| P153 | [EXPERT POOL ROLE RELIABILITY IMPLEMENTATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt153_EXPERT_POOL_ROLE_RELIABILITY_IMPLEMENTATION.md) | `05fb8f90` |
| P154 | [EXPERT POOL ROLE ECONOMY PROBE IMPLEMENTATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt154_EXPERT_POOL_ROLE_ECONOMY_PROBE_IMPLEMENTATION.md) | `05fb8f90` |
| P155 | [GITHUB REPOSITORY OWNERSHIP](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt155_GITHUB_REPOSITORY_OWNERSHIP.md) | `05fb8f90` |
| P156 | [EXPERT POOL ROLE ECONOMY CONFIRM SPECIFICATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt156_EXPERT_POOL_ROLE_ECONOMY_CONFIRM_SPECIFICATION.md) | `05fb8f90` |
| P157 | [ROLE ECONOMY CONFIRM AND CONDITIONAL LEARNING](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt157_ROLE_ECONOMY_CONFIRM_AND_CONDITIONAL_LEARNING.md) | `05fb8f90` |
| P158 | [REMOVE FULL WINDOW TIME ADMISSION GATE](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt158_REMOVE_FULL_WINDOW_TIME_ADMISSION_GATE.md) | `05fb8f90` |
| P159 | [ROLE ECONOMY LEARNING CONTINUATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt159_ROLE_ECONOMY_LEARNING_CONTINUATION.md) | `05fb8f90` |
| P160 | [ROLE ECONOMY ACTIVE SUPERVISION START](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt160_ROLE_ECONOMY_ACTIVE_SUPERVISION_START.md) | `05fb8f90` |
| P161 | [F DRIVE BACKUP MIGRATION AND RECOVERY](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt161_F_DRIVE_BACKUP_MIGRATION_AND_RECOVERY.md) | `05fb8f90` |
| P162 | [ROLE ECONOMY RESOURCE RECOVERY](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt162_ROLE_ECONOMY_RESOURCE_RECOVERY.md) | `05fb8f90` |

</details>

<details>
<summary>P163–P189 · Generalist models, expert guidance and public history (28)</summary>

| ID | Archive record | Source |
| --- | --- | --- |
| P163 | [GENERALIST FACTORIAL IMPLEMENTATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt163_GENERALIST_FACTORIAL_IMPLEMENTATION.md) | `05fb8f90` |
| P164 | [GENERALIST PAIRED BASELINE CORRECTION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt164_GENERALIST_PAIRED_BASELINE_CORRECTION.md) | `05fb8f90` |
| P165 | [GENERALIST RESOURCE WAIT RECOVERY](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt165_GENERALIST_RESOURCE_WAIT_RECOVERY.md) | `05fb8f90` |
| P166 | [OBJECTIVE REFINEMENT IMPLEMENTATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt166_OBJECTIVE_REFINEMENT_IMPLEMENTATION.md) | `05fb8f90` |
| P167 | [OBJECTIVE RESULT ANALYSIS ONLY](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt167_OBJECTIVE_RESULT_ANALYSIS_ONLY.md) | `05fb8f90` |
| P168 | [CRITIC SEPARATION IMPLEMENTATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt168_CRITIC_SEPARATION_IMPLEMENTATION.md) | `05fb8f90` |
| P169 | [CRITIC RESULT ANALYSIS AND NEXT DIRECTION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt169_CRITIC_RESULT_ANALYSIS_AND_NEXT_DIRECTION.md) | `05fb8f90` |
| P170 | [E6 STUDENT IMITATION PLAN ONLY](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt170_E6_STUDENT_IMITATION_PLAN_ONLY.md) | `05fb8f90` |
| P171 | [E6 STUDENT IMITATION IMPLEMENTATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt171_E6_STUDENT_IMITATION_IMPLEMENTATION.md) | `05fb8f90` |
| P172 | [E6 INTENT STATE ASTRA REVIEW](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt172_E6_INTENT_STATE_ASTRA_REVIEW.md) | `05fb8f90` |
| P173 | [E6 INTENT TRANSACTION REV02 IMPLEMENTATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt173_E6_INTENT_TRANSACTION_REV02_IMPLEMENTATION.md) | `05fb8f90` |
| P174 | [FRONTIER FRAMEWORK ALIGNMENT RULES](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt174_FRONTIER_FRAMEWORK_ALIGNMENT_RULES.md) | `05fb8f90` |
| P175 | [E6 MAINLINE NEXT TASK PLANNING](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt175_E6_MAINLINE_NEXT_TASK_PLANNING.md) | `05fb8f90` |
| P176 | [E6 MAINLINE ASTRA SCIENTIFIC REVIEW](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt176_E6_MAINLINE_ASTRA_SCIENTIFIC_REVIEW.md) | `05fb8f90` |
| P177 | [E6 GUIDANCE ENTRY DIAG EXECUTION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt177_E6_GUIDANCE_ENTRY_DIAG_EXECUTION.md) | `05fb8f90` |
| P178 | [E6 ENTRY RESULT ANALYSIS NEXT DIRECTION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt178_E6_ENTRY_RESULT_ANALYSIS_NEXT_DIRECTION.md) | `05fb8f90` |
| P179 | [E6 COVERAGE VALUE IMPLEMENTATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt179_E6_COVERAGE_VALUE_IMPLEMENTATION.md) | `05fb8f90` |
| P180 | [E6 GUIDANCE NOON CONTINUATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt180_E6_GUIDANCE_NOON_CONTINUATION.md) | `05fb8f90` |
| P181 | [E6 LIMITED TEACHING EXECUTION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt181_E6_LIMITED_TEACHING_EXECUTION.md) | `05fb8f90` |
| P182 | [E6 LIMITED TEACHING COVERAGE REVISION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt182_E6_LIMITED_TEACHING_COVERAGE_REVISION.md) | `05fb8f90` |
| P183 | [E6 TEACHING TRANSFER BRIDGE EXECUTION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt183_E6_TEACHING_TRANSFER_BRIDGE_EXECUTION.md) | `05fb8f90` |
| P183 | [P3 PUBLIC HISTORY PARALLEL IMPLEMENTATION](https://github.com/1106266806/puerto-rico-rl/blob/eb1f86c34a996124c8cdf1e9ae22172f05515a54/prompts/prompt183_P3_PUBLIC_HISTORY_PARALLEL_IMPLEMENTATION.md) | `eb1f86c3` |
| P184 | [E6 ONE INTERVENTION DEV EXECUTION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt184_E6_ONE_INTERVENTION_DEV_EXECUTION.md) | `05fb8f90` |
| P185 | [E6 PUBLIC ADVICE SELECTION EXECUTION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt185_E6_PUBLIC_ADVICE_SELECTION_EXECUTION.md) | `05fb8f90` |
| P186 | [E6 ADVICE DISK RESERVE RECOVERY](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt186_E6_ADVICE_DISK_RESERVE_RECOVERY.md) | `05fb8f90` |
| P187 | [E6 ADVICE MONITOR GAP RECOVERY](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt187_E6_ADVICE_MONITOR_GAP_RECOVERY.md) | `05fb8f90` |
| P188 | [E6 ADVICE LABEL PRECISION EXECUTION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt188_E6_ADVICE_LABEL_PRECISION_EXECUTION.md) | `05fb8f90` |
| P189 | [F DRIVE WORKSPACE MIGRATION AND RECOVERY](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt189_F_DRIVE_WORKSPACE_MIGRATION_AND_RECOVERY.md) | `05fb8f90` |

</details>

<details>
<summary>P190–P211 · Midterm studies and frozen policies (22)</summary>

| ID | Archive record | Source |
| --- | --- | --- |
| P190 | [BILINGUAL CLASS MIDTERM](report304_midterm_and_protocols.md) | Synopsis |
| P191 | [BILINGUAL RESEARCH PROGRESS](report304_midterm_and_protocols.md) | Synopsis |
| P192 | [MIDTERM TRAINING ARRANGEMENT](report304_midterm_and_protocols.md) | Synopsis |
| P193 | [MIDTERM TRAINING EXECUTION](report304_midterm_and_protocols.md) | Synopsis |
| P194 | [AUTONOMOUS POLICY MIDTERM ROADMAP](report304_midterm_and_protocols.md) | Synopsis |
| P195 | [MIDTERM ROLE Q 72 EXECUTION](report304_midterm_and_protocols.md) | Synopsis |
| P196 | [MIDTERM MULTI EXPERT ROLE VALUE EXECUTION](https://github.com/1106266806/puerto-rico-rl/blob/48f0fc8f25e7dff5bdea8f34c875999f21b63787/prompts/prompt196_MIDTERM_MULTI_EXPERT_ROLE_VALUE_EXECUTION.md) | `48f0fc8f` |
| P197 | [MIDTERM ROLE OVERRIDE EXECUTION](https://github.com/1106266806/puerto-rico-rl/blob/286b0348bd1910596d8eea13d9a42ad64068203d/prompts/prompt197_MIDTERM_ROLE_OVERRIDE_EXECUTION.md) | `286b0348` |
| P198 | [MIDTERM ROLE DATA SCALE EXECUTION](https://github.com/1106266806/puerto-rico-rl/blob/5eac6963e16cb445a5e2b869bb0caac6adcb894e/prompts/prompt198_MIDTERM_ROLE_DATA_SCALE_EXECUTION.md) | `5eac6963` |
| P199 | [MIDTERM ROLE VALUE CAPACITY EXECUTION](https://github.com/1106266806/puerto-rico-rl/blob/b9d610890a0d1c208c1960a6542d6cb0180de684/prompts/prompt199_MIDTERM_ROLE_VALUE_CAPACITY_EXECUTION.md) | `b9d61089` |
| P200 | [FINAL PROJECT PLAN AND NIGHT AUDIT](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt200_FINAL_PROJECT_PLAN_AND_NIGHT_AUDIT.md) | `05fb8f90` |
| P201 | [FINAL RL NIGHT01 DEVELOPMENT](https://github.com/1106266806/puerto-rico-rl/blob/e9690ca92b2f1aa80bf436d210d5f9ced80d767a/prompts/prompt201_FINAL_RL_NIGHT01_DEVELOPMENT.md) | `e9690ca9` |
| P202 | [FINAL PROJECT NIGHT CONTINUATION AUDIT](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt202_FINAL_PROJECT_NIGHT_CONTINUATION_AUDIT.md) | `05fb8f90` |
| P203 | [S0M NEW SEED REPLICATION](https://github.com/1106266806/puerto-rico-rl/blob/b2ada31fe54a532fc203e2dc233fe90d045118d3/prompts/prompt203_S0M_NEW_SEED_REPLICATION.md) | `b2ada31f` |
| P204 | [N03 BUILDER ONCE DEV](https://github.com/1106266806/puerto-rico-rl/blob/b2ada31fe54a532fc203e2dc233fe90d045118d3/prompts/prompt204_N03_BUILDER_ONCE_DEV.md) | `b2ada31f` |
| P205 | [N04 BUILDER RIDGE GATE DEV](https://github.com/1106266806/puerto-rico-rl/blob/b2ada31fe54a532fc203e2dc233fe90d045118d3/prompts/prompt205_N04_BUILDER_RIDGE_GATE_DEV.md) | `b2ada31f` |
| P206 | [N05 ROLE ECONOMY DEV](https://github.com/1106266806/puerto-rico-rl/blob/b2ada31fe54a532fc203e2dc233fe90d045118d3/prompts/prompt206_N05_ROLE_ECONOMY_DEV.md) | `b2ada31f` |
| P207 | [N06 PUBLIC ROLE ROUTER DEV](https://github.com/1106266806/puerto-rico-rl/blob/b2ada31fe54a532fc203e2dc233fe90d045118d3/prompts/prompt207_N06_PUBLIC_ROLE_ROUTER_DEV.md) | `b2ada31f` |
| P208 | [N07 PUBLIC POLICY SEARCH DEV](https://github.com/1106266806/puerto-rico-rl/blob/c6b43fd583597b56a7349f1ac2672c22604ab8b3/prompts/prompt208_N07_PUBLIC_POLICY_SEARCH_DEV.md) | `c6b43fd5` |
| P209 | [N08 FROZEN POLICY ENSEMBLE DEV](https://github.com/1106266806/puerto-rico-rl/blob/87a09a2eff3912cb05e3cde1201556530d2a9f60/prompts/prompt209_N08_FROZEN_POLICY_ENSEMBLE_DEV.md) | `87a09a2e` |
| P210 | [N09 SETTLER CAPACITY DEV](https://github.com/1106266806/puerto-rico-rl/blob/a13b7c6671224d40f7fa7f63edf54c7ecb51ff38/prompts/prompt210_N09_SETTLER_CAPACITY_DEV.md) | `a13b7c66` |
| P211 | [N10 ECONOMIC CONFIRM DEV](https://github.com/1106266806/puerto-rico-rl/blob/93dd1e686c9cada188a3d996b72abcaff8692e40/prompts/prompt211_N10_ECONOMIC_CONFIRM_DEV.md) | `93dd1e68` |

</details>

<details>
<summary>P212–P230 · Builder, role scoring and early full policies (19)</summary>

| ID | Archive record | Source |
| --- | --- | --- |
| P212 | [N08 Y BUILDER SCORING DESIGN](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt212_N08_Y_BUILDER_SCORING_DESIGN.md) | `05fb8f90` |
| P213 | [N08 Y BUILDER SCORING EXECUTION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt213_N08_Y_BUILDER_SCORING_EXECUTION.md) | `05fb8f90` |
| P214 | [N08 Y BUILDER REPLAY DIAGNOSTICS](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt214_N08_Y_BUILDER_REPLAY_DIAGNOSTICS.md) | `05fb8f90` |
| P215 | [N08 Y ROLE TRANSFORMER DESIGN](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt215_N08_Y_ROLE_TRANSFORMER_DESIGN.md) | `05fb8f90` |
| P216 | [N08 Y ROLE SCREEN EXECUTION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt216_N08_Y_ROLE_SCREEN_EXECUTION.md) | `05fb8f90` |
| P217 | [N08 Y ROLE TRAINING EXECUTION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt217_N08_Y_ROLE_TRAINING_EXECUTION.md) | `05fb8f90` |
| P218 | [N08 Y ROLE CONFIRM EXECUTION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt218_N08_Y_ROLE_CONFIRM_EXECUTION.md) | `05fb8f90` |
| P219 | [N08 Y ROLE REPLAY DIAGNOSTICS](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt219_N08_Y_ROLE_REPLAY_DIAGNOSTICS.md) | `05fb8f90` |
| P220 | [N08 Y ROLE DEPTH WIDTH DESIGN](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt220_N08_Y_ROLE_DEPTH_WIDTH_DESIGN.md) | `05fb8f90` |
| P221 | [N08 Y ROLE DEPTH WIDTH EXECUTION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt221_N08_Y_ROLE_DEPTH_WIDTH_EXECUTION.md) | `05fb8f90` |
| P222 | [N08 Y ROLE DATA SCALE DESIGN](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt222_N08_Y_ROLE_DATA_SCALE_DESIGN.md) | `05fb8f90` |
| P223 | [FINAL PROJECT NOON PLAN](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt223_FINAL_PROJECT_NOON_PLAN.md) | `05fb8f90` |
| P224 | [FINAL NOON EXECUTION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt224_FINAL_NOON_EXECUTION.md) | `05fb8f90` |
| P225 | [FINAL PROJECT SPARE CAPACITY](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt225_FINAL_PROJECT_SPARE_CAPACITY.md) | `05fb8f90` |
| P226 | [N09 RANDOM EVOLVER PILOT](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt226_N09_RANDOM_EVOLVER_PILOT.md) | `05fb8f90` |
| P227 | [N09 FOUR LAYER EVOLVER CLONING](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt227_N09_FOUR_LAYER_EVOLVER_CLONING.md) | `05fb8f90` |
| P228 | [FULL TRANSFORMER BC PPO](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt228_FULL_TRANSFORMER_BC_PPO.md) | `05fb8f90` |
| P229 | [FULL TRANSFORMER SCALE](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt229_FULL_TRANSFORMER_SCALE.md) | `05fb8f90` |
| P230 | [FULL TRANSFORMER CPU RELEASE](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt230_FULL_TRANSFORMER_CPU_RELEASE.md) | `05fb8f90` |

</details>

<details>
<summary>P231–P246 · Full policy comparisons and follow-up tests (16)</summary>

| ID | Archive record | Source |
| --- | --- | --- |
| P231 | [FULL POLICY STRENGTH SPRINT](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt231_FULL_POLICY_STRENGTH_SPRINT.md) | `05fb8f90` |
| P232 | [FULL POLICY LEARNING ARMS](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt232_FULL_POLICY_LEARNING_ARMS.md) | `05fb8f90` |
| P233 | [CROSS TABLE TRANSFER](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt233_CROSS_TABLE_TRANSFER.md) | `05fb8f90` |
| P234 | [DIRECT ARENA](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt234_DIRECT_ARENA.md) | `05fb8f90` |
| P235 | [MATCHED PREFERENCE](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt235_MATCHED_PREFERENCE.md) | `05fb8f90` |
| P236 | [TEACHER PROBE](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt236_TEACHER_PROBE.md) | `05fb8f90` |
| P237 | [WIN PROBABILITY](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt237_WIN_PROBABILITY.md) | `05fb8f90` |
| P238 | [POLICY DISTILLATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt238_POLICY_DISTILLATION.md) | `05fb8f90` |
| P239 | [LOCKED METHOD ABLATIONS](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt239_LOCKED_METHOD_ABLATIONS.md) | `05fb8f90` |
| P240 | [CANDIDATE EXPORT AND EVIDENCE](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt240_CANDIDATE_EXPORT_AND_EVIDENCE.md) | `05fb8f90` |
| P241 | [ROLE SWAP](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt241_ROLE_SWAP.md) | `05fb8f90` |
| P242 | [RANDOM TEACHER REPLACEMENT](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt242_RANDOM_TEACHER_REPLACEMENT.md) | `05fb8f90` |
| P243 | [PROBABILITY TRANSFER CHECK](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt243_PROBABILITY_TRANSFER_CHECK.md) | `05fb8f90` |
| P244 | [MATCHED EARLY MILL](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt244_MATCHED_EARLY_MILL.md) | `05fb8f90` |
| P245 | [INDEPENDENT PPO REPLICATION](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt245_INDEPENDENT_PPO_REPLICATION.md) | `05fb8f90` |
| P246 | [HISTORICAL DETERMINISM](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/prompts/prompt246_HISTORICAL_DETERMINISM.md) | `05fb8f90` |

</details>

### Supporting files

<details>
<summary>Plots and analysis files (23)</summary>

- [critic_separation_01 / analysis.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/assets/critic_separation_01/analysis.json)
- [critic_separation_01 / analyze_readonly.py](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/assets/critic_separation_01/analyze_readonly.py)
- [critic_separation_01 / plot_results.py](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/assets/critic_separation_01/plot_results.py)
- [critic_separation_01 / results.png](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/assets/critic_separation_01/results.png)
- [e6_entry_01 / analysis.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/assets/e6_entry_01/analysis.json)
- [e6_entry_01 / analyze_readonly.py](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/assets/e6_entry_01/analyze_readonly.py)
- [generalist_factorial_01 / rank_gain.png](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/assets/generalist_factorial_01/rank_gain.png)
- [generalist_factorial_01 / reviewed_diagnostics.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/assets/generalist_factorial_01/reviewed_diagnostics.json)
- [generalist_factorial_01 / training_entropy.png](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/assets/generalist_factorial_01/training_entropy.png)
- [generalist_factorial_01 / training_reward.png](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/assets/generalist_factorial_01/training_reward.png)
- [objective_refinement_01 / analyze_failure_readonly.py](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/assets/objective_refinement_01/analyze_failure_readonly.py)
- [objective_refinement_01 / failure_analysis.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/assets/objective_refinement_01/failure_analysis.json)
- [objective_refinement_01 / failure_analysis.png](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/assets/objective_refinement_01/failure_analysis.png)
- [objective_refinement_01 / plot_failure_analysis.py](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/assets/objective_refinement_01/plot_failure_analysis.py)
- [objective_refinement_01 / reviewed_results.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/assets/objective_refinement_01/reviewed_results.json)
- [report200_credit_results.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/assets/report200_credit_results.json)
- [report200_credit_results.png](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/assets/report200_credit_results.png)
- [report201_review_evidence.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/assets/report201_review_evidence.json)
- [report206_followup_results.png](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/assets/report206_followup_results.png)
- [report206_followup_results.sources.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/assets/report206_followup_results.sources.json)
- [report272_frozen_policy_results.png](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/assets/report272_frozen_policy_results.png)
- [report274_development_rank_intervals.png](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/assets/report274_development_rank_intervals.png)
- [report274_playable_lineups.png](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/assets/report274_playable_lineups.png)

</details>

<details>
<summary>Earlier studies and policy development (24)</summary>

- [report196_credit_audit.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report196_credit_audit.json)
- [report231_objective_readonly_diagnostics.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report231_objective_readonly_diagnostics.json)
- [report272_night01_results.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report272_night01_results.json)
- [report274_absolute_playable_five_tables.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report274_absolute_playable_five_tables.json)
- [report274_builder_learned.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report274_builder_learned.json)
- [report274_builder_once.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report274_builder_once.json)
- [report274_economic_confirmation_96.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report274_economic_confirmation_96.json)
- [report274_economic_confirmation_scores.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report274_economic_confirmation_scores.json)
- [report274_economic_policy_learning.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report274_economic_policy_learning.json)
- [report274_economic_score_components.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report274_economic_score_components.json)
- [report274_frozen_ensemble.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report274_frozen_ensemble.json)
- [report274_frozen_pairwise_opponents.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report274_frozen_pairwise_opponents.json)
- [report274_frozen_policy_disagreement.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report274_frozen_policy_disagreement.json)
- [report274_frozen_strength_72_seeds.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report274_frozen_strength_72_seeds.json)
- [report274_learned_role_confirmation.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report274_learned_role_confirmation.json)
- [report274_night_closeout.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report274_night_closeout.json)
- [report274_paired_mixed_replays.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report274_paired_mixed_replays.json)
- [report274_playable_n08_y_actions.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report274_playable_n08_y_actions.json)
- [report274_playable_s0m_actions.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report274_playable_s0m_actions.json)
- [report274_role_factorial.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report274_role_factorial.json)
- [report274_role_opportunities.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report274_role_opportunities.json)
- [report274_s0m_replication.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report274_s0m_replication.json)
- [report274_settler_opportunities.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report274_settler_opportunities.json)
- [report274_trader_decisions.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report274_trader_decisions.json)

</details>

<details>
<summary>Mayor confirmation, PPO curves and role studies (20)</summary>

- [report296_confirm.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report296_confirm.json)
- [report296_dev.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report296_dev.json)
- [report296_inventory.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report296_inventory.json)
- [report296_latency.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report296_latency.json)
- [report296_loss.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report296_loss.json)
- [report296_rank.svg](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report296_rank.svg)
- [report296_retrospective.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report296_retrospective.json)
- [report296_settler.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report296_settler.json)
- [report296_training.svg](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report296_training.svg)
- [report297_checkpoints.csv](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report297_checkpoints.csv)
- [report297_human.csv](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report297_human.csv) — blank recording form
- [report297_references.bib](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report297_references.bib)
- [report297_returns.svg](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report297_returns.svg)
- [report297_sources.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report297_sources.json)
- [report297_strength.svg](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report297_strength.svg)
- [report297_updates.csv](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report297_updates.csv)
- [report298_levels.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report298_levels.json)
- [report298_probe.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report298_probe.json)
- [report298_scale.svg](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report298_scale.svg)
- [report299_random_evolver.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report299_random_evolver.json)

</details>

<details>
<summary>Imitation and full policy studies (21)</summary>

- [report300_clone.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report300_clone.json)
- [report300_clone.svg](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report300_clone.svg)
- [report301_full_transformer.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report301_full_transformer.json)
- [report301_full_transformer.svg](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report301_full_transformer.svg)
- [report302_scale.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report302_scale.json)
- [report302_scale.svg](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report302_scale.svg)
- [report303_ablation.svg](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report303_ablation.svg)
- [report303_arena.csv](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report303_arena.csv)
- [report303_building.csv](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report303_building.csv)
- [report303_calibration.svg](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report303_calibration.svg)
- [report303_dashboard.html](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report303_dashboard.html)
- [report303_early_building.svg](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report303_early_building.svg)
- [report303_games.csv](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report303_games.csv)
- [report303_interventions.csv](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report303_interventions.csv)
- [report303_learning.svg](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report303_learning.svg)
- [report303_probability.html](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report303_probability.html)
- [report303_replication.svg](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report303_replication.svg)
- [report303_results.json](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report303_results.json)
- [report303_role_swap.svg](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report303_role_swap.svg)
- [report303_sha256.txt](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report303_sha256.txt)
- [report303_transfer.svg](https://github.com/1106266806/puerto-rico-rl/blob/05fb8f90e1dfb1ac7d0f2ee6f5650db94acdfded/reports/evidence/report303_transfer.svg)

</details>
