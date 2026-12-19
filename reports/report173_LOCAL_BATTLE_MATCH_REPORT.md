# 新版人机桌 · 终局自动战报

[用户原文](../prompts/prompt137_LOCAL_BATTLE_MATCH_REPORT.md) · [操作说明](../docs/local-battle-ux.md) · [实现](../src/puerto_rico/server/battle_match_report.py) · [集成测试](../tests/integration/test_battle_session.py)

## 交付范围

原服务已逐步保存动作及终局校验文件，支持手动导出 JSON 和 JSONL。本次在新版 v2 人机桌的终局响应中生成可直接分享的中文 TXT 和精简 JSON，按会话编号放在本地存档根的 `战报` 目录。界面显示成功、失败及刷新重试方式。未改规则、模型决策、回放格式、旧版入口或实验协议。

首次生成调用原公开导出核对完整日志和重建指纹。自动副本使用 `local_battle_match_report_v1`，只从公开副本去掉逐步观察与重复模型身份，保留顶层身份、已记录合法 ID、操作、事件、批注、分支来源和排名。按引擎计分函数核对分数片、所有建筑面分与配人大建筑奖励之和，额外记录钱货、卖货和装船。文件逐份临时写入、同步、读回、原子替换。任一失败不会撤销已提交的终局。下次刷新重试。当前会话内用提交链和文件摘要判断是否可以复用，批注改变后重新生成。用户自填姓名和批注仍在文件中，分享前应检查。自动副本不用于恢复游戏。

## 实测

- `npm.cmd run build` 成功。`npm.cmd test -- --maxWorkers=2` 共 8 个文件 55 项通过，含并列排名下的保存成功与写入失败提示。离线 npm 缓存缺少 xmlchars，使用原新版工作树的本地依赖副本，两处 package-lock.json 的 SHA-256 相同。
- `python -B -m ruff format --check --no-cache`、`python -B -m ruff check --no-cache`、`python -B -m mypy --cache-dir=runs/match-report-mypy` 均针对 battle_match_report.py、battle_api.py、test_battle_session.py。3 份均通过。mypy 的 NUL 目录在本机不可用，改用独立的忽略目录。
- `python -B -m pytest -q -p no:cacheprovider --basetemp <独立测试目录> tests/integration/test_battle_session.py tests/integration/test_battle_board_targets.py tests/integration/test_battle_hacienda.py tests/integration/test_battle_storage_form.py tests/unit/test_replay.py tests/unit/test_visibility.py tests/integration/test_end_condition_replays.py --tb=short` 共 64 项通过。含两种人数模式、重复请求、第二份写入失败后补齐、不会再推理、批注更新、完整导出及冷恢复。两份长局测试样本从约 18.4 和 8.5 MB 的完整导出缩至约 659 和 377 kB。
- 在全新中文目录核对朋友版预验 ZIP 的 2,072 个条目与源码、前端，PATH 仅保留 Windows 系统目录。用包内 `portable/host/python.exe -I -B -X utf8` 和隔离推理进程，按 Report317 封存记录 `eval/DEV/0002/C10` 的全部动作，通过 H3_A1 模式校验人机适配。三个真人输入位由记录驱动，未招募真人，没有新棋力样本。核对 275 个语义动作、174 个 C10 决策及 436 条存档操作。四席总分 42、46、55、42，两个 42 分席按钱货分出先后。终局哈希 `2f9a55b16ffe9374550c7e628948ec140ac3b88030135038bb88199275ae88d5` 与原记录一致。重开存档指纹相同。C10 权重、动作顺序、排名、计分、隐藏字段及测试标签均核验。TXT 2,556 字节，JSON 409,536 字节。此样本首次完整核验并写出约 6.25 秒，原会话再次查看约 0.003 秒。时间随局长与设备变化。
- 仅对本机 Windows x64 做了验证。服务端与前端分别按上述检查，未在另一台实体电脑进行真人测试。交付包、推理权重、运行时、开发局面和验证存档均不提交 Git。没有启动第 1.5 阶段。
