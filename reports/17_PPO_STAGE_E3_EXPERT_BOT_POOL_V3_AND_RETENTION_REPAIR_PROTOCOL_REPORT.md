# PPO Stage E.3 Expert Bot Pool v3 and Retention-Aware Repair Protocol Report

Date: 2026-08-27
Prompt: `prompts/14_PPO_STAGE_E3_EXPERT_BOT_POOL_V3_AND_RETENTION_REPAIR_PROTOCOL_PROMPT.md`
Protocol: `ppo_stage_e3_retention_aware_repair_protocol` v1

## Executive decision

| Deliverable | Result |
|---|---|
| Human Expert Bot Pool v3 | `READY` |
| `SLD_v2` | `FROZEN` |
| `QB_v2` | `FROZEN` |
| `HHE_v2` | `FROZEN` |
| Retention-Aware PPO Repair Protocol | `READY` |
| Long PPO training in this stage | `NO` |
| Champion promotion | `NO` |
| Expert Bots in formal Track A PPO training | `NO` |
| Official champion | `D0` |

No checkpoint was written or promoted in this stage.  The failed E/E.1
checkpoints remain diagnostic artifacts only.

## Execution continuity and isolation

The work started from the Prompt 13 handoff commit `dbea4fd` on the new
development branch `feature/ppo-stage-e3-expertbots-v3-repair-protocol`.
Existing checkpoints, reports, calibration output, and user-owned untracked
Prompt files were preserved.  No `main` change, merge, tag, reset, history
rewrite, or force push was performed.

The first v3 calibration invocation exceeded the shell wrapper timeout while
its child process continued.  The process was observed to finish and produce
the expected artifacts; no duplicate calibration process was started.  A
separate post-fix recheck was then run in `runs/expert_bot_calibration/v3_recheck/`
without overwriting `runs/expert_bot_calibration/v3/`.

There were no Python processes at final audit time.

## Official checkpoint identity

| ID | Global step | Checkpoint | SHA-256 |
|---|---:|---|---|
| D0 | 1,300,000 | `runs/ppo_baseline/stage_d_curriculum/phase3/resume_after_pause_1150000_to_1300000/checkpoints/step_001300000.pt` | `DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90` |

D0 remains the only official champion and the only permitted starting point
for a later authorized PPO repair run.

## Track A — Human Expert Bot Pool v3

### Generic Strong-Play base

`GenericStrongPlayMixin` and `GenericStrongPlayBot` provide a shared,
rules-visible scoring layer across all supported decision domains.  The
component vector contains:

- Immediate Economic Value
- Expected VP Value
- Future Economic Value
- Strategy Synergy
- Opponent Denial
- Future Flexibility
- Worker Efficiency
- Role Opportunity Cost
- Resource Waste
- Endgame Value
- Game Pace
- Opponent Threat

Money marginal value, direct VP conversion, and public-only opponent threat
signals are exposed in the policy explanation.  Hidden plantation deck order
and opponent secret VP are not used.

### Shared tactics

The following named tactics are implemented and tested:

| ID | Tactic |
|---|---|
| T01 | `TRADE_LOCK` |
| T02 | `CAPTAIN_DENIAL` |
| T03 | `MAYOR_COLONIST_SWING` |
| T04 | `ENDGAME_ACCELERATION` |
| T05 | `ENDGAME_DELAY` |
| T06 | `OPPONENT_THREAT` |

### SLD v2 registry entry

Class: `SingleLuxuryDiversifiedBotV3`; registry label: `SLD_v2`; policy
version: `v3`.

- Primary plan: Corn + one low good + one differentiated luxury, then
  Trader/Market, Factory, Harbor/warehouse, and Captain conversion.
- Plan B: diversify through Factory/shipping when the luxury route is
  blocked; use direct VP conversion when Factory/Harbor is too late.
- Endgame: ship differentiated goods before hoarding a luxury unit.
- Freeze behavior: late Factory/Harbor abort and uncommitted-route Plan B
  checks passed.

### QB v2 registry entry

Class: `QuarryBuildingBotV3`; registry label: `QB_v2`; policy version: `v3`.

- Primary plan: quarry foundation, Construction Hut/borrowed Settler, mixed
  production, Market/Factory, three quarries, then a large building.
- Plan B: abandon quarry timing when its marginal value falls below a live
  production or shipping conversion opportunity.
- Endgame: compare large-building expected VP with the next Captain
  conversion; ship when conversion is better.
- Freeze behavior: cash target, declining late quarry value, Plan B, and
  dynamic large-building value checks passed.

### HHE v2 registry entry

Class: `HaciendaHospiceExpansionBotV3`; registry label: `HHE_v2`; policy
version: `v3`.

- Primary plan: one quarry, Hacienda + Hospice, controlled expansion,
  adaptive production, Market/Factory, and Captain conversion.
- Expansion stop: island nearly full, severe worker shortage, production lag,
  few rounds remaining, or Captain conversion dominating expansion.
- Plan B: stop expansion and switch to Craftsman/Captain conversion.
- Endgame: choose Residence or Fortress from public marginal value, then
  convert goods rather than expanding automatically.
- Freeze behavior: expansion stop, Plan B, game pace response, and dynamic
  Residence/Fortress evaluation checks passed.

### Calibration and freeze

Current-source recheck output:

- `runs/expert_bot_calibration/v3_recheck/`
- 9 required suites, 156 games total, one disjoint Expert Guard seed set
- `trained: false`
- 50 representative behaviors recorded for each of `SLD_v2`, `QB_v2`, and
  `HHE_v2`
- current registry validation hash:
  `967FFD015B874B527555F4AD16EA06D811196A7223FC18D0C7B1712C6958D745`

| Suite | Games | Expert first-place rate | Expert average rank | Expert average VP |
|---|---:|---:|---:|---:|
| `sld_vs_rrr` | 24 | 1.000 | 1.000 | 61.83 |
| `sld_vs_sss` | 4 | 0.500 | 1.500 | 40.75 |
| `qb_vs_rrr` | 24 | 0.958 | 1.042 | 53.79 |
| `qb_vs_sss` | 4 | 0.250 | 2.750 | 38.50 |
| `hhe_vs_rrr` | 24 | 1.000 | 1.000 | 50.25 |
| `hhe_vs_sss` | 4 | 0.250 | 3.000 | 33.00 |

The mixed pairwise outrank matrix contains 72 comparisons per pair:

- `SLD_v2 > QB_v2`: 63/72 (`87.5%`)
- `SLD_v2 > HHE_v2`: 56/72 (`77.8%`)
- `QB_v2 > HHE_v2`: 34/72 (`47.2%`)

These are calibration diagnostics, not a claim of formal PPO superiority.

The freeze validator passed all required checks: exact three-bot registry,
scenario behavior, generic fallback rollout, hidden-information audit,
determinism, five local battle reports, calibration behavior examples, and
seed validation.  Final validator output:

```text
SLD_v2: FROZEN
QB_v2: FROZEN
HHE_v2: FROZEN
Expert Bot Pool v3: READY
```

No fourth Expert Bot was added.  The future Hacienda/Hospice third strategy
requested for a later Prompt was not expanded here.

## Track B — Retention-Aware PPO Repair Protocol

### Prompt 13 diagnosis carried forward

The protocol explicitly carries forward the four observed risk families:

- role-selection shift;
- delayed economic-to-VP conversion;
- shipping, trading, colonist/capacity, and game-pace mismatch;
- protection against selecting `latest` instead of the best validated
  checkpoint.

### Future opponent pool and isolation

The future registry contains `R`, `S`, `D0`, `A`, `B`, `C`, and the three
design-only labels `SLD_v2`, `QB_v2`, `HHE_v2`.  Expert entries are marked
`allowed_in_track_a_training: false`; they are not imported into the current
PPO training path, promotion gate, or checkpoint selection.

### Curriculum buckets and sampling

The validated buckets are:

- `HISTORICAL`: D0+A+B, D0+A+C, D0+B+C, A+B+C, and D0+D0+A/B/C.
- `STRATEGIC_HEAVY`: S+S+S, S+S+D0, and S+S+A/B/C.
- `HUMAN_EXPERT_STYLES` (future-only): all seven required SLD/QB/HHE
  combinations with S or D0.
- `MIXED_ANCHORS`: S+D0+SLD, R+S+SLD, D0+A+SLD, D0+B+QB, and D0+C+HHE.

Seat assignments use deterministic unique permutations and require an
explicit `pool_ready` flag before any expert composition can be expanded.
The dry-run verified balanced seat counts.

### Guards

The protocol exposes and validates the following guard order:

1. SSS non-collapse
2. random/historical retention
3. illegal actions equal to zero
4. NaN/Inf equal to zero
5. determinism
6. recovery
7. role selection
8. conversion
9. colonist/capacity
10. game pace

Conversion metrics include produced, sold, shipped, shipping VP, trading
income, terminal unused goods, and terminal unused money.  Colonist/capacity
metrics include Mayor usage, colonists gained, unused building capacity, and
empty important production slots.  Pace metrics include average rounds and
end-condition distribution.

### Checkpoint selection

`checkpoint_gate_api` and `select_checkpoint_two_layer` implement:

- Layer 1 hard behavior/health filters: SSS retention, random/historical
  retention, illegal=0, NaN/Inf=0, determinism PASS, recovery PASS.
- Layer 2 strength selection: first-place result, rank, margin, mixed-expert
  performance, conversion, and seat stability.

The test fixture proves that a stronger `latest` candidate is rejected when
it fails the hard behavior gate; `latest == best` is not assumed.

### Seed plan

All ranges pass pairwise disjointness and avoid the archived `(0, 50000)`
range:

| Set | Range |
|---|---:|
| `TRAIN_SEEDS` | 70000–70255 |
| `MILESTONE_EVAL_SEEDS` | 71000–71031 |
| `STRATEGIC_GUARD_SEEDS` | 72000–72031 |
| `EXPERT_GUARD_SEEDS` | 73000–73031 |
| `FINAL_HOLDOUT_SEEDS` | 74000–74063 |
| `DETERMINISM_SEEDS` | 75000–75007 |
| `RECOVERY_SEEDS` | 76000–76007 |
| `DRY_RUN_SEEDS` | 77000–77003 |

### Dry-run result

`python scripts/dry_run_stage_e3_protocol.py` passed with:

- `runs/ppo_baseline/stage_e3_repair_protocol/manifest.json`
- `dry_run/result.json`
- `evaluator_validation/result.json`
- `guard_validation/result.json`
- `seed_manifests/manifest.json`
- `training_started: false`
- `checkpoint_written: false`

## Local battle reports and artifact isolation

Five representative reports were generated under
`runs/game_reports/expert_bots_v3/`.  The validator confirmed semantic traces,
legal actions, state hashes, round snapshots, and no hidden fields in policy
explanations.  Calibration, battle reports, replay logs, and all `runs/`
artifacts remain Git ignored and local only.

## Validation executed

| Command | Result |
|---|---|
| `pytest -q` | `166 passed` |
| `ruff check src tests scripts` | PASS |
| targeted `ruff format --check` on all 11 changed files | PASS |
| targeted mypy on 7 changed source/test modules | PASS |
| `python -m compileall -q src scripts tests` | PASS |
| `python scripts/play_random_games.py --games 1000 --seed 0` | PASS; 269,603 decisions |
| `python scripts/validate_cross_process_replay.py --games 20 --seed 78010` | PASS; 40 process configurations, 10,615 decisions |
| `python scripts/validate_replays.py` | PASS (schema smoke; random rollout also replay-checked every game) |
| `python scripts/benchmark_env.py --games 1000` | 90.64 games/s; 24,435.48 decisions/s; p95 0.015371s/game |
| `python scripts/dry_run_stage_e3_protocol.py` | PASS; no training/checkpoint |
| `python scripts/validate_expert_bots_v3.py --calibration runs/expert_bot_calibration/v3_recheck ...` | PASS; all three FROZEN |

The repository-wide `ruff format --check src tests scripts` still reports
29 pre-existing files outside this change set as unformatted.  They were not
modified; the 11 files changed for Stage E.3 are formatted and the complete
ruff lint check passes.

## Git handoff

Branch: `feature/ppo-stage-e3-expertbots-v3-repair-protocol`

Implementation commits before the report commit:

- `c5d431c` — `feat: add Stage E3 expert bot strong-play layer`
- `1368963` — `feat: add Expert Bot pool v3 calibration and freeze checks`
- `eca2612` — `feat: add Stage E3 retention-aware repair protocol`
- `85b5cbd` — `fix: satisfy Stage E3 type checks`
- `5fbb1c1` — `test: cover Stage E3 strategy value dynamics`

The report was committed as `ffcbca4`.  A normal `git push -u origin
feature/ppo-stage-e3-expertbots-v3-repair-protocol` was attempted afterwards,
but the request timed out; a follow-up `git ls-remote` could not connect to
GitHub on port 443.  The remote branch therefore could not be confirmed, and
the local commits remain intact for a later retry.  No force push was used.

Push status at final audit: `NOT CONFIRMED (remote network unavailable)`.

Untracked files are the user-owned Prompt archive files under `prompts/07`–
`prompts/14`; they were intentionally not staged.  No tracked `runs/`, model
weight, replay, calibration, or battle-report artifact was added.

## Archive check

- Prompt used: `prompts/14_PPO_STAGE_E3_EXPERT_BOT_POOL_V3_AND_RETENTION_REPAIR_PROTOCOL_PROMPT.md`
- New report: `reports/17_PPO_STAGE_E3_EXPERT_BOT_POOL_V3_AND_RETENTION_REPAIR_PROTOCOL_REPORT.md`
- Existing Prompt/Report numbering was not changed or overwritten.

## Next readiness

Stage E.3 is ready for the next explicitly authorized training Prompt.  A
future PPO run may start from official D0 and use the validated retention
guards, but should not use the failed E/E.1 checkpoints as its starting point.
Expert Bots may only enter formal PPO opponent sampling after a later Prompt
explicitly authorizes that expansion; this stage keeps them isolated.
