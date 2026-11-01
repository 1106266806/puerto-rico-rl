"""Read-only analysis of sealed P2 JSON and schedule AST; no Torch or game sampling.

Writes only a new, explicitly named audit JSON. Does not import training modules.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import itertools
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean
from typing import Any


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path: Path) -> Any:
    return json.loads(path.read_bytes())


def schedule_functions(root: Path) -> dict[str, Any]:
    """Execute only the inspected pure schedule functions and literal M/E tuples."""
    path = root / "src/puerto_rico/rl/expert_pool_p2.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = {"seed", "combinations", "opponents", "training_episode"}
    nodes = [
        node
        for node in tree.body
        if (isinstance(node, ast.FunctionDef) and node.name in names)
        or (
            isinstance(node, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id in {"M", "E"} for t in node.targets)
        )
    ]
    assert len(nodes) == 6
    namespace: dict[str, Any] = dict(Any=Any, hashlib=hashlib, itertools=itertools, json=json)
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec"), namespace)
    return namespace


def run(root: Path, assets: Path) -> dict[str, Any]:
    source = root / "src/puerto_rico/rl/expert_pool_p2.py"
    functions = schedule_functions(root)
    schedule = {}
    for table in ("T1", "T2", "T3", "T4"):
        rows = [functions["training_episode"](i, 73) for i in range(1728)]
        rows = [r for r in rows if r["table"] == table]
        combinations_by_seat = {
            str(seat): sorted({tuple(sorted(r["opponents"])) for r in rows if r["seat"] == seat})
            for seat in range(4)
        }
        schedule[table] = dict(
            episodes=len(rows),
            marginal_seats=dict(Counter(r["seat"] for r in rows)),
            all_combinations=len(functions["combinations"](table)),
            combinations_by_seat=combinations_by_seat,
            distinct_ordered_by_seat={
                str(s): len({tuple(r["opponents"]) for r in rows if r["seat"] == s})
                for s in range(4)
            },
        )
    proposed_schedule_checks = {}
    for table in ("T1", "T2", "T3", "T4"):
        choices = sorted(functions["combinations"](table))
        size = len(choices)
        joint = Counter()
        seats = []
        # Pure design check only: does not create an execution schedule/manifest.
        for j in range(24 * size):
            group = j // 4
            c, q = group % size, group // size
            seat, permutation = j % 4, (q + c) % 6
            joint[c, permutation, seat] += 1
        assert len(joint) == 24 * size and set(joint.values()) == {1}
        for j in range(864):
            seats.append(j % 4)
        for start in range(0, 864, 72):
            assert Counter(seats[start : start + 72]) == dict.fromkeys(range(4), 18)
        proposed_schedule_checks[table] = dict(
            joint_cycle=24 * size,
            each_combo_permutation_seat_once=True,
            twelve_72_episode_seat_blocks_balanced=True,
        )
    training = {}
    consumed: dict[str, str] = {str(source): digest(source)}
    for relative in (
        "src/puerto_rico/rl/expert_pool_p2_train.py",
        "src/puerto_rico/rl/ppo.py",
        "src/puerto_rico/rl/rewards.py",
        "src/puerto_rico/rl/env.py",
        "src/puerto_rico/rl/action_codec.py",
        "scripts/p2_diag_storage_eval.py",
        "reports/report195_EXPERT_POOL_P2_DIAGNOSTIC_DELIVERY.md",
    ):
        consumed[str(root / relative)] = digest(root / relative)
    for arm in "AB":
        games = []
        for update in range(1, 65):
            path = assets / "EXPERT_POOL_P2_01" / f"runs/{arm}_pilot_0/receipts/{update:04}.json"
            receipt = read(path)
            consumed[str(path)] = digest(path)
            assert receipt["updates"] == update and receipt["samples"] == update * 2048
            games.extend(receipt["metrics"]["games"])
        assert len({g["spec"]["episode"] for g in games}) == len(games)
        by_table = {}
        for table in ("T1", "T2", "T3", "T4"):
            subset = [g for g in games if g["spec"]["table"] == table]
            rewards = []
            lengths = []
            for game in subset:
                groups = game["ranking_groups"]
                index = next(i for i, group in enumerate(groups) if game["spec"]["seat"] in group)
                rewards.append(1.0 if len(groups) == 1 else 1 - 2 * index / (len(groups) - 1))
                lengths.append(game["micro_actions"] - game["expert_actions"])
            by_table[table] = dict(
                games=len(subset),
                ranks=dict(Counter(g["rank"] for g in subset)),
                rewards=dict(Counter(str(round(r, 8)) for r in rewards)),
                mean_learner_steps=mean(lengths),
                completed_learner_steps=sum(lengths),
                mean_rank=mean(g["rank"] for g in subset),
            )
        training[arm] = dict(games=len(games), tables=by_table)

    base = assets / "EXPERT_POOL_P2_DIAG_01"
    revised = base / "revisions/storage_int_v2"
    seal = read(revised / "control/delivery_seal01.json")
    assert (
        digest(root / "reports/report195_EXPERT_POOL_P2_DIAGNOSTIC_DELIVERY.md")
        == seal["report_sha256"]
    )
    assert digest(revised / "analysis/diagnostic.json") == seal["analysis_sha256"]
    diagnostics = {}
    for arm in "AB":
        condition = f"{arm}_final_sample"
        accum: dict[str, list[Any]] = defaultdict(list)
        for table in range(1, 7):
            for index in range(4):
                rel = f"eval/{condition}/T{table}/{index:02}.receipt.json"
                inherited = revised / f"inheritance/{condition}/T{table}/{index:02}.json"
                data_root = base if inherited.exists() else revised
                receipt_path = data_root / rel
                receipt = read(receipt_path)
                payload_path = data_root / receipt["payload"]
                payload_sha = digest(payload_path)
                assert payload_sha == receipt["sha256"]
                if inherited.exists():
                    proof = read(inherited)
                    assert payload_sha == proof["source_payload_sha256"]
                    assert digest(receipt_path) == proof["source_receipt_sha256"]
                consumed[str(receipt_path)] = digest(receipt_path)
                consumed[str(payload_path)] = payload_sha
                for game in read(payload_path)["games"]:
                    records = game["diagnostics"]["records"]
                    # Positive means the focal action was committed and advance ran;
                    # magnitude includes expert actions and must NOT be used as a clock.
                    boundaries = [r["semantic_actions_advanced"] > 0 for r in records]
                    assert boundaries[-1]
                    assert all(r["reward"] == 0 for r in records[:-1])
                    accum["steps"].append(len(records))
                    accum["semantic_decisions"].append(sum(boundaries))
                    accum["forced"].append(sum(len(r["legal"]) == 1 for r in records))
                    accum["nonforced"].append(sum(len(r["legal"]) > 1 for r in records))
                    accum["mayor_nonforced"].append(
                        sum(
                            r["decision"] == "colonist_allocation" and len(r["legal"]) > 1
                            for r in records
                        )
                    )
                    accum["decisions_seen"].extend(r["decision"] for r in records)
                    accum["micro_start_discount"].append(0.99 ** (len(records) - 1))
                    accum["semantic_start_discount"].append(0.99 ** sum(boundaries[:-1]))
                    accum["micro_terminal_trace"].append((0.99 * 0.95) ** (len(records) - 1))
                    accum["semantic_terminal_trace"].append((0.99 * 0.95) ** sum(boundaries[:-1]))
        diagnostics[condition] = {
            key: dict(count=len(values), total=sum(values), mean=mean(values))
            for key, values in accum.items()
            if key != "decisions_seen"
        }
        diagnostics[condition]["decisions_seen"] = dict(Counter(accum["decisions_seen"]))
        assert diagnostics[condition]["steps"]["count"] == 96
        assert diagnostics[condition]["mayor_nonforced"]["total"] > 0
        assert diagnostics[condition]["steps"]["total"] == {"A": 19072, "B": 19645}[arm]
    return dict(
        scope="JSON/AST audit only; no inference, game sampling, replay or optimizer",
        source_sha256=digest(source),
        auditor_sha256=digest(Path(__file__)),
        consumed_sha256=consumed,
        schedule_1728=schedule,
        training_all_128_receipts=training,
        proposed_schedule_checks=proposed_schedule_checks,
        frozen_final_sample=diagnostics,
        kernel_examples={
            str(n): dict(gamma=0.99**n, gae=(0.99 * 0.95) ** n) for n in (12, 50, 100, 200)
        },
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    result = run(Path(__file__).resolve().parents[1], Path("D:/PuertoRicoArtifacts"))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, ensure_ascii=False, sort_keys=True, indent=2)
    print(
        json.dumps({k: v for k, v in result.items() if k != "consumed_sha256"}, ensure_ascii=False)
    )
