# Stage F.7 Controlled V2 vs V3 PPO Ablation Report

## Executive Decision

The F7 preflight passed, but PPO training was not started. The Prompt 22
duplicate-process hard gate found an already-running, unclassified Python
process (`PID 34072`, `"C:\Python\Python314\python.exe" -`, started
2026-08-31 10:48:35). It was not terminated because its ownership and purpose
could not be established safely.

Therefore the V2/V3 PPO comparison, milestone tables, M1-M13 evaluation,
formal H1-H13 holdout, and promotion decision are not established. D0 remains
the official champion. No training checkpoint was created.

## Experimental Isolation Audit

F7 is isolated as a one-variable representation ablation:

- V2 control: formal Observation v2, 447 inputs.
- V3 candidate: formal v2 prefix plus R2/R3/R4, 464 inputs.
- Reward: `terminal_rank` for both arms.
- Network: shared 128-128 ReLU MLP for both arms.
- Curriculum, frozen opponents, PPO hyperparameters, seed/seat protocol, and
  per-arm budget are shared.
- No new reward, auxiliary loss, imitation loss, curriculum, opponent, or
  larger network was introduced.
- The formal Observation v2 schema and core game rules were not changed.

## D0 Parent Identity

```text
checkpoint:
runs/ppo_baseline/stage_d_curriculum/phase3/resume_after_pause_1150000_to_1300000/checkpoints/step_001300000.pt
global step: 1,300,000
SHA-256: DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90
```

The parent hash was verified against the file and the F7 contract. Frozen
historical checkpoints A/B/C and the expert/strategic registries also passed
their integrity checks.

## V2/V3 Encoder Definitions

```text
V2: 447
V3: 464
Added dimensions: 17
Candidate: observation-v3-candidate-r2r3r4-v1
Groups: R2_NEXT_ROUND_CONTROL + R3_ROLE_BENEFICIARY + R4_PUBLIC_THREAT
Other F6 groups: NO
```

The 17 added features are four R2 control features, seven per-role R3 gaps,
and six R4 public-threat features. Private VP, hidden plantation-deck order,
RNG state, future actions, and terminal outcomes are rejected at the
candidate input boundary.

## Performance Optimization

The optimized encoder computes shared public summaries once and provides a
small NumPy batch path for the unchanged four-lane PPO collector. Timings are
from the full 6,763-state preflight run; values are median microseconds.

| Path | Cost |
|---|---:|
| F6 prototype relational path | 1,594.1 us/state |
| Optimized relational scalar path | 143.8 us/state |
| V2 scalar observation | 43.5 us/state |
| V3 scalar observation | 167.9 us/state |
| V2 batch of 4 | 176.0 us total / 44.0 us per decision |
| V3 batch of 4 | 337.5 us total / 84.375 us per decision |

The production batch ratio is `1.9176x` and the relative overhead is `91.76%`.
This passes the Prompt 22 fallback performance gate of at most `2x` V2.

## Initial-Policy Equivalence

On 1,000 public frozen states after D0 initialization and zero-padding the 17
new V3 input columns:

```text
logits maximum absolute delta: 0.0
value maximum absolute delta: 0.0
masked probability maximum absolute delta: 0.0
deterministic argmax mismatches: 0
status: PASS
```

V3 Adam moments for the added columns were zero-initialized while the existing
moments and D0 step counter were transferred.

## Training Fairness Contract

The contract and runner enforce the following equalities:

```text
same reward: YES — terminal_rank
same network: YES — 128-128 ReLU
same optimizer: YES — Adam; V3 receives transferred D0 state
same PPO hyperparameters: YES
same assignment schedule: YES — shared F4 sample-weighted scheduler
same seat exposure: YES — shared scheduler and four-seat rotation
same curriculum: YES — 25/20/35/10/10 target mix; 20/15/30/5/5 floors
same env-step budget: YES — +100,000 per arm, cap 1,400,000
```

These are contract-level results only. Runtime trajectory fairness was not
observed because both arms were stopped before their first PPO update.

## Curriculum and Sample Accounting

The F4 sample-weighted deficit scheduler was reused without modification.
F7 seed namespaces are pairwise disjoint and all seven required namespaces
passed validation:

```text
F7_TRAIN_V2, F7_TRAIN_V3, F7_MILESTONE, F7_FORMAL_HOLDOUT,
F7_RECOVERY, F7_DETERMINISM, F7_BATTLE_REPORT
```

No training samples were collected in F7 because the process hard gate fired
before collector construction.

## V2 and V3 Milestones

```text
1.325M: NOT RUN — training gate blocked
1.350M: NOT RUN — training gate blocked
1.375M: NOT RUN — training gate blocked
1.400M: NOT RUN — training gate blocked
```

Both arms remain at the D0 starting step of 1,300,000. There are no F7 V2 or
V3 milestone checkpoints.

## M1-M13, Representation, and Strength Gates

M1-M13 paired evaluation was not run. Consequently M7-M12 have no measured
Practical Improvement/Non-Regression cells, the representation gate is
`NOT ESTABLISHED`, and the absolute-strength gate is `NOT RUN`.

```text
Practical improvements: N/A / 6
NEW cells: N/A / 3
Representation decision: NOT ESTABLISHED
Model promotion: DO NOT PROMOTE
Outcome category: NOT ASSIGNED — blocked before training
Official champion: D0 @ 1,300,000
```

Formal H1-H13 holdout and 500-replicate clustered bootstrap were not run.
Battle reports and fixed-prefix model comparisons were also not run because
there is no F7-trained checkpoint to compare.

## F7 Preflight Results

The read-only preflight artifact is:

```text
runs/ppo_baseline/stage_f7_v2_v3_ablation/preflight/summary.json
```

Results:

```text
contract and seed namespaces: PASS
frozen parent/opponent integrity: PASS
R2/R3/R4 replay equivalence: PASS on all 6,763 frozen states
public observation digest replay: PASS on all 6,763 states
seat rotation: PASS on 64 states × 4 viewers
initial V2/V3 policy equivalence: PASS on 1,000 states
feature bounds/determinism/private-input rejection: PASS
performance gate: PASS at 1.9176x batch ratio
```

## Validation

Commands executed:

```text
pytest -q                                      PASS — 222 passed
ruff check src tests scripts                   PASS
targeted mypy on F7/source adapter modules     PASS
python -m compileall -q src scripts tests     PASS
python scripts/play_random_games.py --games 1000 --seed 0
                                               PASS — 269,603 decisions
python scripts/validate_cross_process_replay.py --games 5 --seed 7000
                                               PASS — 10 configurations, 2,703 decisions
python scripts/benchmark_env.py --games 1000  PASS — 122.46 games/s,
                                               33,016.43 decisions/s
python scripts/validate_stage_f7_preflight.py PASS — 6,763 states
```

The attempted training command was intentionally stopped by the required
hard gate:

```text
python scripts/train_stage_f7.py --arm both --smoke
F7 STOP: external Python process is active; inspect/stop it before PPO: [34072]
```

## Git Handoff

Prompt 22 was already archived at:

```text
prompts/22_STAGE_F7_CONTROLLED_V2_VS_V3_PPO_ABLATION_PROMPT.md
```

This report is the next report number:

```text
reports/25_STAGE_F7_CONTROLLED_V2_VS_V3_PPO_ABLATION_REPORT.md
```

The work was performed on the protected-from-main development branch:

```text
training/stage-f7-controlled-v2-v3-ppo-ablation
```

The existing untracked historical prompt archives under `prompts/07` through
`prompts/22` were preserved and are not part of the F7 changes. One normal
development-branch push was attempted and failed because GitHub port 443 was
unreachable:

```text
fatal: unable to access 'https://github.com/1106266806/puerto-rico-rl.git/':
Failed to connect to github.com port 443
```

No retry, merge, tag operation, or force operation was performed.

## Final Status

```text
PPO V2 training: NO — blocked before start
PPO V3 training: NO — blocked before start
V3 representation: prepared and preflight-validated
V3 PPO advantage: NOT ESTABLISHED
Promotion: DO NOT PROMOTE
D0 remains champion
Push: NOT PUSHED — GitHub port 443 connection failed
```

To continue F7, first classify and stop/finish PID 34072 outside this task,
then rerun the controlled training entry point. The runner will refuse to
start while an external Python process remains active.
