# F32 固定局面复习：实现与工程验收报告

本轮只实现并验证 F32。完整 G1 通过不代表科学收益成功。生产窗口、生产训练、生产评测及生产 G5 尚未启动；promotion=NOT_AUTHORIZED。

归档时间：2026-10-12T05:13:17.608565+08:00。执行模型请求为 GPT-6.1 Sol / xhigh；这里记录用户请求，不额外推断服务端模型身份。

## 实现及固定科学规模

协议 stage_f32_frozen_state_rehearsal_v1；新增独立 runner/evaluator/visible-bank collector/statistics/native-maintenance/delivery/instrument 入口，历史 F31/F30R 源码未修改。
五个 s0U…s4U 都继承完整权重和 Adam（2,872,864 样本/1,409 更新/lr0.000075），各自分叉 U/K/T，并初始化新实验 RNG/活动对局/课程。U=.10当前 KL，K=.20当前 KL，T=.10当前 KL+.10固定父局面 KL；同一 PPO minibatch 合并 backward/clip/Adam step。
原父模型、20%原冻结池、奖励、网络、schema、PPO及温度1保持既定规格。五重复正式/试跑复习共4,400局，新留出探针880局；22桌等权→局等权→决策等权，每 update独立抽2048行，四epoch复用，数据不进入PPO advantage/return/样本计数。
十五路，4worker/各1Torch线程，四波4/4/4/3；pilot491,520样本/240更新；正式新增3,932,160/1,920；四公平屏障/60里程碑；正式终点累计3,135,008/1,537。校准840片/3,360局；正式21模型×28桌×48种子=28,224片/112,896局，shape(21,28,48,4)。
九组配对比较；双主比较T-U≥.10、T-K≥.05采用97.5%双侧区间，其他修复/pool/六保护桌/全部28桌门槛采用95%区间。五重复×48种子交叉bootstrap10000/RNG30032；固定终点绝对CI仅重采样种子。完整结果前只读数量/完整性/耗时；机制使用新探针0/65536/131072/262144四时点，不挑终点。

## 实际工程验收

|命令|实际秒数|退出码|证据|
|---|---:|---:|---|
|`C:\Python\Python314\python.exe -m pytest --maxfail=1 -p tests.training.f25_legacy_compat -p tests.training.f27_legacy_web_compat -q --basetemp runs/f27_f32_g1_pytest_tmp -o cache_dir=runs/f32_g1_pytest_cache`|5672.376|0|`D:\spark\编程练习\波多黎各\runs\engineering_validation\stage_f32\g1_full_02\logs\g1_00_w0001_f219b44e.log` SHA `2343C310D6FC29300C04A3E4F512D6E18CE06F247A5B78E76EF8971E686D1A04`|
|`C:\Python\Python314\python.exe -m ruff check src tests scripts validation`|0.288|0|`D:\spark\编程练习\波多黎各\runs\engineering_validation\stage_f32\g1_full_02\logs\g1_01_w0001_4f1325cd.log` SHA `82B3E6A6C090A57601D22943BD23FCA9218D1031DBE5A7B754092F9A156B4F18`|
|`C:\Python\Python314\python.exe -m ruff format --check scripts/stage_f32.py scripts/train_stage_f32.py scripts/evaluate_stage_f32.py scripts/f32_rehearsal.py scripts/f32_statistics.py scripts/f32_delivery.py scripts/f32_maintenance.py scripts/validate_stage_f32.py scripts/collect_stage_f32.py tests/training/test_stage_f32.py`|0.339|0|`D:\spark\编程练习\波多黎各\runs\engineering_validation\stage_f32\g1_full_02\logs\g1_02_w0001_5ff23d94.log` SHA `5B9F70AD96522F492EF846065642C069B5627379AFF2AB3F74ACD2E3B9ECFE34`|
|`C:\Python\Python314\python.exe -m mypy src --cache-dir runs/f32_mypy_cache`|19.097|0|`D:\spark\编程练习\波多黎各\runs\engineering_validation\stage_f32\g1_full_02\logs\g1_03_w0001_d11163bd.log` SHA `EBC452C04843A6E276FCBCB457BB24C28FD326FFD6DBABB8C368B2549602046E`|
|`C:\Python\Python314\python.exe -m mypy scripts/stage_f32.py scripts/train_stage_f32.py scripts/evaluate_stage_f32.py scripts/f32_rehearsal.py scripts/f32_statistics.py scripts/f32_delivery.py scripts/f32_maintenance.py scripts/validate_stage_f32.py scripts/collect_stage_f32.py --follow-imports=silent --cache-dir runs/f32_mypy_cache`|16.978|0|`D:\spark\编程练习\波多黎各\runs\engineering_validation\stage_f32\g1_full_02\logs\g1_04_w0001_da8d4b35.log` SHA `F645B10E21546F038559FBAAFFB91F957D61ADA15BED410CFD1FD85E15524598`|
|`C:\Python\Python314\python.exe -m compileall -q src scripts tests validation`|0.284|0|`D:\spark\编程练习\波多黎各\runs\engineering_validation\stage_f32\g1_full_02\logs\g1_05_w0001_5a0bcfc4.log` SHA `E3B0C44298FC1C149AFBF4C8996FB92427AE41E4649B934CA495991B7852B855`|
|`C:\Python\Python314\python.exe scripts/play_random_games.py --games 10 --seed 0`|0.546|0|`D:\spark\编程练习\波多黎各\runs\engineering_validation\stage_f32\g1_full_02\logs\g1_06_w0001_c1ca0d46.log` SHA `98B289718609A1ED2619AA30F2E7A48BBEEB09469B8C163028060B9CF328A9EF`|
|`C:\Python\Python314\python.exe scripts/validate_cross_process_replay.py --games 2 --seed 0`|1.141|0|`D:\spark\编程练习\波多黎各\runs\engineering_validation\stage_f32\g1_full_02\logs\g1_07_w0001_721dee66.log` SHA `C6237684F7B6C20F8D470A59DB72531F2977578577FFE1704959255D8EE509ED`|
|`C:\Python\Python314\python.exe scripts/validate_stage_f32.py --stage G1`|1326.759|0|`D:\spark\编程练习\波多黎各\runs\engineering_validation\stage_f32\g1_full_02\logs\g1_08_w0001_df8c68c2.log` SHA `5D8709152C64896E0DAE91B7ED9CA2C0074B8B9AFB8293793F25BC9FFC830332`|
|`C:\Python\Python314\python.exe scripts/validate_stage_f32.py --postcheck-last G1`|8.660|0|`D:\spark\编程练习\波多黎各\runs\engineering_validation\stage_f32\g1_full_02\logs\g1_09_w0001_6a61a2b1.log` SHA `07CDFC7839A5F459B22379E2F2AC99EE2014C22A922D95FA0C06513D6392C895`|

完整 G1 十命令总秒数：7046.467098。全部从修复后的同一冻结源码执行；旧 G1/G5 PASS 未充作 F32 PASS。

完整pytest实际结尾：`877 passed in 5672.53s (1:34:32)`。

真实十五路各两个完整update，并比较U/K/T跨进程恢复后的模型、Adam、RNG、collector/opponents/curriculum和下一update；读取全部中间/终点并完成评测、机制、统计独立核验、writer及独立退出postcheck。

```json
{
  "at": 1791753081.9893134,
  "audit": {
    "intervals_checked": 1727,
    "method": "MULTIPLICITY_EINSUM",
    "points_checked": 2993,
    "shape": [
      21,
      28,
      48,
      4
    ],
    "status": "PASS",
    "tolerance": 1e-12
  },
  "bank_games": 440,
  "evaluation_games": 672,
  "evaluation_shards": 168,
  "instrument_training_samples": 61440,
  "instrument_updates": 30,
  "mechanism_status": "PASS",
  "production_games": 0,
  "production_samples": 0,
  "recovery_validation_samples": 6144,
  "recovery_validation_updates": 3,
  "restore_trials": [
    "s0U",
    "s0K",
    "s0T"
  ],
  "run_kind": "INSTRUMENT",
  "source_hash": "884297B74B3A12A4DCC46597773CD2EBD47A876900F93945EF8CEC4786BD81A2",
  "status": "PASS",
  "total_instrument_samples": 67584,
  "total_instrument_updates": 33
}
```

完整(21,28,48,4)合成数据独立multiplicity/einsum核验为2993点值/1727CI，容差1e-12；这些是工程数据，不是生产效果。生产原片独立复算入口已实现，因未启动生产本轮未执行。
已验证五个真实旧起点+Adam、U真实完整2048buffer与F31-U数值一致、三臂梯度/合法mask/单动作/教师无梯度及不变性、只采实际可见观察且原策略每次调用一次、独立抽样流、身份/重复缺失片/十五路屏障。

## 尝试及真实失败

1. 编写期间保留生成/类型/格式检查失败日志；这些在完整G1前，未计生产。
2. targeted_e2e_01：十五路30update及跨进程恢复完成后，INSTRUMENT评测期望被字符串改写错误写为268，实际规格应168，正常失败并安全退出；修复规格及回归，失败文件不删。
3. targeted_e2e_02：科学工程链路PASS（440bank局、168评测片/672局、67584总验证样本/33更新、机制及合成独立统计PASS）。随后独立postcheck暴露维护参与进程误判；保留原失败，修复认证当前维护子树的判断，最终直接postcheck仍必须所有writer/WD实际退出。原候选0002证据未重新贴为新源码PASS。
4. 完整G1 attempt01：359PASS/1FAIL，726.72秒。F32验收临时目录用了f32前缀，但未修改的历史归档兼容插件只允许f27前缀；历史F22 worker因此正常拒绝，科学参数/算法无关。保留全部失败、原source候选0003及native退出/closure。
5. 唯一有界修复：只更正F32验收临时目录为f27_f32，补G1/G5目录回归；定向2PASS/15.36秒。实际repair_started/finished和源commit/逐文件blob均有记录。完整attempt02从头重验；没有第三次G1，也未重置原六小时工程起点。
6. Win32私有Job先挂载suspended command再resume；真实grandchild快速孤儿退出验证PASS；5秒维护超时真实回收PASS（非零退出是预期负例），survivors为空。

## 身份、截止和历史保全

源码commit：`fa0c5511494ab7cc1f9129e7d2377ff0e0b56371`；冻结source SHA：`884297B74B3A12A4DCC46597773CD2EBD47A876900F93945EF8CEC4786BD81A2`；逐文件Git blob核验260个，允许CRLF规范化。
教师 SHA：`580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349`；INSTRUMENT input manifest SHA：`0F1C7BC10BF9BAEB89A8359F43D1D2E9107C7C53E74CC317665F6B61EDF5F733`；seed manifest SHA：`E35946CD79449E8693435517988D6B0CD0EC926DE297CFDBF4DCA3E7C5718801`。
五个旧起点的实际清单（本轮工程读取；未创建生产起点清单）：

```json
{
  "s0": {
    "adam_digest": "4169f6a4611e984c5d49c9062ffe8c650ae9b7f65ee7216f8aa295abd5aa227a",
    "model_digest": "1ebfda9e6c2466930f76ccf0ab1eac88686f3944e0a69da1accde25032734c1f",
    "path": "D:\\spark\\编程练习\\波多黎各\\runs\\ppo_baseline\\stage_f31_role_only_parent_anchor\\formal\\s0U\\milestone_000524288.pt",
    "sha256": "EBFF8D1973361CDF83386F936B4E1F85C0BA32588A1ADFE5790A94D43E2CDE2C"
  },
  "s1": {
    "adam_digest": "3e2ff8a8b56e27231616b5d93c1c723350f1ec4f65502ef3e08bf705848297ac",
    "model_digest": "35922b65c8c5d527e1cb6984c9720815866d2c02f28c5ae82c9d526b0cc1c220",
    "path": "D:\\spark\\编程练习\\波多黎各\\runs\\ppo_baseline\\stage_f31_role_only_parent_anchor\\formal\\s1U\\milestone_000524288.pt",
    "sha256": "B6ACD64E91031F8B57CC6C04407FA0BD08CFF0B0F396342CC149E624DFD8C9C9"
  },
  "s2": {
    "adam_digest": "c2001f2b1c19fe5001b9dfe75cab6099daaade2234e5c2121c29be5c8f3b8c4e",
    "model_digest": "9aeccf726c2c89460c3d81537eda9c68f2b3aa00946344f769343cb854da1be4",
    "path": "D:\\spark\\编程练习\\波多黎各\\runs\\ppo_baseline\\stage_f31_role_only_parent_anchor\\formal\\s2U\\milestone_000524288.pt",
    "sha256": "F0FFF755A11190D257868B0C6DC848B6FAF4D6F2CF3D161935966A6E245FB80F"
  },
  "s3": {
    "adam_digest": "8c508488947c4218967e9fa394c3478ac08a6e151b562cc3110256083dc7fe85",
    "model_digest": "2ca258501d65c215c4b97fd8b2c5ffdeaf3b51350b7409e8b204de20606ee689",
    "path": "D:\\spark\\编程练习\\波多黎各\\runs\\ppo_baseline\\stage_f31_role_only_parent_anchor\\formal\\s3U\\milestone_000524288.pt",
    "sha256": "70FEB3C7C9CE0C3416596EBDF4BE2C210E9D7F1D1EA9DB3AC939CAB337F8E4FB"
  },
  "s4": {
    "adam_digest": "7d54dbf1092f7cd2cd30e6752306397953534d8be0b132cd5536f57db52cdde6",
    "model_digest": "9e76203c60e151886fc3791faededba3628e8d83965207571a653a5a295bead3",
    "path": "D:\\spark\\编程练习\\波多黎各\\runs\\ppo_baseline\\stage_f31_role_only_parent_anchor\\formal\\s4U\\milestone_000524288.pt",
    "sha256": "B9BBC9BCB2A5E44183351D4726F5E37973257CCC1108F3C4BB4BE548141CE229"
  }
}
```

72小时生产T0/D未记录、未开窗、未预约；未来必须明确授权固定72h，不能恢复F31 controller/lease/window。工程最多6h；最多一次90min正常修复，预算/截止不能因重验重置。
训练max(新四波pilot×8,F31冻结训练28101.530239105225×.75)；评测max(新校准推广,逐桌最慢推广,F31冻结52683.15531320358×21/11)，均1.25；G5预留max9000/1.25实际G1十命令秒，机制统计另3600。校准后预算仅冻一次，时间不足PAUSED，不缩规模。
从生产D倒排：D−90min生产G5机制统计结束，D−60min全部计算/audit，D−15min禁新网络，D−5minreceipt，D−1min回收，D全退出；阶段提前900sec停派发，init300/update或四座位片900，request/lease/receipt一致截止。
原F31历史50,253文件与此前修复original_before逐一SHA/size/mtime_ns比较PASS、changed=[]；G1前后F31/F30R/修复目录完整历史inventory同样核验。旧报80/81/82、旧源和33历史未跟踪文件保留；旧自动监控继续PAUSED。

## 关键代码与接口

- `scripts/f32_rehearsal.py`：fork_f31_u、load_readonly、auxiliary_loss、rehearsal_indices；完整核心函数也已归档Prompt79。
- `scripts/stage_f32.py`：F32PPOUpdater.update及GenerationStore；更新时复习索引/银行SHA/新计数/臂/抽样身份纳入完整恢复身份。
- `scripts/train_stage_f32.py` / `evaluate_stage_f32.py` / `collect_stage_f32.py`：独立入口、可见数据/种子准入、公平屏障、receipt和阶段事务。
- `scripts/f32_statistics.py`：summarize_arrays/independent_audit；`f32_maintenance.py`独立native watchdog；`f32_delivery.py`分别verify/report/backup/deliver/postcheck。
- 生产日后首次调用必须显式72h stop-at；本轮不执行。F32生产G5及原片统计复算还须在真实生产后运行，不能以本报告替代。

## Git和交付范围

开发分支：`codex/stage-f32-frozen-state-rehearsal`；origin=`https://github.com/1106266806/puerto-rico-rl.git`。
源码远程备份：`SYNCED`；完整push证据`D:\spark\编程练习\波多黎各\runs\engineering_validation\stage_f32\source_remote_backup.json`。
本报告单独提交并普通push，结果写本地engineering_delivery_receipt，不混历史文件。跟踪工作区在报告生成前clean，33历史未跟踪保留。未改main/Tag/H1，未merge/force push/自动晋级/新自动化。
模型、bank、原始评测和验证checkpoint本地ignored保存并校验；Git只备份代码和报告，不能声称大产物远程备份。
最终Git/blob/报告SHA及所有native退出证明由报告writer退出后的独立engineering_postcheck绑定；其PASS之前不声称可安全合盖。

Prompt：`prompts/79_STAGE_F32_FROZEN_STATE_REHEARSAL_PROMPT.md`；Report采用报告目录动态max+1，不覆盖旧历史。
