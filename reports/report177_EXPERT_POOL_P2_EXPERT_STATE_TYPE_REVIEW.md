# P2 修订02：专家恢复类型不一致，升级 Astra 审查

日期：2026-10-31，北京时间。协议和窗口仍为EXPERT_POOL_P2_01原窗口。
实施依据prompt137、审查依据report175；前一工程里程碑见report176。

## 结论

**P2仍未生产准入，pilot/formal均未启动。当前停止依赖计算，状态NEEDS_ASTRA。**
此次触发的是专家完整恢复资格失败，不是79输入修订后的网络数值异常。
Sol没有放宽离散类型比较，也没有修改冻结Evolver或P0/P1恢复器。

用户批准的接续方案第3节要求：无法证明完整恢复、身份/科学语义或数值异常立即
升级Astra，不自动切模型。本回合已保存实际失败、恢复点和建议；后续不能仅将
类型检查改成Python的`0 == False`来放行。

## 已完成工作和边界

- 两臂G3固定工程种子集合rev02_full03：A/B各两个完整2048样本更新并双副本保存，
  旧进程全部退出后，从C盘备份重现下一完整批次和更新；完整样本、离散轨迹、
  model/Adam、父/worker RNG、环境及专家状态对照通过，FP32容差仍为1e-5。
- 全长更新及冷恢复的外部资源记录均PASS。A基线/冷恢复最低系统可用内存分别为
  6,727,258,112 / 6,741,344,256 B；B为6,703,046,656 / 6,498,963,456 B。
  都高于6 GiB；余量较窄，不能保证用户其他活动下永不触发暂停。
- A第一个完整单元含保存35.42秒；B为37.25秒，B第二个40.81秒。
  这些是工程夹具实测，不能代替真实pilot或正式训练吞吐估计。
- A首单元平均loss约0.0543，裁剪前梯度峰值60.53；B约-0.0108和1.60。
  最大输入已不含10**9。GPU peak allocated分别约177.9/812.7 MB。
- A在第137个采样barrier中断后，partial=137，已提交更新仍为0；关闭进程后
  从备份恢复，完成更新并与连续路径一致，独立回执PASS。
- A在第7个optimizer step中断已注入并保存完整rollout与更新前状态；冷恢复后
  模型和Adam的比较通过，但专家状态出现下述类型差异，故整个案例FAIL。
- 后续B采样中断、B优化中断以及最终入口进程/时钟/评测资格未继续执行。
  已准备的`qualify_p2_process_faults.py`仅为未验收夹具，不代表G4通过。
- 46项输入/调度/通知/事务/恢复比较回归与6项完整评测清单审计测试通过，Ruff通过。
  科学源码尚未签发生产冻结，未建立生产night_plan或控制器。

## 失败的具体证据

原始失败：
`runs/engineering_validation/expert_pool_p2_01/revision02/qualification/rev02_full03/A_update-resume/attempt01/command_44cc840562c045719c2ae948738727a3/stderr.log`。

断言位置：
`state/workers/0/lanes/1/bots/1/decoded/globals/blngame_over`。

对应已保存优化前恢复checkpoint SHA256：
`89818263878f01d15b012a8d234c1050b4cbfa93d63557c60e9c53501e9c6217`。
其主/备份在本轮资产根下`qualification/rev02_full03/optimization/`，通过原收据定位。

独立只读复核输出：
`runs/engineering_validation/expert_pool_p2_01/revision02/expert_restore_type_audit.json`。
复核没有执行game action、backward或optimizer。六个活动Evolver实例的同一全局字段
出现`int 0 → bool False`，涉及E6/E1973/E1996/E1910。

代码链：冻结`FrozenExpert.snapshot()`通过JSON导出VM值；`FrozenExpert.restore()`
调用Ref.set()；冻结runtime的Ref初始值可为整数0，而set会按声明kind进行coerce，
其中boolean变成bool。运行时`cstr(0)`与`cstr(False)`分别得到"0"和"False"。
这证明类型不是可以无条件丢弃的表示细节，但尚未证明本案例实际策略动作已不同。

此前普通冷恢复在后续游戏推进后通过，不能替代“完整rollout采完、优化中断、
专家尚未再次行动”的恢复资格。新测试覆盖到该边界才暴露问题。

## 建议 Astra 审查的有限修订

建议只在P2专用专家状态封装中新增**类型保真**codec，冻结专家和其资产原件保持不变。
必须覆盖全部标量、数组单元、worksheet cells，以及VBA Single等数值类型，不能只
对blngame_over做特判。保持原始值与类型，不调用会重新coerce的赋值路径改写它们。
RNG、阶段、队列、决策归属、calls/draws/iterations与实例隔离继续完整保存。

审查需回答：

1. P2外层类型保真保存/恢复是否属于保持冻结专家行为的有限工程修订；如何验证
   没有更改原专家的计算、规则或随机流。
2. 是否需要显式记录VBA Single/Double/Boolean/Integer/Variant原始类型，并对
   原始未赋值0和已赋值False分别往返验证；旧JSON状态是否存在不可逆类型损失。
3. 新codec应拒绝哪些旧P2工程checkpoint。不能对缺失类型信息的旧快照猜类型后
   宣称精确恢复。因pilot尚未开始，优先用新codec从头重做受影响工程资格。
4. 后续工程种子与尝试目录分离，继续使用rev02_full03既定种子标签；保存新尝试，
   不替换失败种子、不清零根因账本。

实施前先形成明确审查决定。通过后需要：原专家连续行动与新封装保存/恢复的对照、
四座位、Mayor/仓储micro、不同Evolver阶段、未赋值/已赋值VM单元、全部RNG和
受控下一动作/语义轨迹；再重跑两臂全长、冷恢复、partial及优化中断案例。
离散值和类型精确，FP32保留既有1e-5，不通过归一化或删除断言过关。

## 原始身份、账本与安全

原manifest SHA385a92786c2b6ddc46fd61bdce5b1a2f3f3ca8473d92df3642db84e611e684c5、
旧审查阻断、旧probe/full01、P0/P1专家资产和历史终态不改写。
本轮新问题单独登记expert_state_type_restoration，首次实际失败1次，重大影响待审；
不把此前已修复的pickle字节布局比较问题混为同一根因来掩盖实际类型差异。

同根因次数和耗时继续继承；本报告不返还预算，不延长窗口。所有当前工程Job和
实际PID/ticks退出由独立同权限核验；本回合最终回执记录校验结果。失败现场、完整
恢复资产、源码及关键原始日志按单次规范字节复制到既有主/备份根，不依赖Git保存权重。

代码基线da020a1已推送至origin/codex/night-auto-recovery；后续本报告和夹具的提交
另记。不修改main、Tag或专家，不启动pilot/formal。任务心跳将改为只读等待审查，
不自动切换模型或重复派发失败案例。
