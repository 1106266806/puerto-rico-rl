"""Independently reassemble the sealed role-value experiment from the F mirror."""

from __future__ import annotations

import argparse
import os
import time
from collections import Counter
from pathlib import Path
from typing import Any

from experiment_ops.core import (
    Deadline,
    Refused,
    checked,
    copy_verified,
    encoded,
    publish,
    read,
    sha,
)
from experiment_ops.native import verify_exit
from f21_lr_retention.storage import verify
from finite_search.midterm_role_q import PROTOCOL, _bind, _focal
from finite_search.midterm_role_q_collect import (
    batch_key,
    load_blind,
    load_record,
    verify_cold,
)
from finite_search.midterm_role_q_eval import (
    audit_split,
    evaluate_holdout,
    fit_model,
    predict_baselines,
    seal_predictions,
)


def _f_record(m: dict[str, Any], key: str) -> dict[str, Any]:
    row = load_record(m, key, from_backup=True)
    if row is None:
        raise Refused(f"missing committed F receipt: {key}")
    return row


def _check(m: dict[str, Any], cold_replay: bool) -> dict[str, Any]:
    primary, backup = Path(m["primary"]), Path(m["backup"])
    lock = primary / "control/controller.lock"
    host = verify_exit([primary / "native"], [{"path": str(lock), "sha256": sha(lock)}])
    if host["status"] != "PASS":
        raise Refused("the controller or an owned process is still active")
    receipts = list((primary / "main").rglob("receipt.json"))
    for path in receipts:
        verify(m, path.parent)
    qualification = m["plans"]["qualification"]
    production = m["plans"]["production"]
    audit_split(qualification, qualification=True)
    audit_split(production)
    if _f_record(m, "qualification-pass") != {"roots": 4, "status": "PASS"}:
        raise Refused("four-table qualification is incomplete")
    blind = {case["root_id"]: load_blind(m, case, from_backup=True) for case in production}
    train = [blind[case["root_id"]] for case in production if case["split"] == "TRAIN"]
    holdout = [blind[case["root_id"]] for case in production if case["split"] == "HOLDOUT"]
    seal_pointer = primary / "main/holdout-predictions/receipt.json"
    seal_mtime = seal_pointer.stat().st_mtime_ns
    counts: Counter[str] = Counter()
    worlds: set[int] = set()
    descriptor_seeds = {case["source_seed"] for case in (*qualification, *production)}
    truth: dict[str, list[dict[str, Any]]] = {"TRAIN": [], "HOLDOUT": []}
    fields = ("root_id", "action_id", "replicate", "rank_reward", "tie_share", "vp_margin")
    for case in (*qualification, *production):
        split, root = case["split"], case["root_id"]
        counts[f"{split}/roots"] += 1
        for rep in range(4):
            key = batch_key(case, rep)
            batch = _f_record(m, key)
            if (
                batch["root_id"] != root
                or batch["replicate"] != rep
                or batch["world_seed"] in worlds
                or batch["world_seed"] in descriptor_seeds
            ):
                raise Refused(f"paired world identity or random-domain conflict at {key}")
            worlds.add(batch["world_seed"])
            labels = batch["labels"]
            counts[f"{split}/terminal_continuations"] += len(labels)
            label_mtime = (primary / "main" / key / "data.json").stat().st_mtime_ns
            if split == "HOLDOUT" and label_mtime <= seal_mtime:
                raise Refused("holdout labels precede the published seal")
            if split in truth:
                truth[split].extend({field: row[field] for field in fields} for row in labels)
            if cold_replay:
                verify_cold(m, case, rep, Deadline(time.time() + 60, 60))
    model = fit_model(train, truth["TRAIN"])
    if model != _f_record(m, "model"):
        raise Refused("cold refit differs from the frozen model")
    baselines = [_f_record(m, f"baselines/HOLDOUT/{row['root_id']}") for row in holdout]
    if cold_replay:
        focal = _focal(m)
        for row, baseline in zip(holdout, baselines, strict=True):
            if predict_baselines(row, focal) != baseline:
                raise Refused(f"cold frozen baseline differs at {row['root_id']}")
    seal = seal_predictions(model, holdout, baselines)
    if seal != _f_record(m, "holdout-predictions"):
        raise Refused("cold prediction reassembly differs from the sealed predictions")
    result = evaluate_holdout(seal, truth["HOLDOUT"])
    _f_record(m, "summary")
    if encoded(result) != (backup / "main/summary/data.json").read_bytes():
        raise Refused("cold evaluation differs from the sealed holdout result")
    native = list((primary / "control/native").glob("*.json"))
    for path in native:
        checked(backup / "control/native" / path.name, sha(path))
        unit = read(path)
        d_command = Path(unit["directory"])
        f_command = backup / "native" / d_command.name
        for name, field in (
            ("closed.json", "closed_sha256"),
            ("stdout.log", "stdout_sha256"),
            ("stderr.log", "stderr_sha256"),
        ):
            checked(d_command / name, unit[field])
            checked(f_command / name, unit[field])
        checked(f_command / "launch.json", sha(d_command / "launch.json"))
    return {
        "protocol": PROTOCOL,
        "status": "PASS",
        "manifest_sha256": m["binding"],
        "sealed_predictions_sha256": seal["seal_sha256"],
        "summary_payload_sha256": sha(backup / "main/summary/data.json"),
        "counts": dict(counts),
        "worlds_with_unique_seeds": len(worlds),
        "verified_dual_disk_receipts": len(receipts),
        "native_unit_receipts": len(native),
        "cold_replayed_all_continuations": cold_replay,
        "cold_recomputed_all_heldout_baselines": cold_replay,
        "holdout_labels_follow_durable_seal": True,
        "cold_refit_and_evaluation_exact": True,
        "outcome": result["outcome"],
        "exit_witness": host,
        "verifier_sha256": sha(Path(__file__)),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("sha256")
    parser.add_argument("--cold-replay", action="store_true")
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    m = _bind(args.manifest, args.sha256)
    report = _check(m, args.cold_replay)
    if args.write:
        rel = Path("control") / f"independent-audit-{time.time_ns()}.json"
        path = Path(m["primary"]) / rel
        publish(path, report)
        print({"witness": str(path), "sha256": copy_verified(path, Path(m["backup"]) / rel)})
    print(report)


if __name__ == "__main__":
    main()
