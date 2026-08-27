# PPO Stage E Limited Self-Play Report

日期：2026-08-27
协议：`ppo_stage_e_limited_self_play_v1`
Prompt：`prompts/11_PPO_STAGE_E_LIMITED_SELF_PLAY_PROMPT.md`

## 结论

Stage E 本轮结果：**PARTIAL PASS / DO NOT PROMOTE**。

E1 的受限 self-play 训练、checkpoint、评测、恢复与确定性验证均完成；但 E1 promotion gate 未通过，因此按 Prompt 立即停止，不启动 E2/E3，不创建新的历史 snapshot，也不运行以 E_final 为前提的最终 holdout。

失败的唯一 gate 项是 strategic retention：最终 `E+SSS` 相对 D0 的 first-place rate 下降 `0.109375`，超过允许下降 `0.05`；平均名次 improvement 为 `-0.359375`，也超过允许回退 `0.25`。这表明当前 learner 对 D0 锚定对手有明显提升，但对 StrategicHeuristicBot 存在过拟合/泛化不足，不能晋级。

## 固定基线与训练身份

- 开始 checkpoint：D0
- 路径：`runs/ppo_baseline/stage_d_curriculum/phase3/resume_after_pause_1150000_to_1300000/checkpoints/step_001300000.pt`
- SHA-256：`DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90`
- 起始 global env steps：`1,300,000`
- E1 终点：`1,550,000`
- E1 正式新增 steps：`250,000`
- reward：`terminal_rank`
- policy：共享 `128-128 MLP + ReLU`，保持 action masking
- action schema：`3`
- observation schema：`2`
- ruleset：`basic-4p-v1`
- E1 终点 checkpoint：`runs/ppo_baseline/stage_e_limited_selfplay/phase_e1/checkpoints/step_001550000.pt`
- E1 终点 SHA-256：`B6E19883D48A0D13EE98F64B1FCE6CDEB2A12A82C9F8FCAEC7790104D646993C`
- 终点 update / episode cursor：`766 / 8,294`

初始历史池保持为 `D0/A/B/C`，没有 promoted snapshot。初始候选 SHA-256 绑定如下：

| ID | SHA-256 |
|---|---|
| D0 | `DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90` |
| A | `48D445D4F07E3A650372F2DB9976FCDD151F936C5F66A8F098E4828A472960CD` |
| B | `19B9FBB381AC15C3137DFBBC011B43205AFBF2C0402C9880E27313A04C26A073` |
| C | `27CF29E8891D28849B37F65D89836CC9464ADAE04E5D48E3BC5DD0B8FC60D670` |

## E1 训练与 curriculum accounting

E1 使用 8 个规定 composition、4 个 learner seat 轮换和固定训练 seed namespace。累计训练样本为 `250,000`，完成 `1,722` 个 episode；组合样本分布如下：

| Composition | Samples | Share |
|---|---:|---:|
| `D0+S+R` | 39,900 | 15.9600% |
| `D0+A+S` | 38,077 | 15.2308% |
| `D0+B+S` | 37,702 | 15.0808% |
| `D0+C+S` | 40,688 | 16.2752% |
| `D0+A+B` | 26,927 | 10.7708% |
| `D0+A+C` | 24,239 | 9.6956% |
| `D0+B+C` | 22,798 | 9.1192% |
| `A+B+C` | 19,669 | 7.8676% |

训练健康计数为：`illegal_actions=0`、`empty_mask_failures=0`、`nan_count=0`、`inf_count=0`。

## E1 milestone evaluation

每个 milestone 均使用 E1 固定验证 seeds `21000–21015`，每个协议为 16 seeds × 24 seat permutations = `384` games，并包含对应 D0 baseline。

| Added steps | Global steps | E+RRR first / rank | E+SSS first / rank | E+D0+D0+D0 first / rank | E+ABC first / rank |
|---:|---:|---:|---:|---:|---:|
| 50,000 | 1,350,000 | 0.8542 / 1.2057 | 0.0469 / 3.3750 | 0.3438 / 2.1875 | 0.9818 / 1.0234 |
| 100,000 | 1,400,000 | 0.9036 / 1.1276 | 0.0469 / 3.4062 | 0.5938 / 1.5625 | 0.9922 / 1.0078 |
| 150,000 | 1,450,000 | 0.9401 / 1.0781 | 0.0625 / 3.4219 | 0.5000 / 1.9062 | 0.9870 / 1.0130 |
| 200,000 | 1,500,000 | 0.9245 / 1.0990 | 0.0312 / 3.5000 | 0.2500 / 2.5469 | 0.9479 / 1.0677 |
| 250,000 | 1,550,000 | 0.9531 / 1.0599 | 0.0156 / 3.5625 | 0.7031 / 1.4531 | 0.9766 / 1.0260 |

最终点 D0 baseline 对照为：RRR `0.9323 / 1.0885`、SSS `0.1250 / 3.2031`、D0³ `0.2812 / 2.4062`、ABC `0.9714 / 1.0286`（格式为 first-place / average rank）。最终 gate delta：

- Anchored D0³：first `+0.421875`、rank improvement `+0.953125`、score margin `+1.593750`；三项均通过，超过至少两项的要求。
- Random RRR：first `+0.020833`、rank improvement `+0.028646`；通过 retention。
- Strategic SSS：first `-0.109375`、rank improvement `-0.359375`；**失败**。
- Historical ABC：first `+0.005208`、rank improvement `+0.002604`；通过 retention。
- learner seat rank range 最大值：`0.625`，阈值 `1.0`；通过。

最终 gate 文件：`runs/ppo_baseline/stage_e_limited_selfplay/phase_e1/eval/step_001550000/promotion_gate.json`。

## Promotion 与后续阶段

- E1 gate：`DO NOT PROMOTE`
- E1 promoted snapshot：无
- E2：未执行（E1 gate 阻断）
- E3：未执行（E1 gate 阻断）
- Stage E 正式新增总 steps：`250,000`
- E_final：不存在；没有将未通过 gate 的 learner 伪装成历史策略
- F1–F8 final holdout：未执行，因为该 holdout 要求已有通过晋级的 E_final

## Recovery 与 deterministic validation

从 E1 终点 checkpoint 各做一次相同的 `+4,096` continuation，仅用于恢复验证，不计入 E1/E2/E3 正式预算：

- Recovery A final SHA：`34A1F745A755E5608FFC9544F66B44AED97933AE4428BD69EDFC081A36BDA35A`
- Recovery B final SHA：`34A1F745A755E5608FFC9544F66B44AED97933AE4428BD69EDFC081A36BDA35A`
- 两次 optimizer state entries：`8 / 8`
- global step、update count、episode cursor、Stage E pool/curriculum state、schema 与 reward 均连续且一致
- recovery status：`PASS`
- 机器可读结果：`runs/ppo_baseline/stage_e_limited_selfplay/phase_e1/recovery_validation.json`

Determinism 复跑使用 determinism seed set `25000–25003`、`E+RRR`、masked deterministic argmax，共 `96` games；两次完整 result JSON SHA 均为：

`34AC8E69266A333E113652523D15ECA210184CFEAEA116EC966EE8FF4BC10CF7`

deterministic status：`PASS`。

## Historical policy tournament

由于没有 E1 promoted snapshot，本轮对初始 `D0/A/B/C` 进行 4-policy tournament：8 个 report seeds（`26000–26007`）× 24 permutations = `192` games。

| Policy | First-place | Average rank |
|---|---:|---:|
| D0 | 0.9792 | 1.0208 |
| A | 0.0208 | 2.0000 |
| B | 0.0000 | 3.1094 |
| C | 0.0000 | 3.5521 |

严格 pairwise graph 为 `D0>A/B/C`、`A>B/C`、`B>C`，本轮 `nontransitivity.status=NOT FOUND`，没有严格三策略 cycle。完整结果：`runs/ppo_baseline/stage_e_limited_selfplay/tournament/initial_D0_A_B_C/`。

## Battle report

代表性对局使用 `E+S+D0+A`、seed `26000`，输出仅保存在被 Git 忽略的本地目录：

- JSON：`runs/game_reports/stage_e/stage_e_e1_final_sample_26000.json`
- Markdown：`runs/game_reports/stage_e/stage_e_e1_final_sample_26000.md`
- replay validation：`PASS`
- semantic action trace：`268` actions / `649` decisions
- round-end snapshots：`17`，每个 snapshot 都包含全部 `4` 名玩家
- final scoring breakdown 包含 VP chips、building VP、large-building bonus、goods 与 doubloons
- `runs/game_reports/` 不进入 Git

## Validation commands

通过的验证包括：

- Stage E targeted pytest：`8 passed`
- full pytest：`138 passed`
- targeted Ruff：`PASS`
- Stage E targeted mypy：`Success: no issues found in 5 source files`
- `python -m compileall -q src scripts`：`PASS`
- RandomBot rollout：`1000 games / 269,603 decisions / PASS`
- cross-process replay：`16 seeds × 2 governor modes / PASS`
- battle replay：`fields=PASS state_hash=PASS`
- core benchmark：`126.62 games/s`、`33,192.90 decisions/s`
- RL benchmark：`670.00 env steps/s`
- one-click resume smoke：pause state 已无剩余 steps，安全返回 no-op

另外，正式评测中发现并修复了 `evaluate_stage_e.py` 缺少 `--baseline-checkpoint` 参数引用的问题；并补充 `scripts` 包路径配置，使既有 Stage C.5 测试可被全量 pytest 收集。

## Next readiness

当前不建议合并到 `main`，也不建议把 E1 checkpoint 放入历史策略池。下一轮应先诊断 StrategicHeuristicBot retention 失败的原因（尤其是 `E+SSS` 退化与训练组合权重），再由用户决定是否在新的开发分支运行修订后的受限 self-play。当前分支只保存 Stage E 基础设施、E1 实验记录和可复现的失败 gate 证据。
