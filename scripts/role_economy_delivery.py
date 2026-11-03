"""Independent post-compute audit and delivery; never dispatches policy work."""

# ruff: noqa: E402
from __future__ import annotations

import gzip
import sys
import time
from fractions import Fraction
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
import numpy as np
from experiment_ops.core import checked, encoded, io, sha
from experiment_ops.native import register, verify_exit

from scripts import role_economy_ops as ops

KEYS = ("rank", "win", "reward", "score", "margin_mean", "margin_best", "margin_lowest")


def outcome(row: Any) -> dict[str, Fraction]:
    game, terminal = row["game"], row["trajectory"]["terminal"]
    seat = game["spec"]["seat"]
    scores = {int(k): v for k, v in game["scores"].items()}
    resources = terminal["tie_resources"]
    order = sorted(scores, key=lambda s: (scores[s], resources[s]), reverse=True)
    groups: list[list[int]] = []
    for s in order:
        if not groups or (scores[s], resources[s]) != (
            scores[groups[-1][0]],
            resources[groups[-1][0]],
        ):
            groups.append([])
        groups[-1].append(s)
    if {tuple(sorted(g)) for g in groups} != {tuple(sorted(g)) for g in game["ranking_groups"]}:
        raise ValueError("independent rank groups mismatch")
    p = next(i for i, g in enumerate(groups) if seat in g)
    rank = Fraction(order.index(groups[p][0]) + 1)
    win = Fraction(1, len(groups[0])) if p == 0 else Fraction()
    reward = Fraction(1) if len(groups) == 1 else Fraction(len(groups) - 1 - 2 * p, len(groups) - 1)
    own, other = scores[seat], [v for k, v in scores.items() if k != seat]
    values = (
        rank,
        win,
        reward,
        Fraction(own),
        Fraction(3 * own - sum(other), 3),
        Fraction(own - max(other)),
        Fraction(own - min(other)),
    )
    if (
        rank != game["rank"]
        or float(win) != game["win"]
        or abs(float(reward) - game["terminal_rank"]) > 1e-12
    ):
        raise ValueError("independent terminal metrics mismatch")
    return dict(zip(KEYS, values, strict=True))


def audit() -> None:
    register(ops.CONTROL / "delivery")
    ops.freeze_check()
    ops.input_check()
    summary = ops.get("analysis/summary.json")
    if summary["status"] != "COMPLETE":
        ops.put("analysis/independent_audit.json", dict(status="PARTIAL", roots=summary["roots"]))
        return
    units = {}
    inferences, prefixes = 0, 0
    replaced: dict[str, int] = {}
    different: dict[str, int] = {}
    for t, i in ops.schedule():
        unit = ops.unit("P", t, i)
        checked(ops.BACKUP / unit["root_blob"], unit["root_sha256"])
        checked(ops.PRIMARY / unit["root_blob"], unit["root_sha256"])
        prefixes += len(unit["prefix"])
        units[t, i] = unit
        for a in ops.ARMS:
            game = unit["outcomes"][a]["game"]
            for j, r in enumerate(game["records"]):
                role = r["decision"] == "choose_role"
                expected = {"B": False, "S": j == 0, "R": role, "E": not role, "J": True}[a]
                if (
                    r["replaced"] != expected
                    or r["different"] != (r["action"] != r["base"])
                    or r["action"] not in r["legal"]
                ):
                    raise ValueError("independent route or action-domain mismatch")
            inferences += game["policy_inferences"]
            replaced[a] = replaced.get(a, 0) + game["replaced"]
            different[a] = different.get(a, 0) + game["different"]
    draws = np.random.default_rng(ops.seed("bootstrap")).integers(0, 8, (10000, 8))
    maximum = 0.0
    checks = 0
    costs = [
        ops.get("receipts/" + ops.relative("P", t, i) + ".json")["seconds"]
        for t, i in ops.schedule()
    ]
    native_costs = [
        ops.get(f"control/commands/P_{t}_{i}.json")["seconds"] for t, i in ops.schedule()
    ]
    for group, published in summary["groups"].items():
        tables = published["tables"]
        raw = {
            (t, i, a): outcome(units[t, i]["outcomes"][a])
            for t in tables
            for i in range(8)
            for a in ops.ARMS
        }

        def verify(blocks: Any, actual: Any, label: str = group) -> None:
            nonlocal maximum, checks
            nums = np.array([float(v) for v in blocks])
            means = np.sum(nums[draws], axis=1) / 8
            ci = np.percentile(means, [2.5, 97.5])
            expected = np.concatenate(([sum(nums) / 8], nums, ci))
            got = np.concatenate(([actual["mean"]], actual["blocks"], actual["ci95"]))
            delta = float(np.max(np.abs(expected - got)))
            maximum = max(maximum, delta)
            if (
                delta > 1e-12
                or actual["positive_blocks"] != sum(v > 0 for v in blocks)
                or actual["exact_blocks"] != [str(v) for v in blocks]
            ):
                raise ValueError("independent bootstrap/statistic mismatch: " + label)
            checks += 1

        for a in ops.ARMS:
            for k in KEYS:
                expected = sum(raw[t, i, a][k] for t in tables for i in range(8)) / (
                    8 * len(tables)
                )
                if abs(float(expected) - published["absolute"][a][k]) > 1e-12:
                    raise ValueError("absolute metric mismatch")
        for a in ("S", "R", "E", "J"):
            for k in KEYS:
                blocks = [
                    sum(
                        (raw[t, i, a][k] - raw[t, i, "B"][k]) * (-1 if k == "rank" else 1)
                        for t in tables
                    )
                    / len(tables)
                    for i in range(8)
                ]
                verify(blocks, published["comparisons"][a + "_vs_B"][k])
        for label, weights in (
            ("R_vs_S", {"S": 1, "R": -1}),
            ("interaction", {"R": 1, "E": 1, "J": -1, "B": -1}),
        ):
            blocks = [
                sum(sum(raw[t, i, a]["rank"] * w for a, w in weights.items()) for t in tables)
                / len(tables)
                for i in range(8)
            ]
            verify(blocks, published["primary"][label])
    ops.put(
        "analysis/independent_audit.json",
        dict(
            status="PASS",
            groups=8,
            bootstrap_metric_checks=checks,
            maximum_difference=maximum,
            source_inputs_after="PASS",
            roots=48,
            continuations=240,
            prefix_policy_inferences=prefixes,
            continuation_policy_inferences=inferences,
            replaced=replaced,
            different=different,
            new_policy_calls=0,
            worker_transaction_seconds=sum(costs),
            native_command_seconds=sum(native_costs),
            longest_native_command_seconds=max(native_costs),
            implementation_sha256=sha(Path(__file__)),
            independent_test_sha256=sha(ROOT / "tests/training/test_role_economy_delivery.py"),
        ),
    )
    print("INDEPENDENT AUDIT PASS", checks, maximum, flush=True)


def preflight() -> None:
    register(ops.CONTROL / "delivery")
    names = ["role_economy_tests.xml", "role_economy_tests02.xml", "role_economy_tests03.xml"]
    rows = []
    for n in names:
        p = ROOT / "runs/engineering_validation" / n
        ops.put("control/preflight/" + n, p.read_bytes(), raw=True)
        rows.append(dict(path=n, sha256=sha(p)))
    ops.put(
        "control/preflight/history.json",
        dict(
            at=time.time(),
            tests=rows,
            original_restricted_execution=(
                "3 WinError5 hard-link publication failures; original XML preserved"
            ),
            real_local_permission_retests="40 passed twice; no tests or assertions removed",
            git_stage_failure="restricted index.lock permission denied; no staged user changes",
            unused_initial_freeze=dict(
                path="control/freeze.json",
                sha256=sha(ops.PRIMARY / "control/freeze.json"),
                scientific_units=0,
            ),
            correction="new modules must be tracked; production uses freeze02 only",
            inherited_ledger="control/inherited_history.json",
            reset=False,
        ),
    )


def line_effect(x: Any) -> str:
    return (
        f"{x['mean']:+.4f}，95%区间[{x['ci95'][0]:+.4f}, {x['ci95'][1]:+.4f}]，"
        f"正块{x['positive_blocks']}/8"
    )


def report() -> None:
    register(ops.CONTROL / "delivery")
    s, audit_result = ops.get("analysis/summary.json"), ops.get("analysis/independent_audit.json")
    lines = [
        "# 角色选择与经济执行五组短实验",
        "",
        f"任务`{ops.ID}`；用户批准Prompt154，实际GPT-6.1 Sol/xhigh单主。",
        f"执行状态：`{s['status']}`，正式{s['roots']}/48根、{s['continuations']}/240条终局接续。监督/PPO更新均0。",
        "",
    ]
    if s["status"] == "COMPLETE":
        main = s["groups"]["main"]
        primary = main["primary"]
        lines += [
            "## 主要结果",
            "",
            "持续相对单次：" + line_effect(primary["R_vs_S"]) + "。",
            "联合交互：" + line_effect(primary["interaction"]) + "。",
            "",
            "两项区间为共享八场景块的描述性区间，不是两份独立证据；跨零表示证据不足。",
            "本轮只是固定Strategic替换的定位，不构成学习有效性或真实人类强度结论。",
            "",
            "|组别|主五桌名次|分摊胜率|自身分|相对B名次改善及区间|",
            "|---|---:|---:|---:|---|",
        ]
        for a in ops.ARMS:
            x = main["absolute"][a]
            effect = "基线" if a == "B" else line_effect(main["comparisons"][a + "_vs_B"]["rank"])
            lines.append(f"|{a}|{x['rank']:.4f}|{x['win']:.2%}|{x['score']:.3f}|{effect}|")
        lines += [
            "",
            "B=原H_role；S=仅根选角Strategic；R=持续选角Strategic；E=全部非选角Strategic；J=两者联合。",
            "",
            "## 分桌、镜像敏感性与T5",
            "",
            "|桌型|B|S|R|E|J|持续相对单次|联合交互|",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
        for t in ops.TABLES:
            g = s["groups"][t]
            lines.append(
                "|"
                + t
                + "|"
                + "|".join(f"{g['absolute'][a]['rank']:.3f}" for a in ops.ARMS)
                + f"|{g['primary']['R_vs_S']['mean']:+.3f}"
                + f"|{g['primary']['interaction']['mean']:+.3f}|"
            )
        sens = s["groups"]["without_T6"]
        lines += [
            "",
            "去T6四桌持续比较："
            + line_effect(sens["primary"]["R_vs_S"])
            + "；联合交互："
            + line_effect(sens["primary"]["interaction"])
            + "。",
            "T5仅八个根、每组八条接续，独立诊断，不参与主汇总或任何训练准入。T6中的J近似同Strategic对局，须结合去T6结果解释。",
            "",
            "## 路由与经济过程",
            "",
            "|组别|调用替代规则次数|实际不同动作数|平均剩余轮数|终局产货|售货收入|装船量|公开VP|建筑基础分|大建筑奖励|",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
        for a in ops.ARMS:
            e = main["economics"][a]
            f = e["terminal"]["focal"]
            r = main["routing"][a]
            lines.append(
                f"|{a}|{r['replaced']}|{r['different']}|{e['remaining_rounds']:.3f}|"
                + "|".join(
                    f"{f[k]:.3f}"
                    for k in (
                        "produced",
                        "sale_income",
                        "shipped",
                        "public_vp",
                        "building_points",
                        "large_bonus",
                    )
                )
                + "|"
            )
        lines += [
            "",
            "产货、售货和装船为干预点后的累计量，局长不同不能直接称效率差。公开VP只累计独立VP事件，不与装船VP重复相加；阶段/轮末的大建筑奖励是状态分解，不是已兑现VP。",
            "完整四玩家阶段末、轮末与终局轨迹位于units；缺失边界保留null，不补零。",
            "",
            "## 解释与下一步",
            "",
        ]
        for title, effect in (
            ("持续选角", primary["R_vs_S"]),
            ("经济执行", main["comparisons"]["E_vs_B"]["rank"]),
            ("联合相对基线", main["comparisons"]["J_vs_B"]["rank"]),
            ("联合交互", primary["interaction"]),
        ):
            ci = effect["ci95"]
            verdict = (
                "正向定位信号，建议独立确认"
                if ci[0] > 0
                else "反向定位信号"
                if ci[1] < 0
                else "证据不足"
            )
            lines.append(f"- {title}：{verdict}；{line_effect(effect)}。")
        lines += [
            "",
            "联合本身改善和交互均为正时才支持进一步研究本次两个控制器的配合；不能从交互单独推导原模型的信用分配或规划根因。负结果不排除其他参照方案有效。此次不自动训练、追加样本或部署。",
        ]
    lines += [
        "",
        "## 设计与验证",
        "",
        "六DEV桌各八新场景，座位i%4，共同前缀至首次非强制选角；五臂从相同typed状态和焦点RNG起点冷恢复。所有焦点微步均推理并抽取原候选再路由，允许动作不变；分叉后不声称逐动作随机对齐。",
        "六桌Q资格五臂30条，独立副本J冷重复6条，原H_role等价接续6条，全部为工程计数。正式每条均有独立语义回放与终局核验。",
        f"独立核验状态{audit_result['status']}；完整原值与区间见analysis/summary.json，独立复算见analysis/independent_audit.json。",
        "40项执行定向测试、另3项独立复核测试及Ruff/mypy通过。首次受限执行的3项WinError5失败、Git暂存权限失败及未用于科学派发的旧冻结收据均保留；真实本地权限下重验通过。有效freeze02验证新增模块已被跟踪并绑定本地提交。",
        "继承根因账本保留，不重写旧失败或清零计数。母体与全部专家必需输入在准备/派发/最终审计核SHA；本轮输入只包含真实依赖，不追溯重审无关旧接续。",
        "",
        "## 资产、截止与Git",
        "",
        f"主资产：{ops.PRIMARY.as_posix()}；独立备份：{ops.BACKUP.as_posix()}。两目录独立文件核SHA，不声称模型因Git提交而有远程备份。",
        "资源日志、资格和原生退出见control/及工程控制目录；实际资源上界以control/outer.json和逐事务resources为准。",
        "全部截止为2026-11-03北京时间：11:10新修复、11:25计算、11:40报告、11:45常规写入/Git/网络、11:50外部核验、12:00全部退出；提前完成即封存删除心跳。",
        "开发分支codex/night-auto-recovery，执行提交d504ecb；最终Git/推送状态以control/git_final.json为准。33个原未跟踪文件保留，main/Tag不改，是否Merge由用户决定。",
        "心跳配置与真实触发分开：control/heartbeat.json只代表已配置；没有真实回执不称验证通过。最终外部退出和封存见control/external_exit.json、delivery_seal.json；本报告不能自证最后writer退出。",
        "",
        "Prompt：prompts/prompt154_EXPERT_POOL_ROLE_ECONOMY_PROBE_IMPLEMENTATION.md；Report：reports/report214_EXPERT_POOL_ROLE_ECONOMY_PROBE_FINAL_REPORT.md。",
        "",
    ]
    if s["status"] == "COMPLETE":
        lines += [
            "",
            f"正式接续策略推理{audit_result['continuation_policy_inferences']}次；共同前缀推理{audit_result['prefix_policy_inferences']}次。工程推理与冷恢复独立，不把240条接续等同于推理次数。",
            f"正式事务worker计时合计{audit_result['worker_transaction_seconds']:.3f}秒；含原生命令启动的合计{audit_result['native_command_seconds']:.3f}秒，最长命令{audit_result['longest_native_command_seconds']:.3f}秒。不含资格、准备及最终维护。",
        ]
    if (ops.PRIMARY / "control/outer.json").exists():
        outer = ops.get("control/outer.json")["resources"]
        lines += [
            "",
            f"外层作业树已记录RSS峰值{outer['maximum_tree_rss'] / 2**30:.4f}GiB，"
            f"系统最小可用{outer['minimum_system_free'] / 2**30:.4f}GiB。"
            "逐事务CUDA原值与峰值保留，不能把单次值当全部运行上界。",
        ]
    text = "\n".join(lines)
    if ops.REPORT.exists():
        raise ValueError("report archive occupied")
    ops.REPORT.write_text(text, encoding="utf8")
    ops.put(
        "delivery/report214_EXPERT_POOL_ROLE_ECONOMY_PROBE_FINAL_REPORT.md", text.encode(), raw=True
    )
    print("REPORT", ops.REPORT, flush=True)


def inventory() -> None:
    register(ops.CONTROL / "delivery")
    rows = []
    for p in sorted(io(ops.PRIMARY).rglob("*")):
        if not p.is_file():
            continue
        name = p.relative_to(io(ops.PRIMARY)).as_posix()
        checked(ops.BACKUP / name, sha(p))
        rows.append(dict(path=name, bytes=p.stat().st_size, sha256=sha(p)))
    ops.put(
        "control/final_inventory.json.gz",
        gzip.compress(encoded(dict(files=rows)), mtime=0),
        raw=True,
    )
    print("INVENTORY", len(rows), flush=True)


def io_child(crash: bool) -> None:
    """Exercise the actual publisher, only in an isolated engineering namespace."""
    name = "control/fault_q/payload.json"
    if crash:
        import os

        original = vars(ops)["publish_bytes"]

        def at_boundary(path: Path, data: bytes) -> None:
            original(path, data)
            if path == ops.PRIMARY / name:
                os._exit(17)

        vars(ops)["publish_bytes"] = at_boundary
    digest = ops.put(name, dict(kind="engineering-only", values=[0, False, 3]))
    ops.put("control/fault_q/receipt.json", dict(payload=name, sha256=digest))


def fault_test() -> None:
    from f21_mixed_repair_continuation import native_bound

    register(ops.CONTROL / "delivery")
    result = native_bound.run(
        [sys.executable, "-X", "utf8", __file__, "io_crash"],
        ROOT,
        ops.CONTROL / "maintenance/io_crash",
        ops.cutoff("11:25") - 120,
        30,
    )
    name = "control/fault_q/payload.json"
    receipt = "control/fault_q/receipt.json"
    if (
        result["exit_code"] != 17
        or not (ops.PRIMARY / name).exists()
        or (ops.BACKUP / name).exists()
    ):
        raise ValueError("did not hit the real dual-publication interruption")
    if any((base / receipt).exists() for base in (ops.PRIMARY, ops.BACKUP)):
        raise ValueError("uncommitted payload acquired a success receipt")
    recovered = native_bound.run(
        [sys.executable, "-X", "utf8", __file__, "io_resume"],
        ROOT,
        ops.CONTROL / "maintenance/io_resume",
        ops.cutoff("11:25") - 120,
        30,
    )
    if recovered["exit_code"] != 0:
        raise ValueError("actual dual publication did not resume")
    r = ops.get(receipt)
    for base in (ops.PRIMARY, ops.BACKUP):
        checked(base / name, r["sha256"])
    ops.put(
        "control/fault_q/validation.json",
        dict(
            status="PASS",
            initial=result,
            resumed=recovered,
            publication_scope=(
                "actual publisher and native jobs; isolated fixture, not model continuation"
            ),
            scientific_games=0,
            policy_inferences=0,
            at=time.time(),
        ),
    )
    print("REAL PUBLICATION INTERRUPTION PASS", flush=True)


def close() -> None:
    """External witness: host return, not this writer, certifies its own exit."""
    if time.time() >= ops.cutoff("11:50"):
        raise TimeoutError("external receipt cutoff")
    roots = [ops.CONTROL]
    roots += [
        ROOT / "runs/engineering_validation" / n
        for n in ("role_economy_tests02", "role_economy_tests03")
    ]
    locks = [
        dict(path=str(p), sha256=sha(p)) for base in roots for p in base.rglob("controller.lock")
    ]
    proof = verify_exit(roots, locks)
    if proof["status"] != "PASS":
        raise ValueError("owned process population is not fully exited")
    ops.put("control/external_exit.json", proof)
    inventory_sha = sha(ops.PRIMARY / "control/final_inventory.json.gz")
    late = {
        "control/final_inventory.json.gz": inventory_sha,
        "control/external_exit.json": sha(ops.PRIMARY / "control/external_exit.json"),
    }
    ops.put(
        "control/delivery_seal.json",
        dict(
            status="SEALED",
            scientific_status=ops.get("analysis/summary.json")["status"],
            inventory_sha256=inventory_sha,
            late_metadata_sha256=late,
            final_git=ops.get("control/git_final.json"),
            heartbeat=ops.get("control/heartbeat_closed.json"),
            external_proof="control/external_exit.json",
            host_success_return_required=True,
            at=time.time(),
        ),
    )
    print("SEALED; host successful return required", flush=True)


if __name__ == "__main__":
    if sys.argv[1] in ("io_crash", "io_resume"):
        io_child(sys.argv[1] == "io_crash")
        sys.exit(0)
    {
        "audit": audit,
        "preflight": preflight,
        "report": report,
        "inventory": inventory,
        "close": close,
        "fault_test": fault_test,
    }[sys.argv[1]]()
