"""Publish a local evidence bundle from verified games. No evaluator imports."""

from __future__ import annotations

import csv
import gzip
import io
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
from following import stats
from statistics_cup import ci, collect, compute, dump, samples
from verify import BASE, FOCAL, JOINT, MAIN, OLD, ROOT, verify

Row = dict[str, Any]
NAME = {
    "EEE": "三个 Evolver",
    "EER": "两个 Evolver ＋ 随机",
    "EEH": "两个 Evolver ＋ 旧 AI",
    "ERH": "Evolver ＋ 随机 ＋ 旧 AI",
    "Mix": "三种混桌等权",
    "JE6": "E6",
    "JRandom": "随机",
    "JOld": "旧 AI",
    "JN0": "N0",
    "Joint": "四类第四席等权",
}
HNAME = dict(
    First="首个合法动作", Legacy="早期战略启发式", Strategic="跨轮战略启发式", Quarry="采石场建造"
)


def pct(x: float) -> str:
    return f"{100 * x:.1f}%"


def span(y: list[float]) -> str:
    return f"{y[1] * 100:.1f}～{y[2] * 100:.1f}%"


def gap(y: list[float]) -> str:
    return f"{100 * y[0]:+.1f} [{100 * y[1]:+.1f}, {100 * y[2]:+.1f}]"


def probs(z: Row, model: str) -> float:
    k = z["spec"]["seats"].index(model)
    return (1 / len(z["groups"][0])) if k in z["groups"][0] else 0.0


def extra(data: list[Row], report: Row) -> Row:
    m = report["meta"]
    n = m["per_cell"]
    picks = samples(n)
    bunches: Row = {}
    for group in ("Mix", "Joint"):
        sub: Row = {}
        for v in FOCAL if group == "Mix" else FOCAL[1:]:
            values = np.zeros(n)
            for z in data:
                p = z["spec"]
                if (group == "Mix" and p["group"] in MAIN[1:] and p["candidate"] == v) or (
                    group == "Joint" and p["group"] in JOINT
                ):
                    values[p["i"]] += probs(z, v) / (3 if group == "Mix" else 4)
            verify(abs(values.mean() - report["cells"][group][v]["first"]) < 1e-10, "mean")
            sub[v] = values
        pairs = {}
        for a, b in (
            ("B10", "A10"),
            ("B10", "C10"),
            ("C10", "A10"),
            ("A10", "N0"),
            ("B10", "N0"),
            ("C10", "N0"),
        ):
            if b not in sub:
                continue
            score = sub[a] - sub[b]
            rng = np.random.default_rng(12192027)
            blocks = score.reshape(-1, 4).mean(axis=1)
            indices = rng.integers(0, len(blocks), (20000, len(blocks)))
            one, batch = ci(score, picks), ci(blocks, indices)
            verify(abs(one[0] - batch[0]) < 1e-12, "inconsistent effect")
            batch[0] = one[0]
            pairs[a + "-" + b] = dict(opening=one, block=batch)
        bunches[group] = pairs
    # Keep Report319's failed cross-cell seating condition explicit.
    mismatch: Counter[str] = Counter()
    for start in range(0, len(data), 20):
        unit = data[start : start + 20]
        for j in range(4):
            a = unit[4 + j]["spec"]["seats"].index("Random")
            b = unit[12 + j]["spec"]["seats"].index("Random")
            mismatch["all"] += 1
            mismatch["moved"] += int(a != b)
    verify(mismatch["all"] == 4 * n and mismatch["moved"] == 4 * n, "declared deviation count")
    follow = stats(m["blocks"])
    for v in FOCAL[1:]:
        verify(
            abs(report["cells"]["Joint"][v]["craftsman"] - follow[v]["per_game"]) < 1e-12,
            "craftsman windows",
        )
    frames = {}
    for v in FOCAL:
        games = [z for z in data if z["spec"]["candidate"] == v and z["spec"]["group"] in MAIN[1:]]
        cnt: Counter[str] = Counter()
        for z in games:
            spec = z["spec"]
            seat = spec["seat"]
            for j, x in enumerate(spec["seats"]):
                if x != "E":
                    continue
                rank = {k: t for t, group in enumerate(z["groups"]) for k in group}
                key = (
                    "ahead"
                    if rank[seat] < rank[j]
                    else "tied"
                    if rank[seat] == rank[j]
                    else "behind"
                )
                cnt[key] += 1
        verify(cnt.total() == 5 * n, "expected E matchups")
        frames[v] = dict(cnt)
    head = [z for z in data if z["spec"]["group"] == "JN0"]
    verify(len(head) == n and all(set(z["spec"]["seats"]) == set(FOCAL) for z in head), "ABCN")
    duel: Row = {}
    for a in FOCAL:
        verify(
            set(Counter(z["spec"]["seats"].index(a) for z in head).values()) == {n // 4},
            "ABCN seats",
        )
        duel[a] = {}
        for b in FOCAL:
            if a == b:
                continue
            hist: Counter[str] = Counter()
            deltas = []
            for z in head:
                seats = z["spec"]["seats"]
                rank = {seats[k]: j for j, w in enumerate(z["groups"]) for k in w}
                delta = rank[b] - rank[a]
                hist["ahead" if delta > 0 else "tied" if delta == 0 else "behind"] += 1
                deltas.append(probs(z, a) - probs(z, b))
            duel[a][b] = dict(**hist, first_diff=ci(np.asarray(deltas), picks))
    return dict(pairs=bunches, positions=dict(mismatch), follow=follow, versus_e=frames, abcn=duel)


def tables(report: Row, supp: Row) -> str:
    m = report["meta"]
    n = m["per_cell"]
    cells = report["cells"]
    lines: list[str] = []
    add = lines.append
    add("## A10、B10、C10、N0 四强同桌")
    add(
        f"四个模型每局各坐一席，共 {n} 局，每个模型在四个物理席位上各打 {n // 4} 局。"
        "这些对局已包含在后文三版同桌的 N0 行，不能再相加。"
    )
    add(
        "|模型|首位|95% 区间|均名次|前二|第四|总分|分数片|面分|大楼奖励|\n"
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"
    )
    for v in (*FOCAL[1:], "N0"):
        b = cells["JN0"]["Guest" if v == "N0" else v]
        add(
            f"|{v}|{pct(b['first'])}|{span(b['ci'])}|{b['rank']:.2f}|{pct(b['top2'])}|"
            f"{pct(b['last'])}|{b['score']:.2f}|{b['chips']:.2f}|{b['printed']:.2f}|{b['bonus']:.2f}|"
        )
    add("\n两两比较依据同一四人局的最终名次，这里没有开两人局。差值为首位份额之差，单位为百分点。")
    add("|同桌对比|前者领先|同名次|后者领先|首位差与 95% 区间|\n|---|---:|---:|---:|---:|")
    for j, a in enumerate(FOCAL[1:], 1):
        for b in (*FOCAL[j + 1 :], "N0"):
            rec = supp["abcn"][a][b]
            add(
                f"|{a} 与 {b}|{rec.get('ahead', 0)}|{rec.get('tied', 0)}|"
                f"{rec.get('behind', 0)}|{gap(rec['first_diff'])}|"
            )
    add("\n## 同席替换")
    add(
        f"每格 {n} 局。每个开局只轮换焦点模型，其他三个对手、绝对位置和策略随机流保持一致。"
        f"三种混桌等权统计每版 {3 * n} 局，共享 {n} 个独立开局。另列三个 Evolver 作对照。"
    )
    add("|对手阵容|N0|A10|B10|C10|\n|---|---:|---:|---:|---:|")
    for group in (*MAIN, "Mix"):
        add("|" + NAME[group] + "|" + "|".join(pct(cells[group][v]["first"]) for v in FOCAL) + "|")
    add("\n**三种混桌的首位与分差**")
    add(
        "前二按规则名次计算，末位指名次为 4。对最强分差逐局取本席 VP 减其余最高 VP，"
        "对全桌分差减去其余三席均值。胜负仍按规则判定。"
    )
    add(
        "|模型|首位|95% 区间|独占首位|均名次|前二|末位|对最强|对全桌|\n"
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|"
    )
    for v, b in cells["Mix"].items():
        add(
            f"|{v}|{pct(b['first'])}|{span(b['ci'])}|{pct(b['sole'])}|{b['rank']:.2f}|"
            f"{pct(b['top2'])}|{pct(b['last'])}|{b['closest']:+.2f}|{b['margin']:+.2f}|"
        )
    add("\n**谁在混桌里拿第一**")
    add(
        f"每行合计 {n * 3} 个首位份额。最后一列按同桌每一个 Evolver 分别比较排名，"
        f"每版共 {n * 5} 次，顺序为领先、并列、落后。一次对局可能贡献两条比较。"
    )
    add("|版本|本模型|Evolver 合计|随机|旧 AI|对 Evolver 排名|\n|---|---:|---:|---:|---:|---:|")
    for v in FOCAL:
        w = supp["versus_e"][v]
        scores = [sum(report["wins"][v][g][t] for g in MAIN[1:]) for t in (v, "E", "Random", "Old")]
        add(
            "|"
            + v
            + "|"
            + "|".join(f"{x:.3f}".rstrip("0").rstrip(".") for x in scores)
            + f"|{w.get('ahead', 0)} / {w.get('tied', 0)} / {w.get('behind', 0)}|"
        )
    add("\n**按旧 AI 分组**")
    add(
        f"仅含旧 AI 的两类桌，每种旧 AI 每版 {n // 2} 局、{n // 4} 个开局。"
        "不同旧 AI 分到的开局不同，只作分组观察。"
    )
    add("|旧 AI|N0|A10|B10|C10|\n|---|---:|---:|---:|---:|")
    for b in OLD:
        add(
            "|"
            + HNAME[b]
            + "|"
            + "|".join(pct(report["legacy"][v][b]["first"]) for v in FOCAL)
            + "|"
        )
    add("\n## 三版同桌")
    add(
        f"A10、B10、C10 坐在同一桌，每轮只更换第四席。四种第四席各 {n} 局，"
        f"合计 {4 * n} 局，共享另一批 {n} 个开局。各行首位份额未舍入前合计 100%。"
    )
    add("|第四席|A10|B10|C10|第四席首位|\n|---|---:|---:|---:|---:|")
    for g in (*JOINT, "Joint"):
        add(
            "|"
            + NAME[g]
            + "|"
            + "|".join(pct(cells[g][v]["first"]) for v in (*FOCAL[1:], "Guest"))
            + "|"
        )
    add(
        "\n|模型|首位|95% 区间|均名次|末位|平均 VP|分数片|建筑面分|大楼奖励|\n"
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|"
    )
    for v in FOCAL[1:]:
        b = cells["Joint"][v]
        add(
            f"|{v}|{pct(b['first'])}|{span(b['ci'])}|{b['rank']:.2f}|{pct(b['last'])}|"
            f"{b['score']:.2f}|{b['chips']:.2f}|{b['printed']:.2f}|{b['bonus']:.2f}|"
        )
    add("\n|四类第四席合计|前者领先|同名次|后者领先|\n|---|---:|---:|---:|")
    for a, b in (
        ("B10", "C10"),
        ("B10", "A10"),
        ("C10", "A10"),
    ):
        h = report["direct"][a][b]
        add(f"|{a} 与 {b}|{h.get('ahead', 0)}|{h.get('tied', 0)}|{h.get('behind', 0)}|")
    add("\n## 同一开局的配对差")
    add(
        "百分点，前者减后者。方括号为描述性 95% 区间。主列按绝对席分层、同开局整体抽样，"
        "补充列按完整的四开局批次抽样，检查同批座序共享的影响。未做多重校正。"
    )
    add("|赛制|比较|开局配对|按批复核|\n|---|---|---:|---:|")
    for g in ("Mix", "Joint"):
        for pair, vv in supp["pairs"][g].items():
            add(f"|{NAME[g]}|{pair}|{gap(vv['opening'])}|{gap(vv['block'])}|")
    return "\n".join(lines).replace("。\n|", "。\n\n|")


def explain(report: Row, x: Row) -> str:
    m = report["meta"]
    n = m["per_cell"]
    r = m["replay"]
    lines = [
        "## 同桌时的打法",
        "以下均为探索性复盘。每局平均计数，交易净金为本人主动选商人时，"
        "角色积钱加本人卖货，减去其余三席平均卖货收入。小市场比例的分母包含所有对局。",
    ]
    add = lines.append
    add(
        "|模型|首栋小市场|选工匠|选船长|出货桶数|别人开船拿到的 VP|选商人|交易净金|\n"
        "|---|---:|---:|---:|---:|---:|---:|---:|"
    )
    for v in FOCAL[1:]:
        q = report["cells"]["Joint"][v]
        add(
            f"|{v}|{pct(q['market_first'])}|{q['craftsman']:.2f}|{q['captain']:.2f}|{q['shipped']:.2f}|"
            f"{q['follow_vp']:.2f}|{q['trader']:.2f}|{q['trader_net']:.2f}|"
        )
    add("\n**生产后谁拿到运输分**")
    add(
        "紧接角色按实际顺序跨轮取下一张。运输窗口从该次生产开始，截到下一次生产之前或终局。"
        "无船长时计零。下表含旧库存、角色和港口奖励，同一局的多次生产有关联。不能把窗口中的分数当成新货贡献。"
    )
    add(
        "|开生产的人|次数|紧接船长|紧接商人|A10 运输分|B10 运输分|C10 运输分|第四席运输分|\n"
        "|---|---:|---:|---:|---:|---:|---:|---:|"
    )
    for v in FOCAL[1:]:
        f = x["follow"][v]
        w = f["next"]
        add(
            f"|{v}|{f['n']}|{pct(w.get('captain', 0) / f['n'])}|{pct(w.get('trader', 0) / f['n'])}|"
            + "|".join(f"{f['chips'][k]:.2f}" for k in (*FOCAL[1:], "Guest"))
            + "|"
        )
    add("\n## 口径、完整性与局限")
    add(
        f"- {m['blocks']} 批，每批 80 局。正式共 {m['total']:,} 局，{m['seeds']} 个独立开局，"
        f"其中 {m['ties']} 局决胜后仍并列第一，按人数分摊首位。另有单进程冒烟 7 局、"
        "两次七路预验各 15 局，全部排除。载入同一局动作的校验不计新局。"
    )
    add(
        f"- Evolver 1.52 中随机抽到 {m['rows']} 个策略席位，覆盖 {m['distinct']} 个不同策略行。"
        "同桌无重复行。E6 固定第 6 行。本次只使用 1.52 中的不同策略。"
    )
    add(
        "- N0 是早期三成员融合。A10、B10、C10 都是每成员训练至 10,240 局的三成员融合。"
        "A10 额外记牌输入为零，B10 逐作物记牌，C10 用牌堆总量和公开盘面比例估计。"
        "模型与历史成绩见 [Report317](report317_PUBLIC_LAND_SCALE_RESULTS.md)，本轮不与其拼样本。"
    )
    add(
        f"- 每局先按语义动作核终局，再由独立脚本复核 {r['steps']:,} 个动作 ID。"
        f"随机玩家共有 {r['random_steps']:,} 步，{r['random_multi']:,} 步有多选，"
        f"{r['pass_allowed']:,} 次允许跳过且有替代行动，实际跳过 {r['passes']:,} 次。"
        "随机席在合法动作掩码中均匀抽取，配工和存货按微动作抽取，整套方案并非等概率。"
    )
    add(
        "- **排座偏差**。首轮复核发现 [Report319](report319_MIXED_CUP_DESIGN.md) "
        "要求的跨阵容随机席位一致性未通过。两名 Evolver 桌上，旧 AI 与随机占用相同位置。"
        "改为一名 Evolver 后，保留旧 AI 的位置，随机换到另一席。"
        f"受影响的配对为 {x['positions']['moved']} / {x['positions']['all']}。"
        "同一阵容内的模型替换与第四席轮换均通过。样本全保留，跨阵容只描述表现。"
    )
    add(
        f"- 每次按席位分层重抽 {n} 个开局，保留每个开局的全部版本与阵容。"
        "PCG64 种子 12192026，20,000 次，双侧分位数。补充批次重抽种子 12192027。"
        "结果不含重新训练的方差，不外推到真人、五人规则或所有对手。"
    )
    add(
        "- 数据来自 basic-4p-v2、动作 3、观察 2，执行提交 a27f0c0。"
        "核验入口见 [动作复核](../validation/mix1219/verify.py)、"
        "[统计](../validation/mix1219/statistics_cup.py)、"
        "[生产后跟踪](../validation/mix1219/following.py)。"
        "汇总见 [JSON](evidence/mix1219/summary.json)。模型、逐局动作与复核存档不进入 Git。"
    )
    return "\n\n".join(lines).replace("|\n\n|", "|\n|")


def single(path: Path, raw: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        with path.open("xb") as f:
            f.write(raw)
    verify(path.read_bytes() == raw, "refusing to replace " + str(path))


def publish() -> None:
    final = "--final" in sys.argv
    all_rows, m = collect(final)
    cells = compute(all_rows, m)
    x = extra(all_rows, cells)
    md = tables(cells, x) + "\n\n" + explain(cells, x)
    if final:
        dump(all_rows, cells, BASE / "summary")
        raw = gzip.decompress((BASE / "summary/seats.csv.gz").read_bytes())
        verify(len(list(csv.DictReader(io.StringIO(raw.decode())))) == m["total"] * 4, "seat count")
        single(BASE / "summary/seats.csv", raw)
        single(BASE / "summary/report-body.md", md.encode())
        single(
            ROOT / "reports/evidence/mix1219/summary.json",
            json.dumps(
                dict(**cells, extra=x),
                ensure_ascii=False,
                indent=1,
                allow_nan=False,
                sort_keys=True,
            ).encode()
            + b"\n",
        )
    print(m)
    print(md)


if __name__ == "__main__":
    publish()
