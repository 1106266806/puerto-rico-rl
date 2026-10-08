# F30：角色选择加权父策略约束长程对照

协议 `stage_f30_role_weighted_parent_anchor_v1`，实施规格完整保存在Prompt69。
U/W均从原F21 r0A严格加载模型及完整Adam，仅将学习率改为0.000075。
20%冻结模型池与原五组课程、PPO、奖励和接口相同；参考始终冻结原父模型。
U父策略KL系数0.10、每决策权重1；W角色选择原始权重4、其他1，完整2048样本
rollout平均权重归一化为1后四轮minibatch复用。只加权KL，不加权PPO/value/entropy。
平均权重相同不保证实际损失或梯度相同，W减弱其他决策相对约束。

六运行每次524288样本/256update，总3145728样本/1536update；pilot每次32768、
总196608/96update；504校准分片/2016局；4704正式分片/18816局。
每65536样本形成六运行公平屏障，共8个，保留每个里程碑及当前/上一代。
事务receipt保存完整update遥测和前一receipt SHA链，checkpoint回收不丢曲线。
诊断KL按当前rollout的角色/其他决策分开；缺类别均值null，未观察到的变化不能写零。

```powershell
python scripts/train_stage_f30.py --mode preflight --workers 4 --stop-at 2026-10-09T13:00:00+08:00
# G1通过后逐项本地提交且verify_local_commit通过，再自动进入：
python scripts/train_stage_f30.py --mode all --workers 4
python scripts/train_stage_f30.py --mode status
python scripts/train_stage_f30.py --mode pause
```

统一锁/阶段守卫；status只读，pause不创建实验。新窗口必须用户明确恢复并提供新截止，
使用`--resume-paused --stop-at`，原科学manifest、任务、seed和历史计时不改。
10月9日12:30训练/校准停派发，12:45全部计算结束，12:55网络停止，12:59回收，
13:00所有自有进程退出。正式评测按G1耗时为G5预留至少1h，最晚11:45结束。
watchdog独立隐藏执行、PID/创建时间身份核验，未知退出NEEDS_HANDOFF，不自动重启。

G1/G5全量pytest及静态/随机/replay验收，显式加载原历史兼容插件，不扩大适用范围。
新仪器证明U与F28 K两真实update精确等价、U/W换进程/窗口精确恢复，64局整局重放。
所有4704正式分片完整之前只读数量/完整性/耗时；不评价中间终点或挑训练重复。
24seed交叉bootstrap共用30030抽样安排，主比较W-U在22非POOL桌的排名改善。
七个固定终点逐桌绝对排名/第一组比例另给seed-only描述区间，不冒充方法层面三重复区间。
全部门槛在Prompt69，G5未通过一律NOT_ASSESSED；promotion_status=NOT_AUTHORIZED。
完整正式评测后只读F29父来源8个分片共同局面，六终点前向，独立描述角色/其他漂移。
本轮不消费这些观察作为训练、不替换H1、D0不晋级、不改main/Tag。

代码本地核验提交是计算门槛，普通push30s最多重试一次；失败仅PUSH_PENDING。
运行产物和模型在忽略目录，本地Git/远程源码备份不包括权重或对局数据。
窗口报告预计Report73，交付后保存报告SHA/Gitblob/commit/远程与进程退出凭证。
