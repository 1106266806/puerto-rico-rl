# F27：可分时段执行的低学习率模型池比例对照

协议 `stage_f27_pool_ratio_retention_v1`。从原F21 r0A权重及完整Adam重新初始化，
两个臂均为学习率0.000075、标准PPO、额外角色熵0，唯一干预是模型池占比20%与10%。
三次配对重复，每运行131,072新增样本，两个65,536公平屏障；冻结P0/P1/P2不随learner改变。

## 使用

首次执行前建立manifest和窗口，完成代码后运行：

```powershell
python scripts/train_stage_f27.py --mode preflight --workers 4 --stop-at 2026-10-06T21:00:00+08:00
# G1通过后：本地提交、核验local_backup，再执行
python scripts/train_stage_f27.py --mode all --workers 4
python scripts/train_stage_f27.py --mode status
python scripts/train_stage_f27.py --mode pause
```

用户明确授权新的可用时间后恢复，时间参数必须有UTC偏移：

```powershell
python scripts/train_stage_f27.py --mode all --workers 4 --resume-paused --stop-at <新的授权截止ISO时间>
```

执行模式包括preflight/pilot/train/evaluate/pause/status/summarize/all；status只读，
pause只提交唯一请求，收到请求不能立即宣称可合盖。完整模式不能绕过G1、本地源码提交、
终止状态、正式READY及阶段顺序。工程检查点尚无G1时应通过preflight恢复。

## 实验与窗口

实验manifest、source/input/seed、pilot规格、budget/plan/READY均不可变。
恢复身份包含实验manifest哈希、父模型/计数、运行/课程、配置/学习率、seed、目标和所有源码哈希，
不包含窗口截止。保留兼容存储字段stage_f24_state，内部协议及恢复身份必须为F27。
复用F24事务存储底层、collector、F20PPOUpdater和通用worker监督；F27定义自己的外层任务与阶段语义。

每次运行追加windows/NNNN/window.json，不改写历史窗口。窗口绑定实验哈希及上一窗口closure哈希。
不同窗口不能重叠；恢复须核验上次控制器、worker、验证进程均退出且锁释放。
lease/receipt另行绑定窗口ID、实际窗口文件SHA及绝对任务截止；旧lease不能在新窗口重复提交。

窗口结束前30分钟停止派发，前15分钟计算结束，前1分钟最后回收；今晚分别为20:30、20:45、20:59、21:00。
worker启动最多300秒，每完整update或四座位分片最多900秒。全量pytest只受窗口计算截止约束。
watchdog本地独立隐藏运行，持续登记PID/创建时间/所属控制器；控制器退出仍回收身份匹配的遗留进程。
窗口自然结束或用户暂停为PAUSED，未验收工程为ENGINEERING_CHECKPOINT，不创建实验终止final。
HARD_STOP、未知退出、损坏提交或身份冲突停止交接，不能自动恢复。
closure.json在控制器实际退出后由独立监督写入，不能用一份提前打印的确认代替进程核验。

训练最新指针为唯一提交事实，半rollout/半update不计完成；保存完整模型、Adam、课程、活动对局/对手及RNG。
当前、上一代及65,536/131,072里程碑保留；已提交损坏不回退。评测提交绑定真实四座位及任务清单。
历史完成波次、屏障、校准、receipt的计时只核验；新窗口只补缺失任务，不重分seed、重训或重算预算。

## 数量与统计

pilot六运行各16,384样本；校准PARENT/s0P20/s0P10×28桌×6seed，504分片。
正式评测PARENT及六终点×28桌×24seed，4,704分片/18,816局。全部完成前只读数量、耗时和完整性。
一次冻结完整pilot/校准耗时估计，每窗口仅评估剩余工作；完整实验不必在一个窗口内完成。

课程内部原五组目标及floors乘以1-p，模型池目标p、floor0.75p。终点模型池比例须在[0.75p,1.25p]，
非池样本条件比例仍通过原floors。P20对应15%～25%，P10对应7.5%～12.5%。统计来自learner buffer。

主要指标为P10−P20在22个非POOL桌的等权平均排名改善。
比较还包括P10−PARENT及P20−PARENT；三训练重复×24新seed交叉bootstrap10,000次，seed27027。
四座位先配对取均值；共用抽样安排，PARENT引用不增加独立训练重复。
候选须通过主改善≥0.10且区间下界>0、重复一致性、POOL收益及非劣、五控制桌与X01保留、
28桌点估计与宏平均保留，以及完整性/G5；详细机械门槛见归档Prompt64。
非COMPLETE均NOT_ASSESSED，promotion_status始终NOT_AUTHORIZED，D0保持冠军。

## 验收与交付

G1包含真实两次完整update与跨进程换窗口恢复、P20与F25 L精确等价、64局既有seed重放、
事务/窗口/暂停/控制器/进程回收回归，全量pytest与Ruff/格式/mypy/compileall/随机/跨进程replay。
G5在完整评测后重跑对应全量检查；独立窗口报告只记录暂停完整性，不冒充最终实验完成。
历史兼容插件仅在全量测试中显式加载，保留原适用范围，不跳过或替换新失败。
F25/F26原源码清单含server/app.py，该文件已由H1授权更新；F27分别核验历史Git blob和
H1基线blob，所有训练/规则依赖仍比对实际文件。新增f27_legacy_web_compat仅为上述旧测试
提供已鉴真的历史app.py视图，并对该单一文件排除旧Git diff；既有f25插件及其范围不改变，
F27生产检查和H1测试始终使用实际当前文件，不跳过或替换测试。
F19中两项旧诊断预检还枚举整个src目录，H1新增四个服务模块导致历史清单扩大。
同一补充插件仅在这两项用例中鉴真H1的四个新增模块与app.py，并核验历史清单全部原文件，
再提供历史清单的视图；新增负例证明规则引擎哈希变化仍拒绝。历史F18/F19执行文件不修改。
本地已验证源码提交是计算准入；普通push单次30秒、失败重试一次，仍失败PUSH_PENDING，继续已授权计算。
源码冻结后不能现场修改同一实验继续运行；用户33个历史未跟踪文件、main、Tag及历史实验不动。
模型和对局数据仅本地按协议保存，不宣称由Git备份；本轮不消费H1真人参考数据。

## 第二窗口（2026-10-07 11:00前）

第一窗口为ENGINEERING_CHECKPOINT，G1未通过、全部生产任务为零。用户授权恢复后追加0002窗口，
截止2026-10-07T11:00:00+08:00；10:30停止派发、10:45计算结束、10:55完成本地交付并停止网络、
10:59最后有界回收。原manifest、窗口0001及Report68保持原样。

本次完整规格另存Prompt65。G1/G5格式检查覆盖新增历史兼容插件；验收尝试按源码、运行时和完整命令清单
的联合哈希分目录。旧失败与旧进度不删除；完整pytest只能由一次执行成功产生PASS。
同一身份已经完成的其他命令可核验日志后复用，源码改变则开始独立尝试。

有效G1后每窗口冻结phase_schedule.json，绑定窗口、manifest和G1证据。
G5预留max(3600,1.25×G1全部命令实测秒数)，正式评测完成期限为计算截止减该预留，
再提前900秒停止派发。all和单独evaluate都执行同一边界；pilot/校准/训练仍受全窗口截止。
完整科学预算不要求当前窗口能完成全部工作，每窗口剩余预算额外包含G5预留。

控制器正常退出前写不可变退出凭证，绑定PID/创建时间、模式、窗口哈希及实际阶段文件SHA。
watchdog回收后核验凭证；没有有效凭证的意外退出保存NEEDS_HANDOFF，禁止自动重启。
正常preflight/pilot/train/evaluate阶段退出不关闭窗口，下一阶段等待清理凭证后继续。
暂停、最终完成或终止状态才在进程退出和锁释放后写窗口closure。
已经COMPLETE的all重入仅核验已有G1/G5、分片、摘要及安全闭合，不追加新窗口。

第二窗口首轮全量G1在416项通过后，旧F24共享临时文件竞态用例失败；原断言没有输出实际子进程
异常类型，不能补称已知异常。独立原样复现18次均产生真实FileNotFoundError发布碰撞。
旧夹具同时并发准备/读回和发布，却只断言发布错误；补充插件仅对此一个旧用例串行准备，
在原发布屏障前释放锁，仍实际调用旧F23共享.tmp写入并并发发布，保留原断言和全部异常。
新负例三次确认旧缺陷仍被复现；固定写入器及生产路径不使用该夹具，未改旧测试/旧执行代码。
