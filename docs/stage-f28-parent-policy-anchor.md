# F28：固定父策略KL约束与保留对照

协议 `stage_f28_parent_policy_anchor_v1`，从原F21 r0A权重及完整Adam初始化；
六运行s0C/s0K、s1C/s1K、s2C/s2K。两臂学习率0.000075、20%冻结P0/P1/P2池、
标准PPO及额外角色熵0；唯一干预是父策略到learner的前向KL，C系数0、K系数0.10。
温度1，所有实际learner rollout样本等权，参考只读取相同合法观察/mask，不调用act。
参考模型eval/无梯度，不在Adam中；策略共享主干受约束，value输出没有直接蒸馏损失。

## 执行

```powershell
python scripts/train_stage_f28.py --mode preflight --workers 4 --stop-at 2026-10-08T13:00:00+08:00
# G1后本地提交核验，再自动执行：
python scripts/train_stage_f28.py --mode all --workers 4
python scripts/train_stage_f28.py --mode status
python scripts/train_stage_f28.py --mode pause
```

status只读，pause只提交唯一请求，不创建实验。用户明确提供新的截止后才恢复：

```powershell
python scripts/train_stage_f28.py --mode all --workers 4 --resume-paused --stop-at <新截止ISO时间>
```

实验manifest永久冻结首次实施时间和科学设置；窗口另行冻结deadline、前窗口安全closure。
本轮北京时间10月8日13:00截止：12:30停派发，12:45计算结束，12:55关闭网络，12:59最终回收。
完整G1后以max(3600,1.25×G1完整命令耗时)预留G5；正式评测完成时间为计算截止减预留，
再提前900秒停派发，最晚11:45结束/11:30停派发。初始化300秒、任务900秒；全量验证受总截止。

## 损失和恢复

保留F20更新顺序和所有PPO项；F28局部updater只在同次backward/梯度裁剪之前添加
0.10×KL(parent||learner)。参考分布每次rollout按512批次no_grad缓存，四轮更新复用。
C路径跳过参考损失，更新后只读诊断；零系数需与F27 P20两次完整update精确一致。
不新增Adam step、不改变动作/采样/GAE，不消费旧回放或真人数据，不现场调系数。
参考构造使用fork_rng，全部构造后最后恢复collector及全局RNG。

父SHA为580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349，
原累计样本2348576、update1153须实际读取。按父配置严格加载后仅改lr，不改变moments/step。
恢复身份另绑定beta、方向、温度、范围、参考模型/配置及objective哈希，加载权重前拒绝差异。
兼容字段stage_f24_state内部身份为F28。latest.json唯一提交事实，模型/Adam/环境/课程/
对手/全部RNG/计数/遥测完整读回，当前/上一代和65536/131072里程碑保留，损坏提交不回退。

## 数量和验收

pilot六路各16384样本/8次update；504校准分片；正式六路各131072/64update，
两次六运行公平屏障；4704正式分片/18816局。参考策略只用于训练，不参与评测加载。
两臂池样本15%-25%，非池条件floors同旧五组，不通过不追加采样。
新种子从380000000有界扫描，精确排除F27及此前全部实际/预留空间。
仪器训练重复960000041、8196episode、stride1000003范围，实际游标独立记；整局使用旧seed。

G1/G5包含全量pytest、全范围Ruff、新格式、mypy src/三个入口、compileall、10随机局、
2seed跨进程replay。继承事务/控制器/窗口测试，新增KL数学/梯度、零系数等价、C/K换窗口精确恢复、
身份拒绝及冻结参考保护。PARENT/K仪器终点×M2/X01/D03/H03同/跨进程共64局。
历史兼容插件保持原用例范围；独立缓存前缀f28_g1/f28_g5，旧测试临时根使用runs/f27_f28_<stage>_pytest_tmp
以继续原插件的路径范围，不扩大它来隐藏失败。

G1后本地已核验开发提交是准入，GitHub每次30秒最多重试一次，失败PUSH_PENDING继续计算。
源码冻结后语义问题停止交接，不现场修改继续。暂停不续时；已完成任务和计时不重写。
COMPLETE重入只核验，不创建窗口。未知退出NEEDS_HANDOFF，主动/窗口结束安全排空PAUSED。
独立watchdog核验PID/创建时间并回收自有进程，正常阶段交接凭证与异常退出区分。

## 统计和交付

固定28桌/7模型/24seed，全部分片齐全前只读进度。K-C、K-PARENT、C-PARENT三比较，
四座位先配对平均，3重复×24seed交叉bootstrap10000次，seed28028；22非POOL桌为主指标。
候选须主改善>=0.10且区间下界>0、至少2重复正且全部>=-0.10、POOL绝对收益与相对非劣、
五控制桌及X01逐桌排名/第一组保留、全部28桌点估计和宏平均保留，以及完整性/G5通过。
主指标通过但其他不足RETENTION_SIGNAL_WITH_TRADEOFFS，否则NO_SUPPORTED_PARENT_ANCHOR_REPAIR。
非COMPLETE统一NOT_ASSESSED，promotion_status=NOT_AUTHORIZED。

Prompt66完整保留实际用户规格，Report70记录完整统计或缺失、真实时间/worker累计、哈希、G1/G5、
Git及安全退出。未知时间null。权重/运行数据忽略，不宣称Git备份。保留33历史未跟踪，
不改main/Tag/D0/H1，不自动下一轮；交付后暂停静默续查。

## 2026-10-07主动工程暂停

用户在本次实施期间补充：今天13:00临时出门，需要熄屏。该指令停止本窗口的自动推进。
保留原manifest和窗口0001的原始截止记录，另存user_requested_early_stop.json及唯一暂停请求；
安全关闭后状态为ENGINEERING_CHECKPOINT，原因USER_REQUEST，不生成实验终止final.json。
已完成43项F28定向测试（含真实两次更新恢复、C与F27等价、64局重放）及七项静态/冒烟检查。
完整全量pytest尚未运行，G1尚未准入；pilot/校准/正式训练/正式评测均为0。
代码及证据按工程检查点提交，正式source/input/seed/budget/READY仍未冻结。

用户明确给出新的可用截止后，先从工程预检恢复：

```powershell
python scripts/train_stage_f28.py --mode preflight --workers 4 --resume-paused --stop-at <新的授权截止ISO时间>
# 完整G1通过、源码冻结、本地提交核验之后，再执行all。
python scripts/train_stage_f28.py --mode all --workers 4
```

不自动沿用旧10月8日13:00授权唤醒，不将本次仪器checkpoint当作pilot或正式模型。

## 2026-10-08第二窗口

本窗口获明确实施授权，截止北京时间2026-10-08 12:00。沿用原manifest，
由第一窗口实际安全关闭凭证追加0002；旧名义截止保留。先完成完整G1，
再核验正式本地源码提交并执行all。11:30停止派发训练/校准，11:45结束计算，
11:55结束本地交付及网络启动，11:59最终回收。正式评测按实测G1预留G5，
最晚10:45结束、10:30停派发，实测预留更大时进一步提前。

```powershell
python scripts/train_stage_f28.py --mode preflight --workers 4 --resume-paused --stop-at 2026-10-08T12:00:00+08:00
# 已由工程准备追加0002时，preflight不再次传resume/stop参数。
python scripts/train_stage_f28.py --mode all --workers 4
```

每次实际pytest执行使用独立basetemp并记录execution_command，保留前次仪器证据。
验收缓存仍绑定规范命令、源码/运行时、日志哈希和完整退出码，不拼接部分pytest。
本窗口Prompt67、Report71独立归档；窗口不足安全暂停，恢复需新的明确截止。
