# F55R admit CLI修复与开发QA检查点

记录时间：2026-10-24T12:45:28.518049+08:00。这是中间检查点，不能据本文证明后续阶段或writer/observer已退出。

## 当前结论

- 工程：candidate03定向QA完整PASS；唯一instrument03及独立postcheck03顺序任务正在运行，完整body尚未派发。
- 科学：NOT_ASSESSED。无新轮Q1、bank、pilot、CAL、formal、DEV、Q2或正式预算/准入通过；无官方binding/source_manifest/freeze/night launch。原F55保持工程失败、效果未评估。
- 安全：safe_to_sleep=false。274个先前登记身份在QA工具退出后由聊天外部全主机双快照证明全部ABSENT，无排除/锁；这不表示当前instrument或本报告writer已经退出。

## 修复和隔离

使用独立分支codex/stage-f55r-admit-cli-recovery，从4b5a1f1aff65f0d00c00bb14e2faf1ae2f9d760e开始。协议stage_f55_role_state_replay_v2、window0002、新运行/工程根stage_f55r_admit_cli_recovery。T0固定2026-10-24北京11:54:21.918，截止仍2026-10-26北京08:30（1792974600）。

admit只在真实准入完成后返回{**value, "status": "ACCEPTED"}；预算原落盘结构保持无status，CLI继续严格读取必需字段。同步迁移源码路由、窗口/种子/进程/历史身份，不改奖励、网络、KL、样本量、统计判据或挑选规则。

开发独立审查发现并修复私有Job绑定前登记异常可能留下悬挂child的回收路径；candidate02真实peer失败测试又暴露Job异步退出时的WinError5竞态。candidate03仅在原held handle获得实际退出信号后确认结束，等待不超过原finish与5秒两者更早值；超时/未知继续拒绝，Job.close自身异常仍传播。官方Win32依据：
https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-terminateprocess
https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-waitforsingleobject

原F55只读Report137：C:\Users\Lenovo\.codex\worktrees\f55-role-state-replay\波多黎各\reports\137_STAGE_F55_ROLE_STATE_REPLAY_REPORT.md；原字节SHA CD76D14EC0D697A08F046FC3874EAC776DE8283920238F015D2404DFD563BB0F。原源码freeze、额度、lease和失败未改动；原bank/pilot/CAL只作历史。新轮prepare/历史/registry/种子仅完成一次；588619原record继承并追加到656637项，重型历史SHA尚未运行。初始registry、格式化前descriptor及AST相同证明保留development/prepare_initial；仅新descriptor格式化哈希刷新后已真实重做14上下文校验，没有重复prepare或分配种子。

## 同candidate03实测

binding rawSHA：E08E8C365AE19D0D03A5043FB2C899C0666DB600A804568C57BC24E0FE3B33DF。
source fingerprint：313D92EC44F716F5AB372CE6DAD79B8898A24E1971531E6C6DBA88D254335C98。727个执行依赖、672模块/namespace。collection03实际1808节点，保留原F55的1792及全部更早映射。

- contracts03：53节点、159个setup/call/teardown全PASS，含16个新增CLI/回收边界节点。真实独立子进程经解析、main、admit、预算/收据落盘、JSON和退出；隔离副本复现原KeyError，修复后退出0且stage=admit/status=ACCEPTED；预算不足、过期、额度不可用、窗口/源码不匹配、不完整pilot、重复准入及Push失败均覆盖。
- compat03：214节点、642三阶段全PASS，75个真实spawn入口/82调用点，绑定SHA完全一致。
- static03：九命令全部原生正常退出0，含Ruff check/format、mypy src/scripts、compileall、10随机局、2跨进程回放、6前端测试及构建。
- QA父exec92201已实际退出0，完整wall=657.774088382721秒。执行日志、事件、原生receipt、源指纹和SHA索引见development/candidate03/checkpoint_evidence_index.json；索引SHA 22B1700CC3B7DC6DAC5ACEDD7743D35D36D9AC139D58EA08492A0A19625559FC。

前端依赖仅从锁文件完全相同的原F55依赖只读复制到新node_modules；无联网安装或旧树写入，不进Git。工程CLI仅替换外部quota/push边界，使用ENGINEERING_DOUBLE_NOT_REAL_API标识；假凭证/工程结果没有进入生产准入。旧失败cli_contracts01（路径/临时目录）、cli_contracts02（缺只读.git定位）和candidate02的30 PASS后peer回收失败全部保留，不能拼跨候选PASS；工程seed负向副本原字节、原路径/SHA映射独立保留，生产坏authority拒绝未放宽。

只读子代理/root/f55r_readonly_review已完成代码/CLI/隔离/截止审查并结束，未写文件、执行项目代码、运行测试、启动科学任务或派生代理。独立会话已核model=gpt-6.1-sol、effort=xhigh；service_tier字段未提供，未将其声称为显式Standard证据。该审查不能替代instrument、完整body或正式冻结验收，主代理继续负责后续实际核验。

## 当前唯一活跃任务和后续

instrument root：C:\Users\Lenovo\.codex\worktrees\f55r-admit-cli-recovery\波多黎各\runs\engineering_validation\stage_f55r_admit_cli_recovery\instrument_targeted_50a46a4c。父14864/ticks134372904474424010、instrument14764/ticks134372904499368848在最近观察均由Nt全主机/SystemPID4/GetProcessTimes交叉MATCHING_ALIVE，Job首指令前绑定/held-handle IsProcessInJob为true；原件commands/instrument03、development/candidate03/instrument_launch.json及observations/instrument03_started.json为准，不要求旧PID永久存活。

固定instrument_finish_at=1792818649.4767878，parent_finish_at=1792819249.4767878；父exec22056只顺序运行instrument03→postcheck03并写真实evidence/native proof，不会自动body或科学Q1。不得重启/延长或并发第二重型任务。

二者实际PASS、完整归属退出且指纹不变后，唯一新body以9000秒原生上限运行1808节点/5424三阶段。完整PASS后再本地提交、逐Git blob核验、排他复制官方原件、主代理真实接受、fresh freeze API、一次freeze和唯一night launch。正式Q1/后续冻结阶段失败直接真实安全交付，不在冻结轮修补循环。

start新API周1%、ordinary=true、Pro、reset1793418493，只是start凭证；之后freeze/admit/closing必须真实新请求新观察。未购买或调用reset。

最晚24日19:00冻结并启动Q1，Q1≤9000秒/21:30；bank/pilot/CAL固定累计7200/14400/21600秒，25日04:00前正式准入。正式预算只用本轮完整实测保守公式。26日07:15停计算、07:30禁新网络、07:45内容/必要回收、08:00worker/guardian/writer退出、08:10observer及聊天外部证明、08:20交接暂停、08:30全部归属native实际退出；任何更早lease优先，时间不足不缩量、不删验收、不延长。

## Git与归档

当前Branch：codex/stage-f55r-admit-cli-recovery。当前HEAD：4b5a1f1aff65f0d00c00bb14e2faf1ae2f9d760e（本轮尚未创建新Commit）。工作区有本轮执行源码/测试/新Prompt/文档及本报告的未提交修改，暂存区为空。未Push，远程新分支尚未创建；源码和终局报告各最多一次30秒普通push。可靠本地提交独立满足备份门槛，不把模型/原片称作GitHub备份。

未合并/修改main，未创建或修改Tag，未强推或改写历史。是否合并需用户决定，本轮没有请求合并。Prompt：prompts/104_STAGE_F55R_ADMIT_CLI_RECOVERY_PROMPT.md。Report：reports/138_STAGE_F55R_ADMIT_CLI_REPAIR_AND_DEVELOPMENT_QA_CHECKPOINT_REPORT.md。本报告无根目录重复副本；未覆盖137及更早报告。
