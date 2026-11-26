"""One single-threaded native controller for the frozen role-capacity comparison."""

from __future__ import annotations

import argparse
import os
import sys
import time
from datetime import datetime
from importlib.metadata import version
from math import comb
from pathlib import Path
from typing import Any
from unittest.mock import patch

from experiment_ops.core import Deadline, Refused, checked, copy_verified, publish, read, sha
from experiment_ops.native import controller_lock, register

from finite_search import midterm_role_data_scale as scale
from finite_search import midterm_role_data_scale_eval as scale_eval
from finite_search import midterm_role_q as native
from finite_search import midterm_role_q_collect as collect
from finite_search import midterm_role_value_capacity_eval as evaluation
from finite_search import multi_expert_role_value_advice as advice
from finite_search import multi_expert_role_value_fit as ridge
from finite_search import role_value_capacity_fit as fitting
from finite_search.midterm_role_q_eval import _audit_blind
from finite_search.multi_expert_role_value_eval import committed_files
from finite_search.role_override_calibrate import actor_logits
from finite_search.runtime import arm_resource_watch
from finite_search.short_qualify import ARTIFACTS, BACKUP, OLD

PROTOCOL = evaluation.PROTOCOL
BRANCH = "codex/midterm-role-value-capacity"
ROOT = native.ROOT
PRIMARY = ARTIFACTS / PROTOCOL
MIRROR = BACKUP / PROTOCOL
SPEC = "docs/midterm-role-value-capacity-eval.md"
PROMPT = "prompts/prompt199_MIDTERM_ROLE_VALUE_CAPACITY_EXECUTION.md"
BASELINE_MANIFEST = "869b6119007cf81056f318e3a7a796ab28ac0fdc75922381a66c6d823c86f9e9"
BASELINE_REPAIR = "ef6066fad395e11df0e59d6ad052d7b01c8cfeaa5170af2fdd3e45febf0d71c5"
BASELINE_FIT = "77aaf721b914baaa1e80d24bdb9a6b9d0e863720f7076c1c1b1a9ce5b93eeb1d"
SCIENCE_DEADLINE = datetime.fromisoformat("2026-11-26T19:40:00+08:00").timestamp()
WRITE_DEADLINE = datetime.fromisoformat("2026-11-26T20:00:00+08:00").timestamp()
SEAL_KEY, RELEASE_KEY = "holdout-predictions", "holdout-release"


def _training_archive() -> evaluation.Row:
    path = scale.PRIMARY / "control/manifest.json"
    m = scale._bind(checked(path, BASELINE_MANIFEST), BASELINE_MANIFEST)
    for disk in (scale.PRIMARY, scale.MIRROR):
        checked(disk / scale.REPAIR_KEY, BASELINE_REPAIR)
    return m


def _freeze(commit: str) -> tuple[Path, str, evaluation.Row]:
    if (
        native._git("rev-parse", "HEAD") != commit
        or native._git("branch", "--show-current") != BRANCH
        or native._git("status", "--porcelain", "-uno")
        or native._git("remote", "get-url", "origin")
        != "https://github.com/1106266806/puerto-rico-rl.git"
    ):
        raise Refused("the registered remote and clean local capacity commit are required")
    native._git("cat-file", "-e", f"{commit}^{{commit}}")
    source_files = [
        name
        for name in native._git("ls-files", "-z").strip("\0").split("\0")
        if name.endswith(".py")
        and name.startswith(
            ("finite_search/", "experiment_ops/", "f21_", "ops_reliability/", "src/")
        )
    ]
    old = _training_archive()
    cases = old["design"]["plans"]["TRAIN"]
    first = committed_files(old, "models/large", ("data.json",))["data.json"]
    prior = read(checked(first, BASELINE_FIT))
    if prior["model_sha256"] != evaluation.RIDGE_MODEL_SHA:
        raise Refused("frozen Ridge endpoint does not match the planned control")
    copy_verified(first, PRIMARY / "restored-from-f/ridge-endpoint.json")
    for name, h in native.MODELS.items():
        d = checked(ARTIFACTS / OLD / "inputs" / name, h)
        f = checked(BACKUP / OLD / "inputs" / name, h)
        if os.path.samefile(d, f):
            raise Refused(f"frozen PPO copies alias: {name}")
        copy_verified(f, PRIMARY / "restored-from-f" / name)
    plans = {name: evaluation.make_cases(name) for name in ("QUAL", "HOLDOUT")}
    evaluation.audit_plan(plans)
    design = {
        "plans": plans,
        "training_cases": cases,
        "folds": fitting.folds(cases),
        "fit_spec": fitting.fit_spec(),
        "frozen_ridge_mean_loss_alpha": prior["effective_mean_loss_alpha"],
        "methods": evaluation.METHODS,
        "repeats": evaluation.REPEATS,
        "bootstrap_seed": evaluation.BOOTSTRAP_SEED,
        "bootstrap_draws": evaluation.BOOTSTRAP_DRAWS,
        "comparison": "nonlinear-minus-ridge selected terminal rank reward",
        "tie_policy": "smallest legal action ID within absolute tolerance 1e-12",
        "full_game_followup": False,
    }
    manifest = {
        "protocol": PROTOCOL,
        "commit": commit,
        "branch": BRANCH,
        "repository": str(ROOT),
        "primary": str(PRIMARY),
        "backup": str(MIRROR),
        "worker_module": "finite_search.midterm_role_value_capacity",
        "deadline": SCIENCE_DEADLINE,
        "write_deadline": WRITE_DEADLINE,
        "max_cpu_workers": 1,
        "torch_threads": 1,
        "torch": version("torch"),
        "launch_ram_bytes": 10 * native.GIB,
        "runtime_ram_bytes": 6 * native.GIB,
        "disk_reserve_bytes": 10 * native.GIB,
        "native_unit_seconds": native.MAX_SECONDS,
        "reclaim_seconds": native.RECLAIM_SECONDS,
        "executable": sys.executable,
        "python": sys.version,
        "design_sha256": collect._digest(design),
        "design": design,
        "assets": {
            "training_manifest": BASELINE_MANIFEST,
            "training_repair": BASELINE_REPAIR,
            "ridge_fit_file": BASELINE_FIT,
            "ridge_model": evaluation.RIDGE_MODEL_SHA,
            "ppo": native.MODELS,
        },
        "source_sha256": {
            name: sha(ROOT / name) for name in (*source_files, SPEC, PROMPT, "pyproject.toml")
        },
    }
    digest = native._mirror(PRIMARY, MIRROR, "control/manifest.json", manifest)
    return PRIMARY / "control/manifest.json", digest, {**manifest, "binding": digest}


def _bind(path: Path, digest: str) -> evaluation.Row:
    m = read(checked(path, digest))
    if (
        m["protocol"] != PROTOCOL
        or m["deadline"] != SCIENCE_DEADLINE
        or m["write_deadline"] != WRITE_DEADLINE
        or m["executable"] != sys.executable
        or m["repository"] != str(ROOT)
        or m["design_sha256"] != collect._digest(m["design"])
    ):
        raise Refused("worker identity differs from the frozen capacity study")
    checked(MIRROR / "control/manifest.json", digest)
    for name, h in m["source_sha256"].items():
        checked(ROOT / name, h)
    for name, h in {**native.MODELS, "ridge-endpoint.json": BASELINE_FIT}.items():
        checked(PRIMARY / "restored-from-f" / name, h)
    return {**m, "binding": digest}


def _training_index(m: evaluation.Row, lease: Deadline) -> evaluation.Row:
    archive = _training_archive()
    fit = read(checked(PRIMARY / "restored-from-f/ridge-endpoint.json", BASELINE_FIT))
    cases, receipts = m["design"]["training_cases"], fit["sources"]
    rows, combinations_count, pair_count = [], 0, 0
    for case, receipt in zip(cases, receipts, strict=True):
        lease.check()
        descriptor = scale.collection_case(archive, case)
        files = committed_files(
            archive, collect.root_key(descriptor), ("blind.json", "source.json")
        )
        blind = read(files["blind.json"])
        if (
            read(files["source.json"])["descriptor"] != descriptor
            or case["split"] != "TRAIN"
            or (receipt["root_id"], receipt["source_seed"], receipt["blind_sha256"])
            != (case["root_id"], case["source_seed"], sha(files["blind.json"]))
        ):
            raise Refused("capacity training inputs differ from the frozen Ridge feature source")
        _audit_blind(blind)
        actions = blind["legal_actions"]
        returns = []
        for rep in range(evaluation.REPEATS):
            lease.check()
            item = committed_files(archive, collect.batch_key(descriptor, rep), ("data.json",))[
                "data.json"
            ]
            batch = read(checked(item, receipt["label_sha256"][rep]))
            outcomes = scale_eval.verify_batch(case, blind, actions, rep, batch)
            returns.append([item["rank_reward"] for item in outcomes])
        combinations_count += len(actions)
        pair_count += comb(len(actions), 2) * len(returns)
        rows.append(
            {
                "descriptor": case,
                "observation": blind["observation"],
                "legal_actions": actions,
                "returns": returns,
                "blind_sha256": receipt["blind_sha256"],
                "label_sha256": receipt["label_sha256"],
            }
        )
    if (len(rows), combinations_count, pair_count) != (256, 1388, 25824):
        raise Refused("nonlinear data inventory differs from the registered 256-root Ridge cohort")
    return {
        "source_manifest_sha256": BASELINE_MANIFEST,
        "ridge_fit_sha256": BASELINE_FIT,
        "roots": len(rows),
        "unique_legal_root_actions": combinations_count,
        "continuations": combinations_count * evaluation.REPEATS,
        "paired_targets": pair_count,
        "rows": rows,
    }


def _endpoint(m: evaluation.Row) -> evaluation.Row:
    fitted = native._require(m, "model")
    if (
        fitted["model_sha256"] != collect._digest(fitted["model"])
        or fitted["training_roots"] != 256
        or fitted["ridge_reference_sha256"] != evaluation.RIDGE_MODEL_SHA
    ):
        raise Refused("sealed nonlinear weights or fit identity changed")
    return fitted


def _identities(m: evaluation.Row) -> dict[str, str]:
    return {
        "nonlinear": _endpoint(m)["model_sha256"],
        "ridge": evaluation.RIDGE_MODEL_SHA,
        "ppo": native.MODELS["s0M.pt"],
    }


def _holdout_seal(m: evaluation.Row) -> evaluation.Row:
    seal = native._require(m, SEAL_KEY)
    evaluation.verify_seal(
        seal,
        m["design"]["plans"]["HOLDOUT"],
        design_sha256=m["design_sha256"],
        identities=_identities(m),
    )
    return seal


def _predict(m: evaluation.Row, root: evaluation.Row, focal: Any) -> evaluation.Row:
    observation, actions = _audit_blind(root), root["legal_actions"]
    prior = read(checked(PRIMARY / "restored-from-f/ridge-endpoint.json", BASELINE_FIT))
    return evaluation.prediction_row(
        root,
        {
            "ppo": actor_logits(root, focal),
            "ridge": ridge.score(prior["model"], observation, actions),
            "nonlinear": fitting.score(_endpoint(m)["model"], observation, actions),
        },
    )


def _source_unit(m: evaluation.Row, stage: str, ordinal: int, lease: Deadline) -> None:
    split = "QUAL" if stage.startswith("qualify") else "HOLDOUT"
    plan = m["design"]["plans"][split][ordinal]
    case = evaluation.collection_case(plan)
    focal = native._focal(m)
    if stage == "holdout-labels":
        seal = _holdout_seal(m)
        release = native._require(m, RELEASE_KEY)
        if (release["binding"], release["seal_sha256"]) != (m["binding"], seal["seal_sha256"]):
            raise Refused("formal labels are not admitted by the signed prediction seal")
        root = collect.load_blind(m, case)
        row = seal["rows"][ordinal]
        if evaluation.prediction_row(root, row["scores"]) != row:
            raise Refused("seal does not match the original legal source")
    else:
        root = collect.collect_root(m, case, focal, lease)
        row = _predict(m, root, focal)
        _, source = advice.source_record(m, case)
        if row["selected"]["ppo"] != source["actual_role_action"]:
            raise Refused("frozen PPO action differs from the played source")
    if (
        any(root[k] != case[k] for k in evaluation._CASE_KEYS)
        or root["context"]["visible"]["round"] != collect.ROUND_TARGETS[plan["round_band"]]
    ):
        raise Refused("public role source does not match the reserved round and seat")
    if stage == "holdout-blind":
        native._save(m, f"blind-predictions/{case['root_id']}", row, lease)
        return
    actions = row["reference_actions"]
    if stage == "qualify-interrupt":
        primary_receipt = PRIMARY / "main" / collect.batch_key(case, 0) / "receipt.json"

        def interrupt(destination: Path, value: object) -> None:
            if destination == primary_receipt.resolve():
                os._exit(native.INTERRUPTED)
            publish(destination, value)

        with patch("f21_lr_retention.storage.publish", interrupt):
            collect.collect_batch(m, case, 0, focal, lease, candidates=actions)
        raise Refused("did not reach the registered qualification interruption")
    for rep in range(evaluation.REPEATS):
        batch = collect.collect_batch(m, case, rep, focal, lease, candidates=actions)
        evaluation.verify_batch(plan, root, actions, rep, batch)
        if stage == "qualify":
            cold = collect.verify_cold(m, case, rep, lease, candidates=actions)
            native._save(m, f"qualification-cold/{case['root_id']}/{rep}", cold, lease)
    if stage == "qualify":
        native._save(m, f"qualification-predictions/{case['root_id']}", row, lease)


def _compute(m: evaluation.Row, stage: str, ordinal: int, lease: Deadline) -> None:
    design = m["design"]
    if stage == "index":
        native._save(m, "training-index", _training_index(m, lease), lease)
    elif stage in ("crossfit", "fit"):
        training = native._require(m, "training-index")
        inventory = collect._digest(training)
        if stage == "crossfit":
            fold = fitting.train_fold(training["rows"], design["folds"], ordinal, lease)
            native._save(m, f"crossfit/{ordinal}", {**fold, "training_sha256": inventory}, lease)
        else:
            folds = [native._require(m, f"crossfit/{i}") for i in range(fitting.FOLDS)]
            if any(fold["training_sha256"] != inventory for fold in folds):
                raise Refused("cross-fit receipts point to a different set of training outcomes")
            selection = fitting.select(folds, design["folds"])
            native._save(m, "cv-selection", selection, lease)
            result = fitting.fit_full(training["rows"], selection["chosen"], lease)
            native._save(
                m,
                "model",
                {
                    **result,
                    "training_sha256": inventory,
                    "selection_sha256": collect._digest(selection),
                    "ridge_reference_sha256": evaluation.RIDGE_MODEL_SHA,
                },
                lease,
            )
    elif stage == "seal":
        cases = design["plans"]["HOLDOUT"]
        rows = [native._require(m, f"blind-predictions/{c['root_id']}") for c in cases]
        native._save(
            m,
            SEAL_KEY,
            evaluation.seal_predictions(
                cases, rows, design_sha256=m["design_sha256"], identities=_identities(m)
            ),
            lease,
        )
        return
    elif stage == "summary":

        def root_reader(case: evaluation.Row) -> evaluation.Row:
            lease.check()
            return collect.load_blind(m, evaluation.collection_case(case))

        def batch_reader(case: evaluation.Row, rep: int) -> evaluation.Row:
            lease.check()
            return collect.load_batch(m, evaluation.collection_case(case), rep)

        result = evaluation.evaluate_holdout(
            _holdout_seal(m),
            design["plans"]["HOLDOUT"],
            design_sha256=m["design_sha256"],
            identities=_identities(m),
            read_root=root_reader,
            read_repeat=batch_reader,
        )
        native._save(m, "summary", result, lease)
        return
    elif stage in ("qualify-interrupt", "qualify", "holdout-blind", "holdout-labels"):
        _source_unit(m, stage, ordinal, lease)
    else:
        raise Refused(f"unregistered capacity worker stage: {stage}")
    native._save(m, f"completed/{stage}/{ordinal:03d}", {"stage": stage, "ordinal": ordinal}, lease)


def _worker(path: Path, binding: str, cutoff: float, stage: str, ordinal: int) -> int:
    m = _bind(path, binding)
    watch = arm_resource_watch(cutoff)
    try:
        _compute(m, stage, ordinal, native.GuardedDeadline(cutoff - 35))
        return 0
    except native.CapacityPause as exc:
        print(str(exc), flush=True)
        return native.PAUSE
    finally:
        watch.set()


def _qualify(m: evaluation.Row, path: Path, digest: str) -> bool:
    if native._load(m, "qualification-pass") is not None:
        return True
    qual = m["design"]["plans"]["QUAL"]
    first = evaluation.collection_case(qual[0])
    batch_key, control = collect.batch_key(first, 0), "control/qualification-interruption.json"
    receipt = PRIMARY / control
    if not receipt.exists():
        attempts = [
            read(p) for p in (PRIMARY / "control/native").glob("qualify-interrupt-000-*.json")
        ]
        if not any(row["exit_code"] == native.INTERRUPTED for row in attempts):
            if not native._native(m, path, digest, "qualify-interrupt", 0):
                return False
        if (PRIMARY / "main" / batch_key / "receipt.json").exists():
            raise Refused("qualification did not interrupt before the D pointer release")
        native._mirror(
            PRIMARY,
            MIRROR,
            control,
            {
                "root_id": first["root_id"],
                "backup_payload_sha256": native._require_backup(m, batch_key),
            },
        )
    prior = read(checked(MIRROR / control, sha(receipt)))
    if not native._stage(m, path, digest, "qualify", len(qual)):
        return False
    if prior["backup_payload_sha256"] != collect._digest(collect.load_batch(m, first, 0)):
        raise Refused("qualification repeat changed while restoring the F receipt")
    counts = [
        len(native._require(m, f"qualification-predictions/{case['root_id']}")["reference_actions"])
        for case in qual
    ]
    if max(counts) < 2:
        raise Refused("qualification did not exercise common-world alternatives")
    record = {
        "status": "PASS",
        "roots": len(qual),
        "worlds": len(qual) * evaluation.REPEATS,
        "continuations": sum(counts) * evaluation.REPEATS,
        "recovery": prior,
    }
    native._save(m, "qualification-pass", record, Deadline(SCIENCE_DEADLINE, 60))
    print({"stage": "qualification-pass", **record}, flush=True)
    return True


def _release(m: evaluation.Row) -> None:
    seal = _holdout_seal(m)
    release = native._load(m, RELEASE_KEY)
    if release is None:
        release = collect.load_record(m, RELEASE_KEY, from_backup=True)
        if release is None:
            if any(
                p.is_file()
                for disk in (PRIMARY, MIRROR)
                for p in (disk / "main/label-runs/HOLDOUT").rglob("*")
            ):
                raise Refused("formal truth already exists without an admission receipt")
            release = {
                "binding": m["binding"],
                "stage": "holdout-labels",
                "ordinal": 0,
                "seal_sha256": seal["seal_sha256"],
                "dispatched_at_ns": time.time_ns(),
            }
        native._save(m, RELEASE_KEY, release, Deadline(SCIENCE_DEADLINE, 60))
    if (release["binding"], release["seal_sha256"]) != (m["binding"], seal["seal_sha256"]):
        raise Refused("formal admission references different frozen choices")
    m["holdout_seal_sha256"] = seal["seal_sha256"]
    print({"stage": "holdout-release", "seal_sha256": seal["seal_sha256"]}, flush=True)


def _window_stop(m: evaluation.Row, stage: str) -> None:
    if time.time() < WRITE_DEADLINE:
        native._event(
            m,
            "science-stop",
            {
                "status": "SCIENCE_WINDOW_ELAPSED",
                "stage_at_stop": stage,
                "at_ns": time.time_ns(),
            },
        )
    print({"stage": "window-stop", "stage_at_stop": stage}, flush=True)


def _run(commit: str) -> None:
    if time.time() + native.MAX_SECONDS + native.RECLAIM_SECONDS >= SCIENCE_DEADLINE:
        raise Refused("the science window no longer fits a bounded native unit")
    os.environ.update(
        OPENBLAS_NUM_THREADS="1",
        OMP_NUM_THREADS="1",
        MKL_NUM_THREADS="1",
        PYTHONPATH=os.pathsep.join((str(ROOT / "src"), str(ROOT))),
    )
    # The native controller consumes this process-local cutoff for admission and retry.
    native.DEADLINE = SCIENCE_DEADLINE  # type: ignore[attr-defined]
    with controller_lock(PRIMARY / "control"):
        path, digest, m = _freeze(commit)
        register(PRIMARY / "native")
        print({"manifest": str(path), "sha256": digest, "controller_pid": os.getpid()}, flush=True)
        held = len(m["design"]["plans"]["HOLDOUT"])
        stages = (
            ("index", 1),
            ("crossfit", fitting.FOLDS),
            ("fit", 1),
            ("holdout-blind", held),
            ("seal", 1),
            ("holdout-labels", held),
            ("summary", 1),
        )
        for stage, count in stages:
            if time.time() + native.MAX_SECONDS + native.RECLAIM_SECONDS >= SCIENCE_DEADLINE:
                _window_stop(m, stage)
                return
            if stage == "holdout-blind" and not _qualify(m, path, digest):
                _window_stop(m, "qualification")
                return
            if stage == "holdout-labels":
                _release(m)
            print({"stage": stage, "units": count}, flush=True)
            if not native._stage(m, path, digest, stage, count):
                _window_stop(m, stage)
                return
        print({"stage": "complete", "summary": str(PRIMARY / "main/summary/data.json")}, flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--commit")
    mode.add_argument("--worker", nargs=5)
    args = parser.parse_args()
    if args.worker:
        path, digest, cutoff, stage, ordinal = args.worker
        return _worker(Path(path), digest, float(cutoff), stage, int(ordinal))
    _run(args.commit)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
