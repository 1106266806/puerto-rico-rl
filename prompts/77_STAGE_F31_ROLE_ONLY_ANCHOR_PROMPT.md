# F31：固定其他决策约束，仅加强角色选择

用户于2026-10-10明确授权实施本规格。GPT-6.1 Sol / xhigh；截止2026-10-12T13:00:00+08:00。
协议stage_f31_role_only_parent_anchor_v1。新目录、新分支codex/stage-f31-role-only-anchor；历史F30/F30R只读。
U的所有样本KL系数0.10；R仅CHOOSE_ROLE为0.30，其余0.10；不归一化、不再乘beta、不分别求类别均值相加。
辅助损失mean_i[coefficient_i * KL(parent||learner)]，四轮更新复用完整2048 rollout的同一系数向量。
原F21 r0A父SHA580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349，实际2348576样本/update1153。
完整Adam继承，仅lr改为0.000075；20%原冻结模型池/原课程、奖励、网络、动作观察schema和信息边界；温度1，额外角色熵0。
五对独立重复s0至s4，每对U/R配对seed；新seed从440M扫描排除所有历史已用和预留空间。
仪器空间独立于生产；pilot、正式训练、校准、评测彼此隔离，不能消费真人。

## 固定规模
pilot10路各32768样本，总327680/160update；正式各524288，总5242880/2560update。
正式不继承pilot/F30R状态；最多4worker各1Torch线程，三波4/4/2运行。
每65536样本全十路公平屏障，八屏障/80里程碑；无半update计数。
校准PARENT/s0U/s0R×28桌×6seed=504四座位分片/2016局。
正式PARENT+10终点×28桌×48seed=14784分片/59136局，固定数组(11,28,48,4)。
正式全齐前只读数量/完整性/耗时，不读部分效果。

## 科学验收
三比较R-U/R-PARENT/U-PARENT；四座位先配对，5训练重复×48seed交叉bootstrap10000次/seed30030。
固定终点绝对CI只重采样seed，不能把座位或59k局当独立训练重复。
R-U22桌rank改善>=.10且95%CIlo>0；至少4/5重复正且全部>=-.10。
R-U六POOL rank CIlo>=-.10；R-PARENT六POOL改善>=.10且CIlo>0。
原六保护桌R-PARENT rankCIlo>=-.10、首位率CIlo>=-.03；全部28桌rank点估计>=-.10，宏平均CIlo>=0。
全部通过仅ROLE_ONLY_ANCHOR_RETENTION_FOLLOWUP_CANDIDATE；主过其他失败RETENTION_SIGNAL_WITH_TRADEOFFS；主失败NO_SUPPORTED_ROLE_ONLY_ANCHOR_REPAIR。
始终promotion_status=NOT_AUTHORIZED，不改H1/D0/main/Tag，不自动下一实验。
正式全齐后复用F29八个父来源分片/32既有局，对十路131072/262144/524288里程碑只读前向；不新增游戏、不挑终点、不用于训练或系数调整。

## 实施和检查
独立F31协议/runner/evaluator复用已验证的原生监督、事务和恢复组件，不全局替换历史模块。
身份绑定固定两个系数和normalization=NONE；遥测分类KL/样本数/实际损失/PPO/耗时，类别缺失null。
检查手算损失梯度、0/1/10%/50%/100%角色比例、minibatch切分、非法梯度、父只读、U数值等价。
完整模型/Adam/RNG/活动对局/课程同跨进程恢复；十路屏障/里程碑/receipt链；缺片重复错误身份拒绝。
独立统计参考；原生ticks/owner/PID复用/孤儿/重复声明/不随active重绑定真实回归；完整G1/G5同冻结源、全pytest/静态/类型/重放/smoke。
准备加最终G1准入最多21600秒，首次正常G1失败生产0未冻结时仅一次5400秒工程修复和完整重验，计入总限；不拼PASS、不删除失败。
源码测试配置协议Prompt本地提交逐文件一致才准入。普通push30秒最多一次重试，失败PUSH_PENDING不阻止已授权计算。

## 预算与截止
固定规模不缩；训练max(pilot三波外推16倍,F30R18358.534908294678*1.5)。
评测max(校准外推,逐桌最慢模型推广,F30R16762.82214511023*14784/4704)。安全系数1.25。
生产验证/机制/统计10月12日11:30结束；独立审计全部计算12:00结束；12:45禁新网络/本地交付；12:55receipt/postcheck；12:59回收；13:00全退出。
G5预留max(9000,1.25*最终成功G1完整命令秒之和)，另机制统计1800；评测finish=11:30减两项，dispatch再提前900。
训练finish=评测finish-1.25*评测估计，dispatch提前900；校准后预计训练1.25倍+900不能完成则PAUSED交付，不缩水不挪G5。
初始化300秒，完整update/四座位分片900秒，同一request/lease截止；验证阶段受总截止。
未知退出损坏身份冲突NEEDS_HANDOFF/INVALID保全，不盲重启/延长。每30min静默检查，仅阶段变化失败完成需操作通知，独立WD硬停止。

## 交付
全部固定任务完整/G5/课程恢复/独立统计通过才COMPLETE，其他NOT_ASSESSED。
源码报告分别commit，仅本轮路径；33历史未跟踪保留；模型/运行数据本地忽略并hash，不声称Git备份。
报告含全部计数/5重复/3比较/28桌门槛/机制/曲线hash/耗时截止/失败缺失/来源。预计Report81，实施生成时最大+1且不覆盖。
控制器保存退出，独立WD验证退出/锁释放closure；guardian/维护/Git/writer全退出；delivery绑定报告SHA/blob/完整commit/远程，独立postcheck后暂停监控。
只有全部关闭复核通过才说已安全停止可以合盖。

## 核心代码
执行核心见scripts/stage_f31.py的anchor_coefficients、role_only_anchor_loss和F31PPOUpdater。
U可使用数学等价的0.10*KL.mean()路径以保持既有等权浮点运算顺序；R使用逐样本固定系数后求均值。两者均不归一化。

以下核心函数纳入实际执行版本；完整更新器和监督入口另由冻结源码清单绑定。

```python
def anchor_coefficients(is_role: Any, arm: str) -> Any:
    """Fixed per-row coefficients, never normalized by batch composition."""
    torch = require_torch()
    if (
        arm not in ("U", "R")
        or is_role.dtype != torch.bool
        or is_role.ndim != 1
        or not is_role.numel()
    ):
        raise ValueError("invalid F31 coefficient inputs")
    values = torch.full(is_role.shape, 0.10, dtype=torch.float32, device=is_role.device)
    return (values.masked_fill(is_role, 0.30) if arm == "R" else values).detach()


def role_only_anchor_loss(
    learner_logits: Any, parent_log_probs: Any, legal_mask: Any, coefficients: Any
) -> Any:
    """Mean per-row fixed-coefficient KL(parent || learner)."""
    torch = require_torch()
    if (
        coefficients.shape != (learner_logits.shape[0],)
        or coefficients.device != learner_logits.device
        or coefficients.requires_grad
    ):
        raise ValueError("invalid coefficient shape/device/gradient")
    if (
        not torch.isfinite(coefficients).all()
        or not ((coefficients == 0.10) | (coefficients == 0.30)).all()
    ):
        raise ValueError("unexpected coefficient")
    return (coefficients * parent_kl_rows(learner_logits, parent_log_probs, legal_mask)).mean()

```
