# P2 JSON日程验收隔离修订05

继续prompt139与报告178授权，Sol/xhigh单主代理。七专家、输入、网络、PPO、
已提交样本、评测清单和11月2日绝对截止保持不变。本修订只接续验收与收尾，
不派发learner采样、优化、额外评测或新的正式训练。

## 故障与独立依据

两臂pilot均已提交64更新、131072 transitions；DEV各288局。修订04控制器在
budget阶段调用原领域审计时失败：冻结日程函数返回opponents tuple，而评测JSON
读取为list，Python直接比较不相等。独立执行冻结函数的原AST并逐项核对全部576局，
只有这项表示差异；原比较576次均失败，规范JSON内容576次均相等。主备SHA一致。
证据为revision05/diagnostic_proof05.json；没有换种子、改日程或重算对局。

scripts/p2_json_validation.py在独立验收进程中保留原审计函数，仅把预期日程的
opponents tuple显式表示为JSON数组，并增加完整规范字节比较，拒绝整数/布尔、
seed、seat、episode、对手排列及多余字段差异。原排名、胜率、replay、分数等
断言继续执行。原653个冻结文件不修改；训练、环境、采样器及模型代码不接入此修订。
新入口只接受validate、budget、非正式summary；没有训练/评测派发分支。

16项专项检查通过，包括原失败表示、八类日程/类型反例、六类原审计反例，以及
资源采样在监控返回前已落盘的检查；Ruff通过。真实入口验收另留运行收据，
本报告与单元测试本身不替代其结果。本地提交与独立closure_binding05冻结后才能调用。

## 停止与资源证据缺口

旧外层51776/134379284476942382在等待诊断时按精确身份停止，1676个登记身份
已同权限核验退出，survivors与unknown均空。operator_stop04/operator_exit04及
原诊断请求、失败stderr保持原件；旧控制器不重启，由新收据解释接续。

停止方式存在工程失误：旧外层监控仅在finally汇总落盘，直接终止使本轮外层连续
采样未发布。各命令内部与原生入口资源记录、检查点、日程和全部生产事务仍完整；
但不能由这些记录推定包含两层监督器的整轮峰值。因此整轮外层连续资源证据明确
标记MISSING，不补造PASS，不以历史资格峰值替代。新验收入口逐样本fsync并保留
原始JSONL，资源越线通知原生预算关闭Job；它只能证明本次验收，不能补齐旧时间段。

## 继承、预算与结论边界

继承全部既有次数与耗时，resource_envelope仍为10，未出现新的实际资源越线，
不冒充第11轮资源重启。JSON日程验证边界记独立根因第1轮；外层最终落盘缺口
记独立监控持久性根因第1轮，定义和原证据绑定于inherited_history11.json。
旧失败、审查阻断、manifest、execution与production_admission不重写。

后续先用新验收层通过原pilot领域检查，再运行原冻结budget函数，保留完整单元
最大耗时、1.5风险系数与两小时预留。如果预算不足，按原计划输出FORMAL_NOT_STARTED；
如果意外通过，也不能据此忽略外层资源证据缺口或自动启动正式阶段。
只交付完整pilot与真实恢复位置，不发布架构胜负结论，不更改Web/main/Tag。

当前分支codex/night-auto-recovery；本修订只提交新验收入口、专项测试及本报告。
原33个未跟踪Prompt不纳入提交；本地与远程状态由最终报告另列。

使用Prompt：prompts/prompt139_EXPERT_POOL_P2_TYPED_STATE_CONTINUATION.md。
