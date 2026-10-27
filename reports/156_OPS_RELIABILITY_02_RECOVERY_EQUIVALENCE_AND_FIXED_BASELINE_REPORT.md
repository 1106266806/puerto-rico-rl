# OPS_RELIABILITY_02：完整恢复等价与固定策略基线

日期：2026-10-28（北京）。Prompt116/117/118及用户2026-10-27普通工程约束自主修订授权。
本次唯一正式接续在2026-10-28 00:47:34北京完成全部科学阶段；2026-10-29 08:30硬截止未延长。

## 已完成的结果与边界

**科学阶段COMPLETE，原独立验证器PASS。** 72次已提交PPO更新、147456训练样本，9批探针、18432检查样本；三个种子的连续、正常退出接续、真实Sol修复接续路径均完整状态与下一批精确相等。固定策略基线512局/128四座事务、128局动作回放、10000次配对bootstrap和整数/Fraction/线性分位数复核全部完成，没有缩小规模或重复计入原24次更新。

这证明本协议下的恢复等价，并提供探索性固定策略基线。固定基线使用原F21模型，未使用本次短训练输出替换F21；不能据此推断训练增益、冠军、晋级或默认策略替换。`promotion_status=NOT_AUTHORIZED`。不依赖缺失F36/F45，不代表旧F55审计/H-U问题已经解决。Report155及旧失败终态保持原件；本报告记录后续经授权的新控制接续结果。

安全与科学分开：driver、observer及外层结果原件均记录退出0、私有Job全部退出；报告前完整10根审计19836个登记身份，双全主机Nt快照包含PID4并经自身GetProcessTimes交叉核验，存活/UNKNOWN/排除均空，198把supervisor.lock均可非阻塞取得且字节未变。**本报告不能自证自己的writer退出。** 报告、Git保存和最后证明writer须由后续独立只读工具按完整scope再次确认，见下文退出证据链。

## 执行身份与不变的科学输入

ROOT=`D:/spark/编程练习/波多黎各`；分支`codex/night-auto-recovery`。
P=`D:/PuertoRicoArtifacts/OPS_RELIABILITY_02_CONT01`；B=`C:/Users/Lenovo/PuertoRicoArtifactBackup/OPS_RELIABILITY_02_CONT01`。
E=`ROOT/runs/engineering_validation/ops_reliability02/continuation01`；C=`E/freeze_2`。

| 身份 | 实际值 |
|---|---|
| 可靠本地执行源码提交 | fdf265402582e0b41e3d9a806a299d2dcc99564d |
| 原科学manifest SHA256 | 577066ccd4be06c0ee0e58e509f7b5ae3668dbfed09d5ab0d54a3216760de3e1 |
| 新执行manifest SHA256 | efec523b7fc4e90dd8eab212fb71462f2c0f42ecae6e630479c360b9e97d9ce5 |
| 唯一新plan SHA256 | 3aecd07a152fa4f48883c78b119487dc374c828d3c842276822416698f83eb36 |
| F21原模型 SHA256 | 580cbf55fa05022f126656e28758b0445d2e8e1dbf94befac44f0b5ab2a6d349 |
| PPO配置 SHA256 | a5003f1a2c493c092ea424dff423b423a3fca77cb6280defb0391ea239984437 |

新执行仅增加`ops_reliability/continuation02.py`、`tests/operations/test_ops02_continuation.py`和Prompt118；原256源码逐字节不变，新258冻结文件最终复核无漂移。兼容层继承原科学收据与已完成五阶段，附不可变execution_binding，使用原hook、比较器及verify_results。旧E正式控制停于ENGINEERING_REVISION_REQUIRED，旧claim/plan/终态/部分delivery只读；新唯一claim绑定`P/inputs/control_revision02/night_plan.json`及`P/runs/night_revision02/events`，未重启旧driver或重训24次提交。

实际Python为`C:/Python/Python314/python.exe -X utf8 -B`（3.14.2），Torch2.9.1、NumPy2.4.1；`OPS_EXECUTION_MANIFEST=E/execution.json`、`OPS_SEED_DOMAIN=main`。计算子进程官方bootstrap登记，最多2 compute worker、各1 Torch线程，初始化300秒/单元900秒不跨lease。07:30停止新网络/模型修复请求，07:45停计算，08:30全部退出的29日绝对界限未变；中间估时仅风险。每次实际Sol领取/响应前读取本聊天完整有界16MiB二进制尾部，配置gpt-6.1-sol/xhigh；service_tier缺省仅默认解释，不能独立证明Standard。单主代理，无新子代理、无切模型。

## 准入、预演及失败保留

- 原24更新/49152样本与3批/6144探针先由原比较器独立确认完整状态和下一批精确相同，`C/preserved_science.json`保存后直接继承。
- R6从最终真实CLI入口运行七阶段，三路径24次资格更新、完整比较及一个真实四座F21专家桌评测；Sol实际诊断并两次编辑，首次不完整候选由原验证器拒绝、第二次strict=True通过。正常退出0，256登记身份外部全退出；`C/rehearsal06_proof.json`、`rehearsal06_verification.json`均PASS。资格种子与main种子隔离，不将该预演计入正式72次更新。
- 最终资格目录`C/qualification/1793110473114731800`：原119节点完整保留+新增8节点=127唯一测试，无skip/error/fail。57/4/38/20/8五批实测134.03/525.49/375.48/806.25/19.13秒，各进程正常0及Job全退出；format、Ruff、目标mypy均0。mypy是登记目标范围，不声称全仓mypy。
- `qualification_outer01`合并99项触发900秒lease，实际FAIL及全部退出原件保留；不能拼接该失败输出当PASS。仅新增模块qualify编排拆批，`qualification_grouping_delta04.json`证明原256及其他函数AST不变。R1至R5、早期测试失败和旧资格均只读，不复用旧SHA资格冒充最终258资格。
- `C/source_backup03.json`保存258源码与Prompt118双副本，并实际恢复代码、模型及完整Adam；正式准入`C/formal_admission.json=ACCEPTED`，执行源码与本地提交一致后才启动唯一新run。ROOT源码一次普通有界push正常0，原件`C/source_push_result.json`。

## A：三个种子的完整恢复等价

每种子各连续8、正常4+4、故障4+4，共九条路径72次更新。完整解码比较包含模型参数、完整Adam、全部RNG、活动环境、游标和计数；下一批观察、mask、动作、奖励、回报精确相同。`P/runs/results/recovery_s0.json`、s1、s2均`status=PASS`、`decoded_full_state_exact=true`、`next_batch_exact=true`。

72更新链逐项编号、累计样本、previous_receipt已核验，9批探针独立保存，无重复计数、非法或非有限结果。81份更新/探针内容寻址备份收据已核验。S0原已完成路径只读继承；S1、S2实际从第4更新恢复到第8，未用合成状态替代实际PPO。

## B：512局固定策略基线

两个policy（原F21/Strategic）×两桌（Strategic对手桌/专家混合桌）×32种子×4座，共512局、128个四座事务；128唯一policy/table/seed键集合精确齐全。专家桌保持原登记SLD_v3、QB_v3、HHE_v3固定别名绑定。以下并列第一按原评价器计入，平均名次越低越好，分差为得分减同局最高分。

| 固定策略/对手桌 | 局数 | 平均名次 | 并列第一率 | 平均分差 |
|---|---:|---:|---:|---:|
| F21 / Strategic | 128 | 2.0859375 | 37.50000% | -5.3515625 |
| Strategic / Strategic | 128 | 2.4765625 | 25.78125% | -6.6015625 |
| F21 / experts | 128 | 1.3515625 | 71.87500% | -1.5078125 |
| Strategic / experts | 128 | 1.5156250 | 58.59375% | -2.4140625 |

前8种子对应128局完整动作回放PASS，实测141.758秒；未重新运行另一套回放。统计以每种子四座成块配对，跨两桌同索引配对并等权，bootstrap10000、RNG55055、linear95。原独立verify_results重新读取已提交事务、完整恢复状态、统计及备份，Fraction均值与手工线性分位数核对通过。

下表为F21减Strategic的差值及95%区间；并列第一差值单位为百分点，其他为原单位。座位细分均值与全部精确分数见statistics.json，未按表现筛种子或桌。

| 指标/桌 | 差值 | 95%配对区间 |
|---|---:|---:|
| 平均名次 / Strategic | -0.390625 | [-0.585938, -0.203125] |
| 平均名次 / experts | -0.164063 | [-0.335938, 0.000000] |
| 平均名次 / 两桌等权 | -0.277344 | [-0.402344, -0.152344] |
| 并列第一 / Strategic | +11.718750 | [+1.562500, +21.875000] |
| 并列第一 / experts | +13.281250 | [+0.781250, +26.562500] |
| 并列第一 / 两桌等权 | +12.500000 | [+5.458984, +19.931641] |
| 分差 / Strategic | +1.250000 | [-0.437500, +3.140625] |
| 分差 / experts | +0.906250 | [-0.070313, +1.843750] |
| 分差 / 两桌等权 | +1.078125 | [+0.152246, +2.132813] |

该固定种子/对手组合下F21的两桌等权指标较好；部分单桌名次或分差区间包含零。未做多重比较校正，区间不是普遍实力或泛化保证；样本不足以支持晋级或用本次恢复短训练解释差异。

## Sol修复与连续账本

正式三项预登记故障均为实际保障边界注入，不计自然故障解决率分母：

| 根因 | 实际诊断/修复 | 验证与恢复 |
|---|---|---|
| manifest_path，S0 | 原父plan实际路径问题，Sol一轮严格路径解析 | 旧原件只读继承，原验证PASS，4→8精确 |
| output_encoding，S1 | 真实ASCII中文编码错误；只将support_encoding.py编码改为UTF8 | 原验证PASS；控制器提交4ca78c854f2520994aea61ac82fb60b7f5b949fb，4→8精确 |
| startup_argv，S2 | 真实PPO子进程中文单参数被join/split拆开；support_argv.py改为list(value)保留参数边界 | 原验证PASS；控制器提交1d4f284fb70922860e3e533c4f35363ca5529d27，4→8精确 |

诊断无编辑；修复核对allowed/beforeSHA、失败Job全退、恢复点SHA/游标后实际编辑独立保障文件；控制器唯一验证、选择性提交和恢复。正式修复直接最佳候选，未故意复演资格中的不完整答案。未热改冻结源码。

最终账本12次按根因分别为control_inventory_namespace 2、qualification_unit_grouping 4、legacy_launch_compatibility 3、manifest_path 1、output_encoding 1、startup_argv 1。累计repair_seconds=14769.26182966563，继承旧修订全部次数和实际时间；grouping第4轮与legacy第3轮重叠只计一次。该值为协议记录修复耗时，不冒称包含全部人机等待的整夜wall时间。每根因十轮，12不是整夜总上限；90分钟仅风险提示。生产前真实普通工程故障与预演/正式计划注入分别保留，不能从少数计划注入宣称普遍80%解决率。

## 科学、备份、安全证据分开

`C/final_artifact_audit.json=PASS`重新逐字节核验全部209份事务（72更新+9探针+128评测）的主产物、备份产物与内容寻址收据，另核汇总结果及258冻结源。副本收据实际路径为`B/<事务相对目录>/receipts/<主receipt文件SHA>.json`，不是直接receipt.json。

最终汇总JSON与报告另外保存到P和B的`inputs/final_delivery_evidence/`，逐字节SHA及独立文件核验。首次收尾观察器曾错误要求每份汇总JSON预先存在扁平副本路径，读取recovery_s0.json失败退出1；`C/delivery_audit_locator01.json`保留该观察器定位错误。权威209事务本体及其副本始终通过核验，随后按真实布局补齐汇总封存，未改写任何科学结果、失败或收据。

C/D物理设备独立性尚未证明，只称防误删双副本。ROOT执行源码fdf2654已实际推送GitHub；P本地控制仓库origin为协议预登记example.invalid，控制器修复提交是本地可靠Git保存，远程状态PUSH_PENDING，不冒称已远程。模型/raw/轨迹ignored，只保存本地副本及SHA，不称GitHub模型备份。

| 证据 | SHA256 |
|---|---|
| P/runs/results/replay.json | 044af68d6f34c068680027eea93d20a4cfd54c6122d3a2db66fcbe6b1a7eae4a |
| P/runs/results/statistics.json | f69c9f9d71c5c2b4988cfd702c850152ac8c5b80acd779c701691d7d235d1fe9 |
| P/runs/results/verification.json | f7e6251d0c3cbf4f96edd3649c8739cc7e9bb27d764e4284cd5d7316e4008380 |
| P/runs/results/delivery_freeze_2.md | ec77a1ce8b638eaa38368b5b85b4c94cad2f703e9ac4c8470bc92eb7db3da7fe |

`C/report_receipt.json`绑定科学/执行manifest与新delivery、verification，`driver_external_exit.json`、`observer_external_exit.json`、`formal_outer_result.json`均0并绑定Job closed原件；闭合文件SHA为b2d560675ee4567012094e08a7cf8c602abaae27f749838a027398afda412021。旧工具session97214已不可重新查询，外层退出码依据实际磁盘原件及随后独立原生身份核验，不冒称在本次轮询拿到该旧session退出文本。

完整全局范围为E/scope_manifest.json的10根union，覆盖旧新测试/修复/实际恢复/bootstrap/observer/最后writer及其PowerShell父进程。初次全退证明`C/delivery_initial_population.json`、`delivery_initial_exit.json`；最终证明writer记录在`C/external_postcheck_result.json`，其中仅当前证明writer存活的历史记录必须保留原状态。后续本聊天独立只读工具再扫描完整scope、双Nt/PID4/GetProcessTimes和所有锁，实际确认最后writer/父进程退出，才完成安全交付；不能靠报告内容或排除存活身份自行标PASS。

## Git与归档

Prompt118已归档并随fdf2654提交：`ROOT/prompts/118_OPS_RELIABILITY_02_COMMITTED_CONTINUATION_PROMPT.md`；Prompt116/117沿用已归档原件。本报告独立按现有最大155+1归档为`ROOT/reports/156_OPS_RELIABILITY_02_RECOVERY_EQUIVALENCE_AND_FIXED_BASELINE_REPORT.md`，不覆盖旧报告，不创建根目录重复副本。

本报告仅选择性提交到codex/night-auto-recovery，提交对象与普通有界push结果另存`C/final_report_git_result.json`。网络备份独立记录，不改模型备份表述。保留原33个未跟踪Prompt，不能称工作区clean；本次报告保存后核暂存为空、无其他已跟踪修改。main仍46f89bbe641625e7e1cba7e83edf2ccf36f5b0ab，Tag未动，无merge/force/history rewrite。是否合并由用户决定，本任务不晋级、不创建正式Tag。

全部科学、归档、Git保存和外部最后writer退出完成后结束f39-f41监督；其他17项维持暂停，不自动下一轮。最终自动化操作与只读安全结论由后续工具回执补齐，本报告不提前声称这些未来动作已经完成。
