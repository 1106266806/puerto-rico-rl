# 旧P目标对照：工程验收与启动交接



2026-11-06，北京时间。用户明确PLEASE IMPLEMENT授权，实际GPT-6.1 Sol/xhigh，单主代理。

任务EXPERT_POOL_OBJECTIVE_REFINEMENT_01。实现与工程资格已完成；本报告签发时正式生产为0/1152次更新、0/2359296微步、0/7040开发评测。唯一隐藏launcher已运行，等待本聊天真实scheduled heartbeat后自动进入schema2监督生产；不能把心跳配置或手动检查声称为真实触发。



## 固定实验



A/B/C各三个旧P父模型，MLP，空Adam和新环境/随机流，各128次2048微步。A原terminal_rank/gamma.99；B原奖励/gamma1；C额外.1*tanh((终局自身分-平均对手分)/20)，gamma1；lambda.95且内部微步不衰减。其余PPO数学和固定32局对手日程保持。无新快照、BC、搜索或课程。

中期64仅诊断576局；128终点主评4928局，sample/argmax1536局，开发总7040；3584 TEST只有通过冻结准入才运行。三父模型共享更早母体，不能冒充独立从零训练重复。



## 实际验收



- 57项不同组件/恢复/原生进程测试通过；修复后的相关5项目标测试复验通过，不重复累加测试数。定向Ruff全部objective文件通过，mypy限定objective_spec.py与objective_diagnostics.py两文件通过，不声称全仓库静态检查。

- A/B/C分别真实完整更新，采样137屏障和优化7步中断，从F冷恢复后的下一完整更新对照均PASS；离散精确、FP32 atol=rtol=1e-5。三个目标资格各5次完整工程更新。

- A原始PPO路径与目标适配路径完整更新等价PASS；分类/梯度诊断开关完整权重、Adam、全部RNG及worker状态不变PASS。该部分另3次完整工程更新。

- 九个起点均为对应旧P权重，Adam空、环境/RNG新建且配对；已从F盘实际运行正式schema2恢复适配器核验九个游标，全部updates=0、added_samples=0。此零更新核验不冒充未来PPO更新证明。

- 真实Mayor和仓储非零微动作游标保存/F恢复/下一动作状态对照PASS；对手秘密VP和隐藏牌堆扰动隔离PASS；原生超时子树退出和重复控制器拒绝PASS。

- 新评测入口的P0/E6/Strategic各四座位，共12局工程评测，语义回放、终局hash和独立计分/并列复算PASS，均使用Q域，不计正式局数。

- 工程资格完整更新合计18次/36864 learner微步；部分优化故障额外执行的7步与回滚保留在原日志，不算完整生产更新。

- 三条资格外层资源链和一条启动恢复资源链核SHA与连续序号PASS，原6GiB整树/6GiB系统余量、CUDA及C/D/F磁盘保护线未放宽。启动适配器资源链3305个样本。120个资格进程登记身份在launcher启动前双快照外部退出核验PASS；launcher和后续生产仍存活或待派发，不能称全轮已退出。



## 修复与原件保留



首次组件回归因默认临时目录权限错误失败；换用新的项目专用测试目录，以原断言通过57项。首次格式/导入/类型问题均在计算资格前修复，未放宽检查。

第一项运行故障：函数绑定保留了旧PRIMARY默认参数，导致新freeze未生成；修复新函数默认参数，旧函数未变。第二项运行故障：附加资格入口误写1200秒，被原900秒工程上限拒绝，未执行附加更新；改回900秒后通过。两次原始失败、资源链、根因累计次数仍保留control/engineering_failures及继承账本，不改名清零。

control/seeds.json继承的recipe展示仍含96更新/four-arm旧文字；数值种子与执行128更新/三目标日程正确且2381个声明标签通过碰撞检查。control/seed_recipe_annotation.json明确更正显示上界262148及三目标配对说明，不改旧清单或种子数值。



## 执行与备份



主资产：D:\PuertoRicoArtifacts\EXPERT_POOL_OBJECTIVE_REFINEMENT_01；实际独立文件备份：F:\PuertoRicoArtifactBackup\EXPERT_POOL_OBJECTIVE_REFINEMENT_01。父模型SHA来自上一轮封存registry，逐文件核主备并已实际从F加载。模型、Adam、RNG和在途状态不因Git得到远程备份，不声称D/F必在不同物理介质。

科学冻结提交67da03f；执行源码与目标配置已本地提交。监督计划night02/plan.json及其SHA通过既有schema2加载器，完整启动恢复适配器已实际核验。心跳p-11-9-08-30已配置ACTIVE、每30分钟；首次真实触发和正式首更新尚待留证。



按上一轮实测，初步预计24-32小时，不含资格外额外故障；若触发TEST约28-37小时。新诊断/恢复开销须以正式首批更新校正；估时不是启动否决门槛。

北京时间2026-11-09：07:00修复、07:30科学、08:00报告、08:10常规写入/Git、08:20外部核验、08:30全部归属退出。科学完成后仍需最终报告、D/F逐文件清单/控制封存、Git和最后writer退出后的独立外部证据再删心跳。



## Git与归档



分支codex/next-generation-ai；origin=https://github.com/1106266806/puerto-rico-rl.git。已创建c1a3de4、18d6f05、22df131、67da03f；本报告另行提交，最终正常push及ahead/behind见control/engineering_git.json和聊天回执。

保留原33个未跟踪历史Prompt，不混入本轮提交。未改main、未建或移动Tag、未自动部署；Merge由用户决定。

归档：prompts/prompt166_OBJECTIVE_REFINEMENT_IMPLEMENTATION.md；reports/report231_OBJECTIVE_READONLY_DIAGNOSTIC.md与evidence/report231_objective_readonly_diagnostics.json；本报告report232_OBJECTIVE_REFINEMENT_ENGINEERING_AND_START.md；协议docs/objective-refinement-protocol.md。
