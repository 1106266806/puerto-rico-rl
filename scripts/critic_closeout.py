"""Read frozen evaluation records to report independent-policy value calibration."""

# ruff: noqa: E402
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
import numpy as np

from scripts import critic_ops as ops


def calibration(rows):
    values = np.array(rows, dtype=np.float64)
    v, r = values[:, 0], values[:, 1]
    error = v - r
    return dict(
        n=len(rows),
        bias=float(error.mean()),
        mae=float(abs(error).mean()),
        rmse=float(np.sqrt((error**2).mean())),
        explained_variance=None if r.var() < 1e-12 else float(1 - error.var() / r.var()),
        target_variance=float(r.var()),
    )


def main():
    result = {}
    sources = []
    aggregate = defaultdict(list)
    from experiment_ops.core import sha

    for root in ("evaluation", "midpoint"):
        for path in sorted((ops.PRIMARY / root).rglob("*.json")):
            receipt = ops.get(path.relative_to(ops.PRIMARY).as_posix())
            if receipt["mode"] != "sample" or receipt["table"] not in ("D1", "D2", "D3", "D7"):
                continue
            groups = defaultdict(list)
            for game in ops.load(receipt["payload"], receipt["sha256"]):
                for row in game["critic_calibration"]:
                    groups["all"].append((row["value"], game["terminal_rank"]))
                    groups[row["stage"] + "/" + row["decision"]].append(
                        (row["value"], game["terminal_rank"])
                    )
            key = (
                root
                + "/"
                + receipt["condition"]
                + "/"
                + receipt["table"]
                + f"/{receipt['index']:03}"
            )
            result[key] = {k: calibration(v) for k, v in groups.items()}
            for cell, pairs in groups.items():
                aggregate[
                    root + "/" + receipt["condition"] + "/" + receipt["table"] + "/" + cell
                ].extend(pairs)
            sources.append(dict(path=path.relative_to(ops.PRIMARY).as_posix(), sha256=sha(path)))
    ops.put(
        "analysis/value_calibration.json",
        dict(
            groups=result,
            pooled={key: calibration(rows) for key, rows in aggregate.items()},
            sources=sources,
            new_updates=0,
            new_games=0,
            scope="own frozen sample policy trajectories; stages 1-6/7-12/13+; "
            "not counterfactual labels",
        ),
    )


if __name__ == "__main__":
    main()
