# P3 公开历史课前配对试跑

登记号 `P3_MIDTERM_PUBLIC_HISTORY_01`，执行窗口
`P3_MIDTERM_20261124_20261126`。来源为 Report263 课前安排和 Prompt183。
计算截止为 2026-11-26 19:20（北京），材料写入至 19:45，20:00 前完成外部复核。

## 对照

- 三个固定原父模型 P0/P1/P2 各配 A/B 两臂。A 投影输入始终为零，B 接收最近两个完整轮次的已提交公开事件。初始权重、网络布局、PPO、四环境及对手日程按父路径配对。教师预算为零。
- 每臂每父 16 次更新，每次 512 barrier、2,048 learner 微步、32 次 Adam step。共 96 个逻辑更新、196,608 learner 微步，只评估六条路径的第 16 次更新终点。物理更新尝试上限 102。
- DEV 为 D1/D3/D7 各八个独立场景，每场景四座位，六个终点和三个冻结原父共 864 局，物理起局上限 880。选角按策略采样，其余选合法最大 logit。没有 TEST 入口。
- 三桌等权、三父等权。同场景四座位、各条件与三父同步重采样，10,000 次配对 bootstrap，方向为 B 相对 A／原父。结果用于该三条固定路径的探索性描述，不触发正式晋级。完整配对缺失时只报告进度。
- Q、TRAIN 和 DEV 的场景、策略随机流与产物分域，区别于 Prompt183 正式任务。Q 最多 24 次更新尝试和 16 次起局。资格故障数据及权重不进入训练。

## 本地执行

从 `codex/midterm-public-history` 的已提交干净工作树打开
`scripts/p3_midterm_public_history.py`。命令依次为 `preflight`、`freeze`、
`qualify --manifest-sha <sha> --admission <receipt>`、`verify-qualification-exit` 和
`run --manifest-sha <sha> --admission <receipt>`。单独的 `status` 只读核对已提交凭证。

首次冻结逐文件核验已登记父模型、对手和适配器的 D/F 独立副本，复制到本任务专属位置。
程序从已核 SHA 的独立冻结源码副本执行，并使用现有 Windows Job 和固定窗口。
执行实现第二版位于原任务目录的 `execution-rev02`。第一版在启动资格进程后拒绝了
Windows venv 的间接子进程，原冻结和错误收据保留。第二版核对原生 Job 和协调进程
的 PID、创建时刻以及实际 Windows 父子链，科学输入和绝对截止沿用登记值。
训练时每次只起一个 GPU learner、两个单线程 CPU worker。评测与训练互斥。
每个有效事务需要主备各自写入、独立文件和 SHA 一致。故障资格从 F 盘快照及其独立权重副本
恢复，核对同一批采样的轨迹和下一组观测、游戏状态、参数、Adam 和随机流。
