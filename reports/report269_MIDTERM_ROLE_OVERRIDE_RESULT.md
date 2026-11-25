# MIDTERM_ROLE_OVERRIDE_01｜冻结 PPO 的选择性改选盲评

**结论。** 在 144 个新盲源局中，选择性改选相对冻结 PPO 的终局名次奖励差为 **+0.00029**，按桌分层的源局配对 95% 区间为 **[−0.01910, +0.02402]**。改选 18 局，占 12.5%。点估计与区间均未达到预登记的 +0.05 实用收益，区间包含零。保持本轮的单次选角结论，结束实验。

## 校准与封存

- 对照为冻结 PPO（`s0M`）合法角色首选、冻结旧 `all_roles_full` Q 无条件首选，以及用同一个 Q 的分差对 PPO 首选作选择性改选。角色同分按最小动作 ID。运行时只用焦点玩家合法观察与合法行动，教师关闭。终局名次奖励采用引擎现有 `terminal_rank`。VP 分差为焦点总 VP 减其余玩家最高总 VP。
- 校准读取两批各 48 个既有 TRAIN 根，每桌 24 根，每座位 24 根，每轮次 32 根。包括前轮因 PPO 与 E6 同提名而未纳入全量 Q 拟合的 32 根。每折验证 24 根，按来源批次和桌型分层。该折的 Q 副本沿用旧算法和预处理，只在其余源局中的旧拟合支持上重拟合。部署评分仍用上一轮已冻结的 Q。两个历史盲留出均隔离。
- 用同一源局同一世界的 Q 首选减 PPO 首选估计校准差。阈值网格按折外正优势四个既定分位数产生，覆盖 12.5%–50% 优先，在该范围内最大化全根平均差减一个按桌分层的源局标准误。唯一冻结阈值为 `0.21462924404019743`，折外改选 18/96（18.75%）。两训练批分别改选 8/48 和 10/48，同提名组 5/32、分歧组 13/64。该阈值的训练折外均值为 −0.01649。
- HOLDOUT 使用新源种子域 `740200000`，四桌各 36 局，每桌按第 2、5、8 轮与四座位各组合取 3 局，每局一个真实选角。每根只续局 PPO 与 Q 首选的去重并集，按封存动作共享公开兼容隐藏世界、对手配置和随机流，各做 8 次。共有 58 根单角色和 86 根双角色，合计 1,152 个世界、1,840 条自然终局续局。统计以源局等权，未改选局的差为 0。10,000 次按桌分层、整源局重采样形成双侧 95% 区间。
- 两盘预测提交指针最晚时间为北京时间 01:35:57.851，准入请求为 01:35:58.372，首个原生标签进程 FILETIME 为 01:35:58.396。原生票据和所有标签派发均绑定同一封存 SHA。单个准入数据文件的 Windows 写入时间精度会使它略早于请求时间，时间顺序由两盘提交指针、请求、原生票据与实际进程创建时间共同验证。

## 留出结果

| 策略 | 平均名次奖励 | 平均 VP 分差 |
| --- | ---: | ---: |
| 冻结 PPO 首选 | 0.72656 | +4.81858 |
| 冻结全量 Q 首选 | 0.69068 | +3.94010 |
| 选择性改选 | 0.72685 | +4.65972 |

| 源局配对比较 | 根数 | 平均差 | 双侧 95% 区间 |
| --- | ---: | ---: | ---: |
| 选择性改选减 PPO 名次奖励，主检验 | 144 | +0.00029 | [−0.01910, +0.02402] |
| 实际改选子集减 PPO 名次奖励 | 18 | +0.00231 | [−0.15509, +0.20833] |
| 选择性改选减全量 Q 名次奖励 | 144 | +0.03617 | [−0.00608, +0.08015] |
| 选择性改选减 PPO 的 VP 分差 | 144 | −0.15885 | [−0.42795, +0.10590] |

| 桌型 | 新留出根 | 改选／保留 | 改选减 PPO 的名次奖励 |
| --- | ---: | ---: | ---: |
| S | 36 | 6／30 | −0.03704 |
| E | 36 | 2／34 | 0.00000 |
| M1 | 36 | 6／30 | +0.00347 |
| M2 | 36 | 4／32 | +0.03472 |

86 个 PPO 与 Q 首选不同的局面中，42 个在两个 4 次续局半样本都能区分动作优劣。在这 42 个局面中，35 个方向一致（83.3%），其余 44 个分歧局面至少有一个半样本并列。分桌、子集和 VP 比较仅作辅助。限制包括每根有限世界数、改选子集只有 18 根，以及结果只覆盖这四种桌型与冻结续局策略下的单次选角。

## 运行与复核

- 唯一控制器 PID `32092`，冻结提交 `589df968be250f911372555cf7cebc2ff8a67f60`。北京时间约 01:28 启动、02:09 正常退出。外部双快照核验 594 个原生进程身份均退出，控制器锁释放。297 次原生任务中，296 次正常退出，1 次为资格预设中断，正式阶段无资源暂停。
- 四桌独立资格共 32 个固定世界、48 条自然终局续局，全部通过 F 盘冷回放。第一资格标签在 F 提交后、D 指针发布前预期退出，恢复后 D/F 标签 SHA 一致。正式阶段独立逐个核验 1,152 份 D/F 世界标签，从 F 重建总结果，输出与原摘要逐字节一致。另从 F 抽查四桌各一个双角色源局，每个源局回放第 0、4 重复，共 8 个配对世界，行动轨迹与终局完全一致。
- 独立评测窗口从 F 的原始终局名次组复算主指标和区间，得到同样结果。
- 首个正式证据为 `override-holdout-S-00/0`。首选角色为 PPO 的 Builder（ID 2）和 Q 的 Mayor（ID 1），本次门控保留 Builder。该重复两分支都获得名次奖励 1.0，VP 分差分别为 +20 和 +13。这一对分支来自正式留出的首个世界。

D/F 资产根为 `D:/PuertoRicoArtifacts/MIDTERM_ROLE_OVERRIDE_01` 和 `F:/PuertoRicoArtifactBackup/MIDTERM_ROLE_OVERRIDE_01`，后者通过 F 盘目录联接访问同盘物理备份目录。

| 两盘资产相对路径 | SHA256 |
| --- | --- |
| `control/manifest.json` | `067a13ea0f7189c43693bc9ec876eb0ef9242d6ae8a7f628dac314964c9c8b5d` |
| `main/calibration/data.json` | `20e786d663f321dc34ca5f3d76bcad75423aad2fc4ce8e492dd94870f8aea486` |
| `main/holdout-predictions/data.json` | `0b078e914ef4d53c2ee11db312ae558d017d68c24e0670aa39fad4f280a34513` |
| `main/label-runs/HOLDOUT/override-holdout-S-00/0/data.json` | `666f2e951a8bd5eb9882faa621cc1a99b8addcf1bed51e449399b8d8032d592c` |
| `main/summary/data.json` | `3cea609390e53b2eea7a1c50a9148ac2428da1574fafb200db22c950eee8de88` |
| `control/outcome-reconstruction-1795630182195744200.json` | `29b479ec0368e4a6030d5ad38237a472cf5d8ea2d81ef7f3e3fd4dd0605a07fc` |

科学封存对象 SHA 为 `35cf5ef320fd1b07ddb6b715ce4bc3b0de286c50e950f1b0a9675c1936ad0a0e`，与封存文件的字节 SHA 分开记录。冻结全量 Q 文件 SHA 为 `710c7232d55aa58c5ab7d37ec63e1fb1949a8e783204a40417a087847e4c6cff`。冻结 PPO 权重 SHA 为 `f953857d8ec575c25b8d36004677d70092e813d2efae7c1ac78485380986b639`。归档入口见 [执行要求](../prompts/prompt197_MIDTERM_ROLE_OVERRIDE_EXECUTION.md)、[独立验收规格](../docs/midterm-role-override-eval.md)和[留出评测实现](../finite_search/midterm_role_override_eval.py)。

## 中期汇报可用表述

**中文。** 在关闭教师后，我们测试能否只在 Q 预测优势足够大时改动 PPO 的选角。阈值在 96 个历史训练源局上交叉校准，并与策略一起冻结。144 个新盲源局、每局八个配对世界，改选率为 12.5%。相对 PPO，平均终局名次奖励差为 +0.0003，95% 区间 [−0.0191, +0.0240]，未达到预登记的 +0.05 实用门槛。证据限于四种桌型下的单次选角。

**English.** With the teachers turned off, we tested whether changing PPO’s role choice only when the learned Q advantage was large would improve the eventual rank reward. We cross-fitted the threshold on 96 earlier training games and froze it before scoring 144 new blind source games, using eight paired worlds per source. The rule changed 12.5% of PPO’s choices. The mean gain over PPO was +0.0003 in terminal rank reward, with a paired 95% interval of [−0.0191, +0.0240]. This fell short of the preregistered +0.05 practical threshold. The evidence covers one role choice in four simulated table compositions.
