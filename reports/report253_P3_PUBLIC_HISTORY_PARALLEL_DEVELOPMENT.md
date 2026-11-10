# P3 公开历史并行开发交付

P3-A 对应下一代方案的公开历史输入。执行范围为隔离实现和轻量 CPU 验证。实际授权与完整实施方案见 [Prompt183](../prompts/prompt183_P3_PUBLIC_HISTORY_PARALLEL_IMPLEMENTATION.md)。

## 实现

- [历史编码](../src/puerto_rico/rl/public_history.py)从已提交的选角、生产、售货和出货事件增量重建最近两轮。当前轮、未提交微动作和隐藏信息不进入输入。记录轮次、事件游标、滚动状态及前缀 SHA，恢复时用原公开事件重算。
- [训练接入](../src/puerto_rico/rl/public_history_runtime.py)沿用 Credit PPO，在共享 MLP 上增加零初始化历史投影。两组保留相同结构与起点，采样、价值 bootstrap、旧概率复算和 minibatch 都传入历史张量。原调用默认不附加历史。
- [评测](../src/puerto_rico/rl/public_history_eval.py)按预定四座位块走合法动作和确定性重放。P3 的 H_role 在选角时采样，其他动作按最低 ID 打破 argmax 并列。TEST 的 T6 用两个冻结旧 P 加 Strategic，T5 要求另行确认留出专家身份。P3 与 E6 的场景和随机流分域。
- [统计](../src/puerto_rico/rl/public_history_score.py)核验模型 SHA、桌型、座位和所有完整场景，按四座位块同步重采样三父，分别计算 B 对 A 与 B 对原父模型的主效应和退化护栏。
- [收据与恢复](../scripts/p3_public_history_receipts.py)复用不可变发布与独立复制工具，支持双副本逐 SHA 校验、只读冷载入以及补齐写在备份之后中断的主盘收据。单元入口接受既有控制层的 lease 和物理预算登记回调。

## 本轮验证

- 单线程 CPU，禁用 CUDA。P3、Credit、Critic、Generalist、Visibility、Replay 共 46 项通过。覆盖合成更新的中断/回滚/重跑、暗牌与秘密 VP 扰动、确定性终局重放、四座位配对、统计拒绝残缺数据、临时双副本的损坏隔离和收据补齐。
- Ruff 格式和 lint 检查通过。mypy 定向检查新增 7 个源文件通过。只读清单入口 python -m scripts.p3_public_history 输出 PLANNING_ONLY。
- 工程验证使用测试对手或合成帧。真实冻结专家加载、多进程原生 Job、真实 F 盘冷恢复、P3 吞吐及资源资格属于下一阶段。正式 P3 更新、DEV、TEST 均为 0，本轮没有可供采用的新模型和实力结果。

## 交接

隔离分支 codex/p3-public-history 从 a43ea207 分出。交付前只读核对 E6 当时冻结的 492 个源码与协议文件，SHA 全部匹配。E6 聊天报告恢复派发，P3 以 E6 封存、独立退出和资源交接凭证作为真实资格的启动门槛。

交接后，先登记 P3 自己的窗口、硬截止、原三父与冻结对手 SHA、留出使用账本及独立 D/F 根。用最终原生 Job 入口验证单元预算、进程退出、真实 F 盘下一样本/下一更新一致性和吞吐，再决定正式派发。实力验收仍按预登记 DEV 和条件 TEST，结果只裁决公开历史增益。项目晋级另按原方案验收。
