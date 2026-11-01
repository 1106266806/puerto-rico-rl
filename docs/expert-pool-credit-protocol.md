# EXPERT_POOL_CREDIT_01

用户授权：prompt145；科学定义：report196；本轮为单训练种子2×2机制对照。
Sol/xhigh单主代理，逐次核真实turn_context；默认service tier不解释为特定额度。

四组C0S/C1M/C1S/C0M，均为A、131072微步、64个2048样本更新，从同初始化开始。
C0原标量GAE；C1内部微步g=l=1，真实焦点提交g=.99/l=.95，终局bootstrap0。
四环境两worker，GPU FP32、专家CPU FP32，原PPO和typed-storage-v2专家不变。
每条样本记录semantic_commit、decision_uid、g/l及bootstrap，全部微步计预算。
四座位组日程与七专家桥接桌详prompt145/report196；Random RNG逐实例完整恢复。

G0–G5证据齐全后，预算Σ64×四组各自受验完整更新最大值+384×相关评测块最大值+
启动/备份/审计/维护成本，全部乘1.5再加7200秒，原计算截止前放得下才准入。
真实单元训练含双副本≤600秒，评测含replay/保存≤300秒，派发另留120秒回收。
生产仅最终四终点评测；init两模式、四终点两模式、Random/E6，共1536局384块。
四座位块原子提交，保留失败attempt，不换种子，提交幂等，数据与恢复状态双副本。
每更新保存，初始化/每32768步/终点长期保留，成功提交双核后才可回收冗余滚动快照。
只读验证不得隐式修复文件，未知/冲突/双损坏资产拒绝；单副本修复须明确收据。

新心跳30分钟、绑定本轮manifest SHA/thread/automation/实际context；手动不得伪造
scheduled_heartbeat。没有实际首次定时触发则监督待验证，不准无人值守生产。
触发原件写heartbeat_trigger.json，字段manifest_sha256/thread_id/automation_id/model/
effort/origin/turn_id/context_timestamp/trigger_timestamp/source，使用experiment_ops.core.publish。
主代理活跃去重，健康不通知，不另起driver。主机/应用须运行，容量故障通知未验证。
原生Job/单调与绝对窗口负责截止，监控≤1秒持久化；停机不靠心跳。

树RAM≤6GiB、系统可用≥6GiB；CUDA allocated/peak≤4GiB、空闲≥1.5GiB，记录reserved；
C/D保留15/30GiB。外层每30秒等资源，连续两次健康才派发，等待不算修复轮次。
继承report195最终ledger，不清零；普通工程按sol-astra-escalation-boundary.md自主修复。
生产冻结源码不热改，旧终态不重启；必要操作修订须证退出/恢复点完整、验收提交再冻结。

截止2026-11-02北京时间07:00工程/下载/修复请求，07:30计算，08:00内容，08:10写入/Git，
08:20只读退出，08:30全部归属进程退出。过期只读，不延窗不缩量。提前完成删除心跳。
本地commit是启动门槛；push最多重试一次后PUSH_PENDING，不能以网络故障独自阻塞计算。
最终报告分列工程、机制、未确认强度、实际数量、失败/账本、资源/恢复/备份/Git/退出。
