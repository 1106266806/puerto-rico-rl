# F55S独立源码迁移、真实恢复预演与安全交付

记录时间：2026-10-25T18:51:42.729031+08:00

## 结论与边界

本轮源码/路径迁移和工程恢复复核通过。**正式训练和CAL未启动，科学结论NOT_ASSESSED。** 不修改原失败终态，不把工程更新计入正式样本。

原2026-10-26北京时间08:30硬截止、07:15计算截止不变。完整预算已经不能容纳，故没有发布正式budget/lease/fresh准入，没有新科学driver，不恢复旧心跳。

工作树：C:\Users\Lenovo\.codex\worktrees\f55s-independent-migration\波多黎各；分支codex/f55s-independent-migration；迁移ID F55S_INDEPENDENT_MIGRATION01。原计算协议/window0003只是保留输入，新绝对根、迁移ID及源码SHA区分本次工程尝试。

## 原始证据及可复用资格

原F55R/F55S/CONT01、Reports139–147、失败源、Windows事件、原预算/lease/收据均只读。原失败索引60项及副本逐SHA回读一致。未重做prepare、740702历史继承、15上下文registry或正式种子；未重抽替代失败样本，未重发失败CAL清单。

经原件SHA核验保留：开发body1820测试/5460阶段；原Q1全部12命令/1820节点/5460阶段；bank512局/128事务；pilot196608样本/96更新。全部bank事务/512份状态数组及6个pilot终点原件再核验。旧Q1未改写为新入口Q1。

## 修复与原因

原严格源码集合仍为733项，新夜间组件新增文件后不相等；原绝对路由又指向旧工作树。Report147的入口预检正确拒绝，本轮没有把该BLOCKED改成PASS。

新完整清单为**764依赖、154产物、685绑定模块**。缺失、额外项、任一rawSHA、运行时、旧根及错误字面量均拒绝。原733项中730项保持原字节，3项仅扩展迁移身份、继承资格和完整恢复检查。AST证明真实PPO loader除新增检查调用外与原实现相同；奖励、网络、PPO、Adam、课程和采样算法未变。

另发现主工作区stage_f/stage_f4/stage_f34/train_stage_f34已变化。新派生绑定不再静默接受现值，而是选择原冻结副本；raw/LF/CRLF之一必须精确产生原归档SHA，运行仍严格验证所选raw字节。没有回滚或覆盖主工作区。

真实预演暴露并修复了三个工程接入问题：
1. 原路径guard在首个更新前拒绝了范围外预演目录。修正到新工作树合法工程子树，增加直接调用原guard的回归。
2. 对手pickle memo重排导致原字节不同但策略值相同。现比较解码后全部字段，真实策略字段变化仍拒绝。
3. 原worker固定路线/目标命名READY，第二次调用真实Win183。新工程入口给每次调用独占收据，再调用原worker；真实os.link重复拒绝且原件不覆盖已有稳定回归。

candidate01–06的失败日志、源码和清单保留；没有改失败退出码或拼接跨候选PASS。

## 实际验证

最终候选QA08：**22测试、66 setup/call/teardown记录全部passed**；formatter、Ruff、mypy通过，699份Python源码无字节码写入编译通过。QA08绑定最终源码和路由SHA。

真实自动控制资格在migration01/rehearsal03：实际night控制器、持句柄Job和F55 worker完成保存后TRANSIENT故障、完整恢复核验、验证和继续。连同此前失败预演，共2次工程自动恢复尝试，累计125.080380秒。旧BLOCKED账本保留，继承剩余次数、时间及更早截止，没有第三次自动修复。

该控制运行早于最后归档钉住，因此仅复用未变的控制器/worker字节资格，不冒称它运行了最终科学源版本。最终钉住版本另在migration01/rehearsal04完成：
- U/R两路，连续与保存后新进程恢复各两次真实更新，共8工程更新/16384工程更新样本。
- 实际H全Adam、真实512局bank、环境采样、租约校验、事务提交和真实loader；不替换优化器或提交实现。
- 恢复凭证被下一任务消费。模型、Adam、全部全局/环境/独立回放RNG、活动环境、对手、课程和计数与连续执行一致。
- 独立后验比较下一批全部数组、动作、role flags和回放选择/RNG；另收集8192工程样本但不提交更新。
- 8种错误lease/收据/游标被真实接口拒绝，20份已提交产物SHA不变，无第三个有效更新。
- 科学样本/局均为0，formal与CAL均未启动。

通用夜间38项、并发44项原资格与本轮22项分开保留。未来完整Q2仍须原12命令/1820/5460，并补新增/独立104项、312阶段记录，不能删除原节点。完整生产六路/屏障/DEV恢复接入、完整Q2及重型历史SHA仍不是本轮小规模工程PASS。

## 原截止内预算不成立

核算时点：2026-10-25T18:42:46.149493+08:00。
到07:15尚余**12:32:14**，到08:30尚余**13:47:14**。

| 项目 | 不可删预留 |
|---|---:|
| formal1572864/768，保留pilot实测推算和25%裕量 | 03:33:29 |
| 原完整Q2 | 02:47:50 |
| 固定双回放224/896 | 01:00:00 |
| 完整统计/10000 bootstrap | 00:30:00 |
| 独立数值、全部740702历史/权威SHA审计 | 03:00:00 |
| 全夜共享恢复额度 | 01:30:00 |
| 上述固定合计，尚无DEV/CAL | 12:21:19 |

DEV公式为1.25×max(10×完整CAL耗时, 完整慢分层外推+1200秒)，保持全部分层/事务，worker除数只使用一次。即使不可能地令CAL及外推为零，DEV仍至少25分钟，总计算下限**12:46:19**，已超过当时剩余窗口**00:14:05**。还未计完整CAL448/112和新增104项约00:06:56的保守验收预留，实际只会更长。

本轮因此未启动CAL凑测量，没有复用旧F55R CAL作新资格，也不是删CAL或缩样本。07:15至08:30交付/退出时间完整保留。未重算旧decided_at、移动旧T0或续旧lease。依据是完整预算与硬截止不能同时成立，不是旧“晚12分钟”的中间门槛，也未把原16:30条件偷偷后移成新准入。

## 下一独立窗口建议：26小时，需另行授权

不自动启动。建议预留：新窗口身份/源码/路径/必要开发及Q1复验、75真实spawn/兼容、完整CAL和生产恢复适配6小时；formal约3小时33分；DEV须完整CAL实测，规划2小时15分只作示例、不可截断测量；Q2及新增回归约2小时55分；回放1小时、统计30分钟、全部独立审计3小时、共享恢复90分钟、交付退出75分钟。其余约4小时用于实测变化，不能以耗尽余量代替验收。

各项资格逐一证明可继承，不能复用旧时间/额度/lease。4项主工作区归档变化必须以原SHA和明确冻结读取权威处理；不能重算旧catalog值、跳过记录或宣称740702旧SHA已通过。本轮未执行重型历史审计。完整正式预算不成立就拒绝，下一窗口也不会自动开始。

## Git与安全交付

源码提交：b19cd1c、26c5936、8bd1df1、8ab2622、590e869fcd3fd977bd840731d6e67f8a3fe8c247。764项逐Git blob核验通过：52项raw相同，712项仅换行差异；不夸称raw blob全相同。暂存空；工作区保留原字节/换行状态M，不声称clean。main和Tag未改，原33/用户服务未改。远程备份以独立push_result为准；模型/bank/轨迹仅本地SHA索引，不是GitHub模型备份。是否Merge仍由用户决定。

交付前全量外部证据：13030精确身份、167旧浮点身份佐证，全主机双Nt/SystemPID4/GetProcessTimes布局交叉，70个锁释放。只允许当时证明writer自身存活；其后工具实际退出0。报告/最终writer仍须聊天侧外部重新证明，**报告不能自证退出**。最终safe_to_sleep以最后只读全量双快照为准，安全通过不改变科学NOT_ASSESSED。

f39-f41保持PAUSED，旧driver/心跳未恢复，无下一实验。

## 归档与证据入口

Prompt：prompts/109_STAGE_F55S_INDEPENDENT_SOURCE_MIGRATION_PROMPT.md。
工程证据：runs/engineering_validation/stage_f55s_independent_migration下primary_acceptance.json、qa08_result.json、phase_events/migration_08.jsonl、qualification_inheritance.json、independent_f55_postcheck.json、time_assessment.json、artifact_index_extended.json、external_before_report_fullproof.json、report_receipt.json及delivery_postcheck.json。
真实控制账本：runs/engineering_validation/stage_f55s_lease_recovery/migration01/rehearsal03。
最终固定计算源码复核：同目录migration01/rehearsal04。
