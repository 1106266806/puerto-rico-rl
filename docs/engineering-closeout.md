# 可复用工程收尾与受约束修订

本流程用于后续明确授权的作业。旧实验的源码清单、失败终态、窗口、科学结果和Report156保持原件。
入口为仓库根目录的`python -X utf8 -B -m experiment_ops`；不加载PyTorch，不提供训练或模型服务。
规范、组件资格、真实主聊天Sol资格和具体实验生产资格分别记录。

## 显式清单与状态

`closeout`的清单schema为1，所有动作均要求`--manifest PATH --sha256 LITERAL`。
必需字段：`operation_id`、绝对`repository/evidence_root/primary_root/backup_root`、
`source_files`、`artifacts`、`statuses`、`scope_roots`、`locks`、`window`。
两个交付根必须独立且互不嵌套，不从OPS01/OPS02环境变量猜默认实验。

- `source_files`逐项为`{path, sha256}`，包含本工具实际依赖、原科学冻结清单及原验收凭证。
- `artifacts`逐项为`{id, kind, source, sha256, relative}`；id及最终目标必须唯一。
  `aggregate`按登记相对路径复制；`transaction`另要求精确`identity`，源必须是原`receipt.json`。
  事务payload逐项按receipt SHA核验；备份receipt位置固定为
  `<backup>/<事务目录>/receipts/<原receipt文件SHA>.json`。
- `statuses.scientific/execution`来自已验证的原凭证，不因文件复制成功推导科学PASS。
- `scope_roots`覆盖全部旧/新计算、测试、修复、bootstrap、Git、observer和最后writer登记根。
  归档登记根`runs/engineering_validation/experiment_ops_archives`也应纳入。
- `locks`逐项`{path, sha256}`；只作不阻塞的原生锁探测，前后字节不变。
- `window`登记network_end、compute_end、content_end、writer_end、observer_end、hard_end六个绝对Unix秒。
  派发同时受wall与monotonic约束，回拨不返还单元时长；单命令最多900秒，初始化取最多300秒。

## 收尾入口

```text
python -X utf8 -B -m experiment_ops closeout inspect --manifest M --sha256 SHA
python -X utf8 -B -m experiment_ops closeout seal --manifest M --sha256 SHA
python -X utf8 -B -m experiment_ops closeout verify-exit --manifest M --sha256 SHA
```

`inspect`严格只读，逐项核实际字节、源身份、目标及独立文件。缺备份返回NEEDS_SEAL/退出2；
错SHA、身份、非普通文件、路径越界及冲突均拒绝。没有重跑科学比较、对局、回放或bootstrap的路径。

`seal`先核全部源，再原子发布主副本和备份，最后核验并发布不可变seal_receipt及其两个副本。
已完成同内容可重复调用；不同内容拒绝，不能覆盖旧失败。源写入或复制失败留下临时文件供诊断，
临时文件不算已提交产物。交付复制独立文件，不声称C/D物理设备独立或GitHub保存了模型/raw。

归档入口使用相同manifest，再加`--kind prompts|reports --title UPPER_NAME --content PATH
--content-sha256 SHA`。全局登记根原子预留最大号加一；中断的号不返还，同operation_id恢复原路径。
同一operation_id并发持锁者被拒绝，调用者待其退出后可幂等重试；不同归档者不得共用编号。
Prompt和Report使用各自序列，不提交登记临时文件、不移动AGENTS.md、不删除用户原有Prompt。

`verify-exit`在writer退出后的独立工具调用运行，严格不登记自身、不写文件。
双Nt全主机快照须含PID4并与自身GetProcessTimes一致；ticks始终为Python整数或字符串。
缺失scope、空清单、损坏登记、在核验期间新增身份、存活身份、UNKNOWN或持锁均不能完成。
`native/closed.json`按Job关闭收据核验，不作为PID登记。负例测试留下的无效身份输入须在
`nonprocess_test_inputs`中逐文件登记path/sha256、kind=INVALID_REGISTRATION_FIXTURE、
test_receipt/test_sha256/test_node，并核验该JUnit节点实际passed；没有这些凭证仍拒绝。
合法PID/ticks身份禁止登记成测试输入；这不是进程排除或存活UNKNOWN豁免。
PID被复用与同身份存活分开计数。只有进程退出项PASS不代表全部交付完成：还须inspect、
备份、Git和原验收各自通过，并由宿主确认只读见证工具实际退出。
writer发布的收据保持PENDING_EXTERNAL_EXIT；不再写一个声称“自己已经退出”的文件。
最终工具输出和宿主退出码构成独立最后一环，避免无限增加证明writer。

## 普通工程修订入口

`revision start|pending|claim|respond|advance`均要求`--spec PATH --sha256 SHA --root ROOT`。
start/advance属于唯一控制器，claim/respond由本聊天Sol主代理执行；pending严格只读。
start捕获原入口gate的真实非零和已关闭Job，随后生成diagnose请求，不会因尚未进入旧适配器而漏接。
没有代理响应时保持PENDING_AGENT；组件不是LLM客户端，不创建心跳、子代理或付费模型请求。

spec须先完成独立审查：

- `impact=ENGINEERING`、isolation_reviewed、isolation_reason、绑定SHA的PASS isolation_evidence；
  这些是审查输入，不能仅凭文件名或布尔值声称所有实验均不会训偏。
- 精确allowed_files、全部protected_files（含原验证器和计算依赖）、scientific_parameters；
  完整state_roots、resume及committed_units的原始路径和SHA。
- 稳定issue_id/issue_definition、绑定SHA的inherited_history，以及原gate/validate/continue的argv向量。
  原历史为attempts_by_issue、definitions、repair_intervals，跨修订继承且重叠区间只计一次。
- 当前作业的原截止和完整恢复资格。生产实验还须证明状态根枚举完整、真实模型/Adam/全部RNG、
  活动环境/游标/计数及下一批/更新等价；本次整数夹具不能替代这些实验自身资格。

主聊天先claim，再读原stderr/stdout、closed和恢复证据；diagnose不能编辑。
每次claim/respond读取本聊天完整有界16MiB二进制尾部，要求真实gpt-6.1-sol/xhigh，
service_tier缺省仅按默认解释。repair必须在claim后实际编辑限定文件，响应后候选漂移拒绝。
只有控制器运行原验证器和原入口、选择性Git提交、逐blob核实际字节、冻结新执行身份并调用continue。
continue消费原恢复点、跳过已提交事务；不得把已提交科学状态作为可改输出。
本组件不推送控制仓库、不更改remote；项目最终普通push由交付流程独立有界记录。

同根因最多十轮，第十次通过可继续；第十次失败升级，不能执行第十一次。
不同根因总数没有统一上限，90分钟只提示时间风险；修复耗时保留诊断/等待边界，不能冒称全部操作耗时。
账本返回time_risk_90min供主代理提示，终态不会重新发出尚未回答的旧请求。
重大、数值、科学、身份或安全不明立即保全并交Astra；不自动切模型。
原白名单漏项的普通工程问题可由Sol建立新限定修订，重验提交冻结后继续；旧终态不重开。
允许修订不等于热改运行中的冻结源码，也不允许隐藏必需依赖、放宽验证、改种子/样本或科学参数。

## 本轮资格与使用限制

真实夹具复现父目录含rehearsal01/02子仓库的库存异常：实际Sol只读诊断、两次实际编辑，
首个资格负候选被原验证器拒绝，完整候选由控制器提交并从4接续到8，前4单元不重算。
本轮新科学更新/样本/对局均0。普通生产修复应直接提交最佳候选，不故意重复资格负候选。
旧OPS02/F55账本不因夹具成功改变；真实自然故障解决率与计划夹具单独统计。

本任务窗口：2026-10-29北京时间07:30停止新网络/模型请求、07:45停止工程计算、
08:00内容、08:10writer、08:20外部核验目标，08:30全部归属原生进程退出，不延长。
未来任务必须提供自己的新授权窗口；没有默认恢复旧训练或启动下一轮的行为。
