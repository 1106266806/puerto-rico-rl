# F30R：角色加权父策略约束长程对照——第一执行窗口报告

执行状态 **ENGINEERING_CHECKPOINT**；证据标签 **NOT_ASSESSED**；promotion_status=NOT_AUTHORIZED。
U为全决策等权0.10父策略KL，W角色选择原始权重4、其他1，完整rollout均值归一化1。
两臂20%冻结池、lr0.000075，各从原F21 r0A及完整Adam初始化，正式524288样本。
平均权重相同不保证实际KL损失/梯度相同；W减弱其他决策相对约束，父模型不是正确答案。

## 时间、安全与数量

- 首次实施UTC / 北京时间：2026-10-08T17:09:57.661+00:00 / 2026-10-09T01:09:57.661+08:00
- 窗口开始：2026-10-08T17:09:57.661+00:00 / 2026-10-09T01:09:57.661+08:00；绝对截止：2026-10-09T05:00:00.000+00:00 / 2026-10-09T13:00:00.000+08:00
- 计算关闭：2026-10-08T19:51:13.748+00:00 / 2026-10-09T03:51:13.748+08:00；报告生成：2026-10-08T19:54:26.775+00:00 / 2026-10-09T03:54:26.775+08:00
- 总墙钟：9676.087382秒；暂停间隔0，本窗口独立。
- worker完整累计活动秒数未独立量测，null；可计量rollout/PPO/checkpoint秒数分别列出。
- 正式控制器、worker、验证进程及watchdog已核验退出，锁已释放；交付维护进程最后另行复核。

|集合|样本|update|分片|局数|
|---|---:|---:|---:|---:|
|PILOT|0|0|—|0训练对局|
|FORMAL|0|0|—|0训练对局|
|calibration|—|—|0/504|0|
|evaluation|—|—|0/4704|0|

## 六运行、课程与完整update曲线

|运行|样本|update|角色样本|池比例|rollout秒|PPO及诊断秒|保存秒|
|---|---:|---:|---:|---:|---:|---:|---:|
|s0U|0|0|0|None|0|0|0|
|s0W|0|0|0|None|0|0|0|
|s1U|0|0|0|None|0|0|0|
|s1W|0|0|0|None|0|0|0|
|s2U|0|0|0|None|0|0|0|
|s2W|0|0|0|None|0|0|0|

[
  {
    "kind": "PILOT",
    "run": "s0U",
    "samples": 0,
    "updates": 0,
    "role_samples": 0,
    "buckets": {},
    "telemetry": [],
    "worker_active_seconds": null,
    "rollout_seconds": 0,
    "ppo_seconds": 0,
    "checkpoint_seconds": 0
  },
  {
    "kind": "PILOT",
    "run": "s0W",
    "samples": 0,
    "updates": 0,
    "role_samples": 0,
    "buckets": {},
    "telemetry": [],
    "worker_active_seconds": null,
    "rollout_seconds": 0,
    "ppo_seconds": 0,
    "checkpoint_seconds": 0
  },
  {
    "kind": "PILOT",
    "run": "s1U",
    "samples": 0,
    "updates": 0,
    "role_samples": 0,
    "buckets": {},
    "telemetry": [],
    "worker_active_seconds": null,
    "rollout_seconds": 0,
    "ppo_seconds": 0,
    "checkpoint_seconds": 0
  },
  {
    "kind": "PILOT",
    "run": "s1W",
    "samples": 0,
    "updates": 0,
    "role_samples": 0,
    "buckets": {},
    "telemetry": [],
    "worker_active_seconds": null,
    "rollout_seconds": 0,
    "ppo_seconds": 0,
    "checkpoint_seconds": 0
  },
  {
    "kind": "PILOT",
    "run": "s2U",
    "samples": 0,
    "updates": 0,
    "role_samples": 0,
    "buckets": {},
    "telemetry": [],
    "worker_active_seconds": null,
    "rollout_seconds": 0,
    "ppo_seconds": 0,
    "checkpoint_seconds": 0
  },
  {
    "kind": "PILOT",
    "run": "s2W",
    "samples": 0,
    "updates": 0,
    "role_samples": 0,
    "buckets": {},
    "telemetry": [],
    "worker_active_seconds": null,
    "rollout_seconds": 0,
    "ppo_seconds": 0,
    "checkpoint_seconds": 0
  },
  {
    "kind": "FORMAL",
    "run": "s0U",
    "samples": 0,
    "updates": 0,
    "role_samples": 0,
    "buckets": {},
    "telemetry": [],
    "worker_active_seconds": null,
    "rollout_seconds": 0,
    "ppo_seconds": 0,
    "checkpoint_seconds": 0
  },
  {
    "kind": "FORMAL",
    "run": "s0W",
    "samples": 0,
    "updates": 0,
    "role_samples": 0,
    "buckets": {},
    "telemetry": [],
    "worker_active_seconds": null,
    "rollout_seconds": 0,
    "ppo_seconds": 0,
    "checkpoint_seconds": 0
  },
  {
    "kind": "FORMAL",
    "run": "s1U",
    "samples": 0,
    "updates": 0,
    "role_samples": 0,
    "buckets": {},
    "telemetry": [],
    "worker_active_seconds": null,
    "rollout_seconds": 0,
    "ppo_seconds": 0,
    "checkpoint_seconds": 0
  },
  {
    "kind": "FORMAL",
    "run": "s1W",
    "samples": 0,
    "updates": 0,
    "role_samples": 0,
    "buckets": {},
    "telemetry": [],
    "worker_active_seconds": null,
    "rollout_seconds": 0,
    "ppo_seconds": 0,
    "checkpoint_seconds": 0
  },
  {
    "kind": "FORMAL",
    "run": "s2U",
    "samples": 0,
    "updates": 0,
    "role_samples": 0,
    "buckets": {},
    "telemetry": [],
    "worker_active_seconds": null,
    "rollout_seconds": 0,
    "ppo_seconds": 0,
    "checkpoint_seconds": 0
  },
  {
    "kind": "FORMAL",
    "run": "s2W",
    "samples": 0,
    "updates": 0,
    "role_samples": 0,
    "buckets": {},
    "telemetry": [],
    "worker_active_seconds": null,
    "rollout_seconds": 0,
    "ppo_seconds": 0,
    "checkpoint_seconds": 0
  }
]

## 工程验收与保留的尝试

### G1：未完成
### G5：未完成

生产数量不含独立仪器训练和重放；全量套件也包含历史实验仪器回归。
定向第二轮完成64局仪器重放，完整G1中止，不能声称其全部仪器已执行；G5未运行。仪器数量与生产量分开。
早期Ruff导入/长行、mypy本轮类型问题及所有失败/未完成尝试完整保留，未记生产update。

### 开发命令凭证

### 本窗口完整G1：FAILED，未准入
673 passed / 1 failed，pytest 4284.43秒（1:11:24）；未重跑、未拼接。
失败用例：test_validation_attempts_keep_failed_source_and_reexecute_full_command。
独立路径探测：父目录存在，266字符普通路径open报FileNotFoundError；扩展路径同名写入和读回成功。
确认当前Windows普通长路径失败；未修改系统配置或执行源码，修复和完整G1留待明确后续执行。
其余七条完整G1命令本次未运行，早期单独静态PASS不能替代完整G1；G5未运行。
正式源码/输入/种子/预算/READY尚未冻结，工程快照提交不构成生产准入。
{
  "attempt_id": "D0053D7DABCA652A301CDE52823414772767165033F4DA1DA731B8C796D1C37B",
  "command": [
    "C:\\Python\\Python314\\python.exe",
    "-m",
    "pytest",
    "--maxfail=1",
    "-p",
    "tests.training.f25_legacy_compat",
    "-p",
    "tests.training.f27_legacy_web_compat",
    "-q",
    "--basetemp",
    "runs/f27_f30r_g1_pytest_tmp",
    "-o",
    "cache_dir=runs/f30r_g1_pytest_cache"
  ],
  "ended_at": 1791487314.936446,
  "execution_command": [
    "C:\\Python\\Python314\\python.exe",
    "-m",
    "pytest",
    "--maxfail=1",
    "-p",
    "tests.training.f25_legacy_compat",
    "-p",
    "tests.training.f27_legacy_web_compat",
    "-q",
    "--basetemp",
    "runs/f27_f30r_g1_pytest_tmp_w0001_ce23b3d17f6d4ceca5d0aa0dbac39df3",
    "-o",
    "cache_dir=runs/f30r_g1_pytest_cache"
  ],
  "exit_code": 1,
  "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\ppo_baseline\\stage_f30r_role_weighted_parent_anchor\\logs\\g1_00_w0001_09232e59.log",
  "log_sha256": "9F7B48D61F2FC8880EE767DA2B9D014A4394257C68EBC0C8C6914DD6145C1342",
  "output_tail": "..................................................................... [ 54%]\n........................................................................ [ 64%]\n........................................................................ [ 73%]\n........................................................................ [ 82%]\n.........................F\n================================== FAILURES ===================================\n___ test_validation_attempts_keep_failed_source_and_reexecute_full_command ____\n\ntmp_path = WindowsPath('D:/spark/编程练习/波多黎各/runs/f27_f30r_g1_pytest_tmp_w0001_ce23b3d17f6d4ceca5d0aa0dbac39df3/test_validation_attempts_keep_3')\nmonkeypatch = <_pytest.monkeypatch.MonkeyPatch object at 0x00000164373474D0>\n\n    def test_validation_attempts_keep_failed_source_and_reexecute_full_command(\n        tmp_path: Path, monkeypatch: pytest.MonkeyPatch\n    ) -> None:\n        root = instrument_root(tmp_path / \"attempts\")\n        source_file = tmp_path / \"fixture_source.txt\"\n        trace = tmp_path / \"trace.txt\"\n        allow = tmp_path / \"allow\"\n        source_file.write_text(\"old\", encoding=\"utf-8\")\n        commands = [\n            [\n                sys.executable,\n                \"-c\",\n                \"from pathlib import Path; import sys; \"\n                \"p=Path(sys.argv[1]); p.write_text((p.read_text() if p.exists() else '')+'run\\\\n')\",\n                str(trace),\n            ],\n            [\n                sys.executable,\n                \"-c\",\n                \"from pathlib import Path; import sys; \"\n                \"sys.exit(0 if Path(sys.argv[1]).exists() else 7)\",\n                str(allow),\n            ],\n        ]\n        monkeypatch.setattr(runner, \"validation_commands\", lambda _stage: commands)\n        monkeypatch.setattr(\n            runner, \"source_identity\", lambda: {\"fixture_sha\": file_sha256(source_file)}\n        )\n        with pytest.raises(ProtocolViolation, match=\"validation failed\"):\n>           runner.run_validation(root, \"G1\")\n\ntests\\training\\test_stage_f30r_training.py:692: \n_ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _\nscripts\\train_stage_f30r.py:1529: in run_validation\n    write_once(\nscripts\\train_stage_f30r.py:113: in write_once\n    safety.publish_once(path, value)\nscripts\\training_runtime_safety.py:28: in publish_once\n    with temporary.open(\"xb\") as stream:\n         ^^^^^^^^^^^^^^^^^^^^\n_ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _\n\nself = WindowsPath('D:/spark/编程练习/波多黎各/runs/f27_f30r_g1_pytest_tmp_w0001_ce23b3d17f6d4ceca5d0aa0dbac39df3/test_validation_att.../EEBE7B596075BE61E38C9EF669A2528BAEFD9E4DEA5E1B809407ACA294BAD124/.identity.json.7344fa48b6e142e59bb168515616bc7e.tmp')\nmode = 'xb', buffering = -1, encoding = None, errors = None, newline = None\n\n    def open(self, mode='r', buffering=-1, encoding=None,\n             errors=None, newline=None):\n        \"\"\"\n        Open the file pointed to by this path and return a file object, as\n        the built-in open() function does.\n        \"\"\"\n        if \"b\" not in mode:\n            encoding = io.text_encoding(encoding)\n>       return io.open(self, mode, buffering, encoding, errors, newline)\n               ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^\nE       FileNotFoundError: [Errno 2] No such file or directory: 'D:\\\\spark\\\\编程练习\\\\波多黎各\\\\runs\\\\f27_f30r_g1_pytest_tmp_w0001_ce23b3d17f6d4ceca5d0aa0dbac39df3\\\\test_validation_attempts_keep_3\\\\attempts\\\\validation_attempts\\\\g1\\\\EEBE7B596075BE61E38C9EF669A2528BAEFD9E4DEA5E1B809407ACA294BAD124\\\\.identity.json.7344fa48b6e142e59bb168515616bc7e.tmp'\n\nC:\\Python\\Python314\\Lib\\pathlib\\__init__.py:771: FileNotFoundError\n=========================== short test summary info ===========================\nFAILED tests/training/test_stage_f30r_training.py::test_validation_attempts_keep_failed_source_and_reexecute_full_command\n!!!!!!!!!!!!!!!!!!!!!!!!!! stopping after 1 failures !!!!!!!!!!!!!!!!!!!!!!!!!!\n1 failed, 673 passed in 4284.43s (1:11:24)\n",
  "seconds": 4285.991069316864,
  "started_at": 1791483028.9453773,
  "window_id": "0001"
}
{
  "directory_exists": true,
  "directory_length": 214,
  "file_path_length": 266,
  "ordinary": {
    "type": "FileNotFoundError",
    "errno": 2,
    "winerror": null
  },
  "extended": {
    "status": "SUCCESS",
    "readback": "extended probe"
  }
}

## 预算、时间表、当前屏障与缺失

null
null
屏障：[]
缺失：null
非正常状态不能自动恢复；工程检查点可在用户明确新截止及恢复指令后按协议重新准入。

统计未评估，正式数据或G5不足；不读取部分效果。

全部固定门槛均NOT_ASSESSED：
1.W-U在22非POOL桌排名改善≥0.10且95%下界>0；
2.至少两个训练重复改善>0、全部≥−0.10；
3.W-PARENT六POOL改善≥0.10且下界>0；
4.W-U六POOL下界≥−0.10；
5.M1/M2/M3/M4/M13/X01逐桌排名下界≥−0.10、第一组比例下界≥−0.03；
6.W-PARENT全部28桌点估计≥−0.10、宏平均下界≥0；
7.训练、课程、恢复、完整评测及G5通过。当前尚未获得这些证据。

## F30R安全接入、保留失败与工程范围

原F30 NEEDS_HANDOFF和76pilot保留，F30R新96pilot；不迁移或混入旧结果。
02:00固定工程功能范围，之后只完成已有范围的验收。完整G1开始前最终源码固定，运行中不改源。
target_a1:4PASS/1FAIL，唯一差异为collector执行标签f30→f30r；模型/Adam/环境/RNG等其余字段相同。
仅明示并核验该标签后target_a2 68PASS，含U/W新旧两update、跨窗口恢复和64局仪器。
boundary_a1 11PASS；最后观察测试仍监听旧register函数，5PASS/1FAIL，但磁盘39280已认证登记和回收。
改为检查实际发布入口后observer_a1 1PASS，未跳过/降低原行为断言；失败日志全部保留。
首次orchestrator在启动G1前遇短Git祖先退出的重复认证，维护辅助改为保留第一次已认证的身份。
第二轮启动完整G1。原helper失败不计生产update；日志在忽略维护目录及窗口orchestrator_failure证据。
本轮共享组件用整数创建ticks及同一句柄认证回收；暂停/保存不依赖临时Git探测。
完整工程套件包括既有训练仪器，生产数量单列，不能将其算正式训练。
{
  "at": 1791482137.7196264,
  "error": "process ownership cannot be authenticated",
  "error_type": "NeedsHandoff",
  "traceback": "Traceback (most recent call last):\n  File \"D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f30r\\orchestrate.py\", line 92, in <module>\n    assert git(\"remote\", \"get-url\", \"origin\").decode().strip() == \"https://github.com/1106266806/puerto-rico-rl.git\"\n           ~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^\n  File \"D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f30r\\orchestrate.py\", line 53, in git\n    r.register_process(root, pid, \"engineering_git_descendant\", owner_pid=owner.pid)\n    ~~~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^\n  File \"D:\\spark\\编程练习\\波多黎各\\scripts\\train_stage_f30r.py\", line 1723, in register_process\n    raise NeedsHandoff(\"process ownership cannot be authenticated\")\nscripts.stage_f21.NeedsHandoff: process ownership cannot be authenticated\n"
}
{
  "at": 1791487315.4103084,
  "error": "complete G1 failed; preserve evidence, do not automatically retry",
  "error_type": "AssertionError",
  "traceback": "Traceback (most recent call last):\n  File \"D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f30r\\orchestrate.py\", line 98, in <module>\n    assert child.returncode == 0, \"complete G1 failed; preserve evidence, do not automatically retry\"\n           ^^^^^^^^^^^^^^^^^^^^^\nAssertionError: complete G1 failed; preserve evidence, do not automatically retry\n"
}

24seed探索性，父模型重复引用不增加训练重复；机制复用2seed，不证明角色改变致败。

## 哈希、Git与交付

{
  "manifest.json": "16323F4D28A132F1577995ED90210BD4C71561F1B4926A54B480025D35F020A6"
}
父SHA：580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349
源提交：None
分支codex/stage-f30r-runtime-safe-anchor，origin1106266806/puerto-rico-rl。
仅本轮文件提交，33历史未跟踪保留；main/Tag/D0/H1未改，不消费真人，不自动下一轮。
报告独立提交/有限push之后delivery_receipt绑定实际文件SHA/Gitblob/完整commit/远程及最终进程核验。
源码远程状态：null
模型及运行数据本地忽略，不宣称Git异地备份。未知耗时null。
