# 波多黎各可视对战平台离线版

本机四人桌，默认 **1 真人＋3 AI**，AI 选择 **Evolver 1.52**。也可切换为 3 真人＋1 AI。压缩包从空存档启动，新对局只保存在解压目录的 `runs/local_battle_ux`。

## 农庄规则修复版

本包使用 `basic-4p-v2`。农庄抽地后，开拓者本人或已配工建筑舍的持有者仍可在正常选择时取一块采石场，须有库存和岛屿空位。双重资格不会增加领取次数。

**请解压到新的空目录，保留旧程序和存档。** 旧程序创建的 v1 对局仍从原目录继续。不要把旧 `runs` 复制到新目录，也不要覆盖旧包。首次验证可在服务启动后查看 [本机模型列表](http://127.0.0.1:8766/api/v2/models) 顶层的 `ruleset_version`。该修复不改变对手模型，不包含土地记牌实验。

## 在另一台电脑启动

1. 使用 64 位 Windows 10 或 11。完整解压到本地可写目录，建议使用较短路径，例如 `C:\Games\PuertoRico`。
2. 双击 `启动对战平台.cmd`。第一次启动时会在解压目录内建立 Evolver 的受限运行目录。
3. 浏览器会打开 [本机对战桌](http://127.0.0.1:8766/battle)。如果浏览器未自动打开，可手动打开该地址。

运行时保持启动窗口打开。8766 已占用时，可从解压目录运行 `启动对战平台.cmd --port 8767`。Python 3.14 x64 和固定依赖已随包附带，首次启动与正常对战均可离线。应用只监听本机。

## 版本与来源

Evolver 1.52 的原版 VBA 与策略由 Tony Mitton 制作，本包使用可视化平台适配的 Python 移植。移植项目未确认上游再分发许可，转发所含 Evolver 资产前请核对授权。CPython 的随附许可在 `portable/python/LICENSE.txt`。[Evolver 原版页面](https://boardgamegeek.com/filepage/8766/pr-030205zip)

压缩包内 `portable/bundle-manifest.json` 记录所附文件的 SHA-256。附带的宿主 Python 和 AI 隔离运行包分别使用 `portable/host` 和 `portable/python`。首次启动生成的模型隔离目录及新对局保存在解压位置。

在新版源码重建后，终局也会将 TXT 摘要和精简 JSON 写入 runs\local_battle_ux\战报\。已有压缩包仍保持原样。
