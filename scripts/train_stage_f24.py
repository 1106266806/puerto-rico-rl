"""F24 bounded six-run PPO controller for a fixed frozen-opponent curriculum."""

from __future__ import annotations

import argparse
import ctypes
import dataclasses
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import traceback
import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from ctypes import wintypes
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
for entry in (ROOT / "src", ROOT):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from puerto_rico.rl.ppo import (  # noqa: E402
    PPOConfig,
    build_policy,
    configure_torch_threads,
    load_checkpoint,
    require_torch,
    save_checkpoint,
    seed_everything,
)
from puerto_rico.rl.stage_f4 import (  # noqa: E402
    F4PPORollout,
    f4_compositions_from_config,
    restore_f4_rng_state,
    validate_f4_sample_floors,
    verify_frozen_opponents,
)
from scripts import evaluate_stage_f23 as f23  # noqa: E402
from scripts import train_stage_f21 as f21_train  # noqa: E402
from scripts.stage_f20 import (  # noqa: E402
    F20PPOUpdater,
    RoleSidecar,
    atomic_json,
    collector_decision_deadline,
    file_sha256,
    progression_intersects,
    restore_opponents,
    snapshot_opponents,
)
from scripts.stage_f21 import (  # noqa: E402
    NeedsHandoff,
    ProtocolViolation,
    WorkerJob,
    check_deadline,
    read_json,
    sha256_json,
    supervise_workers,
)
from scripts.stage_f24 import (  # noqa: E402
    B_EXPECTED_SAMPLES,
    B_FLOORS,
    B_TARGET_MIX,
    PARENT_GLOBAL_STEPS,
    PARENT_SHA256,
    PILOT_SAMPLES,
    PROTOCOL,
    SAMPLES_PER_UPDATE,
    F24PPORollout,
    GenerationStore,
    RecoveryIdentity,
    choose_budget,
    initial_clock,
    next_barrier,
    validate_b_curriculum,
)
from scripts.train_stage_f11 import _load_frozen_policies  # noqa: E402

RUN_ROOT = ROOT / "runs/ppo_baseline/stage_f24_frozen_pool_curriculum_v3"
LEGACY_ROOT = ROOT / "runs/ppo_baseline/stage_f24_frozen_pool_curriculum"
LEGACY_PROTOCOL = "stage_f24_frozen_pool_curriculum_v1"
V2_ROOT = ROOT / "runs/ppo_baseline/stage_f24_frozen_pool_curriculum_v2"
V2_PROTOCOL = "stage_f24_frozen_pool_curriculum_v2"
V2_SOURCE_COMMIT = "16e9701769f27c2500ffb75f312e8c4cf624594d"
V2_WAVE_STEM = "wave_000016384_s0A_s0B_s1A_s1B"
V2_EVIDENCE_SHA256 = {
    "manifest.json": "27AC62D2588FA66961E306FE0F74BA86CED1BEF641FD12E1A7A2D06B5DE1EAB4",
    "final.json": "347027AB76BA3896EC3F39919A47378EF1FC7914A4A0FF0FF89C2DFF90F91907",
    "input_manifest.json": "6439B4801E3332F644FB9C65AC7A30D9A6D2B4975A50BF781144A28F3651803F",
    "source_manifest.json": "0E3FFEE860E0EFD15B0387A621AD5AD3CEF35072CA86F882DB4DA449FE6BD6EB",
    "seed_manifest.json": "73797E38D9BD65371D5183D379D38004739BAB277AACED2B0E67A29479ACDFE7",
    "pilot_spec.json": "0B8F3BFD4A8984D69F8C7C77F80EAFF4F912CC7C3BD4E5AC8E4545CE67C0DECC",
    "PREPARATION_READY.json": "A8FF69BFBA618040F6AA7B990691536408D01A8BBCB28FE8E50272659078ED0B",
    "pilot/s0_initial.json": "533232D440BBB5E362DD658AA928D4449EE0479A27F0CB3631E0416C88723512",
    "pilot/s1_initial.json": "533232D440BBB5E362DD658AA928D4449EE0479A27F0CB3631E0416C88723512",
    f"pilot/{V2_WAVE_STEM}.json": (
        "2030865226D32FBE2872256E3A378D08168EB97186CAA54D6814BDD128DADDA2"
    ),
    f"pilot/{V2_WAVE_STEM}.events.json": (
        "771E8EFC2901DA9E1AF1A65A4D4B98E361D3550EDB7B9E2460FED2DA6AAADBFA"
    ),
    "watchdog_cleanup.json": "E4F615211B2591D10585B0E6C65E06624410EDBB1B437B57AE3A8C8F12190CC0",
}
PARENT = ROOT / "runs/ppo_baseline/stage_f21_role_exploration_v3/formal/r0A/milestone_001048576.pt"
RUN_IDS = ("s0A", "s0B", "s1A", "s1B", "s2A", "s2B")
WAVES = (("s0A", "s0B", "s1A", "s1B"), ("s2A", "s2B"))
SEGMENT_SAMPLES = 65_536
SEED_STRIDE = 1_000_003
INSTRUMENT_BASE = 960_000_041
INSTRUMENT_COUNT = 8196
SOURCE_FILES = (
    "scripts/stage_f24.py",
    "scripts/train_stage_f24.py",
    "scripts/evaluate_stage_f24.py",
    "tests/training/test_stage_f24_training.py",
    "tests/training/test_stage_f24_evaluation.py",
    "docs/stage-f24-frozen-pool-curriculum.md",
    "configs/ppo_stage_c.json",
    "configs/ppo_stage_f4_targeted_mixed_table.json",
    "pyproject.toml",
)


class _ProcessEntry(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", wintypes.LONG),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", wintypes.WCHAR * 260),
    ]


def process_start(pid: int) -> float | None:
    """Return a Windows PID's creation time, or None if it cannot be verified."""
    kernel = ctypes.windll.kernel32
    kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.GetProcessTimes.argtypes = (
        wintypes.HANDLE,
        ctypes.POINTER(wintypes.FILETIME),
        ctypes.POINTER(wintypes.FILETIME),
        ctypes.POINTER(wintypes.FILETIME),
        ctypes.POINTER(wintypes.FILETIME),
    )
    kernel.GetProcessTimes.restype = wintypes.BOOL
    handle = kernel.OpenProcess(0x1000, False, pid)
    if not handle:
        return None
    created = wintypes.FILETIME()
    exited = wintypes.FILETIME()
    kernel_time = wintypes.FILETIME()
    user_time = wintypes.FILETIME()
    try:
        if not kernel.GetProcessTimes(
            handle,
            ctypes.byref(created),
            ctypes.byref(exited),
            ctypes.byref(kernel_time),
            ctypes.byref(user_time),
        ):
            return None
        ticks = (int(created.dwHighDateTime) << 32) | int(created.dwLowDateTime)
        return ticks / 10_000_000 - 11_644_473_600
    finally:
        kernel.CloseHandle(handle)


def process_running(pid: int, created_at: float) -> bool:
    """Check both Windows creation identity and its signaled exit state."""
    actual = process_start(pid)
    if actual is None or abs(actual - created_at) >= 0.01:
        return False
    kernel = ctypes.windll.kernel32
    kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel.OpenProcess.restype = wintypes.HANDLE
    handle = kernel.OpenProcess(0x100000 | 0x1000, False, pid)
    if not handle:
        return False
    try:
        kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
        kernel.WaitForSingleObject.restype = wintypes.DWORD
        return bool(kernel.WaitForSingleObject(handle, 0) == 0x102)  # WAIT_TIMEOUT
    finally:
        kernel.CloseHandle(handle)


def process_children(parent_pid: int) -> set[int]:
    """Enumerate descendants via Toolhelp without selecting unrelated processes."""
    kernel = ctypes.windll.kernel32
    kernel.CreateToolhelp32Snapshot.argtypes = (wintypes.DWORD, wintypes.DWORD)
    kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel.Process32FirstW.argtypes = (wintypes.HANDLE, ctypes.POINTER(_ProcessEntry))
    kernel.Process32NextW.argtypes = (wintypes.HANDLE, ctypes.POINTER(_ProcessEntry))
    snapshot = kernel.CreateToolhelp32Snapshot(0x00000002, 0)
    if snapshot == ctypes.c_void_p(-1).value:
        raise OSError("F24 process snapshot failed")
    parents: dict[int, int] = {}
    try:
        row = _ProcessEntry()
        row.dwSize = ctypes.sizeof(row)
        if kernel.Process32FirstW(snapshot, ctypes.byref(row)):
            while True:
                parents[int(row.th32ProcessID)] = int(row.th32ParentProcessID)
                if not kernel.Process32NextW(snapshot, ctypes.byref(row)):
                    break
    finally:
        kernel.CloseHandle(snapshot)
    found: set[int] = set()
    frontier = {parent_pid}
    while frontier:
        next_level = {
            pid for pid, parent in parents.items() if parent in frontier and pid not in found
        }
        found.update(next_level)
        frontier = next_level
    return found


def terminate_registered(pid: int, created_at: float, deadline_at: float | None = None) -> bool:
    if pid == os.getpid() or not process_running(pid, created_at):
        return False
    kernel = ctypes.windll.kernel32
    handle = kernel.OpenProcess(0x1000 | 0x0001 | 0x00100000, False, pid)
    if not handle:
        return False
    try:
        kernel.TerminateProcess.argtypes = (wintypes.HANDLE, wintypes.UINT)
        kernel.TerminateProcess.restype = wintypes.BOOL
        kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
        kernel.WaitForSingleObject.restype = wintypes.DWORD
        kernel.TerminateProcess(handle, 1)
        remaining_ms = (
            5000
            if deadline_at is None
            else max(0, min(5000, int((deadline_at - time.time()) * 1000)))
        )
        kernel.WaitForSingleObject(handle, remaining_ms)
    finally:
        kernel.CloseHandle(handle)
    return not process_running(pid, created_at)


def utc_now(stamp: float | None = None) -> str:
    return datetime.fromtimestamp(time.time() if stamp is None else stamp, UTC).isoformat()


def validate_manifest(root: Path = RUN_ROOT) -> dict[str, Any]:
    value = read_json(root / "manifest.json")
    clock = initial_clock(float(value["started_at"]))
    if (
        value.get("protocol") != PROTOCOL
        or value.get("run_kind") not in {"EXPERIMENT", "INSTRUMENT"}
        or value.get("workers") != 4
        or value.get("torch_threads") != 1
        or any(float(value[key]) != expected for key, expected in clock.items())
    ):
        raise ProtocolViolation("F24 existing manifest identity or clock changed")
    return value


@contextmanager
def exclusive_controller_lock(root: Path) -> Iterator[None]:
    path = root / "controller.lock"
    created = time.time()
    identity = {
        "pid": os.getpid(),
        "created_at": process_start(os.getpid()),
        "locked_at": created,
    }
    if identity["created_at"] is None:
        raise NeedsHandoff("F24 own process creation time cannot be verified")
    try:
        with path.open("x", encoding="utf-8") as stream:
            json.dump(identity, stream)
            stream.flush()
            os.fsync(stream.fileno())
    except FileExistsError as error:
        old = read_json(path)
        actual = process_start(int(old["pid"]))
        same = actual is not None and abs(actual - float(old["created_at"])) < 0.01
        if same:
            raise NeedsHandoff("F24 controller lock remains occupied or unverified") from error
        raise NeedsHandoff("F24 stale lock requires documented recovery") from error
    try:
        yield
    finally:
        if path.exists() and read_json(path) == identity:
            path.unlink()


def verify_inputs() -> tuple[dict[str, Any], PPOConfig, int]:
    if file_sha256(PARENT) != PARENT_SHA256:
        raise ProtocolViolation("F24 parent checkpoint hash differs")
    endpoints_path = f21_train.RUN_ROOT / "endpoint_models.json"
    endpoints = read_json(endpoints_path)
    for name in ("r0A", "r1A", "r2A"):
        item = endpoints[name]
        if (
            file_sha256(Path(item["path"])) != item["sha256"]
            or item["added_samples"] != 1_048_576
            or item["updates"] != 512
            or item["sample_floors"]["status"] != "PASS"
        ):
            raise ProtocolViolation(f"F24 frozen endpoint identity differs: {name}")
    if endpoints["r0A"]["sha256"] != PARENT_SHA256:
        raise ProtocolViolation("F24 parent differs from endpoint index")
    final = read_json(f23.RUN_ROOT / "final.json")
    if (
        final.get("status") != "COMPLETE"
        or final.get("learning_evidence_status") != "ROBUSTNESS_PASS"
    ):
        raise ProtocolViolation("F23 v2 source result is not accepted")
    _contract, source, config, _d0 = f21_train.inputs()
    verified = verify_frozen_opponents(source, ROOT)
    if verified["status"] != "PASS":
        raise ProtocolViolation("F24 F4 opponent registry differs")
    payload = require_torch().load(PARENT, map_location="cpu", weights_only=False)
    if int(payload["global_env_steps"]) != PARENT_GLOBAL_STEPS:
        raise ProtocolViolation("F24 parent global step differs")
    parent_updates = int(payload["update_count"])
    if parent_updates <= 0:
        raise ProtocolViolation("F24 parent update counter invalid")
    evidence = {
        "protocol": PROTOCOL,
        "parent": {"path": str(PARENT), "sha256": PARENT_SHA256, "updates": parent_updates},
        "endpoint_index": {"path": str(endpoints_path), "sha256": file_sha256(endpoints_path)},
        "f23_final": {
            "path": str(f23.RUN_ROOT / "final.json"),
            "sha256": file_sha256(f23.RUN_ROOT / "final.json"),
        },
        "f23_seed_manifest": {
            "path": str(f23.RUN_ROOT / "seed_manifest.json"),
            "sha256": file_sha256(f23.RUN_ROOT / "seed_manifest.json"),
        },
        "ppo_config_sha256": file_sha256(ROOT / "configs/ppo_stage_c.json"),
        "f4_config_sha256": file_sha256(ROOT / "configs/ppo_stage_f4_targeted_mixed_table.json"),
        "opponent_registry_hash": verified["registry"]["registry_hash"],
    }
    return evidence, config, parent_updates


def source_identity() -> dict[str, Any]:
    import torch

    f23.verify_source(f23.RUN_ROOT)
    files = {name: file_sha256(ROOT / name) for name in SOURCE_FILES}
    files["AGENTS.md"] = file_sha256(ROOT / "AGENTS.md")
    files["docs/training-standard.md"] = file_sha256(ROOT / "docs/training-standard.md")
    files.update(
        {
            path.relative_to(ROOT).as_posix(): file_sha256(path)
            for path in (ROOT / "src/puerto_rico").rglob("*.py")
        }
    )
    files.update(
        {
            path.relative_to(ROOT).as_posix(): file_sha256(path)
            for path in (ROOT / "scripts").glob("*.py")
        }
    )
    return {
        "protocol": PROTOCOL,
        "files": dict(sorted(files.items())),
        "f23_source_sha256": file_sha256(f23.RUN_ROOT / "source_manifest.json"),
        "runtime": {
            "python": sys.version,
            "numpy": np.__version__,
            "torch": str(torch.__version__),
        },
    }


def verify_source(root: Path) -> str:
    path = root / "source_manifest.json"
    if read_json(path) != source_identity():
        raise ProtocolViolation("F24 frozen execution source differs")
    return file_sha256(path)


def write_once(path: Path, value: dict[str, Any]) -> None:
    """Publish complete immutable JSON without replacing another writer's result."""
    from scripts.evaluate_stage_f23 import (
        canonical_json_bytes,
        first_json_difference,
        normalize_json,
    )

    expected = canonical_json_bytes(value)

    def verify_existing() -> None:
        actual = read_json(path)
        if canonical_json_bytes(actual) != expected:
            difference = first_json_difference(normalize_json(actual), normalize_json(value))
            raise ProtocolViolation(f"frozen artifact differs: {path}; {difference}")

    if path.exists():
        verify_existing()
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    # Each writer owns its temporary file. A hard link atomically publishes a
    # complete file only when the destination does not exist, including on NTFS.
    with tempfile.NamedTemporaryFile(
        mode="wb", dir=path.parent, prefix=f".{path.name}.", suffix=".tmp", delete=False
    ) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(expected)
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            stream.close()
            temporary.unlink(missing_ok=True)
            raise
    try:
        if temporary.read_bytes() != expected:
            raise ProtocolViolation("F24 JSON readback differs")
        try:
            os.link(temporary, path)
        except FileExistsError:
            # Another writer won publication; only equivalent content is valid.
            pass
        verify_existing()
    finally:
        temporary.unlink(missing_ok=True)


def freeze_input_and_source(root: Path) -> tuple[str, str]:
    inputs, _config, _updates = verify_inputs()
    write_once(root / "input_manifest.json", inputs)
    write_once(root / "source_manifest.json", source_identity())
    return file_sha256(root / "input_manifest.json"), verify_source(root)


def verify_v2_seed_evidence(root: Path = V2_ROOT) -> dict[str, Any]:
    """Verify the failed v2 run and conservatively reserve every namespace."""
    for name, expected in V2_EVIDENCE_SHA256.items():
        if file_sha256(root / name) != expected:
            raise ProtocolViolation(f"F24 v2 historical artifact changed: {name}")
    manifest = read_json(root / "manifest.json")
    final = read_json(root / "final.json")
    seeds = read_json(root / "seed_manifest.json")
    ready = read_json(root / "PREPARATION_READY.json")
    pilot = read_json(root / "pilot_spec.json")
    wave = read_json(root / "pilot" / f"{V2_WAVE_STEM}.json")
    cleanup = read_json(root / "watchdog_cleanup.json")
    if (
        manifest.get("protocol") != V2_PROTOCOL
        or manifest.get("run_kind") != "EXPERIMENT"
        or manifest.get("training_started") is not False
        or final.get("protocol") != V2_PROTOCOL
        or final.get("status") != "INVALID"
        or final.get("started_at") != manifest.get("started_at")
        or seeds.get("protocol") != V2_PROTOCOL
        or ready.get("status") != "PASS"
        or pilot.get("run_kind") != "PILOT"
        or wave.get("status") != "STARTED"
        or wave.get("run_ids") != ["s0A", "s0B", "s1A", "s1B"]
        or cleanup.get("survivors") != {}
        or (root / "controller.lock").exists()
    ):
        raise ProtocolViolation("F24 v2 termination or initialization evidence differs")
    for name, key in (
        ("source_manifest.json", "source_hash"),
        ("input_manifest.json", "input_hash"),
        ("seed_manifest.json", "seed_hash"),
    ):
        if ready.get(key) != file_sha256(root / name) or pilot.get(key) != ready[key]:
            raise ProtocolViolation(f"F24 v2 frozen {name} identity differs")
    source = read_json(root / "source_manifest.json")
    backup = read_json(root / "local_backup.json")
    if (
        source.get("protocol") != V2_PROTOCOL
        or backup.get("local_commit") != V2_SOURCE_COMMIT
        or set(source.get("files", {})) != set(source_identity()["files"])
    ):
        raise ProtocolViolation("F24 v2 historical source identity differs")
    for name, expected in source["files"].items():
        if (ROOT / name).exists() and file_sha256(ROOT / name) == expected:
            continue
        old = subprocess.run(
            ["git", "show", f"{V2_SOURCE_COMMIT}:{name}"],
            cwd=ROOT,
            capture_output=True,
            timeout=30,
            check=True,
        ).stdout
        if hashlib.sha256(old).hexdigest().upper() != expected:
            raise ProtocolViolation(f"F24 v2 committed source changed: {name}")
    if (
        any(root.rglob("latest.json"))
        or any(root.rglob("*.pt"))
        or any(
            (root / name).exists()
            for name in (
                "budget.json",
                "frozen_plan.json",
                "READY_FOR_FORMAL.json",
                "endpoint_models.json",
            )
        )
    ):
        raise ProtocolViolation("F24 v2 unexpectedly contains a committed update")
    names = {
        *(f"TRAIN_s{i}" for i in range(3)),
        *(f"PILOT_s{i}" for i in range(3)),
        "CALIBRATION",
        "EVALUATION",
    }
    if set(seeds.get("namespaces", {})) != names:
        raise ProtocolViolation("F24 v2 reserved namespace set differs")
    for name, spec in seeds["namespaces"].items():
        count = (
            262_148
            if name.startswith("TRAIN_s")
            else (16_388 if name.startswith("PILOT_s") else (6 if name == "CALIBRATION" else 24))
        )
        stride = SEED_STRIDE if name.startswith(("TRAIN_s", "PILOT_s")) else 1
        if (int(spec["count"]), int(spec["stride"])) != (count, stride):
            raise ProtocolViolation(f"F24 v2 reserved namespace shape differs: {name}")
    return {
        "seed_sha256": file_sha256(root / "seed_manifest.json"),
        "source_sha256": file_sha256(root / "source_manifest.json"),
        "namespaces": seeds["namespaces"],
        "initialization_started": True,
        "initialization_episode_cursor": None,
        "committed_training_samples": 0,
        "reservation_class": "reserved_entirely; initialization_upper_bound_unknown",
    }


def allocate_seeds(root: Path) -> dict[str, Any]:
    saved = root / "seed_manifest.json"
    progressions, values, provenance = f23._progressions_and_values()
    prior = read_json(f23.RUN_ROOT / "seed_manifest.json")
    if prior.get("protocol") != f23.PROTOCOL:
        raise ProtocolViolation("F23 seed source identity differs")
    for name, count in (("CALIBRATION", 6), ("CONFIRM", 192)):
        item = prior["namespaces"][name]
        triple = (int(item["base"]), int(item["stride"]), int(item["count"]))
        if triple[1:] != (1, count):
            raise ProtocolViolation("F23 seed namespace count differs")
        progressions.append(triple)
    old_manifest = read_json(LEGACY_ROOT / "manifest.json")
    old_final = read_json(LEGACY_ROOT / "final.json")
    old_seed_path = LEGACY_ROOT / "seed_manifest.json"
    old_seeds = read_json(old_seed_path)
    if (
        old_manifest.get("protocol") != LEGACY_PROTOCOL
        or old_final.get("protocol") != LEGACY_PROTOCOL
        or old_final.get("status") != "NEEDS_HANDOFF"
        or old_final.get("pilot_started") is not False
        or old_final.get("formal_training_started") is not False
        or old_final.get("seed_manifest_sha256") != file_sha256(old_seed_path)
        or old_seeds.get("protocol") != LEGACY_PROTOCOL
    ):
        raise ProtocolViolation("F24 v1 seed reservation evidence differs")
    expected_old_names = {
        *(f"TRAIN_s{i}" for i in range(3)),
        *(f"PILOT_s{i}" for i in range(3)),
        "CALIBRATION",
        "EVALUATION",
    }
    if set(old_seeds.get("namespaces", {})) != expected_old_names:
        raise ProtocolViolation("F24 v1 reserved namespace set differs")
    for old_name, old_spec in old_seeds["namespaces"].items():
        expected_count = (
            262_148
            if old_name.startswith("TRAIN_s")
            else (
                16_388
                if old_name.startswith("PILOT_s")
                else (6 if old_name == "CALIBRATION" else 24)
            )
        )
        expected_stride = SEED_STRIDE if old_name.startswith(("TRAIN_s", "PILOT_s")) else 1
        if (int(old_spec["count"]), int(old_spec["stride"])) != (expected_count, expected_stride):
            raise ProtocolViolation("F24 v1 reserved seed shape differs")
        progressions.append((int(old_spec["base"]), expected_stride, expected_count))
    v2 = verify_v2_seed_evidence()
    for spec in v2["namespaces"].values():
        progressions.append((int(spec["base"]), int(spec["stride"]), int(spec["count"])))
    progressions.append((INSTRUMENT_BASE, SEED_STRIDE, INSTRUMENT_COUNT))
    specs = [
        *((f"TRAIN_s{i}", 262_144 + 4, SEED_STRIDE) for i in range(3)),
        *((f"PILOT_s{i}", PILOT_SAMPLES + 4, SEED_STRIDE) for i in range(3)),
        ("CALIBRATION", 6, 1),
        ("EVALUATION", 24, 1),
    ]
    allocated: dict[str, dict[str, int]] = {}
    for name, count, stride in specs:
        for base in range(300_000_000, 300_010_000):
            triple = (base, stride, count)
            if any(progression_intersects(*triple, *old) for old in progressions):
                continue
            if any(
                value >= base and (value - base) % stride == 0 and (value - base) // stride < count
                for value in values
            ):
                continue
            allocated[name] = {"base": base, "stride": stride, "count": count}
            progressions.append(triple)
            break
        else:
            raise ProtocolViolation(f"F24 seed namespace exhausted: {name}")
    result = {
        "protocol": PROTOCOL,
        "namespaces": allocated,
        "provenance": {
            **provenance,
            "f23_seed_sha256": file_sha256(f23.RUN_ROOT / "seed_manifest.json"),
            "f24_v1_seed_sha256": file_sha256(old_seed_path),
            "f24_v1_reservations_used": False,
            "f24_v2": v2,
            "instrument_reservation": [INSTRUMENT_BASE, SEED_STRIDE, INSTRUMENT_COUNT],
        },
    }
    write_once(saved, result)
    return result


def recovery_identity(root: Path, run_id: str, kind: str) -> RecoveryIdentity:
    manifest = validate_manifest(root)
    if kind not in {"PILOT", "FORMAL", "INSTRUMENT"} or run_id not in RUN_IDS:
        raise ProtocolViolation("F24 runtime kind or run differs")
    plan_name = {
        "PILOT": "pilot_spec.json",
        "FORMAL": "frozen_plan.json",
        "INSTRUMENT": "instrument_spec.json",
    }[kind]
    plan = read_json(root / plan_name)
    target = int(plan["target_samples"])
    if kind == "PILOT" and target != PILOT_SAMPLES:
        raise ProtocolViolation("F24 pilot target differs")
    if kind == "FORMAL" and target not in (131_072, 262_144):
        raise ProtocolViolation("F24 formal target differs")
    if kind == "INSTRUMENT" and (
        manifest["run_kind"] != "INSTRUMENT" or target <= 0 or target % SAMPLES_PER_UPDATE
    ):
        raise ProtocolViolation("F24 instrument identity differs")
    if kind != "INSTRUMENT" and manifest["run_kind"] != "EXPERIMENT":
        raise ProtocolViolation("F24 instrument cannot enter experiment")
    seeds = read_json(root / "seed_manifest.json")["namespaces"]
    name = f"{'PILOT' if kind == 'PILOT' else 'TRAIN'}_s{run_id[1]}"
    seed = INSTRUMENT_BASE if kind == "INSTRUMENT" else int(seeds[name]["base"])
    _inputs, _config, parent_updates = verify_inputs()
    arm = run_id[-1]
    curriculum = (
        {"arm": "A", "source": "frozen_F4"}
        if arm == "A"
        else {
            "arm": "B",
            "targets": B_TARGET_MIX,
            "floors": B_FLOORS,
            "expected": B_EXPECTED_SAMPLES,
        }
    )
    identity = RecoveryIdentity(
        protocol=PROTOCOL,
        run_kind=kind,
        run_id=run_id,
        arm=arm,
        replicate=int(run_id[1]),
        parent_checkpoint_sha256=PARENT_SHA256,
        parent_global_steps=PARENT_GLOBAL_STEPS,
        parent_update_count=parent_updates,
        target_samples=target,
        training_seed=seed,
        curriculum_hash=sha256_json(curriculum),
        started_at=float(manifest["started_at"]),
        deadline_at=float(manifest["deadline_at"]),
        source_hash=verify_source(root),
        input_hash=file_sha256(root / "input_manifest.json"),
        seed_hash=file_sha256(root / "seed_manifest.json"),
        plan_hash=file_sha256(root / plan_name),
    )
    identity.validate()
    return identity


def validate_ready(root: Path) -> None:
    manifest = validate_manifest(root)
    plan = read_json(root / "frozen_plan.json")
    ready = read_json(root / "READY_FOR_FORMAL.json")
    expected = {
        "protocol": PROTOCOL,
        "started_at": manifest["started_at"],
        "deadline_at": manifest["deadline_at"],
        "target_samples": plan["target_samples"],
        "source_hash": verify_source(root),
        "input_hash": file_sha256(root / "input_manifest.json"),
        "seed_hash": file_sha256(root / "seed_manifest.json"),
        "plan_hash": file_sha256(root / "frozen_plan.json"),
    }
    if (
        ready.get("status") != "PASS"
        or ready.get("all_g1_pass") is not True
        or ready.get("missing") != []
        or any(ready.get(key) != value for key, value in expected.items())
    ):
        raise ProtocolViolation("F24 READY identity differs")


def build_runtime(root: Path, run_id: str, kind: str) -> dict[str, Any]:
    # All source, READY, and identity checks precede checkpoint weight loading.
    verify_source(root)
    if kind == "FORMAL":
        validate_ready(root)
    identity = recovery_identity(root, run_id, kind)
    seeds = read_json(root / "seed_manifest.json")["namespaces"]
    namespace = (
        {"base": INSTRUMENT_BASE, "stride": SEED_STRIDE, "count": INSTRUMENT_COUNT}
        if kind == "INSTRUMENT"
        else seeds[f"{'PILOT' if kind == 'PILOT' else 'TRAIN'}_s{run_id[1]}"]
    )
    run_dir = root / kind.lower() / run_id
    store = GenerationStore(run_dir, identity)
    store.reconcile()
    committed = store.committed_checkpoint()
    _inputs, config, parent_updates = verify_inputs()
    configure_torch_threads(1)
    torch = require_torch()
    model = build_policy(config).to(config.device)
    optimizer = torch.optim.Adam(model.parameters(), lr=config.learning_rate)
    saved: dict[str, Any] | None = None
    if committed is None:
        payload = load_checkpoint(PARENT, model, optimizer, config)
        if int(payload["update_count"]) != parent_updates:
            raise ProtocolViolation("F24 parent Adam/update identity differs")
        seed_everything(identity.training_seed)
    else:
        preview = torch.load(committed, map_location="cpu", weights_only=False)
        saved = preview.get("stage_f24_state")
        if not isinstance(saved, dict) or saved.get("recovery_identity") != dataclasses.asdict(
            identity
        ):
            raise ProtocolViolation("F24 checkpoint identity differs before weight loading")
        payload = load_checkpoint(committed, model, optimizer, config)
    source = f21_train.inputs()[1]
    frozen, registry, hashes, _pool = _load_frozen_policies(ROOT, source)
    from puerto_rico.rl.crossplay import load_model_policies

    endpoints = read_json(f21_train.RUN_ROOT / "endpoint_models.json")
    models = load_model_policies(
        [
            {
                "id": f"P{i}",
                "checkpoint": endpoints[f"r{i}A"]["path"],
                "config": str(ROOT / "configs/ppo_stage_c.json"),
            }
            for i in range(3)
        ]
    )
    frozen.update(models)
    hashes.update({f"P{i}": endpoints[f"r{i}A"]["sha256"] for i in range(3)})
    collector_state: Mapping[str, Any] | None = saved["collector_state"] if saved else None
    common: dict[str, Any] = dict(
        phase=f"stage_f24_{kind.lower()}_{run_id}",
        episode_start=int(collector_state["episode_cursor"]) if collector_state else 0,
        distribution_state=collector_state["distribution"] if collector_state else None,
        health_state=collector_state["health"] if collector_state else None,
        training_seed_base=identity.training_seed,
        training_seed_stride=SEED_STRIDE,
        scheduler_state=collector_state["sample_weighted_scheduler"] if collector_state else None,
        stage_state=collector_state,
        opponent_registry=registry,
        opponent_hashes=hashes,
        learner_seat_formula="episode_id_mod_4",
        sample_hook=None,
    )
    collector: F4PPORollout
    if run_id.endswith("B"):
        collector = F24PPORollout(
            model,
            config,
            f4_compositions_from_config(source),
            frozen,
            seed_namespace_count=int(namespace["count"]),
            **common,
        )
    else:
        collector = F4PPORollout(
            model, config, f4_compositions_from_config(source), frozen, **common
        )
        old_start = collector._start_lane

        def bounded_start(lane: Any) -> None:
            if collector.next_episode_id >= int(namespace["count"]):
                raise ValueError("F24 A episode seed namespace exhausted")
            old_start(lane)

        collector._start_lane = bounded_start  # type: ignore[method-assign]
        original_complete = collector.sample_scheduler.complete_episode

        def checked_complete(episode_id: int) -> None:
            if collector.sample_scheduler._episode_sample_counters.get(str(episode_id), 0) <= 0:
                raise ValueError("F24 A zero-sample completed episode")
            original_complete(episode_id)

        collector.sample_scheduler.complete_episode = checked_complete  # type: ignore[method-assign]
    if saved:
        assert collector_state is not None
        restore_opponents(collector, saved["opponents"])
        restore_f4_rng_state(collector_state["rng_state"], collector.lanes)
    from scripts.train_stage_f20 import _digest

    initial = {
        "parent_sha256": PARENT_SHA256,
        "model_digest": _digest(model.state_dict()) if not saved else None,
        "adam_digest": _digest(optimizer.state_dict()) if not saved else None,
    }
    if saved is None:
        pair = root / kind.lower() / f"s{run_id[1]}_initial.json"
        write_once(pair, initial)
    added = int(payload["global_env_steps"]) - PARENT_GLOBAL_STEPS
    if (
        added < 0
        or added > identity.target_samples
        or added % SAMPLES_PER_UPDATE
        or int(payload["update_count"]) != parent_updates + added // SAMPLES_PER_UPDATE
        or (saved is not None and int(saved["added_samples"]) != added)
    ):
        raise ProtocolViolation("F24 saved model/Adam counters differ")
    telemetry = (
        dict(saved["telemetry"])
        if saved
        else {
            "role_samples": 0,
            "rollout_seconds": 0.0,
            "ppo_update_seconds": 0.0,
            "completed_games": 0,
        }
    )
    return {
        "model": model,
        "optimizer": optimizer,
        "collector": collector,
        "updater": F20PPOUpdater(model, config, optimizer),
        "config": config,
        "identity": identity,
        "store": store,
        "added": added,
        "parent_updates": parent_updates,
        "telemetry": telemetry,
        "target": identity.target_samples,
        "seed": identity.training_seed,
        "run_id": run_id,
        "kind": kind,
        "namespace_count": int(namespace["count"]),
    }


def execute_one_update(runtime: dict[str, Any], lease: Mapping[str, Any]) -> dict[str, Any]:
    store: GenerationStore = runtime["store"]
    store.reconcile()
    before = int(runtime["added"])
    if (
        lease["run_id"] != runtime["run_id"]
        or int(lease["from_samples"]) != before
        or int(lease["to_samples"]) != before + SAMPLES_PER_UPDATE
        or int(lease["to_samples"]) > runtime["target"]
    ):
        raise ProtocolViolation("F24 stale or oversized update lease")
    deadline = float(lease["deadline_at"])
    check_deadline(deadline)
    collector = runtime["collector"]
    sidecar = RoleSidecar(512, 4)
    collector.sample_hook = sidecar.hook
    started = time.perf_counter()
    with collector_decision_deadline(collector, deadline):
        buffer, rollout = collector.collect()
    rollout_seconds = time.perf_counter() - started
    flags = sidecar.verify(buffer)
    if buffer.flattened()["actions"].shape != (2048,) or flags.shape != (2048,):
        raise ProtocolViolation("F24 rollout/sidecar shape differs")
    started = time.perf_counter()
    update = runtime["updater"].update(buffer, flags, 0.0, deadline_at=deadline)
    update_seconds = time.perf_counter() - started
    if not all(np.isfinite(float(value)) for value in update.values()):
        raise FloatingPointError("F24 PPO metrics nonfinite")
    torch = require_torch()
    for tensor in runtime["model"].state_dict().values():
        if not torch.isfinite(tensor).all():
            raise FloatingPointError("F24 model parameter nonfinite")
    for state in runtime["optimizer"].state.values():
        for value in state.values():
            if isinstance(value, torch.Tensor) and not torch.isfinite(value).all():
                raise FloatingPointError("F24 Adam state nonfinite")
    if any(int(value) != 0 for value in collector.health.values()):
        raise ProtocolViolation("F24 collector health violation")
    if collector.next_episode_id > runtime["namespace_count"]:
        raise ProtocolViolation("F24 episode seed bound exceeded")
    after = int(lease["to_samples"])
    count = after // SAMPLES_PER_UPDATE
    temporary = store.run_dir / "checkpoints/core_payload.tmp"
    temporary.parent.mkdir(parents=True, exist_ok=True)
    save_checkpoint(
        temporary,
        runtime["model"],
        runtime["optimizer"],
        runtime["config"],
        PARENT_GLOBAL_STEPS + after,
        runtime["parent_updates"] + count,
        runtime["seed"],
        collector.next_episode_id,
    )
    payload = torch.load(temporary, map_location="cpu", weights_only=False)
    temporary.unlink()
    telemetry = dict(runtime["telemetry"])
    telemetry["role_samples"] += int(flags.sum())
    telemetry["rollout_seconds"] += rollout_seconds
    telemetry["ppo_update_seconds"] += update_seconds
    telemetry["completed_games"] = collector.episodes_completed
    payload["stage_f24_state"] = {
        "protocol": PROTOCOL,
        "recovery_identity": dataclasses.asdict(runtime["identity"]),
        "added_samples": after,
        "added_updates": count,
        "parent_update_count": runtime["parent_updates"],
        "collector_state": collector.state_snapshot(),
        "opponents": snapshot_opponents(collector),
        "telemetry": telemetry,
        "last_rollout": rollout,
        "last_update": update,
        "last_extra": 0.0,
        "last_role_samples": int(flags.sum()),
    }
    receipt = {
        "task_id": lease["task_id"],
        "added_samples": after,
        "update_count": count,
        "role_samples": int(flags.sum()),
        "rollout_seconds": rollout_seconds,
        "update_seconds": update_seconds,
    }
    committed = store.commit(payload, receipt, deadline)
    runtime["added"] = after
    runtime["telemetry"] = telemetry
    return committed


def _training_worker(channel: Any, root_text: str, run_id: str, kind: str) -> None:
    try:
        started = time.perf_counter()
        runtime = build_runtime(Path(root_text), run_id, kind)
        channel.send(
            {
                "status": "READY",
                "added_samples": runtime["added"],
                "load_seconds": time.perf_counter() - started,
            }
        )
        while True:
            request = channel.recv()
            if request == "STOP":
                return
            if not isinstance(request, dict) or request.get("op") != "UPDATE":
                raise ProtocolViolation("F24 worker received unknown command")
            ack = execute_one_update(runtime, request["lease"])
            channel.send({"status": "COMMITTED", "ack": ack})
    except BaseException as error:
        try:
            channel.send(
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
        channel.close()


def pause_requested(root: Path) -> bool:
    path = root / "pause_request.json"
    if not path.exists():
        return False
    request = read_json(path)
    ack = root / "pause_ack.json"
    return not ack.exists() or read_json(ack).get("request_id") != request.get("request_id")


def run_training_wave(
    root: Path,
    run_ids: tuple[str, ...],
    until_samples: int,
    kind: str,
    phase_finish: float,
) -> dict[str, Any]:
    if not run_ids or len(run_ids) > 4 or any(run_id not in RUN_IDS for run_id in run_ids):
        raise ValueError("invalid F24 training wave")
    if kind == "FORMAL":
        validate_ready(root)
    identities = {run_id: recovery_identity(root, run_id, kind) for run_id in run_ids}
    stores = {
        run_id: GenerationStore(root / kind.lower() / run_id, identity)
        for run_id, identity in identities.items()
    }
    cursors = {}
    for run_id, store in stores.items():
        store.reconcile()
        cursors[run_id] = store.committed_samples()
        if cursors[run_id] > until_samples:
            raise ProtocolViolation("F24 run crossed an unfinished sample barrier")
    active: set[str] = set()
    closed = False
    wave_path = root / kind.lower() / (f"wave_{until_samples:09d}_{'_'.join(run_ids)}.json")
    prior = read_json(wave_path) if wave_path.exists() else None
    began = float(prior["started_at"]) if prior else time.time()
    if prior is not None and (
        prior.get("run_ids") != list(run_ids) or prior.get("until_samples") != until_samples
    ):
        raise ProtocolViolation("F24 wave journal identity differs")
    if prior is not None and prior.get("status") == "PASS":
        if not all(value == until_samples for value in cursors.values()):
            raise ProtocolViolation("F24 saved wave PASS differs from committed pointers")
        for run_id in run_ids:
            for update in range(1, until_samples // SAMPLES_PER_UPDATE + 1):
                receipt = read_json(stores[run_id].receipt_path(update))
                if receipt.get("added_samples") != update * SAMPLES_PER_UPDATE:
                    raise ProtocolViolation("F24 saved wave receipt differs")
        if kind == "PILOT" and (
            prior.get("unknown_activity_seconds") or prior.get("unknown_checkpoint_seconds")
        ):
            raise NeedsHandoff("F24 saved pilot wave has unknown timing")
        return prior
    if prior is not None and prior.get("status") not in {"STARTED", "INCOMPLETE"}:
        raise ProtocolViolation("F24 saved wave status differs")
    intervals = list(prior.get("activity_intervals", [])) if prior else []
    if prior and not intervals:
        raise NeedsHandoff("F24 wave has no persisted activity interval")
    unknown_activity = bool(prior.get("unknown_activity_seconds", False)) if prior else False
    if intervals and intervals[-1].get("ended_at") is None:
        if kind == "PILOT":
            raise NeedsHandoff("F24 interrupted pilot activity timing is unknown")
        unknown_activity = True
    active_start = time.time()
    intervals.append({"started_at": active_start, "ended_at": None})
    if prior is None:
        atomic_json(
            wave_path,
            {
                "status": "STARTED",
                "started_at": began,
                "run_ids": list(run_ids),
                "until_samples": until_samples,
                "activity_intervals": intervals,
            },
        )
    else:
        atomic_json(wave_path, {**prior, "status": "STARTED", "activity_intervals": intervals})

    def done() -> bool:
        return all(value == until_samples for value in cursors.values()) or (closed and not active)

    def next_job(index: int) -> WorkerJob | None:
        nonlocal closed
        run_id = run_ids[index]
        if cursors[run_id] == until_samples:
            return None
        now = time.time()
        if pause_requested(root) or now >= phase_finish - 900:
            closed = True
            return None
        following = cursors[run_id] + SAMPLES_PER_UPDATE
        deadline = min(now + 900, phase_finish)
        task_id = f"train/{kind}/{run_id}/{following:09d}"
        lease = {
            "task_id": task_id,
            "run_id": run_id,
            "from_samples": cursors[run_id],
            "to_samples": following,
            "dispatched_at": now,
            "deadline_at": deadline,
        }
        active.add(task_id)
        return WorkerJob(task_id, {"op": "UPDATE", "lease": lease}, deadline)

    def lookup(job: WorkerJob) -> dict[str, Any] | None:
        run_id = job.request["lease"]["run_id"]
        store = stores[run_id]
        receipt = store.reconcile()
        if receipt is None or int(receipt["added_samples"]) != job.request["lease"]["to_samples"]:
            return None
        if receipt["task_id"] != job.task_id:
            raise ProtocolViolation("F24 committed training task differs")
        return receipt

    def on_commit(index: int, job: WorkerJob, receipt: dict[str, Any]) -> None:
        run_id = run_ids[index]
        if (
            job.task_id not in active
            or int(receipt["added_samples"]) != job.request["lease"]["to_samples"]
        ):
            raise ProtocolViolation("F24 training ACK differs")
        cursors[run_id] = int(receipt["added_samples"])
        active.remove(job.task_id)

    try:
        if not done():
            supervise_workers(
                root=root,
                targets=[(_training_worker, (str(root), run_id, kind)) for run_id in run_ids],
                next_job=next_job,
                lookup_commit=lookup,
                on_commit=on_commit,
                done=done,
                phase_finish=phase_finish,
                recovery_keys=[f"train/{kind}/{run_id}" for run_id in run_ids],
                journal_path=wave_path.with_suffix(".events.json"),
                instrument=kind == "INSTRUMENT",
            )
    finally:
        intervals[-1]["ended_at"] = time.time()
        atomic_json(
            wave_path,
            {
                "status": "STARTED",
                "started_at": began,
                "run_ids": list(run_ids),
                "until_samples": until_samples,
                "activity_intervals": intervals,
                "unknown_activity_seconds": unknown_activity,
            },
        )
    receipts = {
        run_id: [
            read_json(stores[run_id].receipt_path(count))
            for count in range(
                max(0, until_samples - SEGMENT_SAMPLES) // SAMPLES_PER_UPDATE + 1,
                cursors[run_id] // SAMPLES_PER_UPDATE + 1,
            )
        ]
        for run_id in run_ids
    }
    events_path = wave_path.with_suffix(".events.json")
    events = read_json(events_path)["events"] if events_path.exists() else []
    load_seconds = sum(
        float(row.get("load_seconds") or 0) for row in events if row["kind"] == "READY"
    )
    completed = all(value == until_samples for value in cursors.values())
    result = {
        "status": "PASS" if completed else "INCOMPLETE",
        "run_ids": list(run_ids),
        "until_samples": until_samples,
        "started_at": began,
        "ended_at": time.time(),
        "wall_seconds": sum(
            float(row["ended_at"]) - float(row["started_at"])
            for row in intervals
            if row.get("ended_at") is not None
        ),
        "activity_intervals": intervals,
        "unknown_activity_seconds": unknown_activity,
        "cursors": cursors,
        "acks": receipts,
        "load_seconds": load_seconds,
        "unknown_checkpoint_seconds": any(
            row.get("checkpoint_seconds") is None for rows in receipts.values() for row in rows
        ),
    }
    atomic_json(wave_path, result)
    return result


def pilot_cycle_seconds(waves: list[dict[str, Any]]) -> float:
    if len(waves) != 2 or any(wave["status"] != "PASS" for wave in waves):
        raise ProtocolViolation("F24 pilot lacks two complete training waves")
    if any(wave["unknown_checkpoint_seconds"] for wave in waves):
        raise NeedsHandoff("F24 pilot has unknown checkpoint timing")
    actual = sum(float(wave["wall_seconds"]) for wave in waves)
    conservative = 0.0
    for wave in waves:
        final_four = []
        for receipts in wave["acks"].values():
            if len(receipts) != 8:
                raise ProtocolViolation("F24 pilot per-run update count differs")
            values = [
                float(row["rollout_seconds"] + row["update_seconds"] + row["checkpoint_seconds"])
                for row in receipts
            ]
            final_four.append(sum(values[-4:]) / 4)
        worker_active = max(
            sum(
                float(row["rollout_seconds"] + row["update_seconds"] + row["checkpoint_seconds"])
                for row in receipts
            )
            for receipts in wave["acks"].values()
        )
        fixed = max(0.0, float(wave["wall_seconds"]) - worker_active)
        conservative += fixed + 8 * max(final_four)
    return max(actual, conservative)


def run_pilot_and_calibration(root: Path, workers: int) -> dict[str, Any]:
    from scripts import evaluate_stage_f24 as evaluation

    summary_path = root / "pilot_summary.json"
    if summary_path.exists():
        saved = read_json(summary_path)
        if saved.get("status") != "PASS" or saved.get("source_hash") != verify_source(root):
            raise ProtocolViolation("F24 saved pilot summary identity differs")
        for run_id in RUN_IDS:
            store = GenerationStore(
                root / "pilot" / run_id, recovery_identity(root, run_id, "PILOT")
            )
            store.reconcile()
            if store.committed_samples() != PILOT_SAMPLES:
                raise ProtocolViolation("F24 saved pilot endpoint incomplete")
        evaluation.verify_finished_evaluation(root, "CALIBRATION")
        return saved
    from scripts import evaluate_stage_f24 as evaluation

    verify_source(root)
    manifest = validate_manifest(root)
    pilot_spec = {
        "protocol": PROTOCOL,
        "run_kind": "PILOT",
        "target_samples": PILOT_SAMPLES,
        "schedule_target_options": [131_072, 262_144],
        "source_hash": file_sha256(root / "source_manifest.json"),
        "input_hash": file_sha256(root / "input_manifest.json"),
        "seed_hash": file_sha256(root / "seed_manifest.json"),
    }
    write_once(root / "pilot_spec.json", pilot_spec)
    waves = [
        run_training_wave(root, wave, PILOT_SAMPLES, "PILOT", manifest["evaluation_finish_at"])
        for wave in WAVES
    ]
    if any(wave["status"] != "PASS" for wave in waves):
        return {"status": "INCOMPLETE", "waves": waves}
    for run_id in RUN_IDS:
        identity = recovery_identity(root, run_id, "PILOT")
        store = GenerationStore(root / "pilot" / run_id, identity)
        if store.committed_samples() != PILOT_SAMPLES:
            raise ProtocolViolation("F24 pilot endpoint samples differ")
    cycle = pilot_cycle_seconds(waves)
    evaluation.freeze_tasks(root, "CALIBRATION")
    calibration = evaluation.run_evaluation(
        root, "CALIBRATION", workers, float(manifest["evaluation_finish_at"])
    )
    if calibration["status"] != "PASS":
        return {"status": "INCOMPLETE", "waves": waves, "calibration": calibration}
    estimates = evaluation.calibration_estimates(root)
    summary = {
        "status": "PASS",
        "pilot_cycle_seconds": cycle,
        "waves": [
            {
                key: wave[key]
                for key in (
                    "run_ids",
                    "wall_seconds",
                    "started_at",
                    "ended_at",
                    "unknown_checkpoint_seconds",
                )
            }
            for wave in waves
        ],
        "calibration": calibration,
        "evaluation_estimates": estimates,
        "source_hash": file_sha256(root / "source_manifest.json"),
        "seed_hash": file_sha256(root / "seed_manifest.json"),
    }
    write_once(root / "pilot_summary.json", summary)
    return summary


def freeze_plan_and_ready(root: Path, pilot: Mapping[str, Any]) -> dict[str, Any] | None:
    manifest = validate_manifest(root)
    if pilot.get("status") != "PASS":
        raise ProtocolViolation("F24 pilot is not complete")
    saved_budget = root / "budget.json"
    if saved_budget.exists():
        budget = read_json(saved_budget)
        if budget.get("pilot_summary_sha256") != file_sha256(root / "pilot_summary.json"):
            raise ProtocolViolation("F24 saved budget pilot identity differs")
        selected = budget.get("decision")
    else:
        selected = choose_budget(
            manifest,
            time.time(),
            float(pilot["pilot_cycle_seconds"]),
            pilot["evaluation_estimates"],
        )
        budget = {
            "protocol": PROTOCOL,
            "pilot_summary_sha256": file_sha256(root / "pilot_summary.json"),
            "decided_at": time.time(),
            "decision": selected,
            "status": "PASS" if selected is not None else "BUDGET_INSUFFICIENT",
        }
        write_once(saved_budget, budget)
    if selected is None:
        return None
    if budget["status"] != "PASS" or selected["target_samples"] not in (131_072, 262_144):
        raise ProtocolViolation("F24 saved budget is invalid")
    target = int(selected["target_samples"])
    plan = {
        "protocol": PROTOCOL,
        "run_kind": "FORMAL",
        "target_samples": target,
        "pilot_summary_sha256": file_sha256(root / "pilot_summary.json"),
        "budget_sha256": file_sha256(saved_budget),
        "source_hash": verify_source(root),
        "input_hash": file_sha256(root / "input_manifest.json"),
        "seed_hash": file_sha256(root / "seed_manifest.json"),
        "runs": list(RUN_IDS),
        "waves": [list(wave) for wave in WAVES],
        "segment_samples": SEGMENT_SAMPLES,
        "evaluation_models": ["PARENT", *RUN_IDS],
        "evaluation_tables": list(
            __import__("scripts.evaluate_stage_f24", fromlist=["TABLE_ORDER"]).TABLE_ORDER
        ),
        "evaluation_shards": 4704,
    }
    write_once(root / "frozen_plan.json", plan)
    validation = read_json(root / "validation_g1.json")
    ready = {
        "status": "PASS",
        "all_g1_pass": validation["status"] == "PASS",
        "missing": [],
        "protocol": PROTOCOL,
        "started_at": manifest["started_at"],
        "deadline_at": manifest["deadline_at"],
        "target_samples": target,
        "source_hash": verify_source(root),
        "input_hash": file_sha256(root / "input_manifest.json"),
        "seed_hash": file_sha256(root / "seed_manifest.json"),
        "plan_hash": file_sha256(root / "frozen_plan.json"),
    }
    write_once(root / "READY_FOR_FORMAL.json", ready)
    validate_ready(root)
    return dict(selected)


def run_formal_training(root: Path) -> dict[str, Any]:
    validate_ready(root)
    plan = read_json(root / "frozen_plan.json")
    target = int(plan["target_samples"])
    finish = float(read_json(root / "budget.json")["decision"]["train_finish_at"])
    committed_levels: list[int] = []
    for segment_end in range(SEGMENT_SAMPLES, target + 1, SEGMENT_SAMPLES):
        barrier_path = root / "barriers" / f"segment_{segment_end:09d}.json"
        stores = {
            run_id: GenerationStore(
                root / "formal" / run_id, recovery_identity(root, run_id, "FORMAL")
            )
            for run_id in RUN_IDS
        }
        actual = {}
        for run_id, store in stores.items():
            store.reconcile()
            actual[run_id] = store.committed_samples()
        receipt_hashes = {
            run_id: file_sha256(store.receipt_path(segment_end // SAMPLES_PER_UPDATE))
            for run_id, store in stores.items()
            if actual[run_id] >= segment_end
        }
        if barrier_path.exists():
            barrier = read_json(barrier_path)
            if (
                barrier.get("status") != "PASS"
                or barrier.get("protocol") != PROTOCOL
                or barrier.get("plan_sha256") != file_sha256(root / "frozen_plan.json")
                or barrier.get("cursors") != {run_id: segment_end for run_id in RUN_IDS}
                or barrier.get("receipt_hashes") != receipt_hashes
            ):
                raise ProtocolViolation("F24 saved barrier differs from committed pointers")
            committed_levels.append(segment_end)
            continue
        if next_barrier(target, actual, committed_levels) != segment_end:
            raise ProtocolViolation("F24 run crossed incomplete fairness barrier")
        for wave in WAVES:
            result = run_training_wave(root, wave, segment_end, "FORMAL", finish)
            if result["status"] != "PASS":
                return {
                    "status": "INCOMPLETE",
                    "segment_end": segment_end,
                    "cursors": result["cursors"],
                }
        actual = {
            run_id: GenerationStore(
                root / "formal" / run_id,
                recovery_identity(root, run_id, "FORMAL"),
            ).committed_samples()
            for run_id in RUN_IDS
        }
        if any(value != segment_end for value in actual.values()):
            raise ProtocolViolation("F24 exact six-run sample barrier differs")
        write_once(
            barrier_path,
            {
                "status": "PASS",
                "protocol": PROTOCOL,
                "plan_sha256": file_sha256(root / "frozen_plan.json"),
                "cursors": actual,
                "receipt_hashes": {
                    run_id: file_sha256(
                        stores[run_id].receipt_path(segment_end // SAMPLES_PER_UPDATE)
                    )
                    for run_id in RUN_IDS
                },
                "committed_at": utc_now(),
            },
        )
        committed_levels.append(segment_end)
    endpoints = {}
    torch = require_torch()
    for run_id in RUN_IDS:
        store = GenerationStore(root / "formal" / run_id, recovery_identity(root, run_id, "FORMAL"))
        store.reconcile()
        pointer = store.pointer()
        if pointer is None or int(pointer["current"]["added_samples"]) != target:
            raise ProtocolViolation("F24 final training endpoint incomplete")
        milestone = store.run_dir / f"milestone_{target:09d}.pt"
        if file_sha256(milestone) != pointer["current"]["sha256"]:
            raise ProtocolViolation("F24 final milestone hash differs")
        stage = torch.load(milestone, map_location="cpu", weights_only=False)["stage_f24_state"]
        distribution = stage["collector_state"]["distribution"]
        if run_id.endswith("A"):
            floors = validate_f4_sample_floors(
                {
                    bucket: float(row["percentage_training"])
                    for bucket, row in distribution["buckets"].items()
                },
                require_target_deviation=False,
            )
        else:
            floors = validate_b_curriculum(distribution, target)
        if floors["status"] != "PASS":
            raise ProtocolViolation(f"F24 final curriculum failed: {run_id}")
        endpoints[run_id] = {
            "path": str(milestone),
            "sha256": file_sha256(milestone),
            "added_samples": target,
            "updates": target // SAMPLES_PER_UPDATE,
            "completed_games": stage["telemetry"]["completed_games"],
            "role_samples": stage["telemetry"]["role_samples"],
            "curriculum": floors,
        }
    write_once(root / "endpoint_models.json", endpoints)
    result = {"status": "PASS", "target_samples": target, "endpoints": endpoints}
    write_once(root / "training_summary.json", result)
    return result


def validation_commands(stage: str) -> list[list[str]]:
    suffix = f"f24_v3_{stage.lower()}"
    py = sys.executable
    return [
        [
            py,
            "-m",
            "pytest",
            "-q",
            "--basetemp",
            f"runs/{suffix}_pytest_tmp",
            "-o",
            f"cache_dir=runs/{suffix}_pytest_cache",
        ],
        [py, "-m", "ruff", "check", "src", "tests", "scripts", "validation"],
        [
            py,
            "-m",
            "ruff",
            "format",
            "--check",
            "scripts/stage_f24.py",
            "scripts/train_stage_f24.py",
            "scripts/evaluate_stage_f24.py",
            "tests/training/test_stage_f24_training.py",
            "tests/training/test_stage_f24_evaluation.py",
        ],
        [py, "-m", "mypy", "src", "--cache-dir", f"runs/{suffix}_mypy_cache"],
        [
            py,
            "-m",
            "mypy",
            "scripts/stage_f24.py",
            "scripts/train_stage_f24.py",
            "scripts/evaluate_stage_f24.py",
            "--follow-imports=silent",
            "--cache-dir",
            f"runs/{suffix}_mypy_cache",
        ],
        [py, "-m", "compileall", "-q", "src", "scripts", "tests", "validation"],
        [py, "scripts/play_random_games.py", "--games", "10", "--seed", "0"],
        [py, "scripts/validate_cross_process_replay.py", "--games", "2", "--seed", "0"],
    ]


def run_validation(root: Path, stage: str) -> dict[str, Any]:
    if stage not in {"G1", "G5"}:
        raise ValueError("unknown F24 validation stage")
    saved = root / f"validation_{stage.lower()}.json"
    commands = validation_commands(stage)
    source = source_identity()
    if saved.exists():
        record = read_json(saved)
        if (
            record.get("status") != "PASS"
            or record.get("source") != source
            or [row["command"] for row in record.get("results", [])] != commands
            or any(row.get("exit_code") != 0 for row in record["results"])
        ):
            raise ProtocolViolation(f"F24 cached {stage} validation evidence differs")
        return record
    progress_path = root / f"validation_{stage.lower()}_progress.json"
    prior = read_json(progress_path) if progress_path.exists() else None
    results: list[dict[str, Any]] = list(prior["results"]) if prior else []
    if prior and (
        prior.get("source") != source
        or prior.get("commands") != commands
        or len(results) > len(commands)
        or any(
            row.get("command") != commands[index] or row.get("exit_code") != 0
            for index, row in enumerate(results)
        )
    ):
        raise ProtocolViolation(f"F24 {stage} partial validation evidence differs")
    for command in commands[len(results) :]:
        if pause_requested(root):
            raise NeedsHandoff("F24 pause requested at validation command boundary")
        clock = validate_manifest(root)
        finish = float(clock["validation_finish_at"] if stage == "G5" else clock["deadline_at"])
        remaining = finish - time.time()
        if remaining <= 0:
            raise TimeoutError("F24 total deadline reached in validation")
        started = time.perf_counter()
        try:
            result = subprocess.run(
                command,
                cwd=ROOT,
                capture_output=True,
                text=True,
                timeout=remaining,
                check=False,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except subprocess.TimeoutExpired as error:
            raise TimeoutError(f"F24 {stage} command timed out: {command}") from error
        row: dict[str, Any] = {
            "command": command,
            "exit_code": result.returncode,
            "seconds": time.perf_counter() - started,
            "output_tail": (result.stdout + result.stderr)[-4000:],
        }
        results.append(row)
        atomic_json(progress_path, {"source": source, "commands": commands, "results": results})
        if result.returncode != 0:
            raise ProtocolViolation(f"F24 {stage} failed: {command}; {row['output_tail'][-1000:]}")
    record = {
        "status": "PASS",
        "stage": stage,
        "source": source,
        "results": results,
        "completed_at": utc_now(),
    }
    write_once(saved, record)
    return record


def preflight(root: Path = RUN_ROOT) -> dict[str, Any]:
    validate_manifest(root)
    verify_inputs()
    validation = run_validation(root, "G1")
    input_hash, source_hash = freeze_input_and_source(root)
    seeds = allocate_seeds(root)
    record = {
        "status": "PASS",
        "protocol": PROTOCOL,
        "validation_sha256": file_sha256(root / "validation_g1.json"),
        "source_hash": source_hash,
        "input_hash": input_hash,
        "seed_hash": file_sha256(root / "seed_manifest.json"),
        "validation_commands": len(validation["results"]),
        "seed_namespaces": list(seeds["namespaces"]),
    }
    write_once(root / "PREPARATION_READY.json", record)
    return record


def verify_preflight(root: Path) -> dict[str, Any]:
    ready = read_json(root / "PREPARATION_READY.json")
    if (
        ready.get("status") != "PASS"
        or ready.get("protocol") != PROTOCOL
        or ready.get("source_hash") != verify_source(root)
        or ready.get("input_hash") != file_sha256(root / "input_manifest.json")
        or ready.get("seed_hash") != file_sha256(root / "seed_manifest.json")
        or ready.get("validation_sha256") != file_sha256(root / "validation_g1.json")
    ):
        raise ProtocolViolation("F24 preparation READY identity differs")
    run_validation(root, "G1")
    actual_inputs, _config, _updates = verify_inputs()
    if read_json(root / "input_manifest.json") != actual_inputs:
        raise ProtocolViolation("F24 protected input identity differs")
    allocate_seeds(root)
    return ready


def verify_local_commit(root: Path) -> dict[str, Any]:
    """Require a readable committed copy of every frozen execution dependency."""
    files = tuple(read_json(root / "source_manifest.json")["files"])
    source_hash = verify_source(root)

    def git(*args: str) -> str:
        result = subprocess.run(
            ["git", *args],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=30,
            check=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return result.stdout.strip()

    if git("branch", "--show-current") in {"main", "master", ""}:
        raise ProtocolViolation("F24 requires a development branch")
    record_path = root / "local_backup.json"
    existing = read_json(record_path) if record_path.exists() else None
    commit = str(existing["local_commit"]) if existing else git("rev-parse", "HEAD")
    git("cat-file", "-e", f"{commit}^{{commit}}")
    git("ls-files", "--error-unmatch", "--", *files)
    git("diff", "--exit-code", commit, "--", *files)
    record = {
        "status": "VERIFIED",
        "local_commit": commit,
        "source_manifest_sha256": source_hash,
        "execution_file_count": len(files),
    }
    write_once(record_path, record)
    return record


def status(root: Path = RUN_ROOT) -> dict[str, Any]:
    if not (root / "manifest.json").exists():
        return {"status": "NOT_STARTED", "protocol": PROTOCOL}
    manifest = validate_manifest(root)
    final = root / "final.json"
    paused = root / "execution_status.json"
    return {
        "status": read_json(final)["status"]
        if final.exists()
        else read_json(paused)["status"]
        if paused.exists()
        else "RUNNING",
        "started_at": manifest["started_at"],
        "deadline_at": manifest["deadline_at"],
        "remaining_seconds": max(0.0, float(manifest["deadline_at"]) - time.time()),
        "pilot": (root / "pilot_summary.json").exists(),
        "formal_ready": (root / "READY_FOR_FORMAL.json").exists(),
        "training": (root / "training_summary.json").exists(),
        "evaluation_progress": read_json(root / "evaluation_progress.json")
        if (root / "evaluation_progress.json").exists()
        else None,
    }


def request_pause(root: Path) -> dict[str, Any]:
    validate_manifest(root)
    request = {"request_id": uuid.uuid4().hex, "requested_at": utc_now()}
    atomic_json(root / "pause_request.json", request)
    until = min(time.time() + 930, float(validate_manifest(root)["deadline_at"]))
    while time.time() < until:
        ack = root / "pause_ack.json"
        if ack.exists() and read_json(ack).get("request_id") == request["request_id"]:
            if not (root / "controller.lock").exists():
                return {"status": "PAUSED", "message": "已安全暂停，可以合盖。"}
        time.sleep(1)
    return {"status": "PENDING", "message": "暂停尚未完成，不能安全合盖。"}


def _finalize(root: Path, status_name: str, detail: Mapping[str, Any]) -> dict[str, Any]:
    manifest = validate_manifest(root)
    existing = root / "final.json"
    if existing.exists():
        return read_json(existing)
    record = {
        "status": status_name,
        "protocol": PROTOCOL,
        "started_at": manifest["started_at"],
        "ended_at": time.time(),
        "learning_evidence_status": detail.get("learning_evidence_status", "NOT_ASSESSED")
        if status_name == "COMPLETE"
        else "NOT_ASSESSED",
        "promotion_status": "NOT_AUTHORIZED",
        "detail": dict(detail),
    }
    atomic_json(existing, record)
    missing = {
        "pilot": not (root / "pilot_summary.json").exists(),
        "formal_training": not (root / "training_summary.json").exists(),
        "evaluation_complete": not (root / "evaluation_status.json").exists()
        or read_json(root / "evaluation_status.json").get("status") != "PASS",
        "g5": not (root / "validation_g5.json").exists(),
    }
    atomic_json(root / "missing.json", missing)
    return record


def _pause_after_drain(root: Path) -> dict[str, Any]:
    if not pause_requested(root):
        raise ProtocolViolation("F24 pause acknowledgement lacks a request")
    request = read_json(root / "pause_request.json")
    ack = {"request_id": request["request_id"], "consumed_at": utc_now()}
    atomic_json(root / "pause_ack.json", ack)
    record = {"status": "PAUSED", "at": utc_now(), "request_id": ack["request_id"]}
    atomic_json(root / "execution_status.json", record)
    return record


def run_all(root: Path = RUN_ROOT, workers: int = 4) -> dict[str, Any]:
    manifest = validate_manifest(root)
    if root.joinpath("final.json").exists():
        final = read_json(root / "final.json")
        if final.get("status") != "COMPLETE":
            raise NeedsHandoff("F24 terminal execution status cannot be resumed")
        verify_preflight(root)
        verify_local_commit(root)
        from scripts import evaluate_stage_f24 as completed_evaluation

        completed_evaluation.verify_finished_evaluation(root, "CALIBRATION")
        completed_evaluation.verify_finished_evaluation(root, "EVALUATION")
        run_validation(root, "G5")
        return final
    verify_preflight(root)
    if (
        not (root / "pilot_summary.json").exists()
        and time.time() >= float(manifest["evaluation_finish_at"]) - 900
    ):
        return _finalize(root, "INCOMPLETE", {"reason": "evaluation dispatch window closed"})
    pilot = run_pilot_and_calibration(root, workers)
    if pilot["status"] != "PASS":
        if pause_requested(root):
            return _pause_after_drain(root)
        return _finalize(root, "INCOMPLETE", {"reason": "pilot/calibration incomplete"})
    choice = freeze_plan_and_ready(root, pilot)
    if choice is None:
        return _finalize(root, "BUDGET_INSUFFICIENT", {"budget": read_json(root / "budget.json")})
    trained = run_formal_training(root)
    if trained["status"] != "PASS":
        if pause_requested(root):
            return _pause_after_drain(root)
        return _finalize(root, "INCOMPLETE", {"training": trained})
    from scripts import evaluate_stage_f24 as evaluation

    evaluation.freeze_tasks(root, "EVALUATION")
    evaluated = evaluation.run_evaluation(
        root, "EVALUATION", workers, float(manifest["evaluation_finish_at"])
    )
    if evaluated["status"] != "PASS":
        if pause_requested(root):
            return _pause_after_drain(root)
        return _finalize(root, "INCOMPLETE", {"evaluation": evaluated})
    try:
        run_validation(root, "G5")
    except NeedsHandoff:
        if pause_requested(root):
            return _pause_after_drain(root)
        raise
    result = evaluation.summarize_complete(root)
    write_once(root / "summary.json", result)
    return _finalize(root, "COMPLETE", result)


def guard_execution_mode(root: Path, mode: str, resume_paused: bool) -> None:
    """Reject standalone entry points that would bypass a frozen phase or stop."""
    validate_manifest(root)
    final_path = root / "final.json"
    if final_path.exists():
        final = read_json(final_path)
        if final.get("status") != "COMPLETE" or mode != "all":
            raise NeedsHandoff("F24 terminal status forbids this execution mode")
        return
    status_path = root / "execution_status.json"
    if status_path.exists() and read_json(status_path).get("status") == "PAUSED":
        if mode != "all" or not resume_paused:
            raise NeedsHandoff("F24 PAUSED requires explicit --resume-paused --mode all")
        if time.time() >= float(validate_manifest(root)["deadline_at"]):
            raise NeedsHandoff("F24 original deadline passed during pause")
    elif resume_paused:
        raise ProtocolViolation("F24 has no PAUSED run to resume")
    if mode == "train":
        validate_ready(root)
    elif mode in {"evaluate", "summarize"}:
        validate_ready(root)
        if read_json(root / "training_summary.json").get("status") != "PASS":
            raise ProtocolViolation("F24 training has not completed")
        if mode == "summarize":
            from scripts import evaluate_stage_f24 as evaluation

            evaluation.verify_finished_evaluation(root, "EVALUATION")
            run_validation(root, "G5")


def watchdog(root: Path, controller_pid: int, controller_created: float) -> None:
    """At the absolute stop, reclaim only descendants of this exact controller."""
    manifest = validate_manifest(root)
    deadline = float(manifest["deadline_at"])
    reap_at = float(manifest["watchdog_reap_at"])
    registry = root / (
        f"watchdog_registry_{controller_pid}_{int(controller_created * 1_000_000)}.json"
    )
    saved = read_json(registry) if registry.exists() else None
    if saved is not None and (
        saved.get("controller_pid") != controller_pid
        or saved.get("controller_created") != controller_created
    ):
        raise ProtocolViolation("F24 watchdog registry identity differs")
    seen: dict[int, float] = (
        {int(pid): float(created) for pid, created in saved.get("descendants", {}).items()}
        if saved
        else {}
    )
    while True:
        controller_alive = process_running(controller_pid, controller_created)
        if controller_alive:
            for pid in process_children(controller_pid):
                if pid != os.getpid():
                    created = process_start(pid)
                    if created is not None and process_running(pid, created):
                        seen[pid] = created
            atomic_json(
                registry,
                {
                    "controller_pid": controller_pid,
                    "controller_created": controller_created,
                    "descendants": seen,
                    "observed_at": utc_now(),
                },
            )
        if not controller_alive or time.time() >= reap_at:
            for pid, created in seen.items():
                if process_running(pid, created):
                    terminate_registered(pid, created, deadline)
            if controller_alive:
                terminate_registered(controller_pid, controller_created, deadline)
            survivors = {
                pid: created for pid, created in seen.items() if process_running(pid, created)
            }
            if process_running(controller_pid, controller_created):
                survivors[controller_pid] = controller_created
            atomic_json(
                root / ("HARD_STOP.json" if controller_alive else "watchdog_cleanup.json"),
                {
                    "status": "HARD_STOP" if controller_alive else "CONTROLLER_EXIT_CLEANUP",
                    "at": utc_now(),
                    "controller_pid": controller_pid,
                    "registered_descendants": seen,
                    "survivors": survivors,
                },
            )
            return
        time.sleep(2)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mode",
        choices=(
            "preflight",
            "pilot",
            "train",
            "evaluate",
            "pause",
            "status",
            "summarize",
            "all",
            "watchdog",
        ),
        required=True,
    )
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--controller-pid", type=int)
    parser.add_argument("--controller-created", type=float)
    parser.add_argument("--resume-paused", action="store_true")
    args = parser.parse_args()
    if args.mode == "status":
        print(json.dumps(status(), ensure_ascii=False))
        return 0
    if args.mode == "pause":
        print(json.dumps(request_pause(RUN_ROOT), ensure_ascii=False))
        return 0
    if args.mode == "watchdog":
        if args.controller_pid is None or args.controller_created is None:
            parser.error("watchdog requires controller identity")
        watchdog(RUN_ROOT, args.controller_pid, args.controller_created)
        return 0
    if args.workers != 4:
        parser.error("F24 formal scheduling requires exactly four workers")
    RUN_ROOT.mkdir(parents=True, exist_ok=True)
    with exclusive_controller_lock(RUN_ROOT):
        guard_execution_mode(RUN_ROOT, args.mode, args.resume_paused)
        if args.resume_paused:
            atomic_json(
                RUN_ROOT / "execution_status.json",
                {"status": "RUNNING", "resumed_at": utc_now()},
            )
        created = process_start(os.getpid())
        if created is None:
            raise NeedsHandoff("F24 controller creation time unavailable")
        launch = {
            "pid": os.getpid(),
            "created_at": created,
            "mode": args.mode,
            "command": sys.argv,
            "started_at": utc_now(),
        }
        atomic_json(RUN_ROOT / "controller_launch.json", launch)
        subprocess.Popen(
            [
                sys.executable,
                __file__,
                "--mode",
                "watchdog",
                "--controller-pid",
                str(os.getpid()),
                "--controller-created",
                str(created),
            ],
            cwd=ROOT,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        try:
            if args.mode == "preflight":
                result = preflight()
            else:
                verify_preflight(RUN_ROOT)
                verify_local_commit(RUN_ROOT)
                if args.mode == "all":
                    result = run_all(RUN_ROOT, args.workers)
                elif args.mode == "pilot":
                    result = run_pilot_and_calibration(RUN_ROOT, args.workers)
                elif args.mode == "train":
                    result = run_formal_training(RUN_ROOT)
                elif args.mode == "evaluate":
                    from scripts import evaluate_stage_f24 as evaluation

                    result = evaluation.run_evaluation(
                        RUN_ROOT,
                        "EVALUATION",
                        args.workers,
                        float(validate_manifest(RUN_ROOT)["evaluation_finish_at"]),
                    )
                else:
                    from scripts import evaluate_stage_f24 as evaluation

                    run_validation(RUN_ROOT, "G5")
                    result = evaluation.summarize_complete(RUN_ROOT)
            print(json.dumps(result, ensure_ascii=False, default=str))
            return 0
        except BaseException as error:
            category = (
                "INVALID"
                if isinstance(error, (ProtocolViolation, FloatingPointError))
                else "INCOMPLETE"
                if isinstance(error, TimeoutError)
                else "NEEDS_HANDOFF"
            )
            if args.mode != "preflight":
                _finalize(
                    RUN_ROOT,
                    category,
                    {
                        "error_type": type(error).__name__,
                        "error": str(error),
                        "traceback": traceback.format_exc()[-8000:],
                    },
                )
            raise


if __name__ == "__main__":
    raise SystemExit(main())
