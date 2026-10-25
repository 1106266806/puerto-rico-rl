# F55S 并发登记修复、真实回归与保留资格预算评估

本轮仅修复、补验入口和评估时间，不启动科学实验。原F55R、F55S首次驱动与CONT01的失败状态、源码、冻结、lease、额度和Reports139–145均保留。科学结论仍为NOT_ASSESSED；H推荐、F21默认，无晋级。

## 故障及预检漏检原因

原CONT01 observer与driver会同时登记同一个原生后代。两个进程均通过Path.exists检查后，先完成os.link的进程发布成功，后完成者收到WinError183。独占发布本身正确，遗漏的是本地登记层对合法并发赢家的核对；全局登记层已有类似处理。本次实际失败身份为PID15500、ticks134373472828627010。原失败lease/时间问题不是本轮错误原因。

原21项控制入口测试覆盖真实spawn、私有Job、期限、监督者死亡、重复启动及完整退出，但没有把两个登记者都固定到“检查不存在之后、原子发布之前”。顺序重复登记或普通并发运行不能保证命中这个短窗口。原Q1和完整body不能事后声称覆盖了新增修复。

## 隔离修复

原f55_continuation及733核心依赖保持原字节。新增f55_registration_repair候选与registration_repair01工程目录，未创建新正式source_manifest、budget或admission。

本地登记只捕获FileExistsError，读取独占发布赢家，严格要求PID和creation ticks均为真正整数且完全匹配。已存在文件也执行同一校验。首份purpose/owner及原始字节不改写；身份冲突、损坏JSON、错误类型和其他错误均拒绝，不做普通重试。正常可见信息、PPO、Adam、奖励、网络、RNG和样本设计未改。

入口main在非工程夹具模式下明确拒绝科学启动。当前补验只证明这个评估候选；未来若授权生产入口并改变启动限制或绑定，须补验改变后的同一候选，不能把当前PASS冒充未来源码的PASS。

## 最终同候选真实验收

candidate04: PASS; 65 tests / 195 setup-call-teardown records; parent actual NATIVE_NORMAL_EXIT/0. Pytest wall182.04s; complete QA wall201.621878s. Events SHA EEF5FE40A7219A2187477417255E37F1E2120AF973F2EE4E0C2C4C26F534FA77; QA result SHA 411F9571C627745C0AEAAEF5B7C9F0429BBA6ED8D2728FCC75F09C4F120D68F2.

使用原函数、原publish及真实os.link；仅隔离工程目录，用观察式trace双屏障安排真实进程的指令交错：先确认所有登记者已通过不存在检查，再确认真实临时文件已写入并fsync，最后同时释放实际os.link。没有替换被测函数、发布器或文件系统操作。登记目录预先建立，与生产中已存在的native目录一致。

原冻结源码10/10轮准确复现同一FileExistsError/WinError183。修复版双进程10轮、三进程10轮全部成功，登记文件SHA在后续不同观察者登记后保持不变；真实竞争中错误赢家导致两个进程都拒绝。另覆盖错误PID/ticks/float/string/bool/缺失字段/损坏JSON、六个非工程CLI入口拒绝及全部原21项控制生命周期测试。新科学样本为0。

开发candidate01类型检查失败、candidate02/03夹具并发初始化时路径校验拒绝及其后续等待超时均按原样保留，未改成PASS。路径拒绝不是原183，不计为成功复现；最终夹具先建立生产同样已存在的登记目录，并保留额外路径诊断，未放宽冻结核心路径校验。最终candidate04从静态检查到完整65项测试单独完成，没有拼接跨候选PASS。

执行命令：Python314 -B；ruff format、ruff check --fix、ruff check、mypy f55_registration_repair（8个源文件）；全部新py无字节码compile；pytest f55_registration_repair --import-mode=importlib --maxfail=1 -p tests.training.f41_restart_evidence -vv。真实normal/privateJob/heldhandle/期限/observer死亡用例构成端到端smoke。未修改规则、replay/RNG，未重跑保留的重型body/Q1/bank/pilot。

## 保留的资格及证据

- validation_v1.json: AA72B1558C746FC0641ACD6378F164CE5AC28564FECCAF387ABB9F3A39B4A659
- bank_result.json: FC410A58681B3E290293668278B7D2D7C7E0E1C8FF2A15831DF690EDDAD23845
- bank/bank_manifest.json: AEC0EEEBB36E21CAC148C0DA3CD9ACB67BA2C92E5388EEC9172A6DE9089DCADD
- pilot_result.json: 8CBF1188F02643500C168A61380BF1C2B70DA465B39C0C5F172115CCDA29B20A
- Full development:1820/5460 PASS retained, not rerun.
- Q1:all12 /1820/5460 PASS retained; wall8056.065043449402s.
- Bank:512 games/128 transactions, wall765.4844055175781s; Pilot:196608 samples/96 updates, wall1280.8780076503754s.
- CAL:no complete result and0 committed transactions. No formal budget/admission/formal training result.
- Original CONT01 entry SHA BD0ADFB433063FCD37022157500FFF3F3F28F61B88125A7314C7DD9C2D248E85; core frozen SHA B71537237E7343BD6B68897B5C7415C1853494F82E6C19B13BE0E1F5533F3836.

60份原权威及源码已在任何修复前逐字节复制到registration_repair01/original_raw；原件及副本SHA再次全部相同。原始索引SHA：ECA28180D99EDF356E7E99B33F3D151F1CA6DDF53B5D29BACA0B62BF1F2AB67F。原失败报告和失败状态不改PASS。全740702历史SHA、Q2及科学最终审计尚未执行，不因工程补验PASS而宣称通过。

## 仅保留资格、补验入口后的完整时间预算

Assessment Beijing 2026-10-25T13:15:50+08:00; hard deadline 2026-10-26T08:30:00+08:00; remaining **19:14:10**. Compute remaining 17:59:10.

| Stage | Complete original lower-bound reservation |
|---|---:|
| train | 03:33:29 |
| dev_floor | 08:50:06 |
| q2 | 02:47:50 |
| replay | 01:00:00 |
| statistics | 00:30:00 |
| audit | 03:00:00 |
| delivery | 00:30:00 |
| safety | 00:30:00 |

Post-CAL complete minimum **20:41:25** (74485.337630816s); through audit 19:41:25. Even zero-cost repair/CAL earliest completion 2026-10-26T09:57:15+08:00. With the full CAL7200s envelope: **22:41:25**. zero_cost_repair_and_cal_fits=false; PLANNING_ONLY_NOT_ADMITTED. Independent Decimal calculation agrees.

本次按用户要求保留完整body、Q1、bank和pilot，未再加入新完整开发/Q1/bank/pilot的耗时。报告145中的全新轮预算是历史方案，不用于本次保留资格估算。已经发生的修复补验成本已体现为当前剩余时间，不再重复加算。

公式仍为Ttrain=max(8×新pilot实测,9570.715)，Teval=max(10×完整新CAL实测,慢分层外推+1200,25445.181)，Q2=max(9000,1.25×保留Q1实测)。CAL没有完整新实测，所以Teval只能先用固定下限，不能伪造资格或发布正式预算。上表是把修复与CAL耗时都设为0的有利下限，仍不能满足原硬时点；更完整的CAL包络还需7200秒。

仅作较乐观规划：取消25%时长裕量、假设Q2恰等于上次Q1耗时，并借用旧轮CAL392.454秒作时间猜测，所有后续门类仍保留，约需17小时45分41秒。这不是当前完整CAL实测、不是保守准入预算，也不证明能按时验收，不能据此启动。没有缩减样本或删除验收。

完整实验仍包括formal1572864样本/768更新、DEV4480局/1120事务、完整Q2全12命令及1820/5460三阶段、固定双回放224/896、10000次bootstrap、独立raw integer/Fraction/multiplicity<=1e-12和全部740702历史SHA。26日07:15停计算、07:30停新网络、07:45内容、08:00 writer/worker/guardian退出、08:10 observer/聊天双证、08:20交接、08:30全部退出均不延长。中间排程的两小时宽限不延长硬截止。

决定：本轮不启动、不签新准入、不查询额度、不重启旧驱动，f39-f41保持PAUSED。

## 安全、Git与下一步

After QA, all9290 exact native identities plus167 legacy records passed two full-host Nt/SystemPID4/GetProcessTimes cross-checks: {'ABSENT_NATIVE_SNAPSHOT': 9134, 'PID_REUSED_NATIVE_SNAPSHOT': 156};0 exclusions/alive/UNKNOWN/locks. Full proof SHA 4ABD3DA25F9F093E7A67EFD124526CCFCA1D478F98687EA1CA0163362E3B8672. The proof writer exited normally after recording this historical population; final report/Git-writer external proof remains pending at report creation.

本报告/收据内容不自证报告writer或Git helper退出；报告落盘和本地提交后，必须由聊天外部只读全量双快照核验全部归属，包括最后writer，方可在最终交付声明安全结束。文内safe_to_sleep保持false/pending外部证据。

分支codex/stage-f55s-lease-recovery；本轮仅选择新增修复包、Prompt107、对应doc和本报告提交。六项原有Prompt修改不纳入；暂存及Git blob结果独立保存在registration_repair01/local_backup_result.json。无push、无main/Tag修改、无merge。模型/bank/raw/轨迹均仅本地SHA索引，不称GitHub模型备份。

后续若另行授权，建议准备独立约26小时连续窗口：先明确保留资格和新结果/种子绑定范围，核验原全部退出，补验任何改变后的生产入口，本地提交和独立冻结；新CAL完整完成后再用真实耗时/慢分层和fresh API计算一次完整预算，全部容纳才进入formal及完整后续验收。约26小时仅规划（完整CAL7200秒+现有后续下限74485.338秒+入口/冻结/交接余量），不构成新准入。新窗口不得覆盖失败CAL目录或复用未经确认的已用/预留种子。若需改变核心或资格边界，应重新核算相应验收；不自动开启下一轮。
