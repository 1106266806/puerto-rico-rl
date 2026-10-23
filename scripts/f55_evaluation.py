"""F55 frozen-policy games and independent H role-bank generation."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np

from scripts.f46_evaluation import CountedPolicy, OperationDeadline
from scripts.f46_trace import play_recorded_game, verify_replay
from scripts.f55_context import ENGINEERING, PROTOCOL, RUN_ROOT, TABLES, read
from scripts.f55_protocol import check, env, publish, sha, verify_source
from scripts.f55_spec import CONDITIONS
from scripts.stage_f20 import balanced_assignments
from scripts.stage_f39_f41 import PARENT_SHA256, TABLE_TEMPLATES


def model_sources(split: str) -> dict[str, Any]:
    source = read(RUN_ROOT / "input_manifest.json")["model_sources"]["H"]
    result = {"H": source}
    if split != "BANK":
        if split not in {"CAL", "DEV"}:
            raise ValueError("unknown F55 evaluation scope")
        phase = "pilot" if split == "CAL" else "formal"
        final = read(RUN_ROOT / f"{phase}_result.json")
        if final.get("status") != "PASS" or set(final["endpoints"]) != set(CONDITIONS) - {"H"}:
            raise ValueError("complete fixed training endpoints required")
        for name, row in final["endpoints"].items():
            result[name] = dict(
                checkpoint_path=row["path"],
                checkpoint_sha256=row["sha256"],
                config_path=source["config_path"],
                config_sha256=source["config_sha256"],
            )
    for row in result.values():
        if (
            sha(Path(row["checkpoint_path"])) != row["checkpoint_sha256"]
            or sha(Path(row["config_path"])) != row["config_sha256"]
        ):
            raise ValueError("evaluation weight/config source changed")
    return result


def policies(split: str) -> tuple[dict[str, Any], dict[str, Any]]:
    from puerto_rico.rl.crossplay import load_model_policies
    from puerto_rico.rl.ppo import configure_torch_threads
    from scripts.f39_assets import ASSET_ROOT, F21_ROOT, pool_source
    from scripts.train_stage_f11 import _load_frozen_policies

    configure_torch_threads(1)
    inputs = read(RUN_ROOT / "input_manifest.json")
    for name, digest in inputs["runtime_asset_hashes"].items():
        if sha(Path(name)) != digest:
            raise ValueError("runtime asset changed")
    frozen, *_ = _load_frozen_policies(ASSET_ROOT, pool_source())
    bindings = model_sources(split)
    entries = [
        dict(id=k, checkpoint=v["checkpoint_path"], config=v["config_path"])
        for k, v in bindings.items()
    ]
    endpoints = read(F21_ROOT / "endpoint_models.json")
    entries += [
        dict(
            id=f"P{i}",
            checkpoint=endpoints[f"r{i}A"]["path"],
            config=str(ASSET_ROOT / "configs/ppo_stage_c.json"),
        )
        for i in range(3)
    ]
    models = load_model_policies(entries)
    for policy in models.values():
        policy.model.eval().requires_grad_(False)
    common = {k: CountedPolicy(v) if hasattr(v, "model") else v for k, v in frozen.items()}
    common.update({f"P{i}": CountedPolicy(models[f"P{i}"]) for i in range(3)})
    return common, models


def tasks(split: str) -> list[dict[str, Any]]:
    spaces = read(RUN_ROOT / "seed_manifest.json")["namespaces"]
    if split not in {"BANK", "CAL", "DEV"}:
        raise ValueError("unknown task scope")
    count = {"BANK": 32, "CAL": 4, "DEV": 64}[split]
    seeds = spaces[split]
    if seeds["stride"] != 1 or seeds["count"] != count:
        raise ValueError("task seed count differs")
    binding = model_sources(split)
    return [
        dict(
            task_id=f"{split}/{index:03d}/{table}/{model}",
            kind=split,
            model_id=model,
            table_id=table,
            seed_index=index,
            seed=seeds["base"] + index,
            model_binding=binding[model],
            protocol=PROTOCOL,
            source_sha256=sha(RUN_ROOT / "source_manifest.json"),
            seed_sha256=sha(RUN_ROOT / "seed_manifest.json"),
        )
        for index in range(count)
        for table in TABLES
        if split != "DEV" or table == "X01" or index < 32
        for model in (("H",) if split == "BANK" else CONDITIONS)
    ]


def recorded(
    spec: dict[str, Any], common: dict[str, Any], models: dict[str, Any], finish: float
) -> list[dict[str, Any]]:
    result = []
    focal_policy = CountedPolicy(models[spec["model_id"]])
    available = {**common, "E": focal_policy}
    for focal, labels in enumerate(
        balanced_assignments(TABLE_TEMPLATES[spec["table_id"]], spec["seed_index"])
    ):
        check(finish)
        counted = {id(p): p for p in available.values() if hasattr(p, "calls")}
        before = sum(p.calls for p in counted.values())
        fb = focal_policy.calls
        enabled = spec["kind"] == "BANK" or spec["seed_index"] < (2 if spec["kind"] == "CAL" else 8)
        row = play_recorded_game(
            seed=spec["seed"],
            focal=focal,
            labels=labels,
            policies=available,
            deadline_at=finish,
            trace_enabled=True,
            record_trace=enabled,
        )
        row.update(
            spec=spec,
            focal=focal,
            labels=list(labels),
            model_inference_calls=sum(p.calls for p in counted.values()) - before,
            focal_model_inference_calls=focal_policy.calls - fb,
        )
        result.append(row)
    if {r["focal"] for r in result} != {0, 1, 2, 3}:
        raise ValueError("four-seat transaction incomplete")
    return result


def save_arrays(path: Path, arrays: dict[str, Any]) -> None:
    temporary = path.with_name(path.name + f".{os.getpid()}.pending")
    path.parent.mkdir(parents=True, exist_ok=True)
    with temporary.open("xb") as stream:
        np.savez_compressed(stream, **arrays)
        stream.flush()
        os.fsync(stream.fileno())
    with np.load(temporary, allow_pickle=False) as check_arrays:
        if set(check_arrays.files) != set(arrays) or any(
            not np.array_equal(check_arrays[k], v) for k, v in arrays.items()
        ):
            raise ValueError("bank array readback differs")
    os.link(temporary, path)
    temporary.unlink()


def bank_records(
    spec: dict[str, Any], rows: list[dict[str, Any]], model: Any, finish: float
) -> list[dict[str, Any]]:
    from puerto_rico.rl.ppo import require_torch
    from scripts.stage_f30 import legal_log_probs

    torch = require_torch()
    records = []
    for row in rows:
        check(finish)
        replay = verify_replay(row["trace"], finish)
        if replay["status"] != "PASS":
            raise ValueError("bank source dual replay failed")
        samples = [s for s in row["trace"]["samples"] if s["decision_kind"] == "choose_role"]
        expected = [
            v["step_index"]
            for v in row["trace"]["timeline"]
            if v["actor"] == row["focal"] and v["decision_kind"] == "choose_role"
        ]
        if not samples or [s["step_index"] for s in samples] != expected:
            raise ValueError("bank lost role states")
        obs = np.asarray([s["observation"] for s in samples], dtype=np.float32)
        masks = np.asarray([s["legal_mask"] for s in samples], dtype=np.bool_)
        with torch.inference_mode():
            logits, _ = model.model(torch.as_tensor(obs))
            logp = legal_log_probs(logits, torch.as_tensor(masks)).cpu().numpy()
            selected = (
                logits.masked_fill(~torch.as_tensor(masks), -torch.inf).argmax(-1).cpu().numpy()
            )
        if not np.array_equal(selected, np.asarray([s["action_id"] for s in samples])):
            raise ValueError("bank teacher actions/logits differ")
        relative = f"states/{spec['table_id']}_{spec['seed_index']:03d}_{row['focal']}.npz"
        path = RUN_ROOT / "bank" / relative
        save_arrays(
            path,
            dict(
                observations=obs,
                legal_mask=masks,
                teacher_logp=logp,
                step_indices=np.asarray(expected, dtype=np.int64),
            ),
        )
        records.append(
            dict(
                table=spec["table_id"],
                seed_index=spec["seed_index"],
                focal=row["focal"],
                relative_path=relative,
                sha256=sha(path),
                states=len(samples),
                teacher_forward_rows=len(samples),
                source_trace_sha256=__import__("hashlib")
                .sha256(json.dumps(row["trace"], sort_keys=True).encode())
                .hexdigest()
                .upper(),
            )
        )
    return records


def worker(split: str, index: int, finish: float) -> None:
    from scripts import training_process_safety as native
    from scripts.f55_deadline import arm_native_deadline
    from scripts.f55_native import register

    own = native.identity(os.getpid())
    if own is None:
        raise RuntimeError("evaluation worker identity missing")
    register(own, "f55_eval_" + split)
    arm_native_deadline(finish)
    verify_source()
    with OperationDeadline(min(time.time() + 300, finish)):
        common, models = policies(split)
        inventory = read(RUN_ROOT / f"{split.lower()}_task_manifest.json")["tasks"]
    publish(
        ENGINEERING / "evaluation_progress" / f"{split}_{index}.ready.json",
        dict(status="READY", at=time.time()),
    )
    for number, spec in enumerate(inventory):
        if number % 4 != index:
            continue
        if time.time() + 900 > finish:
            raise TimeoutError("evaluation dispatch cutoff")
        with OperationDeadline(min(time.time() + 900, finish)):
            began = time.time()
            rows = recorded(spec, common, models, min(time.time() + 900, finish))
            extra = (
                bank_records(spec, rows, models["H"], min(time.time() + 900, finish))
                if split == "BANK"
                else []
            )
            path = RUN_ROOT / split.lower() / "transactions" / f"{number:05d}.json"
            publish(
                path,
                dict(
                    status="COMMITTED",
                    spec=spec,
                    rows=rows,
                    bank_records=extra,
                    wall_seconds=time.time() - began,
                    at=time.time(),
                ),
            )


def evaluate(split: str, finish: float) -> dict[str, Any]:
    from concurrent.futures import ThreadPoolExecutor, as_completed

    from scripts.f55_native import run_command

    start = time.time()
    inventory = tasks(split)
    expected = {"BANK": 128, "CAL": 112, "DEV": 1120}[split]
    if len(inventory) != expected:
        raise ValueError("evaluation task count differs")
    publish(
        RUN_ROOT / f"{split.lower()}_task_manifest.json", dict(protocol=PROTOCOL, tasks=inventory)
    )
    abort = ENGINEERING / "evaluation_abort" / f"{split}.json"
    receipts = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [
            pool.submit(
                run_command,
                [sys.executable, "-B", "-m", "scripts.f55_evaluation", split, str(i), str(finish)],
                f"evaluation_{split}_{i}",
                finish,
                env(),
                ready_record=ENGINEERING / "evaluation_progress" / f"{split}_{i}.ready.json",
                abort_record=abort,
            )
            for i in range(4)
        ]
        try:
            for future in as_completed(futures):
                receipts.append(future.result())
        except BaseException as error:
            if not abort.exists():
                publish(abort, dict(error=str(error), at=time.time()))
            raise
    records = []
    hashes = {}
    for number, spec in enumerate(inventory):
        row = read(RUN_ROOT / split.lower() / "transactions" / f"{number:05d}.json")
        if (
            row.get("status") != "COMMITTED"
            or row["spec"] != spec
            or len(row["rows"]) != 4
            or {r["focal"] for r in row["rows"]} != {0, 1, 2, 3}
        ):
            raise ValueError("transaction identity/completeness differs")
        hashes[str(number)] = sha(RUN_ROOT / split.lower() / "transactions" / f"{number:05d}.json")
        records.extend(row["bank_records"])
    result = dict(
        status="PASS",
        tasks=expected,
        games=expected * 4,
        wall_seconds=time.time() - start,
        commands=receipts,
        transaction_sha256=hashes,
    )
    if split == "BANK":
        manifest = RUN_ROOT / "bank/bank_candidate.json"
        publish(
            manifest,
            dict(
                status="FROZEN_VERIFIED",
                teacher_sha256=PARENT_SHA256,
                games=512,
                records=records,
                source_sha256=sha(RUN_ROOT / "source_manifest.json"),
                seed_sha256=sha(RUN_ROOT / "seed_manifest.json"),
            ),
        )
        from scripts.f55_replay import RoleReplay

        RoleReplay.load(manifest, 0)
        official = RUN_ROOT / "bank/bank_manifest.json"
        os.link(manifest, official)
        result["bank_sha256"] = sha(official)
    publish(RUN_ROOT / f"{split.lower()}_result.json", result)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split", choices=("BANK", "CAL", "DEV"))
    parser.add_argument("index", type=int)
    parser.add_argument("finish", type=float)
    a = parser.parse_args()
    if a.index not in range(4):
        raise ValueError("invalid worker index")
    worker(a.split, a.index, a.finish)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
