# Stage F14 C11 Gradient Conflict Mitigation Controlled PPO Execution Report

## Executive decision

Stage F14 Prompt 36 was executed with PPO/optimizer updates and new checkpoints explicitly authorized.

Final router decision:

- `GRADIENT_MITIGATION_FAIL_DIAGNOSTIC`
- `NO_G1_CANDIDATE`

The training and operational health gates passed, but no milestone passed Gates A, B, and C simultaneously. The G1 mitigation therefore did not earn `MITIGATION_REPRESENTATION_PASS`. The conditional 4,000-games-per-model formal holdout and fixed-prefix diagnostics were correctly skipped. No champion or promotion state was changed.

## Scope and provenance

- Executed Prompt: [`prompts/36_STAGE_F14_C11_GRADIENT_CONFLICT_MITIGATION_CONTROLLED_PPO_EXECUTION_PROMPT.md`](../prompts/36_STAGE_F14_C11_GRADIENT_CONFLICT_MITIGATION_CONTROLLED_PPO_EXECUTION_PROMPT.md)
- F13 authorization: `PASS`; optimizer updates, PPO training, and checkpoint writes were authorized.
- F14 protocol: `stage_f14_c11_gradient_conflict_mitigation_execution_v1`
- Training reward: `terminal_rank`
- Curriculum, network, opponent pool, reward, and PPO hyperparameters: unchanged.
- Protected parent: D0 at global step `1,300,000`
- Protected parent path: `runs/ppo_baseline/stage_d_curriculum/phase3/resume_after_pause_1150000_to_1300000/checkpoints/step_001300000.pt`
- Protected parent SHA-256: `DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90`
- Actual and expected protected-parent hashes matched.

The action/observation schema preflight, F11 carry-forward, frozen-opponent integrity, and F14 contract all passed. No game-rule engine, public-observation, reward, or network architecture change was made for this execution.

## Controlled arms

| Arm | Representation | Input width | Mitigation | Parent |
| --- | --- | ---: | --- | --- |
| A — `A_V2` | formal V2 | 447 | none | D0 |
| B — `B_C11_VANILLA` | compact C11 | 462 | none | D0 |
| C — `C_C11_G1` | compact C11 | 462 | G1 asymmetric shared-trunk conflict projection | D0 |

G1 was applied only to the shared trunk when the mixed gradient had a negative dot product against the control gradient. The operation used sample-mass weighting, retained vanilla policy/value heads, fell back when the required control or mixed signal was empty, and ran before existing gradient clipping and Adam. Fallback counts and projection diagnostics were persisted in the checkpoint/report artifacts.

## Smoke execution

Command:

```text
python scripts/train_stage_f14.py --mode smoke --arm all
```

Results:

- A, B, and C each ran exactly `4,096` environment steps.
- Smoke weights were discarded before formal training.
- Empty-mask failures, illegal actions, NaN, and Inf counts were all zero.
- B and C checkpoint recovery passed.
- Scheduler determinism passed.
- C exercised the G1 conflict/projection and fallback paths.

## Formal training

Command:

```text
python scripts/train_stage_f14.py --mode formal --arm all
```

Each arm continued from D0 from `1,300,000` to exactly `1,400,000` environment steps, adding `100,000` steps and recording milestones at `1,325,000`, `1,350,000`, `1,375,000`, and `1,400,000`. Each arm completed 52 additional PPO updates and reached update count 693.

| Arm | Final checkpoint SHA-256 | Empty mask | Illegal action | NaN | Inf | Recovery | Determinism |
| --- | --- | ---: | ---: | ---: | ---: | --- | --- |
| A — V2 | `16E32C12FBED9FB32051D526676EB60BB8C475E2A541B5C36E32C2CE3682F63F` | 0 | 0 | 0 | 0 | PASS | PASS |
| B — C11 vanilla | `878B9E15C9ED427770F252F304A019E7FCCB5C124664CB84FCF5A2EF6FDF7EB8` | 0 | 0 | 0 | 0 | PASS | PASS |
| C — C11 G1 | `D4C0B35A061236CAC61F49C2FCE8FA4F50FD0862788D23801FA088BECA4CF3EF` | 0 | 0 | 0 | 0 | PASS | PASS |

Formal sample-mass accounting passed for all arms. The 100,000-row source-bucket shares were:

| Arm | Anchor | Conversion | Expert | Mixed | Strategic dual |
| --- | ---: | ---: | ---: | ---: | ---: |
| A | 24.229% | 9.661% | 10.439% | 34.397% | 21.274% |
| B | 23.889% | 11.023% | 10.885% | 34.009% | 20.194% |
| C | 23.981% | 10.671% | 10.585% | 33.955% | 20.808% |

All bucket floors passed, shares summed to one, and scheduler sampling time was the source of truth. The arms used the same F14 seed namespace/base/stride and scheduler protocol. Because the deficit scheduler is state-dependent, trajectories can diverge after policies diverge; the contract records this as paired protocol provenance rather than claiming identical native bucket sequences.

### G1 runtime diagnostics

The final C-arm diagnostic summary was:

- diagnostic rows: `784`
- conflict rows: `218`
- projection rows: `218`
- fallback rows: `352` (approximately 44.9% of diagnostic rows)
- head-gradient mismatch count: `0`
- high-distortion rows under the configured gate: `0`
- low-retention rows under the configured gate: `0`
- mixed-retention mean: `0.9866`; minimum: `0.7132`
- cosine before projection: mean `-0.00524`, minimum `-0.7010`
- cosine after projection: mean `0.06359`, minimum approximately `0`
- projection norm mean: `0.00763`
- final-gradient-distortion mean: `0.0562`

The runtime implementation checks passed: finite diagnostics, no aggressive intervention, no mixed-signal collapse, and zero head mismatch.

## Milestone evaluation

Command:

```text
python scripts/evaluate_stage_f14.py --mode milestones --milestone-seeds 2 --workers 4
```

At every milestone the evaluator ran all four requested comparisons:

- G1 vs C11 vanilla
- G1 vs V2
- C11 vanilla vs V2
- V2 vs D0

Each comparison covered M1–M13 with two milestone seeds, balanced seat handling, and 504 games per side. The per-protocol summaries used 1,000 seed-clustered bootstrap replicates. All 16 comparison jobs completed and all required protocols were present.

| Milestone | Gate A: control retention | Gate B: mixed improvement | Gate C: vanilla safety | Admission |
| ---: | --- | --- | --- | --- |
| 1.325M | FAIL | FAIL; 1/6 mixed, 1/3 new mixed | FAIL; 2 mixed practical regressions | NOT_APPROVED |
| 1.350M | FAIL | FAIL; 0/6 mixed, 0/3 new mixed | FAIL; 6 mixed practical regressions | NOT_APPROVED |
| 1.375M | FAIL | FAIL; 0/6 mixed, 0/3 new mixed | FAIL; 6 mixed practical regressions | NOT_APPROVED |
| 1.400M | FAIL; M3 failed | PASS; 6/6 mixed, 3/3 new mixed | FAIL; 2 mixed practical regressions | NOT_APPROVED |

The main control failures were M3 and/or M13 at earlier milestones and M3 at 1.400M. At 1.400M, G1 did satisfy the mixed-improvement count and the new-mixed subset count, but Gate C still rejected the candidate because the practical mixed-regression limit was exceeded. Consequently, no milestone satisfied the complete A/B/C admission condition.

The persisted selection result is:

```json
{
  "status": "NO_G1_CANDIDATE",
  "reason": "no milestone passed Gates A/B/C and all operational gates"
}
```

The additional vanilla-vs-V2 and V2-vs-D0 comparisons were retained for control context; they did not override the required promotion gates.

## Conditional holdout and promotion decision

Because `NO_G1_CANDIDATE` was established:

- formal 4,000-games-per-model holdout: `SKIPPED`
- formal balanced-seat 1,000-games-per-seat requirement: not entered
- formal 1,000-replicate seed-cluster bootstrap: not entered
- fixed-prefix diagnostics: `SKIPPED`
- `MITIGATION_REPRESENTATION_PASS`: not granted
- champion checkpoint: unchanged
- automatic promotion: disabled and not performed

Milestone bootstrap summaries were produced; the conditional formal-holdout bootstrap was not run. This is an intentional gate-compliant stop, not a training or infrastructure failure.

## Recovery, public information, and rules checks

- D0 protected-parent hash: PASS.
- A/B/C checkpoint recovery and optimizer-state restoration: PASS.
- Formal continuation determinism and resume continuity: PASS.
- Normal public-information checks: PASS; no hidden deck order or opponent secret VP was exposed to the normal policy view.
- Rule integrity carry-forward: PASS.
- F14 runtime health: PASS for all three arms.
- Seed namespace separation and checkpoint provenance: PASS.

The deterministic continuation audit recorded 83 continuation episodes and a 37-episode prefix comparison with matching replay/runtime digests.

## Validation

Completed validation commands and results:

```text
python -m pytest -q
281 passed in 53.76s

python -m pytest -q tests/training/test_stage_f13_design.py tests/training/test_stage_f14_execution.py tests/training/test_stage_f14_evaluation.py
14 passed

ruff check src tests scripts validation
All checks passed

ruff format --check src/puerto_rico/rl/stage_f14.py scripts/train_stage_f14.py scripts/evaluate_stage_f14.py tests/training/test_stage_f14_execution.py tests/training/test_stage_f14_evaluation.py
5 files already formatted

python -m compileall -q src scripts tests validation
PASS

python -m mypy src
Success: no issues found in 67 source files
```

The full-repository `ruff format --check src tests scripts validation` reports 47 pre-existing unrelated formatting differences. All files changed by F14 pass the targeted format check; those unrelated files were not reformatted.

## Next action

The next valid action is diagnostic analysis of the G1 fallback/projection behavior and the Gate A/C failures, especially M3 and the remaining mixed practical regressions. This report does not authorize another PPO run, curriculum change, reward change, opponent change, or promotion. A new training experiment requires a separate explicit authorization.

## Archive and Git handoff

- Prompt archive used: `prompts/36_STAGE_F14_C11_GRADIENT_CONFLICT_MITIGATION_CONTROLLED_PPO_EXECUTION_PROMPT.md`
- New report archive: `reports/39_STAGE_F14_C11_GRADIENT_CONFLICT_MITIGATION_CONTROLLED_PPO_EXECUTION_REPORT.md`
- `prompts/` and `reports/` were present; no root-level duplicate Prompt or Report was created.
- Local `runs/` checkpoints and evaluation outputs remain ignored and were not committed.
- Historical user prompt files already present as untracked files were preserved and were not staged.

Implementation and validation commits for this execution:

- `2608f46` — `feat: add Stage F14 G1 PPO execution workflow`
- `2628290` — `test: validate Stage F14 evaluation gates`
- `a24e6cf` — `fix: type Stage F14 checkpoint hashing path`

The documentation commit is created after this report passes the final diff/status checks. Push is performed only for the current non-main development branch, with no force push.
