# F30R：角色加权父策略约束长程对照——第二执行窗口报告

执行状态 **ENGINEERING_CHECKPOINT**；证据标签 **NOT_ASSESSED**；promotion_status=NOT_AUTHORIZED。
U为全决策等权0.10父策略KL，W角色选择原始权重4、其他1，完整rollout均值归一化1。
两臂20%冻结池、lr0.000075，各从原F21 r0A及完整Adam初始化，正式524288样本。
平均权重相同不保证实际KL损失/梯度相同；W减弱其他决策相对约束，父模型不是正确答案。

## 时间、安全与数量

- 首次实施UTC / 北京时间：2026-10-08T17:09:57.661+00:00 / 2026-10-09T01:09:57.661+08:00
- 窗口开始：2026-10-09T14:18:48.606+00:00 / 2026-10-09T22:18:48.606+08:00；绝对截止：2026-10-10T10:00:00.000+00:00 / 2026-10-10T18:00:00.000+08:00
- 计算关闭：2026-10-09T16:37:06.054+00:00 / 2026-10-10T00:37:06.054+08:00；报告生成：2026-10-09T16:39:23.150+00:00 / 2026-10-10T00:39:23.150+08:00
- 总墙钟：84428.393804秒；两窗口合计（含暂停）实际时间。
- 本窗口墙钟8297.448153秒；暂停间隔66454.858268秒；两窗口排除暂停墙钟17973.535535秒。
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

### G1：FAILED
本窗口完整pytest：675 passed / 1 failed，5845.81秒（1:37:25）。
失败：test_g5_pause_at_command_boundary_reuses_verified_command_in_new_window。
ensure_window拒绝接续：previous process still alive；完整G1未通过，其余七命令本次未运行。
独立定向/静态PASS不替代完整G1；实验最终G5与全部生产均未开始；按协议保全关闭，不修改源码重试。
执行源码与G1前engineering_scope一致；第一窗口长路径失败已被本轮用例通过，但又遇新恢复边界失败。
{
  "actual_pytest": "675 passed / 1 failed",
  "attempt": {
    "attempt_id": "DB9451E9C87135145FE972DDD98DE508A6EB325E3504E5D6EE80B62ED21355AC",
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
    "ended_at": 1791562711.0398896,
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
      "runs/f27_f30r_g1_pytest_tmp_w0002_8c5eb5f099654af1ace1ff8c9e4f4253",
      "-o",
      "cache_dir=runs/f30r_g1_pytest_cache"
    ],
    "exit_code": 1,
    "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\ppo_baseline\\stage_f30r_role_weighted_parent_anchor\\logs\\g1_00_w0002_d6895f33.log",
    "log_sha256": "01C5551C2B80A7BAAD6601943A93678E2A2A62DCE8A1B5A4B90C3D139D795A59",
    "output_tail": "th, monkeypatch: pytest.MonkeyPatch\n    ) -> None:\n        root = instrument_root(tmp_path / \"g5_pause\")\n        commands = [\n            [\n                sys.executable,\n                \"-c\",\n                \"from pathlib import Path; import sys; \"\n                \"from scripts import train_stage_f30r as r; r.request_pause(Path(sys.argv[1]))\",\n                str(root),\n            ],\n            [sys.executable, \"-c\", \"print('second complete command')\"],\n        ]\n        monkeypatch.setattr(runner, \"validation_commands\", lambda _stage: commands)\n        with pytest.raises(runner.WindowPause):\n            runner.run_validation(root, \"G5\")\n        assert not (root / \"validation_g5.json\").exists()\n        progress = runner.read_json(root / \"validation_g5_progress.json\")\n        log = Path(progress[\"results\"][0][\"log_path\"])\n        before = log.stat().st_mtime_ns\n        close_window(root)\n>       runner.ensure_window(root, time.time() + 3600, True)\n\ntests\\training\\test_stage_f30r_training.py:775: \n_ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _\n\nroot = WindowsPath('D:/spark/编程练习/波多黎各/runs/f27_f30r_g1_pytest_tmp_w0002_8c5eb5f099654af1ace1ff8c9e4f4253/test_g5_pause_at_command_bound3/g5_pause')\nstop_at = 1791566309.0662336, resume = True\n\n    def ensure_window(root: Path, stop_at: float | None, resume: bool) -> None:\n        if not (root / \"manifest.json\").exists():\n            write_once(root / \"manifest.json\", {**experiment_spec(), \"started_at\": time.time()})\n        validate_manifest(root)\n        paths = sorted((root / \"windows\").glob(\"*/window.json\"))\n        if not paths:\n            stop = FIRST_STOP_AT if stop_at is None else stop_at\n            if stop != FIRST_STOP_AT or resume:\n                raise ProtocolViolation(\"first window must match authorized 2026-10-09 13:00 stop\")\n            write_once(\n                root / \"windows/0001/window.json\",\n                {\n                    **execution_window(time.time(), stop),\n                    \"window_id\": \"0001\",\n                    \"manifest_hash\": file_sha256(root / \"manifest.json\"),\n                    \"previous_closure_sha256\": None,\n                    \"authorization\": \"user F30 implementation: 2026-10-09 13:00 Asia/Shanghai\",\n                },\n            )\n            paths = [root / \"windows/0001/window.json\"]\n        latest = read_json(paths[-1])\n        closed = paths[-1].parent / \"closure.json\"\n        state_path = root / \"execution_status.json\"\n        state = read_json(state_path) if state_path.exists() else {}\n        if state.get(\"status\") in {\"INVALID\", \"NEEDS_HANDOFF\", \"INCOMPLETE\", \"BUDGET_INSUFFICIENT\"}:\n            raise NeedsHandoff(\"terminal or unknown interruption cannot resume\")\n        if closed.exists():\n            if (\n                not resume\n                or stop_at is None\n                or state.get(\"status\") not in {\"PAUSED\", \"ENGINEERING_CHECKPOINT\"}\n            ):\n                raise NeedsHandoff(\"closed window needs explicit resume and new stop time\")\n            receipt = read_json(closed)\n            if (\n                not receipt.get(\"safe_to_sleep\")\n                or receipt.get(\"survivors\")\n                or (root / \"controller.lock\").exists()\n            ):\n                raise NeedsHandoff(\"previous window was not safely closed\")\n            for entry in registered(root, latest[\"window_id\"]):\n                if process_running(entry[\"pid\"], entry[\"created_at\"]):\n>                   raise NeedsHandoff(\"previous process still alive\")\nE                   scripts.stage_f21.NeedsHandoff: previous process still alive\n\nscripts\\train_stage_f30r.py:2138: NeedsHandoff\n=========================== short test summary info ===========================\nFAILED tests/training/test_stage_f30r_training.py::test_g5_pause_at_command_boundary_reuses_verified_command_in_new_window\n!!!!!!!!!!!!!!!!!!!!!!!!!! stopping after 1 failures !!!!!!!!!!!!!!!!!!!!!!!!!!\n1 failed, 675 passed in 5845.81s (1:37:25)\n",
    "seconds": 5848.072966575623,
    "started_at": 1791556862.9669237,
    "window_id": "0002"
  },
  "controller_worker_validation_watchdogs_exited": true,
  "lock_released": true,
  "normal_error_exit_verified": true,
  "registered_count": 614,
  "source_matches_engineering_scope": true,
  "status": "FAILED"
}
### G5：未完成

生产数量不含独立仪器训练和重放；全量套件也包含历史实验仪器回归。
64局仪器及真实两update恢复包含在工程套件中，以完整命令实际结果为准，生产量单列。
早期Ruff导入/长行、mypy本轮类型问题及所有失败/未完成尝试完整保留，未记生产update。

### 开发命令凭证
{"command": ["python", "-m", "pytest", "tests/training/test_training_window_safety.py", "tests/training/test_training_runtime_safety.py", "tests/training/test_stage_f30r_runtime.py::test_real_controller_pause_without_git_and_supervisor_closure", "tests/training/test_stage_f30r_training.py::test_real_normal_controller_handoff_preserves_open_window", "tests/training/test_stage_f30r_training.py::test_validation_attempts_keep_failed_source_and_reexecute_full_command", "-q", "--basetemp", "runs/f30r_w2_boundary_once", "-o", "cache_dir=runs/f30r_w2_boundary_cache"], "ended_at": 1791556123.4277442, "exit_code": 0, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f30r\\f30r_w2_boundary_155819ca.log", "log_sha256": "CF5CE013B22C8458E96CB55B2F2E45881C4363D5500BE7AC54B648DD3BB5B6DE", "owner_created_ticks": 134360296944426418, "owner_pid": 63840, "started_at": 1791556095.971009, "survivors": [], "timed_out": false}
{"command": ["python", "runs/engineering_validation/stage_f30r/window2_guardian_probe.py"], "ended_at": 1791556184.3957715, "exit_code": 0, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f30r\\f30r_w2_guardian_probe_69a43290.log", "log_sha256": "43B47E54610BA07F8DD6D754C8869437422C235E063E5D9259C24D593BCE0F4A", "owner_created_ticks": 134360297764678110, "owner_pid": 37800, "started_at": 1791556177.9417136, "survivors": [], "timed_out": false}
{"command": ["python", "runs/engineering_validation/stage_f30r/window2_static.py"], "ended_at": 1791556282.88341, "exit_code": 0, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f30r\\f30r_w2_static_0523512e.log", "log_sha256": "75660927F7A59ABE6AAE244B81D5C52E7325B5739C37C6EE1D7ADC7EF4EE55E8", "owner_created_ticks": 134360298803181944, "owner_pid": 14544, "started_at": 1791556281.7784126, "survivors": [], "timed_out": false}
{"command": ["python", "runs/engineering_validation/stage_f30r/window2_terminal.py", "verify"], "ended_at": 1791563917.799182, "exit_code": 0, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f30r\\f30r_w2_terminal_verify_f3b3c5c7.log", "log_sha256": "D51FFAD83A4BC62F7CA3886E1FE2302276D91F9CC064D2333F3A1F945D44CA19", "owner_created_ticks": 134360375147572860, "owner_pid": 70436, "started_at": 1791563916.0232563, "survivors": [], "timed_out": false}

### 保留的完整G1失败与本窗口尝试
{
  "attempt_id": "DB9451E9C87135145FE972DDD98DE508A6EB325E3504E5D6EE80B62ED21355AC",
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
  "ended_at": 1791562711.0398896,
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
    "runs/f27_f30r_g1_pytest_tmp_w0002_8c5eb5f099654af1ace1ff8c9e4f4253",
    "-o",
    "cache_dir=runs/f30r_g1_pytest_cache"
  ],
  "exit_code": 1,
  "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\ppo_baseline\\stage_f30r_role_weighted_parent_anchor\\logs\\g1_00_w0002_d6895f33.log",
  "log_sha256": "01C5551C2B80A7BAAD6601943A93678E2A2A62DCE8A1B5A4B90C3D139D795A59",
  "output_tail": "th, monkeypatch: pytest.MonkeyPatch\n    ) -> None:\n        root = instrument_root(tmp_path / \"g5_pause\")\n        commands = [\n            [\n                sys.executable,\n                \"-c\",\n                \"from pathlib import Path; import sys; \"\n                \"from scripts import train_stage_f30r as r; r.request_pause(Path(sys.argv[1]))\",\n                str(root),\n            ],\n            [sys.executable, \"-c\", \"print('second complete command')\"],\n        ]\n        monkeypatch.setattr(runner, \"validation_commands\", lambda _stage: commands)\n        with pytest.raises(runner.WindowPause):\n            runner.run_validation(root, \"G5\")\n        assert not (root / \"validation_g5.json\").exists()\n        progress = runner.read_json(root / \"validation_g5_progress.json\")\n        log = Path(progress[\"results\"][0][\"log_path\"])\n        before = log.stat().st_mtime_ns\n        close_window(root)\n>       runner.ensure_window(root, time.time() + 3600, True)\n\ntests\\training\\test_stage_f30r_training.py:775: \n_ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _\n\nroot = WindowsPath('D:/spark/编程练习/波多黎各/runs/f27_f30r_g1_pytest_tmp_w0002_8c5eb5f099654af1ace1ff8c9e4f4253/test_g5_pause_at_command_bound3/g5_pause')\nstop_at = 1791566309.0662336, resume = True\n\n    def ensure_window(root: Path, stop_at: float | None, resume: bool) -> None:\n        if not (root / \"manifest.json\").exists():\n            write_once(root / \"manifest.json\", {**experiment_spec(), \"started_at\": time.time()})\n        validate_manifest(root)\n        paths = sorted((root / \"windows\").glob(\"*/window.json\"))\n        if not paths:\n            stop = FIRST_STOP_AT if stop_at is None else stop_at\n            if stop != FIRST_STOP_AT or resume:\n                raise ProtocolViolation(\"first window must match authorized 2026-10-09 13:00 stop\")\n            write_once(\n                root / \"windows/0001/window.json\",\n                {\n                    **execution_window(time.time(), stop),\n                    \"window_id\": \"0001\",\n                    \"manifest_hash\": file_sha256(root / \"manifest.json\"),\n                    \"previous_closure_sha256\": None,\n                    \"authorization\": \"user F30 implementation: 2026-10-09 13:00 Asia/Shanghai\",\n                },\n            )\n            paths = [root / \"windows/0001/window.json\"]\n        latest = read_json(paths[-1])\n        closed = paths[-1].parent / \"closure.json\"\n        state_path = root / \"execution_status.json\"\n        state = read_json(state_path) if state_path.exists() else {}\n        if state.get(\"status\") in {\"INVALID\", \"NEEDS_HANDOFF\", \"INCOMPLETE\", \"BUDGET_INSUFFICIENT\"}:\n            raise NeedsHandoff(\"terminal or unknown interruption cannot resume\")\n        if closed.exists():\n            if (\n                not resume\n                or stop_at is None\n                or state.get(\"status\") not in {\"PAUSED\", \"ENGINEERING_CHECKPOINT\"}\n            ):\n                raise NeedsHandoff(\"closed window needs explicit resume and new stop time\")\n            receipt = read_json(closed)\n            if (\n                not receipt.get(\"safe_to_sleep\")\n                or receipt.get(\"survivors\")\n                or (root / \"controller.lock\").exists()\n            ):\n                raise NeedsHandoff(\"previous window was not safely closed\")\n            for entry in registered(root, latest[\"window_id\"]):\n                if process_running(entry[\"pid\"], entry[\"created_at\"]):\n>                   raise NeedsHandoff(\"previous process still alive\")\nE                   scripts.stage_f21.NeedsHandoff: previous process still alive\n\nscripts\\train_stage_f30r.py:2138: NeedsHandoff\n=========================== short test summary info ===========================\nFAILED tests/training/test_stage_f30r_training.py::test_g5_pause_at_command_boundary_reuses_verified_command_in_new_window\n!!!!!!!!!!!!!!!!!!!!!!!!!! stopping after 1 failures !!!!!!!!!!!!!!!!!!!!!!!!!!\n1 failed, 675 passed in 5845.81s (1:37:25)\n",
  "seconds": 5848.072966575623,
  "started_at": 1791556862.9669237,
  "window_id": "0002"
}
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
第一窗口673通过1失败的长路径证据保留；Report76已记录修复和30项定向PASS。
本窗口完整G1结果以本轮凭证及日志为准，不与旧部分通过合并。

## 预算、时间表、当前屏障与缺失

null
{
  "authorization": "explicit --resume-paused --stop-at invocation",
  "compute_finish_at": 1791625500.0,
  "dispatch_stop_at": 1791624600.0,
  "manifest_hash": "16323F4D28A132F1577995ED90210BD4C71561F1B4926A54B480025D35F020A6",
  "previous_closure_sha256": "0F9C431C211F3EDD66C5F105618076A9B627050D4F33D411038680B760DF14E5",
  "started_at": 1791555528.6067054,
  "stop_at": 1791626400.0,
  "watchdog_reap_at": 1791626340.0,
  "window_id": "0002"
}
null
屏障：[]
缺失：null
非正常状态不能自动恢复；工程检查点可在用户明确新截止及恢复指令后按协议重新准入。
下一缺口是G5命令边界暂停恢复的工程验收，不是生产训练缺口；完整G1需整条重新通过。
本轮错误未记录命中存活检查的具体PID及可执行文件，不能事后断言是哪一种进程。
静态检查发现register_descendants遍历owner整棵物理进程树；需后续验证验证命令子树与测试宿主后代的登记边界，且不得删登记或放宽安全守卫。
{
  "fixture_closure": {
    "ended_at": 1791562709.0626147,
    "lock_released": true,
    "safe_to_sleep": true,
    "survivors": [],
    "window_hash": "2347D62E10CB63CEA03493551662A4B3467B1A1BFB2EA53A19E2C4877EEC2D68",
    "window_id": "0001",
    "window_result_sha256": "AA1ABAE87CD1678F6B7FCCE9A79C8EB6A259CF744783C3B5FFED8B5692EEFD8A"
  },
  "fixture_root": "D:\\spark\\编程练习\\波多黎各\\runs\\f27_f30r_g1_pytest_tmp_w0002_8c5eb5f099654af1ace1ff8c9e4f4253\\test_g5_pause_at_command_bound3\\g5_pause",
  "interpretation": "ensure_window rejected a live registered process at resume; concrete matching PID/executable was not recorded by the exception",
  "next_diagnostic": "check owner-wide descendant registration and independently exited G5 controller handoff without weakening the guard",
  "records": [
    {
      "created_at": 1791562707.0261269,
      "created_ticks": 134360363070261278,
      "owner_created_ticks": 134360304629677787,
      "owner_pid": 15020,
      "pid": 13952,
      "purpose": "validation/G5/0",
      "window_id": "0001"
    },
    {
      "created_at": 1791562707.0334969,
      "created_ticks": 134360363070334971,
      "owner_created_ticks": 134360304629677787,
      "owner_pid": 15020,
      "pid": 43980,
      "purpose": "descendant",
      "window_id": "0001"
    },
    {
      "created_at": 1791556862.9783802,
      "created_ticks": 134360304629783805,
      "owner_created_ticks": 134360304629677787,
      "owner_pid": 15020,
      "pid": 57736,
      "purpose": "descendant",
      "window_id": "0001"
    }
  ]
}

统计未评估，正式数据或G5不足；不读取部分效果。

全部固定门槛均NOT_ASSESSED：
1.W-U在22非POOL桌排名改善≥0.10且95%下界>0；
2.至少两个训练重复改善>0、全部≥−0.10；
3.W-PARENT六POOL改善≥0.10且下界>0；
4.W-U六POOL下界≥−0.10；
5.M1/M2/M3/M4/M13/X01逐桌排名下界≥−0.10、第一组比例下界≥−0.03；
6.W-PARENT全部28桌点估计≥−0.10、宏平均下界≥0；
7.训练、课程、恢复、完整评测及G5通过。当前尚未获得这些证据。

## 第二窗口接续与安全

窗口0001工程失败与旧F30的76pilot保留，不迁移；F30R从父重新96pilot。
维护监督绑定窗口0002及其不可变哈希/截止，已有提交不要求固定十个暂存文件或空提交。
长路径回归、真实Git提交路径、窗口绑定与重复启动保护纳入完整G1。
完整G1期间不修改源码；全量工程套件内独立训练仪器不计入生产样本。
{
  "at": 1791562711.651665,
  "error": "complete G1 failed; preserve evidence, do not automatically retry",
  "error_type": "AssertionError",
  "traceback": "Traceback (most recent call last):\n  File \"D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f30r\\window2_orchestrate.py\", line 100, in <module>\n    assert child.returncode == 0, \"complete G1 failed; preserve evidence, do not automatically retry\"\n           ^^^^^^^^^^^^^^^^^^^^^\nAssertionError: complete G1 failed; preserve evidence, do not automatically retry\n"
}

24seed探索性，父模型重复引用不增加训练重复；机制复用2seed，不证明角色改变致败。

## 哈希、Git与交付

{
  "manifest.json": "16323F4D28A132F1577995ED90210BD4C71561F1B4926A54B480025D35F020A6"
}
父SHA：580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349
源提交：None
工程检查点提交（非生产准入）：b48547b354f06cc5af33596dae7bf80fa9a3033c
分支codex/stage-f30r-runtime-safe-anchor，origin1106266806/puerto-rico-rl。
仅本轮文件提交，33历史未跟踪保留；main/Tag/D0/H1未改，不消费真人，不自动下一轮。
报告独立提交/有限push之后delivery_receipt绑定实际文件SHA/Gitblob/完整commit/远程及最终进程核验。
源码远程状态：null
模型及运行数据本地忽略，不宣称Git异地备份。未知耗时null。
