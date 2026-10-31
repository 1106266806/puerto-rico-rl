# P2 修订02工程进度与恢复证据

2026-10-31；实施授权：prompt137；审查依据：report175。
实际启动turn_context为2026-10-31T06:19:12.216Z、gpt-6.1-sol/xhigh，
turn_id=01a1909c-b77d-78d1-aff9-a53daee04b32。单主代理，未另开代理。

## 当前结论

已实施P2独立79容量编码、全局日程分配、焦点专家通知、partial与优化前状态恢复、
显式双副本修复和只读校验初稿。46项契约/回归测试通过。
固定工程集合rev02_full03的MLP和Transformer均已完成两个全长更新及从备份冷恢复下一更新，
下一批完整字段、离散轨迹、model/Adam、父/worker RNG与环境/专家状态对照通过，
FP32仍为atol=rtol=1e-5。部分中断/最终入口故障资格仍待完成。
**尚未取得生产准入；pilot和formal均未启动，未建立生产控制器。**

本报告是工程里程碑，不是最终验收或科学结论。后续验收应使用新的独立报告和收据，
不得把本报告中的待完成项解释为已通过。

## 修订和实现

- `expert-pool-p2-observation-v1`仅替换San Juan目标容量，flat与entities同源；
  不改引擎、P1编码、原专家资产和mask。
- `expert-pool-p2-training-v2`保存phase、全局episode游标、partial、完整环境/专家
  和主/worker RNG。主进程按barrier及env ID稳定分配新局，不再让lane固定桌型。
- 优化中断恢复更新前model/Adam/RNG并保留整批rollout，重做未提交优化阶段；
  采样只有一致barrier才能发布。实际强制中断冷恢复仍须完成，不能以字段存在替代。
- 专家完整状态以压缩字节跨进程传递，在worker恢复；没有省略VM、队列或RNG，
  原P0/P1专家包装器不变。此措施减少父进程展开多份巨大快照的内存。
- checkpoint先fsync和双副本校验，再发收据；旧尝试保留。单副本恢复有独立凭证，
  损坏原件隔离保留；无有效副本或冲突拒绝。读取路径不隐式修补副本。
- 数值诊断增加逐模块激活/梯度、参数变化、ratio/KL/clip fraction和分项loss。
  验证器对恢复对象逐字段比较，不能用pickle引用布局的字节差异判断游戏状态不一致。
  离散/RNG仍精确，浮点容差未放宽。

## 已执行证据

- `revision02/qualification/contracts07/A_contracts/attempt01`：46项通过；Ruff通过。
- `qualification/rev02_full03/A_base_0.json`、`A_base_1.json`及对应B文件：A/B各两次完整2048采样及更新，
  保存同一批rollout与双副本checkpoint，工程种子固定于该session。
- `qualification/rev02_full03/A_cold.json`、`B_cold.json`：独立旧进程退出后从C盘备份恢复，
  下一批样本与更新结果完整比较通过。
- 原生Job日志、退出及外部资源证据在对应`revision02/qualification/...`目录。
  原生入口监测包括launcher和全部后代，100ms采样，分别登记最小可用内存和最大RSS。

以上相对路径均位于`runs/engineering_validation/expert_pool_p2_01/`。
主/备份工程checkpoint分别位于原定D盘和C盘P2资产根的qualification子目录。

## 失败与修复保留

早期A数值已从旧哨兵导致的极端量级回到正常可检查范围；例如首轮新完整更新
max_abs_input=100、value<1、裁剪前梯度峰值约37.2。该证据不能替代B数值资格。

此前rev02_full01虽然完成A更新，保存期外部资源检查未通过；冷恢复也因系统余量
低于6GiB失败。其结果不作为资源准入。压缩状态传递并释放旧加载payload后，
rev02_full02_retry01的A基线外部最低可用内存7,066,103,808 B、最大树RSS
3,924,193,280 B，资源通过；该集合的旧字节比较失败仍保留。

另保留：默认GBK读取和沙箱临时目录/hardlink权限失败、长路径隔离与证据读取失败、
资格域索引未隔离导致的冲突、一次冷恢复请求误用新session而在加载前被拒绝。
这些均未产生pilot/formal数据。没有降低断言或删除失败测试；已修订的资格按新尝试
留证，计数/耗时继承原账本，不能用目录变化清零。

## 后续必须完成

两臂剩余全长和冷恢复、Mayor/仓储及采样/优化中断冷恢复、最终入口进程/时钟/
截止/重复请求故障、评测块和完整统计清单验证、生产冻结与首次真实Sol定时心跳。
未完成G0–G5不能pilot；pilot之后仍须原预算门槛才能正式训练。

现有心跳p2-a-b已更新为本轮授权，健康静默；没有另建心跳。原manifest和
scientific_review_required.json保持原件，通过后续独立准入收据解释修订状态。
截止仍为2026-11-02北京时间08:30，分项截止和资源包络不变。

## Git与归档

当前开发分支codex/night-auto-recovery；原33个未跟踪历史文件保留。
本轮Prompt归档为`prompts/prompt137_EXPERT_POOL_P2_CONTINUITY_REVISION.md`，
本报告接续为report176；未修改main或Tag。代码提交和远程备份以本回合Git记录为准。
