# Expert pool interface v1

实现范围为 EXPERT_POOL_P0P1_01；这是工程准入接口，不是新训练策略。

## 冻结策略

FrozenExpert(root, policy_id, seed, seat) 校验资产清单；reset(seed, seat) 重新建立座位状态。
act(observation, decision, legal_action_mask) 保持 Policy 协议；act_env(env) 是客户端便捷适配器。
F21 M 使用原 observation v2（447维）及 action schema 3；仅推理、不建 optimizer。进程内同身份的 M 共享只读模型。
Evolver act 接收绝对座位的规则可见结构视图；notify(state) 仅在客户端过滤视图后调用角色边界更新，隐藏牌堆和秘密对手VP不传入模型。
每个座位独立保存DNA阶段、VBA RNG、微动作队列、所属决策和可变全局/工作表。snapshot/restore 绑定策略、座位及资产清单SHA。
restore 后必须在对应的环境决策/微动作游标上消费。缺少状态或身份不符报错，不重新随机初始化冒充恢复。

## 新输入契约（opt-in）

expert-pool-observation-v1：encode(env, viewer) 返回 entities[192,32] float32、padding[192] bool、flat[6144] float32及 action_mask[3393] bool。
flat 为实体矩阵的精确展平，两者信息相同；规则可见字段保持原数值，不拟合归一化参数。
实体前4列是类型、相对所有者、规范对象索引和分块偏移，余28列为数值；无学习型编码、公开历史或隐藏状态。
类型1–12按模块KEYS登记公共数组；13为微动作类型/游标/前缀，14为决策种类/行动顺序，15为殖民者总量/已分配/剩余，16为完整分配目标身份/容量。
零填充只在padding=True处出现；超过192个实体明确拒绝。旧公共observation/action schema不变，不占用既有v3编号。

## 推理与执行

BatchInference.submit/flush 使用有界队列；满队列返回明确背压错误，空合法mask/非有限logits拒绝。每个调用者保管自己的环境及状态。
ReferenceNetwork 是一次性性能夹具：两层128 MLP或两层128/4heads/FFN256 Transformer、FP32、dropout0；不准入游戏策略池。
性能流水线以受验的12条完整轨迹控制动作，CPU进程真实推进规则/编码，通过容量4的IPC队列批量16交推理进程。
它测固定轨迹的端到端成本，不能当成训练吞吐或随机网络的策略强度。

## 实验入口

scripts/expert_pool_p0p1.py 作为既有 scripts/night_recovery.py schema2 的领域适配器。
正式阶段 random / baseline / performance，最多2个在途规则/专家对局；1/2/4 worker只用于已固定的性能矩阵。
逐单元提交主/备份数据和哈希收据，域状态索引供恢复/诊断读取。坏数据拒绝，只有缺少最终收据时可按原始双副本内容补全同一次发布。
未知退出由真实pending请求交Sol诊断；科学冻结依赖保持只读，普通工程修订使用已有规则重新验收/提交/冻结，不能热改数据语义。
新实验必须显式使用 basic-4p-v2；旧PPO检查点仍保持其原训练规则身份，不能为了新引擎改写权重文件的版本字段。
