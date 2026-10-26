# F55S训练后接续：输入缺失阻塞与安全交付

本轮未启动正式DEV、Q2、回放、统计或审计。科学状态为NOT_ASSESSED，效果保持SEALED。
用户已确认F36和F45两个旧工作树项目目录未移动且无备份；原方案要求的原件不能据此视为仍然存在。

## 保留与缺失

F55正式训练原收据仍为PASS：1,572,864样本／768更新；六路最终checkpoint重新核验SHA均匹配。
这不代表本轮完整继承准入通过。完整继承核验在读取必需的历史运行资产时真实失败，失败原件保留。

42项运行资产中17项原路径缺失，包括三个F36历史模型。原740702项历史保护清单中，
F36项目目录覆盖28510项，F45覆盖85403项，合计113913项；本轮没有缩减或重写清单。
配置和已提交报告可以找到同SHA副本；这不能补回缺失的模型、原始产物和完整历史审计证据。
没有通过重训、重分配种子、改阈值或签发新准入绕过缺失。

## 已完成的工程工作

新增独立接续候选：认证启动、明确输入输出路由、四座事务接续、原科学函数代码对象复用、
新截止与共享余量、夜间恢复请求/回执接口、准入拒绝和独立退出检查。旧冻结文件保持原字节身份。
最终candidate06有26项合同及真实进程回归PASS，formatter、Ruff、mypy均正常退出0。
真实回归覆盖正常完成、exit7、超时、foreign supervisor、重复启动、observer死亡回收及兄弟进程隔离。
本轮开发失败、超时和早期候选全部保留。对本轮已死预演锁先核验原生身份及退出、保全原字节，再移除活动锁名。

实验自身的固定策略instrument和完整修复闭环资格仍未完成；不能把组件测试当成完整生产资格。
新夜间账本未启动；旧两次修复及125.08038048632443秒记录保持不变。
新预算上限2轮／90分钟仅是已授权的新窗口配置，不是一次实际成功恢复的证明。

## 时间、版本与安全

新授权硬截止为2026-10-27 08:30北京时间；科学计算截止07:45、网络截止07:30。
中间阶段时间作为估计共享余量，剩余总时长预测本身不再提前终止；本轮停止原因是必需输入缺失。
没有创建正式生产驱动、正式准入或新quota请求；f39-f41与另外17个自动化保持暂停。
H保持推荐、F21保持默认，不做晋级，也不声称修复了未复现的退化。

完整退出检查覆盖旧F55S、nightprep及当前迁移三个工作树的runs联合，含本轮开发、fixture、bootstrap、
观察与写入进程、167个legacy身份和锁。交付前外部只读双快照已核13612个登记身份全部实际退出，
70个锁均可独占打开且字节未变；先前证明写入者亦实际退出。交付、Git和最终证明会产生新的登记身份，
因此正文保留safe_to_sleep=false，最终安全结论必须依赖这些后续写入者退出后的外部只读复核。

源码与本报告保存到codex/f55s-independent-migration开发分支；GitHub备份单独记录。
原44项raw/换行状态保留，不称工作区clean。不修改main、Tag或已发布历史，不自动合并。
模型和raw为本地SHA资产，不宣称得到GitHub模型备份。

Prompt归档：prompts/112_STAGE_F55S_POSTTRAIN_CONTINUATION_PROMPT.md。
原Report139—150保持只读，本报告按reports实际最大编号加一生成。

```json
{
  "protocol": "F55S_POSTTRAIN_CONTINUATION01",
  "status": "BLOCKED_MISSING_HISTORICAL_INPUTS",
  "scientific_status": "NOT_ASSESSED",
  "effects_status": "SEALED",
  "new_scientific_dispatch": false,
  "formal_retained_samples": 1572864,
  "formal_retained_updates": 768,
  "formal_result_sha256": "43EDB17D3F2ED9ACCBAB206CBC47DD2B9DB7C26D531C263F276407CE5D7FFD12",
  "six_retained_endpoint_sha256": {
    "s0R": "F91B72931F0C4F2B2D6B981C8654F0276C3449A2E35944CC3665A6A381A84786",
    "s0U": "A1993CE66B85B21C77160A3B58D5115A79B343B5C071A91B7AA989F9EFDB56E0",
    "s1R": "DE3537FB90AE447CBEF240F57E3214DCC261277EB6D1E15F214E53EFAB48C16E",
    "s1U": "E9381D1DC268C79DB10BE2A87CE1D98450740B9F819A69B04BAD6C85954D0979",
    "s2R": "1594BDF9F75EAF3115C9A7FEE3F1E02A422407FF7E65DD80C58E9EA64480EE5D",
    "s2U": "CF8F3205C8EBC27E6214838727947211E1E7BB025836E29BA47FA6C703CE3A27"
  },
  "missing_runtime_assets": 17,
  "missing_historical_scope_records": 113913,
  "historical_inventory_files": 740702,
  "historical_inventory_sha256": "E68CA60DE371AA84E056F4C95008B2702A202DD86B6CFBB15EEF76A659875AD0",
  "input_preflight_receipt": "C:\\Users\\Lenovo\\.codex\\worktrees\\f55s-independent-migration\\波多黎各\\runs\\engineering_validation\\stage_f55s_posttrain_continuation01\\input_preflight\\1793009244768936200.json",
  "input_preflight_sha256": "DB228BE5E2869A9B9CDA48339AB5E919A1DC605611A0C693220D6C857676C952",
  "candidate_source_sha256": "6F3C81A332C10D01E849B49A77907F7CFBC2DB0D52B04EAA99226B7977E7746E",
  "component_result_sha256": "52EA3A526528AAAD31A86880D1A15A5F3FA4A97ADE7183E4BAB41118A3B42EFB",
  "full_formal_inheritance_gate_passed": false,
  "full_historical_sha_passed": false,
  "instrument_qualified": false,
  "repair_bridge_qualified": false,
  "hard_deadline": 1793061000.0,
  "compute_finish_at": 1793058300.0,
  "new_window_repair_limit": {
    "attempts": 2,
    "seconds": 5400
  },
  "new_night_ledger_started": false,
  "old_repair_records_preserved": true,
  "safe_to_sleep": false,
  "requires_external_last_writer_exit": true,
  "promotion_status": "NOT_AUTHORIZED"
}
```
