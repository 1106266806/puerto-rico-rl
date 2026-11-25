"""Run the single-worker, sealed blind assessment of selective PPO role overrides."""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path
from unittest.mock import patch

from experiment_ops.core import Deadline, Refused, checked, copy_verified, publish, read, sha
from experiment_ops.native import controller_lock, register

from finite_search import midterm_role_override_eval as evaluation
from finite_search import midterm_role_q as native
from finite_search import midterm_role_q_collect as collect
from finite_search import multi_expert_role_value as previous
from finite_search import multi_expert_role_value_advice as advice
from finite_search import multi_expert_role_value_fit as fit
from finite_search import role_override_calibrate as calibration
from finite_search.midterm_role_q_eval import _audit_blind
from finite_search.runtime import arm_resource_watch
from finite_search.short_qualify import ARTIFACTS, BACKUP, DEADLINE, OLD

PROTOCOL = evaluation.PROTOCOL
BRANCH = "codex/midterm-role-override"
ROOT = native.ROOT
PRIMARY = ARTIFACTS / PROTOCOL
MIRROR = BACKUP / PROTOCOL
SEAL_KEY = "holdout-predictions"
RELEASE_KEY = "holdout-release"
SPEC = "docs/midterm-role-override-eval.md"
PROMPT = "prompts/prompt197_MIDTERM_ROLE_OVERRIDE_EXECUTION.md"
PREVIOUS_SHA = "716cb6ad844ede76752b528642a8598b1e33359182c3fcd4ed466f9027ee9c1d"
Q_SHA = "710c7232d55aa58c5ab7d37ec63e1fb1949a8e783204a40417a087847e4c6cff"
SUPERVISION_SHA = "e67de21e6c23f2c46fd5d48777032fb6918e61d6e5f1da03a7a6d0d759c29408"


def _previous() -> evaluation.Row:
    d, f = previous.PRIMARY, previous.BACKUP
    left = checked(d / "control/manifest.json", PREVIOUS_SHA)
    right = checked(f / "control/manifest.json", PREVIOUS_SHA)
    manifest = read(right)
    if os.path.samefile(left, right) or (manifest["primary"], manifest["backup"]) != (
        str(d),
        str(f),
    ):
        raise Refused("previous experiment copies or identities differ")
    return {**manifest, "binding": PREVIOUS_SHA}


def _freeze(commit: str) -> tuple[Path, str, evaluation.Row]:
    if (
        native._git("rev-parse", "HEAD") != commit
        or native._git("branch", "--show-current") != BRANCH
        or native._git("status", "--porcelain", "-uno")
        or native._git("remote", "get-url", "origin")
        != "https://github.com/1106266806/puerto-rico-rl.git"
    ):
        raise Refused(
            "execution requires the exact clean local experiment commit and registered remote"
        )
    native._git("cat-file", "-e", f"{commit}^{{commit}}")
    sources = [
        filename
        for filename in native._git("ls-files", "-z").strip("\0").split("\0")
        if filename.endswith(".py")
        and filename.startswith(
            ("finite_search/", "experiment_ops/", "f21_", "ops_reliability/", "src/")
        )
    ]
    new_plans = {name: evaluation.make_cases(name) for name in ("QUAL", "HOLDOUT")}
    training = evaluation.training_sources()
    cases = [*training, *new_plans["QUAL"], *new_plans["HOLDOUT"]]
    if len({row["source_seed"] for row in cases}) != len(cases):
        raise Refused("calibration, qualification and test source seeds overlap")
    old = _previous()
    source_files = {
        name: (ARTIFACTS / OLD / "inputs" / name, BACKUP / OLD / "inputs" / name, value)
        for name, value in native.MODELS.items()
    }
    key = f"models/{calibration.Q_ARM}"
    if native._require(old, key)["arm"] != calibration.Q_ARM:
        raise Refused("unexpected frozen relative-value estimator")
    if collect._digest(native._require(old, "training-supervision")) != SUPERVISION_SHA:
        raise Refused("previous model supervision plan differs")
    source_files["all_roles_full.json"] = (
        previous.PRIMARY / "main" / key / "data.json",
        previous.BACKUP / "main" / key / "data.json",
        Q_SHA,
    )
    for name, (d, f, digest) in source_files.items():
        if os.path.samefile(checked(d, digest), checked(f, digest)):
            raise Refused(f"frozen model input aliases its backup: {name}")
        destination = PRIMARY / "restored-from-f" / name
        copy_verified(f, destination)
        checked(destination, digest)
    design = {
        "plans": new_plans,
        "training_sources": training,
        "folds": evaluation.make_folds(),
        "training_support": "previous all_roles_full fit support minus held-out fold",
        "paired_worlds": evaluation.REPEATS,
        "methods": evaluation.METHODS,
        "bootstrap_draws": evaluation.BOOTSTRAP_DRAWS,
        "bootstrap_seed": evaluation.BOOTSTRAP_SEED,
        "minimum_practical_effect": evaluation.MIN_EFFECT,
        "gate_quantiles": evaluation.GAP_QUANTILES,
        "gate_coverage_limits": (evaluation.MIN_CALIBRATION_RATE, evaluation.MAX_CALIBRATION_RATE),
        "source_selection": "one fixed round and focal seat per new source",
        "tied_scores": "smallest action ID within absolute tolerance 1e-12",
        "full_game_followup": False,
    }
    manifest = {
        "protocol": PROTOCOL,
        "commit": commit,
        "branch": BRANCH,
        "repository": str(ROOT),
        "primary": str(PRIMARY),
        "backup": str(MIRROR),
        "worker_module": "finite_search.midterm_role_override",
        "deadline": DEADLINE,
        "write_cutoff": "2026-11-26T19:45:00+08:00",
        "max_cpu_workers": 1,
        "torch_threads": 1,
        "optimizer_steps": 0,
        "launch_ram_bytes": 10 * native.GIB,
        "runtime_ram_bytes": 6 * native.GIB,
        "disk_reserve_bytes": 10 * native.GIB,
        "native_unit_seconds": native.MAX_SECONDS,
        "reclaim_seconds": native.RECLAIM_SECONDS,
        "assets": {
            "ppo": native.MODELS,
            "all_roles_full": Q_SHA,
            "training_supervision": SUPERVISION_SHA,
            "v1_archive": previous.V1_BINDING,
            "previous_archive": PREVIOUS_SHA,
        },
        "design_sha256": collect._digest(design),
        "design": design,
        "python": sys.version,
        "executable": sys.executable,
        "source_sha256": {
            name: sha(ROOT / name) for name in (*sources, PROMPT, SPEC, "pyproject.toml")
        },
    }
    h = native._mirror(PRIMARY, MIRROR, "control/manifest.json", manifest)
    return PRIMARY / "control/manifest.json", h, {**manifest, "binding": h}


def _bind(path: Path, digest: str) -> evaluation.Row:
    m = read(checked(path, digest))
    if (
        m["protocol"] != PROTOCOL
        or m["deadline"] != DEADLINE
        or m["repository"] != str(ROOT)
        or m["executable"] != sys.executable
        or m["design_sha256"] != collect._digest(m["design"])
    ):
        raise Refused("worker does not match the override manifest")
    checked(MIRROR / "control/manifest.json", digest)
    for name, h in m["source_sha256"].items():
        checked(ROOT / name, h)
    for name, h in {**native.MODELS, "all_roles_full.json": Q_SHA}.items():
        checked(PRIMARY / "restored-from-f" / name, h)
    return {**m, "binding": digest}


def _case(row: evaluation.Row) -> evaluation.Row:
    return {**row, "protocol": PROTOCOL, "replicates": evaluation.REPEATS}


def _gate(m: evaluation.Row) -> evaluation.Row:
    record = native._require(m, "calibration")
    if record["deployed_model_sha256"] != Q_SHA or record["fold_plan"] != m["design"]["folds"]:
        raise Refused("gate does not match the deployable estimator and registered folds")
    gate: evaluation.Row = record["outcome"]
    return gate


def _seal_parameters(m: evaluation.Row) -> evaluation.Row:
    return {
        "gate": _gate(m),
        "design_sha256": m["design_sha256"],
        "model_sha256": Q_SHA,
        "ppo_sha256": native.MODELS["s0M.pt"],
    }


def _holdout_seal(m: evaluation.Row) -> evaluation.Row:
    seal = native._require(m, SEAL_KEY)
    evaluation.verify_seal(seal, m["design"]["plans"]["HOLDOUT"], **_seal_parameters(m))
    return seal


def _source_prediction(
    m: evaluation.Row, case: evaluation.Row, root: evaluation.Row, focal: object
) -> evaluation.Row:
    scores = calibration.actor_logits(root, focal)
    model = read(checked(PRIMARY / "restored-from-f/all_roles_full.json", Q_SHA))
    q_scores = fit.score(model, _audit_blind(root), root["legal_actions"])
    row = evaluation.prediction_row(root, scores, q_scores, _gate(m))
    _, source = advice.source_record(m, case)
    if row["selected"]["ppo"] != source["actual_role_action"]:
        raise Refused("frozen PPO logits differ from the real selection at the source")
    return row


def _compute(m: evaluation.Row, stage: str, ordinal: int, lease: Deadline) -> None:
    plans = m["design"]["plans"]
    if stage == "calibrate":
        v1, old = previous._v1(), _previous()
        old_cases = [row for row in v1["plans"]["production"] if row["split"] == "TRAIN"]
        recent_cases = [advice.collection_case(c) for c in old["design"]["plans"]["TRAIN"]]
        supervision = native._require(old, "training-supervision")
        if collect._digest(supervision) != SUPERVISION_SHA:
            raise Refused("calibration supervision identity changed")
        record = calibration.calibrate(
            m,
            [(v1, old_cases, "v1_train"), (old, recent_cases, "new_train")],
            supervision,
            native._focal(m),
            lease,
        )
        native._save(m, "calibration", record, lease)
    elif stage == "seal":
        rows = [native._require(m, f"blind-predictions/{c['root_id']}") for c in plans["HOLDOUT"]]
        seal = evaluation.seal_predictions(plans["HOLDOUT"], rows, **_seal_parameters(m))
        native._save(m, SEAL_KEY, seal, lease)
        return
    elif stage == "summary":

        def load_root(case: evaluation.Row) -> evaluation.Row:
            lease.check()
            return collect.load_blind(m, _case(case))

        def load_repeat(case: evaluation.Row, repeat: int) -> evaluation.Row:
            lease.check()
            return collect.load_batch(m, _case(case), repeat)

        summary = evaluation.evaluate_holdout(
            _holdout_seal(m),
            plans["HOLDOUT"],
            **_seal_parameters(m),
            read_root=load_root,
            read_repeat=load_repeat,
        )
        native._save(m, "summary", summary, lease)
        return
    elif stage in ("qualify-interrupt", "qualify", "holdout-blind", "holdout-labels"):
        _source_stage(m, stage, ordinal, lease)
    else:
        raise Refused(f"unregistered override stage: {stage}")
    native._save(m, f"completed/{stage}/{ordinal:03d}", {"stage": stage, "ordinal": ordinal}, lease)


def _source_stage(m: evaluation.Row, stage: str, ordinal: int, lease: Deadline) -> None:
    split = "QUAL" if stage.startswith("qualify") else "HOLDOUT"
    descriptor = m["design"]["plans"][split][ordinal]
    case = _case(descriptor)
    focal = native._focal(m)
    if stage == "holdout-labels":
        seal = _holdout_seal(m)
        release = native._require(m, RELEASE_KEY)
        if (release["binding"], release["seal_sha256"]) != (m["binding"], seal["seal_sha256"]):
            raise Refused("holdout dispatch has no sealed admission for this bound study")
        root = collect.load_blind(m, case)
        row = seal["rows"][ordinal]
        if evaluation.prediction_row(root, row["ppo_scores"], row["q_scores"], _gate(m)) != row:
            raise Refused("holdout source differs from the sealed actions")
    else:
        root = collect.collect_root(m, case, focal, lease)
        row = _source_prediction(m, case, root, focal)

    actions = row["reference_actions"]
    if stage == "holdout-blind":
        native._save(m, f"blind-predictions/{case['root_id']}", row, lease)
        return
    if stage == "qualify-interrupt":
        primary_receipt = PRIMARY / "main" / collect.batch_key(case, 0) / "receipt.json"

        def interrupt(destination: Path, value: object) -> None:
            if destination == primary_receipt.resolve():
                os._exit(native.INTERRUPTED)
            publish(destination, value)

        with patch("f21_lr_retention.storage.publish", interrupt):
            collect.collect_batch(m, case, 0, focal, lease, candidates=actions)
        raise Refused("did not reach the registered repeat-publication interruption")
    for rep in range(evaluation.REPEATS):
        batch = collect.collect_batch(m, case, rep, focal, lease, candidates=actions)
        evaluation.verify_batch(descriptor, root, actions, rep, batch)
        if stage == "qualify":
            proof = collect.verify_cold(m, case, rep, lease, candidates=actions)
            native._save(m, f"qualification-cold/{case['root_id']}/{rep}", proof, lease)
    if stage == "qualify":
        native._save(m, f"qualification-predictions/{case['root_id']}", row, lease)


def _worker(path: Path, fingerprint: str, cutoff: float, stage: str, ordinal: int) -> int:
    manifest = _bind(path, fingerprint)
    watch = arm_resource_watch(cutoff)
    try:
        _compute(manifest, stage, ordinal, native.GuardedDeadline(cutoff - 35))
        return 0
    except native.CapacityPause as exc:
        print(str(exc), flush=True)
        return native.PAUSE
    finally:
        watch.set()


def _qualify(m: evaluation.Row, path: Path, digest: str) -> bool:
    if native._load(m, "qualification-pass") is not None:
        return True
    cases = m["design"]["plans"]["QUAL"]
    first = _case(cases[0])
    batch_key = collect.batch_key(first, 0)
    control = "control/qualification-interruption.json"
    if not (PRIMARY / control).exists():
        if not native._native(m, path, digest, "qualify-interrupt", 0):
            return False
        if (PRIMARY / "main" / batch_key / "receipt.json").exists():
            raise Refused("first qualification repeat was visible on D before native interruption")
        native._mirror(
            PRIMARY,
            MIRROR,
            control,
            {
                "case": first["root_id"],
                "backup_payload_sha256": native._require_backup(m, batch_key),
            },
        )
    before = read(checked(MIRROR / control, sha(PRIMARY / control)))
    if not native._stage(m, path, digest, "qualify", len(cases)):
        return False
    if before["backup_payload_sha256"] != collect._digest(collect.load_batch(m, first, 0)):
        raise Refused(
            "the recovered qualification repeat differs from the pre-interruption receipt"
        )
    branches = [
        len(native._require(m, f"qualification-predictions/{c['root_id']}")["reference_actions"])
        for c in cases
    ]
    if 2 not in branches:
        raise Refused("the independent qualification did not exercise paired candidate roles")
    native._save(
        m,
        "qualification-pass",
        {
            "status": "PASS",
            "roots": len(cases),
            "worlds": len(cases) * evaluation.REPEATS,
            "continuations": sum(branches) * evaluation.REPEATS,
            "interruption": before,
        },
        Deadline(DEADLINE, 60),
    )
    print(
        {"stage": "qualification-pass", "roots": len(cases), "candidate_counts": branches},
        flush=True,
    )
    return True


def _release(m: evaluation.Row) -> None:
    seal = _holdout_seal(m)
    release = native._load(m, RELEASE_KEY)
    if release is None:
        release = collect.load_record(m, RELEASE_KEY, from_backup=True)
        if release is None:
            if any(
                file.is_file()
                for side in (PRIMARY, MIRROR)
                for file in (side / "main/label-runs/HOLDOUT").rglob("*")
            ):
                raise Refused("holdout label files exist before admission")
            release = {
                "binding": m["binding"],
                "stage": "holdout-labels",
                "ordinal": 0,
                "seal_sha256": seal["seal_sha256"],
                "dispatched_at_ns": time.time_ns(),
            }
        native._save(m, RELEASE_KEY, release, Deadline(DEADLINE, 60))
    if (release["binding"], release["seal_sha256"]) != (m["binding"], seal["seal_sha256"]):
        raise Refused("holdout admission does not reference the frozen seal")
    m["holdout_seal_sha256"] = seal["seal_sha256"]
    print({"stage": "holdout-release", "seal_sha256": seal["seal_sha256"]}, flush=True)


def _run(commit: str) -> None:
    if time.time() >= DEADLINE:
        raise Refused("the science cutoff has passed")
    os.environ.update(
        OPENBLAS_NUM_THREADS="1",
        OMP_NUM_THREADS="1",
        MKL_NUM_THREADS="1",
        PYTHONPATH=os.pathsep.join((str(ROOT / "src"), str(ROOT))),
    )
    with controller_lock(PRIMARY / "control"):
        path, digest, m = _freeze(commit)
        register(PRIMARY / "native")
        print({"manifest": str(path), "sha256": digest, "controller_pid": os.getpid()}, flush=True)
        if not native._stage(m, path, digest, "calibrate", 1):
            return
        print({"stage": "calibrated", "gate": _gate(m)}, flush=True)
        if not _qualify(m, path, digest):
            return
        count = len(m["design"]["plans"]["HOLDOUT"])
        for stage, units in (
            ("holdout-blind", count),
            ("seal", 1),
            ("holdout-labels", count),
            ("summary", 1),
        ):
            if stage == "holdout-labels":
                _release(m)
            print({"stage": stage, "units": units}, flush=True)
            if not native._stage(m, path, digest, stage, units):
                return
        print({"stage": "complete", "summary": str(PRIMARY / "main/summary/data.json")}, flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    args = parser.add_mutually_exclusive_group(required=True)
    args.add_argument("--commit")
    args.add_argument("--worker", nargs=5)
    options = parser.parse_args()
    if options.worker:
        path, digest, cutoff, stage, index = options.worker
        return _worker(Path(path), digest, float(cutoff), stage, int(index))
    _run(options.commit)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
