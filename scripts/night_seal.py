"""Seal primary and backup after all controllers have demonstrably exited."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from r40_ops import DIRS, encode, exclusive, pair, read
from r40_plan import require, sha


def close() -> None:
    with exclusive(DIRS[0] / "controller.lock"), exclusive(DIRS[0] / "science.lock"):
        # Standalone read-only checks write their local native logs outside the controller.
        for rev in ("close01", "export01", "fctaudit01", "r2audit01"):
            folder = DIRS[0] / "ops" / rev
            closed = json.loads((folder / "closed.json").read_bytes())
            require(closed["empty"] and closed["exit_code"] == 0, "review exit")
            for file in folder.iterdir():
                if file.is_file():
                    pair(file.relative_to(DIRS[0]).as_posix(), file.read_bytes())
        exits = {}
        for path in (DIRS[0] / "ops").rglob("closed.json"):
            rel = path.relative_to(DIRS[0]).as_posix()
            info = json.loads(read(rel))
            require(info["empty"], "job not empty")
            for pid, created in info.pop("population").items():
                import psutil

                try:
                    require(
                        abs(psutil.Process(int(pid)).create_time() - created) > 0.001, "live owner"
                    )
                except psutil.NoSuchProcess:
                    pass
            exits[rel] = info
        for layer in ("observer", "driver"):
            for rev in ["p02", "r2prod01", "fctprod01", "repprod01", "deep01"]:
                require(
                    exits[f"ops/{rev}/{layer}/closed.json"]["exit_code"] == 0, "unexpected exit"
                )
        totals: dict = {}
        for p in sorted((DIRS[0] / "review/deep").glob("*.json")):
            for row in json.loads(read(p.relative_to(DIRS[0]).as_posix())):
                tab = totals.setdefault(row["label"], Counter())
                for k in ("n", "actions", "choices"):
                    tab[k] += row[k]
        checked: Counter = Counter()
        moves: Counter = Counter()
        for p in sorted((DIRS[0] / "review/opponents").glob("[0-9]*.json")):
            for rec in json.loads(read(p.relative_to(DIRS[0]).as_posix())):
                k = rec["key"].rsplit("/", 1)[0]
                checked[k] += 1
                moves[k] += rec["n"]
        entries = {}
        for part in (
            "inputs",
            "science",
            "engineering",
            "models",
            "objects",
            "N_research",
            "Rep",
            "R2",
            "FCT",
            "review",
            "ops",
        ):

            def paths(r: Path, part: str = part) -> set:
                return {
                    p.relative_to(r).as_posix()
                    for p in (r / part).rglob("*")
                    if p.is_file() and p.suffix not in (".lck", ".lock", ".pyc")
                }

            a, b = [paths(r) for r in DIRS]
            require(a == b, "tree mismatch " + str(a ^ b)[:300])
            for name in sorted(a):
                entries[name] = sha(read(name))
        for p in DIRS[0].iterdir():
            if (
                p.is_file()
                and p.suffix in (".json", ".zip")
                and p.name not in ("night_manifest.json", "night_summary.json")
            ):
                entries[p.name] = sha(read(p.name))
        for path in (DIRS[0] / "faults").rglob("*"):
            if path.is_file() and "temporary" not in path.parts:
                name = path.relative_to(DIRS[0]).as_posix()
                entries[name] = sha(read(name))
        for name, digest in json.loads(read("checksums.json")).items():
            require(entries[name] == digest, "initial ledger")
        for name, digest in json.loads(read("FCT/verified.json"))["sha256"].items():
            require(entries[name] == digest, "follow-up ledger")
        final = pair("night_manifest.json", encode(entries))
        data = dict(
            files=len(entries),
            manifest=final,
            exit=exits,
            deep=totals,
            rival=checked,
            rival_moves=moves,
            replication=json.loads(read("Rep/verified.json")),
            bundle=json.loads(read("N_cold.json")),
        )
        print("summary", pair("night_summary.json", encode(data)), flush=True)
        print(
            len(entries),
            final,
            sum(v["n"] for v in totals.values()),
            sum(checked.values()),
            sum(moves.values()),
            flush=True,
        )


if __name__ == "__main__":
    close()
