"""Reuse the Stage F.3 fixed-prefix library for Stage F.4 diagnostics.

The script records the already validated D0/StageF2 action divergence cases.
Stage F.4 fields are explicitly marked unavailable when no milestone passes
both promotion layers; no missing candidate is inferred from a later checkpoint.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from puerto_rico.bots.cross_round_planning import (
    cross_round_breakdown,
    next_round_position,
    score_cross_round_role,
)
from puerto_rico.core.actions import ChooseRole
from puerto_rico.core.enums import Role
from puerto_rico.core.replay import action_to_dict
from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.rl.stage_f3 import state_for_record, validate_challenge_records

ROOT = Path(__file__).resolve().parents[1]
F3_ROOT = ROOT / "runs" / "strategy_diagnostics" / "stage_f3"
DEFAULT_OUTPUT = (
    ROOT
    / "runs"
    / "ppo_baseline"
    / "stage_f4_targeted_mixed_table"
    / "fixed_prefix"
    / "summary.json"
)


def _write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _source_records() -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for path in F3_ROOT.glob("ablation_2x2/**/*.json"):
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            continue
        for record in payload.get("challenge_records", []):
            if isinstance(record, dict):
                result[str(record.get("record_id"))] = dict(record)
    return result


def _branch_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    if not rows:
        return {"games": 0, "status": "MISSING"}
    end_conditions = Counter(
        condition for row in rows for condition in row.get("end_conditions", [])
    )
    return {
        "games": len(rows),
        "average_score": sum(float(row["score"]) for row in rows) / len(rows),
        "average_rank": sum(float(row["rank"]) for row in rows) / len(rows),
        "average_score_margin": sum(float(row["score_margin"]) for row in rows) / len(rows),
        "average_rounds": sum(float(row["rounds"]) for row in rows) / len(rows),
        "end_conditions": dict(sorted(end_conditions.items())),
        "status": "PASS",
    }


def _case(
    record: dict[str, Any],
    branch_rows: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    state = state_for_record(record)
    actor = int(record["actor"])
    env = PuertoRicoEnv()
    env.state = state
    env.terminated = False
    env.truncated = False
    env._micro = None
    observation = env.observe(actor)
    legal_ids = [index for index, legal in enumerate(env.action_mask(actor)) if legal]
    agreement = {
        str(key): int(value) for key, value in dict(record.get("action_agreement", {})).items()
    }
    codec = ActionCodec()
    action_payloads: dict[str, dict[str, Any]] = {}
    for label in ("D0", "StageF2_best"):
        action_id = agreement.get(label)
        if action_id is None or action_id not in legal_ids:
            action_payloads[label] = {"action_id": action_id, "status": "MISSING_OR_ILLEGAL"}
        else:
            action_payloads[label] = {
                "action_id": action_id,
                "semantic_action": action_to_dict(codec.decode(action_id, state)),
                "status": "PASS",
            }
    signals = cross_round_breakdown(observation)
    role_scores = {}
    for role in Role:
        action_id = codec.encode(ChooseRole(role))
        if action_id in legal_ids:
            role_scores[role.value] = float(score_cross_round_role(observation, role))
    selected_role = action_payloads["D0"].get("semantic_action", {}).get("role")
    selected_role_score = (
        float(role_scores.get(str(selected_role), 0.0)) if selected_role is not None else 0.0
    )
    return {
        "state_id": str(record["record_id"]),
        "source": "stage_f3_fixed_prefix_divergence_library",
        "seed": int(record["seed"]),
        "round": int(record["round"]),
        "actor": actor,
        "ecology": str(record.get("ecology", "")),
        "next_round_position": int(next_round_position(observation)),
        "tags": list(record.get("tags", [])),
        "signals": {key: float(value) for key, value in signals.items()},
        "legal_action_ids": legal_ids,
        "actions": action_payloads,
        "threat_diagnostics": {
            "opponent_activation_threat": float(signals.get("OPPONENT_ACTIVATION_THREAT", 0.0)),
            "role_beneficiary_gap": max(role_scores.values(), default=0.0) - selected_role_score,
            "role_enabling": selected_role_score > 0.0,
            "role_scores": role_scores,
            "status": "SOURCE_DIAGNOSTIC_ONLY",
        },
        "conversion_consequence": {
            "D0_action": _branch_summary(branch_rows.get("D0_action", [])),
            "StageF2_action": _branch_summary(branch_rows.get("StageF2_action", [])),
        },
        "endgame_consequence": {
            "D0_action": _branch_summary(branch_rows.get("D0_action", [])),
            "StageF2_action": _branch_summary(branch_rows.get("StageF2_action", [])),
        },
        "F4_action": {"status": "NOT_RUN_NO_CANDIDATE"},
        "F4_probability_or_logit": {"status": "NOT_AVAILABLE_NO_CANDIDATE"},
        "public_info_safe": not bool(
            {"secret_vp", "vp_chips", "plantation_deck", "hidden_deck", "rng"} & set(record)
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--minimum-states", type=int, default=20)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    if args.minimum_states <= 0:
        raise ValueError("minimum-states must be positive")

    analysis = json.loads((F3_ROOT / "analysis.json").read_text(encoding="utf-8"))
    fixed = analysis["counterfactuals"]["fixed_prefix_divergence"]
    state_ids = list(dict.fromkeys(str(row["state_id"]) for row in fixed["results"]))
    if len(state_ids) < args.minimum_states:
        raise RuntimeError("Stage F.3 fixed-prefix library has fewer than the requested states")
    state_ids = state_ids[: args.minimum_states]
    records = _source_records()
    rows_by_state_and_branch: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(
        lambda: defaultdict(list)
    )
    for row in fixed["results"]:
        rows_by_state_and_branch[str(row["state_id"])][str(row["branch"])].append(dict(row))
    selected_records = []
    missing_records = []
    for state_id in state_ids:
        record = records.get(state_id)
        if record is None:
            missing_records.append(state_id)
        else:
            selected_records.append(record)
    validation = validate_challenge_records(selected_records)
    cases = [
        _case(record, rows_by_state_and_branch[str(record["record_id"])])
        for record in selected_records
    ]
    result = {
        "protocol": "stage_f4_fixed_prefix_diagnostic_v1",
        "requested_states": args.minimum_states,
        "states_selected": len(cases),
        "source_status": fixed["status"],
        "source_summary": fixed["summary"],
        "missing_source_records": missing_records,
        "validation": validation,
        "candidate_status": "NOT_RUN_NO_CANDIDATE",
        "candidate_comparison": "NOT_RUN_NO_CANDIDATE",
        "cases": cases,
    }
    _write(args.output, result)
    print(
        json.dumps(
            {
                "output": str(args.output),
                "states_selected": len(cases),
                "validation": validation["status"],
                "candidate_comparison": result["candidate_comparison"],
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
