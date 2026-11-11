# E6 建议选择实验：磁盘保护与原游标恢复

2026-11-11 北京时间。`E6_PUBLIC_ADVICE_SELECTION_01` 的工程接续已通过并恢复运行；
本报告不判定建议门控是否有效。科学依据仍为
[Prompt185](../prompts/prompt185_E6_PUBLIC_ADVICE_SELECTION_EXECUTION.md) 与
[冻结协议](../docs/e6-public-advice-selection-protocol.md)，本次维护归档见
[Prompt186](../prompts/prompt186_E6_ADVICE_DISK_RESERVE_RECOVERY.md)。

## 故障和完整恢复点

21:19:02，单元 `8a3cf4d8f142408f89d5c8296059d1fb` 在 `labels(264,0)` 保存 E 臂前，
触发 `Coverage projected disk reserve: D:/`。当时 D 盘可用量仅比 30 GiB 保留线多
约 1.6 MiB。保护正常停止派发，原 supervisor、runner 和失败单元全部退出。

独立审计核验 D/F 各 5,076 文件、7,248,178,741 字节的逐文件 SHA 和副本独立性，
没有孤立载荷、临时半事务或冲突。384 局采集完整；源 0–263 各两次标签，共 528 对完整。
`264_0_P` 已提交并具有真实终局，E 臂未写入。独立两次原生快照核验 2,773 个登记身份和
3 把锁，存活、未知均为空。

已用接续额度 1,058/1,600，包含失败 E 臂的原预留。原 P 臂复用，余下固定工作需要
479 次接续，名义完成总量为 1,537；实际数仍由累计账本决定。采集 384、资格 52、
正式拟合 0、确认 0、保留 TEST 0 均保持原值。

载荷占用主要来自首次后续动作和终局各自的完整 typed VM 快照：T_E 每条接续约
13.1 MB，T_X 约 4.4 MB。全部科学快照、类型、RNG、动作和终局证据均予保留。

## 物理存储处理和来源冻结

对本任务控制文件、项目已安装依赖和类型检查缓存使用 Windows 透明文件压缩。
逐文件记录操作前后路径、逻辑长度、SHA、退出码与磁盘余量，并再次核当前 SHA：

|操作|文件数|
|---|---:|
|首个控制日志试压|1|
|任务控制文件，NTFS 压缩|12,907|
|Torch 库，`EXE:LZX`|53|
|其余项目依赖和开发缓存，NTFS 压缩|8,085|
|合计唯一目标|21,046|

全部目标逻辑字节、长度和 SHA 相同，操作前后 D 盘均保持 30 GiB 以上，且每个文件
事前预留其完整临时副本和额外控制空间。科学载荷、保存/加载器及旧科学源码均未更改。
压缩后 D 盘约 31.03 GiB 可用；工程证据双盘归档后，登记实测仍有
33,296,306,176 字节，超过新增的 31 GiB 维护启动线。原 C/D/F 的 15/30/15 GiB
保留线、16 GiB 任务资产上限及逐写入实际大小保护继续执行。

依据已完成载荷和不捕获根的确认格式，剩余标签、确认、模型、控制文件、原子写入及
维护的带缓冲存储投影为 884,321,444 字节。该投影不替代真实逐写入保护。

原 manifest 保持
`6b009734bf9878ea1c47d99737702cea657560bb62a253a38a33ae8ab9491082`，
原 freeze 保持
`7a95349d190d173540e2c06503e5d886d070adb339ac45103965a1115c9cd122`。
维护提交 `48e1726` 仅新增接续入口、定向测试及 Prompt186，并已正常推送到
`origin/codex/next-generation-ai`。入口增加维护凭据验证，科学 worker、science、
随机流和原生监督继续委托原函数。Astra 复核支持此物理存储处理及原游标接续边界。

## 再准入和实际接续

- 组合定向回归 77/77 通过，其中维护准入测试 39 项；Ruff、格式及 scoped mypy 通过。
  新入口缺失维护凭据时真实 CLI 以预期 exit 1 拒绝，未消耗科学额度。
- 压缩后的真实 CPU 检查以单线程算得矩阵 `[[19,22],[43,50]]`，结果有限且完全符合期望；
  Torch `2.9.1+cu130`、NumPy `2.5.4`，检查 exit 0，没有策略、对局或优化器调用。
- 22:16:40 登记维护凭据，SHA 为
  `1093571e6384caa4fddd4cb67ce84c491a0b29e0908f59f85478c4db6ebbeb41`。
  20 份工程证据原文独立归档到 D/F 同任务
  `control/repairs/disk_reserve_01_evidence/`，运行期显式检查双盘归档。
- 新监督从原游标恢复。对首个恢复标签的独立 F 载荷/真实终局复核通过；P 臂 SHA 仍为
  `04ecbbbf970ac291bd6b763c4a079106effc8e5bfb48e98cf5c7f93ff0d4aebd`，
  P 仅一次物理尝试，E 为原失败加本次成功两次尝试。标签数继续增长，未重跑完整前缀。

原 `DEPENDENCY_STOP` 版本、故障、票据、stderr 和退出证据保留。新增维护凭据没有
重建任务、清零账本、换种子或扩展样本。`main` 和 Tag 均未修改。

## 可检查证据和后续

工作区 `runs/engineering_validation/` 中保存：

- `e6_public_advice_selection_01_disk_prefix_audit.json` 及其归档源码/stdout；
- `e6_public_advice_selection_01_compression_proof.json`、四组原始压缩 JSONL 和构建源码；
- `e6_public_advice_selection_01_cpu_environment_check.json` 及真实源、stdout/stderr；
- `e6_public_advice_selection_01_disk_resume_smoke.json`；
- 新 owner 日志 `e6_public_advice_selection_01_owner/command_8da54b772b7849a28322fb16fda51534/`。

双盘资产根继续为 `D:/PuertoRicoArtifacts/E6_PUBLIC_ADVICE_SELECTION_01` 与
`F:/PuertoRicoArtifactBackup/E6_PUBLIC_ADVICE_SELECTION_01`，未迁移主资产。
下一步仍是完成全部 768 组标签、唯一门控拟合、正式门控 F 冷读资格和 1,728 局独立确认，
再按完整结果决定下一项主线实验。原 11 月 12 日 07:00 修复线、07:30 计算线及
08:30 全部退出硬截止均保持。
