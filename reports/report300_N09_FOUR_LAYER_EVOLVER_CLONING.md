# 四层 Transformer 能从随机 Evolver 的选角中学到什么？

2026-12-15 · [训练与验收方案](../prompts/prompt227_N09_FOUR_LAYER_EVOLVER_CLONING.md) · [示范对局来源](report299_N09_RANDOM_EVOLVER_PILOT.md) · [逐轮与逐对统计](evidence/report300_clone.json) · [期末报告材料](report297_FINAL_PROJECT_RESEARCH_EVIDENCE.md)

**四层网络在验证集上复现了 55.32% 的 Evolver 选角。把它接到 N09_P 上后，24 对新对局的平均名次改善为 0.000，95% 配对区间为 [−0.250, +0.250]。** 24 局里每局都至少改选了一次，平均得分反而低 2.21 VP。未达到扩测条件，保留原策略。

![验证损失、选角一致率与配对终局结果](evidence/report300_clone.svg)

## 一、为何改变训练目标

[上一轮四层模型](report298_ROLE_DATA_SCALE_RESULT.md)预测候选角色相对原角色的名次收益，超过 +0.10 名才改选。最大档仅在 93/768 个盲测局面改选。[随机对手补测](report299_N09_RANDOM_EVOLVER_PILOT.md)显示 N09_P 经常落后于随机 Evolver。这轮直接学习三位对手在其自身棋盘上选择了哪个角色，考察能否把这种选择迁移给 N09_P。没有额外跑强化学习、自博弈或生成反事实标签。

### 数据与模型

- 复用 64 局的语义动作重放，按整局分为训练 52 局（索引 0–51，每个原焦点席 13 局）和验证 12 局（52–63，每席 3 局）。分别得到 2,478 和 555 条对手选角示范。不使用原焦点玩家的动作做标签。包含获胜和失利的对手，各条示范等权。原 64 局自此属于模型开发资料。
- 在动作执行前取该对手规则可见的观察。每个局面含四个玩家、公共区、七个角色和三艘船，共 15 个实体，每实体 159 维。屏蔽旧模型的角色选择、分数及其存在标记。没有输入隐藏牌序、对手秘密 VP、策略行号、随机种子或终局信息。
- 4 层 Transformer，宽 64，4 头，前馈层 128，层归一化在子层前，dropout 为零，152,449 个参数。每个合法角色参与掩码交叉熵，推理时挑分数最高的合法角色，稳定动作 ID 破平手。选角没有跳过。建造含跳过、市长、选地及其余阶段原样使用 N09_P。
- 单次初始化 20261215，GPU FP32，AdamW 学习率 0.0005、权重衰减 0.01、梯度范数上限 1。每轮全量重排，批量 64，保留尾批。24 轮共 936 次更新、59,472 条样本呈现。以验证集交叉熵最低选取第 24 轮，随后冻结并在 CPU 上重新载入核对。

| 轮次 | 训练交叉熵 | 验证交叉熵 | 验证一致次数 / 555 |
|---:|---:|---:|---:|
| 1 | 1.657 | 1.551 | 210 |
| 8 | 1.274 | 1.286 | 273 |
| 16 | 1.139 | 1.209 | 299 |
| 24 | 0.951 | 1.126 | 307 |

只选合法角色中累积金币最多的一张，按动作 ID 破平手，验证命中 231/555（41.62%）。四层模型高 13.69 个百分点。验证集参与了选轮次，不能当作独立泛化测试。两种方法的命中率都衡量预测示范动作的能力。

## 二、新对手整局对照

24 个全新场景，每个焦点席 6 个。每个场景共用游戏种子、焦点席、对手策略行和随机流初值。A 沿用 N09_P，B 仅在选角时使用冻结网络。每个场景两局，在首次分歧后各自推进至自然终局。复用新版 UI 分支 0cbc8be 的 Evolver 1.52 适配器与课程 Basic Game 四人 v2 规则。抽样允许重复策略行，测试检验新对局及新随机流下的表现，未要求每个对手的策略行都从未出现。

| 指标 | A · 原 N09_P | B · 四层选角 |
|---|---:|---:|
| 第一 / 第二 / 第三 / 第四（局） | 0 / 2 / 7 / 15 | 0 / 1 / 9 / 14 |
| 平均名次 | 3.542 | 3.542 |
| 分摊首位率 | 0/24 | 0/24 |
| 平均 VP | 35.21 | 33.00 |
| 相对三家平均 VP 差 | −9.50 | −11.46 |

主指标为 A 名次减 B 名次。每席独立有放回重抽 6 对，合并后计算均值，10,000 次，随机种子 20261215。线性双侧 95% 百分位区间为 [−0.250, +0.250]。事先约定均值至少 +0.10 名且区间下界大于零才扩测，两项均未达。样本仅 24 对，区间仍覆盖有实际意义的正负变化，也没有包含重训的波动。

**能否用改选太少解释？** B 经历 373 次选角，在同一局面询问原策略后发现有 249 次选择不同（66.76%）。24 局都至少改选一次。终局有 2 局进步一名、1 局进步两名、4 局退步一名、17 局名次相同。总共上升四个名次，恰好抵消下降的四个名次。按 VP 看，8 局提高、2 局持平、14 局下降。这些数据描述整局干预，无法将一局的胜负归因到某一次改选。

**结论边界。** 示范者可能依据后续建造、生产和出货计划选角，而新网络选完角色后由 N09_P 执行后续决策。两者能否配合值得单独检验。当前没有比较不同层数、单独改变训练目标或逐次重放替代选择，无法确定是哪一项限制了收益。

## 三、英文结果段落

We trained a four-layer Transformer to imitate 2,478 role choices made by randomly sampled Evolver opponents in 52 games. On 555 choices from 12 validation games, the selected checkpoint matched 55.3% of demonstrations, compared with 41.6% for choosing the role with the largest coin bonus. In 24 new paired scenarios, substituting the learned role selector changed 249 of 373 decisions relative to the parent policy on the same states. Mean finish was 3.54 for both policies (paired rank gain 0.00, 95% bootstrap interval [−0.25, 0.25]). Neither policy won a game. The learned selector frequently changed play, but we found no improvement in mean finish when the parent policy handled all subsequent phases.

## 四、复现和保存

- [训练脚本](../scripts/n09_evolver_clone.py)提交 1e3c965。[配对脚本](../scripts/n09_evolver_clone_match.py)与[统计复核](../scripts/n09_evolver_clone_stats.py)提交 425eaf5。训练后重载的第 24 轮权重 SHA-256 为 `c9bd9aa217457069268f8a04c64656efa8f1b7f761a6fcf896e298da9c7407a5`。对照前重新生成 Report299 索引 0 的历史局，核对动作、策略行、改选数、名次和终局哈希，不计入新样本。
- 训练和评测串行运行，Windows Idle，Job Object 限制为全机 CPU 的 1%，数值库单线程。GPU 训练峰值张量分配约 112 MiB，不包含 CUDA 上下文。整局对照用 CPU。48 局全部核对策略行、终局分数、名次及重放哈希。24 轮模型均已核对两盘内容，未修改模拟器或替换现有策略。
- 主数据和独立备份分别在 D:/PuertoRicoArtifacts 和 F:/puertorico/PuertoRicoArtifactBackup 下的 N09_RANDOM_EVOLVER_ROLE_CLONE_01。运行 `scripts/n09_evolver_clone_stats.py` 可复核已有对局，运行[绘图脚本](../scripts/n09_evolver_clone_plot.py)可从摘要重建图。模型与原始回放仅在本地保存。
