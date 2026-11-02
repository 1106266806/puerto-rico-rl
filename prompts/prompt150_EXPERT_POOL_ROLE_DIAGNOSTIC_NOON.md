# EXPERT_POOL_ROLE_DIAG_01 — 实际执行规格

2026-11-02用户批准本聊天五节Sol/xhigh方案实施；单主代理，不开子代理或切模型。
依据report206。独立任务，旧credit/followup维持SEALED；不改原件、模型或冻结源码。

## 固定设计

A：C0M_64、C0M_128、C1M_64、C1M_128四条件，按此顺序c=0..3。
F3 sample每条件T1–T6、i=0..3，座位(c+i)%4，共96旧轨迹。
每局非强制choose_role序列长度n，选零基floor(n/3)、floor(2n/3)；不足2则失败，不能替换。
先冻结来源与192状态位置，再完整重建轨迹和原输入；四模型768次推理。
保存角色概率、greedy、概率差、熵、来源位置及公开上下文；核重复提取和隐藏隔离。
同状态比较Mayor/Captain/Builder概率和greedy切换，按桌/来源分层；不宣称动作正确性或独立192样本。

B：仅C1M128，两模式H_role(选角sample/其他argmax)、H_other(选角argmax/其他sample)。
各T1–T6×4场景×4座位=96局，共192新局；复用F3相同spec/专家流/焦点流。
每步包括forced仍抽候选，greedy丢弃。T5仅原DEV，无TEST/R/Bridge新局。
原最终argmax/sample各96局为继承基线，独立核SHA、语义回放和计分。
固定四差：argmax-H_role、argmax-H_other、H_other-sample、H_role-sample。
六桌等权、四座位块完整，同索引跨桌平均为四块；10000次配对bootstrap。
统计seed=int.from_bytes(SHA256(JSON紧凑编码[任务ID,指标名])[:8],big)。
前两差均值>=.10且>=3/4块正仅定位screen；不加总效果，不作晋级/因果确认。

## 工程资格与保护

最终C1M T2/T5 i0四座位argmax/sample共16工程局与原F3动作、RNG、终局精确。
同桌同索引两混合模式共16工程局，含语义回放；不可抵扣B。
离散精确，FP32 atol=rtol=1e-5。检错SHA/缺来源/重复缺块/非法动作/超时；不构造优化器。
独立入口复用原choose/FreshLane，绑定新manifest/输出/截止，不能重启旧controller。
原生Job树停机、单控制器锁；监控<=1秒落盘，保留失败与根因历史。
树RAM6GiB、系统可用6GiB、CUDA allocated/peak4GiB、显存空闲1.5GiB、C15/D30GiB。
资源不足停派发，作业外30秒两次健康才恢复，不关用户应用；不创建心跳。
普通工程自主修复，科学变更/不可信状态/停机失效按docs/sol-astra-escalation-boundary.md停依赖升级。

## 顺序和截止

登记冻结→资格→A→B完整预算门槛→B→独立核验报告。
北京时间2026-11-02：10:40停止新实现修复且资格须通过；11:20计算；11:40报告/主备；
11:45常规写入/Git；11:50外部全退出；12:00硬截止，不延长。
B预算=1.5*(48*新入口最慢受验混合完整块秒数+600)+120，须小于至11:20剩余。
每块<=300秒，派发预留300+120。计时含启动/回放/双备份。
不足只交A/资格，不减量冒充完整；中途停止保留不完整结果。

## 交付与版本

D:/PuertoRicoArtifacts/EXPERT_POOL_ROLE_DIAG_01，备份C:/Users/Lenovo/PuertoRicoArtifactBackup同名。
规范字节生成一次双发布，SHA相同、独立文件身份；完整清单、退出及锁证明。
保持开发分支codex/night-auto-recovery与原33未跟踪文件。本地验收提交是计算门槛；
push最多重试一次，失败PUSH_PENDING不阻塞。main/Tag/Web不动，0新训练步/优化。
新报告report207_EXPERT_POOL_ROLE_DIAGNOSTIC_NOON.md；结果含A/B/T5/局限及下一可证伪假设。
最终报告分支、提交、远程、测试、tracked clean及未提交工作和用户Merge决策。
