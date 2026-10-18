"""Complete paired analysis and independently extracted frozen-endpoint audit."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import numpy as np

from scripts.f45_context import PROTOCOL, RUN_ROOT, read
from scripts.f45_evaluation import (
    committed,
    directory,
    load_policies,
    make_tasks,
    trace_required,
    validate_task_set,
)
from scripts.f45_protocol import check, publish, sha, verify_source
from scripts.f45_statistics import compare
from scripts.stage_f20 import file_sha256
from scripts.stage_f21 import ProtocolViolation, read_json
from scripts.stage_f39_f41 import OLD_TABLES, RUN_IDS


def tensors(finish: float, independent: bool = False) -> tuple[dict[str, Any], dict[str, Any]]:
    tasks = read(RUN_ROOT / "dev_task_manifest.json")["tasks"]
    validate_task_set(tasks)
    if tasks != make_tasks("DEV"):
        raise ValueError("DEV frozen task identity changed")
    ranks = {m: np.full((28, 32, 4), -1, dtype=np.int64) for m in ("P", "H", *RUN_IDS)}
    first = {m: np.full((28, 32, 4), -1, dtype=np.int64) for m in ranks}
    for spec in tasks:
        check(finish)
        if committed(RUN_ROOT / "evaluation/DEV", spec) is None:
            raise ValueError("missing DEV transaction")
        for row in read(directory(RUN_ROOT / "evaluation/DEV", spec) / "shard.json")["rows"]:
            focal = row["focal"]
            player = (
                next(p for p in row["players"] if p["seat"] == focal)
                if independent
                else row["players"][focal]
            )
            ix = (OLD_TABLES.index(spec["table_id"]), spec["seed_index"], focal)
            if ranks[spec["model_id"]][ix] != -1:
                raise ValueError("duplicate DEV seat")
            ranks[spec["model_id"]][ix] = player["rank"]
            first[spec["model_id"]][ix] = int(player["first_place"])
    if any((a < 0).any() for data in (ranks, first) for a in data.values()):
        raise ValueError("incomplete full DEV")
    return ranks, first


def validate_draws() -> None:
    saved = np.load(RUN_ROOT / "paired_bootstrap_draws.npz", allow_pickle=False)
    rng = np.random.default_rng(41041)
    if not np.array_equal(saved["repeats"], rng.integers(0, 3, (10000, 3))) or not np.array_equal(
        saved["seeds"], rng.integers(0, 32, (10000, 32))
    ):
        raise ValueError("frozen crossed draws differ")


def analyze_traces(finish: float) -> dict[str, Any]:
    from scripts.f39_trace import shadow_samples, verify_replay

    policies = load_policies("DEV")
    probes = {m: v["E"].policy for m, v in policies.items() if m != "P"}
    index = []
    games = 0
    samples = 0
    shadow_forwards = 0
    for spec in read(RUN_ROOT / "dev_task_manifest.json")["tasks"]:
        check(finish)
        if not trace_required(spec):
            continue
        folder = directory(RUN_ROOT / "evaluation/DEV", spec)
        rows = read(folder / "shard.json")["rows"]
        analyses = []
        for row in rows:
            trace = row["trace"]
            replay = verify_replay(trace, finish)
            shadow = shadow_samples(trace, probes, finish)
            n = len(trace["samples"])
            samples += n
            games += 1
            shadow_forwards += len(probes) if n else 0
            analyses.append(
                dict(focal=row["focal"], sampled_states=n, replay=replay, shadow=shadow)
            )
        path = folder / "f45_trace_analysis.json"
        publish(
            path,
            dict(
                protocol=PROTOCOL,
                task_id=spec["task_id"],
                shard_sha256=sha(folder / "shard.json"),
                analyses=analyses,
            ),
        )
        index.append(
            dict(path=str(path), sha256=sha(path), shard_sha256=sha(folder / "shard.json"))
        )
    if games != 1024:
        raise ValueError("fixed DEV trace subset incomplete")
    value = dict(
        status="PASS",
        games=games,
        sampled_states=samples,
        extra_shadow_forward_batches=shadow_forwards,
        extra_shadow_state_model_evaluations=samples * len(probes),
        analysis_index=index,
        causal_claim=False,
    )
    publish(RUN_ROOT / "dev_trace_summary.json", value)
    return value


def analyze(finish: float) -> dict[str, Any]:
    from scripts.f41_statistics import summarize

    started = time.time()
    verify_source()
    validate_draws()
    for gate in ("validation_g1.json", "validation_g5.json"):
        v = read(RUN_ROOT / gate)
        if v["status"] != "PASS" or len(v["results"]) != 12:
            raise ValueError("effects require G1/G5 complete")
    if read(RUN_ROOT / "dev_result.json")["games"] != 28672:
        raise ValueError("full DEV required")
    ranks, first = tensors(finish)
    result = summarize(ranks, first)
    trace = analyze_traces(finish)
    result.update(
        status="PASS",
        protocol=PROTOCOL,
        default_model="F21",
        wall_seconds=time.time() - started,
        bootstrap_sha256=sha(RUN_ROOT / "paired_bootstrap_draws.npz"),
        trace_counts={k: v for k, v in trace.items() if k != "analysis_index"},
        formal_samples=1572864,
        formal_updates=768,
        pilot_samples=196608,
        pilot_updates=96,
        CAL_games=2688,
        DEV_games=28672,
        analysis_scope="EXPLORATORY_PAIRED_METHOD_COMPARISON",
    )
    publish(RUN_ROOT / "analysis_result.json", result)
    return dict(status="PASS", wall_seconds=result["wall_seconds"])


def independent_audit(finish: float) -> dict[str, Any]:
    from scripts.f39_trace import verify_replay
    from scripts.f41_audit import independent_method

    started = time.time()
    validate_draws()
    ranks, first = tensors(finish, independent=True)
    saved = read(RUN_ROOT / "analysis_result.json")
    counts = compare(independent_method(ranks, first), saved["method"], "method")
    absolute = {
        m: {
            table: dict(
                mean_rank=sum(map(int, ranks[m][i].flat)) / 128,
                first_place_rate=sum(map(int, first[m][i].flat)) / 128,
            )
            for i, table in enumerate(OLD_TABLES)
        }
        for m in ranks
    }
    compare(absolute, saved["absolute"], "absolute")
    for m in RUN_IDS:
        for base in ("H", "P"):
            ranknums = [sum(map(int, (ranks[base][i] - ranks[m][i]).flat)) for i in range(28)]
            firstnums = [sum(map(int, (first[m][i] - first[base][i]).flat)) for i in range(28)]
            actual = saved["comparisons"][m][base]
            compare(
                {
                    table: dict(rank_gain=ranknums[i] / 128, first_gain=firstnums[i] / 128)
                    for i, table in enumerate(OLD_TABLES)
                },
                actual["tables"],
                f"comparisons.{m}.{base}.tables",
            )
            compare(
                [t for i, t in enumerate(OLD_TABLES) if ranknums[i] < -32],
                actual["rank_violations"],
                f"comparisons.{m}.{base}.rank_violations",
            )
            compare(
                [t for i, t in enumerate(OLD_TABLES) if firstnums[i] * 20 < -128],
                actual["first_violations"],
                f"comparisons.{m}.{base}.first_violations",
            )
            from scripts.stage_f39_f41 import FAMILIES

            groups = [[OLD_TABLES.index(t) for t in family] for family in FAMILIES]
            group_nums = [sum(ranknums[i] for i in indices) for indices in groups]
            guards = dict(
                overall=sum(ranknums) * 20 >= 28 * 128,
                families=all(
                    n * 10 >= -len(indices) * 128
                    for n, indices in zip(group_nums, groups, strict=True)
                ),
                table_rank=min(ranknums) >= -32,
                table_first=min(firstnums) * 20 >= -128,
            )
            compare(
                dict(
                    overall_rank_gain=sum(ranknums) / (128 * 28),
                    family_rank_gain=[
                        n / (128 * len(indices))
                        for n, indices in zip(group_nums, groups, strict=True)
                    ],
                    worst_table_rank=min(ranknums) / 128,
                    worst_table_first=min(firstnums) / 128,
                    point_guards=guards,
                    all_point_guards=all(guards.values()),
                ),
                {
                    k: actual[k]
                    for k in (
                        "overall_rank_gain",
                        "family_rank_gain",
                        "worst_table_rank",
                        "worst_table_first",
                        "point_guards",
                        "all_point_guards",
                    )
                },
                f"comparisons.{m}.{base}.guards_and_groups",
            )
    repeat_counts = {
        arm: {
            base: {
                table: sum(
                    sum(map(int, (first[f"s{i}{arm}"][t] - first[base][t]).flat)) * 20 < -128
                    for i in range(3)
                )
                for t, table in enumerate(OLD_TABLES)
            }
            for base in ("H", "P")
        }
        for arm in ("C", "K")
    }
    compare(repeat_counts, saved["first_loss_repeat_counts"], "first_loss_repeat_counts")
    training = verify_training(RUN_ROOT)
    trace = read(RUN_ROOT / "dev_trace_summary.json")
    replayed = 0
    for item in trace["analysis_index"]:
        check(finish)
        path = Path(item["path"])
        if sha(path) != item["sha256"] or sha(path.parent / "shard.json") != item["shard_sha256"]:
            raise ValueError("fixed trace SHA differs")
        for row in read(path.parent / "shard.json")["rows"]:
            verify_replay(row["trace"], finish)
            replayed += 1
    if replayed != 1024:
        raise ValueError("independent trace replay count differs")
    return dict(
        status="PASS",
        method="INDEPENDENT_RAW_EXTRACTION_MULTIPLICITY_AND_RECEIPT_CHAIN",
        **counts,
        training=training,
        replayed_trace_games=replayed,
        analysis_result_sha256=sha(RUN_ROOT / "analysis_result.json"),
        wall_seconds=time.time() - started,
    )


def verify_training(root: Path) -> dict[str, Any]:
    """Verify all receipt chains, F21 initial state, and twenty-four formal milestones."""
    import dataclasses

    from scripts import f45_training as runner
    from scripts.f39_assets import H_PATH
    from scripts.f40_update import validate_update_metrics
    from scripts.stage_f39_f41 import PILOT_SAMPLES, RUN_IDS, SEGMENT_SAMPLES, TARGET_SAMPLES
    from scripts.train_stage_f20 import _digest

    parent = runner.require_torch().load(H_PATH, map_location="cpu", weights_only=False)
    totals = {"receipts": 0, "milestones": 0, "routes": 0}
    for kind, target in (("PILOT", PILOT_SAMPLES), ("FORMAL", TARGET_SAMPLES)):
        folder = root / kind.lower()
        if not folder.exists():
            continue
        for run in RUN_IDS:
            directory = folder / run
            identity = runner.recovery_identity(root, run, kind)
            initial = read_json(directory / "initial_transition.json")
            if (
                initial["model_digest"] != _digest(parent["model_state"])
                or initial["adam_digest"] != _digest(parent["optimizer_state"])
                or initial["learning_rate"] != 0.000075
            ):
                raise ProtocolViolation("formal/Pilot did not restart the original F21 state")
            previous = None
            previous_checkpoint = runner.PARENT_SHA256
            for update in range(1, target // 2048 + 1):
                path = directory / "receipts" / f"update_{update:06d}.json"
                receipt = read_json(path)
                runner.verify_receipt_window(root, receipt)
                validate_update_metrics(receipt["update_metrics"])
                if any(
                    receipt["update_metrics"][k] != identity.uniform_anchor_beta
                    for k in ("role_coefficient", "other_coefficient")
                ):
                    raise ProtocolViolation("actual updater beta differs from frozen arm")
                expected_bindings = {
                    "source_hash": identity.source_hash,
                    "input_hash": identity.input_hash,
                    "seed_hash": identity.seed_hash,
                    "execution_identity_hash": runner.sha256_json(dataclasses.asdict(identity)),
                    "model_id": run,
                    "effective_config_hash": identity.effective_config_hash,
                    "training_seed": identity.training_seed,
                    "reference_checkpoint_sha256": identity.reference_checkpoint_sha256,
                    "uniform_anchor_beta": identity.uniform_anchor_beta,
                    "input_checkpoint_sha256": previous_checkpoint,
                }
                if any(receipt.get(k) != v for k, v in expected_bindings.items()):
                    raise ProtocolViolation("independent training binding differs")
                previous_checkpoint = receipt["sha256"]
                if (
                    receipt["previous_receipt_sha256"] != previous
                    or receipt["update_count"] != update
                    or receipt["added_samples"] != update * 2048
                    or receipt["update_metrics_sha256"]
                    != runner.sha256_json(receipt["update_metrics"])
                ):
                    raise ProtocolViolation("training receipt chain/counters differ")
                previous = file_sha256(path)
                totals["receipts"] += 1
                if kind == "FORMAL" and update * 2048 % SEGMENT_SAMPLES == 0:
                    milestone = directory / f"milestone_{update * 2048:09d}.pt"
                    if file_sha256(milestone) != receipt["sha256"]:
                        raise ProtocolViolation("formal milestone/receipt SHA differs")
                    payload = runner.require_torch().load(
                        milestone, map_location="cpu", weights_only=False
                    )
                    if (
                        payload["global_env_steps"] != 3135008 + update * 2048
                        or payload["update_count"] != 1537 + update
                        or payload["stage_f24_state"]["recovery_identity"]
                        != dataclasses.asdict(identity)
                        or not payload["optimizer_state"]["state"]
                    ):
                        raise ProtocolViolation("formal checkpoint identity/Adam/counters differ")
                    totals["milestones"] += 1
            store = runner.GenerationStore(directory, identity)
            if store.committed_samples() != target:
                raise ProtocolViolation("training endpoint incomplete")
            totals["routes"] += 1
    if totals["milestones"] != 24 or totals["receipts"] != 864 or totals["routes"] != 12:
        raise ProtocolViolation("formal twenty-four milestones incomplete")
    return {"status": "PASS", **totals}
