"""One native owner for multi-expert role-value selection, fit and blind holdout."""

from __future__ import annotations

import argparse
import os
import sys
import time
from functools import partial
from pathlib import Path
from statistics import fmean
from unittest.mock import patch

from experiment_ops.core import Deadline, Refused, checked, copy_verified, publish, read, sha
from experiment_ops.native import controller_lock, register

from finite_search import midterm_role_q as native
from finite_search import midterm_role_q_collect as collect
from finite_search import multi_expert_role_value_advice as advice
from finite_search import multi_expert_role_value_eval as evaluation
from finite_search import multi_expert_role_value_fit as fit
from finite_search.runtime import arm_resource_watch
from finite_search.short_qualify import ARTIFACTS, DEADLINE, OLD
from finite_search.short_qualify import BACKUP as ARCHIVE_BACKUP

PROTOCOL = advice.PROTOCOL
BRANCH = "codex/midterm-multi-expert-role-value"
ROOT = native.ROOT
PRIMARY = ARTIFACTS / PROTOCOL
BACKUP = ARCHIVE_BACKUP / PROTOCOL
V1_PROTOCOL = "MIDTERM_ROLE_Q_72_01"
V1_BINDING = "90417a0bccd67723cac71696b13b26e313c914503f9a015435d92e2ceed7998d"
EXPERT_ROOT = "EXPERT_POOL_P0P1_01"
TRAIN_PER_TABLE = 12
SCREEN_CHUNK = 4
SPEC = "docs/midterm-multi-expert-role-value.md"
EVAL_SPEC = "docs/midterm-multi-expert-role-value-eval.md"
SEAL_KEY = "holdout-predictions"
RELEASE_KEY = "holdout-release"


def _v1() -> advice.Row:
    d, f = ARTIFACTS / V1_PROTOCOL, ARCHIVE_BACKUP / V1_PROTOCOL
    checked(d / "control/manifest.json", V1_BINDING)
    m = read(checked(f / "control/manifest.json", V1_BINDING))
    if m["primary"] != str(d) or m["backup"] != str(f):
        raise Refused("unexpected v1 physical storage addresses")
    return {**m, "binding": V1_BINDING}


def _expert_inputs() -> advice.Row:
    older_d, older_f = ARTIFACTS / EXPERT_ROOT, ARCHIVE_BACKUP / EXPERT_ROOT
    registry = advice.registry(older_f)
    expected = {advice.REGISTRY: advice.REGISTRY_SHA, **registry["files"]}
    for name, h in expected.items():
        d, f = checked(older_d / name, h), checked(older_f / name, h)
        if os.path.samefile(d, f):
            raise Refused(f"expert asset aliases its backup: {name}")
    return {**registry, "expected": expected}


def _freeze(commit: str) -> tuple[Path, str, advice.Row]:
    if (
        native._git("rev-parse", "HEAD") != commit
        or native._git("branch", "--show-current") != BRANCH
        or native._git("status", "--porcelain", "-uno")
        or native._git("remote", "get-url", "origin")
        != "https://github.com/1106266806/puerto-rico-rl.git"
    ):
        raise Refused("exact clean local experiment commit and registered remote are required")
    native._git("cat-file", "-e", f"{commit}^{{commit}}")
    tracked = native._git("ls-files", "-z").strip("\0").split("\0")
    sources = [
        name
        for name in tracked
        if name.endswith(".py")
        and name.startswith(
            ("finite_search/", "experiment_ops/", "f21_", "ops_reliability/", "scripts/", "src/")
        )
    ]
    v1 = _v1()
    v1_train = [row for row in v1["plans"]["production"] if row["split"] == "TRAIN"]
    for case in v1_train:
        advice.source_record(v1, case)
        for repeat in range(4):
            collect.load_batch(v1, case, repeat)
    plan = evaluation.make_split(train_per_table=TRAIN_PER_TABLE)
    v1_model = evaluation.committed_files(v1, "model", ("data.json",))["data.json"]
    assets: advice.Row = {
        "expert_registry": _expert_inputs(),
        "s0M": native.MODELS,
        "v1_q": sha(v1_model),
    }
    design = {
        "methods": fit.ARMS,
        "primary_contrasts": fit.PRIMARY_CONTRASTS,
        "alpha": fit.ALPHA,
        "paired_worlds": advice.REPEATS,
        "matched_labels": fit.MATCHED_REPEATS * 2,
        "plans": plan,
        "v1_training_only": v1_train,
        "documents": {file: sha(ROOT / file) for file in (SPEC, EVAL_SPEC)},
    }
    m = {
        "commit": commit,
        "branch": BRANCH,
        "protocol": PROTOCOL,
        "repository": str(ROOT),
        "worker_module": "finite_search.multi_expert_role_value",
        "primary": str(PRIMARY),
        "backup": str(BACKUP),
        "deadline": DEADLINE,
        "write_cutoff": "2026-11-26T19:45:00+08:00",
        "design": design,
        "design_sha256": collect._digest(design),
        "assets": assets,
        "source_sha256": {
            file: sha(ROOT / file) for file in (*sources, SPEC, EVAL_SPEC, "pyproject.toml")
        },
        "python": sys.version,
        "executable": sys.executable,
        "optimizer_steps": 0,
        "max_cpu_workers": 1,
        "torch_threads": 1,
        "native_unit_seconds": native.MAX_SECONDS,
        "reclaim_seconds": native.RECLAIM_SECONDS,
    }
    h = native._mirror(PRIMARY, BACKUP, "control/manifest.json", m)
    for name, digest in native.MODELS.items():
        d_source = checked(ARTIFACTS / OLD / "inputs" / name, digest)
        f_source = checked(ARCHIVE_BACKUP / OLD / "inputs" / name, digest)
        if os.path.samefile(d_source, f_source):
            raise Refused(f"PPO asset aliases backup: {name}")
        copy_verified(f_source, PRIMARY / "restored-from-f" / name)
    copy_verified(v1_model, PRIMARY / "restored-from-f" / "v1_q.json")
    for name, digest in assets["expert_registry"]["expected"].items():
        src = checked(ARCHIVE_BACKUP / EXPERT_ROOT / name, digest)
        copy_verified(src, PRIMARY / "restored-experts" / name)
    return PRIMARY / "control/manifest.json", h, {**m, "binding": h}


def _bind(path: Path, digest: str) -> advice.Row:
    m = read(checked(path, digest))
    if (
        m["protocol"] != PROTOCOL
        or m["deadline"] != DEADLINE
        or m["repository"] != str(ROOT)
        or m["executable"] != sys.executable
        or m["design_sha256"] != collect._digest(m["design"])
    ):
        raise Refused("worker differs from frozen role-value manifest")
    checked(BACKUP / "control/manifest.json", digest)
    for file, h in m["source_sha256"].items():
        checked(ROOT / file, h)
    for name, h in m["assets"]["s0M"].items():
        checked(PRIMARY / "restored-from-f" / name, h)
    checked(PRIMARY / "restored-from-f" / "v1_q.json", m["assets"]["v1_q"])
    for file, h in m["assets"]["expert_registry"]["expected"].items():
        checked(PRIMARY / "restored-experts" / file, h)
    return {**m, "binding": digest}


def _screen(m: advice.Row, ordinal: int, lease: Deadline) -> None:
    old = _v1()
    cases = m["design"]["v1_training_only"][ordinal * SCREEN_CHUNK : (ordinal + 1) * SCREEN_CHUNK]
    for case in cases:
        key = f"screening/{case['root_id']}"
        if native._load(m, key) is not None:
            continue
        blind, source = advice.source_record(old, case)
        row = advice.recommend(
            PRIMARY / "restored-experts", case, blind, source, advice.EXPERTS, lease
        )
        cold_blind, cold_source = advice.source_record(old, case, cold=True)
        replay = advice.recommend(
            ARCHIVE_BACKUP / EXPERT_ROOT, case, cold_blind, cold_source, advice.EXPERTS, lease, True
        )
        if row != replay:
            raise Refused("training-only expert proposals did not reproduce from cold public input")
        labels = [collect.load_batch(old, case, rep)["labels"] for rep in range(4)]
        row.update(
            table_id=case["table_id"],
            train_reward_means={
                str(a): fmean(batch[i]["rank_reward"] for batch in labels)
                for i, a in enumerate(row["legal_actions"])
            },
        )
        native._save(m, key, row, lease)


def _advice(m: advice.Row, case: advice.Row, expert: str, lease: Deadline) -> advice.Row:
    key = f"advice/{case['split']}/{case['root_id']}"
    row = native._load(m, key)
    if row is None:
        blind, source = advice.source_record(m, case)
        row = advice.recommend(
            PRIMARY / "restored-experts", case, blind, source, ("E6", expert), lease
        )
        native._save(m, key, row, lease)
    return row


def _fit(m: advice.Row, lease: Deadline) -> None:
    old = _v1()
    expert = native._require(m, "expert-selection")["selected"]
    observations = []
    roots = {}
    labels = {}
    for storage, cases, origin in (
        (old, m["design"]["v1_training_only"], "v1_train"),
        (m, [advice.collection_case(c) for c in m["design"]["plans"]["TRAIN"]], "new_train"),
    ):
        for case in cases:
            lease.check()
            root = collect.load_blind(storage, case)
            root_id = root["root_id"]
            repeats = case.get("replicates", 4)
            key = f"screening/{root_id}" if origin == "v1_train" else f"advice/TRAIN/{root_id}"
            picks = native._require(m, key)["proposals"]
            observations.append(
                {"blind": root, "proposals": picks, "repeats": repeats, "origin": origin}
            )
            roots[root_id] = root
    train_plan = fit.freeze_training(observations, expert)
    native._save(m, "training-supervision", train_plan, lease)
    fit_roots = {row["root_id"] for row in train_plan["rows"]}
    for storage, cases in (
        (old, m["design"]["v1_training_only"]),
        (m, [advice.collection_case(c) for c in m["design"]["plans"]["TRAIN"]]),
    ):
        for case in cases:
            if case["root_id"] not in fit_roots:
                continue
            labels[case["root_id"]] = [
                {
                    item["action_id"]: item["rank_reward"]
                    for item in collect.load_batch(storage, case, rep)["labels"]
                }
                for rep in range(case.get("replicates", 4))
            ]
    for arm, model in fit.fit_models(train_plan, roots, labels).items():
        native._save(m, f"models/{arm}", model, lease)


def _models(m: advice.Row) -> dict[str, advice.Row]:
    return {arm: native._require(m, f"models/{arm}") for arm in fit.ARMS}


def _identities(m: advice.Row) -> dict[str, str]:
    selection = native._require(m, "expert-selection")
    return {
        "ppo": native.MODELS[f"{native.FOCAL}.pt"],
        "e6_direct": collect._digest([advice.REGISTRY_SHA, advice.ADAPTER_SHA, "E6"]),
        "expert_direct": collect._digest(
            [advice.REGISTRY_SHA, advice.ADAPTER_SHA, selection["selected"]]
        ),
        "v1_q": m["assets"]["v1_q"],
        **{arm: collect._digest(model) for arm, model in _models(m).items()},
    }


def _seal(m: advice.Row, lease: Deadline) -> None:
    cases = m["design"]["plans"]["HOLDOUT"]
    result = evaluation.seal_predictions(
        cases,
        [native._require(m, f"blind-predictions/{c['root_id']}") for c in cases],
        design_sha256=m["design_sha256"],
        identities=_identities(m),
        primary_contrasts=fit.PRIMARY_CONTRASTS,
    )
    native._save(m, SEAL_KEY, result, lease)


def _holdout_seal(m: advice.Row) -> advice.Row:
    seal = native._require(m, SEAL_KEY)
    evaluation.verify_seal(seal, m["design"]["plans"]["HOLDOUT"], m["design_sha256"])
    if seal["identities"] != _identities(m):
        raise Refused("sealed predictions and registered endpoints differ")
    return seal


def _summary(m: advice.Row, lease: Deadline) -> None:
    result = evaluation.evaluate_holdout(
        _holdout_seal(m),
        m["design"]["plans"]["HOLDOUT"],
        design_sha256=m["design_sha256"],
        read_root=lambda case: collect.load_blind(
            m, advice.collection_case(case), from_backup=True
        ),
        read_repeat=lambda case, rep: collect.load_batch(m, advice.collection_case(case), rep),
    )
    native._save(m, "summary", result, lease)


def _compute(m: advice.Row, stage: str, ordinal: int, lease: Deadline) -> None:
    plans = m["design"]["plans"]
    if stage == "screen":
        _screen(m, ordinal, lease)
    elif stage == "select":
        rows = [
            native._require(m, f"screening/{c['root_id']}") for c in m["design"]["v1_training_only"]
        ]
        native._save(m, "expert-selection", advice.select_complement(rows), lease)
    elif stage == "fit":
        _fit(m, lease)
    elif stage == "seal":
        _seal(m, lease)
        return
    elif stage == "summary":
        _summary(m, lease)
        return
    elif stage in ("qualify", "qualify-interrupt", "train", "holdout-blind", "holdout-labels"):
        split = (
            "QUAL"
            if stage in ("qualify", "qualify-interrupt")
            else "TRAIN"
            if stage == "train"
            else "HOLDOUT"
        )
        case = advice.collection_case(plans[split][ordinal])
        if stage == "holdout-labels":
            seal = _holdout_seal(m)
            release = native._require(m, RELEASE_KEY)
            if release["seal_sha256"] != seal["seal_sha256"]:
                raise Refused("holdout worker has no matching sealed admission")
        expert = native._require(m, "expert-selection")["selected"]
        focal = native._focal(m)
        root = collect.collect_root(m, case, focal, lease)
        proposals = _advice(m, case, expert, lease)["proposals"]
        if stage == "qualify-interrupt":
            primary_receipt = PRIMARY / "main" / collect.batch_key(case, 0) / "receipt.json"

            def interrupt(destination: Path, value: object) -> None:
                if destination == primary_receipt.resolve():
                    os._exit(native.INTERRUPTED)
                publish(destination, value)

            with patch("f21_lr_retention.storage.publish", interrupt):
                collect.collect_batch(m, case, 0, focal, lease)
            raise Refused("did not reach the registered repeat-publication interruption")
        if stage == "holdout-blind":
            baselines = evaluation.frozen_baselines(
                root,
                focal,
                read(PRIMARY / "restored-from-f" / "v1_q.json"),
                e6_nomination=proposals["E6"],
                expert_nomination=proposals[expert],
            )
            models = {arm: partial(fit.score, model) for arm, model in _models(m).items()}
            predicted = evaluation.prediction_row(root, baselines, models)
            if predicted["selected"]["ppo"] != proposals["ppo"]:
                raise Refused("frozen PPO logits do not choose the collected PPO action")
            native._save(m, f"blind-predictions/{case['root_id']}", predicted, lease)
        else:
            for repeat in range(advice.REPEATS):
                batch = collect.collect_batch(m, case, repeat, focal, lease)
                evaluation.verify_label_batch(plans[split][ordinal], root, batch, repeat)
                if stage == "qualify":
                    proof = collect.verify_cold(m, case, repeat, lease)
                    native._save(m, f"qualification-cold/{case['root_id']}/{repeat}", proof, lease)
            if stage == "qualify":
                blind, source = advice.source_record(m, case, cold=True)
                verified = advice.recommend(
                    ARCHIVE_BACKUP / EXPERT_ROOT, case, blind, source, ("E6", expert), lease, True
                )
                if verified["proposals"] != proposals:
                    raise Refused("F-only replay did not reproduce public role advisors")
    else:
        raise Refused(f"unregistered native role-value stage: {stage}")
    native._save(m, f"completed/{stage}/{ordinal:03d}", {"stage": stage, "ordinal": ordinal}, lease)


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


def _qualify(m: advice.Row, path: Path, h: str) -> bool:
    if native._load(m, "qualification-pass") is not None:
        return True
    cases = m["design"]["plans"]["QUAL"]
    first = advice.collection_case(cases[0])
    repeat_key = collect.batch_key(first, 0)
    control_key = "control/qualification-interruption.json"
    receipt = PRIMARY / control_key
    if not receipt.exists():
        if not native._native(m, path, h, "qualify-interrupt", 0):
            return False
        if (PRIMARY / "main" / repeat_key / "receipt.json").exists():
            raise Refused("first qualification repeat already has a D publication pointer")
        native._mirror(
            PRIMARY,
            BACKUP,
            control_key,
            {
                "status": "EXPECTED_NATIVE_EXIT",
                "case": first["root_id"],
                "backup_payload_sha256": native._require_backup(m, repeat_key),
            },
        )
    before = read(checked(BACKUP / control_key, sha(receipt)))
    if not native._stage(m, path, h, "qualify", len(cases)):
        return False
    collect.load_batch(m, first, 0)
    if before["backup_payload_sha256"] != sha(PRIMARY / "main" / repeat_key / "data.json"):
        raise Refused("interrupted F repeat changed during recovery")
    native._save(
        m,
        "qualification-pass",
        {
            "status": "PASS",
            "roots": len(cases),
            "worlds": len(cases) * advice.REPEATS,
        },
        Deadline(DEADLINE, 60),
    )
    print({"stage": "qualification-pass", "roots": len(cases)}, flush=True)
    return True


def _run(commit: str) -> None:
    if time.time() >= DEADLINE:
        raise Refused("science window has expired")
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    os.environ["PYTHONPATH"] = os.pathsep.join((str(ROOT / "src"), str(ROOT)))
    with controller_lock(PRIMARY / "control"):
        path, h, m = _freeze(commit)
        register(PRIMARY / "native")
        print({"manifest": str(path), "sha256": h, "controller_pid": os.getpid()}, flush=True)
        stages = (
            ("screen", 48 // SCREEN_CHUNK),
            ("select", 1),
            ("train", TRAIN_PER_TABLE * 4),
            ("fit", 1),
            ("holdout-blind", evaluation.HOLDOUT_PER_TABLE * 4),
            ("seal", 1),
            ("holdout-labels", evaluation.HOLDOUT_PER_TABLE * 4),
            ("summary", 1),
        )
        for stage, count in stages:
            if stage == "train" and not _qualify(m, path, h):
                return
            if stage == "holdout-labels":
                seal = _holdout_seal(m)
                if native._load(m, RELEASE_KEY) is None:
                    release = collect.load_record(m, RELEASE_KEY, from_backup=True)
                    if release is None:
                        release = evaluation.first_holdout_attempt(
                            m,
                            m["design"]["plans"]["HOLDOUT"],
                            design_sha256=m["design_sha256"],
                            seal_key=SEAL_KEY,
                        )
                    if release["seal_sha256"] != seal["seal_sha256"]:
                        raise Refused("holdout admission references a different prediction seal")
                    native._save(m, RELEASE_KEY, release, Deadline(DEADLINE, 60))
                m["holdout_seal_sha256"] = seal["seal_sha256"]
            print({"stage": stage, "units": count}, flush=True)
            if not native._stage(m, path, h, stage, count):
                return


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    arg = parser.add_mutually_exclusive_group(required=True)
    arg.add_argument("--commit")
    arg.add_argument("--worker", nargs=5)
    options = parser.parse_args()
    if options.worker:
        path, digest, cutoff, stage, index = options.worker
        return _worker(Path(path), digest, float(cutoff), stage, int(index))
    _run(options.commit)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
