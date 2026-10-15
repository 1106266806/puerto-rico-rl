# F36–F38 H接入、诊断与继续训练报告

研究候选promotion_status=NOT_AUTHORIZED。H已新增为手动选项，F21继续默认。
真实模型API整局、旧会话兼容、前端选择及跨进程恢复的通过证据见完整G1/G5。
H1、main、Tag未修改；模型与原始数据仅在本地忽略目录保存。

## 结果
执行分支：TRAIN_DEV_CONFIRM。

推荐角色：H；证据状态：NO_NEW_CANDIDATE。
唯一N：None。
B-C方法证据：{'descriptive_95_ci': [-0.06333705357142858, -0.01999627976190476], 'overall': -0.04120163690476191, 'passed': False, 'per_repeat': [-0.04994419642857143, -0.034877232142857144, -0.038783482142857144], 'scope': 'EXPLORATORY_CROSSED_TRAINING_REPEAT_AND_SEED'}。

```json
{
  "candidate_results": {},
  "confirmation_games": 0,
  "learning_evidence_status": "NO_NEW_CANDIDATE",
  "method_evidence": {
    "descriptive_95_ci": [
      -0.06333705357142858,
      -0.01999627976190476
    ],
    "overall": -0.04120163690476191,
    "passed": false,
    "per_repeat": [
      -0.04994419642857143,
      -0.034877232142857144,
      -0.038783482142857144
    ],
    "scope": "EXPLORATORY_CROSSED_TRAINING_REPEAT_AND_SEED"
  },
  "promotion_status": "NOT_AUTHORIZED",
  "recommendation_model": "H",
  "recommendation_role": "H"
}
```

## 上轮DEV诊断

读取全部3584原片、14336局，逐片哈希和已有审计绝对结果一致；没有重算旧bootstrap或生成新诊断游戏。
只有描述性关联；没有逐动作轨迹，不能归因为某一步选择。

|模型|对P整体名次增益|对H整体名次增益|对P首位率保护线失败桌数|对H失败桌数|
|---|---:|---:|---:|---:|
|s0B|0.215960|0.021763|6|8|
|s0C|0.185268|-0.008929|3|11|
|s1B|0.222098|0.027902|3|10|
|s1C|0.204799|0.010603|4|6|
|s2B|0.177455|-0.016741|8|16|
|s2C|0.126116|-0.068080|6|13|

|模型|基准|M13名次增益|X9名次增益|模型池6桌名次增益|
|---|---|---:|---:|---:|
|s0B|P|-0.015625|0.048611|0.968750|
|s0B|H|0.007212|-0.019097|0.114583|
|s0C|P|0.030048|-0.095486|0.942708|
|s0C|H|0.052885|-0.163194|0.088542|
|s1B|P|0.006010|0.031250|0.976562|
|s1B|H|0.028846|-0.036458|0.122396|
|s1C|P|0.014423|-0.010417|0.940104|
|s1C|H|0.037260|-0.078125|0.085938|
|s2B|P|-0.025240|-0.053819|0.963542|
|s2B|H|-0.002404|-0.121528|0.109375|
|s2C|P|0.001202|-0.121528|0.768229|
|s2C|H|0.024038|-0.189236|-0.085938|
B臂对H首位率损失>5个百分点的桌及重复次数：D01(3/3), H03(1/3), M10_S_NEW_QB_HHE(1/3), M12_S_NEW_SLD_HHE(3/3), M2_SSS(3/3), M3_D0_3(1/3), M5_S_OLD_D0_A(2/3), M6_S_NEW_D0_A(2/3), M7_S_OLD_SLD_QB(2/3), M8_S_NEW_SLD_QB(1/3), X01(3/3), X02(1/3), X03(1/3), X04(1/3), X05(3/3), X07(3/3), X08(2/3), X09(1/3)。
B臂对P首位率损失>5个百分点的桌及重复次数：M10_S_NEW_QB_HHE(1/3), M2_SSS(1/3), M3_D0_3(1/3), M5_S_OLD_D0_A(1/3), M6_S_NEW_D0_A(2/3), M7_S_OLD_SLD_QB(2/3), M8_S_NEW_SLD_QB(2/3), X01(3/3), X04(1/3), X07(1/3), X09(2/3)。
C臂对H首位率损失>5个百分点的桌及重复次数：D01(1/3), D03(1/3), H02(2/3), H03(2/3), M13_EXPERT_TRIPLE(2/3), M2_SSS(1/3), M8_S_NEW_SLD_QB(1/3), M9_S_OLD_QB_HHE(1/3), X01(3/3), X03(1/3), X04(3/3), X05(3/3), X06(3/3), X07(3/3), X08(2/3), X09(1/3)。
C臂对P首位率损失>5个百分点的桌及重复次数：M8_S_NEW_SLD_QB(2/3), X01(3/3), X04(3/3), X06(1/3), X07(2/3), X08(1/3), X09(1/3)。
课程覆盖的真实记录粒度：C为原课程桶，B为28桌；不能由现存C记录推导逐桌因果关系。角色、公开机会和行为只作同现关联。

完整逐桌、重复次数、公开行为与课程样本覆盖见本地historical_dev_diagnosis.json。

## 数量、时间与工程证据

Pilot真实新增learner样本：196608；正式新增样本：3145728。
calibration完整评测游戏数：3552。
dev完整评测游戏数：28672。
confirm完整评测游戏数：0。
从实施T0至科学终局墙钟：55710.270秒。
- pilot_summary.json：SHA256 63F4D265B9FD1F08DD85A56D83809A5F9001AA9FBE38DFF83ACFB1C95C2E4361；wall_seconds=None；complete=None
- training_summary.json：SHA256 706417198BBAFFC9D2A963F05D5B71BC79D67BCACB716060F00808D303526722；wall_seconds=None；complete=None
- dev_status.json：SHA256 C66437A8C99293FB6A8B126F90BDEAA3123A807E5DB067C332CCF1EC7892C5D4；wall_seconds=16188.843411684036；complete=7168
- 完整G1：12条命令PASS，总命令墙钟6111.103秒。
  - ['C:\\Python\\Python314\\python.exe', '-m', 'pytest', 'D:\\spark\\编程练习\\波多黎各\\tests', 'C:\\Users\\Lenovo\\.codex\\worktrees\\f36-f38-h-continuation\\波多黎各\\tests\\training\\test_stage_f36_f38.py', 'C:\\Users\\Lenovo\\.codex\\worktrees\\f36-f38-h-continuation\\波多黎各\\tests\\integration\\test_h_frozen_selection.py', '--import-mode=importlib', '--maxfail=1', '-p', 'tests.training.f25_legacy_compat', '-p', 'tests.training.f27_legacy_web_compat', '-p', 'tests.training.f36_legacy_asset_compat', '-q', '--basetemp', 'D:\\spark\\编程练习\\波多黎各\\runs\\f27_f36_f38_g1_pytest_tmp', '-o', 'cache_dir=runs/f35_g1_pytest_cache']：exit=0，5536.406秒。
  - ['C:\\Python\\Python314\\python.exe', '-m', 'ruff', 'check', 'src', 'tests', 'scripts', 'validation']：exit=0，0.576秒。
  - ['C:\\Python\\Python314\\python.exe', '-m', 'ruff', 'format', '--check', 'scripts/stage_f36_f38.py', 'scripts/f36_assets.py', 'scripts/f38_native_deadline.py', 'scripts/f38_backup_budget.py', 'scripts/f38_resume.py', 'scripts/f36_inputs.py', 'scripts/f37_curriculum.py', 'scripts/stage_f37.py', 'scripts/train_stage_f37.py', 'scripts/run_stage_f36_f38.py', 'scripts/evaluate_stage_f38.py', 'scripts/f38_statistics.py', 'scripts/f38_audit.py', 'scripts/f38_delivery.py', 'scripts/validate_stage_f38.py', 'scripts/f38_maintenance.py', 'scripts/f38_night.py', 'tests/training/test_stage_f36_f38.py', 'tests/training/f36_legacy_asset_compat.py', 'tests/integration/test_h_frozen_selection.py', 'src/puerto_rico/server/frozen_policy.py', 'src/puerto_rico/server/human_api.py', 'src/puerto_rico/server/human_session.py']：exit=0，0.294秒。
  - ['C:\\Python\\Python314\\python.exe', '-m', 'mypy', 'src', '--cache-dir', 'runs/f35_mypy_cache']：exit=0，18.336秒。
  - ['C:\\Python\\Python314\\python.exe', '-m', 'mypy', 'scripts/stage_f36_f38.py', 'scripts/f36_assets.py', 'scripts/f38_native_deadline.py', 'scripts/f38_backup_budget.py', 'scripts/f38_resume.py', 'scripts/f36_inputs.py', 'scripts/f37_curriculum.py', 'scripts/stage_f37.py', 'scripts/train_stage_f37.py', 'scripts/run_stage_f36_f38.py', 'scripts/evaluate_stage_f38.py', 'scripts/f38_statistics.py', 'scripts/f38_audit.py', 'scripts/f38_delivery.py', 'scripts/validate_stage_f38.py', 'scripts/f38_maintenance.py', 'scripts/f38_night.py', '--follow-imports=silent', '--cache-dir', 'runs/f35_mypy_cache']：exit=0，16.685秒。
  - ['C:\\Python\\Python314\\python.exe', '-m', 'compileall', '-q', 'src', 'scripts', 'tests', 'validation']：exit=0，0.297秒。
  - ['C:\\Python\\Python314\\python.exe', 'scripts/play_random_games.py', '--games', '10', '--seed', '470000017']：exit=0，0.570秒。
  - ['C:\\Python\\Python314\\python.exe', 'scripts/validate_cross_process_replay.py', '--games', '2', '--seed', '470000027']：exit=0，1.200秒。
  - ['C:\\Python\\Python314\\python.exe', 'scripts/validate_stage_f38.py', '--stage', 'G1']：exit=0，507.988秒。
  - ['C:\\Python\\Python314\\python.exe', 'scripts/validate_stage_f38.py', '--postcheck-last', 'G1']：exit=0，8.623秒。
  - ['npm.cmd', '--prefix', 'web', 'test']：exit=0，18.555秒。
  - ['npm.cmd', '--prefix', 'web', 'run', 'build']：exit=0，1.572秒。
- 完整G5：12条命令PASS，总命令墙钟5359.391秒。
  - ['C:\\Python\\Python314\\python.exe', '-m', 'pytest', 'D:\\spark\\编程练习\\波多黎各\\tests', 'C:\\Users\\Lenovo\\.codex\\worktrees\\f36-f38-h-continuation\\波多黎各\\tests\\training\\test_stage_f36_f38.py', 'C:\\Users\\Lenovo\\.codex\\worktrees\\f36-f38-h-continuation\\波多黎各\\tests\\integration\\test_h_frozen_selection.py', '--import-mode=importlib', '--maxfail=1', '-p', 'tests.training.f25_legacy_compat', '-p', 'tests.training.f27_legacy_web_compat', '-p', 'tests.training.f36_legacy_asset_compat', '-q', '--basetemp', 'D:\\spark\\编程练习\\波多黎各\\runs\\f27_f36_f38_g5_pytest_tmp', '-o', 'cache_dir=runs/f35_g5_pytest_cache']：exit=0，4908.691秒。
  - ['C:\\Python\\Python314\\python.exe', '-m', 'ruff', 'check', 'src', 'tests', 'scripts', 'validation']：exit=0，0.677秒。
  - ['C:\\Python\\Python314\\python.exe', '-m', 'ruff', 'format', '--check', 'scripts/stage_f36_f38.py', 'scripts/f36_assets.py', 'scripts/f38_native_deadline.py', 'scripts/f38_backup_budget.py', 'scripts/f38_resume.py', 'scripts/f36_inputs.py', 'scripts/f37_curriculum.py', 'scripts/stage_f37.py', 'scripts/train_stage_f37.py', 'scripts/run_stage_f36_f38.py', 'scripts/evaluate_stage_f38.py', 'scripts/f38_statistics.py', 'scripts/f38_audit.py', 'scripts/f38_delivery.py', 'scripts/validate_stage_f38.py', 'scripts/f38_maintenance.py', 'scripts/f38_night.py', 'tests/training/test_stage_f36_f38.py', 'tests/training/f36_legacy_asset_compat.py', 'tests/integration/test_h_frozen_selection.py', 'src/puerto_rico/server/frozen_policy.py', 'src/puerto_rico/server/human_api.py', 'src/puerto_rico/server/human_session.py']：exit=0，0.352秒。
  - ['C:\\Python\\Python314\\python.exe', '-m', 'mypy', 'src', '--cache-dir', 'runs/f35_mypy_cache']：exit=0，25.875秒。
  - ['C:\\Python\\Python314\\python.exe', '-m', 'mypy', 'scripts/stage_f36_f38.py', 'scripts/f36_assets.py', 'scripts/f38_native_deadline.py', 'scripts/f38_backup_budget.py', 'scripts/f38_resume.py', 'scripts/f36_inputs.py', 'scripts/f37_curriculum.py', 'scripts/stage_f37.py', 'scripts/train_stage_f37.py', 'scripts/run_stage_f36_f38.py', 'scripts/evaluate_stage_f38.py', 'scripts/f38_statistics.py', 'scripts/f38_audit.py', 'scripts/f38_delivery.py', 'scripts/validate_stage_f38.py', 'scripts/f38_maintenance.py', 'scripts/f38_night.py', '--follow-imports=silent', '--cache-dir', 'runs/f35_mypy_cache']：exit=0，14.020秒。
  - ['C:\\Python\\Python314\\python.exe', '-m', 'compileall', '-q', 'src', 'scripts', 'tests', 'validation']：exit=0，0.343秒。
  - ['C:\\Python\\Python314\\python.exe', 'scripts/play_random_games.py', '--games', '10', '--seed', '470000132']：exit=0，0.655秒。
  - ['C:\\Python\\Python314\\python.exe', 'scripts/validate_cross_process_replay.py', '--games', '2', '--seed', '470000039']：exit=0，1.342秒。
  - ['C:\\Python\\Python314\\python.exe', 'scripts/validate_stage_f38.py', '--stage', 'G5']：exit=0，376.366秒。
  - ['C:\\Python\\Python314\\python.exe', 'scripts/validate_stage_f38.py', '--postcheck-last', 'G5']：exit=0，9.390秒。
  - ['npm.cmd', '--prefix', 'web', 'test']：exit=0，19.846秒。
  - ['npm.cmd', '--prefix', 'web', 'run', 'build']：exit=0，1.833秒。
B-C点筛选未通过。
方法结论限于本轮训练重复和已知评测分布。

## 身份及归档

实际Prompt：prompts/82_STAGE_F36_F38_H_CONTINUATION_PROMPT.md。
运行目录：C:\Users\Lenovo\.codex\worktrees\f36-f38-h-continuation\波多黎各\runs\ppo_baseline\stage_f36_f38_h_continuation。
asset_root：D:\spark\编程练习\波多黎各。
源码/测试/协议已在开发分支本地提交并逐Git blob核验。远程状态见report_backup.json，模型/原始数据未进入Git。
最终安全停机以delivery_postcheck.json及writer实际退出复核为准，本报告写入时不提前宣称可以合盖。
