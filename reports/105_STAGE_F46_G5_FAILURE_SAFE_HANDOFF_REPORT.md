# F46：G5失败与安全交接

本轮正式评测数据已完整生成，工程验收G5失败，科学实验未达到COMPLETE。效果未解封，不发布R、D、置信区间或机制结论；这不是完整负向实验结果。

G1十二命令通过（1134项pytest），CAL640局及正式6400局的1760个四座位事务均已提交。每份shard与收据SHA已核对，并建立17,630项本地运行资产SHA索引。producer记录CAL320局、正式1280局双路径回放通过；独立固定轨迹审计未执行，二者不能混称。

G5仅执行首条完整pytest：312 PASS、1 FAIL，299.25秒。原历史test_four_worker_controller_pauses_and_resumes_without_duplication预期task_0..task_7共8项，实际7项、缺task_7。余11命令未运行。未重跑、放宽断言、补种子、缩规模或换实验。原因未完全定位；新增安全Job当时存在，其影响未排除，不能将失败定性为无害随机波动。

原driver失败交付时Git status返回3221225794（0xC0000142），报告未生成；observer因此明确失败后退出。原report_receipt及external_postcheck仍缺失，原件保留，不伪造原流程PASS。本报告和safety_handoff是原进程退出后的独立失败交接。

独立交接首次预核验拒绝了仍活着的writer所属conhost，原失败保留。第二次仅将当前writer、父控制器及认证子进程列为待退出；最终必须由外部快照证明其全部退出。

原登记集合及额外08:30保护已在新交接writer除外的双原生快照中确认退出。交接writer及其私有Job自身还须聊天侧外部原生快照证明；本报告不自证退出，不提前宣称safe_to_sleep。

历史337,938项SHA和文件元数据通过，原252,535项基线逐项原样继承。原checkout分支、HEAD、main、Tags及原33文件通过。冻结484源码依赖、13输入及逐Git blob通过，未重建历史基线。

用户新硬截止为2026-10-20北京时间08:30，优先于保留原件中的12:00，T0未重置。提前截止07:15/07:45保护未触发，本轮先因G5失败停止。全部完整事务和失败原件保留，无下一实验、冠军、CONFIRM或自动晋级；H继续推荐、F21继续默认。

收尾实际周额度读数50%；45%后仅必要监督和安全交付，未购买、重置或换模型。科学训练0更新。工程仪器独立计数；历史pytest内全部工程更新/推理未全量汇总，不补为0。

源码第1次push已SYNCED到b3c8464；报告提交后只使用剩余唯一终局push槽、最多30秒，实际结果另见独立交付收据。模型、原片和轨迹仅本地ignored，Git不是模型或数据异地备份。未改main、Tag或用户服务，未合并，本分支未通过完整验收。

使用Prompt89/90；Report103为开发记录，Report104为提前截止保护记录。以下列出可检验字段与本地证据SHA：

```json
{
  "status": "INCOMPLETE_G5_FAILED_EFFECTS_SEALED",
  "protocol": "stage_f46_bidirectional_role_swap_v1",
  "G1": {
    "status": "PASS",
    "commands": 12,
    "pytest_passed": 1134,
    "wall_seconds": 6700.825309514999
  },
  "CAL": {
    "focal_model_inference_calls": 106180,
    "games": 640,
    "model_inference_calls": 174123,
    "result_sha256": "1F219831A2768F6B89A46A34822A0963BAD70696DCFA00A14DF23065F2A59C88",
    "tasks": 160
  },
  "DEV": {
    "focal_model_inference_calls": 1037256,
    "games": 6400,
    "model_inference_calls": 1596493,
    "result_sha256": "21EA8B44C61FC144DA5803F4ADD6071FD5590CBF4354985C62E7313CF8D32069",
    "tasks": 1600
  },
  "G5": {
    "status": "FAIL",
    "completed_commands": 0,
    "attempted_commands": 1,
    "pytest_passed": 312,
    "pytest_failed": 1,
    "pytest_seconds": 299.25,
    "remaining_commands": "NOT_RUN",
    "rerun": false
  },
  "scientific_training_updates": 0,
  "scientific_extra_shadow_inference_calls": 0,
  "statistics": "NOT_RUN_G5_GATE",
  "independent_numeric_audit": "NOT_RUN_G5_GATE",
  "independent_fixed_trace_audit": "NOT_RUN_G5_GATE",
  "producer_dual_path_replay_games": {
    "CAL": 320,
    "DEV": 1280
  },
  "history_protection": {
    "at": 1792433979.0131404,
    "files": 337938,
    "inherited_original_entries_preserved": 252535,
    "mode": "FULL_SHA_AND_METADATA",
    "status": "PASS",
    "wall_seconds": 1497.69531083107
  },
  "original_33_and_refs": {
    "actual_refs": {
      "branch": "codex/stage-f33-f35-curriculum-confirmation",
      "head": "0005eeb3ba74c95f217a6e0899b643d4fdc09a3e",
      "main": "46f89bbe641625e7e1cba7e83edf2ccf36f5b0ab",
      "tags": "46f89bbe641625e7e1cba7e83edf2ccf36f5b0ab refs/tags/acceptance-fail-baseline\n2f6cee8237c02d5f8f312758c2392742084bef6e refs/tags/ppo-stage-b-v0.1"
    },
    "at": 1792432623.4250224,
    "branch_head_main_tags_equal": true,
    "original_checkout": "D:\\spark\\编程练习\\波多黎各",
    "protected_untracked_files": 33,
    "status": "PASS",
    "writer": {
      "created_ticks": 134369062216547143,
      "pid": 5224
    }
  },
  "recommendation": "H",
  "default_model": "F21",
  "promotion": "NOT_AUTHORIZED",
  "frozen_source_commit": "b3c8464455673888c5dd7ba92d6d8c5bb208cdf5",
  "supplementary_safety_commit": "cf57ffb732e7cd98823eb6ac3caa15b4144c8424",
  "frozen_source_manifest_sha256": "7EAE6BC823CD30375D27CD9AD537121D73B01287A746A5136DD0F411E02B23EF",
  "effective_deadline": "2026-10-20T08:30:00+08:00",
  "original_window_preserved": true,
  "quota_closeout_observation_percent": 50,
  "local_asset_index_files": 17630,
  "bindings": {
    "C:\\Users\\Lenovo\\.codex\\worktrees\\f46-bidirectional-role-swap\\波多黎各\\runs\\ppo_baseline\\stage_f46_bidirectional_role_swap\\validation_g1.json": "1C771434ABD59FF0A1383D51BE983273EA4BA259A0A40F5028CB6C1B6C5CEE00",
    "C:\\Users\\Lenovo\\.codex\\worktrees\\f46-bidirectional-role-swap\\波多黎各\\runs\\ppo_baseline\\stage_f46_bidirectional_role_swap\\cal_result.json": "1F219831A2768F6B89A46A34822A0963BAD70696DCFA00A14DF23065F2A59C88",
    "C:\\Users\\Lenovo\\.codex\\worktrees\\f46-bidirectional-role-swap\\波多黎各\\runs\\ppo_baseline\\stage_f46_bidirectional_role_swap\\dev_result.json": "21EA8B44C61FC144DA5803F4ADD6071FD5590CBF4354985C62E7313CF8D32069",
    "C:\\Users\\Lenovo\\.codex\\worktrees\\f46-bidirectional-role-swap\\波多黎各\\runs\\ppo_baseline\\stage_f46_bidirectional_role_swap\\source_manifest.json": "7EAE6BC823CD30375D27CD9AD537121D73B01287A746A5136DD0F411E02B23EF",
    "C:\\Users\\Lenovo\\.codex\\worktrees\\f46-bidirectional-role-swap\\波多黎各\\runs\\ppo_baseline\\stage_f46_bidirectional_role_swap\\input_manifest.json": "55AC55B84433D862A63B66B721CA1FE359FBEE5EE4EFCB03C18DD6014BA8D902",
    "C:\\Users\\Lenovo\\.codex\\worktrees\\f46-bidirectional-role-swap\\波多黎各\\runs\\ppo_baseline\\stage_f46_bidirectional_role_swap\\budget.json": "118D32913366ABBEA7D51C9F27B31A5B7BE8853A510D31D8663D4C9F7CBD5E40",
    "C:\\Users\\Lenovo\\.codex\\worktrees\\f46-bidirectional-role-swap\\波多黎各\\runs\\engineering_validation\\stage_f46_bidirectional_role_swap\\safety_handoff\\integrity_writer_result.json": "B5B75D8DFC7B7E3605920B184B5F95299EBAAD08967DC3710AF7642852E69002",
    "C:\\Users\\Lenovo\\.codex\\worktrees\\f46-bidirectional-role-swap\\波多黎各\\runs\\engineering_validation\\stage_f46_bidirectional_role_swap\\safety_handoff\\history_protection_result.json": "00F94DFB089650F6804E47E8FC154CB363CB86FC052E25A4C1D62A7D942E647F",
    "C:\\Users\\Lenovo\\.codex\\worktrees\\f46-bidirectional-role-swap\\波多黎各\\runs\\engineering_validation\\stage_f46_bidirectional_role_swap\\safety_handoff\\complete_transaction_integrity.json": "D13FB85653A66AECDAED7C02768A5080C2F8ADB056016BB1B67A5E2EB531696A",
    "C:\\Users\\Lenovo\\.codex\\worktrees\\f46-bidirectional-role-swap\\波多黎各\\runs\\engineering_validation\\stage_f46_bidirectional_role_swap\\safety_handoff\\local_asset_sha_index.json": "C8A73F32FE3C2DA569C4DE4C38C0B08420813EE822172C029CA1A94D6753A798",
    "C:\\Users\\Lenovo\\.codex\\worktrees\\f46-bidirectional-role-swap\\波多黎各\\runs\\engineering_validation\\stage_f46_bidirectional_role_swap\\safety_handoff\\original_checkout_guard_result.json": "92D7C48361C3896DE1C1207CB930ED5CB5948095D786AF9FC62EE731B4241004",
    "C:\\Users\\Lenovo\\.codex\\worktrees\\f46-bidirectional-role-swap\\波多黎各\\runs\\engineering_validation\\stage_f46_bidirectional_role_swap\\safety_handoff\\closeout_quota_observation.json": "22245B7B3CA5A4F6E9021FAEC3E3807B9E6A280842FC8BB30C2B045D8129F954",
    "C:\\Users\\Lenovo\\.codex\\worktrees\\f46-bidirectional-role-swap\\波多黎各\\runs\\engineering_validation\\stage_f46_bidirectional_role_swap\\driver_failure.json": "323D369D8F971F2B4D21045BC19353D17864A9719CE394A26767151D7C734A59",
    "C:\\Users\\Lenovo\\.codex\\worktrees\\f46-bidirectional-role-swap\\波多黎各\\runs\\engineering_validation\\stage_f46_bidirectional_role_swap\\failure_delivery_error.json": "A2DB67DEE849FE14F0BFCA95D0953ECDA90D7E437C6F87637FE891E6F5C176A2",
    "C:\\Users\\Lenovo\\.codex\\worktrees\\f46-bidirectional-role-swap\\波多黎各\\runs\\engineering_validation\\stage_f46_bidirectional_role_swap\\observer_failure.json": "F4A149D7CCF099EFA4BE713C143D48FDAFE36AD8781B4C7C209FE20452CD1409",
    "C:\\Users\\Lenovo\\.codex\\worktrees\\f46-bidirectional-role-swap\\波多黎各\\runs\\engineering_validation\\stage_f46_bidirectional_role_swap\\commands\\G5_01\\exit.json": "A16CDE6C6266D96CA0B67EDA938E0C0871A8FCE535A92A281AEC4DF50BACCD6D",
    "C:\\Users\\Lenovo\\.codex\\worktrees\\f46-bidirectional-role-swap\\波多黎各\\runs\\engineering_validation\\stage_f46_bidirectional_role_swap\\commands\\G5_01\\output.log": "B6ACDC25A700D5849808622A41D6E3B791417D2E3971D19CB04A783D2DE4324B",
    "C:\\Users\\Lenovo\\.codex\\worktrees\\f46-bidirectional-role-swap\\波多黎各\\runs\\engineering_validation\\stage_f46_bidirectional_role_swap\\deadline_extension\\policy_v2.json": "AEAB969F5447671C4BA1695EA2EA7905DAF1F26B37A9D5DD2D0FCB45FFD3B368",
    "C:\\Users\\Lenovo\\.codex\\worktrees\\f46-bidirectional-role-swap\\波多黎各\\runs\\engineering_validation\\stage_f46_bidirectional_role_swap\\deadline_extension\\guard_result.json": "D70BD7E9347CCCA3D13B2D30A4B74449D2BDC5033690212ED6D6520EA281E610",
    "C:\\Users\\Lenovo\\.codex\\worktrees\\f46-bidirectional-role-swap\\波多黎各\\runs\\engineering_validation\\stage_f46_bidirectional_role_swap\\deadline_extension\\private_job_assignment.json": "2317F696B30BE41DE995260EE0CF1D11F5AB5119E70F7512785476817D1BE005"
  },
  "original_report_receipt_missing": true,
  "original_external_postcheck_missing": true,
  "native_exit": "PENDING_EXTERNAL_PROOF_FOR_HANDOFF_WRITERS",
  "safe_to_sleep": false
}
```
