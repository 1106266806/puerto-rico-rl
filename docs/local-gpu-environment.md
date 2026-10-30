# 本机 GPU 环境

2026-10-31 为下一代专家池方案建立的独立环境。用途是后续开发与受验计算；安装完成不代表已授权训练。

## 已验证配置

| 项目 | 实际值 |
|---|---|
| 解释器 | `.venv/gpu/Scripts/python.exe`，Python 3.12.15 |
| Torch | 2.9.1+cu130，内置 CUDA 13.0 runtime |
| 显卡 | NVIDIA GeForce RTX 5070 Laptop GPU，compute capability 12.0 |
| wheel 架构 | 包含 sm_120 |
| 驱动 | 616.92，未因本任务升级 |
| NumPy | 2.5.4 |
| 包管理器 | uv 0.12.22 |

原 `C:/Python/Python314/python.exe` 仍为 Python 3.14.2 / Torch 2.9.1+cpu，复核 CUDA 不可用，与任务前一致。未来实验必须写明使用哪个解释器，不能只写 `python`。

PyTorch 从 [官方 CUDA 13.0 安装源](https://download.pytorch.org/whl/cu130) 安装，其余开发依赖来自 PyPI。选择相同 Torch 2.9.1 的 GPU 构建，避免同时引入大版本迁移。没有安装 torchvision、torchaudio、WSL 或完整 CUDA Toolkit。

## 使用与复核

从仓库根目录运行 PowerShell：

```powershell
& .venv/gpu/Scripts/python.exe -X utf8 scripts/verify_gpu_environment.py --output runs/engineering_validation/gpu_environment_20261031/smoke.json
```

脚本仅创建合成张量和临时权重文件，检查 CPU/GPU FP32 矩阵一致性、NumPy 桥接、FP32/BF16 attention 前后向、mask 采样、CUDA RNG 恢复及权重序列化。没有游戏入口、优化器或参数更新。临时文件在已忽略的 `runs/engineering_validation/gpu_smoke_temp/` 内生成并关闭删除，避免系统 sandbox 临时目录的访问差异。

本次最终 smoke 的实际结果见 [Report 169](../reports/169_NEXT_GENERATION_EXPERT_POOL_LOCAL_PLAN_REPORT.md)。这个测试不证明整局吞吐、旧策略动作一致、训练恢复或长期稳定性；这些由 [分阶段方案](next-generation-expert-pool-local-plan.md) 单独验收。

## 重建与版本记录

全部 25 个已安装包精确记录于 [requirements-gpu-win-py312.txt](../configs/requirements-gpu-win-py312.txt)。这份文件锁定包版本，不包含 wheel hash、操作系统或驱动锁；正式实验还须在自己的资产 manifest 中记录完整环境与代码身份。

仅在目标环境尚未建立、没有运行任务时重建；不要用重建命令覆盖运行中环境。以下命令把 Python 和 uv 缓存放在 D 盘本仓库的忽略目录；重建另一个独立环境时相应修改目标路径。

```powershell
$env:UV_PYTHON_INSTALL_DIR = Join-Path (Get-Location) 'runs/toolchains/python'
$env:UV_CACHE_DIR = Join-Path (Get-Location) 'runs/toolchains/uv-cache'
uv python install 3.12.15 --no-bin --no-registry
uv venv .venv/gpu --python ./runs/toolchains/python/cpython-3.12.15-windows-x86_64-none/python.exe --no-project
uv pip sync --python .venv/gpu/Scripts/python.exe --torch-backend cu130 --index-url https://pypi.org/simple configs/requirements-gpu-win-py312.txt
uv pip check --python .venv/gpu/Scripts/python.exe
```

`--torch-backend cu130` 让 uv 为 PyTorch 选择专用官方源，其余包使用 PyPI。uv 命令显式设置缓存路径，避免本机已有全局 `D:/uv-cache` 的权限差异。无需激活虚拟环境或修改全局 PATH，直接使用上述解释器即可。

依赖和缓存没有进入 Git。安装后磁盘快照：C 约 25.6 GiB、D 约 135.58 GiB 可用；不是承诺未来训练可用容量。保留旧环境使回退只需选择原解释器，不卸载系统 Python 或覆盖旧 Torch。
