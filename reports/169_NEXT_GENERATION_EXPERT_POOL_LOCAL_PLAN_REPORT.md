# 下一代专家池本机方案与 GPU 环境报告

日期：2026-10-31。

## 任务与边界

用户要求以 F21 M 和 Evolver 为专家池，提供适合当前电脑、逐阶段说明改动/对照/验收的完整方案，先不启动训练。执行中追加了必要软件安装授权，以及今后适合私人电脑的必要环境可以直接配置的长期授权。

主方案：[next-generation-expert-pool-local-plan.md](../docs/next-generation-expert-pool-local-plan.md)。
原始 Prompt 与追加授权：[132_NEXT_GENERATION_EXPERT_POOL_LOCAL_PLAN_PROMPT.md](../prompts/132_NEXT_GENERATION_EXPERT_POOL_LOCAL_PLAN_PROMPT.md)。

本次不修改规则实现、奖励、PPO、旧模型和历史实验状态，不运行游戏训练或评测，不替换默认策略，不创建心跳。

## 完成内容

1. 整理 P0–P6：规则/资产/环境准入、统一编码与吞吐、MLP/Transformer 对照、公开历史、历史联赛、有限搜索/组合动作、产品验收。每阶段分别规定改动、控制变量、证据和退出条件。
2. 冻结专家与重新训练的对照模型分开；专家主要作为对手。F21 M 不必继续训练变强才能冻结；Evolver 必须先完成适配与准入，不能将现有小样本胜率当成正式强度结论。
3. 记录本机 Ryzen 9 8945HX、32 逻辑处理器、31.8 GiB RAM、RTX 5070 Laptop 8151 MiB、驱动 616.92。设计采用小并发、单 GPU learner、串行训练 seed 与独立评测预算。
4. 三份 F21 M 与配置在主/备份目录共 8 次 SHA-256 复核通过；Evolver 包内 15 个清单文件复核通过。只证明资产字节身份，未进行模型加载/恢复或正式训练池准入。
5. 研究参考包括 Ataraxos、ICLR 2026 策略梯度重评、PSRO、GenBR、ReBeL；文档明确多人一般和局限与本机计算边界。研究链接及本地报告来源均在主方案。
6. 已将长期环境配置授权写入根 `AGENTS.md`；现有架构文档添加明确标记为提案的入口。
7. 新增 `scripts/verify_gpu_environment.py`，只验证合成矩阵、attention 前后向、mask 采样、CUDA RNG 和临时 tensor checkpoint，不含 optimizer 或游戏入口。

## 环境安装与验证

原环境 `C:/Python/Python314/python.exe`（Python 3.14.2 / PyTorch 2.9.1+cpu）保留。
新增 `.venv/gpu/` 使用独立 Python 3.12，Python 安装及 uv 缓存位于项目已忽略的 `runs/toolchains/`。
选择官方 PyTorch 2.9.1 CUDA 13.0 wheel，以保留当前 Torch 版本同时启用 Blackwell GPU。无需安装 torchvision/torchaudio、完整 CUDA Toolkit 或更换驱动。

安装完成：Python **3.12.15**、Torch **2.9.1+cu130**、NumPy **2.5.4**。25 个依赖的精确版本记录于 [requirements-gpu-win-py312.txt](../configs/requirements-gpu-win-py312.txt)，使用方法与重建命令见 [local-gpu-environment.md](../docs/local-gpu-environment.md)。重建命令的 `uv pip sync --dry-run` 成功解析全部 25 包并返回 Would make no changes；`uv pip check` 通过。未执行第二份空环境的完整重装，故不声称离线恢复演练已完成。

最终合成 smoke：**PASS**。

| 检查 | 结果 |
|---|---|
| CUDA / 目标架构 | CUDA 13.0，device capability 12.0，wheel 含 sm_120 |
| CPU/GPU FP32 矩阵数值一致 | PASS，atol/rtol = 1e-4 |
| NumPy / Torch 桥接 | PASS |
| FP32 attention 前向与有限梯度 | PASS |
| BF16 attention 前向与有限梯度 | PASS |
| masked sampling | PASS，未采样非法索引 |
| CUDA RNG 恢复 | PASS，固定序列精确相同 |
| 临时 tensor checkpoint | PASS，保存/读取后参数逐位相同 |
| 峰值 allocated / reserved | 23.11 / 28.0 MiB，仅合成检查 |
| 实际游戏 / optimizer steps | 0 / 0 |

最终证据文件：`runs/engineering_validation/gpu_environment_20261031/smoke.json`，SHA-256 `6146bd623bbae09360a1af648c5d6b44d4158d14994ecc4494491662bef9bc3a`。它是本机忽略产物，不声称随 Git 上传；上述关键结果写入本报告。训练进程、专家行为一致性、性能基准及完整训练恢复仍未验收。

安装中正常 sandbox 下载受限，使用已有安装授权通过权限提升从官方源完成。验证脚本曾在 CUDA 初始化前读显存统计而失败，已显式初始化；随后系统 sandbox 临时目录写入失败，改为本仓库忽略目录中的临时文件。uv 检查曾遇全局缓存权限及命令参数问题，最终改用项目缓存和经过 dry-run 的命令。未关闭 TLS 校验、未修改驱动、未靠放宽数值阈值通过检查。

再次读取原解释器，仍为 `C:/Python/Python314/python.exe` / Torch `2.9.1+cpu` / CUDA unavailable。安装后可用空间快照：C 25.6 GiB，D 135.58 GiB。

## 文档与代码验证

- 新 smoke 脚本 Ruff check / format check、mypy：PASS；本次变更没有运行全套游戏或训练测试。
- 主方案相对链接有效，Mermaid fence 成对；预算复算：P2 正式基础训练 1572864 learner transitions，初步 TEST 3456 局，独立确认 13824 局。均为未来协议规模，本次实际执行 0 局。
- 已读取并沿用训练标准、实验组织、夜间修复与心跳规范；本地提交门槛与 GitHub 备份独立，未新增 push 成功才可计算的限制。
- P0 规则修复、Evolver 正式准入、真实吞吐、训练恢复和统计强度验收均未执行，明确保留为未来事项。

## Git 与归档

任务起点：`codex/night-auto-recovery`，HEAD `f03eebf`，跟踪 `origin/codex/night-auto-recovery`；origin 为 `https://github.com/1106266806/puerto-rico-rl.git`。起点 tracked 工作区 clean，另有 33 个历史 untracked Prompt 文件，全部保留且不纳入本次提交。

本次 Prompt 使用独立序列 132，Report 使用独立序列 169，未覆盖历史文件；主方案位于 docs，无根目录重复副本。开发提交与 push 结果在最终回复报告，不把开发完成视为正式晋级。未修改 main，未创建/修改 Tag，是否后续合并由用户决定。
