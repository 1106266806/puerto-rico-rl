# 工作区迁移与截止后成果恢复

本记录对应用户在 2026-11-12 的新维护授权：截止立即保存，将项目迁至 F 盘工作区，恢复开发进度并确保 D/F 所选文件夹都可正常使用 Git。本维护不延长旧实验窗口，不启动新训练或确认评测。

## 工作区与 Git

最终物理仓库：`F:\puertorico`。旧入口 `D:\spark\编程练习\波多黎各` 保留目录外壳，主要子目录及 `.git` 通过 NTFS junction 指向 F 盘，Git 主工作树固定为 F 盘；两处共用一套 `.git`、分支、索引和未提交文件，不是两份独立备份。当前分支 `codex/next-generation-ai`，远程 `https://github.com/1106266806/puerto-rico-rl.git`。迁移前 HEAD 为 `f5a9db2e14b7f8726d6d429d43fc74e7bcbf4367`，与 upstream 为 0/0；复制后的 Git full fsck 已通过。

F 盘实际备份根为 `F:\puertorico\PuertoRicoArtifactBackup`。本次发现旧 `F:\PuertoRicoArtifactBackup` 不存在而上述目录已存在，因此重建旧地址的 junction；原 C 盘兼容入口仍可经该入口访问 F 盘。没有改写历史 manifest。

项目外的主实验资产 `D:\PuertoRicoArtifacts` 保留原位，仍与 F 备份位于不同物理磁盘。工作区迁移不等于对其另做迁移。

## 当前可恢复开发状态

上一轮 `E6_PUBLIC_ADVICE_SELECTION_01` 已完整完成，科学结论仍为 `ADVICE_SELECTION_NOT_ADMITTED`，详见 Report258；迁移不改变这一结论，也不晋级门控模型。

`E6_ADVICE_LABEL_PRECISION_01` 已停止，但原自动封存没有完成。旧控制状态最后仍是 `PRECISION_LABELS / dispatch_allowed=true`，这只是历史记录，不能作为当前继续执行的授权。独立核验 307 个已登记进程身份均已退出；没有修改旧状态或补造原时限内的封存。

新建的截止后抢救记录状态为 `INCOMPLETE_STOPPED_UNSEALED / dispatch_allowed=false`：

- 原始 D/F 797 个文件、84,474,023 字节逐文件 SHA256 一致，且两份文件不共用同一个文件身份。
- 86 对新增标签均通过原生监控及身份核验；172 条完整分支的 51,517 个保存动作由核心引擎独立回放，终局与标签一致。没有半对已提交标签。
- 前 14 个根的 6 对新增重复全部完整，第 15 个根的 repeat 2、3 已完成；最后未完成 ticket 为 `[14,4]`，缺失 `monitor_result.json`，不计入合格成果。
- 全部 100 个 ticket 中 99 个监控 PASS；最后一个不完整，保留原件。
- continuation 物理额度 172，qualification 60；正式 fit、evaluation、TEST 均为 0。
- 新标签固定目标 2,304 对，目前完成 86 对；尚欠 2,218 对。G8 尚未拟合，确认评测尚未进行。不能据此给出 G8 效果结论。
- 本次抢救审计新增策略调用、拟合、新游戏及效果统计聚合均为 0。原科学截止时间、种子、模型和冻结源码未改。

原实验执行源提交 `c698601af684f012916cba9747820d9440e298a4`；manifest `c52b8b3e1770449602cfa09f06e7e7cd20c7bb6fd29ad8028a4bbd6b927fbf58`；freeze `be763485e49aa7ba896917074fe643f9ae06354c1f74c5ba85a1a5208f9eb6d5`。

## 抢救证据

证据目录为 `F:\puertorico\migration-20261112`。`precision-salvage.json` 为独立核验结果，`precision-assets-sha256.json` 列出全部新实验资产 SHA，`salvage_precision.py` 为实际执行的审计源码。

`precision-emergency-witness.zip` 已核验全部 3,819 个成员，SHA256 为 `2f34fc47d96a3a4766e41e4a385cd970ef028052f71aa4859ac78f2fe6b4c727`。它包含原控制器/监督器记录和抢救证据，是截止后的保存归档，不冒充原实验科学 seal。

工作区文件清单、逐文件 SHA 和迁移日志分别见 `inventory.json`、`verified-files.jsonl`、`copy.log`。本次发现 305 个拒绝读取的目录，均在 `runs` 内；未接管 ACL，未把它们视为已成功复制，也不会删除其唯一原件。

## 后续工作边界

开发可从现有分支继续；如需继续科学实验，应以保留的完整前缀为输入，重新明确执行窗口、路径/资源保护线、额度及资格检查。不得直接重启已经过期的旧控制器，不修改旧 manifest 或把此次维护当成自动续训授权。先审阅恢复记录及 Prompt188、Report258、Report259。

旧根目录被进程占用，整体改名两次失败；当前账户也不具备文件符号链接权限。因此采用上述子目录联接和 Git 主工作树配置，保留四个根部文件（AGENTS.md、README.md、pyproject.toml、.gitignore）的兼容副本。后续代码和配置编辑统一使用 F:\puertorico，避免修改 D 根部的兼容副本。Git 的 extensions.worktreeConfig 已开启，core.worktree=F:/puertorico 仅写入主工作树的 .git/config.worktree，其他 15 个已有工作树仍使用其原目录。


## 最终迁移验收

可读取的 2,013,070 个文件、77,376,176,401 字节均完成 D/F 逐文件 SHA256 校验，失败数 0。源/目标文件集合一致，目录联接目标一致。

从原目录移除了 2,013,068 个已验证文件，逻辑字节 77,376,166,569。清理前 D 可用 30.191 GiB，清理后 99.662 GiB，观测净增加 69.471 GiB；这是净空间变化，不把逻辑字节等同于物理释放量。

305 个不可读取目录及 2 个校验后发生变化/不能安全删除的文件，保留在 `D:\spark\编程练习\波多黎各.migration-residual-20261112`，精确清单见 `cleanup.json`。未递归删除目录联接目标，未强制接管 ACL。

F 根目录和 D 兼容入口共用同一个 `.git` 身份。按 README 的 PYTHONPATH=src 约定，Python、PyTorch/CUDA 实际张量校验通过，独立 closeout 测试 13 项通过；这些是环境/工程验证，没有训练或新对局。所有已登记的额外 Git 工作树均可解析原 HEAD。`PuertoRicoArtifactBackup/` 和 `migration-*/` 已加入本地 `.git/info/exclude`，未将资产加入版本控制。

本次使用 Prompt188、Report258、Report259；新增 Prompt189、本 Report260，以及 `docs/workspace-recovery-state.md`。只提交本次文档，不纳入任务开始前 33 个未跟踪 Prompt；不合并 main，不创建/移动 Tag。Git 推送与最终 ahead/behind 另记录于迁移证据目录的 git-validation.json。

迁移后再次核验 512 个冻结源码文件均与原 freeze 一致，原实验全部登记进程仍退出；证据为 migration-20261112/post-migration-science-integrity.json。两项保留文件为旧 .git/config 与 .git/info/exclude：F 盘对应文件已按迁移加入主工作树配置及本地忽略规则，清理器因此保护保留旧版本。
