# H1：用一小时完成冻结模型人机接口开发、测试与保存

## 1. 目标与时间

由 **GPT-6.1 Sol xhigh** 执行。用户这一小时只提供电脑持续运行条件，**不要求用户参与对局，也不预留真人体验时间**。

沿着刚才讨论的方向，完成“真人与冻结模型对战，并保存后续可用的回放”的第一版。自动脚本代替真人验证，开发结束后用户可以择时开局。

本次不启动新训练、不修改历史实验，也不自动消费真人数据。

一小时从实际实施开始计时：

```python
started_at = time.time()
development_stop_at = started_at + 40 * 60
validation_stop_at = started_at + 53 * 60
finish_at = started_at + 60 * 60
```

- 前40分钟：实现和定向测试。
- 第40～53分钟：停止增加功能，验收已完成内容。
- 最后7分钟：报告、本地提交、有限推送、清理本轮进程。
- 未完成时保存明确的工程检查点，不降低验收标准、不声称已经可玩。
- 结束时关闭本轮启动的服务、浏览器自动化及测试进程，用户之后再启动网页。

本次不启动长时间全量训练回归套件，不设置自动续查。

## 2. 固定实现方案

从实际核验的当前开发提交创建 `codex/h1-human-frozen-policy-play`。当前核验基线为 `b158b20ad75226ba20518955f635f7387d42fd4a`。

默认四人桌：

```text
座位0：真人
座位1、2、3：冻结的原F21 r0A
```

模型路径及哈希：

```text
runs/ppo_baseline/stage_f21_role_exploration_v3/formal/r0A/milestone_001048576.pt

580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349
```

采用现有固定评测的**确定性选动作模式**，不额外引入探索采样。三个座位共享只读权重；游戏随机性仍来自各局环境。严格加载原配置，失败时明确报错，不回退随机Bot。

### 会话与网页

复用现有FastAPI、React及 `PuertoRicoEnv`。新增人机会话适配层，每局只持有一个环境，真人和机器人统一通过 `env.step(action_id)` 推进。旧网页/API保持兼容。

新增接口：

```text
POST /api/human-games
GET  /api/human-games/{id}
POST /api/human-games/{id}/actions
POST /api/human-games/{id}/annotations
GET  /api/human-games/{id}/replay
```

动作请求固定包含：

```python
{
    "request_id": "...",
    "decision_seq": 12,
    "action_id": 34,
}
```

同会话串行处理；重复请求返回已有结果，旧决策编号返回冲突。每次机器人只调用一次策略。使用短批次推进和有界请求处理，避免网页一直等待机器人完成大量动作。

网页首版必须支持：

- 创建和继续已有会话。
- 显示训练模型名称及版本，而不是把随机对手标成模型。
- 展示正常决策必需的公开桌面信息。
- 普通动作有明确中文名称。
- Mayor分配与Captain存储采用现有codec的逐项选择及确认，显示目标、数量、剩余资源。
- 每一步自动保存；可选填写文字批注。
- 终局显示分数、排名和并列。

人机模式固定真人视角，服务端拒绝局中换座、调试视图及完整回放下载；完整回放仅在终局后提供。不能只隐藏前端按钮。

### 实施优先级

按以下顺序完成，不同时铺开全部界面工作：

1. 模型严格加载、会话统一推进、可恢复日志。
2. API和真实模型自动整局测试。
3. 页面接入、公开桌面信息和微动作操作。
4. 批注、终局导出和使用说明。

40分钟到达时停止增加功能。若第三项尚未可靠完成，交付后端及明确的网页缺口，标记 `PARTIAL`。

## 3. 关键代码与回放契约

日志保存在忽略目录 `runs/human_play/<session_id>/`，不进入Git。每次动作保存行动者可见观察、合法动作、选中动作、来源、版本及公开事件。

核心推进骨架：

```python
def apply_decision(session, request, source):
    with session.lock:
        previous = session.journal.lookup(request.request_id)
        if previous is not None:
            verify_same_request(previous, request)
            return session.current_view()

        env = session.env
        validate_turn_and_sequence(session, request, source)

        actor = env.agent_selection
        mask = env.action_mask(actor)
        action_id = request.action_id

        if type(action_id) is not int:
            raise ValueError("action id must be an integer")
        if not 0 <= action_id < len(mask) or not mask[action_id]:
            raise ValueError("illegal action")

        # 必须复制，防止随后推进修改引用中的内容。
        record = capture_visible_decision(
            session, request, source,
            observation=env.observe(actor),
            legal_mask=mask,
        )

        session.journal.prepare(record)

        try:
            _, _, terminated, truncated, info = env.step(action_id)
            session.journal.commit(
                record,
                capture_verified_result(session, info),
            )
        except Exception:
            session.mark_recovery_required()
            raise

        session.advance_sequence()
        return session.current_view()
```

辅助函数须实际实现，不能固定返回成功。

持久化规则：

- 使用独立临时文件、flush/fsync、读回验证及原子发布。
- `prepare`不是完成事实；完整提交记录才计入历史。
- 恢复时从原始开局重放已提交动作，不重新调用模型决定历史动作。
- 未完成意图先核验，再确定性重放一次并补齐提交；损坏或冲突不能静默忽略。
- 恢复包含Mayor/Captain微动作进度；不能只保存核心棋盘。
- 浏览器刷新复用会话ID，不自动创建新局。
- 内部seed和恢复信息留在服务器文件中，不进入局中正常响应。

每局记录：

```python
{
    "protocol": "human_frozen_policy_session_v1",
    "purpose": "HUMAN_PLAY_REFERENCE",
    "training_consumed": False,
    "model_id": "F21_r0A",
    "checkpoint_sha256": "...",
    "inference_mode": "deterministic",
    "seat_sources": ["HUMAN", "MODEL", "MODEL", "MODEL"],
}
```

本次只采集可靠参考数据。真人动作不直接混入现有PPO buffer，批注不自动作为“正确答案”。

## 4. 验收与时间保护

必须运行与本次实现有关的后端测试、格式/静态检查，以及前端测试和构建。未改动部分不追加耗时训练实验。

验收场景固定为：

- **真实模型整局：** 自动客户端通过新增API提交人类座位的合法动作，其他三席使用真实r0A，运行到终局；报告明确这不是实际真人对局。
- **恢复一致性：** 普通决策及Mayor/Captain微动作中途重建会话，继续后与连续执行结果一致。
- **请求幂等：** 双击、网络重试、旧决策编号不会重复走棋。
- **信息边界：** 正常视图、事件、错误信息及局中导出不泄露隐藏信息。
- **模型保护：** 错误哈希拒绝；禁止优化器更新；模型文件前后哈希一致。
- **网页冒烟：** 实际打开页面、提交动作、刷新恢复，检查关键公开信息和操作是否可用。
- **故障保存：** 提交前后故障不会重复动作，恢复冲突明确失败。

所有测试、服务和网络命令设置有限期限。本轮启动进程记录PID、创建时间和用途，结束仅清理身份匹配的自有进程，不按名称批量终止Python。

截止时仍有验收未完成，记录 `PARTIAL` 或 `FAILED` 及具体缺失，不能标PASS。

## 5. 归档、Git与交付

实施前阅读AGENTS、检查Git和归档最大编号，保留33个历史未跟踪文件。预计：

```text
Prompt63：H1_HUMAN_FROZEN_POLICY_PLAY_PROMPT
Report67：H1_HUMAN_FROZEN_POLICY_PLAY_REPORT
```

完整归档实际执行规格。报告包含已实现能力、未完成项、实际测试、真实模型整局结果、时间、模型哈希、启动方式和进程退出证据。

完成且验证通过的内容形成开发提交；若时间耗尽，则以明确的工程检查点保存本轮工作并记录未通过项，不把它标为可玩版本。只暂存本轮文件，不提交权重和对局数据。

正常推送单次最多30秒，最多重试一次；失败记录 `PUSH_PENDING`，本地交付仍有效。不改main、不创建Tag。

**最终交付是这一小时内完成的代码、可核验测试和清楚的接续入口；不要求用户在这一小时内参与，也不让后台任务在电脑随后睡眠时仍继续计算。**
