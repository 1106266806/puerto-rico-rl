"""Independent post-science report/inventory; never starts or resumes science."""

# ruff: noqa: E402
import gzip
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import checked, copy_verified, encoded, sha
from experiment_ops.native import register, verify_exit

from scripts import critic_ops as ops
from scripts.generalist_analysis import macro


def report():
    status = ops.get("control/status.json")
    if status["status"] != "SCIENTIFIC_COMPLETE":
        raise ValueError("science incomplete; no complete-result report")
    if status["completed_updates"] != 768:
        raise ValueError("budget incomplete")
    for arm in ("S", "D"):
        for s in range(3):
            row = ops.get(f"control/final_restore/{arm}_s{s}.json")
            if row["status"] != "PASS" or row["new_samples"] or row["new_updates"]:
                raise ValueError("endpoint F restore missing")
    summary = ops.get("analysis/summary.json")
    mechanism = summary["mechanisms"]["D_vs_S"]
    lines = [
        "# 共享编码器与独立Critic：完整结果",
        "",
        "任务EXPERT_POOL_CRITIC_SEPARATION_01。768次正式更新、1572864个learner微步、5408局DEV及诊断全部完成。",
        "六条路径从配对旧P出发；共享母体，不是三次独立从零训练。唯一正式终点128；无中期选择或延长。",
        "S/D只有critic编码器共享方式不同，奖励、actor容量及全局梯度裁剪相同。D仍有全局裁剪的范数耦合。",
        "",
        "|比较|综合名次改善|95%区间|父路径改善|机制支持|",
        "|---|---:|---|---|---|",
        f"|D−S|{mechanism['mean']:+.6f}|{mechanism['interval']}|{mechanism['per_seed']}|{mechanism['supported']}|",
        "",
        "|组|综合平均名次|相对P改善|97.5%校正区间|D2改善|胜率变化|实用准入|",
        "|---|---:|---:|---|---:|---:|---|",
    ]
    for arm in ("S", "D"):
        row = summary["practical"][arm]
        rank = sum(macro(summary["mean"][f"{arm}_s{s}"]) for s in range(3)) / 3
        lines.append(
            f"|{arm}|{rank:.6f}|{row['mean']:+.6f}|{row['interval']}|{row['d2_rank_gain']:+.6f}|{row['d2_win_gain']:+.2%}|{row['eligible']}|"
        )
    selection = ops.get("analysis/selection.json")
    lines += [
        "",
        f"条件TEST：{'已准入并执行3584局' if selection['eligible'] else '未准入，按协议不执行'}。"
        "未自动晋级、部署、合并main或创建Tag。",
        "机制支持、相对旧P准入和保留TEST确认分别报告；梯度和经济诊断不能代替实力。",
        "",
        "完整分桌、sample/argmax护栏和配对bootstrap见analysis/summary.json；冻结策略价值校准见analysis/value_calibration.json。",
        "固定公开探针见diagnostics/probes的0/32/64/128记录；每次更新的类别损失、优势/TD/目标/V分布及实际Adam方向见训练收据。",
        "现金流、合法购买、大建筑占用及Pass后商品流向见每局strategy_diagnostic和trajectory；均属描述性，未用于奖励或调参。",
        "工程失败与恢复保留；工程和正式样本分账。六个终点F冷恢复新增样本/更新均0，不冒充额外下一更新等价证明。",
        "",
        "主资产D:/PuertoRicoArtifacts/EXPERT_POOL_CRITIC_SEPARATION_01；实际备份F:/PuertoRicoArtifactBackup/EXPERT_POOL_CRITIC_SEPARATION_01。",
        "双文件SHA备份不等于物理介质独立；Git不备份模型、Adam和轨迹。目录清单及最后writer退出证明另有采集时点。",
        "依据prompts/prompt168_CRITIC_SEPARATION_IMPLEMENTATION.md与docs/critic-separation-protocol.md。",
        "分支codex/next-generation-ai；原33个历史未跟踪Prompt保留。最终Git与外部退出核验见交付回执。",
    ]
    if selection["eligible"]:
        lines += [
            "",
            "保留TEST确认：" + json.dumps(ops.get("analysis/test.json"), ensure_ascii=False),
        ]
    names = [
        int(m.group(1))
        for p in (ROOT / "reports").glob("*.md")
        if (m := re.match(r"(?:report)?(\d+)_", p.name))
    ]
    destination = ROOT / "reports" / f"report{max(names) + 1}_CRITIC_SEPARATION_FINAL_DELIVERY.md"
    with destination.open("x", encoding="utf-8") as stream:
        stream.write("\n".join(lines) + "\n")
    ops.put(
        "delivery/report_identity.json",
        dict(
            path=destination.relative_to(ROOT).as_posix(),
            sha256=sha(destination),
            science=ops.authority_sha("status"),
            summary_sha256=sha(ops.PRIMARY / "analysis/summary.json"),
        ),
    )
    return destination


def inventory():
    name = "delivery/inventory.jsonl.gz"
    path = ops.PRIMARY / name
    if path.exists():
        raise ValueError("preserve previous inventory; do not overwrite")
    path.parent.mkdir(parents=True, exist_ok=True)
    count = size = 0
    with gzip.open(path, "xb", compresslevel=1) as stream:
        for source in sorted(ops.PRIMARY.rglob("*")):
            if not source.is_file() or source == path:
                continue
            relative = source.relative_to(ops.PRIMARY)
            replica = ops.BACKUP / relative
            digest = sha(source)
            checked(replica, digest)
            if os.path.samestat(source.stat(), replica.stat()):
                raise ValueError("backup aliases primary")
            stream.write(
                encoded(dict(path=relative.as_posix(), size=source.stat().st_size, sha256=digest))
            )
            count += 1
            size += source.stat().st_size
    copy_verified(path, ops.BACKUP / name)
    ops.put(
        "delivery/inventory_summary.json",
        dict(
            files=count,
            bytes=size,
            sha256=sha(path),
            independent_files=True,
            physical_media_independence_claimed=False,
            excludes="inventory itself and later Git/seal/last-writer evidence",
        ),
    )


def main():
    register(ops.CONTROL / "delivery_writer")
    ops.configure()
    ops.freeze_check()
    scopes = [ops.CONTROL / name for name in ("commands", "workers", "controller")]
    proof = verify_exit([p for p in scopes if p.exists()], [])
    if proof["status"] != "PASS":
        raise ValueError("scientific processes still live")
    ops.put("delivery/science_exit.json", proof)
    print(report(), flush=True)
    inventory()
    print(
        "POSTSCIENCE_REPORT_AND_INVENTORY_COMPLETE; external final writer witness still required",
        flush=True,
    )


if __name__ == "__main__":
    main()
