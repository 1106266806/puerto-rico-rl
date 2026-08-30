# Stage F.3 Mixed-Table / Cross-Round Diagnosis Report

Date: 2026-08-31
Protocol: `stage_f3_mixed_table_cross_round_diagnosis_v1`
Prompt: `prompts/18_STAGE_F3_MIXED_TABLE_CROSS_ROUND_DIAGNOSIS_PROMPT.md`

## Executive conclusion

- PPO training: **NO**. No PPO update, new checkpoint, or promotion was performed.
- Official Champion remains **D0**. The combined 2×2/F9 descriptive results do not justify replacing it.
- The mixed-table effect is not a single global “Strategic NEW” or “Expert v3” effect. It is strongly ecology-dependent: for example, D0 improves with Strategic NEW in `SLD_HHE` (+5.73 percentage points first-place rate), while StageF2 declines in `QB_HHE` (-14.58 pp) and `SLD_HHE` (-5.73 pp).
- The old P03 Governor Reserve detector is demonstrably too broad. Its full-trace rule proxy has approximately 98.7% false-positive rate for both D0 and StageF2. It should be **REVISE**, not kept as a global detector.
- The P03 paired counterfactual does not establish a reserve advantage: immediate conversion minus reserve has score-margin effect `+0.57`, 95% CI `[-2.70, +3.63]`.
- P04 coverage was actively extended from 26 to **57** legal reachable states using a disjoint real-replay supplement. The supplement is not mixed into 2×2 effect sizes.
- A subtype caveat remains: the focal P06/P07 challenge sample contains no Coffee production state, so Coffee-specific conclusions are **not established** even though the aggregate P06/P07 tag thresholds pass.

## Scope and protected inputs

The main evaluation contains 39 cells: 12 2×2 cells for each of D0, StageF, and StageF2, plus three F9 Expert-v3-triple cells. Every cell has 8 seeds × 24 balanced seat permutations = 192 games, for 7,488 games total. Main effects and interactions use 500-replicate seed-clustered percentile bootstrap intervals.

Protected checkpoints were hash-verified and read-only:

| Learner | Step / file | SHA-256 |
|---|---|---|
| D0 | step 1,300,000 | `DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90` |
| StageF_best | `StageF_best.pt`, step 1,450,000 | `562768521E25516FF5E038B6A60AB620C97E706C4A40A99DCBF4C72E302C4AE4` |
| StageF2_best | `StageF2_best.pt`, step 1,500,000 | `41A75BD94D5DDCEB59F6C2E88775F1F293DB052F2B4C40BA98520A407D240872` |

All challenge states came from legal replay prefixes. Challenge records carry semantic prefix actions, public observation digests, legal masks, and replay metadata; they do not carry secret VP, hidden plantation deck order, or RNG state.

## 2×2 ablation

Definitions: A = Strategic OLD + Expert v2; B = Strategic OLD + Expert v3; C = Strategic NEW + Expert v2; D = Strategic NEW + Expert v3. Values below are learner first-place rates; joint-first was identical in this sample.

| Learner | Expert pair | A | B | C | D |
|---|---|---:|---:|---:|---:|
| D0 | SLD + QB | 7.81% | 9.38% | 6.25% | 7.29% |
| D0 | QB + HHE | 21.35% | 22.92% | 12.50% | 20.83% |
| D0 | SLD + HHE | 11.46% | 17.19% | 17.19% | 15.62% |
| StageF | SLD + QB | 9.90% | 11.46% | 10.42% | 12.50% |
| StageF | QB + HHE | 24.48% | 16.67% | 18.75% | 18.23% |
| StageF | SLD + HHE | 6.77% | 5.73% | 6.77% | 9.90% |
| StageF2 | SLD + QB | 7.81% | 9.38% | 6.25% | 7.29% |
| StageF2 | QB + HHE | 21.35% | 22.92% | 6.77% | 7.29% |
| StageF2 | SLD + HHE | 11.46% | 17.19% | 5.73% | 1.04% |

### Main effects and interaction

Each entry is a first-place-rate delta in percentage points with its 95% CI. `E` = Expert v3 − v2, `S` = Strategic NEW − OLD, `I` = `(D − C) − (B − A)`.

| Learner | Pair | E | S | I |
|---|---|---:|---:|---:|
| D0 | SLD + QB | +1.56 [-2.08, +5.21] | -1.56 [-4.17, +1.04] | -0.52 [-6.25, +5.21] |
| D0 | QB + HHE | +1.56 [-5.73, +7.81] | -8.85 [-11.98, -5.21] | +6.77 [-2.08, +13.02] |
| D0 | SLD + HHE | +5.73 [+3.65, +8.33] | +5.73 [+2.08, +8.85] | -7.29 [-13.02, -1.04] |
| StageF | SLD + QB | +1.56 [-5.21, +8.33] | +0.52 [-4.17, +6.25] | +0.52 [-6.25, +6.25] |
| StageF | QB + HHE | -7.81 [-14.06, -1.56] | -5.73 [-11.98, 0.00] | +7.29 [-1.04, +13.54] |
| StageF | SLD + HHE | -1.04 [-4.69, +2.60] | 0.00 [-4.69, +4.69] | +4.17 [-2.60, +9.90] |
| StageF2 | SLD + QB | +1.56 [-2.08, +5.21] | -1.56 [-6.77, +4.17] | -0.52 [-6.77, +5.21] |
| StageF2 | QB + HHE | +1.56 [-5.73, +7.81] | -14.58 [-18.75, -10.42] | -1.04 [-7.29, +6.25] |
| StageF2 | SLD + HHE | +5.73 [+3.65, +8.33] | -5.73 [-8.85, -2.08] | -10.42 [-15.10, -6.77] |

The full analysis also includes joint-first, average rank, VP, and score-margin effects, each with a 500-replicate CI. Representative score-margin deltas `(E / S / I)` are:

| Learner | SLD + QB | QB + HHE | SLD + HHE |
|---|---:|---:|---:|
| D0 | +0.63 / -0.09 / -0.58 | +1.15 / -0.57 / +0.13 | +1.23 / +0.18 / -0.46 |
| StageF | +1.06 / -0.05 / -0.01 | +0.27 / -0.78 / +0.90 | +0.43 / -0.50 / -0.06 |
| StageF2 | +0.63 / -1.12 / -0.77 | +1.15 / -4.25 / -0.32 | +1.23 / -3.44 / -1.16 |

These are not a uniform main effect. The strongest repeatable signal is that Strategic NEW is harmful for StageF2 in the QB+HHE and SLD+HHE ecologies, while D0 is substantially more stable than StageF2 overall.

## Combined learner outcomes and seat stability

The following are across each learner’s 2×2 + F9 rows (2,496 games; F9 is included for descriptive context).

| Learner | First place | Avg rank | Avg VP | Avg score margin | Avg rounds |
|---|---:|---:|---:|---:|---:|
| D0 | 13.98% [11.13, 17.04] | 2.754 [2.642, 2.854] | 34.81 [33.82, 35.84] | -11.56 [-12.63, -10.42] | 14.845 |
| StageF | 13.70% [10.20, 17.77] | 2.935 [2.764, 3.088] | 31.14 [29.84, 32.66] | -12.40 [-13.79, -10.79] | 14.375 |
| StageF2 | 10.50% [8.37, 12.75] | 2.900 [2.765, 3.018] | 33.50 [32.29, 34.61] | -12.95 [-14.16, -11.65] | 14.982 |

Each seat has 624 learner observations. First-place rates by seat 0/1/2/3 were D0 `12.98% / 11.06% / 16.67% / 15.22%`, StageF `16.19% / 11.38% / 12.34% / 14.90%`, and StageF2 `9.62% / 6.41% / 13.78% / 12.18%`. No single seat explains the StageF2 gap.

Behavioral conversion averages:

| Learner | Produced | Sold | Shipped | Trading income | Shipping VP | Terminal goods | Terminal money |
|---|---:|---:|---:|---:|---:|---:|---:|
| D0 | 28.90 | 3.14 | 16.87 | 7.76 | 16.87 | 3.22 | 4.95 |
| StageF | 26.90 | 1.93 | 16.14 | 4.62 | 16.14 | 3.42 | 3.61 |
| StageF2 | 27.44 | 2.60 | 16.10 | 6.43 | 16.10 | 3.18 | 4.82 |

StageF2 has lower production, selling, shipping, and trading income than D0, with a role mix shifted toward Mayor/Builder and away from Trader. This supports a production/trading conversion diagnosis, but it is descriptive and not a proof of a single causal defect.

## F9 Expert-v3 triple versus F10–F12 pair cells

F9 replaces the Strategic opponent with a third Expert-v3 opponent; it is not a pure Expert-version contrast. F9 uses a disjoint seed namespace, so the following are descriptive point comparisons only. Positive first-place delta means F9 is higher than the named v3 pair cell.

| Learner | F9 vs SLD+QB v3 | F9 vs QB+HHE v3 | F9 vs SLD+HHE v3 |
|---|---:|---:|---:|
| D0 | +4.69 pp | -8.85 pp | -3.65 pp |
| StageF | +14.06 pp | +8.33 pp | +16.67 pp |
| StageF2 | +4.69 pp | +4.69 pp | +10.94 pp |

F9 also changes role sequence and endgame pressure. For example, StageF in F9 has 35.93 average VP versus 31.14 in the combined learner summary and a higher city-space termination share (16.15% versus 3.37%); this is a table-composition signal, not evidence to promote StageF. D0/StageF2 F9 behavior has more Trader activity and fewer Mayor/Prospector selections than their broad mixed-table averages. The full F9-vs-pair rank, VP, score-margin, role, production, trade, and end-condition values are retained in `analysis.json`.

## P03 Governor Reserve audit

The old broad detector is `P03_GOVERNOR_RESERVE > 0` across the decision trace. The categories below are explicit rule-level proxies, not human-labelled ground truth.

| Learner | Full detected hits | TRUE | WEAK | AMBIGUOUS | FALSE | Proxy precision | Proxy FPR |
|---|---:|---:|---:|---:|---:|---:|---:|
| D0 | 132,872 | 1,559 | 2,020 | 7,172 | 122,121 | 1.261% | 98.739% |
| StageF2 | 135,474 | 1,587 | 2,671 | 6,708 | 124,508 | 1.259% | 98.741% |

StageF has only partial P03 trace coverage in three retained cells (28,517 hits) and is not used as a full-trace P03 denominator. The old detector must therefore not be interpreted through the earlier 4.41% versus 48.18% prior alone.

The main sampled P03 set contains 1,683 matched states. The sampled same-game next-round overlap is 557, with 192 sampled conversions to Craftsman/Trader/Captain roles (34.47% of that partial overlap denominator). This is a trace description, not a conversion-rate estimate for all P03 states.

### P03 counterfactual

- 30 high-quality public P03 states.
- Immediate-conversion branch versus Governor-Reserve branch.
- Same prefix, same continuation seed, same opponents; 32 seeds per branch.
- 1,920 continuation games; 960 paired observations; 500 clustered bootstrap replicates.
- Immediate conversion minus reserve score-margin effect: `+0.57`, 95% CI `[-2.70, +3.63]`.

The result does not establish a material causal advantage for reserve. Decision: **P03 detector = REVISE**. Concept status: **NOT ESTABLISHED** as a general performance edge; keep the underlying public signal only as a narrowly gated diagnostic feature.

## P02–P07 challenge coverage

Challenge records are compact quota samples; full untruncated counts remain in the per-cell artifacts. All sampled challenge records were replay-validated.

| Challenge | Sampled states/records | Coverage result |
|---|---:|---|
| P02 next-round position | position 1: 2,182; 2: 619; 3: 618; 4: 642 | all ≥50 |
| P03 audit | 2,182 sampled; D0/StageF2 full hits ≥100 | pass for required learner audit |
| P04 Market Reset | **57** | ≥50 after real-replay supplement |
| P05 Production Handoff | 1,879 | ≥100 |
| P06 Production Window | 2,734 | ≥100 |
| P07 Goods Supply Pressure | 1,402 | ≥100 |

P05 uses explicit diagnostic bins based on the observed handoff signal: LOW `<1`, MEDIUM `1–<3`, HIGH `≥3`. Counts are LOW 236, MEDIUM 605, HIGH 1,038. P05 records include the current role, next-round position, and production advantage; the associated cell rows provide the later public outcome fields.

For P06, reconstructed public production coverage was Corn 1,635, Indigo 1,680, Sugar 1,080, Tobacco 605, Coffee 0; 65 states had visible luxury protection and 2,669 did not. For P07 the corresponding counts were Corn 1,007, Indigo 1,116, Sugar 799, Tobacco 420, Coffee 0; 52 had protection and 1,350 did not. Therefore aggregate P06/P07 thresholds pass, but Coffee-specific P06/P07 evidence is absent and remains unresolved.

P04 supplement details: 3,456 additional legal replay games in seed namespace `102010000–102010023`, 31 P04 records (D0 17, StageF2 14), same read-only checkpoint hashes, and no change to main ablation/F9 effect sizes.

## Action agreement and threat diagnostics

There are 4,092 same-state action-agreement records across D0, StageF, StageF2, Strategic OLD/NEW, and Expert v2/v3 labels. Key same-action rates are:

| Pair | Same action |
|---|---:|
| D0 vs StageF2 | 55.01% |
| D0 vs StageF | 46.11% |
| D0 vs Strategic OLD | 17.72% |
| D0 vs Strategic NEW | 16.74% |
| D0 vs SLD v3 | 13.93% |
| D0 vs QB v3 | 9.97% |
| D0 vs HHE v3 | 14.52% |
| StageF2 vs Strategic NEW | 10.58% |

Public threat proxies over 4,061 P02 records:

- Average opponent activation threat: **1.410**.
- Average role-beneficiary gap: **2.650**.
- Positive threat with a non-Craftsman/Trader/Captain selected role: **2,393 / 4,061 = 58.93%**.
- Selected role with positive cross-round score: **3,721 / 4,061 = 91.63%**.

These are public-rule proxies. They support targeted threat-retargeting investigation, but they are not a formal P08 test.

## Fixed-prefix divergence

There were 1,604 available D0-versus-StageF2 action disagreements in the validated public-state records. Twenty were selected for paired continuation, with 32 seeds per branch: 1,280 games and 640 paired observations. StageF2-action minus D0-action score-margin effect was `-1.80`, 95% CI `[-3.65, -0.45]`. This favors the D0 branch in the selected disagreement sample, but the states were selected from disagreements and do not establish a global policy ranking.

## Endgame timing

End-condition shares can sum above 100% because multiple terminal conditions may be recorded in one game.

| Learner | Avg rounds | Refill shortage | 12th city space | VP supply exhausted |
|---|---:|---:|---:|---:|
| D0 | 14.845 | 49.04% | 5.25% | 61.26% |
| StageF | 14.375 | 71.19% | 3.37% | 44.99% |
| StageF2 | 14.982 | 52.72% | 6.09% | 59.05% |

In the last three rounds, D0 averaged 15.48 produced, 1.48 sold, 9.62 shipped, 10.84 shipping VP, and 4.44 trading income; StageF2 averaged 14.98 produced, 1.17 sold, 9.36 shipped, 10.60 shipping VP, and 3.59 trading income. The slower StageF2 pace and lower conversion outputs are compatible with H8/H9, but the ablation does not isolate a single endgame mechanism.

## Hypotheses H1–H9

Only the protocol statuses are used below.

| Hypothesis | Status | Evidence-based interpretation |
|---|---|---|
| H1 P03 detector is over-broad / high false-positive | **SUPPORTED** | Full rule-proxy FPR is 98.739% for D0 and 98.741% for StageF2. |
| H2 D0 uses Governor Reserve better | **NOT ESTABLISHED** | Reserve counterfactual CI crosses zero; no reserve uplift is established. |
| H3 StageF2 has an effective alternative to reserve | **NOT ESTABLISHED** | StageF2 is weaker overall and its selected disagreement branch underperforms D0 in the paired sample. |
| H4 StageF2 fails dynamic threat retargeting | **PARTIALLY SUPPORTED** | 58.93% threat-target mismatch is directionally consistent, but remains a proxy. |
| H5 Cross-Round Strategic alone raises mixed-table difficulty | **PARTIALLY SUPPORTED** | NEW materially hurts StageF2 in two pairs but helps D0 in SLD+HHE; not universal. |
| H6 Expert v3 alone changes mixed-table difficulty | **PARTIALLY SUPPORTED** | Significant pair-dependent changes exist, with opposite signs across learners/pairs. |
| H7 Strategic NEW × Expert v3 interaction exists | **PARTIALLY SUPPORTED** | Several pair-specific interaction intervals exclude zero, but there is no global interaction direction. |
| H8 mixed-table regression mainly comes from production/trading conversion | **PARTIALLY SUPPORTED** | StageF2 trails D0 in production, selling, shipping, and trading income; causal isolation is incomplete. |
| H9 mixed-table regression mainly comes from endgame timing/rank conversion | **PARTIALLY SUPPORTED** | StageF2 has longer games and worse rank/margin, but end-condition changes are mixed. |

## Decisions

### P03

**REVISE** the detector. Do not use the old broad reserve-positive rule as a training or acceptance label. Retain a role-selection/position/available-conversion gated diagnostic, with the rule-proxy caveat.

### P08

**INSUFFICIENT EVIDENCE**. The threat mismatch is a useful investigation signal but is not yet a separately validated P08 concept. Do not add a formal P08 bucket in the next training run.

### Bot and pool decisions

| Component | Decision |
|---|---|
| Strategic NEW | **DUAL-POOL**; retain OLD/NEW for controlled comparison rather than globally replacing one with the other |
| SLD_v3 | **KEEP** |
| QB_v3 | **KEEP** |
| HHE_v3 | **KEEP** |

Expert-v3 bots remain frozen evaluation policies. No expert retirement or promotion follows from the disjoint-seed F9 description.

## Next curriculum and PPO recommendation

Future curriculum recommendation only: use separate mixed-table buckets for Strategic OLD/NEW × Expert v2/v3, add production/trade handoff and endgame conversion slices, and keep P03 as a narrowly gated diagnostic. Add Coffee-specific legal replay coverage before making a Coffee claim.

Next PPO recommendation: **do not start training automatically**. Wait for a new user-approved prompt; if training is later authorized, begin with a small targeted diagnostic repair and re-run the same mixed-table protocol before any promotion decision.

## Validation

| Check | Result |
|---|---|
| `python -m pytest -q` | **PASS — 197 passed** |
| `ruff check src tests scripts validation` | **PASS** |
| `python -m compileall -q src scripts tests validation` | **PASS** |
| Targeted mypy (Stage F.3 files) | **PASS** |
| `python scripts/play_random_games.py --games 1000 --seed 0` | **PASS — 269,603 decisions** |
| `python scripts/validate_cross_process_replay.py --games 100 --seed 0` | **PASS — 200 configurations / 53,178 decisions** |
| `python scripts/benchmark_env.py --games 1000` | **PASS — 114.42 games/s; 30,847.25 decisions/s; p50 0.008373s; p95 0.012366s/game** |
| Challenge-prefix replay validation | **PASS — 3,244 / 3,244** |
| Counterfactual bootstrap | **PASS — 500 replicates for P03 and divergence** |

Benchmark RSS was unavailable because `psutil` is not installed; no correctness check depends on that optional measurement.

## Artifacts and archive check

Tracked source/test additions:

- `src/puerto_rico/rl/stage_f3.py`
- `scripts/run_stage_f3_diagnostics.py`
- `scripts/analyze_stage_f3.py`
- `scripts/collect_stage_f3_p04_supplement.py`
- `tests/training/test_stage_f3_diagnostics.py`
- this report

Local ignored artifacts:

- `runs/strategy_diagnostics/stage_f3/manifest.json`
- `runs/strategy_diagnostics/stage_f3/analysis.json`
- `runs/strategy_diagnostics/stage_f3/ablation_2x2/cells/`
- `runs/strategy_diagnostics/stage_f3/f9_expert_triple/cells/`
- `runs/strategy_diagnostics/stage_f3/supplemental_p04.json`
- `runs/game_reports/stage_f3/` (three representative complete battle reports)

Archive check:

- Used Prompt: `prompts/18_STAGE_F3_MIXED_TABLE_CROSS_ROUND_DIAGNOSIS_PROMPT.md`; it already existed and was not duplicated.
- New Report: `reports/21_STAGE_F3_MIXED_TABLE_CROSS_ROUND_DIAGNOSIS_REPORT.md`.
- No root-level report duplicate was created.
- Historical prompts were retained; unrelated untracked prompt files were not staged.

Official Champion: **D0**
