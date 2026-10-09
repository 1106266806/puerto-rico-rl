# F30R：安全运行版本与长程父策略约束对照

F30R独立运行，协议stage_f30r_role_weighted_parent_anchor_v1，原F30 NEEDS_HANDOFF及
76次pilot提交保留。新pilot从父模型重跑，不迁移、不累计旧更新。

科学规格沿用F30：U/W各三重复，beta0.10，学习率0.000075，20%冻结池。U全部1；
W仅choose_role权重4，其余1，完整2048 rollout平均归一化1。直接复用冻结F30 updater。
pilot六路32768共96update；正式六路524288共1536update；八公平屏障；504校准、
4704正式四座位分片。完整评测及G5前NOT_ASSESSED，原全部统计门槛和bootstrap30030。

原生进程适配用整数创建ticks，逐条父子关系核验，终止在同一句柄上验证身份。独立
watchdog持有自己的控制器归属；工程guardian独立登记并在最终交付前实际退出。
普通阶段交接要求退出凭证；CLOSING期间禁止派发与新控制器重入。

完整Git/历史来源核验在preflight、恢复准入与最终验收执行。运行身份由冻结的
runtime_context/input/source构造；进度快照核验latest和receipt，不调用Git。
checkpoint沿用原schema及模型/Adam字段，显式填写准入commit，git_worktree_dirty=null，
不执行原保存器的可选Git探测。该元数据变化不是训练目标或轨迹变化。

暂停先停止派发、排空，快照错误仍尝试释放锁，保存NEEDS_HANDOFF及原异常。控制器
内只声明children_drained；完整safe_to_sleep由独立退出核验及交付后复核确认。

入口：
```
python scripts/train_stage_f30r.py --mode preflight --workers 4 --stop-at 2026-10-09T13:00:00+08:00
python scripts/train_stage_f30r.py --mode all --workers 4
python scripts/train_stage_f30r.py --mode pause
python scripts/train_stage_f30r.py --mode status
```

后续正常PAUSED仅在用户明确新截止后resume-paused；未知退出/损坏不自动重启。
首次实施计时不重置，02:00停止扩大工程范围；12:30训练停派发、12:45计算结束、
12:55禁止新网络、12:59最后回收、13:00共享总截止。评测按实测G1提前留G5。
执行依赖、本地提交、输入/种子及预算均须核验；GitHub失败最多重试一次，不阻断计算。

## 第二执行窗口（2026-10-09起）

第一窗口已 ENGINEERING_CHECKPOINT 安全关闭，完整G1的长路径失败及Report75保留。
Report76记录扩展路径发布修复；定向PASS不替代重新完整G1。
第二窗口截止2026-10-10 18:00北京时间；17:30停训练派发、17:45计算验证结束、
17:55交付和禁新网络、17:59回收。首次manifest起点1791479397.661055不重置。

维护监督使用training_window_safety.WindowBinding捕获窗口ID、清单哈希及实际截止，
随后只监督该目录，不跟随新的active_window指针。已有窗口文件变化则保存故障并回收。
commit_reviewed_changes仅处理显式审核的本轮路径；代码已提交时核验现有HEAD，
不要求固定十个暂存文件或空提交。冻结清单与本地提交仍由verify_local_commit逐项核验。
第二窗口维护代码使用独立window2入口，第一窗口辅助代码与证据保留。

完整G1失败后保存工程检查点，本窗口不自动修改源码重试。G1通过后两次同进程、
一次独立进程预检重入，冻结文件字节/mtime不变，再核验本地备份并仅启动一次all。
旧F30的76pilot保持独立，F30R重新96pilot；科学任务和数学代码保持原规格。

## 验证命令进程范围修复（第二窗口关闭后的独立工程任务）

第二窗口完整G1为675通过、1失败，失败于G5命令边界暂停后换窗口。
真实进程回归确认：原register_descendants忽略parent参数，登记owner全部后代，
会把验证命令之外的测试宿主长期子进程计入局部窗口。历史失败异常没有具体PID，
不能据此反推当时唯一命中进程或其可执行文件。

单命令观察现在要求已登记的原生PID/ticks及owner身份，从同一OS快照核验owner
祖先链及具体命令子树，只发布两者均认证的子孙。父进程退出不新增归属；已持久化
子孙凭证保留，仍可回收孤儿。watchdog以parent==owner观察完整控制器树的行为不变。
恢复存活检查使用原生ticks，并在拒绝信息中保留PID、ticks、owner、purpose和窗口。

局部G5测试先检查登记进程实际退出，再写测试关闭凭证；另有真实main/锁/watchdog
两阶段关闭与独立进程换窗口测试，核验首命令凭证及旧窗口字节/mtime不变。
这些属于独立工程回归，不创建生产窗口，不替代完整G1，不修改已关闭的0001/0002。

扩大回归还遇到原生终止失败。为处理检查与终止之间自然退出的竞态，终止API失败后
保存Windows错误码，并在同一已认证句柄上做最多50ms且不超共享截止的退出复核。
只有句柄确实已退出才接受；仍存活或等待失败继续抛出原生错误，不当作成功回收。

## 第三执行窗口（2026-10-10）

基线08362b72d2052da5c0788ebf4fee63c2853e2586，保留第二窗口工程检查点，
0003绑定0002关闭哈希。18:00北京时间截止；17:30训练停派发，17:45计算结束，
17:55交付禁新网络，17:59最后回收。初始接续工程最多90分钟。
Prompt75纳入执行身份，第三窗口维护工具使用window3_副本，原脚本和哈希保留。

preflight_attempts/01和02分别持久化不可覆盖启动声明；最多两次。第二次仅限
首次完整G1正常错误退出并清理、生产0且未冻结、原因明确且不改科学逻辑的情形。
修复诊断/定向检查最多90分钟，新源码身份重新执行全部G1命令；不拼部分PASS。
需要真实retry_admission：原生退出、锁释放、错误/清理凭证、原因及定向证据哈希、
修复起止和新旧源身份。声明工具核验边界，维护入口重新核验实际磁盘和进程证据。
第二次失败或未知退出/损坏均停止交付。此授权不延长窗口，不允许第三次尝试。
G1通过后重入字节/mtime核验、逐文件本地commit准入、有限push，然后单独一次all。
