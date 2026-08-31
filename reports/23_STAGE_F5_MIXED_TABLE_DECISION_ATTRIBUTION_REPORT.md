# Stage F5 Mixed-Table Decision Attribution Report

**Status:** PASS for the diagnostic protocol; no training or promotion decision was made
**Date:** 2026-08-31
**Prompt:** `prompts/20_STAGE_F5_MIXED_TABLE_DECISION_ATTRIBUTION_PROMPT.md`
**Protocol:** `stage_f5_mixed_table_decision_attribution_v1`
**Archive path:** `reports/23_STAGE_F5_MIXED_TABLE_DECISION_ATTRIBUTION_REPORT.md`

## Technical summary

Stage F5 was executed as a read-only, mixed-table attribution study. It compared D0, StageF2_best, Stage F4 at 1.325M, and Stage F4 at 1.400M on public-information records. The run did not perform PPO training, PPO updates, create a checkpoint, change the observation schema, or promote a model.

The diagnostic produced 352 deterministic real-replay games and 18,328 focal decisions. After deduplication and filtering to actual action divergence, the library contains 6,763 unique public divergence states: 5,890 mixed-table states and 873 control states. It contains 14,413 candidate disagreement rows, with 9,245 MEDIUM-confidence and 5,168 LOW-confidence attributions. The required counterfactual sample contains 100 states and 10,880 paired continuation rollouts, with 32 continuation seeds per branch.

The main findings are:

1. Role beneficiary, threat targeting, next-round control, and economic conversion are the dominant recurring attribution categories. The large D12 share is unresolved attribution, not evidence of a verified rule error.
2. The forced-action continuation comparison is weakly informative for rank, first place, VP, score margin, rounds, money, goods, and shipping VP. Trading income is the only outcome whose 95% interval excludes zero for both StageF2_best and StageF4_1.400M versus their D0-action branches; this is local paired evidence, not a global causal estimate.
3. Stage F4 drift from 1.325M to 1.400M is not a promotion signal. Conditional role selection shifts toward Prospector (+15.64 percentage points) and away from Mayor (-10.30 points); D08 endgame-delay and D12 unresolved attribution increase in the diagnostic library. The paired conversion deltas have wide intervals containing zero except for no metric with a reliable positive improvement.
4. Observation v2 is generally sufficient but relational for D01, D02, D03, D04, D05, D06, D08, D09, and D11. D10 is marked `OBS_MISSING_SIGNAL`. A public relational-feature prototype is justified, but the evidence is insufficient to choose a larger MLP or a relational architecture.

**Decisions:**

- **Model:** `INSUFFICIENT EVIDENCE`
- **Reward:** `KEEP terminal_rank only`
- **Curriculum:** `STOP CURRICULUM TUNING FOR NOW`
- **Observation:** `BUILD OBSERVATION V3 PROTOTYPE` as a separately evaluated prototype; no schema change was made in F5.
- **Next experiment:** prototype public relational features, run a small frozen-data probe, and authorize any v3 ablation separately. Do not start PPO automatically.

D0 remains the protected reference/champion for this diagnostic. No F4 checkpoint was promoted.

## 1. Scope, frozen inputs, and guardrails

All four checkpoints were loaded read-only. The SHA-256 values recorded by the manifest are:

| Label | Relative checkpoint path | SHA-256 |
|---|---|---|
| D0 | `runs/ppo_baseline/stage_d_curriculum/phase3/resume_after_pause_1150000_to_1300000/checkpoints/step_001300000.pt` | `DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90` |
| StageF2_best | `runs/ppo_baseline/stage_f2_sample_weighted_cross_round/checkpoints/StageF2_best.pt` | `41A75BD94D5DDCEB59F6C2E88775F1F293DB052F2B4C40BA98520A407D240872` |
| StageF4_1.325M | `runs/ppo_baseline/stage_f4_targeted_mixed_table/checkpoints/step_001325000.pt` | `4DF9709B85A2A65CB2E58E262FF2B070B6B05D75EFA595F1625CEA3C32770EDB` |
| StageF4_1.400M | `runs/ppo_baseline/stage_f4_targeted_mixed_table/checkpoints/step_001400000.pt` | `7F4B21CF0EA712BE85704D3114F85C2EDCF476B9732D2F24BB1FD92739A5F166` |

The public record policy was `public observation digest + semantic prefix only`. The diagnostic did not materialize hidden plantation-deck order, future RNG state, opponent secret VP, or other private fields. Focal-player terminal score and margin were retained only for the focal player in continuation results; opponent scores were not exposed in the real-replay artifact.

The run explicitly recorded:

```text
ppo_training = false
ppo_update = false
new_checkpoint = false
promotion = false
network_architecture_change = false
observation_schema_change = false
```

## 2. Evaluation design

### Ecologies

| ID | Public ecology |
|---|---|
| E1 | `S_OLD + SLD + QB` |
| E2 | `S_NEW + SLD + QB` |
| E3 | `S_OLD + QB + HHE` |
| E4 | `S_NEW + QB + HHE` |
| E5 | `S_OLD + SLD + HHE` |
| E6 | `S_NEW + SLD + HHE` |
| C1 | D0 triple control |
| C2 | SSS control |
| C3 | Expert triple control |

The divergence library coverage was:

| Group | Unique states |
|---|---:|
| E1 | 676 |
| E2 | 1,404 |
| E3 | 657 |
| E4 | 1,341 |
| E5 | 580 |
| E6 | 1,232 |
| C1 | 143 |
| C2 | 109 |
| C3 | 621 |
| **Mixed total** | **5,890** |
| **Control total** | **873** |
| **All unique divergence states** | **6,763** |

The sources were 1,926 augmented Stage F3 real-replay records and 4,837 Stage F5 real-replay records. The diagnostic recorded the following decision-level coverage:

| Decision kind | Role level | Unique states |
|---|---|---:|
| `choose_role` | `ROLE_SELECTION` | 4,481 |
| `choose_plantation_or_quarry` | `SETTLER_ACTION` | 1,055 |
| `choose_building_or_pass` | `BUILDER_ACTION` | 629 |
| `choose_shipment` | `CAPTAIN_ACTION` | 446 |
| `choose_good_or_pass` | `TRADER_ACTION` | 152 |

Partial Mayor allocation and Captain storage micro-decisions were intentionally not recorded as independent F5 divergence rows. This avoids treating an incomplete adapter micro-state as a full tabletop decision; it also means the D06 and conversion findings are public proxy attribution rather than a complete attribution of every micro-action.

### Attribution protocol

For each public divergence state, D0 is the action reference. Candidate actions are compared only when they differ from D0. Error labels are multi-label: one decision may receive several plausible categories. Confidence is attached to each candidate/state attribution. The collected divergent rows contain 9,245 MEDIUM-confidence and 5,168 LOW-confidence attributions; no HIGH-confidence attribution was produced by this real-replay slice.

The taxonomy is:

| Code | Meaning |
|---|---|
| D01 | Role beneficiary |
| D02 | Threat target |
| D03 | Production timing |
| D04 | Trade timing |
| D05 | Captain conversion |
| D06 | Mayor activation |
| D07 | Endgame acceleration |
| D08 | Endgame delay |
| D09 | Next-round control |
| D10 | Economic conversion |
| D11 | Overbuild / understaff |
| D12 | Unknown / unattributed |

D12 means that the current public signals and rule-based attribution heuristics do not distinguish a defensible cause. It must not be read as a confirmed model defect. Because labels are multi-label and the denominator is divergence states, category frequencies are not expected to sum to 100%.

## 3. Divergence and error-frequency results

Candidate action disagreements against D0 were:

| Candidate | Disagreement rows | Share of 6,763 states |
|---|---:|---:|
| StageF2_best | 5,723 | 84.62% |
| StageF4_1.325M | 3,147 | 46.53% |
| StageF4_1.400M | 5,543 | 81.96% |

The table below uses **all 6,763 unique divergence states** as the denominator for each candidate/category count. It is a conditional diagnostic frequency, not a rate over all game decisions. Multi-label counts can overlap.

| Candidate | D01 | D02 | D03 | D04 | D05 | D06 | D07 | D08 | D09 | D10 | D11 | D12 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| StageF2_best | 2,104 / 31.11% | 1,793 / 26.51% | 0 / 0.00% | 181 / 2.68% | 0 / 0.00% | 81 / 1.20% | 15 / 0.22% | 405 / 5.99% | 1,225 / 18.11% | 1,765 / 26.10% | 364 / 5.38% | 2,020 / 29.87% |
| StageF4_1.325M | 1,643 / 24.29% | 1,541 / 22.79% | 0 / 0.00% | 103 / 1.52% | 0 / 0.00% | 46 / 0.68% | 20 / 0.30% | 270 / 3.99% | 1,043 / 15.42% | 1,465 / 21.66% | 24 / 0.35% | 542 / 8.01% |
| StageF4_1.400M | 1,782 / 26.35% | 1,832 / 27.09% | 0 / 0.00% | 115 / 1.70% | 0 / 0.00% | 515 / 7.61% | 10 / 0.15% | 434 / 6.42% | 1,264 / 18.69% | 1,814 / 26.82% | 336 / 4.97% | 1,777 / 26.28% |

Relative to the three controls, the largest mixed-table error lifts were consistent across the learner candidates: D02 threat targeting, D09 next-round control, D10 economic conversion, and D08 endgame delay. For example, the mixed-minus-control lifts were D02 +13.34pp, D09 +7.12pp, D10 +6.29pp, and D08 +3.98pp for StageF2_best; +9.99pp, +4.42pp, +3.83pp, and +2.22pp for StageF4_1.325M; and +13.74pp, +7.65pp, +6.60pp, and +4.08pp for StageF4_1.400M.

### Error impact ranking

Impact combines category frequency with the available paired continuation evidence. The most important rows are shown below. Rank effect is candidate branch minus D0-action branch, so positive rank effect is worse. Score-margin effect is candidate branch minus D0-action branch, where a positive value is closer to the best final score and therefore better. Intervals are 95% clustered bootstrap intervals over selected states, with 500 bootstrap replicates.

| Candidate / category | Frequency | Mean rank effect (95% CI) | Mean margin effect (95% CI) | Interpretation |
|---|---:|---:|---:|---|
| StageF2_best / D12 | 29.87% | +0.200 [-0.200, +0.600] | -1.533 [-3.667, +0.533] | High unresolved attribution share; not a verified error |
| StageF4_1.400M / D12 | 26.28% | +0.158 [-0.235, +0.533] | -0.640 [-2.765, +1.353] | Same unresolved category after F4 drift |
| StageF4_1.325M / D01 | 24.29% | +0.236 [-0.034, +0.582] | -0.644 [-2.365, +1.000] | Relational beneficiary attribution |
| StageF4_1.400M / D08 | 6.42% | +0.267 [-0.067, +0.600] | -1.667 [-3.667, +0.067] | Low frequency, comparatively large local margin loss |
| StageF2_best / D01 | 31.11% | +0.186 [-0.030, +0.455] | -0.235 [-1.848, +1.061] | Frequent but uncertain local impact |

The remaining categories have either lower frequency, insufficient category-specific selected states, or intervals too wide to support a structural claim. D03 and D05 had zero primary occurrences in this collected divergence slice; this is a coverage result, not proof that the corresponding strategic phenomena never occur.

## 4. Paired counterfactual continuation

The counterfactual comparison selected 100 high-value public divergence states. For each selected state and candidate branch, the run held the public state, focal actor, opponents, action legality, and continuation-seed policy fixed. It forced the recorded D0 action or the candidate action, then continued the game with the prescribed policies. The branch result is always **candidate action branch minus D0-action branch** on the same paired state/seed. This design controls the immediate state and continuation seed, but it does not establish a global causal effect or replace whole-table evaluation.

| Branch | States | Rollouts | Rank Δ (95% CI) | First place Δ (95% CI) | VP Δ (95% CI) |
|---|---:|---:|---:|---:|---:|
| StageF2_best | 86 | 2,752 | +0.129 [-0.023, +0.314] | -0.048 [-0.153, +0.057] | -1.070 [-2.302, +0.128] |
| StageF4_1.325M | 65 | 2,080 | +0.079 [-0.106, +0.263] | -0.002 [-0.108, +0.108] | -0.308 [-1.769, +1.215] |
| StageF4_1.400M | 89 | 2,848 | +0.154 [-0.004, +0.315] | -0.019 [-0.105, +0.063] | -0.573 [-1.719, +0.618] |

| Branch | Score-margin Δ (95% CI) | Rounds Δ (95% CI) | Final money Δ (95% CI) | Final goods Δ (95% CI) |
|---|---:|---:|---:|---:|
| StageF2_best | +0.247 [-0.698, +1.084] | -0.150 [-0.337, +0.025] | +0.479 [-0.658, +1.744] | -0.047 [-0.465, +0.337] |
| StageF4_1.325M | +0.650 [-0.427, +1.712] | -0.029 [-0.225, +0.140] | +0.126 [-1.259, +1.541] | +0.077 [-0.400, +0.569] |
| StageF4_1.400M | +0.428 [-0.528, +1.317] | -0.105 [-0.251, +0.034] | +0.209 [-0.978, +1.483] | +0.225 [-0.157, +0.674] |

| Branch | Shipping VP Δ (95% CI) | Trading income Δ (95% CI) |
|---|---:|---:|
| StageF2_best | -0.116 [-0.698, +0.430] | -1.128 [-2.058, -0.233] |
| StageF4_1.325M | +0.154 [-0.446, +0.815] | -0.800 [-2.154, +0.308] |
| StageF4_1.400M | -0.034 [-0.506, +0.449] | -1.180 [-2.079, -0.393] |

All intervals above use 500 bootstrap replicates and state-cluster resampling. The two negative trading-income intervals that exclude zero are useful for investigating trade timing and conversion, but they are not sufficient to promote a checkpoint: the other outcome intervals are broad, and forced-action branch outcomes are not an unbiased estimate of full-policy performance.

Each of the 10,880 terminal result rows also records the required public transition fields: the next Trader, Captain, Mayor, and Craftsman controllers, plus the first role selected by the next Governor. A field is `None` when that later role or next round does not occur before termination. These fields are available in `counterfactual_rollouts/results.json` for stratified follow-up analysis; they are not opponent-secret VP values.

## 5. Credit assignment and role-transition evidence

Credit assignment uses the first measurable post-decision public consequence: the first later round with a differing public production, trade, shipping, or end-condition signature. Terminal-only means no earlier measurable public divergence was found.

| Branch | 1 round | 2 rounds | 3–4 rounds | 5+ rounds | Terminal-only share |
|---|---:|---:|---:|---:|---:|
| StageF2_best | 2,112 | 32 | 100 | 0 | 18.46% |
| StageF4_1.325M | 1,504 | 0 | 68 | 0 | 24.42% |
| StageF4_1.400M | 2,208 | 64 | 64 | 0 | 17.98% |

The role-transition summary uses 352 real-replay games. The largest observed D0 transitions were `captain -> craftsman` (1,085), `mayor -> craftsman` (1,065), `craftsman -> trader` (1,054), `craftsman -> captain` (1,025), `captain -> mayor` (1,012), and `builder -> mayor` (833). D0 focal-player means were 27.77 produced goods, 16.67 shipped goods, 16.67 shipping VP, 2.84 sold goods, 7.38 trading income, 2.85 terminal goods, and 4.65 terminal unused money. These are descriptive replay baselines, not policy-quality targets.

## 6. Stage F4 drift: 1.325M to 1.400M

The drift comparison uses common public states and reports right-minus-left, where right is StageF4_1.400M and left is StageF4_1.325M. Frequency and impact deltas are conditional diagnostic deltas; a positive frequency delta means the category appeared more often in the 1.400M attribution library.

| Category | Frequency Δ | Impact Δ |
|---|---:|---:|
| D01 Role beneficiary | +0.0206 | -0.1565 |
| D02 Threat target | +0.0430 | 0.0000 |
| D03 Production timing | 0.0000 | 0.0000 |
| D04 Trade timing | +0.0018 | -0.0102 |
| D05 Captain conversion | 0.0000 | 0.0000 |
| D06 Mayor activation | +0.0693 | 0.0000 |
| D07 Endgame acceleration | -0.0015 | 0.0000 |
| D08 Endgame delay | +0.0242 | +0.0981 |
| D09 Next-round control | +0.0327 | 0.0000 |
| D10 Economic conversion | +0.0516 | 0.0000 |
| D11 Overbuild / understaff | +0.0461 | 0.0000 |
| D12 Unknown / unattributed | +0.1826 | +0.1373 |

The artifact flags D01 as both amplified by frequency and reduced by impact under separate criteria. This is not a contradiction: frequency and impact are independent dimensions.

Conditional role/action frequencies were recomputed from `real_replays/games.json` after correcting the denominator to be within the relevant decision level. The largest role-selection changes were:

- Prospector: +15.64pp;
- Mayor: -10.30pp;
- Builder: -2.93pp;
- Trader: -2.46pp.

Notable action-level changes included Small Market +14.95pp, Large Indigo Plant -11.13pp, Small Sugar Mill -3.94pp, Indigo shipping -2.74pp, Sugar shipping +1.25pp, Tobacco shipping +1.44pp, Indigo selling +8.30pp, and Corn selling -8.30pp. These are behavior drift signals, not evidence that any one action is globally optimal.

The 1.400M-minus-1.325M paired conversion deltas were:

| Metric | Δ | 95% CI | Clusters / paired observations |
|---|---:|---:|---:|
| Rounds | -0.0546 | [-0.1181, 0.0000] | 63 / 2,016 |
| Score margin | -0.1131 | [-0.4008, +0.1091] | 63 / 2,016 |
| Shipping VP | -0.0476 | [-0.1905, +0.0317] | 63 / 2,016 |
| Trading income | -0.1111 | [-0.3175, +0.0476] | 63 / 2,016 |

The intervals do not support a reliable F4.1.400M improvement. F4 remains non-promoted, and D0 remains the protected reference.

## 7. Observation v2 audit

The audit covers D01–D11 and uses the required categories: `OBS_SUFFICIENT_EXPLICIT`, `OBS_SUFFICIENT_BUT_RELATIONAL`, `OBS_MISSING_SIGNAL`, and `OBS_AMBIGUOUS`.

| Error | Sufficiency | Representation difficulty |
|---|---|---|
| D01 Role Beneficiary | `OBS_SUFFICIENT_BUT_RELATIONAL` | HIGH |
| D02 Threat Target | `OBS_SUFFICIENT_BUT_RELATIONAL` | HIGH |
| D03 Production Timing | `OBS_SUFFICIENT_BUT_RELATIONAL` | MEDIUM |
| D04 Trade Timing | `OBS_SUFFICIENT_BUT_RELATIONAL` | MEDIUM |
| D05 Captain Conversion | `OBS_SUFFICIENT_BUT_RELATIONAL` | MEDIUM |
| D06 Mayor Activation | `OBS_SUFFICIENT_BUT_RELATIONAL` | MEDIUM |
| D07 Endgame Acceleration | `OBS_SUFFICIENT_EXPLICIT` | LOW |
| D08 Endgame Delay | `OBS_SUFFICIENT_BUT_RELATIONAL` | MEDIUM |
| D09 Next-Round Control | `OBS_SUFFICIENT_BUT_RELATIONAL` | HIGH |
| D10 Economic Conversion | `OBS_MISSING_SIGNAL` | HIGH |
| D11 Overbuild / Understaff | `OBS_SUFFICIENT_BUT_RELATIONAL` | MEDIUM |

Candidate v3 features are public deterministic functions of Observation v2 fields and the static catalog. They were recorded only as recommendations, not added to the live schema:

- Relational control: `NEXT_ROUND_POSITION`, `NEXT_ROUND_ROLE_CONTROL_RISK`, `ROLE_BENEFICIARY_GAP`, `PUBLIC_THREAT_RANK`, `PUBLIC_THREAT_GAP`.
- Conversion and timing: `RELATIVE_PRODUCTION_ADVANTAGE`, `RELATIVE_TRADE_ADVANTAGE`, `RELATIVE_SHIPPING_ADVANTAGE`, `PRODUCTION_HANDOFF_RISK`, `PRODUCTION_WINDOW_URGENCY`, `GOODS_EXIT_SAFETY`, `ENDGAME_LEADER_GAP`, `ENDGAME_TRIGGER_CONTROL`.

No candidate feature uses hidden plantation order, future RNG, or opponent secret VP.

## 8. Artifacts and validation

### Tracked implementation

- `src/puerto_rico/rl/stage_f5.py`: public-record construction, taxonomy, clustered bootstrap, credit assignment, observation audit, and summaries.
- `scripts/run_stage_f5_diagnostics.py`: deterministic real-replay, divergence-library, counterfactual, ecology, drift, and report-input runner.
- `scripts/validate_stage_f5.py`: independent output-contract, threshold, forbidden-key, and branch-rollout validator.
- `tests/training/test_stage_f5_diagnostics.py`: focused F5 contract and replay tests.

### Local-only artifacts

The following outputs are intentionally ignored by Git and are reproducible local evidence:

- `runs/strategy_diagnostics/stage_f5/`
- `runs/game_reports/stage_f5/`

The manifest and independent validator both report PASS:

```text
total divergence states       6763
selected counterfactual states 100
counterfactual rollouts       10880
seeds per branch              32
public record replay          PASS
counterfactual replay         PASS
checkpoint hashes             PASS
hidden-info audit             PASS
determinism                   PASS
```

Validation commands and results:

| Command | Result |
|---|---|
| `python -m pytest -q` | **PASS** — 211 passed in 58.76s |
| `ruff check src tests scripts validation` | **PASS** |
| `python -m compileall -q src scripts tests validation` | **PASS** |
| targeted `python -m mypy` on the four F5 files | **PASS** — no issues in 4 files |
| `python scripts/validate_stage_f5.py` | **PASS** |
| `python scripts/play_random_games.py --games 1000 --seed 0` | **PASS** — 269,603 decisions |
| `python scripts/validate_cross_process_replay.py --games 20 --seed 0` | **PASS** — 40 configurations, 10,618 decisions |
| `python scripts/benchmark_env.py --games 1000` | **PASS** — 88.84 games/s, 23,952.58 decisions/s, mean 269.60 decisions/game, p50 0.011526s, p95 0.016025s |

The repository-wide mypy command
`python -m mypy src/puerto_rico/core src/puerto_rico/rl scripts tests/training`
still reports 14 errors in 10 unrelated existing files. No F5 file is among those reported errors, so those files were not changed as part of this task. Benchmark RSS was unavailable because the optional `psutil` stubs/runtime dependency is not installed.

## 9. Limitations and next steps

- The divergence denominator is unique public divergence states, while category labels are multi-label. Frequencies must not be summed across categories.
- Counterfactual branches are paired forced-action continuations. They control the immediate state and seed, but they are not randomized interventions over the full policy distribution and do not prove causality.
- D12 is a substantial unresolved residual. It is a reason to improve public relational representation and attribution coverage, not a reason to edit the rules engine or immediately widen the network.
- D03/D05 primary labels and Mayor/storage micro-state coverage are sparse in this slice. A later protocol should add explicit valid micro-decision cases once canonical state reconstruction is available.
- Stage F3 and Stage F5 source records have different collection histories; source is retained in every diagnostic row and should remain a stratification variable in future work.
- F4 drift does not provide a stable positive outcome signal. No checkpoint promotion or automatic Stage F6 is justified.

Recommended next work is a small, separately authorized frozen-data probe of the public relational feature groups, followed by a pre-registered v2-versus-v3 ablation on the same ecology and seed protocol. Keep terminal-rank reward unchanged during that probe so representation and reward changes are not confounded. Do not start PPO training automatically.

## 10. Source and archive index

- Prompt: `prompts/20_STAGE_F5_MIXED_TABLE_DECISION_ATTRIBUTION_PROMPT.md`
- Stage F2 report: `reports/20_STAGE_F2_SAMPLE_WEIGHTED_CROSS_ROUND_PPO_REPAIR_TRAINING_REPORT.md`
- Stage F3 report: `reports/21_STAGE_F3_MIXED_TABLE_CROSS_ROUND_DIAGNOSIS_REPORT.md`
- Stage F4 report: `reports/22_STAGE_F4_TARGETED_MIXED_TABLE_PPO_REPAIR_REPORT.md`
- Stage F3 diagnostic source: `runs/strategy_diagnostics/stage_f3/`
- Stage F5 real-replay artifact: `runs/strategy_diagnostics/stage_f5/real_replays/games.json`

No root-level duplicate prompt or report was created. The existing prompt archive remains at its prescribed path, and the generated report is archived at the next independent report number, 23.
