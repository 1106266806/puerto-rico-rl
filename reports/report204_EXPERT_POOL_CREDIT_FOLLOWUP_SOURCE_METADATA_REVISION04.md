# 四组资格评测来源元数据修订04

2026-11-01约22:02，北京时间。EXPERT_POOL_CREDIT_FOLLOWUP_01，依据prompt149/report201及用户普通工程自主修复授权。此为工程进行中报告，生产尚未准入。

## 原因与影响

旧equivalence_C0S_argmax原生命令退出码1，closed确认全部Job人口退出。stderr为followup_work.evaluate写payload时的KeyError('C0S')：原manifest的sources有两训练接续组C0M/C1M，而F0资格还包括C0S/C1S。原source()已经正确通过旧loader加载C0S64号；错误只出在输出来源SHA查表。

失败发生在首个四座位块执行之后、事务发布之前，没有正式提交该块；不把其计算计入768局有效资格。原失败、日志及qualify03的NEEDS_DIAGNOSIS终态保留。没有观察到模型/规则/动作/数值接线异常，也没有修改manifest或FrozenExpert来绕过身份检查。

## 修订与验收

新增followup_equivalence.py，仅为隔离复制的evaluate函数提供四组只读来源视图。C0S/C1S64号由原receipt与主备checkpoint SHA核验后加入该局部字典；其他字段及C0M/C1M来源完全不变，原manifest不写回。模型加载、动作选择、RNG、编码、环境、replay和输出事务函数复用原字节码，不作全局热补丁。

新增followup_op04.py绑定父op03、精确停止prepare03收据、自身与包装层SHA。旧C0S argmax失败命令保留，新命令equivalence_C0S_argmax02重做原未提交块；其他七条未执行命令按原身份继续。域ready的隔离AST只改已失败命令的收据路径，并保留op03的fault_evaluation02路径，不能伪造旧accepted。

两项真实契约PASS：四组来源齐全、原manifest不变；ready明确引用新收据。Ruff和两个新模块有限范围mypy PASS。代码提交e6435cb，原307计算文件逐一核验不变，已有两臂恢复、八构造案例、worker/IPC/owner/监控故障资格继承，不重跑。

实际新入口已提交原C0S argmax T1/index0四座位块，含保存10.757秒；SHA5afafb6bd85b0bd73efe801b6d79a404a7ca36a4ff531f7f826ca20d7411e6e6。模型来源SHA合法，逐微动作与原轨迹、语义动作和终局hash精确一致。其余块仍在验证，不能据此称全部F0通过。

## 唯一活跃人口和连续执行

qualify04/identity.json线索PID28336/ticks134380152295160079；prepare04线索PID21328/ticks134380152821079329。旧commands111登记身份已同权限退出；prepare03仅等待且无子进程，已精确身份停止。数字仅作检索，每次重新核验PID/ticks。

当前入口仅followup_op04.py qualify/prepare/outer（outer04/controller04），不得恢复旧终态或另起driver。prepare04会立即检查qualify04终态，失败停止依赖并生成真实请求，避免只因监控journal PASS而误报健康。

首次真实Sol/xhigh定时触发已于2026-11-01T13:28:08.032Z验证；根heartbeat_trigger SHA2cd9e2ef0fc104afc4aadb15568bb140840f305f2d0cb69b9125295d5141cdca，主备齐备，不重写。它不替代F0域资格或生产准入。心跳credit仍每30分钟。

目标与窗口不变：完整F0→F1两模式256局→实测最大完整成本预算通过后C0M/C1M各新增64更新→四检查点两模式1024局新场景。F0仅工程；当前新增生产更新/F1/F3均为0。预算不足按原方案交付资格和诊断，不缩量延窗。

inherited_history04保留全部旧根因次数与耗时，新增qualification_source_registry两次实际尝试（原失败与新重验），没有清零。截止仍为2026-11-02北京07:00修复、07:30计算、08:00内容、08:10写入/Git、08:20外部只读、08:30全部退出。最终报告从205或下一可用编号归档，须实际核齐数据/恢复/双副本/Git和全部登记进程退出；本报告不是最终交付。
