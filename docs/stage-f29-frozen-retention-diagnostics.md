# F29 冻结模型退化定位

F28父模型及六个正式终点，固定M2_SSS/X01/M1_RRR/D03、既有F28评测seed索引0/1，
56四座位分片、224局。重放必须与F28动作/RNG/终局/共有诊断完全一致；只有E被包装。
每个决策只调用一次原策略，复制实际可见观察与mask。所有权重只读，不作训练。

## 运行

实施时已创建manifest、窗口0001及独立watchdog。实际开始1791442327.3217432，
北京时间2026-10-08 14:52:07.322；16:20硬截止，15:50停派发，16:00游戏/前向结束，
16:10汇总验证结束，16:15网络停止。首次时钟不重置。

```powershell
python scripts/diagnose_stage_f29.py --mode preflight --workers 4 --stop-at 2026-10-08T16:20:00+08:00
# 准入PASS后显式暂存本轮文件、创建本地源码提交，然后：
python scripts/diagnose_stage_f29.py --mode all --workers 4
python scripts/diagnose_stage_f29.py --mode status
python scripts/diagnose_stage_f29.py --mode pause
```

status只读，pause不创建实验。preflight包含定向测试、静态检查、32局真实同/跨进程重放。
不替代全量G1/G5。源码准入后冻结；未知退出/提交冲突不自动重启。

## 存储和解释

分片目录只有commit.json存在且身份/文件SHA验证通过才是事实。rows.npz禁用pickle，
存可见观察、压缩合法mask、来源座位/局内编号/决策kind、七模型逐行诊断。
shard.json存原始任务绑定、真实终局和耗时；未提交残留隔离到orphans。
模型身份由F28正式清单及严格恢复加载器核验，父配置与低学习率配置分开加载。
参考Adam仅严格加载使用，不调用step；模型无梯度/eval。

主分析是父轨迹共同局面C/K逐行配对。其他来源轨迹分别报告，不能按步数跨轨迹配对。
按桌/来源/决策类型给样本等权及先逐局平均统计：KL、TV、动作改变、父动作概率、
父top2概率差、合法数、单合法数、动作计数、决策样本占比及总KL贡献。
缺少某kind输出null。两seed复用既有结果，仅描述，不作显著性或晋级判断。
案例每桌三条、每局最多一条，按三个K平均TV稳定排序；不称为致败动作。
F28各update遥测另外列出，不冒充本轮共同局面证据；不诊断梯度因果。

截止不足保存PARTIAL/ENGINEERING_CHECKPOINT，完整为DIAGNOSTIC_COMPLETE。
后续新窗口需用户提供新截止并明确恢复，旧任务与已提交事实不得重写。
Prompt68、Report72分别归档；源码与报告分别提交，权重/轨迹不进入Git。
普通push30秒最多一次重试；PUSH_PENDING不影响已授权计算。无自动续查。
