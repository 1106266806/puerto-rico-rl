# F盘备份迁移、C盘清理与PPO恢复

2026-11-03，依据Prompt161用户明确授权；Sol6.1/xhigh单主。

## 迁移与清理结果

- 整个C:/Users/Lenovo/PuertoRicoArtifactBackup复制至F:/PuertoRicoArtifactBackup，包括全部历史和当前项目备份。
- 全量275462个文件、48269678996字节（44.954642GiB）逐文件SHA、大小、独立文件身份和集合核验PASS。原清单SHA：92f97d9ef33a9bbd51d8e098908c9f705f1dccdc7437b8117003a6059071af8b。
- 全量核验后先将C盘源目录改名暂存，建立C盘原路径指向F盘的目录联接；逐项核验暂存文件集合/大小/mtime未改变、无目录联接，旧路径下冻结输入读取通过后才清理暂存原文件。
- C盘实际释放约45.425224GiB，可用约60.389114GiB；F盘可用约789.551998GiB。逻辑文件大小与实际释放量因文件系统分配不同而不相等。
- C盘旧路径现为兼容入口，数据实际在F盘；历史manifest、封存和资产字节不重写。清理范围仅为该备份根已验证的C盘原副本，D盘主资产与代码工作区保留。
- 原始证据保存在runs/engineering_validation/backup_f_migration_20261103；完整清单、核验及清理凭证另复制至F:/PuertoRicoArtifactBackup/_migration_records/20261103。

## 训练停止原因与恢复

2026-11-03 19:37北京时间，外层及pipeline监控因disk reserve violated正常保护停止；C盘余量约14.98GiB，低于原15GiB要求。原RAM记录未越线，不能把本次解释为RAM故障。
原两个monitor_result.json为FAIL、原中断night02及全部证据保留。9771个已登记身份独立退出核验PASS；已提交首种子P/R/J为30/30/29，BC六终点各2000、示范512+128均保留。

F迁移后通过真实脚本role_learn_night.py restore，在原生Job和资源监督下实际冷恢复六个BC终点、三个PPO最新状态与母体；模型、Adam、全部RNG、四环境、typed专家、微动作队列及游标比较PASS，新增样本和更新均0。检查树RAM峰值2.356781GiB、系统可用最小7.764252GiB。
凭证：learning_revision02/night03/preflight_restore_receipt.json及storage_preflight03/monitor_result.json。

首次维护检查从stdin调用Trainer，Windows spawn无法重入stdin路径；已精确停止该工程检查、保留失败，改用真实脚本入口后PASS。它没有产生新训练样本或更新。此前长路径清单枚举错误已改用Windows扩展路径，并完成全量验证。

新night03操作记录接续原任务，不重启存在未分类中断的night02。原153个冻结计算依赖和freeze02保持一致；新增独立运维包装器仅增加F盘15GiB保护与原生外层监督，原C15/D30、RAM、显存及原11月5日全部截止不变。
保留科学ID、原随机流、样本/更新目标和P/R/J调度。新canonical restore必须再次通过并消费真实恢复凭证，已提交事务跳过，未提交事务不计数。

继承原全部根因次数与耗时，resource_envelope原10轮不清零；本次独立根因为C盘检查点备份容量增长，计1轮，不以新名称重试既有RAM根因。新维护失败和stdin入口失败另记。
备份迁移安全与F盘阈值7项检查PASS，Ruff与两个新增模块定向mypy通过；不声称全项目静态检查或本轮完整科学实验已经完成。

## 版本与状态

AGENTS.md登记F盘为统一备份位置及C兼容入口语义。心跳02继续ACTIVE，指向新night03与实际F盘存储；主代理处理期间去重，不另起控制器。
本报告记录迁移和恢复准入；后续实际启动PID、更新增长与完成量见control/storage_recovery03.json、agent_handoff.json和提交链，不将冷恢复PASS冒充生产训练完成。
开发分支codex/next-generation-ai，保留原33个未跟踪历史Prompt；main/Tag不改，最终提交/推送以执行回执为准，Merge由用户决定。
归档：prompts/prompt161_F_DRIVE_BACKUP_MIGRATION_AND_RECOVERY.md；reports/report225_F_BACKUP_MIGRATION_AND_PPO_RECOVERY.md。
