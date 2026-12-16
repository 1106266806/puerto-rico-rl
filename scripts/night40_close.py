"""Finalize R40 immutable data integrity records without exporting raw games."""

import json

from night40_review import receipt
from r40_ops import DIRS, encode, exclusive, guard, pair, read
from r40_plan import require, sha


def finalize() -> None:
    with exclusive(DIRS[0] / "controller.lock"):
        guard(600)
        selection = json.loads(read("science/selection.json"))
        data = {
            "confirmation": json.loads(read("science/confirmation.json")),
            "audit": json.loads(read("review/recomputed.json")),
            "decision": json.loads(read("science/decision.json")),
            "counts": json.loads(read("science/complete.json")),
            "selection": selection,
            "diagnostics": json.loads(read("review/diagnostics.json")),
        }
        data["decision"].pop("blocks")
        data["decision"].pop("lineups")
        data["training"] = {}
        data["transfer"] = {}
        for name in selection["models"]:
            data["transfer"][name] = {
                t: json.loads(read(f"science/results/{t}/{name}.json"))
                for t in ("dev", "E6", "Strategic")
            }
            if name == "Elite":
                continue
            summary = json.loads(read(f"science/{name}/summary.json"))
            records = [receipt(f"{name}/step{i:03}") for i in range(1, 129)]
            summary["updates"] = [r["report"] for r in records]
            for r in records:
                require(sha(read(r["model"][0])) == r["model"][1], "checkpoint")
            data["training"][name] = summary
        for name in ["review01", "audit01"]:
            folder = DIRS[0] / "ops" / name
            for path in folder.iterdir():
                pair(path.relative_to(DIRS[0]).as_posix(), path.read_bytes())
        data["exit"] = {
            k: json.loads(read(f"ops/{k}/closed.json"))
            for k in (
                "p01/driver",
                "p01/observer",
                "p02/driver",
                "p02/observer",
                "q01/driver",
                "q01/observer",
                "review01",
                "audit01",
            )
        }
        for r in data["exit"].values():
            r.pop("population")
        pair("review/results.json", encode(data))
        names = {}
        for part in (
            "inputs",
            "science",
            "objects",
            "models",
            "engineering",
            "review",
            "ops/p01",
            "ops/p02",
            "ops/q01",
            "ops/audit01",
            "ops/review01",
        ):
            for path in (DIRS[0] / part).rglob("*"):
                if not path.is_file() or path.name == "lease.lck":
                    continue
                name = path.relative_to(DIRS[0]).as_posix()
                names[name] = sha(read(name))
        for name in (
            "freeze.json",
            "freeze-lease01.json",
            "faults/accepted.json",
            "faults/lease01.json",
        ):
            names[name] = sha(read(name))
        print(len(names), pair("checksums.json", encode(names)), flush=True)


if __name__ == "__main__":
    finalize()
