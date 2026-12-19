# 桌游视图接入 C10 对战

[委托原文](../prompts/prompt138_TABLETOP_BATTLE.md) · [朋友版说明](../docs/c10-friends.md) · [完整版说明](../docs/c10-complete.md)

## 范围

以 codex/battle-c10-portable 的 40890ee 为起点。预览 V3 原先用固定数组展示玩家、货物、职业、AI 记录和公共区域，弹窗没有网络操作。V4 预览仍是单独的示意稿。可玩版使用 /battle 原有的 BattlePlay、/api/v2/human-games 快照和带请求编号的提交路径。Tabletop.tsx 使用 React portal 隔离桌面样式，只有一个请求控制器。金框选择只传服务端给出的 action_id，未映射的动作仍可从全部行动进入。复用配工与仓储编辑器、草稿、暂停、恢复、校验、AI 速度和单步。完整面板保留旧操作。

新增初始总督、公开得分累加、明置市场累计翻牌及牌堆和弃牌数量，未添加牌序或种子。累计翻牌含首批与开拓阶段补牌，重洗后可重复计数。局中对手分数取公开事件和建筑面分，直接裁判改分需在完整面板核对。原本机 OPEN_VP 裁判面板保持原有行为。AI 窗口展示每席最后一次完整行动和公开结果，不展示模型内部推理。初始顺位只影响默认姓名，真实席位编号、行动者、模型与观察接口不变。四张原创图由图像生成工具制作，独立 JPEG 预加载，含岩壁和矿镐的采石场不含人形工位标记。

## 验证

- web 目录执行 npm.cmd test，9 个文件共 58 项通过。VITE_PORTABLE_BATTLE=1 下 npm.cmd run build 和 tsc -b 通过。新增测试覆盖滚动到第七块田以后的数据、非本人公开分、货位、工位、真人席、合法 ID 和锁定。
- python -B -m pytest -q -p no:cacheprovider，独立临时目录，覆盖 integration 的 test_battle_session、test_battle_board_targets、test_battle_hacienda、test_battle_storage_form、test_tabletop、test_battle_evolver 和 unit 的 test_battle_c10、test_battle_evolver_assets、test_battle_evolver_policy。首次临时目录权限异常后改用独立目录。66 通过，13 因默认资产路径缺失跳过。将 BATTLE_EVOLVER_LPAC_PACKAGE 定向至完整版测试副本已准备的隔离目录后重跑 Evolver 集成与资产两个文件，14 项通过（1 项重叠），共 79 项不同测试通过。ruff check、ruff format --check 和 mypy 对本次四个 Python 文件通过。
- Windows x64 Edge 无头浏览器驱动实际真人席。接入过程的 C10 自动播放完成 16 轮，decision_seq 667。最终朋友版单步模式完成 15 轮，decision_seq 565，包含翻牌重洗、终局及JSON 和中文战报。第 7 轮脚本在已轮到真人时等待单步超时，确认界面禁用符合预期，修正驱动等待后重新启动服务，从同局 decision_seq 190 冷恢复至结算。验证真人第一物理席为初始第四顺位，职业、选地、建筑、生产、卖货、装船、配工、暂收草稿、仓储均经实际浏览器操作。最终局战报保存在测试副本 runs/table-friends/runs/local_battle_ux/战报。非真人棋力测试。
- 最终完整版 3 真人加 1 Evolver 模式验证 16 步及 AI 行动、切换完整面板、退出恢复、对手详情和记录弹窗，未跑完整局。1024×768、1280×650、1366×768、1536×864、1920×1080 检查主要区域无溢出。目视确认采石场在缩略图与中央版图均为深灰矿镐，区别于白糖与紫色工位。独立预览另查 0 至 79 人的若干等候数量、两列交易厅和左右对称货舱。未做跨浏览器或真实玩家可用性研究。
- 使用 scripts/package_c10_battle.py 读取原 Hacienda v2 包和 runs/portable/c10.f32，完整版加 --complete。两个 ZIP 全部条目按清单验证，另对照原 Report317 离线包，朋友版 2038 项、完整版 2046 项引擎、RL、模型和运行时等文件字节相同。两版在独立解压副本运行 scripts/start_portable_battle.py --no-browser，分别查到预期模型，预加载图片可解码，启动页正常。测试服务已关闭。

## 交付

F:\PuertoRicoReleases\C10-Tabletop-V4 内含干净副本、两份 ZIP 及 SHA256SUMS.txt。朋友版默认 8780，完整版 8781。建议给朋友使用仅含 C10 的朋友版。旧版继续在旧目录使用，不搬入原存档。未修改 main、创建标签、训练或改变模型。

| 包 | SHA-256 |
|---|---|
| 朋友版 | 9f0f645a57442b808981b661a9d3c3ec755641d7cba8bbf661f06a410122f245 |
| 完整版 | 916ae003a23bf50d113f1e792670579bf474d84137def7280efaa43cfddf3775 |
