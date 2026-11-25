"""Manifest-bound orchestration for MIDTERM_ROLE_Q_72_01."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from experiment_ops.core import Deadline, Refused, checked, copy_verified, publish, read, sha
from experiment_ops.native import controller_lock, register, snapshot
from f21_mixed_repair_continuation.native_bound import run

from finite_search.runtime import arm_resource_watch, resources
from finite_search.short_qualify import ARTIFACTS, BACKUP, DEADLINE, INPUTS, OLD

ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = "MIDTERM_ROLE_Q_72_01"
BRANCH = "codex/midterm-role-q-72"
FOCAL = "s0M"
SPEC = "docs/midterm-role-q-72.md"
MODELS = {name: INPUTS[f"inputs/{name}"] for name in ("ppo_config.json", f"{FOCAL}.pt")}
MAX_SECONDS = 480
RECLAIM_SECONDS = 45
GIB = 2**30
PAUSE, INTERRUPTED = 75, 77


def _git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=ROOT, encoding="utf-8").strip()


def _freeze(commit: str) -> tuple[Path, str, dict[str, Any]]:
    from finite_search.midterm_role_q_eval import audit_split, make_split

    if _git("rev-parse", "HEAD") != commit or _git("status", "--porcelain", "-uno"):
        raise Refused("execution requires the exact clean local commit")
    if _git("branch", "--show-current") != BRANCH:
        raise Refused("execution requires the dedicated development branch")
    if _git("remote", "get-url", "origin") != "https://github.com/1106266806/puerto-rico-rl.git":
        raise Refused("unexpected origin")
    _git("cat-file", "-e", f"{commit}^{{commit}}")
    sources = [
        name
        for name in _git("ls-files", "-z").strip("\0").split("\0")
        if name.endswith(".py")
        and name.startswith(
            ("finite_search/", "experiment_ops/", "f21_", "ops_reliability/", "scripts/", "src/")
        )
    ]
    plans = {
        mode: make_split(qualification=mode == "qualification")
        for mode in ("production", "qualification")
    }
    for mode, plan in plans.items():
        audit_split(plan, qualification=mode == "qualification")
    if {row["source_seed"] for row in plans["production"]} & {
        row["source_seed"] for row in plans["qualification"]
    }:
        raise Refused("qualification and production source seeds overlap")
    primary, backup = ARTIFACTS / PROTOCOL, BACKUP / PROTOCOL
    assets: dict[str, dict[str, Any]] = {}
    for name, digest in MODELS.items():
        d = checked(ARTIFACTS / OLD / "inputs" / name, digest)
        f = checked(BACKUP / OLD / "inputs" / name, digest)
        if os.path.samefile(d, f):
            raise Refused(f"model copies alias: {name}")
        assets[name] = {
            "sha256": digest,
            "bytes": d.stat().st_size,
            "primary": str(d),
            "backup": str(f),
        }
    manifest = {
        "protocol": PROTOCOL,
        "window": "20261125-20261126-cst",
        "commit": commit,
        "branch": BRANCH,
        "repository": str(ROOT),
        "primary": str(primary),
        "backup": str(backup),
        "deadline": DEADLINE,
        "write_cutoff": "2026-11-26T19:45:00+08:00",
        "report_cutoff": "2026-11-26T20:00:00+08:00",
        "launch_ram_bytes": 10 * GIB,
        "runtime_ram_bytes": 6 * GIB,
        "disk_reserve_bytes": 10 * GIB,
        "native_unit_seconds": MAX_SECONDS,
        "reclaim_seconds": RECLAIM_SECONDS,
        "focal": FOCAL,
        "max_workers": 1,
        "torch_threads": 1,
        "optimizer_steps": 0,
        "source_sha256": {name: sha(ROOT / name) for name in (*sources, SPEC, "pyproject.toml")},
        "assets": assets,
        "plans": plans,
        "split_audit": "PASS",
        "environment": {"python": sys.version, "executable": sys.executable},
    }
    path = primary / "control/manifest.json"
    fingerprint = _mirror(primary, backup, "control/manifest.json", manifest)
    for name, info in assets.items():
        digest = copy_verified(Path(info["backup"]), primary / "restored-from-f" / name)
        checked(primary / "restored-from-f" / name, digest)
    manifest["binding"] = fingerprint
    return path, fingerprint, manifest


def _mirror(primary: Path, backup: Path, rel: str, value: dict[str, Any]) -> str:
    publish(primary / rel, value)
    return copy_verified(primary / rel, backup / rel)


def _bind(path: Path, fingerprint: str) -> dict[str, Any]:
    manifest = read(checked(path, fingerprint))
    if (
        manifest["protocol"] != PROTOCOL
        or manifest["deadline"] != DEADLINE
        or manifest["repository"] != str(ROOT)
        or manifest["focal"] != FOCAL
        or manifest["environment"]["executable"] != sys.executable
    ):
        raise Refused("worker identity differs from the frozen manifest")
    checked(Path(manifest["backup"]) / "control/manifest.json", fingerprint)
    for name, digest in manifest["source_sha256"].items():
        checked(ROOT / name, digest)
    for name, digest in MODELS.items():
        checked(Path(manifest["primary"]) / "restored-from-f" / name, digest)
    manifest["binding"] = fingerprint
    return manifest


def _capacity(reserve: int) -> bool:
    return resources()["available"] >= reserve and all(
        shutil.disk_usage(drive).free >= 10 * GIB for drive in ("C:/", "D:/", "F:/")
    )


class CapacityPause(RuntimeError):
    """The next science subunit must wait for the host reserve to recover."""


class GuardedDeadline(Deadline):
    """Check the native cutoff on every call and throttle host probes."""

    def __init__(self, absolute: float) -> None:
        self.next_probe = 0.0
        super().__init__(absolute, MAX_SECONDS)

    def check(self) -> None:
        super().check()
        now = time.monotonic()
        if now >= self.next_probe:
            self.next_probe = now + 2
            if not _capacity(6 * GIB):
                raise CapacityPause("runtime RAM or disk reserve reached")


def _save(m: dict[str, Any], key: str, data: dict[str, Any], lease: Deadline) -> None:
    from finite_search.midterm_role_q_collect import save_record

    save_record(m, key, data, lease)


def _load(m: dict[str, Any], key: str) -> dict[str, Any] | None:
    from finite_search.midterm_role_q_collect import load_record

    return load_record(m, key)


def _require(m: dict[str, Any], key: str) -> dict[str, Any]:
    row = _load(m, key)
    if row is None:
        raise Refused(f"missing committed {key}")
    return row


def _baselines(m: dict[str, Any], case: dict[str, Any], focal: Any, lease: Deadline) -> None:
    from finite_search.midterm_role_q_collect import load_blind
    from finite_search.midterm_role_q_eval import predict_baselines

    key = f"baselines/{case['split']}/{case['root_id']}"
    if _load(m, key) is None:
        lease.check()
        row = predict_baselines(load_blind(m, case), focal)
        lease.check()
        _save(m, key, row, lease)


def _focal(m: dict[str, Any]) -> Any:
    from f21_recheck.science import policy

    import puerto_rico
    from finite_search.short import GAMMA

    if not Path(puerto_rico.__file__).resolve().is_relative_to(ROOT / "src"):
        raise Refused("interpreter imported the rule engine outside the frozen worktree")
    inputs = Path(m["primary"]) / "restored-from-f"
    config = read(inputs / "ppo_config.json")
    if (config["reward_type"], config["gamma"]) != ("terminal_rank", GAMMA):
        raise Refused("short critic reward or discount differs from frozen configuration")
    return policy(m, FOCAL, input_root=inputs)


def _paired_labels(m: dict[str, Any], cases: list[dict[str, Any]]) -> list[dict[str, Any]]:
    from finite_search.midterm_role_q_collect import load_batch

    fields = ("root_id", "action_id", "replicate", "rank_reward", "tie_share", "vp_margin")
    return [
        {field: row[field] for field in fields}
        for case in cases
        for rep in range(4)
        for row in load_batch(m, case, rep)["labels"]
    ]


def _compute(m: dict[str, Any], stage: str, ordinal: int, lease: Deadline) -> None:
    from finite_search import midterm_role_q_collect as collect
    from finite_search import midterm_role_q_eval as evaluate

    prod = m["plans"]["production"]
    train = [case for case in prod if case["split"] == "TRAIN"]
    holdout = [case for case in prod if case["split"] == "HOLDOUT"]
    if stage == "seal":
        training_roots = [collect.load_blind(m, case) for case in train]
        training_labels = _paired_labels(m, train)
        holdout_roots = [collect.load_blind(m, case) for case in holdout]
        baselines = [_require(m, f"baselines/HOLDOUT/{case['root_id']}") for case in holdout]
        model = evaluate.fit_model(training_roots, training_labels)
        seal = evaluate.seal_predictions(model, holdout_roots, baselines)
        _save(m, "model", model, lease)
        _save(m, "holdout-predictions", seal, lease)
        return
    if stage == "summary":
        seal = _require(m, "holdout-predictions")
        results = evaluate.evaluate_holdout(seal, _paired_labels(m, holdout))
        _save(m, "summary", results, lease)
        return
    if stage == "optional":
        from finite_search.midterm_role_q_optional import run_pair

        run_pair(m, ordinal, _require(m, "model"), _focal(m), lease)
        return
    case = {
        "qualify-interrupt": m["plans"]["qualification"],
        "qualify": m["plans"]["qualification"],
        "train": train,
        "holdout-blind": holdout,
        "holdout-labels": holdout,
    }[stage][ordinal]
    if stage == "holdout-labels":
        _require(m, "holdout-predictions")
        _require(m, "model")
    focal = _focal(m)
    collect.collect_root(m, case, focal, lease)
    if stage in {"qualify", "qualify-interrupt", "holdout-blind"}:
        _baselines(m, case, focal, lease)
    if stage == "qualify-interrupt":
        from unittest.mock import patch

        primary_receipt = Path(m["primary"]) / "main" / collect.batch_key(case, 0) / "receipt.json"

        def stop_before_pointer(destination: Path, value: Any) -> None:
            if destination == primary_receipt.resolve():
                # The real production writer has committed the F payload and receipt.
                os._exit(INTERRUPTED)
            publish(destination, value)

        with patch("f21_lr_retention.storage.publish", stop_before_pointer):
            collect.collect_batch(m, case, 0, focal, lease)
        raise Refused("qualification interruption did not reach the expected publication boundary")
    if stage != "holdout-blind":
        for rep in range(4):
            lease.check()
            collect.collect_batch(m, case, rep, focal, lease)
    if stage == "qualify":
        for rep in range(4):
            proof = collect.verify_cold(m, case, rep, lease)
            _save(m, f"qualification-cold/{case['root_id']}/{rep}", proof, lease)
        baseline = _require(m, f"baselines/{case['split']}/{case['root_id']}")
        if baseline != evaluate.predict_baselines(
            collect.load_blind(m, case, from_backup=True), focal
        ):
            raise Refused("cold replay of fixed-batch baseline changed")
    _save(
        m,
        f"completed/{stage}/{ordinal:03d}",
        {"root_id": case["root_id"], "stage": stage, "ordinal": ordinal},
        lease,
    )


def _worker(path: Path, fingerprint: str, cutoff: float, stage: str, ordinal: int) -> int:
    m = _bind(path, fingerprint)
    watch = arm_resource_watch(cutoff)
    try:
        _compute(m, stage, ordinal, GuardedDeadline(cutoff - 35))
        return 0
    except CapacityPause as exc:
        print(str(exc), flush=True)
        return PAUSE
    finally:
        watch.set()


def _event(m: dict[str, Any], name: str, value: dict[str, Any]) -> None:
    _mirror(Path(m["primary"]), Path(m["backup"]), f"control/{name}.json", value)


def _independent_exit(closed: dict[str, Any]) -> list[dict[str, Any]]:
    if not closed["all_job_processes_exited"]:
        raise Refused("native Job reported incomplete exit")
    samples = []
    for index in range(2):
        if index:
            time.sleep(0.15)
        processes, witness = snapshot()
        for item in closed["population"]:
            if processes.get(item["pid"]) == int(item["created_ticks"]):
                raise Refused(f"registered worker still active: {item['pid']}")
        samples.append(witness)
    return samples


def _admit() -> bool:
    heartbeat = 0.0
    while time.time() + MAX_SECONDS + RECLAIM_SECONDS < DEADLINE:
        if _capacity(10 * GIB):
            return True
        if time.monotonic() >= heartbeat:
            print({"waiting_for_resources": True, **resources()}, flush=True)
            heartbeat = time.monotonic() + 1800
        time.sleep(10)
    return False


def _native(m: dict[str, Any], path: Path, fingerprint: str, stage: str, ordinal: int) -> bool:
    if not _admit():
        return False
    cutoff = time.time() + MAX_SECONDS
    primary = Path(m["primary"])
    started = time.monotonic()
    key = f"{stage}-{ordinal:03d}-{time.time_ns()}"
    attempt = {"stage": stage, "ordinal": ordinal, "cutoff": cutoff}
    if stage == "holdout-labels" and "holdout_seal_sha256" in m:
        attempt["seal_sha256"] = m["holdout_seal_sha256"]
    _event(m, f"attempts/{key}", attempt)
    command = [
        sys.executable,
        "-B",
        "-u",
        "-m",
        m.get("worker_module", "finite_search.midterm_role_q"),
        "--worker",
        str(path),
        fingerprint,
        str(cutoff),
        stage,
        str(ordinal),
    ]
    result = run(command, ROOT, primary / "native", cutoff, MAX_SECONDS)
    evidence = Path(result["directory"])
    closed = read(checked(evidence / "closed.json", result["closed_sha256"]))
    result.update(
        stage=stage,
        ordinal=ordinal,
        wall_seconds=time.monotonic() - started,
        exit_witness=_independent_exit(closed),
    )
    for name in ("launch.json", "closed.json", "stdout.log", "stderr.log"):
        copy_verified(evidence / name, Path(m["backup"]) / "native" / evidence.name / name)
    _event(m, f"native/{key}", result)
    print({"phase": stage, "unit": ordinal, **result}, flush=True)
    expected = INTERRUPTED if stage == "qualify-interrupt" else 0
    if result["exit_code"] == expected:
        return True
    if result["exit_code"] == PAUSE:
        return False
    raise Refused(f"worker failed with {result['exit_code']}; evidence: {evidence}")


def _stage(m: dict[str, Any], path: Path, fingerprint: str, stage: str, count: int) -> bool:
    root = Path(m["primary"])
    for index in range(count):
        key = {"seal": "holdout-predictions", "summary": "summary"}.get(
            stage, f"completed/{stage}/{index:03d}"
        )
        if _load(m, key) is not None:
            continue
        while not _native(m, path, fingerprint, stage, index):
            if time.time() + MAX_SECONDS + RECLAIM_SECONDS >= DEADLINE:
                return False
            # Durable attempt records retain the pause count across invocations.
            attempts = list((root / "control/native").glob(f"{stage}-{index:03d}-*.json"))
            if sum(read(row)["exit_code"] == PAUSE for row in attempts) >= 10:
                raise Refused(f"capacity fault exhausted at {stage}/{index}")
        _require(m, key)
    return True


def _launch(commit: str, qualification_only: bool) -> None:
    from finite_search.midterm_role_q_collect import batch_key, load_batch

    os.environ["PYTHONPATH"] = os.pathsep.join((str(ROOT / "src"), str(ROOT)))
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    with controller_lock(ARTIFACTS / PROTOCOL / "control"):
        path, fingerprint, m = _freeze(commit)
        register(Path(m["primary"]) / "native")
        print(
            {"manifest": str(path), "sha256": fingerprint, "controller_pid": os.getpid()},
            flush=True,
        )
        qualification = m["plans"]["qualification"]
        if _load(m, "qualification-pass") is None:
            first = qualification[0]
            key = "control/qualification-interruption.json"
            p = Path(m["primary"]) / key
            if not p.exists():
                if not _native(m, path, fingerprint, "qualify-interrupt", 0):
                    return
                interrupted_key = batch_key(first, 0)
                if (Path(m["primary"]) / "main" / interrupted_key / "receipt.json").exists():
                    raise Refused("interrupted repeat already had a D publication pointer")
                paired_before = _require_backup(m, interrupted_key)
                _event(
                    m,
                    "qualification-interruption",
                    {
                        "status": "EXPECTED_NATIVE_EXIT",
                        "root_id": first["root_id"],
                        "backup_payload_sha256": paired_before,
                    },
                )
            before = read(checked(Path(m["backup"]) / key, sha(p)))["backup_payload_sha256"]
            if not _stage(m, path, fingerprint, "qualify", len(qualification)):
                return
            load_batch(m, first, 0)
            if before != sha(Path(m["primary"]) / "main" / batch_key(first, 0) / "data.json"):
                raise Refused("interrupted qualification repeat changed after resumption")
            _save(
                m,
                "qualification-pass",
                {"status": "PASS", "roots": len(qualification)},
                Deadline(DEADLINE, 60),
            )
            print({"qualification": "PASS", "roots": len(qualification)}, flush=True)
        if qualification_only:
            return
        for stage, count in (
            ("train", 48),
            ("holdout-blind", 24),
            ("seal", 1),
            ("holdout-labels", 24),
            ("summary", 1),
        ):
            print({"stage": stage, "units": count, "time": datetime.now().isoformat()}, flush=True)
            if not _stage(m, path, fingerprint, stage, count):
                return
        from finite_search.midterm_role_q_optional import finish, threshold_met

        result = _require(m, "summary")
        if threshold_met(result) and _stage(m, path, fingerprint, "optional", 16):
            finish(m, Deadline(DEADLINE, 60))


def _require_backup(m: dict[str, Any], key: str) -> str:
    from finite_search.midterm_role_q_collect import load_record

    if load_record(m, key, from_backup=True) is None:
        raise Refused(f"missing F recovery record: {key}")
    return sha(Path(m["backup"]) / "main" / key / "data.json")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--commit")
    mode.add_argument("--worker", nargs=5)
    parser.add_argument("--qualification-only", action="store_true")
    args = parser.parse_args()
    if args.worker:
        path, digest, cutoff, stage, index = args.worker
        return _worker(Path(path), digest, float(cutoff), stage, int(index))
    _launch(args.commit, args.qualification_only)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
