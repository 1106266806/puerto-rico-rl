# 条件学习夜间监督接入：生产前实现

2026-11-03，Prompt157同一授权窗口，Sol6.1/xhigh单主。确认结果见Report219：
192根/960接续完整审计通过，R/J均准入；P/R/J三组学习manifest已登记，正式学习更新仍0。

接入现有scripts/night_recovery.py schema2真实引擎；新role_learn_supervise使用隔离函数
命名空间和子类处理有证据的ENGINEERING_REVISION_REQUIRED，不修改旧引擎或历史全局。
前置资格、生产pipeline分阶段，完整恢复凭证绑定具体task/stage/token及下一次真实worker。
worker再次核验恢复SHA、run/stage/cursor、已提交receipt链及完整预算，不能直接CLI绕过准入。

恢复器从独立备份实际冷加载完整BC或PPO状态、Adam及RNG/worker并比较；初次新工厂
明确从已核SHA的母体权重创建新Adam/环境，不冒充继承旧128次训练轨迹。
诊断只读，不生成缺失的镜像或更改科学状态；请求等待真实Sol/xhigh响应并核真实context来源。
无源码恢复与预生产工程修订分开；生产冻结依赖迁移、数值/状态不可信仍升级Astra。
07:00后不创建新修复/模型请求；原生进程、资源与全部退出截止保持原窗口。

31项接入/数据/原生进程预演通过，其中两个原schema2真实进程案例验证启动失败、
独立诊断、修复、本地提交和恢复；全部为合成工程夹具，没有科学对局或PPO。
随后29项最新适配器/数据检查通过；Ruff、定向mypy通过。
尚须从正式入口完成真实源模型、BC/PPO中断恢复及全部模式评测资格，不以合成预演替代。

原件：night_integration01.xml为24通过；02为受限硬链接权限导致2失败/24通过；
03在实际权限下31通过；04因测试参数night遮蔽模块导致3失败/26通过；05修正夹具后29通过。
均位于runs/engineering_validation/role_window_contracts，未删除失败XML或放宽生产标准。
沿用sandbox_hardlink_permission旧计数4，本轮受限权限重验失败一轮后记5；
新夹具根因按独立具体原因登记，原namespace/resource等历史次数不清零。
历史耗时缺少统一标量时保留原始账本并显式标未知；已知验收耗时另记，不声称旧耗时为0。

生产数据采集要求真实资格和initial全量预算；BC/PPO/正式评测还要求full_dataset预算。
预算不准入属于预登记停止分支，单独记录NOT_RUN_BUDGET，不缩规模、不冒充完成学习。
同聊天30分钟心跳已真实触发，监督配置继续有效；源模型及全部运行资产另行双副本保存。

本次只改新的学习代码和新适配器，确认137文件冻结闭包保持原样。
开发分支codex/next-generation-ai，保留原33个未跟踪Prompt；main/Tag不改。
Prompt继续沿用157；新增Report219确认科学结果与本Report220，最终Git/推送以实测回执为准。
