# N08_Y 选角架构对照第二阶段结果

2026-12-10 北京时间。**阶段二完成。** MLP 与两层 Transformer 共用 768 个训练局面、4,189 条局面与角色标签，每条标签由同根四组配对世界提供。每臂完成三个复本、每复本 512 步。六个终点及共享数据均在双盘存档，冷恢复通过。本轮独立整局确认执行数为 0。[实验协议](report287_N08_Y_ROLE_TRANSFORMER_DESIGN.md) · [阶段一](report288_N08_Y_ROLE_OPPORTUNITY_SCREEN_RESULT.md) · [执行授权](../prompts/prompt217_N08_Y_ROLE_TRAINING_EXECUTION.md)

## 共享教材

96 个新种子在常规、混合两桌各轮换四席。每桌均有 128 个早期、128 个中期、128 个晚期局面。每局抽一个根，各合法角色共享四组公开信息相容的世界与对手随机流。每条标签为四次「原选角终局名次减该角色终局名次」的平均，原动作标签为零。分叉后全程沿用冻结的 N08_Y。标签独立用终局名次组复算。

| 桌型 | 局面 | 自然终局分叉 | 每个角色标签均为零的局面 | 至少一个替代角色标签为正的局面 |
| --- | ---: | ---: | ---: | ---: |
| 常规 | 384 | 8,408 | 143 | 105 |
| 混合 | 384 | 8,348 | 87 | 192 |
| 合计 | 768 | 16,756 | 230 | 297 |

共享数据 SHA-256 为 `42e2528a6dbbd210e441159deb8afe0925b04f129b31fa2e703af3b9045a8ad1`。三对同编号复本的每步抽样索引独立复算，分别逐字节相同。训练使用 CPU 单线程和确定性运算，抽样、AdamW 超参与梯度裁剪按阶段二协议执行。两臂共用 15 个实体位置、159 维输入和 64 维投影。MLP 瓶颈宽 65，Transformer 宽 64、两层、四头、前馈宽 128。只有焦点玩家的选角可以使用新模型分数，其他决策由 N08_Y 执行。[冻结运行规格](F:/puertorico/PuertoRicoArtifactBackup/N08Y_ROLE_TRANSFORMER_01/stage2/freeze.json.gz) · [共享完整数据](F:/puertorico/PuertoRicoArtifactBackup/N08Y_ROLE_TRANSFORMER_01/stage2/shared-dataset.json.gz)

## 训练集诊断

每臂把三个冻结终点的相对名次改善预测取平均，只有预测超过 +0.10 名才改选。表中是在同一批 768 个训练局面上，用完整合法角色集合重算。固定零修正的全训练集 Huber 为 0.1501。

| 选角架构 | 可训练参数 | 优化更新 | 全训练集 Huber | 改选局面 | 按训练标签计算的平均名次改善 | 单次选角中位耗时 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| MLP | 85,250 | 1,536 | 0.1461 | 8/768 | +0.0052 | 1.88 ms |
| 两层 Transformer | 85,505 | 1,536 | 0.1392 | 36/768 | +0.0182 | 2.59 ms |

两臂在 38 个训练局面选了不同角色。Transformer 对这批标签拟合得更紧，并且更常超过改选阈值。单次耗时来自四个工程局面的本机 CPU 端到端测量，含 N08_Y 基线、公开特征构造和三复本打分。三复本优化步骤累计耗时 MLP 2.67 秒、Transformer 12.59 秒，分别约为每秒 575 和 122 步，未计保存与冷恢复。整局名次、首位率和逐桌留存由独立的第三阶段检验。[六个终点路径、哈希与详细指标](F:/puertorico/PuertoRicoArtifactBackup/N08Y_ROLE_TRANSFORMER_01/stage2/summary.json.gz)

## 工程与交付凭证

- 工程资格复用了四个封存工程局面，核对 24 个合法角色。两臂零修正的选角完全一致，15 个实际非选角决策沿用 N08_Y。改变隐藏牌序与对手秘密 VP 时，角色输入矩阵一致。合成掩码损失与反向传播检查以及 Ruff、语法检查均通过。
- 每复本在第 128、256、384、512 步写入可恢复快照，并从 F 盘冷恢复模型与优化器继续。独立核对六个终点的 AdamW 计数、状态哈希及训练数据身份。768 个训练根、所有配对世界、两盘逐文件 SHA-256 以及 3,072 次优化更新均已复核。
- 20:24:43 启动，21:28:35 退出，总计 1 小时 3 分 52 秒。记录的 133 个原生进程身份在结束后均无存活。主资产位于 `D:\PuertoRicoArtifacts\N08Y_ROLE_TRANSFORMER_01`，独立备份位于 `F:\puertorico\PuertoRicoArtifactBackup\N08Y_ROLE_TRANSFORMER_01`。执行版本为 `f2a65cc`，备用截止为 2026-12-11 06:00 北京时间。[资格收据](F:/puertorico/PuertoRicoArtifactBackup/N08Y_ROLE_TRANSFORMER_01/stage2/qualification.json.gz) · [原生退出收据](F:/puertorico/PuertoRicoArtifactBackup/N08Y_ROLE_TRANSFORMER_01/stage2/launches/1796905483432/exit.json)
