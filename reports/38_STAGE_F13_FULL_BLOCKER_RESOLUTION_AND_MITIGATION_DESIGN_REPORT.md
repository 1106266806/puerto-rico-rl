# Stage F13 Full Blocker Resolution and Mitigation Design Report

## 结论

Prompt 35 的冻结设计与诊断已完成，结果为 `READY_FOR_F14_EXECUTION`。

本轮没有执行 PPO 训练、`optimizer.step()`、参数更新、奖励/网络/课程修改，也没有生成新 checkpoint。下一步只有在用户明确执行 F14 时，才允许进入 C11 vanilla 与 C11 G1 的正式训练对照。

## Provenance contract

F13 使用 F4 scheduler 在采样时写入的 native bucket，不根据 composition 名称反推来源：

| Native F4 bucket | F13 set |
| --- | --- |
| `ANCHOR_HISTORICAL` | `CONTROL_RETENTION_SET` |
| `STRATEGIC_DUAL` | `CONTROL_RETENTION_SET` |
| `EXPERT_CONTROL` | `CONTROL_RETENTION_SET` |
| `MIXED_STRATEGIC_EXPERT` | `MIXED_SET` |
| `CONVERSION_CHALLENGE` | `OTHER_SET` |

每行恰有一个 `source_bucket_id`、`source_composition_id` 和 `source_set_id`。重叠 composition 不会被反推或双计数。四个 milestone 各使用 8 个独立 seed、每 seed 连续 4096 collector steps（每个 milestone 131072 行完整数据），并保留 episode、seat、公开 observation digest、输入、action mask、action、old log-probability、value、reward、done、GAE、return 与 unit sample-weight 记录。

完整机器可读结果：[stage_f13_full_design.json](../runs/strategy_diagnostics/stage_f13/stage_f13_full_design.json)。

## Frozen collection and diagnostics

| C11 milestone | Control / Mixed / Other share | Determinism | G1 median overhead / p90 | Signals |
| ---: | ---: | --- | ---: | --- |
| 1.325M | 55.22% / 32.23% / 12.55% | PASS | 1.86x / 1.93x | none |
| 1.350M | 52.65% / 34.90% / 12.45% | PASS | 1.90x / 1.93x | none |
| 1.375M | 57.44% / 29.49% / 13.07% | PASS | 1.89x / 1.96x | none |
| 1.400M | 55.70% / 31.94% / 12.36% | PASS | 1.90x / 1.94x | none |

每个 milestone 均完成至少 32 个 update-like batches，并满足至少 16 个非冲突 identity batch。参数分区为 shared trunk、policy head、value head；G1 只作用于 shared trunk，两个 head 保持 vanilla 梯度，实测 head 最大绝对差为 0。

关键观察：

- vanilla group gradient 按实际 sample mass 重构 full vanilla gradient；数值误差保持在冻结诊断的浮点容差内；
- conflict fraction 为 28.1%–50.0%，但 projected mixed retention 最低为 0.765，未达到 `MIXED_SIGNAL_COLLAPSE_RISK`；
- distortion 最大值为 0.248，未超过 25% batch 触发比例；
- mixed first-order proxy ascent fraction 为 3.1%–12.5%，未触发 objective-reversal blocker；
- 性能 warmup 20、重复 20 次，所有 milestone 满足 median ≤ 2.0x 且 p90 ≤ 2.5x；
- 同 seed + 同 scheduler state 的 provenance、公开 observation、输入、mask、action、value、scheduler snapshot digest 均重复一致；
- protected checkpoint hashes unchanged，模型参数 digest before/after unchanged。

## PPO weighting audit

审计现有 `PPOUpdater.update` 得到：sample weighting 是 uniform sample mean；没有显式 per-sample weight；advantage 在 flattened rollout 上统一标准化后进入 minibatch；现有 gradient clipping 位于 backward 之后、Adam step 之前；当前没有 AMP。G1 设计因此使用实际 sample mass 加权，禁止三个 set 等权平均。

缺少 control 或 mixed group 时，G1 update 明确 fallback 到该 update 的 vanilla aggregation，不跨 update 缓存梯度。

## F14 design prepared

- V2 决策：`RERUN_V2`，避免把 F11 V2 的可复用性当成未经证明的事实；
- arms：`C11_VANILLA` 与 `C11_G1`；两者从同一 D0/Adam state-transfer policy 开始；
- milestones：1.325M、1.350M、1.375M、1.400M；
- 先做 G1 vs C11 vanilla，再做 G1 vs V2，最后做 G1 vs D0；保留 M1–M13 与 paired seed/seat protocol；
- representation pass 后才允许 formal holdout：每模型 4000 局、balanced seats、1000 次 seed-cluster bootstrap；
- 新 namespace 已预留：`F14_TRAIN`、`F14_MILESTONE`、`F14_HOLDOUT`、`F14_RECOVERY`、`F14_DETERMINISM`、`F14_BOOTSTRAP`、`F14_FIXED_PREFIX`、`F14_PAIRED`。

## 代码与验证

新增 provenance/G1 contract、冻结诊断 collector、梯度重构与 projection tests；未修改游戏规则、reward、C11 observation/PCA、F4/F10 scheduler、opponent registry 或 PPO hyperparameters。

本轮相关 commits：

- `c53f169` `feat: add provenance-aware F13 mitigation contract`
- `cdd30c9` `test: validate vanilla gradient reconstruction`
- `f89330d` `test: validate G1 projection invariants`
- `f3a4ea1` `perf: validate G1 frozen overhead`

诊断脚本：[run_stage_f13_full_design.py](../scripts/run_stage_f13_full_design.py)。

