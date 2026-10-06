# H1：冻结模型人机接口工程报告

执行状态：**COMPLETE**。新增固定r0A人机模式、自动保存、恢复、批注和终局导出。
相关验收全部通过；本轮服务、watchdog、登记子进程和测试浏览器页已经关闭。
`training_started=False`，`new_training_updates=0`，`learning_evidence_status=NOT_ASSESSED`，
`promotion_status=NOT_AUTHORIZED`。D0冠军身份不变。

## 1. 身份、时间和范围

- Prompt：`prompts/63_H1_HUMAN_FROZEN_POLICY_PLAY_PROMPT.md`，完整保留实际执行规格。
- 基线：`b158b20ad75226ba20518955f635f7387d42fd4a`；开发分支：`codex/h1-human-frozen-policy-play`。
- 开始UTC：2026-10-06T07:26:59.832148+00:00；北京时间：2026-10-06T15:26:59.832148+08:00。
- 报告成稿UTC：2026-10-06T08:02:38.375617+00:00；北京时间：2026-10-06T16:02:38.375617+08:00。
- 截至成稿墙钟：2138.543秒。
- 实现停止边界：2026-10-06T16:06:59.832148+08:00；验收停止边界：2026-10-06T16:19:59.832148+08:00；总截止：2026-10-06T16:26:59.832148+08:00。
- 本地源码提交核验完成：2026-10-06T15:58:29.638021+08:00，在40分钟实现边界之前。
- 最终报告提交、可选推送及最终交付时间另存`delivery_receipt.json`，不以成稿时间冒充完成时间。

本轮不要求用户参与；自动脚本驱动真人座位完成测试。没有实际真人完整对局，没有模型训练，
没有启动夜间实验或自动续查。旧F20–F26执行源码、历史实验文件和规则引擎未修改。
实现、测试与浏览器操作重叠进行，未独立记录的纯实现/纯归档耗时为null，不能从并行活动相加推算墙钟。

## 2. 已实现能力

标准四人桌：座位0为真人入口，座位1/2/3共享只读F21 r0A；网页显示为座位1～4。
模型严格加载`configs/ppo_stage_c.json`，使用固定评测相同的确定性动作选择。
checkpoint SHA-256：`580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349`，验收前后相同。
配置SHA-256：`A5003F1A2C493C092EA424DFF423B423A3FCA77CB6280DEFB0391EA239984437`。
加载失败明确返回错误，未回退随机Bot。原网页`/`继续为原随机Bot桌；新网页为`/human`。

一个会话只持有一个`PuertoRicoEnv`；真人和模型均通过动作codec和`env.step`推进。
市长分配/船长存储复用有界微动作和核心最终语义校验。中文按钮显示实际目标和数量，
桌面展示角色、供应、市场、船、建筑及占用、金钱、商品、自己的VP、公开事件和终局并列排名。
固定真人视图，服务器拒绝调试/换座参数，局中不开放完整回放、seed、未来牌堆或对手秘密VP。

新增接口：POST `/api/human-games`；GET同路径会话；POST会话`/actions`及`/annotations`；
GET终局`/replay`。请求ID、决策序号及会话锁阻止双击/重试/并发重复走棋。
模型每个决策只调用一次策略，HTTP按最多32次动作/两秒批次边界推进。

日志在`runs/human_play/<session_id>/`，不进入Git。严格JSON、独立临时文件、fsync/读回、
不可覆盖的原子发布；完整提交是历史事实。末尾意图经身份和状态核验后确定性补齐一次。
服务重启从原seed重放已保存动作，包含微动作，不重新调用策略决定历史。
提交链及终局结果核验失败停止恢复或导出。活跃会话也检查manifest和提交头。

浏览器保存最近会话及未确认请求；网络失败后复用同一请求ID重试。每步自动保存，
可对已提交的真人入口动作添加`USER_OPINION`批注。终局导出包括回放、可见观察、
合法动作、选中动作、来源和批注。

所有记录默认`purpose=HUMAN_PLAY_REFERENCE`、`training_consumed=False`、
`evaluation_holdout=False`。本轮未把回放送入PPO。真人入口的`HUMAN`表示座位来源，
自动客户端也可驱动该入口；不能仅凭标签认定是真人示范。

## 3. 真实模型整局与恢复证据

最终HTTP整局由StrategicHeuristicBot脚本选择真人座位动作，其他三席使用真实r0A。
这是一局工程验收，不能据此评价用户或模型的真人对战实力。

- 完整微动作：845；真人入口202，模型643。
- 核心语义动作：302。
- 最终分数（座位0/1/2/3）：{'0': 45, '1': 39, '2': 51, '3': 27}。
- 排名组：[[2], [0], [1], [3]]。
- 原始语义动作重放至同一状态哈希；完整会话恢复至相同环境/微状态及提交计数。
- 市长及船长微动作中途重建、独立Python进程再次加载均一致。
- 写入意图前后、推进后提交前、提交后确认前故障注入均只计一次动作。
- 损坏提交、错误协议、错误checkpoint、非法动作、错误来源、旧序号、矛盾请求均拒绝。
- 两个并发请求只能提交一个动作。
- 测试禁止调用Adam.step、PPOUpdater.update及torch.save；原模型哈希未变化。

浏览器实际验收会话：`human-c87402a222974842a2988f01ea0f000d`。提交市长、部分分配后刷新、确认分配、
模型行动、保存测试批注，随后重启后端/前端并继续同一会话。
服务重启前后视图、合法动作和决策序号精确一致：17动作，
其中真人入口4、模型13；批注1条；最终console错误0。
此会话单独标注`H1_AUTOMATED_BROWSER_VERIFICATION`，不能当作真实人类示范。
截图：`runs/engineering_validation/h1/browser_smoke.png`；DOM及证据：`browser_final_snapshot.txt`、`browser_smoke.json`。

## 4. 实际验收命令

最终后端39项通过：新增H1测试15项、旧server4项、codec/replay/visibility/RL接口20项。
前端5项通过：原页面1项、新页面4项。未运行全部历史训练实验套件，不宣称全量训练回归通过。

| 检查 | 实际命令 | 结果 / 退出码 | 活动墙钟秒 |
|---|---|---|---:|
| `final_pytest` | `python -m pytest tests/integration/test_human_policy_session.py tests/integration/test_server_api.py tests/unit/test_action_codec.py tests/unit/test_replay.py tests/unit/test_visibility.py tests/integration/test_rl_interface.py -q --basetemp runs/h1_delivery_pytest_tmp -o cache_dir=runs/h1_delivery_pytest_cache` | PASS / 0 | 46.217 |
| `frontend_acceptance` | `npm.cmd run test` | PASS / 0 | 2.201 |
| `frontend_build` | `npm.cmd run build` | PASS / 0 | 1.042 |
| `lint_pass` | `python -m ruff check src tests scripts validation` | PASS / 0 | 0.119 |
| `types_frozen` | `python -m mypy src tests/integration/test_human_policy_session.py --cache-dir runs/h1_mypy_cache` | PASS / 0 | 0.803 |
| `final_format` | `python -m ruff format --check src/puerto_rico/server tests/integration/test_human_policy_session.py` | PASS / 0 | 0.121 |
| `random_smoke` | `python scripts/play_random_games.py --games 10 --seed 0` | PASS / 0 | 0.349 |
| `replay_smoke` | `python scripts/validate_cross_process_replay.py --games 2 --seed 0` | PASS / 0 | 1.025 |
| `compile` | `python -m compileall -q src/puerto_rico/server tests/integration/test_human_policy_session.py` | PASS / 0 | 0.120 |

随机smoke为10局；跨进程replay为2个seed×4种配置，均PASS。
类型检查覆盖整个src及新测试，共72文件。静态检查覆盖src/tests/scripts/validation。
前端build包含TypeScript编译及Vite构建。可选依赖回归证明缺少NumPy/Torch时旧API仍工作，
人机接口返回明确503；没有强制旧随机Bot模式安装训练依赖。

最终验收命令都有绝对截止/单次超时，并登记PID及Windows创建时间；检查结束无遗留子进程。
早期直接执行的定向检查已退出，未独立保存其进程登记与单次限时证据，相关字段为null。
命令活动时间不能相加当作本轮墙钟。

| 阶段 | 开始UTC | 结束UTC | 实测秒 |
|---|---|---|---:|
| final_pytest | 2026-10-06T07:59:34.751391+00:00 | 2026-10-06T08:00:20.968308+00:00 | 46.217 |
| frontend_acceptance | 2026-10-06T07:48:31.775271+00:00 | 2026-10-06T07:48:33.976701+00:00 | 2.201 |
| frontend_build | 2026-10-06T07:48:35.430711+00:00 | 2026-10-06T07:48:36.472716+00:00 | 1.042 |
| lint_pass | 2026-10-06T07:55:08.772111+00:00 | 2026-10-06T07:55:08.891387+00:00 | 0.119 |
| types_frozen | 2026-10-06T07:54:54.681417+00:00 | 2026-10-06T07:54:55.484483+00:00 | 0.803 |
| final_format | 2026-10-06T08:00:22.366621+00:00 | 2026-10-06T08:00:22.487906+00:00 | 0.121 |
| random_smoke | 2026-10-06T07:49:39.588883+00:00 | 2026-10-06T07:49:39.937679+00:00 | 0.349 |
| replay_smoke | 2026-10-06T07:49:41.308001+00:00 | 2026-10-06T07:49:42.332926+00:00 | 1.025 |
| compile | 2026-10-06T07:49:44.000443+00:00 | 2026-10-06T07:49:44.120254+00:00 | 0.120 |

### 开发中发现并修复的问题

保留真实失败记录，不将开发尝试计作训练：初次测试引用不存在的replay函数，改用核心
new_game/apply_action重放；随机输入测试未触发船长存储，换为有生产行为的自动客户端，
未删减存储验收；前端多测试缺少cleanup，修正隔离；首次临时Vite启动遗漏原代理配置，
改为显式加载vite.config.ts；截图发现浅色区文字对比度不足，修正并重新实测。
过程中格式、导入及类型问题均在源码提交前修正。维护脚本初次依赖未安装psutil，改用
已验收的Windows进程身份函数；没有新增系统依赖。未知的早期尝试耗时保留null。

## 5. 安全停止、限制与使用

本轮所有登记计算/服务/watchdog进程共核对108个PID及创建时间，存活0；
最新服务清理记录survivors为空；测试浏览器页已关闭。没有改睡眠设置，没有自动关机，
没有遗留训练控制器或自动续查。模型与游戏数据保留本地。

启动方法见`docs/human-play.md`：一个终端启动127.0.0.1:8000的uvicorn，另一个终端在web
运行npm dev（127.0.0.1:5173），打开`http://127.0.0.1:5173/human`。
本轮结束时服务关闭，用户以后自行启动。建议新建一局，不把自动验收局当作自己的示范。

限制：本地单服务进程、固定真人座位、固定r0A三对手；未提供网络多人、云部署、
动态换模型或在线学习。两秒为批次派发边界，单次CPU推理不被中途强制打断。
服务重启从历史完整重放，极长日志的恢复成本随动作数量增加。真人数据后续用于学习
仍需独立核验、按整局划分和对照实验；本轮只交付采集与对战接口。

## 6. Git、归档与备份

- 源码提交：`a2e56afe263cbf165e51475acbff4fc2d3a196d1`，12个本轮文件，本地对象/跟踪/工作副本一致性VERIFIED。
- source hash：`3f1de1a5e86cbe4825e50c5ac01e0223d1215314f6d6d106296b3343040a989a`。
- 远程：`origin` → `https://github.com/1106266806/puerto-rico-rl.git`。
- 成稿时工作区受跟踪文件clean；33个历史未跟踪Prompt保留。
- 本报告将单独提交；随后普通HTTP/1.1推送限30秒，失败最多重试一次。
- 成稿时远程状态NOT_ATTEMPTED；实际报告commit、推送结果及最后进程核验绑定在
  `runs/engineering_validation/h1/delivery_receipt.json`，本报告不预先宣称推送成功。
- 未修改main，未创建Tag，未合并；是否合并由用户决定。
- 模型、对局、日志与截图未由Git备份；没有加入大型运行产物或敏感认证文件。
- Report：`reports/67_H1_HUMAN_FROZEN_POLICY_PLAY_REPORT.md`；未覆盖Report66或任何历史Prompt。

| 本轮文件 | 工作文件SHA-256 |
|---|---|
| `docs/human-play.md` | `ee17272f6b6a2ddf2834f8fdc3a0d592bc1f17740d5fbf777ba83f2d2e331a90` |
| `prompts/63_H1_HUMAN_FROZEN_POLICY_PLAY_PROMPT.md` | `e647a18b7f266d3af63402d414de73487da93c9dc289326991bb36b940a751b8` |
| `src/puerto_rico/server/app.py` | `b226a118ab1f2085ebf651eb7e44b6c8c698ccfbe095e3d735fe3e62a0968187` |
| `src/puerto_rico/server/frozen_policy.py` | `65e2b93a5871660bdd4dfb1153fa84f1f0395c31cd4c0cf51a880f9b05568dd9` |
| `src/puerto_rico/server/human_api.py` | `a64fcad6ccffdd4d7341e63deebd0b0dce7b4d13abcd9bfa32210f2fa7377acf` |
| `src/puerto_rico/server/human_session.py` | `2c77153468c639ab7ef29710c9dffe0ee41a85d3f23b1cf8731663ae399fa253` |
| `src/puerto_rico/server/session_journal.py` | `3850be20bf49319ed14ca4c99f465e81ec90e058fe089e0fd46fb7beadb4fcb6` |
| `tests/integration/test_human_policy_session.py` | `00396cf4f775d0f0b830b5d694a1a0b365690faa34b06e508dc61ef0797bebe4` |
| `web/src/App.tsx` | `089ae6096fcbbe72b3f38cabc06a6f0a4795ccbffc150d7af48d4d12502ea335` |
| `web/src/HumanPlay.test.tsx` | `4b5ce296c451c4e399946a02516d335ff3b2096e6657ba43925dad99072951bf` |
| `web/src/HumanPlay.tsx` | `cf1a37e3379587b843df77484a32f20a66f55aa832cbb7f5f0f5654d9abd1403` |
| `web/src/styles.css` | `66c58a0aeee577df1a96e6707a0a80b5a35fd59f7e95db71e65a71857e5dc284` |
