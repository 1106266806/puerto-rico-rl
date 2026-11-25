# 多专家选角价值训练与盲留出结果

2026 年 11 月 26 日，北京时间 · `MIDTERM_MULTI_EXPERT_ROLE_VALUE_01`

## 主要结果

**三项预登记主对比均未确认选角名次收益。** E1996 确实扩充了 E6 与 PPO 的建议覆盖。匹配监督数量后，加入 E1996 的选中角色平均终局名次奖励差为 −0.0113，98.33% 区间 [−0.0469, +0.0221]。全角色全量臂在新留出上的排序一致率为 57.5%，前版 Q 为 50.1%，名义 95% 配对区间为 [+2.5, +12.4] 个百分点。两者选中动作的名次奖励差为 +0.0013，区间跨零。当前采用状态为实验候选，生产策略基线仍为冻结 PPO。

## E 池与训练监督

实际注册表的 Evolver TRAIN 家族为 E6、E1973、E1996、E1910，E6 保留原注册行与适配器。四者在 v1 的 48 个 TRAIN 根的提名全部合法，从独立副本重放同一公开历史并扰动未来牌堆和对手秘密 VP 时提名一致。覆盖按冻结顺序选择，先看 PPO/E6 不同提名的共同支持根上新增候选数，再看全训练域新增和分歧数。E1996 排首位。此次只读角色查询复用 E6 的冻结身份、合法观察和角色边界。历史 G8 的 +0.55 VP 效果及完整语义干预保留原定义。 [执行规格](../docs/midterm-multi-expert-role-value.md) · [全池筛查](F:/PuertoRicoArtifactBackup/MIDTERM_MULTI_EXPERT_ROLE_VALUE_01/main/expert-selection/data.json)

| 新专家候选 | 与 E6 分歧根 | 新增角色根 | 在 PPO/E6 共同支持上新增 |
|---|---:|---:|---:|
| E1973 | 20/48 | 16 | 11 |
| E1996 | 29/48 | 22 | 16 |
| E1910 | 25/48 | 17 | 12 |

| 本轮新数据 | 源局 | 同根配对世界 | 自然终局续局 |
|---|---:|---:|---:|
| 资格 | 4 | 32 | 200 |
| 训练 | 48 | 384 | 2,112 |
| 盲留出 | 96 | 768 | 4,304 |

训练候选源为 48 个新 TRAIN 根与 48 个 v1 TRAIN 根。PPO 和 E6 提名相同的 32 根缺乏窄臂的相对监督，各臂统一使用其余 64 根（新 30、旧 34）。其中 E1996 给 28 根增加提名。三种匹配臂每根共享同一组四个重复，并各用八条不同的角色–重复标签。四臂都是 70 特征、α=4、按源局等权的相对岭回归，拟合同一世界内的角色名次奖励差。模型推断只用焦点的合法观察和角色。

| 学习臂 | 局面–角色覆盖 | 实际终局标签 | 同世界配对目标 |
|---|---:|---:|---:|
| PPO + E6 | 128 | 512 | 256 |
| PPO + E6 + E1996 | 156 | 512 | 256 |
| 全角色，匹配预算 | 376 | 512 | 256 |
| 全角色，全量 | 376 | 2,204 | 5,536 |

原 PPO、两位直接提名专家、v1 Q 和四个学习臂共同使用新置的 96 个留出根。教师在学习模型推断和终局续局中关闭，续局焦点策略统一为冻结 `s0M`。 [冻结训练掩码](F:/PuertoRicoArtifactBackup/MIDTERM_MULTI_EXPERT_ROLE_VALUE_01/main/training-supervision/data.json) · [四组模型](F:/PuertoRicoArtifactBackup/MIDTERM_MULTI_EXPERT_ROLE_VALUE_01/main/models) · [独立验收规格](../docs/midterm-multi-expert-role-value-eval.md)

## 盲留出

三个主对比均为同源局的平均终局名次奖励差，采用按桌分层、整根重抽样 10,000 次的校正区间。每个留出根每个合法角色均有 8 条终局续局。96 根中 84 根有可区分的候选，真值非并列候选对的根等权覆盖为 69.2%。4+4 两个方向的排序一致率为 70.9% 和 71.1%，覆盖分别为 61.1% 与 60.2%。

| 预登记主对比 | 名次奖励差 | 98.33% 区间 |
|---|---:|---:|
| 加入 E1996，保持标签预算 | −0.0113 | [−0.0469, +0.0221] |
| 扩展到所有合法角色，保持标签预算 | −0.0352 | [−0.1042, +0.0321] |
| 全角色下增加终局标签 | +0.0174 | [−0.0346, +0.0706] |

| 冻结方法 | 名次奖励 | 排序一致率 | VP 分差 |
|---|---:|---:|---:|
| 原 PPO | 0.7552 | 57.0% | +4.87 |
| 直接 E6 | 0.7322 | 55.7% | +4.55 |
| 直接 E1996 | 0.7057 | 52.2% | +3.87 |
| v1 Q | 0.7235 | 50.1% | +3.98 |
| 学习 PPO + E6 | 0.7539 | 55.6% | +4.51 |
| 学习 PPO + E6 + E1996 | 0.7426 | 51.5% | +3.73 |
| 全角色，匹配预算 | 0.7075 | 50.0% | +4.54 |
| 全角色，全量 | 0.7248 | 57.5% | +4.19 |

E6 和 E1996 在 64/96 根上提名不同。71 根至少有一个参考最优角色未被两位专家提名，25 根的全部参考最优角色均未被提名。在这 25 根，原 PPO 选中参考最优的次数是 3，窄臂和多教师臂各 14，匹配全角色臂 11，全量全角色臂 7。这是限定子群的描述性结果，参考最优按 8 次终局均值定义。全量臂相对匹配全角色臂的排序辅助差为 +7.5 个百分点，名义 95% 区间 [+2.3, +12.9]。三项主对比的名次奖励区间仍跨零。这批数据衡量冻结续局条件下的一次选角，整局强度、对新对手的迁移及 PPO 继续训练需独立证据。 [完整逐桌、子群和配对统计](F:/PuertoRicoArtifactBackup/MIDTERM_MULTI_EXPERT_ROLE_VALUE_01/main/summary/data.json)

## 执行凭证

- 唯一控制器 PID `4116`，执行冻结提交 `67047466cc56abd46149c79c78c08d1020bdf6a8`。四桌资格验证了原生中断、F 盘提交后恢复原 D 指针和 200 条全分支冷回放。首个正式训练根 PID `55208`，6 角色各 8 次，48 条数据双盘一致。首次拟合于 11 月 25 日 23:46 完成，所有 96 根盲预测在 23:53:08 已提交后才派发留出真值。 [首批配对](D:/PuertoRicoArtifacts/MIDTERM_MULTI_EXPERT_ROLE_VALUE_01/control/native/train-000-1795619236089354400.json) · [首次拟合](D:/PuertoRicoArtifacts/MIDTERM_MULTI_EXPERT_ROLE_VALUE_01/control/native/fit-000-1795621597498974500.json) · [封存及首单准入](F:/PuertoRicoArtifactBackup/MIDTERM_MULTI_EXPERT_ROLE_VALUE_01/main/holdout-release/data.json)
- 11 月 26 日 00:40 可用内存降到 9.06 GiB。控制器在第 64 根结束后等待，达到 10 GiB 启动线后自动派发第 65 根。此前收据保留，正式进程 01:06 正常退出。D/F 结果和模型双盘可验，F 盘实际备份位于 `F:\puertorico\PuertoRicoArtifactBackup`。 [冻结 manifest](F:/PuertoRicoArtifactBackup/MIDTERM_MULTI_EXPERT_ROLE_VALUE_01/control/manifest.json) · [最后统计 Job](D:/PuertoRicoArtifacts/MIDTERM_MULTI_EXPERT_ROLE_VALUE_01/native/command_44c0a2d4c18c41e58b9316e39609d65a/closed.json)
- 首次验收以 D 盘准入数据文件的修改时间验证顺序。该文件的时间元数据比内嵌请求时间早 1.9844 毫秒。复验以 D/F 封存和准入提交指针、绑定相同封存 SHA 的双盘首单、Windows 原生 worker 创建时间交叉验证真实发布顺序。01:10 复验通过。768 份留出配对数据重算摘要逐字节一致，四桌各自首个资格及留出源局的第一次重复共 46 条终局，从 F 盘独立冷回放一致。261 份原生单元凭证双盘一致，两次主机快照确认 524 条登记进程身份退出，控制锁已释放。正式摘要 SHA256 为 `86b43c7b077ec5b93e2ba31ff975f99f4b7c0139ee6981f39ae1cfddef9c048b`。 [D 盘复验](D:/PuertoRicoArtifacts/MIDTERM_MULTI_EXPERT_ROLE_VALUE_01/control/outcome-reconstruction-1795626637226890100.json) · [F 盘复验](F:/PuertoRicoArtifactBackup/MIDTERM_MULTI_EXPERT_ROLE_VALUE_01/control/outcome-reconstruction-1795626637226890100.json) · [复验入口](../scripts/verify_midterm_multi_expert_role_value.py)
- [执行任务归档](../prompts/prompt196_MIDTERM_MULTI_EXPERT_ROLE_VALUE_EXECUTION.md) · [v1 结果归档](report267_MIDTERM_ROLE_Q_72_HOLDOUT_RESULT.md)

相关 pytest 37 项通过，Ruff、格式与 mypy 均通过。本轮 PPO 优化器更新为 0。可在实验工作树里从原始收据重算留出。

```powershell
$env:PYTHONPATH = "$pwd\src;$pwd"
python -B -m scripts.verify_midterm_multi_expert_role_value 'D:/PuertoRicoArtifacts/MIDTERM_MULTI_EXPERT_ROLE_VALUE_01/control/manifest.json' 716cb6ad844ede76752b528642a8598b1e33359182c3fcd4ed466f9027ee9c1d
```
