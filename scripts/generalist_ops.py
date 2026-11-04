"""Immutable identity, dual-file transactions and window for the factorial."""

# ruff: noqa: E402
from __future__ import annotations

import gzip
import hashlib
import os
import pickle
import subprocess
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, cast

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import checked, encoded, publish_bytes, read, sha

from puerto_rico.rl import generalist_spec as spec

CONTROL = ROOT / "runs/engineering_validation/generalist_factorial_01"
PRIMARY = Path("D:/PuertoRicoArtifacts") / spec.TASK
BACKUP = Path("F:/PuertoRicoArtifactBackup") / spec.TASK
OLD = Path("D:/PuertoRicoArtifacts/EXPERT_POOL_ROLE_ECONOMY_LEARN_01_REV02")
PYTHON = ROOT / ".venv/gpu/Scripts/python.exe"


def cutoff(clock: str) -> float:
    return datetime.fromisoformat(f"2026-11-06T{clock}:00+08:00").timestamp()


def guard() -> None:
    import psutil  # type: ignore[import-untyped]

    if time.time() >= cutoff("08:10"):
        raise TimeoutError("new factorial writer cutoff")
    for drive, minimum in (("C:/", 15), ("D:/", 30), ("F:/", 15)):
        if psutil.disk_usage(drive).free < minimum * 2**30:
            raise OSError("factorial disk reserve: " + drive)


def put(name: str, value: Any, binary: bool = False) -> str:
    guard()
    if (PRIMARY / "control/seal.json").exists():
        raise ValueError("sealed factorial")
    if Path(name).is_absolute() or ".." in Path(name).parts:
        raise ValueError("artifact path escape")
    raw = value if binary else encoded(value)
    if name in (
        "control/manifest.json",
        "control/freeze.json",
        "control/status.json",
        "control/night_plan.json",
    ):
        label = Path(name).stem
        version = f"control/{label}_versions/{hashlib.sha256(raw).hexdigest()}.json"
        digest = put(version, raw, True)
        pointer = CONTROL / ("authority_" + label + ".json")
        pointer.parent.mkdir(parents=True, exist_ok=True)
        temporary = pointer.with_suffix("." + uuid.uuid4().hex + ".pending")
        with temporary.open("xb") as stream:
            stream.write(encoded(dict(path=version, sha256=digest)))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, pointer)
        return str(digest)
    for root in (PRIMARY, BACKUP):
        publish_bytes(root / name, raw)
    digest = sha(PRIMARY / name)
    checked(BACKUP / name, digest)
    if os.path.samestat((PRIMARY / name).stat(), (BACKUP / name).stat()):
        raise ValueError("replicas alias")
    return str(digest)


def get(name: str) -> Any:
    if name in (
        "control/manifest.json",
        "control/freeze.json",
        "control/status.json",
        "control/night_plan.json",
    ):
        pointer = CONTROL / ("authority_" + Path(name).stem + ".json")
        if pointer.exists():
            row = read(pointer)
            checked(PRIMARY / row["path"], row["sha256"])
            checked(BACKUP / row["path"], row["sha256"])
            return read(BACKUP / row["path"])
    checked(BACKUP / name, sha(PRIMARY / name))
    return read(BACKUP / name)


def authority_path(label: str, root: Path = PRIMARY) -> Path:
    pointer = CONTROL / ("authority_" + label + ".json")
    return root / read(pointer)["path"] if pointer.exists() else root / f"control/{label}.json"


def authority_sha(label: str) -> str:
    return str(sha(authority_path(label)))


def save(name: str, value: Any) -> str:
    return put(name, gzip.compress(pickle.dumps(value, protocol=5), compresslevel=1, mtime=0), True)


def load(name: str, digest: str | None = None) -> Any:
    digest = digest or sha(PRIMARY / name)
    checked(PRIMARY / name, digest)
    checked(BACKUP / name, digest)
    with gzip.open(BACKUP / name, "rb") as stream:
        return pickle.load(stream)


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True, encoding="utf8").strip()


def registry() -> dict[str, Any]:
    return cast(dict[str, Any], get("control/registry.json"))


def configure() -> None:
    os.environ["GENERALIST_REGISTRY"] = str(BACKUP / "control/registry.json")
    os.environ["PYTHONPATH"] = str(ROOT / "src") + os.pathsep + str(ROOT)


def receipt(arm: str, s: int, u: int, domain: str = "train") -> str:
    spec.kind(arm)
    if s not in range(3) or not 0 <= u <= 96:
        raise ValueError("unregistered checkpoint identity")
    return f"{domain}/{arm}/s{s}/receipts/{u:04}.json"


def latest(arm: str, s: int, domain: str = "train") -> Any:
    paths = sorted((PRIMARY / domain / arm / f"s{s}/receipts").glob("*.json"))
    if not paths:
        return None
    rows = [get(p.relative_to(PRIMARY).as_posix()) for p in paths]
    if [r["update"] for r in rows] != list(range(rows[-1]["update"] + 1)):
        raise ValueError("checkpoint receipt chain gap")
    previous = None
    for row in rows:
        if row["previous"] != previous:
            raise ValueError("checkpoint receipt chain mismatch")
        previous = sha(PRIMARY / receipt(arm, s, row["update"], domain))
    return rows[-1]


def commit_state(arm: str, s: int, state: Any, metrics: Any, domain: str) -> Any:
    from scripts.p2_transactions import fingerprint

    u = state["updates"]
    old = latest(arm, s, domain)
    if u != (0 if old is None else old["update"] + 1):
        raise ValueError("nonconsecutive full update")
    name = f"{domain}/{arm}/s{s}/checkpoints/{u:04}_{uuid.uuid4().hex}.pkl.gz"
    digest = save(name, state)
    row = dict(
        arm=arm,
        seed=s,
        update=u,
        domain=domain,
        payload=name,
        sha256=digest,
        state_fingerprint=fingerprint(state),
        metrics=metrics,
        previous=None if old is None else sha(PRIMARY / receipt(arm, s, old["update"], domain)),
    )
    put(receipt(arm, s, u, domain), row)
    return row


def publish_weights(arm: str, s: int, state: Any, domain: str) -> dict[str, Any]:
    u = state["updates"]
    name = f"{domain}/{arm}/s{s}/policies/{u:04}_{uuid.uuid4().hex}.pkl.gz"
    value = dict(
        kind=spec.kind(arm), input_contract="expert-pool-p2-observation-v1", model=state["model"]
    )
    digest = save(name, value)
    from scripts.p2_transactions import fingerprint

    return dict(
        path=str(BACKUP / name),
        sha256=digest,
        kind=spec.kind(arm),
        input_contract=value["input_contract"],
        update=u,
        arm=arm,
        seed=s,
        domain=domain,
        committed=True,
        model_fingerprint=fingerprint(state["model"]),
    )


def snapshots(arm: str, s: int, domain: str) -> dict[str, Any]:
    result = {}
    for path in sorted((PRIMARY / domain / arm / f"s{s}/policies").glob("*.json")):
        row = get(path.relative_to(PRIMARY).as_posix())
        checked(Path(row["path"]), row["sha256"])
        result[str(row["update"])] = row
    return result


def freeze_check() -> None:
    row = get("control/freeze.json")
    for name, digest in row.get("inputs", {}).items():
        checked(PRIMARY / name, digest)
        checked(BACKUP / name, digest)
    for name, digest in row["files"].items():
        checked(ROOT / name, digest)
    if git("branch", "--show-current") != "codex/next-generation-ai":
        raise ValueError("factorial development branch changed")
    inventory = PRIMARY / "control/input_inventory.json"
    if inventory.exists():
        for item in get("control/input_inventory.json")["files"]:
            for name in item["paths"]:
                checked(Path(name), item["sha256"])


def prepare() -> None:
    from scripts.role_window_control import actual_context

    actual = actual_context()
    if PRIMARY.exists() or BACKUP.exists():
        raise ValueError("new experiment identity already exists")
    guard()
    CONTROL.mkdir(parents=True, exist_ok=False)
    for root in (PRIMARY, BACKUP):
        root.mkdir(parents=True, exist_ok=False)
    parents = {}
    from puerto_rico.rl.expert_pool_credit import INPUT_CONTRACT

    for s in range(3):
        r = read(OLD / f"runs/P/s{s}/ppo/receipts/0128.json")
        source = OLD / r["payload"]
        checked(source, r["sha256"])
        other = Path("F:/PuertoRicoArtifactBackup") / OLD.name / r["payload"]
        checked(other, r["sha256"])
        if os.path.samestat(source.stat(), other.stat()):
            raise ValueError("old P replicas alias")
        with gzip.open(other, "rb") as stream:
            envelope = pickle.load(stream)
        state = envelope["payload"]["state"]
        if state["updates"] != 128 or state["kind"] != "A":
            raise ValueError("old P endpoint identity")
        name = f"inputs/P{s}.pkl.gz"
        digest = save(name, dict(kind="A", input_contract=INPUT_CONTRACT, model=state["model"]))
        parents[f"P{s}"] = dict(
            path=str(BACKUP / name),
            sha256=digest,
            kind="A",
            input_contract=INPUT_CONTRACT,
            source_sha256=r["sha256"],
            source=str(source),
            committed=True,
        )
    put("control/registry.json", dict(parents=parents))
    prompt_paths = list((ROOT / "prompts").glob("prompt*_GENERALIST_FACTORIAL_IMPLEMENTATION.md"))
    if len(prompt_paths) != 1:
        raise ValueError("one archived execution prompt required")
    manifest = dict(
        task=spec.TASK,
        window=spec.WINDOW,
        context=actual,
        thread=os.environ["CODEX_THREAD_ID"],
        arms=list(spec.ARMS),
        seeds=3,
        updates=96,
        samples=2359296,
        dev_games=7712,
        conditional_test_games=3584,
        primary=str(PRIMARY),
        backup=str(BACKUP),
        control=str(CONTROL),
        experts="D:/PuertoRicoArtifacts/EXPERT_POOL_P0P1_01",
        expert_backup="F:/PuertoRicoArtifactBackup/EXPERT_POOL_P0P1_01",
        authorization=prompt_paths[0].relative_to(ROOT).as_posix(),
        authorization_sha256=sha(prompt_paths[0]),
        cutoffs={
            k: cutoff(v)
            for k, v in dict(
                repair="07:00",
                compute="07:30",
                report="08:00",
                writer="08:10",
                verify="08:20",
                hard="08:30",
            ).items()
        },
        created=time.time(),
        full_estimate_admission_gate=False,
        promotion=False,
    )
    put("control/manifest.json", manifest)
    parent_history = OLD / "control/finalization_history02.json"
    put("control/inherited_history.json", read(parent_history))
    put("control/status.json", dict(status="IMPLEMENTING", completed_updates=0, new_samples=0))
    configure()


def freeze() -> None:
    files = set(
        git(
            "ls-files", "src/puerto_rico", "scripts", "tests", "configs", "docs", "prompts"
        ).splitlines()
    )
    files = {
        n
        for n in files
        if n.endswith((".py", ".json")) or "GENERALIST" in n or "generalist-factorial" in n
    }
    if subprocess.run(
        ["git", "diff", "HEAD", "--quiet", "--", *sorted(files)], cwd=ROOT
    ).returncode:
        raise ValueError("execution dependencies uncommitted")
    if authority_path("freeze").exists():
        previous = get("control/freeze.json")
        put("control/freeze_history/" + authority_sha("freeze") + ".json", previous)
    put(
        "control/freeze.json",
        dict(
            commit=git("rev-parse", "HEAD"),
            files={n: sha(ROOT / n) for n in sorted(files)},
            inputs={
                p.relative_to(PRIMARY).as_posix(): sha(p)
                for p in [
                    authority_path("manifest"),
                    PRIMARY / "control/registry.json",
                    PRIMARY / "control/input_inventory.json",
                    PRIMARY / "control/seeds.json",
                    PRIMARY / "control/component_acceptance.json",
                    PRIMARY / "control/preproduction_history.json",
                    PRIMARY / "control/qualification.json",
                ]
                if p.exists()
            },
        ),
    )


if __name__ == "__main__":
    {"prepare": prepare, "freeze": freeze}[sys.argv[1]]()
