"""Audit N08 CORE whole games, then compare a verified incumbent when required."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import gzip
import hashlib
import os
import random
import sys
from pathlib import Path
from statistics import fmean, quantiles
from typing import Any, NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from experiment_ops.core import copy_verified, encoded, io, publish, read, sha

import n08_ensemble_games as runner
from n02_s0m_summary import Outcome, metrics, outcome

TABLES = ("T_S", "T_X", "T_E", "T_E6")
PRODUCT_TABLES = ("T_S", "T_X")
PRIMARY_TABLE = "T_X"
CORE_ARMS = ("A", "Y", "V")
CORE_CONTRASTS = {"Y_minus_A": ("A", "Y"), "V_minus_A": ("A", "V"), "V_minus_Y": ("Y", "V")}
BINDING_KEYS = (
    "protocol",
    "source_commit",
    "execution_manifest_sha256",
    "qualification_sha256",
    "production_admission_sha256",
    "checkpoint_sha256",
)
SEED_COUNT = 48
BOOTSTRAP_SEED = 2026120208
BOOTSTRAP_COUNT = 10_000
MIN_PRIMARY_GAIN = 0.10
MIN_RETAINED_RANK = -0.10
MIN_RETAINED_FIRST = -0.03
MAX_PRODUCT_RANK = 2.0
CORE_PATH = Path("evidence/n08-ensemble-core-summary.json")
FINAL_PATH = Path("evidence/n08-ensemble-final-summary.json")


class TraceCoverage(NamedTuple):
    choices: dict[str, dict[str, int]]
    mayor_plans: int
    changed_mayor_plans: int
    first_difference: bool


def summarize_game_trace(game: dict[str, Any], arm: str) -> TraceCoverage:
    counts: dict[str, dict[str, int]] = {}
    last = (-1, -1)
    for choice in game["focal_choices"]:
        category = choice["category"]
        index, micro = choice["semantic_index"], choice["micro_index"]
        used, changed, ending = choice["used_ensemble"], choice["changed"], choice["public_end"]
        if (
            type(index) is not int
            or type(micro) is not int
            or not (0 <= index < len(game["actions"]) and (index, micro) > last)
            or not all(type(value) is bool for value in (used, changed, ending))
            or changed != (choice["original_action_id"] != choice["actual_action_id"])
            or (changed and not used)
            or (arm == "A" and used)
            or (arm == "Y" and used and category != "mayor")
        ):
            raise ValueError(f"N08 invalid focal choice chronology or policy scope: {arm}")
        last = (index, micro)
        values = counts.setdefault(
            category, {"opportunities": 0, "ensemble": 0, "changes": 0, "after_public_end": 0}
        )
        values["opportunities"] += 1
        values["ensemble"] += used
        values["changes"] += changed
        values["after_public_end"] += ending
    if game["choice_counts"] != counts:
        raise ValueError(f"N08 recorded category counts differ from focal choices: {arm}")
    plans = game["mayor_plans"]
    observed = {
        row["semantic_index"] for row in game["focal_choices"] if row["category"] == "mayor"
    }
    if {item["semantic_index"] for item in plans} != observed or len(plans) != len(observed):
        raise ValueError(f"N08 missing or duplicate complete Mayor plans: {arm}")
    changed_plans = 0
    for item in plans:
        original, actual = item["original_plan"], item["actual_plan"]
        if (
            type(item["changed"]) is not bool
            or actual != game["actions"][item["semantic_index"]]
            or item["changed"] != (original != actual)
            or (arm == "A" and item["changed"])
        ):
            raise ValueError(f"N08 incomplete or inconsistent Mayor replay proof: {arm}")
        changed_plans += item["changed"]
    return TraceCoverage(counts, len(plans), changed_plans, False)


def verify_first_difference(scene: dict[str, Any], arm: str) -> bool:
    original, candidate = scene["A"], scene[arm]
    old, new = original["actions"], candidate["actions"]
    claimed = scene["first_differences"][arm]
    for index, (left, right) in enumerate(zip(old, new, strict=False)):
        if left == right:
            continue
        if (
            claimed is None
            or claimed["semantic_index"] != index
            or claimed["prefix_sha256"] != hashlib.sha256(encoded(old[:index])).hexdigest()
            or (claimed["original_action"], claimed["alternative_action"]) != (left, right)
        ):
            raise ValueError(f"N08 first semantic divergence does not match its proof: {arm}")
        if arm == "Y" and not any(
            p["semantic_index"] == index
            and p["changed"] is True
            and (p["original_plan"], p["actual_plan"]) == (left, right)
            for p in candidate["mayor_plans"]
        ):
            raise ValueError("N08 Mayor-only first divergence lacks a complete matched plan")
        return True
    if (
        claimed is not None
        or len(old) != len(new)
        or any(original[key] != candidate[key] for key in ("state_hash", "scores", "terminal"))
    ):
        raise ValueError(f"N08 identical semantic traces disagree in length or terminal: {arm}")
    return False


def registered_scenario(game: dict[str, Any], table: str, index: int, seat: int) -> bool:
    spec = game["spec"]
    return (spec["table"], spec["index"], spec["seat"], spec["seed"]) == (
        table,
        index,
        seat,
        runner.SEEDS[index],
    )


def verify_core_scene(
    scene: dict[str, Any], table: str, index: int, seat: int
) -> tuple[dict[str, Outcome], dict[str, TraceCoverage]]:
    base = scene["A"]
    if scene["seat"] != seat or not registered_scenario(base, table, index, seat):
        raise ValueError(f"N08 wrong registered CORE scene: {table}/{index}/{seat}")
    labels = scene["labels"]
    results, traces = {}, {}
    for arm in CORE_ARMS:
        row = scene[arm]
        if (
            row["arm"] != arm
            or row["spec"] != base["spec"]
            or row["opponents_by_absolute_seat"] != base["opponents_by_absolute_seat"]
            or row["teacher"] is not False
            or row["source_commit"] != base["source_commit"]
        ):
            raise ValueError(
                f"N08 CORE arm identity or opponent RNG differs: {table}/{index}/{seat}"
            )
        results[arm] = outcome(row)
        if (
            labels["ranks"][arm] != results[arm].rank
            or labels["split_wins"][arm] != results[arm].split_first
            or labels["vp"][arm] != row["scores"][str(seat)]
        ):
            raise ValueError(f"N08 CORE outcome label differs: {table}/{index}/{seat}/{arm}")
        proof = summarize_game_trace(row, arm)
        traces[arm] = proof._replace(
            first_difference=arm != "A" and verify_first_difference(scene, arm)
        )
    return results, traces


def trace_summary(rows: list[dict[str, TraceCoverage]]) -> dict[str, Any]:
    coverage = {}
    for arm in CORE_ARMS:
        records = [item[arm] for item in rows]
        categories = sorted({kind for r in records for kind in r.choices})
        plans = sum(item.mayor_plans for item in records)
        changed_plans = sum(item.changed_mayor_plans for item in records)
        coverage[arm] = {
            "games": len(records),
            "focal_choices_by_category": {
                kind: {
                    key: sum(item.choices.get(kind, {}).get(key, 0) for item in records)
                    for key in ("opportunities", "ensemble", "changes", "after_public_end")
                }
                for kind in categories
            },
            "complete_mayor_plans": plans,
            "changed_complete_mayor_plans": changed_plans,
            "complete_mayor_plan_change_rate": changed_plans / plans if plans else None,
            "games_with_changed_mayor_plan": sum(item.changed_mayor_plans > 0 for item in records),
            "games_with_first_semantic_divergence_from_A": sum(
                item.first_difference for item in records
            ),
        }
    return coverage


def paired_interval(values: list[float], draws: list[list[int]]) -> dict[str, Any]:
    samples = [fmean(values[i] for i in draw) for draw in draws]
    cuts = quantiles(samples, n=80, method="inclusive")
    return {
        "point": fmean(values),
        "interval_95": [cuts[1], cuts[-2]],
        "interval_97_5": [cuts[0], cuts[-1]],
        "seed_blocks": values,
    }


def bootstrap_draws() -> list[list[int]]:
    rng = random.Random(BOOTSTRAP_SEED)
    return [[rng.randrange(SEED_COUNT) for _ in range(SEED_COUNT)] for _ in range(BOOTSTRAP_COUNT)]


def group_stats(
    data: dict[str, list[list[dict[str, Outcome]]]],
    tables: tuple[str, ...],
    arms: tuple[str, ...],
    contrasts: dict[str, tuple[str, str]],
    draws: list[list[int]],
) -> dict[str, Any]:
    groups = [[row for table in tables for row in data[table][i]] for i in range(SEED_COUNT)]
    effects = {}
    for name, (old, new) in contrasts.items():
        gain = [fmean(s[old].rank - s[new].rank for s in group) for group in groups]
        first = [fmean(s[new].split_first - s[old].split_first for s in group) for group in groups]
        vp = [
            fmean(s[new].vp_vs_mean_opponents - s[old].vp_vs_mean_opponents for s in group)
            for group in groups
        ]
        effects[name] = {
            "rank_improvement": paired_interval(gain, draws),
            "split_first_difference": paired_interval(first, draws),
            "vp_vs_mean_opponents_difference": paired_interval(vp, draws),
        }
    return {
        "equal_weight_tables": list(tables),
        "arms": {arm: metrics([s[arm] for group in groups for s in group]) for arm in arms},
        "contrasts": effects,
    }


def select_core(by_table: dict[str, Any], product: dict[str, Any]) -> dict[str, Any]:
    gates = {}
    for arm in ("Y", "V"):
        contrast = f"{arm}_minus_A"
        primary = by_table[PRIMARY_TABLE]["contrasts"][contrast]["rank_improvement"]
        primary_pass = primary["point"] >= MIN_PRIMARY_GAIN and primary["interval_97_5"][0] > 0
        retention = {}
        for table in PRODUCT_TABLES:
            effects = by_table[table]["contrasts"][contrast]
            retention[table] = {
                "rank": effects["rank_improvement"]["interval_95"][0] >= MIN_RETAINED_RANK,
                "split_first": (
                    effects["split_first_difference"]["interval_95"][0] >= MIN_RETAINED_FIRST
                ),
            }
        retention_pass = all(all(check.values()) for check in retention.values())
        mean_rank = product["arms"][arm]["mean_rank"]
        product_pass = mean_rank <= MAX_PRODUCT_RANK
        gates[arm] = {
            "primary": {"rank_improvement": primary, "passed": primary_pass},
            "retention": {"by_table": retention, "passed": retention_pass},
            "product": {"mean_rank": mean_rank, "passed": product_pass},
            "passed": primary_pass and retention_pass and product_pass,
        }
    v_rank = by_table[PRIMARY_TABLE]["contrasts"]["V_minus_Y"]["rank_improvement"]
    improved = v_rank["interval_95"][0] > 0
    product_retained = product["arms"]["V"]["mean_rank"] <= product["arms"]["Y"]["mean_rank"]
    both_pass = gates["Y"]["passed"] and gates["V"]["passed"]
    candidate = None
    if both_pass:
        candidate = "V" if improved and product_retained else "Y"
    elif gates["Y"]["passed"] or gates["V"]["passed"]:
        candidate = "Y" if gates["Y"]["passed"] else "V"
    return {
        "primary_table": PRIMARY_TABLE,
        "minimum_primary_improvement": MIN_PRIMARY_GAIN,
        "primary_interval_percent": 97.5,
        "exclusive_primary_lower_bound": 0.0,
        "minimum_retention_rank_lower_95": MIN_RETAINED_RANK,
        "minimum_retention_split_first_lower_95": MIN_RETAINED_FIRST,
        "maximum_product_mean_rank": MAX_PRODUCT_RANK,
        "candidates": gates,
        "both_pass_tie_break": {
            "applies": both_pass,
            "V_over_Y_positive_mixed_rank_lower_95": improved,
            "V_product_rank_no_higher_than_Y": product_retained,
        },
        "core_candidate": candidate,
        "supplement": {
            "status": "pending_frozen_incumbent" if candidate else "not_required_no_core_passer"
        },
    }


def audit_gzip(pair: tuple[Path, Path], witness: tuple[Path, Path]) -> dict[str, str]:
    d, f = pair
    rd, rf = witness
    witness_sha = sha(rd)
    if (
        sha(rf) != witness_sha
        or os.path.samestat(rd.stat(), rf.stat())
        or os.path.samestat(d.stat(), f.stat())
    ):
        raise ValueError(f"N08 duplicate files are mismatched or aliased: {d}")
    receipt = read(rf)
    payload = io(f).read_bytes()
    outer = hashlib.sha256(payload).hexdigest()
    inner = hashlib.sha256(gzip.decompress(payload)).hexdigest()
    if (
        outer != sha(d)
        or outer != receipt["compressed_sha256"]
        or inner != receipt["decompressed_sha256"]
    ):
        raise ValueError(f"N08 raw/compressed checksum mismatch: {d}")
    return {"compressed_sha256": outer, "decompressed_sha256": inner, "receipt_sha256": witness_sha}


def case_keys() -> list[tuple[str, int]]:
    if tuple(runner.ARMS) != CORE_ARMS or set(runner.TABLES) != set(TABLES):
        raise ValueError("unexpected N08 arms or tables")
    if len(runner.SEEDS) != SEED_COUNT or len(set(runner.SEEDS)) != SEED_COUNT:
        raise ValueError("unexpected N08 distinct seed count")
    return [(table, index) for table in TABLES for index in range(SEED_COUNT)]


def check_inventory(
    payloads: list[tuple[Path, Path]], receipts: list[tuple[Path, Path]], domain: str
) -> tuple[Path, Path]:
    main_root, backup_root = (path.parents[2] for path in payloads[0])
    for side, root in enumerate((main_root, backup_root)):
        for dirname, extension, expected in (
            (domain, "*.json.gz", {pair[side] for pair in payloads}),
            (f"evidence/blocks/{domain}", "*.json", {pair[side] for pair in receipts}),
        ):
            actual = set((root / dirname).rglob(extension))
            if actual != expected:
                missing = sorted(str(path.relative_to(root)) for path in expected - actual)
                extra = sorted(str(path.relative_to(root)) for path in actual - expected)
                raise ValueError(
                    f"N08 incomplete inventory {root / dirname}; missing={missing} extra={extra}"
                )
    return main_root, backup_root


def summarize_core() -> tuple[dict[str, Any], Path, Path]:
    keys = case_keys()
    payloads = [runner.block_paths(t, i) for t, i in keys]
    receipts = [runner.block_receipt_paths(t, i) for t, i in keys]
    main_root, backup_root = check_inventory(payloads, receipts, "dev")
    context = runner.load_context()
    outcomes: dict[str, list[list[dict[str, Outcome]]]] = {t: [] for t in TABLES}
    proofs: dict[str, list[dict[str, TraceCoverage]]] = {t: [] for t in TABLES}
    binding: dict[str, Any] | None = None
    inventory = []
    for (table, index), files, witness in zip(keys, payloads, receipts, strict=True):
        checksums = audit_gzip(files, witness)
        block = runner.read_block(table, index, replay=True, context=context)
        registered = {name: block[name] for name in BINDING_KEYS}
        if binding is None:
            binding = registered
        if (
            registered != binding
            or registered["protocol"] != runner.PROTOCOL
            or registered["source_commit"] != context.execution["source_commit"]
            or registered["execution_manifest_sha256"] != context.execution_manifest_sha256
            or registered["qualification_sha256"] != context.qualification_sha256
            or registered["production_admission_sha256"] != context.production_admission_sha256
            or registered["checkpoint_sha256"] != context.checkpoint_sha256
            or len(block["scenes"]) != 4
            or any(sha(p) != checksums["compressed_sha256"] for p in files)
        ):
            raise ValueError(f"N08 CORE frozen provenance or payload changed: {files[0]}")
        block_outcomes = []
        for seat, scene in enumerate(block["scenes"]):
            values, report = verify_core_scene(scene, table, index, seat)
            block_outcomes.append(values)
            proofs[table].append(report)
        outcomes[table].append(block_outcomes)
        inventory.append(
            {
                "table": table,
                "seed_index": index,
                "seed": runner.SEEDS[index],
                "file": files[0].relative_to(main_root).as_posix(),
                **checksums,
            }
        )
    if binding is None:
        raise ValueError("N08 has no verified production context")
    draws = bootstrap_draws()
    tables = {t: group_stats(outcomes, (t,), CORE_ARMS, CORE_CONTRASTS, draws) for t in TABLES}
    product = group_stats(outcomes, PRODUCT_TABLES, CORE_ARMS, CORE_CONTRASTS, draws)
    return (
        {
            "schema": 1,
            "scope": "N08 independently replayed CORE DEV whole games",
            "plan": runner.plan(),
            **binding,
            "games": len(keys) * 4 * len(CORE_ARMS),
            "paired_triplets": len(keys) * 4,
            "table_seed_blocks": len(keys),
            "seed_blocks": SEED_COUNT,
            "inventory": inventory,
            "by_table": tables,
            "product_macro": product,
            "all_table_macro": group_stats(outcomes, TABLES, CORE_ARMS, CORE_CONTRASTS, draws),
            "coverage_by_table": {t: trace_summary(proofs[t]) for t in TABLES},
            "coverage_product_macro": trace_summary([r for t in PRODUCT_TABLES for r in proofs[t]]),
            "coverage_all": trace_summary([r for t in TABLES for r in proofs[t]]),
            "contrast_direction": {
                "rank_improvement": "reference rank minus compared rank",
                "split_first_difference": "compared split first share minus reference share",
                "vp_vs_mean_opponents_difference": "compared margin minus reference margin",
            },
            "bootstrap": {
                "seed": BOOTSTRAP_SEED,
                "resamples": BOOTSTRAP_COUNT,
                "unit": "whole matched seed across four seats and tables",
                "percentiles_95": [2.5, 97.5],
                "percentiles_97_5": [1.25, 98.75],
                "percentile_method": "linear interpolation",
            },
            "selection": select_core(tables, product),
        },
        main_root / CORE_PATH,
        backup_root / CORE_PATH,
    )


def read_verified_core() -> tuple[dict[str, Any], str]:
    left, right = (root / CORE_PATH for root in runner.ROOTS)
    fingerprint = sha(left)
    if sha(right) != fingerprint or os.path.samestat(left.stat(), right.stat()):
        raise ValueError("N08 CORE summary copies differ or alias")
    report = read(right)
    if (
        report["protocol"] != runner.PROTOCOL
        or (report["games"], report["paired_triplets"], report["table_seed_blocks"])
        != (2304, 768, 192)
        or len(report["inventory"]) != 192
        or select_core(report["by_table"], report["product_macro"]) != report["selection"]
    ):
        raise ValueError("N08 incomplete or inconsistent CORE summary")
    return report, fingerprint


def summarize_final() -> tuple[dict[str, Any], Path, Path] | None:
    core, core_sha = read_verified_core()
    winner = core["selection"]["core_candidate"]
    if winner is None:
        return None
    context = runner.load_context(supplement=True)
    freeze = context.supplement_plan
    if freeze is None or freeze["core_summary_sha256"] != core_sha:
        raise ValueError("N08 requires a verified frozen incumbent bound to this CORE summary")
    if freeze["core_candidate"] != winner:
        raise ValueError("N08 frozen supplemental candidate differs from CORE")
    expected = context.binding()
    if any(core[key] != expected[key] for key in BINDING_KEYS):
        raise ValueError("N08 frozen incumbent or execution does not match the verified CORE")
    plan = freeze["supplement_plan"]
    selected_incumbent = freeze["selected_incumbent"]
    start = {
        "schema": 1,
        "protocol": runner.PROTOCOL,
        "source_commit": core["source_commit"],
        "core_summary_sha256": core_sha,
        "core_candidate": winner,
        "selected_incumbent": selected_incumbent,
        "incumbent_selection_sha256": context.supplement_plan_sha256,
        "bootstrap": core["bootstrap"],
        "contrast_direction": core["contrast_direction"],
    }
    main_root, backup_root = runner.ROOTS
    if (plan["arm"], plan["status"], selected_incumbent, plan["games"]) == (
        "A",
        "reuse_core_a",
        "A",
        0,
    ):
        if any(any((root / "supplement").rglob("*.json.gz")) for root in runner.ROOTS):
            raise ValueError("N08 recorded supplemental games conflict with reuse of CORE A")
        return (
            {
                **start,
                "incumbent": "A",
                "supplement_games": 0,
                "comparison": "verified current A was included in CORE",
                "mixed_rank_improvement": core["by_table"][PRIMARY_TABLE]["contrasts"][
                    f"{winner}_minus_A"
                ]["rank_improvement"],
                "product_mean_rank": {
                    arm: core["product_macro"]["arms"][arm]["mean_rank"] for arm in ("A", winner)
                },
                "selected_candidate": winner,
                "replacement_passed": True,
            },
            main_root / FINAL_PATH,
            backup_root / FINAL_PATH,
        )
    supplement = (plan["arm"], plan["status"], plan["games"])
    valid_h = selected_incumbent in ("M", "F", "L")
    if supplement != ("H", "registered_matched_h", 768) or not valid_h:
        raise ValueError("N08 frozen incumbent role is invalid")

    keys = case_keys()
    payloads = [runner.supplement_block_paths(t, i) for t, i in keys]
    receipts = [runner.supplement_block_receipt_paths(t, i) for t, i in keys]
    check_inventory(payloads, receipts, "supplement")
    core_context = runner.load_context()
    original = {(r["table"], r["seed_index"]): r for r in core["inventory"]}
    outcomes: dict[str, list[list[dict[str, Outcome]]]] = {t: [] for t in TABLES}
    inventory = []
    for (table, index), files, witness in zip(keys, payloads, receipts, strict=True):
        checksums = audit_gzip(files, witness)
        added = runner.read_supplement_block(table, index, replay=True, context=context)
        base_files = runner.block_paths(table, index)
        core_checksums = audit_gzip(base_files, runner.block_receipt_paths(table, index))
        if (
            any(core_checksums[name] != original[table, index][name] for name in core_checksums)
            or added["source_commit"] != core["source_commit"]
            or added["supplement_plan_sha256"] != context.supplement_plan_sha256
            or len(added["scenes"]) != 4
            or any(sha(p) != checksums["compressed_sha256"] for p in files)
        ):
            raise ValueError(
                f"N08 supplemental pairing is outside the verified CORE: {table}/{index}"
            )
        base = runner.read_block(table, index, replay=False, context=core_context)
        matched = []
        for seat, (left, right) in enumerate(zip(base["scenes"], added["scenes"], strict=True)):
            old, new = right["H"], left[winner]
            if (
                left["seat"] != seat
                or right["seat"] != seat
                or not registered_scenario(old, table, index, seat)
                or not registered_scenario(new, table, index, seat)
                or old["opponents_by_absolute_seat"] != new["opponents_by_absolute_seat"]
                or old["teacher"] is not False
                or old["arm"] != "H"
            ):
                raise ValueError(
                    f"N08 H original scenario/RNG pairing differs: {table}/{index}/{seat}"
                )
            matched.append({"H": outcome(old), winner: outcome(new)})
        outcomes[table].append(matched)
        inventory.append(
            {
                "table": table,
                "seed_index": index,
                "file": files[0].relative_to(main_root).as_posix(),
                **checksums,
            }
        )
    draws = bootstrap_draws()
    arms = ("H", winner)
    compare = {f"{winner}_minus_H": ("H", winner)}
    tables = {t: group_stats(outcomes, (t,), arms, compare, draws) for t in TABLES}
    product = group_stats(outcomes, PRODUCT_TABLES, arms, compare, draws)
    effect = tables[PRIMARY_TABLE]["contrasts"][f"{winner}_minus_H"]["rank_improvement"]
    mixed_pass = effect["interval_95"][0] > 0
    product_pass = product["arms"][winner]["mean_rank"] <= product["arms"]["H"]["mean_rank"]
    passed = mixed_pass and product_pass
    return (
        {
            **start,
            "incumbent": "H",
            "supplement_games": len(keys) * 4,
            "paired_scenes": len(keys) * 4,
            "table_seed_blocks": len(keys),
            "by_table": tables,
            "product_macro": product,
            "all_table_macro": group_stats(outcomes, TABLES, arms, compare, draws),
            "mixed_positive_lower_95": mixed_pass,
            "candidate_product_no_higher_than_H": product_pass,
            "mixed_rank_improvement": effect,
            "replacement_passed": passed,
            "selected_candidate": winner if passed else "H",
            "supplement_inventory": inventory,
        },
        main_root / FINAL_PATH,
        backup_root / FINAL_PATH,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--supplement", action="store_true", help="resolve the frozen incumbent")
    args = parser.parse_args()
    resolution = summarize_final() if args.supplement else summarize_core()
    if resolution is None:
        print("No CORE passer; no supplemental evaluation required.")
        return
    result, primary, backup = resolution
    publish(primary, result)
    digest = copy_verified(primary, backup)
    print(f"{backup} SHA256={digest}")


if __name__ == "__main__":
    main()
