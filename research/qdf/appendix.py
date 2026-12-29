"""Render Chinese statistical tables from frozen CSV projections."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from behavior import EARLY, LEVELS, PERIODS, ROLES, M


def fmt(v: Any) -> str:
    if v is None:
        return "—"
    if type(v) is float:
        return f"{v:.2f}"
    return str(v)


def pct(v: Any) -> str:
    return "—" if v is None else f"{100 * v:.2f}%"


def interval(v: Any) -> str:
    return f"[{v[0] * 100:.2f}, {v[1] * 100:.2f}]"


def ratio(x: float, y: float) -> float | None:
    return x / y if y else None


def render(path: Path) -> None:
    data = json.loads((path / "summary.json").read_bytes())
    b = json.loads((path / "behavior.json").read_bytes())
    lines = []

    def say(s: str) -> None:
        lines.append(s + "\n")

    def row(*values: Any) -> None:
        lines.append("|" + "|".join(map(fmt, values)) + "|")

    def head(s: str) -> None:
        lines.append("")
        row(*s.split())
        row(*(["---"] * len(s.split())))

    def title(s: str) -> None:
        say("\n## " + s)

    say("# Q、D0、F0 冻结模型同桌实验 · 复核表")
    say(
        "百分比区间以 % 为单位，差值以百分点为单位。以下各表先列四强主桌，再列实配"
        "汇总、换人桌和等权敏感性。分摊首位率计入并列份额。末位含并列末位。"
    )
    tags = ["G1", "overall", "G2", "G3", "G4", "G5", "equal"]
    labels = [
        "G1 四强",
        "全赛程实配",
        "G2 固定 E6",
        "G3 随机动作",
        "G4 B10",
        "G5 随机专家",
        "五组等权",
    ]
    for g, label in zip(tags, labels, strict=True):
        v = data[g]
        title(label + " · " + str(v["n"]) + " 局")
        head("版本 首位率 95%区间 独冠 并冠 名次 前二 末位 VP 分片 面分 奖励 减另三席")
        for m, s in v["models"].items():
            row(
                m,
                pct(s["share"]),
                interval(s["ci"]),
                s.get("solo", "—"),
                s.get("joint", "—"),
                s["rank"],
                pct(s["top2"]),
                pct(s["last"]),
                s["vp"],
                s["chips"],
                s["face"],
                s["bonus"],
                s["margin"],
            )
        head("前者对后者 领先/平/落后 领先率 95%区间 平率 落后率 VP差 首位差 差95%区间 校正区间")
        for name, q in v["pairs"].items():
            row(
                name,
                "/".join(map(str, q["counts"])) if "counts" in q else "—",
                pct(q["lead"]),
                interval(q["ci"]),
                pct(q["tie"]),
                pct(q["behind"]),
                q["vp"],
                100 * q["diff"],
                interval(q["ci_diff"]),
                interval(q["adjusted"]) if "adjusted" in q else "—",
            )
    title("角色选择与经济")
    say(
        "每局均值。卖货含跟卖，积金仅计主动选交易商，净收益按本人积金加本人卖货减另三"
        "家卖货均值计算。小市、大市、工厂和海港列购买率。"
    )
    keys = [g + "/" + m for g in tags[:-1] for m in M if g + "/" + m in b]
    head(
        "桌/版 局 生产 船长 交易 建造 卖货 积金 净/局 净/次 矿数 省金 "
        "小市 大市 工厂 厂金 海港 港分 大楼 奖励"
    )
    for t in keys:
        r = b[t]
        row(
            t,
            r["n"],
            *[
                r[k]
                for k in (
                    "craftsman",
                    "captain",
                    "trader",
                    "builder",
                    "sales",
                    "trader_coins",
                    "net",
                )
            ],
            ratio(r["net"], r["trader"]),
            r["quarries"],
            r["save"],
            pct(r["small_market"]),
            pct(r["large_market"]),
            pct(r["factory"]),
            r["cash"],
            pct(r["harbor"]),
            r["harbor_vp"],
            r["large"],
            r["bonus"],
        )
    title("下一个实际选角者独赚至少 4 金")
    say(
        "收入含所取积金，其他三席均须为零。风险指本次可选交易商或轮末，且下一席事前可"
        "卖至少 3 金。可挡再要求交易商可选，己方能填末格或同货可卖且对方无启用办公"
        "室。截断指风险兑现选择交易后剩余不足三个阶段。末两列按本席全局有无一次风险独"
        "赚暴露分层，局数随列给出。"
    )
    head(
        "桌/版 风险数 可挡数 风险跨轮 选商 截断 全独赚/百局 风险独赚/百局 "
        "可挡独赚/百局 风险兑现率 可挡兑现率 有暴露局/首位 无暴露局/首位"
    )
    for t in keys:
        r = b[t]
        row(
            t,
            *[round(r[k] * r["n"]) for k in ["risk", "block", "risk_cross", "took", "cut"]],
            *[100 * r[k] for k in ("solo4", "risk4", "block4")],
            pct(ratio(r["risk4"], r["risk"])),
            pct(ratio(r["block4"], r["block"])),
            *[str(r[k][0]) + "/" + pct(r[k][1]) for k in ("risk41", "risk40")],
        )
    title("生产与航海")
    say(
        "主动及跟产按阶段计，实产为非零比例。种类和桶数以全部相应阶段为分母，桶数含特"
        "权。后接角色比例以存在下一实际选角的主动生产为分母。分片仅统计紧接船长的阶段"
        "。"
    )
    head("桌/版 主动/局 实产 种 桶 跟产/局 实产 种 桶 主动厂金/局 跟产厂金/局 运输桶/局")
    for t in keys:
        r = b[t]
        vals = []
        for k in ("active", "follow"):
            vals.extend(
                [
                    r[k],
                    pct(ratio(r[k + "_made"], r[k])),
                    ratio(r[k + "_types"], r[k]),
                    ratio(r[k + "_barrels"], r[k]),
                ]
            )
        row(t, *vals, r["active_income"], r["follow_income"], r["ship"])
    head(
        "桌/版 主动次数 跨轮 终截 接船次数 接船 接商 接产 其他 主动方片 其"
        "余人均片 片差 船长选择人片 接船跨轮 选择人及次数"
    )
    for t in keys:
        r = b[t]
        c = b["captain"].get(t.replace("overall/", "all/"), {})
        n = r["craftsman"] - r["end"]
        who = " ".join(k[3:] + "/" + str(v) for k, v in sorted(c.items()) if k.startswith("by_"))
        row(
            t,
            round(r["n"] * r["craftsman"]),
            round(r["n"] * r["cross"]),
            round(r["n"] * r["end"]),
            c.get("captain", 0),
            *[pct(ratio(r["next_" + k], n)) for k in ("captain", "trader", "craftsman", "other")],
            *[
                ratio(v, r["next_captain"])
                for v in (r["own_vp"], r["others_vp"], r["own_vp"] - r["others_vp"])
            ],
            ratio(c.get("vp_caller", 0), c.get("captain", 0)),
            c.get("cross_cap", 0),
            who,
        )
    say(
        "各席分片按生产发起者顺时针 0、1、2、3 位汇总。按版本合计见 behav"
        "ior.json 的 captain，逐次向量按绝对座位 0–3 见 rol"
        "es.csv。"
    )
    head("桌/版 船长阶段数 本席 顺1 顺2 顺3")
    for t in keys:
        c = b["captain"].get(t.replace("overall/", "all/"), {})
        row(
            t,
            c.get("captain", 0),
            *[ratio(c.get("vp_pos" + str(i), 0), c.get("captain", 0)) for i in range(4)],
        )
    title("海港和工厂购买机会")
    say(
        "曾可买和购买按席局，机会按合法选建筑时点。轮、实付、回款或加分按全部购入计，"
        "配工轮仅对已配工取均值。海港每次装船加 1 分，触发次数等于额外分片。"
    )
    head("桌/版 建筑 局 曾可买 机会 购买 占可买 购入轮 实付 已配工 配工轮 实收/笔 总实收")
    for t in keys:
        r = b[t]
        for k, name, z in (("factory", "工厂", "cash"), ("harbor", "海港", "harbor_vp")):
            row(
                t,
                name,
                r["n"],
                r[k + "_ever"],
                round(r[k + "_legal"] * r["n"]),
                r[k + "_count"],
                pct(ratio(r[k + "_count"], r[k + "_ever"])),
                r[k + "_round"],
                r[k + "_paid"],
                r[k + "_staffed"],
                r[k + "_staff"],
                ratio(r[z], r[k]),
                round(r[z] * r["n"]),
            )
    title("工厂回本与购前布局")
    say(
        "合计仅含五版自研模型，按购买笔数加权。即时可产受工人和供应约束，潜力按地和楼"
        "满配计算。每笔购入之后所有生产阶段含零产、跟产、未启用。回本按纯现金计算。前"
        "收和前回指最后一次建筑师选角开始前。回本次仅对已回本取均值，3次内、5次内与"
        "其他比例均以该行全部购买作分母。无建指之后没有建筑师阶段，无可建还包括本人没"
        "有可买建筑。补大指购后另买大建筑。"
    )
    category = {
        "single": "三种以上各一桶",
        "repeat": "三种以上有重复",
        "low": "至多两种",
        "none": "无记录",
    }
    for m in ["all", *M]:
        say("\n### " + ("五版合计" if m == "all" else m))
        f = b["fac/" + m]
        head(
            "购买子集 笔 购轮 即时 潜力 实付 首配 后产 启用 收金 前收 回本次 "
            "3次内 5次内 前回 终回 未配 零收 无建 无可建 补大"
        )
        items = (
            [("总计", "total")]
            + [(p, "period" + p) for p in PERIODS]
            + [(s + "种", "level" + s) for s in LEVELS]
            + [
                ("两种转三", "2to3"),
                ("两种未转三", "2low"),
                ("曾实产三种以上", "ever31"),
                ("未达三种", "ever30"),
            ]
            + [(category[z], "early" + z) for z in EARLY]
        )
        for label, k in items:
            z = f[k]
            row(
                label,
                z["n"],
                *[
                    z.get(x)
                    for x in "rd now potential cost staff remaining working "
                    "cash pre paid_at".split()
                ],
                *[
                    pct(z.get(x))
                    for x in "by3 by5 prepaid recovered inactive "
                    "zero no_later no_legal large".split()
                ],
            )
        say("购入时间交叉表，每格为购买笔数 / 末建前回本率 / 终局回本率。")
        head("购前或购后分类 1–8轮 9–12轮 13轮起")
        for label, k in items:
            if not k.startswith(("level", "ever3", "early")):
                continue
            vals = []
            for p in PERIODS:
                z = f[k + "/" + p]
                vals.append(
                    str(z["n"]) + "/" + pct(z.get("prepaid")) + "/" + pct(z.get("recovered"))
                )
            row(label, *vals)
        head("八轮末未购的即时布局 席局 物理潜力 后购笔 后购率 局均厂金")
        for key in EARLY:
            z = f["layout" + key]
            row(
                category[key] if key != "none" else "即时零产",
                z["n"],
                z["potential"],
                z["later"],
                pct(z["bought"]),
                z["cash"],
            )
    title("同轮同价同桶的描述性比较")
    say(
        "在购买轮、实付、购后总桶数（含特权）完全相同的层中比较，按层内两侧较少笔数加"
        "权，限两侧均有样本的层。左为低于三种，右为至少三种。购后总桶数及实产含未来信"
        "息，无法控制买前选择差异。"
    )
    head("版本 分类 层数 权重 左笔 右笔 左/右余产 左/右回款 左/右前回 左/右终回")
    for m in ["all", *M]:
        for k, name in (("cap_match", "即时"), ("real_match", "购后曾实产")):
            z = b["fac/" + m][k]
            row(
                m,
                name,
                z["strata"],
                z["weight"],
                z["low"]["purchases"],
                z["high"]["purchases"],
                *[
                    "/".join(
                        (pct if key in ("prepaid", "recovered") else fmt)(z[side].get(key))
                        for side in ("low", "high")
                    )
                    for key in ("n", "cash", "prepaid", "recovered")
                ],
            )
    title("各时段角色选择")
    say("选取次数 / 可选次数 / 选取率。按实际选角时尚余角色计算，轮数带沿用 D/F 的四轮分段。")
    head("桌/版 轮 选角 拓荒 市长 建造 生产 交易 船长 勘探")
    for t in keys:
        for j, band in enumerate(["1–4", "5–8", "9–12", "13+"], 1):
            c = b["roles"].get(t.replace("overall/", "all/") + "/" + str(j), {})
            vals = []
            for k in ROLES:
                num, den = c.get(k, 0), c.get(k + "_avail", 0)
                vals.append(f"{num}/{den}/{pct(ratio(num, den))}")
            row(t, band, c.get("choices", 0), *vals)
    (path / "tables.md").write_text("\n".join(lines) + "\n", encoding="utf8")


if __name__ == "__main__":
    render(Path(sys.argv[1]))
