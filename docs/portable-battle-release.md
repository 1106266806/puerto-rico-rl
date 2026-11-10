# 波多黎各可视对战平台

本机四人桌，默认 **1 真人＋3 AI**，AI 选择 **Evolver 1.52**。也可切换为 3 真人＋1 AI。压缩包从空存档启动，新对局只保存在解压目录的 `runs/local_battle_ux`。

## 在另一台电脑启动

1. 使用 64 位 Windows 10 或 11，并安装 [64 位 Python 3.14](https://www.python.org/downloads/windows/)。安装时可启用 Python Launcher 或把 Python 加到 PATH。
2. 完整解压到本地可写目录，建议使用较短路径，例如 `C:\Games\PuertoRico`。
3. 双击 `启动对战平台.cmd`。第一次需要联网安装 Python 依赖，并在本机建立 Evolver 的受限运行目录。启动完成后打开 [本机对战桌](http://127.0.0.1:8766/battle)。

运行时保持启动窗口打开。8766 已占用时，可从解压目录运行 `启动对战平台.cmd --port 8767`，随后打开相应端口。无需 Excel、Node.js、GPU 或训练环境。应用只监听本机。

## 版本与来源

Evolver 1.52 的原版 VBA 与策略由 Tony Mitton 制作，本包使用可视化平台适配的 Python 移植。移植项目未确认上游再分发许可，转发所含 Evolver 资产前请核对授权。CPython 的随附许可在 `portable/python/LICENSE.txt`。[Evolver 原版页面](https://boardgamegeek.com/filepage/8766/pr-030205zip)

压缩包内 `portable/bundle-manifest.json` 记录所附文件的 SHA-256。首次启动生成的依赖环境、模型隔离目录及对局保存在解压位置，可独立于其他项目运行。
