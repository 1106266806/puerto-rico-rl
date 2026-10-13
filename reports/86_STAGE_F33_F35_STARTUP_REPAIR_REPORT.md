# F33–F35 启动接入修复

首个维护driver在G1之前因运行目录仍为stage_f34_frozen_state_rehearsal而退出。
保留execution_01的night_background_launch_intent、night_driver_native、stderr和startup_failure_audit，不覆盖、不删除。
修正独立入口的RUN_ROOT，新增入口目录一致性回归，并支持独立维护尝试目录execution_02。
本轮正式科学窗口仍为原T0=1791913468.107，D=1792195200；工程截止1791935068.107。
未开始完整G1，生产样本/游戏=0；完整G1工程修复机会未使用。
23项定向pytest PASS；全仓Ruff PASS；相关mypy/compile PASS；格式检查PASS。
完整G1尚待对新提交重新运行。本报告不代表G1/G5或科学效果通过。
待验源码JSON身份：3C42303EFD932A5EEAEE45F06C100BC2566BB317DD7C5278EB416095A530AEB4；执行依赖278。
main、Tag、H1未修改，原33个未跟踪文件保留。
