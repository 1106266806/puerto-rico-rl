# PPO Stage E.2 Behavior Diagnosis / Expert Bot Pool v2 Report

Date: 2026-08-27
Protocol: `ppo_stage_e2_behavior_diagnosis_v2`
Prompt: `prompts/13_PPO_STAGE_E2_BEHAVIOR_DIAGNOSIS_EXPERT_BOT_POOL_V2_PROMPT.md`

## Executive result

本轮严格按冻结评估协议执行，没有 PPO 训练、resume、promotion 或 champion 替换。

- Track A：3 个冻结 PPO 候选 × 5 个 opponent ecology，共 816 局；15 个 learner/ecology group；32 个 bootstrap seed；24 个 fixed-prefix action-divergence case。
- Track B：Human Expert Bot Pool v2 共 400 局校准，覆盖 5 个 suite；生成 5 份本地战报。
- 所有 Expert Bot 均未进入 Track A 诊断、PPO training、promotion gate 或 checkpoint selection。
- Official champion 仍为 D0。
- Track A 的结果足以确认“角色选择、建造/殖民者节奏、生产—贸易—装船转换”是主要可观察差异；因 D0³/SSS 主对比各仅 16 局，以下根因分类表示行为证据，不表示已完成因果证明。

## Execution continuity and isolation

本轮从已有 E.1 开发状态继续，未删除或覆盖历史 checkpoint、evaluation、calibration 或 battle report。Track A 使用已经生成的 `raw_games.json` 做 finalize 后处理；没有重新跑已经完成的 816 局主评估。战报导出前台等待曾超时，但其 Python 子进程已自然完成；产物随后只复制到规范的 `runs/game_reports/` 目录，没有重跑对局。

Track A 与 Track B 严格隔离：`stage_e2.py` 不导入 Expert Bot；HHE、SLD、QB 仅在独立的校准/战报路径中出现。

## Checkpoint identities

| Candidate | Meaning | Global step | Checkpoint | SHA-256 |
|---|---|---:|---|---|
| D0 | Official Stage D baseline / champion | 1,300,000 | `runs/ppo_baseline/stage_d_curriculum/phase3/resume_after_pause_1150000_to_1300000/checkpoints/step_001300000.pt` | `DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90` |
| P1 | E limited-self-play failed checkpoint; diagnosis only | 1,550,000 | `runs/ppo_baseline/stage_e_limited_selfplay/phase_e1/checkpoints/step_001550000.pt` | `B6E19883D48A0D13EE98F64B1FCE6CDEB2A12A82C9F8FCAEC7790104D646993C` |
| P2 | E.1 strategic retention repair checkpoint | 1,350,000 | `runs/ppo_baseline/stage_e1_retention_repair/checkpoints/step_001350000.pt` | `37FFED1F0DE24444FAA03372D7C37965B690FCFCF09E2530882DEACB8EDBE4F3` |

Additional diagnostic candidates A/B/C were loaded only as reference candidates in the protocol; none was promoted.

## Track A — Stage E.2 behavior diagnosis

### Protocol and sample size

The ecologies were:

- `D0_cubed`: D0 × D0 × D0, 4 seeds × 4 balanced assignments = 16 games per learner.
- `SSS`: StrategicHeuristicBot × 3, 4 seeds × 4 assignments = 16 games per learner.
- `ABC`: A/B/C mixed historical policies, 4 seeds × 24 assignments = 96 games per learner.
- `S_D0_A`: Strategic + D0 + A, 4 seeds × 24 assignments = 96 games per learner.
- `SS_D0`: Strategic + Strategic + D0, 4 seeds × 12 assignments = 48 games per learner.

Primary seeds were `38000–38003`; fixed-prefix replay seeds were `39000–39003`; bootstrap seeds were `40000–40031`. All named ranges passed the disjointness check against the excluded historical ranges.

Machine-readable outputs:

- `runs/ppo_baseline/stage_e2_diagnosis/manifest.json`
- `runs/ppo_baseline/stage_e2_diagnosis/behavior_metrics/summary.json`
- `runs/ppo_baseline/stage_e2_diagnosis/behavior_metrics/role_frequency.json`
- `runs/ppo_baseline/stage_e2_diagnosis/bootstrap/summary.json`
- `runs/ppo_baseline/stage_e2_diagnosis/divergence_cases/cases.json`

### Outcome metrics

Values are learner-centric: `first` = first-place rate, `rank` = average competition rank (lower is better), `VP` = average final VP, `margin` = score margin to the best player, and `rounds` = average rounds.

| Learner / ecology | Games | First | Rank | VP | Margin | Rounds |
|---|---:|---:|---:|---:|---:|---:|
| P0 / D0³ | 16 | 31.25% | 2.375 | 8.750 | -1.750 | 13.000 |
| P1 / D0³ | 16 | 50.00% | 1.875 | 9.000 | -1.000 | 12.188 |
| P2 / D0³ | 16 | 37.50% | 2.063 | 7.875 | -1.438 | 11.875 |
| P0 / SSS | 16 | 0.00% | 3.688 | 29.875 | -13.313 | 13.250 |
| P1 / SSS | 16 | 6.25% | 3.563 | 28.313 | -18.938 | 13.750 |
| P2 / SSS | 16 | 0.00% | 3.438 | 30.125 | -17.313 | 13.938 |
| P0 / ABC | 96 | 98.96% | 1.010 | 21.927 | -0.125 | 22.594 |
| P1 / ABC | 96 | 97.92% | 1.021 | 22.250 | -0.125 | 16.073 |
| P2 / ABC | 96 | 100.00% | 1.000 | 21.656 | 0.000 | 17.823 |
| P0 / S+D0+A | 96 | 4.17% | 2.698 | 30.927 | -20.615 | 17.479 |
| P1 / S+D0+A | 96 | 14.58% | 2.635 | 27.250 | -13.854 | 15.615 |
| P2 / S+D0+A | 96 | 2.08% | 2.917 | 25.375 | -19.313 | 16.802 |
| P0 / S+S+D0 | 48 | 0.00% | 3.333 | 27.688 | -20.771 | 14.417 |
| P1 / S+S+D0 | 48 | 4.17% | 3.313 | 27.375 | -19.063 | 14.479 |
| P2 / S+S+D0 | 48 | 2.08% | 3.563 | 26.792 | -21.958 | 14.688 |

The 32-seed bootstrap CIs are recorded in `bootstrap/summary.json`. For the central comparison, P2/D0³ first-place CI was `[18.75%, 56.25%]`; P2/SSS first-place CI was `[0%, 0%]` and score-margin CI was `[-22.125, -13.875]`.

### D0³ diagnosis

D0³ is a low-output ecology in this protocol: all three learners recorded zero learner-attributed goods production, shipping VP, successful sales, and Captain selections in the 16-game cells. Every D0³ game ended through `colonist_ship_refill_shortage`.

P2 nevertheless had the highest occupied-tile rate (96.83%) and the lowest unoccupied-building rate (2.03%), acquired 10.50 plantations, and ended fastest at 11.875 rounds. Its city/colonist tempo therefore fits the low-output D0³ regime better than P0, although P1 had the best D0³ average rank in this small sample.

The role distribution is visibly different. In early D0³ decisions, Builder frequency was P0 17.86%, P1 62.96%, P2 44.23%. In endgame decisions, P2 shifted to Builder 33.33% / Mayor 52.08%, while P0 was Builder 17.31% / Mayor 15.38% and P1 was Builder 14.58% / Mayor 70.83%. These are learner role-selection frequencies; production can still occur when another player selects Craftsman.

### SSS diagnosis

SSS creates a long, active economy. Strategic opponents produced goods, sold, and shipped throughout the game; all P0/P1/P2 SSS cells had zero learner-attributed Craftsman/Captain role selections, while the learner still received production/shipping effects from opponent role selections.

| Metric, SSS | P0 | P1 | P2 |
|---|---:|---:|---:|
| Buildings / game | 6.063 | 5.875 | 7.500 |
| Average build cost | 3.561 | 3.345 | 2.876 |
| Quarry discount / game | 0.438 | 0.313 | 3.250 |
| Unoccupied building rate | 5.52% | 0.57% | 7.85% |
| Mayor selections / game | 6.375 | 6.500 | 4.813 |
| Goods produced / game | 31.500 | 29.250 | 30.563 |
| Goods shipped / game | 16.813 | 15.750 | 15.188 |
| Shipping VP / game | 16.813 | 15.750 | 15.188 |
| Successful sales / game | 2.750 | 2.375 | 2.625 |
| Trading income / game | 6.938 | 5.938 | 6.125 |
| Goods discarded / game | 10.563 | 9.625 | 10.063 |
| Unused goods at end | 1.375 | 1.500 | 2.688 |
| Money at end | 4.438 | 4.563 | 1.875 |

P2's SSS role pattern is more Builder-heavy later: late Builder 44.90% / Mayor 30.61%, endgame Builder 47.46% / Mayor 50.85%. P0's corresponding late frequencies were Builder 2.08% / Mayor 62.50%, and P1's were Builder 2.08% / Mayor 68.75%. P2 builds more and obtains more quarry discount, but leaves one unit of average building capacity unused and converts slightly less of the produced economy into shipping VP. Its average VP is marginally higher than P0's, but it still has zero first-place rate and a worse margin than P0.

### Builder and plantation/quarry behavior

- D0³: P2 builds 5.625 buildings/game with 0.313 quarries/game and 4.813 effective discount; P0 builds 5.938 with 2.000 quarries/game and 6.813 discount. P2's lower unused capacity and higher occupancy suggest a more compact tempo policy, not a simple lack of building.
- SSS: P2 builds 7.500/game, has 3.250 discount, and purchases 0.063 quarries/game; P0 builds 6.063/game with 0.438 discount and the same 0.063 quarries/game. P2's cheaper, larger build plan is not fully converted to rank/VP against SSS.
- D0³ plantation acquisition was P0 9.000, P1 10.688, P2 10.500/game; occupied tile rate was P0 90.10%, P1 92.61%, P2 96.83%.
- SSS plantation acquisition was P0 6.125, P1 6.188, P2 6.375/game; occupied tile rate was P0 98.44%, P1 100.00%, P2 99.22%.
- ABC is a deliberately pathological stress ecology: P2 acquired 6.073 quarries/game and had 100% first place, while plantations averaged 0.427/game. This confirms ecology sensitivity but should not be interpreted as a normal-game strategy target.

### Mayor and colonist behavior

P2 gained 25.063 new colonists/game in D0³ versus P0 18.813 and P1 21.625, and achieved the highest D0³ occupied-tile rate. In SSS, P2 selected Mayor 4.813/game and gained 22.313 colonists, versus P0 6.375 / 21.750 and P1 6.500 / 23.875. P2's lower Mayor frequency in SSS coincides with one unused building-capacity unit at game end and five observed fixed-prefix colonist-allocation divergences.

SSS end conditions were VP exhaustion in all P0 games, all P1 games, and 13/16 P2 games; the remaining games included colonist-ship refill shortage. P2's average 13.938 rounds was longer than P0's 13.250 and P1's 13.750, so the issue is not an early-stop-only artifact.

### Production, Trader, Captain, and VP conversion

- Production: P2 produced 30.563 goods/game in SSS, close to P0's 31.500, but shipped 15.188 versus P0's 16.813. P2's factory income was 1.063/game versus P0's 1.500.
- Trader: P2 selected Trader only 0.25 times/game, with 2.625 successful sales and 6.125 income; P0 selected Trader 1.00 time/game, with 2.750 sales and 6.938 income. Trade-lock opportunities were captured in all observed cases, so the signal is conversion/timing rather than a failed full-house denial.
- Captain: learner-attributed Captain frequency was zero in these cells because the policy did not select the Captain role; shipping still occurred when opponents selected it. P2 had 161 forced-shipment events versus P0 182, and 15.188 versus 16.813 shipping VP. High-value goods lost were P2 0.875/game versus P0 1.375/game, so the regression is lower conversion/opportunity capture, not simply excessive high-value discard.
- End state: P2 retained more goods but less money than P0 (2.688 goods and 1.875 money versus 1.375 goods and 4.438 money). This is a delayed-VP-conversion signature coupled to a larger build commitment.

### Why does P2 improve vs D0³ but regress vs SSS?

P2 does not improve universally. Relative to P0, it improves D0³ average rank from 2.375 to 2.063 and first-place rate from 31.25% to 37.50%. Against SSS it improves average rank from 3.688 to 3.438 and average VP from 29.875 to 30.125, but both remain poor: first-place rate stays at 0% and score margin becomes -17.313 versus P0's -13.313.

The evidence-backed explanation is regime mismatch:

1. D0³ is dominated by colonist shortage and near-zero economy. P2's more occupied tiles, lower unused capacity, higher early Builder frequency, and faster ending are useful in that regime.
2. SSS supplies a sustained economy and strong role pressure. P2 shifts toward late Builder/Mayor, selects fewer Mayor and Trader actions than P0, ships fewer goods, and ends with more unconverted goods and less money.
3. The divergence file shows 13 role-selection, 5 colonist-allocation, 4 building, and 2 plantation/quarry divergences. This localizes the main policy differences before any new training is attempted.
4. The sample cannot establish whether the conversion loss is caused primarily by role logits, credit assignment, opponent interaction, or a particular building sequence. That causal attribution remains a follow-up task.

### Root-cause classification

| Diagnostic class | Result | Evidence |
|---|---|---|
| Role-selection shift | FOUND | 13/24 divergence cases are role decisions; large phase-dependent frequency shifts. |
| Economy greed / delayed VP conversion | FOUND — behavioral signature | P2 SSS retains 2.688 goods and 1.875 money while shipping less and building more. |
| Shipping timing regression | FOUND — behavioral signature | P2 shipping VP 15.188 vs P0 16.813; forced-shipment count 161 vs 182. |
| Trading regression | FOUND — conversion signal | P2 Trader 0.25/game and income 6.125 vs P0 1.00/game and 6.938. |
| Colonist allocation regression | FOUND | Five allocation divergence cases; P2 Mayor frequency 4.813 vs P0 6.375 in SSS. |
| Building-plan mismatch | FOUND | P2 builds 7.5/game with more discount, but leaves more capacity unused in SSS. |
| Production-structure mismatch | FOUND — partial | Similar production, lower shipping/factory conversion; causal mechanism not isolated. |
| Game-pace mismatch | FOUND | P2 SSS takes 13.938 rounds vs P0 13.250 and has a different end-condition mix. |
| Style matchup / non-transitivity | FOUND | P2 is strong in ABC and better than P0 in D0³ rank, but all candidates are weak against SSS. |

### Divergence cases

`runs/ppo_baseline/stage_e2_diagnosis/divergence_cases/cases.json` contains 24 deterministic fixed-prefix cases from seeds 39000 and 39001:

| Decision kind | Cases |
|---|---:|
| `choose_role` | 13 |
| `colonist_allocation` | 5 |
| `choose_building_or_pass` | 4 |
| `choose_plantation_or_quarry` | 2 |

Examples include:

- `divergence_01`: role action IDs P0=1, P1=2, P2=1.
- `divergence_02`: building action IDs P0=33, P1=33, P2=42.
- `divergence_11`: colonist allocation IDs P0=1281, P1=1280, P2=1281.
- `divergence_14`: allocation IDs P0=1537, P1=1537, P2=1536.
- `divergence_21`: building action IDs P0=33, P1=33, P2=42.
- `divergence_23`: plantation/quarry action IDs P0=20, P1=17, P2=17.

Every recorded selected action was legal and includes the candidate top-k probability vectors. Re-running the same divergence collection produced the same digest.

### Recommended repair direction

No repair training was performed in Stage E.2. The next training design should first add targeted diagnostics/gates for:

1. phase-conditioned role retention, especially Craftsman/Captain/Trader availability and role-logit divergence;
2. production-to-sale-to-shipping conversion and residual goods/money at terminal state;
3. Mayor allocation and unused building capacity under SSS;
4. building-plan sequences with quarry discount and large-building timing;
5. evaluation gates that require both D0³ retention and SSS non-collapse, with mixed S+D0+A / S+S+D0 as secondary guards.

These recommendations do not authorize a new PPO run or Expert Bot promotion.

## Track B — Expert Bot Pool v2

### HHE implementation

`HaciendaHospiceExpansionBot` (`strategy_id="HHE"`, alias `ExpertBot03`) is a deterministic, rules-visible policy. It uses only the policy observation, decision, and legal-action mask. Its scoring includes:

- first-quarry preference, conditional second-quarry preference, and low third-quarry preference;
- Hacienda/Hospice synergy and Settler pressure;
- dynamic production and Factory/Market choices;
- Mayor colonist-swing value;
- state-dependent Residence/Fortress value;
- shared tactical tendencies for `TRADE_LOCK`, `CAPTAIN_DENIAL`, and `MAYOR_COLONIST_SWING`.

HHE is not imported by the Track A diagnostic module and is not a PPO opponent.

### Rule, scenario, hidden-information, and determinism checks

- Hacienda extra tile does not trigger Hospice; a normal Settler tile may trigger Hospice: PASS through existing optionality/rule tests.
- HHE quarry ordering, Hacienda/Hospice combo, dynamic production, Factory/Market, Mayor, and large-building scoring: PASS.
- Scenario seeds 44000–44003 are reserved and disjoint; HHE scenario contracts and legal-action checks: PASS.
- Hidden-info audit: mutating an opponent's secret VP and reversing the hidden plantation deck leaves the same policy observation and action: PASS.
- Track A source isolation and `.gitignore` contract: PASS.
- HHE deterministic action and same-seed game replay: PASS.

### Calibration results

The v2 calibration used seeds 41000–41007 and 400 games total. Seat assignments were balanced in every suite.

| Suite | Games | Main result |
|---|---:|---|
| HHE vs RandomBot ×3 | 96 | HHE first 64.58%, average rank 1.542, pairwise better 72/96 (75.00%). |
| HHE vs StrategicHeuristicBot ×3 | 16 | HHE first 18.75%, average rank 3.313; Strategic first 27.08%, rank 2.229. |
| SLD + QB + HHE + RandomBot | 96 | SLD 54.17%, QB 38.54%, HHE 14.58%, Random 1.04% first place. |
| SLD + QB + HHE + Strategic | 96 | Strategic 86.46%, SLD 9.38%, QB 3.13%, HHE 1.04% first place. |
| SLD + QB + HHE + D0 | 96 | SLD 54.17%, HHE 17.71%, QB 17.71%, D0 10.42% first place. |

HHE status: **CALIBRATED** as an isolated deterministic Expert Bot implementation, not as a champion. Its expected weakness against StrategicHeuristicBot is recorded rather than hidden.

### Colonist and game-pace effect

The calibration suite's pace summary shows HHE-specific Hacienda/Hospice actions are operational rather than dead code:

- HHE vs Random: 16.458 average rounds, colonist supply depleted in 96/96 games, 3.031 Hacienda extra-tile events/game and 4.677 Hospice applications/game.
- HHE vs Strategic: 13.313 average rounds, colonist supply depleted in 11/16 games, 2.250 Hacienda events/game and 2.563 Hospice applications/game.
- SLD/QB/HHE/Random: 14.771 average rounds and 93/96 games with colonist depletion.
- SLD/QB/HHE/Strategic: 13.604 average rounds and 83/96 games with colonist depletion.

### Local battle reports

Track A report samples (8): `runs/game_reports/stage_e2_diagnosis/`
Track B report samples (5): `runs/game_reports/expert_bots_v2/`
Calibration machine-readable results: `runs/expert_bot_calibration/v2/`

All JSON/Markdown battle reports were replay-validated: 13/13 `fields=PASS state_hash=PASS`. They are local only and Git ignored.

## Validation and test evidence

- `python scripts/validate_stage_e2.py ...`: PASS; seed namespace, checkpoint identity, same-seed state/result digest, divergence deterministic rerun, and 8 Track A Markdown/JSON reports.
- `python -m pytest -q`: **157 passed**.
- `ruff check .`: PASS.
- `python -m compileall -q src scripts tests`: PASS.
- Targeted mypy on 10 changed source/script files: PASS.
- `python scripts/play_random_games.py --games 1000 --seed 45000`: PASS; 266,900 decisions.
- `python scripts/validate_cross_process_replay.py --games 4 --seed 46000`: PASS; 8 configurations, digest SHA-256.
- 13 battle reports through `scripts/validate_replays.py`: PASS.
- `python scripts/benchmark_env.py --games 32`: 127.04 games/s, 32,546.26 decisions/s, mean 256.19 decisions/game, p50 0.007457 s, p95 0.010192 s/game. RSS was unavailable because `psutil` is not installed.

## Final required fields

No training performed: **YES**
Official champion: **D0**
HHE: **CALIBRATED**
Hacienda + Hospice rule: **PASS**
Expert Bots used in PPO training: **NO**
Battle reports: **LOCAL ONLY / GIT IGNORED**

### Git handoff

- Branch: `diagnosis/ppo-stage-e2-behavior-expertbots-v2`
- Base commit: `b3c105e docs: finalize Stage E1 git handoff`
- Stage E.2 commits:
  - `f1dbafb feat: add Stage E2 behavior diagnosis pipeline`
  - `35ab2bf feat: add HHE Expert Bot v2 behavior`
  - `eb195b9 feat: add Expert Bot pool v2 calibration`
  - final report commit: this report file
- `main` was not modified, merged, tagged, reset, rebased, or force-pushed.
- The 07–13 prompt files remain user-owned untracked files and were not staged.
- `runs/`, checkpoints, replay logs, calibration artifacts, and battle reports remain ignored and uncommitted.
- Push: normal push of this development branch is the final handoff action; no force push.

### Prompt and report archive

- Prompt used: `prompts/13_PPO_STAGE_E2_BEHAVIOR_DIAGNOSIS_EXPERT_BOT_POOL_V2_PROMPT.md` (already archived; not duplicated).
- Report created: `reports/16_PPO_STAGE_E2_BEHAVIOR_DIAGNOSIS_EXPERT_BOT_POOL_V2_REPORT.md`.

## Next readiness

Stage E.2 diagnosis is complete and the evidence is ready for a subsequent repair-design prompt. The next prompt should address SSS retention and role/conversion diagnostics first; it should not promote HHE/SLD/QB into PPO training without a separately approved protocol.
