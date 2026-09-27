# F23 v2 稳健性评测执行报告：启动前远程备份受阻

## 结论与状态

本轮在 G0 停止，**正式 F23 v2 评测没有启动**。按 [Prompt 54](../prompts/54_STAGE_F23_V2_ECOLOGY_EVALUATION_PROMPT.md) 的固定门槛，修复分支须先完成远程备份。对 `origin` 的两次正常 push 均遇到 `Recv failure: Connection was reset`，因此没有创建 v2 正式 manifest，没有启动控制器，也没有开始 12 小时实验时钟。该网络故障不提供任何模型强弱证据。

| 状态 | 实际值 |
|---|---|
| G0 远程备份 | `PUSH_PENDING`；已按协议尝试两次，未强推 |
| 工程准备 | `PASS`；`missing=[]` |
| 正式 v2 运行 | `NOT_STARTED`；运行目录与 manifest 均未创建 |
| 固定重放 | 0／116 次分片执行 |
| CALIBRATION | 0／192 分片，0／768 局 |
| CONFIRM | 0／6,144 分片，0／24,576 局 |
| G5 正式验收 | `NOT_RUN` |
| learning_evidence_status | `NOT_ASSESSED` |
| training_started | `False` |
| promotion_status | `NOT_AUTHORIZED`；D0 仍为冠军 |

## 来源核验与停止原因

当前开发分支为 `codex/stage-f23-manifest-recovery-repair`，起点提交为 `c9724a6`，包含修复提交 `58afa60`。`origin` 为 `https://github.com/1106266806/puerto-rico-rl.git`。工作区起初没有已跟踪文件修改；33 个编号 07–39 的历史未跟踪 Prompt 保持原样。

使用现有 `load_and_verify_preparation_ready()` 实际验证 `runs/engineering_validation/stage_f23_v2/PREPARATION_READY.json`：`status=PASS`、`missing=[]`。其准备身份哈希为 `13F86F21C1479A28DBFD35BA4DDE24A054653E5C7C6E77E233AC71BBB1CB472A`。使用现有 `status(RUN_ROOT)` 得到 `NOT_STARTED`；检查时正式运行目录不存在。这说明修复后的入口仍处于可启动的工程准备状态，但不能绕过本轮远程备份门槛。

实际执行了两次同一正常命令：

```powershell
git push -u origin codex/stage-f23-manifest-recovery-repair
```

两次均失败，错误均为 `fatal: unable to access 'https://github.com/1106266806/puerto-rico-rl.git/': Recv failure: Connection was reset`。未执行第三次尝试，未使用 force push、替代远程或覆盖远程历史。未启动 `python scripts/evaluate_stage_f23.py --mode all --workers 4`。旧 F23 v1 的 INVALID 历史与旧产物没有修改。

## 时间与验证

本轮任务开始于 **2026-09-27 04:40:57 UTC／12:40:57 北京时间**。截至报告初次定稿 **2026-09-27 04:45:51 UTC／12:45:51 北京时间**，已耗墙钟 **294 秒**。归档提交及后续核对会使本轮实际结束略晚；正式实验时间为 **0 秒**，其 12 小时 manifest 尚不存在。远程两次尝试、来源核对和归档的逐阶段精确起止时间未事先仪器化，分别保留为 `null`，不填推测值。worker 活动时间为 0；没有创建 worker。

本轮仅更改归档文档，没有修改执行源码、模型、种子或任务清单。实际运行的只读检查包括 Git 状态、分支和远程、归档编号、正式运行目录存在性，以及上述准备凭证与正式状态校验；后者通过。没有重新运行工程全量测试，也没有执行 G5。F23.1 报告中的 450 项测试通过、64 局仪器回归和约 32 分 12 秒工程验收属于**此前**的证据，不能算作本轮新执行或正式 12 小时耗时。

## 后续入口与 Git 交付

先在网络恢复后完成正常远程备份，并重新核验准备凭证、分支、控制器和锁。备份成功且正式状态仍为 `NOT_STARTED` 时，才使用原命令 `python scripts/evaluate_stage_f23.py --mode all --workers 4` 首次启动。无需重新设计桌型、重跑工程 preflight 或重置任何历史状态。此为尚未执行的后续步骤，不代表本轮已获得正式结果。

本报告与 Prompt 54 单独提交在当前开发分支；远程状态保持 `PUSH_PENDING`。未合并 main，未创建或修改 Tag，未晋级模型；33 个历史未跟踪 Prompt 未纳入提交。
