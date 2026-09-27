"""F24 evaluation identity, four-seat integrity and statistical boundaries."""

from __future__ import annotations

import subprocess
import sys
import time
from copy import deepcopy
from pathlib import Path

import numpy as np
import pytest
from scripts import evaluate_stage_f23 as f23
from scripts import evaluate_stage_f24 as evaluation
from scripts.stage_f20 import atomic_json, balanced_assignments
from scripts.stage_f21 import ProtocolViolation, read_json
from scripts.train_stage_f20 import _digest


def _spec(table: str = "H03") -> dict:
    return {
        "task_id": f"eval/EVALUATION/000/{table}/PARENT",
        "execution_protocol": evaluation.PROTOCOL,
        "split": "EVALUATION",
        "table_id": table,
        "model_id": "PARENT",
        "checkpoint_sha256": "a" * 64,
        "seed_index": 0,
        "seed": 12,
        "source_hash": "b" * 64,
        "input_hash": "c" * 64,
        "seed_hash": "d" * 64,
    }


def _rows(spec: dict) -> list[dict]:
    assignments = balanced_assignments(evaluation.TABLE_TEMPLATES[spec["table_id"]], 0)
    result = []
    for focal, labels in enumerate(assignments):
        result.append(
            {
                **spec,
                "focal": focal,
                "permutation_index": focal,
                "labels": list(labels),
                "terminal": True,
                "terminal_rank": focal + 1,
                "first_place": focal == 0,
                "terminal_score": 31.0,
                "score_margin": -2.0,
                "action_digest": "a" * 64,
                "terminal_digest": "b" * 64,
                "rng_state_digest": "c" * 64,
                "behavior": {},
                "public_opportunities": {},
                "role_counts": {},
            }
        )
    return result


def test_fixed_28_tables_and_unique_m3_alias() -> None:
    assert len(evaluation.TABLE_ORDER) == len(set(evaluation.TABLE_ORDER)) == 28
    assert "D00" not in evaluation.TABLE_ORDER
    assert evaluation.TABLE_TEMPLATES["M3_D0_3"] == ("E", "D0", "D0", "D0")
    assert len(evaluation.PRIMARY_TABLES) == 6
    assert evaluation.EXPECTED_SHARDS == {"CALIBRATION": 336, "EVALUATION": 4704}


def test_f24_shard_rejects_wrong_order_model_and_partial_commit() -> None:
    spec = _spec()
    rows = _rows(spec)
    evaluation.validate_shard(rows, spec)
    for mutation in (
        lambda x: x.pop(),
        lambda x: x[0].__setitem__("labels", list(reversed(x[0]["labels"]))),
        lambda x: x[0].__setitem__("model_id", "s0A"),
        lambda x: x[0].__setitem__("focal", 1),
        lambda x: x[0].__setitem__("action_digest", "invalid"),
        lambda x: x[0].__setitem__("terminal_score", float("nan")),
    ):
        wrong = deepcopy(rows)
        mutation(wrong)
        with pytest.raises(ProtocolViolation):
            evaluation.validate_shard(wrong, spec)


def test_pairing_sign_and_learning_labels() -> None:
    ranks = np.full((7, 28, 24, 4), 2, dtype=float)
    first = np.zeros_like(ranks)
    for index in (2, 4, 6):
        ranks[index] = 1
        first[index] = 1
    rank, first_gain = evaluation.paired_gains(ranks, first)
    assert rank["B_minus_A"].shape == (3, 28, 24)
    assert np.all(rank["B_minus_A"] == 1)
    assert np.all(first_gain["B_minus_A"] == 1)
    assert np.all(rank["A_minus_PARENT"] == 0)
    with pytest.raises(ValueError):
        evaluation.paired_gains(ranks[:, :, :23], first[:, :, :23])
    positive = (0.11, (0.01, 0.2))
    negative = (0.0, (-0.1, 0.1))
    tables = {name: {"rank": positive, "first_place": positive} for name in evaluation.TABLE_ORDER}
    controls = {name: tables[name] for name in evaluation.CONTROL_TABLES}
    evidence = {
        "primary_rank": positive,
        "replicate_primary": [0.2, 0.1, 0.0],
        "tables": tables,
        "controls": controls,
        "macro_rank": positive,
    }
    assert evaluation.evidence_label("COMPLETE", evidence, evidence, evidence) == (
        "POOL_CURRICULUM_FOLLOWUP_CANDIDATE"
    )
    assert evaluation.evidence_label("INCOMPLETE", evidence, evidence, evidence) == "NOT_ASSESSED"
    weak = {**evidence, "primary_rank": negative}
    assert evaluation.evidence_label("COMPLETE", weak, evidence, evidence) == (
        "STANDARD_CONTINUATION_SIGNAL_ONLY"
    )
    with pytest.raises(ValueError):
        evaluation.controls_pass({})


def test_old_seed_eight_shard_same_and_cross_process_replay(tmp_path: Path) -> None:
    """D0/PARENT on four table types: 64 independent instrument games."""
    seed_manifest = read_json(f23.RUN_ROOT / "seed_manifest.json")
    seed = int(seed_manifest["namespaces"]["CALIBRATION"]["base"])
    specs = []
    for table in ("M3_D0_3", "D03", "H02", "H03"):
        for model in ("D0", "r0A"):
            spec = _spec(table)
            spec.update(
                {
                    "split": "INSTRUMENT",
                    "model_id": model,
                    "seed": seed,
                    "task_id": f"instrument/{table}/{model}",
                }
            )
            specs.append(spec)
    policies = f23.load_f23_policies()
    direct = [
        _digest(evaluation.execute_shard(spec, policies[spec["model_id"]], time.time() + 600))
        for spec in specs
    ]
    path = tmp_path / "specs.json"
    atomic_json(path, {"specs": specs})
    script = (
        "import json,sys,time; from pathlib import Path; "
        "from scripts import evaluate_stage_f24 as e,evaluate_stage_f23 as f; "
        "from scripts.stage_f21 import read_json; "
        "from scripts.train_stage_f20 import _digest; "
        "specs=read_json(Path(sys.argv[1]))['specs']; p=f.load_f23_policies(); "
        "print(json.dumps([_digest(e.execute_shard(s,p[s['model_id']],time.time()+600)) "
        "for s in specs]))"
    )
    process = subprocess.run(
        [sys.executable, "-c", script, str(path)],
        cwd=evaluation.ROOT,
        capture_output=True,
        text=True,
        timeout=600,
    )
    assert process.returncode == 0, process.stderr
    import json

    assert json.loads(process.stdout) == direct
