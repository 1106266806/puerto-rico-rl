"""Freeze, qualify and dispatch the paired Night 01 PPO pilot on Windows."""

from __future__ import annotations

import argparse
import importlib.metadata
import json
import os
import shutil
import subprocess
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

import psutil  # noqa: E402
from experiment_ops.core import (  # noqa: E402
    Deadline,
    Refused,
    checked,
    copy_verified,
    publish,
    read,
    sha,
)
from experiment_ops.native import controller_lock, verify_exit  # noqa: E402
from f21_lr_retention import storage  # noqa: E402
from f21_lr_retention.protocol import CONFIG, PARENT, digest  # noqa: E402

from puerto_rico.rl.final_night01_contract import (  # noqa: E402
    ENGINE_VERSION,
    GAME_SEED_BASES,
    LEARNER_MICROSTEPS,
    QUALIFICATION_SEED,
    RULESET,
    SEMANTIC_LAMBDAS,
    TRAINING_SEEDS,
    UPDATES_PER_ARM,
)
from scripts.night_process import run_tree  # noqa: E402

if TYPE_CHECKING:
    from puerto_rico.rl.final_night01 import Runtime
from scripts.training_process_safety import identity as process_identity  # noqa: E402

EXPERIMENT = "FINAL_PROJECT_20261214_NIGHT01"
SOURCE = "F21_LR_RETENTION_01"
WINDOW = "20261201_NIGHT01"
PRIMARY = Path("D:/PuertoRicoArtifacts") / EXPERIMENT
BACKUP = Path("F:/puertorico/PuertoRicoArtifactBackup") / EXPERIMENT
EVIDENCE = ROOT.parent / "ppo"
ASSETS = {"f21.pt": PARENT, "ppo_config.json": CONFIG}
COMPUTE_END = datetime.fromisoformat("2026-12-02T06:30:00+08:00").timestamp()
HARD_END = datetime.fromisoformat("2026-12-02T07:00:00+08:00").timestamp()
UNIT_MAX = 180.0
QUAL_UNIT_MAX = 300.0
GIB = 1 << 30

SCIENCE: dict[str, Any] = {
    "ruleset": RULESET,
    "engine_version": ENGINE_VERSION,
    "parent_ruleset": "basic-4p-v1",
    "initialization": "identical complete F21_r0A model and Adam, new four-lane games and RNG",
    "teachers": False,
    "training_opponents": ["Strategic", "Strategic", "Strategic"],
    "learner_action_mode": "sample_masked_categorical",
    "reward": "terminal_rank",
    "clock": "only the learner's semantic engine commits, before any opponent actions",
    "semantic_gamma": 1.0,
    "internal_gamma_lambda": [1.0, 1.0],
    "semantic_lambda": SEMANTIC_LAMBDAS,
    "paired_seeds": list(TRAINING_SEEDS),
    "qualification_seed": QUALIFICATION_SEED,
    "game_seed_bases": GAME_SEED_BASES,
    "game_seed_offsets": "replicate * 400000 + lane * 100000 + local_episode",
    "seat": "(lane + local_episode) % 4",
    "updates_per_arm": UPDATES_PER_ARM,
    "learner_microsteps_per_update": LEARNER_MICROSTEPS,
    "expected_adam_steps_per_update": 16,
    "pilot": "production first pair only, integrated fixed cursor; qualification separate",
    "protection": "no holdout, human decisions, teachers or strong Evolver in training",
}


def git(*args: str) -> str:
    return subprocess.check_output(
        ["git", "-c", "core.quotepath=false", *args], cwd=ROOT, encoding="utf-8", timeout=30
    ).strip()


def source_paths() -> list[str]:
    return git(
        "ls-files",
        "src/puerto_rico",
        "experiment_ops",
        "f21_lr_retention",
        "ops_reliability",
        "scripts",
        "configs",
        "tests/training/test_final_night01_semantic_gae.py",
        "pyproject.toml",
    ).splitlines()


def runtime_identity() -> dict[str, Any]:
    return {
        "python": sys.version,
        "executable": str(Path(sys.executable).resolve()),
        "packages": {
            name: importlib.metadata.version(name) for name in ("numpy", "psutil", "torch")
        },
        "device": "cpu",
        "threads": 1,
    }


def verify_sources(m: dict[str, Any]) -> None:
    commit = m["source_commit"]
    if git("cat-file", "-t", commit) != "commit":
        raise Refused("frozen source commit unavailable")
    names = list(m["source_files"])
    # Batches avoid Windows argv limits. Git compares each effective worktree blob to the commit.
    for i in range(0, len(names), 40):
        if git("diff", "--name-only", commit, "--", *names[i : i + 40]):
            raise Refused("source differs from local Git commit")
    for name, fingerprint in m["source_files"].items():
        checked(ROOT / name, fingerprint)


def verify_inputs(m: dict[str, Any]) -> None:
    for name, fingerprint in ASSETS.items():
        a = checked(Path(m["primary_inputs"]) / name, fingerprint)
        b = checked(Path(m["backup_inputs"]) / name, fingerprint)
        if os.path.samestat(a.stat(), b.stat()):
            raise Refused("input backup aliases primary")


def freeze(path: Path) -> dict[str, Any]:
    commit = git("rev-parse", "HEAD")
    if git("branch", "--show-current") != "codex/final-rl-night01":
        raise Refused("expected the isolated development branch")
    names = source_paths()
    if not {"scripts/final_night01_ppo.py", "src/puerto_rico/rl/final_night01.py"} <= set(names):
        raise Refused("runner source must already be in the local commit")
    value = {
        "experiment": EXPERIMENT,
        "protocol": "semantic_gae_single_factor_v1",
        "window": WINDOW,
        "compute_end": COMPUTE_END,
        "hard_end": HARD_END,
        "primary": str(PRIMARY),
        "backup": str(BACKUP),
        "evidence": str(EVIDENCE),
        "primary_inputs": str(PRIMARY.parent / SOURCE / "inputs"),
        "backup_inputs": str(BACKUP.parent / SOURCE / "inputs"),
        "assets": ASSETS,
        "science": SCIENCE,
        "source_commit": commit,
        "source_files": {name: sha(ROOT / name) for name in names},
        "runtime": runtime_identity(),
    }
    value["binding"] = digest(value)
    verify_sources(value)
    verify_inputs(value)
    publish(BACKUP / "ppo_manifest.json", value)
    publish(PRIMARY / "ppo_manifest.json", value)
    publish(path, value)
    return {"status": "FROZEN", "commit": commit, "manifest": str(path), "sha256": sha(path)}


def load_manifest(path: Path, expected_sha: str | None = None) -> dict[str, Any]:
    fingerprint = expected_sha or sha(path)
    m = read(checked(path, fingerprint))
    identity = {key: value for key, value in m.items() if key != "binding"}
    if (
        digest(identity) != m["binding"]
        or m["science"] != SCIENCE
        or m["assets"] != ASSETS
        or (m["window"], m["compute_end"], m["hard_end"]) != (WINDOW, COMPUTE_END, HARD_END)
        or (m["primary"], m["backup"], m["evidence"]) != (str(PRIMARY), str(BACKUP), str(EVIDENCE))
        or m["runtime"] != runtime_identity()
    ):
        raise Refused("different protocol, runtime or original window")
    checked(BACKUP / "ppo_manifest.json", fingerprint)
    checked(PRIMARY / "ppo_manifest.json", fingerprint)
    return m


def sample_resources(starting: bool) -> dict[str, Any]:
    ram = psutil.virtual_memory().available
    reserves = {"C:/": 15, "D:/": 30, "F:/": 15}
    disk = {path: shutil.disk_usage(path).free for path in reserves}
    rss = psutil.Process().memory_info().rss
    if ram < (9 if starting else 6) * GIB or rss > 6 * GIB:
        raise Refused(f"RAM protection: available={ram}, task_rss={rss}, starting={starting}")
    if any(disk[path] < reserve * GIB for path, reserve in reserves.items()):
        raise Refused(f"disk reserve protection: free={disk}, reserves_GiB={reserves}")
    return {"ram_available_bytes": ram, "disk_free_bytes": disk, "rss_bytes": rss}


def checked_runtime(
    m: dict[str, Any], domain: str, arm: str, rep: int, state_path: Path | None
) -> Runtime:
    import torch

    from puerto_rico.rl.final_night01 import Runtime

    source = Path(m["primary_inputs"])
    if domain == "qualification":
        source = PRIMARY / "qualification" / "cold_parent_inputs"
        for name, fingerprint in ASSETS.items():
            backup = checked(Path(m["backup_inputs"]) / name, fingerprint)
            checked(source / name, copy_verified(backup, source / name))
    for name, fingerprint in ASSETS.items():
        checked(source / name, fingerprint)
    state = torch.load(state_path, map_location="cpu", weights_only=False) if state_path else None
    return Runtime(source, m["binding"], domain, arm, rep, state)


def commit_update(
    m: dict[str, Any],
    domain: str,
    label: str,
    training: Any,
    metrics: dict[str, Any],
    lease: Deadline,
    *,
    fault: bool = False,
) -> dict[str, Any]:
    import torch
    from ops_reliability.training import decoded_state, equal

    run = {**m, "domain": domain}
    base = storage.case(run, label) / "updates"
    count = training.updates
    unit = base / f"u{count:04}"
    attempt = unit / "attempts" / uuid.uuid4().hex
    attempt.mkdir(parents=True, exist_ok=False)
    state_path = attempt / "state.pt"
    data_path = attempt / "metrics.json"
    state = training.snapshot()
    torch.save(state, state_path)
    equal(decoded_state(state), decoded_state(torch.load(state_path, weights_only=False)))
    publish(data_path, {**metrics, "resources": sample_resources(False)})
    if fault:
        raise Refused("planned precommit fault after snapshot readback")
    previous = base / f"u{count - 1:04}" / "receipt.json"
    identity = {
        **training.identity,
        "case": label,
        "update": count,
        "samples": state["samples"],
        "previous_receipt": sha(previous) if count > 1 else None,
        "state_file": state_path.relative_to(unit).as_posix(),
    }
    result = storage.commit(
        run,
        unit,
        {p.relative_to(unit).as_posix(): p for p in (state_path, data_path)},
        identity,
        lease,
    )
    return {"receipt": str(unit / "receipt.json"), **result, "metrics": metrics}


def compare_continuation(m: dict[str, Any], arm: str, lease: Deadline) -> dict[str, Any]:
    import torch
    from ops_reliability.training import decoded_state, equal

    run = {**m, "domain": "qualification"}
    case = storage.case(run, arm + "-continuous") / "updates"
    unit1, unit2 = case / "u0001", case / "u0002"
    first, second = (storage.verify(run, unit) for unit in (unit1, unit2))
    state_file = first["identity"]["state_file"]
    mirror = BACKUP / unit1.relative_to(PRIMARY) / state_file
    cold = PRIMARY / "qualification" / "cold_resume_inputs" / (arm + "-u0001.pt")
    fingerprint = first["files"][state_file]
    checked(mirror, fingerprint)
    copy_verified(mirror, cold)
    training = checked_runtime(m, "qualification", arm, 0, checked(cold, fingerprint))
    result = training.train_update()
    final_state = torch.load(unit2 / second["identity"]["state_file"], weights_only=False)
    equal(decoded_state(training.snapshot()), decoded_state(final_state))
    reference = read(
        unit2 / next(name for name in second["files"] if name.endswith("metrics.json"))
    )
    for key in ("pre_gae_batch_sha256", "post_gae_sha256", "metrics", "adam_steps"):
        equal(result[key], reference[key])
    lease.check()
    proof = {
        "status": "PASS",
        "mirrored_checkpoint_sha256": fingerprint,
        "source": str(mirror),
        "restored": str(cold),
        "reference_receipt_sha256": sha(unit2 / "receipt.json"),
        **result,
    }
    for root in (BACKUP, PRIMARY, EVIDENCE):
        publish(root / "qualification" / (arm + "-resume.json"), proof)
    return proof


def worker(m: dict[str, Any], kind: str, value: str, cutoff: float) -> dict[str, Any]:
    lease = Deadline(cutoff, QUAL_UNIT_MAX)
    if kind == "timeout":
        time.sleep(60)
        raise Refused("native timeout fixture escaped its deadline")
    verify_inputs(m)
    if kind == "resume":
        return compare_continuation(m, value, lease)
    domain = "training" if kind == "train" else "qualification"
    label = value if kind == "train" else value + "-" + kind
    rep = int(value[1]) if kind == "train" else 0
    arm = value[-1]
    run = {**m, "domain": domain}
    count, prior = storage.progress(run, label)
    target = count + 1 if kind == "train" else 2 if kind == "continuous" else 1
    if count >= target or target > UPDATES_PER_ARM or (kind == "continuous" and not 0 <= count < 2):
        raise Refused("worker cursor outside registered target")
    training = checked_runtime(m, domain, arm, rep, prior)
    receipt = {}
    while training.updates < target:
        lease.check()
        sample_resources(False)
        result = training.train_update()
        lease.check()
        receipt = commit_update(m, domain, label, training, result, lease, fault=kind == "fault")
    return receipt


def run_worker(
    path: Path, kind: str, value: str, maximum: float, expected: str = "success"
) -> dict[str, Any]:
    if time.time() + maximum + 10 >= COMPUTE_END:
        raise Refused("next complete native unit and exit allowance exceed compute deadline")
    resources = sample_resources(True)
    cutoff = time.time() + maximum
    directory = EVIDENCE / "native_tasks" / f"{kind}-{value}-{uuid.uuid4().hex[:12]}"
    command = [
        sys.executable,
        "-X",
        "utf8",
        "-B",
        str(Path(__file__).resolve()),
        "_worker",
        "--manifest",
        str(path),
        "--manifest-sha",
        sha(path),
        "--kind",
        kind,
        "--value",
        value,
        "--cutoff",
        str(cutoff - 3),
        "--native-evidence",
        str(directory),
    ]
    launched = time.monotonic()
    environment = {
        "CUDA_VISIBLE_DEVICES": "",
        "OMP_NUM_THREADS": "1",
        "MKL_NUM_THREADS": "1",
        "OPENBLAS_NUM_THREADS": "1",
        "PYTHONHASHSEED": "0",
        "PYTHONNOUSERSITE": "1",
    }
    try:
        code = run_tree(command, ROOT, directory, cutoff, environment)
    except TimeoutError:
        if expected != "timeout":
            raise
        code = None
    if read(directory / "closed.json").get("all_job_processes_exited") is not True:
        raise Refused(f"native child tree not verified closed: {directory}")
    if not any((directory / "native").glob("*.json")):
        raise Refused(f"actual interpreter identity missing: {directory}")
    if expected == "success" and code != 0:
        raise Refused(f"native unit exit {code}: {directory / 'stderr.log'}")
    if expected == "fault" and (
        code == 0
        or "planned precommit fault" not in (directory / "stderr.log").read_text(encoding="utf-8")
    ):
        raise Refused(f"precommit fixture failed with an unexpected reason: {directory}")
    if expected == "timeout" and code is not None:
        raise Refused(f"timeout fixture did not require native termination: {directory}")
    return {
        "status": "PASS",
        "exit_code": code,
        "directory": str(directory),
        "wall_seconds": time.monotonic() - launched,
        "launch_sha256": sha(directory / "launch.json"),
        "closed_sha256": sha(directory / "closed.json"),
        "starting_resources": resources,
    }


def qualify(m: dict[str, Any], path: Path) -> dict[str, Any]:
    ready = EVIDENCE / "qualification" / "ready.json"
    if ready.exists():
        return qualification_receipt(m)
    run = {**m, "domain": "qualification"}
    tasks = []
    resources = sample_resources(True)
    tasks.append(run_worker(path, "timeout", "A", 8, "timeout"))
    tasks.append(run_worker(path, "fault", "A", UNIT_MAX, "fault"))
    if storage.progress(run, "A-fault")[0] or not list(
        storage.case(run, "A-fault").rglob("state.pt")
    ):
        raise Refused("precommit fault did not leave only the uncommitted attempt")
    first_batches, first_gae = {}, {}
    for arm in SEMANTIC_LAMBDAS:
        label = arm + "-continuous"
        if storage.progress(run, label)[0] < 2:
            tasks.append(run_worker(path, "continuous", arm, QUAL_UNIT_MAX))
        proof = EVIDENCE / "qualification" / (arm + "-resume.json")
        if not proof.exists():
            tasks.append(run_worker(path, "resume", arm, UNIT_MAX))
        checked(BACKUP / "qualification" / proof.name, sha(proof))
        checked(PRIMARY / "qualification" / proof.name, sha(proof))
        unit = storage.case(run, label) / "updates/u0001"
        receipt = storage.verify(run, unit)
        metrics = read(
            unit / next(name for name in receipt["files"] if name.endswith("metrics.json"))
        )
        first_batches[arm] = metrics["pre_gae_batch_sha256"]
        first_gae[arm] = metrics["post_gae_sha256"]
    if len(set(first_batches.values())) != 1 or len(set(first_gae.values())) != 2:
        raise Refused("arms must share the same first behavior batch and differ after GAE")
    result = {
        "status": "PASS",
        "binding": m["binding"],
        "first_pre_gae_sha256": first_batches,
        "first_post_gae_sha256": first_gae,
        "resources": resources,
        "native_tasks": tasks,
        "qualification_only": True,
        "production_updates": 0,
        "production_microsteps": 0,
    }
    for root in (BACKUP, PRIMARY, EVIDENCE):
        publish(root / "qualification" / "ready.json", result)
    return result


def qualification_receipt(m: dict[str, Any]) -> dict[str, Any]:
    ready = EVIDENCE / "qualification" / "ready.json"
    for root in (BACKUP, PRIMARY):
        checked(root / "qualification" / "ready.json", sha(ready))
    qualification = read(ready)
    if qualification["binding"] != m["binding"] or qualification["status"] != "PASS":
        raise Refused("successful same-source qualification required")
    return qualification


def verify_paired_start(m: dict[str, Any], rep: int) -> None:
    trace = {}
    for arm in SEMANTIC_LAMBDAS:
        unit = storage.case(m, f"s{rep}{arm}") / "updates/u0001"
        receipt = storage.verify(m, unit)
        data_file = next(name for name in receipt["files"] if name.endswith("metrics.json"))
        row = read(unit / data_file)
        trace[arm] = {
            "pre_gae_batch_sha256": row["pre_gae_batch_sha256"],
            "post_gae_sha256": row["post_gae_sha256"],
            "update_receipt_sha256": sha(unit / "receipt.json"),
        }
    if (
        trace["A"]["pre_gae_batch_sha256"] != trace["B"]["pre_gae_batch_sha256"]
        or trace["A"]["post_gae_sha256"] == trace["B"]["post_gae_sha256"]
    ):
        raise Refused(f"s{rep}: paired first behavior or GAE contract failed")
    for root in (BACKUP, PRIMARY, EVIDENCE):
        publish(root / "training" / f"paired-start-s{rep}.json", trace)


def production(m: dict[str, Any], path: Path, pilot: bool) -> dict[str, Any]:
    qualification_receipt(m)
    run = {**m, "domain": "training"}
    for update in range(1, (1 if pilot else UPDATES_PER_ARM) + 1):
        for rep in range(1 if pilot else len(TRAINING_SEEDS)):
            for arm in "AB" if (rep + update) % 2 else "BA":
                label = f"s{rep}{arm}"
                count, _ = storage.progress(run, label)
                if count >= update:
                    continue
                if count != update - 1:
                    raise Refused("paired dispatch cursor differs")
                resources = sample_resources(True)
                result = run_worker(path, "train", label, UNIT_MAX)
                if storage.progress(run, label)[0] != update:
                    raise Refused("successful native exit without committed update")
                print(
                    json.dumps({"label": label, "update": update, **result, **resources}),
                    flush=True,
                )
            if update == 1:
                verify_paired_start(run, rep)
    return status(m)


def status(m: dict[str, Any]) -> dict[str, Any]:
    run = {**m, "domain": "training"}
    rows = {}
    for rep in range(len(TRAINING_SEEDS)):
        for arm in SEMANTIC_LAMBDAS:
            label = f"s{rep}{arm}"
            count, state = storage.progress(run, label)
            receipt = state.parents[2] / "receipt.json" if state else None
            receipt_sha = sha(receipt) if receipt else None
            completed_games = 0
            if receipt:
                files = read(receipt)["files"]
                data_file = next(name for name in files if name.endswith("metrics.json"))
                data = read(checked(receipt.parent / data_file, files[data_file]))
                completed_games = data["cumulative_games_completed"]
            rows[label] = {
                "updates": count,
                "samples": count * LEARNER_MICROSTEPS,
                "completed_games": completed_games,
                "state": str(state) if state else None,
                "state_sha256": sha(state) if state else None,
                "receipt": str(receipt) if receipt else None,
                "receipt_sha256": receipt_sha,
            }
    return {
        "planned_updates": len(rows) * UPDATES_PER_ARM,
        "arms": rows,
        "committed_updates": sum(row["updates"] for row in rows.values()),
        "committed_samples": sum(row["samples"] for row in rows.values()),
        "completed_training_games": sum(row["completed_games"] for row in rows.values()),
    }


def register_worker(directory: Path) -> None:
    if directory.resolve().parent != (EVIDENCE / "native_tasks").resolve():
        raise Refused("worker is outside its native job evidence scope")
    launch = read(directory / "launch.json")
    ours = process_identity(os.getpid())
    parent = process_identity(os.getppid())
    launched = (launch["pid"], int(launch["created_ticks"]))
    ancestors = {(item.pid, item.created_ticks) for item in (ours, parent) if item is not None}
    if ours is None or launched not in ancestors:
        raise Refused("actual interpreter is outside its registered native launcher")
    publish(
        directory / "native" / f"{ours.pid}_{ours.created_ticks}.json",
        {"pid": ours.pid, "created_ticks": str(ours.created_ticks), "role": "actual_python"},
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command",
        choices=("freeze", "qualify", "pilot", "train", "status", "verify-exit", "_worker"),
    )
    parser.add_argument("--manifest", type=Path, default=EVIDENCE / "manifest.json")
    parser.add_argument("--manifest-sha")
    parser.add_argument("--kind", choices=("train", "continuous", "resume", "fault", "timeout"))
    parser.add_argument("--value")
    parser.add_argument("--cutoff", type=float)
    parser.add_argument("--native-evidence", type=Path)
    args = parser.parse_args()
    if args.command == "freeze":
        result = freeze(args.manifest)
    elif args.command == "verify-exit":
        scope = EVIDENCE / "native_tasks"
        directories = list(scope.glob("*/launch.json"))
        if not directories or any(
            not item.with_name("closed.json").is_file() for item in directories
        ):
            raise Refused("native registration missing a closure record")
        lock = EVIDENCE / "exclusive" / "controller.lock"
        result = verify_exit([scope], [{"path": str(lock), "sha256": sha(lock)}])
    else:
        m = load_manifest(args.manifest, args.manifest_sha)
        if args.command == "_worker":
            if not all(
                (args.manifest_sha, args.kind, args.value, args.cutoff, args.native_evidence)
            ):
                raise Refused("worker requires a frozen manifest and native unit cutoff")
            register_worker(args.native_evidence)
            result = worker(m, args.kind, args.value, args.cutoff)
        elif args.command == "status":
            result = status(m)
        else:
            with controller_lock(EVIDENCE / "exclusive"):
                verify_inputs(m)
                verify_sources(m)
                if args.command == "qualify":
                    result = qualify(m, args.manifest)
                else:
                    result = production(m, args.manifest, pilot=args.command == "pilot")
    print(json.dumps(result, ensure_ascii=False, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
