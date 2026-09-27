# F23 新桌型稳健性测试

F23 固定比较 D0 和 F22 已确认的 r0A 终点。每个对局种子、桌型与焦点座位成对；三个对手在同一配对中保持相同。D0 继续是冠军。本阶段不训练，也不自动晋级。

## 固定协议

- 执行身份：`stage_f23_ecology_robustness_v2`。
- 16 个桌型：9 个专家集中桌、D00–D03 的 r0A 对手密度桌、H01–H03 的训练重复对手桌。完整定义在 `scripts/evaluate_stage_f23.py` 的 `TABLES` 中。
- 对手别名 `P0/P1/P2` 分别绑定 r0A/r1A/r2A；`E` 只绑定当前焦点 D0 或 r0A。历史 A/B/C/D0 不变。
- CALIBRATION：6 个新种子，192 个四座位分片，只校准时间。
- CONFIRM：192 个独立新种子，6,144 个四座位分片，24,576 局。
- 12 小时总墙钟从首次 manifest 创建开始；第 11 小时结束评测，最后一小时用于验证和交付。暂停不重置时钟。
- 四个 CPU worker，每个一个 Torch 线程；初始化最多 300 秒，每个分片最多 900 秒。
- F22 原确认数据仅用于来源和轨迹重放，不并入 F23 效果估计。

## 执行与恢复

从仓库根目录执行：

```powershell
python scripts/evaluate_stage_f23.py --mode all --workers 4
```

运行目录为 `runs/strategy_diagnostics/stage_f23_ecology_robustness_v2/`。`status` 模式只读。需要携带电脑时运行 `--mode pause`，等控制器确认在途分片已提交、worker 已退出且锁已释放，并显示“已安全暂停，可以合盖”。恢复使用同一个 `all` 命令；不得重新分配种子、重新预算或清除已提交分片。

源码与模型身份在校准前冻结。已提交分片损坏、来源不符、非法动作、空 mask、非有限值或重放分歧使实验无效。未知中断不会自动解释为合法暂停。

## 统计与结论

同 seed、桌型和座位先做 D0/r0A 配对；四座位取均值。按原始种子进行 10,000 次共同 bootstrap，统计种子 23023。主比较让三个压力测试家族各占三分之一；D00 只用于锚点及密度交互。逐桌报告名次、第一组、独占第一、共同第一和终局分差，并区分相对起始 Governor 座位。

`ROBUSTNESS_PASS` 需要主平均排名改善至少 0.10 且 95% 区间下界大于零；三个家族的排名区间下界不小于零；全部 16 桌逐桌排名下界不小于 −0.10、首位率差下界不小于 −0.03；16 桌宏平均排名下界不小于零。否则机械输出 `AVERAGE_GAIN_WITH_ROBUSTNESS_GAPS` 或 `NO_SUPPORTED_GENERALIZATION`。工程不完整时为 `NOT_ASSESSED`。

生产和角色指标只作行为解释，不作为奖励或成功门槛。固定 checkpoint 的种子区间不包含训练重复不确定性；本阶段不能据此声称对人类玩家的获胜保证。

## F23.1 工程修复与交接

旧 v1 保持 INVALID；Report 55、原清单和全部历史产物只读。v2 不恢复 v1 身份。

本轮仅执行 `python scripts/evaluate_stage_f23.py --mode preflight --workers 4`。
工程目录为 `runs/engineering_validation/stage_f23_v2/`。工程验收检查相同输入
两次同进程预检与一次跨进程预检、8 个真实仪器分片的暂停恢复及同进程参考
（64 局）、全量测试和静态检查。仪器采用 INSTRUMENT 身份及 F22 既有种子，
不分配正式种子、不创建 v2 实验 manifest、不启动正式校准/确认。

预检通过写 PREPARATION_READY.json 和 handoff.json 后停止。用户切换执行模型
并明确启动时才运行上面的 all 命令，创建新的 12 小时时钟。源码、测试、文档、
输入或验收证据变化会使准备凭证失效。status 不创建任何文件。

冻结 JSON 将 tuple/list 规范为同一数组，字典键顺序不影响比较；数组顺序、
数值类型、身份和时间仍严格校验。相同已有产物不重写，差异报告首个字段，
不覆盖损坏文件。旧 v1 的种子范围以“预留、未执行”进入未来隔离清单。

所有执行模式检查阶段、身份和终止状态；INVALID、INCOMPLETE、NEEDS_HANDOFF、
BUDGET_INSUFFICIENT 不自动恢复。PAUSED 只有显式恢复才继续，原时钟不变。
历史模型哈希、轨迹和信息边界必须保持一致；发现无法解释的差异则停止交接。
