"""Isolated maintenance: report, provenance, independent replicas and external exit witness."""

# ruff: noqa: E402, E501 -- Chinese report prose is intentionally kept as prose.
from __future__ import annotations

import gzip
import io
import os
import sys
import time
import zipfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import checked, encoded, sha
from experiment_ops.native import register, verify_exit

from scripts import p2_diag_monitor
from scripts import role_reliability_ops as ops

REPORT = "report213_EXPERT_POOL_ROLE_RELIABILITY_FINAL_REPORT.md"


def artifacts() -> Any:
    rows = []
    for t, i, s in ops.selected():
        relative = ops.relative("A", t, i, s)
        if (ops.PRIMARY / ("receipts/" + relative + ".json")).exists():
            rows.append(ops.unit(relative))
    return rows


def verify_transactions(formal: Any, qualification: Any) -> Any:
    """Cold-read every backup transaction against its frozen identities and complete domain."""
    candidates = ops.get("control/candidates.json")["states"]
    expected = {(r["table"], r["index"], r["seat"]): r for r in candidates}
    for row in candidates:
        old = ops.source.payload(f"branches/A/{row['table']}/{row['index']:02}_{row['seat']}.json")[
            "records"
        ]
        values = {
            a: sum(r["game"]["terminal_rank"] for r in old if r["role"] == a and r["repeat"] < 2)
            / 2
            for a in row["legal"]
            if a != row["greedy"]
        }
        actual = min(a for a, value in values.items() if value == max(values.values()))
        if actual != row["candidates"]["original_float"]:
            raise ValueError("raw original floating candidate not reproduced")
    keys = [(r["table"], r["index"], r["seat"]) for r in formal]
    if len(keys) != len(set(keys)) or set(keys) != set(expected):
        raise ValueError("missing or duplicate formal root")
    replay_count = 0
    for domain, rows in (("A", formal), ("Q", qualification)):
        for row in rows:
            root = ops.load_root(domain, row["table"], row["index"], row["seat"])
            if row["root_input_sha256"] != root["input_sha256"] or row["legal"] != root["legal"]:
                raise ValueError("transaction root identity differs")
            from scripts.role_ident_stats import exact_records

            games = exact_records(root, row["records"])
            for (rep, role), game in games.items():
                prefix = root["snapshot"]["actions"]
                from puerto_rico.core.enums import Role

                if game["actions"][: len(prefix)] != prefix or game["actions"][len(prefix)] != {
                    "action_type": "choose_role",
                    "role": list(Role)[role].value,
                }:
                    raise ValueError("transaction prefix or intervention differs")
                if domain == "A" and rep not in range(4):
                    raise ValueError("unknown formal RNG repetition")
            if row["supervised_updates"] or row["ppo_updates"]:
                raise ValueError("unexpected optimizer update")
            replay_count += row["independent_semantic_replays"] if domain == "A" else 0
    if replay_count != 1028:
        raise ValueError("formal replay accounting differs")
    return dict(
        status="PASS",
        roots=len(formal),
        records=replay_count,
        cold_backup_read=True,
        canonical_domain_complete=True,
    )


def deliver() -> None:
    register(ops.BASE_CONTROL / "maintenance")
    status = ops.get("control/status.json")
    formal = artifacts()
    qualification = [ops.unit(ops.relative("Q", t, 0, 0)) for t in ops.TABLES]
    outer = ops.get("control/outer.json")
    resource = p2_diag_monitor.audit(ops.CONTROL / "outer")  # type: ignore[no-untyped-call]
    if outer["resources"]["status"] != "PASS":
        raise ValueError("resource monitoring incomplete")
    inventory = ops.source.source_inventory()
    if inventory != ops.get("control/input_inventory.json"):
        raise ValueError("sealed source changed")
    inputs = ops.get("control/expert_inputs_preproduction.json")
    for entry in inputs["files"]:
        for side in ("primary", "backup"):
            checked(Path(entry[side]), entry["sha256"])
            if Path(entry[side]).stat().st_size != entry["bytes"]:
                raise ValueError("expert input byte count changed")
    ops.put("control/expert_inputs_final.json", dict(status="PASS", files=inputs["files"]))
    model_digest = {r["model_digest"] for r in [*formal, *qualification]}
    if len(model_digest) != 1:
        raise ValueError("inference model changed")
    times = [
        ops.get(f"control/commands/A_{r['table']}_{r['index']}_{r['seat']}.json")["seconds"]
        for r in formal
    ]
    cost = dict(
        states=len(formal),
        continuations=sum(len(r["records"]) for r in formal),
        qualification_committed=sum(len(r["records"]) for r in qualification),
        qualification_cold_repeats=len(qualification),
        failed_engineering_completed=1,
        new_source_games=0,
        supervised_updates=0,
        ppo_updates=0,
        formal_unit_seconds=sum(times),
        max_formal_unit_seconds=max(times) if times else None,
        peak_tree_rss=outer["resources"]["maximum_tree_rss"],
        minimum_system_free=outer["resources"]["minimum_system_free"],
        cuda_peak_allocated=max(
            r["resources"]["maximum"]["cuda_peak_allocated"] for r in [*formal, *qualification]
        ),
        cuda_minimum_free=min(
            r["resources"]["minimum"]["cuda_free"] for r in [*formal, *qualification]
        ),
        monitoring_audit=resource,
        model_digests=sorted(model_digest),
        formal_policy_inferences=sum(
            len(g["game"]["records"]) + 1 for r in formal for g in r["records"]
        ),
    )
    ops.put("analysis/final_cost.json", cost)
    # Archive exact source bytes and a manifest; never claim Git backs up scientific assets.
    files = dict(ops.get("control/freeze.json")["files"])
    files["scripts/role_reliability_delivery.py"] = sha(Path(__file__))
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for name, digest in files.items():
            checked(ROOT / name, digest)
            entry = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(entry, (ROOT / name).read_bytes())
        entry = zipfile.ZipInfo("provenance.json", date_time=(1980, 1, 1, 0, 0, 0))
        entry.compress_type = zipfile.ZIP_DEFLATED
        z.writestr(entry, encoded(files))
    ops.put("delivery/frozen_sources.zip", buffer.getvalue(), raw=True)
    for path in sorted(ops.BASE_CONTROL.rglob("*")):
        if path.is_file():
            ops.put(
                "delivery/control/" + path.relative_to(ops.BASE_CONTROL).as_posix(),
                path.read_bytes(),
                raw=True,
            )
    if status["status"] == "COMPLETE":
        ops.put("control/transaction_audit.json", verify_transactions(formal, qualification))
        a, v = ops.get("analysis/summary.json"), ops.get("analysis/validation.json")
        if v["status"] != "PASS" or not v["source_unchanged"] or cost["continuations"] != 1028:
            raise ValueError("scientific delivery not complete")
    else:
        a, v = None, None
    text = f"""# 角色候选可靠性与评价敏感性确认

任务`{ops.ID}`，依据用户批准Prompt153；实际GPT-6.1 Sol/xhigh单主执行。
运行状态：`{status["status"]}`。正式完成{len(formal)}/48状态、{cost["continuations"]}/1028条终局接续。
新增源局、监督训练和PPO更新均0；旧报告211训练筛选失败保持，本轮没有训练准入或Web部署。

## 设计与解释边界

六桌各八旧场景，座位固定i//2；每桌四座位各两状态，前/后段各四状态。
R2/R4分别按旧两/四重复的精确排名组奖励选非greedy候选，M4按旧四重复平均相对分差选；
数学并列取最小ID，全部候选在新结果前冻结，旧浮点候选单列复现。新四重复全部用于确认。
每合法角色从相同typed完整根冷恢复，新焦点RNG域；引擎隐藏状态及专家RNG继承旧根。
这里只确认这些既有状态与冻结H_role接续下的表现，不是新场景泛化、信息集最优Q或完整策略强度。
名次采用competition rank，原奖励采用dense排名组；两者不互换。

"""
    if a:
        text += "## 主五桌配对结果\n\n五桌等权，八场景为块，10000次bootstrap；正名次增益表示改善。区间为描述性，两项主要比较共享数据。\n\n"
        text += "|比较|名次改善|95%区间|正块/8|自身分变化|对平均对手分差变化|\n|---|---:|---|---:|---:|---:|\n"
        for n, values in a["main"]["comparisons"].items():
            x = values["rank"]
            text += f"|{n}|{x['mean']:+.6f}|[{x['ci95'][0]:+.6f}, {x['ci95'][1]:+.6f}]|{x['positive_blocks']}/8|{values['score']['mean']:+.6f}|{values['margin_mean']['mean']:+.6f}|\n"
        text += "\n八块原值：\n\n"
        for n, values in a["main"]["comparisons"].items():
            text += f"- {n}：" + " / ".join(f"{x:+.6f}" for x in values["rank"]["blocks"]) + "\n"
        text += "\n## 候选变化、优势回落与可辨识性\n\n"
        text += f"五桌R4/R2候选不同率{a['main']['candidate_changes']['R4_vs_R2']:.4f}；M4/R4不同率{a['main']['candidate_changes']['M4_vs_R4']:.4f}。新四重复全部角色平均奖励并列比例{a['main']['all_reward_tied']:.4f}。\n\n"
        text += "|规则|旧选择优势|新确认优势|回落|新最佳集合保留（含无区分）|排除无区分后保留|\n|---|---:|---:|---:|---|---|\n"
        for n, d in a["main"]["diagnostics"].items():
            text += f"|{n}|{d['selection_advantage']:+.6f}|{d['confirmation_advantage']:+.6f}|{d['optimism']:+.6f}|{d['retained']}/{d['denominator']}|{d['informative_retained']}/{d['informative_denominator']}|\n"
        text += "\nR2/R4优势单位为原奖励，M4为分差，不能直接比较幅度。新最佳只指样本内最佳；排除条件是新四重复全部合法角色在该规则指标上并列，无有效分母时不可估计。\n\n"
        text += "## 逐桌与T5\n\n|桌型|R4相对R2名次改善|M4相对R4名次改善|R2对greedy|R4对greedy|M4对greedy|M4对greedy平均分差变化|\n|---|---:|---:|---:|---:|---:|---:|\n"
        for t, table in a["by_table"].items():
            c = table["comparisons"]
            text += (
                f"|{t}|"
                + "|".join(
                    f"{c[n]['rank']['mean']:+.6f}"
                    for n in (
                        "R4_vs_R2",
                        "M4_vs_R4",
                        "R2_vs_greedy",
                        "R4_vs_greedy",
                        "M4_vs_greedy",
                    )
                )
                + f"|{c['M4_vs_greedy']['margin_mean']['mean']:+.6f}|\n"
            )
        text += "\nT5仅八个旧根、32个新重复配对，单列诊断，不参与主汇总或任何准入。完整六指标、区间及分块原值保存在analysis/summary.json。\n\n"
        text += "## 下一步判断\n\n"
        for n, question in (("R4_vs_R2", "增加到四次估值"), ("M4_vs_R4", "采用相对分差选角")):
            x = a["main"]["comparisons"][n]["rank"]
            if x["ci95"][0] > 0:
                interpretation = "在这些根状态上有正向重复确认信号，仍需新场景独立验证"
            elif x["ci95"][1] < 0:
                interpretation = "本轮确认呈负向，不支持直接采用"
            else:
                interpretation = "区间包含0，证据不足，不能确认有益或无效"
            text += f"{question}：{interpretation}。\n\n"
        text += "任何局部正结果均不触发训练；分差改善而名次未改善只说明经济差距变化。若局部估值仍不可靠，下一实验再审查持续选角与后续经济动作配合，本轮不自动启动。\n\n"
    text += f"""## 工程资格、失败保留与成本

六桌Q资格提交{cost["qualification_committed"]}条接续，另六条独立副本冷重复；原首轮完成1条后在格式验证处失败。
首轮内存scores使用int键，复用归档验证器要求JSON str键；revision02仅规范化完整终局结果，不序列化推进环境或修改typed状态。
原失败、原冻结、进程退出证明及根因账本保留，修订重新通过34项测试、Ruff和mypy、原生独占/超时回收及六桌真实入口。
正式事务逐条独立语义回放，双统计路径复核；最大统计差{v["maximum_statistic_difference"] if v else "未完成"}。
正式事务耗时合计{cost["formal_unit_seconds"]:.3f}秒，最长{cost["max_formal_unit_seconds"]}秒，不含资格/审计/维护。
作业树峰值{cost["peak_tree_rss"] / 2**30:.4f}GiB，系统最小可用{cost["minimum_system_free"] / 2**30:.4f}GiB；完整资源序列与逐事务CUDA值保留。
已提交正式策略推理{cost["formal_policy_inferences"]}次，工程推理独立；不得将接续数等同于推理次数。
旧完整主备封存、母体与冻结依赖前后SHA通过；本地Git只备份代码与文本，不代表运行资产有远程备份。

## 资产、截止与Git

主资产：{ops.PRIMARY.as_posix()}；独立备份：{ops.BACKUP.as_posix()}。
入口：control/candidates.json、control/seeds.json、control/revision02/freeze.json、qualification.json、budgets/、status.json、outer.json；
逐状态/逐角色为analysis/state_metrics.jsonl.gz和role_metrics.jsonl.gz，完整轨迹units/，统计与独立验证analysis/summary.json和validation.json。
运行保障、失败与本轮维护证据另存control/及delivery/control/，最终清单、Git、外部退出和封存收据见control/final_inventory.json.gz、git_final.json、external_exit.json、delivery_seal.json。
全部截止保持2026-11-03北京时间：07:00新修复、07:30计算、08:00报告、08:10常规写入Git、08:20外部核验、08:30全部归属退出；提前完成即封存删心跳。
心跳真实触发以control/heartbeat_trigger.json为准，未取得回执时标为未验证，不能以配置替代。
开发分支{ops.git("branch", "--show-current")}，执行提交{ops.get("control/freeze.json")["commit"]}；最终提交和推送以git_final收据为准。
原33个未跟踪文件保留，main/Tag未修改；是否Merge由用户决定。
Prompt：prompts/prompt153_EXPERT_POOL_ROLE_RELIABILITY_IMPLEMENTATION.md；Report：reports/{REPORT}。
本报告不能自证最后writer退出，最终以外部收据及宿主成功返回为准。
"""
    p = ROOT / "reports" / REPORT
    if p.exists() and p.read_bytes() != text.encode("utf8"):
        raise ValueError("report number occupied")
    if not p.exists():
        p.write_text(text, encoding="utf8")
    ops.put("delivery/" + REPORT, p.read_bytes(), raw=True)


def git_receipt() -> None:
    ops.put(
        "control/git_final.json",
        dict(
            branch=ops.git("branch", "--show-current"),
            commit=ops.git("rev-parse", "HEAD"),
            upstream=ops.git("rev-parse", "@{upstream}"),
            remote=ops.git("remote", "get-url", "origin"),
            tracked=ops.git("status", "--short", "-uno"),
            untracked=ops.git("ls-files", "--others", "--exclude-standard").splitlines(),
            main_modified=False,
            tags_modified=False,
            merge_decision="USER",
            at=time.time(),
        ),
    )


def closeout() -> None:
    # This is the external witness, deliberately outside the registered work population.
    if ops.source.source_inventory() != ops.get("control/input_inventory.json"):
        raise ValueError("source changed after delivery")
    for name, fingerprint in ops.get("control/freeze.json")["files"].items():
        checked(ROOT / name, fingerprint)
    for entry in ops.get("control/expert_inputs_preproduction.json")["files"]:
        for side in ("primary", "backup"):
            checked(Path(entry[side]), entry["sha256"])
    locks = [
        dict(path=str(base / "controller.lock"), sha256=sha(base / "controller.lock"))
        for base in (ops.BASE_CONTROL, ops.CONTROL)
    ]
    proof = verify_exit([ops.BASE_CONTROL], locks)
    if proof["status"] != "PASS":
        raise ValueError("registered work still active")
    ops.put("control/external_exit.json", proof)
    files = []
    for p in sorted(ops.PRIMARY.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(ops.PRIMARY).as_posix()
        if rel in (
            ops.admin_path("control/final_inventory.json.gz"),
            ops.admin_path("control/delivery_seal.json"),
        ):
            continue
        digest = sha(p)
        checked(ops.BACKUP / rel, digest)
        if p.stat().st_size != (ops.BACKUP / rel).stat().st_size:
            raise ValueError("replica byte count differs")
        if os.path.samestat(p.stat(), (ops.BACKUP / rel).stat()):
            raise ValueError("replicas alias")
        files.append(dict(path=rel, bytes=p.stat().st_size, sha256=digest))
    if {p.relative_to(ops.BACKUP).as_posix() for p in ops.BACKUP.rglob("*") if p.is_file()} != {
        r["path"] for r in files
    }:
        raise ValueError("unexpected replica member")
    ops.put(
        "control/final_inventory.json.gz",
        gzip.compress(encoded(dict(files=files)), mtime=0),
        raw=True,
    )
    report_entry = ops.get("control/report_final_pointer.json")
    report = ops.PRIMARY / report_entry["path"]
    checked(report, report_entry["sha256"])
    ops.put(
        "control/delivery_seal.json",
        dict(
            status="SEALED",
            scientific_status=ops.get("control/status.json")["status"],
            states=len(artifacts()),
            continuations=sum(len(r["records"]) for r in artifacts()),
            supervised_updates=0,
            ppo_updates=0,
            new_source_games=0,
            source_unchanged=True,
            inventory_sha256=sha(ops.PRIMARY / ops.admin_path("control/final_inventory.json.gz")),
            report_sha256=sha(report),
            execution_commit=ops.get("control/freeze.json")["commit"],
            git_commit=ops.get("control/git_final.json")["commit"],
            external_exit_status=proof["status"],
            registered_population=proof["registered"],
            unknown_processes=proof["unknown"],
            heartbeat=ops.get("control/heartbeat_trigger.json"),
            heartbeat_deleted=ops.get("control/heartbeat_deleted.json"),
            witness_requires_successful_host_return=True,
            at=time.time(),
        ),
    )
    print("SEALED", len(files), proof["registered"], flush=True)


if __name__ == "__main__":
    {"deliver": deliver, "git": git_receipt, "close": closeout}[sys.argv[1]]()
