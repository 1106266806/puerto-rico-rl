# Puerto Rico PPO Baseline — Stage B Report

## Verdict

**PPO PIPELINE:** PASS

**LEARNING SIGNAL:** PASS against the fixed RandomBot protocol

**READY FOR NEXT RL STAGE:** YES for a larger fixed-opponent experiment;
**NO** for serious self-play, league, or historical-policy training.

The trained policy improved over the randomly initialized PPO policy under the
same deterministic evaluation protocol. It did not reach the Prompt's
suggested `>40%` first-place gate, so this is a learning check, not a final
baseline candidate.

## Run and environment

- Run: `runs/ppo_baseline/stage_b_20260825_v3`
- Effective training steps: `100,352`
- PPO updates: `49`
- Completed games during rollout: `433`
- Episode cursor at checkpoint: `437`
- Python: `3.14.2`
- PyTorch: `2.9.1+cpu`
- Device: CPU, Torch threads: `1`
- Ruleset: `basic-4p-v1`
- Action schema: `3`
- Observation schema: `2`
- Training seed: `17`

The training process used the persistent-lane implementation in the working
tree. Its checkpoint was written before the final persistence/provenance fixes
were committed, so the checkpoint's recorded Git commit is the previous
`0a5f5a9`; the effective implementation is now committed as `a0471d8` and
`4f12b7d`. Future runs will record `git_worktree_dirty` explicitly.

## PPO configuration

The resolved run configuration is preserved at
`runs/ppo_baseline/stage_b_20260825_v3/config.json`:

- Shared MLP Actor-Critic: `128-128`, ReLU
- Learning rate: `0.0003`
- Gamma: `0.99`
- GAE lambda: `0.95`
- Clip coefficient: `0.2`
- Value coefficient: `0.5`
- Entropy coefficient: `0.01`
- Max gradient norm: `0.5`
- Rollout: `512 steps × 4 lanes = 2,048 samples/update`
- Minibatch: `512`
- Update epochs: `4`
- Reward: `terminal_rank`
- Opponents: `3 RandomBot`
- PPO seat: exact round-robin assignment across games

The final source config now uses a checkpoint interval divisible by the rollout
batch. The Stage-B run's original interval was not divisible by 2,048, so that
run produced the final checkpoint but no intermediate checkpoint; the training
script now schedules intervals by threshold rather than exact modulo equality.

## Training health

- NaN/Inf: `0`
- Illegal sampled actions: `0`
- Empty-mask failures: `0`
- All recorded losses and gradients finite.
- Samples/s: `108.86–124.54`, final `117.43`.
- PPO env steps/s: `119.13–139.05`, final `130.06`.
- Weighted mean terminal rank reward: approximately `0.176` across 433 games.
- Final metrics: policy loss `-0.00203`, value loss `0.00813`, entropy
  `0.46390`, approximate KL `0.000845`, clip fraction `0.00293`.

The final checkpoint files are:

- `checkpoints/step_000100352.pt`
- `checkpoints/latest.pt`

They are ignored by Git and remain local run artifacts.

## Evaluation protocol

The formal comparison used 20 fixed seeds × 4 PPO seats = **80 games** for
each policy. Evaluation was deterministic: argmax over the legal masked
distribution. Exact ties were counted in `joint_first_rate` and not broken by
seat id.

### Untrained PPO

Artifact: `evaluation/untrained_20seeds.json`

| Metric | Result |
|---|---:|
| First-place rate | 0.0000 |
| Joint-first rate | 0.0000 |
| Average rank | 4.000 |
| Average VP | 5.3125 |
| Average score margin | -32.575 |
| Average episode length | 329.15 |

### Trained PPO

Artifact: `evaluation/trained_20seeds.json`

| Metric | Result |
|---|---:|
| First-place rate | 0.3375 |
| Joint-first rate | 0.3375 |
| Average rank | 2.175 |
| Average VP | 29.4625 |
| Average score margin | -5.275 |
| Average episode length | 336.175 |

Seat-conditioned trained first-place rates were:

| PPO seat | Games | First place | Average rank |
|---:|---:|---:|---:|
| 0 | 20 | 0.45 | 1.90 |
| 1 | 20 | 0.25 | 2.50 |
| 2 | 20 | 0.35 | 2.15 |
| 3 | 20 | 0.30 | 2.15 |

The improvement is clear in this fixed sample, but the untrained argmax policy
is a weak reference and the trained result is below the suggested 40% gate.
Run a larger holdout before declaring a robust baseline.

## Reproducibility

- Checkpoint evaluation was repeated on seeds `[0, 1]` with 4-seat rotation.
- Both JSON artifacts had SHA-256:
  `1AFF7AC564CEDD3040BE0A6B1C58F79B9B3151D56981C1C67F33821DBF88C7F6`.
- Checkpoint schema/ruleset binding remained strict. Passing the current config
  after its interval edit was rejected; using the checkpoint's resolved
  `config.json` succeeded. This is expected and confirms no silent fallback.
- Persistent-lane regression test now verifies that unfinished games continue
  across PPO updates and terminal rewards are reachable.

## Important discarded attempts

- `stage_b_20260825`: stopped during an excessively slow multi-threaded
  untrained evaluation; no training result was used.
- `stage_b_20260825_v2`: reached metrics but was stopped after discovering that
  each update recreated lanes, so it had no terminal reward signal. Its metrics
  must not be used.
- `stage_b_20260825_v3`: the only run used for the results in this report.

## Validation

- `python -m pytest -q`: **112 passed**
- `python -m pytest -q tests/training`: **12 passed**
- `ruff check src tests scripts validation`: **PASS**
- `mypy src validation scripts/...`: **PASS**, 35 source files
- `python -m compileall -q src scripts tests validation`: **PASS**
- Stage-B training: **PASS**, 100,352 steps / 49 updates
- 80-game untrained evaluation: **PASS**
- 80-game trained evaluation: **PASS**
- Fixed-checkpoint repeat evaluation: **PASS**, identical SHA-256

## Recommendation

Proceed to a larger fixed-opponent PPO experiment with a fresh clean run and
the corrected configuration. Keep the 4-seat rotation, persistent games,
terminal-only reward, strict action masks, and schema checks unchanged. Do not
start serious self-play, a historical policy pool, or league evaluation until
the result is confirmed on a larger holdout and the `>40%` first-place gate is
examined with a stronger reference policy.

## Archive check

- Prompt used: `prompts/PPO_BASELINE_DEVELOPMENT_PROMPT.md` (reused; no
  duplicate Prompt created).
- New report: `reports/06_PPO_BASELINE_STAGE_B_REPORT.md`.
- No merge to `main`, tag, or force push was performed.
