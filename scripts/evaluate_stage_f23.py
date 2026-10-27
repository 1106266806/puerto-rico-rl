"""Evaluate frozen F21 r0A against D0 on sixteen fixed opponent ecologies.

This module deliberately has no training imports or checkpoint-writing path.  All
game execution uses the frozen F21 evaluator; F23 owns only provenance, task
selection, scheduling, and fixed-checkpoint statistics.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
import time
import traceback
import uuid
from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
for entry in (ROOT / "src", ROOT):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from puerto_rico.rl.crossplay import load_model_policies  # noqa: E402
from puerto_rico.rl.env import PuertoRicoEnv  # noqa: E402
from puerto_rico.rl.ppo import configure_torch_threads, require_torch  # noqa: E402
from puerto_rico.rl.stage_f4_eval import F4_PROTOCOL_TEMPLATES  # noqa: E402
from scripts import complete_stage_f21_holdout as prior  # noqa: E402
from scripts import evaluate_stage_f21 as old_eval  # noqa: E402
from scripts import train_stage_f21 as old_train  # noqa: E402
from scripts.stage_f20 import (  # noqa: E402
    atomic_json,
    file_sha256,
    progression_intersects,
)
from scripts.stage_f21 import (  # noqa: E402
    NeedsHandoff,
    ProtocolViolation,
    WorkerJob,
    check_deadline,
    read_json,
    supervise_workers,
)
from scripts.train_stage_f11 import _load_frozen_policies  # noqa: E402

PROTOCOL = "stage_f23_ecology_robustness_v2"
ORIGIN = prior.ORIGIN
PRIOR = prior.RUN_ROOT
LEGACY_ROOT = ROOT / "runs/strategy_diagnostics/stage_f23_ecology_robustness"
RUN_ROOT = ROOT / "runs/strategy_diagnostics/stage_f23_ecology_robustness_v2"
ENGINEERING_ROOT = ROOT / "runs/engineering_validation/stage_f23_v2"
CANDIDATE = "r0A"
CANDIDATE_SHA256 = "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349"
FOCAL_MODELS = ("D0", CANDIDATE)
OPPONENT_ALIASES = {"P0": "r0A", "P1": "r1A", "P2": "r2A"}
TARGET_ADDED_SAMPLES = 1_048_576
TOTAL_SECONDS = 12 * 3600
FINALIZATION_SECONDS = 3600
STARTUP_SECONDS = 300
MAX_SHARD_SECONDS = 900
SAFETY_FACTOR = 1.25
CALIBRATION_SEEDS = 6
CONFIRMATION_SEEDS = 192
BOOTSTRAP_REPETITIONS = 10_000
BOOTSTRAP_SEED = 23023
EXPECTED_SHARDS = {"CALIBRATION": 192, "CONFIRM": 6144}
SOURCE_FILES = (
    "scripts/evaluate_stage_f23.py",
    "tests/training/test_stage_f23_evaluation.py",
    "docs/stage-f23-ecology-robustness.md",
)
TABLES = (
    ("X01", ("SLD_v3", "SLD_v3", "SLD_v3")),
    ("X02", ("QB_v3", "QB_v3", "QB_v3")),
    ("X03", ("HHE_v3", "HHE_v3", "HHE_v3")),
    ("X04", ("SLD_v3", "SLD_v3", "QB_v3")),
    ("X05", ("SLD_v3", "SLD_v3", "HHE_v3")),
    ("X06", ("QB_v3", "QB_v3", "SLD_v3")),
    ("X07", ("QB_v3", "QB_v3", "HHE_v3")),
    ("X08", ("HHE_v3", "HHE_v3", "SLD_v3")),
    ("X09", ("HHE_v3", "HHE_v3", "QB_v3")),
    ("D00", ("D0", "D0", "D0")),
    ("D01", ("P0", "D0", "D0")),
    ("D02", ("P0", "P0", "D0")),
    ("D03", ("P0", "P0", "P0")),
    ("H01", ("P1", "P1", "P1")),
    ("H02", ("P2", "P2", "P2")),
    ("H03", ("P0", "P1", "P2")),
)
TABLE_ORDER = tuple(name for name, _ in TABLES)
TEMPLATES = {name: ("E", *opponents) for name, opponents in TABLES}
FAMILIES = {
    "EXPERT_CONCENTRATION": tuple(f"X{i:02d}" for i in range(1, 10)),
    "CANDIDATE_DENSITY": ("D01", "D02", "D03"),
    "SIBLING_OPPONENTS": ("H01", "H02", "H03"),
}
ANCHOR = "D00"
assert len(TABLE_ORDER) == len(set(TABLE_ORDER)) == 16


def now_utc(stamp: float | None = None) -> str:
    return datetime.fromtimestamp(time.time() if stamp is None else stamp, UTC).isoformat()


def normalize_json(value: Any) -> Any:
    """Preserve JSON types and sequence order, accepting tuples as arrays."""
    if value is None or type(value) in (bool, int, str):
        return value
    if type(value) is float:
        if not math.isfinite(value):
            raise ValueError("nonfinite JSON number")
        return value
    if isinstance(value, (list, tuple)):
        return [normalize_json(item) for item in value]
    if isinstance(value, dict):
        if not all(type(key) is str for key in value):
            raise TypeError("JSON object keys must be strings")
        return {key: normalize_json(value[key]) for key in sorted(value)}
    raise TypeError(f"unsupported JSON type: {type(value).__name__}")


def canonical_json_bytes(value: Any) -> bytes:
    return json.dumps(
        normalize_json(value),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def first_json_difference(actual: Any, expected: Any, path: str = "$") -> str:
    if type(actual) is not type(expected):
        return f"{path}: {type(actual).__name__} != {type(expected).__name__}"
    if isinstance(actual, dict):
        if actual.keys() != expected.keys():
            return f"{path}: object keys differ"
        pairs = ((f"{path}.{key}", actual[key], expected[key]) for key in actual)
    elif isinstance(actual, list):
        if len(actual) != len(expected):
            return f"{path}: array lengths differ"
        pairs = (
            (f"{path}[{i}]", a, b) for i, (a, b) in enumerate(zip(actual, expected, strict=True))
        )
    else:
        return f"{path}: {actual!r} != {expected!r}"[:240]
    for child, a, b in pairs:
        if canonical_json_bytes(a) != canonical_json_bytes(b):
            return first_json_difference(a, b, child)
    return f"{path}: encoding differs"


def write_once(path: Path, value: Mapping[str, Any]) -> None:
    expected = canonical_json_bytes(dict(value))
    if path.exists():
        actual = read_json(path)
        if canonical_json_bytes(actual) != expected:
            difference = first_json_difference(normalize_json(actual), normalize_json(dict(value)))
            raise ProtocolViolation(f"frozen artifact differs: {path}; {difference}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("wb") as stream:
        stream.write(expected)
        stream.flush()
        os.fsync(stream.fileno())
    if canonical_json_bytes(read_json(temporary)) != expected:
        raise ProtocolViolation("JSON readback differs")
    os.replace(temporary, path)


def manifest(root: Path = RUN_ROOT) -> dict[str, Any]:
    value = read_json(root / "manifest.json")
    if (
        value.get("protocol") != PROTOCOL
        or value.get("run_kind") not in ("EXPERIMENT", "INSTRUMENT")
        or value.get("candidate") != CANDIDATE
        or value.get("training_started") is not False
        or value.get("workers") != 4
        or value.get("torch_threads") != 1
        or float(value["deadline_at"]) != float(value["started_at"]) + TOTAL_SECONDS
        or float(value["eval_finish_at"]) != float(value["deadline_at"]) - FINALIZATION_SECONDS
    ):
        raise ProtocolViolation("F23 immutable identity or 12-hour clock changed")
    return value


def checkpoint(root: Path, name: str, *, status: str, evidence: Any, next_command: str) -> None:
    atomic_json(
        root / "checkpoints" / f"{name}.json",
        {"status": status, "at": now_utc(), "evidence": evidence, "next_command": next_command},
    )


def table_overlap() -> dict[str, list[str]]:
    original = {
        tuple(sorted(x for x in template if x != "E"))
        for template in F4_PROTOCOL_TEMPLATES.values()
    }
    return {
        name: ["F4/F22"] if tuple(sorted(opponents)) in original else []
        for name, opponents in TABLES
    }


def make_policy_map(
    frozen: Mapping[str, Any], endpoints: Mapping[str, Any], focal_name: str
) -> dict[str, Any]:
    if any(label in frozen for label in ("E", "P0", "P1", "P2")):
        raise ProtocolViolation("reserved opponent alias already exists")
    if focal_name not in FOCAL_MODELS or set(endpoints) != {"D0", "r0A", "r1A", "r2A"}:
        raise ProtocolViolation("F23 model inventory differs")
    result = dict(frozen)
    result.update({alias: endpoints[model] for alias, model in OPPONENT_ALIASES.items()})
    result["E"] = endpoints[focal_name]
    return result


def initial_governor(seed: int) -> int:
    env = PuertoRicoEnv()
    env.reset(seed=seed)
    if env.state is None:
        raise ProtocolViolation("F23 seed produced no state")
    return int(env.state.initial_governor)


def source_identity() -> dict[str, Any]:
    from scripts import evaluate_stage_f22 as predecessor

    previous = prior.validate_origin_code()
    prior.verify_frozen_source(PRIOR)
    predecessor.verify_source(predecessor.RUN_ROOT)
    return {
        "protocol": PROTOCOL,
        "origin_source_sha256": file_sha256(ORIGIN / "source_manifest.json"),
        "prior_source_sha256": file_sha256(PRIOR / "source_manifest.json"),
        "f22_source_sha256": file_sha256(predecessor.RUN_ROOT / "source_manifest.json"),
        "origin_recorded_file_count": len(previous["files"]),
        "files": {name: file_sha256(ROOT / name) for name in SOURCE_FILES},
        "runtime": previous["runtime"],
    }


def freeze_source(root: Path = RUN_ROOT) -> str:
    write_once(root / "source_manifest.json", source_identity())
    return verify_source(root)


def verify_source(root: Path = RUN_ROOT) -> str:
    path = root / "source_manifest.json"
    if read_json(path) != source_identity():
        raise ProtocolViolation("F23 source changed after freeze")
    return file_sha256(path)


def audit_inputs(root: Path) -> dict[str, Any]:
    """Repeatable read-only origin audit; writes only the caller's new snapshot."""
    from scripts import evaluate_stage_f22 as predecessor

    if any((place / "controller.lock").exists() for place in (ORIGIN, PRIOR, predecessor.RUN_ROOT)):
        raise ProtocolViolation("historical controller remains locked")
    source = predecessor.RUN_ROOT
    predecessor.verify_source(source)
    if read_json(source / "final.json").get("status") != "COMPLETE":
        raise ProtocolViolation("F22 execution not COMPLETE")
    if (
        read_json(source / "summary.json").get("learning_evidence_status")
        != "CANDIDATE_ACCEPTANCE_PASS"
    ):
        raise ProtocolViolation("F22 candidate acceptance differs")
    selection = read_json(source / "selection.json")
    if (
        selection.get("selected") != CANDIDATE
        or selection.get("selected_sha256") != CANDIDATE_SHA256
    ):
        raise ProtocolViolation("F22 selected candidate differs")
    if read_json(source / "validation_g5.json").get("status") != "PASS":
        raise ProtocolViolation("F22 G5 failed")
    predecessor.verify_tasks(source)
    for split in predecessor.EXPECTED_SHARDS:
        predecessor.validate_inventory(source, split)
    prior.verify_origin_files(PRIOR)
    prior.validate_training_endpoints()
    models = prior.model_paths()
    if models[CANDIDATE][1] != CANDIDATE_SHA256:
        raise ProtocolViolation("F23 selected endpoint changed")
    protected = {
        "origin": {name: file_sha256(ORIGIN / name) for name in prior.ORIGIN_FILES},
        "prior": {
            name: file_sha256(PRIOR / name)
            for name in (
                "manifest.json",
                "source_manifest.json",
                "inventory.json",
                "validation.json",
                "summary.json",
                "final.json",
            )
        },
        "f22": {
            name: file_sha256(source / name)
            for name in (
                "manifest.json",
                "selection.json",
                "input_manifest.json",
                "seed_manifest.json",
                "task_manifest.json",
                "source_manifest.json",
                "validation_g5.json",
                "summary.json",
                "final.json",
            )
        },
        "models": {name: digest for name, (_path, digest) in models.items()},
        "table_overlap": table_overlap(),
        "tables": TABLES,
    }
    write_once(root / "input_manifest.json", protected)
    checkpoint(root, "G0", status="PASS", evidence="input_manifest.json", next_command="--mode all")
    return {"status": "PASS", "tables": len(TABLES), "f22_candidate": CANDIDATE}


def verify_engineering_history(root: Path = ENGINEERING_ROOT) -> dict[str, Any]:
    value = read_json(root / "engineering_manifest.json")
    if value.get("protocol") != PROTOCOL or value.get("run_kind") != "ENGINEERING":
        raise ProtocolViolation("engineering identity differs")
    for name, digest in value["protected_files"].items():
        if file_sha256(ROOT / name) != digest:
            raise ProtocolViolation(f"protected historical file changed: {name}")
    if (LEGACY_ROOT / "controller.lock").exists():
        raise ProtocolViolation("legacy controller remains locked")
    return value


def open_engineering_context(root: Path) -> None:
    if (root / "engineering_manifest.json").exists():
        verify_engineering_history(root)
        return
    if read_json(LEGACY_ROOT / "final.json").get("status") != "INVALID":
        raise ProtocolViolation("legacy F23 failure evidence differs")
    recorded = read_json(LEGACY_ROOT / "source_manifest.json")
    import hashlib

    for name, digest in recorded["files"].items():
        blob = subprocess.check_output(["git", "show", f"c5e5d21:{name}"], cwd=ROOT)
        # Git stores LF; the original Windows source manifest hashed CRLF files.
        variants = (blob, blob.replace(b"\n", b"\r\n"))
        if digest not in {hashlib.sha256(data).hexdigest().upper() for data in variants}:
            raise ProtocolViolation(f"legacy Git source differs: {name}")
    write_once(
        root / "engineering_manifest.json",
        {
            "protocol": PROTOCOL,
            "run_kind": "ENGINEERING",
            "started_at": time.time(),
            "base_commit": "c5e5d21",
            "training_started": False,
            "protected_files": {
                str(path.relative_to(ROOT)): file_sha256(path)
                for path in LEGACY_ROOT.rglob("*")
                if path.is_file()
            },
        },
    )


def preparation_identity(root: Path = ENGINEERING_ROOT) -> dict[str, Any]:
    verify_engineering_history(root)
    return {
        "protocol": PROTOCOL,
        "source": source_identity(),
        "input_sha256": file_sha256(root / "input_manifest.json"),
        "engineering_sha256": file_sha256(root / "engineering_manifest.json"),
        "validation_sha256": file_sha256(root / "validation_g1.json"),
        "instrument_sha256": file_sha256(root / "instrument_evidence.json"),
        "reentry_sha256": file_sha256(root / "reentry_evidence.json"),
    }


def load_and_verify_preparation_ready(root: Path = ENGINEERING_ROOT) -> dict[str, Any]:
    value = read_json(root / "PREPARATION_READY.json")
    if value.get("status") != "PASS" or value.get("missing") != []:
        raise ProtocolViolation("engineering preparation is not PASS")
    if canonical_json_bytes(value.get("identity")) != canonical_json_bytes(
        preparation_identity(root)
    ):
        raise ProtocolViolation("engineering preparation identity changed")
    for name in ("validation_g1.json", "instrument_evidence.json", "reentry_evidence.json"):
        if read_json(root / name).get("status") != "PASS":
            raise ProtocolViolation(f"preparation evidence not PASS: {name}")
    return value


def execution_guard(root: Path, *, require_plan: bool = False) -> dict[str, Any]:
    state = manifest(root)
    if state["run_kind"] == "EXPERIMENT":
        load_and_verify_preparation_ready()
        if state.get("preparation_sha256") != file_sha256(
            ENGINEERING_ROOT / "PREPARATION_READY.json"
        ):
            raise ProtocolViolation("experiment preparation changed")
    final = root / "final.json"
    if final.exists() and read_json(final).get("status") in {
        "INVALID",
        "INCOMPLETE",
        "NEEDS_HANDOFF",
        "BUDGET_INSUFFICIENT",
    }:
        raise ProtocolViolation("terminal execution cannot resume")
    check_deadline(float(state["deadline_at"]))
    if require_plan:
        verify_source(root)
        verify_tasks(root)
    return state


def artifact_identity(root: Path) -> dict[str, str]:
    return {
        name: file_sha256(root / name)
        for name in (
            "manifest.json",
            "input_manifest.json",
            "source_manifest.json",
            "seed_manifest.json",
            "task_manifest.json",
        )
    }


def _progressions_and_values() -> tuple[list[tuple[int, int, int]], set[int], dict[str, Any]]:
    """Read the historical audit, then prove v3's executed training bounds."""
    history_path = ROOT / "runs/engineering_validation/stage_f21_v3/seed_history.json"
    history = read_json(history_path)
    progressions: list[tuple[int, int, int]] = [
        (int(item[0]), int(item[1]), int(item[2])) for item in history["progressions"]
    ]
    values = {int(item) for item in history["values"]}
    origin_seeds = read_json(ORIGIN / "seed_manifest.json")
    if origin_seeds.get("protocol") != prior.ORIGIN_PROTOCOL:
        raise ProtocolViolation("v3 seed manifest protocol differs")
    namespaces = origin_seeds["namespaces"]
    torch = require_torch()
    cursors: dict[str, int] = {}
    evidence: dict[str, Any] = {}
    for kind, expected_samples in (("formal", TARGET_ADDED_SAMPLES), ("pilot", 16_384)):
        for replicate in range(3):
            pair = []
            for arm in ("A", "B"):
                run_id = f"r{replicate}{arm}"
                directory = ORIGIN / kind / run_id
                pointer = read_json(directory / "latest.json")
                current = pointer["current"]
                path = directory / current["relative_path"]
                if (
                    int(current["added_samples"]) != expected_samples
                    or int(current["update_count"]) != expected_samples // 2048
                    or file_sha256(path) != current["sha256"]
                ):
                    raise ProtocolViolation(
                        f"v3 {kind} committed training pointer differs: {run_id}"
                    )
                payload = torch.load(path, map_location="cpu", weights_only=False)
                stage = payload["stage_f21_state"]
                identity = stage["recovery_identity"]
                namespace = f"{'TRAIN' if kind == 'formal' else 'PILOT_TRAIN'}_r{replicate}"
                base = int(namespaces[namespace]["base"])
                cursor = int(stage["collector_state"]["episode_cursor"])
                if (
                    identity["protocol"] != prior.ORIGIN_PROTOCOL
                    or int(identity["training_seed"]) != base
                    or int(stage["added_samples"]) != expected_samples
                    or not 0 < cursor <= int(namespaces[namespace]["count"])
                ):
                    raise ProtocolViolation(f"v3 {kind} cursor/namespace differs: {run_id}")
                cursors[f"{kind}/{run_id}"] = cursor
                evidence[f"{kind}/{run_id}"] = {
                    "path": str(path),
                    "sha256": current["sha256"],
                    "cursor": cursor,
                    "namespace": namespace,
                }
                pair.append(cursor)
            progressions.append((base, 1_000_003, max(pair)))
    # Historical reservations remain conservative exclusions, separately labeled.
    reservations = []
    for name, item in namespaces.items():
        triplet = (int(item["base"]), int(item["stride"]), int(item["count"]))
        progressions.append(triplet)
        reservations.append({"name": name, "progression": triplet})
    for entry in read_json(PRIOR / "inventory.json")["all_tasks"]:
        values.add(int(entry["seed"]))
    from scripts import evaluate_stage_f22 as predecessor

    f22_root = predecessor.RUN_ROOT
    f22_seeds = read_json(f22_root / "seed_manifest.json")
    if f22_seeds.get("protocol") != predecessor.PROTOCOL:
        raise ProtocolViolation("F22 seed manifest protocol differs")
    if f22_seeds.get("provenance", {}).get("history_sha256") != file_sha256(history_path):
        raise ProtocolViolation("F22 historical seed snapshot differs")
    for name in ("CALIBRATION", "CONFIRM"):
        item = f22_seeds["namespaces"][name]
        progression = (int(item["base"]), int(item["stride"]), int(item["count"]))
        if (
            progression[2] != predecessor.CALIBRATION_SEEDS
            if name == "CALIBRATION"
            else progression[2] != predecessor.CONFIRMATION_SEEDS
        ):
            raise ProtocolViolation(f"F22 {name} namespace size differs")
        progressions.append(progression)
        values.update(progression[0] + progression[1] * i for i in range(progression[2]))
    legacy = read_json(LEGACY_ROOT / "seed_manifest.json")
    if (
        legacy.get("protocol") != "stage_f23_ecology_robustness_v1"
        or read_json(LEGACY_ROOT / "final.json").get("status") != "INVALID"
    ):
        raise ProtocolViolation("legacy F23 reservation evidence differs")
    if (LEGACY_ROOT / "evaluation").exists():
        raise ProtocolViolation("legacy F23 unexpectedly contains evaluation artifacts")
    for name, count in (("CALIBRATION", 6), ("CONFIRM", 192)):
        item = legacy["namespaces"][name]
        triplet = (int(item["base"]), int(item["stride"]), int(item["count"]))
        if triplet[1:] != (1, count):
            raise ProtocolViolation("legacy F23 namespace size differs")
        progressions.append(triplet)
        reservations.append(
            {
                "name": f"F23_v1/{name}",
                "progression": triplet,
                "used": False,
                "source_sha256": file_sha256(LEGACY_ROOT / "seed_manifest.json"),
            }
        )
    return (
        progressions,
        values,
        {
            "history_path": str(history_path),
            "history_sha256": file_sha256(history_path),
            "origin_seed_sha256": file_sha256(ORIGIN / "seed_manifest.json"),
            "f22_seed_sha256": file_sha256(f22_root / "seed_manifest.json"),
            "checkpoint_cursors": cursors,
            "checkpoint_evidence": evidence,
            "reserved_not_necessarily_used": reservations,
        },
    )


def allocate_fresh_seeds(root: Path = RUN_ROOT) -> dict[str, Any]:
    saved = root / "seed_manifest.json"
    if saved.exists():
        value = read_json(saved)
        if value.get("protocol") != PROTOCOL:
            raise ProtocolViolation("saved F23 seed protocol differs")
        return value
    progressions, values, provenance = _progressions_and_values()
    old_progression_count, old_literal_count = len(progressions), len(values)
    allocations: dict[str, Any] = {}
    for name, count in (("CALIBRATION", 6), ("CONFIRM", 192)):
        for base in range(280_000_000, 280_010_000):
            candidate = (base, 1, count)
            if any(base + offset in values for offset in range(count)):
                continue
            if any(progression_intersects(*candidate, *old) for old in progressions):
                continue
            allocations[name] = {"base": base, "stride": 1, "count": count}
            progressions.append(candidate)
            values.update(range(base, base + count))
            break
        else:
            raise ProtocolViolation(f"no isolated F23 namespace: {name}")
    value = {
        "protocol": PROTOCOL,
        "namespaces": allocations,
        "provenance": provenance,
        "historical_progression_count": old_progression_count,
        "historical_literal_count": old_literal_count,
    }
    write_once(saved, value)
    return value


def task_specs(root: Path, split: str) -> list[dict[str, Any]]:
    if split not in EXPECTED_SHARDS:
        raise ValueError("unknown F23 split")
    seeds = read_json(root / "seed_manifest.json")["namespaces"][split]
    source_hash = verify_source(root)
    input_data = read_json(ORIGIN / "input_manifest.json")
    models = prior.model_paths()
    count = CALIBRATION_SEEDS if split == "CALIBRATION" else CONFIRMATION_SEEDS
    if int(seeds["count"]) != count or int(seeds["stride"]) != 1:
        raise ProtocolViolation("F23 seed namespace differs")
    opponent_hash = file_sha256(root / "input_manifest.json")
    specs = []
    for index in range(count):
        seed = int(seeds["base"]) + index
        for table_id in TABLE_ORDER:
            for focal_model in FOCAL_MODELS:
                checkpoint_path, checkpoint_hash = models[focal_model]
                specs.append(
                    {
                        "split": split,
                        "candidate_id": focal_model,
                        "checkpoint_samples": 0 if focal_model == "D0" else TARGET_ADDED_SAMPLES,
                        "protocol": table_id,
                        "seed_index": index,
                        "seed": seed,
                        "checkpoint": str(checkpoint_path),
                        "checkpoint_sha256": checkpoint_hash,
                        "source_manifest_hash": source_hash,
                        "opponent_registry_hash": input_data["opponent_registry_hash"],
                        "opponent_identity_hash": opponent_hash,
                        "task_id": f"eval/{split}/{focal_model}/{table_id}/{index:04d}",
                    }
                )
    if len(specs) != EXPECTED_SHARDS[split] or len({item["task_id"] for item in specs}) != len(
        specs
    ):
        raise ProtocolViolation("F23 task count/uniqueness differs")
    return specs


def freeze_tasks(root: Path = RUN_ROOT) -> dict[str, Any]:
    value = {
        "protocol": PROTOCOL,
        "run_kind": "EXPERIMENT",
        "manifest_sha256": file_sha256(root / "manifest.json"),
        "input_sha256": file_sha256(root / "input_manifest.json"),
        "source_sha256": verify_source(root),
        "seed_sha256": file_sha256(root / "seed_manifest.json"),
        "tasks": {split: task_specs(root, split) for split in EXPECTED_SHARDS},
    }
    write_once(root / "task_manifest.json", value)
    return value


def verify_tasks(root: Path = RUN_ROOT) -> dict[str, Any]:
    value = read_json(root / "task_manifest.json")
    if value["protocol"] != PROTOCOL:
        raise ProtocolViolation("F23 task protocol differs")
    for name, path in (
        ("manifest_sha256", root / "manifest.json"),
        ("input_sha256", root / "input_manifest.json"),
        ("source_sha256", root / "source_manifest.json"),
        ("seed_sha256", root / "seed_manifest.json"),
    ):
        if value[name] != file_sha256(path):
            raise ProtocolViolation(f"F23 task input changed: {name}")
    if manifest(root)["run_kind"] == "INSTRUMENT":
        if value.get("run_kind") != "INSTRUMENT" or value["tasks"] != {
            "INSTRUMENT": instrument_specs(root)
        }:
            raise ProtocolViolation("instrument task identity differs")
        return value
    if value.get("run_kind") != "EXPERIMENT":
        raise ProtocolViolation("formal task run kind differs")
    for split in EXPECTED_SHARDS:
        if value["tasks"][split] != task_specs(root, split):
            raise ProtocolViolation(f"F23 frozen {split} inventory differs")
    return value


def load_f23_policies() -> dict[str, dict[str, Any]]:
    configure_torch_threads(1)
    source = old_train.inputs()[1]
    frozen, _registry, _hashes, _pool = _load_frozen_policies(ROOT, source)
    paths = prior.model_paths()
    selected = ("D0", "r0A", "r1A", "r2A")
    if paths["r0A"][1] != CANDIDATE_SHA256:
        raise ProtocolViolation("F23 candidate checkpoint identity differs")
    for name in selected:
        path, digest = paths[name]
        if file_sha256(path) != digest:
            raise ProtocolViolation(f"F23 model hash changed: {name}")
    models = load_model_policies(
        [
            {
                "id": name,
                "checkpoint": str(paths[name][0]),
                "config": str(ROOT / "configs/ppo_stage_c.json"),
            }
            for name in selected
        ]
    )
    return {name: make_policy_map(frozen, models, name) for name in FOCAL_MODELS}


def execute_shard(
    spec: Mapping[str, Any], policies: Mapping[str, Any], deadline: float
) -> list[dict[str, Any]]:
    from scripts.stage_f20 import balanced_assignments

    table_id = str(spec["protocol"])
    if table_id not in TEMPLATES:
        raise ProtocolViolation("F23 unknown table")
    assignments = balanced_assignments(TEMPLATES[table_id], int(spec["seed_index"]))
    governor = initial_governor(int(spec["seed"]))
    rows = []
    for focal, labels in enumerate(assignments):
        check_deadline(deadline)
        result = old_eval.play_f21_game(
            seed=int(spec["seed"]),
            focal=focal,
            labels=labels,
            policies=dict(policies),
            deadline_at=deadline,
            trace_enabled=True,
        )
        player = result["players"][focal]
        top_group_size = sum(bool(p["first_place"]) for p in result["players"])
        row = {
            key: spec[key]
            for key in (
                "split",
                "candidate_id",
                "checkpoint_samples",
                "protocol",
                "seed_index",
                "seed",
                "checkpoint_sha256",
                "source_manifest_hash",
                "opponent_registry_hash",
                "opponent_identity_hash",
            )
        }
        row.update(
            {
                "focal": focal,
                "permutation_index": focal,
                "labels": list(labels),
                "initial_governor": governor,
                "relative_start_seat": (focal - governor) % 4,
                "terminal_rank": player["rank"],
                "terminal": True,
                "first_place": bool(player["first_place"]),
                "top_group_size": top_group_size,
                "score_margin": player["score_margin"],
                "terminal_score": player["score"],
                "terminal_digest": result["terminal_digest"],
                "action_digest": result["action_digest"],
                "rng_state_digest": result["rng_state_digest"],
                "behavior": player["behavior"],
                "public_opportunities": result["public_opportunities"],
                "role_counts": result["role_counts"],
                "rounds": result["rounds"],
                "decisions": result["decisions"],
            }
        )
        rows.append(row)
    validate_f23_shard(rows, spec)
    return rows


def validate_f23_shard(rows: list[dict[str, Any]], spec: Mapping[str, Any]) -> None:
    from scripts.stage_f20 import balanced_assignments

    if len(rows) != 4 or {row.get("focal") for row in rows} != {0, 1, 2, 3}:
        raise ProtocolViolation("F23 shard requires four distinct seats")
    table_id = str(spec["protocol"])
    if table_id not in TEMPLATES or spec["candidate_id"] not in FOCAL_MODELS:
        raise ProtocolViolation("F23 shard table/model differs")
    assignments = balanced_assignments(TEMPLATES[table_id], int(spec["seed_index"]))
    governor = initial_governor(int(spec["seed"]))
    for row in rows:
        focal = int(row["focal"])
        expected = {
            key: spec[key]
            for key in (
                "split",
                "candidate_id",
                "checkpoint_samples",
                "protocol",
                "seed_index",
                "seed",
                "checkpoint_sha256",
                "source_manifest_hash",
                "opponent_registry_hash",
                "opponent_identity_hash",
            )
        }
        expected.update(
            {
                "focal": focal,
                "permutation_index": focal,
                "labels": list(assignments[focal]),
                "initial_governor": governor,
                "relative_start_seat": (focal - governor) % 4,
            }
        )
        if any(row.get(key) != value for key, value in expected.items()):
            raise ProtocolViolation("F23 shard identity/order differs")
        if (
            row.get("terminal") is not True
            or row.get("terminal_rank") not in (1, 2, 3, 4)
            or not isinstance(row.get("first_place"), bool)
            or row["first_place"] != (row["terminal_rank"] == 1)
            or row.get("top_group_size") not in (1, 2, 3, 4)
            or not all(
                math.isfinite(float(row.get(key, float("nan"))))
                for key in ("terminal_score", "score_margin")
            )
        ):
            raise ProtocolViolation("F23 shard terminal outcome invalid")
        for key in ("terminal_digest", "action_digest", "rng_state_digest"):
            digest = row.get(key)
            if (
                not isinstance(digest, str)
                or len(digest) != 64
                or any(c not in "0123456789abcdef" for c in digest.lower())
            ):
                raise ProtocolViolation(f"F23 invalid {key}")
        if not isinstance(row.get("public_opportunities"), dict) or not isinstance(
            row.get("role_counts"), dict
        ):
            raise ProtocolViolation("F23 diagnostics absent")


def instrument_rows(spec: dict[str, Any]) -> list[dict[str, Any]]:
    policies = load_f23_policies()
    return execute_shard(spec, policies[spec["candidate_id"]], time.time() + MAX_SHARD_SECONDS)


def instrument_specs(root: Path) -> list[dict[str, Any]]:
    from scripts import evaluate_stage_f22 as predecessor

    seed = int(
        read_json(predecessor.RUN_ROOT / "seed_manifest.json")["namespaces"]["CALIBRATION"]["base"]
    )
    models = prior.model_paths()
    source_hash = verify_source(root)
    registry = read_json(ORIGIN / "input_manifest.json")["opponent_registry_hash"]
    return [
        {
            "split": "INSTRUMENT",
            "candidate_id": model,
            "checkpoint_samples": 0 if model == "D0" else TARGET_ADDED_SAMPLES,
            "protocol": table,
            "seed_index": 0,
            "seed": seed,
            "checkpoint": str(models[model][0]),
            "checkpoint_sha256": models[model][1],
            "source_manifest_hash": source_hash,
            "opponent_registry_hash": registry,
            "opponent_identity_hash": file_sha256(root / "input_manifest.json"),
            "task_id": f"instrument/{model}/{table}",
        }
        for table in ("X01", "D00", "D03", "H03")
        for model in FOCAL_MODELS
    ]


def create_instrument(root: Path) -> dict[str, Any]:
    """Build a bounded instrument inventory, never production seed namespaces."""
    if root.resolve() in (RUN_ROOT.resolve(), LEGACY_ROOT.resolve()):
        raise ProtocolViolation("instrument requires a separate directory")
    if not (root / "manifest.json").exists():
        started = time.time()
        write_once(
            root / "manifest.json",
            {
                "protocol": PROTOCOL,
                "run_kind": "INSTRUMENT",
                "started_at": started,
                "deadline_at": started + TOTAL_SECONDS,
                "eval_finish_at": started + TOTAL_SECONDS - FINALIZATION_SECONDS,
                "workers": 4,
                "torch_threads": 1,
                "candidate": CANDIDATE,
                "training_started": False,
            },
        )
    execution_guard(root)
    audit_inputs(root)
    freeze_source(root)
    specs = instrument_specs(root)
    write_once(
        root / "seed_manifest.json",
        {
            "protocol": PROTOCOL,
            "run_kind": "INSTRUMENT",
            "reused_seeds": [specs[0]["seed"]],
            "origin": "F22 CALIBRATION index 0; previously used",
        },
    )
    value = {
        "protocol": PROTOCOL,
        "run_kind": "INSTRUMENT",
        "manifest_sha256": file_sha256(root / "manifest.json"),
        "input_sha256": file_sha256(root / "input_manifest.json"),
        "source_sha256": verify_source(root),
        "seed_sha256": file_sha256(root / "seed_manifest.json"),
        "tasks": {"INSTRUMENT": specs},
    }
    write_once(root / "task_manifest.json", value)
    return verify_tasks(root)


def run_instrument_validation(root: Path) -> dict[str, Any]:
    """Eight real shards: drain a synchronized first wave, resume, compare reference."""
    import multiprocessing

    plan = create_instrument(root)
    signal = multiprocessing.get_context("spawn").Event()
    requested = False

    def tick(slots: Any) -> None:
        nonlocal requested
        if signal.is_set() and not requested:
            atomic_json(
                root / "pause_request.json",
                {
                    "request_id": "instrument-first-wave",
                    "requested_at": time.time(),
                },
            )
            requested = True

    with old_train.exclusive_controller_lock(root):
        first = run_split(
            root, "INSTRUMENT", 4, instrument_tick=tick, instrument_first_wave_event=signal
        )
        if first != {"status": "PAUSED", "split": "INSTRUMENT", "complete": 4, "missing": 4}:
            raise ProtocolViolation(f"instrument pause boundary differs: {first}")
        atomic_json(root / "final.json", {"status": "PAUSED"})
    if (root / "controller.lock").exists() or pause_requested(root):
        raise ProtocolViolation("instrument pause did not drain/release/consume")
    before_clock = read_json(root / "manifest.json")
    with old_train.exclusive_controller_lock(root):
        execution_guard(root, require_plan=True)
        resumed = run_split(root, "INSTRUMENT", 4)
    if resumed["complete"] != 8 or before_clock != read_json(root / "manifest.json"):
        raise ProtocolViolation("instrument resume changed clock or count")
    policies = load_f23_policies()
    cases: list[dict[str, Any]] = []
    for spec in plan["tasks"]["INSTRUMENT"]:
        expected = read_json(new_shard_path(root, spec))["rows"]
        same = execute_shard(spec, policies[spec["candidate_id"]], time.time() + MAX_SHARD_SECONDS)
        if canonical_json_bytes(same) != canonical_json_bytes(expected):
            difference = first_json_difference(same, expected)
            atomic_json(
                root / "first_difference.json",
                {"task_id": spec["task_id"], "difference": difference},
            )
            raise ProtocolViolation(f"instrument trajectory differs: {difference}")
        path = root / "reference" / f"{spec['candidate_id']}_{spec['protocol']}.json"
        write_once(path, {"rows": same})
        cases.append(
            {
                "task_id": spec["task_id"],
                "committed": validated_shard(root, spec),
                "reference_path": str(path),
                "reference_sha256": file_sha256(path),
            }
        )
    events = read_json(root / "evaluation/INSTRUMENT/worker_events.json")["events"]
    if Counter(event["task_id"] for event in events if event["kind"] == "COMMITTED") != Counter(
        spec["task_id"] for spec in plan["tasks"]["INSTRUMENT"]
    ):
        raise ProtocolViolation("instrument task committed more than once")
    result = {
        "status": "PASS",
        "run_kind": "INSTRUMENT",
        "games": 64,
        "source": source_identity(),
        "cases": cases,
        "paused_complete": 4,
        "resumed_complete": 8,
        "seed": plan["tasks"]["INSTRUMENT"][0]["seed"],
        "worker_task_seconds": sum(case["committed"]["seconds"] for case in cases),
    }
    write_once(root / "evidence.json", result)
    return result


def _replay_worker(connection: Any, spec: dict[str, Any], old: bool, deadline: float) -> None:
    try:
        if old:
            policies = prior.load_policies(spec)
        else:
            policies = load_f23_policies()[spec["candidate_id"]]
        connection.send({"status": "READY"})
        if old:
            rows = prior.execute_games(spec, policies, deadline)
        else:
            rows = execute_shard(spec, policies, deadline)
        connection.send({"rows": rows})
    except BaseException as error:
        connection.send({"error": repr(error)})
    finally:
        connection.close()


def bounded_replay(spec: dict[str, Any], *, old: bool, deadline: float) -> list[dict[str, Any]]:
    import multiprocessing

    context = multiprocessing.get_context("spawn")
    parent, child = context.Pipe()
    process = context.Process(target=_replay_worker, args=(child, spec, old, deadline))
    process.start()
    child.close()
    try:
        startup_deadline = min(time.time() + STARTUP_SECONDS, deadline)
        while not parent.poll(0.05):
            check_deadline(startup_deadline)
            if not process.is_alive():
                raise NeedsHandoff("replay worker exited during initialization")
        ready = parent.recv()
        if ready != {"status": "READY"}:
            raise ProtocolViolation(f"replay initialization failed: {ready}")
        while not parent.poll(0.05):
            check_deadline(deadline)
            if not process.is_alive():
                raise NeedsHandoff("replay worker exited before result")
        result = parent.recv()
        check_deadline(deadline)
        if "error" in result:
            raise ProtocolViolation(f"replay worker failed: {result['error']}")
        rows: list[dict[str, Any]] = result["rows"]
        return rows
    finally:
        process.join(timeout=1)
        if process.is_alive():
            process.terminate()
            process.join(timeout=3)
        if process.is_alive():
            process.kill()
            process.join(timeout=3)
        parent.close()
        if process.is_alive():
            raise NeedsHandoff("replay worker could not be reaped")


def validate_replay_cache(root: Path) -> dict[str, Any]:
    value = read_json(root / "replay.json")
    if value.get("status") != "PASS" or value.get("identity") != artifact_identity(root):
        raise ProtocolViolation("saved F23 replay identity differs")
    cases = value.get("cases", [])
    if len(cases) != 58 or len({case["task_id"] for case in cases}) != 58:
        raise ProtocolViolation("saved replay cases missing/duplicated")
    for case in cases:
        path = root / case["evidence_path"]
        if file_sha256(path) != case["evidence_sha256"]:
            raise ProtocolViolation("saved replay evidence changed")
        evidence = read_json(path)
        if evidence["same"] != evidence["cross"]:
            raise ProtocolViolation("saved replay trajectories differ")
        if "origin_path" in evidence:
            if file_sha256(Path(evidence["origin_path"])) != evidence["origin_sha256"]:
                raise ProtocolViolation("saved replay origin changed")
            if evidence["same"] != read_json(Path(evidence["origin_path"]))["rows"]:
                raise ProtocolViolation("saved replay origin trajectory differs")
    return value


def replay(root: Path = RUN_ROOT) -> dict[str, Any]:
    from scripts import evaluate_stage_f22 as predecessor

    state = execution_guard(root, require_plan=True)
    saved = root / "replay.json"
    if saved.exists():
        return validate_replay_cache(root)
    verify_tasks(root)
    started = time.perf_counter()
    cases: list[dict[str, Any]] = []
    old_root = predecessor.RUN_ROOT
    old_specs = [
        item
        for item in predecessor.verify_tasks(old_root)["tasks"]["CONFIRM"]
        if item["seed_index"] == 0 and item["candidate_id"] in FOCAL_MODELS
    ]
    if len(old_specs) != 26:
        raise ProtocolViolation("F23 old replay count differs")
    for spec in old_specs:
        pause_boundary(root)
        expected = read_json(predecessor.new_shard_path(old_root, spec))["rows"]
        same = prior.execute_games(spec, prior.load_policies(spec), time.time() + MAX_SHARD_SECONDS)
        cross = bounded_replay(
            spec,
            old=True,
            deadline=min(time.time() + MAX_SHARD_SECONDS, float(state["eval_finish_at"])),
        )
        if same != expected or cross != expected:
            atomic_json(
                root / "replay_difference.json",
                {"task_id": spec["task_id"], "type": "old_trajectory"},
            )
            raise ProtocolViolation(f"F23 old replay diverged: {spec['task_id']}")
        evidence_path = root / "replay_cases" / f"old_{len(cases):03d}.json"
        write_once(
            evidence_path,
            {
                "same": same,
                "cross": cross,
                "origin_path": str(predecessor.new_shard_path(old_root, spec)),
                "origin_sha256": file_sha256(predecessor.new_shard_path(old_root, spec)),
            },
        )
        cases.append(
            {
                "evidence_path": str(evidence_path.relative_to(root)),
                "evidence_sha256": file_sha256(evidence_path),
                "task_id": spec["task_id"],
                "source_sha256": file_sha256(predecessor.new_shard_path(old_root, spec)),
            }
        )
    old_seed = int(read_json(old_root / "seed_manifest.json")["namespaces"]["CALIBRATION"]["base"])
    source_hash = verify_source(root)
    input_data = read_json(ORIGIN / "input_manifest.json")
    endpoint_paths = prior.model_paths()
    policies = load_f23_policies()
    for table_id in TABLE_ORDER:
        for focal_model in FOCAL_MODELS:
            pause_boundary(root)
            path, digest = endpoint_paths[focal_model]
            spec = {
                "split": "INSTRUMENT",
                "candidate_id": focal_model,
                "checkpoint_samples": 0 if focal_model == "D0" else TARGET_ADDED_SAMPLES,
                "protocol": table_id,
                "seed_index": 0,
                "seed": old_seed,
                "checkpoint": str(path),
                "checkpoint_sha256": digest,
                "source_manifest_hash": source_hash,
                "opponent_registry_hash": input_data["opponent_registry_hash"],
                "opponent_identity_hash": file_sha256(root / "input_manifest.json"),
                "task_id": f"instrument/{focal_model}/{table_id}",
            }
            same = execute_shard(spec, policies[focal_model], time.time() + MAX_SHARD_SECONDS)
            cross = bounded_replay(
                spec,
                old=False,
                deadline=min(time.time() + MAX_SHARD_SECONDS, float(state["eval_finish_at"])),
            )
            if same != cross:
                atomic_json(
                    root / "replay_difference.json",
                    {"task_id": spec["task_id"], "type": "new_trajectory"},
                )
                raise ProtocolViolation(f"F23 new replay diverged: {spec['task_id']}")
            evidence_path = root / "replay_cases" / f"new_{len(cases):03d}.json"
            write_once(evidence_path, {"same": same, "cross": cross})
            cases.append(
                {
                    "task_id": spec["task_id"],
                    "type": "new_trajectory",
                    "evidence_path": str(evidence_path.relative_to(root)),
                    "evidence_sha256": file_sha256(evidence_path),
                }
            )
    value = {
        "status": "PASS",
        "identity": artifact_identity(root),
        "source_sha256": source_hash,
        "old_shards": 26,
        "new_shards": 32,
        "executions": 116,
        "games": 464,
        "seconds": time.perf_counter() - started,
        "cases": cases,
    }
    write_once(saved, value)
    checkpoint(root, "G2", status="PASS", evidence="replay.json", next_command="--mode calibrate")
    return value


def new_shard_path(root: Path, spec: Mapping[str, Any]) -> Path:
    return (
        root
        / "evaluation"
        / str(spec["split"])
        / str(spec["candidate_id"])
        / str(spec["protocol"])
        / f"seed_{int(spec['seed_index']):04d}.json"
    )


def timing_path(root: Path, spec: Mapping[str, Any]) -> Path:
    return (
        root
        / "timing"
        / str(spec["split"])
        / str(spec["candidate_id"])
        / str(spec["protocol"])
        / f"seed_{int(spec['seed_index']):04d}.json"
    )


def validated_shard(root: Path, spec: Mapping[str, Any]) -> dict[str, Any] | None:
    from scripts import evaluate_stage_f22 as predecessor

    path = new_shard_path(root, spec)
    if not path.exists():
        return None
    record = read_json(path)
    if any(
        record.get(key) != expected
        for key, expected in (
            ("execution_protocol", PROTOCOL),
            ("execution_source_hash", spec["source_manifest_hash"]),
            ("origin_protocol", predecessor.PROTOCOL),
            ("origin_source_hash", file_sha256(predecessor.RUN_ROOT / "source_manifest.json")),
            ("task_id", spec["task_id"]),
            ("task_manifest_sha256", file_sha256(root / "task_manifest.json")),
            ("input_manifest_sha256", spec["opponent_identity_hash"]),
        )
    ):
        raise ProtocolViolation(f"F23 shard provenance differs: {spec['task_id']}")
    validate_f23_shard(record["rows"], spec)
    digest = file_sha256(path)
    receipt_path = timing_path(root, spec)
    seconds = None
    if receipt_path.exists():
        timing = read_json(receipt_path)
        if timing.get("task_id") != spec["task_id"] or timing.get("shard_sha256") != digest:
            raise ProtocolViolation("F23 timing receipt identity differs")
        seconds = float(timing["seconds"])
        if not math.isfinite(seconds) or seconds <= 0:
            raise ProtocolViolation("F23 timing receipt nonfinite")
    return {"task_id": spec["task_id"], "sha256": digest, "seconds": seconds, "rows": 4}


def _eval_worker(connection: Any, root_text: str) -> None:
    from scripts import evaluate_stage_f22 as predecessor

    try:
        root = Path(root_text)
        execution_guard(root)
        started = time.perf_counter()
        source_hash = verify_source(root)
        plan = verify_tasks(root)
        task_lookup = {spec["task_id"]: spec for specs in plan["tasks"].values() for spec in specs}
        policies_by_candidate = load_f23_policies()
        models = prior.model_paths()
        connection.send({"status": "READY", "load_seconds": time.perf_counter() - started})
        while True:
            request = connection.recv()
            if request == "STOP":
                break
            if not isinstance(request, dict) or request.get("op") != "EVAL":
                raise ProtocolViolation("F23 worker command differs")
            spec = request["spec"]
            deadline = float(request["deadline"])
            if (
                spec["source_manifest_hash"] != source_hash
                or task_lookup.get(spec["task_id"]) != spec
                or models[spec["candidate_id"]][1] != spec["checkpoint_sha256"]
                or float(deadline) != float(request["deadline"])
            ):
                raise ProtocolViolation("F23 worker task/model identity differs")
            began = time.perf_counter()
            started_at = time.time()
            rows = execute_shard(spec, policies_by_candidate[spec["candidate_id"]], deadline)
            check_deadline(deadline)
            path = new_shard_path(root, spec)
            if path.exists():
                raise ProtocolViolation("F23 committed shard already exists")
            atomic_json(
                path,
                {
                    "execution_protocol": PROTOCOL,
                    "execution_source_hash": source_hash,
                    "origin_protocol": predecessor.PROTOCOL,
                    "origin_source_hash": file_sha256(
                        predecessor.RUN_ROOT / "source_manifest.json"
                    ),
                    "task_id": spec["task_id"],
                    "task_manifest_sha256": file_sha256(root / "task_manifest.json"),
                    "input_manifest_sha256": spec["opponent_identity_hash"],
                    "rows": rows,
                },
            )
            digest = file_sha256(path)
            seconds = time.perf_counter() - began
            atomic_json(
                timing_path(root, spec),
                {
                    "task_id": spec["task_id"],
                    "shard_sha256": digest,
                    "started_at": started_at,
                    "ended_at": time.time(),
                    "seconds": seconds,
                },
            )
            connection.send(
                {
                    "status": "COMMITTED",
                    "task_id": spec["task_id"],
                    "sha256": digest,
                    "seconds": seconds,
                    "rows": 4,
                }
            )
    except BaseException as error:
        try:
            connection.send(
                {
                    "status": "ERROR",
                    "error_type": type(error).__name__,
                    "error": str(error),
                    "traceback": traceback.format_exc()[-8000:],
                }
            )
        except (BrokenPipeError, EOFError, OSError):
            pass
    finally:
        connection.close()


def pause_requested(root: Path) -> bool:
    path = root / "pause_request.json"
    if not path.exists():
        return False
    request = read_json(path)
    ack = root / "pause_ack.json"
    return not ack.exists() or read_json(ack).get("request_id") != request.get("request_id")


def run_split(
    root: Path,
    split: str,
    workers: int,
    *,
    instrument_tick: Any = None,
    instrument_first_wave_event: Any = None,
) -> dict[str, Any]:
    if split not in (*EXPECTED_SHARDS, "INSTRUMENT") or not 1 <= workers <= 4:
        raise ValueError("invalid F23 split/workers")
    state = execution_guard(root, require_plan=True)
    instrument = state["run_kind"] == "INSTRUMENT"
    if instrument != (split == "INSTRUMENT") or (
        (instrument_tick is not None or instrument_first_wave_event is not None) and not instrument
    ):
        raise ProtocolViolation("instrument hook/split cannot enter experiment")
    if time.time() >= float(state["eval_finish_at"]):
        raise TimeoutError("F23 evaluation cutoff reached")
    verify_source(root)
    task_plan = verify_tasks(root)
    if not instrument:
        validate_replay_cache(root)
    if split == "CONFIRM" and freeze_budget(root).get("status") != "PASS":
        raise ProtocolViolation("F23 budget not PASS")
    specs = task_plan["tasks"][split]
    expected_count = len(specs)
    completed: dict[str, dict[str, Any]] = {}
    pending = []
    for spec in specs:
        receipt = validated_shard(root, spec)
        if receipt is None:
            pending.append(spec)
        else:
            completed[spec["task_id"]] = receipt
    queue = iter(pending)
    inflight: set[str] = set()
    first_wave: set[int] = set()
    intervals = (
        read_json(root / "timing_ledger.json") if (root / "timing_ledger.json").exists() else {}
    )
    begun = time.time()

    def next_job(_index: int) -> WorkerJob | None:
        now = time.time()
        if pause_requested(root) or now >= float(state["eval_finish_at"]):
            return None
        if instrument_first_wave_event is not None and _index in first_wave:
            return None
        spec = next(queue, None)
        if spec is None:
            return None
        inflight.add(spec["task_id"])
        if instrument_first_wave_event is not None:
            first_wave.add(_index)
            if len(first_wave) == workers:
                instrument_first_wave_event.set()
        deadline = min(now + MAX_SHARD_SECONDS, float(state["eval_finish_at"]))
        return WorkerJob(
            spec["task_id"], {"op": "EVAL", "spec": spec, "deadline": deadline}, deadline
        )

    def lookup(job: WorkerJob) -> dict[str, Any] | None:
        return validated_shard(root, job.request["spec"])

    def on_commit(_index: int, job: WorkerJob, receipt: dict[str, Any]) -> None:
        old = completed.get(job.task_id)
        if old is not None and old != receipt:
            raise ProtocolViolation("F23 conflicting duplicate commit")
        completed[job.task_id] = receipt
        inflight.discard(job.task_id)
        atomic_json(
            root / "progress.json",
            {
                "split": split,
                "complete": len(completed),
                "missing": expected_count - len(completed),
                "updated_at": time.time(),
            },
        )

    try:
        if pending:
            supervise_workers(
                root=root,
                targets=[(_eval_worker, (str(root),)) for _ in range(min(workers, len(pending)))],
                next_job=next_job,
                lookup_commit=lookup,
                on_commit=on_commit,
                done=lambda: (
                    len(completed) == expected_count or (pause_requested(root) and not inflight)
                ),
                phase_finish=float(state["eval_finish_at"]),
                recovery_keys=[f"eval/{split}"] * min(workers, len(pending)),
                journal_path=root / "evaluation" / split / "worker_events.json",
                instrument=instrument,
                instrument_tick=instrument_tick,
            )
    finally:
        if pending:
            intervals.setdefault(split, []).append({"started_at": begun, "ended_at": time.time()})
            atomic_json(root / "timing_ledger.json", intervals)
    if pause_requested(root) and len(completed) < expected_count:
        request = read_json(root / "pause_request.json")
        atomic_json(
            root / "pause_ack.json",
            {"request_id": request["request_id"], "status": "PAUSED", "completed_at": time.time()},
        )
        status = "PAUSED"
    elif len(completed) == expected_count:
        status = "PASS"
    else:
        raise ProtocolViolation("F23 split stopped with unaccounted missing shards")
    result = {
        "status": status,
        "split": split,
        "complete": len(completed),
        "missing": expected_count - len(completed),
    }
    atomic_json(root / f"{split.lower()}_status.json", result)
    return result


def budget_feasible(
    manifest_value: Mapping[str, Any], now: float, estimates: Sequence[float]
) -> dict[str, Any]:
    values = [float(value) for value in estimates]
    if len(values) != 3 or not all(math.isfinite(value) and value > 0 for value in values):
        raise ValueError("missing or invalid F23 timing")
    estimated = max(values)
    finish = float(manifest_value["eval_finish_at"])
    return {
        "estimated_seconds": estimated,
        "eval_finish_at": finish,
        "feasible": now + SAFETY_FACTOR * estimated <= finish,
        "estimates": values,
        "frozen_at": now,
    }


def freeze_budget(root: Path = RUN_ROOT) -> dict[str, Any]:
    saved = root / "budget.json"
    if saved.exists():
        result = read_json(saved)
        if result.get("identity") != artifact_identity(root) or result[
            "source_sha256"
        ] != verify_source(root):
            raise ProtocolViolation("saved F23 budget source differs")
        for spec in verify_tasks(root)["tasks"]["CALIBRATION"]:
            receipt = validated_shard(root, spec)
            if receipt is None or receipt["seconds"] is None:
                raise ProtocolViolation("saved calibration timing evidence missing")
        if result.get("ledger_sha256") != file_sha256(root / "calibration_timing.json"):
            raise ProtocolViolation("saved calibration activity changed")
        if read_json(root / "calibration_timing.json")["intervals"] != read_json(
            root / "timing_ledger.json"
        ).get("CALIBRATION"):
            raise ProtocolViolation("calibration activity ledger changed")
        return result
    specs = verify_tasks(root)["tasks"]["CALIBRATION"]
    receipts = [validated_shard(root, spec) for spec in specs]
    if any(item is None for item in receipts):
        raise ProtocolViolation("calibration incomplete, cannot freeze budget")
    if any(item is None or item["seconds"] is None for item in receipts):
        raise ProtocolViolation("calibration timing evidence missing")
    ledger = read_json(root / "timing_ledger.json")
    intervals = ledger.get("CALIBRATION", [])
    if not intervals:
        raise ProtocolViolation("calibration activity intervals absent")
    wall = sum(float(row["ended_at"]) - float(row["started_at"]) for row in intervals)
    if wall <= 0 or not math.isfinite(wall):
        raise ProtocolViolation("calibration wall timing invalid")
    by_cell: dict[tuple[str, str], list[float]] = {}
    for spec, receipt in zip(specs, receipts, strict=True):
        assert receipt is not None
        by_cell.setdefault((spec["candidate_id"], spec["protocol"]), []).append(
            float(receipt["seconds"])
        )
    if len(by_cell) != 32 or any(len(values) != 6 for values in by_cell.values()):
        raise ProtocolViolation("calibration cell coverage differs")
    # A conservative scheduling projection: six-shard maxima per model/protocol.
    worker_journal = read_json(root / "evaluation/CALIBRATION/worker_events.json")
    startup = (
        sum(
            float(event.get("load_seconds", 0))
            for event in worker_journal["events"]
            if event.get("kind") == "READY"
        )
        / 4
    )
    cell_estimate = (
        sum(max(values) * CONFIRMATION_SEEDS / 4 for values in by_cell.values()) + startup
    )
    old_estimate = 13900.672 * 6144 / 4992
    decision = budget_feasible(
        manifest(root),
        time.time(),
        (wall * 6144 / 192, cell_estimate, old_estimate),
    )
    result = {
        "identity": artifact_identity(root),
        **decision,
        "status": "PASS" if decision["feasible"] else "BUDGET_INSUFFICIENT",
        "source_sha256": verify_source(root),
        "calibration_wall_seconds": wall,
        "cell_max_projection_seconds": cell_estimate,
        "prior_projection_seconds": old_estimate,
    }
    write_once(root / "calibration_timing.json", {"intervals": intervals})
    result["ledger_sha256"] = file_sha256(root / "calibration_timing.json")
    write_once(saved, result)
    return result


def request_pause(root: Path = RUN_ROOT) -> dict[str, Any]:
    state = manifest(root)
    if time.time() >= float(state["deadline_at"]):
        raise TimeoutError("F23 deadline reached")
    if not (root / "controller.lock").exists():
        ack = root / "pause_ack.json"
        if ack.exists() and (root / "final.json").exists():
            if read_json(root / "final.json").get("status") == "PAUSED":
                return {"status": "PAUSED", "message": "已安全暂停，可以合盖。"}
        raise ProtocolViolation("no F23 controller is active")
    request = root / "pause_request.json"
    if pause_requested(root):
        request_id = read_json(request)["request_id"]
    else:
        request_id = uuid.uuid4().hex
        atomic_json(request, {"request_id": request_id, "requested_at": time.time()})
    until = min(time.time() + MAX_SHARD_SECONDS + 90, float(state["deadline_at"]))
    while time.time() < until:
        ack = root / "pause_ack.json"
        if (
            ack.exists()
            and read_json(ack).get("request_id") == request_id
            and not (root / "controller.lock").exists()
        ):
            return {
                "status": "PAUSED",
                "message": "已安全暂停，可以合盖。",
                "request_id": request_id,
            }
        time.sleep(0.5)
    raise TimeoutError("pause not safely acknowledged; do not close the laptop")


def bootstrap_indices() -> np.ndarray:
    return np.random.default_rng(BOOTSTRAP_SEED).integers(
        0, CONFIRMATION_SEEDS, size=(BOOTSTRAP_REPETITIONS, CONFIRMATION_SEEDS)
    )


def seed_ci(by_seed: np.ndarray, draws: np.ndarray) -> tuple[float, tuple[float, float]]:
    if by_seed.shape != (192,) or not np.isfinite(by_seed).all():
        raise ValueError("invalid F23 seed-level gain")
    if draws.shape != (10_000, 192) or not np.issubdtype(draws.dtype, np.integer):
        raise ValueError("invalid F23 bootstrap schedule")
    if np.any((draws < 0) | (draws >= 192)):
        raise ValueError("F23 bootstrap index out of range")
    samples = by_seed[draws].mean(axis=1)
    low, high = np.quantile(samples, [0.025, 0.975])
    return float(by_seed.mean()), (float(low), float(high))


def primary_by_seed(gain: np.ndarray) -> np.ndarray:
    if gain.shape != (16, 192) or not np.isfinite(gain).all():
        raise ValueError("invalid F23 gain array")
    lookup = {name: index for index, name in enumerate(TABLE_ORDER)}
    families = [gain[[lookup[name] for name in names]].mean(axis=0) for names in FAMILIES.values()]
    return np.asarray(np.stack(families).mean(axis=0))


def robustness_label(
    *,
    execution_status: str,
    primary: tuple[float, tuple[float, float]],
    families: Mapping[str, Mapping[str, tuple[float, tuple[float, float]]]],
    tables: Mapping[str, Mapping[str, Any]],
    macro: tuple[float, tuple[float, float]],
) -> str:
    if execution_status != "COMPLETE":
        return "NOT_ASSESSED"
    if set(families) != set(FAMILIES) or set(tables) != set(TABLE_ORDER):
        raise ValueError("F23 classification inventory differs")
    primary_pass = primary[0] >= 0.10 and primary[1][0] > 0
    retained = (
        all(row["rank"][1][0] >= 0 for row in families.values())
        and all(
            row["rank"][1][0] >= -0.10 and row["first_place"][1][0] >= -0.03
            for row in tables.values()
        )
        and macro[1][0] >= 0
    )
    if primary_pass and retained:
        return "ROBUSTNESS_PASS"
    if primary_pass:
        return "AVERAGE_GAIN_WITH_ROBUSTNESS_GAPS"
    return "NO_SUPPORTED_GENERALIZATION"


def validate_inventory(root: Path, split: str) -> list[dict[str, Any]]:
    rows = []
    for spec in verify_tasks(root)["tasks"][split]:
        if validated_shard(root, spec) is None:
            raise ProtocolViolation(f"F23 {split} shard missing: {spec['task_id']}")
        rows.extend(read_json(new_shard_path(root, spec))["rows"])
    if len(rows) != EXPECTED_SHARDS[split] * 4:
        raise ProtocolViolation("F23 row inventory differs")
    return rows


def compute_statistics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    expected_shape = (2, 16, 192, 4)
    ranks = np.full(expected_shape, np.nan)
    first = np.full(expected_shape, np.nan)
    margins = np.full(expected_shape, np.nan)
    exclusive = np.full(expected_shape, np.nan)
    joint = np.full(expected_shape, np.nan)
    relative_ranks = np.full(expected_shape, np.nan)
    role_counts: Counter[tuple[str, str, str]] = Counter()
    opportunities: Counter[tuple[str, str, str]] = Counter()
    opportunity_seeds: dict[tuple[str, str, str], set[int]] = {}
    for row in rows:
        model = row["candidate_id"]
        table = row["protocol"]
        if model not in FOCAL_MODELS or table not in TABLE_ORDER:
            raise ProtocolViolation("unexpected F23 statistical identity")
        index = (
            FOCAL_MODELS.index(model),
            TABLE_ORDER.index(table),
            int(row["seed_index"]),
            int(row["focal"]),
        )
        relative_index = (*index[:3], int(row["relative_start_seat"]))
        if np.isfinite(ranks[index]) or np.isfinite(relative_ranks[relative_index]):
            raise ProtocolViolation("duplicate F23 paired row")
        ranks[index] = row["terminal_rank"]
        relative_ranks[relative_index] = row["terminal_rank"]
        first[index] = row["first_place"]
        margins[index] = row["score_margin"]
        exclusive[index] = bool(row["first_place"] and row["top_group_size"] == 1)
        joint[index] = bool(row["first_place"] and row["top_group_size"] > 1)
        for role, value in row["role_counts"].items():
            role_counts[(model, table, role)] += int(value)
        for label, value in row["public_opportunities"].items():
            identity = (model, table, label)
            opportunities[identity] += int(value)
            if int(value) > 0:
                opportunity_seeds.setdefault(identity, set()).add(int(row["seed_index"]))
    if any(
        not np.isfinite(array).all()
        for array in (ranks, first, margins, exclusive, joint, relative_ranks)
    ):
        raise ProtocolViolation("incomplete F23 paired tensor")
    if not np.isin(ranks, (1, 2, 3, 4)).all() or not np.isin(first, (0, 1)).all():
        raise ProtocolViolation("F23 terminal labels invalid")
    rank_gain = (ranks[0] - ranks[1]).mean(axis=-1)
    first_gain = (first[1] - first[0]).mean(axis=-1)
    draws = bootstrap_indices()
    primary = seed_ci(primary_by_seed(rank_gain), draws)
    macro = seed_ci(rank_gain.mean(axis=0), draws)
    lookup = {name: index for index, name in enumerate(TABLE_ORDER)}
    family_stats = {
        family: {
            "rank": seed_ci(rank_gain[[lookup[name] for name in names]].mean(axis=0), draws),
            "first_place": seed_ci(
                first_gain[[lookup[name] for name in names]].mean(axis=0), draws
            ),
        }
        for family, names in FAMILIES.items()
    }
    table_stats = {
        name: {
            "rank": seed_ci(rank_gain[index], draws),
            "first_place": seed_ci(first_gain[index], draws),
            "D0_absolute": {
                "mean_rank": float(ranks[0, index].mean()),
                "first_group_rate": float(first[0, index].mean()),
                "exclusive_first_rate": float(exclusive[0, index].mean()),
                "shared_first_rate": float(joint[0, index].mean()),
                "mean_score_margin": float(margins[0, index].mean()),
                "seeds": 192,
                "games": 768,
            },
            "r0A_absolute": {
                "mean_rank": float(ranks[1, index].mean()),
                "first_group_rate": float(first[1, index].mean()),
                "exclusive_first_rate": float(exclusive[1, index].mean()),
                "shared_first_rate": float(joint[1, index].mean()),
                "mean_score_margin": float(margins[1, index].mean()),
                "seeds": 192,
                "games": 768,
            },
        }
        for index, name in enumerate(TABLE_ORDER)
    }
    density = {
        name: seed_ci(rank_gain[lookup[name]] - rank_gain[lookup[ANCHOR]], draws)
        for name in ("D01", "D02", "D03")
    }
    start_seats = {
        str(seat): seed_ci(
            primary_by_seed(relative_ranks[0, :, :, seat] - relative_ranks[1, :, :, seat]), draws
        )
        for seat in range(4)
    }
    return {
        "rank_tensor_shape": list(ranks.shape),
        "primary_equal_family_rank": primary,
        "primary_equal_family_first_place": seed_ci(primary_by_seed(first_gain), draws),
        "macro_all_16_rank": macro,
        "families": family_stats,
        "tables": table_stats,
        "density_interactions_vs_D00": density,
        "relative_start_seats": start_seats,
        "bootstrap_repetitions": BOOTSTRAP_REPETITIONS,
        "bootstrap_seed": BOOTSTRAP_SEED,
        "role_counts": {":".join(key): count for key, count in role_counts.items()},
        "public_opportunities": {
            ":".join(key): {
                "decision_count": count,
                "original_seed_count": len(opportunity_seeds.get(key, set())),
                "mechanism_inference_allowed": len(opportunity_seeds.get(key, set())) >= 50,
            }
            for key, count in opportunities.items()
        },
        "learning_evidence_status": robustness_label(
            execution_status="COMPLETE",
            primary=primary,
            families=family_stats,
            tables=table_stats,
            macro=macro,
        ),
    }


def validation_commands(cache_prefix: str) -> list[list[str]]:
    return [
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "--basetemp",
            f"runs/{cache_prefix}_pytest_tmp",
            "-o",
            f"cache_dir=runs/{cache_prefix}_pytest_cache",
        ],
        [sys.executable, "-m", "ruff", "check", "src", "tests", "scripts", "validation"],
        [
            sys.executable,
            "-m",
            "ruff",
            "format",
            "--check",
            "scripts/evaluate_stage_f23.py",
            "tests/training/test_stage_f23_evaluation.py",
        ],
        [
            sys.executable,
            "-m",
            "mypy",
            "src",
            "--cache-dir",
            f"runs/{cache_prefix}_mypy_cache",
        ],
        [
            sys.executable,
            "-m",
            "mypy",
            "scripts/evaluate_stage_f23.py",
            "--follow-imports=silent",
            "--cache-dir",
            f"runs/{cache_prefix}_mypy_cache",
        ],
        [sys.executable, "-m", "compileall", "-q", "src", "scripts", "tests", "validation"],
        [sys.executable, "scripts/play_random_games.py", "--games", "10", "--seed", "0"],
        [sys.executable, "scripts/validate_cross_process_replay.py", "--games", "2", "--seed", "0"],
    ]


def run_validation(root: Path, stage: str, *, engineering: bool = False) -> dict[str, Any]:
    if stage not in ("G1", "G5"):
        raise ValueError("unknown F23 validation stage")
    saved = root / f"validation_{stage.lower()}.json"
    commands = validation_commands("f23_1" if engineering else f"f23_v2_{stage.lower()}")
    current_source = source_identity()
    if saved.exists():
        value = read_json(saved)
        if value.get("status") != "PASS" or value.get("source") != current_source:
            raise ProtocolViolation(f"saved F23 {stage} validation identity failed")
        if [row.get("command") for row in value.get("results", [])] != commands or any(
            row.get("exit_code") != 0 for row in value["results"]
        ):
            raise ProtocolViolation("validation command evidence incomplete")
        return value
    results = []
    for command in commands:
        pause_boundary(root)
        remaining = 3600.0 if engineering else float(manifest(root)["deadline_at"]) - time.time()
        if remaining <= 0:
            raise TimeoutError("F23 validation reached total deadline")
        started = time.perf_counter()
        try:
            proc = subprocess.run(
                command,
                cwd=ROOT,
                text=True,
                capture_output=True,
                check=False,
                timeout=remaining,
            )
        except subprocess.TimeoutExpired as error:
            raise TimeoutError(f"F23 {stage} timed out: {command}") from error
        row: dict[str, Any] = {
            "command": command,
            "exit_code": proc.returncode,
            "seconds": time.perf_counter() - started,
            "output_tail": (proc.stdout + proc.stderr)[-3000:],
        }
        results.append(row)
        atomic_json(root / f"validation_{stage.lower()}_progress.json", {"results": results})
        if proc.returncode != 0:
            raise ProtocolViolation(
                f"F23 {stage} command failed: {command}; {row['output_tail'][-500:]}"
            )
        pause_boundary(root)
    value = {
        "status": "PASS",
        "stage": stage,
        "source": current_source,
        "results": results,
        "completed_at": now_utc(),
    }
    write_once(saved, value)
    return value


def summarize(root: Path = RUN_ROOT) -> dict[str, Any]:
    execution_guard(root, require_plan=True)
    audit_inputs(root)
    run_validation(root, "G5")
    if read_json(root / "validation_g5.json").get("status") != "PASS":
        raise ProtocolViolation("F23 G5 is not PASS")
    verify_source(root)
    validate_inventory(root, "CALIBRATION")
    rows = validate_inventory(root, "CONFIRM")
    value = {
        "execution_status": "COMPLETE",
        "training_started": False,
        "new_training_samples": 0,
        "referenced_training_samples_per_model": TARGET_ADDED_SAMPLES,
        "selected_candidate": CANDIDATE,
        "calibration_shards": EXPECTED_SHARDS["CALIBRATION"],
        "confirmation_shards": EXPECTED_SHARDS["CONFIRM"],
        "confirmation_games": len(rows),
        "promotion_status": "NOT_AUTHORIZED",
        **compute_statistics(rows),
    }
    write_once(root / "summary.json", value)
    checkpoint(root, "G5", status="PASS", evidence="summary.json", next_command="archive report")
    return value


def status(root: Path = RUN_ROOT) -> dict[str, Any]:
    if not (root / "manifest.json").exists():
        return {"status": "NOT_STARTED", "protocol": PROTOCOL}
    state = manifest(root)
    final_path = root / "final.json"
    progress = read_json(root / "progress.json") if (root / "progress.json").exists() else {}
    return {
        "status": read_json(final_path)["status"] if final_path.exists() else "RUNNING",
        "phase": read_json(final_path).get("phase")
        if final_path.exists()
        else progress.get("split"),
        "progress": progress,
        "deadline_at": state["deadline_at"],
        "seconds_remaining": max(0, float(state["deadline_at"]) - time.time()),
    }


def _missing(root: Path) -> dict[str, Any]:
    result: dict[str, Any] = {}
    if not (root / "task_manifest.json").exists():
        return {"task_manifest": "NOT_FROZEN"}
    plan = verify_tasks(root)
    for split in EXPECTED_SHARDS:
        missing = []
        for spec in plan["tasks"][split]:
            if validated_shard(root, spec) is None:
                missing.append(spec["task_id"])
        result[split] = {"count": len(missing), "task_ids": missing}
    return result


class PauseRequested(Exception):
    """Controller reached a safe phase boundary after a user pause request."""


def open_or_create_manifest(root: Path) -> dict[str, Any]:
    load_and_verify_preparation_ready()
    path = root / "manifest.json"
    if not path.exists():
        started = time.time()
        write_once(
            path,
            {
                "protocol": PROTOCOL,
                "run_kind": "EXPERIMENT",
                "preparation_sha256": file_sha256(ENGINEERING_ROOT / "PREPARATION_READY.json"),
                "started_at": started,
                "deadline_at": started + TOTAL_SECONDS,
                "eval_finish_at": started + TOTAL_SECONDS - FINALIZATION_SECONDS,
                "workers": 4,
                "torch_threads": 1,
                "candidate": CANDIDATE,
                "training_started": False,
            },
        )
    return manifest(root)


def pause_boundary(root: Path) -> None:
    if pause_requested(root):
        raise PauseRequested("F23 pause requested at phase boundary")


def all_modes(root: Path = RUN_ROOT, workers: int = 4) -> dict[str, Any]:
    if not 1 <= workers <= 4:
        raise ValueError("invalid F23 worker count")
    load_and_verify_preparation_ready()
    with old_train.exclusive_controller_lock(root):
        state = open_or_create_manifest(root)
        previous = read_json(root / "final.json") if (root / "final.json").exists() else None
        if previous and previous.get("status") in {
            "COMPLETE",
            "BUDGET_INSUFFICIENT",
            "INCOMPLETE",
            "INVALID",
            "NEEDS_HANDOFF",
        }:
            if previous["status"] == "COMPLETE":
                verify_source(root)
                validate_inventory(root, "CONFIRM")
            return previous
        if time.time() >= float(state["deadline_at"]):
            result: dict[str, Any] = {
                "status": "INCOMPLETE",
                "phase": "DEADLINE",
                "learning_evidence_status": "NOT_ASSESSED",
            }
            atomic_json(root / "final.json", result)
            return result
        controller_start = time.time()
        phase = "PREFLIGHT"
        try:
            execution_guard(root)
            audit_inputs(root)
            phase = "G1_VALIDATION"
            pause_boundary(root)
            load_and_verify_preparation_ready()
            phase = "SOURCE_FREEZE"
            pause_boundary(root)
            freeze_source(root)
            allocate_fresh_seeds(root)
            freeze_tasks(root)
            phase = "REPLAY"
            pause_boundary(root)
            replay(root)
            phase = "CALIBRATION"
            pause_boundary(root)
            calibration = run_split(root, "CALIBRATION", workers)
            if calibration["status"] == "PAUSED":
                result = {"status": "PAUSED", "resume_allowed": True}
            else:
                phase = "BUDGET"
                pause_boundary(root)
                budget = freeze_budget(root)
                if budget["status"] != "PASS":
                    result = {"status": "BUDGET_INSUFFICIENT"}
                else:
                    phase = "CONFIRM"
                    pause_boundary(root)
                    confirmation = run_split(root, "CONFIRM", workers)
                    if confirmation["status"] == "PAUSED":
                        result = {"status": "PAUSED", "resume_allowed": True}
                    else:
                        phase = "G5_VALIDATION"
                        pause_boundary(root)
                        run_validation(root, "G5")
                        phase = "SUMMARIZE"
                        pause_boundary(root)
                        summary = summarize(root)
                        result = {
                            "status": "COMPLETE",
                            "learning_evidence_status": summary["learning_evidence_status"],
                        }
        except PauseRequested:
            request = read_json(root / "pause_request.json")
            atomic_json(
                root / "pause_ack.json",
                {
                    "request_id": request["request_id"],
                    "status": "PAUSED",
                    "completed_at": time.time(),
                },
            )
            result = {"status": "PAUSED", "resume_allowed": True}
        except NeedsHandoff as error:
            result = {
                "status": "NEEDS_HANDOFF",
                "error_type": type(error).__name__,
                "error": str(error),
                "traceback": traceback.format_exc()[-8000:],
            }
        except TimeoutError as error:
            result = {
                "status": "INCOMPLETE",
                "error_type": type(error).__name__,
                "error": str(error),
                "traceback": traceback.format_exc()[-8000:],
            }
        except BaseException as error:
            result = {
                "status": "INVALID",
                "error_type": type(error).__name__,
                "error": str(error),
                "traceback": traceback.format_exc()[-8000:],
            }
        result.update(
            {
                "phase": phase,
                "learning_evidence_status": result.get("learning_evidence_status", "NOT_ASSESSED"),
                "promotion_status": "NOT_AUTHORIZED",
                "training_started": False,
                "controller_started_at": controller_start,
                "controller_ended_at": time.time(),
                "total_wall_seconds": time.time() - float(state["started_at"]),
            }
        )
        atomic_json(root / "final.json", result)
        try:
            atomic_json(root / "missing.json", _missing(root))
        except (ProtocolViolation, ValueError, KeyError) as error:
            atomic_json(root / "missing_error.json", {"error": str(error)})
        return result


def preflight(root: Path = ENGINEERING_ROOT) -> dict[str, Any]:
    """Engineering only: audit, real reentry/instrument regression, checks, then stop."""
    with old_train.exclusive_controller_lock(root):
        open_engineering_context(root)
        history = verify_engineering_history(root)
        formal_before = (
            file_sha256(RUN_ROOT / "manifest.json")
            if (RUN_ROOT / "manifest.json").exists()
            else None
        )
        try:
            audit_started = time.time()
            audit_inputs(root)
            identity_path = root / "input_manifest.json"
            before = (file_sha256(identity_path), identity_path.stat().st_mtime_ns)
            audit_inputs(root)
            code = (
                "from pathlib import Path; from scripts.evaluate_stage_f23 import audit_inputs; "
                "import sys; audit_inputs(Path(sys.argv[1]))"
            )
            subprocess.run(
                [sys.executable, "-c", code, str(root)], cwd=ROOT, check=True, timeout=300
            )
            if before != (file_sha256(identity_path), identity_path.stat().st_mtime_ns):
                raise ProtocolViolation("repeated input audit rewrote immutable artifact")
            reentry = {
                "status": "PASS",
                "source": source_identity(),
                "input_sha256": before[0],
                "mtime_ns": before[1],
                "same_process_audits": 2,
                "cross_process_audits": 1,
            }
            write_once(root / "reentry_evidence.json", reentry)
            audit_ended = time.time()
            instrument_path = root / "instrument_evidence.json"
            instrument_started = time.time()
            if not instrument_path.exists():
                evidence = run_instrument_validation(root / "instrument")
                write_once(instrument_path, evidence)
            else:
                evidence = read_json(instrument_path)
                if evidence.get("status") != "PASS" or evidence.get("source") != source_identity():
                    raise ProtocolViolation("instrument evidence identity changed")
                plan = verify_tasks(root / "instrument")
                for spec in plan["tasks"]["INSTRUMENT"]:
                    receipt = validated_shard(root / "instrument", spec)
                    case = next(
                        item for item in evidence["cases"] if item["task_id"] == spec["task_id"]
                    )
                    if (
                        receipt != case["committed"]
                        or file_sha256(Path(case["reference_path"])) != case["reference_sha256"]
                    ):
                        raise ProtocolViolation("instrument committed/reference evidence changed")
            instrument_ended = time.time()
            validation_started = time.time()
            run_validation(root, "G1", engineering=True)
            verify_engineering_history(root)
            audit_inputs(root)
            formal_after = (
                file_sha256(RUN_ROOT / "manifest.json")
                if (RUN_ROOT / "manifest.json").exists()
                else None
            )
            if formal_before != formal_after:
                raise ProtocolViolation("engineering modified formal manifest")
            value = {"status": "PASS", "missing": [], "identity": preparation_identity(root)}
            write_once(root / "PREPARATION_READY.json", value)
            load_and_verify_preparation_ready(root)
            handoff = {
                "engineering_status": "PASS",
                "protocol": PROTOCOL,
                "training_started": False,
                "formal_calibration_started": False,
                "formal_confirmation_started": False,
                "experiment_manifest_created": False,
                "learning_evidence_status": "NOT_ASSESSED",
                "promotion_status": "NOT_AUTHORIZED",
                "remaining_blockers": [],
                "preparation_manifest_hash": file_sha256(root / "PREPARATION_READY.json"),
                "next_command": "python scripts/evaluate_stage_f23.py --mode all --workers 4",
                "next_command_executed": False,
            }
            atomic_json(root / "handoff.json", handoff)
            atomic_json(root / "validation.json", {"status": "PASS", "preparation": value})
            atomic_json(
                root / "timing_ledger.json",
                {
                    "engineering_started_at": history["started_at"],
                    "verified_at": time.time(),
                    "audit": [audit_started, audit_ended],
                    "instrument": [instrument_started, instrument_ended],
                    "validation": [validation_started, time.time()],
                    "worker_task_seconds": evidence["worker_task_seconds"],
                },
            )
            checkpoint(
                root,
                "ENGINEERING",
                status="PASS",
                evidence="handoff.json",
                next_command="STOP; user switches model",
            )
            return handoff
        except BaseException as error:
            atomic_json(
                root / "engineering_failure.json",
                {
                    "status": "FAIL",
                    "error": repr(error),
                    "at": time.time(),
                    "traceback": traceback.format_exc()[-8000:],
                },
            )
            raise


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--mode",
        choices=(
            "preflight",
            "replay",
            "calibrate",
            "evaluate",
            "pause",
            "status",
            "summarize",
            "all",
        ),
        default="all",
    )
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    root = RUN_ROOT
    if args.mode == "status":
        value = status(root)
    elif args.mode == "pause":
        value = request_pause(root)
    elif args.mode == "preflight":
        value = preflight()
    elif args.mode == "all":
        value = all_modes(root, args.workers)
    else:
        with old_train.exclusive_controller_lock(root):
            execution_guard(root, require_plan=True)
            if args.mode == "replay":
                value = replay(root)
            elif args.mode == "calibrate":
                value = run_split(root, "CALIBRATION", args.workers)
            elif args.mode == "evaluate":
                value = run_split(root, "CONFIRM", args.workers)
            else:
                value = summarize(root)
    print(json.dumps(normalize_json(value), ensure_ascii=False, allow_nan=False))
    return (
        0
        if value.get("status", value.get("engineering_status"))
        in ("PASS", "COMPLETE", "RUNNING", "PAUSED")
        else 1
    )


if __name__ == "__main__":
    raise SystemExit(main())
