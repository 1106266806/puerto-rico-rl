# PPO Stage C Baseline Strengthening Report

## Verdict

**PPO PIPELINE:** PASS

**1M TRAINING:** PASS for `terminal_rank`, `winner_only`, and
`terminal_score_margin` reward variants.

**FIXED EVALUATION:** PASS. Every formal result uses 63 fixed seeds, all four
PPO seat assignments, deterministic masked argmax policy selection, and 252
games per checkpoint/opponent.

**BASELINE STRENGTH:** PASS against the fixed RandomBot protocol. The main
`terminal_rank` run reaches the requested 40%+ first-place gate at 1M steps,
but its best fixed-opponent point is 500k rather than 1M. The `winner_only`
ablation is the strongest final 1M candidate in this experiment.

This is evidence for a reliable fixed-opponent baseline, not evidence that
self-play or league training is ready. The current HeuristicBot is the
repository's deliberately modest first-legal-action policy, not a human-level
opponent.

## Branch and provenance

- Branch: `feature/ppo-stage-c`
- Implementation commit: `d58344d feat: add Stage C PPO evaluation protocol`
- Ruleset: `basic-4p-v1`
- Action schema: `3`
- Observation schema: `2`
- Training seed: `17`
- Python: `3.14.2`
- PyTorch: `2.9.1+cpu`
- Device: CPU, Torch threads: `1`
- Network: shared `128-128` MLP Actor-Critic
- Training opponents: `3 RandomBot` in all three runs
- Total training performed: `3 × 1,000,000` environment steps

The checkpoint metadata records commit `d58344d61509ce96b85d31a94a40fdb520d44834`.
`git_worktree_dirty=true` is expected because the user-provided Stage C Prompt
was intentionally left untracked and was not included in the implementation
commit.

## Training runs and checkpoints

| Reward | Run directory | Updates | Mean env steps/s | Final value loss | Final entropy |
|---|---|---:|---:|---:|---:|
| `terminal_rank` | `runs/ppo_baseline/stage_c_20260826_terminal_rank` | 490 | 144.69 | 0.00305 | 0.3332 |
| `winner_only` | `runs/ppo_baseline/stage_c_20260826_winner_only` | 490 | 144.85 | 0.00123 | 0.4009 |
| `terminal_score_margin` | `runs/ppo_baseline/stage_c_20260826_score_margin` | 490 | 141.64 | 0.01566 | 0.3578 |

Each run contains exact milestone checkpoints:

```text
checkpoints/step_000100000.pt
checkpoints/step_000500000.pt
checkpoints/step_001000000.pt
```

All nine checkpoints were loaded through the strict schema/config-bound
`load_checkpoint()` path and reported the expected global step, update count,
and reward type. Training metrics contained 490 rows per run and no NaN or
Inf numeric values.

## Formal PPO evaluation

The main `terminal_rank` run was evaluated at all three milestones. Each row
below is 252 games: 63 seeds × 4 PPO seats.

### PPO versus RandomBot

| Checkpoint | First place | Joint first | Average rank | Average VP | Average score margin |
|---:|---:|---:|---:|---:|---:|
| 100k | 11.11% | 11.11% | 2.996 | 21.917 | -10.813 |
| 500k | **68.25%** | **68.25%** | **1.460** | **34.171** | **-1.901** |
| 1M | 44.05% | 44.05% | 1.992 | 25.226 | -3.762 |

The 1M result clears the Stage B report's suggested 40% first-place gate, but
the non-monotonic 500k → 1M movement means checkpoint selection and a fresh
holdout should be treated as part of the next validation step.

Final 1M first-place rates by PPO seat versus RandomBot were:

| PPO seat | Games | First place | Average rank | Average VP |
|---:|---:|---:|---:|---:|
| 0 | 63 | 38.10% | 2.079 | 24.746 |
| 1 | 63 | 46.03% | 1.921 | 26.524 |
| 2 | 63 | 49.21% | 1.905 | 24.603 |
| 3 | 63 | 42.86% | 2.063 | 25.032 |

### PPO versus HeuristicBot

| Checkpoint | First place | Joint first | Average rank | Average VP | Average score margin |
|---:|---:|---:|---:|---:|---:|
| 100k | 0.00% | 0.00% | 4.000 | 2.000 | -5.000 |
| 500k | **100.00%** | **100.00%** | **1.000** | 10.980 | 0.000 |
| 1M | **100.00%** | **100.00%** | **1.000** | 14.036 | 0.000 |

At 1M the result was 100% first place for each PPO seat, with 63 games per
seat. This confirms a strong improvement over the repository HeuristicBot,
while the caveat above means it should not be interpreted as a human-level
strength claim.

Formal artifacts are in:

```text
runs/ppo_baseline/stage_c_20260826_terminal_rank/evaluation/
  formal_step_100000_random.json
  formal_step_100000_heuristic.json
  formal_step_500000_random.json
  formal_step_500000_heuristic.json
  formal_step_1000000_random.json
  formal_step_1000000_heuristic.json
```

## Reward ablation

The three runs kept network, optimizer, seed, training opponent distribution,
step budget, and evaluation protocol fixed. Only `reward_type` changed.
The built-in 252-game RandomBot evaluations at 500k and 1M were:

| Reward | Checkpoint | First place | Average rank | Average VP | Average score margin |
|---|---:|---:|---:|---:|---:|
| `terminal_rank` | 500k | 68.25% | 1.460 | 34.171 | -1.901 |
| `terminal_rank` | 1M | 44.05% | 1.992 | 25.226 | -3.762 |
| `winner_only` | 500k | 53.17% | 1.667 | 28.881 | -2.960 |
| `winner_only` | 1M | **62.30%** | **1.611** | 32.528 | **-2.671** |
| `terminal_score_margin` | 500k | 58.33% | 1.714 | 39.337 | -4.397 |
| `terminal_score_margin` | 1M | 60.71% | 1.726 | 40.607 | -4.786 |

Interpretation:

- `terminal_rank` learned quickly and produced the strongest 500k result, but
  the 1M endpoint regressed under this fixed seed/protocol.
- `winner_only` produced the best final first-place rate, average rank, and
  score margin among the three 1M endpoints.
- `terminal_score_margin` produced the highest VP totals, but not the best
  rank or score-margin outcomes; raw VP should not be used as the sole model
  selection metric.

The recommended candidate for the next fixed-holdout check is therefore
`runs/ppo_baseline/stage_c_20260826_winner_only/checkpoints/step_001000000.pt`.
The best single first-place checkpoint in the main run is still its 500k
`terminal_rank` checkpoint.

## Reproducibility and health checks

- The main 1M internal RandomBot evaluation and the independently launched
  formal 1M RandomBot evaluation have identical SHA-256:
  `9AD5D54D8E79C22D919662925EAF9D6154AD6177B3116BADABB91548FBBFC6E7`.
- Repeating the 1M checkpoint evaluation on fixed seeds `[0, 1]` produced
  identical JSON SHA-256:
  `A2669A33FFFF7CEBF6A0FB8F9F19EB8D0C0EF49C68685C8254228658BA50D173`.
- All three training runs completed 490 updates and reached exactly
  `1,000,000` environment steps.
- No NaN/Inf values were found in any `metrics.csv`.
- Strict action masks remained in use; training would fail loudly on empty
  masks or non-finite PPO losses.
- The 256-step PPO smoke run completed and its checkpoint was evaluated versus
  HeuristicBot.

## Validation commands

```text
python -m pytest -q
ruff check src tests scripts validation
mypy src validation scripts/train_ppo.py scripts/evaluate_checkpoint.py scripts/evaluate_stage_c.py
python -m compileall -q src scripts tests validation
```

Results:

```text
114 passed
Ruff: PASS
mypy: PASS (35 source files)
compileall: PASS
```

Additional validation included strict loading of all nine milestone
checkpoints, the formal six-evaluation matrix above, deterministic repeat
hashing, and `python scripts/evaluate_stage_c.py --help`.

## Recommendation

Do not begin self-play, MAPPO, or league training in this task. First run a
new fixed-seed holdout using the recommended `winner_only` 1M checkpoint and
the main 500k `terminal_rank` checkpoint, keep seat rotation, and compare
against a stronger hand-authored opponent than the current first-legal-action
HeuristicBot. If the winner-only endpoint remains stronger on that holdout,
freeze it as the Stage C baseline and only then prepare the self-play interface.

## Archive check

- Prompt used and retained at: `prompts/07_PPO_STAGE_C_BASELINE_STRENGTHENING_PROMPT.md`
- New report archived at: `reports/09_PPO_STAGE_C_BASELINE_STRENGTHENING_REPORT.md`
- Existing reports through `reports/08_VALIDATION_REPORT.md` were not renamed or
  overwritten.
- No formal training weights or run artifacts are committed; `runs/` and
  `*.pt` remain covered by `.gitignore`.
- No merge, tag, force push, or `main` modification was performed.
