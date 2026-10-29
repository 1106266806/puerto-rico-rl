# 本地对战交互改进版实施与验收

实施日期：2026-10-29（北京时间），在 2026-10-30 08:00 截止前完成。
实际执行 Prompt：[126_LOCAL_BATTLE_UX_IMPROVEMENTS_PROMPT.md](../prompts/126_LOCAL_BATTLE_UX_IMPROVEMENTS_PROMPT.md)。
启动、使用与接口说明：[local-battle-ux.md](../docs/local-battle-ux.md)。

## 交付与隔离

- 新工作树：`C:\Users\Lenovo\.codex\worktrees\local-battle-ux\波多黎各`。
- 分支：`codex/local-battle-ux`，基于已交付提交 `3da999947eb9c0e8cbf1509ac3ff6722b5c5c7c7`。
- 新入口：`http://127.0.0.1:8766/battle`，存档 `runs/local_battle_ux`。
- 原版仍为 `http://127.0.0.1:8765/battle`，原工作树 `local-battle-v2`。旧局继续在原版使用，不迁移。
- 原版进程 PID 48572、启动时间 2026-10-29 14:06:11 在收尾核验时未改变；原工作树 HEAD 未变且 clean。
- 原模型 manifest SHA256 `2863f22d1d0da88e62f7c6e4690925039e45d39262829569596a1c4bc2a54e62`、
  preparation SHA256 `a47a55f8441f56b2bd2ed518dee58989187c904ccbdaeb0988bc8fd65fa32fd8` 均与开始时相同。
- 未写入原版源码、模型包和真实对局；未修改训练工作树、core、RL、权重、观察或动作协议。
- 串行验证、低优先级、CPU 单计算线程；真实完整对局验证固定单逻辑 CPU。没有 GPU、训练或批量性能评测。
- 同机 CPU/内存仍为共享硬件，不能把工作树、进程和数据隔离称为物理资源完全隔离。

Astra 完成方案和关键路径只读复核，两位 Sol 6.1 xhigh 分别实现后端与界面；主代理完成独立运行包、集成、真实 F21、浏览器验收和 Git 备份。

## 实现内容

1. 完整 AI 动作间隔默认 2 秒，可选 1/2/3/5 秒，支持本页暂停和下一个完整动作。
   每条内部微动作仍独立持久化，界面串行合并至完整动作，最大 26 次；没有提前推理。
   新局开始自动播放；刷新、恢复、后台或切局暂停。在途结果须核验，不把暂停当作撤销。
   四席上一步行动从有效分支日志重建，具体结果可展开查看。
2. 真人市长列出所有工位，保留当前占用，数字和加减调整，实时统计人数及必要待命。
   草稿按对局/分支/行动者/决策/工位身份保存，确认前不推进服务器。
   `POST /api/v2/human-games/{id}/colonist-allocation` 接收完整方案，由服务器编译原微动作序列。
   候选环境完整验证后，一次 ALLOCATION 意图/提交、决策编号增加一次；非法方案不改变真实局面。
   恢复、回执、历史、批注、检查点、裁判分支和导出均支持此事务。
3. 交易厅固定四槽，含空格、名称、辅助颜色、占用/空余、新卖入高亮；商人行动区同步显示。
   持久保留最后交易摘要，包含真实收入和清空内容。卖入后同次清空仍显示过程；独立清空不伪造卖入。

HTTP 路径继续 v2，持久协议为 `local_table_session_v3`、导出 v3；不放宽旧局身份。
完整动作新增 `allocation_details` 冻结当时工位名称；`last_trading_action` 可跨后续非交易动作、刷新和裁判分支重建。
实际执行源码身份：`f623fd9be5693b7b4710f23e4b7b3a60c66ca8df94ea1e3fb38268dc806f00dc`。

## 自动验证

后端合并回归 **82 passed in 95.81s**：

```text
python -m pytest tests/integration/test_battle_session.py tests/integration/test_referee_corrections.py tests/unit/test_model_registry.py tests/integration/test_server_api.py -q
```

最后交易持久摘要及工位名称改动后，相关复测 **8 passed, 31 deselected in 2.92s**：

```text
python -m pytest tests/integration/test_battle_session.py -k "human_allocation_preserves or allocation_crash or allocation_api or trading_effects or ai_mayor_micro or clear_only" -q
```

覆盖两种模式及各座位、候选非法零修改、重复/陈旧请求、保存中断恢复、暂停竞态、ALLOCATION 单事务、
分支来源重放、批注与 JSON/JSONL、四席摘要和交易历史恢复。测试策略不是模型强度评测。

前端全部 **8 文件、45/45 测试通过**，单 worker、无文件并行，12.96 秒；TypeScript 和 Vite 生产构建通过。
包括首动作延时、整组微动作、展示中切单步、丢失最终回执查询、后台/刷新暂停、26 步上界、
市长草稿/单 POST、交易 0–4 槽及重复商品显示、卖入清空、历史摘要、具体分配和仓储结果。

全部改动 Python 文件及脚本 Ruff 通过。会话、整单分配、展示、API、执行身份和 app 六模块正常依赖解析 mypy 通过。
`git diff --check` 通过。没有修改或删除失败测试来取得通过。

## 真实 F21 与信息边界

新版包为独立文件复制，未链接原包；新 LPAC profile：
`PuertoRico.Inference.e2dc266f6f43088bccb32db398cf7208`。
权重 SHA256：`32a4f59e1d1c8a3b4f0d6c0edd00d13caa3f350ebb77654b04b5d3900bc19976`。
新版隔离准入 `runs/battle_inference/lpac-inference-validation.json` 通过 8 个状态：与原策略输出一致，
隐藏 seed/RNG/农田顺序成对变化保持模型输入、mask 和输出相同。3 个禁止文件读取（包括新版存档探针）
返回 errno 13；模型包只读、临时目录可写；网络访问拒绝 winerror 10013。没有向模型传递存档或完整状态。

`scripts/validate_local_battle.py` 在独立 TEST 数据中串行完成：

| 模式 | 决策数（含 AI 微动作） | F21 调用 | 真人完整市长事务 | 耗时 | 结果 |
|---|---:|---:|---:|---:|---|
| 1 真人 + 3 AI | 595 | 530 | 12 | 44.91 秒 | 终局、导出一致、精确恢复 |
| 3 真人 + 1 AI | 367 | 152 | 21 | 23.08 秒 | 终局、导出一致、精确恢复 |

两局恢复均 **0 次模型调用**，JSON/JSONL 终局记录一致；真人由确定性测试策略代替，标签 TEST，不能用于真人示范或胜率结论。
证据：`runs/battle_ux_validation/288bd1d63dc74f1ebe9ffd7d3020e4b7/verification.json`。

## 浏览器与重启验收

使用临时端口 18766、`--test-records`、独立 `runs/local_battle_ux_ui_validation`。
实测对局 `battle-2ab5955c8c0a40d3af08fcf9fb683da1`：

- 新局默认 2 秒；暂停播放后仍可真人操作。
- 市长增加/减少人员可反复修改；刷新恢复草稿且决策仍为 #1、棋盘未提前更改。
- 一次确认后 #1 → #2，切到下一真人的独立草稿；累计三次真人整单。
- AI 市长点击一次完整单步，三条原微动作 #4 → #7，形成一个完整分配并停住。
- 生产结果显示玉米 ×1；商人行动区和公共区同步四空槽。售出后占用 1/4、剩余 3，显示玩家三收入 1 钱。
- 刷新仍显示交易和四席最近行动。停止并重启同一 TEST 服务后，决策仍 #12、AI 等待，页面保持播放暂停，交易摘要恢复。
- 浏览器控制台无 error/warn。截图已保存至本任务可视化目录 `battle-ux-mayor.jpg`、`battle-ux-trading.jpg`。
- 两次临时 QA 服务（PID 59276、44212）均由本任务结束；原 8765 继续运行。

## 已知边界与备份

完整动作间隔是显示确认后的最小等待；实际推理/保存耗时可使总等待更长。
页面暂停只约束本页派发；需要跨页面阻止推进时使用保存到服务器的裁判暂停。
市长仅数字与加减，不含拖动；移动人员时先从原工位减少。旧局不能在新版加载。
真实浏览器覆盖一段含市长、生产、交易的流程；所有时序与错误组合由定向测试覆盖，并非所有组合都重复人工点击。
本次没有评估或更换 F21 策略能力。

开发分支正常提交并推送，未合并 main、未创建或修改 Tag；最终提交号和远程状态见交付回复及 Git 历史。
模型、运行包、网页构建和对局证据在本机忽略目录，未声称由 Git 备份。Prompt 与报告分别使用独立递增编号，未覆盖历史文档。
