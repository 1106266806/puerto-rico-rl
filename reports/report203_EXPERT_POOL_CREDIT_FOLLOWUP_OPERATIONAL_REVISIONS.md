# 接续资格的独立保障修订02/03

2026-11-01约21:24，北京时间。本报告接续报告202，是工程修订和活跃作业交接，不是最终结果或生产准入。

## 保持的验收

两臂C0M/C1M均已完成原64号全状态base/cold/logger、采样137步中断/恢复、优化7步中断/恢复。14条命令含4个故意中断，10次完整更新均为工程夹具，不进入生产预算。contracts04十五项与analysis_contracts01两项通过；worker退出、IPC、原生owner/监控故障资格已通过。

原冻结执行仍为e74a9db，execution SHA f92f1520c0d9e05455858c5beb877f73e408d4978e62065db6aa25cfe13e9e32，307个源文件逐一未变。后续保障修订只增加独立操作脚本，旧训练数学、输入、模型、专家和已有恢复资格不变。

## 修订02：训练启动预留

静态复核发现旧dispatch把训练整段command maximum作为启动预留。最长值按剩余窗口计算时，这会立即耗尽启动预算；发现时尚无生产派发。停止仅等待且无子进程的prepare01，保留其未自然closed事实和operator_stop。

新scripts/followup_op02.py只对训练采用720秒预留（600秒完整单元＋120秒回收），原生Job整段上限和绝对截止保持。两个契约、mypy有限范围和真实原生smoke通过；提交d48fbfb已push。op02 plan SHA ef08b945f55927cc53875f0d9f82c13c0122c62b92ec3ba10cb4081b162960b6。原smoke PID已退出，收据在control/operational02_smoke01.json。

## 修订03：八构造案例的命令预算

fault_evaluation命令在120秒处被原生Job正常回收，closed原件明确TimeoutError和all_job_processes_exited=true。监控资源PASS、错误列表为空；不能因monitor_result为PASS就称命令通过。原资格父进程退出码1，未继续派发旧路径复现。

原因是八个Mayor/仓储构造案例原先采用420秒，本次把它归入120秒故障命令。该检查不是四座位完整游戏块；修订恢复原有420秒有界上限，不改变300秒评测块、600秒更新或07:30截止。保留原fault_evaluation失败，重验命令使用fault_evaluation02，域资格通过显式新路径取证，不补造旧accepted。

停止仅等待的prepare02前，同权限证明commands下103登记身份已全部退出，且prepare02无子进程。新scripts/followup_op03.py两契约及mypy通过，提交13b932d。其plan绑定父停机/原资格预算、旧execution及自身SHA，主体代码未改。

## 当前唯一人口及后续

- qualify03/identity.json线索PID52220/ticks134380130105699192：先重验八案例，然后仅继续未完成的八条纯模式旧轨迹及两条混合资格；已通过训练/原生故障不重算。
- prepare03/identity.json线索PID1248/ticks134380130435319627：等待资格和真实人口退出，依次新场景资格、清单、域ready，随后启动followup_op03.py outer（outer03/controller03）。
- prepare01/02及旧资格父进程已停，不重启、不另起重复driver。每次须同权限核真实PID和精确ticks；上述数字只是检索线索。
- 首次真实定时心跳仍须独立留证；实际automation_id=credit，人工回合不能生成该收据。心跳ACTIVE每30分钟，旧credit-1536不恢复。

当前新增生产更新、F1生产局、F3生产局仍为0。接续目标完整保留：F0全过→256局F1→实测完整预算通过后C0M/C1M各新增64更新→1024局新场景；超时资格不混入数据。预算不足交付资格和诊断，不降规模或延窗。

账本采用不可变追加：资源10/外部系统压力2/资源事件12；临时访问既有windows_temp_access7加本次失败至8，原namespace8记录保守保留（同一物理失败不是两次重试）；dispatch_unit_reservation为一次生产前修复，资格命令上限失败与新重验单独记账。原失败、耗时、收据不删除。

截止仍为2026-11-02北京07:00修复/下载、07:30计算、08:00内容、08:10写入/Git、08:20外部只读、08:30全部归属进程退出。普通工程Sol继续自主处理；科学或不可信状态按边界升级。最终交付须重新核全部实际进程、模型全状态恢复、原始成功/失败证据双副本及Git，不能以本里程碑代替。
