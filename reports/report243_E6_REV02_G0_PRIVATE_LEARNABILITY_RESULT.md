# E6 REV02：状态事务重验与私有可学习性门槛结果

2026-11-08，北京时间。执行授权为 [Prompt173](../prompts/prompt173_E6_INTENT_TRANSACTION_REV02_IMPLEMENTATION.md)，状态规范为 [Report242](report242_E6_INTENT_TRANSACTION_ASTRA_REVIEW.md)，科学门槛沿用 [原协议](../docs/e6-student-guidance-imitation-protocol.md)。

**本轮 G0 未获资格。** 教师事务、真实查询隔离和恢复检查通过；128 个私有语义样本的固定 300 次过拟合检查失败。没有放宽标准、追加优化更新或启动依赖阶段。停止原因是实际门槛失败，不是全量估时或剩余窗口不足。

## 1. 分项裁决

|项目|结果|证据与范围|
|---|---|---|
|ENGINEERING|G0_NOT_QUALIFIED|下列私有过拟合项失败，不能用其他通过项替代|
|教师状态事务|PASS|最终 16 组独立双路径、32 局；逐语义动作、完整方案、完整 typed VM、独立终局 hash 一致|
|学生真实轨迹查询隔离|PASS|24 局，3 父×4 座位×H_role/sample；逐决策比较查询开关下真实状态与 RNG|
|覆盖、隐私与负例|PASS|七类均满足至少 32 非强制例、至少 8 局；隐藏牌序/对手秘密 VP 扰动与坏恢复凭证检查通过|
|真实冷恢复|PASS|8 条从 F 盘恢复的终局接续，覆盖教师/学生 Mayor 与存储非零微游标、动作提交后与教师结算后|
|私有更新恢复|PASS|六路径×四变体×两更新，共 48 次；模型、Adam、梯度、RNG、采样身份和完整状态配对一致|
|少见规则边界|PASS|8 个预登记手工局面，Hacienda、Hospice、University、Craftsman；采纳状态与原生一致，替代动作按新拒绝合同结算|
|私有过拟合|FAIL|300 次更新后 CE=0.6806975603，top1=0.7090909091；要求 CE≤0.10 且 top1≥0.95|
|GUIDANCE|NOT_RUN_G0_NOT_QUALIFIED|G1 根局 0、接续 0|
|IMITATION|NOT_RUN|A/B 正式采集 0、正式标签 0、正式更新 0|
|DEV_ADMISSION / TEST_CONFIRMATION|NOT_RUN / NOT_RUN|DEV=0，TEST=0；没有打开保留测试集|
|PPO|0|没有 PPO 更新、部署、晋级、main 合并或 Tag 操作|

最终交付代码的组件、负例及原生进程保护回归为 **90 passed in 4.86s**。这不替代失败的真实过拟合门槛。脚本 Ruff 检查通过；恢复/意图/匹配相关类型检查曾分别通过，不声称对全仓库运行了完整类型检查或所有规则回归。

## 2. 实际修复

查询合同固定为 `e6-semantic-query-transaction-v2`，底层 E6 行为仍为 `evolver-storage-int-v2`。

- 查询保存同步前、同步后和决策后状态及实例级写入 journal；重复 peek 返回缓存。
- 真实完整动作提交后才 resolve。完整方案一致时提交完整原生 post-state；同选 Settler 保留本次 quarry 计划，后续种植独立决定。
- 拒绝时保留一次查询的 RNG/调用计算，撤销未执行新意图和模拟分配；已消费、跳过或已关闭机会的旧计划不会重新绑定下一轮。
- 意图生命周期 sidecar 只记录公开决策边界与机会关闭，不在全采纳时清理原生 VM，不从学生实际动作编造教师计划。
- 真实提交凭证通过“从原状态执行恰好一次 core action，并核对状态 hash”验证。合法存储可能没有新公共事件，不能据此拒绝其提交。
- 完整状态使用 `e6-complete-delta-typed-v1` 封装：只把经 SHA 核验的不可变基线改为引用；全部可变值、类型、队列、边界、计数与 RNG 保留。资格逐决策展开为原 `p2-expert-typed-v1` 完整像对照，没有省略状态。
- 恢复同时绑定环境、对手、学生 RNG、教师事务、微游标、父模型、数据域和轮次；未结算事务不能提前推进。

原失败根保持封存，本轮使用独立 REV02 D/F/控制目录；逻辑 task、window、原随机种子规则和全部科学标准不变。原失败及其预算记录由 `control/inherited_history.json` 继承，不重置为全新实验。

## 3. 过拟合失败及零更新诊断

固定私有集为 128 个非强制语义决策、165 个非强制微动作行，来源仅为本轮工程路径。batch=64，原 FP32 actor、Adam 及学习率、clip、损失权重均保持协议值。

|量|父模型起点|固定 300 次更新终点|
|---|---:|---:|
|语义平均 masked CE|1.5541174412|0.6806975603|
|非强制微动作 top1|52.1212%|70.9091%|

随后只做前向、反向和数据检查，**没有 optimizer.step，也没有额外优化更新**：

1. 独立 NumPy float64 masked CE 为 1.5541174670，与现有损失计算在 1e-5 内一致。
2. encoder/policy 梯度有效；value head 梯度为 None；诊断前后全部模型权重严格相同。
3. 此 128 样本中没有发现完全相同的学生微输入与 mask 对应冲突动作；经验冲突下界 CE=0、top1 上界=100%。这不证明全部训练状态没有历史歧义。
4. 24 局工程标签的语义起点输入检查也没有发现完全相同输入对应不同完整标签。教师仍可读取合法公开事件并保留 DNA 历史，学生当前编码没有事件历史；没有新增记忆或特征。

因此已观察到学习，但现有检查未定位到损失/梯度接线错误，也不能据此断言模型本身不可学习、300 次更新一定足够，或改超参数就能通过。当前证据不足以授权继续 G1，按原门槛停止。

**记录限制：** 首次失败的私有 300 更新终点没有保存模型/Adam，仅留下结果指标，不能恢复该终点做进一步分析。没有为补这个记录而重跑 300 次。收尾代码补上未来每 50 次私有更新的完整快照与已有结果拒绝重跑保护；此补丁只做静态/组件检查，本轮没有重新运行该过拟合检查，也没有据此宣布新版本 G0 通过。

## 4. 数量与失败账本

REV02 保留 39 个 parity 单元收据：35 个 PASS、4 个失败。35 个成功双路径单元共 70 局，其中最终 attempt06 的 32 局进入最终查询资格；额外 38 个已完成 parity 局单列为修复/重资格成本。

|类别|实际数量|
|---|---:|
|最终查询资格完整局|32|
|学生工程完整局|24|
|额外已完成 parity 局|38|
|REV02 已完成完整局合计|94|
|额外真实冷恢复接续|8|
|私有更新恢复资格|48 次更新|
|固定私有过拟合失败尝试|300 次更新|
|父模型上的私有工程更新合计|348|
|零更新诊断|0 次优化更新|
|少见边界探针|8 手工局面、16 查询事务，0 新采样完整局|
|正式采集、正式更新、DEV、TEST、PPO|均为 0|

单位测试中的小型测试网络更新独立于上述父模型工程更新，不充当真实资格。确定性回放、源码快照画像和单次原失败存储重现也不冒充新的独立整局。

四份失败 parity 收据依次涉及公开 Enum 身份规范化、eager 微游标零索引边界、完整状态封装开销触发单元超时、无新事件的真实存储提交。全部现场、旧源码与冻结版本保留。attempt05 完成后又因最终意图生命周期补丁完整执行 attempt06，不把旧通过结果直接移植到改变的查询代码。

另外继承旧根的 1 个未完成失败开局、3 次语义比较与 4 次原过程诊断记录；它们不混入 REV02 的 94 个已完成局，也不通过目录修订清零。

## 5. 关键证据位置

主资产：`D:/PuertoRicoArtifacts/EXPERT_POOL_E6_STUDENT_IMITATION_01_REV02`。

独立实际备份：`F:/PuertoRicoArtifactBackup/EXPERT_POOL_E6_STUDENT_IMITATION_01_REV02`。从 F 盘加载恢复，不通过 C 盘兼容入口进行递归删除。

以下路径均相对上述资产根，主备使用相同布局：

- `qualification/parity_complete_attempt06.json`、`qualification/parity/attempt06/`
- `qualification/student_complete.json`、`qualification/student/attempt00/`
- `qualification/coverage.json`、`qualification/probes.json`
- `qualification/resume_plan.json`、`qualification/resume/`
- `qualification/updates/`、`qualification/overfit.json`
- `qualification/overfit_diagnosis.json`、`qualification/boundary_acceptance.json`
- `delivery/component_tests.json`、`delivery/execution_ledger.json`
- `delivery/control_evidence.tar.gz`、`delivery/control_evidence_manifest.jsonl.gz`
- `delivery/final_inventory.json`、`control/seal.json`
- `handoff/private_learnability_gate.json`、`delivery/git.json`

控制目录：`runs/engineering_validation/e6_student_imitation_01_rev02`。authority 指针及其主备版本链是运行身份依据，不把旧初始 manifest SHA 当作后续版本。

报告先写入并提交，再由封存 writer 核验逐文件 SHA、文件独立性、F 盘控制证据归档和最终清单。最后 writer 退出后才做独立两次原生进程快照与锁检查，核验结果另存 `runs/engineering_validation/e6_student_rev02_external_exit.json`；最终交付回复应以该外部核验结果为准，不由封存 writer 自证退出。

## 6. Git、归档与未执行工作

当前开发分支 `codex/next-generation-ai`，origin 保持 `https://github.com/1106266806/puerto-rico-rl.git`。本次实施代码提交自 f6c7c35 起，主要节点包括：

|Commit|内容|
|---|---|
|f6c7c35|状态事务与独立双路径|
|c8ba132、ca424d3|公开身份与语义起点修复|
|b5c3968、619aab7、cf6dd6d|监督原语、画像与入口修复|
|65a5ead、54d302a、5c14061|完整摘要、失败现场与联合事务恢复|
|772c2fd、623bef0、a2c9607|不可变基线封装、尝试收据隔离、意图机会生命周期|
|6034f26|真实学生隔离和原子冷恢复资格|
|c298691、f195a2e|固定 G1 根匹配/配对框架与完整终局状态|
|0a30516|不增加优化更新的失败诊断|
|8bc596a|失败封存、外部退出核验与未来私有恢复点|

报告归档提交及最终远程同步状态由 `delivery/git.json` 记录。代码/规格/报告可进入 Git；模型和运行产物依赖 D/F 备份，不声称它们已上传 GitHub。

已有 33 个历史未跟踪 Prompt 文件继续保留，没有批量暂存或清理。没有更改 main、Tag、历史或强推。当前分支没有整体实验验收通过依据，不请求合并；后续是否调整私有可学习性检查、优化规格或重新执行，需要明确的新审查/授权。

本次使用的 Prompt 归档为 `prompts/prompt173_E6_INTENT_TRANSACTION_REV02_IMPLEMENTATION.md`，规范审查使用 Prompt172/Report242；本次结果归档为当前 Report243，没有创建根目录重复副本。

G1 框架已实现并经匹配/统计单测、真实工程快照冷读检查；没有运行 G1 正式根或接续，不能称 G1 已获资格。A/B 正式调度、最终 DEV/条件 TEST 未进入执行或获准路径。用户原定 2026-11-09 的所有分段截止保持不变；本轮在实际失败分支提前封存并停用监督，不等待截止后自动重试。
