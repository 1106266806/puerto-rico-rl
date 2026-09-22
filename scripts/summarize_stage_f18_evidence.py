"""Read-only F18 postprocessing: paired position effects and detailed coverage.

This does not collect states, run a policy, change the sample or override the router.
"""

from __future__ import annotations

import sys
from collections import defaultdict
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import diagnose_stage_f18 as f18  # noqa: E402


def staffing_keys(own: Mapping[str, Any]) -> dict[str, str]:
    """Preserve where colonists are placed, not only total worker count."""
    return {
        "building_staffing": f18.digest(
            sorted((b["kind"], b["colonists"]) for b in own["buildings"])
        ),
        "plantation_staffing": f18.digest(
            sorted((p["kind"], p["colonists"]) for p in own["plantations"])
        ),
        "quarry_staffing": f18.digest(sorted(p["colonists"] for p in own["quarries"])),
        "san_juan": str(own["san_juan_colonists"]),
    }


def summarize(root: Path = f18.OUT) -> dict[str, Any]:
    """Aggregate the already frozen records, weighting original seeds equally."""
    original = {r["state_id"]: r for r in f18.read(f18.OLD / "settler_states/rows.json")}
    pairs: dict[str, Any] = defaultdict(list)
    conditional: dict[str, Any] = defaultdict(list)
    value_ranges: dict[str, Any] = defaultdict(list)
    probability_movement: dict[str, Any] = defaultdict(list)
    detailed: dict[Any, Any] = defaultdict(list)
    dictionaries: dict[str, Any] = {}
    for path in sorted((root / "permutation").glob("*.json")):
        for row in f18.read(path)["result"]:
            if not row["eligible"]:
                continue
            own = original[row["state_id"]]["public_state"]["own"]
            keys = staffing_keys(own)
            dictionaries[keys["building_staffing"]] = own["buildings"]
            dictionaries[keys["plantation_staffing"]] = own["plantations"]
            dictionaries[keys["quarry_staffing"]] = own["quarries"]
            reference = row["models"]["VANILLA"]["semantic_switch_rate"]
            for model, result in row["models"].items():
                rate = result["semantic_switch_rate"]
                pairs[model].append((row["seed"], rate - reference))
                if result["baseline"]["label"] in {"corn", "indigo", "sugar", "tobacco", "coffee"}:
                    conditional[model].append((row["seed"], rate))
                value_ranges[model].append(
                    (row["seed"], float(np.ptp([v["value"] for v in result["variants"]])))
                )
                base_probs = result["baseline"]["crop_probabilities"]
                movement = [
                    sum(abs(v["crop_probabilities"][c] - p) for c, p in base_probs.items()) / 2
                    for v in result["variants"]
                ]
                probability_movement[model].append((row["seed"], float(np.mean(movement))))
                for field, key in keys.items():
                    detailed[(model, field, key)].append((row["seed"], rate))
    positive: dict[Any, Any] = defaultdict(lambda: {"states": set(), "seeds": set()})
    for path in sorted((root / "continuation").glob("*.json")):
        data = f18.read(path)["result"]
        for row in data["rows"]:
            for metric in ("production", "trade_income", "shipping_vp", "factory_income"):
                if row["windows"]["terminal"]["metrics"][metric] > 0:
                    group = positive[(row["ecology"], data["focal_policy"], metric)]
                    group["states"].add(row["state_id"])
                    group["seeds"].add(row["seed"])
    result = {
        "purpose": "supplementary planned stratification; no router override",
        "source_sha256": f18.file_hash(Path(__file__)),
        "switch_rate_delta_vs_vanilla": {k: f18.clustered_ci(v) for k, v in pairs.items()},
        "switch_rate_conditional_baseline_crop": {
            k: f18.clustered_ci(v) for k, v in conditional.items()
        },
        "critic_value_range_over_permutations": {
            k: f18.clustered_ci(v) for k, v in value_ranges.items()
        },
        "crop_probability_half_l1_movement": {
            k: f18.clustered_ci(v) for k, v in probability_movement.items()
        },
        "detailed_staffing_strata": {"|".join(k): f18.clustered_ci(v) for k, v in detailed.items()},
        "staffing_key_dictionary": dictionaries,
        "positive_yield_coverage": {
            "|".join(k): {"states": len(v["states"]), "original_seeds": len(v["seeds"])}
            for k, v in positive.items()
        },
        "warning": "Small staffing strata and 12-state sensitivity cells are descriptive only.",
    }
    f18.write(root / "evidence_supplement.json", result)
    return result


if __name__ == "__main__":
    result = summarize()
    print(f"F18 supplement written; strata={len(result['detailed_staffing_strata'])}")
