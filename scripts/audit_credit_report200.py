"""Read sealed evaluation payloads; no policy loading, game execution or optimization."""

import hashlib
import json
import math
import statistics
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = Path("D:/PuertoRicoArtifacts/EXPERT_POOL_CREDIT_01")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    output = ROOT / "reports/assets/report201_review_evidence.json"
    if output.exists():
        raise RuntimeError("Preserve prior review evidence")
    conditions = {}
    inputs = {}
    for group in ("C0S", "C1S", "C0M", "C1M"):
        for mode in ("argmax", "sample"):
            condition = group + "_" + mode
            roles, available = Counter(), Counter()
            entropy, wins, ranks, blocks = [], [], [], [[], [], [], []]
            for table in range(1, 7):
                for index in range(4):
                    receipt = json.loads(
                        (ASSETS / f"eval/{condition}/T{table}/{index:02}.json").read_bytes()
                    )
                    path = ASSETS / receipt["payload"]
                    assert digest(path) == receipt["sha256"]
                    inputs[receipt["payload"]] = receipt["sha256"]
                    for game in json.loads(path.read_bytes())["games"]:
                        seat = game["spec"]["seat"]
                        groups = game["ranking_groups"]
                        position = next(i for i, row in enumerate(groups) if seat in row)
                        rank = 1 + sum(map(len, groups[:position]))
                        win = 1 / len(groups[0]) if position == 0 else 0
                        assert (rank, win) == (game["rank"], game["win"])
                        ranks.append(rank)
                        wins.append(win)
                        blocks[index].append(rank)
                        for row in game["diagnostics"]["records"]:
                            assert row["action"] in row["legal"]
                            if row["decision"] == "choose_role":
                                roles[row["action"]] += 1
                                available.update(row["legal"])
                                if len(row["legal"]) > 1:
                                    entropy.append(row["entropy"] / math.log(len(row["legal"])))
            assert len(ranks) == 96 and all(len(b) == 24 for b in blocks)
            conditions[condition] = dict(
                games=len(ranks),
                rank=statistics.mean(ranks),
                win=statistics.mean(wins),
                block_ranks=list(map(statistics.mean, blocks)),
                role_counts=dict(roles),
                role_availability=dict(available),
                normalized_role_entropy=statistics.mean(entropy),
            )
    effects = {}
    for name, a, b in [
        ("D_S", "C0S", "C1S"),
        ("D_M", "C0M", "C1M"),
        ("E_0", "C0S", "C0M"),
        ("E_1", "C1S", "C1M"),
    ]:
        left, right = conditions[a + "_sample"], conditions[b + "_sample"]
        effects[name] = dict(
            mean=left["rank"] - right["rank"],
            blocks=[x - y for x, y in zip(left["block_ranks"], right["block_ranks"], strict=True)],
        )
    original = json.loads((ASSETS / "analysis/export01/final.json").read_bytes())
    for name, value in effects.items():
        assert abs(value["mean"] - original["effects"][name]["mean"]) < 1e-12
    sources = [
        "src/puerto_rico/rl/expert_pool_credit.py",
        "src/puerto_rico/rl/expert_pool_credit_train.py",
        "src/puerto_rico/rl/expert_pool_credit_gae.py",
        "scripts/credit_work.py",
        "scripts/credit_evaluation.py",
        "scripts/credit_analysis.py",
    ]
    result = dict(
        status="PASS_WITH_LIMITATIONS",
        scope="192 existing blocks / 768 games, main six tables; no new replay or optimization",
        conditions=conditions,
        effects=effects,
        payload_hashes=inputs,
        source_hashes={p: digest(ROOT / p) for p in sources},
        sealed_result_sha256=digest(ASSETS / "analysis/export01/final.json"),
    )
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(dict(status=result["status"], blocks=len(inputs), effects=effects)))


if __name__ == "__main__":
    main()
