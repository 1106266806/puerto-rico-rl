# 训练大纲修订 · 公开历史与有限步搜索

[用户委托](../prompts/prompt257_PUBLIC_HISTORY_AND_LIMITED_SEARCH.md) · [现行训练大纲](../docs/evolver-strength-training-outline.md) · [专家池总纲](../docs/next-generation-expert-pool-local-plan.md)

**仅完成路线设计。** 将公开得分和对手行为的对照排在土地记牌之后、四输出架构之前。离线分叉在生成 Action-Win 标签时使用，实战有限步搜索在强对手阶段之后单独验收。搜索通过后，才评价关闭搜索的蒸馏学生。

## 采用这个顺序的依据

| 已有观察 | 大纲中的决定 |
|---|---|
| [旧 P3 试验](evidence/report304_midterm_and_protocols.md#L25-L27)的 864 局开发对照中，两轮历史相对零输入只改善 0.0104 名，区间跨零 | 从公开事件累计得分和最近两轮行为摘要分别测试。已有摘要未证明能提高 N 的棋力 |
| [R2 单次改选](report307_R40_R2_DIAGNOSTIC.md)在冻结 C2 的四类局面都没有证明固定次选更好 | 全部合法动作均纳入离线标注，包括合法跳过。先验证独立排序和校准，再检验实战改选 |
| [旧终局推演](168_F21_FINITE_SEARCH_VALIDATION_REPORT.md)在 10 秒内仅 2/24 个局面满足性能要求。[另一项短搜索](report304_PUERTO_RICO_FINAL_PROJECT.md#L113-L117)在 72 对开发局中名次变差，仅覆盖两个开局种子 | 对比关闭搜索、一个角色阶段和一个完整轮次，单列轮中剩余跨度。分别检查本席估值、对手回应、改选收益、延迟与回退 |
| [独立复验](report309_NIGHT_N_REPLICATION.md)中，随机桌与三名 E6 压力桌表现不同 | 单测强对手训练，条件性引入旧策略快照。对手分布变化后重新校准再测实时搜索 |

## 本次边界与核对

- [Report312](report312_PUBLIC_LAND_MEMORY_DESIGN.md)和 [Astra Light 交接](../docs/public-land-memory-astra-light.md)沿用原文。18,432 局 PPO、39,936 局对照、另限 256 局工程验证仅属于土地记牌计划。后续研究另立协议，未分配本轮预算。
- 对照修订前提交 `0f4efbd` 检查差异、引用、步骤顺序与执行文件一致性。没有改动规则、训练、评测、模型、模拟器或其他窗口的控制器。
- 本次新增科学对局、回放、训练更新、搜索标注和工程试跑均为零。新方案的增益和时延仍待后续验证，未选定新模型。
