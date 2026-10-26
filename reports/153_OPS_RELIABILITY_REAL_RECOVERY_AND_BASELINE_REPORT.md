# OPS_RELIABILITY_01 真实恢复与固定基线执行报告

日期：2026-10-26，北京时间。批准窗口的最终硬截止为2026-10-27 08:30，未延长。

## 结果与完成边界

**本轮正式实验未完成。** 唯一正式驱动在第一个restore适配器退出，科学状态为NOT_ASSESSED。
正式提交为0更新、0训练样本、0检查样本、0基线局、0四座评测事务；没有正式统计区间或策略强弱结论。
原计划72更新/147456样本、18432检查样本、512局/128事务、128局回放均未完成。
不使用资格夹具、重复故障游戏或合成统计用例补齐这些数字。

| 项目 | 真实状态 |
|---|---|
| F21资产身份、双独立文件、备份恢复与加载 | PASS；不同物理设备未确认，仅声明防误删副本 |
| 启动前同候选组件及适配器验收 | 74 PASS，410.95秒；formatter/Ruff/mypy原生0 |
| 唯一正式入口 | FAIL；首个restore退出1且缺少绑定收据，driver原生2 |
| 正式恢复三种子×三路径完整8更新 | NOT_ASSESSED，0/72正式更新 |
| F21/Strategic两桌型基线 | NOT_ASSESSED，0/512正式局 |
| 正式回放、bootstrap及独立统计 | NOT_ASSESSED |
| 全部旧进程退出后的路径维护修复 | 75 PASS，473.17秒；formatter/Ruff/mypy原生0 |
| 本轮退出 | driver/observer私有Job关闭已证；最后writer须以后续聊天外部双快照为准 |

75项通过是修复候选的组件/适配器资格，不等于正式入口全流程、72更新或512局完成。
维护修复没有重启BLOCKED运行，没有新正式准入。F55历史、F21默认模型及不自动晋级规则不变。

## 失败原因与处理

### 临界Windows路径

首次源码/原始资格备份时，目标路径长度仍短于旧扩展路径阈值，但增加临时文件后缀后超过传统上限，复制真实失败。
原冻结44395603e22e639c085d6e62e822a307348ce7e7018a1057693aa77256a3977d及部分备份保留，未启动科学任务。
修复在添加临时后缀前统一采用原生扩展路径，包含UNC处理；回归实际加载原提交函数，复现219字符目标失败，
再核对修复后实际复制及SHA。新官方冻结另存freeze_02，不覆盖原冻结。

### 正式入口跨工作目录

启动调用传入相对路径 `runs/engineering_validation/ops_reliability01/freeze_02/source_manifest.json`。
我未在启动时传绝对路径，入口也缺少在登记控制信息前规范化路径的防护。
observer/driver在项目目录中能读取它，restore随后在D盘独立资产仓库运行，将相对路径定位到不存在的资产子目录。
原始stderr明确为FileNotFoundError；不是F21资产损坏、数值异常、训练退化、截止耗尽或F36/F45缺失。

监督器的终态为 `BLOCKED: restore: unknown exit/missing bound receipt`，完成进程树回收。
组件测试通过却遗漏了真实路径跨目录边界，说明正式入口资格没有被充分覆盖。这是本轮工程失败，不能归为策略效果。

已在所有旧进程退出后修复未来入口：`prepare_repository`在切换工作目录前严格解析实际manifest绝对路径。
新增回归传入相对路径，通过真实资产工作目录中的Supervisor/restore/task完成一次2048样本PPO更新，核验提交和原生退出。
该回归与其余测试共75项通过；不修改旧控制、冻结清单、launch claim、失败报告、账本或终态。
生产白名单只允许隔离的scripts/launch.py保障文件；本故障发生在冻结入口范围，不能把维护修复当成获准热修或重启理由。

另保留一次收尾辅助脚本缺少ROOT/src导致的ModuleNotFoundError：实际工具退出1，发生于登记和科学工作前；
补充显式项目路径并在可选导入前登记后完成账本。诊断位于preproduction_repairs/01.bookkeeping_diagnostic.json，
没有把该错误包装成成功计算或独立原生身份凭证。

## 已实际验证的要求

| 要求 | 对应真实证据及限制 |
|---|---|
| 缺失/损坏/同名错误资产、文件别名 | 输入拒绝与真实独立副本恢复/严格模型Adam加载测试通过 |
| 完整状态持久化 | 原SharedPPORollout/PPOUpdater未改；解码比较模型、Adam、RNG、活动环境和下一次更新测试通过 |
| 提交前后中断 | 真实子进程四座游戏中断、恢复、收据SHA不变、结果与连续对照一致；仅夹具资格 |
| 并发登记/重复启动 | 实际竞争写入、相同身份幂等、冲突拒绝和独占claim拒绝通过；本轮没有第二正式driver |
| 时钟/单元/初始化 | 受控时钟及原生超时、初始化和计算watchdog测试通过；未修改系统时钟 |
| observer死亡/无关进程 | 私有Job子进程退出、同级无关进程继续存活，随后由测试负责回收 |
| 长中文路径/编码/权限/磁盘 | 隔离写入与失败提交保全测试通过，未填满实际磁盘 |
| 网络/报告 | 回环连接真实超时有界；报告备份失败后维护不重跑或改写科学输入 |
| 估时与截止 | 总估时偏高不单独拒绝，受验完整单元加保存余量不合适时拒绝派发 |
| 跨窗口 | 短窗口A/B真实进程、修复/验证/提交/恢复、计数与状态一致，旧终态/窗口字节未改，次数和时间继承 |
| 统计计算 | 以种子为块保留四座的10000 bootstrap、RNG55055、Fraction均值和独立linear分位验证通过；无正式512局输入 |
| 工作树清理保护 | 仅引用检查与拒绝凭证；未执行清理或删除 |

上述证据不重新证明F21全部历史训练、不替代F55的740702项历史审计、不宣称排除缺失历史中的所有种子。
已登记的自动代码修复资格只覆盖READY保障故障链；未知退出、缺少绑定收据、数值或身份错误仍停止依赖工作。

## 输入、源码、备份与日志

- F21 r0A原模型：580cbf55fa05022f126656e28758b0445d2e8e1dbf94befac44f0b5ab2a6d349，6608771字节；含8个模型张量和8项Adam状态。
- 配置：a5003f1a2c493c092ea424dff423b423a3fca77cb6280defb0391ea239984437，792字节。
- CPU、Torch2.9.1+cpu、Python C:/Python/Python314/python.exe；每worker一Torch线程，正式派发未进入计算。
- 真实16MiB二进制尾部读取确认gpt-6.1-sol/xhigh；service_tier缺省，仅按默认解释，不声称独立证明Standard。
- 主资产：D:/PuertoRicoArtifacts/OPS_RELIABILITY_01；副本：C:/Users/Lenovo/PuertoRicoArtifactBackup/OPS_RELIABILITY_01。
- 正式冻结：30f4d14dd53c86e0207115701e89fa19ce8ab80d121544b06c81f2773343fb2e，绑定提交be0ca96及74项资格。
- 该冻结242项源码的原字节仍在两份inputs/freezes/30f4.../source_snapshot中，并已再次逐项核SHA。
  当前工作树含后续修复，不能把它误认为旧冻结原件。
- 后续修复提交8b5b620的242项源码与75项资格在两份inputs/maintenance_revisions/8b5b620...中。
  开发清单8a9877ff3f5d339e2c85ce4c94e29c0dbf436ffa42e45ed2a491ec34965470a3不是正式准入。
- 74项资格原始夹具8246文件、75项资格原始夹具8457文件已有D原件和C字节副本；负面测试的硬链接拓扑不作为拷贝后的可执行资格。
- 每个正式事务原本要求备份完成再提交；实际没有正式事务。失败控制、窗口、命令日志、退出及报告另有副本。
- 模型/原始产物仅本地文件SHA备份，不在GitHub模型备份范围。

主证据根：runs/engineering_validation/ops_reliability01。

| 原件 | 用途 |
|---|---|
| qualification/1793027103868783100/qualification_result.json | 74项、四命令、原始输出SHA与私有Job退出 |
| qualification/1793028112267447900/qualification_result.json | 75项路径维护资格；SHA428aca2ff5042d1860103b6ad65f95897f6bb0109a9b9c13cd02157b229a75fe |
| lifecycle、driver_external_exit.json、observer_external_exit.json | driver21448、observer64692及root40368的原生ticks/持有者退出收据 |
| D:/PuertoRicoArtifacts/OPS_RELIABILITY_01/runs/night/events | 原始链式START/restore/BLOCKED终态 |
| D:/PuertoRicoArtifacts/OPS_RELIABILITY_01/runs/night/commands/restore_846a512f44e14aa2b64bf9a1375f8912/stderr.log | 错误解析路径的原始堆栈 |
| source_asset_backup.json | 正式旧源码、资格副本清单 |
| failed_execution_archive_receipt.json | 失败运行、后续修复和备份清单；SHA362254de4365ce7291436a8a3d87545a5c6dd40e348bb770910ecd6615e6a2b0 |
| preproduction_repairs/01.*、02.* | 实际两次工程修复、范围、耗时与前序绑定 |
| formal_failed_exit_before_maintenance.json | 维护前6110登记身份双Nt快照PASS，无存活/UNKNOWN/排除 |
| final_delivery_postcheck.json、external_postcheck_result.json（收尾时生成） | 报告/副本核验及最后writer前的退出观察；writer自身需聊天外部再证 |

## 修复消耗与安全边界

实际统一两轮已用完：第1轮1308.084313099971秒，第2轮649.092503499938秒，
累计1957.176816599909秒（约32分37秒），剩余次数0。原额度不清零，未新增同一夜的修复预算。
预登记故障夹具使用其自己的测试账本，不能返还本轮实际额度。

唯一正式driver原生退出2，observer持有者退出收据已返回，两个私有Job均关闭。
正式退出、全部资格/维修进程和最后writer按E、PRIMARY及项目runs/oq的完整登记并集复核；
双Nt全主机快照包含System PID4，并与观察进程GetProcessTimes精确整数ticks交叉。
最终报告不自证自己的writer退出。最后聊天外部只读复核、实际工具退出及自动化状态必须一起判断。

冻结截止保持：网络07:30、计算07:45、内容08:00、writer08:10、observer08:20、最终08:30。
失败后提前收尾，不为空等到截止。没有新子代理、没有重启F55，没有手派发正式科学阶段。

## Git与归档

当前分支codex/night-auto-recovery，origin为https://github.com/1106266806/puerto-rico-rl.git。

- c97ca7992404634d4f56464c705c61a6c7b140e8：初始薄适配层、真实资格和协议。
- be0ca965ecec07099a58978de6e5471787938360：长路径修复和实际修复额度继承；该版本已普通推送成功。
- 8b5b620da0a949d755445b5456baa66581b6d89d：资产工作目录边界前规范化路径、真实回归及失败边界说明。
- 本Report使用单独文档提交；最终Git提交、普通推送状态见结束时工具凭证。

未修改main，没有创建/修改Tag、合并、强推或历史重写。原33个未跟踪Prompt保留，工作区不称clean。
本次Prompt：prompts/114_OPS_RELIABILITY_REAL_RECOVERY_PROMPT.md。
本次Report：reports/153_OPS_RELIABILITY_REAL_RECOVERY_AND_BASELINE_REPORT.md。
代码是否合并由用户决定；正式实验与策略结论未达到完成条件。
