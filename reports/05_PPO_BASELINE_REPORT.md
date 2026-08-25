# Puerto Rico PPO Baseline Report

## Verdict

**PPO PIPELINE:** PASS

**LEARNING SIGNAL:** NOT ESTABLISHED

**READY FOR NEXT RL STAGE:** NO — continue with a longer fixed-opponent learning
check before any self-play decision.

This time-boxed run completed the Stage-A infrastructure and smoke check. It
does not claim that PPO has learned a stronger strategy.

## Environment

- Branch: `fix/acceptance-p0`
- Implementation commit: `4302c86 feat: add shared PPO baseline pipeline`
- Ruleset: `basic-4p-v1`
- Action schema: `3`
- Observation schema: `2`
- Python: `3.14.2`
- PyTorch: `2.9.1`
- Device: CPU
- CUDA available: false
- Remote: `origin/fix/acceptance-p0` (not pushed during this time-box)

The worktree contained pre-existing archive changes before this task. They were
not staged or overwritten.

## Implemented infrastructure

- Shared MLP Actor-Critic with a fixed observation-v2 encoder.
- Masked categorical sampling, log-probability, entropy, and hard failure on
  all-false masks.
- Terminal-aware GAE with `gamma` and `gae_lambda`.
- Fixed vector rollout buffer retaining the exact sampling masks, actions,
  values, rewards, done flags, episode ids, and rotating PPO seats.
- Clipped PPO objective, value loss, entropy bonus, gradient clipping,
  minibatch updates, and multiple epochs.
- Checkpoint/resume with model/optimizer state, counters, config, seed, Git
  commit, ruleset, and action/observation schema validation.
- Headless `1 PPO + 3 RandomBot` rollout orchestration; no Web, FastAPI, HTTP,
  or browser dependency.
- Fixed-seed evaluation with four PPO-seat rotations and joint-tie metrics.
- RL throughput benchmark separate from the core decision benchmark.
- Smoke config at `configs/ppo_smoke.json`; training outputs are ignored under
  `runs/` and checkpoint files are not committed.

## PPO Config

The smoke run used `configs/ppo_smoke.json`:

- Network: shared MLP, `64-64`, ReLU
- Learning rate: `0.0003`
- Gamma: `0.99`
- GAE lambda: `0.95`
- Clip: `0.2`
- Entropy coefficient: `0.01`
- Rollout: 32 steps × 4 vector lanes
- Minibatch: 64
- Update epochs: 2
- Reward: `terminal_rank`
- Seed: `7`
- Total PPO-controlled steps: `256`

## Throughput

- Core benchmark reference from Round 3: `24,392.68 decisions/s`.
- RL benchmark: `651.93 env steps/s` over 2 games, `1,086.50` RL steps/game.
- Observation encoding time: `0.132546 s` over the benchmark run.
- Mask generation time: `0.027471 s` over the benchmark run.
- PPO rollout/update samples/s: `145.87` on update 1 and `158.96` on update 2.

The RL benchmark measures the observation-driven adapter path, not the raw
core path; the two rates must not be mixed.

## Training

- PPO-controlled env steps: `256`
- PPO updates: `2`
- Completed episodes during the short rollout: `0`
- NaN/Inf: `0`
- Illegal sampled actions: `0` (all actions came from the stored legal mask)
- Mask errors: `0`
- Checkpoints: `step_000000256.pt` and `latest.pt`
- Run directory: `runs/ppo_baseline/smoke_20260825`

Losses and metrics were finite. The short rollout did not reach enough
terminal episodes to provide a meaningful learning curve.

## Evaluation Protocol

- Opponents: 3 `RandomBot`
- Seeds: `[0, 1]`
- Games: 8 (`2 seeds × 4 PPO seats`)
- Seat rotation: exact 0, 1, 2, 3 rotation for every seed
- Policy: deterministic evaluation (`argmax` within the legal mask)
- Joint ties: counted in `joint_first_rate`, never broken by seat id

### Untrained policy

| Metric | Result |
|---|---:|
| First-place rate | 0.375 |
| Joint-first rate | 0.375 |
| Average rank | 2.000 |
| Average VP | 24.750 |
| Average score margin | -3.625 |

### After 256 PPO-controlled steps

| Metric | Result |
|---|---:|
| First-place rate | 0.375 |
| Joint-first rate | 0.375 |
| Average rank | 2.000 |
| Average VP | 29.125 |
| Average score margin | -4.750 |

The fixed smoke sample does not show a stable improvement. It is a pipeline
gate only, not a learning-success gate.

## Reproducibility

- Checkpoint resume: PASS; counters restored as `256` env steps and `2`
  updates.
- Fixed checkpoint evaluation rerun: PASS; two seed-2 evaluation artifacts had
  identical SHA-256:
  `FDEE0D0F5087A6AD0AF0CBB843063BF4076037BAECAC441DFEB67BB552F140FA`.
- Schema mismatch rejection: PASS in checkpoint tests.
- Core random rollout: PASS, 100 games / 26,215 decisions.
- Cross-process replay: PASS, 5 seeds × random/explicit Governor / 2,834
  decisions.

## Tests

- `python -m pytest -q`: **111 passed**
- `python -m pytest -q tests/training`: **11 passed**
- `ruff check ...`: **PASS**
- `mypy src scripts/...`: **PASS**, 32 source files
- `python -m compileall -q src scripts tests`: **PASS**
- `python scripts/train_ppo.py --config configs/ppo_smoke.json ...`: **PASS**
- `python scripts/evaluate_checkpoint.py ...`: **PASS**
- `python scripts/benchmark_rl_env.py --games 2`: **PASS**
- `python scripts/play_random_games.py --games 100 --seed 0`: **PASS**
- `python scripts/validate_cross_process_replay.py --games 5 --seed 0`: **PASS**

## Findings and next work

1. Run Stage B with at least `100k` PPO-controlled steps and a materially
   larger fixed evaluation set, such as `100 seeds × 4 seats`, before judging
   learning.
2. Record actual mean episode length in every training row; the collector now
   exposes it, and the next long run should exercise terminal episodes.
3. Compare `terminal_rank` with `terminal_score_margin` under the same seed
   protocol if the learning curve remains flat.
4. Keep the PPO seat rotation and RandomBot opponent contract unchanged while
   debugging. Do not simplify Captain/Mayor, expose hidden information, or
   start self-play to improve a curve.

## Next-session read-first checklist

Read these in order before continuing:

1. `reports/05_PPO_BASELINE_REPORT.md` (this progress/baseline report).
2. `prompts/PPO_BASELINE_DEVELOPMENT_PROMPT.md` (the executed Prompt; already
   stored under `prompts/`, so no duplicate was created).
3. `src/puerto_rico/rl/ppo.py` and `src/puerto_rico/rl/ppo_runner.py`.
4. `scripts/train_ppo.py`, `scripts/evaluate_checkpoint.py`, and
   `configs/ppo_smoke.json`.
5. `runs/ppo_baseline/smoke_20260825/config.json`, `metrics.csv`, and the two
   evaluation JSON files; checkpoints are local ignored artifacts.
6. `reports/04_ACCEPTANCE_REPORT_ROUND3.md` and `docs/rl-interface.md` for the
   unchanged environment and information-boundary contract.

Suggested continuation command:

```powershell
$env:PYTHONPATH = "src"
python scripts/train_ppo.py --config configs/ppo_smoke.json --run-dir runs/ppo_baseline/stage_b
```

Before Stage B, copy the smoke config to a new config with a larger rollout,
total step budget, and fixed evaluation seed set; do not overwrite the smoke
artifact.

## Archive check

- Prompt used: `prompts/PPO_BASELINE_DEVELOPMENT_PROMPT.md` (reused in place;
  no duplicate copy).
- Report: `reports/05_PPO_BASELINE_REPORT.md`.
- No merge to `main`, tag, or force push was performed.
