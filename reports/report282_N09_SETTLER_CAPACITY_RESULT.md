# N09 按已有生产能力改选种植园

**预登记与源码冻结记录。** 截至北京时间 06:27，真实工程资格仍等待入场条件。本记录保留冻结设计与核验入口，开发终局待补。

## 配对设计与冻结

A 全程沿用 N07/N08 完整核验后绑定的同一个现行 H。P 只在公开终局触发前的合法选地决策改动。按作物统计现有种植园数 `n` 与已建生产楼印刷容量 `c`，均含未占用部分。原选采石场、玉米或尚有闲置印刷容量的作物时保留。原选 Pass 或容量不足的普通非玉米作物时，替代优先取已有生产楼且缺首块地的非玉米，然后取玉米或可补空容量的地。同作物多个可选市场格分别保留稳定动作编号，由原 s0M 当前 CPU FP32 logits 排序，精确同分选编号最小者。教师关闭，Basic Game v2，观察 schema 2、动作 schema 3。[预登记 Prompt 210](../prompts/prompt210_N09_SETTLER_CAPACITY_DEV.md) · [Settler 规则实现](../scripts/n09_settler_policy.py)

四张开发桌为 T_S、T_X、T_E、T_E6。A/P 双臂、48 新种子、四焦点位，计划 192 块、768 对、1,536 局。原始可回放动作、每次选地改动、首个分歧与完全相同起点和对手 RNG 随双盘 gzip 留存。主项为 T_X 的 P 对 A 名次改善点值至少 +0.10、整种子配对 95% 下界严格大于 0。T_S、T_X 的留存要求各为名次下界 ≥−0.10、分摊首位下界 ≥−3.00 个百分点，P 产品两桌等权名次至多 2。以 `random.Random(2026120209)` 做 10,000 次整 48 种子重抽，所有桌共用索引。

执行提交 `4895c03f26d00c6574e6c45e71c7542ce082ed6b`。Ruff 及 16 项关联测试通过，冻结预案的实战资格检查包括采石场、玉米、已有匹配、首块优先、第二集合、无替代、公开终局和同作物重复市场格。同期 N07/N08 的完整结果和原生退出构成生产的 H 绑定条件。实际入口为 `F:\puertorico\.venv\gpu\Scripts\python.exe -X utf8 -B scripts/n09_settler_operator.py` 的 `qualify` 与 `supervise`，各带 `--source-commit 4895c03f26d00c6574e6c45e71c7542ce082ed6b`。[调度入口](../scripts/n09_settler_operator.py)

D 主根 `D:\PuertoRicoArtifacts\FINAL_PROJECT_20261214_N09_SETTLER_CAPACITY`，F 独立备份 `F:\puertorico\PuertoRicoArtifactBackup\FINAL_PROJECT_20261214_N09_SETTLER_CAPACITY`。两份冻结文件已核验双盘字节一致且存储独立。

| 双盘冻结文件 | SHA-256 |
|---|---|
| `evidence/execution-manifest.json` | `92a4d9d75d67832bd180b391f67d4619815214c8dfa559c7721d8dd131770882` |
| `evidence/n09-seed-audit.json` | `4da61097587b89d0cdf1631f4c5d33977d42739c45001335b2bd0e462cf8e990` |

48 个有序 DEV 种子数组 SHA-256 `c41b445f79786ce53dbc8088270624a5e2827ea4ff2c3726dd254070da6a83ce`。另域工程的 192 个候选身份也已去重并核对历史，与正式保留域及受保护对手组合隔离。种子核验可从共享 `night02/reproduce_n09_seed_audit.py` 以只读方式复现。

## 生产 DEV 与安全停机

07:11:20，按新工程域在混合桌首座运行真实 A/P 一对，两局均独立打完并重放，观察到可核验的首次选地分歧。双盘 `evidence/qualification.json` SHA-256 `ddc2c6e12c9d051356615a1a2175626d1e722109585226f88e2b1bde208dc22c`。

07:14:01 正式锁定 H=Y，即 N08 只在市长分配采用三模型等权集成的通过版本。双盘 `evidence/incumbent-selection.json` SHA-256 `f492f6a3cf8497ff5c65b477bd9c464636776738fd090fad36ad547f307b79be`，`evidence/production-admission.json` SHA-256 `b51a080a152af19c882d4dc819dac9948681833901e4dd9ad515b3ce5012b564`。两臂使用完全相同的 H；P 只在注册的公开选择条件下改选。

截至 07:27:15，四桌均保存第 0 至 24 号种子、四个焦点座及 A/P 两臂。累计 100／192 块，400／768 配对，800／1,536 个实际终局，按规则完整重放。T_S、T_X、T_E、T_E6 各 200 局。当前无完整统计判定，试玩继续采用 N08_Y。

| 双盘证据 | SHA-256 |
|---|---|
| `evidence/native-exit.json` | `92a907686dd5c40cc8746d46ccb422092f0f04ee59630607ffcb94d41403550e` |
| `evidence/verified-partial-replays.json` | `f5f5d91912ecd51d3d5c0da98f7b0ef60caac499db71e18c07f4dac8c9562433` |

退出凭证覆盖 53 个原生任务、901 个进程身份，存活或未知为 0。剩余 92 个桌型种子块、368 对、736 局，四桌均从索引 25 开始。下一登记原生分组是 T_X 25–26。完整保存的未启动分组在 `night02/n09/operator/dev-result-20261202-072715-775203.json`，镜像亦在两个资产根 `evidence/operator/`。

执行分支 `codex/final-n09-settler-capacity` 继续固定在 `4895c03f26d00c6574e6c45e71c7542ce082ed6b`。监督入口 `F:\puertorico\.venv\gpu\Scripts\python.exe -X utf8 -B scripts/n09_settler_operator.py supervise --source-commit 4895c03f26d00c6574e6c45e71c7542ce082ed6b` 对本夜采用固定 07:30 截止。下一班须先冻结获授权的新运行时限和台账，并从双盘已完成清单核对恢复身份。存档分支的报告提交与冻结运行分支各自保留。

[汇总代码](../scripts/n09_settler_summary.py)
