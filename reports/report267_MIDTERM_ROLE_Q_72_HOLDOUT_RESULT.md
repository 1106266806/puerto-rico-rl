# 四人《波多黎各》选角价值模型留出结果

2026 年 11 月 25 日，北京时间 · `MIDTERM_ROLE_Q_72_01`

## 结果

**退化（`MODEL_DEGRADES`）。** 共享 Q 模型在留出根上的排序一致率为 36.8%，原 PPO 为 53.8%，固定四批短搜索为 48.2%。相对原 PPO 的差为 **−16.9 个百分点**，四项预登记比较校正后的 98.75% 区间为 **[−32.5, −2.2] 个百分点**。所选角色的平均名次奖励也下降，相关区间跨零。整局对照触发条件未满足，完整对局对照执行量为 0。模型归档供复验，采用状态为实验候选。

## 问题与数据

在同一个规则可见局面中，能否从候选角色估计冻结后续策略的期望终局回报？这是从师生建议筛选走向公开状态自主估值的动作层试验。焦点源策略、每条续局的焦点策略、原排序对照和短搜索价值头均为冻结 PPO `s0M`。模型文件 SHA256 为 `f953857d8ec575c25b8d36004677d70092e813d2efae7c1ac78485380986b639`，加载后参数指纹为 `22df11bfbc3741ccf2ddd9b07556b94c592b80fdaf9e5912fe2b4c44edaba0dd`。PPO 更新和优化器步数均为 0。 [冻结规格](../docs/midterm-role-q-72.md)

| 集合 | 源局数 | 每局角色候选 | 局面–角色组合 | 自然终局接续 |
|---|---:|---:|---:|---:|
| 训练 | 48 | 4–7 | 273 | 1,092 |
| 盲留出 | 24 | 4–7 | 129 | 516 |
| 正式合计 | 72 | 4–7 | 402 | 1,608 |
| 独立资格 | 4 | 4–6 | 21 | 84 |

- S 桌为三名 Strategic，E 桌为 SLD_v3、QB_v3、HHE_v3。M1 桌为两名 Strategic 与一名 Random，M2 桌为 Strategic、SLD_v3、QB_v3。四桌各有 12 个训练根、6 个留出根、1 个资格根。根按来源对局预分组，源局各取第 2、5 或 8 轮的一次真实选角。焦点座位轮换，混合桌按清单轮换对手相对席位。
- 每根的全部合法角色各推至自然终局四次。每次重复重建一个与公共历史相容的潜在世界，各角色共用该世界、对手席位和配对随机流。不同重复另取随机流。重建通过公开的庄园板块揭示记录推导剩余牌堆构成，通过公开计分事件推导 VP。每个模拟策略取得该世界中本席的合法观察。
- 共享 Ridge 使用焦点合法观察的 14 个基础特征及 56 个角色偏置和交互项，正则化系数为 4。每个训练根的总权重为 1，各合法角色分摊。根种子和对手桌型用于派发与归组，拟合标签全部来自终局回报。模型、预处理和三套预测先双盘封存，再派发留出真值。封存指纹为 `ee3bed8f48c95efc1e717e07adb82e43f29afb132d7df7ba2c5a47396a8979b6`。 [封存预测](F:/PuertoRicoArtifactBackup/MIDTERM_ROLE_Q_72_01/main/holdout-predictions/data.json)
- 原策略按合法角色 logits 排序。短搜索对同一批根和候选执行 96 个完整批次，共 516 条短推演，采用独立世界和随机流。该留出集的短推演全部以冻结价值头评分。短搜索从固定公开先验抽取对手，留出真值在定义的四桌内生成。三种方法的并列都按动作 ID 从小到大选。
- Report211–213 的 192 个旧根、4,168 条旧接续，以及中期 E6、P3 和 3 秒搜索结果是背景与组件来源。上表统计本窗口新采样的根与接续。 [旧选角结果](report211_EXPERT_POOL_ROLE_VALUE_FINAL_REPORT.md) · [本次执行 Prompt](F:/puertorico/prompts/prompt195_MIDTERM_ROLE_Q_72_EXECUTION.md) · [规划报告](F:/puertorico/reports/report266_MIDTERM_ROLE_Q_72_EXECUTION_PLAN.md)

## 留出结果

排序按可区分候选对比较，每个有可比对的源局等权。真值并列的对不计排序分母，预测并列得半分。24 根中 20 根至少有一个可比较对，4 根的所有候选名次奖励并列。根等权候选对覆盖率为 **62.5%**，逐对合计为 **195/298**。选择指标使用全部 24 根，取每种方法选中角色的四次参考终局均值。

| 方法 | 排序一致率 | 所选角色名次奖励 | 第一名份额 | 所选角色 VP 分差 |
|---|---:|---:|---:|---:|
| 共享 Q | 36.8% | 0.681 | 65.6% | +3.88 |
| 原 PPO | 53.8% | 0.792 | 79.2% | +7.18 |
| 固定四批 PPO 短搜索 | 48.2% | 0.726 | 72.9% | +5.44 |

名次奖励采用引擎现行 `terminal_rank`。对从零开始的名次组索引 `i` 和总组数 `K`，公式为 `1 - 2i/(K - 1)`，单一名次组取 1。第一名份额为并列第一时平分 1。VP 分差为焦点终局 VP 减另外三家中最高 VP。以下配对差均为共享 Q 减对照，区间使用按桌分层、整根重抽样的 10,000 次百分位 bootstrap。

| 配对指标 | 相对原 PPO 点差与 95% 区间 | 相对短搜索点差与 95% 区间 |
|---|---:|---:|
| 排序一致率（百分点） | −16.9 [−28.9, −5.3] | −11.4 [−26.0, +4.2] |
| 名次奖励 | −0.111 [−0.257, +0.021] | −0.045 [−0.205, +0.118] |
| 第一名份额（百分点） | −13.5 [−25.0, −2.1] | −7.3 [−20.8, +6.3] |
| VP 分差 | −3.30 [−5.34, −1.29] | −1.56 [−4.07, +0.84] |

预登记的整局触发要求对两项对照各达到排序 +5 个百分点和名次奖励 +0.03，四项 98.75% 区间下界均大于零，同时逐桌名次奖励退化不超过 0.10。四项正向比较都未通过，M1 相对原 PPO 的名次奖励差为 −0.278。相对原 PPO 的排序下降达到预登记退化阈值。相对短搜索的两个主要指标区间跨零。 [完整留出数据与区间](F:/PuertoRicoArtifactBackup/MIDTERM_ROLE_Q_72_01/main/summary/data.json)

### 逐桌

每格依次列共享 Q、原 PPO、短搜索。每桌选择收益使用 6 根，排序使用表中可比根。

| 桌型 | 排序可比根 | 根等权对覆盖 | 排序一致率 | 名次奖励 | VP 分差 |
|---|---:|---:|---|---|---|
| S | 5/6 | 61.7% | 53.8% / 67.1% / 44.5% | 0.944 / 0.944 / 0.750 | +8.88 / +9.08 / +7.83 |
| E | 5/6 | 53.0% | 33.2% / 55.1% / 49.4% | 0.639 / 0.750 / 0.764 | +2.92 / +5.17 / +4.38 |
| M1 | 6/6 | 81.0% | 37.9% / 54.6% / 35.1% | 0.611 / 0.889 / 0.667 | +1.71 / +10.42 / +4.29 |
| M2 | 4/6 | 54.3% | 18.5% / 34.2% / 71.1% | 0.528 / 0.583 / 0.722 | +2.00 / +4.04 / +5.25 |

### 参考终局的 2+2 稳定性

每根把四次重复按预定顺序拆成两半。用一半的平均回报给另一半可区分的候选对排序，两个方向的一致率分别是 **69.2%**（95% 区间 [61.0%, 76.9%]）和 **68.8%**（[59.6%, 78.3%]），根等权对覆盖为 49.0% 和 48.9%。两半最高候选集合在 91.7% 的根上至少相交，集合完全相同为 45.8%，按固定规则打破并列后同选为 62.5%。M1 的两半排序一致率约为 49.5% 和 50.3%，每个候选四次接续的参考精度是本轮的主要限制之一。

### 可在汇报中展示的同根例子

按清单取第一个留出根 `holdout-S-00`。第 2 轮，焦点座位为 0，有六个合法角色。Q 选 Prospector，原 PPO 选 Builder，短搜索选 Captain。以下一行对应同一角色在四个配对世界里的终局平均值。

| 合法角色 | Q 预测 | 四次终局名次奖励均值 | VP 分差均值 |
|---|---:|---:|---:|
| Mayor | 0.812 | 0.833 | +5.50 |
| Builder | 0.786 | 0.833 | +9.00 |
| Craftsman | 0.521 | 1.000 | +10.25 |
| Trader | 0.619 | 1.000 | +6.00 |
| Captain | 0.760 | 0.833 | +10.75 |
| Prospector | 0.832 | 0.667 | +3.00 |

## 可直接上 pre

**中文**　我们测试能否仅凭玩家可见信息，提前比较四人《波多黎各》的合法角色。72 个新源局分为 48 个训练根和 24 个盲留出根，共生成 1,608 条配对终局接续。在 20 个可比较留出根上，共享 Q、原 PPO 和短搜索的排序一致率分别为 36.8%、53.8% 和 48.2%。Q 相对原 PPO 下降 16.9 个百分点（98.75% 区间 [−32.5, −2.2]）。单角色真值来自四次接续，结论限于四种已见桌型中的新局面和一次选角。持续改选、陌生对手与熟练玩家同桌仍需独立证据。

**English**　We asked whether player-visible information could predict which legal role would pay off in four-player Puerto Rico. We generated 1,608 paired terminal continuations from 72 new source games, using 48 for fitting and 24 for a blind holdout. Across 20 holdout positions with distinguishable role pairs, pairwise agreement was 36.8% for shared Q, 53.8% for frozen PPO, and 48.2% for short search. Q trailed frozen PPO by 16.9 percentage points (98.75% interval [−32.5, −2.2]). Each role had four reference continuations. This evaluates a single role decision in new games with four known table configurations. Repeated interventions, unfamiliar opponents, and play against experienced humans require separate evidence.

## 执行与复现

- 工作树为 `F:\puertorico\runs\midterm_pre_20261127\worktrees\search`，实验代码冻结于 `f36aad627501b0c988a70539f0e23c1716e84138`，基准为 `3d244a6`。两名子代理分别负责采集、配对终局与双盘恢复，以及盲划分、基线与统计。主窗口集成、派发和核验。
- 控制器 PID `12192`。真实资格进程在 F 盘内容寻址收据写成、D 盘提交指针写入前按计划退出（代码 77）。后续进程由 F 证据恢复同一重复，四桌 16 批、84 条终局的冷回放全部通过。21:35:34 首个正式 worker PID `49488` 派发，耗时 10.51 秒。21:56:26 封存后开始留出终局，22:05 正式控制器以 0 退出。22:04 心跳抽查 21/24 根留出真值，双盘收据一致，主机可用内存 13.93 GiB，C/D/F 空间均达标。全程一个受原生 Job 约束的单线程 CPU worker。 [资格验收](D:/PuertoRicoArtifacts/MIDTERM_ROLE_Q_72_01/main/qualification-pass/data.json) · [首个正式单元](D:/PuertoRicoArtifacts/MIDTERM_ROLE_Q_72_01/control/native/train-000-1795613734448092200.json)
- 结果、源局、配对场景、逐角色动作序列、冻结模型和各阶段收据均保存在独立 D/F 资产根中。F 盘实际备份位于 `F:\puertorico\PuertoRicoArtifactBackup`，链接使用既有兼容入口。manifest 的两盘 SHA256 为 `90417a0bccd67723cac71696b13b26e313c914503f9a015435d92e2ceed7998d`。 [D 盘 manifest](D:/PuertoRicoArtifacts/MIDTERM_ROLE_Q_72_01/control/manifest.json) · [F 盘 manifest](F:/PuertoRicoArtifactBackup/MIDTERM_ROLE_Q_72_01/control/manifest.json) · [F 盘模型](F:/PuertoRicoArtifactBackup/MIDTERM_ROLE_Q_72_01/main/model/data.json)
- 22:14:58 独立复验通过。共核对 528 份双盘事务收据和 103 份原生单元收据，确认 304 个配对世界的种子唯一。从 F 盘逐条冷回放 1,692 条续局，重新计算 24 根上的两项基线、拟合模型、还原封存预测并重算留出统计。两次独立主机快照确认全部 208 条登记进程身份已退出，控制锁可重新取得。首次复验在末尾比较 Python 整数动作键与 JSON 字符串键时退出。校正为比较规范 JSON 字节后，复算摘要逐字节一致。正式摘要 SHA256 为 `05b20b663617d038539281d09fb0aeb91bcb9a9d7f11797241cef5541ea2d2d8`。 [D 盘复验](D:/PuertoRicoArtifacts/MIDTERM_ROLE_Q_72_01/control/independent-audit-1795616098755266300.json) · [F 盘复验](F:/PuertoRicoArtifactBackup/MIDTERM_ROLE_Q_72_01/control/independent-audit-1795616098755266300.json)
- 有限搜索与新评测的相关测试 31 项通过，改动模块通过 Ruff 和 mypy。使用 [独立复验入口](../scripts/verify_midterm_role_q.py) 可从 F 盘重算模型和统计，并用 `--cold-replay` 验证源局、终局轨迹和两项基线。

在实验工作树中执行的复验命令如下。

```powershell
$env:PYTHONPATH = "$pwd\src;$pwd"
python -B -m scripts.verify_midterm_role_q 'D:/PuertoRicoArtifacts/MIDTERM_ROLE_Q_72_01/control/manifest.json' 90417a0bccd67723cac71696b13b26e313c914503f9a015435d92e2ceed7998d --cold-replay
```
