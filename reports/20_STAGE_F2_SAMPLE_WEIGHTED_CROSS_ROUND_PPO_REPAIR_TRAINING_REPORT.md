# Stage F.2 Sample-Weighted Cross-Round PPO Repair Training Report

Date: 2026-08-30
Prompt: `prompts/17_STAGE_F2_CONTROLLED_PPO_TRAINING_PROMPT.md`
Branch: `training/stage-f2-sample-weighted-cross-round-ppo`

## Executive result

Stage F.2 completed the authorized controlled PPO run and all required formal
evaluation steps. The candidate was **not promoted**. The formal decision is:

```text
DO NOT PROMOTE
Official Champion = D0
```

The failure is substantive rather than an infrastructure failure: G8 failed
because the candidate did not improve the mixed Strategic protocols F7/F8,
and G9 failed because only one of four Expert-style protocols showed practical
improvement. D0 remains the official champion.

No rule-engine code under `src/puerto_rico/core/` was modified.

## Contracts and preflight

The run used the exact authorized D0 checkpoint:

```text
Path:
runs/ppo_baseline/stage_d_curriculum/phase3/resume_after_pause_1150000_to_1300000/checkpoints/step_001300000.pt

Global step: 1,300,000
SHA-256: DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90
```

The fixed contracts were validated before training:

- reward: `terminal_rank`
- policy: 128-128 ReLU
- ruleset: `basic-4p-v1`
- action schema: 3
- observation schema: 2
- frozen expert registry: `expert_pool_v4`
- expert registry SHA-256: `86561195CE2930C106A65F5AD80D4FB108CF0D700E8C5A98C39F6B25CE437118`
- historical pool: D0, A, B, C only; no new learner snapshots

Pre-PPO checks passed:

- 50,000-equivalent-step scheduler dry-run: PASS; no PPO update
- bounded smoke: PASS; finite losses, entropy and gradients
- smoke resume: PASS, 1,304,096 → 1,308,192 global env steps
- frozen opponent and hash verification: PASS
- pairwise seed-namespace disjointness: PASS

## Stage F.2 training

```text
Long PPO training: YES
Starting global step: 1,300,000
Additional steps: 200,000
Final global step: 1,500,000
Final PPO update count: 743
Duplicate training: NO
Early stop: NO
Health counters: nan=0, inf=0, illegal_actions=0, empty_mask_failures=0
```

The long run reached all fixed milestones at 1.325M, 1.350M, 1.375M,
1.400M, 1.450M and 1.500M. No wrapper or terminal disconnect was observed;
the long-training process exited normally and released all workers. The one
initial diagnostic-refresh exception was a local report-field bug, fixed and
verified before the final representative reports; it did not affect training
or the formal 6,144-game holdout.

## Actual sample-weighted curriculum

| Bucket | Target | Floor | Actual |
|---|---:|---:|---:|
| HISTORICAL | 25.0% | 20.0% | 24.7780% |
| STRATEGIC_HEAVY | 30.0% | 25.0% | 30.0450% |
| HUMAN_EXPERT_STYLES | 25.0% | 20.0% | 25.1195% |
| MIXED_ANCHORS | 20.0% | 15.0% | 20.0575% |

All sample floors: **PASS**. The shares sum to 100%; every target deviation
was below the configured 0.03 maximum.

## Milestones

| Milestone | Layer 1 | Strength layer | Notes |
|---|---|---|---|
| 1.325M | FAIL | FAIL | RRR, SSS and sample-floor checks were still below threshold |
| 1.350M | FAIL | FAIL | RRR/SSS and Expert non-collapse checks not yet stable |
| 1.375M | PASS | FAIL | Expert non-collapse and mixed Strategic checks failed |
| 1.400M | PASS | FAIL | Mixed Strategic check failed |
| 1.450M | FAIL | FAIL | RRR, Expert and mixed Strategic checks failed |
| 1.500M | PASS | FAIL | Mixed Strategic check failed |

Layer-1 candidate selection considered only hard-filter passes. Among the
three eligible milestones, 1.500M had the highest predeclared Layer-2
strength score (14.9375); the latest step received no special bonus. It was
materialized as `StageF2_best.pt` for the required formal holdout.

## Checkpoint selection

```text
StageF2_best:
  path: runs/ppo_baseline/stage_f2_sample_weighted_cross_round/checkpoints/StageF2_best.pt
  step: 1,500,000
  SHA-256: 41A75BD94D5DDCEB59F6C2E88775F1F293DB052F2B4C40BA98520A407D240872

Latest checkpoint:
  path: runs/ppo_baseline/stage_f2_sample_weighted_cross_round/checkpoints/latest.pt
  step: 1,500,000
  SHA-256: 431949C9DFFF771B2FC762DE49CA9F6122CF5742FD1F98566C128562A7462B89

StageF2_best == latest: NO
```

The selected source was the fixed 1.500M milestone checkpoint. The two files
have the same global step but different safe-checkpoint metadata/state
serialization, so they were not treated as byte-identical.

## Formal F1–F12 holdout

The candidate and fresh D0 used the same seeds, seat permutations and frozen
opponent registry. Each formal protocol used 500 seed-clustered bootstrap
replicates for outcome confidence intervals.

Positive `Δrank improvement`, `Δfirst`, and `Δmargin` values favor the
candidate. F2/F3 are reported for completeness and are not independent hard
gate items.

| Protocol | Games | Δrank | Δfirst | Δmargin | Assessment |
|---|---:|---:|---:|---:|---|
| F1 RRR | 64 | +0.0469 | +0.0156 | -0.0469 | PASS: retention |
| F2 SRR | 192 | -0.0781 | -0.0573 | -1.5052 | mixed evidence; no standalone gate |
| F3 SSR | 192 | +0.0052 | +0.0260 | +1.0990 | mixed evidence; no standalone gate |
| F4 SSS | 64 | -0.0469 | -0.0156 | +0.2031 | PASS: retention/conversion |
| F5 D0³ | 64 | +1.3750 | +0.6875 | +1.7344 | PASS: 3/3 practical metrics |
| F6 ABC | 384 | +0.0234 | +0.0234 | +0.1641 | PASS: retention |
| F7 S+D0+A | 384 | -0.1953 | -0.0260 | +0.1406 | FAIL: no practical improvement |
| F8 S+S+D0 | 192 | -0.0365 | +0.0208 | +0.3125 | FAIL: no practical improvement |
| F9 Expert triple | 384 | +0.3776 | +0.1380 | +2.7786 | PASS: practical improvement |
| F10 S+SLD+QB | 384 | -0.1927 | -0.0208 | -2.3750 | FAIL: Expert improvement |
| F11 S+QB+HHE | 384 | -0.3880 | -0.1328 | -4.7578 | FAIL: Expert improvement |
| F12 S+SLD+HHE | 384 | -0.3229 | -0.0625 | -2.7292 | FAIL: Expert improvement |

Formal total: **6,144 games** = 3,072 candidate + 3,072 fresh D0.

## Formal G1–G10 gate

| Gate | Result | Evidence |
|---|---|---|
| G1 required F1–F12 protocols | PASS | all 12 protocols present |
| G2 health | PASS | all four health counters are zero |
| G3 determinism | PASS | independent continuation and replay checks passed |
| G4 recovery | PASS | dual-process checkpoint continuation matched |
| G5 seat stability | PASS | seat-rank range stayed within threshold |
| G6 RRR + ABC retention | PASS | F1 and F6 retention checks passed |
| G7 SSS retention + conversion | PASS | F4 and conversion/role/capacity/pace checks passed |
| G8 D0³ + mixed Strategic | **FAIL** | D0³ passed, but neither F7 nor F8 supplied practical improvement |
| G9 Expert-style strength | **FAIL** | 1/4 Expert protocols supplied practical improvement; minimum is 2 |
| G10 sample-weighted compliance | PASS | actual shares passed all floors and deviations |

Formal gate result: **DO NOT PROMOTE**.

## P01–P07 diagnostics

The statuses below are deliberately restricted to the Prompt 17 allowed set.
They are diagnostic evidence, not reward terms, imitation targets, action
masks or hard rules. The representative trace set contains five candidate and
five D0 games, so these findings are directional rather than causal.

| Diagnostic | Status | Representative evidence |
|---|---|---|
| P01 Relative Advantage | MIXED | Candidate mean signal 0.9833 vs D0 0.3947; candidate had 450 positive / 437 negative opportunities, D0 761 / 959. |
| P02 Next-Round Initiative | NOT ESTABLISHED | Candidate selected Trader at next-round positions 3 and 4 only in the representative set; no Craftsman/Captain selections were observed. |
| P03 Governor Reserve | NOT ESTABLISHED | Candidate: 204 opportunities, 9 captured, 195 missed, 4.41% next-round relevant-role conversion; D0: 467, 225, 242, 48.18%. |
| P04 Cross-Round Setup | NOT ESTABLISHED | No market-reset opportunity occurred in the representative traces; setup, induced response, market clear and next-round payoff were all zero/unobserved. |
| P05 Production Handoff Risk | NOT ESTABLISHED | Candidate mean 2.3405 vs D0 2.1713; no positive-opportunity skips were observed and no outcome improvement was established. |
| P06 Production Window Control | MIXED | Candidate: 353 windows, 246 captured, 107 missed, 143 one-cycle leads and 271 opponent activations; D0: 693, 372, 321, 120 and 503. |
| P07 Goods Supply Pressure | NOT ESTABLISHED | Candidate supporting means: production order 0.6268, token denial 0.3598, goods-exit safety 0.9644; no rank improvement was established. |

The report also records event-level selected/skipped counters, role frequency
by next-round seat, Governor-reserve conversion, market-reset response/clear
events, production-window capture, token denial and goods-exit safety. A
positive opportunity is counted as selected when the trace action is not an
optional pass; composite micro-actions remain selections. This operational
definition is stored with the diagnostic JSON.

Representative reports are local-only under:

```text
runs/game_reports/stage_f2/
```

They include D0/candidate comparisons for SSS, D0³, F7, F8 and Expert-triple
cases, plus fixed-prefix divergence and public-information diagnostic traces.
They are Git-ignored and contain no hidden deck order or opponent secret VP in
policy observations.

## Recovery, determinism and replay

- Recovery validator: PASS. Two independent Python processes loaded the fixed
  1.500M checkpoint, ran 4,096 env steps and 8 PPO updates, and matched buffer,
  model, optimizer and canonical Stage F.2 state digests. Each restored eight
  optimizer state entries; continuation ended at global step 1,504,096.
- Cross-process semantic replay: PASS, 20 games × two configurations (random
  and explicit Governor), 40 configurations and 10,618 decisions.
- Representative battle replay: PASS for all 10 JSON reports.
- Fixed-prefix diagnostic traces were generated for D0/candidate SSS, D0³,
  F7, F8 and Expert-triple comparisons.

## Validation

```text
python -m pytest -q
191 passed in 37.61s

python -m pytest -q tests/unit/test_visibility.py tests/integration/test_rl_interface.py
13 passed

python -m ruff check src scripts tests
PASS

python -m mypy [8 targeted Stage F.2 modules/scripts]
PASS

python -m compileall -q src scripts tests
PASS

python scripts/play_random_games.py --games 1000 --seed 0
random games=1000 ... status=PASS

python scripts/validate_cross_process_replay.py --games 20 --seed 0
40 configurations ... status=PASS

representative battle replay validation
10/10 PASS

python scripts/benchmark_env.py --games 1000
games/s=127.22; decisions/s=34299.02; mean decisions/game=269.60;
p50=0.007768s; p95=0.009658s
```

Benchmark RSS was unavailable because `psutil` is not installed; no benchmark
failure was inferred from that missing optional measurement.

## Git handoff

Logical commits created:

1. `c994a9b feat: add Stage F2 sample-weighted PPO training`
2. `8695957 feat: add Stage F2 diagnostics and promotion gates`
3. `3105632 test: validate Stage F2 recovery and evaluation`
4. `docs: record Stage F2 training report` (created after this report is committed)

The Stage F.2 prompt was already archived at
`prompts/17_STAGE_F2_CONTROLLED_PPO_TRAINING_PROMPT.md`; it was not duplicated
or modified. This report is the next independent report number:
`reports/20_STAGE_F2_SAMPLE_WEIGHTED_CROSS_ROUND_PPO_REPAIR_TRAINING_REPORT.md`.

No merge, tag, main-branch modification, history rewrite or force push was
performed. The user-owned untracked historical prompt files `prompts/07`–`17`
remain outside the commits.

## Next readiness and recommendation

The run is technically reproducible and ready for analysis, but it is not
promotion-ready. Keep D0 as official champion. The next experiment should
first investigate the mixed Strategic and Expert-style regressions—especially
the reduced production/trading behavior and the P03 conversion gap—under a
new explicitly authorized prompt and checkpoint lineage. Do not relax G8/G9
or replace the official D0 solely to produce a new champion.
