# Stage F.4 Targeted Mixed-Table PPO Repair Report

## Executive Decision

**DO NOT PROMOTE.** Stage F.4 completed the authorized `+100,000` environment-step budget and reached global step `1,400,000`, but no milestone passed both Layer 1 and Layer 2. No `StageF4_best.pt` was created, the formal H1--H13 holdout was correctly skipped, and D0 remains the official champion.

The targeted run was technically healthy: no NaN/Inf, illegal action, empty-mask, checkpoint recovery, or deterministic scheduler failure was observed. The failure is strategic rather than infrastructural: M7--M12 mixed Strategic + Expert tables did not repair the observed conversion/rank weakness, and the later checkpoints regressed further.

## Prompt and Inputs

- Executed Prompt: `prompts/19_STAGE_F4_TARGETED_MIXED_TABLE_PPO_REPAIR_PROMPT.md`
- Report: `reports/22_STAGE_F4_TARGETED_MIXED_TABLE_PPO_REPAIR_REPORT.md`
- Branch: `training/stage-f4-targeted-mixed-table-repair`
- Official start: D0 at global step `1,300,000`
- D0 checkpoint: `runs/ppo_baseline/stage_d_curriculum/phase3/resume_after_pause_1150000_to_1300000/checkpoints/step_001300000.pt`
- D0 SHA-256: `DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90`

Protected read-only references were verified and not modified:

- `StageF_best.pt`, step `1,450,000`, SHA-256 `562768521E25516FF5E038B6A60AB620C97E706C4A40A99DCBF4C72E302C4AE4`
- `StageF2_best.pt`, step `1,500,000`, SHA-256 `41A75BD94D5DDCEB59F6C2E88775F1F293DB052F2B4C40BA98520A407D240872`

The reward, network, ruleset, action schema, and observation schema remained `terminal_rank`, `128-128 ReLU`, `basic-4p-v1`, action schema 3, and observation schema 2. No core rules, web, server, or hidden-information boundary was changed.

## Targeted Five-Bucket Curriculum

Accounting is by learner environment samples, not episode count.

| Bucket | Target | Floor | Actual samples | Actual share | Target deviation |
|---|---:|---:|---:|---:|---:|
| ANCHOR_HISTORICAL | 25% | 20% | 24,547 | 24.547% | -0.453 pp |
| STRATEGIC_DUAL | 20% | 15% | 19,528 | 19.528% | -0.472 pp |
| MIXED_STRATEGIC_EXPERT | 35% | 30% | 34,447 | 34.447% | -0.553 pp |
| EXPERT_CONTROL | 10% | 5% | 11,086 | 11.086% | +1.086 pp |
| CONVERSION_CHALLENGE | 10% | 5% | 10,392 | 10.392% | +0.392 pp |

Total: `100,000` samples; maximum target deviation: `1.086 pp`; all floors: **PASS**.

The Strategic Dual learner-seat counts were `27/28/28/28` for seats 0--3. The strategic token occurrence count in that bucket was OLD `130` versus NEW `130`. The mixed bucket covered both strategic versions and all three v3 expert pairs; learner-seat counts were `48/47/47/48`.

No new historical snapshots were added. The only historical opponent IDs remained D0, A, B, and C; Strategic OLD/NEW and SLD_v3/QB_v3/HHE_v3 remained frozen.

## Preflight, Smoke, Recovery, and Training

- 50,000-sample scheduler dry-run: **PASS**; no PPO update; maximum target deviation `0.00192`.
- Scheduler resume and deterministic assignment trace: **PASS**.
- 4,096-step PPO smoke: **PASS**; finite losses/entropy, optimizer update, checkpoint save/load, legal masks, and sample accounting all passed.
- Formal training: **YES**; total authorized budget `100,000` environment steps, from D0 `1,300,000` to `1,400,000`.
- PPO updates: `693`.
- Final health counters: NaN `0`, Inf `0`, illegal actions `0`, empty masks `0`.
- Final checkpoint: `runs/ppo_baseline/stage_f4_targeted_mixed_table/checkpoints/step_001400000.pt`
- Final checkpoint SHA-256: `7F4B21CF0EA712BE85704D3114F85C2EDCF476B9732D2F24BB1FD92739A5F166`
- `latest.pt` has the same SHA-256 as the final checkpoint.
- Checkpoint recovery one-step comparison: **PASS**.

The run first wrote a safe checkpoint at `1,325,000`. A temporary runtime target-deviation check was found to be too strict for a short rolling window; it was corrected to enforce the required hard floors during recovery, and training resumed from the safe checkpoint. The total run still stayed within the authorized `1,400,000` cap. This was not the Prompt 19 strategic early-stop condition.

## Milestones and Candidate Selection

Quick evaluation used paired candidate-vs-fresh-D0 tables with identical seeds, seats, and frozen opponents. Each protocol used two screening seeds and all 24 seat assignments; these are milestone screens, not formal confidence intervals.

| Milestone | Layer 1 | Layer 2 | D0 practical count | Mixed practical count | NEW mixed count | Strategic Dual | Expert Control |
|---|---|---|---:|---:|---:|---|---|
| 1.325M | PASS | FAIL | 3 | 0/6 | 0/3 | FAIL | PASS |
| 1.350M | FAIL | FAIL | 3 | 0/6 | 0/3 | FAIL | PASS |
| 1.375M | FAIL | FAIL | 3 | 0/6 | 0/3 | FAIL | FAIL |
| 1.400M | FAIL | FAIL | 3 | 0/6 | 0/3 | FAIL | FAIL |

The first milestone retained RRR, SSS, and ABC operational checks, but none of the mixed practical-improvement gates passed. Later milestones lost SSS/role/expert retention as well. Selection was run over all four milestones with no latest-checkpoint privilege:

```text
status: NO_PROMOTION_CANDIDATE
reason: no milestone satisfied both Layer 1 and Layer 2
```

## Mixed Strategic + Expert Results

Final `1.400M` deltas are candidate minus fresh D0. The values below are paired screening summaries.

| Protocol | First place | Avg rank improvement | Score-margin delta | Produced | Sold | Shipped | Trading income | Terminal goods |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| M7 OLD + SLD + QB | -0.104 | -0.854 | -9.979 | -5.25 | -1.62 | -3.06 | -4.02 | +0.79 |
| M8 NEW + SLD + QB | -0.104 | -0.646 | -9.021 | -8.15 | -1.67 | -4.27 | -4.10 | -0.60 |
| M9 OLD + QB + HHE | -0.167 | -0.896 | -7.563 | -4.08 | -1.19 | -1.38 | -3.96 | -0.71 |
| M10 NEW + QB + HHE | -0.250 | -0.854 | -7.229 | -3.00 | -1.40 | -0.33 | -4.48 | -0.54 |
| M11 OLD + SLD + HHE | -0.250 | -1.083 | -8.000 | -6.25 | -1.33 | -3.69 | -3.75 | +0.25 |
| M12 NEW + SLD + HHE | -0.229 | -1.208 | -10.104 | -5.56 | -1.21 | -3.81 | -3.25 | +0.44 |

At `1.325M`, the mixed results were already insufficient: mixed practical improvement was `0/6`, and several cells were outside the non-regression thresholds. By `1.400M`, every M7--M12 cell had lower production, selling, shipping, and trading-income outcomes together with worse rank or margin. This is the exact failure pattern covered by the Prompt 19 conversion-repair warning.

### Strategic Dual and D0 gates

- M5/M6 Strategic OLD/NEW Dual: **FAIL**. No valid OLD/NEW combination met the required practical-improvement plus non-regression pairing.
- M3 D0 triple: **PASS** at the milestone-screen level with 3/3 practical metrics, but this was not sufficient to overcome the mixed-table failures.
- M13 Expert Control at 1.400M: **FAIL**; first-place `-0.062`, average-rank improvement `-0.167`, score-margin delta `-3.750`.

## Conversion Repair

The operational conversion guard (catastrophic leftover/pace/role/capacity checks) remained passable in the evaluator at the first milestone and was not the reason for an infrastructure stop. The substantive Prompt 19 conversion-repair conclusion is **FAIL / NOT ESTABLISHED**:

- mixed-table rank and score margin did not improve;
- at the final milestone, M7--M12 all showed lower production, selling, shipping, and trading-income outcomes than D0;
- therefore the targeted training did not repair the known StageF2 mixed-table conversion weakness.

Terminal unused goods and unused money were retained as diagnostics. They were not used to reinterpret the negative rank/margin result as a promotion.

## Endgame Rank Conversion

No candidate-specific endgame continuation comparison could be run because no `StageF4_best.pt` existed. The available milestone evidence shows material mixed-table rank/margin regression by `1.400M`; therefore no positive endgame rank-conversion evidence was established. No automatic promotion was inferred from a favorable isolated VP or terminal-leftover metric.

## Threat Diagnostics and P03 Policy

P08 remained diagnostic-only and was not used as reward, hard gate, or formal selection criterion.

The reused F3 public diagnostic library reported, over 4,061 P02-position records:

- average opponent activation threat: `1.4104`;
- average role beneficiary gap: `2.6501`;
- threat-target mismatch rate: `58.93%`;
- role-enabling rate: `91.63%`.

These are public-rule proxy diagnostics, not causal proof. The broad P03 detector remains **RETIRED FROM FORMAL USE**. Only narrow, explicit reserve opportunities remain diagnostic-only; no P03 reward or hard gate was included in F4.

## Coffee P06/P07 Coverage

The original F3 legal replay-prefix library still had no focal Coffee production-ready states: P06 `0`, P07 `0`.

The F4 coverage attempt then used the disjoint `COFFEE_CHALLENGE_SEEDS` namespace beginning at `116,000,000` and a legal engine rollout generator. It used 79 games and produced:

- legal Coffee P06 states: `50`;
- legal Coffee P07 states: `50`;
- replay-validated records: `100/100`;
- replay failures: `0`;
- forbidden public fields: `0`;
- focal-seat distribution: seat 0 `35`, seat 1 `28`, seat 2 `35`, seat 3 `2`.

Conclusion: **SUPPORTED for legal Coffee challenge coverage**, but this is coverage evidence, not evidence that F4 learned a Coffee policy improvement. Artifact: `runs/ppo_baseline/stage_f4_targeted_mixed_table/coffee_challenges/coverage.json` (Git-ignored).

## Fixed-Prefix Repair Cases

Twenty mixed-table states were selected from the validated F3 fixed-prefix divergence library. D0 and StageF2 action IDs, public signals, legal masks, and continuation summaries were retained; the 20 source records replay-validated successfully.

F4 action/logit comparison status: `NOT_RUN_NO_CANDIDATE`. It would be invalid to fill the missing F4 side with the latest learner checkpoint after the selection gate rejected every milestone.

Artifact: `runs/ppo_baseline/stage_f4_targeted_mixed_table/fixed_prefix/summary.json` (Git-ignored).

## Formal Holdout H1--H13 and Gates G1--G11

`StageF4_best.pt` does not exist. Per Prompt 19, the formal holdout was not run:

```text
formal status: NOT_RUN_NO_CANDIDATE
decision: DO NOT PROMOTE
reason: StageF4_best.pt does not exist; D0 remains champion
```

H1--H13: **NOT RUN**. G1--G11: **NOT RUN / NOT APPLICABLE without a candidate**. The absence of formal H/G measurements is intentional and is not treated as a passing result.

## StageF4 vs StageF2

The required direct `StageF4_best` vs `StageF2_best` comparison was not run because no F4 candidate existed. This avoids changing the promotion baseline from fresh D0 or silently treating the latest F4 checkpoint as a candidate.

For qualitative local reference only, 12 ignored battle reports were generated: six D0 tables and six StageF2 tables covering SSS, D0 triple, NEW SLD+QB, NEW QB+HHE, OLD SLD+HHE, and Expert triple. All 12 representative battle replays passed state-hash validation. No StageF4 battle reports were generated; the missing F4 reports are explicitly listed in `runs/game_reports/stage_f4/index.json`.

## Validation

Commands and results:

- `python scripts/train_stage_f4.py --dry-run` — **PASS**, 50,000 samples, no PPO update, max deviation `0.00192`.
- `python scripts/validate_stage_f4_recovery.py --checkpoint ...step_001400000.pt` — **PASS**, one-step determinism `true`.
- `python -m pytest -q` — **PASS**, `203 passed`.
- `ruff check src tests scripts validation` — **PASS**.
- `mypy` on the eight Stage F4 implementation/diagnostic files — **PASS**, no issues.
- `python -m compileall -q src scripts tests validation` — **PASS**.
- `python scripts/play_random_games.py --games 1000 --seed 0` — **PASS**, 1,000 games / 269,603 decisions.
- `python scripts/validate_cross_process_replay.py --games 20 --seed 113100000` — **PASS**, 40 configurations / 10,312 decisions.
- `python scripts/validate_replays.py` on all 12 representative battle reports — **PASS**, state hashes matched.
- `python scripts/benchmark_env.py --games 1000` — `95.46 games/s`, `25,734.97 decisions/s`, mean `269.60 decisions/game`, p50 `0.009848s`, p95 `0.015451s`; RSS unavailable because `psutil` is not installed.

## Git Handoff

- Current branch: `training/stage-f4-targeted-mixed-table-repair`.
- `main` was not modified.
- Prompt archive used: `prompts/19_STAGE_F4_TARGETED_MIXED_TABLE_PPO_REPAIR_PROMPT.md`.
- New report archive: this file, `reports/22_STAGE_F4_TARGETED_MIXED_TABLE_PPO_REPAIR_REPORT.md`.
- Training outputs, checkpoints, replay logs, and local battle reports remain under Git-ignored `runs/`.
- No tag was created or modified.
- No force push, merge, or history rewrite was performed.

## Next Readiness

Stage F.4 is technically reproducible and safely resumable, but it is not ready for promotion. The next experiment should first diagnose why conversion metrics deteriorate under mixed Strategic + Expert ecology, preferably with larger paired evaluation samples and explicit endgame/role-transition attribution. Do not extend the F4 budget automatically; retain D0 as champion until a separately authorized repair produces a candidate that passes both selection layers and its formal holdout.
