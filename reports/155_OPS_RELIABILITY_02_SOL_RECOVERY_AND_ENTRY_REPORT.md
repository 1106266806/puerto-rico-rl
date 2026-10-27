# OPS_RELIABILITY_02：Sol真实恢复资格与正式入口失败

日期：2026-10-27。执行规格Prompt116；截止为北京时间2026-10-29 08:30。
源码提交：`cedb1b0e83bfbe2cabeef8da61c83a502c910374`，分支`codex/night-auto-recovery`。

## 结果

**本轮实验未完成。** 最终候选组件/入口预演通过，但正式资产根目录的部署布局未被完整覆盖，
唯一正式driver在科学阶段派发之前封存`NEEDS_ASTRA`。正式训练0/72更新、0/147456样本，
检查样本0/18432，固定基线0/512局、回放0/128局；科学结论`NOT_ASSESSED`。
没有缩减规模后标成PASS，没有新训练增益、策略强弱或晋级结论。

失败原因不是修复额度耗尽。正式账本`REPAIR_STARTED=0`；也不是时间窗口不足、模型损坏或数值异常。
停止来自控制器前置源码清单检查，尚未进入适配器诊断/修复闭环。

## 已真实完成的能力与验证范围

- 实读本聊天完整有界16MiB二进制尾部turn_context，配置为`gpt-6.1-sol/xhigh`。
  service_tier缺省，仅按默认解释，不声称独立证明Standard。全程单主代理，未新建子代理。
- 新执行清单、资产与证据命名空间独立，旧OPS01/F55终态、窗口、资产及失败原件保留。
  `src/`游戏与PPO计算实现无修改；规则、奖励、超参和原F21输入保持原身份。
- 固定F21字节SHA为`580cbf55fa05022f126656e28758b0445d2e8e1dbf94befac44f0b5ab2a6d349`；
  配置SHA为`a5003f1a2c493c092ea424dff423b423a3fca77cb6280defb0391ea239984437`。
  主副本/备份独立文件核验，实际从备份恢复并加载模型和完整Adam。
- 最终252份源码/协议依赖双副本保存；从C盘备份恢复源码到隔离目录，并使用恢复代码实际加载模型与Adam。
  证据`runs/engineering_validation/ops_reliability02/candidate_source_backup02.json`。
  未证明C/D物理设备独立，只声明防误删备份；模型/raw未通过Git远程备份。
- OPS02主/资格、训练/评测70个登记种子互不重叠。仅证明本协议内隔离，不声称排除缺失历史中的种子。
- 持久化Sol请求与独占领取、上下文绑定、只读诊断、精确保障文件修复、受保护验证、控制器唯一提交、原点恢复已实际接通。
  正常等待没有900秒等待子进程，也不会反复增加修复次数；过期/冲突回执拒绝。
- 保障函数接入真实清单读取、UTF8输出、实际PPO子进程参数传输和报告发布。
  一次真实子进程更新与直接更新的模型、Adam、RNG和环境状态解码精确相等。
- 最终源码真实Sol预演：实际跨cwd清单读取发生FileNotFoundError；第一候选被原验证器拒绝缺失路径静默接受，
  第二轮补齐严格解析，由控制器重验、Git提交并从第4更新恢复。与连续8更新路径的完整科学状态及下一批精确一致。
  这是资格种子上的两路径证明，不能代替正式三个种子的九路径验收。

## 原始资格与失败记录

| 项目 | 实测结果 | 原件 |
|---|---|---|
| 初轮沙箱测试 | 原子硬链接被沙箱拒绝，10 FAIL/4 PASS；失败目录保留 | runs/ops02_unit01 |
| 首轮原生桥接测试 | 12 PASS/2 FAIL；测试夹具沿用过期旧网络界，随后改为显式受控夹具时间 | runs/ops02_unit02.xml |
| 桥接边界 | 16 PASS | E/development_checks/unit03 |
| 第一候选全量资格 | 91 PASS/474.14秒，三项静态检查0 | E/qualification/1793090364573381400 |
| 真实PPO参数传输 | 17 PASS/53.93秒 | E/development_checks/argv_worker01 |
| 最终候选全量资格 | **92 PASS/516.46秒**，format/Ruff/目标mypy均0 | E/qualification/1793091997696181300 |
| 最终源码真实Sol预演 | 正常退出0，两轮修复含失败重验，完整状态及下一批精确一致 | E/rehearsal02、E/chat_rehearsal02.json |

E=`runs/engineering_validation/ops_reliability02`。全部早期失败和第一候选原件保留，没有删断言或覆盖旧资格。
本次mypy为相关24个文件及`--follow-imports=silent`；不宣称全仓mypy通过。
Report154记录的旧`train_stage_f11.py:118、543`两处类型问题未被本任务修改。
schema2组件沿用已提交的按根因十轮规则；旧schema1测试在独立资格命名空间运行，未改其原断言或旧终态。

## 正式失败的具体原因

正式主资产根目录为`D:/PuertoRicoArtifacts/OPS_RELIABILITY_02`，其中同时存在资格预演子仓库
`rehearsal01/`和`rehearsal02/`。工厂生成的主控制仓库`.gitignore`只排除`runs/`、`inputs/`和`night_plan.json`，
没有排除这些资格子仓库。Git的`ls-files --cached --others --exclude-standard`返回目录项`rehearsal01/`，
源码库存核验只接受普通文件，因此抛出`RecoveryBlocked: missing/nonregular source: rehearsal01/`。

实际终态位于主资产`runs/night/events`，plan SHA为
`5167773cf966457a3ac647bcb14c660b0223592e9299e59f26197ca8b121dd17`。
没有`STAGE_STARTED`，正式科学事务为零。driver、observer及外层作业结果均保留退出码2和私有Job关闭原件。
原正式manifest SHA为`0ae1e3b61c74dc682f4f2053fd1c631bcee9360568e9d617579ca1f42139d420`，
原准入和最终失败记录都不改写；准入记录不能替代后来发现的生产部署资格缺口。

资格CLI和代码一致，但资格主目录是干净的子根，未覆盖正式父根同时包含预演Git子仓库的布局。
因此不能把92项PASS推断为正式部署的全部前提已获证明。

## 交接与约束

`.gitignore`和新根因`control_inventory_namespace`不在已冻结的五个保障文件/根因范围内。
用户批准的规格规定越界根因立即交接；没有为该简单问题改名套用已有ID，也没有重开`NEEDS_ASTRA`终态或另起driver。
本次升级由冻结范围规则触发，不代表Sol难以修复或十轮额度用完。

已用Git**单命令临时**排除规则证明：排除`/rehearsal*/`后，库存返回9个正确的普通源码文件；
没有修改生产`.gitignore`、永久Git配置或冻结源码。可审查补丁位于
`E/handoff/proposed_inventory_scope_v2.patch`，`git apply --check`退出0，未实际应用。
补丁SHA：`1a696fc07deac0d2ee47b1c122ef18a80c5289d324badf77445ac9c2a4105db7`。
初始非正式补丁草案保留，实际交接采用v2和`patch_check.json`。

Astra需审查准入前恢复范围修订：在新候选中修复控制仓库库存边界，增加包含两个预演Git子仓库的真实生产布局回归，
将库存校验放到唯一启动claim之前；保留原终态、失败、0次实际修复消耗及全部资格账本，不移动29日硬截止。
在该审查前不启动第二driver，不修改现有白名单。完整交接原件为`E/handoff/handoff.json`及C盘独立副本。

真实意外故障共1个根因，Sol安全解决0个（0/1）；授权修复范围内的真实故障分母为0，比例不适用。
预登记Sol预演、合成测试另列，不计入真实解决率。“80%以上”尚未获得本轮真实事件支持。

## 安全、备份与归档

启动前完整union核验2980个登记身份，无存活/UNKNOWN/排除；正式driver结束后复核2991个登记身份亦全部退出。
范围覆盖E、主资产、两个全量资格basetemp根以及本轮全部边界/真实PPO单测临时目录，包含其中Git子命令。
双Nt全机快照均经System PID4和自身GetProcessTimes交叉验证，ticks使用Python整数/字符串。
以上是阶段证明；报告与最后writer不能自证退出，最终交付/最后writer外部证明另见E内后续收尾原件及聊天工具实际退出结果。

源码、输入、冻结清单、资格和交接均有独立本地副本；远程源码备份单独记录，不将模型/raw称为GitHub备份。
本报告选择性提交到开发分支；保留33项原有未跟踪Prompt，不改main、Tag、旧历史，不强推、不自动晋级。
Prompt归档：`prompts/116_OPS_RELIABILITY_02_SOL_RECOVERY_PROMPT.md`。
Report归档：本报告155。全部内容交付和最后writer外部退出完成后暂停f39-f41，其余17项保持暂停。
