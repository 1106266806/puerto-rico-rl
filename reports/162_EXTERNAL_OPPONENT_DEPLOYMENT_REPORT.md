# 外部对手下载与部署可行性

日期：2026-10-30（Asia/Shanghai）。授权来源：Prompt 126。

## 结论

已下载三个候选的原始资产。TAG 和 Python Competition 的四人完整对局已在独立环境跑通；
TAG 四人初始金币已通过外层参数适配改为每人 3 枚，并验证搜索状态副本保留该设定。
这次完成的是独立部署可行性，不是接入本项目训练池：**training_pool_admitted=false**。
未启动 PPO、进化训练或正式强度评测，未改动本项目 core、现有训练配置、模型或历史实验。

| 候选 | 下载/检查 | 运行结果 | 下一处缺口 |
|---|---|---|---|
| TAG | master 源码、官方 v4.0 轻量 JAR、独立 Java 21 | 四人随机局与 1 MCTS + 3 Random 整局通过 | 动作/状态适配、信息边界与完整规则等价性 |
| PuertoRico_AI_Competition | 源码与两个 PPO checkpoint | 四种启发式四人局、1 MCTS + 3 启发式四人局通过；两局回放一致 | 与本项目引擎连接、隐藏 VP 处理及正式强度测定 |
| Puerto Rico Evolver 1.52 | 原始 XLS、18 个 VBA 模块、9 张工作表 | Excel 16.0 可打开；自动桥接被 VBA 工程访问信任设置阻止 | 选择外部调用方式或移植策略；明确再分发许可 |
| Tropic Euro | 检查历史官网 | 当前网页是无关内容，不接受为程序来源 | 如需继续，寻找可信历史镜像；未下载其程序 |

更正先前资料初筛：Competition 的比赛轨道只有 2p/3p，但其底层引擎确实支持 4p/5p；
本轮已实际验证 4p。其四人初始金币本来就是 3，不需要修改。

## 来源、资产与版本

长期本地资产根目录：`D:/spark/编程练习/波多黎各/runs/external_opponents/`。
它位于主检出目录的 Git 忽略区，不在本次可清理工作树内。

- `downloads/`：原始 ZIP/JAR。来源记录在 `scripts/external_opponents_sources.json`，
  SHA256 记录在 `downloads_manifest.json`，关键校验值也固定在部署脚本中。
- `sources/`：保留上游源码和 LICENSE；没有把外部引擎复制进本项目 core。
- `archive_backup/`：三个源码/工作簿包与 TAG JAR 的独立、同盘副本，逐字节哈希一致。
  同盘副本不防磁盘损坏，也不是 GitHub 模型备份。
- `restore_check/`：从 Evolver 备份解压恢复，哈希与原工作簿一致。
- `.venv/`：独立 Python 3.12.14 环境。`runtime/jdk-21.0.13+9/` 为便携 Java，
  未替换系统 Java 17、未改全局 PATH。
- `evolver_inspection/`：只读提取的 VBA 和表结构。未保存修改后的 XLS。
- `probes/`：每次 CLI 新建证据目录，保留之前的检查结果。

TAG 源码检查提交为 `033232baa88bac4b6a1fe14fae62939193cdf9f7`。
实际运行的是官方 v4.0 JAR，对应提交 `ab51aaa987776c1a85d919deb06324a6d28c840c`；
JAR 哈希与 GitHub release 公布的 digest 一致。两者没有混称同一版本，也未声称完成源码重编译。

Competition 提交为 `f533fb258242baa5d11f435d607a83f522819b92`。两个 checkpoint 用
`torch.load(weights_only=True, map_location='cpu')` 完成结构检查：输入宽度分别 225、298，
记录步数均为 5,013,504。未调用上游 `weights_only=False` 的默认加载路径；未进行 PPO 对战，
也未把二人/三人权重填充成四人模型。

TAG 与 Competition 源码均保留 MIT 声明。Evolver 未找到明确宽松的源码再分发许可，
本轮只保存本地下载与检查结果，没有把其 VBA 或策略数据提交远程。

## 适配与故障记录

TAG 原有 MCTS 配置含过时字段，原样运行报错：`rolloutTermination=DEFAULT` 已不存在。
本次独立配置使用当前默认 `EXACT`，将 `advantageFunction` 改为 `actionHeuristic`，
移除不支持的 `expansionPolicy` 与不用的 `epsilon`。保留 40 ms 搜索预算和 Puerto Rico
启发式、渐进拓宽等主要设置。该配置是新的部署候选，不能冒充历史原版性能复现。

`ThreeCoinParameters` 只修正四人起始金币并在 `_copy()` 中保留修正。
实际开局断言四席为 `[3,3,3,3]`，复制状态后的参数断言也通过。

Evolver 在独立隐藏 Excel 进程中以只读方式打开，禁用事件与外链更新；尝试添加临时测试桥接时，
Excel 返回“不信任到 Visual Basic Project 的程序连接”。没有修改信任中心或注册表，也没有
进入进化入口、更新策略 DNA 或保存工作簿。已确认测试 Excel PID 退出。这个错误不证明
游戏本身不能手动运行；只是当前自动化桥接未跑通。最终脚本另增加进程创建时间校验，防止
超时清理误杀 PID 被复用的进程；该清理分支未做故障注入，不视为生产监督资格。

## 验证证据

最终完整入口证据：
`runs/external_opponents/probes/20261029T182731874468Z/`。

入口先核原始包 SHA，再逐字节核对 71 个 Competition Python 源文件和 128 个 Java
可执行运行时文件，避免“归档是原版、实际加载文件已变”的混淆。Java 包上限 512 MiB；
同一时刻一个游戏进程。单个子进程最多 150 秒，另有局内时间和动作数限制。

| 工程检查 | 最终运行结果 |
|---|---|
| TAG 四人随机 | 完整结束，550 次决策，3 金币与副本断言通过 |
| TAG 四人 MCTS | 完整结束，347 次决策，约 3.56 秒；1 个搜索座位 |
| Competition 四人启发式 | 完整结束，325 次决策，约 0.11 秒，回放一致 |
| Competition 四人 MCTS | 完整结束，244 次决策，约 0.42 秒，回放一致 |
| 非法动作/异常 | Competition 自建烟测直接报错，不以随机动作掩盖错误；上述两局无异常 |
| Python 静态检查 | 本次四个 Python 工具的 Ruff check 与 format check 通过 |
| Evolver 恢复检查 | 从备份恢复的 XLS 与原始下载内容一致 |

Competition MCTS 烟测使用 12 次模拟、深度 20，是部署用低预算配置；并非上游默认 60 次模拟。
TAG 使用时间预算，因此多次运行可能走出不同对局；未宣称 TAG 搜索完全确定性。
这些计时只是本机少量工程数据；没有置信区间，没有跨模型、跨算法的性能比较意义。
当前核心未修改，因此未重跑与本次工具无关的全仓训练/规则测试。

## 如何复跑

从本工作树根目录执行（PowerShell）：

```powershell
& 'D:/spark/编程练习/波多黎各/runs/external_opponents/.venv/Scripts/python.exe' `
  scripts/external_opponents_deployment.py `
  'D:/spark/编程练习/波多黎各/runs/external_opponents'
```

该入口不重新下载、不安装、不启动训练，自动编译薄 Java 包装并重跑四项检查。
Python 依赖版本见 `scripts/external_opponents_requirements.txt`。
Excel 尝试与四项已通过检查独立，且有 PID 收据防重复启动；不自动重新尝试或改变安全设置。

## 进入训练池之前

1. 选定一个候选，连接本项目规则引擎的观察、语义动作和 RL micro-decision 接口。
   当前运行的是候选各自的引擎，不能直接填进我们的训练池配置。
2. 对齐信息边界。Competition 将牌堆顺序称为唯一秘密，模型视图仍含各玩家 VP；
   TAG 的玩家板复制与评分接口也需要同样检查。不得直接传本项目全知 state。
   如使用公开事件累计得分，必须明确采用公开记忆模式并公平一致地评测。
3. 对齐完整规则，尤其殖民者供应、Mayor 分配、Captain 航运/仓储、终局与平分处理。
   只改初始金币不等于完成规则兼容验收。
4. 通过上述检查后，再按座位轮换、固定计算预算和独立种子与 Strategic、历史模型对战。
   保留一部分外部策略只用于验收。不能用当前烟测分数认证“专家”。

建议先推进 Python 启发式的适配，因为已具备四人运行与回放能力、依赖简单；TAG 搜索作为
另一种候选方法保留。Excel 原版资产已保全，不必为推进其他候选而放宽本机安全设置。

## 原创性与训练路线判断

外部程序作为对手/独立考官不替代我们自己的规则引擎、模型和训练成果。若移植外部策略或
使用其决策做示范，应明确归因和许可，不把移植策略称作自主训练出的能力。
PPO 长期训练可能停滞；搜索与学习可以结合，但本轮没有证据判定哪条路线更强。
接下来需要分别控制训练预算、推理预算及未见对手泛化，不能以“训练更久”代替验收。

## Git 与范围

开发分支：`codex/external-opponent-deployment`。仅提交本轮自写部署工具、配置、来源清单、
Prompt 126 和本报告。下载包、权重、JDK、VBA、日志均留在忽略目录，不进入 Git。
原工作区已有未跟踪 Prompt 保留。未修改 main，未创建/移动 Tag，未合并分支。
提交与远程备份结果以本轮交付消息为准。
