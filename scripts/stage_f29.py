"""Read-only F28 trajectory diagnostics with immutable four-seat commits."""

from __future__ import annotations

import dataclasses
import hashlib
import io
import json
import os
import sys
import time
import uuid
from collections import Counter
from collections.abc import Mapping
from pathlib import Path
from typing import Any, cast

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
for entry in (ROOT / "src", ROOT):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from puerto_rico.core.enums import DecisionKind  # noqa: E402
from puerto_rico.rl.action_codec import ActionCodec  # noqa: E402
from puerto_rico.rl.ppo import (  # noqa: E402
    configure_torch_threads,
    encode_policy_observation,
    require_torch,
    select_masked_action,
)
from scripts import evaluate_stage_f28 as prior_eval  # noqa: E402
from scripts import train_stage_f28 as prior  # noqa: E402
from scripts.evaluate_stage_f21 import play_f21_game  # noqa: E402
from scripts.stage_f20 import balanced_assignments  # noqa: E402
from scripts.stage_f20 import file_sha256 as file_sha256  # noqa: E402
from scripts.stage_f21 import ProtocolViolation as ProtocolViolation  # noqa: E402
from scripts.stage_f21 import check_deadline  # noqa: E402
from scripts.stage_f21 import read_json as read_json  # noqa: E402
from scripts.stage_f28 import PROTOCOL as ORIGIN_PROTOCOL  # noqa: E402
from scripts.stage_f28 import legal_log_probs  # noqa: E402

PROTOCOL = "stage_f29_frozen_retention_diagnostics_v1"
RUN_ROOT = ROOT / "runs/strategy_diagnostics/stage_f29_frozen_retention_diagnostics"
MODEL_ORDER = ("PARENT", "s0C", "s0K", "s1C", "s1K", "s2C", "s2K")
TABLE_ORDER = ("M2_SSS", "X01", "M1_RRR", "D03")
EXPECTED_SHARDS = 56
BATCH_SIZE = 512
SOURCE_FILES = (
    "scripts/stage_f29.py",
    "scripts/diagnose_stage_f29.py",
    "tests/training/test_stage_f29.py",
    "docs/stage-f29-frozen-retention-diagnostics.md",
    "prompts/68_STAGE_F29_FROZEN_RETENTION_DIAGNOSTICS_PROMPT.md",
)
RESULT_KEYS = (
    "players",
    "terminal_digest",
    "action_digest",
    "rng_state_digest",
    "decisions",
    "rounds",
    "public_opportunities",
    "role_counts",
)


def json_bytes(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False).encode("utf-8")


def digest_json(value: Any) -> str:
    return hashlib.sha256(json_bytes(value)).hexdigest().upper()


def publish_bytes(path: Path, data: bytes, *, immutable: bool = True) -> None:
    """Publish a read-back verified file using its own temporary inode."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and immutable:
        if path.read_bytes() != data:
            raise ProtocolViolation(f"immutable content differs: {path}")
        return
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    with temporary.open("xb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    if temporary.read_bytes() != data:
        raise ProtocolViolation("temporary file read-back differs")
    if immutable:
        try:
            os.link(temporary, path)
        except FileExistsError:
            if path.read_bytes() != data:
                raise ProtocolViolation("concurrent immutable publication differs") from None
        finally:
            temporary.unlink()
    else:
        os.replace(temporary, path)


def publish(path: Path, value: Any, *, immutable: bool = True) -> None:
    publish_bytes(path, json_bytes(value), immutable=immutable)


def source_identity() -> dict[str, Any]:
    return {
        "protocol": PROTOCOL,
        "files": {name: file_sha256(ROOT / name) for name in SOURCE_FILES},
        "prior_source_sha256": prior.verify_source(prior.RUN_ROOT),
        "runtime": {
            "python": sys.version,
            "numpy": np.__version__,
            "torch": str(require_torch().__version__),
        },
    }


def audit_inputs() -> dict[str, Any]:
    """Authenticate the complete source experiment without writing to it."""
    root = prior.RUN_ROOT
    for name in ("final.json", "execution_status.json"):
        if read_json(root / name).get("status") != "COMPLETE":
            raise ProtocolViolation("F28 source is not COMPLETE")
    delivery = read_json(root / "windows/0002/delivery_receipt.json")
    if not (
        delivery["g1_complete"]
        and delivery["g5_complete"]
        and delivery["safe_to_sleep"]
        and delivery["lock_released"]
    ):
        raise ProtocolViolation("F28 delivery admission differs")
    if (root / "controller.lock").exists():
        raise ProtocolViolation("F28 controller lock exists")
    closure = read_json(root / "windows/0002/closure.json")
    if not closure.get("safe_to_sleep"):
        raise ProtocolViolation("F28 closure unsafe")
    source = prior.verify_source(root)
    paths = prior_eval.model_paths(root, "EVALUATION")
    if tuple(paths) != MODEL_ORDER:
        raise ProtocolViolation("F28 model order differs")
    endpoints = read_json(root / "endpoint_models.json")
    for name in MODEL_ORDER[1:]:
        if endpoints[name]["added_samples"] != 131_072 or endpoints[name]["updates"] != 64:
            raise ProtocolViolation("F28 endpoint quantity differs")
    files = {
        str(root / name): file_sha256(root / name)
        for name in (
            "manifest.json",
            "final.json",
            "summary.json",
            "training_summary.json",
            "validation_g5.json",
            "input_manifest.json",
            "seed_manifest.json",
            "endpoint_models.json",
            "evaluation_task_manifest.json",
            "windows/0002/delivery_receipt.json",
            "windows/0002/closure.json",
        )
    }
    files[str(ROOT / "reports/71_STAGE_F28_PARENT_POLICY_ANCHOR_WINDOW2_REPORT.md")] = delivery[
        "report_sha256_actual_bytes"
    ]
    if file_sha256(Path(delivery["report_path"])) != delivery["report_sha256_actual_bytes"]:
        raise ProtocolViolation("F28 report hash differs")
    return {
        "protocol": PROTOCOL,
        "source_protocol": ORIGIN_PROTOCOL,
        "source_hash": source,
        "files": files,
        "models": {
            name: {
                "path": str(path),
                "sha256": sha,
                "config": str(prior_eval.config_path_for_model(name)),
                "config_sha256": file_sha256(prior_eval.config_path_for_model(name)),
            }
            for name, (path, sha) in paths.items()
        },
        "training_consumed": False,
    }


def verify_inputs(root: Path) -> None:
    value = read_json(root / "input_manifest.json")
    for path, expected in value["files"].items():
        if file_sha256(Path(path)) != expected:
            raise ProtocolViolation(f"frozen input differs: {path}")
    for item in value["models"].values():
        for path_key, sha_key in (("path", "sha256"), ("config", "config_sha256")):
            if file_sha256(Path(item[path_key])) != item[sha_key]:
                raise ProtocolViolation("model/config hash differs before loading")
    if prior.verify_source(prior.RUN_ROOT) != value["source_hash"]:
        raise ProtocolViolation("historical execution source changed")


def tasks(root: Path) -> list[dict[str, Any]]:
    old = read_json(prior.RUN_ROOT / "evaluation_task_manifest.json")["tasks"]
    by_key = {(s["seed_index"], s["table_id"], s["model_id"]): s for s in old}
    result = []
    seeds = read_json(prior.RUN_ROOT / "seed_manifest.json")["namespaces"]["EVALUATION"]
    if seeds["base"] != 380000012 or seeds["stride"] != 1 or seeds["count"] != 24:
        raise ProtocolViolation("source seed namespace differs")
    for index in (0, 1):
        for table in TABLE_ORDER:
            for model in MODEL_ORDER:
                original = by_key[index, table, model]
                result.append(
                    {
                        "protocol": PROTOCOL,
                        "task_id": f"diagnose/{index:03d}/{table}/{model}",
                        "seed_index": index,
                        "seed": seeds["base"] + index,
                        "table_id": table,
                        "model_id": model,
                        "origin_spec": original,
                        "manifest_sha256": file_sha256(root / "manifest.json"),
                        "input_sha256": file_sha256(root / "input_manifest.json"),
                    }
                )
    if len(result) != EXPECTED_SHARDS or len({s["task_id"] for s in result}) != 56:
        raise ProtocolViolation("diagnostic task inventory differs")
    return result


def validate_spec(root: Path, spec: Mapping[str, Any]) -> None:
    saved = read_json(root / "task_manifest.json")
    expected = next((s for s in saved["tasks"] if s["task_id"] == spec.get("task_id")), None)
    if expected != dict(spec) or spec.get("protocol") != PROTOCOL:
        raise ProtocolViolation("diagnostic task identity differs")


def load_policies(root: Path) -> dict[str, dict[str, Any]]:
    verify_inputs(root)
    configure_torch_threads(1)
    policies = prior_eval.load_policies(prior.RUN_ROOT, "EVALUATION")
    for model in MODEL_ORDER:
        policies[model]["E"].model.eval()
        policies[model]["E"].model.requires_grad_(False)
    return policies


def model_fingerprints(policies: dict[str, dict[str, Any]]) -> dict[str, str]:
    result = {}
    for name in MODEL_ORDER:
        model = policies[name]["E"].model
        if model.training or any(p.requires_grad or p.grad is not None for p in model.parameters()):
            raise ProtocolViolation("diagnostic model is not frozen")
        digest = hashlib.sha256()
        for key, tensor in model.state_dict().items():
            digest.update(key.encode())
            digest.update(tensor.detach().cpu().contiguous().numpy().tobytes())
        result[name] = digest.hexdigest().upper()
    return result


class RecordingPolicy:
    """Copy the legal policy input and delegate exactly once per decision."""

    def __init__(self, delegate: Any, sink: list[dict[str, Any]]) -> None:
        self.delegate, self.sink = delegate, sink

    def act(self, observation: Any, decision: Any, legal_action_mask: Any) -> int:
        encoded = encode_policy_observation(observation).copy()
        mask = np.asarray(legal_action_mask, dtype=np.bool_).copy()
        if mask.ndim != 1 or len(mask) != ActionCodec.action_space_size or not mask.any():
            raise ProtocolViolation("recorded legal mask differs")
        action = self.delegate.act(observation, decision, legal_action_mask)
        if (
            not isinstance(action, (int, np.integer))
            or not 0 <= action < len(mask)
            or not mask[action]
        ):
            raise ProtocolViolation("illegal recorded action")
        self.sink.append(
            {
                "focal_seq": len(self.sink),
                "decision_kind": decision.kind.value,
                "observation": encoded,
                "legal_mask": mask,
                "action_id": int(action),
                "public": {
                    key: np.asarray(value).copy()
                    for key, value in observation.items()
                    if key != "action_mask"
                },
            }
        )
        return int(action)


def compare_same_states(parent_logits: Any, candidate_logits: Any, mask: Any) -> dict[str, Any]:
    t = require_torch()
    if parent_logits.device != candidate_logits.device or mask.device != parent_logits.device:
        raise ProtocolViolation("diagnostic tensor device differs")
    parent_logp = legal_log_probs(parent_logits, mask)
    logp = legal_log_probs(candidate_logits, mask)
    parent_p = t.where(mask, parent_logp.exp(), t.zeros_like(parent_logp))
    candidate_p = t.where(mask, logp.exp(), t.zeros_like(logp))
    for probability in (parent_p, candidate_p):
        if not t.allclose(probability.sum(-1), t.ones_like(probability.sum(-1)), atol=1e-5):
            raise ProtocolViolation("diagnostic probability not normalized")
    raw_kl = (parent_p * (parent_logp - logp)).sum(-1)
    if not t.isfinite(raw_kl).all() or (raw_kl < -1e-5).any():
        raise ProtocolViolation("invalid diagnostic KL")
    parent_action, _, _ = select_masked_action(parent_logits, mask, deterministic=True)
    candidate_action, _, _ = select_masked_action(candidate_logits, mask, deterministic=True)
    top = t.topk(parent_p, k=2, dim=-1).values
    margin = top[:, 0] - top[:, 1]
    margin = t.where(mask.sum(-1) > 1, margin, t.full_like(margin, t.nan))
    return {
        "kl": raw_kl.clamp_min(0),
        "raw_kl": raw_kl,
        "tv": 0.5 * (parent_p - candidate_p).abs().sum(-1),
        "changed": candidate_action != parent_action,
        "parent_probability": candidate_p.gather(1, parent_action[:, None]).squeeze(1),
        "candidate_probability": candidate_p.gather(1, candidate_action[:, None]).squeeze(1),
        "parent_action": parent_action,
        "candidate_action": candidate_action,
        "parent_margin": margin,
    }


def capture_game(
    spec: Mapping[str, Any], policies: dict[str, Any], focal: int, deadline: float
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    assignments = balanced_assignments(
        prior_eval.TABLE_TEMPLATES[spec["table_id"]], spec["seed_index"]
    )
    sink: list[dict[str, Any]] = []
    wrapped = {**policies, "E": RecordingPolicy(policies["E"], sink)}
    result = play_f21_game(
        seed=spec["seed"],
        focal=focal,
        labels=assignments[focal],
        policies=wrapped,
        deadline_at=deadline,
        trace_enabled=True,
    )
    receipt = prior_eval.validated_shard(prior.RUN_ROOT, spec["origin_spec"])
    if receipt is None:
        raise ProtocolViolation("source committed shard absent")
    origin = read_json(prior_eval.shard_dir(prior.RUN_ROOT, spec["origin_spec"]) / "shard.json")
    previous = next(row for row in origin["rows"] if row["focal"] == focal)
    for key in RESULT_KEYS:
        if result[key] != previous[key]:
            raise ProtocolViolation(f"first replay difference: seat={focal} field={key}")
    return result, sink


def score_rows(
    rows: list[dict[str, Any]], policies: dict[str, dict[str, Any]], deadline: float
) -> dict[str, np.ndarray[Any, Any]]:
    t = require_torch()
    collected: dict[str, list[Any]] = {}
    for start in range(0, len(rows), BATCH_SIZE):
        check_deadline(deadline)
        part = rows[start : start + BATCH_SIZE]
        obs = t.as_tensor(np.stack([row["observation"] for row in part]), dtype=t.float32)
        mask = t.as_tensor(np.stack([row["legal_mask"] for row in part]), dtype=t.bool)
        with t.inference_mode():
            parent_logits, _ = policies["PARENT"]["E"].model(obs)
            for model in MODEL_ORDER:
                logits, _ = policies[model]["E"].model(obs)
                scores = compare_same_states(parent_logits, logits, mask)
                for key, values in scores.items():
                    collected.setdefault(f"{model}__{key}", []).append(values.cpu().numpy())
        check_deadline(deadline)
    return {key: np.concatenate(parts) for key, parts in collected.items()}


def shard_directory(root: Path, spec: Mapping[str, Any]) -> Path:
    if spec.get("model_id") not in MODEL_ORDER or spec.get("table_id") not in TABLE_ORDER:
        raise ProtocolViolation("invalid diagnostic output path identity")
    if type(spec.get("seed_index")) is not int or spec["seed_index"] not in (0, 1):
        raise ProtocolViolation("invalid diagnostic seed index")
    return (
        root
        / "shards"
        / str(spec["model_id"])
        / str(spec["table_id"])
        / f"seed_{spec['seed_index']:04d}"
    )


def validated_commit(root: Path, spec: Mapping[str, Any]) -> dict[str, Any] | None:
    validate_spec(root, spec)
    directory = shard_directory(root, spec)
    pointer = directory / "commit.json"
    if not pointer.exists():
        return None
    commit = read_json(pointer)
    if commit.get("task_id") != spec["task_id"] or commit.get(
        "task_manifest_sha256"
    ) != file_sha256(root / "task_manifest.json"):
        raise ProtocolViolation("diagnostic commit identity differs")
    for name in ("rows.npz", "shard.json"):
        if (
            not (directory / name).is_file()
            or file_sha256(directory / name) != commit["files"][name]
        ):
            raise ProtocolViolation("damaged diagnostic commit")
    payload = read_json(directory / "shard.json")
    if payload["spec"] != dict(spec) or payload["focals"] != [0, 1, 2, 3]:
        raise ProtocolViolation("committed diagnostic seats/spec differ")
    return commit


def execute_shard(
    root: Path, spec: Mapping[str, Any], policies: dict[str, dict[str, Any]], deadline: float
) -> dict[str, Any]:
    previous = validated_commit(root, spec)
    if previous is not None:
        return previous
    began = time.time()
    fingerprints = model_fingerprints(policies)
    directory = shard_directory(root, spec)
    if directory.exists():
        quarantine = root / "orphans" / f"{spec['model_id']}_{spec['table_id']}_{uuid.uuid4().hex}"
        if not directory.resolve().is_relative_to(root.resolve()):
            raise ProtocolViolation("unsafe orphan path")
        quarantine.parent.mkdir(parents=True, exist_ok=True)
        os.rename(directory, quarantine)
    records, games = [], []
    for focal in range(4):
        check_deadline(deadline)
        result, rows = capture_game(spec, policies[spec["model_id"]], focal, deadline)
        for row in rows:
            row["focal"] = focal
        records.extend(rows)
        games.append(result)
    scores = score_rows(records, policies, deadline)
    if model_fingerprints(policies) != fingerprints:
        raise ProtocolViolation("diagnostic model parameters changed")
    recorded_actions = np.array([row["action_id"] for row in records])
    if not np.array_equal(scores[f"{spec['model_id']}__candidate_action"], recorded_actions):
        raise ProtocolViolation("batched diagnostic source action differs from acting policy")
    arrays = {
        "observation": np.stack([r["observation"] for r in records]),
        "packed_mask": np.packbits(np.stack([r["legal_mask"] for r in records]), axis=1),
        "legal_count": np.array([r["legal_mask"].sum() for r in records]),
        "kind": np.array([r["decision_kind"] for r in records]),
        "focal": np.array([r["focal"] for r in records]),
        "focal_seq": np.array([r["focal_seq"] for r in records]),
        "action_id": np.array([r["action_id"] for r in records]),
        **scores,
    }
    for key in records[0]["public"]:
        arrays[f"public__{key}"] = np.stack([r["public"][key] for r in records])
    blob = io.BytesIO()
    np.savez_compressed(blob, **cast(dict[str, Any], arrays))
    data = blob.getvalue()
    with np.load(io.BytesIO(data), allow_pickle=False) as recovered:
        if set(recovered.files) != set(arrays):
            raise ProtocolViolation("diagnostic archive keys differ")
        for key in arrays:
            left, right = recovered[key], arrays[key]
            equal = (
                np.array_equal(left, right, equal_nan=True)
                if left.dtype.kind == "f"
                else np.array_equal(left, right)
            )
            if not equal:
                raise ProtocolViolation("diagnostic archive read-back differs")
    check_deadline(deadline)
    publish_bytes(directory / "rows.npz", data)
    publish(
        directory / "shard.json",
        {
            "protocol": PROTOCOL,
            "spec": dict(spec),
            "focals": [0, 1, 2, 3],
            "games": games,
            "samples": len(records),
            "training_consumed": False,
            "model_state_unchanged": True,
            "model_state_sha256": fingerprints,
            "started_at": began,
            "ended_at": time.time(),
        },
    )
    commit = {
        "task_id": spec["task_id"],
        "sha256": file_sha256(directory / "rows.npz"),
        "task_manifest_sha256": file_sha256(root / "task_manifest.json"),
        "files": {name: file_sha256(directory / name) for name in ("rows.npz", "shard.json")},
        "samples": len(records),
        "seconds": time.time() - began,
    }
    check_deadline(deadline)
    publish(directory / "commit.json", commit)
    if validated_commit(root, spec) != commit:
        raise ProtocolViolation("published diagnostic commit differs")
    return commit


def worker(channel: Any, root_text: str) -> None:
    import traceback

    try:
        root = Path(root_text)
        if read_json(root / "source_manifest.json") != source_identity():
            raise ProtocolViolation("frozen source differs before worker load")
        began = time.time()
        policies = load_policies(root)
        channel.send({"status": "READY", "load_seconds": time.time() - began})
        while True:
            request = channel.recv()
            if request == "STOP":
                break
            spec, deadline = request["spec"], request["deadline"]
            receipt = execute_shard(root, spec, policies, deadline)
            channel.send({"status": "COMMITTED", "ack": receipt})
    except Exception as error:
        channel.send(
            {
                "status": "ERROR",
                "error_type": type(error).__name__,
                "error": str(error),
                "traceback": traceback.format_exc(),
            }
        )
    finally:
        channel.close()


def action_label(action_id: int) -> str:
    """Describe stable codec domains without reconstructing a hidden game state."""
    if action_id >= ActionCodec.mayor_set_base:
        if action_id == ActionCodec.mayor_confirm_id:
            return "ConfirmMayorAllocation"
        if action_id < ActionCodec.mayor_confirm_id:
            target, amount = divmod(
                action_id - ActionCodec.mayor_set_base, ActionCodec.mayor_value_range
            )
            return f"SetMayorAllocation(target={target},amount={amount})"
        if action_id == ActionCodec.storage_confirm_id:
            return "ConfirmStoragePlan"
        if action_id >= ActionCodec.storage_set_base:
            good, amount = divmod(
                action_id - ActionCodec.storage_set_base, ActionCodec.storage_value_range
            )
            return f"SetStorageAmount(good_index={good},amount={amount})"
    action = ActionCodec.decode(action_id)
    fields = dataclasses.asdict(action)
    return f"{type(action).__name__}({json.dumps(fields, sort_keys=True)})"


def summary_cell(arrays: Mapping[str, Any], model: str, selected: Any) -> dict[str, Any]:
    n = int(selected.sum())
    if n == 0:
        return {"samples": 0, "games": 0, "sample_weighted": None, "game_weighted": None}
    metrics = {
        key: np.asarray(arrays[f"{model}__{key}"])[selected]
        for key in ("kl", "tv", "changed", "parent_probability", "parent_margin")
    }
    focals = arrays["game_id"][selected]
    weighted: dict[str, Any] = {
        key: float(np.mean(value)) for key, value in metrics.items() if key != "parent_margin"
    }
    finite_margin = metrics["parent_margin"][np.isfinite(metrics["parent_margin"])]
    weighted["parent_margin"] = float(finite_margin.mean()) if len(finite_margin) else None
    weighted["kl_median"] = float(np.median(metrics["kl"]))
    weighted["kl_p90"] = float(np.quantile(metrics["kl"], 0.9))
    game_weighted = {
        key: float(np.mean([value[focals == game].mean() for game in np.unique(focals)]))
        for key, value in metrics.items()
        if key != "parent_margin"
    }
    return {
        "samples": n,
        "games": len(np.unique(focals)),
        "legal_count_mean": float(arrays["legal_count"][selected].mean()),
        "single_legal_samples": int((arrays["legal_count"][selected] == 1).sum()),
        "sample_weighted": weighted,
        "game_weighted": game_weighted,
        "action_counts": dict(
            Counter(action_label(int(a)) for a in arrays[f"{model}__candidate_action"][selected])
        ),
    }


def summarize(root: Path, deadline: float) -> dict[str, Any]:
    specs = read_json(root / "task_manifest.json")["tasks"]
    commits = [validated_commit(root, s) for s in specs]
    if any(value is None for value in commits):
        raise ProtocolViolation("complete diagnostic inventory required for interpretation")
    groups: dict[str, Any] = {}
    cases: dict[str, list[Any]] = {table: [] for table in TABLE_ORDER[:2]}
    game_number = 0
    for table in TABLE_ORDER:
        groups[table] = {}
        for origin in MODEL_ORDER:
            check_deadline(deadline)
            pieces: dict[str, list[Any]] = {}
            for spec in specs:
                if (spec["table_id"], spec["model_id"]) != (table, origin):
                    continue
                with np.load(shard_directory(root, spec) / "rows.npz", allow_pickle=False) as blob:
                    part = {key: blob[key] for key in blob.files}
                part["game_id"] = part["focal"] + game_number
                game_number += 4
                for key, values in part.items():
                    pieces.setdefault(key, []).append(values)
                if origin == "PARENT" and table in cases:
                    tv = np.mean([part[f"s{i}K__tv"] for i in range(3)], axis=0)
                    for focal in range(4):
                        indices = np.flatnonzero(part["focal"] == focal)
                        index = int(indices[np.argmax(tv[indices])])
                        row = {
                            "task_id": spec["task_id"],
                            "focal": focal,
                            "focal_seq": int(part["focal_seq"][index]),
                            "kind": str(part["kind"][index]),
                            "mean_K_tv": float(tv[index]),
                            "public_observation": {
                                k[8:]: values[index].tolist()
                                for k, values in part.items()
                                if k.startswith("public__")
                            },
                            "models": {
                                model: {
                                    "action": action_label(
                                        int(part[f"{model}__candidate_action"][index])
                                    ),
                                    "parent_action_probability": float(
                                        part[f"{model}__parent_probability"][index]
                                    ),
                                }
                                for model in MODEL_ORDER
                            },
                        }
                        cases[table].append(row)
            arrays = {key: np.concatenate(value) for key, value in pieces.items()}
            if not len(arrays["kind"]):
                raise ProtocolViolation("empty committed observation corpus")
            kinds = ("ALL", *(kind.value for kind in DecisionKind))
            result: dict[str, Any] = {}
            for kind in kinds:
                selected = (
                    np.ones(len(arrays["kind"]), dtype=np.bool_)
                    if kind == "ALL"
                    else arrays["kind"] == kind
                )
                result[kind] = {
                    model: summary_cell(arrays, model, selected) for model in MODEL_ORDER
                }
                for model in MODEL_ORDER:
                    cell = result[kind][model]
                    total = float(arrays[f"{model}__kl"].sum())
                    cell["sample_share"] = float(selected.mean())
                    cell["total_kl_contribution_share"] = (
                        float(arrays[f"{model}__kl"][selected].sum() / total) if total > 0 else None
                    )
                result[kind]["paired_reductions"] = [
                    {
                        "replicate": i,
                        **{
                            metric: (
                                float(
                                    (
                                        arrays[f"s{i}C__{metric}"].astype(float)
                                        - arrays[f"s{i}K__{metric}"].astype(float)
                                    )[selected].mean()
                                )
                                if selected.any()
                                else None
                            )
                            for metric in ("kl", "tv", "changed")
                        },
                    }
                    for i in range(3)
                ]
            groups[table][origin] = result
    for table in cases:
        cases[table] = sorted(
            cases[table],
            key=lambda row: (-row["mean_K_tv"], row["task_id"], row["focal"], row["focal_seq"]),
        )[:3]
    telemetry = {}
    for model in MODEL_ORDER[1:]:
        run = prior.RUN_ROOT / "formal" / model
        receipts = [read_json(path) for path in sorted((run / "receipts").glob("*.json"))]
        telemetry[model] = receipts
    return {
        "protocol": PROTOCOL,
        "status": "DIAGNOSTIC_COMPLETE",
        "shards": 56,
        "games": 224,
        "seed_count": 2,
        "groups": groups,
        "cases": cases,
        "training_telemetry": telemetry,
        "training_updates": 0,
        "training_consumed": False,
        "promotion_status": "NOT_AUTHORIZED",
        "interpretation": "DESCRIPTIVE_REUSED_SEEDS_NO_CAUSAL_OR_SIGNIFICANCE_CLAIM",
    }
