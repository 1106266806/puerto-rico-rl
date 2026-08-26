# PPO Stage C Strategic Holdout Report

## Verdict

**HOLDOUT PROTOCOL:** PASS.

**DETERMINISTIC EVALUATION:** PASS. Both candidate checkpoints completed the
formal 63-seed, four-seat-rotation matrix: 252 games per candidate, using
masked deterministic argmax for PPO and three deterministic
`StrategicHeuristicBot` opponents in every game.

**RELATIVE CANDIDATE SELECTION:** `winner_only` at 1M steps is stronger than
the `terminal_rank` 500k candidate on this holdout across first-place rate,
average rank, average VP, and average score margin. It is therefore the
selected Stage C candidate baseline for the next experiment.

**ABSOLUTE STRENGTH:** NOT PASSED as a general-strength or human-strength
gate. The strategic holdout opponent defeated both candidates in almost every
game. This result does not justify starting self-play, MAPPO, or league
training yet.

## Scope and input

This task executed the recommendation in:

```text
prompts/08_PPO_STAGE_C_BASELINE_STRENGTHENING_REPORT.md
```

That report requested a fresh fixed-seed holdout comparing:

- `runs/ppo_baseline/stage_c_20260826_winner_only/checkpoints/step_001000000.pt`
- `runs/ppo_baseline/stage_c_20260826_terminal_rank/checkpoints/step_000500000.pt`

The repository previously had only a first-legal-action `HeuristicBot`. This
task added a transparent, resource-aware `StrategicHeuristicBot` for fixed
evaluation. It uses only the rules-visible policy observation and the current
decision context; it does not read hidden plantation deck order, RNG state, or
opponent secret VP.

## Protocol

| Field | Value |
|---|---|
| Protocol | `ppo_stage_c_fixed_strategic_holdout_v1` |
| Ruleset | `basic-4p-v1` |
| Action schema | `3` |
| Observation schema | `2` |
| Opponent | `StrategicHeuristicBot` × 3 seats |
| Seeds | `1000..1062` inclusive |
| Seeds | `63` |
| Games per candidate | `252` |
| PPO seat rotation | seats `0, 1, 2, 3` |
| PPO selection | deterministic masked argmax |
| Holdout command | `python scripts/evaluate_stage_c_holdout.py ... --seed-start 1000 --num-seeds 63` |

The holdout output is retained in the ignored run directory:

```text
runs/ppo_baseline/stage_c_holdout/evaluation/strategic_holdout_1000_1062.json
```

SHA-256:

```text
27FC683AD7671B4AFE56EE964C8877E6F5587972232348B07A05DF8C6AF35467
```

## Aggregate results

| Candidate | Reward | Games | First place | Joint first | Average rank | Average VP | Average score margin |
|---|---|---:|---:|---:|---:|---:|---:|
| `winner_only_1m` | `winner_only` | 252 | **0.79%** | **0.79%** | **3.774** | **26.099** | **-18.163** |
| `terminal_rank_500k` | `terminal_rank` | 252 | 0.00% | 0.00% | 3.873 | 25.933 | -21.516 |

`winner_only_1m` placed first in 2 of 252 games. `terminal_rank_500k` placed
first in 0 of 252 games. There were no observed joint ties for either
candidate beyond the corresponding first-place events.

## PPO seat rotation

### `winner_only_1m`

| PPO seat | Games | First place | Average rank | Average VP | Average score margin |
|---:|---:|---:|---:|---:|---:|
| 0 | 63 | 1.59% | 3.698 | 26.778 | -16.746 |
| 1 | 63 | 1.59% | 3.746 | 26.286 | -17.937 |
| 2 | 63 | 0.00% | 3.889 | 25.286 | -19.698 |
| 3 | 63 | 0.00% | 3.762 | 26.048 | -18.270 |

### `terminal_rank_500k`

| PPO seat | Games | First place | Average rank | Average VP | Average score margin |
|---:|---:|---:|---:|---:|---:|
| 0 | 63 | 0.00% | 3.905 | 25.603 | -22.206 |
| 1 | 63 | 0.00% | 3.857 | 26.587 | -21.508 |
| 2 | 63 | 0.00% | 3.952 | 25.397 | -20.889 |
| 3 | 63 | 0.00% | 3.778 | 26.143 | -21.460 |

Seat rotation did not reveal a material single-seat failure for the selected
candidate, although every seat remained far below the strategic opponent.

## Interpretation

- The `winner_only` 1M endpoint is the better of the two fixed candidates on
  the new holdout, not merely on the previous RandomBot evaluation.
- The result is a relative checkpoint-selection signal. It is not evidence
  that the PPO policy is strong against human players or ready for self-play.
- The opponent is intentionally hand-authored and transparent. Its purpose is
  to expose weaknesses hidden by RandomBot and the repository's deliberately
  modest first-legal-action HeuristicBot; it is not presented as a calibrated
  human-strength benchmark.
- Keep `winner_only_1m` as the selected Stage C candidate for the next
  evaluation/engineering step. Do not add a formal release tag or merge to
  `main` based on this report.

## Implementation changes

Commit `93d24d7 feat: add strategic PPO holdout opponent` contains:

- `StrategicHeuristicBot`, including role, plantation, building, production,
  trading, shipping, Mayor allocation, and Captain storage priorities;
- public read-only aliases for the versioned composite action-domain bounds;
- `strategic` support in PPO evaluation APIs and checkpoint/stage evaluators;
- `scripts/evaluate_stage_c_holdout.py` for this exact two-candidate protocol;
- deterministic opponent tests and documentation updates.

Training remains unchanged: all Stage C training runs used three RandomBots.
No self-play, MAPPO, league training, or model-weight commit was performed.

## Validation

All commands below passed after the implementation change:

```text
python -m pytest -q
117 passed in 46.21s

ruff check src tests scripts validation
PASS

mypy src validation scripts/train_ppo.py scripts/evaluate_checkpoint.py scripts/evaluate_stage_c.py scripts/evaluate_stage_c_holdout.py
PASS (37 source files)

python -m compileall -q src scripts tests validation
PASS

python scripts/play_random_games.py --games 10 --seed 0
PASS: random games=10 decisions=2570

python scripts/validate_replays.py
PASS: replay schema fields
```

The 2-seed end-to-end probe also passed before the formal run, and the
strategic-opponent evaluation test verifies deterministic repeated rows.

## Git and archive status at report creation

- Branch: `feature/ppo-stage-c`
- Implementation commit: `93d24d7 feat: add strategic PPO holdout opponent`
- Report: this file, `reports/10_PPO_STAGE_C_STRATEGIC_HOLDOUT_REPORT.md`
- Input retained at: `prompts/08_PPO_STAGE_C_BASELINE_STRENGTHENING_REPORT.md`
- Existing prompt `prompts/07_PPO_STAGE_C_BASELINE_STRENGTHENING_PROMPT.md` was
  not modified or duplicated.
- Run directories and checkpoint weights remain ignored by Git.
- No `main` modification, merge, tag, force push, or history rewrite was
  performed.
