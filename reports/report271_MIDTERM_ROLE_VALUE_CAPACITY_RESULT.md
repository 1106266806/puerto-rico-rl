# MIDTERM_ROLE_VALUE_CAPACITY_01｜相同训练数据下的非线性选角对照

**结论。** 144 个新盲测源局中，单隐层非线性模型减冻结 Ridge 的平均终局名次奖励为 **+0.00116**，双侧 95% 源局配对区间为 **[−0.01649, +0.01939]**。本次独立检验未显示非线性模型带来选角收益。两法在 119/144 局（82.6%）选择相同角色。

本轮固定冻结 Ridge 的 256 个 TRAIN 源局、2,048 个配对世界、11,104 条终局记录、1,388 个合法源局–角色组合和 25,824 个同世界角色对。逐根比对合法观察和八个世界的标签摘要，包含规模实验按原种子恢复的训练根。实际训练仅使用 70 维公开特征及合法动作编码。目标是同一世界两个角色的终局名次奖励差。各源局等权，根内角色对与重复等权。

## 拟合与资格

单隐层共享评分器采用 32 个 tanh 单元、无输出偏置、固定种子 `760500001`。CPU 单线程、float64、全批 Adam，学习率 0.01。256 根按桌与焦点座位分层为四折，每折 192 根拟合、64 根预测。各折预处理只用本折拟合根，所有训练根各获一次折外预测。选择最小折外角色差 MSE，随后按唯一选定参数和同一初始化在全部训练根拟合。

| 权重 L2 | 训练轮次 | 折外配对 MSE | 折外所选动作名次奖励 |
| --- | ---: | ---: | ---: |
| 0.001 | 32 | 0.356284 | 0.659342 |
| 0.001 | 64 | 0.373722 | 0.650716 |
| 0.001 | 128 | 0.416610 | 0.664062 |
| 0.01 | 32 | 0.352255 | 0.657064 |
| **0.01** | **64** | **0.351878** | **0.667969** |
| 0.01 | 128 | 0.355711 | 0.669922 |

最终候选训练 MSE 为 0.338027。折外所选收益用于描述，调参规则按配对 MSE 选择。上述结果来自 TRAIN 数据。Ridge 参照为原 256 根冻结权重，PPO 参照为冻结 `s0M`。

四桌资格独立完成 32 个世界和 40 条自然终局续局。首个资格任务在 F 盘提交配对后、D 指针发布前预期退出，续接恢复同一标签 SHA。四桌每个重复均通过仅从 F 盘的行动轨迹冷回放。

## 盲测与范围

正式 144 根如期完成，共 1,152 个配对世界和 2,048 条自然终局续局。两盘最晚封存指针为北京时间 15:58:13.522，首个正式标签原生进程创建于 15:58:14.167，原生任务票据绑定相同预测封存 SHA。首个正式根 `capacity-holdout-S-00/0` 在同一世界比较非线性 ID 4、Ridge ID 1 和 PPO ID 2。

| 策略 | 平均终局名次奖励 | 第一名份额 | 平均 VP 分差 |
| --- | ---: | ---: | ---: |
| 单隐层非线性 | 0.69763 | 0.68533 | +4.31597 |
| 冻结 256 根 Ridge | 0.69647 | 0.68967 | +4.41319 |
| 冻结 PPO | 0.67940 | 0.65538 | +4.38715 |

| 源局配对的名次奖励差 | 根数 | 均值 | 双侧 95% 区间 |
| --- | ---: | ---: | ---: |
| 非线性减 Ridge，唯一主比较 | 144 | +0.00116 | [−0.01649, +0.01939] |
| 非线性减 PPO | 144 | +0.01823 | [−0.03531, +0.07002] |
| Ridge 减 PPO | 144 | +0.01707 | [−0.03733, +0.06944] |
| 非线性减 Ridge，两法分歧子集 | 25 | +0.00667 | [−0.09722, +0.11508] |
| 非线性减 PPO，两法分歧子集 | 92 | +0.02853 | [−0.05528, +0.11066] |

非线性相对 PPO 的角色改变率为 92/144（63.9%）。非线性减 Ridge 的 VP 分差为 −0.09722，95% 区间 [−0.52693, +0.34635]，第一名份额差为 −0.00434，95% 区间 [−0.01997, +0.00955]。相对 PPO 的 +0.05 实用标准未达到。分歧子集、分桌和其他指标作描述性比较。

| 桌型 | 盲测根 | 非线性与 Ridge 分歧根 | 非线性减 Ridge 名次奖励 | 非线性减 PPO 名次奖励 |
| --- | ---: | ---: | ---: | ---: |
| S | 36 | 6 | −0.01042 | −0.05324 |
| E | 36 | 7 | −0.00463 | +0.08333 |
| M1 | 36 | 3 | −0.01157 | −0.01620 |
| M2 | 36 | 9 | +0.03125 | +0.05903 |

预登记盲测为 144 个新源局，四桌各 36，每种轮次与焦点座位组合每桌各三局。全部三法预测和首选去重集合提交双盘后才准入正式真值。每个候选八次固定世界配对续局。主终点采用全源局等权的非线性减 Ridge 所选角色名次奖励，10,000 次按桌分层整源局重采样的双侧 95% 区间。结论限于固定训练数据和初始化下的单次选角。

## 保全凭证

冻结提交 `8909b2ed90bfce3c28e242cb79dcabd63d5537f2`。控制器 PID `39908`。竞争进程期间沿用 10/6 GiB 可用内存保护和三盘保护。科学截止为北京时间 2026-11-26 19:40，最终硬截止为 20:00。

控制器在内存不足时等待，资源恢复后完成封存和盲测，16:46 正常退出。独立进程快照确认 604 个已登记进程身份均退出。训练索引从冻结 Ridge 的原始 TRAIN 收据重建，拟合前处理参数与冻结 Ridge 一致。F 盘正式摘要与原发布结果逐字节一致，另有八个正式配对世界通过冷回放。

D/F 资产根为 `D:/PuertoRicoArtifacts/MIDTERM_ROLE_VALUE_CAPACITY_01` 与 `F:/PuertoRicoArtifactBackup/MIDTERM_ROLE_VALUE_CAPACITY_01`。

| 双盘资产相对路径 | 字节 SHA256 |
| --- | --- |
| `control/manifest.json` | `f166453f8899073c0144396a0a62a678cb14ea3b0a2ec78caa10e6d98fe905a2` |
| `main/training-index/data.json` | `e8659af9ba202bc0683aac406e4a3dfeda1c95a8d027770368b395e8c5aa262e` |
| `main/cv-selection/data.json` | `17ef8018e63fcbbb0f708cd0d1a4a8feebb68465f511954706c4db61e9cede63` |
| `main/model/data.json` | `6b18aed51ed366a7b917ab9fc41d7ddef8a563653c181884e1bedca2ea4331fc` |
| `main/label-runs/QUAL/capacity-qual-S-00/0/data.json` | `b3ba23fe6eb7d02a9e9a8d52e0deae15152aea08a99bda4c7b7f0e2567afa7b0` |
| `main/holdout-predictions/data.json` | `0cf9e695179c656b32ac5d6c6ae2525f0d1b104cecaba2975d2a2feb5b870d52` |
| `main/label-runs/HOLDOUT/capacity-holdout-S-00/0/data.json` | `3caecfd64da2fe53b1e29a3040d1e73500094e8432b7d4129e9850e9727d9c0b` |
| `main/summary/data.json` | `8577ff3e6f5c195cb1e017b58b870259767ecade54350bae15adc5d65ad597f2` |
| `control/outcome-reconstruction-1795682854825809600.json` | `f1ceb05221f8069da0c692ce46d5faee506a69f093d9b383bf07fbb5adac24cb` |

科学预测封存 SHA 为 `6667add8de6b88d7ed3a45e4af71bfca8530baf56a5b933f806e05a3cab7683c`。冻结非线性对象 SHA 为 `5b3219f8a6786843ce5b169c0fae22ad042aa4b1356fe9b41a7fe51d2160e060`。冻结 Ridge 对象 SHA 为 `086e8ddfbbb6145c21c753cd7bd34ea64caf9e2c2c7e3b6bd32ec85d298aba6b`。完整设计见[执行档案](../prompts/prompt199_MIDTERM_ROLE_VALUE_CAPACITY_EXECUTION.md)和[独立验收规格](../docs/midterm-role-value-capacity-eval.md)。

## 中期汇报可用表述

**中文。** 我们在完全相同的 256 个训练源局和配对名次奖励目标上比较一个单隐层非线性评分器与已有的 Ridge。在 144 个新盲测源局中，非线性模型相对 Ridge 的所选角色平均终局名次奖励差为 +0.0012，95% 区间 [−0.0165, +0.0194]，两法在 82.6% 的局面选择相同角色。本次固定训练与模型设定没有显示非线性带来的单次选角收益。

**English.** We compared a one-hidden-layer role-value model with frozen ridge regression using the same 256 training games and paired terminal rank-reward targets. In 144 new blind source games, the nonlinear model changed mean selected-action reward by +0.0012, with a 95% paired interval of [−0.0165, +0.0194]. The two models selected the same role in 82.6% of games. The trial found no evidence of improved single-role choice under this fixed training set and initialization.
