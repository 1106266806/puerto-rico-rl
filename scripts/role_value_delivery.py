"""Post-compute maintenance; never imported by frozen scientific entrypoints."""

# ruff: noqa: E402
from __future__ import annotations

import gzip
import io as stream_io
import os
import subprocess
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import checked, encoded, io, publish_bytes, sha
from experiment_ops.native import register, verify_exit

from scripts.role_value_ops import CONTROL, exists, get, manifest, put, write_bytes

REPORT = ROOT / "reports/report211_EXPERT_POOL_ROLE_VALUE_FINAL_REPORT.md"


def report() -> None:
    register(CONTROL / "maintenance/report")
    m = manifest()
    q = (
        get("control/revision02/qualification.json")
        if exists("control/revision02/qualification.json")
        else None
    )
    a = get("analysis/A_summary.json") if exists("analysis/A_summary.json") else None
    c = get("analysis/C_summary.json") if exists("analysis/C_summary.json") else None
    status = (
        get("control/production03/status.json")
        if exists("control/production03/status.json")
        else None
    )
    lines = [
        "# 基础策略选角价值诊断与有限修正实验",
        "",
        "任务`EXPERT_POOL_ROLE_VALUE_01`，依据Prompt151与用户批准五节计划。",
        "真实执行上下文为GPT-6.1 Sol/xhigh，单主代理；原PPO新增训练步/更新均为0。",
        f"生产状态：`{status['status'] if status else 'NOT_ADMITTED_OR_INCOMPLETE'}`。",
        f"工程资格：`{q['status'] if q else 'NOT_COMPLETE'}`。",
        "原资格Context的JSON浮点列表导致double/FP32不匹配，原FAILED保留。revision02"
        "在数据边界精确恢复原FP32，两臂重新拟合并冷恢复；没有改变精度、标签或科学定义。",
        "生产保障02按各桌最慢受验单元预算并随实测只上调，A首次预算包含条件B/C；"
        "1.5系数、1200秒维护、3600秒恢复及单元硬截止不变。详见operation02。",
        "原生产02在进程人口快照检查处FAILED；生产03复用有界完整重读适配器，"
        "已提交112源局与2432接续先独立复核再继承，不改旧失败、不重复科学事务。"
        "原人口计数未落盘，不能断言是特定瞬时竞争；原生退出已独立核验。",
        "",
    ]
    if a:
        e = a["effect"]
        lines += [
            "## 同状态角色干预",
            "",
            f"完成{a['source_games']}新源局、{a['continuations']}条终局接续；每源局一个状态，"
            "全部合法角色各四次。前两重复选候选、后两重复估计名次改善。",
            f"非T5五桌等权改善{e['mean']:+.6f}，正块{e['positive_blocks']}/8，"
            f"95%配对场景块区间[{e['ci95'][0]:+.6f}, {e['ci95'][1]:+.6f}]；"
            f"条件训练筛选={a['training_screen']}。",
            "八块原值：" + " / ".join(f"{v:+.6f}" for v in e["blocks"]),
            "",
            "|桌型|候选相对greedy名次改善|",
            "|---|---:|",
        ]
        for table, row in a["tables"].items():
            lines.append(f"|{table}|{row['mean']:+.6f}|")
        lines += [
            "",
            "T5不参与拟合、归一化、调参或训练准入；单独保留诊断。",
            "若筛选未通过，本设计未获得足够修正依据，不能据此断言选角没有问题。",
            "",
        ]
    if c:
        lines += [
            "## 新场景整局验证",
            "",
            "九条件1728局完成，全部独立语义重放、计分及并列排名核验。",
            "|条件|六桌平均名次|分摊胜率|平均分|T5平均名次|",
            "|---|---:|---:|---:|---:|",
        ]
        for mode, r in c["conditions"].items():
            lines.append(
                f"|{mode}|{r['rank']:.6f}|{r['win']:.4%}|{r['score']:.4f}|{r['tables']['T5']['rank']:.6f}|"
            )
        lines += ["", "|比较：基线−Context名次|改善|正块|95%区间|", "|---|---:|---:|---|"]
        for name, e in c["effects"].items():
            lines.append(
                f"|{name}|{e['mean']:+.6f}|{e['positive_blocks']}/8|"
                f"[{e['ci95'][0]:+.6f}, {e['ci95'][1]:+.6f}]|"
            )
        lines += [
            "",
            f"后续确认筛选={c['further_confirmation_screen']}。完整逐优化种子、逐桌、"
            "八块结果见analysis/C_summary.json；三个优化种子不是独立PPO训练种子。",
            "监督训练固定六模块、每模块500更新，共3000更新，只用最终100epoch。",
            "",
        ]
    else:
        lines += ["B/C未完整完成，不发布完整模块有效性或1728局结果；不得将工程样本计生产。", ""]
    lines += [
        "## 解释边界与可核验资产",
        "",
        "反事实只代表当前真实隐藏实现及冻结H_role后续策略下的结果，不是完整信息集最优Q。"
        "Context−Bias检验原表示上的额外情境修正；失败不能单独证明输入信息不足。"
        "所有筛选只建议后续确认，不证明稳定强度，不单凭本轮认定value梯度冲突为根因。",
        "",
        f"母体模型SHA `{m['source']['sha256']}`；旧模型、专家及封存原件不改写。",
        f"主资产：`{m['primary']}`；独立备份：`{m['backup']}`。",
        "入口：control/manifest.json、control/execution.json、control/revision02/qualification.json、"
        "control/production02/budget_A_and_conditional_BC.json、control/production02/budget_BC.json"
        "（准入时）、analysis/A_summary.json、"
        "analysis/C_summary.json（完成时）。每事务主备字节SHA及独立文件身份校验。",
        "工程失败、根因次数及原证据见control/preflight_history.json、control/inherited_history.json"
        "及本轮故障/修订收据；不改名清零。",
        "",
        "北京时间2026-11-03：07:00新实现修复请求结束、07:30计算、08:00报告双副本、"
        "08:10常规写入Git、08:20外部核验、08:30全部归属进程退出。提前完成即交付删除心跳。",
        "最终源码/Git、全量主备与进程退出分别以control/git_final.json、control/final_inventory.json.gz、"
        "control/external_exit.json和control/delivery_seal.json为准；本报告不能自证最后writer退出。",
        "开发分支codex/night-auto-recovery；原33个未跟踪文件保留；main/Tag/Web未改，Merge由用户决定。",
        "",
    ]
    raw = ("\n".join(lines)).encode()
    publish_bytes(REPORT, raw)
    write_bytes("delivery/" + REPORT.name, raw)
    put("control/report_receipt.json", dict(report=str(REPORT), sha256=sha(REPORT)))


def inventory() -> None:
    register(CONTROL / "maintenance/inventory")
    # Freeze complete process evidence in one independent archive, preserving relative paths.
    buf = stream_io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(CONTROL.rglob("*")):
            if path.is_file():
                archive.writestr(
                    str(path.relative_to(CONTROL)).replace("\\", "/"), path.read_bytes()
                )
    write_bytes("delivery/control_evidence.zip", buf.getvalue())
    m = manifest()
    rows = []
    for path in sorted(io(Path(m["primary"])).rglob("*")):
        if not path.is_file():
            continue
        relative = str(path.relative_to(io(Path(m["primary"]))))
        backup = io(Path(m["backup"]) / relative)
        digest = sha(path)
        checked(backup, digest)
        if os.path.samestat(path.stat(), backup.stat()):
            raise ValueError("aliased final backup")
        rows.append(dict(path=relative, sha256=digest, bytes=path.stat().st_size))
    write_bytes(
        "control/final_inventory.json.gz", gzip.compress(encoded(dict(files=rows)), mtime=0)
    )


def external_exit() -> None:
    proof = verify_exit(
        [CONTROL],
        [dict(path=str(CONTROL / "controller.lock"), sha256=sha(CONTROL / "controller.lock"))],
    )
    if proof["status"] != "PASS":
        raise ValueError("registered experiment process still alive")
    put("control/external_exit.json", proof)


def git_final() -> None:
    def git(*args: str) -> str:
        return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()

    put(
        "control/git_final.json",
        dict(
            branch=git("branch", "--show-current"),
            commit=git("rev-parse", "HEAD"),
            upstream=git("rev-parse", "@{upstream}"),
            tracked_status=git("status", "--short", "-uno"),
            untracked=git("ls-files", "--others", "--exclude-standard").splitlines(),
            remote=git("remote", "get-url", "origin"),
            at=time.time(),
        ),
    )


if __name__ == "__main__":
    {"report": report, "inventory": inventory, "exit": external_exit, "git": git_final}[
        sys.argv[1]
    ]()
