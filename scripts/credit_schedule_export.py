"""Freeze finite schedules via the pure schedule AST; no scientific imports."""

# ruff: noqa: E402
from __future__ import annotations

import ast
import gzip
import hashlib
import itertools
import json
import os
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import copy_verified, encoded, io, sha

from scripts.audit_p2_credit_review import schedule_functions
from scripts.credit_ops import manifest, put


def main():
    m = manifest()
    source = ROOT / "src/puerto_rico/rl/expert_pool_credit.py"
    namespace = schedule_functions(ROOT)
    namespace.update(Any=Any, hashlib=hashlib, itertools=itertools, json=json)
    tree = ast.parse(source.read_text(encoding="utf-8"))
    names = {"seed", "choices", "training_episode", "evaluation_episode"}
    constants = {"CONTRACT", "ID", "GROUPS", "EXPERTS", "TABLES"}
    nodes = [
        n
        for n in tree.body
        if (isinstance(n, ast.FunctionDef) and n.name in names)
        or (
            isinstance(n, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id in constants for t in n.targets)
        )
    ]
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(source), "exec"), namespace)
    data = {}
    for distribution in ("S", "M"):
        relative = f"schedule/training_{distribution}.jsonl.gz"
        target = io(Path(m["primary"]) / relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        pending = target.with_suffix(".pending")
        digest = hashlib.sha256()
        with pending.open("xb") as out:
            with gzip.GzipFile(fileobj=out, mode="wb", mtime=0, compresslevel=1) as stream:
                for index in range(131076):
                    row = namespace["training_episode"](
                        index, namespace["seed"]("training", "paired"), distribution
                    )
                    raw = encoded(row)
                    digest.update(raw)
                    stream.write(raw)
            out.flush()
            os.fsync(out.fileno())
        os.link(pending, target)
        pending.unlink()
        copy_verified(target, Path(m["backup"]) / relative)
        data[distribution] = dict(
            path=relative, rows=131076, sha256=sha(target), uncompressed_sha256=digest.hexdigest()
        )
    evaluations = [
        namespace["evaluation_episode"](table, index, seat)
        for table in namespace["TABLES"]
        for index in range(4)
        for seat in range(4)
    ]
    put(
        "schedule/evaluation.json",
        dict(rows=evaluations, count=128, conditions=12, total_games=1536),
    )
    put(
        "control/schedule.json",
        dict(
            training=data,
            evaluation_sha256=sha(Path(m["primary"]) / "schedule/evaluation.json"),
            generator_sha256=sha(source),
            scope="finite prefixes; no policies sampled",
            root_seed=9400000,
        ),
    )


if __name__ == "__main__":
    main()
