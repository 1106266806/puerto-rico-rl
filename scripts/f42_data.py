"""Read immutable F39 task/trace evidence; never load a policy or simulate a game."""

from __future__ import annotations

import math
import time
from collections import defaultdict
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import numpy as np

from scripts.f42_context import INPUT_ROOT, MODELS, OLD_WORKSPACE, RUN_ROOT, TABLES, read
from scripts.f42_protocol import check, publish, sha
from scripts.f42_statistics import legal_action_metrics, seed_cluster_summary, shared_draws

OLD_SOURCE = "D5F17F3A2C36DCFD66A776A47A19C2243FDF58A1ED168A6134598ADF496EEF04"
CORRECTION = (
    OLD_WORKSPACE
    / "runs/engineering_validation/stage_f39_f41_diagnostic_restart/execution_01/terminal_recovery_01/legal_greedy_correction.json"  # noqa: E501
)
EXPECTED = {
    "source_manifest.json": OLD_SOURCE,
    "input_manifest.json": "6B5B459ADF3DE634B1F3926B9445E8B82AA7B564809CB506D2293F8AA1C88155",
    "seed_manifest.json": "CDE046872B2B1DE8DBFCB9D07E7302E8E2AEBF743191085B38C9B8DF93B831E7",
    "diagnostic_result.json": "D2571AB7A31ED482B7012B3A59A9FD83917591DD9B913643543F37C22806B2DE",
    "diagnostic_trace_summary.json": "B20B0A23AA4BC3187C3135F8AEB1FE8B4F143B1C79E3258B88FAFE2D07376AA6",  # noqa: E501
    "independent_diagnostic_audit.json": "46AB49F16CB4607589E851D24B6BE56F86E5A06CC3E6112398A0CB14F2679D83",  # noqa: E501
}
CORRECTION_SHA = "C24CAFA213F38CACCA1E9DAC00B44B64FA85B813890BFFDC645E7699755FE5F4"


def checked_path(text: str) -> Path:
    path = (INPUT_ROOT / text).resolve()
    if not path.is_relative_to(INPUT_ROOT.resolve()):
        raise ValueError("input path escapes fixed root")
    return path


def validate_task_set(tasks: list[dict[str, Any]]) -> None:
    if any(type(x["seed_index"]) is not int for x in tasks):
        raise ValueError("seed index must be an integer")
    expected = {(m, t, s) for m in MODELS for t in TABLES for s in range(16)}
    keys = [(x["model_id"], x["table_id"], x["seed_index"]) for x in tasks]
    if len(keys) != 256 or len(set(keys)) != 256 or set(keys) != expected:
        raise ValueError("missing/duplicate/unexpected task")


def input_index(*, verify_assets: bool = False) -> dict[str, Any]:
    hashes = {}
    for name, expected in EXPECTED.items():
        actual = sha(INPUT_ROOT / name)
        if actual != expected:
            raise ValueError("historical evidence SHA differs: " + name)
        hashes[str(INPUT_ROOT / name)] = actual
    if sha(CORRECTION) != CORRECTION_SHA:
        raise ValueError("known legal-only correction changed")
    hashes[str(CORRECTION)] = CORRECTION_SHA
    summary = read(INPUT_ROOT / "diagnostic_trace_summary.json")
    index = summary["analysis_index"]
    tasks = read(INPUT_ROOT / "diagnostic_task_manifest.json")["tasks"]
    validate_task_set(tasks)
    if (
        len(index) != 256
        or len({x["task_id"] for x in index}) != 256
        or {x["task_id"] for x in index} != {x["task_id"] for x in tasks}
    ):
        raise ValueError("analysis inventory differs")
    for name in (
        "diagnostic_task_manifest.json",
        "diagnostic_status.json",
        "final.json",
        "delivery_postcheck.json",
        "original_checkout_guard.json",
        "historical_selection.json",
    ):
        hashes[str(INPUT_ROOT / name)] = sha(INPUT_ROOT / name)
    old_final = read(INPUT_ROOT / "final.json")
    if old_final["status"] != "COMPLETE":
        raise ValueError("historical scientific closure missing")
    audit = read(INPUT_ROOT / "independent_diagnostic_audit.json")
    if audit["status"] != "PASS" or (audit["games"], audit["tasks"]) != (1024, 256):
        raise ValueError("independent historical audit missing")
    if verify_assets:
        for text, digest in read(INPUT_ROOT / "input_manifest.json")[
            "runtime_asset_hashes"
        ].items():
            if sha(Path(text)) != digest:
                raise ValueError("historical runtime asset differs")
            hashes[text] = digest
        for task in tasks:
            path = Path(task["checkpoint_path"])
            if str(path) not in hashes:
                hashes[str(path)] = sha(path)
            if hashes[str(path)] != task["checkpoint_sha256"]:
                raise ValueError("model checkpoint differs")
    return {"hashes": hashes, "tasks": tasks, "index": index}


def iter_inputs(finish: float) -> Iterator[tuple[dict[str, Any], dict[str, Any], dict[str, Any]]]:
    value = input_index()
    specs = {x["task_id"]: x for x in value["tasks"]}
    namespace = read(INPUT_ROOT / "seed_manifest.json")["namespaces"]["DIAGNOSTIC"]
    manifest_sha = sha(INPUT_ROOT / "diagnostic_task_manifest.json")
    for item in value["index"]:
        check(finish)
        path = checked_path(item["path"])
        if sha(path) != item["sha256"] or sha(path.parent / "shard.json") != item["shard_sha256"]:
            raise ValueError("raw/analysis digest mismatch")
        shard, analysis = read(path.parent / "shard.json"), read(path)
        spec = specs[item["task_id"]]
        commit = read(path.parent / "commit.json")
        if (
            commit["sha256"] != item["shard_sha256"]
            or commit["task_manifest_sha256"] != manifest_sha
            or commit["task_id"] != spec["task_id"]
        ):
            raise ValueError("transaction receipt mismatch")
        if (
            shard["spec"] != spec
            or analysis["shard_sha256"] != item["shard_sha256"]
            or analysis["source_hash"] != OLD_SOURCE
        ):
            raise ValueError("task source binding mismatch")
        if spec["seed"] != namespace["base"] + spec["seed_index"] * namespace["stride"]:
            raise ValueError("actual seed identity mismatch")
        rows = shard["rows"]
        if len(rows) != 4 or {r["focal"] for r in rows} != {0, 1, 2, 3}:
            raise ValueError("missing/duplicate seat")
        if len(analysis["analyses"]) != 4 or {r["focal"] for r in analysis["analyses"]} != {
            0,
            1,
            2,
            3,
        }:
            raise ValueError("missing/duplicate analyzed seat")
        for row in rows:
            for key in (
                "model_id",
                "table_id",
                "seed",
                "seed_index",
                "task_id",
                "checkpoint_sha256",
                "effective_config_hash",
                "execution_protocol",
                "input_hash",
                "seed_hash",
                "source_hash",
                "opponent_identity_hash",
            ):
                if row[key] != spec[key]:
                    raise ValueError("raw model/seed/source mismatch: " + key)
            if not row["terminal"] or row["permutation_index"] != row["focal"]:
                raise ValueError("terminal/seat permutation mismatch")
            focal = row["players"][row["focal"]]
            if (
                focal["seat"] != row["focal"]
                or focal["rank"] != row["terminal_rank"]
                or focal["first_place"] != row["first_place"]
            ):
                raise ValueError("focal terminal summary mismatch")
            if type(row["first_place"]) is not bool or not 1 <= row["terminal_rank"] <= 4:
                raise ValueError("invalid raw rank/first marker")
            from scripts.stage_f20 import balanced_assignments
            from scripts.stage_f39_f41 import TABLE_TEMPLATES

            assignments = balanced_assignments(
                TABLE_TEMPLATES[spec["table_id"]], spec["seed_index"]
            )
            if row["labels"] != list(assignments[row["focal"]]):
                raise ValueError("opponent/seat rotation mismatch")
        yield spec, shard, analysis


def validated_shadow(raw: dict[str, Any], analysis: dict[str, Any]) -> Iterator[dict[str, Any]]:
    samples = {s["step_index"]: s for s in raw["trace"]["samples"]}
    if len(samples) != len(raw["trace"]["samples"]) or len(analysis["shadow"]) != len(samples) * 3:
        raise ValueError("sample/comparison inventory differs")
    seen = set()
    for row in analysis["shadow"]:
        key = (row["model_id"], row["step_index"])
        if key in seen or row["model_id"] not in MODELS[1:] or row["step_index"] not in samples:
            raise ValueError("duplicate/unexpected shadow comparison")
        seen.add(key)
        sample = samples[row["step_index"]]
        ids = [i for i, yes in enumerate(sample["legal_mask"]) if yes]
        if (
            ids != row["legal_ids"]
            or row["actual_action"] != sample["action_id"]
            or row["decision_kind"] != sample["decision_kind"]
            or row["round_index"] != sample["round_index"]
        ):
            raise ValueError("shadow observation/action/mask mismatch")
        if row["actual_action"] not in ids:
            raise ValueError("actual action outside legal set")
        for p, key_probability in (
            ("H_probabilities", "H_actual_probability"),
            ("candidate_probabilities", "candidate_actual_probability"),
        ):
            if (
                len(row[p]) != len(ids)
                or abs(row[p][ids.index(row["actual_action"])] - row[key_probability]) > 1e-12
            ):
                raise ValueError("actual action probability mismatch")
        if not math.isfinite(row["H_to_candidate_kl"]) or row["H_to_candidate_kl"] < -1e-5:
            raise ValueError("invalid saved legal KL")
        yield row


def terminal_last_group(row: dict[str, Any]) -> bool:
    ranks = [p["rank"] for p in row["players"]]
    if len(ranks) != 4 or any(type(r) is not int or r not in (1, 2, 3, 4) for r in ranks):
        raise ValueError("invalid native competition ranks")
    return bool(row["terminal_rank"] == max(ranks))


def analyze(finish: float) -> dict[str, Any]:
    from scripts.f42_protocol import verify_source

    verify_source()
    budget = read(RUN_ROOT / "budget.json")
    g1 = read(RUN_ROOT / "validation_g1.json")
    if not budget["fits"] or g1["status"] != "PASS" or len(g1["results"]) != 12:
        raise ValueError("offline analysis lacks full G1 and frozen budget")
    if sha(RUN_ROOT / "source_manifest.json") != budget["bindings"]["source_manifest.json"]:
        raise ValueError("offline source admission binding differs")
    started = time.time()
    ranks = np.full((4, 4, 16, 4), np.nan)
    first = np.full_like(ranks, np.nan)
    last = np.full_like(ranks, np.nan)
    groups: dict[str, Any] = {}
    roles: dict[str, list[float]] = defaultdict(list)
    counts, differences = 0, 0
    compare_columns = (
        "disagreement",
        "c_probability_of_h_action",
        "h_action_probability_drop",
        "total_variation",
        "saved_H_to_C_KL",
    )
    for spec, shard, analysis in iter_inputs(finish):
        check(finish)
        origin, table = spec["model_id"], spec["table_id"]
        for raw in shard["rows"]:
            ix = (MODELS.index(origin), TABLES.index(table), spec["seed_index"], raw["focal"])
            if np.isfinite(ranks[ix]):
                raise ValueError("duplicate tensor cell")
            ranks[ix], first[ix] = raw["terminal_rank"], raw["first_place"]
            last[ix] = terminal_last_group(raw)
            game = next(g for g in analysis["analyses"] if g["focal"] == raw["focal"])
            game_roles: dict[str, list[list[float]]] = defaultdict(list)
            for row in validated_shadow(raw, game):
                check(finish)
                metric = legal_action_metrics(
                    row["legal_ids"], row["H_probabilities"], row["candidate_probabilities"]
                )
                metric["saved_H_to_C_KL"] = row["H_to_candidate_kl"]
                key = "|".join((origin, table, row["model_id"], row["decision_kind"]))
                cell = groups.setdefault(
                    key,
                    {
                        "states": 0,
                        "disagreements": 0,
                        "games": [],
                        "legal_action_counts": {},
                        "margin_bins": {},
                        "sums": {k: 0.0 for k in compare_columns if k != "disagreement"},
                        "h_margin_sum": 0.0,
                        "h_margin_count": 0,
                    },
                )
                gid = [spec["seed_index"], raw["focal"]]
                if gid not in cell["games"]:
                    cell["games"].append(gid)
                cell["states"] += 1
                cell["disagreements"] += int(metric["disagreement"])
                n = str(len(row["legal_ids"]))
                cell["legal_action_counts"][n] = cell["legal_action_counts"].get(n, 0) + 1
                bin_cell = cell["margin_bins"].setdefault(
                    metric["margin_bin"], {"states": 0, "disagreements": 0}
                )
                bin_cell["states"] += 1
                bin_cell["disagreements"] += int(metric["disagreement"])
                for name in cell["sums"]:
                    cell["sums"][name] += float(metric[name])
                if metric["h_margin"] is not None:
                    cell["h_margin_sum"] += metric["h_margin"]
                    cell["h_margin_count"] += 1
                if row["decision_kind"] == "choose_role":
                    game_roles[row["model_id"]].append([float(metric[k]) for k in compare_columns])
                counts += 1
                differences += int(metric["disagreement"])
            if origin == "H":
                for model, values in game_roles.items():
                    roles["|".join((table, model, str(spec["seed_index"]), str(raw["focal"])))] = (
                        np.mean(values, axis=0).tolist()
                    )
    if (
        counts != 141141
        or differences != 6127
        or not np.isfinite(ranks).all()
        or not np.isfinite(first).all()
    ):
        raise ValueError("fixed full input count differs")
    draws = shared_draws()
    if not np.array_equal(
        draws, np.load(RUN_ROOT / "bootstrap_draws_frozen.npy", allow_pickle=False)
    ):
        raise ValueError("frozen shared bootstrap matrix differs")
    np.save(RUN_ROOT / "bootstrap_draws.npy", draws, allow_pickle=False)
    np.savez(RUN_ROOT / "terminal_tensors.npz", rank=ranks, first=first, last_group=last)
    summaries = {
        "rank_gain": seed_cluster_summary(ranks[0] - ranks[1:], draws),
        "first_gain": seed_cluster_summary(first[1:] - first[0], draws),
    }
    distributions = {}
    for mi, model in enumerate(MODELS):
        for ti, table in enumerate(TABLES):
            a = ranks[mi, ti]
            distributions[model + "|" + table] = {
                "rank_counts": {str(v): int((a == v).sum()) for v in sorted(set(a.ravel()))},
                "last_place_rate": float(last[mi, ti].mean()),
                "rank_four_rate": float((a == 4).mean()),
                "per_seat_last_place_rate": last[mi, ti].mean(axis=0).tolist(),
                "first_place_rate": float(first[mi, ti].mean()),
            }
    role_summary = {}
    for table in TABLES:
        for model in MODELS[1:]:
            keys = ["|".join((table, model, str(s), str(f))) for s in range(16) for f in range(4)]
            if any(k not in roles for k in keys):
                raise ValueError("role decision coverage incomplete")
            role_summary[table + "|" + model] = {
                "games": 64,
                "columns": list(compare_columns),
                "equal_game_seat_seed_mean": np.mean([roles[k] for k in keys], axis=0).tolist(),
            }
    for cell in groups.values():
        cell["game_count"] = len(cell.pop("games"))
        cell["state_weighted_means"] = {k: v / cell["states"] for k, v in cell["sums"].items()}
        cell["state_weighted_means"]["disagreement"] = cell["disagreements"] / cell["states"]
    value = {
        "status": "PASS",
        "scope": "POST_HOC_FIXED_DATA_DESCRIPTIVE",
        "models": list(MODELS),
        "tables": list(TABLES),
        "tasks": 256,
        "games": 1024,
        "sampled_states": 47047,
        "comparison_rows": counts,
        "disagreements": differences,
        "summaries": summaries,
        "rank_distributions": distributions,
        "action_groups": groups,
        "H_origin_role_equal_game_summary": role_summary,
        "H_origin_role_game_values": roles,
        "bootstrap_draws_sha256": sha(RUN_ROOT / "bootstrap_draws.npy"),
        "terminal_tensors_sha256": sha(RUN_ROOT / "terminal_tensors.npz"),
        "scientific_new_games": 0,
        "scientific_new_model_inference": 0,
        "formal_training_status": "NOT_RUN",
        "learning_effect_status": "NOT_EVALUATED",
        "candidate_status": "NOT_SELECTED_BY_DESIGN",
        "confirmation_status": "NOT_PLANNED",
        "promotion_status": "NOT_AUTHORIZED",
        "recommendation_role": "H",
        "default_model": "F21",
        "limitations": [
            "Fixed three endpoints share the same H baseline.",
            "FIRST4_LAST4 is not full middle-game coverage.",
            "No causal or independent-confirmation claim.",
        ],
        "wall_seconds": time.time() - started,
        "ended_at": time.time(),
    }
    publish(RUN_ROOT / "analysis_result.json", value)
    return {
        "status": "PASS",
        "games": 1024,
        "comparison_rows": counts,
        "disagreements": differences,
        "wall_seconds": value["wall_seconds"],
    }
