# F46 08:30提前收尾保护记录

状态：ARMED，执行结果待外部退出核验，尚未宣布F46 COMPLETE。

原实施提交b3c8464455673888c5dd7ba92d6d8c5bb208cdf5及484源码依赖、13输入绑定保持不变。原冻结清单SHA：7EAE6BC823CD30375D27CD9AD537121D73B01287A746A5136DD0F411E02B23EF。

G1十二命令PASS，1134 pytest通过；CAL640局PASS，702.1255881786346秒。原一次预算已准入，正式6400局继续执行；新用户硬截止优先于其较晚lease。冻结预算不作重新估算。最近正式准入额度41%，已停止可选开发；本次工作仅为必要安全保护。

有效硬截止为2026-10-20 08:30北京时间；07:15计算截止，07:45与08:00独立回收，保护08:05原生自截止，08:10聊天侧核验。原窗口和manifest仍保留原12:00以保存历史，不能将其误当有效截止。

原生新增保护PID 42428，创建ticks 134369020595450608；启动工具退出后仍MATCHING_ALIVE，stderr为空。三个原监督进程的持有句柄和私有Job成员核验已通过。自身退出尚未由外部证明。

保护源码SHA：1C8605E894A14704F171E48D24896239CB25286DBAB3014FA589CCD5971108E1；policy_v2 SHA：AEAB969F5447671C4BA1695EA2EA7905DAF1F26B37A9D5DD2D0FCB45FFD3B368。实际ignored执行副本与Git备份字节一致。原生定时终止及错误创建时间拒绝测试通过；首轮嵌套Job断言失败原件保留，未计PASS；独立第二轮核验运行中父进程加入Job、后续嵌套子Job成员关系，并以持有句柄等待确认父子实际退出，PASS。实际Job绑定后保留证据，不声称当前已安全退出。

新增保护为单独补充登记，旧observer原生集合不包括此仍在运行的独立保护。最终外部核验必须将原登记集合与补充保护身份合并，所有身份均实际退出、无UNKNOWN并核验交付内容后，才可safe_to_sleep。若被提前中断，则准确报告科学执行不完整，安全回收不能将失败变成PASS。

Windows Job行为依据：[AssignProcessToJobObject](https://learn.microsoft.com/en-us/windows/win32/api/jobapi2/nf-jobapi2-assignprocesstojobobject)、[Nested Jobs](https://learn.microsoft.com/en-us/windows/win32/procthread/nested-jobs)。实际环境通过独立物理验证。

未修改main、Tag、原冻结执行源码、旧checkout、原33文件或用户服务。未新增Push；沿用本轮最多两次普通Push限制。
