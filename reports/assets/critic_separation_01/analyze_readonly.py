"""Read sealed data only; no model, engine, replay, or optimizer imports."""

import gzip
import hashlib
import io
import json
import pickle
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

ROOT = Path("D:/PuertoRicoArtifacts/EXPERT_POOL_CRITIC_SEPARATION_01")
BACKUP = Path("F:/PuertoRicoArtifactBackup/EXPERT_POOL_CRITIC_SEPARATION_01")
OUT = Path(__file__).resolve().parent


class PlainData(pickle.Unpickler):
    def find_class(self, module, name):
        raise ValueError(f"Non-data pickle object: {module}.{name}")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(name):
    return json.loads((ROOT / name).read_bytes())


def macro(table, key):
    return mean(
        mean(table[t][key] for t in ts)
        for ts in [("D1", "D2"), ("D3", "D4"), ("D5", "D6", "D7", "D8")]
    )


def main():
    summary = read("analysis/summary.json")
    review = read("delivery/saved_record_review.json")
    identity = read("delivery/report_identity.json")
    digest = sha((ROOT / "analysis/summary.json").read_bytes())
    assert digest == identity["summary_sha256"] == review["original_summary_sha256"]
    assert sha((BACKUP / "analysis/summary.json").read_bytes()) == digest
    sources = []
    for source in review["sources"]:
        assert sha((ROOT / source["path"]).read_bytes()) == source["sha256"]
    table_games = defaultdict(list)
    for receipt_path in sorted((ROOT / "evaluation").glob("*/H_role/*/*.json")):
        receipt = json.loads(receipt_path.read_bytes())
        raw = (ROOT / receipt["payload"]).read_bytes()
        assert sha(raw) == receipt["sha256"]
        games = PlainData(io.BytesIO(gzip.decompress(raw))).load()
        assert len(games) == receipt["games"] == 4
        assert sorted(g["spec"]["seat"] for g in games) == [0, 1, 2, 3]
        table_games[receipt["condition"], receipt["table"]].extend(games)
        sources.append({"path": receipt["payload"], "sha256": receipt["sha256"]})
    assert sum(map(len, table_games.values())) == 3872
    groups = {
        "P": [f"P{i}" for i in range(3)],
        **{a: [f"{a}_s{i}" for i in range(3)] for a in ["S", "D"]},
        "E6": ["E6"],
        "Strategic": ["Strategic"],
    }
    raw_tables = defaultdict(dict)
    for (condition, table), games in table_games.items():
        metrics = [
            g["trajectory"]["boundaries"]["terminal"]["players"][g["spec"]["seat"]]["metrics"]
            for g in games
        ]
        row = {
            k: mean(m[k] for m in metrics)
            for k in [
                "score",
                "vp",
                "building_points",
                "large_bonus",
                "sale_income",
                "build_spend",
                "produced",
                "shipped",
            ]
        }
        row.update(
            rank=mean(g["rank"] for g in games),
            win=mean(g["win"] for g in games),
            cash_in=mean(g["strategy_diagnostic"]["opportunities"]["cash_in_total"] for g in games),
        )
        for k, v in row.items():
            assert abs(v - review["tables"][condition][table][k]) < 1e-12
        for k in ["rank", "win", "score"]:
            assert abs(row[k] - summary["mean"][condition][table][k]) < 1e-12
        raw_tables[condition][table] = row
    economics, d2, per_table = {}, {}, {}
    for group, conditions in groups.items():
        economics[group] = {
            k: mean(macro(raw_tables[c], k) for c in conditions)
            for k in raw_tables[conditions[0]]["D1"]
        }
        for k, value in economics[group].items():
            assert abs(value - review["economy_family_weighted"][group][k]) < 1e-12
        per_table[group] = {
            t: mean(raw_tables[c][t]["rank"] for c in conditions) for t in raw_tables[conditions[0]]
        }
        games = [g for c in conditions for g in table_games[c, "D2"]]
        early, large = Counter(), Counter()
        for g in games:
            for rnd in g["economy_diagnostic"]["first_six_rounds"]:
                early.update(rnd["opportunities"])
            buildings = list(g["strategy_diagnostic"]["large"].values())
            for key in ["first_offer", "purchased", "occupied"]:
                large[key] += any(b[key] is not None for b in buildings)
            large["terminal_occupied"] += any(b["terminal_occupied"] for b in buildings)
        d2[group] = {
            "games": len(games),
            "early_counts": dict(early),
            "large_any_game_counts": dict(large),
            "economy": {
                k: mean(raw_tables[c]["D2"][k] for c in conditions) for k in economics[group]
            },
            "positive_cash_pass_rate": early["positive_cash_pass"] / early["positive_cash_offer"]
            if early["positive_cash_offer"]
            else None,
        }
    result = dict(
        new_games=0,
        new_updates=0,
        new_policy_inferences=0,
        checked_saved_receipts=len(review["sources"]),
        checked_h_role_games=3872,
        summary_sha256=digest,
        source_payloads=sources,
        economy=economics,
        d2=d2,
        table_rank=per_table,
        mechanisms=summary["mechanisms"],
        practical=summary["practical"],
        sensitivity=summary["sensitivity"],
        training=review["training"],
        calibration=review["calibration_own_policy_row_weighted"],
        probes=review["public_probes_count_weighted"],
    )
    (OUT / "analysis.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {k: result[k] for k in ["checked_saved_receipts", "checked_h_role_games", "d2"]},
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
