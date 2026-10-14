# F33–F35 终局独立复核补充报告

状态：PASS。补充复核进程已实际退出，实验与历史归属进程无存活、无控制锁。科学结果仍采用 Report87；候选未自动部署，promotion_status=NOT_AUTHORIZED。

## 补充原因与执行边界

科学执行链已完成完整 G1/G5、正式训练、DEV、CONFIRM、独立统计审计和 Report87 交付。终局审阅发现两个维护检查缺口：

1. 原直接 postcheck 通过 fast_verify 复核终局文件绑定，未在 driver 实际退出之后重新逐文件读取历史产物。报告前的重型核验已完成，但本协议要求最后再做真实历史完整性复核。
2. 原 postcheck 截止线程调用 native.terminate(own)。该适配器明确拒绝终止自身，因此该线程路径不能作为自我回收证明。原 postcheck 本次正常退出，未触发超时；此问题属于维护路径缺口，不是科学计算或完整 G1 失败。

按已授权的终局维护范围，增加独立、被 Git 忽略的补充 helper，保持冻结科学源码、窗口 0001、T0、总截止、预算、选择标准及所有原凭证不变。没有重新训练、运行游戏、bootstrap 或机制计算，没有重开科学 controller，也没有使用工程重验机会。

实际执行 Prompt 继续采用 prompts/81_STAGE_F33_F35_NIGHT_EXECUTION_PROMPT.md；Report85/86/87 均保留。

## 维护工具与真实截止测试

- Helper：runs/engineering_validation/stage_f33_f35/execution_02/f35_terminal_history_postcheck.py。
- Helper SHA256：6C8EC687D4861D46CB67B56354A42DAB298F0B4725C2D2642BF1977EACACEE4F。
- 编译、Ruff、格式检查和 mypy：PASS。
- 使用持有且核验创建 ticks 的自身 Win32 句柄进行原生截止回收；截止线程随本进程退出，不增加外部 watcher。
- 独立 0.35 秒截止探针：真实退出码 124，探针 native PID 身份已消失；属于预期超时测试，不是工程或生产失败。
- 重型复核上限：900 秒，并受原 D−5min 限制。
- 实际重型复核：362.717362 秒，正常退出码 0；writer PID 32496、created_ticks 134364510835031540 已从 native 重新核验实际退出。

## 核验结果

- 165,565 个 F31、F31 后处理、F30R、F32 历史文件：文件集合、大小、mtime_ns 和重新读取的逐文件 SHA256 全部 PASS；核验前后元数据一致。
- 278 个冻结执行源码文件：逐文件 SHA256 PASS。
- 24 个冻结运行资产与全部 F21 初始模型/配置：SHA256 PASS。
- 原 terminal_verification、delivery_postcheck、report_generation、全部终局引用及完整更新曲线索引：绑定 PASS。
- 两次核验共覆盖相同的 6,472 个 native 创建身份记录：无存活，无控制锁。
- 原 postcheck writer、delivery writer、driver、工程 guardian、全窗口 guardian、正式 controller、worker、验证及维护进程均已退出。
- 本补充复核 writer 自身实际退出：PASS；仅在这一核验完成后才允许宣称 safe_to_sleep。

## 凭证位置与绑定

维护凭证目录：runs/engineering_validation/stage_f33_f35/execution_02/postcheck_supplement_01。

- helper_validation.json：静态检查与真实截止探针退出。
- history_postcheck_native.json：实际启动身份、原截止与 helper SHA。
- history_postcheck_result.json：重型核验结果，SHA256 DFC1B217AD922250DF70D27CC3BCFA2697E4B412F63F401D753EF1DA1DBCB140。
- history_postcheck_exit_check.json：writer 实际退出码 0 与 native 身份消失。
- 原 delivery_postcheck.json SHA256：5216D6096966AA64441DF680F01BAC26C215B9CF5E4880A8BEFB7F442AC903E1。
- 原 terminal_postcheck_result.json SHA256：F583A7C6429987A309FEA49C0E414C020CE2565E4E2E518ABBEC36ADB6570FDC。
- 原 terminal_verification.json SHA256：FC19104D57246B44047C9AC7F1883EAEB25558E77E1E445730396D4DF828E432。
- Report87 SHA256：3FEDF3D2D01F870E6CCA3FC0948115B56D47AC02A2CE3477FE07852625908C20。

实际补充接续配置来自 turn_context：gpt-6.1-sol / xhigh，turn_id 01a13a28-16ff-7fa2-b229-576391f17b55，时间 2026-10-14T11:24:28.350Z。

## 科学结论与保存范围

Report87 的完整科学结论未改变：F32 正式 s0U（H）在本轮独立确认中相对 F21 的原二十八桌平均名次增益为 0.23260788690476195，98又1/3% 区间 [0.20693824404761907, 0.2586495535714286]，全部保护线通过。推荐 H 进入人工复核。

B−C DEV 方法点估计为 0.03311011904761905，三个重复均为正，但描述性 95% 区间包含零；六个新终点都未通过完整固定模型保护线，因此 N 缺席。没有将固定候选通过等同于课程方法普遍有效。

科学报告已在提交 89ddddff05043443c1964bcfee55b94aeca19365 普通 push，远程提交已核验一致。此补充报告另行在原开发分支保存并普通备份，实际 commit 与远程状态见最终回复和本维护目录的 supplemental_delivery.json。维护 helper/凭证、模型、原始对局和曲线索引继续仅本地 Git 忽略保存，不能声称远程备份。

main、Tag、H1 均未修改；原 33 个历史未跟踪文件保留。全部十五个旧心跳继续 PAUSED，本轮心跳在最终归档及真实停机核验后暂停。关闭状态以 automation_update 和只读配置核验为准。
