"""Single native owner for the nested role-value training scale experiment."""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path
from typing import Any
from unittest.mock import patch

from experiment_ops.core import Deadline, Refused, checked, copy_verified, publish, read, sha
from experiment_ops.native import controller_lock, register

from finite_search import midterm_role_data_scale_eval as evaluation
from finite_search import midterm_role_override as override
from finite_search import midterm_role_q as native
from finite_search import midterm_role_q_collect as collect
from finite_search import multi_expert_role_value as previous
from finite_search import multi_expert_role_value_advice as advice
from finite_search import multi_expert_role_value_fit as relative
from finite_search import role_data_scale_fit as fitting
from finite_search.midterm_role_q_eval import _audit_blind
from finite_search.role_override_calibrate import actor_logits
from finite_search.runtime import arm_resource_watch
from finite_search.short_qualify import ARTIFACTS, BACKUP, DEADLINE, OLD

PROTOCOL = evaluation.PROTOCOL
BRANCH = "codex/midterm-role-data-scale"
ROOT = native.ROOT
PRIMARY = ARTIFACTS / PROTOCOL
MIRROR = BACKUP / PROTOCOL
SPEC = "docs/midterm-role-data-scale-eval.md"
PROMPT = "prompts/prompt198_MIDTERM_ROLE_DATA_SCALE_EXECUTION.md"
SEAL_KEY = "holdout-predictions"
RELEASE_KEY = "holdout-release"
QUAL_REFERENCE = "qualification-reference"
REPAIR_KEY = "control/source-snapshot-repair.json"
FAULT_ROOT = "scale-train-M1-21"
FAULT_ORDINAL = 25
REPAIR_NAMESPACE = "roots-repaired"
REPAIR_FILES = (
    "finite_search/midterm_role_data_scale.py",
    "finite_search/midterm_role_q_collect.py",
)
REPAIR_DOC = "docs/midterm-role-data-scale-recovery.md"
REPAIR_TEST = "tests/operations/test_midterm_role_data_scale_snapshot.py"
FAULT_PROOF = {
    "blind.json": "6c2a282e53b8791317747b237e5ac2f198ec409d26dac0be4ddf26113999c18c",
    "source.json": "d20503a505c0aa7ae0254d7458d12b74b94f1b14426d4d798718804285e45bcc",
}
REPAIRED_BLIND_SHA = "26a5fd371e575ad9f75fb41f712438da2213f3bf6a19912148da068777323de3"


def _freeze(commit: str) -> tuple[Path, str, evaluation.Row]:
    if (
        native._git("rev-parse", "HEAD") != commit
        or native._git("branch", "--show-current") != BRANCH
        or native._git("status", "--porcelain", "-uno")
        or native._git("remote", "get-url", "origin")
        != "https://github.com/1106266806/puerto-rico-rl.git"
    ):
        raise Refused("a clean experiment commit and the registered remote are required")
    native._git("cat-file", "-e", f"{commit}^{{commit}}")
    sources = [
        filename
        for filename in native._git("ls-files", "-z").strip("\0").split("\0")
        if filename.endswith(".py")
        and filename.startswith(
            ("finite_search/", "experiment_ops/", "f21_", "ops_reliability/", "src/")
        )
    ]
    plan = evaluation.make_plan()
    evaluation.audit_plan(plan)
    if relative.ALPHA / fitting.ROOT_WEIGHT_TOTAL != evaluation.ALPHA:
        raise Refused("training arms do not use the preregistered average-loss regularization")
    old = override._previous()
    qpath = f"main/models/{fitting.FULL_ARM}/data.json"
    if override.Q_SHA != collect._digest(native._require(old, f"models/{fitting.FULL_ARM}")):
        raise Refused("old Q control does not match the immutable accepted asset")
    controls = {
        name: (ARTIFACTS / OLD / "inputs" / name, BACKUP / OLD / "inputs" / name, digest)
        for name, digest in native.MODELS.items()
    }
    controls["all_roles_full.json"] = (
        previous.PRIMARY / qpath,
        previous.BACKUP / qpath,
        override.Q_SHA,
    )
    for name, (d, f, digest) in controls.items():
        if os.path.samefile(checked(d, digest), checked(f, digest)):
            raise Refused(f"control model disk copies alias: {name}")
        target = PRIMARY / "restored-from-f" / name
        copy_verified(f, target)
        checked(target, digest)
    experts = previous._expert_inputs()
    for name, digest in experts["expected"].items():
        path = checked(BACKUP / previous.EXPERT_ROOT / name, digest)
        copy_verified(path, PRIMARY / "restored-experts" / name)
    design = {
        "plans": plan,
        "size_small": evaluation.SMALL_ROOTS,
        "size_large": evaluation.LARGE_ROOTS,
        "repeats": evaluation.REPEATS,
        "mean_loss_alpha": evaluation.ALPHA,
        "root_weight_total": fitting.ROOT_WEIGHT_TOTAL,
        "teachers": "E6 TRAIN-only coverage annotation, excluded from fitting and scoring",
        "methods": evaluation.METHODS,
        "bootstrap_draws": evaluation.BOOTSTRAP_DRAWS,
        "bootstrap_seed": evaluation.BOOTSTRAP_SEED,
        "comparison": "large-minus-small selected terminal rank reward",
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
        "worker_module": "finite_search.midterm_role_data_scale",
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
        "assets": {"ppo": native.MODELS, "old_q": override.Q_SHA, "e6_diagnostic": experts},
        "design_sha256": collect._digest(design),
        "design": design,
        "executable": sys.executable,
        "python": sys.version,
        "source_sha256": {
            name: sha(ROOT / name) for name in (*sources, SPEC, PROMPT, "pyproject.toml")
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
        raise Refused("worker does not match the frozen scale experiment")
    checked(MIRROR / "control/manifest.json", digest)
    repair_path = PRIMARY / REPAIR_KEY
    if repair_path.exists() or (MIRROR / REPAIR_KEY).exists():
        repair = read(checked(MIRROR / REPAIR_KEY, sha(repair_path)))
        if (
            repair["base_binding"] != digest
            or repair["base_commit"] != m["commit"]
            or set(repair["source_sha256"]) != set(REPAIR_FILES)
            or repair["redirect"] != {FAULT_ROOT: REPAIR_NAMESPACE}
        ):
            raise Refused("snapshot repair does not belong to this frozen source inventory")
        m["repair"] = repair
    hashes = {**m["source_sha256"], **m.get("repair", {}).get("source_sha256", {})}
    for name, h in hashes.items():
        checked(ROOT / name, h)
    for name, h in {**native.MODELS, "all_roles_full.json": override.Q_SHA}.items():
        checked(PRIMARY / "restored-from-f" / name, h)
    return {**m, "binding": digest}


def _resume_repair(commit: str) -> tuple[Path, str, evaluation.Row]:
    path = PRIMARY / "control/manifest.json"
    digest = sha(path)
    base = read(checked(MIRROR / "control/manifest.json", digest))
    changed = set(native._git("diff", "--name-only", base["commit"], commit).splitlines())
    if (
        native._git("rev-parse", "HEAD") != commit
        or native._git("branch", "--show-current") != BRANCH
        or native._git("status", "--porcelain", "-uno")
        or native._git("rev-parse", f"{commit}^") != base["commit"]
        or changed != {*REPAIR_FILES, REPAIR_DOC, REPAIR_TEST}
    ):
        raise Refused("recovery requires its clean, minimal Git commit on the frozen parent")
    idx = evaluation.SMALL_ROOTS + FAULT_ORDINAL
    case = evaluation.collection_case(base["design"]["plans"]["TRAIN"][idx])
    if case["root_id"] != FAULT_ROOT:
        raise Refused("snapshot fault does not match the reserved root")
    m = {**base, "binding": digest}
    original = collect._local_files(m, collect.root_key(case), ("blind.json", "source.json"))
    if original is None or {name: sha(file) for name, file in original.items()} != FAULT_PROOF:
        raise Refused("the immutable pre-repair source receipt differs")
    overlay = {
        "protocol": PROTOCOL,
        "base_binding": digest,
        "base_commit": base["commit"],
        "repair_commit": commit,
        "source_sha256": {name: sha(ROOT / name) for name in REPAIR_FILES},
        "repair_doc_sha256": sha(ROOT / REPAIR_DOC),
        "redirect": {FAULT_ROOT: REPAIR_NAMESPACE},
        "training_prefix_roots": idx,
        "fault_ordinal": FAULT_ORDINAL,
        "original_source_sha256": FAULT_PROOF,
        "expected_corrected_blind_sha256": REPAIRED_BLIND_SHA,
    }
    if not (PRIMARY / REPAIR_KEY).exists() and any(
        (disk / "main" / collect.batch_key(case, rep)).exists()
        for disk in (PRIMARY, MIRROR)
        for rep in range(evaluation.REPEATS)
    ):
        raise Refused("failed source already has an unauthorized pre-repair label")
    native._mirror(PRIMARY, MIRROR, REPAIR_KEY, overlay)
    return path, digest, _bind(path, digest)


def collection_case(m: evaluation.Row, descriptor: evaluation.Row) -> evaluation.Row:
    """Keep the same source and label streams for the one repaired public snapshot."""
    case = evaluation.collection_case(descriptor)
    redirect = m.get("repair", {}).get("redirect", {})
    if case["root_id"] in redirect:
        case["root_namespace"] = redirect[case["root_id"]]
    return case


def _audit_repair(m: evaluation.Row, lease: Deadline) -> None:
    prefix = m["repair"]["training_prefix_roots"]
    plans = m["design"]["plans"]
    completed = [*plans["QUAL"], *plans["TRAIN"][:prefix]]
    proofs = [collect.verify_cold(m, collection_case(m, case), 0, lease) for case in completed]
    original = evaluation.collection_case(plans["TRAIN"][prefix])
    repaired = collection_case(m, plans["TRAIN"][prefix])
    old_blind, old_source = advice.source_record(m, original, cold=True)
    root = collect.collect_root(m, repaired, native._focal(m), lease)
    evaluation._check_root(plans["TRAIN"][prefix], root)
    _, source = advice.source_record(m, repaired, cold=True)
    if (
        collect._digest(root) != REPAIRED_BLIND_SHA
        or any(root[k] != old_blind[k] for k in root if k != "context")
        or any(source[k] != old_source[k] for k in source if k != "descriptor")
    ):
        raise Refused("snapshot repair changed source gameplay, observation or seed identity")
    native._save(
        m,
        "repair-audit",
        {
            "status": "PASS",
            "previous_training_roots": prefix,
            "previous_world_0_cold_replays": proofs,
            "fault_root": FAULT_ROOT,
            "repaired_snapshot_sha256": collect._digest(root),
            "source_game_unchanged": True,
        },
        lease,
    )


def _endpoint(m: evaluation.Row, arm: str) -> evaluation.Row:
    endpoint = native._require(m, f"models/{arm}")
    if (endpoint["arm"], endpoint["model_sha256"]) != (arm, collect._digest(endpoint["model"])):
        raise Refused(f"frozen fit receipt differs: {arm}")
    return endpoint


def _fit_inventory(m: evaluation.Row) -> evaluation.Row:
    plans = m["design"]["plans"]["TRAIN"]
    fits = {arm: _endpoint(m, arm) for arm in ("small", "large")}
    inventory = {}
    for arm, limit in (("small", evaluation.SMALL_ROOTS), ("large", evaluation.LARGE_ROOTS)):
        rows = fits[arm]["sources"]
        expected = [(r["root_id"], r["source_seed"]) for r in plans[:limit]]
        if (
            [(r["root_id"], r["source_seed"]) for r in rows] != expected
            or any(len(r["label_sha256"]) != evaluation.REPEATS for r in rows)
            or fits[arm]["effective_mean_loss_alpha"] != evaluation.ALPHA
        ):
            raise Refused("trained endpoint differs from the registered source membership")
        inventory[arm] = {
            "fit_sha256": collect._digest(fits[arm]),
            "model_sha256": fits[arm]["model_sha256"],
            "train_roots": limit,
            "coverage": fits[arm]["coverage"],
        }
    if fits["small"]["sources"] != fits["large"]["sources"][: evaluation.SMALL_ROOTS]:
        raise Refused("the two training arms did not share identical small-cohort inputs")
    return {
        "protocol": PROTOCOL,
        "inventory": inventory,
        "shared_roots": evaluation.SMALL_ROOTS,
        "mean_loss_alpha": evaluation.ALPHA,
    }


def _identities(m: evaluation.Row) -> dict[str, str]:
    frozen = native._require(m, "fit-frozen")
    return {
        **{arm: frozen["inventory"][arm]["model_sha256"] for arm in ("small", "large")},
        "old_q": override.Q_SHA,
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


def _predict(
    m: evaluation.Row, root: evaluation.Row, focal: Any, *, qual: bool = False
) -> evaluation.Row:
    observation, actions = _audit_blind(root), root["legal_actions"]
    old = read(checked(PRIMARY / "restored-from-f/all_roles_full.json", override.Q_SHA))
    scores = {"old_q": relative.score(old, observation, actions), "ppo": actor_logits(root, focal)}
    if qual:
        # Before training, duplicated control score vectors exercise the production union logic.
        scores.update(small=scores["ppo"], large=scores["old_q"])
    else:
        identities = _identities(m)
        for arm in ("small", "large"):
            endpoint = _endpoint(m, arm)
            if endpoint["model_sha256"] != identities[arm]:
                raise Refused(f"holdout scoring has a different fitted endpoint: {arm}")
            scores[arm] = relative.score(endpoint["model"], observation, actions)
    return evaluation.prediction_row(root, scores)


def _training_stratum(m: evaluation.Row, case: evaluation.Row, lease: Deadline) -> None:
    key = f"training-strata/{case['root_id']}"
    if native._load(m, key) is not None:
        return
    blind, source = advice.source_record(m, case)
    path = PRIMARY / "restored-experts"
    for name, digest in m["assets"]["e6_diagnostic"]["expected"].items():
        checked(path / name, digest)
    nomination = advice.recommend(path, case, blind, source, ("E6",), lease)
    native._save(m, key, nomination, lease)


def _source_stage(m: evaluation.Row, stage: str, ordinal: int, lease: Deadline) -> None:
    plans = m["design"]["plans"]
    if stage.startswith("train"):
        index = ordinal if stage == "train-small" else evaluation.SMALL_ROOTS + ordinal
        descriptor = plans["TRAIN"][index]
    else:
        descriptor = plans["QUAL" if stage.startswith("qualify") else "HOLDOUT"][ordinal]
    case = collection_case(m, descriptor)
    focal = native._focal(m)
    if stage == "holdout-labels":
        seal = _holdout_seal(m)
        release = native._require(m, RELEASE_KEY)
        if (release["binding"], release["seal_sha256"]) != (m["binding"], seal["seal_sha256"]):
            raise Refused("holdout label unit does not have the matching sealed admission")
        root = collect.load_blind(m, case)
        row = seal["rows"][ordinal]
        if evaluation.prediction_row(root, row["scores"]) != row:
            raise Refused("sealed reference choices differ from the bound source observation")
        choices = row["reference_actions"]
    else:
        root = collect.collect_root(m, case, focal, lease)
        choices = root["legal_actions"]
    evaluation._check_root(descriptor, root)
    if stage == "holdout-blind":
        pred = _predict(m, root, focal)
        _, source = advice.source_record(m, case)
        if pred["selected"]["ppo"] != source["actual_role_action"]:
            raise Refused("blind PPO action differs from the frozen source policy")
        native._save(m, f"blind-predictions/{case['root_id']}", pred, lease)
        return
    if stage == "qualify-interrupt":
        primary_receipt = PRIMARY / "main" / collect.batch_key(case, 0) / "receipt.json"

        def interrupt(destination: Path, value: object) -> None:
            if destination == primary_receipt.resolve():
                os._exit(native.INTERRUPTED)
            publish(destination, value)

        with patch("f21_lr_retention.storage.publish", interrupt):
            collect.collect_batch(m, case, 0, focal, lease)
        raise Refused("qualification did not reach the expected interruption")
    batches = []
    for rep in range(evaluation.REPEATS):
        batch = collect.collect_batch(m, case, rep, focal, lease, candidates=choices)
        evaluation.verify_batch(descriptor, root, choices, rep, batch)
        if stage == "qualify":
            proof = collect.verify_cold(m, case, rep, lease)
            native._save(m, f"qualification-cold/{case['root_id']}/{rep}", proof, lease)
            batches.append(batch)
    if stage.startswith("train"):
        _training_stratum(m, case, lease)
    if stage == "qualify":
        prediction = _predict(m, root, focal, qual=True)
        allowed = prediction["reference_actions"]
        for rep in (0, evaluation.REPEATS - 1):
            subset = collect.collect_batch(
                m, case, rep, focal, lease, candidates=allowed, namespace=QUAL_REFERENCE
            )
            evaluation.verify_batch(descriptor, root, allowed, rep, subset)
            expected = {
                **batches[rep],
                "labels": [row for row in batches[rep]["labels"] if row["action_id"] in allowed],
            }
            if expected != subset:
                raise Refused("deduplicated scope does not reproduce the common-world branches")
            proof = collect.verify_cold(
                m, case, rep, lease, candidates=allowed, namespace=QUAL_REFERENCE
            )
            native._save(m, f"qualification-reference-cold/{case['root_id']}/{rep}", proof, lease)
        native._save(m, f"qualification-predictions/{case['root_id']}", prediction, lease)


def _compute(m: evaluation.Row, stage: str, ordinal: int, lease: Deadline) -> None:
    plans = m["design"]["plans"]
    if stage == "repair-audit":
        _audit_repair(m, lease)
    elif stage in ("fit-small", "fit-large"):
        arm = stage.removeprefix("fit-")
        limit = m["design"][f"size_{arm}"]
        cases = [collection_case(m, c) for c in plans["TRAIN"][:limit]]
        endpoint = fitting.fit_arm(m, cases, arm, lease)
        native._save(m, f"models/{arm}", endpoint, lease)
    elif stage == "freeze-fits":
        native._save(m, "fit-frozen", _fit_inventory(m), lease)
    elif stage == "seal":
        rows = [native._require(m, f"blind-predictions/{c['root_id']}") for c in plans["HOLDOUT"]]
        seal = evaluation.seal_predictions(
            plans["HOLDOUT"], rows, design_sha256=m["design_sha256"], identities=_identities(m)
        )
        native._save(m, SEAL_KEY, seal, lease)
        return
    elif stage == "summary":

        def root_reader(case: evaluation.Row) -> evaluation.Row:
            lease.check()
            return collect.load_blind(m, collection_case(m, case))

        def batch_reader(case: evaluation.Row, rep: int) -> evaluation.Row:
            lease.check()
            return collect.load_batch(m, collection_case(m, case), rep)

        summary = evaluation.evaluate_holdout(
            _holdout_seal(m),
            plans["HOLDOUT"],
            design_sha256=m["design_sha256"],
            identities=_identities(m),
            read_root=root_reader,
            read_repeat=batch_reader,
        )
        native._save(m, "summary", summary, lease)
        return
    elif stage in (
        "qualify-interrupt",
        "qualify",
        "train-small",
        "train-extra",
        "holdout-blind",
        "holdout-labels",
    ):
        _source_stage(m, stage, ordinal, lease)
    else:
        raise Refused(f"unregistered native stage: {stage}")
    native._save(m, f"completed/{stage}/{ordinal:03d}", {"stage": stage, "ordinal": ordinal}, lease)


def _worker(path: Path, binding: str, cutoff: float, stage: str, ordinal: int) -> int:
    manifest = _bind(path, binding)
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
    first = evaluation.collection_case(cases[0])
    key = collect.batch_key(first, 0)
    control = "control/qualification-interruption.json"
    if not (PRIMARY / control).exists():
        # A controller failure after the expected native exit must reuse its receipt.
        prior = [read(p) for p in (PRIMARY / "control/native").glob("qualify-interrupt-000-*.json")]
        if not any(r["exit_code"] == native.INTERRUPTED for r in prior):
            if not native._native(m, path, digest, "qualify-interrupt", 0):
                return False
        if (PRIMARY / "main" / key / "receipt.json").exists():
            raise Refused("qualification unexpectedly published the first D receipt early")
        native._mirror(
            PRIMARY,
            MIRROR,
            control,
            {"case": first["root_id"], "backup_payload_sha256": native._require_backup(m, key)},
        )
    before = read(checked(MIRROR / control, sha(PRIMARY / control)))
    if not native._stage(m, path, digest, "qualify", len(cases)):
        return False
    if before["backup_payload_sha256"] != collect._digest(collect.load_batch(m, first, 0)):
        raise Refused("qualification changed the interrupted F recovery payload")
    reference_counts = [
        len(native._require(m, f"qualification-predictions/{case['root_id']}")["reference_actions"])
        for case in cases
    ]
    if max(reference_counts) < 2:
        raise Refused("qualification did not exercise a paired reference-action subset")
    result = {
        "status": "PASS",
        "roots": len(cases),
        "worlds": len(cases) * evaluation.REPEATS,
        "reference_checks": len(cases) * 2,
        "reference_candidate_counts": reference_counts,
        "interruption": before,
    }
    native._save(m, "qualification-pass", result, Deadline(DEADLINE, 60))
    print({"stage": "qualification-pass", **result}, flush=True)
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
                raise Refused("holdout science files already exist without sealed admission")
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


def _run(commit: str, *, repairing: bool = False) -> None:
    if time.time() >= DEADLINE:
        raise Refused("the science cutoff has passed")
    os.environ.update(
        OPENBLAS_NUM_THREADS="1",
        OMP_NUM_THREADS="1",
        MKL_NUM_THREADS="1",
        PYTHONPATH=os.pathsep.join((str(ROOT / "src"), str(ROOT))),
    )
    with controller_lock(PRIMARY / "control"):
        path, digest, m = _resume_repair(commit) if repairing else _freeze(commit)
        register(PRIMARY / "native")
        print({"manifest": str(path), "sha256": digest, "controller_pid": os.getpid()}, flush=True)
        if not _qualify(m, path, digest):
            return
        if repairing and not native._stage(m, path, digest, "repair-audit", 1):
            return
        held = len(m["design"]["plans"]["HOLDOUT"])
        stages = (
            ("train-small", evaluation.SMALL_ROOTS),
            ("fit-small", 1),
            ("train-extra", evaluation.LARGE_ROOTS - evaluation.SMALL_ROOTS),
            ("fit-large", 1),
            ("freeze-fits", 1),
            ("holdout-blind", held),
            ("seal", 1),
            ("holdout-labels", held),
            ("summary", 1),
        )
        for stage, count in stages:
            if stage == "holdout-labels":
                _release(m)
            print({"stage": stage, "units": count}, flush=True)
            if not native._stage(m, path, digest, stage, count):
                return
        print({"stage": "complete", "summary": str(PRIMARY / "main/summary/data.json")}, flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--commit")
    mode.add_argument("--resume-repair")
    mode.add_argument("--worker", nargs=5)
    args = parser.parse_args()
    if args.worker:
        path, digest, cutoff, stage, ordinal = args.worker
        return _worker(Path(path), digest, float(cutoff), stage, int(ordinal))
    _run(args.resume_repair or args.commit, repairing=args.resume_repair is not None)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
