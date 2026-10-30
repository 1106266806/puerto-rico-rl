# EXPERT_POOL_P0P1_01 执行协议

授权：2026-10-31 当前聊天确认实施 P0/P1。单主代理 gpt-6.1-sol/xhigh；service tier 缺省仅作默认解释。
控制清单：runs/engineering_validation/expert_pool_p0p1_01/manifest.json，SHA256 a0486c3b1307dde41ad88e867bbdc0a6978429198449c6be812c547a460d2c1d。
长期主/备份目录分别为 D:/PuertoRicoArtifacts/EXPERT_POOL_P0P1_01 和 C:/Users/Lenovo/PuertoRicoArtifactBackup/EXPERT_POOL_P0P1_01。

## 科学与工程边界

修 Hacienda 后正常 Quarry 权限，规则 basic-4p-v2；动作 schema 3 不变。旧源码1035c4b已双副本冻结，旧 replay 交旧环境，当前引擎拒绝旧版本。
三份 M 固定。Evolver 准入对象是 Python 移植，不要求 Excel 全面差分。P1 新契约 expert-pool-observation-v1 不替换旧编码。
不训练游戏策略、不进入P2、不改专家权重。允许随机网络合成更新；FP32基线。当前Web默认不替换。

## 固定工作集合

P0：规则/golden/property/interface/replay 测试；1000局随机资源守恒和精确重放。
1344局=7候选×4桌×12种子×4座位，桌为M三人、Evolver三人、混合、Strategic三人。种子9101000..9101011；种子序号模6决定其他三座排列。
候选为s0M/s1M/s2M和4个train Evolver；划分按52段内容SHA排序，row6强制train，1200/400/400配置；train最远优先选4，DEV/TEST各hash最前2，不按成绩选。
随机回归种子9100000..9100999；性能轨迹从基线每桌头3条共12条提取，另用性能RNG；故障夹具种子9103000起。
性能完整回放：MLP/Transformer×CPU/GPU×1/2/4worker×3重复×12轨迹=432。固定输入batch1/16/64/256；旧CPU、新CPU、CUDA。
合成更新：MLP/Transformer×CPU/GPU×batch64/256×3重复，每组预热10、计时50步，无专家参数或真实游戏奖励。
GPU推荐仅限对应负载中位端到端提高≥10%，各重复不退化>5%，且资源/数值检查合格。

## 资源、执行和恢复

初始2、上限4CPU worker，各Torch线程1；单GPU。进程树RAM≤6GiB，系统可用≥6GiB；CUDA allocated≤4GiB，空闲显存≥1.5GiB；C/D可用≥15/30GiB。
复用experiment_ops.native、night_recovery schema2与事务原子发布。唯一控制器；所有截止从本manifest读取，不沿用旧协议常量。
正式集合运行前：源码与测试本地提交、冻结SHA、最终入口故障/恢复/退出预演、双副本资产恢复加载。未提交代码不得执行正式集合。
失败保留原证据。原进程退出、恢复点完整后才重试；工程修订验收、本地提交、重新冻结。相同根因十轮，跨目录/阶段不清零；90分钟仅提示风险。科学/身份/数值异常升级；生产冻结代码不热改。

## 截止和心跳

2026-11-02 +08:00：07:00不再新修复/下载/模型请求；07:30计算结束；08:00内容完成；08:10停止写入/网络；08:20外部复核；08:30归属进程全部退出。
每30分钟同聊天心跳，automation p0-p1；实际模型不符则只读保全。健康无变化静默，主代理活跃时去重；扫描真实pending，不另起driver。配置、手动只读、首次定时触发分开记证据。
完成或截止暂停心跳；过期触发仅只读保全。心跳不替代本地Job硬截止。单元派发须容纳受验上限和回收余量。
本地commit是代码门槛；push失败最多重试一次后PUSH_PENDING，不据此停止已授权计算。

## 交付

报告分工程、强度可评估、晋级、源码/资产备份、安全退出。全部原始结果和事务双副本；专家准入不等同于强度证明。
按AGENTS独立递增归档Prompt/Report；不动已有33个未跟踪文件、main、Tag。时间不足保留完整待办与恢复位置，不缩样本/改阈值/延时。

## 首次真实心跳闸门与继续入口

唯一控制器使用 scripts/night_recovery.py run runs/engineering_validation/expert_pool_p0p1_01/night_plan.json；不得另起第二控制器。
首阶段heartbeat处于PREPRODUCTION，等待真实调度回合签发 heartbeat_trigger.json，之后才进入random/baseline/performance正式固定集合。
只有本心跳实际唤醒的Sol/xhigh回合才可使用 experiment_ops.core.publish 写该收据，不得由当前手动开发回合伪造。
收据固定字段：automation_id=p0-p1，manifest_sha256=a0486c3b1307dde41ad88e867bbdc0a6978429198449c6be812c547a460d2c1d，thread_id=01a18c8a-b7f9-7592-98f1-51228a2004f5，model=gpt-6.1-sol，effort=xhigh，origin=scheduled_heartbeat；另记录at、实际turn_context证据。
读取实际本聊天最新turn_context确认后再签发，service tier缺省仅解释为默认。原生控制器验证身份并保存domain_state/heartbeat_qualified.json。
心跳检查night/events、night/commands/*/{stdout,stderr,closed}、agent_requests，先核原生进程PID/ticks，再判断是否存在pending；不得因为本聊天空闲另开driver。
正式计算结束后，先用同一受验适配器validate核齐各类数量和双副本，再写最终独立报告；在Supervisor退出前不改任何tracked文件或增加未忽略源文件。
准备期间发现的加载、守恒检查、时区、metadata和临时目录问题保留工程修订历史。后续计划继承各根因计数与耗时上界，不能以正式阶段新建目录清零。
