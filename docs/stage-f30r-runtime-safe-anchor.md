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
