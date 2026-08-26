# PPO Stage C.5 Cross-Play Champion Validation Report

Date: 2026-08-26
Prompt: `prompts/09_PPO_STAGE_C5_CROSSPLAY_CHAMPION_VALIDATION_PROMPT.md`
Ruleset: `basic-4p-v1`
Evaluation code branch: `validation/ppo-stage-c5-crossplay`

## Executive result

The Stage C.5 validation is complete without training or retraining.

- **Primary cross-play champion:** `A_terminal_rank_500k`
- **Random-anchor runner-up:** `C_score_margin_1m` by first-place rate, while A is better by average rank and pairwise A-vs-C.
- **Strategic-anchor runner-up:** `B_winner_only_1m` by average rank and pairwise B-vs-C; C has a slightly higher rare first-place rate.
- **Policy-pool recommendation:** retain A, B, and C as distinct policies until an opponent curriculum is completed; do not collapse the pool to a single policy for future evaluation.
- **Self-play readiness:** **NOT READY**. All three PPO candidates remain far behind the StrategicHeuristicBot stress opponent.
- **Non-transitivity:** no directed cycle was detected in either 4-agent ecosystem. The B/C ordering changes between ecosystems, demonstrating opponent-distribution dependence without an A/B/C cycle.

The recommendation is therefore to freeze A as the primary Stage C champion for downstream work and move to opponent-curriculum training/evaluation rather than pure self-play.

## 1. Frozen candidate registry and integrity

All candidates were loaded from the frozen registry in `configs/ppo_stage_c5_candidates.json`. No checkpoint was modified.

| ID | Reward | Global steps | Update count | Action / observation schema | Checkpoint SHA-256 | Training source commit |
|---|---|---:|---:|---|---|---|
| A `A_terminal_rank_500k` | `terminal_rank` | 500,000 | 245 | 3 / 2 | `48D445D4F07E3A650372F2DB9976FCDD151F936C5F66A8F098E4828A472960CD` | `d58344d61509ce96b85d31a94a40fdb520d44834` |
| B `B_winner_only_1m` | `winner_only` | 1,000,000 | 490 | 3 / 2 | `19B9FBB381AC15C3137DFBBC011B43205AFBF2C0402C9880E27313A04C26A073` | `d58344d61509ce96b85d31a94a40fdb520d44834` |
| C `C_score_margin_1m` | `terminal_score_margin` | 1,000,000 | 490 | 3 / 2 | `27CF29E8891D28849B37F65D89836CC9464ADAE04E5D48E3BC5DD0B8FC60D670` | `d58344d61509ce96b85d31a94a40fdb520d44834` |

All candidates passed the following integrity checks:

- checkpoint global step matches the registry;
- reward type matches the registry;
- `action_schema_version=3`, `observation_schema_version=2`;
- ruleset is `basic-4p-v1` and the expected seven roles are present;
- checkpoint SHA-256 is recorded above;
- no training call was made by the Stage C.5 evaluator.

The checkpoint metadata reports `checkpoint_worktree_dirty=true` for all three files. This is disclosed rather than normalized. The current task preserved the untracked prompt files and did not include them in any commit.

The formal cross-play rows were generated with evaluator commit `08d85a7`. Subsequent commits `5c42394` and `ead9c6c` only add or repair summary serialization from those recorded rows; they did not change game transitions or outcomes. The deterministic recovery artifacts were rerun at the final evaluator commit `ead9c6c7927a9984c06a6d1e03ea520d8e6d7828`, with identical checkpoint hashes.

## 2. Seed protocol and evaluation design

The seed manifest is recorded in `configs/ppo_stage_c5_seed_sets.json` and the generated artifacts under `runs/ppo_baseline/stage_c5_crossplay/`.

| Set | Purpose | Seeds | Games |
|---|---|---|---:|
| SET_A | StrategicHeuristicBot calibration | 2,000–2,249 (250 seeds × 4 seat rotations) | 1,000 |
| SET_B | Full cross-play with RandomBot | 3,000–3,099 (100 seeds × 24 permutations) | 2,400 |
| SET_C | Full cross-play with StrategicHeuristicBot | 4,000–4,099 (100 seeds × 24 permutations) | 2,400 |
| SET_D | Determinism and process recovery | 5,000–5,003 | 96 per ecosystem per repeat |

The sets are disjoint from the Stage C formal seeds `0–62`, the prior Strategic holdout seeds `1000–1062`, and from one another. SET_B and SET_C each contain all 24 assignments of four agents to four seats. Each agent therefore has 600 observations in each cross-play ecosystem, with six assignments per seat.

All confidence intervals below are 95% seed-clustered percentile bootstrap intervals using 2,000 replicates and bootstrap seed `20260826`. Exact final-score ties are retained in the ranking and pairwise comparisons.

## 3. StrategicHeuristicBot calibration

Calibration used 250 new seeds and four seat rotations: one StrategicHeuristicBot versus three RandomBots in every game.

| Agent | First place | 95% CI | Average rank | 95% CI | Average VP | 95% CI | Score margin | 95% CI |
|---|---:|---|---:|---|---:|---|---:|---|
| StrategicHeuristicBot | 99.90% | [99.70%, 100.00%] | 1.001 | [1.000, 1.003] | 59.558 | [58.677, 60.474] | -0.002 | [-0.006, 0.000] |
| RandomBot | 0.033% | [0.000%, 0.100%] | 2.997 | [2.995, 2.999] | 21.040 | [20.768, 21.295] | -38.520 | [-39.336, -37.703] |

StrategicHeuristicBot won 999 of 1,000 games; its direct pairwise result against the three RandomBots was 1,000 better / 0 ties / 0 worse. Seat results were stable: StrategicHeuristicBot first-place rates were 99.6%, 100.0%, 100.0%, and 100.0% for seats 0–3, respectively. This is a strong stress opponent, not a calibrated human-strength baseline; the extreme gap should not be interpreted as evidence that the PPO candidates are close to human strength.

## 4. SET_B: RandomBot anchor cross-play

Each row represents 2,400 player observations across 2,400 games.

| Agent | First place | 95% CI | Average rank | 95% CI | Average VP | 95% CI | Score margin | 95% CI |
|---|---:|---|---:|---|---:|---|---:|---|
| A | 24.750% | [22.667%, 26.708%] | **2.254** | [2.204, 2.305] | **28.333** | [27.916, 28.752] | **-6.060** | [-6.376, -5.754] |
| B | 8.625% | [7.500%, 9.750%] | 3.034 | [2.998, 3.072] | 24.377 | [23.988, 24.764] | -10.016 | [-10.333, -9.685] |
| C | **28.625%** | [26.167%, 31.000%] | 2.509 | [2.452, 2.565] | 25.794 | [25.185, 26.403] | -8.599 | [-9.029, -8.194] |
| RandomBot | **38.958%** | [37.083%, 40.834%] | **2.169** | [2.125, 2.214] | 27.932 | [27.672, 28.172] | -6.461 | [-6.798, -6.143] |

RandomBot itself was the strongest aggregate agent in this ecosystem. Among PPO candidates, A was the best by average rank, VP, and score margin; C was best by first-place rate. B was clearly weakest.

### Pairwise PPO results, RandomBot anchor

The table reports `left better / tie / right better`, followed by the left-better 95% CI.

| Pair | Counts | Left-better rate | 95% CI |
|---|---|---:|---|
| A vs B | 1,771 / 12 / 617 | 73.792% | [71.667%, 75.792%] |
| A vs C | 1,310 / 23 / 1,067 | 54.583% | [52.042%, 57.125%] |
| B vs C | 942 / 23 / 1,435 | 39.250% | [37.458%, 41.000%] |

Thus the pairwise order is A > C > B. The A-vs-C advantage is modest but its bootstrap interval remains above 50%.

### Per-seat stability, RandomBot anchor

Values are point estimates; the generated summary also contains per-seat bootstrap intervals.

| Agent | Seat | First place | Average rank | Average VP | Score margin |
|---|---:|---:|---:|---:|---:|
| A | 0 | 26.000% | 2.210 | 28.393 | -6.138 |
| A | 1 | 26.833% | 2.225 | 28.725 | -6.227 |
| A | 2 | 22.333% | 2.337 | 27.823 | -6.193 |
| A | 3 | 23.833% | 2.245 | 28.390 | -5.682 |
| B | 0 | 8.667% | 3.080 | 24.212 | -10.060 |
| B | 1 | 8.333% | 3.015 | 24.390 | -9.965 |
| B | 2 | 9.833% | 3.030 | 24.508 | -9.920 |
| B | 3 | 7.667% | 3.012 | 24.397 | -10.120 |
| C | 0 | 28.000% | 2.530 | 25.753 | -8.697 |
| C | 1 | 30.500% | 2.442 | 25.972 | -8.542 |
| C | 2 | 29.333% | 2.498 | 26.350 | -8.370 |
| C | 3 | 26.667% | 2.567 | 25.102 | -8.787 |

The PPO seat spread is moderate and does not reverse the global A/C/B conclusions.

## 5. SET_C: StrategicHeuristicBot anchor cross-play

Each row represents 2,400 player observations across 2,400 games.

| Agent | First place | 95% CI | Average rank | 95% CI | Average VP | 95% CI | Score margin | 95% CI |
|---|---:|---|---:|---|---:|---|---:|---|
| A | **0.375%** | [0.125%, 0.625%] | **2.558** | [2.495, 2.631] | **27.248** | [26.809, 27.705] | **-20.845** | [-21.421, -20.259] |
| B | 0.042% | [0.000%, 0.125%] | **3.125** | [3.047, 3.198] | 23.780 | [23.072, 24.503] | -24.314 | [-25.180, -23.456] |
| C | 0.292% | [0.083%, 0.543%] | 3.287 | [3.204, 3.364] | 20.968 | [20.172, 21.793] | -27.125 | [-28.090, -26.152] |
| StrategicHeuristicBot | **99.292%** | [98.917%, 99.583%] | **1.008** | [1.004, 1.011] | 48.067 | [47.540, 48.607] | -0.026 | [-0.042, -0.013] |

StrategicHeuristicBot won 2,383 of 2,400 games. No PPO candidate is ready to replace it as a hard opponent. A is the clear PPO champion by every aggregate metric. B is second by average rank, VP, margin, and pairwise comparison against C; C has a slightly higher first-place rate because both outcomes are extremely rare.

### Pairwise PPO results, StrategicHeuristicBot anchor

| Pair | Counts | Left-better rate | 95% CI |
|---|---|---:|---|
| A vs B | 1,706 / 14 / 680 | 71.083% | [66.374%, 75.501%] |
| A vs C | 1,724 / 7 / 669 | 71.833% | [67.707%, 75.750%] |
| B vs C | 1,372 / 32 / 996 | 57.167% | [52.665%, 62.043%] |

The pairwise order is A > B > C. The B/C reversal relative to the RandomBot anchor is evidence that reward objectives interact with opponent distribution.

### Per-seat stability, StrategicHeuristicBot anchor

| Agent | Seat | First place | Average rank | Average VP | Score margin |
|---|---:|---:|---:|---:|---:|
| A | 0 | 0.500% | 2.573 | 27.437 | -20.380 |
| A | 1 | 0.333% | 2.573 | 27.028 | -21.332 |
| A | 2 | 0.333% | 2.538 | 27.420 | -21.093 |
| A | 3 | 0.333% | 2.548 | 27.107 | -20.577 |
| B | 0 | 0.167% | 3.157 | 23.372 | -24.587 |
| B | 1 | 0.000% | 3.113 | 23.863 | -23.977 |
| B | 2 | 0.000% | 3.093 | 23.798 | -24.022 |
| B | 3 | 0.000% | 3.137 | 24.085 | -24.670 |
| C | 0 | 0.167% | 3.377 | 19.677 | -28.282 |
| C | 1 | 0.167% | 3.307 | 20.988 | -27.037 |
| C | 2 | 0.500% | 3.215 | 21.495 | -26.683 |
| C | 3 | 0.333% | 3.250 | 21.713 | -26.498 |

Seat rotation does not change the champion decision. A remains ahead of B and C at every seat by average rank in this hard-opponent ecosystem.

## 6. Non-transitivity and environment dependence

| Ecosystem | Significant directed edges | Cycle status |
|---|---|---|
| RandomBot anchor | A > B, A > C, C > B | **NOT FOUND** |
| StrategicHeuristicBot anchor | A > B, A > C, B > C | **NOT FOUND** |

There is no A > B > C > A cycle in either ecosystem. However, B and C reverse order between ecosystems, so a single scalar ranking from one anchor is insufficient for policy-pool selection. A is the only candidate that is consistently first among PPO candidates across both ecosystems.

## 7. Determinism and checkpoint recovery

SET_D used seeds `5000–5003`, all 24 assignments, and two independent repeats for each anchor ecosystem.

| Ecosystem | Games per repeat | Repeat hash 1 | Repeat hash 2 | Same process repeat | Separate-process recovery |
|---|---:|---|---|---|---|
| RandomBot | 96 | `28B20C1DACCF1551DDD3841C4C881E5B907A8BDC915BFEE8EB47A30FCE7648E1` | same | PASS | PASS |
| StrategicHeuristicBot | 96 | `7C5081818222549D5036B1D9FCB5C59B832911873E17A291ECFFEEDC7E4E35EB` | same | PASS | PASS |

The outer separate-process recovery digest was identical in both processes:

`33DDB2FB7D284BDFDE0C05FEA1DDCE2457F47CAE3699593211A5CD192B9E6D88`

Candidate integrity and seed manifests in both recovery directories report evaluator source commit `ead9c6c7927a9984c06a6d1e03ea520d8e6d7828`.

## 8. Final decision and next step

### Champion decision

`A_terminal_rank_500k` is frozen as the primary Stage C champion for the next evaluation phase. It is the best PPO candidate by average rank in both ecosystems, has the strongest VP and score margin in both ecosystems, and wins both A/B and A/C pairwise comparisons with the StrategicHeuristicBot anchor.

### Policy-pool decision

Retain A, B, and C as separate policies in the evaluation pool. C carries useful first-place behavior against RandomBot; B is stronger than C against the StrategicHeuristicBot. This complementary behavior is evidence for curriculum diversity, not evidence that B or C should replace A as the primary champion.

### Training decision

Do not start pure self-play yet. The next recommended stage is an opponent curriculum with explicit evaluation gates:

1. retain RandomBot and StrategicHeuristicBot anchors;
2. add frozen A as a policy-pool opponent;
3. progressively mix A/B/C and historical checkpoints;
4. repeat the same seed-disjoint cross-play protocol before promoting a new champion.

## 9. Validation commands

All required final checks passed:

| Check | Result |
|---|---|
| `python -m pytest -q` | PASS — 122 passed in 47.20s |
| `ruff check src tests scripts validation` | PASS |
| `mypy src validation scripts/train_ppo.py scripts/evaluate_checkpoint.py scripts/evaluate_stage_c.py scripts/evaluate_stage_c_holdout.py scripts/evaluate_stage_c5.py` | PASS — 39 source files |
| `python -m compileall -q src scripts tests validation` | PASS |
| `python scripts/play_random_games.py --games 10 --seed 0` | PASS — 2,570 decisions |
| `python scripts/validate_replays.py` | PASS — schema fields checked |

Formal evaluation outputs are preserved under the ignored run directory:

- `runs/ppo_baseline/stage_c5_crossplay/candidate_integrity.json`
- `runs/ppo_baseline/stage_c5_crossplay/seed_manifest.json`
- `runs/ppo_baseline/stage_c5_crossplay/strategic_calibration/`
- `runs/ppo_baseline/stage_c5_crossplay/crossplay_random/`
- `runs/ppo_baseline/stage_c5_crossplay/crossplay_strategic/`
- `runs/ppo_baseline/stage_c5_crossplay/recovery_process_a/`
- `runs/ppo_baseline/stage_c5_crossplay/recovery_process_b/`

## 10. Git and archive status

- Current branch: `validation/ppo-stage-c5-crossplay`
- Main branch: not modified
- Commits created for this task before this report:
  - `7d9ae30 feat: add Stage C.5 cross-play evaluation infrastructure`
  - `08d85a7 fix: correct cross-play observation counts`
  - `5c42394 feat: record cross-play non-transitivity analysis`
  - `ead9c6c fix: serialize cross-play edge analysis`
- This report is the next logical documentation commit.
- No model weights, replay buffers, logs, or ignored run artifacts were staged.
- No tag was created or modified.
- Prompt archive used: `prompts/09_PPO_STAGE_C5_CROSSPLAY_CHAMPION_VALIDATION_PROMPT.md`
- Report archive: `reports/11_PPO_STAGE_C5_CROSSPLAY_CHAMPION_VALIDATION_REPORT.md`

The three untracked prompt files visible in the worktree are pre-existing user archive files and were intentionally left untouched.
