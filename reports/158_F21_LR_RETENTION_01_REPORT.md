# F21稳健续训与学习率对照报告

日期：2026-10-28，北京时间；科学控制器完成于2026-10-28T15:19:11.317250+08:00。
实验F21_LR_RETENTION_01，执行Prompt120，分支codex/night-auto-recovery。
ROOT=`D:\spark\编程练习\波多黎各`；E=`D:\spark\编程练习\波多黎各\runs\engineering_validation\f21_lr_retention01\revision02`；P=`D:\PuertoRicoArtifacts\F21_LR_RETENTION_01\revision02`；B=`C:\Users\Lenovo\PuertoRicoArtifactBackup\F21_LR_RETENTION_01\revision02`。

## 结论与预登记判定

完整性与独立数值验收PASS；预登记“较低学习率B优于A”的方法正向信号为false。
Strategic桌B相对A的名次改善为-0.155599 [-0.285156, -0.018880]，负值表示B更差；三个训练重复分别为[-0.25, -0.033203125, -0.18359375]，均为负。
因此主效应门槛与重复一致性门槛均未通过；专家保留门槛通过。不能把本轮描述为低学习率方法成功。
两臂相对原F21在Strategic桌均有正向学习收益；B通过预登记的专家非劣保留检查，但专家B对A的改善区间含0，不能声称显著胜过A。
A在专家桌相对F21的名次和首位率差区间分别为-0.023438 [-0.113932, +0.064453]、-0.585938 [-6.770833, +5.338542]个百分点；这些区间未能证明同样的0.10名次/5百分点非劣边界，也不等于已经证明实际退化。

| 模型 | Strategic平均名次↓ | Strategic首位率（含并列） | 专家平均名次↓ | 专家首位率（含并列） |
|---|---:|---:|---:|---:|
| 原F21 | 2.136719 | 36.9141% | 1.304688 | 75.0000% |
| A / 3e-4（三重复平均） | 1.475260 | 68.0990% | 1.328125 | 74.4141% |
| B / 1e-4（三重复平均） | 1.630859 | 60.6120% | 1.282552 | 76.4974% |

| 配对改善：正值为更好 | 点估计 [交叉配对95%区间] |
|---|---|
| B相对A / Strategic名次 | -0.155599 [-0.285156, -0.018880] |
| A相对F21 / Strategic名次 | +0.661458 [+0.511719, +0.796875] |
| B相对F21 / Strategic名次 | +0.505859 [+0.386068, +0.624349] |
| B相对A / 专家名次 | +0.045573 [-0.029964, +0.126953] |
| B相对F21 / 专家名次 | +0.022135 [-0.042318, +0.085938] |
| B相对A / 专家首位率（百分点） | +2.083333 [-3.450521, +8.007812] |
| B相对F21 / 专家首位率（百分点） | +1.497396 [-3.450521, +6.510417] |

bootstrap10000次，RNG=2026102901，三对训练种子与128评测种子同时重采样，四座成块、同次共享评测抽样，linear95。
原始整数/Fraction均值、直接索引bootstrap与加权计数审计、独立Fraction线性分位数全部复核。
两桌等权与分差/座位细项见原始holdout_statistics.json，不替代主判定。
仅三个独立训练重复；结果限于冻结Strategic课程及这两个固定桌。没有挑最好checkpoint，不证明普遍最优、真人强度、冠军或晋级，不替换默认策略。

## 已完成的正式科学任务

F21共同模型SHA：`580cbf55fa05022f126656e28758b0445d2e8e1dbf94befac44f0b5ab2a6d349`；原配置SHA：`a5003f1a2c493c092ea424dff423b423a3fca77cb6280defb0391ea239984437`。
这是F21模型和完整Adam共同初始化的新课程实验，不是旧F21历史训练轨迹的原样恢复。
A=3e-4、B=1e-4，三对种子，一学习者对三个冻结Strategic，四座轮换；B的实际Adam参数组学习率已显式生效，其余初始科学状态相同。
规则、奖励terminal_rank、PPO/网络、schema、样本、种子域、评测阈值均按冻结协议，未在DEV后调整。

- 六条路径各512×2048，正式3072更新/6291456 learner样本，全部原子提交完整恢复状态和双副本收据。
- 七模型为原F21及六个512终点；DEV448局、HOLDOUT7168局，完整键集合唯一。
- HOLDOUT前8登记种子全部模型/两桌/四座448局，动作合法、终局状态hash和分数精确回放PASS。
- 最终4976事务=3072训练更新+112 DEV四座事务+1792 HOLDOUT四座事务；无遗漏、额外项、重复或重复计数。
- 原验证器重读全部模型/Adam终点、所有事务及两份实际payload SHA；独立数值复核PASS。
- main范围实际2680份native closed收据全部exit0且Job为空；正式自然worker故障0。
- driver/observer/外层CLI关闭收据均0，外层宿主工具session6396及只读监督session79455均有实际exit0原件；临时执行电源租约已释放。

正式manifest SHA：`653456ec8db0dd5790ee54de60f0aafc5c2d55aca1947dc4c3e0632459f2943b`；binding：`45d7c2ed381f200eb15541bfc558d79e1df07bc1bc952d6f631fb49fa46f0ac5`；执行源码本地commit：`f37fd3542dbaacd1f26f8f406d8df8fc78245903`。
新冻结278文件全程逐SHA无漂移；原258文件物理字节未改；seed_manifest.json/task_manifest.json固定任务全集。
结果文件SHA：

- `dev_statistics.json`：`4cc86cfc0e05a953786f3e8f8bea8e848a3b32df35a86c4e8fe1d3ba8fc41c68`
- `holdout_statistics.json`：`caa99de5dc09b6e5728f458e673320deba84abb547c39bfe5eb6abcc816760b7`
- `replay.json`：`e6118cb548009c355474c501d742f0db3a41656c3ada5862cf55ed96106dab47`
- `verification.json`：`6f9a3b10697c5a88409a3fccae09bc640d9a729ae91fa7d98e09e292e1b89f12`

## 资格、修正与问题原件

最终同候选51项新增及受影响工程回归全部passed，无skip/error/fail；formatter、Ruff、目标mypy12文件均实际0，不称全仓验收。
两学习率×三资格种子，每组连续/正常4+5/真实Sol修复4+5，在第9实际batch和第9梯度更新后完整解码状态精确相等，六组均PASS。
最终资格162提交更新，加2次提交边界资格更新及8资格对局；旧停止候选保留51提交更新，合计215资格提交更新/440320样本；另2次提交前未计入事务的梯度计算4096样本单列。均不计入正式3072更新。
备份恢复真实加载了模型、完整Adam及278源码；最终入口实测缺输入/错SHA、中文argv、重复driver拒绝、提交前后崩溃、双副本故障及继承原生截止/observer回收组件。
全部真实claim/respond读取本聊天实际16MiB二进制尾部：gpt-6.1-sol/xhigh；service_tier缺省/null仅按默认解释，不称独立Standard证明；无新代理、自动切模型或独立模型服务。

| 问题或修正 | 保留证据与处理 |
|---|---|
| 入口.gitignore库存问题 | 最终入口实际故障、真实Sol诊断编辑、原验证拒绝资格负候选，再完整候选提交/冻结/接续；不是生产时故意给不完整修复。对应旧反馈 :codex-annotation{index="1"} |
| 初版终局库存只核缺项、未拒绝额外事务 | 停止candidate01并实际退出125，156归属身份外部全退，旧状态SHA不变；仅新增模块审计集合逻辑/回归修订后重新完成全部candidate02资格。旧失败不冒称PASS，见engineering_revision.json |
| 本聊天一次领取顺序错误 | 未成功领取就编辑隔离夹具，响应被拒绝、未进入验证/提交/接续；premature_candidate.bin与receipt.json保留，恢复beforeSHA后真正领取、重编、原验收通过，见claim_order_failure01/ |
| 新模块静态检查、夹具缺manifest、归档长路径 | 原mypy/Ruff/测试失败全部保留；修正后同候选重验，不删除失败测试或降低标准 |
| 37文件Git换行表示不一致 | 原物理CRLF未动，原Git blob为LF；逐文件归一化字节与AST证明等价后，单独commit 1b5212b保存实际冻结字节。不是改了37份科学实现，未修改全局配置或旧历史 |
| 四次只读监督工具问题 | 两次参数转义SyntaxError、一次宿主回执schema解析错误、一次把ninth_batch.pt误当checkpoint的磁盘估算；原失败及改正后的actual0保留于supervision_operator_events/。错误估算打印的PASS不被采用，未停止或修改正式派发 |
| 收尾回执schema同根因复发 | 报告维护脚本只识别exec类型、漏wait类型，实际退出1且尚未归档；确认writer/父进程退出、保存before候选及失败原件后，补两类真实回执并按原五项actual0要求重验。沿supervision_host_receipt_schema记第2次，不清零、不伪造控制器请求，见report_schema03/ |

engineering_history_final.json继承原根因、次数和时间，合计36次（含历史、准备、资格、操作与监督），最大单根因5次；不是36次正式自然故障。
修复历史秒数保留14769.26182966563，本轮区间union秒数2282.662542104721，合计17051.92437177035，重叠不重复计时；不是正式训练停机时长或CPU秒。
Report157预置夹具次数不混作生产消耗；同根因十轮、跨阶段不清零，90分钟仅风险提示。正式冻结源码未热改，失败候选未用于生产。
真实自然故障为0，计划注入另列，不能据此计算或宣传普遍80%解决率。

## 尚未解除的范围与限制

低学习率优于标准学习率的本轮假设未获支持；标准臂专家保留证据仍有限，不能凭Strategic收益自动晋级。
本实验不依赖F36/F45或F55/H/U/R终点。Report157列示的F55原42输入中17缺失、八类后验产物缺失仍阻挡原F55接续/原审计/效果结论；H-U退化和R修复效果未因此补签。
未修旧F55专用代码、未重建缺失模型，也不把新独立F21实验PASS当成旧故障注销凭证。
普通工程问题按安全停依赖、恢复/退出证明、真实Sol限定修订、原验证、可靠本地提交/冻结后接续；数值、科学语义、身份、状态完整性或停机不明才保全升级审查，不能放宽科学标准。

## 交付、Git与外部安全闭环

汇总及必要控制证据通过experiment_ops.closeout按显式manifest发布双本地副本；事务副本receipt位于B/<事务相对目录>/receipts/<主receipt文件SHA>.json，不能猜直接receipt.json。
原始模型/raw/轨迹保留在P/B，实际SHA及独立文件核验；物理设备独立NOT_PROVEN，只称防误删。Git代码提交不等于模型GitHub备份。
实现commit f37fd3542dbaacd1f26f8f406d8df8fc78245903已普通push实际0；本报告后续选择性提交和普通有界push结果以git_archive_result.json为准，网络失败最多重试一次，可靠本地提交仍为代码门槛。
原33项未跟踪Prompt保留，暂存区原本为空；不能称全工作区clean。main保持46f89bbe641625e7e1cba7e83edf2ccf36f5b0ab，不merge/force/改Tag或历史；是否合并由用户决定。
本报告按实际max+1原子归档；Prompt120已经归档提交，不重复。源码、资格、历史失败和原Report156/157均保留。

归档前独立双全主机Nt/PID4/GetProcessTimes核验：28002身份，两次ABSENT27823/PID_REUSED179，零survivor/UNKNOWN/排除，262锁释放，12无效测试输入逐SHA与passed JUnit绑定；实际宿主工具exit0见completion_host_receipts.json。
这是报告writer启动前的阶段证明。**本报告及最后seal writer仍为PENDING_EXTERNAL_EXIT，不能自证自身退出。**
最终scope必须覆盖全部旧+新17根、测试/修复/计算/observer/Git/最后writer及父进程。最后writer实际结束后，由后续独立只读工具完成双Nt及全部锁核验，并等待该工具实际退出0；最终聊天/宿主工具回执才完成安全交付。
安全截止仍为2026-10-29北京07:30网络/模型请求、07:45计算、08:00内容、08:10writer、08:20外部核验目标、08:30全部归属native实际退出，不延长。提前完成提前交付；不启动下一轮、不恢复心跳。
