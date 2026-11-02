"""Independent immutable metadata for the authorized noon role diagnostic."""

# ruff: noqa: E402
from __future__ import annotations

import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, cast

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import checked, encoded, io, publish, publish_bytes, read, sha

ID = "EXPERT_POOL_ROLE_DIAG_01"
CONTROL = ROOT / "runs/engineering_validation/expert_pool_role_diag_01/rev02"
OLD = ROOT / "runs/engineering_validation/expert_pool_credit_followup_01"
TABLES = tuple(f"T{i}" for i in range(1, 7))
CONDITIONS = ("C0M_64", "C0M_128", "C1M_64", "C1M_128")


def cutoff(clock: str) -> float:
    return datetime.fromisoformat(f"2026-11-02T{clock}:00+08:00").timestamp()


def manifest() -> dict[str, Any]:
    return cast(dict[str, Any], read(CONTROL / "manifest.json"))


def put(relative: str, value: Any) -> str:
    if time.time() >= cutoff("11:45"):
        raise TimeoutError("role diagnostic writer cutoff")
    m, data = manifest(), encoded(value)
    paths = [Path(m[k]) / relative for k in ("primary", "backup")]
    for p in paths:
        publish_bytes(p, data)
    checked(paths[1], sha(paths[0]))
    if os.path.samestat(io(paths[0]).stat(), io(paths[1]).stat()):
        raise ValueError("aliased replicas")
    return str(sha(paths[0]))


def get(relative: str) -> dict[str, Any]:
    m = manifest()
    paths = [Path(m[k]) / relative for k in ("primary", "backup")]
    checked(paths[1], sha(paths[0]))
    return cast(dict[str, Any], read(paths[0]))


def old_block(condition: str, mode: str, table: str, index: int) -> dict[str, Any]:
    old = read(OLD / "manifest.json")
    name = f"eval/F3/{condition}_{mode}/{table}/{index:02}.json"
    a, b = [Path(old[k]) / name for k in ("primary", "backup")]
    checked(b, sha(a))
    receipt = read(a)
    for key in ("primary", "backup"):
        checked(Path(old[key]) / receipt["payload"], receipt["sha256"])
    data = read(Path(old["primary"]) / receipt["payload"])
    if len(data["games"]) != 4:
        raise ValueError("incomplete inherited block")
    return dict(receipt=receipt, data=data)


def check_freeze() -> None:
    e = get("control/execution.json")
    checked(CONTROL / "manifest.json", e["manifest_sha256"])
    for name, digest in e["files"].items():
        checked(ROOT / name, digest)


def prepare() -> None:
    if CONTROL.exists() or time.time() >= cutoff("10:40"):
        raise ValueError("used identity or engineering cutoff")
    old = read(OLD / "manifest.json")
    from scripts.followup_ops import context

    ctx = context(old["context"]["source"])
    seal = read(Path(old["primary"]) / "control/delivery_seal01.json")
    checked(
        Path(old["backup"]) / "control/delivery_seal01.json",
        sha(Path(old["primary"]) / "control/delivery_seal01.json"),
    )
    if seal["status"] != "SEALED":
        raise ValueError("parent not sealed")
    from experiment_ops.native import verify_exit

    proof = verify_exit(
        [OLD], [dict(path=str(OLD / "controller.lock"), sha256=sha(OLD / "controller.lock"))]
    )
    if proof["status"] != "PASS":
        raise ValueError("parent still alive")
    sources = {}
    parent = read(Path(old["parent"]) / "manifest.json")
    for condition in CONDITIONS:
        group, update = condition.split("_")
        row = (
            old["sources"][group]
            if update == "64"
            else read(Path(old["primary"]) / f"runs/{group}/receipts/0128.json")
        )
        roots = parent if update == "64" else old
        paths = {k: str(Path(roots[k]) / row["checkpoint"]) for k in ("primary", "backup")}
        for p in paths.values():
            checked(Path(p), row["checkpoint_sha256"])
        sources[condition] = dict(
            paths=paths, sha256=row["checkpoint_sha256"], group=group, updates=int(update)
        )
    m = dict(
        protocol=ID,
        context=ctx,
        created_at=time.time(),
        parent_manifest_sha256=sha(OLD / "manifest.json"),
        parent_seal_sha256=sha(Path(old["primary"]) / "control/delivery_seal01.json"),
        primary=f"D:/PuertoRicoArtifacts/{ID}",
        backup=f"C:/Users/Lenovo/PuertoRicoArtifactBackup/{ID}",
        experts=old["experts"],
        sources=sources,
        window={
            k: cutoff(t)
            for k, t in dict(
                engineering_end="10:40",
                compute_end="11:20",
                report_end="11:40",
                writer_end="11:45",
                verify_end="11:50",
                hard_end="12:00",
            ).items()
        },
        authorization_sha256=sha(ROOT / "prompts/prompt150_EXPERT_POOL_ROLE_DIAGNOSTIC_NOON.md"),
    )
    publish(CONTROL / "manifest.json", m)
    put("control/manifest.json", m)
    put("control/parent_exit.json", proof)
    put(
        "control/inherited_history00.json",
        read(Path(old["primary"]) / "control/inherited_history05.json"),
    )
    # This task uses recorded evaluation scenes; no new training RNG domain is introduced.
    selection = []
    for c, condition in enumerate(CONDITIONS):
        for table in TABLES:
            for i in range(4):
                block = old_block(condition, "sample", table, i)
                seat = (c + i) % 4
                game = block["data"]["games"][seat]
                eligible = [
                    j
                    for j, r in enumerate(game["diagnostics"]["records"])
                    if r["decision"] == "choose_role" and len(r["legal"]) > 1
                ]
                if len(eligible) < 2:
                    raise ValueError("fewer than two eligible roles; substitution forbidden")
                selection.append(
                    dict(
                        condition=condition,
                        table=table,
                        index=i,
                        seat=seat,
                        payload_sha256=block["receipt"]["sha256"],
                        records=[eligible[len(eligible) // 3], eligible[2 * len(eligible) // 3]],
                    )
                )
    put("control/state_selection.json", dict(games=96, states=192, rows=selection))
    print("REGISTERED 192 fixed states", flush=True)


def freeze() -> None:
    if time.time() >= cutoff("10:40"):
        raise TimeoutError("engineering cutoff")
    if subprocess.check_output(["git", "diff", "HEAD", "--stat"], cwd=ROOT, text=True).strip():
        raise ValueError("uncommitted execution source")
    files = subprocess.check_output(["git", "ls-files"], cwd=ROOT, text=True).splitlines()
    selected = [
        n
        for n in files
        if n.endswith(".py") and n.startswith(("src/", "scripts/", "experiment_ops/"))
    ]
    put(
        "control/execution.json",
        dict(
            commit=subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
            ).strip(),
            manifest_sha256=sha(CONTROL / "manifest.json"),
            files={n: sha(ROOT / n) for n in selected},
        ),
    )


if __name__ == "__main__":
    {"prepare": prepare, "freeze": freeze}[sys.argv[1]]()
