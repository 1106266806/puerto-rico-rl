# 通用策略四组实验：工程验收与启动交接

2026-11-05，北京时间。执行Prompt163及用户批准的Prompt164配对评测补充，实际GPT-6.1 Sol/xhigh单主。

## 已交付行为

MF/MS/TF/TS四组均从头训练，三种子、每模型96次更新，共1152次、2359296 learner微步；Evolver含局25%，动态池从更新33起使用自身32/48/64/80冻结快照。没有BC或教师代打，没有改规则、观察、动作与C1 PPO数学实现。

开发评测由7712补齐384局旧P sample/argmax配对评测，共8096局；条件保留测试3584局，原门槛不变。32局派发日程、四座位组绑定、实例独立RNG、代际不热换在途对局、组/种子隔离、每worker最多12份神经网络缓存已实现。科学数据通过不可变双副本事务发布，失败的孤立payload使用独立名字保留；按稳定收据链恢复，不按目录最新文件猜模型。

## 实际验收

- MF/MS/TF/TS各真实完整更新、采样137步中断、优化7步中断、从F盘恢复后下一完整更新对照：PASS。离散量一致、FP32维持atol=rtol=1e-5。
- 真实Transformer冻结对手的额外完整冷恢复：PASS。该用例的代际32是明确的工程构造，实际工程更新单独计数，不冒充生产32号模型。
- Mayor与仓储真实非零微动作游标的保存、F盘恢复及下一动作状态对照：PASS。
- Transformer、旧P、Evolver三类真实评测入口共12局、完整语义回放、原始分数/钱货并列顺序独立复算：PASS。使用Q种子域，不计入正式评测。
- Windows原生恢复/故障20项、通用实验回归10项、流式归档2项，共32个不同测试：PASS；重复运行不重复计算测试数。
- 定向Ruff及13个新源文件的限定范围mypy：PASS，不声称全仓库静态检查全绿。
- 11份工程/评测资源日志SHA链、连续序号、极值、持久样本数与末段SHA独立核对：PASS。首次失败资格仍保留，不因资源通过而称其计算通过。
- 新schema2真实启动恢复入口的12个fresh factory游标与文件绑定：PASS，全部updates=0、new_samples=0。此项是启动准入，不能冒充生产训练完成或未来更新恢复结论。

## 修复与历史保留

不可变证据与可变控制状态原先冲突，已改为保留每个不可变版本、原子更新仓库内权威指针。旧manifest与未派发的night01/night02准备记录保留，新执行计划只重绑同一原窗口与本地提交，不延长截止。

动态验收首次失败源于参考快照的partial列表被后续采样原地改变；已隔离参考副本，在新尝试目录复验通过，没有放宽比较标准。默认临时目录/硬链接权限错误在真实Windows权限下按原断言通过。输入库存限定原专家manifest列明的必需文件，不把运行生成的__pycache__误当冻结输入。上述失败和根因次数进入继承账本；未清零。

## 当前状态与监督

本报告签发时正式训练为0/1152、正式评测为0/8096；不报告任何模型强度结论。30分钟同聊天心跳11-6-08-30已配置，首次真实scheduled触发尚待观察。原生启动器将在真实Sol/xhigh触发凭证核验后自动派发唯一监督器；不以全量估时否决已授权计算。

本窗口北京时间2026-11-06：07:00停止新增修复/下载/模型修复请求；07:30科学计算停止；08:00报告；08:10写入/Git；08:20外部核验；08:30全部归属进程退出。健康无变化静默，失败/完成/需要操作时通知。科学完成后仍须封存、Git与独立退出证据再停止心跳。

权威控制信息通过scripts.generalist_ops.get读取；根目录保留的早期control/manifest.json不是当前权威修订。当前权威指针位于runs/engineering_validation/generalist_factorial_01/authority_*.json，所指科学元数据在D/F独立双副本中核SHA。

主资产D:/PuertoRicoArtifacts/EXPERT_POOL_GENERALIST_FACTORIAL_01；备份实际F:/PuertoRicoArtifactBackup/EXPERT_POOL_GENERALIST_FACTORIAL_01。主备是独立文件，已实际从F加载恢复；不声称D/F物理介质独立。模型、Adam、RNG及轨迹不因Git提交而获得远程备份。

## Git与归档

开发分支codex/next-generation-ai；代码阶段最后提交5029b5d，报告另行提交，实际最终执行commit、推送和ahead/behind以control/engineering_git.json为准。只Stage本任务文件，保留原33个未跟踪历史Prompt。main与Tag未修改，Merge由用户决定。

Prompt：prompts/prompt163_GENERALIST_FACTORIAL_IMPLEMENTATION.md；补充prompts/prompt164_GENERALIST_PAIRED_BASELINE_CORRECTION.md。本报告：reports/report228_GENERALIST_FACTORIAL_ENGINEERING_AND_START.md。协议：docs/generalist-factorial-protocol.md。
