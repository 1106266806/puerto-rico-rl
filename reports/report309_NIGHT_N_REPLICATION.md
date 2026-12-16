# 夜间结案 | 固定 N 独立复验 4/4 达标，首位份额 47.17%

[复验预登记](../prompts/prompt252_R40_N_REPLICATION.md) · [逐批、逐席和运行证据](evidence/report309_night.json) · [融合与时长对照](report308_DURATION_ENSEMBLE.md) · [R2](report307_R40_R2_DIAGNOSTIC.md) · [R0/R1](report306_EVOLVER_R40_NIGHT.md)

## 早上先看

**固定 N 在四批新场景分别获得 47.17%、44.63%、47.95%、48.93% 的首位份额。** 合计 47.17%，最弱的 B 批高出目标 4.63 个百分点。同期 Elite 26.61%，配对提升 20.56 个百分点，95% 区间 +17.85 至 +23.22。N 首位份额 95% 区间 45.02%–49.32%。这是独立复验，不能保证未来每一批都过线。

![四批首位份额对照](evidence/report309_batches.svg)

| 批次 | 配对场景 | N 首位 | Elite 首位 | 差值 pp | N 独冠 | N 平均名次 | N 末位组 |
|---|---:|---:|---:|---:|---:|---:|---:|
| A |512|47.17%|26.46%|+20.70|46.88%|1.875|8.98%|
| B |512|44.63%|26.46%|+18.16|44.34%|1.883|7.81%|
| C |512|47.95%|26.56%|+21.39|47.66%|1.898|8.79%|
| D |512|48.93%|26.95%|+21.97|48.63%|1.826|7.81%|
| 合计 |2048|47.17%|26.61%|+20.56|46.88%|1.871|8.35%|

Elite 的平均名次为 2.375，末位组 19.63%。N 独冠 960 局，分摊后合计 966 份首位，四席依次 45.61%、47.85%、45.12%、50.10%，每席 512 局。按规则决胜后 k 人并列第一各计 1/k。随机域隔离，四批各席 128 对，同局面、三席行号和初始流配齐，整对分层重抽 20000 次，种子 2026121704。历史 29.15% 与本次相差 18.02pp，判断提升用同场配对。对手为新版 Evolver 1.52 Python 移植，课程 v2 无界面引擎，不能外推为人类或独立安装包成绩。

## 达标路径和代价

1. R0 复测不支持固定难桌。R1 原定中位种子 C2 录得 32.52%，四批未达标。R2 的四类单次改选均未通过。保留这些结果，不用后续胜率覆盖。
2. 后续独立方案从三个 C 检查点分别延长，保留加重首位奖励。每个成员训练 4096 局。融合模型逐动作平均三个成员对合法动作的概率，再选最大，平局取最小动作 ID。推理需三个前向计算。比较中等权融合平均提高 9.04pp，延长平均提高 4.40pp。二者同时使用的 N 为 46.61%，首次 4/4 达标。
3. 固定 N 后进行本报告的独立复验，没有再挑成员、换权重或调整门槛。两轮 N 均达标，分别报告。建议下一轮以 N 为候选参照，保留 Elite 和 C2 对照。未自动晋级、未改模拟器、默认策略或规则。

## 对具名行的边界

仅使用训练行，双侧 99.375% 区间控制八次筛查。整桌是 N 对三个固定行对手，每行 256 局。直接同桌是 N、该行和两个自然随机席，每行 384 局，12 个有序座次各 32 局，领先、同组、落后分别计 1、0.5、0。

| 行 | 整桌首位 [区间] | 直接领先得分 [区间] | 筛查 |
|---|---:|---:|---|
| E6 |37.30% [29.10, 45.51]|65.36% [58.85, 71.88]|两项下界均未过线|
| E1973 |100% [100, 100]|100% [100, 100]|通过初筛|
| E1996 |100% [100, 100]|100% [100, 100]|通过初筛|
| E1910 |100% [100, 100]|99.22% [97.66, 100]|通过初筛|

全胜时非参数重抽没有失败案例可抽，区间退化，不能据此声称真实胜率 100%。逐行各有 256 个不同终局哈希。对后三行 N 平均分 68.65、56.59、52.30，同桌最强对手均分 35.63、29.41、31.28，最窄胜差 7、1、3 分。E6 则是 49.00 对 51.24。未做同席替换或全表逐行验收。下一优先问题是如何改善 E6 压力表现并维持随机桌水平。

## 研究包和实验归档

研究包 N_research.zip 的 SHA256 为 6174618c025e7d0f2daf47443b81ac4d9a26e916aa995c2907202b39f6df5ba0。主目录 D:\PuertoRicoArtifacts\PR_EVOLVER_R40_01，备份 F:\PuertoRicoArtifactBackup\PR_EVOLVER_R40_01。F 盘真实目录 F:\puertorico\PuertoRicoArtifactBackup\PR_EVOLVER_R40_01。两条 F 路径是同一份。ZIP 包含推理类、可见特征和 L1/L2/L3 权重，配合仓库 8d338a3 的 src 和项目 Python 环境使用，详见包内 README。完整 AdamW 和随机状态在 FCT/study/L1、L2、L3 的 step128.ref 引用文件。模型和轨迹不上传 GitHub。

| 阶段 | 完整局数 | 归档 |
|---|---:|---|
| R0 与 R1 |25856|[Prompt249](../prompts/prompt249_EVOLVER_R40_NIGHT.md) / [Report306](report306_EVOLVER_R40_NIGHT.md)|
| R2 单次替代 |4096 条续局，另计|[Prompt250](../prompts/prompt250_R40_R2_SINGLE_ALTERNATIVE.md) / [Report307](report307_R40_R2_DIAGNOSTIC.md)|
| 延长与融合 |17664|[Prompt251](../prompts/prompt251_R40_DURATION_ENSEMBLE.md) / [Report308](report308_DURATION_ENSEMBLE.md)|
| 冷加载复验与具名筛查 |6656|[Prompt252](../prompts/prompt252_R40_N_REPLICATION.md) / 本报告|

合计 50176 个完整科学对局，其中训练 18432 局，另有 4096 条诊断续局。工程通过轮分别为 124、32、96、32。工程失败记录保留，R2 首波未完整提交，精确数不可确认。复验第一次预演因评测入口缺少初始化随机数生成器字段而中断，补齐后逐项核实此前所有场景和对手配置不变，正式评测始终贪心。复验提交 b3fb851。原始 R0/R1 和后续科学预算分别冻结，均已完成。

## 复核和截止交付

独立复核覆盖 27,136 局，含 18,432 局训练的 2,151,558 次非强制选择重现、6,656 局 N 的确定性策略重算，以及 2,048 局复验 Elite 的语义回放。以上与原对局重叠，不增加样本量。

额外按公开历史重算 Evolver 对手动作，07:45 停派。已核 4,248/6,656 局、2,402,124 个动作，未发现差异。其中四行整桌 1,024 局全部核过。余下 2,408 局未逐动作重算，恢复顺序见两盘 review/opponents/order.json，从零基下标 4248 开始。仅在新授权窗口下开展后续工作。

- 唯一控制器与本地 Windows Job 截止独立运行。并发前有进程树峰值预演。40 份运行退出回执中，记录的最高进程树峰值为 9.06 GiB，最低系统可用内存 13.03 GiB，高于 6 GiB 保护线。三次失败尝试 p01、r2probe01、repprobe01 各保留内外两份非零退出记录。修复后均完成。所有回执均确认树空，已按 PID 和创建时间复查。
- 同聊天每 30 分钟心跳已配置，执行期间主动轮询。无法独立确认调度器每次自动触发。封存后已收到删除回执并复查配置消失。
- 07:45:35 左右封存结束，seal01 独立退出码 0，进程树为空。D/F 两盘 72,588 项逐文件校验一致，复核原始及延长实验清单。封存程序自身的四份收尾文件随后单独双写核验。清单 night_manifest.json 的 SHA256 为 d10c444e9f80a2f835058a6c28e9d6d83b4bdf42250af4779ec063d8e13d6f70。night_summary.json 的 SHA256 为 99cf7aef8a730bf04b49ad43eff521091ec8dffdd828ff0ee131bc55d07c75b6，随报告保存同内容 JSON。
- 早期自动审批未接受将分次测试拼作准入，改为统一运行，结果见 Report306。23 个本轮脚本通过 Ruff 和独立 mypy 检查（跳过依赖导入、忽略缺失依赖、未加载项目配置）。项目严格类型检查此前有报错，未宣称通过。未跑全仓测试。5a46821 只补充复核脚本局部类型标注并区分列号和对照名称，不改实验逻辑。

## 开发分支提交

交接 f0fdc80，分支 codex/next-generation-ai。本报告的提交另见该文件 Git 历史。

```text
62999cf experiment: freeze supervised R40 opponent screening and paired full-policy PPO
8906186 test: require all 2000 Evolver rows and fault tests in a single supervised gate
1158ab3 fix: serialize Windows lease reads and replacements with audited R40 recovery
3f4211a report: audit 25856 R40 games and paired C2 confirmation
f752e5a experiment: preregister R2 public-root paired alternative diagnostics
91da9c4 fix: exclude San Juan overflow from R2 staffed position counts
ce674e5 report: verify 2048 paired R2 decisions and close runner-up rule
8d338a3 experiment: freeze paired duration and equal ensemble contrasts on new tables
f71fa03 report: validate four passing N batches and provide verified research loader
1ec759f test: preregister one cold N replication and named training-row screens
b3fb851 fix: supply deterministic policy generator metadata to the replication adapter
e5f88be test: independently replay cold inference and on-policy action streams
1bce88a test: audit archived Evolver decisions and seal paired overnight evidence
0b3c514 fix: include standalone exit witnesses and exclude generated bytecode from archive
5a46821 chore: clarify audit array types and distinguish contrast labels from columns
```
