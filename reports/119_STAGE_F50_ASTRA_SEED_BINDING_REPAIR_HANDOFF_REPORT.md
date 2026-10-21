# F50 Astra 修复与交接报告

状态：ASTRA_REPAIR_READY_FOR_SOL_REVIEW。开发证据不是完整 V1/V2，也不是科学补审计通过。原 CAL640 / 正式6400 局继续只读、效果封存。

## 授权、窗口与模型

- 实际执行规格：`prompts/96_STAGE_F50_SEED_BINDING_REPAIR_AND_REAUDIT_PROMPT.md`。
- 分支：`codex/stage-f50-seed-binding-repair-and-reaudit`；基准 `4e318ae516172f0275f0d809f0bd1ed9502d12c7`。
- 独立受管工作树：`C:/Users/Lenovo/.codex/worktrees/f50-seed-binding-repair-and-reaudit/波多黎各`。新输出只在此树，旧树不改。
- F50 最早恢复请求时间：2026-10-21 14:51:27.476+08:00；旧规划时间2026-10-20 14:30:08.238+08:00仅作历史关联。
- 本次实际 Astra/high/Standard 配置由真实 turn_context 核验；下一阶段须实际 Sol6.1/xhigh/Standard 独立检查。没有自动切换模型，也没有代签 Sol 接受凭证。
- 17:30 Astra交接，18:00冻结并进入V1，硬截止2026-10-22 08:30。所有门槛和预算保留原规格，不以开发提前完成重置窗口。
- 开始实际周已用34%为历史读数；15:41:22交接新API观测38%，约62%剩余，reset1793082816，原证据独占保存在工程根 `quota_observations/astra_handoff.json`。未知额度不准入。45%停新增开发、48%停新阶段、50%仅安全交付；新50%上限覆盖旧60%剩余目标。

## 根因与必要修改

F49失败发生在真实回放开始前：旧helper默认G1_REPLAY，而F49工程manifest仅有新阶段命名空间。原定向检查没有把所有消费者放入正式manifest、插件及证据环境。F49失败记录保持原样。

本轮在 `tests/training/validation_seeds.py` 引入显式协议、阶段和回放命名空间绑定。新协议仅接受TARGETED/V1/V2及其冻结REPLAY空间；manifest/SHA使用同一读取字节，拒绝部分绑定、错协议、错SHA、缺键、非法整数、越界offset及旧新环境冲突。没有新绑定时保留旧G1/G5/TARGETED行为。原 `replay_seed()+1` 改为受保留范围约束的 `replay_seed(offset=1)`。

`f50_validation.qualification_environment` 为定向与完整验收共用环境；全部五个正式插件同时加载。扫描发现4个消费者文件、7个调用点，含offset1。历史测试替换manifest时显式清理新绑定；不借用科学种子、任意旧别名或运行时全局变量绕开协议。

F50使用独立上下文、输出、窗口、输入身份、种子、源码及原生登记。保留旧算法，只有显式新上下文分支进入F50工程仪器。Astra审查又发现新输出路由误用F49变量，在完整验收前修复为明确F50短目录边界，并验证真实历史worker和发布竞争。

历史F44上下文测试需要的原window/source_manifest从实际旧资产只读复制到新树，逐SHA绑定；没有重跑prepare或改写旧窗口。F46合成数值失败测试使用已过期历史截止，导致尚未到达预期注入就超时；仅把新树的该单元测试期限设为当前有界测试lease，保留原数值失败与历史审计断言，旧实际运行deadline不变。

## 开发验证与失败保全

所有命令通过有界、自登记、私有Job的 `scripts.f50_dev` 执行；完整命令、退出状态和日志见工程根 `commands/<label>/`。pytest成功项逐节点检查setup/call/teardown，不能仅凭终端通过数。

| 证据标签 | 实际结果 |
|---|---|
| targeted01 | 130通过、1失败，75.00秒；F44上下文缺少只读fixture，原记录保留 |
| fixture01 / fixture02 | 首次查错旧F44目录失败并保留；实际目录确认后新建fixture成功，未改旧资产 |
| targeted02 | 100通过、1失败，7.75秒；合成审计单元测试先撞旧期限，原记录保留 |
| targeted03 | 107通过，121.51秒；真实H/F21深目录整局、保存/恢复/跨进程恢复/语义回放、fsync正逆序与清理/竞争/隐私回归 |
| contracts01 | 166通过，193.80秒；新种子绑定、原数据损坏拒绝、完整合成统计独立校验，以及F47—49暂停恢复、Git失败/超时、嵌套Job等 |
| archivedworker01 | 5通过，78.18秒；F50/F49输出边界、旧临时文件真实竞争、四worker更新恰好提交一次、真实评测worker |
| collection03 | 收集1464项；原1400项全保留，继续映射1371/1303/1134历史节点，不只比较总数 |
| static02 | 全仓Ruff、完整格式列表、src mypy72文件、脚本mypy106文件、compile通过；早期mypy2项失败修复且日志保留 |
| finalchecks01 | 修正输出路由后全仓Ruff、修改文件格式、全部阶段种子与路径预检通过 |
| frontendtest01 / frontendbuild01 | 前端6测试与构建通过；依赖独立复制到新树 |
| instrument01 | 真实工程12更新+恢复4+旧U等价1；224工程局/56分片、224局记录回放、114影子比较；独立合成统计50值通过 |
| instrumentpostcheck01 | 独立postcheck PASS，无仪器存活和锁，源身份及内容SHA核验通过 |

仪器source_hash为 `AA5619D66B8CE88505A7244526E90D866362620D00B5DB9253DA7A2973D484C7`。仪器及postcheck完成后才修正输出路由并追加2项边界回归；上述开发检查跨候选源码修订，绝不冒充同一冻结源码的V1/V2。原生仪器、历史测试训练更新均属工程，科学新增更新/对局为0。

当前种子manifest SHA：`38574CCE74F8E3EEE3E1EF5D93A9A37BE55429E5DCF1386CA111244B95935319`。V1/V2短目录journal临时路径上界233字符；annotation上界302字符，需要内部扩展路径，刻意深目录测试保留。无实际UNC共享，UNC真实文件访问未验证，仅转换回归。

完整开发日志与SHA索引：工程根 `development/astra_evidence_summary.json`（SHA `CD3A0C0616DFBEE2FE9B3D435695608CC30C3952586AE203837A7CAC59E02B99`）。通过批次107/166/5分别具有321/498/15条完整三阶段证据。失败批次同样保留三阶段和真实失败节点。

更新开发收集映射时，自动权限审核拒绝“复制后删除旧映射”。改用同树无覆盖原文件归档移动，前后SHA一致；collection01/02原件保留，collection03新建，未绕过删除拒绝。

## 原资产与未完成项

继承362646项原历史SHA记录，补充稳定后续资产后为385312项；继承清单不重新生成，当前仅完成继承/追加，不代表最终重型历史核验通过。F46原输入、H和三个C正式终点、F45事务链仍按原收据绑定。

以下均未启动：Sol独立检查、正式源码冻结、唯一夜间driver、V1、一次预算准入、全量1760事务完整性、固定1600局双路径回放、V2、封存统计、独立数值/最终历史审计及效果发布。预算9小时下限保留。不得把开发真实回放或合成统计当成这些完成凭证。

未新增科学权重、CAL、正式评测或种子；原6400局始终保留。H推荐、F21默认、promotion_status=NOT_AUTHORIZED。F46—F49原失败历史不改写。

## Sol交接清单

1. 先核验实际Sol6.1/xhigh/Standard turn_context、当前时间及新额度；未匹配只读监督。读取本报告和 `astra_handoff.json`，不要重复prepare、种子分配或继承基线。
2. 独立检查种子绑定/全部消费者、全插件环境、历史fixture边界、失败交付和原生Job安全。必要调整只能在V1前；任何完整验收失败即真实交付，不循环重跑。
3. 通过后独占写真实 `handoff_acceptance.json`，包括接受模型、时间、检查证据和提交；所有代码/测试/协议修改先本地提交并确认clean。
4. 运行 `python -m scripts.f50_run freeze`。该阶段会请求新API额度，聊天侧独占写入请求对应的真实观测，不复用本报告38%。冻结后逐Git blob核验全部执行依赖。
5. 仅在18:00前以及本地冻结、安全、额度条件通过后启动一次 `python -m scripts.f50_night launch`。启动代码先完整读取；按实际CLI验证，禁止第二driver或运行中增加保护。启动后外部核验observer/driver/guardian身份及持句柄Job证明。
6. 唯一驱动推进V1→额度/一次预算→完整性→固定回放→V2→封存统计→独立审计→发布→交付/postcheck；心跳只监督和提供真实额度，不派发科学任务。
7. 正式全部门槛通过后才能发布效果。收尾须核验报告与收据SHA，并在observer实际退出后聊天侧对完整登记集合进行原生双快照及锁检查。

Astra证据writer核验时509项登记身份已退出（只允许该writer自身），无controller锁。该内容凭证不能自证writer退出；交接结束时聊天侧再做包括后续Git/报告writer在内的外部全集合核验，结果见最终交接索引与工具证据。

## Git与备份

本报告与全部必要执行源码、测试、协议将作为一个逻辑完整修复提交保存到F50开发分支；实际commit及最终clean检查写入工程根 `astra_handoff.json`。当前尚无源码push，保留协议规定的源码与终局报告各一次30秒普通push。GitHub备份与本地源码准入分开，模型/原片ignored，不声称GitHub模型备份。未合并main、未创建或修改Tag、未改用户服务。
