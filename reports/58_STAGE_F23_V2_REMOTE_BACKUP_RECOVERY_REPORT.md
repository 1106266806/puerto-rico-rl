# F23 v2 远程连接恢复与启动报告

## 已解决的阻塞

Report 57 所记启动阻塞是 GitHub HTTPS 连接重置，发生于正式实验之前。此次使用单次命令选项 `http.version=HTTP/1.1`，只读连接及正常 push 均成功。没有改写全局或仓库 HTTP 配置、关闭 TLS 验证、替换远程或强推。成功重试证明备份已恢复，但不足以断言旧故障一定由 HTTP 版本造成。

实际成功命令：

```powershell
git -c http.version=HTTP/1.1 ls-remote origin HEAD
git -c http.version=HTTP/1.1 push -u origin codex/stage-f23-manifest-recovery-repair
```

两次命令工具记录的运行时间分别为4.755931秒、3.459051秒（不含外部工具等待），合计8.214982秒，不代表整个排查墙钟。推送后本地 HEAD 与 upstream 均为 `fbb05648ec0a99e714e31301636e6de8b58b79a0`。远程 `origin` 仍是 `https://github.com/1106266806/puerto-rico-rl.git`。

## 准备核验和正式启动

现有 `load_and_verify_preparation_ready()` 再次返回 PASS、missing为空；正式 `status(RUN_ROOT)` 为 NOT_STARTED。进程清单检查未发现已有 F23 控制器，且无旧锁与新 manifest。执行代码、测试及模型均未修改，因此未重复既有450项工程验收。

随后按已授权统一入口，以隐藏窗口启动唯一控制器：

```powershell
python scripts/evaluate_stage_f23.py --mode all --workers 4
```

- PID：27944。
- 进程创建：2026-09-27 05:52:22.0570835 UTC／13:52:22.0570835 北京时间。
- manifest 开始：2026-09-27 05:52:24.1309385 UTC／13:52:24.1309385 北京时间。
- 评测截止：2026-09-27 16:52:24.1309385 UTC／2026-09-28 00:52:24.1309385 北京时间。
- 总截止：2026-09-27 17:52:24.1309385 UTC／2026-09-28 01:52:24.1309385 北京时间。
- 协议：stage_f23_ecology_robustness_v2；run_kind=EXPERIMENT。
- workers=4，torch_threads=1，training_started=false。
- 准备凭证SHA-256：13F86F21C1479A28DBFD35BA4DDE24A054653E5C7C6E77E233AC71BBB1CB472A。

启动记录、锁、stdout和stderr位于 `runs/strategy_diagnostics/stage_f23_ecology_robustness_v2/`，由 `controller_launch.json` 记录准确路径和启动身份。首次检查控制器存活、stderr为空；此为启动事实，不代表重放或评测已经完成。

## 运行与交付边界

当前尚无完整评测结论。CALIBRATION目标192分片／768局，CONFIRM目标6144分片／24576局；运行数量、完整墙钟与分阶段耗时将在终止报告中依据实际产物填写。本轮未训练、未晋级；learning_evidence_status=NOT_ASSESSED，promotion_status=NOT_AUTHORIZED。旧F23 v1 INVALID及Report57的历史阻塞记录原样保留。

已建立同一任务每30分钟静默续查 `f23-v2`，旧 `f23` 仍PAUSED。完整确认前不读取效果；PAUSED不自动恢复；终止后检查G5并归档下一编号报告（预计59），随后暂停续查。

本次仅新增Prompt55和本报告，当前分支仍为 `codex/stage-f23-manifest-recovery-repair`。启动基线已完成远程备份；本轮归档文件另作正常提交及push，最终提交与同步状态以Git记录和任务交付消息为准。原有33个历史未跟踪文件保持未跟踪；无main合并或Tag操作。
