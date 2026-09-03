# Stage F.10 — Compact Relational Controlled PPO Ablation Design Report

Date: 2026-09-04
Branch: `design/stage-f10-compact-relational-ppo-ablation`
Prompt: `prompts/31_STAGE_F10_COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION_DESIGN_PROMPT.md`

## Executive Decision

**`F10_DESIGN_READY`**

This task produced and validated the design/preflight contract for the next
experiment. It did not run PPO training, call `optimizer.step()`, create a
checkpoint, select a winner, or promote a model. The next authorized
experiment is `COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION_EXECUTION`.

## Rule Integrity Carry-Forward

The Stage F9 conclusion is carried forward unchanged:

- `RULES_INTEGRITY_PASS`
- `NO_RULE_DEFECT_FOUND`
- `TRAINING_IMPACT_NONE`
- `PPO_RULE_GATE=CLEARED`
- deterministic replay: PASS

F10 does not modify the rules engine, ruleset version, or rule tests. The F9
report used as the source is
`reports/33_STAGE_F9_RULES_INTEGRITY_AUDIT_REPORT.md`.

## Protected Models

| Artifact | Role | Global step | SHA-256 |
|---|---|---:|---|
| `runs/ppo_baseline/stage_d_curriculum/phase3/resume_after_pause_1150000_to_1300000/checkpoints/step_001300000.pt` | Official Champion D0 / F10 parent | 1,300,000 | `DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90` |
| `runs/ppo_baseline/stage_f7_v2_v3_ablation/v2/checkpoints/V2_step_001400000.pt` | Formal Observation Baseline V2 reference | 1,400,000 | `353EA9DA22A49DC4122456579ADF9525E15EF66848A8427193CBCE1DA20B9475` |
| `runs/ppo_baseline/stage_f7_v2_v3_ablation/v3/checkpoints/V3_step_001400000.pt` | Rejected V3 reference only | 1,400,000 | `A07FE19EA33CFFA025030425BDE82CB808B4A8EF28EC8EB21561DB17761017B6` |

All three hashes were rechecked after the preflights and matched. The F10
parent is D0, not the rejected V3 model.

## C11 Contract

Candidate ID: `observation-v3c11-groupwise-fullrank-v1`.

The frozen relational vector is split into R2/R3/R4 and transformed with all
non-zero local PCA directions:

- R2: local PCA full rank, 4 dimensions;
- R3: local PCA full rank, 6 dimensions;
- R4: local PCA full rank, 5 dimensions.

The compact relational width is 15, and the complete policy input width is
`447 + 15 = 462`. Group identity is preserved and the frozen transform is
lossless on the F8.3 reference up to numerical reconstruction precision.

## C9 Contract

Candidate ID: `observation-v3c9-r3-fullrank-pca-v1`.

- R2: raw, 4 dimensions;
- R3: local PCA full rank, 6 dimensions;
- R4: raw, 6 dimensions.

The compact relational width is 16, and the complete policy input width is
`447 + 16 = 463`. The candidate is also lossless on the F8.3 frozen
reference up to numerical reconstruction precision.

## Observation Widths

Formal Observation v2 remains the only formal baseline and remains 447
dimensions. F10 adds only opt-in candidate schemas:

| Arm | Schema | Relational width | Total input width | Online refit |
|---|---|---:|---:|---|
| A | formal V2 | 0 | 447 | no |
| B | `observation-v3c11-groupwise-fullrank-v1` | 15 | 462 | no |
| C | `observation-v3c9-r3-fullrank-pca-v1` | 16 | 463 | no |

All arms use the same 128-128 ReLU shared actor-critic, action schema, PPO
hyperparameters, terminal-rank reward, and public legal-action mask.

## PCA Basis Freeze

The means and bases are embedded as immutable float64 constants in
`src/puerto_rico/rl/compact_observation_contract.py`. They reproduce the F8.3
`fit_pca()` procedure over 6,763 frozen public rows. There is no online PCA
fit, adaptive basis, or checkpoint-dependent refit.

Provenance:

- upstream F6 `relational_v3.npy` SHA-256:
  `20BB6CAAAF5459696389BBCED79F3BB166B4CA28201DE548AA0541AD70E880CD`;
- F8.3 final 17-dimensional float64 relational digest:
  `385A04F17028C896697AD3D25F6E84916E9A50149D1C495C89C2DB4D97674EAA`;
- F8.3 diagnostic digest:
  `C5E0C13DCB20077D438CF0032B8A9190C11906B621509D17A80583294F7324FE`.

Reproduction over all 6,763 rows was exact after the production float32 cast
for both C11 and C9. The reference reconstruction metrics were:

- C11: RMSE `8.373180858943832e-16`, max absolute error
  `4.440892098500626e-15`;
- C9: RMSE `1.6951290331286415e-15`, max absolute error
  `9.844382584436811e-15`.

## Public Information Audit

The candidate path starts from the existing rules-visible Observation v2
boundary and the existing public R2/R3/R4 builder. It rejects private keys and
non-sentinel terminal outcome fields. It does not consume secret VP, hidden
plantation deck order, RNG state, future actions, or future role information.

The six F10 design tests passed private-field and terminal-field rejection;
the candidate batch also matched the scalar encoder exactly on the public
test observations.

## Initial Policy Equivalence

Dry run: 1,000 public frozen states, initialized from protected D0 at global
step 1.3M. Each candidate copied all existing parameters and zero-initialized
only the new first-layer input columns.

| Candidate | Max logit delta | Max masked-logit delta | Max masked-probability delta | Max value delta | Argmax mismatches | Finite |
|---|---:|---:|---:|---:|---:|---|
| C11 | 0.0 | 0.0 | 0.0 | 0.0 | 0 | PASS |
| C9 | 0.0 | 0.0 | 0.0 | 0.0 | 0 | PASS |

## Optimizer Transfer

The D0 Adam state was loaded read-only and transferred to each candidate.
All 8 parameter-state entries were preserved. The first-layer `exp_avg` and
`exp_avg_sq` retain the original 447 columns and have zero values in the new
columns (15 for C11, 16 for C9); scalar `step` values were preserved. The
source optimizer digest was unchanged. No optimizer update was called.

## Performance Preflight

The benchmark used the same 6,763 public frozen observations for all paths.
The persisted V2 and raw relational matrices were first reconstructed through
the public observation encoders and checked for exact equality. It then ran
200 warmup calls at batch size 4 and 7 timed repetitions for each required
batch size.

| Batch | V2 median (ms) | C11 median (ms) | C11/V2 | C9 median (ms) | C9/V2 |
|---:|---:|---:|---:|---:|---:|
| 500 | 23.1656 | 19.8722 | 0.858x | 19.9553 | 0.861x |
| 2,000 | 97.8308 | 83.7509 | 0.856x | 82.9819 | 0.848x |
| 6,763 | 320.6240 | 299.3070 | 0.934x | 299.8469 | 0.935x |

No repeated tail result exceeded the 2.0x candidate limit. The performance
preflight is PASS under the F10 threshold of 2.0x median, with aggregate
performance preferred below 1.8x.

## Training Budget

The future execution is authorized for exactly three arms in this order:

1. A — V2 control;
2. B — C11;
3. C — C9.

Each arm receives exactly 100,000 additional environment steps from the D0
parent, ending at global step 1,400,000. Milestones are 1,325,000,
1,350,000, 1,375,000, and 1,400,000. There is no budget extension in this
design.

## Curriculum Freeze

The F4/F7 curriculum remains unchanged:

- scheduler: `deficit_based_sample_weighted`;
- target mix: Anchor Historical 0.25, Strategic Dual 0.20, Mixed Strategic
  Expert 0.35, Expert Control 0.10, Conversion Challenge 0.10;
- floors: 0.20, 0.15, 0.30, 0.05, 0.05 respectively;
- expected episode samples: 126, 181, 190, 182, 190 respectively.

The bucket composition table is copied from the existing F4 contract. Every
arm uses the same curriculum target, floor, composition, and paired exposure
schedule. No reward shaping or auxiliary objective is introduced.

## Opponent Registry

The existing F7/F4 registry is reused without expert updates or new opponent
definitions:

- Strategic OLD and Strategic NEW;
- `SLD_v3`, `QB_v3`, and `HHE_v3` from `expert_pool_v4`;
- D0 and historical A/B/C references where the protocol calls for them;
- Random control as defined by the existing RRR protocol.

The expert registry hash remains
`86561195CE2930C106A65F5AD80D4FB108CF0D700E8C5A98C39F6B25CE437118`.

## Seed Pairing

F10 uses namespaces disjoint from F7 (which occupies the 120M–126M ranges):

| Namespace | Start | Count |
|---|---:|---:|
| `F10_TRAIN_PAIRED` | 130,000,000 | 1,000,000 |
| `F10_MILESTONE_PAIRED` | 131,000,000 | 1,000,000 |
| `F10_FORMAL_HOLDOUT_PAIRED` | 132,000,000 | 1,000,000 |
| `F10_RECOVERY` | 133,000,000 | 100,000 |
| `F10_DETERMINISM` | 134,000,000 | 100,000 |
| `F10_FIXED_PREFIX` | 135,000,000 | 100,000 |
| `F10_BOOTSTRAP` | 136,000,000 | 100,000 |

The deterministic seed stride is 1,000,003. For every paired comparison, the
same seed index is passed to A, B, and C; no arm-specific seed stream is
allowed.

## Seat Pairing

The learner seat is assigned round-robin as `index % 4`. The 3,000-game
formal evaluation therefore gives each learner 750 games in each seat. The
opponent permutations come from the existing F7/F4 `protocol_assignments`
implementation, and are identical across arms.

## Smoke Protocol

The future execution prompt may run a 4,096-environment-step smoke per arm,
but this design task intentionally did not run it. That smoke is diagnostic,
not the formal budget. It must verify finite policy/value/entropy/KL/clip/grad
metrics, zero illegal actions, zero empty masks, sample accounting, optimizer
updates, and restart/recovery behavior. A smoke restart must use the D0 parent
and must not be treated as a formal milestone.

## Milestone Protocol

At each of the four milestones, A/B/C are evaluated with the same seeds,
seats, opponent assignments, and frozen curriculum exposure. The primary
comparisons are C11 vs matched V2, C9 vs matched V2, and C11 vs C9. Compact
arms are not first compared against D0 as a substitute for the matched V2
comparison.

## M1–M13 Contract

The labels and compositions are delegated to the existing F7/F4 evaluator;
F10 does not recreate or alter them:

| Protocol | Opponent composition |
|---|---|
| M1_RRR | Random ×3 |
| M2_SSS | Strategic NEW ×3 |
| M3_D0_3 | D0 ×3 |
| M4_ABC | A + B + C |
| M5_S_OLD_D0_A | Strategic OLD + D0 + A |
| M6_S_NEW_D0_A | Strategic NEW + D0 + A |
| M7_S_OLD_SLD_QB | Strategic OLD + SLD_v3 + QB_v3 |
| M8_S_NEW_SLD_QB | Strategic NEW + SLD_v3 + QB_v3 |
| M9_S_OLD_QB_HHE | Strategic OLD + QB_v3 + HHE_v3 |
| M10_S_NEW_QB_HHE | Strategic NEW + QB_v3 + HHE_v3 |
| M11_S_OLD_SLD_HHE | Strategic OLD + SLD_v3 + HHE_v3 |
| M12_S_NEW_SLD_HHE | Strategic NEW + SLD_v3 + HHE_v3 |
| M13_EXPERT_TRIPLE | SLD_v3 + QB_v3 + HHE_v3 |

Formal H1–H13 labels are the corresponding H-prefixed protocol labels and
reuse the same source assignments.

## Practical Thresholds

For candidate-vs-matched-V2 cell comparisons:

- first-place non-regression: delta at least `-0.03`;
- average-rank non-regression: delta at least `-0.10`;
- score-margin non-regression: delta at least `-1.5`;
- improvement requires first-place delta at least `+0.03`, or average-rank
  improvement at least `+0.10`, or score-margin improvement at least `+1.5`.

Primary metrics are first-place rate, joint-first rate, average rank, VP,
score margin, seat results, rounds, end reason, production, trade, shipping,
and terminal resources. Health gates additionally require finite loss/value/
entropy/KL/clip/grad, zero illegal actions, zero empty masks, and zero
NaN/Inf.

## Representation Gate

At M1–M13, a candidate is eligible for formal holdout only if:

- M7–M12 has at least 4 of 6 improvement cells and all remaining cells are
  non-regressive;
- the NEW cells M8/M10/M12 have at least 2 of 3 improvements;
- control cells M1/M2/M3/M4/M13 are all non-regressive;
- health, sample accounting, recovery, determinism, public-information, and
  rule gates pass.

The outcome is exactly one of `REPRESENTATION_PASS`,
`REPRESENTATION_PARTIAL`, or `REPRESENTATION_FAIL`. Only a representation
pass enters H1–H13.

## Formal Holdout Gate

For every candidate that passes representation, evaluate the candidate, its
matched V2 checkpoint, and a fresh D0 reference on H1–H13. Use at least 3,000
games per model, balanced learner seats, and 500 seed-clustered bootstrap
replicates with point estimates and 95% confidence intervals for first-place
rate, average rank, and score margin.

## H1–H13 Contract

H1–H13 are the formal counterparts of M1–M13. The candidate and matched V2
must use identical seed indices, seat assignments, opponent permutations, and
evaluation configuration. H7–H12 require at least 4 of 6 improvements with
the rest non-regressive; H8/H10/H12 require at least 2 of 3 NEW improvements.
H1, H2, H4, and H13 are control protocols and must be non-regressive. H3,
H5, H6, and all mixed cells remain part of the full holdout and are not
discarded.

## Absolute Strength Gate

Only after a candidate passes the formal representation gate is it compared
against fresh D0 for absolute strength. Training win rate alone cannot replace
the fixed matched evaluation, confidence intervals, recovery checks, replay
checks, or public-information audit.

## Promotion Gate

Promotion requires all of the following:

- representation gate PASS;
- formal and absolute-strength gates PASS;
- health and recovery PASS;
- deterministic replay PASS;
- public-information audit PASS;
- Stage F9 rule-integrity gate remains cleared.

No main-branch merge, release tag, or promotion is authorized by this report.

## Multi-Candidate Router

Train and evaluate A → B → C in the locked order. Select at most one complete
candidate checkpoint from the four approved milestones, only after the mixed,
control, health, and accounting gates pass. Do not cherry-pick cells, mix
weights between C11 and C9, or select a checkpoint from an unapproved step.

If both compact candidates fail, stop the compact line: do not add another
compact variant and do not extend the budget. Continue diagnosis through
optimization/credit analysis only under a later, separately authorized
prompt.

## Stop Conditions

Stop before training for any initial-equivalence failure, performance block,
active process conflict, protected-hash mismatch, public-information leak, or
schema/PCA drift. Stop during execution for health failure, illegal action or
empty-mask events, sample/seat/opponent imbalance, failed recovery or
determinism, checkpoint contamination, or rule-gate failure. Do not redesign
the experiment mid-run.

## No-Update Proof

This report's execution performed zero PPO updates and zero optimizer steps.
The F10 design modules contain no checkpoint writer or optimizer update call.
No F10 run directory or new `.pt` file was created. The D0/V2/V3 hashes listed
above were unchanged after all preflights.

## Validation

Passed:

- `pytest -q`: 259 passed;
- `pytest -q tests/integration/test_rl_interface.py tests/integration/test_server_api.py tests/integration/test_vector_env.py`: 16 passed;
- `pytest -q tests/training/test_stage_f10_design.py tests/training/test_stage_f7_ablation.py`: 12 passed;
- `mypy src`: no issues in 62 source files;
- `ruff check src tests scripts`: PASS;
- changed-file `ruff format --check`: 3 files already formatted;
- changed-file `compileall`: PASS;
- frozen transform reproduction: 6,763 rows, C11/C9 exact after float32 cast;
- initial policy equivalence: 1,000 states per candidate, zero deltas and zero argmax mismatches;
- D0 Adam transfer: 8 state entries per candidate, new moments zero-padded, source unchanged;
- protocol validation: 26 M/H protocols, 52 assignments each, deterministic digest `8bcb76f9e12ead28736916dbdae7a46e94bff0cbb4f974554145b9f3f3b2087d`;
- process gate: no Python/PPO/torchrun training process;
- protected checkpoint hash and no-new-checkpoint audit: PASS.

The full-tree `ruff format --check src tests scripts` was not clean because 42
pre-existing files outside this task would be reformatted. Those unrelated
files were left untouched; the three F10 files are formatted and lint-clean.
The F9 1000-game rollout and replay results are carried forward from the F9
report rather than rerun for this design-only task.

## Next Experiment

`COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION_EXECUTION`

The next prompt must implement the locked execution contract without changing
the parent, schemas, frozen PCA basis, curriculum, registry, pairing, gates,
or budget.

## Git Handoff

- Prompt used: `prompts/31_STAGE_F10_COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION_DESIGN_PROMPT.md` (already archived; not duplicated).
- Report archived as: `reports/34_STAGE_F10_COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION_DESIGN_REPORT.md`.
- F10 implementation files: `src/puerto_rico/rl/compact_observation_contract.py`, `src/puerto_rico/rl/stage_f10.py`.
- F10 tests: `tests/training/test_stage_f10_design.py`.
- No code in `core`, server, web, or game rules was modified.
- Commits created so far:
  - `574ed61` `feat: add compact observation candidate contracts`;
  - `a2e8149` `test: validate compact PPO preflight contracts`;
  - `afd74b0` `perf: optimize compact observation batch encoding`;
  - `b7f67d7` `test: harden F10 contract validation`;
  - `b2b18c3` `docs: record Stage F10 ablation design`;
  - `48edc08` `docs: clean F10 report formatting`.
- Push status is reported in the final handoff after the report commit and one ordinary push attempt.
