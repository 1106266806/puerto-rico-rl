# 持续选角与经济执行独立确认：规格交付

日期：2026-11-03。任务：EXPERT_POOL_ROLE_ECONOMY_CONFIRM_01。
状态：SPECIFICATION_ONLY / 本次规格交付完成；execution_ready=false。
实际上下文已核验GPT-6.1 Sol / xhigh，单主代理，无子代理。

## 本次实现

- 独立配置固定六DEV桌各32场景、192根、B/S/R/E/J五组960条正式接续。
- 新任务域和种子基数10000000，资格Q/正式P/焦点/对手/bootstrap域分别登记。
  完整计划含6资格根和192正式根，991个种子内部无碰撞，与上一轮种子交集为0。
- 保持DEV组合排序、座位i%4、组合floor((i+0.5)*N/32)、排列i%6与桌型轮转。
  T5仅E59/E469；测试从旧文件提取纯函数独立核对组合和credit对手种子语义。
- 绑定旧freeze02原始SHA、旧场景清单SHA、C1M128母体SHA及9个继承源码锚点。
  锚点核验通过不代表运行输入闭包或实际备份模型加载已完成。
- 新入口check只读检查；plan只输出完整JSON；run始终拒绝执行并返回2。
  scope=specification_only、window=null；篡改样本数、域、训练次数或开启runtime会被拒绝。
- 合成统计组件统一32场景配对块与10000次bootstrap，保持主五桌、去T6、T5和逐桌报告。
  实现持续相对单次、交互及J对B；区间下界>0/上界<0/触零或跨零按既定规则分类。
  联合复现同时要求交互与J对B为正，32块不拆成独立五臂样本。
- 完整192根验证拒绝旧任务、Q域、重复/缺失根、错误座位或缺臂；无全量不输出确认结论。

## 验证与限度

实际命令及结果：

```text
.venv/gpu/Scripts/python.exe -m pytest tests/training/test_role_economy_confirm.py -q --basetemp=runs/engineering_validation/expert_pool_role_economy_confirm_01/component-tests01 --tb=short
40 passed in 1.03s
ruff check scripts/role_economy_confirm.py tests/training/test_role_economy_confirm.py
All checks passed
ruff format --check scripts/role_economy_confirm.py tests/training/test_role_economy_confirm.py
2 files already formatted
mypy --follow-imports=silent scripts/role_economy_confirm.py
Success: no issues found in 1 source file
python scripts/role_economy_confirm.py check
PASS / 192 roots / 960 target continuations / 991 seeds
```

端到端规格smoke：两次真实CLI plan输出字节完全一致，run返回2，生产主备目录均未创建。
导入检查未加载Torch、NumPy或游戏引擎；NumPy仅在合成统计组件调用时加载。
独立逐次重采样复算验证非恒定32块区间；覆盖触零、反向区间和“只有交互正”的反例。

首次测试28通过、2失败、10临时目录错误：测试中list/tuple比较及AST注解命名空间缺Any，
默认临时目录不可访问。修正测试后第二次30通过、10错误，原因是显式basetemp父目录缺失。
创建仓库内工程父目录后40项全过，未修改科学参数或删除断言；失败摘要保留于工程凭证。

本次真实对局、资格接续、模型加载、监督训练和PPO更新均0。未创建心跳、原生监督或
生产冻结；没有新科学结果。真实typed恢复、隐藏隔离、双副本运行提交、回放与超时资格
仅已写入后续验收要求，本轮NOT_RUN，不能以本次40项合成测试替代。
完整终局分数/经济轨迹与独立排名重建的生产统计流水线仍须在后续运行实现中接线验收。

## 后续执行条件

按协议另定新窗口和硬截止，实现并通过真实运行资格、本地提交后冻结，再启动正式接续。
不得复用今天的旧lease；84分钟只是正式计算粗估，不含实现/资格/审计/交付。
沿用原资源限制、300秒事务、120秒回收及至少600秒终末复核；继承工程根因账本。
运行资产的主备路径仅登记，旧Probe源码、旧freeze/结果/终态均保持原样。

## 交付与Git

配置：configs/expert_pool_role_economy_confirm_01.json。
协议：docs/expert-pool-role-economy-confirm-protocol.md。
入口：scripts/role_economy_confirm.py；组件测试：tests/training/test_role_economy_confirm.py。

离线工程凭证位于runs/engineering_validation/expert_pool_role_economy_confirm_01/：
scenario_plan.json、specification_check.json、component_validation.json、runtime_refusal.txt。
它们不属于生产运行资产，不纳入Git，也不声称有GitHub资产备份。
配置SHA：2c26ff6645f6a5bd8385338d4948fbc8863557575b73850c7707cfe2927a955f。
计划SHA：a63fad0e762e27beda7bee4cd44610608af12267b6a8f7dbd8d39bb96754b12b。

开始分支codex/next-generation-ai，本地与上游起点d0de6d3；origin为用户已确认的
https://github.com/1106266806/puerto-rico-rl.git。开始已有33个未跟踪历史Prompt，全部保留。
本次只提交上述新文件及本Prompt/Report，不修改main/Tag；是否Merge由用户决定。
最终commit与远程推送状态以Git实测和最终回复为准，本报告不自证未来推送成功。

归档Prompt：prompts/prompt156_EXPERT_POOL_ROLE_ECONOMY_CONFIRM_SPECIFICATION.md，
原样保存本次用户批准文本。归档Report：reports/report216_EXPERT_POOL_ROLE_ECONOMY_CONFIRM_SPECIFICATION.md。
实际读取的历史依据：prompts/prompt154_EXPERT_POOL_ROLE_ECONOMY_PROBE_IMPLEMENTATION.md、
reports/report214_EXPERT_POOL_ROLE_ECONOMY_PROBE_FINAL_REPORT.md、
reports/report213_EXPERT_POOL_ROLE_RELIABILITY_FINAL_REPORT.md。
编号按旧NN和新promptNN/reportNN两种格式核定，未覆盖历史归档或建立根目录重复副本。
