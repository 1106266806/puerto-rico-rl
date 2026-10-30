# Evolver 1.52 Python 移植交付

日期：2026-10-30。执行依据：`prompts/127_EVOLVER_PYTHON_PORT_PROMPT.md`。

## 结果

按用户后续确认，本阶段交付 **独立 Python 版及完整原始策略池**，停止继续处理 Excel
入口。Python 版已完成数据/源码转换审计、批量对局和可复现性验证；没有完成 Excel
逐步差分验证，不能据此宣称与原 Excel 在所有局面完全等价。

成果保存在长期目录：

- `D:/spark/编程练习/波多黎各/runs/external_opponents/evolver_python_v1/`
- 同目录的 `evolver_python_v1.zip` 是独立本地备份，15 个文件逐个校验通过。
- ZIP SHA256：`7325fd74ef40489398a9489e3d8e19eb527af643216230c3326e13b92524b6ee`。
- 包内 `model/` 是生成的 Python 和策略数据；`validation.json` 是最终验收证据；
  `bundle_manifest.json` 记录文件哈希。仅需 Python 3.12+ 标准库即可对局，无需 Excel。

从上述目录执行：

```powershell
python -B -m scripts.evolver_port.run model --seed 0 --games 1
python -B -m scripts.evolver_port.run model --seed 1 --rows 6 6 6 6
```

第一条已在独立包目录实际运行，四人终局得分 `[54, 56, 46, 63]`、17 轮，与验收记录
seed 0 一致。第二条使用每个座位工作表第 6 行策略；可选范围为 6–2005。

## 全部策略核对

原文件：Tony Mitton, Puerto Rico Evolver 1.52, 2 February 2005。
原 XLS SHA256：`8cf466a3eadc6d1c211e7123ab31fc74865bb5688faa1fde75b2d19b515cf9ab`。
构建工具只接受此已检查版本。

| 原表 | 原策略行数 | 已导入 | 参数段数 |
|---|---:|---:|---:|
| P1 | 2,000 | 2,000 | 26,000 |
| P2 | 2,000 | 2,000 | 26,000 |
| P3 | 2,000 | 2,000 | 26,000 |
| P4 | 2,000 | 2,000 | 26,000 |
| P5 | 2,000 | 2,000 | 26,000 |
| 合计 | 10,000 | 10,000 | 130,000 |

逐单元格比较全部九张工作表，结果相同；没有仅选取头部策略，也没有去重。
10,000 指策略条目数，并非 10,000 种独立算法，原数据中的重复条目原样保留。
每条有 13 段：阶段触发条件，以及早/中/晚期各自的角色、殖民者分配、建筑与种植园偏好。
四人默认使用 P1–P4；P5 数据也完整保留。

## 处理逻辑保留方式

转换器逐条将原 VBA 转成实际 Python 函数，提供原模块行号映射，遇到未知语法即失败。
没有使用新的手写启发式替代原策略。包括 Computer_Player 的全部 7 个过程，以及
Main 的游戏流程、生产、角色收益、建筑、交易、仓储、普通船/码头和计分判断。
总计 44 个可执行转换过程；最终测试均有调用覆盖，但不代表所有条件分支均被覆盖。

兼容层保留数组上下界、ByRef 参数、整数舍入/溢出、For 计数器与一次性边界计算、
非短路逻辑、字符串拼接和比较。Rnd 使用 VB6 递推及 Single 精度，种子采用
`Rnd(-seed-1)` 的可重现约定，不声称还原过去一次 Timer 随机化状态。
递推依据 [Microsoft VBMath](https://github.com/dotnet/runtime/blob/main/src/libraries/Microsoft.VisualBasic.Core/src/Microsoft/VisualBasic/VBMath.vb)，
还用本机 Microsoft.VisualBasic.VBMath 的独立输出核对了负种子后的随机序列。

本次范围不包含 Excel 人机界面和另行运行的遗传繁殖/变异训练流程。两个已废弃的
旧殖民者分配过程与三个纯 UI 过程保留明确的不可调用标记；只读窗体渲染不执行。
这些不用于当前电脑对局。原版上游规则和策略缺陷没有偷偷修正。

## 验证

最终证据为工作树 `runs/evolver_port/validation02.json`，并已复制到长期包内。

- 100 局四人对局全部正常结束，累计 6,264 次角色回合；默认每人 3 金币。
- 3/4/5 人各用第 6、1005、2005 行固定策略，9 局均结束。
- seed 0、1、7、23 各重复运行，2,263 个检查事件中的决策、参数、全局局面、随机数
  消耗及工作表更新完全一致。这是 Python 自身的精确重现，**不是 Excel 对照**。
- 对保留但当前游戏流不调用的独立码头选择辅助函数，另外验证最多货物和同数择先两例。
- 从原 VBA 重建生成源与行号映射，与交付文件完全相同。
- `python -m pytest tests/unit/test_evolver_port.py -q`：7 passed。
- `python -m ruff check scripts/evolver_port tests/unit/test_evolver_port.py`：PASS。
- `python -m ruff format --check scripts/evolver_port tests/unit/test_evolver_port.py`：PASS。
- `python -m mypy scripts/evolver_port --follow-imports=silent`：8 个源文件 PASS。
- 独立包在系统 Python 3.14 下的端到端运行 PASS；构建和主要验收用独立 Python 3.12。

100 局及附加验收共约 58 秒；示例独立启动一局约 0.42 秒，含数据加载。
这不是训练吞吐基准，也不是与人类、Strategic 或其他模型的胜率评测。
本项目 core/训练代码没有修改，因此未重复运行无关的完整训练测试矩阵。

## Excel 尝试与权限恢复

先前用户授权开启入口。本轮普通用户级 AccessVBOM 临时值写入后，Excel 仍拒绝访问；
两次实际修改都有 `restored=true` 与 `workbook_unchanged=true` 的收据。
一次用户策略路径尝试在创建时被系统拒绝访问，没有修改该路径。
随后可见只读工作簿已打开，用户确认看到并要求直接以 Python 版交付。没有再尝试
降低安全设置、运行遗传训练或保存原工作簿；没有取得 Excel 差分通过结果。

## 边界与版本管理

`training_pool_admitted=false`。要接入自己的训练仍需要语义动作/局面适配、隐藏信息
隔离与双方规则一致性验收；不能直接把完整 legacy state 当作正常对手 observation。
没有启动 PPO、修改另一个窗口的训练或自动晋级模型。

原作者源码、策略及生成衍生文件没有上传 GitHub；尚未找到明确的上游再分发许可。
Git 只保存自行编写的转换/运行/验收工具、测试、用法和归档文档。本地 ZIP 与目录是
同盘两份，不等于异地资产备份。

开发分支：`codex/external-opponent-deployment`；本阶段提交记录以 Git 日志和最终回复
为准。main 未修改；没有创建或移动 Tag；是否合并由用户决定。

归档：`prompts/127_EVOLVER_PYTHON_PORT_PROMPT.md`、本报告。
