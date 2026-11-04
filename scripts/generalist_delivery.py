"""Low-memory report and independent byte inventory; no Torch imports."""

# ruff: noqa: E402
from __future__ import annotations

import gzip
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import sha
from experiment_ops.native import controller_lock, register, verify_exit

from puerto_rico.rl import generalist_spec as spec
from scripts import generalist_ops as ops


def scopes() -> list[Path]:
    names = (
        "commands",
        "workers",
        "controller",
        "launcher",
        "launcher_outer",
        "qualification_timeout",
        "delivery",
        "git_exit",
    )
    result = [ops.CONTROL / n for n in names if (ops.CONTROL / n).exists()]
    result.extend(
        p
        for p in ops.CONTROL.iterdir()
        if p.is_dir()
        and (
            (p / "native_scope").is_dir()
            or p.name.startswith("qualification_")
            or p.name.startswith("interfaces_outer")
            or p.name.startswith("outer_")
        )
    )
    delivery_scope = ops.CONTROL.parent / "generalist_delivery_01"
    if delivery_scope.exists():
        result.append(delivery_scope)
    return sorted(set(result))


def report() -> None:
    register(ops.CONTROL / "delivery")
    with controller_lock(ops.CONTROL / "controller"):
        state = ops.get("control/status.json")
        if state["status"] not in ("SCIENTIFIC_COMPLETE", "PARTIAL_DEADLINE"):
            raise ValueError("scientific execution not stopped/complete")
        rows = []
        total = 0
        for arm in spec.ARMS:
            for s in range(3):
                row = ops.latest(arm, s)
                u = 0 if row is None else row["update"]
                total += u
                rows.append(f"|{arm}|{s}|{u}/96|{u * 2048}|")
        analysis = (
            ops.get("analysis/summary.json")
            if (ops.PRIMARY / "analysis/summary.json").exists()
            else None
        )
        selection = ops.get("analysis/selection.json") if analysis else None
        lines = [
            "# 通用策略四组实验交付",
            "",
            f"任务：{spec.TASK}；窗口截至北京时间2026年11月6日08:30。",
            "",
            f"科学状态：{state['status']}；完成{total}/1152次正式更新，"
            f"新增{total * 2048}/2359296个learner微步。",
            "",
            "|组别|种子|更新|新增微步|",
            "|---|---:|---:|---:|",
            *rows,
            "",
            "开发评测固定8096局（包含用户批准补齐的384局旧P配对评测），条件TEST3584局。没有缩减固定规模，没有自动部署。",
        ]
        if analysis:
            assert selection is not None
            lines.extend(
                [
                    "",
                    "## 主要机制比较",
                    "",
                    "|比较|平均名次改善|校正区间|支持|",
                    "|---|---:|---|---|",
                ]
            )
            for name, row in analysis["mechanisms"].items():
                lines.append(f"|{name}|{row['mean']:.6f}|{row['interval']}|{row['supported']}|")
            lines.extend(
                ["", "|组别|相对旧P改善|D2改善|D2胜率变化|强度筛选|", "|---|---:|---:|---:|---|"]
            )
            for arm, row in analysis["practical"].items():
                lines.append(
                    f"|{arm}|{row['mean']:.6f}|{row['d2_rank_gain']:.6f}|{row['d2_win_gain']:.6f}|{row['eligible']}|"
                )
            lines.extend(
                [
                    "",
                    f"保留测试候选：{selection['arm']}；完整数字、分桌和敏感性区间见analysis/summary.json。只有三个训练种子，结论限于本次配置与预算。",
                ]
            )
        else:
            lines.extend(["", "评测或统计未齐全，不发布完整架构、自对弈或强度结论。"])
        lines.extend(
            [
                "",
                "主资产：" + str(ops.PRIMARY),
                "备份实际位于：" + str(ops.BACKUP),
                "科学载荷、优化器、RNG和在途对手状态不因Git提交而获得远程备份。",
                "",
                "本报告不自证最后writer或Git宿主退出；最终状态必须由外部只读witness实际返回证明。",
                "",
                "Prompt：prompt163_GENERALIST_FACTORIAL_IMPLEMENTATION.md；补充prompt164_GENERALIST_PAIRED_BASELINE_CORRECTION.md。",
                "开发分支codex/next-generation-ai；不修改main/Tag，Merge由用户决定。",
            ]
        )
        maximum = max(
            int(m.group(1))
            for p in (ROOT / "reports").iterdir()
            if (m := re.match(r"(?:report)?(\d+)_", p.name))
        )
        path = ROOT / "reports" / f"report{maximum + 1}_GENERALIST_FACTORIAL_FINAL_DELIVERY.md"
        raw = ("\n".join(lines) + "\n").encode("utf8")
        from experiment_ops.core import publish_bytes

        publish_bytes(path, raw)
        ops.put("delivery/report.md", raw, True)
        ops.put(
            "delivery/report_identity.json",
            dict(path=str(path), sha256=str(sha(path)), status=state["status"]),
        )
        print(path, flush=True)


def inventory() -> None:
    register(ops.CONTROL / "delivery")
    from io import BytesIO

    buffer = BytesIO()
    count = 0
    total = 0
    with gzip.GzipFile(fileobj=buffer, mode="wb", mtime=0) as output:
        for directory, dirs, files in os.walk(ops.PRIMARY, followlinks=False):
            dirs.sort()
            for name in sorted(files):
                ops.guard()
                path = Path(directory) / name
                if path.is_symlink() or path.is_junction():
                    raise ValueError("artifact link refused")
                relative = path.relative_to(ops.PRIMARY)
                other = ops.BACKUP / relative
                if not other.is_file() or os.path.samestat(path.stat(), other.stat()):
                    raise ValueError("missing/aliased backup")
                digest = str(sha(path))
                if sha(other) != digest:
                    raise ValueError("backup byte mismatch")
                size = path.stat().st_size
                count += 1
                total += size
                output.write(
                    (
                        json.dumps(dict(path=relative.as_posix(), sha256=digest, bytes=size)) + "\n"
                    ).encode()
                )
    ops.put("delivery/inventory.jsonl.gz", buffer.getvalue(), True)
    ops.put(
        "delivery/inventory_summary.json",
        dict(
            status="PASS",
            files=count,
            bytes=total,
            independent_files=True,
            actual_backup=str(ops.BACKUP),
            physical_media_independence_claimed=False,
        ),
    )


def archive(attempt: str = "01") -> None:
    """Use the already tested TarInfo-cache-free streaming archive implementation."""
    import types

    import psutil  # type: ignore[import-untyped]
    from experiment_ops.core import copy_verified

    from scripts import role_learn_delivery as original

    if attempt not in ("01", "02", "03"):
        raise ValueError("unregistered archive attempt")
    scope = ops.CONTROL.parent / "generalist_delivery_01"
    register(scope / ("writer" + attempt))

    def guard() -> None:
        ops.guard()
        if psutil.virtual_memory().available < 6 * 2**30:
            raise MemoryError("archive system reserve")

    guard()
    pack = types.FunctionType(
        original.pack.__code__, {**vars(original), "guard": guard}, "generalist_archive"
    )
    verify = types.FunctionType(
        original.verify_archive.__code__,
        {**vars(original), "guard": guard},
        "generalist_verify_archive",
    )
    compressed = scope / f"control_evidence{attempt}.tar.gz"
    manifest = scope / f"control_manifest{attempt}.jsonl.gz"
    pack(ops.CONTROL, compressed, manifest)
    for path in (compressed, manifest):
        for root in (ops.PRIMARY, ops.BACKUP):
            copy_verified(path, root / "delivery" / path.name)
    result = verify(
        ops.BACKUP / "delivery" / compressed.name, ops.BACKUP / "delivery" / manifest.name
    )
    ops.put(
        "delivery/control_archive" + attempt + ".json",
        dict(status="PASS", result=result, late_writers_require_external_witness=True),
    )


def witness() -> None:
    # Intentionally no new project writer or output files: host completion is evidence.
    result = verify_exit(scopes(), [])
    if result["status"] != "PASS":
        raise ValueError("external population remains live: " + str(result))
    print(json.dumps(result), flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "archive":
        archive(sys.argv[2] if len(sys.argv) > 2 else "01")
    else:
        {"report": report, "inventory": inventory, "witness": witness}[sys.argv[1]]()
